# UC-06 Implementation Status

## Scope

This report records the implementation status of **UC-06 — Ask where something is and what is nearby**
(`docs/use-cases/UC-06-ask-where-something-is-and-what-is-nearb.md`). It distinguishes implemented
behaviour from temporary adapters and work that remains. UC-06 is a chat-only use case: it reuses the
UC-05 request path with the Map Explorer as the specialist, and specifies no map screen of its own.

## UC-06 Scenario Status (Gherkin, Section 8.2)

| Scenario | Status | Current implementation |
|:--|:--|:--|
| Known place with approved location | Done | Returns the approved area, the stored neighbours and a citation to the place record; Guard decision `allow`. |
| Place without approved location | Done | Returns `location_status: unavailable`, the text "the location ... is not available in approved content", no coordinates and no route; Guard decision `qualify`. |
| Ambiguous place name | Done | Two approved places matching one alias return `match: ambiguous` with candidates; Guard decision `clarify` and the answer lists the choices. |
| Route request | Done | The Guard classifies the request as `directions_not_supported`, routing continues to the Map Explorer, and the answer carries the approved location plus "Step-by-step directions are not available." with no route. |

## UC-06 Requirement Status (Section 3)

| ID | Requirement | Status | Notes |
|:--|:--|:--|:--|
| REQ7 | One coherent answer with citations for a text question with locale | Done | Answer text is composed deterministically; citation built from the place record. |
| REQ8 | Only the specialists the Appendix A.4 routing table requires | Done | `trace.plan` is asserted to be exactly `map_explorer` for a location intent, and `era_historian, map_explorer` for a compound question. |
| REQ10 | Approved location and nearby places, no inferred coordinates, no routes | Done | Coordinates exist only for a `verified` stored position; the seed carries none. No route is ever produced. |
| REQ18 | Every generated answer passes the Guard | Done | `Guard.check_output_safety` runs on every composed location answer, including the directions path. |
| REQ19 | Every factual claim supported by an approved source | Done | `provenance.source_ids` from the place record becomes the public citation (QA-30). |
| REQ22 | Out-of-scope requests redirected to an approved path | Done | Tickets, payments and unrelated chat redirect before any specialist runs; directions redirect while still giving the location. |
| REQ27 | Content governance | Done | Visibility matrix enforced: `public_approved` always, `demo_approved` only in the demo environment. |
| REQ28 | Logging and traces | Inherited from UC-05 | The sanitised `chat_trace` event covers the location path. Retention and a protected sink are still not implemented. |
| REQ29 | Accessibility | Partial | The place rendering uses semantic `section`/`dl`/`ul` markup, labelled regions, keyboard-reachable controls and inherits RTL from the chat shell. No automated accessibility tooling is configured. |

## Map Explorer Procedure (Section 5.3)

| Step | Status |
|:--|:--|
| 1. Normalise: case, diacritics, Arabic letter variants, collapse spaces | Done (pre-existing) |
| 2. Match order: exact alias, normalised exact, fuzzy at most one edit per five characters | Done — the fuzzy tier was added for UC-06 |
| 3. One candidate `exact`; several `ambiguous` with candidates; none `not_found` | Done |
| 4. `location_status: approved` with the approved position, otherwise `unavailable` with no position | Done |
| 5. Stored neighbours in stored order, up to a configured number | Done — now reads `settings.max_nearby_places` instead of a hardcoded 5 |
| 6. Return `provenance.source_ids` for the citation | Done |

## Decisions Taken

| ID | Decision | Value |
|:--|:--|:--|
| UC6-D1 | Place data source | Seed module only for now; no PostgreSQL places repository yet |
| UC6-D2 | Location shape | Matches the `public_places` view and UC-09: `position_status` + `room_code` + `map_x`/`map_y`, projected as `map_position` |
| UC6-D3 | Textual vs map location | Split: `location_status` reports whether an approved area/room exists and drives the UC-06 answer; `map_position.status` reports verified coordinates and is reserved for UC-09 map marking |
| UC6-D4 | Answer wording | Area name plus room code, both schema-backed; no authored free-text location field |
| UC6-D5 | Directions request | The Guard classifies it, routing continues, and the response is `redirect` carrying the approved location (Section 5.3 rules; this reads against the A.4 row that calls for no specialist) |
| UC6-D6 | Seed provenance | Area names and neighbours are authored, so every seed record is `demo_approved`; names and source URLs come from gem.eg |
| UC6-D7 | Arabic answers | The location path is fully bilingual; templates are selected by request locale, using an Arabic nominal sentence so no verb gender agreement is needed |
| UC6-D8 | Structured place data | `/chat` location answers carry an additive `place` block, mirroring the existing `tour` block, so a client can render the place without parsing prose |
| UC6-D9 | Frontend scope | UC-06 rendering lives in `front/src/features/places/` with shared design tokens drawn from `docs/UI.pdf`; the chat screen was not otherwise rebuilt |

