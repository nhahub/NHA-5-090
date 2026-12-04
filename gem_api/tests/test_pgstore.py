"""Needs a real PostgreSQL with pgvector: GEM_TEST_PG_DSN="dbname=gem_test" (skipped otherwise).
Uses HashEmbedder, so these tests prove the SQL, filters, index, idempotency and fusion logic. They say NOTHING about semantic quality."""
import os, uuid
import pytest

DSN = os.environ.get("GEM_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="GEM_TEST_PG_DSN not set")

from fastapi.testclient import TestClient
from gem_uc7_api import core
from gem_uc7_api.app import Settings, create_app
from gem_uc7_api.embed import HashEmbedder

RECORDS, SOURCES = core.load_corpus()
APPROVED = [dict(r, status="Demo Approved") for r in RECORDS]


@pytest.fixture()
def store():
    from gem_uc7_api.store import PgStore
    PgStore.reset(DSN)
    s = PgStore(DSN, HashEmbedder())
    s.reindex(APPROVED, force=True)
    return s


def test_search_filters_character_and_locale(store):
    hits = store.search("Who built the Great Pyramid?", "khufu", {"Demo Approved"}, top_k=5, locale="en")
    assert hits and all(h[2] == "en" for h in hits)
    ids = {r["chunk_id"] for r in APPROVED if r["character_id"] == "khufu"}
    assert {h[0] for h in hits} <= ids


def test_cross_language_search_returns_both_locales(store):
    hits = store.search("Who built the Great Pyramid?", "khufu", {"Demo Approved"}, top_k=60)
    assert {h[2] for h in hits} == {"en", "ar"}


def test_draft_is_never_returned(store):
    store.reindex(RECORDS, force=True)                    # shipped corpus is all Draft
    assert store.search("pyramid", "khufu", {"Public Approved", "Demo Approved"}) == []
    assert store.search("pyramid", "khufu", {"Draft"})


def test_reindex_is_idempotent_and_picks_up_status_change(store):
    assert store.reindex(APPROVED) == 0                   # nothing re-embedded
    changed = [dict(r, status="Draft") if i == 0 else r for i, r in enumerate(APPROVED)]
    store.reindex(changed)
    assert not any(h[0] == APPROVED[0]["chunk_id"] for h in store.search("x", APPROVED[0]["character_id"], {"Demo Approved"}, top_k=60))


def test_removed_record_is_deleted(store):
    store.reindex(APPROVED[1:])
    assert not any(h[0] == APPROVED[0]["chunk_id"] for h in store.search("x", APPROVED[0]["character_id"], {"Demo Approved", "Draft"}, top_k=60))


def test_model_mismatch_is_refused(store):
    from gem_uc7_api.store import PgStore
    with pytest.raises(RuntimeError):
        PgStore(DSN, HashEmbedder(dim=128))


def test_hybrid_keeps_keyword_hit_first_and_never_leaves_pool(store):
    pool = core.indexable(APPROVED, "demo")
    ev = core.hybrid_search("Who built the Great Pyramid?", pool, "khufu", "en", store)
    kw = core.search("Who built the Great Pyramid?", pool, "khufu", "en")
    assert ev and kw and ev[0]["chunk_id"] == kw[0]["chunk_id"]
    assert all(r["locale"] == "en" and r["character_id"] == "khufu" for r in ev)


def test_hybrid_threshold_keeps_not_found(store):
    pool = core.indexable(APPROVED, "demo")
    assert core.hybrid_search("zzzz qqqq xxxx", pool, "khufu", "en", store, min_sim=0.9) == []


def test_vector_store_failure_falls_back_to_keyword():
    class Broken:
        def search(self, *a, **k): raise RuntimeError("db down")
    pool = core.indexable(APPROVED, "demo")
    ev = core.hybrid_search("Who built the Great Pyramid?", pool, "khufu", "en", Broken())
    assert ev == core.search("Who built the Great Pyramid?", pool, "khufu", "en")[:3]


def test_api_end_to_end_with_pgvector(store):
    app = create_app(Settings(dev_index_drafts=False), APPROVED, SOURCES, None, vstore=store)
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/api/v1/chat", json={"request_id": str(uuid.uuid4()), "locale": "en", "character_id": "khufu",
                                     "message": "Who built the Great Pyramid?"}, headers={"X-Session-Id": "t"})
    assert r.status_code == 200 and r.json()["guard"]["decision"] == "allow"
