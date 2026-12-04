"""Static approved-content responses used when the model provider is unavailable."""
from __future__ import annotations

from app.concierge import Concierge
from app.contracts.retrieval import Environment


class FallbackHandler:
    """Serve only approved static Concierge content; never call a model."""

    def __init__(self, concierge: Concierge) -> None:
        self._concierge = concierge

    async def history_fallback(
        self, query: str, *, locale: str, environment: Environment
    ):
        """Reuse the deterministic evidence path for a provider-outage fallback."""
        return await self._concierge.process_request(query, locale=locale, environment=environment)
