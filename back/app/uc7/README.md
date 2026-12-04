# UC-7 character retrieval (merged from `gem_uc7_api`)

What was merged into `back/`: Arabic-aware keyword search (`arabic.py`, `corpus.py`), the Arabic + English character corpus
(`data/`), pgvector + multilingual-e5-small hybrid search (`store.py`, `embed.py`), and an adapter (`retrieval.py`) that exposes
them through the existing `RetrievalEngine` interface, so `CharacterGuide`, the Guard provenance check, citations and
`POST /api/v1/chat` work unchanged. `CharacterGuide` also takes an optional extra era check (Arabic modern terms, later figures).

What was **not** merged (the backend already has it): the UC-7 route, idempotency store, rate limiter, input Guard.
Also not merged: the Anthropic drafter. The backend only accepts LLM text that is an exact subset of approved claims
(`compose_llm_history_candidate`); UC-7 drafting rewrites sentences, so it conflicts with that rule. Character answers are the approved in-character lines.

## Switch it on (off by default, nothing changes until you do)
    CHARACTER_RETRIEVAL_BACKEND=uc7        # keyword only (Arabic-aware)
    CONTENT_ENVIRONMENT=demo               # the shipped corpus is all Draft; public never serves Draft
    UC7_DEV_INDEX_DRAFTS=true              # local/demo only, until a reviewer marks records Demo/Public Approved

With vectors (needs PostgreSQL + pgvector >= 0.5):
    pip install -e ".[uc7]" && python scripts/fetch_uc7_model.py     # ~80 MB into back/.models/
    UC7_EMBEDDINGS=e5   UC7_PG_DSN="postgresql://user:pass@host/db"  # DSN defaults to DATABASE_URL without "+asyncpg"
If the vector store cannot start, a warning is logged and keyword retrieval still answers.
`UC7_VECTOR_MIN_SIM` (default 0.80) is tuned for multilingual-e5-small only.

## Tests
    pytest tests/uc7                                            # no database needed
    GEM_TEST_PG_DSN="dbname=gem_test" pytest tests/uc7          # adds the pgvector tests (HashEmbedder)

## Known limits (unchanged from UC-7)
Arabic records are Draft and need an Arabic-speaking Egyptologist's review; 6 Arabic keyword misses are kept as xfail;
questions near a record but asking for a fact that is not stored can still return an approved but off-target line (no threshold separates them).
The real e5 model and a real Anthropic/OpenAI call were not run in this merge.
