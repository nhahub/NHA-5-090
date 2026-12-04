"""Public DTOs for the versioned Concierge chat API."""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


Locale = Literal["ar", "en"]
CharacterId = Literal["khufu", "ahmose-i", "cleopatra-vii"]


class ChatRequest(BaseModel):
    """Validated shape accepted by ``POST /api/v1/chat``."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    conversation_id: UUID | None = None
    conversation_context: list["ChatContextMessage"] = Field(default_factory=list, max_length=20)
    locale: Locale
    message: str = Field(min_length=1)
    character_id: CharacterId | None = None
    input: Literal["text", "voice_transcript"] = "text"


class ChatContextMessage(BaseModel):
    """Client-supplied prior turn included to continue an ephemeral chat."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["visitor", "concierge", "specialist"]
    content: str = Field(min_length=1, max_length=4000)
    specialist: str | None = Field(default=None, max_length=80)


class ErrorBody(BaseModel):
    """Stable error payload exposed by the public API."""

    code: str
    message: str
    retry_after_seconds: int | None = None


class ErrorResponse(BaseModel):
    """Error envelope required by the UC-05 public contract."""

    request_id: UUID | None = None
    trace_id: UUID | None = None
    error: ErrorBody
