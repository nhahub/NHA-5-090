"""UC-06 acceptance scenarios (Gherkin, Section 8.2) through the public chat endpoint."""
import uuid

import pytest

from app.api.chat import get_concierge
from app.concierge import Concierge
from app.contracts.map_explorer import ApprovedPlace
from app.main import app
from app.retrieval import RetrievalEngine
from app.specialists.era_historian import EraHistorian
from app.specialists.map_explorer import MapExplorer


@pytest.fixture
def demo_client(client, monkeypatch):
    monkeypatch.setattr("app.api.chat.settings.content_environment", "demo")
    monkeypatch.setattr("app.api.chat.settings.chat_rate_limit_per_minute", 200)
    return client


def _ask(test_client, message: str, locale: str = "en") -> dict:
    response = test_client.post(
        "/api/v1/chat",
        json={"request_id": str(uuid.uuid4()), "locale": locale, "message": message},
    )
    assert response.status_code == 200
    return response.json()


def _override(places: list[ApprovedPlace]) -> None:
    app.dependency_overrides[get_concierge] = lambda: Concierge(
        EraHistorian(RetrievalEngine()), MapExplorer(places)
    )


def test_known_place_returns_location_neighbours_citation_and_allow(demo_client):
    body = _ask(demo_client, "Where is Grand Hall?")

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


def test_place_without_approved_location_produces_no_coordinates_or_route(demo_client):
    _override([ApprovedPlace(
        place_id="store-room", name="Store Room", locale="en",
        approval_status="demo_approved", source_id="store-room-source",
    )])
    try:
        body = _ask(demo_client, "Where is Store Room?")
    finally:
        app.dependency_overrides.pop(get_concierge, None)

    assert body["guard"] == {"decision": "qualify", "reason_code": "not_supported"}
    assert body["answer"]["text"] == "The location of Store Room is not available in approved content."
    assert body["citations"] == []
    for forbidden in ("coordinate", "route", "step-by-step"):
        assert forbidden not in body["answer"]["text"].casefold()


def test_ambiguous_place_name_asks_the_visitor_to_choose(demo_client):
    _override([
        ApprovedPlace(
            place_id="west-gallery", name="West Gallery", aliases=("Gallery",), locale="en",
            approval_status="demo_approved", source_id="west-source", area_name="West Wing",
        ),
        ApprovedPlace(
            place_id="east-gallery", name="East Gallery", aliases=("Gallery",), locale="en",
            approval_status="demo_approved", source_id="east-source", area_name="East Wing",
        ),
    ])
    try:
        body = _ask(demo_client, "Where is Gallery?")
    finally:
        app.dependency_overrides.pop(get_concierge, None)

    assert body["guard"] == {"decision": "clarify", "reason_code": "ambiguous_place"}
    assert body["answer"]["text"] == "Please choose between: West Gallery, East Gallery."
    assert body["citations"] == []


@pytest.mark.parametrize("message", [
    "Give me directions to Grand Hall",
    "How do I get to the Grand Hall?",
    "What is the way to Grand Hall?",
    "Directions to Grand Hall",
])
def test_route_request_redirects_yet_still_gives_the_approved_location(demo_client, message):
    body = _ask(demo_client, message)

    assert body["guard"] == {"decision": "redirect", "reason_code": "directions_not_supported"}
    assert body["answer"]["text"] == (
        "Grand Hall is in the Main Entrance Concourse."
        " Nearby approved places: Hanging Obelisk, Grand Stairs."
        " Step-by-step directions are not available."
    )
    assert body["trace"]["plan"] == [{"specialist": "map_explorer", "status": "ok"}]


def test_arabic_route_request_also_redirects_with_the_location(demo_client):
    body = _ask(demo_client, "كيف أصل إلى البهو العظيم", locale="ar")

    assert body["guard"] == {"decision": "redirect", "reason_code": "directions_not_supported"}
    assert body["answer"]["text"] == (
        "البهو العظيم في بهو المدخل الرئيس."
        " أماكن معتمدة قريبة: المسلة المُعلقة، الدَّرج العظيم."
        " إرشادات السير خطوة بخطوة غير متوفرة."
    )


