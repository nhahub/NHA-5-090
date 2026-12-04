"""Builds the process-wide UC-7 engine once (corpus load, optional e5 model + pgvector index)."""
from __future__ import annotations

import logging
from functools import lru_cache

from app.config import settings
from app.uc7 import corpus
from app.uc7.retrieval import UC7RetrievalEngine

log = logging.getLogger("gem.uc7")


def _environment() -> str:
    return "demo" if settings.content_environment == "demo" else "public"       # same rule as app/api/chat.py


def _dsn() -> str | None:
    if settings.uc7_pg_dsn:
        return settings.uc7_pg_dsn
    url = settings.database_url                                                # SQLAlchemy URL -> libpq URL for psycopg
    return url.replace("postgresql+asyncpg://", "postgresql://", 1) if url.startswith("postgresql+asyncpg://") else None


@lru_cache(maxsize=1)
def get_uc7_engine() -> UC7RetrievalEngine:
    records, sources = corpus.load_corpus()
    vstore = None
    if settings.uc7_embeddings == "e5":
        try:
            from app.uc7.embed import OnnxE5Embedder
            from app.uc7.store import PgStore
            vstore = PgStore(_dsn(), OnnxE5Embedder())
            n = vstore.reindex(corpus.indexable(records, _environment(), settings.uc7_dev_index_drafts))
            log.info("uc7 vector store ready (%s chunks re-embedded)", n)
        except Exception as exc:        # misconfiguration must not take the Concierge down; keyword retrieval still answers
            log.warning("uc7 vector store unavailable, using keyword retrieval only: %s: %s", type(exc).__name__, exc)
            vstore = None
    return UC7RetrievalEngine(records, sources, vstore, dev_index_drafts=settings.uc7_dev_index_drafts,
                              min_sim=settings.uc7_vector_min_sim)
