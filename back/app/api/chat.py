"""Public API boundary for Concierge chat requests."""
import asyncio
from collections.abc import AsyncGenerator
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.concierge import Concierge
from app.composition import compose_llm_history_candidate, compose_llm_translation
from app.config import settings
from app.contracts.chat import ChatRequest, ErrorBody, ErrorResponse
from app.conversation_repository import (
    ConversationRepository, InMemoryConversationRepository, PostgresConversationRepository,
)
from app.guard import Guard, InputGuardResult
from app.fallback import FallbackHandler
from app.idempotency import IdempotencyState, PostgresIdempotencyStore, StoredResponse
from app.logging import ChatTraceEvent, ProviderFailureEvent, write_chat_trace, write_provider_failure
from app.llm import LLMClient
from app.retrieval import PostgresRetrievalEngine, RetrievalEngine
from app.rate_limit import PostgresSlidingWindowRateLimiter, SlidingWindowRateLimiter
from app.seed_content import approved_seed_evidence
from app.seed_places import approved_seed_places
from app.specialists.era_historian import EraHistorian
from app.specialists.character_guide import CharacterGuide
from app.specialists.map_explorer import MapExplorer
from app.specialists.tour_planner import ConversationMessage
from app.uc10_adapters import (
    EraHistorianAdapter,
    FallbackAdapter,
    GuardAdapter,
    LLMCompositionAdapter,
    MapExplorerAdapter,
)
from app.uc10_concierge import (
    CompoundConcierge,
    Config as UC10Config,
    HISTORIAN as UC10_HISTORIAN,
    MAP as UC10_MAP,
    Question as UC10Question,
)
from app.tour_repository import InMemoryTourRepository, PostgresTourRepository

router = APIRouter(prefix="/api/v1", tags=["chat"])
# In-memory adapter is retained for isolated unit/API tests; production injects PostgreSQL below.
rate_limiter = SlidingWindowRateLimiter(limit=settings.chat_rate_limit_per_minute, window_seconds=60)
seed_conversation_repository = InMemoryConversationRepository()

CHARACTER_METADATA = {
    "khufu": {"id": "khufu", "name": "Khufu", "label": "role-play", "era": "Old Kingdom"},
    "ahmose-i": {"id": "ahmose-i", "name": "Ahmose I", "label": "role-play", "era": "Early New Kingdom"},
    "cleopatra-vii": {"id": "cleopatra-vii", "name": "Cleopatra VII", "label": "role-play", "era": "Ptolemaic Period"},
}


def seed_map_explorer() -> MapExplorer:
    """Build the Map Explorer over the approved seed places until a repository exists."""
    return MapExplorer(approved_seed_places(), max_nearby=settings.max_nearby_places)


async def _character_guide(default_retrieval) -> CharacterGuide:
    """Character Guide over the configured retrieval: the existing one, or the merged UC-7 corpus."""
    if settings.character_retrieval_backend != "uc7":
        return CharacterGuide(default_retrieval)
    from app.uc7 import corpus as uc7_corpus
    from app.uc7.factory import get_uc7_engine

    engine = await asyncio.to_thread(get_uc7_engine)     # first call loads the model / indexes; later calls are cached
    return CharacterGuide(engine, extra_out_of_era=uc7_corpus.out_of_era_for)


async def get_concierge() -> AsyncGenerator[Concierge, None]:
    """Build Concierge with the configured seed or PostgreSQL retrieval adapter."""
    if settings.content_retrieval_backend == "seed":
        retrieval = RetrievalEngine(approved_seed_evidence())
        yield Concierge(
            EraHistorian(retrieval),
            map_explorer=seed_map_explorer(),
            character_guide=await _character_guide(retrieval),
            tour_retrieval=retrieval,
            tour_repository=InMemoryTourRepository(),
            conversation_repository=seed_conversation_repository,
        )
        return

    from app.db import get_db_session

    async for session in get_db_session():
        retrieval = PostgresRetrievalEngine(session)
        yield Concierge(
            EraHistorian(retrieval),
            map_explorer=seed_map_explorer(),
            character_guide=await _character_guide(retrieval),
            tour_retrieval=retrieval,
            tour_repository=PostgresTourRepository(session),
            conversation_repository=PostgresConversationRepository(session),
        )


def provider_is_available(llm_client: LLMClient | None = None) -> bool:
    """Report configuration readiness without sending a health-check request."""
    if not settings.llm_generation_enabled:
        return True
    return (llm_client or LLMClient()).is_configured


def get_llm_client() -> LLMClient:
    """Provide the configured candidate generator; it is used only when enabled."""
    return LLMClient()


async def get_idempotency_store() -> AsyncGenerator[PostgresIdempotencyStore, None]:
    """Use PostgreSQL so idempotency survives workers and process restarts."""
    from app.db import get_db_session

    async for session in get_db_session():
        yield PostgresIdempotencyStore(session, window_seconds=settings.idempotency_window_seconds)


