"""UC-08 per-stop public response behavior."""
from app.contracts.map_explorer import MapPosition
from app.api.chat import _tour_response
from app.concierge import ConciergeResult, SpecialistPlanEntry
from app.contracts.chat import ChatRequest
from app.specialists.tour_planner import PlannedStop, TourPlan, TourPlanningResponse
from app.contracts.retrieval import EvidenceItem


def test_tour_response_notes_missing_description_and_location() -> None:
    request = ChatRequest(
        request_id="18181818-1818-4818-8818-181818181818",
        locale="en",
        message="I want a tour for 60 minutes and I am interested in history.",
    )
    planner = TourPlanningResponse(
        contract_version="1.0", request_id="request", trace_id="trace", specialist="tour_planner",
        status="ok", message="Here is the History tour.",
        tour=TourPlan(
            tour_id="t-001", name="History tour",
            stops=(PlannedStop(1, "p-001", "Grand Hall", map_position=MapPosition(status="unavailable"), provenance_approved=False),),
        ),
    )
    response = _tour_response(
        request,
        ConciergeResult(
            intent="tour", status="ok", tour_result=planner,
            plan=(SpecialistPlanEntry("tour_planner", "ok"),),
        ),
    )

    assert response.content["guard"] == {"decision": "qualify", "reason_code": "not_supported"}
    assert "No approved description is available for Grand Hall." in response.content["answer"]["text"]
    assert "The location of Grand Hall is not available." in response.content["answer"]["text"]
    assert response.content["tour"]["stops"][0]["location_note"] == "Location is not available."


def test_tour_response_removes_reason_that_fails_provenance() -> None:
    request = ChatRequest(
        request_id="19191919-1919-4919-8919-191919191919", locale="en", message="I want a tour for 60 minutes and I am interested in history."
    )
    evidence = EvidenceItem(
        content_id="content", chunk_id="chunk", source_id="source", source_title="Source", source_url="https://example.test/source",
        locale="en", excerpt="The approved source text.", approval_status="public_approved", museum_scope="gem",
    )
    planner = TourPlanningResponse(
        contract_version="1.0", request_id="request", trace_id="trace", specialist="tour_planner", status="ok", message="",
        tour=TourPlan("t-001", "History tour", (PlannedStop(1, "p-001", "Grand Hall", "Invented reason.", (evidence,), provenance_approved=False),)),
    )
    response = _tour_response(request, ConciergeResult(intent="tour", status="ok", tour_result=planner))

    assert response.content["status"] == "partial"
    assert response.content["tour"]["stops"][0]["reason"] is None
    assert response.content["tour"]["stops"][0]["evidence"] == []
