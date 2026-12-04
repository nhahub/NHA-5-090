"""UC-10 Compound Question Concierge orchestration and Gateway."""
# TEMPORARY MODULE. FINAL STAGE: MERGE INTO app/concierge.py
# ---------------------------------------------------------------------------
# This file is kept separate on purpose while UC-10 is being built, so that the
# existing Concierge (UC-5 / UC-6) is not put at risk.
# In the final stage of the project this module will be merged into
# back/app/concierge.py, so that ALL Concierge logic lives in one place:
#   - move: constants, exceptions, Claim, SpecialistReply, Question, Config,
#           Response, Gateway and CompoundConcierge into app/concierge.py
#           (or reuse the equivalents that already exist there, without
#           duplicating them);
#   - update the imports in back/tests/concierge/test_uc10_concierge.py and
#     back/tests/contract/test_uc10_contract.py from app.uc10_concierge to
#     app.concierge;
#   - run the UC-10 tests and the UC-5 / UC-6 tests (test_concierge_history.py,
#     test_chat_history_api.py) before and after the merge, and remove this
#     file only when all of them pass.
# Do not add new logic here that is not also planned for app/concierge.py.
from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from app.config import settings

HISTORIAN = "Era Historian"
MAP = "Map Explorer"
OK, NOT_FOUND, ERROR = "ok", "not_found", "error"

LOCATION_MISSING = "The location is not available."
HISTORY_MISSING = "The historical record is not available."
NO_RESULT = "No approved content was found for this question."
CLARIFY = "Which artefact do you mean?"
RETRY_OFFER = "This is limited approved content. Please try again."
UNAVAILABLE = "The service is temporarily unavailable."
BLOCKED = "This answer cannot be shown."
REDIRECTED = "I can help with GEM history and museum topics."

_LOCALIZED_TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "location_missing": LOCATION_MISSING,
        "history_missing": HISTORY_MISSING,
        "no_result": NO_RESULT,
        "clarify": CLARIFY,
        "retry_offer": RETRY_OFFER,
        "unavailable": UNAVAILABLE,
        "blocked": BLOCKED,
        "redirected": REDIRECTED,
    },
    "ar": {
        "location_missing": "الموقع غير متاح.",
        "history_missing": "السجل التاريخي غير متاح.",
        "no_result": "لم يتم العثور على محتوى معتمد لهذا السؤال.",
        "clarify": "أي قطعة أثرية تقصد؟",
        "retry_offer": "هذا محتوى معتمد محدود. يرجى المحاولة مرة أخرى.",
        "unavailable": "الخدمة غير متاحة مؤقتاً.",
        "blocked": "لا يمكن عرض هذه الإجابة.",
        "redirected": "يمكنني المساعدة في مواضيع تاريخ المتحف المصري الكبير.",
    },
}


def _msg(locale: str, key: str) -> str:
    return _LOCALIZED_TEXTS.get(locale, _LOCALIZED_TEXTS["en"])[key]


class ProviderError(Exception):
    """LLM provider or model error."""


class AggregationError(Exception):
    """Problem while collecting or aggregating specialist results."""


class CallRefused(Exception):
    """A specialist tried to call another specialist."""


@dataclass
class Claim:
    text: str
    citation: Optional[str]
    kind: str = "history"          # "history" or "location"
    supported: bool = True         # what the evidence check will find


@dataclass
class SpecialistReply:
    status: str                    # ok | not_found | error
    claims: list[Claim] = field(default_factory=list)


@dataclass
class Question:
    text: str
    artefact: Optional[str] = None
    locale: str = "en"


@dataclass
class Config:
    retry_limit: int = settings.concierge_retry_limit
    repair_limit: int = settings.concierge_repair_limit


@dataclass
class Response:
    status: str                    # ok | partial | degraded | error
    answer: str = ""
    citations: list[str] = field(default_factory=list)
    guard_decision: Optional[str] = None
    completeness: Optional[str] = None   # complete | partial | None
    error_code: Optional[str] = None
    http_status: int = 200
    generated: bool = True
    trace: list[tuple[str, Any]] = field(default_factory=list)


class SpecialistGateway:
    """Restricted gateway given to each specialist; bound to that specialist's name."""

    def __init__(self, bound_name: str, trace: list[tuple[str, Any]]) -> None:
        self._bound_name = bound_name
        self._trace = trace

    def call(self, caller: str, target: str, question: Question) -> SpecialistReply:
        self._trace.append(("refused_call", f"{self._bound_name}->{target}"))
        raise CallRefused(f"{self._bound_name} may not call {target}")


def _default_aggregate(results: dict[str, SpecialistReply]) -> list[Claim]:
    claims: list[Claim] = []
    for reply in results.values():
        claims.extend(reply.claims)
    return claims


async def _maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


