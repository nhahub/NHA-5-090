"""UC-05 structured request traces exclude sensitive content."""
import json
import logging
from uuid import UUID

from app.logging import logger


def _trace_payload(caplog) -> dict[str, object]:
    record = next(record for record in caplog.records if record.name == "gem" and "chat_trace" in record.message)
    return json.loads(record.message.removeprefix("chat_trace "))


def test_chat_trace_has_required_metadata_but_not_message_or_answer(client, caplog):
    message = "Tell me about Khufu. private-note=never-log-this"
    caplog.set_level(logging.INFO, logger="gem")

    response = client.post(
        "/api/v1/chat",
        json={"request_id": "12121212-1212-4212-8212-121212121212", "locale": "en", "message": message},
    )

    assert response.status_code == 200
    payload = _trace_payload(caplog)
    assert {key: value for key, value in payload.items() if key != "trace_id"} == {
        "error_code": None,
        "guard_decision": "allow",
        "guard_reason_code": "supported",
        "input_kind": "text",
        "message_length": len(message),
        "plan": [{"specialist": "era_historian", "status": "ok"}],
        "request_id": "12121212-1212-4212-8212-121212121212",
        "status": "ok",
    }
    assert UUID(payload["trace_id"]) != UUID("12121212-1212-4212-8212-121212121212")
    assert response.json()["trace_id"] == payload["trace_id"]
    assert message not in caplog.text
    assert "King Khufu" not in caplog.text
    assert "never-log-this" not in caplog.text


def test_provider_error_trace_keeps_only_generic_error_code(client, monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="gem")
    monkeypatch.setattr("app.api.chat.provider_is_available", lambda *_: False)
    monkeypatch.setattr("app.api.chat.settings.llm_generation_enabled", True)

    response = client.post(
        "/api/v1/chat",
        json={"request_id": "13131313-1313-4313-8313-131313131313", "locale": "en", "message": "Tell me about Nefertiti."},
    )

    assert response.status_code == 503
    payload = _trace_payload(caplog)
    assert payload["error_code"] == "service_unavailable"
    assert payload["guard_decision"] is None
    assert "Nefertiti" not in caplog.text


def test_provider_failure_event_logs_only_safe_fields(caplog):
    from app.logging import ProviderFailureEvent, write_provider_failure

    caplog.set_level(logging.WARNING, logger="gem")
    write_provider_failure(ProviderFailureEvent(
        request_id="req-safe", trace_id="trace-safe", provider="sovereign", error_code="provider_error"
    ))

    payload = json.loads(next(record.message for record in caplog.records if "provider_failure" in record.message).removeprefix("provider_failure "))
    assert payload == {
        "error_code": "provider_error", "provider": "sovereign",
        "request_id": "req-safe", "trace_id": "trace-safe",
    }
