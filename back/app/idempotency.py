"""Short-lived idempotency handling for public chat requests."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from hashlib import sha256
import json
from typing import TYPE_CHECKING, Any, Callable
from uuid import UUID

from sqlalchemy import text
if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class IdempotencyState(StrEnum):
    """Result of attempting to reserve a request ID."""

    STARTED = "started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    REUSED = "reused"


@dataclass(frozen=True)
class StoredResponse:
    """A response available for safe replay during the idempotency window."""

    status_code: int
    content: dict[str, object]


@dataclass
class _Entry:
    message_hash: str
    expires_at: datetime
    response: StoredResponse | None = None


class InMemoryIdempotencyStore:
    """Temporary adapter for the schema's ``idempotency_keys`` table.

    The service boundary depends on this small interface so it can later be
    replaced with a transaction-safe PostgreSQL implementation.
    """

    def __init__(
        self,
        *,
        window_seconds: int,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._window = timedelta(seconds=window_seconds)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._entries: dict[UUID, _Entry] = {}

    @staticmethod
    def message_hash(message: str) -> str:
        """Return the stored privacy-preserving identity of a message."""
        return sha256(message.encode("utf-8")).hexdigest()

    def reserve(self, request_id: UUID, message: str) -> tuple[IdempotencyState, StoredResponse | None]:
        """Reserve an ID, reject reuse, or return a completed cached response."""
        now = self._clock()
        entry = self._entries.get(request_id)
        if entry is not None and entry.expires_at <= now:
            del self._entries[request_id]
            entry = None

        digest = self.message_hash(message)
        if entry is None:
            self._entries[request_id] = _Entry(
                message_hash=digest,
                expires_at=now + self._window,
            )
            return IdempotencyState.STARTED, None
        if entry.message_hash != digest:
            return IdempotencyState.REUSED, None
        if entry.response is None:
            return IdempotencyState.IN_PROGRESS, None
        return IdempotencyState.COMPLETED, deepcopy(entry.response)

    def complete(self, request_id: UUID, response: StoredResponse) -> None:
        """Store exactly the first completed response for replay."""
        entry = self._entries.get(request_id)
        if entry is None:
            raise KeyError("request ID was not reserved")
        entry.response = deepcopy(response)


class AsyncInMemoryIdempotencyStore:
    """Async test adapter that preserves the synchronous unit-test store."""

    def __init__(self, *, window_seconds: int) -> None:
        self._store = InMemoryIdempotencyStore(window_seconds=window_seconds)

    async def reserve(self, request_id: UUID, message: str) -> tuple[IdempotencyState, StoredResponse | None]:
        return self._store.reserve(request_id, message)

    async def complete(self, request_id: UUID, response: StoredResponse) -> None:
        self._store.complete(request_id, response)


class PostgresIdempotencyStore:
    """Transaction-safe implementation backed by ``idempotency_keys``.

    A row with ``response IS NULL`` represents the first request in progress;
    its message hash is enough to detect a reused ID without retaining text.
    """

    def __init__(self, session: "AsyncSession | Any", *, window_seconds: int) -> None:
        self._session = session
        self._window_seconds = window_seconds

    @staticmethod
    def _message_hash(message: str) -> str:
        return InMemoryIdempotencyStore.message_hash(message)

    async def reserve(self, request_id: UUID, message: str) -> tuple[IdempotencyState, StoredResponse | None]:
        digest = self._message_hash(message)
        async with self._session.begin():
            await self._session.execute(
                text("DELETE FROM idempotency_keys WHERE request_id = :request_id AND expires_at <= now()"),
                {"request_id": request_id},
            )
            inserted = await self._session.execute(
                text(
                    """
                    INSERT INTO idempotency_keys (request_id, message_hash, expires_at)
                    VALUES (:request_id, :message_hash, now() + (:window_seconds * interval '1 second'))
                    ON CONFLICT (request_id) DO NOTHING
                    RETURNING request_id
                    """
                ),
                {"request_id": request_id, "message_hash": digest, "window_seconds": self._window_seconds},
            )
            if inserted.scalar_one_or_none() is not None:
                return IdempotencyState.STARTED, None

            row = (
                await self._session.execute(
                    text(
                        "SELECT message_hash, response FROM idempotency_keys "
                        "WHERE request_id = :request_id FOR UPDATE"
                    ),
                    {"request_id": request_id},
                )
            ).mappings().one()
            if row["message_hash"] != digest:
                return IdempotencyState.REUSED, None
            if row["response"] is None:
                return IdempotencyState.IN_PROGRESS, None
            payload = row["response"]
            if isinstance(payload, str):
                payload = json.loads(payload)
            return IdempotencyState.COMPLETED, StoredResponse(
                status_code=int(payload["status_code"]), content=payload["content"]
            )

    async def complete(self, request_id: UUID, response: StoredResponse) -> None:
        payload = json.dumps({"status_code": response.status_code, "content": response.content})
        async with self._session.begin():
            updated = await self._session.execute(
                text(
                    """
                    UPDATE idempotency_keys
                    SET response = CAST(:response AS jsonb)
                    WHERE request_id = :request_id AND response IS NULL AND expires_at > now()
                    """
                ),
                {"request_id": request_id, "response": payload},
            )
            if updated.rowcount != 1:
                raise KeyError("request ID was not reserved or is no longer in progress")
