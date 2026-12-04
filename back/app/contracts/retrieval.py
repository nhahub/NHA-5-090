"""Internal approved-content evidence contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


ApprovalStatus = Literal[
    "draft", "pending_review", "demo_approved", "public_approved", "rejected", "withdrawn"
]
Environment = Literal["public", "demo"]


class EvidenceItem(BaseModel):
    """One retrieved source chunk available to a specialist and the Guard."""

    model_config = ConfigDict(frozen=True)

    content_id: str
    chunk_id: str
    source_id: str
    source_title: str
    source_url: str
    locale: Literal["ar", "en"]
    source_locale: Literal["ar", "en"] = "en"
    excerpt: str
    approval_status: ApprovalStatus
    museum_scope: str
    # Set for place-bound content so tour reasons can be retrieved by the
    # authored stop's ID rather than an unsafe name-text match.
    place_id: str | None = None
    era_id: str | None = None
    similarity: float = 1.0


class RetrievalResult(BaseModel):
    """Evidence result, including whether language fallback was necessary."""

    model_config = ConfigDict(frozen=True)

    evidence: tuple[EvidenceItem, ...] = ()
    other_locale: bool = False
