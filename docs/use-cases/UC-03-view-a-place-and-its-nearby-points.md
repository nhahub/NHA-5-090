# UC-3 — View a place and its nearby points

## Summary

|                     |                                                                                                                                                                                                                              |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 8, weight 19 (Section 5)                                                                                                                                                                                                |
| Goal                | View a place and its nearby points                                                                                                                                                                                           |
| Primary actor       | Visitor                                                                                                                                                                                                                      |
| Supporting systems  | Map data source                                                                                                                                                                                                              |
| Linked requirements | REQ4, REQ10, REQ27                                                                                                                                                                                                           |
| Cross-cutting       | REQ29 (Section 4.2). Language handling follows D4 and Section 10.4. Neither adds weight to this use case.                                                                                                                    |
| Delivery            | Not scheduled as a separate item in Section 6.5. The place table and nearby lookup come from tasks 3, 5 and 12. The Fallback Responder (task 15) can serve the same approved place content when the LLM is unavailable.     |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                                                                                                                                                 | Type       | Priority | Weight |
|:------|:----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:-----------|:---------|:-------|
| REQ4  | A place page shows approved details and nearby places; missing map facts are shown as unavailable                                                                                                                                                                           | Functional | P1       | 6      |
| REQ10 | Map Explorer resolves a place and returns approved location and nearby places, with no inferred coordinates and no turn-by-turn routes                                                                                                                                      | Functional | P1       | 6      |
| REQ27 | Each public record (home text, place, tour, artefact or other content) has source, approval status, language status, owner/reviewer and update date; unapproved content is never indexed, and only statuses marked indexable in the Section 7 visibility matrix are indexed | Content    | P0       | 7      |

REQ27, REQ28 and REQ29 are cross-cutting. Where each one applies is defined in Section 4.2. For UC-3, REQ27 applies because the page shows place records, and REQ29 applies because it is a visitor-facing screen. REQ28 does not apply, because the page does not go through `/chat` or the voice endpoints.

## Definitions and rules

**Nearby places.** Nearby places are neighbour relationships stored with the approved place data (Appendix A.6). They are not calculated from geographic distance. The page returns them in the stored order, up to the configured maximum (initially 5, as in the Map Explorer design).

**Page source.** The page is opened with a known `place_id` through the content endpoint. It does not go through the Concierge and makes no model call.

**Environment.** The environment, `public` or `demo`, is set by the server configuration and is never a request parameter (Section 10.4).

**Neighbour visibility.** Every neighbour is checked on its own against the visibility matrix of the current environment before it is returned. A stored relationship does not make the other place visible. A neighbour that is not indexable is left out of the list without any sign that it exists or what its status is.

**Page fields.**

| Field                | Rule                                                                          |
|:---------------------|:------------------------------------------------------------------------------|
| `place_id`, `name`   | Required. Without an approved `name` the page cannot be shown.                |
| `category`           | Optional. Shown as "not available" when there is no approved value.           |
| `description`        | Optional. Shown as "not available" when there is no approved value.           |
| `map_position`       | Optional. `status` is `unavailable` when there is no approved position.       |
| `neighbours`         | Optional. An empty list is allowed.                                           |
| `updated_at`, `is_stale` | Required (QA-31).                                                         |

A missing optional field never stops the rest of the page from being shown. "Not available" is shown as visible text in the visitor's language, so a screen reader reads it too (REQ29). No value is ever invented.

**Language.** The page is shown in one language. If the requested language has no approved text but the other one has, the original text is shown with a notice and `locale_status` is `other_locale_only` (D4). The page does not machine-translate content.

**Errors.** An unknown place, a place that is not indexable here, and a place with no approved text in any language all give the same `not_found` (404) response (Section 10.4). A database failure gives `service_unavailable` (503) with no internal detail, and is never shown as "place not found". Every response and error body carries `request_id`.

