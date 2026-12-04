# UC-08 Tour Planner Handoff

Status snapshot: 3 December 2026. No PostgreSQL access is available for this work, so database runtime checks are explicitly deferred and are not treated as a blocker for offline UC-08 work.

## Requirement status

| Requirement / behavior | Status | Implemented | Remaining |
|:--|:--|:--|:--|
| REQ8: route tour requests only to Tour Planner | Partial | Concierge routes recognized tour requests to `TourPlanner`; the Planner has no specialist calls. Chat supplies prior conversation context, request/trace IDs, and locale. | Intent and criterion extraction are still narrow and primarily English-oriented. Database persistence remains unverified without PostgreSQL access. |
| REQ12: choose an authored tour by time and interest | Implemented in code | Repository loads authored tours; Planner requires both criteria and selects a fitting, interest-matching tour. | PostgreSQL query/runtime behavior is deferred; the SQL can still be checked statically against the canonical schema. |
| REQ12: deterministic selection | Implemented | Highest interest-match count, then longest fitting duration, then lowest `tour_id`. | None identified in the pure selection rule. |
| REQ12/REQ19: preserve authored stops | Implemented in code | Planner returns only authored stops in their order; PostgreSQL query orders by `stop_order`. | PostgreSQL runtime verification is deferred. |
| REQ12: missing time or interest | Implemented in Planner/chat code | Planner response identifies missing fields; chat asks for only the missing criterion and can use prior turns. Follow-up detection uses the latest agent prompt, and a combined reply can match authored interests alongside a time value. | Multi-turn persistence is unverified without PostgreSQL; initial intent and Arabic criterion parsing remain limited. |
| REQ12: no tour fits | Implemented in Planner/chat code | Planner returns `not_found` with available durations and distinguishes time mismatch from interest mismatch. Chat displays the durations when present. | API-level behavior has not been verified against a live authored catalogue. |
| REQ12/REQ19: grounded stop reason and evidence | Implemented in code | Retrieval is bound to each authored `place_id`; Guard provenance checks each reason/evidence pair; missing or rejected evidence removes the reason, and chat qualifies the response with an unavailable-description note. Partial itineraries retain citations for supported stops. | Database-backed retrieval is unverified without PostgreSQL. |
| REQ4: unavailable location | Implemented in code | Repository returns approved/unavailable status; chat includes a per-stop location note when unavailable. | Database-backed status lookup is unverified without PostgreSQL. Coordinates are not included in this response. |
| REQ18: output safety and provenance | Partial | Chat checks tour answer text with output safety; Planner validates stop claims through `Guard.check_provenance`. | The response-level Guard decision is assembled in the chat serializer rather than returned by a dedicated Guard response object. |
| REQ19: citations for supported claims | Partial | Chat and Planner contract return citations for supported stop evidence, including partial itineraries; citation locale records the source locale. | Overall tour sentence is generic; end-to-end behavior is unverified without PostgreSQL. |
| Section 10.2 Planner contract | Implemented as an internal contract | Request serializer includes IDs, locale, deadline, criteria, and conversation messages. Response serializer includes status-specific data, message, citations, provenance, and error. `clarify` includes `missing_fields`; `not_found` includes available durations. | This is intentionally in-process; Section 10.5 remains the public chat contract. Runtime database behavior is unverified. |
| Section 10.4 `GET /api/v1/tours` | Implemented in code | Endpoint serializes authored tours, durations, interests, and ordered stops. | PostgreSQL query and approval visibility are unverified without a database; review the query statically against the canonical schema. |
| Section 10.5 chat tour extension | Implemented in code | Chat response includes tour ID, name, stops, evidence references, citations, and reason/location availability notes; frontend renders stop details and sends recent conversation turns. No-fit durations are included in the answer text. | UI could present available durations as structured content; that is optional polish. |
| REQ27: content visibility | Implemented in query; runtime unverified | Public reads require `public_approved`; demo reads allow `public_approved` or `demo_approved`; translation must be reviewed. | Runtime checks in both environments are deferred without PostgreSQL access. |

## Files added or changed

