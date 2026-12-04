"""UC-08 deterministic authored-tour selection tests."""
import pytest

from app.contracts.retrieval import EvidenceItem
from app.retrieval import RetrievalEngine
from app.specialists.tour_planner import (
    AuthoredStop,
    AuthoredTour,
    ConversationMessage,
    TourPlanner,
    TourPlanningRequest,
)


def tour(
    tour_id: str,
    duration: int,
    interests: tuple[str, ...],
) -> AuthoredTour:
    return AuthoredTour(
        tour_id=tour_id,
        name=tour_id,
        duration_minutes=duration,
        interests=interests,
        stops=(AuthoredStop(place_id=f"{tour_id}-stop", name="A stop"),),
    )


def test_selects_highest_interest_match_before_duration() -> None:
    shorter_better_match = tour("t-001", 45, ("history", "architecture"))
    longer_lower_match = tour("t-002", 60, ("history",))

    selected = TourPlanner.select_tour(
        [longer_lower_match, shorter_better_match],
        time_minutes=60,
        interests=["History", "architecture"],
    )

    assert selected == shorter_better_match


def test_breaks_equal_interest_match_by_longest_fitting_duration() -> None:
    assert TourPlanner.select_tour(
        [tour("t-001", 30, ("history",)), tour("t-002", 45, ("history",))],
        time_minutes=60,
        interests=["history"],
    ).tour_id == "t-002"


def test_breaks_complete_tie_by_lowest_tour_id() -> None:
    assert TourPlanner.select_tour(
        [tour("t-010", 45, ("history",)), tour("t-002", 45, ("history",))],
        time_minutes=60,
        interests=["history"],
    ).tour_id == "t-002"


def test_excludes_tours_that_do_not_fit_or_match() -> None:
    assert TourPlanner.select_tour(
        [tour("too-long", 61, ("history",)), tour("wrong-interest", 30, ("art",))],
        time_minutes=60,
        interests=["history"],
    ) is None


def test_keeps_authored_stop_order_unchanged() -> None:
    original = AuthoredTour(
        tour_id="t-001",
        name="History tour",
        duration_minutes=30,
        interests=("history",),
        stops=(
            AuthoredStop("p-2", "Second in id, first in tour"),
            AuthoredStop("p-1", "First in id, second in tour"),
        ),
    )

    assert TourPlanner.select_tour(
        [original], time_minutes=30, interests=["history"]
    ).stops == original.stops


def test_rejects_negative_time() -> None:
    with pytest.raises(ValueError, match="must not be negative"):
        TourPlanner.select_tour([], time_minutes=-1, interests=["history"])


def test_accepts_concierge_supplied_chat_and_specialist_context() -> None:
    request = TourPlanningRequest(
        request_id="request-1",
        trace_id="trace-1",
        locale="en",
        time_minutes=45,
        interests=("history",),
        conversation=(
            ConversationMessage("visitor", "I have 45 minutes."),
            ConversationMessage(
                "specialist",
                "The visitor is interested in history.",
                specialist="era_historian",
            ),
        ),
    )

    assert TourPlanner.select_for_request(
        [tour("t-001", 45, ("history",))], request
    ).tour_id == "t-001"


def test_incomplete_concierge_request_has_no_selection() -> None:
    request = TourPlanningRequest(
        request_id="request-1",
        trace_id="trace-1",
        locale="en",
        time_minutes=None,
        interests=("history",),
        conversation=(ConversationMessage("visitor", "Suggest a history tour."),),
    )

    assert TourPlanner.select_for_request([tour("t-001", 45, ("history",))], request) is None


def test_contract_clarifies_each_missing_criterion() -> None:
    request = TourPlanningRequest(
        request_id="request-1",
        trace_id="trace-1",
        locale="en",
        time_minutes=None,
        interests=(),
    )

    response = TourPlanner.plan([], request)

    assert response.status == "clarify"
    assert response.clarify_fields == ("time", "interest")
    assert response.tour is None
    assert request.to_contract()["deadline_ms"] == 5000


def test_contract_reports_available_durations_when_no_tour_fits_time() -> None:
    request = TourPlanningRequest(
        request_id="request-1",
        trace_id="trace-1",
        locale="en",
        time_minutes=20,
        interests=("history",),
    )

    response = TourPlanner.plan(
        [tour("t-001", 60, ("history",)), tour("t-002", 45, ("history",))], request
    )

    assert response.status == "not_found"
    assert response.available_durations == (45, 60)
    assert response.message == "No authored tour fits the available time."


