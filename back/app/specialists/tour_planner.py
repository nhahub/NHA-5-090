"""Deterministic selection of authored self-guided tours.

This module deliberately has no database dependency. The API/repository layer
supplies authored tours, while this specialist applies UC-08's stable selection
rule to them.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal, Sequence

from app.composition import Claim
from app.contracts.map_explorer import MapPosition
from app.contracts.retrieval import Environment, EvidenceItem
from app.retrieval import RetrievalEngine
from app.guard import Guard


@dataclass(frozen=True)
class AuthoredStop:
    """A stop exactly as it appears in an authored tour."""

    place_id: str
    name: str


@dataclass(frozen=True)
class AuthoredTour:
    """A published tour eligible for selection by the planner."""

    tour_id: str
    name: str
    duration_minutes: int
    interests: tuple[str, ...]
    stops: tuple[AuthoredStop, ...]


@dataclass(frozen=True)
class ConversationMessage:
    """One prior message supplied by the Concierge, in chronological order.

    The planner consumes this read-only context; it never calls a specialist or
    chat service to retrieve more messages itself.
    """

    role: Literal["visitor", "concierge", "specialist"]
    content: str
    specialist: str | None = None


@dataclass(frozen=True)
class TourPlanningRequest:
    """The Concierge-to-Planner request for a self-guided tour.

    ``conversation`` includes relevant earlier chat and responses already
    collected by the Concierge. ``time_minutes`` and ``interests`` are the
    Concierge's structured extraction from that context/current visitor turn.
    A later extraction step can use the context when either is missing.
    """

    request_id: str
    trace_id: str
    locale: str
    time_minutes: int | None
    interests: tuple[str, ...]
    deadline_ms: int = 5000
    conversation: tuple[ConversationMessage, ...] = ()

    def to_contract(self) -> dict[str, object]:
        """Serialize the Section 10.2 specialist request shape."""
        return {
            "contract_version": "1.0",
            "request_id": self.request_id,
            "trace_id": self.trace_id,
            "locale": self.locale,
            "deadline_ms": self.deadline_ms,
            "specialist": "tour_planner",
            "data": {
                "time_minutes": self.time_minutes,
                "interest": list(self.interests),
                "conversation": [
                    {
                        "role": message.role,
                        "content": message.content,
                        **({"specialist": message.specialist} if message.specialist else {}),
                    }
                    for message in self.conversation
                ],
            },
        }


def _map_position(status: str | None) -> MapPosition | None:
    """Lift a stored status string into the shared position model, inventing nothing."""
    if status is None:
        return None
    return MapPosition(status="approved" if status == "approved" else "unavailable")


@dataclass(frozen=True)
class PlannedStop:
    """A stop emitted by the Planner without altering the authored itinerary."""

    order: int
    place_id: str
    name: str
    reason: str | None = None
    evidence: tuple[EvidenceItem, ...] = ()
    map_position: MapPosition | None = None
    provenance_approved: bool = True

    @property
    def location_status(self) -> Literal["approved", "unavailable"] | None:
        """Flat view of the position, for callers written against the old field."""
        return self.map_position.status if self.map_position else None


@dataclass(frozen=True)
class TourPlan:
    """The tour payload returned when an authored tour has been selected."""

    tour_id: str
    name: str
    stops: tuple[PlannedStop, ...]


@dataclass(frozen=True)
class TourPlanningResponse:
    """UC-08 response emitted by the Tour Planner.

    ``clarify_fields`` identifies exactly what the Concierge must ask for.
    ``available_durations`` is supplied when no authored tour fits the stated
    time, so the Concierge can explain the available alternatives.
    """

    contract_version: str
    request_id: str
    trace_id: str
    specialist: Literal["tour_planner"]
    status: Literal["ok", "clarify", "not_found"]
    message: str
    tour: TourPlan | None = None
    clarify_fields: tuple[Literal["time", "interest"], ...] = ()
    available_durations: tuple[int, ...] = ()

    def to_contract(self) -> dict[str, object]:
        """Serialize the Section 10.2 specialist response shape."""
        supported_stops = tuple(
            stop
            for stop in (self.tour.stops if self.tour else ())
            if stop.reason is not None and stop.evidence and stop.provenance_approved
        )
        supported_stop_orders = {stop.order for stop in supported_stops}
        source_ids = tuple(
            dict.fromkeys(
                evidence.source_id
                for stop in supported_stops
                for evidence in stop.evidence
            )
        )
        approval_labels = {
            "public_approved": "Public Approved",
            "demo_approved": "Demo Approved",
        }
        approval_statuses = tuple(
            dict.fromkeys(
                approval_labels[evidence.approval_status]
                for stop in supported_stops
                for evidence in stop.evidence
                if evidence.approval_status in approval_labels
            )
        )
        seen_sources: set[tuple[str, str]] = set()
        citations = []
        for stop in supported_stops:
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
        if self.status == "ok" and self.tour is not None:
            data: dict[str, object] = {
                "tour_id": self.tour.tour_id,
                "name": self.tour.name,
                "stops": [
                    {
                        "order": stop.order,
                        "place_id": stop.place_id,
                        "name": stop.name,
                        "reason": stop.reason if stop.order in supported_stop_orders else None,
                        "evidence": [
                            {"content_id": item.content_id, "chunk_id": item.chunk_id, "locale": item.locale}
                            for item in stop.evidence
                        ] if stop.order in supported_stop_orders else [],
                    }
                    for stop in self.tour.stops
                ],
            }
        elif self.status == "clarify":
            data = {"missing_fields": list(self.clarify_fields)}
        else:
            data = {"available_durations": list(self.available_durations)}

        return {
            "contract_version": self.contract_version,
            "request_id": self.request_id,
            "trace_id": self.trace_id,
            "specialist": self.specialist,
            "status": self.status,
            "message": self.message,
            "data": data,
            "citations": citations,
            "provenance": {
                "source_ids": list(source_ids),
                "approval_status": list(approval_statuses) or None,
            },
            "error": None,
        }


def _normalise_interest(value: str) -> str:
    return " ".join(value.casefold().split())


class TourPlanner:
    """Select authored tours without changing their stops or order."""

    @staticmethod
    def select_tour(
        tours: Iterable[AuthoredTour],
        *,
        time_minutes: int,
        interests: Sequence[str],
    ) -> AuthoredTour | None:
        """Return the UC-08 winner, or ``None`` when no tour matches.

        Tours must fit the visitor's available time and share at least one
        stated interest. Ties are resolved by interest-match count, longest
        fitting duration, and finally the lexicographically lowest ``tour_id``.
        """
        if time_minutes < 0:
            raise ValueError("time_minutes must not be negative")

        visitor_interests = {
            _normalise_interest(interest)
            for interest in interests
            if _normalise_interest(interest)
        }
        if not visitor_interests:
            return None

        candidates: list[tuple[int, AuthoredTour]] = []
        for tour in tours:
            if tour.duration_minutes > time_minutes:
                continue
            tour_interests = {_normalise_interest(interest) for interest in tour.interests}
            interest_match = len(visitor_interests & tour_interests)
            if interest_match:
                candidates.append((interest_match, tour))

        if not candidates:
            return None

        return min(
            candidates,
            key=lambda candidate: (
                -candidate[0],
                -candidate[1].duration_minutes,
                candidate[1].tour_id,
            ),
        )[1]

    @classmethod
    def select_for_request(
        cls,
        tours: Iterable[AuthoredTour],
        request: TourPlanningRequest,
    ) -> AuthoredTour | None:
        """Select using Concierge-extracted criteria from a planner request.

        Incomplete criteria deliberately produce no selection. The Concierge
        uses that state to issue the UC-08 clarification for time or interest.
        """
        if request.time_minutes is None or not request.interests:
            return None
        return cls.select_tour(
            tours,
            time_minutes=request.time_minutes,
            interests=request.interests,
        )

    @classmethod
    def plan(
        cls,
        tours: Iterable[AuthoredTour],
        request: TourPlanningRequest,
    ) -> TourPlanningResponse:
        """Produce the Planner half of the UC-08 contract.

        Reasons and evidence remain empty at this stage; a subsequent approved
        content lookup enriches each ``PlannedStop`` without changing its order.
        """
        tours = tuple(tours)
        time_minutes = request.time_minutes
        missing: list[Literal["time", "interest"]] = []
        if time_minutes is None:
            missing.append("time")
        if not request.interests:
            missing.append("interest")
        if missing:
            labels = " and ".join(
                "how much time you have" if field == "time" else "what interests you"
                for field in missing
            )
            return cls._response(
                request,
                status="clarify",
                message=f"Please tell me {labels}.",
                clarify_fields=tuple(missing),
            )

        assert time_minutes is not None  # A missing value returned the clarification above.
        if time_minutes < 0:
            raise ValueError("time_minutes must not be negative")

        selected = cls.select_for_request(tours, request)
        if selected is None:
            durations = tuple(sorted({tour.duration_minutes for tour in tours}))
            if not any(tour.duration_minutes <= time_minutes for tour in tours):
                message = "No authored tour fits the available time."
            else:
                message = "No authored tour matches the requested interests within the available time."
            return cls._response(
                request,
                status="not_found",
                message=message,
                available_durations=durations,
            )

        return cls._response(
            request,
            status="ok",
            message=f"Here is the {selected.name} tour.",
            tour=TourPlan(
                tour_id=selected.tour_id,
                name=selected.name,
                stops=tuple(
                    PlannedStop(order=index, place_id=stop.place_id, name=stop.name)
                    for index, stop in enumerate(selected.stops, start=1)
                ),
            ),
        )

    @staticmethod
    async def enrich_stop_reasons(
        response: TourPlanningResponse,
        *,
        retrieval: RetrievalEngine,
        locale: str,
        environment: Environment,
        location_statuses: dict[str, Literal["approved", "unavailable"]] | None = None,
    ) -> TourPlanningResponse:
        """Attach only approved, directly retrieved descriptions to authored stops.

        The authored itinerary itself is immutable: its IDs and order never
        change. A missing evidence match deliberately leaves that stop without
        a reason, allowing the API boundary to qualify the response instead of
        inventing an explanation.

        Each stop's reason/evidence pair is validated through
        ``Guard.check_provenance``. Stops whose claims fail provenance are
        qualified: their reason and evidence are cleared so the API boundary
        can report them as unsupported.
        """
        if response.status != "ok" or response.tour is None:
            return response

        enriched_stops: list[PlannedStop] = []
        all_evidence: list[EvidenceItem] = []
        for stop in response.tour.stops:
            retrieved = await retrieval.retrieve_for_place(
                stop.place_id,
                locale=locale,
                environment=environment,
                top_k=2,
            )
            evidence = retrieved.evidence
            all_evidence.extend(evidence)
            enriched_stops.append(
                PlannedStop(
                    order=stop.order,
                    place_id=stop.place_id,
                    name=stop.name,
                    reason=evidence[0].excerpt if evidence and evidence[0].excerpt else None,
                    evidence=evidence,
                    map_position=_map_position(
                        (location_statuses or {}).get(stop.place_id)
                    ),
                )
            )

        # Guard provenance validation for assembled stop claims.
        claims_list: list[Claim] = []
        for stop in enriched_stops:
            reason = stop.reason
            if reason is None:
                continue
            claims_list.append(
                Claim(
                    claim_id=f"tour-stop-{stop.order}",
                    text=reason,
                    evidence_ids=tuple(item.chunk_id for item in stop.evidence),
                )
            )
        claims = tuple(claims_list)
        provenance = Guard.check_provenance(claims, tuple(all_evidence))
        allowed_claim_ids = set(provenance.allowed_claim_ids)

        final_stops: list[PlannedStop] = []
        for stop in enriched_stops:
            if stop.reason is not None and f"tour-stop-{stop.order}" in allowed_claim_ids:
                final_stops.append(stop)
            elif stop.reason is not None:
                # Claim failed provenance: qualify by clearing reason/evidence.
                final_stops.append(
                    PlannedStop(
                        order=stop.order,
                        place_id=stop.place_id,
                        name=stop.name,
                        reason=None,
                        evidence=(),
                        map_position=stop.map_position,
                        provenance_approved=False,
                    )
                )
            else:
                final_stops.append(stop)

        return TourPlanningResponse(
            contract_version=response.contract_version,
            request_id=response.request_id,
            trace_id=response.trace_id,
            specialist=response.specialist,
            status=response.status,
            message=response.message,
            tour=TourPlan(
                tour_id=response.tour.tour_id,
                name=response.tour.name,
                stops=tuple(final_stops),
            ),
            clarify_fields=response.clarify_fields,
            available_durations=response.available_durations,
        )

    @staticmethod
    def _response(
        request: TourPlanningRequest,
        *,
        status: Literal["ok", "clarify", "not_found"],
        message: str,
        tour: TourPlan | None = None,
        clarify_fields: tuple[Literal["time", "interest"], ...] = (),
        available_durations: tuple[int, ...] = (),
    ) -> TourPlanningResponse:
        return TourPlanningResponse(
            contract_version="1.0",
            request_id=request.request_id,
            trace_id=request.trace_id,
            specialist="tour_planner",
            status=status,
            message=message,
            tour=tour,
            clarify_fields=clarify_fields,
            available_durations=available_durations,
        )
