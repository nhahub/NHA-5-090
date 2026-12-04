"""Concierge routing tests for the first UC-05 history path."""
import pytest

from app.concierge import Concierge
from app.contracts.retrieval import EvidenceItem
from app.contracts.map_explorer import ApprovedPlace
from app.retrieval import RetrievalEngine
from app.specialists.era_historian import EraHistorian
from app.specialists.map_explorer import MapExplorer
from app.specialists.character_guide import CharacterGuide
from app.specialists.tour_planner import AuthoredStop, AuthoredTour
from app.seed_content import approved_seed_evidence


def _historian() -> EraHistorian:
    return EraHistorian(
        RetrievalEngine(
            [
                EvidenceItem(
                    content_id="khufu-content",
                    chunk_id="khufu-chunk",
                    source_id="khufu-source",
                    source_title="Khufu source",
                    source_url="https://example.test/khufu",
                    locale="en",
                    excerpt="Khufu was a king of the Fourth Dynasty.",
                    approval_status="public_approved",
                    museum_scope="gem",
                )
            ]
        )
    )


@pytest.mark.asyncio
async def test_history_question_calls_only_era_historian_once():
    result = await Concierge(_historian()).process_request(
        "Tell me about Khufu.", locale="en", environment="public"
    )

    assert result.intent == "history"
    assert result.status == "ok"
    assert [entry.specialist for entry in result.plan] == ["era_historian"]
    assert result.plan[0].status == "ok"
    assert result.evidence[0].content_id == "khufu-content"
    assert result.answer is not None
    assert result.answer.decision == "allow"
    assert result.answer.citations[0].source_url == "https://example.test/khufu"


@pytest.mark.asyncio
async def test_history_question_without_approved_evidence_is_not_found():
    result = await Concierge(_historian()).process_request(
        "Tell me about Nefertiti.", locale="en", environment="public"
    )

    assert result.intent == "history"
    assert result.status == "not_found"
    assert result.plan[0].status == "not_found"
    assert result.evidence == ()
    assert result.answer is not None
    assert result.answer.decision == "qualify"
    assert result.answer.citations == ()


@pytest.mark.asyncio
async def test_non_history_question_does_not_call_a_specialist():
    result = await Concierge(_historian()).process_request(
        "Can you help?", locale="en", environment="public"
    )

    assert result.intent == "unclear"
    assert result.status == "clarify"
    assert result.plan == ()


def _map_explorer() -> MapExplorer:
    return MapExplorer([
        ApprovedPlace(
            place_id="grand-hall", name="Grand Hall", locale="en",
            approval_status="public_approved", source_id="grand-hall-source", area_name="Atrium", room_code="GH-01",
        )
    ])


@pytest.mark.asyncio
async def test_location_question_calls_only_map_explorer():
    result = await Concierge(_historian(), _map_explorer()).process_request(
        "Where is Grand Hall?", locale="en", environment="public"
    )

    assert result.intent == "location"
    assert result.status == "ok"
    assert [entry.specialist for entry in result.plan] == ["map_explorer"]
    assert result.map_result is not None
    assert result.map_result.place is not None
    assert result.map_result.place.area_name == "Atrium"


@pytest.mark.asyncio
async def test_ambiguous_location_returns_clarify_without_an_answer():
    explorer = MapExplorer([
        ApprovedPlace(place_id="a", name="West Gallery", aliases=("Gallery",), locale="en", approval_status="public_approved", source_id="a"),
        ApprovedPlace(place_id="b", name="East Gallery", aliases=("Gallery",), locale="en", approval_status="public_approved", source_id="b"),
    ])

    result = await Concierge(_historian(), explorer).process_request(
        "Where is Gallery?", locale="en", environment="public"
    )

    assert result.intent == "location"
    assert result.status == "clarify"
    assert result.answer is None
    assert result.map_result is not None
    assert result.map_result.match == "ambiguous"


@pytest.mark.asyncio
async def test_unknown_location_returns_not_found():
    result = await Concierge(_historian(), _map_explorer()).process_request(
        "Where is Gate 3?", locale="en", environment="public"
    )

    assert result.intent == "location"
    assert result.status == "not_found"
    assert result.plan[0].status == "not_found"


