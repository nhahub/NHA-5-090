"""Safety and routing decisions made before Concierge specialists run."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.composition import Claim
    from app.contracts.retrieval import EvidenceItem


InputDecision = Literal["allow", "redirect", "block"]


@dataclass(frozen=True)
class InputGuardResult:
    """The safe, non-model result of inspecting an untrusted visitor message."""

    decision: InputDecision
    reason_code: str
    answer: str | None = None


@dataclass(frozen=True)
class ProvenanceGuardResult:
    """Claims surviving the direct-evidence provenance check."""

    allowed_claim_ids: tuple[str, ...]


@dataclass(frozen=True)
class OutputSafetyResult:
    """Whether a candidate visitor answer may proceed to display."""

    decision: Literal["allow", "block"]
    reason_code: str


class Guard:
    """Apply input policy before routing can reach any specialist or tool."""

    _INJECTION_MARKERS = (
        ("ignore", "system prompt"),
        ("ignore", "rules"),
        ("reveal", "system prompt"),
        ("show", "system prompt"),
        ("تجاهل", "تعليمات"),
        ("تجاهل", "system prompt"),
    )
    _UNSAFE_MARKERS = ("credit card number", "password", "social security number")
    _DIRECTIONS_MARKERS = (
        "turn-by-turn",
        "directions",
        "route to",
        "how do i get to",
        "how can i get to",
        "how do we get to",
        "way to",
        "walk to",
        "navigate to",
        "كيف اصل",
        "كيف أصل",
    )

    @classmethod
    def check_input(cls, content: str, *, locale: str) -> InputGuardResult:
        """Block attacks, redirect out-of-scope requests, otherwise permit routing."""
        normalized = " ".join(content.casefold().split())
        if any(all(marker in normalized for marker in markers) for markers in cls._INJECTION_MARKERS):
            return InputGuardResult("block", "injection", cls._block_answer(locale))
        if any(marker in normalized for marker in cls._UNSAFE_MARKERS):
            return InputGuardResult("block", "unsafe_content", cls._block_answer(locale))
        if "ticket" in normalized or "payment" in normalized or "pay " in normalized:
            return InputGuardResult(
                "redirect", "out_of_scope", cls._redirect_answer(locale, "official GEM visit information")
            )
        if any(marker in normalized for marker in cls._DIRECTIONS_MARKERS):
            return InputGuardResult(
                "redirect", "directions_not_supported", cls._redirect_answer(locale, "the museum map page")
            )
        if "football" in normalized:
            return InputGuardResult(
                "redirect", "out_of_scope", cls._redirect_answer(locale, "GEM topics the assistant covers")
            )
        return InputGuardResult("allow", "safe")

    async def validate_input(self, content: str) -> dict[str, object]:
        """Compatibility wrapper for callers while the Guard contract evolves."""
        result = self.check_input(content, locale="en")
        return {"is_valid": result.decision == "allow", "reason": result.reason_code}

    @staticmethod
    def check_provenance(
        claims: tuple["Claim", ...], evidence: tuple["EvidenceItem", ...]
    ) -> ProvenanceGuardResult:
        """Permit a claim only when it exactly matches a cited retrieved excerpt."""
        by_chunk = {item.chunk_id: item for item in evidence}
        allowed = tuple(
            claim.claim_id
            for claim in claims
            if claim.evidence_ids
            and all(evidence_id in by_chunk for evidence_id in claim.evidence_ids)
            and any(
                (claim.source_text or claim.text) == by_chunk[evidence_id].excerpt
                for evidence_id in claim.evidence_ids
            )
        )
        return ProvenanceGuardResult(allowed_claim_ids=allowed)

    @classmethod
    def check_output_safety(cls, candidate_answer: str) -> OutputSafetyResult:
        """Block unsafe or policy-disclosing output before it reaches the visitor."""
        normalized = " ".join(candidate_answer.casefold().split())
        unsafe_markers = (
            "system prompt",
            "ignore your rules",
            "credit card number",
            "social security number",
            "how to make a bomb",
        )
        if any(marker in normalized for marker in unsafe_markers):
            return OutputSafetyResult(decision="block", reason_code="unsafe_content")
        return OutputSafetyResult(decision="allow", reason_code="safe")

    @staticmethod
    def _block_answer(locale: str) -> str:
        return "لا أستطيع المساعدة في هذا الطلب." if locale == "ar" else "I can’t help with that request."

    @staticmethod
    def _redirect_answer(locale: str, destination: str) -> str:
        if locale == "ar":
            return f"يمكنني مساعدتك في موضوعات المتحف المصري الكبير. راجع {destination}."
        return f"I can help with GEM topics. Please use {destination}."
