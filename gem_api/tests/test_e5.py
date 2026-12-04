"""Needs the real model (python scripts/fetch_model.py) AND Postgres+pgvector: GEM_TEST_PG_DSN="dbname=gem_test". Skipped otherwise.
Examples were checked by hand against the real model on 2026-12-03; numbers for the whole set come from scripts/eval_retrieval.py."""
import os, uuid, pathlib
import pytest

DSN = os.environ.get("GEM_TEST_PG_DSN")
MODEL = pathlib.Path(__file__).resolve().parents[1] / "models" / "multilingual-e5-small" / "model_quantized.onnx"
pytestmark = pytest.mark.skipif(not (DSN and MODEL.exists()), reason="needs GEM_TEST_PG_DSN and the e5 model files")

from fastapi.testclient import TestClient
from gem_uc7_api import core
from gem_uc7_api.app import Settings, create_app

RECORDS, SOURCES = core.load_corpus()
APPROVED = [dict(r, status="Demo Approved") for r in RECORDS]


@pytest.fixture(scope="module")
def client():
    from gem_uc7_api.embed import OnnxE5Embedder
    from gem_uc7_api.store import PgStore
    PgStore.reset(DSN)
    store = PgStore(DSN, OnnxE5Embedder())
    store.reindex(APPROVED, force=True)
    return TestClient(create_app(Settings(dev_index_drafts=False), APPROVED, SOURCES, None, vstore=store), raise_server_exceptions=False)


def ask(c, locale, char, msg):
    r = c.post("/api/v1/chat", json={"request_id": str(uuid.uuid4()), "locale": locale, "character_id": char, "message": msg},
               headers={"X-Session-Id": str(uuid.uuid4())})
    assert r.status_code == 200
    return r.json()


def test_embedding_dimension_and_prefix_behaviour():
    from gem_uc7_api.embed import OnnxE5Embedder
    e = OnnxE5Embedder()
    q = e.embed_query("Who built the Great Pyramid?")
    a, b = e.embed_passages(["Khufu built the Great Pyramid at Giza.", "I like pizza with cheese."])
    dot = lambda x, y: sum(i * j for i, j in zip(x, y))
    assert len(q) == 384 and dot(q, a) > dot(q, b)


def test_arabic_question_finds_english_evidence(client):
    d = ask(client, "en", "khufu", "مين اللي بنى الهرم الاكبر؟")
    assert d["guard"]["decision"] == "allow" and "Great Pyramid" in d["answer"]["text"]


def test_english_question_finds_arabic_evidence(client):
    d = ask(client, "ar", "cleopatra-vii", "Who was your father?")
    assert d["guard"]["decision"] == "allow" and "أوليتس" in d["answer"]["text"]


def test_paraphrase_without_keyword_overlap_is_found(client):
    d = ask(client, "en", "khufu", "Where did the stone for the pyramid come from?")
    assert d["guard"]["decision"] == "allow" and d["citations"]


def test_unrelated_question_gets_no_approved_source(client):
    assert ask(client, "en", "khufu", "What is your favourite food?")["guard"]["reason_code"] == "no_approved_source"
    assert ask(client, "ar", "ahmose-i", "هل تحب الموسيقى؟")["guard"]["reason_code"] == "no_approved_source"