async def get_rate_limit_store() -> AsyncGenerator[PostgresSlidingWindowRateLimiter, None]:
    """Share the visitor request window across application instances in PostgreSQL."""
    from app.db import get_db_session

    async for session in get_db_session():
        yield PostgresSlidingWindowRateLimiter(
            session,
            limit=settings.chat_rate_limit_per_minute,
            window_seconds=60,
        )


@router.get("/health")
async def chat_health() -> dict[str, str]:
    """Health endpoint placeholder for chat router."""
    return {"status": "ok", "router": "chat"}


def _contract_error(
    request: ChatRequest,
    *,
    trace_id: UUID,
    code: str,
    message: str,
) -> JSONResponse:
    write_chat_trace(
        ChatTraceEvent(
            request_id=str(request.request_id),
            trace_id=str(trace_id),
            input_kind=request.input,
            message_length=len(request.message),
            plan=(),
            guard_decision=None,
            guard_reason_code=None,
            status=None,
            error_code=code,
        )
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=ErrorResponse(
            request_id=request.request_id,
            trace_id=trace_id,
            error=ErrorBody(code=code, message=message),
        ).model_dump(mode="json", exclude_none=True),
    )


def _error_content(
    request: ChatRequest, *, trace_id: UUID, code: str, message: str
) -> dict[str, object]:
    return ErrorResponse(
        request_id=request.request_id,
        trace_id=trace_id,
        error=ErrorBody(code=code, message=message),
    ).model_dump(mode="json", exclude_none=True)


def _attach_trace_id(response: StoredResponse, trace_id: UUID) -> StoredResponse:
    """Attach the server-generated correlation ID to this response."""
    response.content["trace_id"] = str(trace_id)
    return response


def _rate_limit_key(request: Request) -> str:
    """Use session identity where available; otherwise include the caller's IP."""
    session_id = request.headers.get("x-session-id")
    client_ip = request.client.host if request.client else "unknown"
    return f"session:{session_id}:ip:{client_ip}" if session_id else f"ip:{client_ip}"


def _write_trace(request: ChatRequest, response: StoredResponse) -> None:
    """Write a single privacy-safe event from response metadata, never raw content."""
    payload = response.content
    guard = payload.get("guard") if isinstance(payload.get("guard"), dict) else {}
    trace = payload.get("trace") if isinstance(payload.get("trace"), dict) else {}
    plan = trace.get("plan") if isinstance(trace.get("plan"), list) else []
    error = payload.get("error") if isinstance(payload.get("error"), dict) else {}
    write_chat_trace(
        ChatTraceEvent(
            request_id=str(request.request_id),
            trace_id=str(payload.get("trace_id", request.request_id)),
            input_kind=request.input,
            message_length=len(request.message),
            plan=tuple(
                {"specialist": str(item.get("specialist")), "status": str(item.get("status"))}
                for item in plan
                if isinstance(item, dict)
            ),
            guard_decision=guard.get("decision") if isinstance(guard, dict) else None,
            guard_reason_code=guard.get("reason_code") if isinstance(guard, dict) else None,
            status=payload.get("status") if isinstance(payload.get("status"), str) else None,
            error_code=error.get("code") if isinstance(error, dict) else None,
        )
    )


def _guard_response(request: ChatRequest, result: InputGuardResult) -> StoredResponse:
    """Build the public no-specialist response for an input Guard decision."""
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": "ok",
            "answer": {"text": result.answer, "locale": request.locale, "translation_status": "original"},
            "citations": [],
            "guard": {"decision": result.decision, "reason_code": result.reason_code},
            "trace": {"plan": []},
            "proposed_actions": [],
        },
    )


