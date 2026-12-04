"""Approved-content retrieval with visibility and language boundaries."""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from sqlalchemy import text

from app.contracts.retrieval import Environment, EvidenceItem, RetrievalResult


class RetrievalEngine:
    """Retrieve only indexable evidence; storage adapters supply candidate chunks."""

    def __init__(self, evidence: Iterable[EvidenceItem] = ()) -> None:
        self._evidence = tuple(evidence)

    _CROSS_LOCALE_ALIASES = {"خوفو": "khufu", "khufu": "خوفو"}

    @staticmethod
    def _is_indexable(status: str, environment: Environment) -> bool:
        return status == "public_approved" or (
            environment == "demo" and status == "demo_approved"
        )

    @staticmethod
    def _query_terms(query: str) -> set[str]:
        return {term for term in re.findall(r"[^\W_]+", query.casefold()) if len(term) > 1}

    def _matching(
        self,
        *,
        query: str,
        locale: str,
        environment: Environment,
        museum_scope: str,
        era_id: str | None,
    ) -> list[EvidenceItem]:
        terms = self._query_terms(query)
        candidates = [
            item
            for item in self._evidence
            if item.locale == locale
            and item.museum_scope == museum_scope
            and (era_id is None or item.era_id == era_id)
            and self._is_indexable(item.approval_status, environment)
        ]
        if terms:
            candidates = [
                item for item in candidates if terms & self._query_terms(item.excerpt)
            ]
        return sorted(candidates, key=lambda item: item.similarity, reverse=True)

    async def retrieve(
        self,
        query: str,
        *,
        locale: str,
        environment: Environment,
        museum_scope: str = "gem",
        era_id: str | None = None,
        top_k: int = 5,
    ) -> RetrievalResult:
        """Use requested locale first, then the other locale only when needed."""
        matches = self._matching(
            query=query,
            locale=locale,
            environment=environment,
            museum_scope=museum_scope,
            era_id=era_id,
        )
        other_locale = False
        if not matches:
            other_locale = True
            fallback_locale = "ar" if locale == "en" else "en"
            query_terms = self._query_terms(query)
            aliases = {self._CROSS_LOCALE_ALIASES[term] for term in query_terms if term in self._CROSS_LOCALE_ALIASES}
            fallback_query = f"{query} {' '.join(aliases)}"
            matches = self._matching(
                query=fallback_query,
                locale=fallback_locale,
                environment=environment,
                museum_scope=museum_scope,
                era_id=era_id,
            )

        per_record: defaultdict[str, int] = defaultdict(int)
        kept: list[EvidenceItem] = []
        for item in matches:
            if per_record[item.content_id] >= 2:
                continue
            kept.append(item)
            per_record[item.content_id] += 1
            if len(kept) == top_k:
                break
        return RetrievalResult(evidence=tuple(kept), other_locale=other_locale and bool(kept))

    async def retrieve_for_place(
        self, place_id: str, *, locale: str, environment: Environment, top_k: int = 2
    ) -> RetrievalResult:
        """Retrieve approved content explicitly bound to one authored place."""
        matches = [
            item for item in self._evidence
            if (item.place_id == place_id or (item.place_id is None and item.content_id == place_id))
            and item.locale == locale
            and self._is_indexable(item.approval_status, environment)
        ]
        return RetrievalResult(evidence=tuple(matches[:top_k]))


