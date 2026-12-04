"""Public content contracts for authored tours (Report 10.4, UC-09)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.contracts.map_explorer import MapPosition

LocaleStatus = Literal["available", "other_locale_only"]


class TourStopRecord(BaseModel):
    """One authored stop in its authored order; a position is never inferred."""

    model_config = ConfigDict(frozen=True)

    order: int
    place_id: str
    name: str
    map_position: MapPosition


class TourRecord(BaseModel):
    """An approved authored tour exactly as the content endpoints expose it."""

    model_config = ConfigDict(frozen=True)

    tour_id: str
    slug: str
    name: str
    duration_minutes: int
    interests: tuple[str, ...] = ()
    locale: Literal["ar", "en"]
    locale_status: LocaleStatus = "available"
    updated_at: str
    is_stale: bool = False
    stops: tuple[TourStopRecord, ...] = ()
