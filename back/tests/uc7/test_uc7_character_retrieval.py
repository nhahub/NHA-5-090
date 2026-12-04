"""UC-7 retrieval wired behind CharacterGuide and POST /api/v1/chat (keyword path; no database or model needed)."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.chat import get_idempotency_store, get_rate_limit_store, rate_limiter
from app.config import settings
from app.idempotency import AsyncInMemoryIdempotencyStore
from app.main import app
from app.rate_limit import AsyncInMemoryRateLimiter
from app.specialists.character_guide import CharacterGuide
from app.uc7 import corpus
from app.uc7.factory import get_uc7_engine
from app.uc7.retrieval import UC7RetrievalEngine

RECORDS, SOURCES = corpus.load_corpus()          # the shipped corpus is all Draft
APPROVED = [dict(r, status="Demo Approved") for r in RECORDS]       # test fixture: pretend a reviewer approved them


def guide(records=APPROVED, **kw):
    return CharacterGuide(UC7RetrievalEngine(records, SOURCES, **kw), extra_out_of_era=corpus.out_of_era_for)


@pytest.mark.asyncio
async def test_english_question_gets_in_character_evidence_with_source():
    r = await guide().answer("Who built the Great Pyramid?", character_id="khufu", locale="en", environment="demo")
    assert r.status == "ok" and r.answer.decision == "allow"
    assert r.evidence[0].era_id == "old-kingdom" and r.evidence[0].approval_status == "demo_approved"
    assert r.answer.citations[0].source_url.startswith("https://")


@pytest.mark.asyncio
async def test_arabic_question_gets_arabic_evidence():
    r = await guide().answer("من الذي بنى الهرم الأكبر؟", character_id="khufu", locale="ar", environment="demo")
    assert r.status == "ok" and all(e.locale == "ar" for e in r.evidence)


@pytest.mark.asyncio
@pytest.mark.parametrize("env,flag", [("public", True), ("demo", False)])
async def test_draft_records_are_not_served_in_public_or_without_dev_flag(env, flag):
    r = await guide(RECORDS, dev_index_drafts=flag).answer("Who built the Great Pyramid?", character_id="khufu", locale="en", environment=env)
    assert r.status == "not_found" and r.evidence == ()


@pytest.mark.asyncio
async def test_dev_flag_serves_drafts_in_demo_and_labels_them_draft():
    r = await guide(RECORDS, dev_index_drafts=True).answer("Who built the Great Pyramid?", character_id="khufu", locale="en", environment="demo")
    assert r.status == "ok" and r.evidence[0].approval_status == "draft"


@pytest.mark.asyncio
@pytest.mark.parametrize("q,char,loc", [
    ("هل تحب الآيفون؟", "khufu", "ar"),                  # Arabic modern term, not in the old marker list
    ("What do you think of Cleopatra?", "khufu", "en"),  # a later figure
    ("ماذا تعرف عن كليوباترا؟", "ahmose-i", "ar"),
])
async def test_extra_era_rules_redirect_arabic_and_later_figures(q, char, loc):
    r = await guide().answer(q, character_id=char, locale=loc, environment="demo")
    assert r.status == "out_of_era" and r.evidence == ()


@pytest.mark.asyncio
async def test_question_without_a_stored_answer_is_not_found_not_invented():
    r = await guide().answer("What is your favourite food?", character_id="khufu", locale="en", environment="demo")
    assert r.status == "not_found"


@pytest.mark.asyncio
async def test_engine_ignores_unknown_era_and_other_scope():
    e = UC7RetrievalEngine(APPROVED, SOURCES)
    assert (await e.retrieve("pyramid", locale="en", environment="demo", era_id=None)).evidence == ()
    assert (await e.retrieve("pyramid", locale="en", environment="demo", era_id="old-kingdom", museum_scope="other")).evidence == ()


# ---- through the real route, switched on by configuration ------------------------------------------
@pytest.fixture
def uc7_client(monkeypatch):
    monkeypatch.setattr(settings, "character_retrieval_backend", "uc7")
    monkeypatch.setattr(settings, "uc7_embeddings", "none")
    monkeypatch.setattr(settings, "uc7_dev_index_drafts", True)
    monkeypatch.setattr(settings, "content_environment", "demo")
    get_uc7_engine.cache_clear()
    store = AsyncInMemoryIdempotencyStore(window_seconds=settings.idempotency_window_seconds)
    rate_limiter.clear()
    app.dependency_overrides[get_idempotency_store] = lambda: store
    app.dependency_overrides[get_rate_limit_store] = lambda: AsyncInMemoryRateLimiter(rate_limiter)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    rate_limiter.clear()
    get_uc7_engine.cache_clear()


def post(c, message, character="khufu", locale="en"):
    return c.post("/api/v1/chat", json={"request_id": str(uuid.uuid4()), "locale": locale, "message": message, "character_id": character},
                  headers={"X-Session-Id": "uc7"})


def test_route_serves_uc7_content_when_enabled(uc7_client):
    resp = post(uc7_client, "Who built the Great Pyramid?")
    assert resp.status_code == 200
    j = resp.json()
    assert j["status"] == "ok" and j["guard"]["decision"] == "allow"
    assert j["character"]["id"] == "khufu" and j["citations"] and "Akhet-Khufu" in j["answer"]["text"]


def test_route_arabic_and_out_of_era(uc7_client):
    j = post(uc7_client, "من الذي بنى الهرم الأكبر؟", locale="ar").json()
    assert j["guard"]["decision"] == "allow" and "الهرم" in j["answer"]["text"]
    j = post(uc7_client, "ماذا تعرف عن كليوباترا؟", character="khufu", locale="ar").json()
    assert j["guard"]["decision"] == "redirect" and j["guard"]["reason_code"] == "out_of_era"


def test_default_setting_is_seed():
    """The shipped default must stay "seed" (read from the field, so a local back/.env cannot change this test)."""
    from app.config import Settings
    assert Settings.model_fields["character_retrieval_backend"].default == "seed"


def test_seed_backend_behaviour_is_unchanged(client, monkeypatch):
    monkeypatch.setattr(settings, "character_retrieval_backend", "seed")      # independent of any local .env
    j = client.post("/api/v1/chat", json={"request_id": str(uuid.uuid4()), "locale": "en", "message": "Tell me about your pyramid.", "character_id": "khufu"}).json()
    assert j["guard"]["decision"] == "allow" and "Akhet-Khufu" not in j["answer"]["text"]
