"""UC-09 tour content endpoints: authored order, map positions and the locale envelope."""
from collections.abc import AsyncGenerator

import pytest

from app.api.tours import get_tour_repository
from app.contracts.map_explorer import MapPosition
from app.contracts.tours import TourRecord, TourStopRecord
from app.main import app
from app.seed_places import approved_seed_places
from app.seed_tour_content import approved_seed_tours
from app.tour_repository import InMemoryTourRepository


@pytest.fixture
def demo_client(client, monkeypatch):
    monkeypatch.setattr("app.api.tours.settings.content_environment", "demo")
    monkeypatch.setattr("app.api.tours.settings.content_retrieval_backend", "seed")
    return client


def _override(**kwargs) -> None:
    async def repository() -> AsyncGenerator[InMemoryTourRepository, None]:
        yield InMemoryTourRepository(**kwargs)

    app.dependency_overrides[get_tour_repository] = repository


def test_stops_are_listed_in_the_authored_order(demo_client):
    body = demo_client.get("/api/v1/tours/monumental-threshold?locale=en").json()

    assert [stop["order"] for stop in body["tour"]["stops"]] == [1, 2, 3]
    assert [stop["place_id"] for stop in body["tour"]["stops"]] == [
        "hanging-obelisk", "grand-hall", "grand-stairs",
    ]
    assert body["tour"]["name"] == "The Monumental Threshold"
    assert body["tour"]["duration_minutes"] == 45
    assert body["tour"]["interests"] == ["architecture", "monumental"]


def test_stop_without_an_approved_map_position_reports_unavailable(demo_client):
    body = demo_client.get("/api/v1/tours/monumental-threshold?locale=en").json()

    for stop in body["tour"]["stops"]:
        assert stop["map_position"] == {"status": "unavailable"}


def test_detail_carries_the_section_10_4_locale_envelope(demo_client):
    body = demo_client.get("/api/v1/tours/royal-journey?locale=ar").json()

    assert body["contract_version"] == "1.0"
    assert body["requested_locale"] == "ar"
    assert body["locale"] == "ar"
    assert body["locale_status"] == "available"
    assert body["tour"]["name"] == "رحلة ملكية"
    assert body["tour"]["is_stale"] is False
    assert body["tour"]["updated_at"]


def test_unknown_tour_id_is_not_found(demo_client):
    response = demo_client.get("/api/v1/tours/no-such-tour?locale=en")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_demo_tour_is_not_found_in_the_public_environment(client, monkeypatch):
    monkeypatch.setattr("app.api.tours.settings.content_environment", "public")
    monkeypatch.setattr("app.api.tours.settings.content_retrieval_backend", "seed")

    assert client.get("/api/v1/tours/monumental-threshold?locale=en").status_code == 404
    assert client.get("/api/v1/tours?locale=en").json()["items"] == []


def test_missing_translation_is_reported_as_other_locale_only(client):
    _override(
        records=(
            TourRecord(
                tour_id="t-001", slug="t-001", name="English only", duration_minutes=30,
                interests=("history",), locale="en", updated_at="2026-11-20T10:00:00Z",
                stops=(TourStopRecord(order=1, place_id="p-001", name="Stop",
                                      map_position=MapPosition(status="unavailable")),),
            ),
        ),
        approval_status="public_approved",
    )
    try:
        body = client.get("/api/v1/tours/t-001?locale=ar").json()
    finally:
        app.dependency_overrides.pop(get_tour_repository, None)

    assert body["requested_locale"] == "ar"
    assert body["locale"] == "en"
    assert body["locale_status"] == "other_locale_only"


def test_list_paginates_with_limit_and_cursor(demo_client):
    first = demo_client.get("/api/v1/tours?locale=en&limit=2").json()

    assert len(first["items"]) == 2
    assert first["next_cursor"] is not None

    second = demo_client.get(f"/api/v1/tours?locale=en&limit=2&cursor={first['next_cursor']}").json()

    assert len(second["items"]) == 1
    assert second["next_cursor"] is None
    assert {tour["tour_id"] for tour in first["items"]}.isdisjoint(
        {tour["tour_id"] for tour in second["items"]}
    )


def test_list_returns_duration_and_interests_without_stops(demo_client):
    body = demo_client.get("/api/v1/tours?locale=en").json()

    assert len(body["items"]) == 3
    for item in body["items"]:
        assert "stops" not in item
        assert item["duration_minutes"] > 0
        assert isinstance(item["interests"], list)


def test_an_empty_page_is_an_empty_list_not_an_error(demo_client):
    body = demo_client.get("/api/v1/tours?locale=en&limit=1&cursor=zzzz").json()

    assert body["items"] == []
    assert body["next_cursor"] is None


def test_every_seed_tour_stop_resolves_to_a_seed_place():
    place_ids = {place.place_id for place in approved_seed_places()}

    for tour in approved_seed_tours():
        assert tour.stops
        assert [stop.order for stop in tour.stops] == list(range(1, len(tour.stops) + 1))
        for stop in tour.stops:
            assert stop.place_id in place_ids
            assert stop.map_position.status == "unavailable"
