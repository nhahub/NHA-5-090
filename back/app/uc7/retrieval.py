"""Adapter: UC-7 corpus search behind the backend's ``RetrievalEngine`` interface.

``CharacterGuide`` only needs ``retrieve(query, locale=, environment=, museum_scope=, era_id=, top_k=)``.
This class answers it from the UC-7 corpus (Arabic-aware keyword search, plus pgvector/e5 hybrid when a vector store is given)
and returns ``EvidenceItem`` objects, so the existing Guard provenance check, citations and API contract are unchanged.
The ``excerpt`` is the record's approved in-character line (``voice``), which is what UC-7 served.
"""
from __future__ import annotations

import asyncio
from typing import Any

from app.contracts.retrieval import Environment, EvidenceItem, RetrievalResult
from app.uc7 import corpus

# CharacterGuide passes the era, not the character; each era maps to exactly one character in this build.
ERA_TO_CHARACTER = {"old-kingdom": "khufu", "early-new-kingdom": "ahmose-i", "ptolemaic-period": "cleopatra-vii"}
CHARACTER_TO_ERA = {v: k for k, v in ERA_TO_CHARACTER.items()}
STATUS_MAP = {"Draft": "draft", "Demo Approved": "demo_approved", "Public Approved": "public_approved"}
MAX_TOP_K = 3      # the value the UC-7 retrieval numbers were measured with


class UC7RetrievalEngine:
    def __init__(self, records: list[dict], sources: dict, vstore: Any = None, *, dev_index_drafts: bool = False,
                 min_sim: float | None = None) -> None:
        self._records, self._sources, self._vstore = records, sources, vstore
        self._dev_index_drafts, self._min_sim = dev_index_drafts, min_sim

    @property
    def has_vector_store(self) -> bool:
        return self._vstore is not None

    def _search(self, query: str, character_id: str, locale: str, environment: str, top_k: int) -> list[dict]:
        pool = corpus.indexable(self._records, environment, self._dev_index_drafts)     # status rule: Draft never in public
        if self._vstore is not None:
            return corpus.hybrid_search(query, pool, character_id, locale, self._vstore, top_k=top_k, min_sim=self._min_sim)
        return corpus.search(query, pool, character_id, locale, top_k=top_k)

    def _evidence(self, r: dict) -> EvidenceItem:
        src = self._sources[r["source_id"]]
        return EvidenceItem(
            content_id=r["content_id"], chunk_id=r["chunk_id"], source_id=r["source_id"],
            source_title=src["title"], source_url=src["url"], locale=r["locale"],
            source_locale="en",                                   # citation titles are still the English source titles
            excerpt=r["voice"], approval_status=STATUS_MAP[r["status"]], museum_scope="gem",
            era_id=CHARACTER_TO_ERA[r["character_id"]],
        )

    async def retrieve(self, query: str, *, locale: str, environment: Environment, museum_scope: str = "gem",
                       era_id: str | None = None, top_k: int = 5) -> RetrievalResult:
        character_id = ERA_TO_CHARACTER.get(era_id or "")
        if character_id is None or museum_scope != "gem" or locale not in ("ar", "en"):
            return RetrievalResult()
        rows = await asyncio.to_thread(self._search, query, character_id, locale, environment, min(top_k, MAX_TOP_K))
        return RetrievalResult(evidence=tuple(self._evidence(r) for r in rows))        # vector search is blocking I/O -> thread

    async def retrieve_for_place(self, place_id: str, *, locale: str, environment: Environment, top_k: int = 2) -> RetrievalResult:
        return RetrievalResult()                                  # UC-7 content is not place-bound
