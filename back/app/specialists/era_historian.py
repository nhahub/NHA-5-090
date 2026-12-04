"""Era Historian retrieval boundary."""
from __future__ import annotations

from dataclasses import dataclass

from app.contracts.retrieval import Environment, RetrievalResult
from app.retrieval import RetrievalEngine


@dataclass(frozen=True)
class HistoryRequest:
    """The Concierge's read-only request to the Era Historian."""

    query: str
    locale: str
    environment: Environment
    museum_scope: str = "gem"
    era_id: str | None = None


class EraHistorian:
    """Return approved evidence only; drafting is a later specialist stage."""

    def __init__(self, retrieval: RetrievalEngine) -> None:
        self._retrieval = retrieval

    async def retrieve_evidence(self, request: HistoryRequest) -> RetrievalResult:
        """Retrieve approved, scoped evidence without calling another specialist."""
        return await self._retrieval.retrieve(
            request.query,
            locale=request.locale,
            environment=request.environment,
            museum_scope=request.museum_scope,
            era_id=request.era_id,
        )
