"""Read-only public place listing (UC-02) and place detail with nearby points (UC-03)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.contracts.map_explorer import ApprovedPlace
from app.db import AsyncSessionLocal
from app.seed_places import approved_seed_places

router = APIRouter(tags=["places"])

_MAX_NEIGHBOURS = 5
_STALE_THRESHOLD_DAYS = 90
_INDEXABLE_STATUSES: dict[str, frozenset[str]] = {
    "public": frozenset({"public_approved"}),
    "demo": frozenset({"demo_approved", "public_approved"}),
}


def get_places_repository() -> Callable[[], tuple[ApprovedPlace, ...]]:
    """Dependency returning the callable that supplies place records."""
    return approved_seed_places


def _is_indexable(status: str, environment: str) -> bool:
    return status in _INDEXABLE_STATUSES.get(environment, frozenset())


def _not_found_response(request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={
            "contract_version": "1.0",
            "request_id": request_id,
            "error": {"code": "not_found", "message": "Place not found."},
        },
    )


def _service_unavailable_response(request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "contract_version": "1.0",
            "request_id": request_id,
            "error": {"code": "service_unavailable", "message": "Place service is temporarily unavailable."},
        },
    )


@router.get("/api/v1/places")
async def list_places(
    locale: Literal["en", "ar"] = Query(default="en"),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
) -> dict[str, object]:
    """List only records exposed through the approval-filtered public views."""
    items: list[dict[str, object]] = []
    categories: list[str] = []
    if settings.content_retrieval_backend == "seed" and settings.content_environment == "demo":
        seeded = [place for place in approved_seed_places() if place.locale == locale]
        categories = sorted({"museum" if place.place_id == "khufus-boats-museum" else "gallery" for place in seeded})
        for place in seeded:
            place_category = "museum" if place.place_id == "khufus-boats-museum" else "gallery"
            if category and category != place_category:
                continue
            if q and q.casefold() not in place.name.casefold() and not any(q.casefold() in alias.casefold() for alias in place.aliases):
                continue
            items.append({
                "place_id": place.place_id, "name": place.name, "category": place_category,
                "area_id": None, "room_code": place.room_code,
                "description": None, "area_name": place.area_name,
                "map_position": {"status": "unavailable"}, "updated_at": None,
                "is_stale": False, "source_title": place.source_title, "source_url": place.source_url,
            })
    elif settings.content_retrieval_backend == "postgres":
        conditions = ["locale = :locale"]
        params: dict[str, object] = {"locale": locale}
        if category:
            conditions.append("category = :category")
            params["category"] = category
        if q:
            conditions.append("(name ILIKE :query OR COALESCE(description, '') ILIKE :query)")
            params["query"] = f"%{q}%"
        statement = text(
            "SELECT id::text AS place_id, name, category, area_id::text AS area_id, room_code, "
            "position_status, map_x, map_y, description, updated_at, is_stale "
            "FROM public_places WHERE " + " AND ".join(conditions) + " ORDER BY name"
        )
        async with AsyncSessionLocal() as session:
            category_result = await session.execute(
                text("SELECT DISTINCT slug FROM public_place_categories WHERE locale = :locale ORDER BY slug"),
                {"locale": locale},
            )
            categories = [row[0] for row in category_result.all()]
            result = await session.execute(statement, params)
            for row in result.mappings():
                position: dict[str, object] = {"status": row["position_status"]}
                if row["position_status"] == "approved":
                    position.update({"map_x": row["map_x"], "map_y": row["map_y"]})
                items.append({
                    "place_id": row["place_id"], "name": row["name"], "category": row["category"],
                    "area_id": row["area_id"], "room_code": row["room_code"],
                    "description": row["description"], "map_position": position,
                    "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
                    "is_stale": row["is_stale"],
                })
    return {
        "contract_version": "1.0", "request_id": str(uuid4()), "requested_locale": locale,
        "locale": locale, "locale_status": "available", "items": items, "categories": categories,
    }


@router.get("/api/v1/places/health")
async def places_health() -> dict[str, str]:
    """Health endpoint placeholder for places router."""
    return {"status": "ok", "router": "places"}


@router.get("/api/v1/places/{place_id}")
async def get_place(
    place_id: str,
    locale: Literal["ar", "en"] = Query(default="en"),
    places_repo: Callable[[], tuple[ApprovedPlace, ...]] = Depends(get_places_repository),
) -> Any:
    """UC-03: Return approved place details and indexable nearby places."""
    request_id = str(uuid4())
    environment = settings.content_environment if settings.content_environment == "demo" else "public"

    try:
        all_places = places_repo() if callable(places_repo) else places_repo
    except Exception:
        return _service_unavailable_response(request_id)

    matching = [p for p in all_places if p.place_id == place_id and _is_indexable(p.approval_status, environment)]
    if not matching:
        return _not_found_response(request_id)

    by_locale = {p.locale: p for p in matching if p.name}
    if locale in by_locale:
        place = by_locale[locale]
        returned_locale = locale
        locale_status = "available"
    else:
        other_locale: Literal["ar", "en"] = "ar" if locale == "en" else "en"
        if other_locale not in by_locale:
            return _not_found_response(request_id)
        place = by_locale[other_locale]
        returned_locale = other_locale
        locale_status = "other_locale_only"

    not_available_text = "غير متاح" if returned_locale == "ar" else "not available"
    category = place.area_name or not_available_text
    description = getattr(place, "description", None) or not_available_text

    if place.position_status == "verified" and place.map_x is not None and place.map_y is not None:
        map_position: dict[str, Any] = {
            "status": "approved",
            "lat": place.map_y,
            "lng": place.map_x,
        }
    else:
        map_position = {"status": "unavailable"}

    indexable_by_id: dict[str, dict[str, ApprovedPlace]] = {}
    for p in all_places:
        if _is_indexable(p.approval_status, environment) and p.name:
            indexable_by_id.setdefault(p.place_id, {})[p.locale] = p

    neighbours: list[dict[str, str]] = []
    for nid in place.nearby_place_ids:
        if len(neighbours) >= _MAX_NEIGHBOURS:
            break
        candidates = indexable_by_id.get(nid)
        if not candidates:
            continue
        neighbour = candidates.get(returned_locale) or next(iter(candidates.values()))
        neighbours.append({"place_id": neighbour.place_id, "name": neighbour.name})

    updated_at_dt = getattr(place, "updated_at", None) or datetime.now(timezone.utc)
    if updated_at_dt.tzinfo is None:
        updated_at_dt = updated_at_dt.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - updated_at_dt).days
    is_stale = age_days > _STALE_THRESHOLD_DAYS

    return {
        "contract_version": "1.0",
        "request_id": request_id,
        "requested_locale": locale,
        "locale": returned_locale,
        "locale_status": locale_status,
        "place": {
            "place_id": place.place_id,
            "name": place.name,
            "category": category,
            "description": description,
            "updated_at": updated_at_dt.isoformat().replace("+00:00", "Z"),
            "is_stale": is_stale,
            "map_position": map_position,
            "neighbours": neighbours,
        },
    }
