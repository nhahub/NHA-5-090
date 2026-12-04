"""Read-only content endpoints for authored self-guided tours (UC-08 list, UC-09 detail)."""
from collections.abc import AsyncGenerator
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.config import settings
from app.contracts.tours import TourRecord
from app.seed_tour_content import approved_seed_tours
from app.tour_repository import InMemoryTourRepository, PostgresTourRepository, TourRepository

router = APIRouter(prefix="/api/v1/tours", tags=["tours"])


def content_environment() -> Literal["public", "demo"]:
    """The environment is server configuration only, never a request parameter (D10)."""
    return "demo" if settings.content_environment == "demo" else "public"


async def get_tour_repository() -> AsyncGenerator[TourRepository, None]:
    """Serve approved seed tours in seed mode; PostgreSQL otherwise."""
    if settings.content_retrieval_backend == "seed":
        yield InMemoryTourRepository(records=approved_seed_tours())
        return

    from app.db import get_db_session

    async for session in get_db_session():
        yield PostgresTourRepository(session)


@router.get("/health")
async def tours_health() -> dict[str, str]:
    """Health endpoint for tours router."""
    return {"status": "ok", "router": "tours"}


def _envelope(request_id: str, locale: str, record_locale: str, locale_status: str) -> dict[str, object]:
    """Report the requested and served locale so a missing translation is never hidden."""
    return {
        "contract_version": "1.0",
        "request_id": request_id,
        "requested_locale": locale,
        "locale": record_locale,
        "locale_status": locale_status,
    }


def _summary(record: TourRecord) -> dict[str, object]:
    return {
        "tour_id": record.tour_id,
        "name": record.name,
        "duration_minutes": record.duration_minutes,
        "interests": list(record.interests),
        "updated_at": record.updated_at,
        "is_stale": record.is_stale,
    }


def _not_found(request_id: str) -> JSONResponse:
    """An unknown ID and a non-indexable one give the same answer (Report 10.4)."""
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={
            "contract_version": "1.0",
            "request_id": request_id,
            "trace_id": request_id,
            "error": {"code": "not_found", "message": "The requested tour is not available."},
        },
    )


@router.get("")
async def list_tours(
    locale: Literal["en", "ar"] = Query(default="en"),
    limit: int | None = Query(default=None, ge=1),
    cursor: str | None = Query(default=None),
    repository: TourRepository = Depends(get_tour_repository),
) -> dict[str, object]:
    """Return one page of approved tours with their duration and interests."""
    request_id = str(uuid4())
    page_size = min(limit or settings.tours_page_size_default, settings.tours_page_size_max)
    records, next_cursor = await repository.list_tour_records(
        locale=locale, environment=content_environment(), limit=page_size, cursor=cursor
    )
    served = records[0] if records else None
    return {
        **_envelope(
            request_id,
            locale,
            served.locale if served else locale,
            served.locale_status if served else "available",
        ),
        "items": [_summary(record) for record in records],
        "next_cursor": next_cursor,
    }


@router.get("/{tour_id}")
async def get_tour(
    tour_id: str,
    locale: Literal["en", "ar"] = Query(default="en"),
    repository: TourRepository = Depends(get_tour_repository),
):
    """Return one approved tour with its stops in the authored order (UC-09)."""
    request_id = str(uuid4())
    record = await repository.get_tour(tour_id, locale=locale, environment=content_environment())
    if record is None:
        return _not_found(request_id)
    return {
        **_envelope(request_id, locale, record.locale, record.locale_status),
        "tour": {
            **_summary(record),
            "stops": [
                {
                    "order": stop.order,
                    "place_id": stop.place_id,
                    "name": stop.name,
                    "map_position": {"status": stop.map_position.status},
                }
                for stop in record.stops
            ],
        },
    }