| Folder | File(s) | Current contribution |
|:--|:--|:--|
| `back/app/specialists/` | `tour_planner.py` | Authored tour models, conversation context, request/response contract serializers, deterministic selection, clarification/no-fit states, stop evidence enrichment and Guard provenance validation. |
| `back/app/` | `concierge.py`, `tour_repository.py`, `conversation_repository.py`, `retrieval.py`, `seed_tours.py` | Tour routing and criteria extraction; PostgreSQL/in-memory tour and conversation repositories; place-bound approved-content retrieval; tour seed data. |
| `back/app/contracts/` | `chat.py`, `retrieval.py` | Bounded conversation context in chat requests and place-bound evidence metadata. |
| `back/app/api/` | `chat.py`, `tours.py` | Chat tour response, safety/provenance display handling, and authored tour listing endpoint. |
| `back/migrations/versions/` | `001_create_tour_schema.py` | Minimal disposable PostgreSQL test schema for tour repository integration tests only; explicitly not the canonical GEM schema or a production migration. |
| `back/tests/` | `test_tour_planner.py`, `test_tour_repository.py`, `test_tour_stop_enrichment.py`, `test_tour_repository_postgres.py`, `test_chat_history_api.py` | Planner, repository/API, enrichment, PostgreSQL-query, and chat-history coverage. These tests were not run for this handoff update. |
| `back/notebooks/` | `tour_planner_testing.ipynb` | Manual Planner examples. |
| `front/src/features/chat/` | `index.ts` and related styles | Sends recent visitor/Concierge context and renders tour stop reasons, evidence references, and availability notes. |
| `docs/use-cases/` | `UC-08-get-a-self-guided-tour-suggestion.md` | UC-08 behavior and interface contract, including the note that Planner context comes from prior chat/agent messages. |

## Folder handoff

### `back/app/specialists/`

- Completed in code: deterministic authored-tour selection and clarification/no-fit outcomes.
- Completed in code: stop evidence lookup by authored place ID and provenance checking.
- Remaining: review the final internal contract shape against Section 10.2; the visitor-facing HTTP response is defined separately in Section 10.5.

### `back/app/`

- Completed in code: Concierge routing, authored-tour repository, prior conversation retrieval, and place-bound content retrieval.
- Remaining: statically compare repository SQL with the canonical schema; PostgreSQL persistence/runtime checks are deferred. Broaden criterion extraction as needed.

### `back/app/api/`

- Completed in code: tour list endpoint and chat tour serialization with citations/notes.
- Remaining: align chat and standalone Planner contracts where required. PostgreSQL end-to-end behavior is deferred due to unavailable database access.

### `back/migrations/`

- Added: `001_create_tour_schema.py` and `seed_tours.py` for a minimal, disposable integration-test database. Both are explicitly documented as test-only.
- They do not match `docs/database/data_base.sql` by design and must not be used to initialize or seed a canonical/production database.
- The repository's initial canonical Alembic migration remains a separate, unimplemented database task documented in `docs/database/README.md`.

### `back/tests/` and `back/notebooks/`

- Present: Planner/repository/API/enrichment/chat-history tests and a manual notebook.
- Remaining: offline tests can run with in-memory or mocked repositories if requested. Live PostgreSQL integration requires database access and is deferred.

### `front/`

- Partial: sends recent conversation context and renders per-stop content/evidence/status notes.
- Remaining: display no-fit available durations in a structured UI if product design requires it.

## Verification status

- No tests were run while preparing this snapshot.
- PostgreSQL migration, query behavior, approval visibility, place evidence, and conversation persistence have not been exercised against a live database because PostgreSQL access is unavailable.
- Offline work can continue: contract/code review, mocked repository behavior, static schema comparison, and frontend review do not require PostgreSQL.
- Earlier handoff text reported a test count; that result is not carried forward as current verification because the workspace has changed since then.

## Recommended next steps

1. Offline Planner-to-Concierge-to-chat flow review is complete; changed Python files passed syntax compilation, but tests were not run for this handoff update.
2. Verify PostgreSQL integration against the disposable schema when database access becomes available.
3. Keep canonical database migration work separate from UC-08's test-only schema.
