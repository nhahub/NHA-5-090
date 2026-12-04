"""PostgreSQL sliding-window limiter SQL contract tests using a fake session."""
from datetime import UTC, datetime
from hashlib import sha256

import pytest

from app.rate_limit import PostgresSlidingWindowRateLimiter


class FakeResult:
    def __init__(self, *, row=None, scalar=None):
        self._row = row
        self._scalar = scalar

    def mappings(self):
        return self

    def one(self):
        return self._row

    def scalar_one(self):
        return self._scalar


class FakeTransaction:
    async def __aenter__(self):
        return None

    async def __aexit__(self, exc_type, exc, traceback):
        return False


class FakeSession:
    def __init__(self, results):
        self.results = list(results)
        self.calls = []
        self.transaction_count = 0

    def begin(self):
        self.transaction_count += 1
        return FakeTransaction()

    async def execute(self, statement, params):
        self.calls.append((str(statement), params))
        return self.results.pop(0)


@pytest.mark.asyncio
async def test_postgres_limiter_under_limit_inserts_a_hashed_key_inside_transaction():
    visitor_key = "session:visitor-secret:ip:192.0.2.1"
    expected_hash = sha256(visitor_key.encode()).hexdigest()
    session = FakeSession([
        FakeResult(),
        FakeResult(),
        FakeResult(row={"request_count": 19, "oldest_at": None}),
        FakeResult(),
    ])
    limiter = PostgresSlidingWindowRateLimiter(session, limit=20, window_seconds=60)

    retry_after = await limiter.check(visitor_key)

    assert retry_after is None
    assert session.transaction_count == 1
    assert len(session.calls) == 4
    lock_sql, lock_params = session.calls[0]
    assert "pg_advisory_xact_lock" in lock_sql
    assert lock_params == {"visitor_key_hash": expected_hash}
    assert "DELETE FROM chat_rate_limit_events" in session.calls[1][0]
    assert session.calls[1][1] == {"window_seconds": 60}
    assert "count(*)" in session.calls[2][0]
    assert session.calls[2][1] == {"visitor_key_hash": expected_hash}
    assert "INSERT INTO chat_rate_limit_events" in session.calls[3][0]
    assert session.calls[3][1] == {"visitor_key_hash": expected_hash}
    assert visitor_key not in repr(session.calls)


@pytest.mark.asyncio
async def test_postgres_limiter_at_limit_returns_retry_delay_without_insert():
    oldest_at = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
    session = FakeSession([
        FakeResult(),
        FakeResult(),
        FakeResult(row={"request_count": 20, "oldest_at": oldest_at}),
        FakeResult(scalar=23),
    ])
    limiter = PostgresSlidingWindowRateLimiter(session, limit=20, window_seconds=60)

    retry_after = await limiter.check("session:visitor-a:ip:192.0.2.2")

    assert retry_after == 23
    assert session.transaction_count == 1
    assert len(session.calls) == 4
    retry_sql, retry_params = session.calls[3]
    assert "oldest_at" in retry_sql
    assert retry_params == {"oldest_at": oldest_at, "window_seconds": 60}
    assert all("INSERT INTO chat_rate_limit_events" not in sql for sql, _ in session.calls)


@pytest.mark.asyncio
async def test_postgres_limiter_isolates_visitors_by_key_hash():
    session = FakeSession([
        FakeResult(), FakeResult(), FakeResult(row={"request_count": 0, "oldest_at": None}), FakeResult(),
        FakeResult(), FakeResult(), FakeResult(row={"request_count": 0, "oldest_at": None}), FakeResult(),
    ])
    limiter = PostgresSlidingWindowRateLimiter(session, limit=20, window_seconds=60)
    visitor_a = "session:visitor-a:ip:192.0.2.3"
    visitor_b = "session:visitor-b:ip:192.0.2.3"

    assert await limiter.check(visitor_a) is None
    assert await limiter.check(visitor_b) is None

    first_hash = sha256(visitor_a.encode()).hexdigest()
    second_hash = sha256(visitor_b.encode()).hexdigest()
    assert first_hash != second_hash
    assert session.calls[0][1] == {"visitor_key_hash": first_hash}
    assert session.calls[4][1] == {"visitor_key_hash": second_hash}
    assert session.transaction_count == 2