async def _history_response(
    request: ChatRequest, result, llm_client: LLMClient, *, trace_id: UUID
) -> StoredResponse:
    """Serialize the composed history result after its provenance check."""
    assert result.answer is not None
    answer = result.answer
    provider_failed = False
    if (
        settings.llm_translation_enabled
        and answer.decision == "qualify"
        and not answer.claims
        and result.evidence
        and request.locale == "ar"
    ):
        if not llm_client.is_configured:
            return StoredResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=_error_content(
                    request,
                    trace_id=trace_id,
                    code="service_unavailable",
                    message="The Concierge is temporarily unavailable. Try again later.",
                ),
            )
        translation_provider_failed = False

        def log_translation_provider_failure(error_code: Literal["timeout", "provider_error"]) -> None:
            nonlocal translation_provider_failed
            translation_provider_failed = True
            write_provider_failure(
                ProviderFailureEvent(
                    request_id=str(request.request_id),
                    trace_id=str(trace_id),
                    provider=llm_client.provider,
                    error_code=error_code,
                )
            )

        translated = await compose_llm_translation(
            result.evidence,
            locale=request.locale,
            generator=llm_client,
            on_provider_failure=log_translation_provider_failure,
        )
        if translated is not None:
            answer = translated
        elif translation_provider_failed:
            return StoredResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=_error_content(
                    request,
                    trace_id=trace_id,
                    code="service_unavailable",
                    message="The Concierge is temporarily unavailable. Try again later.",
                ),
            )
    if settings.llm_generation_enabled and llm_client.is_configured:
        candidate_provider_failed = False

        def log_candidate_provider_failure(error_code: Literal["timeout", "provider_error"]) -> None:
            nonlocal candidate_provider_failed
            candidate_provider_failed = True
            write_provider_failure(
                ProviderFailureEvent(
                    request_id=str(request.request_id),
                    trace_id=str(trace_id),
                    provider=llm_client.provider,
                    error_code=error_code,
                )
            )

        answer = await compose_llm_history_candidate(
            answer,
            result.evidence,
            generator=llm_client,
            on_provider_failure=log_candidate_provider_failure,
        )
        provider_failed = provider_failed or candidate_provider_failed
    safety = Guard.check_output_safety(answer.text)
    if safety.decision == "block":
        return _blocked_output_response(request, safety.reason_code)
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": "degraded" if provider_failed else "ok",
            "answer": {
                "text": (
                    f"{answer.text}\n\nThe Concierge is temporarily limited. Please try again."
                    if provider_failed else answer.text
                ),
                "locale": request.locale,
                "translation_status": answer.translation_status,
            },
            "citations": [
                {
                    "citation_id": citation.citation_id,
                    "title": citation.title,
                    "source_url": citation.source_url,
                    "locale": citation.locale,
                }
                for citation in answer.citations
            ],
            "guard": {
                "decision": answer.decision,
                "reason_code": answer.reason_code,
            },
            "trace": {
                "plan": [
                    {"specialist": entry.specialist, "status": entry.status} for entry in result.plan
                ]
            },
            "proposed_actions": [{"type": "retry"}] if provider_failed else [],
        },
    )


def _blocked_output_response(request: ChatRequest, reason_code: str) -> StoredResponse:
    """Return a fixed refusal instead of a failed output candidate."""
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": "ok",
            "answer": {
                "text": "I can’t help with that request.",
                "locale": request.locale,
                "translation_status": "original",
            },
            "citations": [],
            "guard": {"decision": "block", "reason_code": reason_code},
            "trace": {"plan": []},
            "proposed_actions": [],
        },
    )


def _degraded_history_response(request: ChatRequest, result) -> StoredResponse | None:
    """Serialize approved static history evidence with the required limitation notice."""
    if result.intent != "history" or result.answer is None or result.answer.decision != "allow":
        return None
    citations = [
        {
            "citation_id": citation.citation_id,
            "title": citation.title,
            "source_url": citation.source_url,
            "locale": citation.locale,
        }
        for citation in result.answer.citations
    ]
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": "degraded",
            "answer": {
                "text": f"{result.answer.text}\n\nThe Concierge is temporarily limited. Please try again.",
                "locale": request.locale,
                "translation_status": result.answer.translation_status,
            },
            "citations": citations,
            "guard": {"decision": "allow", "reason_code": "supported"},
            "trace": {"plan": [{"specialist": entry.specialist, "status": entry.status} for entry in result.plan]},
            "proposed_actions": [{"type": "retry"}],
        },
    )


_LOCATION_TEXT = {
    "en": {
        "in_area_room": "in the {area}, room {room}",
        "in_area": "in the {area}",
        "in_room": "in room {room}",
        "located": "{name} is {phrase}.",
        "nearby": " Nearby approved places: {names}.",
        "separator": ", ",
        "place_unavailable": "The location of {name} is not available in approved content.",
        "place_not_found": "The requested place is not available in approved content.",
        "location_not_found": "The requested location is not available in approved content.",
        "choose": "Please choose between: {choices}.",
        "no_directions": " Step-by-step directions are not available.",
    },
    "ar": {
        "in_area_room": "في {area}، غرفة {room}",
        "in_area": "في {area}",
        "in_room": "في غرفة {room}",
        "located": "{name} {phrase}.",
        "nearby": " أماكن معتمدة قريبة: {names}.",
        "separator": "، ",
        "place_unavailable": "موقع {name} غير متوفر في المحتوى المعتمد.",
        "place_not_found": "المكان المطلوب غير متوفر في المحتوى المعتمد.",
        "location_not_found": "الموقع المطلوب غير متوفر في المحتوى المعتمد.",
        "choose": "يُرجى الاختيار بين: {choices}.",
        "no_directions": " إرشادات السير خطوة بخطوة غير متوفرة.",
    },
}


