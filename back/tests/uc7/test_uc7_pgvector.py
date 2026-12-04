"""Needs PostgreSQL with pgvector: GEM_TEST_PG_DSN="dbname=gem_test" (skipped otherwise).
Uses HashEmbedder, so this proves the SQL, status filter, reindex and fusion wiring behind the backend interface.
It says nothing about semantic quality (see scripts/fetch_uc7_model.py and the e5 numbers in docs)."""
import os

import pytest

DSN = os.environ.get("GEM_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="GEM_TEST_PG_DSN not set")

from app.uc7 import corpus                                      # noqa: E402
from app.uc7.embed import HashEmbedder                          # noqa: E402
from app.uc7.retrieval import UC7RetrievalEngine                # noqa: E402

RECORDS, SOURCES = corpus.load_corpus()
APPROVED = [dict(r, status="Demo Approved") for r in RECORDS]


@pytest.fixture()
def store():
    from app.uc7.store import PgStore
    PgStore.reset(DSN)
    s = PgStore(DSN, HashEmbedder())
    s.reindex(corpus.indexable(APPROVED, "demo"), force=True)
    return s


@pytest.mark.asyncio
async def test_hybrid_engine_returns_evidence_through_the_backend_interface(store):
    e = UC7RetrievalEngine(APPROVED, SOURCES, store, min_sim=0.0)
    r = await e.retrieve("Who built the Great Pyramid?", locale="en", environment="demo", era_id="old-kingdom")
    assert r.evidence and all(i.era_id == "old-kingdom" and i.locale == "en" for i in r.evidence)


@pytest.mark.asyncio
async def test_draft_is_never_searchable(store):
    from app.uc7.store import PgStore
    store.reindex(corpus.indexable(RECORDS, "demo"), force=True)           # all Draft -> nothing indexable
    assert store.search("pyramid", "khufu", {"Demo Approved", "Public Approved"}, top_k=5) == []
    e = UC7RetrievalEngine(RECORDS, SOURCES, store, min_sim=0.0)
    r = await e.retrieve("Who built the Great Pyramid?", locale="en", environment="demo", era_id="old-kingdom")
    assert r.evidence == ()


@pytest.mark.asyncio
async def test_database_down_falls_back_to_keyword(store):
    e = UC7RetrievalEngine(APPROVED, SOURCES, store)
    store.dsn = "host=127.0.0.1 port=1 dbname=nope connect_timeout=1"
    r = await e.retrieve("Who built the Great Pyramid?", locale="en", environment="demo", era_id="old-kingdom")
    assert r.evidence
