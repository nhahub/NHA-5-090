"""Evidence-backed Character Guide paths for the currently approved characters."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import re
from typing import Literal

from app.composition import ComposedHistoryAnswer, compose_history_answer
from app.contracts.retrieval import Environment, EvidenceItem
from app.retrieval import RetrievalEngine


@dataclass(frozen=True)
class CharacterGuideResponse:
    """Read-only character response; evidence and factual claims remain separate."""

    character_id: str
    status: Literal["ok", "not_found", "out_of_era"]
    evidence: tuple[EvidenceItem, ...] = ()
    answer: ComposedHistoryAnswer | None = None


class CharacterGuide:
    """Answer approved in-era character questions from their own evidence only."""

    def __init__(
        self,
        retrieval: RetrievalEngine | None = None,
        *,
        extra_out_of_era: Callable[[str, str], bool] | None = None,
    ) -> None:
        self._retrieval = retrieval or RetrievalEngine()
        # Optional extra era check (query, character_id) -> bool, e.g. the UC-7 Arabic and later-figure rules.
        self._extra_out_of_era = extra_out_of_era

    _MODERN_OUT_OF_ERA_MARKERS = (
        "iphone", "phone", "football", "football match", "internet", "computer", "television",
        "modern", "today", "yesterday", "tomorrow", "after your death", "after your reign",
        "after you died", "centuries later", "الإنترنت", "الهاتف", "كرة القدم", "حديث",
        "اليوم", "أمس", "غدا", "غدًا", "بعد وفاتك", "بعد موتك", "بعد حكمك", "بعد قرون",
    )
    _EXPLICIT_CE_YEAR = re.compile(
        r"\b(?:a\.?d\.?|c\.?e\.?)\s*\d{1,4}\b"
        r"|\b\d{1,4}\s*(?:a\.?d\.?|c\.?e\.?)\b"
        r"|(?<!\d)\d{1,4}\s*(?:ميلادي|م)(?:\W|$)",
        re.IGNORECASE,
    )
    _UNMARKED_FOUR_DIGIT_YEAR = re.compile(r"(?<!\d)(?:1\d{3}|[2-9]\d{3})(?!\d)")
    _BCE_MARKER = re.compile(
        r"\b(?:bce|bc)\b|(?<!\w)b\.c\.e?\.?(?!\w)|قبل\s+الميلاد",
        re.IGNORECASE,
    )
    _IN_ERA_CONFIG = {
        "khufu": {"name": "Khufu", "era_id": "old-kingdom"},
        "ahmose-i": {"name": "Ahmose I", "era_id": "early-new-kingdom"},
        "cleopatra-vii": {"name": "Cleopatra VII", "era_id": "ptolemaic-period"},
    }

    @classmethod
    def _is_explicitly_post_lifetime(cls, query: str) -> bool:
        """Recognize explicit CE dates and unmarked four-digit years as out of era.

        Unmarked ancient years such as ``1550 BCE`` remain eligible for normal
        evidence lookup instead of being mistaken for modern dates.
        """
        normalized = " ".join(query.casefold().split())
        if cls._EXPLICIT_CE_YEAR.search(normalized):
            return True
        for match in cls._UNMARKED_FOUR_DIGIT_YEAR.finditer(normalized):
            context = normalized[max(0, match.start() - 12):min(len(normalized), match.end() + 12)]
            if not cls._BCE_MARKER.search(context):
                return True
        return False

    async def answer(
        self, query: str, *, character_id: str = "khufu", locale: str = "en", environment: Environment = "public"
    ) -> CharacterGuideResponse:
        """Retrieve only the selected character's approved in-era evidence."""
        config = self._IN_ERA_CONFIG.get(character_id)
        if config is None:
            return CharacterGuideResponse(character_id=character_id, status="not_found")
        normalized = " ".join(query.casefold().split())
        if (
            any(marker in normalized for marker in self._MODERN_OUT_OF_ERA_MARKERS)
            or self._is_explicitly_post_lifetime(normalized)
            or (self._extra_out_of_era is not None and self._extra_out_of_era(query, character_id))
        ):
            return CharacterGuideResponse(character_id=character_id, status="out_of_era")
        retrieved = await self._retrieval.retrieve(
            f"{query} {config['name']}",
            locale=locale,
            environment=environment,
            era_id=config["era_id"],
        )
        answer = compose_history_answer(retrieved.evidence, locale=locale)
        return CharacterGuideResponse(
            character_id=character_id,
            status="ok" if answer.decision == "allow" else "not_found",
            evidence=retrieved.evidence,
            answer=answer,
        )