## Added Backend Files

| File | Purpose |
|:--|:--|
| `back/app/seed_places.py` | The six published GEM galleries in both locales, with authored areas and stored neighbours. |
| `front/src/app/tokens.css` | Design tokens taken from `docs/UI.pdf`: palette, radii, serif display face and monospace eyebrow scale. |
| `front/src/features/places/PlaceAnswer.tsx` | Bilingual place rendering: spatial placement, area and room facts, the unmapped-zone notice, the spatial-relationships list and the clarify quick-replies. |
| `front/src/components/GuardState.tsx` | The Guard state strip (allow, qualify, clarify, redirect, block) in both locales. |
| `back/tests/test_seed_places.py` | Seed integrity and the wiring that makes the seed reachable from `/chat`. |
| `back/tests/test_uc06_location_scenarios.py` | The four Gherkin scenarios plus the match tiers and the place-query taxonomy. |

## Changed Backend Files

| File | Change |
|:--|:--|
| `back/app/contracts/map_explorer.py` | `ApprovedPlace.location` replaced by `area_name`, `room_code`, `position_status`, `map_x`, `map_y`, validated against the `places` table CHECK constraints. New `MapPosition`; `PlaceSummary` gains `area_name`, `room_code`, `map_position`. |
| `back/app/specialists/map_explorer.py` | Added the ordered match tiers with a bounded edit distance, and the `public_places` projection rule in `_summary`. |
| `back/app/api/chat.py` | Map Explorer is now built over the approved seed places in both backend branches and reads the configured nearby cap; added `_location_phrase`; the directions request reaches the Map Explorer and returns `redirect` with the location. |
| `back/app/guard.py` | Directions markers moved to `_DIRECTIONS_MARKERS` and widened to cover "how do I get to", "way to", "walk to", "navigate to" and the Arabic equivalents. |
| `back/app/concierge.py` | Place-query taxonomy widened from four prefixes to 22 English and 13 Arabic prefixes, with shared punctuation trimming. |
| `back/app/api/chat.py` (Arabic, place block) | All location strings moved into a locale-keyed `_LOCATION_TEXT` table with Arabic variants; added `_place_block` and the additive `place` key on location and compound responses. |
| `front/src/features/chat/index.ts` → `index.tsx` | **Renamed.** The file contains JSX, which TypeScript rejects in a `.ts` file; the frontend could not build at all before this. |
| `front/src/features/chat/index.tsx` | Fixed a pre-existing type error where conversation-context literals widened `role` to `string`; renders `GuardState` and `PlaceAnswer`. |
| `front/src/app/app.css` | Repointed at the design tokens and the reference palette (the previous teal accent appears nowhere in `docs/UI.pdf`); added place and guard-state rules. |
| `front/src/features/places/index.ts`, `front/src/components/index.ts` | Placeholders replaced with real exports. |
| `front/package.json`, `front/vite.config.ts`, `front/tests/setup.ts` | Vitest, jsdom and Testing Library added with a `test` script and a jsdom environment; the runner collects `tests/**/*.test.tsx`, so the original `export {}` placeholders are ignored rather than failing as empty suites. |
| `front/tests/places/places.test.tsx`, `front/tests/components/guard-state.test.tsx` | 15 tests: approved area and ordered neighbours, the unmapped-zone notice and its absence when a position is approved, the no-approved-location wording, empty render for `not_found` and for a missing block, candidate quick-replies re-asking for the chosen place, Arabic copy carrying no English, and every Guard state in both locales. |
| `back/tests/test_map_explorer.py`, `back/tests/test_chat_history_api.py`, `back/tests/test_concierge_history.py` | Fixtures and assertions moved to the new place fields; the compound expected answer reflects the new wording. |

