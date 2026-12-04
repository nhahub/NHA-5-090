"""UC-05 public request validation contract tests."""
from uuid import UUID

from app.config import settings


REQUEST_ID = "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90"


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "request_id": REQUEST_ID,
        "locale": "en",
        "message": "Tell me about Khufu.",
    }
    payload.update(overrides)
    return payload


def test_empty_message_returns_contract_error(client):
    response = client.post("/api/v1/chat", json=_payload(message="   "))

    assert response.status_code == 422
    payload = response.json()
    assert payload["request_id"] == REQUEST_ID
    assert payload["error"] == {"code": "invalid_input", "message": "Message must not be empty."}
    assert UUID(payload["trace_id"]) != UUID(REQUEST_ID)


def test_message_over_configured_limit_returns_contract_error(client):
    response = client.post(
        "/api/v1/chat",
        json=_payload(message="x" * (settings.max_chat_message_length + 1)),
    )

    assert response.status_code == 422
    assert response.json()["request_id"] == REQUEST_ID
    assert response.json()["error"]["code"] == "message_too_long"
    assert UUID(response.json()["trace_id"]) != UUID(REQUEST_ID)


def test_unsupported_locale_is_rejected_by_the_contract(client):
    response = client.post("/api/v1/chat", json=_payload(locale="fr"))

    assert response.status_code == 422
    payload = response.json()
    assert payload["request_id"] == REQUEST_ID
    assert payload["error"]["code"] == "invalid_input"
    assert UUID(payload["trace_id"]) != UUID(REQUEST_ID)
