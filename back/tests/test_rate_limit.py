"""UC-05 chat rate-limit rules."""
from datetime import UTC, datetime, timedelta

from app.api.chat import rate_limiter
from app.config import settings
from app.rate_limit import SlidingWindowRateLimiter


def test_limiter_allows_configured_requests_then_reports_retry_time():
    now = datetime(2026, 12, 2, tzinfo=UTC)
    limiter = SlidingWindowRateLimiter(
        limit=settings.chat_rate_limit_per_minute, window_seconds=60, clock=lambda: now
    )

    for _ in range(settings.chat_rate_limit_per_minute):
        assert limiter.check("session:visitor:ip:127.0.0.1") is None

    assert limiter.check("session:visitor:ip:127.0.0.1") == 60
    now += timedelta(seconds=60)
    assert limiter.check("session:visitor:ip:127.0.0.1") is None


def test_session_identity_keeps_visitors_in_separate_buckets(client):
    rate_limiter.clear()
    for index in range(settings.chat_rate_limit_per_minute):
        response = client.post(
            "/api/v1/chat",
            headers={"x-session-id": "visitor-a"},
            json={
                "request_id": f"{index + 1:08d}-0000-4000-8000-000000000000",
                "locale": "en",
                "message": "Tell me about Nefertiti.",
            },
        )
        assert response.status_code == 200

    limited = client.post(
        "/api/v1/chat",
        headers={"x-session-id": "visitor-a"},
        json={
            "request_id": "99999999-0000-4000-8000-000000000000",
            "locale": "en",
            "message": "Tell me about Nefertiti.",
        },
    )
    other_visitor = client.post(
        "/api/v1/chat",
        headers={"x-session-id": "visitor-b"},
        json={
            "request_id": "aaaaaaaa-0000-4000-8000-000000000000",
            "locale": "en",
            "message": "Tell me about Nefertiti.",
        },
    )

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"
    assert limited.json()["error"]["message"] == "Too many requests. Try again later."
    assert 1 <= limited.json()["error"]["retry_after_seconds"] <= 60
    assert other_visitor.status_code == 200
    rate_limiter.clear()
