"""UC-05 idempotency rules independent of web-server timing."""
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.idempotency import IdempotencyState, InMemoryIdempotencyStore, StoredResponse


REQUEST_ID = UUID("3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90")


def test_same_id_while_running_is_not_reserved_twice():
    store = InMemoryIdempotencyStore(window_seconds=600)

    assert store.reserve(REQUEST_ID, "Tell me about Khufu.")[0] is IdempotencyState.STARTED
    assert store.reserve(REQUEST_ID, "Tell me about Khufu.")[0] is IdempotencyState.IN_PROGRESS


def test_same_id_after_completion_replays_the_first_response():
    store = InMemoryIdempotencyStore(window_seconds=600)
    response = StoredResponse(status_code=200, content={"status": "ok"})

    store.reserve(REQUEST_ID, "Tell me about Khufu.")
    store.complete(REQUEST_ID, response)
    state, replay = store.reserve(REQUEST_ID, "Tell me about Khufu.")

    assert state is IdempotencyState.COMPLETED
    assert replay == response


def test_same_id_with_another_message_is_refused():
    store = InMemoryIdempotencyStore(window_seconds=600)

    store.reserve(REQUEST_ID, "Tell me about Khufu.")

    assert store.reserve(REQUEST_ID, "Tell me about Cleopatra.")[0] is IdempotencyState.REUSED


def test_expired_request_id_can_be_used_again():
    now = datetime(2026, 12, 2, tzinfo=UTC)
    store = InMemoryIdempotencyStore(window_seconds=600, clock=lambda: now)

    store.reserve(REQUEST_ID, "Tell me about Khufu.")
    now += timedelta(minutes=10)

    assert store.reserve(REQUEST_ID, "Tell me about Cleopatra.")[0] is IdempotencyState.STARTED
