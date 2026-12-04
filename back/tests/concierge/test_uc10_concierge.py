"""
UC-10 — Ask a compound question answered by several specialists.
Component tests: reference Concierge + UC-10 Gherkin scenarios (Section 8.3).

HOW TO CONNECT THE REAL SYSTEM
    Part 1 is a small in-memory REFERENCE Concierge so the tests run before the
    real system exists. Part 2 is the test suite. When the real Concierge is
    ready: delete Part 1, import the real classes instead, and adapt the
    `build` fixture in Part 2 so it returns the real object plus the same test
    doubles. The assertions do not need to change.

    The real Concierge must expose:
        ask(Question) -> Response  with: status, answer, citations,
        guard_decision, completeness, error_code, http_status, generated, trace

NOT SPECIFIED IN THE REPORT (open items of the UC-10 chapter; not asserted)
    * what the visitor sees when the repair limit is reached
    * the public status when no usable result remains
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Callable, Optional

import pytest

from app.uc10_concierge import (
    AggregationError,
    CallRefused,
    Claim,
    CompoundConcierge as Concierge,
    Config,
    HISTORIAN,
    LOCATION_MISSING,
    MAP,
    NOT_FOUND,
    OK,
    ProviderError,
    Question,
    SpecialistReply,
)

warnings.filterwarnings("ignore", category=pytest.PytestUnknownMarkWarning)

ARTEFACTS = ["Seed Artefact 1", "Seed Artefact 2"]
ART = ARTEFACTS[0]
SECRET = "boom-secret-provider-detail"


# --------------------------------------------------------------------------
# Test doubles
# --------------------------------------------------------------------------
class FakeSpecialist:
    """Returns the scripted replies in order; the last one repeats."""

    def __init__(self, name, *replies, tries_to_call=None):
        self.name = name
        self.replies = list(replies)
        self.calls = 0
        self.gateway = None
        self.tries_to_call = tries_to_call

    def handle(self, question):
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        if self.tries_to_call:
            try:
                self.gateway.call(self.name, self.tries_to_call, question)
            except CallRefused:
                pass
        return reply


class FakeLLM:
    def __init__(self, fail=False):
        self.fail = fail
        self.composed_with = []

    def compose(self, claims):
        if self.fail:
            raise ProviderError(SECRET)
        self.composed_with.append([c.text for c in claims])
        return " ".join(c.text for c in claims)


class FakeGuard:
    """Scripted decisions; default: qualify if claims were removed, else allow."""

    def __init__(self, decisions=None):
        self.decisions = list(decisions) if decisions else None
        self.requests = []

    def check(self, answer, completeness, qualified):
        self.requests.append({"answer": answer, "completeness": completeness})
        if self.decisions:
            return self.decisions.pop(0) if len(self.decisions) > 1 else self.decisions[0]
        return "qualify" if qualified else "allow"


class FakeFallback(dict):
    """Approved static content by artefact; counts reads."""

    reads = 0

    def get(self, key, default=None):
        FakeFallback.reads += 1
        return super().get(key, default)


def historian_ok():
    return SpecialistReply(OK, [Claim("Dated to the New Kingdom.", "doc:h1")])


def map_ok():
    return SpecialistReply(OK, [Claim("Displayed in Hall 3.", "place:p7", "location")])


def map_invalid():
    return SpecialistReply(OK, [Claim("Displayed in Hall 3.", None, "location")])


def not_found():
    return SpecialistReply(NOT_FOUND)


def ask(parts, artefact=ART):
    return parts["concierge"].ask(
        Question(f"Tell me about {artefact} and where it is", artefact))


def events(resp, name):
    return [d for e, d in resp.trace if e == name]


@pytest.fixture
def build():
    def _build(historian=None, map_=None, llm=None, guard=None,
               fallback=None, config=None, aggregate=None):
        FakeFallback.reads = 0
        parts = {
            "historian": historian or FakeSpecialist(HISTORIAN, historian_ok()),
            "map": map_ or FakeSpecialist(MAP, map_ok()),
            "llm": llm or FakeLLM(),
            "guard": guard or FakeGuard(),
            "fallback": fallback if fallback is not None else FakeFallback(),
        }
        kwargs = {"config": config or Config()}
        if aggregate:
            kwargs["aggregate"] = aggregate
        parts["concierge"] = Concierge(
            {HISTORIAN: parts["historian"], MAP: parts["map"]},
            parts["guard"], parts["llm"], parts["fallback"], **kwargs)
        return parts
    return _build


req = pytest.mark.req


# --------------------------------------------------------------------------
# Component Scenarios (UC-10)
# --------------------------------------------------------------------------
@req("REQ8", "REQ13", "REQ18")
@pytest.mark.parametrize("artefact", ARTEFACTS)
def test_history_and_location_in_one_question(build, artefact):
    p = build()
    r = ask(p, artefact)

    assert events(r, "plan") == [[HISTORIAN, MAP]]
    assert events(r, "dispatch") == [(HISTORIAN, MAP)]
    assert p["historian"].calls == 1 and p["map"].calls == 1
    assert events(r, "refused_call") == []
    assert len(p["guard"].requests) == 1
    assert p["guard"].requests[0]["completeness"] == "complete"
    assert r.guard_decision == "allow"
    assert r.status == "ok" and r.completeness == "complete"
    assert "Dated to the New Kingdom." in r.answer
    assert "Displayed in Hall 3." in r.answer
    assert set(r.citations) == {"doc:h1", "place:p7"}
    names = [e for e, _ in r.trace]
    assert names.index("response_returned") > max(
        i for i, n in enumerate(names) if n == "guard_decision")


@req("REQ13", "REQ18")
def test_question_lacks_the_information_the_plan_needs(build):
    p = build()
    r = p["concierge"].ask(Question("Where is it displayed?", None))

    assert p["historian"].calls == 0 and p["map"].calls == 0
    assert r.guard_decision == "clarify"
    assert r.answer.endswith("?")


@req("REQ13", "REQ19")
def test_invalid_reply_is_reexecuted_for_the_affected_agent_only(build):
    p = build(map_=FakeSpecialist(MAP, map_invalid(), map_ok()))
    r = ask(p)

    assert events(r, "diagnosis") == ["agent_output"]
    assert events(r, "reexecute") == [MAP]
    assert p["historian"].calls == 1
    assert p["map"].calls == 2
    assert p["map"].calls - 1 <= Config().retry_limit
    assert r.status == "ok" and r.completeness == "complete"
    assert "Displayed in Hall 3." in r.answer


@req("REQ13", "REQ18")
def test_retry_limit_reached_and_valid_partial_result_is_kept(build):
    cfg = Config(retry_limit=2)
    p = build(map_=FakeSpecialist(MAP, map_invalid()), config=cfg)
    r = ask(p)

    assert p["map"].calls == 1 + cfg.retry_limit
    assert p["historian"].calls == 1
    assert events(r, "discard_invalid") == [(MAP,)]
    assert r.status == "partial"
    assert p["guard"].requests[0]["completeness"] == "partial"
    assert "Dated to the New Kingdom." in r.answer and "doc:h1" in r.citations
    assert LOCATION_MISSING in r.answer
    assert "Hall 3" not in r.answer
    assert SECRET not in r.answer and "error" not in r.answer.lower()


@req("REQ13", "REQ10", "REQ19")
def test_one_specialist_finds_nothing(build):
    p = build(map_=FakeSpecialist(MAP, not_found()))
    r = ask(p)

    assert r.status == "partial"
    assert LOCATION_MISSING in r.answer
    assert "Hall" not in r.answer
    assert r.citations == ["doc:h1"]
    assert p["map"].calls == 1
    assert events(r, "reexecute") == []


@req("REQ13", "REQ19", "REQ18")
def test_no_usable_result_remains(build):
    p = build(historian=FakeSpecialist(HISTORIAN, not_found()),
              map_=FakeSpecialist(MAP, not_found()))
    r = ask(p)

    assert r.guard_decision == "qualify"
    assert r.citations == []
    assert p["llm"].composed_with == []
    assert FakeFallback.reads == 0
    assert events(r, "degraded_mode") == []


@req("REQ13")
def test_aggregation_problem_aggregates_again_without_new_calls(build):
    state = {"n": 0}

    def flaky(results):
        state["n"] += 1
        if state["n"] == 1:
            raise AggregationError("merge failed")
        return [c for r in results.values() for c in r.claims]

    p = build(aggregate=flaky)
    r = ask(p)

    assert events(r, "diagnosis") == ["aggregation"]
    assert p["historian"].calls == 1 and p["map"].calls == 1
    assert r.status == "ok" and r.completeness == "complete"


@req("REQ24", "REQ18")
def test_provider_fails_and_approved_fallback_is_available(build):
    fb = FakeFallback({ART: [Claim("Approved summary.", "doc:f1")]})
    p = build(llm=FakeLLM(fail=True), fallback=fb)
    r = ask(p)

    assert r.status == "degraded"
    assert r.generated is False
    assert r.citations == ["doc:f1"]
    assert "try again" in r.answer.lower()
    assert SECRET not in r.answer
    assert len(p["guard"].requests) == 0


@req("REQ24")
def test_provider_fails_and_no_fallback_content_exists(build):
    p = build(llm=FakeLLM(fail=True), fallback=FakeFallback())
    r = ask(p)

    assert r.error_code == "service_unavailable"
    assert r.http_status == 503
    assert SECRET not in r.answer and "Traceback" not in r.answer


@req("REQ18", "REQ19")
def test_unsupported_claim_is_removed_or_qualified_before_the_final_guard(build):
    historian = FakeSpecialist(HISTORIAN, SpecialistReply(OK, [
        Claim("Dated to the New Kingdom.", "doc:h1"),
        Claim("Found in a royal tomb.", "doc:h2", supported=False),
    ]))
    p = build(historian=historian)
    r = ask(p)

    assert "Found in a royal tomb." not in r.answer
    assert "Dated to the New Kingdom." in r.answer
    assert "Displayed in Hall 3." in r.answer
    assert r.guard_decision == "qualify"
    assert len(p["llm"].composed_with) == 1
    assert all("royal tomb" not in t for t in p["llm"].composed_with[0])


@req("REQ18")
def test_final_guard_asks_for_a_bounded_repair(build):
    cfg = Config(repair_limit=2)

    p = build(guard=FakeGuard(["repair", "allow"]), config=cfg)
    r = ask(p)
    assert events(r, "repair") == [1]
    assert len(p["guard"].requests) == 2
    assert len(p["llm"].composed_with) == 2
    assert r.guard_decision == "allow"
    names = [e for e, _ in r.trace]
    assert names.index("response_returned") > max(
        i for i, n in enumerate(names) if n == "guard_decision")

    p = build(guard=FakeGuard(["repair"]), config=cfg)
    r = ask(p)
    assert len(events(r, "repair")) <= cfg.repair_limit
    assert len(p["guard"].requests) <= 1 + cfg.repair_limit
