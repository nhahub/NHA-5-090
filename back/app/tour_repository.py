"""Read authored tours without giving the Planner or the API database knowledge."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal, Protocol

from sqlalchemy import text

from app.contracts.map_explorer import MapPosition
from app.contracts.tours import TourRecord, TourStopRecord
from app.specialists.tour_planner import AuthoredStop, AuthoredTour

TourEnvironment = Literal["public", "demo"]


def is_visible(approval_status: str, environment: str) -> bool:
    """Mirror the schema's is_indexable(): public always, demo only in the demo environment."""
    return approval_status == "public_approved" or (
        environment == "demo" and approval_status == "demo_approved"
    )


class TourRepository(Protocol):
    """Source of authored tours for the API and Concierge."""

    async def list_tours(
        self, *, locale: str, environment: TourEnvironment
    ) -> tuple[AuthoredTour, ...]:
        """Return tours with authored stops in their authored order."""

    async def location_statuses(
        self, place_ids: tuple[str, ...], *, locale: str, environment: str
    ) -> dict[str, str]:
        """Return only approved/unavailable statuses for authored stop places."""

    async def list_tour_records(
        self, *, locale: str, environment: str, limit: int, cursor: str | None = None
    ) -> tuple[tuple[TourRecord, ...], str | None]:
        """Return one page of approved tours without their stops, and the next cursor."""

    async def get_tour(self, tour_id: str, *, locale: str, environment: str) -> TourRecord | None:
        """Return one approved tour with its ordered stops, or None when not indexable."""


class InMemoryTourRepository:
    """Explicit test/demo adapter; production uses ``PostgresTourRepository``."""

    def __init__(
        self,
        tours: Iterable[AuthoredTour] = (),
        *,
        location_statuses: dict[str, str] | None = None,
        records: Iterable[TourRecord] = (),
        approval_status: str = "demo_approved",
    ) -> None:
        self._tours = tuple(tours)
        self._location_statuses = location_statuses or {}
        self._records = tuple(records)
        self._approval_status = approval_status

    async def list_tours(
        self, *, locale: str, environment: TourEnvironment
    ) -> tuple[AuthoredTour, ...]:
        del locale
        if self._records and not is_visible(self._approval_status, environment):
            return ()
        return self._tours

    async def location_statuses(
        self, place_ids: tuple[str, ...], *, locale: str, environment: str
    ) -> dict[str, str]:
        del locale, environment
        return {place_id: self._location_statuses.get(place_id, "unavailable") for place_id in place_ids}

    def _records_for(self, locale: str) -> tuple[TourRecord, ...]:
        """Serve the requested locale, otherwise label the fallback as other_locale_only."""
        exact = tuple(record for record in self._records if record.locale == locale)
        if exact:
            return tuple(sorted(exact, key=lambda record: record.tour_id))
        available = tuple(dict.fromkeys(record.locale for record in self._records))
        if not available:
            return ()
        fallback = "en" if "en" in available else available[0]
        return tuple(
            sorted(
                (
                    record.model_copy(update={"locale_status": "other_locale_only"})
                    for record in self._records
                    if record.locale == fallback
                ),
                key=lambda record: record.tour_id,
            )
        )

    async def list_tour_records(
        self, *, locale: str, environment: str, limit: int, cursor: str | None = None
    ) -> tuple[tuple[TourRecord, ...], str | None]:
        if not is_visible(self._approval_status, environment):
            return (), None
        records = self._records_for(locale)
        if cursor is not None:
            records = tuple(record for record in records if record.tour_id > cursor)
        page = tuple(record.model_copy(update={"stops": ()}) for record in records[:limit])
        next_cursor = page[-1].tour_id if page and len(records) > limit else None
        return page, next_cursor

    async def get_tour(self, tour_id: str, *, locale: str, environment: str) -> TourRecord | None:
        if not is_visible(self._approval_status, environment):
            return None
        for record in self._records_for(locale):
            if record.tour_id == tour_id:
                return record
        return None