def _location_phrase(place, locale: str) -> str:
    """Render the approved textual location in the visitor locale, inventing no position."""
    text = _LOCATION_TEXT[locale]
    if place.area_name and place.room_code:
        return text["in_area_room"].format(area=place.area_name, room=place.room_code)
    if place.area_name:
        return text["in_area"].format(area=place.area_name)
    return text["in_room"].format(room=place.room_code)


def _place_block(map_result) -> dict:
    """Expose the deterministic place data so a client can render it without parsing prose."""
    place = map_result.place
    position = place.map_position if place else None
    return {
        "status": map_result.status,
        "place_id": place.place_id if place else None,
        "name": place.name if place else None,
        "area_name": place.area_name if place else None,
        "room_code": place.room_code if place else None,
        "location_status": place.location_status if place else None,
        "map_position": {
            "status": position.status,
            "map_x": position.map_x,
            "map_y": position.map_y,
        } if position else None,
        "nearby": [{"place_id": item.place_id, "name": item.name} for item in map_result.nearby],
        "candidates": [{"place_id": item.place_id, "name": item.name} for item in map_result.candidates],
    }


def _location_response(request: ChatRequest, result, *, directions: bool = False) -> StoredResponse:
    """Serialize deterministic Map Explorer data without adding inferred location facts."""
    assert result.map_result is not None
    map_result = result.map_result
    strings = _LOCATION_TEXT[request.locale]
    if result.status == "clarify":
        choices = strings["separator"].join(candidate.name for candidate in map_result.candidates)
        text = strings["choose"].format(choices=choices)
        decision, reason_code, citations = "clarify", "ambiguous_place", []
    elif result.status == "not_found":
        text = strings["place_not_found"]
        decision, reason_code, citations = "qualify", "not_supported", []
    else:
        assert map_result.place is not None
        place = map_result.place
        if place.location_status == "unavailable":
            text = strings["place_unavailable"].format(name=place.name)
            decision, reason_code = "qualify", "not_supported"
        else:
            text = strings["located"].format(
                name=place.name, phrase=_location_phrase(place, request.locale)
            )
            if map_result.nearby:
                nearby_names = strings["separator"].join(nearby.name for nearby in map_result.nearby)
                text += strings["nearby"].format(names=nearby_names)
            decision, reason_code = "allow", "supported"
        citations = [
            {
                "citation_id": "c1",
                "title": map_result.source_title,
                "source_url": map_result.source_url,
                "locale": map_result.source_locale,
            }
        ] if map_result.source_ids and map_result.source_title and map_result.source_url and map_result.source_locale else []

    if directions and result.status != "clarify":
        text += strings["no_directions"]
        decision, reason_code = "redirect", "directions_not_supported"

    safety = Guard.check_output_safety(text)
    if safety.decision == "block":
        return _blocked_output_response(request, safety.reason_code)
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": "ok",
            "answer": {"text": text, "locale": request.locale, "translation_status": "original"},
            "citations": citations,
            "place": _place_block(map_result),
            "guard": {"decision": decision, "reason_code": reason_code},
            "trace": {"plan": [{"specialist": entry.specialist, "status": entry.status} for entry in result.plan]},
            "proposed_actions": [],
        },
    )


def _compound_response(request: ChatRequest, result, *, directions: bool = False) -> StoredResponse:
    """Combine already-checked historical claims with deterministic place data."""
    assert result.answer is not None
    assert result.map_result is not None
    history = result.answer
    map_result = result.map_result
    citations = [
        {
            "citation_id": citation.citation_id,
            "title": citation.title,
            "source_url": citation.source_url,
            "locale": citation.locale,
        }
        for citation in history.citations
    ]
    strings = _LOCATION_TEXT[request.locale]
    if result.status == "clarify":
        choices = strings["separator"].join(candidate.name for candidate in map_result.candidates)
        text = f"{history.text}\n\n" + strings["choose"].format(choices=choices)
        decision, reason_code = "clarify", "ambiguous_place"
    elif map_result.place is None or map_result.place.location_status == "unavailable":
        location_text = strings["location_not_found"]
        text = f"{history.text}\n\n{location_text}"
        decision = "qualify"
        reason_code = "not_supported"
    else:
        location_text = strings["located"].format(
            name=map_result.place.name,
            phrase=_location_phrase(map_result.place, request.locale),
        )
        if map_result.nearby:
            nearby_names = strings["separator"].join(nearby.name for nearby in map_result.nearby)
            location_text += strings["nearby"].format(names=nearby_names)
        text = f"{history.text}\n\n{location_text}"
        if map_result.source_ids and map_result.source_title and map_result.source_url and map_result.source_locale:
            citations.append(
                {
                    "citation_id": f"c{len(citations) + 1}",
                    "title": map_result.source_title,
                    "source_url": map_result.source_url,
                    "locale": map_result.source_locale,
                }
            )
        decision = "allow" if history.decision == "allow" else "qualify"
        reason_code = "supported" if decision == "allow" else "not_supported"

    if directions and result.status != "clarify":
        text += strings["no_directions"]
        decision, reason_code = "redirect", "directions_not_supported"

    safety = Guard.check_output_safety(text)
    if safety.decision == "block":
        return _blocked_output_response(request, safety.reason_code)
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": "ok",
            "answer": {
                "text": text,
                "locale": request.locale,
                "translation_status": history.translation_status,
            },
            "citations": citations,
            "place": _place_block(map_result),
            "guard": {"decision": decision, "reason_code": reason_code},
            "trace": {"plan": [{"specialist": entry.specialist, "status": entry.status} for entry in result.plan]},
            "proposed_actions": [],
        },
    )


