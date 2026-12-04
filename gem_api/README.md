# UC-7 character chat — FastAPI route

`POST /api/v1/chat` (Report Section 10.1 + 10.5) for Khufu, Ahmose I and Cleopatra VII.

    pip install fastapi uvicorn httpx pytest anthropic
    python -m pytest -q                                   # 138 pass, 15 skipped (need Postgres + model), 6 expected failures (known Arabic keyword gaps)
    GEM_DEV_INDEX_DRAFTS=1 python -m gem_uc7_api           # local dev: serves Draft records on http://127.0.0.1:8000

    curl -s localhost:8000/api/v1/chat -H 'content-type: application/json' -H 'X-Session-Id: me' \
      -d '{"request_id":"3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90","locale":"en","character_id":"khufu","message":"Who built the Great Pyramid?"}'

Without `GEM_DEV_INDEX_DRAFTS=1` every answer is `qualify`, because the shipped corpus is `Draft` (Section 7: Draft is never indexed).

## Implemented
success shape; Guard decisions as HTTP 200; 422 invalid_input / message_too_long / request_id_reused; 409 duplicate_in_progress;
429 rate_limited (+Retry-After); 500 internal_error with no detail; idempotency (10 min); rate limit (20/min per session, IP if no session);
Guard before any LLM call; LLM sentences not backed by retrieved evidence are dropped; LLM failure falls back to approved static text.

## Not implemented / assumptions
- `character_id` is required here. Without it the Concierge would route (UC-5/6/10), which is not in this build.
- 503 service_unavailable is unreachable: the LLM is only called when approved evidence exists, and a failed LLM falls back to that evidence.
- In-memory idempotency store and rate limiter: single process only. Move to Redis/PostgreSQL for more than one worker.
- No auth, no persistence of conversations, no LLM yet: pass a `Drafter` to `create_app(drafter=...)` (see `core.Drafter`).

## LLM (Claude)
    export ANTHROPIC_API_KEY=...          # never commit it
    export GEM_LLM_MODEL=claude-haiku-5-5 # optional, this is the default
    GEM_DEV_INDEX_DRAFTS=1 python -m gem_uc7_api    # prints "drafter: AnthropicDrafter"

Without the key it prints `TemplateDrafter` and answers from the approved in-character lines.
Claude only drafts from approved evidence. Around it: Guard before the call (no LLM for injection / out-of-era / no evidence),
and after it: chunk_id must be in the retrieved set, every sentence must be grounded in its evidence record (>= 60% of its words),
no out-of-era word, and any failure or bad JSON falls back to approved static text.
**Tested only with a fake client (no key was available when this was written): run one real call before demo day.**

## Arabic (locale "ar")
`data/corpus_ar.json`: 29 records, one per English record, same ids / characters / sources, written in simple Modern Standard Arabic.
Nothing was added that the English record does not say (a test compares every number). **All are `Draft`: an Arabic-speaking Egyptologist must check
the translations and the spelling of names (e.g. جدف رع / حتب حرس / سقنن رع) before `Demo Approved`.** Citation titles are still the English source titles.

What changed around it (`arabic.py`, `core.py`, `llm.py`):
- Retrieval: normalisation (hamza, ya, ta marbuta, tashkeel, Arabic digits), light stemming (ال / و / ب / ل / ف, common suffixes), a synonym table, Egyptian-dialect stop words.
- Guard in Arabic: out-of-era and modern words (with or without ال / و / ب / ل), injection phrases. Same post-checks on the LLM output as in English.
- Visitor-facing fixed texts, character names and era labels are Arabic when `locale` is `ar`. Claude is told to write Arabic and to reuse the evidence wording.
- Not done: an Arabic question sent with `locale: "en"` (or the reverse) finds nothing; cross-language search needs embeddings.

Measured retrieval, keyword only: 23 tuning questions, all first. 19 questions written afterwards and not tuned on: 13 first, 15 in the top 3.
The 6 misses are `xfail` tests in `tests/test_arabic.py`. The Arabic LLM path (grounding threshold 0.6 on inflected Arabic words) is tested only with the fake client.