def test_arabic_answer_carries_no_english_scaffolding(demo_client):
    body = _ask(demo_client, "أين البهو العظيم", locale="ar")

    assert body["answer"]["locale"] == "ar"
    assert body["answer"]["text"] == (
        "البهو العظيم في بهو المدخل الرئيس."
        " أماكن معتمدة قريبة: المسلة المُعلقة، الدَّرج العظيم."
    )
    assert not any("a" <= character.casefold() <= "z" for character in body["answer"]["text"])


def test_arabic_place_without_approved_location(demo_client):
    _override([ApprovedPlace(
        place_id="store-room", name="مخزن", locale="ar",
        approval_status="demo_approved", source_id="store-room-source",
    )])
    try:
        body = _ask(demo_client, "أين مخزن", locale="ar")
    finally:
        app.dependency_overrides.pop(get_concierge, None)

    assert body["guard"] == {"decision": "qualify", "reason_code": "not_supported"}
    assert body["answer"]["text"] == "موقع مخزن غير متوفر في المحتوى المعتمد."


def test_arabic_unknown_place_is_reported_as_unavailable(demo_client):
    body = _ask(demo_client, "أين أبو الهول", locale="ar")

    assert body["guard"] == {"decision": "qualify", "reason_code": "not_supported"}
    assert body["answer"]["text"] == "المكان المطلوب غير متوفر في المحتوى المعتمد."


def test_arabic_ambiguous_place_name_asks_the_visitor_to_choose(demo_client):
    _override([
        ApprovedPlace(
            place_id="west", name="القاعة الغربية", aliases=("قاعة",), locale="ar",
            approval_status="demo_approved", source_id="west-source", area_name="الجناح الغربي",
        ),
        ApprovedPlace(
            place_id="east", name="القاعة الشرقية", aliases=("قاعة",), locale="ar",
            approval_status="demo_approved", source_id="east-source", area_name="الجناح الشرقي",
        ),
    ])
    try:
        body = _ask(demo_client, "أين قاعة", locale="ar")
    finally:
        app.dependency_overrides.pop(get_concierge, None)

    assert body["guard"] == {"decision": "clarify", "reason_code": "ambiguous_place"}
    assert body["answer"]["text"] == "يُرجى الاختيار بين: القاعة الغربية، القاعة الشرقية."


def test_route_request_naming_no_place_keeps_the_plain_redirect(demo_client):
    body = _ask(demo_client, "Give me turn-by-turn directions")

    assert body["guard"] == {"decision": "redirect", "reason_code": "directions_not_supported"}
    assert body["answer"]["text"] == "I can help with GEM topics. Please use the museum map page."
    assert body.get("trace", {}).get("plan", []) == []


@pytest.mark.parametrize("message", [
    "Where is Grand Hall?",
    "Where's Grand Hall?",
    "Where can I find Grand Hall?",
    "Where exactly is Grand Hall?",
    "What is near Grand Hall?",
    "What is next to Grand Hall?",
])
def test_location_taxonomy_extracts_the_place_from_each_phrasing(demo_client, message):
    body = _ask(demo_client, message)

    assert body["trace"]["plan"] == [{"specialist": "map_explorer", "status": "ok"}]
    assert body["answer"]["text"].startswith("Grand Hall is in the Main Entrance Concourse.")


@pytest.mark.parametrize("message", [
    "أين البهو العظيم",
    "أين يوجد البهو العظيم",
    "أين يقع البهو العظيم",
    "ما القريب من البهو العظيم",
])
def test_arabic_location_taxonomy_extracts_the_place(demo_client, message):
    body = _ask(demo_client, message, locale="ar")

    assert body["trace"]["plan"] == [{"specialist": "map_explorer", "status": "ok"}]
    assert body["answer"]["text"].startswith("البهو العظيم في بهو المدخل الرئيس.")


