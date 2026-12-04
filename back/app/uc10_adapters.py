"""Adapters connecting real GEM components to CompoundConcierge (UC-10)."""
from __future__ import annotations

import logging
import re
from typing import Any

from app.contracts.retrieval import Environment, EvidenceItem
from app.guard import Guard
from app.llm import LLMClient, LLMNotConfiguredError
from app.seed_content import approved_seed_evidence
from app.specialists.era_historian import EraHistorian, HistoryRequest
from app.specialists.map_explorer import MapExplorer
from app.translation import MachineTranslator
from app.uc10_concierge import (
    ERROR,
    NOT_FOUND,
    OK,
    Claim,
    ProviderError,
    Question,
    SpecialistReply,
)


logger = logging.getLogger("gem.uc10")


def _history_query(text: str) -> str:
    """Strip trailing location clause from a compound question for EraHistorian."""
    lowered = text.casefold()
    for marker in (" and where is ", " where is ", " وأين ", " أين "):
        if marker in lowered:
            return text[: lowered.index(marker)].strip(" ?,.") or text
    return text


class EraHistorianAdapter:
    """Wraps real EraHistorian for CompoundConcierge."""

    def __init__(
        self,
        historian: EraHistorian,
        *,
        locale: str,
        environment: Environment,
        museum_scope: str = "gem",
        trace_id: str = "uc10",
    ) -> None:
        self._historian = historian
        self._locale = locale
        self._environment = environment
        self._museum_scope = museum_scope
        self._trace_id = trace_id
        self._translator = MachineTranslator()
        self.gateway: Any = None
        self.citation_map: dict[str, dict[str, str]] = {}

    async def handle(self, question: Question) -> SpecialistReply:
        try:
            result = await self._historian.retrieve_evidence(
                HistoryRequest(
                    query=_history_query(question.text),
                    locale=self._locale,
                    environment=self._environment,
                    museum_scope=self._museum_scope,
                )
            )
        except Exception:
            logger.warning(
                "uc10_specialist_error specialist=era_historian locale=%s trace_id=%s",
                self._locale,
                self._trace_id,
            )
            return SpecialistReply(ERROR)
        if not result.evidence:
            return SpecialistReply(NOT_FOUND)
        claims: list[Claim] = []
        for idx, item in enumerate(result.evidence, start=1):
            cid = f"h{idx}"
            self.citation_map[cid] = {
                "citation_id": cid,
                "title": item.source_title,
                "source_url": item.source_url,
                "locale": item.locale,
            }
            text = item.excerpt
            if self._locale == "ar" and item.locale != "ar":
                translated = self._translator.translate(item.excerpt, target_locale="ar")
                if translated is not None:
                    text = translated
                else:
                    text = f"{item.excerpt} (المصدر باللغة الإنجليزية)"
            claims.append(Claim(text=text, citation=cid, kind="history", supported=True))
        return SpecialistReply(OK, claims)