def _tour_clarification_text(result, *, locale: str = "en") -> str:
    """Ask only for the missing tour criterion, keeping what the visitor already said.

    The wording keeps "tour" plus "time" or "interest" so the Concierge can
    recognise the visitor's next message as the reply to this question.
    """
    missing = tuple(result.tour_missing)
    known_time = result.tour_known_time_minutes
    known_interests = tuple(result.tour_known_interests)
    if locale == "ar":
        if missing == ("interest",) and known_time is not None:
            return f"حسنًا، لديك {known_time} دقيقة للجولة. ما الموضوعات التي تهمك؟"
        if missing == ("time",) and known_interests:
            interests = "، ".join(known_interests)
            return f"حسنًا، أنت مهتم بـ {interests}. كم من الوقت لديك للجولة؟"
        return "كم من الوقت لديك للجولة، وما الموضوعات التي تهمك؟"
    if missing == ("interest",) and known_time is not None:
        return f"Got it, {known_time} minutes for your tour. What interests you?"
    if missing == ("time",) and known_interests:
        return (
            f"Got it, you are interested in {', '.join(known_interests)}. "
            "How much time do you have for your tour?"
        )
    return "Please tell me how much time you have and what interests you for a tour."


def _tour_response(request: ChatRequest, result) -> StoredResponse:
    """Expose authored stops, qualifying only when approved evidence is missing."""
    citations: list[dict[str, str]] = []
    if result.status == "clarify":
        text = _tour_clarification_text(result, locale=request.locale)
        decision, reason_code, tour, response_status = "clarify", "needs_clarification", None, "ok"
    else:
        assert result.tour_result is not None
        planner_result = result.tour_result
        if planner_result.status == "not_found":
            durations = ", ".join(str(duration) for duration in planner_result.available_durations)
            text = planner_result.message + (f" Available durations: {durations} minutes." if durations else "")
            decision, reason_code, tour, response_status = "qualify", "not_supported", None, "ok"
        else:
            assert planner_result.tour is not None

            tour = {
                "tour_id": planner_result.tour.tour_id,
                "name": planner_result.tour.name,
                "stops": [
                    {
                        "order": stop.order,
                        "place_id": stop.place_id,
                        "name": stop.name,
                        "reason": (
                            stop.reason
                            if stop.reason is not None and bool(stop.evidence) and stop.provenance_approved
                            else None
                        ),
                        "evidence": [
                            {"content_id": item.content_id, "chunk_id": item.chunk_id, "locale": item.locale}
                            for item in stop.evidence
                        ] if (
                            stop.reason is not None and bool(stop.evidence) and stop.provenance_approved
                        ) else [],
                        **({"location_note": "Location is not available."}
                           if stop.map_position and stop.map_position.status == "unavailable" else {}),
                    }
                    for stop in planner_result.tour.stops
                ],
            }
            all_reasons_supported = bool(planner_result.tour.stops) and all(
                stop.provenance_approved and stop.reason is not None and bool(stop.evidence)
                for stop in planner_result.tour.stops
            )
            seen_sources: set[tuple[str, str]] = set()
            for stop in planner_result.tour.stops:
                if stop.reason is None or not stop.evidence or not stop.provenance_approved:
                    continue
                for evidence in stop.evidence:
                    source_key = (evidence.source_id, evidence.source_url)
                    if source_key in seen_sources:
                        continue
                    seen_sources.add(source_key)
                    citations.append(
                        {
                            "citation_id": f"c{len(citations) + 1}",
                            "title": evidence.source_title,
                            "source_url": evidence.source_url,
                            "locale": evidence.source_locale,
                        }
                    )
            if all_reasons_supported:
                text = f"Here is the {planner_result.tour.name} tour."
                decision, reason_code, response_status = "allow", "supported", "ok"
            else:
                notes = []
                for stop in planner_result.tour.stops:
                    if (
                        stop.reason is None
                        or not stop.evidence
                        or not stop.provenance_approved
                    ):
                        notes.append(f"No approved description is available for {stop.name}.")
                    if stop.map_position and stop.map_position.status == "unavailable":
                        notes.append(f"The location of {stop.name} is not available.")
                text = f"Here is the {planner_result.tour.name} tour. " + " ".join(notes)
                decision, reason_code, response_status = "qualify", "not_supported", "partial"

    safety = Guard.check_output_safety(text)
    if safety.decision == "block":
        return _blocked_output_response(request, safety.reason_code)

    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": response_status,
            "answer": {"text": text, "locale": request.locale, "translation_status": "original"},
            "citations": citations,
            "guard": {"decision": decision, "reason_code": reason_code},
            "trace": {"plan": [{"specialist": entry.specialist, "status": entry.status} for entry in result.plan]},
            "proposed_actions": [],
            "tour": tour,
        },
    )