## Verification

```sh
DEBUG=true uv run pytest
```

Most recent full-suite run: **174 passed, 1 failed**. The 46 place-related tests
(`test_map_explorer.py`, `test_seed_places.py`, `test_uc06_location_scenarios.py`) all pass.

The frontend now builds and is tested, neither of which a previous handoff could verify:

```sh
npm run build   # tsc -b && vite build
npm test        # vitest run -> 22 tests across 3 files
```

The built bundle was additionally driven headlessly with stubbed `/chat` responses to confirm the
approved, clarify, redirect and Arabic RTL states render as the reference specifies.

The one failure, `test_chat_history_api.py::test_enabled_llm_history_candidate_receives_only_approved_excerpt`,
is **pre-existing and unrelated to UC-06**. It was reproduced on an unmodified checkout of `HEAD`
before any UC-06 change, with the same result (`1 failed, 133 passed`). Cause: in
`back/app/api/chat.py`, `provider_is_available()` is called with no argument, so it constructs a real
`LLMClient()` and reads `.is_configured` instead of using the injected client. With no API key
configured the request short-circuits into the degraded fallback and the test's injected `FakeLLM` is
never reached. Passing the injected client would address it; the line belongs to UC-05 and was left
unchanged.

## Uncompleted Work

| Missing item | Current gap |
|:--|:--|
| PostgreSQL places repository | Per UC6-D1 the Map Explorer is fed from `seed_places.py`. The schema is ready (`places`, `place_translations`, `place_relations`, `place_aliases`, `public_places`, `public_place_neighbours`) and unused. The seed is wired into both backend branches, so the PostgreSQL branch also serves seed places today. |
| Curator approval | Area names and the neighbour graph are authored, so every record is `demo_approved` and the places return `not_found` in the `public` environment. Running the demo requires `CONTENT_ENVIRONMENT=demo`. Promotion to `public_approved` needs a curator under D3. |
| Map positions and room codes | No GEM floor plan is available, so `position_status` is `unavailable` for every place, `map_position.status` is always `unavailable`, and no `room_code` is set. The answer therefore names the area only. Coordinates are deliberately not invented (REQ10). |
| Arabic chat chrome | The location path is fully Arabic, but the surrounding chat labels ("Ask the Concierge", "Your question", "Send question", "Sources", the character selector) remain English in Arabic mode. These belong to the UC-05 chat component, and `front/src/i18n/index.ts` is still a placeholder holding only a locale list. |
| Museum map screen | UC-06 is chat-only by specification. The map screen, floor-plane switcher and place pages shown on pages 2, 8 and 10 of `docs/UI.pdf` belong to UC-02 and UC-03; `front/src/features/map/` remains a placeholder. |
| Artefact location lookup | Appendix A.4 routes "where a place **or artefact** is" to the Map Explorer, and the schema carries `artefacts.place_id`. UC-06 specifies no artefact scenario and artefact lookup is not implemented; asking where an artefact is returns `not_found`. |
| Place-query taxonomy coverage | The taxonomy is a deterministic prefix list. Phrasings that embed the trigger mid-sentence, such as "Show me the route to Grand Hall", are not extracted and fall back to the plain redirect. |
| Compound question markers | `_compound_place_query` still matches only " where is " and " and where is ", so a compound question using a widened phrasing routes as history only. |
| Fuzzy budget on short queries | The budget is `len(query) // 5`, so queries under five characters are matched exactly only. This follows Section 5.3 but means very short names tolerate no typo. |
| `GET /api/v1/places` | `back/app/api/places.py` is still a health-check stub. It belongs to UC-02 and UC-03, not UC-06. |

## Note for the UC-05 and UC-10 Owners

The location-shape change (UC6-D2, UC6-D3) touched files that UC-05 and UC-10 run through, with no
behaviour change to the history, Guard, retrieval or citation paths. The public API shape is unchanged:
neither `_location_response` nor `_compound_response` serialises a place object, so the place data
reaches the visitor only as the sentence inside `answer.text`. One UC-10 assertion changed, because the
compound answer now reads "Grand Hall is in the Main Entrance Concourse." instead of
"Grand Hall is located at Ground floor."
