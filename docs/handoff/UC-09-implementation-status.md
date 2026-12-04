# UC-09 Implementation Status

## Scope

This report records the implementation status of **UC-09 — Follow a tour and mark progress**
(`docs/use-cases/UC-09-follow-a-tour-and-mark-progress.md`). UC-09 covers the tour content endpoints
and the screen on which a visitor follows an authored tour and marks each stop.

## UC-09 Scenario Status (Gherkin, Section 8.10)

| Scenario | Status | Where it is implemented |
|:--|:--|:--|
| Stops in authored order | Done | `GET /api/v1/tours/{tour_id}` returns stops ordered by the authored `stop_order`; the screen lists them in that order. |
| Stop without a map position | Done | The stop is listed with `map_position: {"status": "unavailable"}` and the screen shows "Map position is not available for this stop." |
| Mark a stop as visited | Done | The stop is shown as visited and the progress line reads "n of m stops". |
| Undo a visited mark | Done | Removing the mark reduces the progress by one stop. |
| Tour completed | Done | Marking the last unvisited stop shows the completion message. |
| Progress without an account | Partial by decision (D8) | Progress is kept in the browser for the current visit. Keeping it across devices is UC-11 and is not implemented. |

## UC-09 Requirement Status (Section 3)

| ID | Requirement | Status | Notes |
|:--|:--|:--|:--|
| REQ14 | Visitors can follow ordered tour stops and mark progress | Done | Ordered stops, marking, undo, progress count and completion all verified. |
| REQ3 | Browse and filter a museum-area map of places by category | Not started | The museum map belongs to UC-02; UC-09 links REQ3 only through the map view of the stops. |
| REQ17 | Locale reporting | Done | Every response carries `requested_locale`, `locale` and `locale_status`. |
| REQ27 | Content governance | Done | All tour reads now go through the approval-filtered `public_*` views. |

## Decisions Taken

| ID | Decision | Value |
|:--|:--|:--|
| UC9-D1 | Progress storage | Browser storage only, per D8. The `/me/tours/{id}/progress` endpoints wait for UC-11, because no sign-in exists to identify an account |
| UC9-D2 | Content governance | Tour reads go through `public_tours`, `public_tour_stops`, `public_tour_interests` and `public_places`; `list_tours` was repointed at them too |
| UC9-D3 | Contract shape | Both tour endpoints follow the Report 10.4 common rules: envelope, locale reporting, `updated_at`/`is_stale`, and `limit`/`cursor` paging on the list |
| UC9-D4 | Stop position | Stops carry the shared `MapPosition` model introduced for UC-06, matching UC-09's written contract |

## Endpoints

`GET /api/v1/tours` — one page of approved tours with duration and interests:

    { "contract_version": "1.0", "request_id": "...", "requested_locale": "en", "locale": "en",
      "locale_status": "available", "items": [ { "tour_id": "...", "name": "...",
      "duration_minutes": 45, "interests": [...], "updated_at": "...", "is_stale": false } ],
      "next_cursor": null }

`GET /api/v1/tours/{tour_id}` — the same envelope plus `tour`, whose `stops` carry `order`,
`place_id`, `name` and `map_position`. An unknown ID and a non-indexable one both return `404
not_found`, so a withdrawn tour cannot be told from one that never existed.

## Added Files

| File | Purpose |
|:--|:--|
| `back/app/contracts/tours.py` | `TourRecord` and `TourStopRecord`, the public projection of an authored tour. |
| `back/app/seed_tours.py` | Three authored demo tours over the UC-06 seed places, in both locales. |
| `back/tests/test_uc09_tour_endpoints.py` | Ten tests: authored order, unavailable positions, the locale envelope, locale fallback, `not_found`, environment visibility, paging and seed integrity. |
| `front/src/features/tour/TourFollower.tsx` | The tour-following screen: ordered stops, marking, undo, progress bar, completion and browser-stored progress. |
| `front/tests/tour/tour.test.tsx` | Seven tests covering the behavioural scenarios: authored order, the map-position note on exactly the unpositioned stops, marking and undo moving the count, completion only on the last mark, progress surviving a remount through browser storage, and a load failure reported rather than shown as an empty tour. |

