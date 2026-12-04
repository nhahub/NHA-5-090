"""Short-window request limiting for the public chat boundary."""
from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class SlidingWindowRateLimiter:
    """Allow a fixed number of requests per caller within a rolling window."""

    def __init__(
        self, *, limit: int, window_seconds: int, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._limit = limit
        self._window = timedelta(seconds=window_seconds)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._requests: defaultdict[str, deque[datetime]] = defaultdict(deque)

    def check(self, key: str) -> int | None:
        """Record an allowed request, or return seconds until the next slot opens."""
        now = self._clock()
        requests = self._requests[key]
        threshold = now - self._window
        while requests and requests[0] <= threshold:
            requests.popleft()
        if len(requests) < self._limit:
            requests.append(now)
            return None
        return max(1, int((requests[0] + self._window - now).total_seconds()))

    def clear(self) -> None:
        """Clear state for isolated tests and application shutdown hooks."""
        self._requests.clear()


class AsyncInMemoryRateLimiter:
    """Async adapter for the in-memory limiter used by isolated API tests."""

    def __init__(self, limiter: SlidingWindowRateLimiter) -> None:
        self._limiter = limiter

    async def check(self, key: str) -> int | None:
        return self._limiter.check(key)


class PostgresSlidingWindowRateLimiter:
    """Atomic shared sliding-window limiter backed by hashed visitor keys."""

    def __init__(
        self,
        session: "AsyncSession | Any",
        *,
        limit: int,
        window_seconds: int,
    ) -> None:
        self._session = session
        self._limit = limit
        self._window_seconds = window_seconds

    @staticmethod
    def _key_hash(key: str) -> str:
        """Avoid storing visitor session IDs or IP addresses in the database."""
        return sha256(key.encode("utf-8")).hexdigest()

    async def check(self, key: str) -> int | None:
        """Record an allowed request, or return seconds until the next slot opens."""
        key_hash = self._key_hash(key)
        async with self._session.begin():
            await self._session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:visitor_key_hash, 0))"),
                {"visitor_key_hash": key_hash},
            )
            await self._session.execute(
                text(
                    "DELETE FROM chat_rate_limit_events "
                    "WHERE occurred_at <= now() - (:window_seconds * interval '1 second')"
                ),
                {"window_seconds": self._window_seconds},
            )
            result = await self._session.execute(
                text(
                    "SELECT count(*) AS request_count, min(occurred_at) AS oldest_at "
                    "FROM chat_rate_limit_events WHERE visitor_key_hash = :visitor_key_hash"
                ),
                {"visitor_key_hash": key_hash},
            )
            row = result.mappings().one()
            if int(row["request_count"]) < self._limit:
                await self._session.execute(
                    text(
                        "INSERT INTO chat_rate_limit_events (visitor_key_hash) "
                        "VALUES (:visitor_key_hash)"
                    ),
                    {"visitor_key_hash": key_hash},
                )
                return None

            retry_result = await self._session.execute(
                text(
                    "SELECT GREATEST(1, CEIL(EXTRACT(EPOCH FROM ("
                    ":oldest_at + (:window_seconds * interval '1 second') - now()"
                    "))))::integer"
                ),
                {"oldest_at": row["oldest_at"], "window_seconds": self._window_seconds},
            )
            return int(retry_result.scalar_one())
