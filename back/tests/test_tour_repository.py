"""UC-08 authored-tour repository and endpoint tests."""
from collections.abc import AsyncGenerator

import pytest

from app.api.tours import get_tour_repository
from app.contracts.map_explorer import MapPosition
from app.contracts.tours import TourRecord, TourStopRecord
from app.main import app
from app.specialists.tour_planner import AuthoredStop, AuthoredTour
from app.tour_repository import InMemoryTourRepository, PostgresTourRepository


def _record(locale: str = "en") -> TourRecord:
    return TourRecord(
        tour_id="t-001", slug="history-walk", name="History Walk", duration_minutes=45,
        interests=("history", "architecture"), locale=locale,
        updated_at="2026-11-20T10:00:00Z", is_stale=False,
        stops=(
            TourStopRecord(order=1, place_id="p-002", name="Second ID, first stop",
                           map_position=MapPosition(status="unavailable")),
            TourStopRecord(order=2, place_id="p-001", name="Second stop",
                           map_position=MapPosition(status="approved")),
        ),
    )


def _tour() -> AuthoredTour:
    return AuthoredTour(
        tour_id="t-001",
        name="History Walk",
        duration_minutes=45,
        interests=("history", "architecture"),
        stops=(AuthoredStop("p-002", "Second ID, first stop"), AuthoredStop("p-001", "Second stop")),
    )


@pytest.fixture
def tours_client(client):
    async def repository() -> AsyncGenerator[InMemoryTourRepository, None]:
        yield InMemoryTourRepository(
            [_tour()], records=(_record(),), approval_status="public_approved"
        )

    app.dependency_overrides[get_tour_repository] = repository
    yield client
    app.dependency_overrides.pop(get_tour_repository, None)


def test_list_tours_exposes_duration_interests_and_the_locale_envelope(tours_client) -> None:
    response = tours_client.get("/api/v1/tours?locale=en")
    body = response.json()

    assert response.status_code == 200
    assert body["contract_version"] == "1.0"
    assert body["requested_locale"] == "en"
    assert body["locale"] == "en"
    assert body["locale_status"] == "available"
    assert body["next_cursor"] is None
    assert body["items"] == [
        {
            "tour_id": "t-001",
            "name": "History Walk",
            "duration_minutes": 45,
            "interests": ["history", "architecture"],
            "updated_at": "2026-11-20T10:00:00Z",
            "is_stale": False,
        }
    ]


def test_list_tours_rejects_unsupported_locale(tours_client) -> None:
    assert tours_client.get("/api/v1/tours?locale=fr").status_code == 422


def test_postgres_row_conversion_keeps_authored_stop_order() -> None:
    tour = PostgresTourRepository._to_tour(
        {
            "tour_id": "t-001",
            "tour_name": "History Walk",
            "duration_minutes": 45,
            "interests": ["history"],
            "stops": [
                {"place_id": "p-002", "name": "First"},
                {"place_id": "p-001", "name": "Second"},
            ],
        }
    )

    assert [(stop.place_id, stop.name) for stop in tour.stops] == [
        ("p-002", "First"),
        ("p-001", "Second"),
    ]