## Changed Files

| File | Change |
|:--|:--|
| `back/app/tour_repository.py` | Added `get_tour` and `list_tour_records`; repointed every query at the `public_*` views; applies `app.environment` so `current_env()` resolves. |
| `back/app/api/tours.py` | Rewritten to the Report 10.4 shape; added the UC-09 detail endpoint; seeds the repository with approved tours in seed mode. |
| `back/app/specialists/tour_planner.py` | `PlannedStop.location_status` replaced by the shared `map_position: MapPosition`. |
| `back/app/api/chat.py`, `back/app/concierge.py` | Read the new stop position; the Concierge now passes the environment when listing tours. |
| `back/app/config.py` | Added `tours_page_size_default` and `tours_page_size_max` (Report 10.4 configuration values). |
| `front/src/app/App.tsx` | A two-section shell so the tour screen is reachable alongside the Concierge. |
| `back/tests/test_tour_repository.py`, `test_tour_planner.py`, `test_tour_stop_enrichment.py` | Updated for the new list shape and the shared position model. |

## Two Findings for the UC-08 Owner

**1. The tour queries bypassed content governance.** `PostgresTourRepository` read the base
`tours`, `tour_translations` and `tour_stops` tables directly, so it never consulted
`approved_content` or `review_status`. A draft, rejected or withdrawn tour, or one whose translation
was never reviewed, would have been served to visitors. Every query now reads the `public_*` views
instead, which apply `is_indexable()` and `review_status = 'reviewed'`. Those views resolve the
environment through `current_env()`, which reads the `app.environment` setting, so the repository now
sets it per request.

**2. `GET /api/v1/tours` did not follow Report 10.4.** It returned a bare `{"tours": [...]}` with no
envelope, no locale reporting, no `updated_at`/`is_stale` and no paging, and it included stops, which
the contract assigns to the detail endpoint. It now matches its sibling. One UC-08 test asserted the
old body and was updated.

## Verification

```sh
DEBUG=true uv run pytest        # 184 passed, 1 failed (pre-existing, unrelated to UC-09)
npm run build                   # tsc -b && vite build, 39 modules
npm test                        # vitest run -> 22 tests across 3 files
```

The pre-existing failure is `test_enabled_llm_history_candidate_receives_only_approved_excerpt`,
diagnosed in the UC-06 report.

The built frontend was driven headlessly against stubbed tour endpoints to confirm the behavioural
scenarios rather than assume them: authored order preserved, the unavailable-position note shown on
exactly the stops without an approved position, progress moving 0 → 2 → 1 → 3 of 3 through marking
and undo, the completion message appearing on the last mark, and progress surviving a page reload in
the same browser.

## Uncompleted Work

| Missing item | Current gap |
|:--|:--|
| `GET, PUT /api/v1/me/tours/{tour_id}/progress` | Not implemented. `app/api/auth.py` is a health-check stub, so there is no signed-in visitor to key progress on. The `tour_progress` and `tour_progress_stops` tables already exist in the schema and are unused. This is UC9-D1 and depends on UC-11. |
| Cross-device progress | Follows from the above: the last line of "Progress without an account" cannot be demonstrated. |
| Approved tours in PostgreSQL | The seed adapter serves three authored demo tours. The PostgreSQL queries are written against the views but are covered by unit tests only; no reachable database exists in this workspace. |
| Curator approval | The seed tours are `demo_approved`, so they are invisible in the `public` environment. Running the demo requires `CONTENT_ENVIRONMENT=demo`. |
| Stops on the map | UC-09's first scenario also says mapped stops are marked on the map in the same order. There is no map screen; that belongs to UC-02 and UC-03, and every seed stop has an unavailable position in any case. |
| Interests vocabulary | Seed tour interests are authored slugs. AI.md 13.5 leaves the closed interest vocabulary to the content team. |