## Behaviour specification (Gherkin, Section 8.8)

    Feature: View a place and what is nearby

      @REQ4 @REQ10
      Scenario: Approved details and neighbours
        Given the place "<place>" has approved details and neighbours
        When the visitor opens the page of "<place>"
        Then the approved details are shown
        And the approved neighbouring places are listed as links
        And the neighbours follow the stored order, up to the configured maximum

      @REQ4
      Scenario Outline: Missing optional facts are shown as unavailable
        Given the place "<place>" has no approved "<field>"
        When the visitor opens the page of "<place>"
        Then "<field>" is shown as not available
        And the rest of the page is still shown
        And no value is invented

        Examples:
          | field        |
          | category     |
          | description  |
          | map position |

      @REQ4 @REQ10
      Scenario: Approved details but no approved map position
        Given the place "<place>" has approved details
        And the place has no approved map position
        When the visitor opens the page of "<place>"
        Then map_position.status is "unavailable"
        And no marker is shown for the place
        And a note says that the position is not available
        And no coordinates are estimated
        And the neighbouring places are still listed

      @REQ27
      Scenario Outline: Only indexable places can be opened
        Given the environment is "<environment>"
        And a place has status "<status>"
        When the visitor opens its page
        Then the result is "<result>"

        Examples: all six statuses in both environments (Section 7 visibility matrix)
          | environment | status          | result    |
          | public      | Draft           | not_found |
          | public      | Pending Review  | not_found |
          | public      | Demo Approved   | not_found |
          | public      | Public Approved | ok        |
          | public      | Rejected        | not_found |
          | public      | Withdrawn       | not_found |
          | demo        | Draft           | not_found |
          | demo        | Pending Review  | not_found |
          | demo        | Demo Approved   | ok        |
          | demo        | Public Approved | ok        |
          | demo        | Rejected        | not_found |
          | demo        | Withdrawn       | not_found |

      @REQ27
      Scenario: Place has no approved text in any language
        Given the place "<place>" is indexable in the current environment
        And the place has no approved text in any language
        When the visitor opens the page of "<place>"
        Then the result is "not_found"
        And the response is the same as for a place that does not exist

      @REQ4 @REQ27
      Scenario Outline: A neighbour that is not indexable is left out
        Given the environment is "<environment>"
        And the place "<place>" is indexable
        And "<place>" has a stored neighbour "<neighbour>" with status "<status>"
        When the visitor opens the page of "<place>"
        Then the neighbour is "<listed>" in the neighbours list
        And nothing reveals that a hidden neighbour exists or what its status is

        Examples:
          | environment | status          | listed     |
          | public      | Draft           | not listed |
          | public      | Demo Approved   | not listed |
          | public      | Public Approved | listed     |
          | public      | Withdrawn       | not listed |
          | demo        | Pending Review  | not listed |
          | demo        | Demo Approved   | listed     |
          | demo        | Public Approved | listed     |
          | demo        | Rejected        | not listed |
          | demo        | Withdrawn       | not listed |

      @REQ27
      Scenario Outline: Requested language is not available
        Given the place "<place>" has approved text only in "<available>"
        When the visitor opens the page with locale "<requested>"
        Then locale_status is "other_locale_only"
        And the returned locale is "<available>"
        And the original text is shown with a notice about its language

        Examples:
          | requested | available |
          | ar        | en        |
          | en        | ar        |

      @REQ27
      Scenario: Last update date and stale record
        Given the place "<place>" was last updated "<age>" ago
        When the visitor opens the page of "<place>"
        Then the date of the last update is shown
        And is_stale is "<is_stale>"

        Examples: the threshold is a configuration value (NFR5)
          | age                     | is_stale |
          | less than the threshold | false    |
          | more than the threshold | true     |

      @REQ4
      Scenario: Unknown place
        When the visitor opens a place page that does not exist
        Then the page shows "place not found" with a link back to the map

      @REQ4
      Scenario: The place service is unavailable
        Given the database is unavailable
        When the visitor opens a place page
        Then the result is "service_unavailable" with HTTP 503
        And the response carries a request_id and no internal detail
        And the page does not show "place not found"

## Interface contract (Section 10)

### Content endpoint (Section 10.4)

| Method and path                                | Use case | Returns                                  |
|:-----------------------------------------------|:---------|:-----------------------------------------|
| `GET /api/v1/places/{place_id}?locale=ar\|en`  | UC-3     | Approved details and neighbouring places |

Place page (`GET /api/v1/places/{place_id}`):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "requested_locale": "en",
      "locale": "en",
      "locale_status": "available",
      "place": {
        "place_id": "p-001",
        "name": "...",
        "category": "...",
        "description": "...",
        "updated_at": "2026-11-20T10:00:00Z",
        "is_stale": false,
        "map_position": { "status": "unavailable" },
        "neighbours": [ { "place_id": "p-002", "name": "..." } ]
      }
    }

When a position is approved, `map_position` is `{ "status": "approved", "lat": <number>, "lng": <number> }`. A position is never estimated.

`neighbours` holds only places that are indexable in the current environment, in the stored order, up to the configured maximum. Each entry has `place_id` and `name`. The page links to a neighbour by `place_id`, keeps the visitor's language, and the neighbour's own page applies the visibility rules again.

`locale_status` is `available` or `other_locale_only` (Section 10.4).

Errors use the shared error codes of Section 10.8: `not_found` (404) for an unknown place, a place that is not indexable here, and a place with no approved text in any language, and `service_unavailable` (503) when the database is down. Both carry `request_id`.

## Diagrams (Section 11)

![Activity diagram — visible content (applies to UC-3)](figures/figVisible.png)

*Activity diagram — visible content (applies to UC-3)*

A record that does not exist, a record that is not allowed here and a record with no approved text in any language all give the same response, so a visitor cannot tell a withdrawn record from a missing one.

## QA refinements (Section 9)

| ID    | Gap found in the draft                                      | Refinement                                                                                                                                                                              | Requirement |
|:------|:------------------------------------------------------------|:----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:------------|
| QA-15 | A place without a map position had no defined display       | It appears in the list without a marker and with a note that the position is not available. On the place page this applies to the place itself; neighbours are links and carry no position in this contract | REQ4        |
| QA-31 | NFR5 promised a last update date that no API example showed | Place, artefact and tour pages carry `updated_at` and `is_stale`; the page shows the date of the last update and gives the visitor no stale warning                                       | NFR5        |

## Open decisions that are not settled in this use case

- **Map source and coordinate system.** The detailed GEM map source is still open (Section 7). Until it is closed, the `lat` and `lng` fields of an approved position are a working assumption.