class PostgresRetrievalEngine:
    """Retrieve reviewed chunks from the database's ``indexable_chunks`` view."""

    def __init__(self, session: Any) -> None:
        self._session = session

    async def _matching(
        self,
        *,
        query: str,
        locale: str,
        environment: Environment,
        museum_scope: str,
        era_id: str | None,
    ) -> list[EvidenceItem]:
        terms = RetrievalEngine._query_terms(query)
        result = await self._session.execute(
            text(
                """
                SELECT ic.content_id::text AS content_id,
                       ic.id::text AS chunk_id,
                       ic.source_id::text AS source_id,
                       s.title AS source_title,
                       COALESCE(s.url, '') AS source_url,
                       ic.locale::text AS locale,
                       ic.chunk_text AS excerpt,
                       ic.approval_status::text AS approval_status,
                       ic.museum_scope,
                       e.slug AS era_id
                FROM indexable_chunks ic
                JOIN sources s ON s.id = ic.source_id
                LEFT JOIN eras e ON e.id = ic.era_id
                WHERE ic.locale = :locale
                  AND ic.museum_scope = :museum_scope
                  AND (:era_id IS NULL OR e.slug = :era_id OR ic.era_id::text = :era_id)
                  AND (:environment = 'demo' OR ic.approval_status = 'public_approved')
                  AND (:environment = 'public' OR ic.approval_status IN ('public_approved', 'demo_approved'))
                ORDER BY ic.chunk_index ASC
                """
            ),
            {
                "locale": locale,
                "museum_scope": museum_scope,
                "era_id": era_id,
                "environment": environment,
            },
        )
        rows = result.mappings().all()
        candidates = [EvidenceItem(**dict(row)) for row in rows]
        if terms:
            candidates = [item for item in candidates if terms & RetrievalEngine._query_terms(item.excerpt)]
        return candidates

    async def retrieve(
        self,
        query: str,
        *,
        locale: str,
        environment: Environment,
        museum_scope: str = "gem",
        era_id: str | None = None,
        top_k: int = 5,
    ) -> RetrievalResult:
        matches = await self._matching(
            query=query, locale=locale, environment=environment, museum_scope=museum_scope, era_id=era_id
        )
        other_locale = False
        if not matches:
            fallback_locale = "ar" if locale == "en" else "en"
            query_terms = RetrievalEngine._query_terms(query)
            aliases = {RetrievalEngine._CROSS_LOCALE_ALIASES[term] for term in query_terms if term in RetrievalEngine._CROSS_LOCALE_ALIASES}
            matches = await self._matching(
                query=f"{query} {' '.join(aliases)}", locale=fallback_locale,
                environment=environment, museum_scope=museum_scope, era_id=era_id,
            )
            other_locale = bool(matches)
        per_record: defaultdict[str, int] = defaultdict(int)
        kept: list[EvidenceItem] = []
        for item in matches:
            if per_record[item.content_id] >= 2:
                continue
            kept.append(item)
            per_record[item.content_id] += 1
            if len(kept) >= top_k:
                break
        return RetrievalResult(evidence=tuple(kept), other_locale=other_locale and bool(kept))

    async def retrieve_for_place(
        self, place_id: str, *, locale: str, environment: Environment, top_k: int = 2
    ) -> RetrievalResult:
        """Retrieve reviewed chunks only from content whose ``ref_place_id`` matches."""
        result = await self._session.execute(
            text(
                """
                SELECT ic.content_id::text AS content_id, ic.id::text AS chunk_id,
                       ic.source_id::text AS source_id, s.title AS source_title,
                       COALESCE(s.url, '') AS source_url, ic.locale::text AS locale,
                       ic.chunk_text AS excerpt, ic.approval_status::text AS approval_status,
                       ic.museum_scope, ac.ref_place_id::text AS place_id, e.slug AS era_id
                FROM indexable_chunks ic
                JOIN approved_content ac ON ac.id = ic.content_id
                JOIN sources s ON s.id = ic.source_id
                LEFT JOIN eras e ON e.id = ic.era_id
                WHERE ac.ref_place_id::text = :place_id
                  AND ic.locale::text = :locale
                  AND (:environment = 'demo' OR ic.approval_status = 'public_approved')
                  AND (:environment = 'public' OR ic.approval_status IN ('public_approved', 'demo_approved'))
                ORDER BY ic.chunk_index ASC
                LIMIT :top_k
                """
            ),
            {"place_id": place_id, "locale": locale, "environment": environment, "top_k": top_k},
        )
        return RetrievalResult(evidence=tuple(EvidenceItem(**dict(row)) for row in result.mappings().all()))
