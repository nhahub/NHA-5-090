"""Central Concierge routing for the first history-only path."""
from __future__ import annotations

from dataclasses import dataclass, replace
import re
from typing import Any, Literal

from app.composition import ComposedHistoryAnswer, compose_history_answer
from app.contracts.map_explorer import MapExplorerResult, MapPosition
from app.contracts.retrieval import Environment, EvidenceItem
from app.conversation_repository import ConversationRepository
from app.retrieval import RetrievalEngine
from app.specialists.era_historian import EraHistorian, HistoryRequest
from app.specialists.map_explorer import MapExplorer
from app.specialists.character_guide import CharacterGuide
from app.specialists.tour_planner import (
    AuthoredTour, ConversationMessage, TourPlanner, TourPlanningRequest, TourPlanningResponse,
)
from app.tour_repository import TourRepository


@dataclass(frozen=True)
class SpecialistPlanEntry:
    """One specialist call, safe to expose in the request trace."""

    specialist: Literal["era_historian", "map_explorer", "character_guide", "tour_planner"]
    status: Literal["ok", "not_found"]


@dataclass(frozen=True)
class ConciergeResult:
    """Temporary structured result before answer composition is introduced."""

    intent: Literal["history", "location", "history_and_location", "character_chat", "tour", "unclear"]
    status: Literal["ok", "not_found", "clarify"]
    evidence: tuple[EvidenceItem, ...] = ()
    other_locale: bool = False
    plan: tuple[SpecialistPlanEntry, ...] = ()
    answer: ComposedHistoryAnswer | None = None
    map_result: MapExplorerResult | None = None
    character_result: Any | None = None
    tour_result: TourPlanningResponse | None = None
    # For a tour clarification: what the visitor already gave and wha   t is still missing.
    tour_known_time_minutes: int | None = None
    tour_known_interests: tuple[str, ...] = ()
    tour_missing: tuple[Literal["time", "interest"], ...] = ()