def test_contract_returns_only_authored_stops_in_authored_order() -> None:
    request = TourPlanningRequest(
        request_id="request-1",
        trace_id="trace-1",
        locale="en",
        time_minutes=45,
        interests=("history",),
    )
    authored = AuthoredTour(
        tour_id="t-001",
        name="History tour",
        duration_minutes=45,
        interests=("history",),
        stops=(AuthoredStop("p-2", "First"), AuthoredStop("p-1", "Second")),
    )

    response = TourPlanner.plan([authored], request)

    assert response.status == "ok"
    assert response.contract_version == "1.0"
    assert response.tour is not None
    assert [(stop.order, stop.place_id) for stop in response.tour.stops] == [
        (1, "p-2"),
        (2, "p-1"),
    ]
    assert all(stop.reason is None and not stop.evidence for stop in response.tour.stops)
    contract = response.to_contract()
    assert contract["data"]["tour_id"] == "t-001"
    assert contract["data"]["stops"][0]["evidence"] == []
    assert contract["citations"] == []
    assert contract["error"] is None


@pytest.mark.asyncio
async def test_enriches_each_stop_with_approved_evidence_without_changing_itinerary() -> None:
    request = TourPlanningRequest(
        request_id="request-1", trace_id="trace-1", locale="en", time_minutes=45, interests=("history",)
    )
    authored = AuthoredTour(
        tour_id="t-001", name="History tour", duration_minutes=45, interests=("history",),
        stops=(AuthoredStop("hall", "Grand Hall"), AuthoredStop("obelisk", "Hanging Obelisk")),
    )
    evidence = (
        EvidenceItem(
            content_id="hall", chunk_id="hall-1", source_id="gem-guide", source_title="GEM guide",
            source_url="https://example.test/gem-guide", locale="en",
            excerpt="Grand Hall introduces visitors to the museum's collection.",
            approval_status="public_approved", museum_scope="gem",
        ),
        EvidenceItem(
            content_id="obelisk", chunk_id="obelisk-1", source_id="gem-guide", source_title="GEM guide",
            source_url="https://example.test/gem-guide", locale="en",
            excerpt="The Hanging Obelisk is displayed at the museum entrance.",
            approval_status="public_approved", museum_scope="gem",
        ),
    )

    response = await TourPlanner.enrich_stop_reasons(
        TourPlanner.plan([authored], request),
        retrieval=RetrievalEngine(evidence), locale="en", environment="public",
    )

    assert response.tour is not None
    assert [(stop.order, stop.place_id) for stop in response.tour.stops] == [(1, "hall"), (2, "obelisk")]
    assert [stop.reason for stop in response.tour.stops] == [item.excerpt for item in evidence]
    assert all(stop.evidence for stop in response.tour.stops)


@pytest.mark.asyncio
async def test_enrichment_uses_authored_place_id_and_marks_unavailable_location() -> None:
    request = TourPlanningRequest(
        request_id="request-1", trace_id="trace-1", locale="en", time_minutes=45, interests=("history",)
    )
    authored = AuthoredTour(
        tour_id="t-001", name="History tour", duration_minutes=45, interests=("history",),
        stops=(AuthoredStop("place-42", "A name that does not occur in the evidence"),),
    )
    evidence = EvidenceItem(
        content_id="content-42", chunk_id="chunk-42", source_id="source-42", source_title="Approved source",
        source_url="https://example.test/source", locale="en", excerpt="Approved description for this place.",
        approval_status="public_approved", museum_scope="gem", place_id="place-42",
    )

    response = await TourPlanner.enrich_stop_reasons(
        TourPlanner.plan([authored], request),
        retrieval=RetrievalEngine([evidence]),
        locale="en",
        environment="public",
        location_statuses={"place-42": "unavailable"},
    )

    assert response.tour is not None
    assert response.tour.stops[0].reason == "Approved description for this place."
    assert response.tour.stops[0].evidence[0].content_id == "content-42"
    assert response.tour.stops[0].map_position is not None
    assert response.tour.stops[0].map_position.status == "unavailable"
