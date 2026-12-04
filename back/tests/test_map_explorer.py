"""UC-06 Map Explorer lookup and no-guessing boundaries."""
import pytest

from app.contracts.map_explorer import ApprovedPlace
from app.specialists.map_explorer import MapExplorer


def _place(**overrides: object) -> ApprovedPlace:
    values: dict[str, object] = {
        "place_id": "grand-hall",
        "name": "Grand Hall",
        "aliases": ("Hall",),
        "locale": "en",
        "approval_status": "public_approved",
        "source_id": "source-grand-hall",
        "area_name": "Atrium",
        "room_code": "GH-01",
        "nearby_place_ids": ("hanging-obelisk",),
    }
    values.update(overrides)
    return ApprovedPlace(**values)


@pytest.mark.asyncio
async def test_known_approved_place_returns_stored_location_neighbours_and_source():
    explorer = MapExplorer([
        _place(),
        _place(place_id="hanging-obelisk", name="Hanging Obelisk", aliases=(), nearby_place_ids=()),
    ])

    result = await explorer.find_place("hall", locale="en", environment="public")

    assert result.status == "ok"
    assert result.place is not None
    assert result.place.location_status == "approved"
    assert result.place.area_name == "Atrium"
    assert result.place.room_code == "GH-01"
    assert [place.name for place in result.nearby] == ["Hanging Obelisk"]
    assert result.source_ids == ("source-grand-hall",)


@pytest.mark.asyncio
async def test_no_location_is_unavailable_without_coordinates_or_directions():
    explorer = MapExplorer([_place(area_name=None, room_code=None)])

    result = await explorer.find_place("Grand Hall", locale="en", environment="public")

    assert result.status == "ok"
    assert result.place is not None
    assert result.place.location_status == "unavailable"
    assert result.place.area_name is None
    assert result.place.room_code is None
    assert result.place.map_position.status == "unavailable"
    assert result.place.map_position.map_x is None


@pytest.mark.asyncio
async def test_same_alias_for_two_approved_places_requires_clarification():
    explorer = MapExplorer([_place(place_id="a", aliases=("Gallery",)), _place(place_id="b", name="East Hall", aliases=("Gallery",))])

    result = await explorer.find_place("Gallery", locale="en", environment="public")

    assert result.status == "ambiguous"
    assert result.match == "ambiguous"
    assert [candidate.place_id for candidate in result.candidates] == ["a", "b"]


@pytest.mark.asyncio
async def test_only_visible_places_and_neighbours_are_returned():
    explorer = MapExplorer([
        _place(approval_status="demo_approved"),
        _place(
            place_id="hanging-obelisk", name="Hanging Obelisk", aliases=(),
            approval_status="demo_approved", nearby_place_ids=(),
        ),
    ])

    assert (await explorer.find_place("Grand Hall", locale="en", environment="public")).status == "not_found"
    demo_result = await explorer.find_place("Grand Hall", locale="en", environment="demo")
    assert [place.place_id for place in demo_result.nearby] == ["hanging-obelisk"]


@pytest.mark.asyncio
async def test_arabic_letter_variants_are_normalised_for_exact_matching():
    explorer = MapExplorer([_place(name="قاعة الأزهر", locale="ar", aliases=(), nearby_place_ids=())])

    result = await explorer.find_place("قاعة الازهر", locale="ar", environment="public")

    assert result.status == "ok"
    assert result.source_locale == "ar"
