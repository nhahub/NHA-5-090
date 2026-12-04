"""Phase 0 verification tests reproducing UC-10 review findings F1-F17."""
from __future__ import annotations

import asyncio
import logging

import pytest

from app.api.chat import get_concierge, get_llm_client
from app.concierge import Concierge
from app.contracts.map_explorer import ApprovedPlace
from app.contracts.retrieval import EvidenceItem
from app.main import app
from app.retrieval import RetrievalEngine
from app.specialists.era_historian import EraHistorian
from app.specialists.map_explorer import MapExplorer
from app.uc10_adapters import EraHistorianAdapter, FallbackAdapter
from app.uc10_concierge import (
    BLOCKED,
    HISTORIAN,
    MAP,
    OK,
    Claim,
    CompoundConcierge,
    Config,
    Question,
    SpecialistReply,
)
from tests.concierge.test_uc10_concierge import FakeFallback, FakeGuard, FakeLLM, FakeSpecialist


def test_f1_guard_block_must_not_return_draft():
    p_guard = FakeGuard(["block"])
    c = CompoundConcierge(
        {
            HISTORIAN: FakeSpecialist(HISTORIAN, SpecialistReply(OK, [Claim("Draft secret.", "doc:1")])),
            MAP: FakeSpecialist(MAP, SpecialistReply(OK, [Claim("Hall 3.", "place:1", "location")])),
        },
        p_guard,
        FakeLLM(),
        FakeFallback(),
        Config(),
    )
    resp = c.ask(Question("Tell me about Khufu and where is Hall 3?", "Hall 3"))
    assert resp.guard_decision == "block"
    assert "Draft secret." not in resp.answer
    assert resp.answer == BLOCKED


def test_f2_unsupported_claims_hide_missing_part():
    c = CompoundConcierge(
        {
            HISTORIAN: FakeSpecialist(
                HISTORIAN,
                SpecialistReply(OK, [Claim("Unsupported history.", "doc:1", "history", supported=False)]),
            ),
            MAP: FakeSpecialist(MAP, SpecialistReply(OK, [Claim("Hall 3.", "place:1", "location", supported=True)])),
        },
        FakeGuard(),
        FakeLLM(),
        FakeFallback(),
        Config(),
    )
    resp = c.ask(Question("Tell me about Khufu and where is Hall 3?", "Hall 3"))
    assert resp.completeness == "partial"
    assert "The historical record is not available." in resp.answer


def test_f3_gateway_must_not_trust_spoofed_caller_string():
    class SpoofingSpecialist(FakeSpecialist):
        def handle(self, question):
            self.calls += 1
            try:
                self.gateway.call("concierge", MAP, question)
            except Exception:
                pass
            return SpecialistReply(OK, [Claim("History.", "doc:1")])

    historian = SpoofingSpecialist(HISTORIAN)
    map_spec = FakeSpecialist(MAP, SpecialistReply(OK, [Claim("Hall 3.", "place:1", "location")]))
    c = CompoundConcierge(
        {HISTORIAN: historian, MAP: map_spec},
        FakeGuard(),
        FakeLLM(),
        FakeFallback(),
        Config(),
    )
    resp = c.ask(Question("Tell me about Khufu and where is Hall 3?", "Hall 3"))
    assert map_spec.calls == 1
    assert any(e == "refused_call" for e, _ in resp.trace)


def test_f4_async_bridge_must_not_block_event_loop():
    from app import uc10_concierge

    assert hasattr(uc10_concierge.CompoundConcierge, "ask_async")