@pytest.mark.asyncio
async def test_compound_history_and_location_calls_each_specialist_once():
    result = await Concierge(_historian(), _map_explorer()).process_request(
        "Tell me about Khufu and where is Grand Hall?", locale="en", environment="public"
    )

    assert result.intent == "history_and_location"
    assert result.status == "ok"
    assert [(entry.specialist, entry.status) for entry in result.plan] == [
        ("era_historian", "ok"), ("map_explorer", "ok"),
    ]
    assert result.evidence[0].content_id == "khufu-content"
    assert result.map_result is not None
    assert result.map_result.place is not None
    assert result.map_result.place.place_id == "grand-hall"


@pytest.mark.asyncio
async def test_compound_ambiguous_place_preserves_both_calls_and_clarifies():
    explorer = MapExplorer([
        ApprovedPlace(place_id="a", name="West Gallery", aliases=("Gallery",), locale="en", approval_status="public_approved", source_id="a"),
        ApprovedPlace(place_id="b", name="East Gallery", aliases=("Gallery",), locale="en", approval_status="public_approved", source_id="b"),
    ])

    result = await Concierge(_historian(), explorer).process_request(
        "Tell me about Khufu and where is Gallery?", locale="en", environment="public"
    )

    assert result.intent == "history_and_location"
    assert result.status == "clarify"
    assert [entry.specialist for entry in result.plan] == ["era_historian", "map_explorer"]
    assert result.map_result is not None
    assert result.map_result.match == "ambiguous"


@pytest.mark.asyncio
async def test_selected_character_calls_only_character_guide():
    result = await Concierge(
        _historian(), character_guide=CharacterGuide(RetrievalEngine(approved_seed_evidence()))
    ).process_request(
        "Tell me about your pyramid.", locale="en", environment="public", character_id="khufu"
    )

    assert result.intent == "character_chat"
    assert result.status == "ok"
    assert [(entry.specialist, entry.status) for entry in result.plan] == [("character_guide", "ok")]
    assert result.character_result is not None


@pytest.mark.asyncio
async def test_tour_with_explicit_time_and_interest_calls_only_tour_planner():
    tours = (
        AuthoredTour(
            tour_id="old-kingdom", name="Old Kingdom Highlights", duration_minutes=45,
            interests=("history",), stops=(AuthoredStop(place_id="grand-hall", name="Grand Hall"),),
        ),
    )

    result = await Concierge(_historian(), tours=tours).process_request(
        "I want a tour for 60 minutes and I am interested in history.", locale="en", environment="public"
    )

    assert result.intent == "tour"
    assert result.status == "ok"
    assert [(entry.specialist, entry.status) for entry in result.plan] == [("tour_planner", "ok")]
    assert result.tour_result is not None
    assert result.tour_result.tour is not None
    assert result.tour_result.tour.tour_id == "old-kingdom"


@pytest.mark.asyncio
async def test_tour_missing_interest_or_time_calls_no_specialist_and_clarifies():
    result = await Concierge(_historian()).process_request(
        "I want a tour for 60 minutes.", locale="en", environment="public"
    )

    assert result.intent == "tour"
    assert result.status == "clarify"
    assert result.plan == ()


@pytest.mark.asyncio
async def test_tour_clarification_reports_known_time_and_only_missing_interest():
    result = await Concierge(_historian()).process_request(
        "I want a tour for 60 minutes.", locale="en", environment="public"
    )

    assert result.status == "clarify"
    assert result.tour_known_time_minutes == 60
    assert result.tour_known_interests == ()
    assert result.tour_missing == ("interest",)


@pytest.mark.asyncio
async def test_tour_clarification_reports_known_interest_and_only_missing_time():
    result = await Concierge(_historian()).process_request(
        "I want a tour and I am interested in history.", locale="en", environment="public"
    )

    assert result.status == "clarify"
    assert result.tour_known_time_minutes is None
    assert result.tour_known_interests == ("history",)
    assert result.tour_missing == ("time",)


@pytest.mark.asyncio
async def test_tour_clarification_reports_both_missing_when_nothing_is_known():
    result = await Concierge(_historian()).process_request(
        "I want a tour.", locale="en", environment="public"
    )

    assert result.tour_missing == ("time", "interest")
