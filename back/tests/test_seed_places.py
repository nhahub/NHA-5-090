"""UC-06 approved seed places and the wiring that makes them reachable from chat."""
import pytest

from app.seed_places import approved_seed_places
from app.specialists.map_explorer import MapExplorer


def _by_locale(locale: str) -> dict:
    return {place.place_id: place for place in approved_seed_places() if place.locale == locale}


def _explorer(**kwargs) -> MapExplorer:
    return MapExplorer(approved_seed_places(), **kwargs)


def test_six_published_galleries_exist_in_both_locales():
    assert len(_by_locale("en")) == 6
    assert set(_by_locale("en")) == set(_by_locale("ar"))


def test_every_record_is_demo_approved_and_cites_its_gem_page():
    for place in approved_seed_places():
        assert place.approval_status == "demo_approved"
        assert place.source_id == f"gem-collection-{place.place_id}"
        assert place.source_url == f"https://gem.eg/{place.locale}/collection/{place.place_id}/"
        assert place.source_locale == place.locale


def test_no_seed_record_carries_a_position_or_coordinates():
    for place in approved_seed_places():
        assert place.position_status == "unavailable"
        assert place.map_x is None
        assert place.map_y is None
        assert place.room_code is None


def test_neighbour_graph_is_symmetric_and_every_id_resolves():
    places = _by_locale("en")
    for place_id, place in places.items():
        for neighbour in place.nearby_place_ids:
            assert neighbour in places
            assert place_id in places[neighbour].nearby_place_ids


@pytest.mark.asyncio
async def test_demo_approved_places_are_invisible_in_the_public_environment():
    result = await _explorer().find_place("Grand Hall", locale="en", environment="public")

    assert result.status == "not_found"


@pytest.mark.asyncio
async def test_demo_lookup_returns_authored_area_stored_neighbours_and_source():
    result = await _explorer().find_place("Grand Hall", locale="en", environment="demo")

    assert result.status == "ok"
    assert result.place is not None
    assert result.place.location_status == "approved"
    assert result.place.area_name == "Main Entrance Concourse"
    assert result.place.room_code is None
    assert result.place.map_position is not None
    assert result.place.map_position.status == "unavailable"
    assert [place.place_id for place in result.nearby] == ["hanging-obelisk", "grand-stairs"]
    assert result.source_ids == ("gem-collection-grand-hall",)


@pytest.mark.asyncio
async def test_arabic_name_and_alias_resolve_the_same_place():
    for query in ("المسلة المعلقة", "المسلة"):
        result = await _explorer().find_place(query, locale="ar", environment="demo")

        assert result.status == "ok"
        assert result.place is not None
        assert result.place.place_id == "hanging-obelisk"


@pytest.mark.asyncio
async def test_configured_nearby_cap_limits_the_stored_neighbour_list():
    result = await _explorer(max_nearby=1).find_place("Grand Hall", locale="en", environment="demo")

    assert len(result.nearby) == 1


def test_chat_answers_a_location_question_from_the_wired_seed(client, monkeypatch):
    monkeypatch.setattr("app.api.chat.settings.content_environment", "demo")

    response = client.post(
        "/api/v1/chat",
        json={
            "request_id": "a1a1a1a1-a1a1-4a1a-8a1a-a1a1a1a1a1a1",
            "locale": "en",
            "message": "Where is Grand Hall?",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["guard"] == {"decision": "allow", "reason_code": "supported"}
    assert body["answer"]["text"] == (
        "Grand Hall is in the Main Entrance Concourse."
        " Nearby approved places: Hanging Obelisk, Grand Stairs."
    )
    assert body["citations"] == [{
        "citation_id": "c1",
        "title": "GEM Collection — Grand Egyptian Museum",
        "source_url": "https://gem.eg/en/collection/grand-hall/",
        "locale": "en",
    }]
    assert body["trace"]["plan"] == [{"specialist": "map_explorer", "status": "ok"}]