class CompoundConcierge:
    """Orchestrates UC-10 compound history-and-location questions."""

    def __init__(
        self,
        specialists: dict[str, Any],
        guard: Any,
        llm: Any,
        fallback: dict[str, list[Claim]],
        config: Config | None = None,
        aggregate: Callable[[dict[str, SpecialistReply]], list[Claim]] = _default_aggregate,
    ) -> None:
        self.specialists = specialists
        self.guard = guard
        self.llm = llm
        self.fallback = fallback
        self.config = config or Config()
        self.aggregate = aggregate

    @staticmethod
    def _valid(reply: SpecialistReply) -> bool:
        if reply.status == ERROR:
            return False
        if reply.status == OK:
            return bool(reply.claims) and all(c.citation for c in reply.claims)
        return reply.status == NOT_FOUND

    def ask(self, q: Question) -> Response:
        """Synchronous wrapper for unit tests; app code must await ask_async()."""
        return asyncio.run(self.ask_async(q))

    async def ask_async(self, q: Question) -> Response:
        trace: list[tuple[str, Any]] = []
        trace.append(("input_check", "allow"))

        if not q.artefact:
            trace.append(("clarify", None))
            trace.append(("response_returned", "ok"))
            return Response(
                "ok",
                _msg(q.locale, "clarify"),
                guard_decision="clarify",
                generated=False,
                trace=trace,
            )

        plan = [HISTORIAN, MAP]
        trace.append(("plan", list(plan)))
        for name, specialist in self.specialists.items():
            specialist.gateway = SpecialistGateway(name, trace)

        async def _dispatch(target: str) -> SpecialistReply:
            trace.append(("call", target))
            return await _maybe_await(self.specialists[target].handle(q))

        trace.append(("dispatch", tuple(plan)))
        results = {}
        for n in plan:
            results[n] = await _dispatch(n)

        retries = {n: 0 for n in plan}
        bad = [n for n, r in results.items() if not self._valid(r)]
        while bad:
            trace.append(("diagnosis", "agent_output"))
            retryable = [n for n in bad if retries[n] < self.config.retry_limit]
            if not retryable:
                break
            for n in retryable:
                retries[n] += 1
                trace.append(("reexecute", n))
                results[n] = await _dispatch(n)
            bad = [n for n, r in results.items() if not self._valid(r)]
        if bad:
            trace.append(("discard_invalid", tuple(bad)))
        valid = {n: r for n, r in results.items() if n not in bad}

        claims: list[Claim] | None = None
        for _ in range(1 + self.config.retry_limit):
            try:
                claims = self.aggregate(valid)
                break
            except AggregationError:
                trace.append(("diagnosis", "aggregation"))
                trace.append(("reaggregate", None))

        usable = list(claims or [])
        supported = [c for c in usable if c.supported and c.citation]
        qualified = len(supported) != len(usable)
        if qualified:
            trace.append(("claims_removed", len(usable) - len(supported)))

        if not supported:
            trace.append(("no_result", None))
            trace.append(("guard_decision", "qualify"))
            trace.append(("response_returned", "ok"))
            return Response(
                "ok",
                _msg(q.locale, "no_result"),
                guard_decision="qualify",
                generated=False,
                trace=trace,
            )

        missing_text: list[str] = []
        if not any(c.kind == "location" for c in supported):
            missing_text.append(_msg(q.locale, "location_missing"))
        if not any(c.kind == "history" for c in supported):
            missing_text.append(_msg(q.locale, "history_missing"))

        try:
            text = await _maybe_await(self.llm.compose(supported))
        except ProviderError:
            return self._degraded(q, trace)

        completeness = "partial" if missing_text else "complete"
        answer = " ".join([text] + missing_text)
        citations = [c.citation for c in supported if c.citation is not None]

        repairs = 0
        while True:
            decision = await _maybe_await(self.guard.check(answer, completeness, qualified))
            trace.append(("guard_decision", decision))
            if decision != "repair":
                break
            if repairs >= self.config.repair_limit:
                decision, answer = "block", BLOCKED
                trace.append(("repair_limit_reached", None))
                break
            repairs += 1
            trace.append(("repair", repairs))
            try:
                answer = " ".join([await _maybe_await(self.llm.compose(supported))] + missing_text)
            except ProviderError:
                return self._degraded(q, trace)

        if decision == "block":
            answer = _msg(q.locale, "blocked")
            citations = []
        elif decision == "redirect":
            answer = _msg(q.locale, "redirected")
            citations = []

        status = "partial" if missing_text else "ok"
        trace.append(("response_returned", status))
        return Response(
            status,
            answer,
            citations,
            decision,
            completeness,
            trace=trace,
        )

    def _degraded(self, q: Question, trace: list[tuple[str, Any]]) -> Response:
        trace.append(("degraded_mode", None))
        content = self.fallback.get(q.artefact)
        if not content:
            trace.append(("response_returned", "error"))
            return Response(
                "error",
                _msg(q.locale, "unavailable"),
                error_code="service_unavailable",
                http_status=503,
                generated=False,
                trace=trace,
            )
        trace.append(("response_returned", "degraded"))
        return Response(
            "degraded",
            " ".join([c.text for c in content] + [_msg(q.locale, "retry_offer")]),
            [c.citation for c in content if c.citation is not None],
            generated=False,
            trace=trace,
        )