def _character_response(request: ChatRequest, result) -> StoredResponse:
    """Expose a sourced in-era character response, or an honest partial state."""
    assert request.character_id is not None
    assert result.character_result is not None
    character = CHARACTER_METADATA[request.character_id]
    guide_result = result.character_result
    if guide_result.status == "out_of_era":
        if request.character_id == "khufu":
            text = (
                "I am Khufu, and I cannot know about that time. "
                "I can speak about the Great Pyramid of Giza and my era instead."
            )
        elif request.character_id == "ahmose-i":
            text = (
                "I am Ahmose I, and I cannot know about that time. "
                "I can speak about my reign and the Early New Kingdom instead."
            )
        else:
            text = (
                "I am Cleopatra VII, and I cannot know about that time. "
                "I can speak about my reign and Ptolemaic Egypt instead."
            )
        decision, reason_code, response_status, citations, translation_status = (
            "redirect", "out_of_era", "ok", [], "original"
        )
    elif guide_result.status == "ok" and guide_result.answer is not None:
        answer = guide_result.answer
        text = f"Role-play as {character['name']}:\n\n{answer.text}"
        decision, reason_code, response_status = answer.decision, answer.reason_code, "ok"
        citations = [
            {"citation_id": citation.citation_id, "title": citation.title, "source_url": citation.source_url, "locale": citation.locale}
            for citation in answer.citations
        ]
        translation_status = answer.translation_status
    else:
        text = (
            f"You are speaking with {character['name']} in role-play. "
            "Character answers are not available yet."
        )
        decision, reason_code, response_status, citations, translation_status = (
            "qualify", "not_supported", "partial", [], "original"
        )
    safety = Guard.check_output_safety(text)
    if safety.decision == "block":
        return _blocked_output_response(request, safety.reason_code)
    return StoredResponse(
        status_code=status.HTTP_200_OK,
        content={
            "contract_version": "1.0",
            "request_id": str(request.request_id),
            "trace_id": str(request.request_id),
            "status": response_status,
            "answer": {"text": text, "locale": request.locale, "translation_status": translation_status},
            "character": {key: value for key, value in character.items() if key != "name"},
            "citations": citations,
            "guard": {"decision": decision, "reason_code": reason_code},
            "trace": {"plan": [{"specialist": entry.specialist, "status": entry.status} for entry in result.plan]},
            "proposed_actions": [],
        },
    )