class Concierge:
    """Classify and route without giving specialists access to each other."""

    _HISTORY_TERMS = (
        "history", "era", "artefact", "artifact", "dynasty", "pharaoh", "king", "queen",
        "tell me about", "who was", "when was", "خوفو", "تاريخ", "عصر", "فرعون",
    )

    def __init__(
        self,
        era_historian: EraHistorian,
        map_explorer: MapExplorer | None = None,
        character_guide: CharacterGuide | None = None,
        tours: tuple[AuthoredTour, ...] = (),
        tour_retrieval: RetrievalEngine | None = None,
        tour_repository: TourRepository | None = None,
        conversation_repository: ConversationRepository | None = None,
        deadline_ms: int = 5000,
    ) -> None:
        self._era_historian = era_historian
        self._map_explorer = map_explorer or MapExplorer()
        self._character_guide = character_guide or CharacterGuide()
        self._tours = tours
        self._tour_retrieval = tour_retrieval
        self._tour_repository = tour_repository
        self._conversation_repository = conversation_repository
        self._deadline_ms = deadline_ms

    async def record_conversation_turns(
        self, *, conversation_id: str, visitor_message: str, concierge_message: str | None
    ) -> None:
        """Persist the completed visitor/Concierge exchange for clarification follow-ups."""
        if self._conversation_repository is None:
            return
        await self._conversation_repository.append_message(
            conversation_id=conversation_id,
            message=ConversationMessage(role="visitor", content=visitor_message),
        )
        if concierge_message:
            await self._conversation_repository.append_message(
                conversation_id=conversation_id,
                message=ConversationMessage(role="concierge", content=concierge_message),
            )

    @classmethod
    def _is_history_question(cls, query: str) -> bool:
        normalized = " ".join(query.casefold().split())
        return any(term in normalized for term in cls._HISTORY_TERMS)

    _LOCATION_PREFIXES = (
        "give me directions to ",
        "where can i find ",
        "where do i find ",
        "where exactly is ",
        "how do i get to ",
        "how can i get to ",
        "how do we get to ",
        "how do i find ",
        "what is the way to ",
        "what's the way to ",
        "directions to ",
        "navigate to ",
        "route to ",
        "walk to ",
        "what is close to ",
        "what's close to ",
        "what is next to ",
        "what's next to ",
        "what is near ",
        "what's near ",
        "where are ",
        "where is ",
        "where's ",
    )
    _LOCATION_PREFIXES_AR = (
        "ما القريب من ",
        "ما القريب من ",
        "كيف أصل إلى ",
        "كيف اصل الى ",
        "أين يوجد ",
        "أين توجد ",
        "أين تقع ",
        "أين يقع ",
        "أين مكان ",
        "اين يوجد ",
        "اين توجد ",
        "أين ",
        "اين ",
    )

    @staticmethod
    def _is_history_followup(query: str) -> bool:
        """Recognize concise questions whose subject is a prior visitor turn."""
        normalized = " ".join(query.casefold().split())
        english_followup = re.search(
            r"\b(?:when|where|who|what|how)\b.{0,50}\b(?:it|that|this|he|she|they|them)\b",
            normalized,
        )
        arabic_followup = any(
            marker in normalized
            for marker in ("متى كان ذلك", "متى حدث ذلك", "أين هو", "أين هي", "من بناه", "ما تاريخه")
        )
        return bool(english_followup or arabic_followup)

    @staticmethod
    def _trim_place(value: str) -> str | None:
        """Trim surrounding punctuation without altering the place name itself."""
        return value.strip().rstrip("؟?.!,: ").strip() or None

    @classmethod
    def _location_place_query(cls, query: str) -> str | None:
        """Extract the explicit place phrase from the deterministic location taxonomy."""
        normalized = " ".join(query.strip().split())
        lowered = normalized.casefold()
        for prefix in cls._LOCATION_PREFIXES:
            if lowered.startswith(prefix):
                return cls._trim_place(normalized[len(prefix):])
        for prefix in cls._LOCATION_PREFIXES_AR:
            if normalized.startswith(prefix):
                return cls._trim_place(normalized[len(prefix):])
        return None

    @staticmethod
    def _is_location_followup(query: str) -> bool:
        """Recognize short location questions that refer to a prior explicit place."""
        normalized = " ".join(query.casefold().replace("’", "'").strip().rstrip("؟?.! ").split())
        english_followup = re.fullmatch(
            r"(?:where(?: is|'s) (?:it|that)|what(?: is|'s) (?:near|nearby|close to) (?:it|that)|"
            r"what(?: is|'s) nearby(?: (?:it|that))?)(?: (?:located|now))?",
            normalized,
        )
        arabic_followup = normalized in {
            "أين هو", "أين هي", "ما القريب منه", "ما القريب منها",
            "ما الأماكن القريبة منه", "ما الأماكن القريبة منها",
        }
        return bool(english_followup or arabic_followup)

    @staticmethod
    def _compound_place_query(query: str) -> str | None:
        """Extract a place from a combined history-and-location question."""
        normalized = " ".join(query.strip().split())
        lowered = normalized.casefold()
        for marker in (" where is ", " and where is "):
            if marker in lowered:
                return normalized[lowered.index(marker) + len(marker):].rstrip("?.! ") or None
        return None

    @staticmethod
    def _tour_criteria(
        query: str,
        *,
        interest_vocabulary: tuple[str, ...] = (),
        visitor_turns: tuple[str, ...] = (),
    ) -> tuple[int | None, tuple[str, ...]]:
        """Extract explicit criteria, including a bare reply matching tour interests."""
        normalized = " ".join(query.casefold().split())
        match = re.search(r"\b(\d+)\s*(minutes?|mins?|hours?|hrs?)\b", normalized)
        if match is None:
            minutes = None
        else:
            minutes = int(match.group(1)) * (60 if match.group(2).startswith(("hour", "hr")) else 1)
        interest_match = re.search(r"(?:interested in|interest(?:ed)? is)\s+(.+?)(?:[?.!]|$)", normalized)
        if interest_match is None:
            interests = ()
        else:
            interests = tuple(
                value.strip() for value in re.split(r",|\band\b", interest_match.group(1)) if value.strip()
            )
        if not interests and interest_vocabulary:
            known = {
                " ".join(value.casefold().replace("_", " ").replace("-", " ").split()): value
                for value in interest_vocabulary
            }
            for turn in reversed(visitor_turns or (query,)):
                candidate = " ".join(turn.casefold().strip().rstrip("?.!؟").split())
                candidate = candidate.removeprefix("i like ").removeprefix("i am interested in ")
                candidate = candidate.removeprefix("i'm interested in ").removeprefix("interested in ")
                candidate = " ".join(candidate.replace("_", " ").replace("-", " ").split())
                matches: list[tuple[int, int, str]] = []
                for normalized_interest, original_interest in known.items():
                    match = re.search(
                        rf"(?<!\w){re.escape(normalized_interest)}(?!\w)", candidate
                    )
                    if match is not None:
                        matches.append((match.start(), match.end(), original_interest))
                if matches:
                    selected_matches: list[tuple[int, int, str]] = []
                    for match in sorted(matches, key=lambda item: (item[0], -(item[1] - item[0]))):
                        if any(match[0] < end and start < match[1] for start, end, _ in selected_matches):
                            continue
                        selected_matches.append(match)
                    interests = tuple(
                        dict.fromkeys(
                            interest for _, _, interest in selected_matches
                        )
                    )
                    break
        return minutes, interests

    def classify_intent(
        self,
        query: str,
        *,
        character_id: str | None = None,
        conversation: tuple[ConversationMessage, ...] = (),
    ) -> Literal["history", "location", "history_and_location", "character_chat", "tour", "unclear"]:
        """Classify visitor intent without calling any specialist or database."""
        if character_id is not None:
            return "character_chat"
        normalized_query = " ".join(query.casefold().split())
        is_tour_clarification_reply = any(
            message.role == "concierge"
            and "tour" in message.content.casefold()
            and ("interest" in message.content.casefold() or "time" in message.content.casefold())
            for message in conversation
        )
        if "tour" in normalized_query or is_tour_clarification_reply:
            return "tour"
        place_query = self._location_place_query(query)
        compound_place_query = self._compound_place_query(query)
        if compound_place_query is not None and self._is_history_question(query):
            return "history_and_location"
        if place_query is not None:
            return "location"
        if not self._is_history_question(query):
            return "unclear"
        return "history"

    async def process_request(
        self,
        query: str,
        *,
        locale: str,
        environment: Environment,
        museum_scope: str = "gem",
        era_id: str | None = None,
        character_id: str | None = None,
        request_id: str = "concierge-routing",
        trace_id: str = "concierge-routing",
        conversation_id: str | None = None,
        conversation: tuple[ConversationMessage, ...] = (),
    ) -> ConciergeResult:
        """Route only the specialists prescribed by Appendix A.4; they never call one another."""
        # Load prior conversation messages by conversation_id when a repository is configured.
        merged_conversation = tuple(conversation)
        if conversation_id is not None and self._conversation_repository is not None:
            prior = await self._conversation_repository.list_messages(
                conversation_id=conversation_id, limit=50
            )
            existing_messages = {(msg.role, msg.content) for msg in merged_conversation}
            merged_conversation = tuple(
                msg for msg in prior if (msg.role, msg.content) not in existing_messages
            ) + merged_conversation

        if character_id is not None:
            character_result = await self._character_guide.answer(
                query, character_id=character_id, locale=locale, environment=environment
            )
            specialist_status: Literal["ok", "not_found"] = (
                "ok" if character_result.status in ("ok", "out_of_era") else "not_found"
            )
            return ConciergeResult(
                intent="character_chat",
                status="ok" if character_result.status in ("ok", "out_of_era") else "not_found",
                plan=(SpecialistPlanEntry(specialist="character_guide", status=specialist_status),),
                character_result=character_result,
            )

        normalized_query = " ".join(query.casefold().split())
        history_followup = self._is_history_followup(query)
        history_subject_turn = next(
            (
                message
                for message in reversed(merged_conversation)
                if message.role == "visitor" and not self._is_history_followup(message.content)
            ),
            None,
        )
        history_query = (
            f"{history_subject_turn.content} {query}"
            if history_followup and history_subject_turn is not None
            else query
        )
        last_agent_message = next(
            (
                message
                for message in reversed(merged_conversation)
                if message.role in ("concierge", "specialist")
            ),
            None,
        )
        last_agent_text = last_agent_message.content.casefold() if last_agent_message else ""
        is_tour_clarification_reply = bool(
            last_agent_message
            and ("?" in last_agent_text or "؟" in last_agent_text)
            and (
                "tour" in last_agent_text
                or last_agent_message.specialist == "tour_planner"
            )
            and any(
                term in last_agent_text
                for term in ("interest", "time")
            )
        )
        if "tour" in normalized_query or is_tour_clarification_reply:
            visitor_turns = tuple(
                message.content for message in merged_conversation if message.role == "visitor"
            ) + (query,)
            tours = (
                await self._tour_repository.list_tours(locale=locale, environment=environment)
                if self._tour_repository is not None
                else self._tours
            )
            vocabulary = tuple(dict.fromkeys(
                interest for tour in tours for interest in tour.interests
            ))
            time_minutes, interests = self._tour_criteria(
                " ".join(visitor_turns),
                interest_vocabulary=vocabulary,
                visitor_turns=visitor_turns,
            )
            if time_minutes is None or not interests:
                missing: list[Literal["time", "interest"]] = []
                if time_minutes is None:
                    missing.append("time")
                if not interests:
                    missing.append("interest")
                return ConciergeResult(
                    intent="tour",
                    status="clarify",
                    tour_known_time_minutes=time_minutes,
                    tour_known_interests=interests,
                    tour_missing=tuple(missing),
                )
            tour_result = TourPlanner.plan(
                tours,
                TourPlanningRequest(
                    request_id=request_id,
                    trace_id=trace_id,
                    locale=locale,
                    time_minutes=time_minutes,
                    interests=interests,
                    conversation=merged_conversation + (ConversationMessage("visitor", query),),
                    deadline_ms=self._deadline_ms,
                ),
            )
            location_statuses = (
                await self._tour_repository.location_statuses(
                    tuple(stop.place_id for stop in tour_result.tour.stops),
                    locale=locale,
                    environment=environment,
                )
                if self._tour_repository is not None and tour_result.tour is not None
                else None
            )
            if self._tour_retrieval is not None:
                tour_result = await TourPlanner.enrich_stop_reasons(
                    tour_result,
                    retrieval=self._tour_retrieval,
                    locale=locale,
                    environment=environment,
                    location_statuses=location_statuses,
                )
            elif tour_result.tour is not None and location_statuses is not None:
                stops = tuple(
                    replace(
                        stop,
                        map_position=MapPosition(
                            status=location_statuses.get(stop.place_id, "unavailable")
                        ),
                    )
                    for stop in tour_result.tour.stops
                )
                tour_result = replace(
                    tour_result,
                    tour=replace(tour_result.tour, stops=stops),
                )
            plan_status: Literal["ok", "not_found"] = "ok" if tour_result.status == "ok" else "not_found"
            return ConciergeResult(
                intent="tour",
                status="ok" if tour_result.status == "ok" else "not_found",
                plan=(SpecialistPlanEntry(specialist="tour_planner", status=plan_status),),
                tour_result=tour_result,
            )

        if self._is_location_followup(query):
            place_query = next(
                (
                    extracted
                    for message in reversed(merged_conversation)
                    if message.role == "visitor"
                    and not self._is_location_followup(message.content)
                    and (extracted := self._location_place_query(message.content)) is not None
                ),
                None,
            )
        else:
            place_query = self._location_place_query(query)
        compound_place_query = self._compound_place_query(query)
        if compound_place_query is not None and self._is_history_question(query):
            history_result = await self._era_historian.retrieve_evidence(
                HistoryRequest(
                    query=query,
                    locale=locale,
                    environment=environment,
                    museum_scope=museum_scope,
                    era_id=era_id,
                )
            )
            map_result = await self._map_explorer.find_place(
                compound_place_query, locale=locale, environment=environment
            )
            history_status: Literal["ok", "not_found"] = "ok" if history_result.evidence else "not_found"
            map_status: Literal["ok", "not_found"] = (
                "not_found" if map_result.status == "not_found" else "ok"
            )
            if map_result.status == "ambiguous":
                overall_status: Literal["ok", "not_found", "clarify"] = "clarify"
            elif history_status == "not_found" and map_status == "not_found":
                overall_status = "not_found"
            else:
                overall_status = "ok"
            return ConciergeResult(
                intent="history_and_location",
                status=overall_status,
                evidence=history_result.evidence,
                other_locale=history_result.other_locale,
                plan=(
                    SpecialistPlanEntry(specialist="era_historian", status=history_status),
                    SpecialistPlanEntry(specialist="map_explorer", status=map_status),
                ),
                answer=compose_history_answer(history_result.evidence, locale=locale),
                map_result=map_result,
            )
        if place_query is not None:
            map_result = await self._map_explorer.find_place(
                place_query, locale=locale, environment=environment
            )
            if map_result.status == "ambiguous":
                result_status: Literal["ok", "not_found", "clarify"] = "clarify"
                specialist_status: Literal["ok", "not_found"] = "ok"
            elif map_result.status == "not_found":
                result_status = "not_found"
                specialist_status = "not_found"
            else:
                result_status = "ok"
                specialist_status = "ok"
            return ConciergeResult(
                intent="location",
                status=result_status,
                plan=(SpecialistPlanEntry(specialist="map_explorer", status=specialist_status),),
                map_result=map_result,
            )

        if not self._is_history_question(query) and not (history_followup and history_subject_turn):
            return ConciergeResult(intent="unclear", status="clarify")

        result = await self._era_historian.retrieve_evidence(
            HistoryRequest(
                query=history_query,
                locale=locale,
                environment=environment,
                museum_scope=museum_scope,
                era_id=era_id,
            )
        )
        specialist_status: Literal["ok", "not_found"] = "ok" if result.evidence else "not_found"
        return ConciergeResult(
            intent="history",
            status=specialist_status,
            evidence=result.evidence,
            other_locale=result.other_locale,
            plan=(SpecialistPlanEntry(specialist="era_historian", status=specialist_status),),
            answer=compose_history_answer(result.evidence, locale=locale),
        )
