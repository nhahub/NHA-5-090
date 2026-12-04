"""Internal contract for deterministic approved-place lookup."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.contracts.retrieval import ApprovalStatus, Environment


PositionStatus = Literal["verified", "unverified", "unavailable"]


class ApprovedPlace(BaseModel):
    """A read-only place record supplied by the places repository."""

    model_config = ConfigDict(frozen=True)

    place_id: str
    name: str
    aliases: tuple[str, ...] = ()
    locale: Literal["ar", "en"]
    approval_status: ApprovalStatus
    source_id: str
    source_title: str = "Approved place record"
    source_url: str = ""
    source_locale: Literal["ar", "en"] | None = None
    area_name: str | None = None
    room_code: str | None = None
    position_status: PositionStatus = "unavailable"
    map_x: float | None = None
    map_y: float | None = None
    nearby_place_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_position(self) -> "ApprovedPlace":
        """Mirror the places table position constraints so no coordinate is ever inferred."""
        if (self.map_x is None) != (self.map_y is None):
            raise ValueError("map_x and map_y must be set together")
        if self.position_status == "unavailable" and self.map_x is not None:
            raise ValueError("an unavailable position carries no coordinates")
        if self.position_status == "verified" and self.map_x is None:
            raise ValueError("a verified position requires stored coordinates")
        return self


class MapPosition(BaseModel):
    """Public map position; coordinates appear only for a verified stored position."""

    model_config = ConfigDict(frozen=True)

    status: Literal["approved", "unavailable"]
    map_x: float | None = None
    map_y: float | None = None


class PlaceSummary(BaseModel):
    """A public-safe place identity with no inferred geometry."""

    model_config = ConfigDict(frozen=True)

    place_id: str
    name: str
    location_status: Literal["approved", "unavailable"] | None = None
    area_name: str | None = None
    room_code: str | None = None
    map_position: MapPosition | None = None


class MapExplorerResult(BaseModel):
    """Map Explorer result consumed later by Concierge and the Guard."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ok", "ambiguous", "not_found"]
    match: Literal["exact", "ambiguous", "none"]
    place: PlaceSummary | None = None
    nearby: tuple[PlaceSummary, ...] = ()
    candidates: tuple[PlaceSummary, ...] = ()
    source_ids: tuple[str, ...] = ()
    source_title: str | None = None
    source_url: str | None = None
    source_locale: Literal["ar", "en"] | None = None