class PostgresTourRepository:
    """Load tours, interests and ordered stops through the approval-filtered views."""

    def __init__(self, session: Any) -> None:
        self._session = session

    async def _apply_environment(self, environment: str) -> None:
        """The public_* views read current_env() from this setting (schema D10)."""
        await self._session.execute(
            text("SELECT set_config('app.environment', :environment, true)"),
            {"environment": environment},
        )

    async def list_tours(
        self, *, locale: str, environment: TourEnvironment
    ) -> tuple[AuthoredTour, ...]:
        result = await self._session.execute(
            text(
                """
                SELECT t.id::text AS tour_id,
                       t.title AS tour_name,
                       t.duration_minutes,
                       COALESCE(
                           array_agg(DISTINCT ti.interest) FILTER (WHERE ti.interest IS NOT NULL),
                           ARRAY[]::text[]
                       ) AS interests,
                       COALESCE(
                           jsonb_agg(
                               jsonb_build_object(
                                   'place_id', ts.place_id::text,
                                   'name', COALESCE(pp.name, ts.place_id::text)
                               ) ORDER BY ts.stop_order
                           ) FILTER (WHERE ts.place_id IS NOT NULL),
                           '[]'::jsonb
                       ) AS stops
                FROM tours t
                JOIN approved_content ac
                  ON ac.ref_tour_id = t.id
                 AND (
                     ac.approval_status = 'public_approved'
                     OR (:environment = 'demo' AND ac.approval_status = 'demo_approved')
                 )
                JOIN tour_translations tt
                  ON tt.tour_id = t.id
                 AND tt.locale::text = :locale
                 AND tt.review_status = 'reviewed'
                LEFT JOIN tour_interests ti ON ti.tour_id = t.id
                LEFT JOIN interests i ON i.id = ti.interest_id
                LEFT JOIN tour_stops ts ON ts.tour_id = t.id
                LEFT JOIN place_translations pt
                  ON pt.place_id = ts.place_id
                 AND pt.locale::text = :locale
                GROUP BY t.id, tt.title, t.duration_minutes
                ORDER BY t.id
                """
            ),
            {"locale": locale, "environment": environment},
        )
        return tuple(self._to_tour(row) for row in result.mappings().all())

    async def location_statuses(
        self, place_ids: tuple[str, ...], *, locale: str, environment: str
    ) -> dict[str, str]:
        if not place_ids:
            return {}
        await self._apply_environment(environment)
        result = await self._session.execute(
            text(
                """
                SELECT pp.id::text AS place_id, pp.position_status AS location_status
                FROM public_places pp
                WHERE pp.id::text = ANY(:place_ids) AND pp.locale::text = :locale
                """
            ),
            {"place_ids": list(place_ids), "locale": locale},
        )
        statuses = {str(row["place_id"]): str(row["location_status"]) for row in result.mappings().all()}
        return {place_id: statuses.get(place_id, "unavailable") for place_id in place_ids}

    async def list_tour_records(
        self, *, locale: str, environment: str, limit: int, cursor: str | None = None
    ) -> tuple[tuple[TourRecord, ...], str | None]:
        await self._apply_environment(environment)
        result = await self._session.execute(
            text(
                """
                SELECT t.id::text AS tour_id, t.slug, t.title AS name, t.duration_minutes,
                       t.locale::text AS locale, t.updated_at, t.is_stale,
                       COALESCE(
                           array_agg(DISTINCT ti.interest) FILTER (WHERE ti.interest IS NOT NULL),
                           ARRAY[]::text[]
                       ) AS interests
                FROM public_tours t
                LEFT JOIN public_tour_interests ti ON ti.tour_id = t.id
                WHERE t.locale::text = :locale
                  AND (:cursor::text IS NULL OR t.id::text > :cursor)
                GROUP BY t.id, t.slug, t.title, t.duration_minutes, t.locale, t.updated_at, t.is_stale
                ORDER BY t.id
                LIMIT :limit
                """
            ),
            {"locale": locale, "cursor": cursor, "limit": limit + 1},
        )
        rows = result.mappings().all()
        page = tuple(self._to_record(row) for row in rows[:limit])
        next_cursor = page[-1].tour_id if len(rows) > limit else None
        return page, next_cursor

    async def get_tour(self, tour_id: str, *, locale: str, environment: str) -> TourRecord | None:
        await self._apply_environment(environment)
        result = await self._session.execute(
            text(
                """
                SELECT t.id::text AS tour_id, t.slug, t.title AS name, t.duration_minutes,
                       t.locale::text AS locale, t.updated_at, t.is_stale,
                       COALESCE(
                           array_agg(DISTINCT ti.interest) FILTER (WHERE ti.interest IS NOT NULL),
                           ARRAY[]::text[]
                       ) AS interests
                FROM public_tours t
                LEFT JOIN public_tour_interests ti ON ti.tour_id = t.id
                WHERE t.id::text = :tour_id
                GROUP BY t.id, t.slug, t.title, t.duration_minutes, t.locale, t.updated_at, t.is_stale
                ORDER BY (t.locale::text = :locale) DESC, t.locale::text
                LIMIT 1
                """
            ),
            {"tour_id": tour_id, "locale": locale},
        )
        row = result.mappings().first()
        if row is None:
            return None
        stops = await self._session.execute(
            text(
                """
                SELECT ts.stop_order, ts.place_id::text AS place_id,
                       COALESCE(pp.name, ts.place_id::text) AS name,
                       COALESCE(pp.position_status, 'unavailable') AS position_status
                FROM public_tour_stops ts
                LEFT JOIN public_places pp
                  ON pp.id = ts.place_id AND pp.locale::text = :locale
                WHERE ts.tour_id::text = :tour_id
                ORDER BY ts.stop_order
                """
            ),
            {"tour_id": tour_id, "locale": locale},
        )
        record = self._to_record(row)
        return record.model_copy(
            update={
                "stops": tuple(
                    TourStopRecord(
                        order=int(stop["stop_order"]),
                        place_id=str(stop["place_id"]),
                        name=str(stop["name"]),
                        map_position=MapPosition(
                            status="approved" if stop["position_status"] == "approved" else "unavailable"
                        ),
                    )
                    for stop in stops.mappings().all()
                )
            }
        )

    @staticmethod
    def _to_record(row: Any) -> TourRecord:
        locale = str(row["locale"])
        return TourRecord(
            tour_id=str(row["tour_id"]),
            slug=str(row["slug"]),
            name=str(row["name"]),
            duration_minutes=int(row["duration_minutes"]),
            interests=tuple(str(interest) for interest in (row["interests"] or ())),
            locale=locale,
            updated_at=str(row["updated_at"]),
            is_stale=bool(row["is_stale"]),
        )

    @staticmethod
    def _to_tour(row: Any) -> AuthoredTour:
        stops = tuple(
            AuthoredStop(
                place_id=str(stop["place_id"]),
                # The FK guarantees a place; a translation can be absent.
                # Never invent a name: expose its stable authored identifier.
                name=str(stop["name"] or stop["place_id"]),
            )
            for stop in row["stops"]
        )
        return AuthoredTour(
            tour_id=str(row["tour_id"]),
            name=str(row["tour_name"]),
            duration_minutes=int(row["duration_minutes"]),
            interests=tuple(str(interest) for interest in row["interests"]),
            stops=stops,
        )
