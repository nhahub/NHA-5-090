"""PostgreSQL idempotency adapter SQL contract tests."""
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.idempotency import IdempotencyState, PostgresIdempotencyStore, StoredResponse


REQUEST_ID = UUID("3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90")


def _session(*results: object) -> AsyncMock:
    session = AsyncMock()
    transaction = MagicMock()
    transaction.__aenter__ = AsyncMock(return_value=None)
    transaction.__aexit__ = AsyncMock(return_value=None)
    session.begin = MagicMock(return_value=transaction)
    session.execute = AsyncMock(side_effect=results)
    return session


@pytest.mark.asyncio
async def test_reserve_inserts_hash_and_expiry_for_a_new_request():
    delete_result = MagicMock()
    insert_result = MagicMock()
    insert_result.scalar_one_or_none.return_value = REQUEST_ID
    session = _session(delete_result, insert_result)

    state, cached = await PostgresIdempotencyStore(session, window_seconds=600).reserve(REQUEST_ID, "Khufu")

    assert state is IdempotencyState.STARTED
    assert cached is None
    insert_sql = str(session.execute.await_args_list[1].args[0])
    assert "INSERT INTO idempotency_keys" in insert_sql
    assert "interval '1 second'" in insert_sql


@pytest.mark.asyncio
async def test_completed_row_replays_json_response_without_message_text():
    delete_result = MagicMock()
    insert_result = MagicMock()
    insert_result.scalar_one_or_none.return_value = None
    select_result = MagicMock()
    select_result.mappings.return_value.one.return_value = {
        "message_hash": PostgresIdempotencyStore._message_hash("Khufu"),
        "response": {"status_code": 200, "content": {"status": "ok"}},
    }
    session = _session(delete_result, insert_result, select_result)

    state, cached = await PostgresIdempotencyStore(session, window_seconds=600).reserve(REQUEST_ID, "Khufu")

    assert state is IdempotencyState.COMPLETED
    assert cached == StoredResponse(status_code=200, content={"status": "ok"})


@pytest.mark.asyncio
async def test_complete_serializes_only_the_public_response_cache():
    update_result = MagicMock(rowcount=1)
    session = _session(update_result)

    await PostgresIdempotencyStore(session, window_seconds=600).complete(
        REQUEST_ID, StoredResponse(status_code=200, content={"status": "ok"})
    )

    update_sql = str(session.execute.await_args.args[0])
    assert "UPDATE idempotency_keys" in update_sql
    assert "response IS NULL" in update_sql