## PostgreSQL + pgvector + embeddings (hybrid retrieval)
    sudo apt install postgresql postgresql-16-pgvector          # pgvector >= 0.5 (HNSW). Tested: PostgreSQL 16, pgvector 0.6.0
    pip install "psycopg[binary]" pgvector onnxruntime tokenizers numpy
    python scripts/fetch_model.py                               # multilingual-e5-small int8 ONNX, ~80 MB download, SHA-256 checked
    GEM_TEST_PG_DSN="dbname=gem_test" python -m pytest -q       # 153 pass, 6 xfail
    GEM_PG_DSN="dbname=gem" GEM_EMBEDDINGS=e5 GEM_DEV_INDEX_DRAFTS=1 python -m gem_uc7_api
    GEM_EVAL_DSN="dbname=gem_eval" python scripts/eval_retrieval.py   # reproduces the numbers below

- `embed.py`: `Embedder` port (`embed_passages`, `embed_query`). `OnnxE5Embedder` adds the e5 `query: ` / `passage: ` prefixes, mean-pools and L2-normalises. `HashEmbedder` is for tests only.
- `store.py`: `PgStore` keeps ids, metadata and vectors (HNSW, cosine); text stays in the corpus. `reindex()` is idempotent, re-embeds only changed text, applies status changes, deletes removed records. The index remembers its model and refuses another until `PgStore.reset(dsn)` + `reindex`.
- `core.hybrid_search`: keyword + vector fused with weighted RRF (keyword counts half). Vector search covers both languages and maps each fact to its record in the visitor's locale (the Arabic corpus keeps the English ids), so an Arabic question can use an English-only fact and the reverse. A fact must reach `GEM_VECTOR_MIN_SIM` (default 0.80) to count; without that the "no approved source" answer could never happen. If the database is down, retrieval falls back to keyword only.
- Draft/status rule applied twice: only indexable records are embedded, and the SQL filters by status. Records with no in-character line (kh-8, kh-9, ah-8, ah-9, ah-10, cl-9) are never served.

### Measured (real model, real PostgreSQL; `scripts/eval_retrieval.py`)
Answerable questions, first result correct / correct in top 3:

| questions | keyword | vector only (no threshold) | hybrid (defaults) |
|---|---|---|---|
| Arabic, Arabic corpus (42) | 36 / 38 | 36 / 41 | 38 / 39 |
| English, English corpus (27) | 14 / 17 | 24 / 26 | 22 / 24 |
| Arabic question, English corpus (42) | cannot | 36 / 41 | 33 / 34 |
| English question, Arabic corpus (27) | cannot | 24 / 26 | 23 / 24 |

Hybrid first result correct: 116 of 138 (84%). Questions with no stored answer: unrelated ones ("favourite food") correctly return nothing 19 of 20; **questions that are near a record but ask for a fact that is not stored ("how tall was the Great Pyramid?") return nothing only 4 of 18**. The embedding similarity of those is the same as that of real questions (AUC 0.70), so no threshold can separate them. The answer is then an approved but off-target fact. Fixing that needs the drafting step (let Claude return "none of this evidence answers the question"), which is not done and needs a real API key to test.

`min_sim` trade-off (held-out half): 0.78 -> 90% first-correct but only 60% of unrelated questions rejected; 0.80 -> 86% / 90%; 0.82 -> 83% / 90%; 0.84 -> 68% / 90%. e5 scores are compressed (unrelated text scores about 0.73-0.80), which is why the usual 0.3-0.5 does not work.

Caveats: 138 questions, 20 unrelated and 18 on-topic negatives, so every percentage has a wide error margin; the cross-language sets reuse the same questions; the English questions were written by the same author as the corpus work. Query latency measured 40-75 ms end to end on CPU (4 threads) including the database.
Model provenance: the weights come from the npm package `dsh-plugin-discover-model` (a repackaging of `Xenova/multilingual-e5-small`, MIT upstream). Its SHA-256 values are checked against that package's own manifest, not against Hugging Face. For production, export or download the model from `intfloat/multilingual-e5-small` yourself and point `GEM_E5_DIR` at it.
Still untested: a real Anthropic call (no key was available).
