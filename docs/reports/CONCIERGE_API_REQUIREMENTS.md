# Central Concierge — API & Integration Requirements

## 1. Expected LLM Providers (`back/app/llm.py`)
`LLMClient` supports two providers selected via `LLM_PROVIDER`:
- **`openai`** (OpenAI Responses API): requires `OPENAI_API_KEY` and `OPENAI_MODEL`.
- **`sovereign`** (SovereignEG Chat API): requires `SOVEREIGN_API` and `SOVEREIGN_MODEL`.

## 2. Required Environment Variables (`back\.env`)
| Variable | Purpose |
| :--- | :--- |
| `LLM_GENERATION_ENABLED` | Set to `true` to enable LLM composition (defaults to `false`, returning deterministic approved evidence) |
| `LLM_PROVIDER` | `openai` or `sovereign` |
| `OPENAI_API_KEY` / `SOVEREIGN_API` | Provider API key (never commit) |
| `OPENAI_MODEL` / `SOVEREIGN_MODEL` | Target model name |
| `CONTENT_RETRIEVAL_BACKEND` | `seed` (default) or `postgres` (for pgvector RAG) |
| `DATABASE_URL` | PostgreSQL + `pgvector` connection string (required when `CONTENT_RETRIEVAL_BACKEND=postgres`) |

## 3. Why Concierge Currently Uses Static/Seed Evidence
- By default, `LLM_GENERATION_ENABLED=false` and `CONTENT_RETRIEVAL_BACKEND=seed`, so the Concierge composes answers deterministically from `approved_seed_evidence()` without calling an external LLM or vector database.
