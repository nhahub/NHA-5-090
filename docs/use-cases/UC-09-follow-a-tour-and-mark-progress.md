# UC-9 — Follow a tour and mark progress

## Summary

|                     |                                                                                                                  |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 10, weight 9 (Section 5)                                                                                    |
| Goal                | Follow a tour and mark progress                                                                                  |
| Primary actor       | Visitor                                                                                                          |
| Supporting systems  | none shown in the use case diagram                                                                               |
| Linked requirements | REQ3, REQ14                                                                                                      |
| Delivery            | Only if time remains: Home and Explore pages, Leaflet map, tours UI, accounts, voice (tasks 20–24, Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                            | Type       | Priority | Weight |
|:------|:-----------------------------------------------------------------------|:-----------|:---------|:-------|
| REQ3  | Visitors can browse and filter a museum-area map of places by category | Functional | P1       | 6      |
| REQ14 | Visitors can follow ordered tour stops on the map and mark progress    | Functional | P4       | 3      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.10)

    Feature: Follow a tour and mark progress

      Background:
        Given the visitor has opened the tour "<tour>"

      @REQ14
      Scenario: Stops in authored order
        Then the stops are listed in the authored order
        And the stops with a map position are marked on the map in the same order

      @REQ14 @REQ4
      Scenario: Stop without a map position
        Given the place of a stop has no approved map position
        Then the stop is listed with a note that its map position is not available

      @REQ14
      Scenario: Mark a stop as visited
        When the visitor marks the stop "<stop>" as visited
        Then the stop is shown as visited
        And the progress shows "<done>" of "<total>" stops

      @REQ14
      Scenario: Undo a visited mark
        Given the stop "<stop>" is marked as visited
        When the visitor removes the mark
        Then the progress is reduced by one stop

      @REQ14
      Scenario: Tour completed
        When the last unvisited stop is marked as visited
        Then a completion message is shown

      @REQ14 @REQ15
      Scenario: Progress without an account
        Given the visitor is not signed in
        Then progress is kept in the browser for the current visit
        And progress is kept across devices only after the visitor signs in

**Decision D8 (Appendix A.5):** progress for a visitor without an account lives in the browser, and saving across devices is part of UC-11.

## Interface contract (Section 10)

### Content endpoints (Section 10.4)

| Method and path               | Use case   | Returns                                    |
|:------------------------------|:-----------|:-------------------------------------------|
| `GET /api/v1/tours`           | UC-8, UC-9 | Authored tours with duration and interests |
| `GET /api/v1/tours/{tour_id}` | UC-9       | Ordered stops                              |

Tour (`GET /api/v1/tours/{tour_id}`). Stops are authored data and carry no reason. The Tour Planner writes the reasons when it answers in chat (Section 10.5):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "requested_locale": "en",
      "locale": "en",
      "locale_status": "available",
      "tour": {
        "tour_id": "t-001",
        "name": "...",
        "duration_minutes": 60,
        "interests": [ "..." ],
        "updated_at": "2026-11-20T10:00:00Z",
        "is_stale": false,
        "stops": [
          { "order": 1, "place_id": "p-001", "name": "...", "map_position": { "status": "unavailable" } }
        ]
      }
    }

### Tour progress (Section 10.6)

| Method and path                                | Purpose                              |
|:-----------------------------------------------|:-------------------------------------|
| `GET, PUT /api/v1/me/tours/{tour_id}/progress` | Tour progress of a signed-in visitor |

- `PUT /api/v1/me/tours/{tour_id}/progress` replaces the list of visited stops, for example `{ "visited_stops": ``[``1, 3``]`` }`, using the stop `order` values. `GET` returns the same shape. A value that is not a stop of that tour gives `invalid_input`.

## Diagrams (Section 11)

![Activity diagram — visible content (applies to UC-9)](figures/figVisible.png)

*Activity diagram — visible content (applies to UC-9)*

A record that does not exist, a record that is not allowed here and a record with no approved text in any language all give the same response, so a visitor cannot tell a withdrawn record from a missing one.

## QA refinements (Section 9)

| ID    | Gap found in the draft                                            | Refinement                                                                                                 | Requirement  |
|:------|:------------------------------------------------------------------|:-----------------------------------------------------------------------------------------------------------|:-------------|
| QA-17 | Tour progress had no storage rule for visitors without an account | Assumed to live in the browser; saving across devices belongs to UC-11; marked as an assumption to confirm | REQ14, REQ15 |
| QA-26 | Content endpoint examples did not all show the locale fields      | The tour example now carries `requested_locale`, `locale` and `locale_status`                              | REQ17        |