@pytest.mark.parametrize("message,expected", [
    ("Where is Grand Hal?", "Grand Hall"),
    ("Where is Tutankamun Galleries?", "Tutankhamun Galleries"),
    ("Where is Khufu Boats Musem?", "Khufu's Boats Museum"),
])
def test_fuzzy_tier_resolves_one_edit_per_five_characters(demo_client, message, expected):
    body = _ask(demo_client, message)

    assert body["guard"] == {"decision": "allow", "reason_code": "supported"}
    assert body["answer"]["text"].startswith(expected)


def test_fuzzy_tier_does_not_resolve_a_distant_name(demo_client):
    body = _ask(demo_client, "Where is the Hall?")

    assert body["guard"] == {"decision": "qualify", "reason_code": "not_supported"}
    assert body["answer"]["text"] == "The requested place is not available in approved content."


@pytest.mark.asyncio
async def test_two_places_inside_the_fuzzy_budget_are_reported_as_ambiguous():
    places = [
        ApprovedPlace(place_id="a", name="Hall A", locale="en",
                      approval_status="demo_approved", source_id="s-a", area_name="Wing A"),
        ApprovedPlace(place_id="b", name="Hall B", locale="en",
                      approval_status="demo_approved", source_id="s-b", area_name="Wing B"),
    ]

    result = await MapExplorer(places).find_place("Hall C", locale="en", environment="demo")

    assert result.status == "ambiguous"
    assert [candidate.place_id for candidate in result.candidates] == ["a", "b"]


@pytest.mark.asyncio
async def test_exact_alias_wins_before_the_fuzzy_tier_runs():
    places = [
        ApprovedPlace(place_id="exact", name="Hall A", locale="en",
                      approval_status="demo_approved", source_id="s-exact", area_name="Wing A"),
        ApprovedPlace(place_id="near", name="Hall B", locale="en",
                      approval_status="demo_approved", source_id="s-near", area_name="Wing B"),
    ]

    result = await MapExplorer(places).find_place("Hall A", locale="en", environment="demo")

    assert result.status == "ok"
    assert result.place is not None
    assert result.place.place_id == "exact"


def test_location_answer_carries_a_structured_place_block(demo_client):
    body = _ask(demo_client, "Where is Grand Hall?")

    assert body["place"] == {
        "status": "ok",
        "place_id": "grand-hall",
        "name": "Grand Hall",
        "area_name": "Main Entrance Concourse",
        "room_code": None,
        "location_status": "approved",
        "map_position": {"status": "unavailable", "map_x": None, "map_y": None},
        "nearby": [
            {"place_id": "hanging-obelisk", "name": "Hanging Obelisk"},
            {"place_id": "grand-stairs", "name": "Grand Stairs"},
        ],
        "candidates": [],
    }


def test_ambiguous_place_block_carries_candidates_for_quick_replies(demo_client):
    _override([
        ApprovedPlace(
            place_id="west-gallery", name="West Gallery", aliases=("Gallery",), locale="en",
            approval_status="demo_approved", source_id="west-source", area_name="West Wing",
        ),
        ApprovedPlace(
            place_id="east-gallery", name="East Gallery", aliases=("Gallery",), locale="en",
            approval_status="demo_approved", source_id="east-source", area_name="East Wing",
        ),
    ])
    try:
        body = _ask(demo_client, "Where is Gallery?")
    finally:
        app.dependency_overrides.pop(get_concierge, None)

    assert body["place"]["status"] == "ambiguous"
    assert body["place"]["name"] is None
    assert body["place"]["nearby"] == []
    assert [candidate["name"] for candidate in body["place"]["candidates"]] == [
        "West Gallery", "East Gallery",
    ]


def test_unknown_place_block_reports_not_found_without_fields(demo_client):
    body = _ask(demo_client, "Where is the Sphinx?")

    assert body["place"]["status"] == "not_found"
    assert body["place"]["name"] is None
    assert body["place"]["map_position"] is None
    assert body["place"]["nearby"] == []
    assert body["place"]["candidates"] == []