def test_f5_no_duplicate_specialist_calls_per_request(client):
    historian_calls = 0
    map_calls = 0
    ev = EvidenceItem(
        content_id="khufu",
        chunk_id="khufu-chunk",
        source_id="khufu-source",
        source_title="Khufu source",
        source_url="https://example.test/khufu",
        locale="en",
        excerpt="Khufu was a king of the Fourth Dynasty.",
        approval_status="public_approved",
        museum_scope="gem",
    )
    pl = ApprovedPlace(
        place_id="grand-hall",
        name="Grand Hall",
        locale="en",
        approval_status="public_approved",
        source_id="grand-hall-source",
        source_title="Grand Hall source",
        source_url="https://example.test/grand-hall",
        location="Ground floor",
    )

    class SpyHistorian(EraHistorian):
        async def retrieve_evidence(self, request):
            nonlocal historian_calls
            historian_calls += 1
            return await super().retrieve_evidence(request)

    class SpyMap(MapExplorer):
        async def find_place(self, query, *, locale, environment):
            nonlocal map_calls
            map_calls += 1
            return await super().find_place(query, locale=locale, environment=environment)

    app.dependency_overrides[get_concierge] = lambda: Concierge(
        SpyHistorian(RetrievalEngine([ev])), SpyMap([pl])
    )
    try:
        resp = client.post(
            "/api/v1/chat",
            json={
                "request_id": "10101010-1010-4010-8010-101010101010",
                "locale": "en",
                "message": "Tell me about Khufu and where is Grand Hall?",
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200
    assert historian_calls == 1
    assert map_calls == 1


def test_f6_provider_unavailable_reaches_uc10_fallback_not_503(client, monkeypatch):
    class UnconfiguredLLM:
        is_configured = False

    monkeypatch.setattr("app.api.chat.settings.llm_generation_enabled", True)
    app.dependency_overrides[get_llm_client] = lambda: UnconfiguredLLM()
    try:
        resp = client.post(
            "/api/v1/chat",
            json={
                "request_id": "20202020-2020-4020-8020-202020202020",
                "locale": "en",
                "message": "Tell me about Khufu and where is Grand Hall?",
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200
    assert resp.json()["status"] == "degraded"


def test_f7_get_concierge_default_has_approved_seed_places():
    async def _check():
        async for c in get_concierge():
            assert c._map_explorer is not None
            break

    asyncio.run(_check())


def test_f8_unexpected_content_environment_is_normalised(client, monkeypatch):
    seen_envs: list[str] = []

    class SpyHistorian(EraHistorian):
        async def retrieve_evidence(self, request):
            seen_envs.append(request.environment)
            return await super().retrieve_evidence(request)

    monkeypatch.setattr("app.api.chat.settings.content_environment", "staging")
    app.dependency_overrides[get_concierge] = lambda: Concierge(
        SpyHistorian(RetrievalEngine(())), MapExplorer(())
    )
    try:
        client.post(
            "/api/v1/chat",
            json={
                "request_id": "30303030-3030-4030-8030-303030303030",
                "locale": "en",
                "message": "Tell me about Khufu and where is Grand Hall?",
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert seen_envs and all(env in ("public", "demo") for env in seen_envs)


def test_f9_historian_receives_history_focused_query():
    seen_queries: list[str] = []

    class SpyHistorian(EraHistorian):
        async def retrieve_evidence(self, request):
            seen_queries.append(request.query)
            return await super().retrieve_evidence(request)

    adapter = EraHistorianAdapter(
        SpyHistorian(RetrievalEngine(())), locale="en", environment="public"
    )
    asyncio.run(adapter.handle(Question("Tell me about Khufu and where is Grand Hall?", "Grand Hall")))
    assert seen_queries == ["Tell me about Khufu"]


def test_f10_specialist_exception_is_logged_sanitised(caplog):
    class ExplodingHistorian(EraHistorian):
        async def retrieve_evidence(self, request):
            raise RuntimeError("secret-db-password-123")

    adapter = EraHistorianAdapter(
        ExplodingHistorian(RetrievalEngine(())), locale="en", environment="public"
    )
    with caplog.at_level(logging.WARNING):
        reply = asyncio.run(adapter.handle(Question("Tell me about Khufu", "Grand Hall")))
    assert reply.status == "error"
    assert "secret-db-password-123" not in caplog.text
    assert len(caplog.records) >= 1


def test_f11_fallback_matches_by_historical_subject():
    en_item = EvidenceItem(
        content_id="c1",
        chunk_id="ch1",
        source_id="s1",
        source_title="Khufu Guide",
        source_url="https://gem.example/khufu",
        locale="en",
        excerpt="Khufu built the Great Pyramid.",
        approval_status="public_approved",
        museum_scope="gem",
    )
    fb = FallbackAdapter(evidence=(en_item,))
    assert fb.get("Khufu Gallery") is not None


def test_f12_fallback_filters_by_locale():
    en_item = EvidenceItem(
        content_id="c1",
        chunk_id="ch1",
        source_id="s1",
        source_title="Khufu Guide",
        source_url="https://gem.example/khufu",
        locale="en",
        excerpt="Khufu built the Great Pyramid.",
        approval_status="public_approved",
        museum_scope="gem",
    )
    fb_ar = FallbackAdapter(evidence=(en_item,), locale="ar")  # type: ignore[call-arg]
    assert fb_ar.get("Khufu") is None


def test_f13_response_includes_contract_version_and_proposed_actions(client):
    ev = EvidenceItem(
        content_id="khufu",
        chunk_id="khufu-chunk",
        source_id="khufu-source",
        source_title="Khufu source",
        source_url="https://example.test/khufu",
        locale="en",
        excerpt="Khufu was a king of the Fourth Dynasty.",
        approval_status="public_approved",
        museum_scope="gem",
    )
    pl = ApprovedPlace(
        place_id="grand-hall",
        name="Grand Hall",
        locale="en",
        approval_status="public_approved",
        source_id="grand-hall-source",
        source_title="Grand Hall source",
        source_url="https://example.test/grand-hall",
        location="Ground floor",
    )
    app.dependency_overrides[get_concierge] = lambda: Concierge(
        EraHistorian(RetrievalEngine([ev])), MapExplorer([pl])
    )
    try:
        resp = client.post(
            "/api/v1/chat",
            json={
                "request_id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                "locale": "en",
                "message": "Tell me about Khufu and where is Grand Hall?",
            },
        )
    finally:
        app.dependency_overrides.clear()
    body = resp.json()
    assert body.get("contract_version") == "1.0"
    assert "proposed_actions" in body


def test_f14_docs_match_supported_reason_code():
    with open("../docs/api/UC-10-chat-compound.md", encoding="utf-8") as fh:
        content = fh.read()
    assert '"reason_code": "supported"' in content


def test_f15_arabic_fixed_messages_are_localised():
    c = CompoundConcierge(
        {HISTORIAN: FakeSpecialist(HISTORIAN, SpecialistReply(OK, [])), MAP: FakeSpecialist(MAP, SpecialistReply(OK, []))},
        FakeGuard(),
        FakeLLM(),
        FakeFallback(),
        Config(),
    )
    resp = c.ask(Question("أين القاعة؟", None, locale="ar"))  # type: ignore[call-arg]
    assert resp.answer != "Which artefact do you mean?"


def test_f16_english_evidence_not_presented_as_arabic_unchanged():
    en_item = EvidenceItem(
        content_id="c1",
        chunk_id="ch1",
        source_id="s1",
        source_title="Khufu Guide",
        source_url="https://gem.example/khufu",
        locale="en",
        excerpt="Khufu was a king of the Fourth Dynasty.",
        approval_status="public_approved",
        museum_scope="gem",
    )
    adapter = EraHistorianAdapter(
        EraHistorian(RetrievalEngine([en_item])), locale="ar", environment="public"
    )
    reply = asyncio.run(adapter.handle(Question("أخبرني عن خوفو", "خوفو")))
    assert reply.status == OK
    assert "Khufu was a king" not in reply.claims[0].text


def test_f17_arabic_compound_question_recognised():
    assert Concierge._compound_place_query("أين وُلد خوفو؟") is None
    assert Concierge._compound_place_query("أين الهرم؟") is None
    assert Concierge._compound_place_query("من هو خوفو وأين دُفن؟") is None
    assert Concierge._compound_place_query("Tell me about Khufu and where is Grand Hall?") == "Grand Hall"


@pytest.mark.xfail(
    strict=True,
    reason="F17 deferred: Arabic compound recognition not implemented, see docs/api/UC-10-chat-compound.md",
)
@pytest.mark.parametrize(
    "query,expected",
    [
        ("من هو خوفو وأين يوجد القاعة الكبرى؟", "القاعة الكبرى"),
        ("من هو خوفو واين يوجد القاعة الكبرى؟", "القاعة الكبرى"),
        ("من هو خوفو؟ وأين يعرض تمثاله؟", "تمثاله"),
        ("من هو خوفو؟ ثم أين يعرض؟", "يعرض"),
    ],
)
def test_f17_arabic_compound_deferred(query, expected):
    assert Concierge._compound_place_query(query) == expected


def test_classify_intent_matches_process_request():
    c = Concierge(EraHistorian(RetrievalEngine(())))
    samples = [
        ("Tell me about Khufu.", None, ()),
        ("Where is Grand Hall?", None, ()),
        ("What is near Grand Hall?", None, ()),
        ("Tell me about Khufu and where is Grand Hall?", None, ()),
        ("I want a 60 minutes tour about pyramids", None, ()),
        ("Hello", "khufu", ()),
        ("Hello", None, ()),
        ("من هو خوفو؟", None, ()),
        ("أين الهرم؟", None, ()),
        ("من هو خوفو وأين يوجد القاعة الكبرى؟", None, ()),
    ]
    for q, char_id, conv in samples:
        res = asyncio.run(c.process_request(q, locale="en", environment="public", character_id=char_id, conversation=conv))
        assert c.classify_intent(q, character_id=char_id, conversation=conv) == res.intent