@router.post("/chat", response_model=None)
async def post_chat(
    request: ChatRequest,
    raw_request: Request,
    concierge: Concierge = Depends(get_concierge),
    llm_client: LLMClient = Depends(get_llm_client),
    rate_limit_store: PostgresSlidingWindowRateLimiter = Depends(get_rate_limit_store),
    idempotency_store: PostgresIdempotencyStore = Depends(get_idempotency_store),
) -> JSONResponse:
    """Validate the public contract before later Concierge stages are added."""
    trace_id = uuid4()
    if not request.message.strip():
        return _contract_error(
            request,
            trace_id=trace_id,
            code="invalid_input",
            message="Message must not be empty.",
        )
    if len(request.message) > settings.max_chat_message_length:
        return _contract_error(
            request,
            trace_id=trace_id,
            code="message_too_long",
            message="Message exceeds the configured maximum length.",
        )
    retry_after = await rate_limit_store.check(_rate_limit_key(raw_request))
    if retry_after is not None:
        response = StoredResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content=ErrorResponse(
                request_id=request.request_id,
                trace_id=trace_id,
                error=ErrorBody(
                    code="rate_limited",
                    message="Too many requests. Try again later.",
                    retry_after_seconds=retry_after,
                ),
            ).model_dump(mode="json", exclude_none=True),
        )
        _write_trace(request, response)
        return JSONResponse(status_code=response.status_code, content=response.content)

    state, stored = await idempotency_store.reserve(request.request_id, request.message)
    if state is IdempotencyState.IN_PROGRESS:
        response = StoredResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_error_content(
                request,
                trace_id=trace_id,
                code="duplicate_in_progress",
                message="This request is already being processed.",
            ),
        )
        _write_trace(request, response)
        return JSONResponse(status_code=response.status_code, content=response.content)
    if state is IdempotencyState.REUSED:
        response = StoredResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_content(
                request, trace_id=trace_id, code="request_id_reused",
                message="This request ID was already used with a different message."
            ),
        )
        _write_trace(request, response)
        return JSONResponse(status_code=response.status_code, content=response.content)
    if state is IdempotencyState.COMPLETED:
        assert stored is not None
        _write_trace(request, stored)
        return JSONResponse(status_code=stored.status_code, content=stored.content)

    guard_result = Guard.check_input(request.message, locale=request.locale)
    character_out_of_scope_exception = (
        request.character_id is not None
        and guard_result.decision == "redirect"
        and guard_result.reason_code == "out_of_scope"
    )
    directions_request = (
        guard_result.decision == "redirect"
        and guard_result.reason_code == "directions_not_supported"
    )
    if (
        guard_result.decision != "allow"
        and not character_out_of_scope_exception
        and not directions_request
    ):
        response = _attach_trace_id(_guard_response(request, guard_result), trace_id)
        await idempotency_store.complete(request.request_id, response)
        _write_trace(request, response)
        return JSONResponse(status_code=response.status_code, content=response.content)

    environment = settings.content_environment if settings.content_environment == "demo" else "public"
    conv = tuple(
        ConversationMessage(
            role=message.role,
            content=message.content,
            specialist=message.specialist,
        )
        for message in request.conversation_context
    )
    intent_hint = concierge.classify_intent(
        request.message,
        character_id=request.character_id,
        conversation=conv,
    )
    if intent_hint != "history_and_location" and settings.llm_generation_enabled and not provider_is_available(llm_client):
        fallback = await FallbackHandler(concierge).history_fallback(
            request.message, locale=request.locale, environment=environment
        )
        response = _degraded_history_response(request, fallback)
        if response is None:
            response = StoredResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=_error_content(
                    request,
                    trace_id=trace_id,
                    code="service_unavailable",
                    message="The Concierge is temporarily unavailable. Try again later.",
                ),
            )
        else:
            _attach_trace_id(response, trace_id)
        await idempotency_store.complete(request.request_id, response)
        _write_trace(request, response)
        return JSONResponse(status_code=response.status_code, content=response.content)
    if intent_hint == "history_and_location":
        historian_adapter = EraHistorianAdapter(
            concierge._era_historian,
            locale=request.locale,
            environment=environment,
            trace_id=str(trace_id),
        )
        map_adapter = MapExplorerAdapter(
            concierge._map_explorer,
            locale=request.locale,
            environment=environment,
            trace_id=str(trace_id),
        )
        fallback_adapter = FallbackAdapter(locale=request.locale, query_text=request.message)
        uc10 = CompoundConcierge(
            {UC10_HISTORIAN: historian_adapter, UC10_MAP: map_adapter},
            GuardAdapter(),
            LLMCompositionAdapter(llm_client, generation_enabled=settings.llm_generation_enabled),
            fallback_adapter,
            config=UC10Config(
                retry_limit=settings.concierge_retry_limit,
                repair_limit=settings.concierge_repair_limit,
            ),
        )
        artefact = concierge._compound_place_query(request.message)
        uc10_resp = await uc10.ask_async(
            UC10Question(text=request.message, artefact=artefact, locale=request.locale)
        )
        all_citations = {
            **historian_adapter.citation_map,
            **map_adapter.citation_map,
            **fallback_adapter.citation_map,
        }
        mapped_citations = [
            {
                **all_citations.get(
                    cid,
                    {"title": cid, "source_url": cid, "locale": request.locale},
                ),
                "citation_id": f"c{idx}",
            }
            for idx, cid in enumerate(uc10_resp.citations, start=1)
        ]
        response = StoredResponse(
            status_code=uc10_resp.http_status,
            content={
                "contract_version": "1.0",
                "request_id": str(request.request_id),
                "status": uc10_resp.status,
                "completeness": uc10_resp.completeness,
                "answer": {
                    "text": (
                        f"{uc10_resp.answer}\n\nPlease choose between: "
                        f"{', '.join(c.name for c in map_adapter.ambiguous_candidates)}."
                        if map_adapter.ambiguous_candidates
                        else uc10_resp.answer
                    ),
                    "locale": request.locale,
                    "generated": uc10_resp.generated,
                },
                "citations": mapped_citations,
                "guard": {
                    "decision": "clarify" if map_adapter.ambiguous_candidates else uc10_resp.guard_decision,
                    "reason_code": (
                        "ambiguous_place"
                        if map_adapter.ambiguous_candidates
                        else uc10_resp.error_code
                        or ("supported" if uc10_resp.guard_decision == "allow" else uc10_resp.guard_decision)
                    ),
                },
                "proposed_actions": [],
                "error_code": uc10_resp.error_code,
                "trace": {
                    "plan": [
                        {"specialist": "era_historian", "status": "ok"},
                        {"specialist": "map_explorer", "status": "ok"},
                    ],
                    "events": [{"event": e, "detail": d} for e, d in uc10_resp.trace],
                },
            },
        )
        _attach_trace_id(response, trace_id)
        await idempotency_store.complete(request.request_id, response)
        _write_trace(request, response)
        return JSONResponse(status_code=response.status_code, content=response.content)

    result = await concierge.process_request(
        request.message,
        locale=request.locale,
        environment=environment,
        character_id=request.character_id,
        request_id=str(request.request_id),
        trace_id=str(trace_id),
        conversation_id=str(request.conversation_id) if request.conversation_id else None,
        conversation=tuple(
            ConversationMessage(
                role=message.role,
                content=message.content,
                specialist=message.specialist,
            )
            for message in request.conversation_context
        ),
    )
    if result.intent == "history":
        response = await _history_response(request, result, llm_client, trace_id=trace_id)
    elif result.intent == "location":
        response = _location_response(request, result, directions=directions_request)
    elif result.intent == "history_and_location":
        if result.status == "clarify":
            response = _compound_response(request, result, directions=directions_request)
        else:
            historian_adapter = EraHistorianAdapter(
                concierge._era_historian,
                locale=request.locale,
                environment=environment,
                trace_id=str(trace_id),
            )
            map_adapter = MapExplorerAdapter(
                concierge._map_explorer,
                locale=request.locale,
                environment=environment,
                trace_id=str(trace_id),
            )
            fallback_adapter = FallbackAdapter(locale=request.locale, query_text=request.message)
            uc10 = CompoundConcierge(
                {UC10_HISTORIAN: historian_adapter, UC10_MAP: map_adapter},
                GuardAdapter(),
                LLMCompositionAdapter(llm_client, generation_enabled=settings.llm_generation_enabled),
                fallback_adapter,
                config=UC10Config(
                    retry_limit=settings.concierge_retry_limit,
                    repair_limit=settings.concierge_repair_limit,
                ),
            )
            artefact = concierge._compound_place_query(request.message)
            uc10_resp = await uc10.ask_async(
                UC10Question(text=request.message, artefact=artefact, locale=request.locale)
            )
            all_citations = {
                **historian_adapter.citation_map,
                **map_adapter.citation_map,
                **fallback_adapter.citation_map,
            }
            mapped_citations = [
                {
                    **all_citations.get(
                        cid,
                        {"title": cid, "source_url": cid, "locale": request.locale},
                    ),
                    "citation_id": f"c{idx}",
                }
                for idx, cid in enumerate(uc10_resp.citations, start=1)
            ]
            response = StoredResponse(
                status_code=uc10_resp.http_status,
                content={
                    "contract_version": "1.0",
                    "request_id": str(request.request_id),
                    "status": uc10_resp.status,
                    "completeness": uc10_resp.completeness,
                    "answer": {
                        "text": uc10_resp.answer,
                        "locale": request.locale,
                        "generated": uc10_resp.generated,
                    },
                    "citations": mapped_citations,
                    "guard": {
                        "decision": uc10_resp.guard_decision,
                        "reason_code": uc10_resp.error_code
                        or ("supported" if uc10_resp.guard_decision == "allow" else uc10_resp.guard_decision),
                    },
                    "proposed_actions": [],
                    "error_code": uc10_resp.error_code,
                    "trace": {
                        "plan": [
                            {"specialist": entry.specialist, "status": entry.status}
                            for entry in result.plan
                        ],
                        "events": [{"event": e, "detail": d} for e, d in uc10_resp.trace],
                    },
                },
            )
    elif result.intent == "tour":
        response = _tour_response(request, result)
    elif result.intent == "character_chat":
        response = _character_response(request, result)
    else:
        response = _guard_response(
            request,
            guard_result
            if directions_request
            else InputGuardResult(
                decision="redirect",
                reason_code="out_of_scope",
                answer="I can help with GEM history and museum topics.",
            ),
        )
    _attach_trace_id(response, trace_id)
    if request.conversation_id is not None:
        answer = response.content.get("answer")
        answer_text = answer.get("text") if isinstance(answer, dict) else None
        await concierge.record_conversation_turns(
            conversation_id=str(request.conversation_id),
            visitor_message=request.message,
            concierge_message=answer_text if isinstance(answer_text, str) else None,
        )
    await idempotency_store.complete(request.request_id, response)
    _write_trace(request, response)
    return JSONResponse(status_code=response.status_code, content=response.content)