class MapExplorerAdapter:
    """Wraps real MapExplorer for CompoundConcierge."""

    def __init__(
        self,
        map_explorer: MapExplorer,
        *,
        locale: str,
        environment: Environment,
        trace_id: str = "uc10",
    ) -> None:
        self._map_explorer = map_explorer
        self._locale = locale
        self._environment = environment
        self._trace_id = trace_id
        self.gateway: Any = None
        self.citation_map: dict[str, dict[str, str]] = {}
        self.ambiguous_candidates: tuple[Any, ...] = ()

    async def handle(self, question: Question) -> SpecialistReply:
        place_query = question.artefact or question.text
        try:
            result = await self._map_explorer.find_place(
                place_query, locale=self._locale, environment=self._environment
            )
        except Exception:
            logger.warning(
                "uc10_specialist_error specialist=map_explorer locale=%s trace_id=%s",
                self._locale,
                self._trace_id,
            )
            return SpecialistReply(ERROR)
        if result.status == "ambiguous":
            self.ambiguous_candidates = result.candidates
            return SpecialistReply(NOT_FOUND)
        if result.status == "not_found" or result.place is None or result.place.location_status == "unavailable":
            return SpecialistReply(NOT_FOUND)
        cid = "m1"
        if result.source_title and result.source_url and result.source_locale:
            self.citation_map[cid] = {
                "citation_id": cid,
                "title": result.source_title,
                "source_url": result.source_url,
                "locale": result.source_locale,
            }
        else:
            self.citation_map[cid] = {
                "citation_id": cid,
                "title": result.place.name,
                "source_url": f"place:{result.place.place_id}",
                "locale": self._locale,
            }
        place = result.place
        if place.area_name and place.room_code:
            where = f"in the {place.area_name}, room {place.room_code}"
        elif place.area_name:
            where = f"in the {place.area_name}"
        else:
            where = f"in room {place.room_code}"
        text = f"{place.name} is {where}."
        if result.nearby:
            nearby_names = ", ".join(n.name for n in result.nearby)
            text += f" Nearby approved places: {nearby_names}."
        return SpecialistReply(OK, [Claim(text=text, citation=cid, kind="location", supported=True)])


class GuardAdapter:
    """Wraps real Guard.check_output_safety for CompoundConcierge."""

    def check(self, answer: str, completeness: str, qualified: bool) -> str:
        safety = Guard.check_output_safety(answer)
        if safety.decision != "allow":
            return "block"
        if completeness == "partial" or qualified:
            return "qualify"
        return "allow"


class LLMCompositionAdapter:
    """Wraps real LLMClient for CompoundConcierge; maps errors to ProviderError."""

    def __init__(self, llm_client: LLMClient, *, generation_enabled: bool) -> None:
        self._llm_client = llm_client
        self._generation_enabled = generation_enabled

    async def compose(self, claims: list[Claim]) -> str:
        if not claims:
            return ""
        history_parts = [c.text for c in claims if c.kind == "history"]
        location_parts = [c.text for c in claims if c.kind != "history"]
        sections = [p for p in (" ".join(history_parts), " ".join(location_parts)) if p]
        joined = "\n\n".join(sections)
        if not self._generation_enabled:
            return joined
        if not self._llm_client.is_configured:
            raise ProviderError("provider_unavailable")
        try:
            result = await self._llm_client.generate(
                prompt=joined,
                system_prompt="Compose a concise, factual answer using only the provided approved claims.",
            )
            content = result.get("content", "").strip()
            return content or joined
        except (LLMNotConfiguredError, Exception) as exc:
            raise ProviderError("provider_unavailable") from exc


class FallbackAdapter(dict[str, list[Claim]]):
    """Provides approved static fallback content from seed evidence."""

    def __init__(
        self,
        evidence: tuple[EvidenceItem, ...] | None = None,
        *,
        locale: str = "en",
        query_text: str = "",
    ) -> None:
        super().__init__()
        self._evidence = evidence if evidence is not None else approved_seed_evidence()
        self._locale = locale
        self._query_text = query_text
        self.citation_map: dict[str, dict[str, str]] = {}

    def get(self, key: str | None, default: Any = None) -> list[Claim] | None:
        search_text = f"{key or ''} {self._query_text}".strip()
        if not search_text:
            return default
        tokens = [t for t in re.findall(r"[^\W_]+", search_text.casefold()) if len(t) >= 3]
        if not tokens:
            return default
        matched = [
            item
            for item in self._evidence
            if item.locale == self._locale
            and any(t in item.excerpt.casefold() or t in item.source_title.casefold() for t in tokens)
        ]
        if not matched:
            return default
        claims: list[Claim] = []
        for idx, item in enumerate(matched, start=1):
            cid = f"f{idx}"
            self.citation_map[cid] = {
                "citation_id": cid,
                "title": item.source_title,
                "source_url": item.source_url,
                "locale": item.locale,
            }
            claims.append(Claim(text=item.excerpt, citation=cid, kind="history", supported=True))
        return claims
