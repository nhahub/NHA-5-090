# UC-4 — Explore artefacts and eras

## Summary

|                     |                                                                                                                  |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 6, weight 24 (Section 5)                                                                                    |
| Goal                | Explore artefacts and eras                                                                                       |
| Primary actor       | Curious visitor                                                                                                  |
| Supporting systems  | none shown in the use case diagram                                                                               |
| Linked requirements | REQ5, REQ6, REQ17, REQ27                                                                                         |
| Delivery            | Only if time remains: Home and Explore pages, Leaflet map, tours UI, accounts, voice (tasks 20–24, Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                                                                                                                                                 | Type       | Priority | Weight |
|:------|:----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:-----------|:---------|:-------|
| REQ5  | Visitors can browse and search artefacts and eras using approved content                                                                                                                                                                                                    | Functional | P2       | 5      |
| REQ6  | Artefact page links its era, museum location and related content                                                                                                                                                                                                            | Functional | P2       | 5      |
| REQ17 | Arabic RTL and English LTR throughout; the visitor is always told which language a source is in; a machine-translated chat answer is labelled “machine translation, not reviewed” and cites the original-language source                                                    | Quality    | P0       | 7      |
| REQ27 | Each public record (home text, place, tour, artefact or other content) has source, approval status, language status, owner/reviewer and update date; unapproved content is never indexed, and only statuses marked indexable in the Section 7 visibility matrix are indexed | Content    | P0       | 7      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.9)

    Feature: Explore artefacts and eras

      Background:
        Given the approved content seed is loaded
        And the visitor opens the explore page

      @REQ5
      Scenario: Browse by era
        When the visitor selects the era "<era>"
        Then the artefacts of "<era>" are listed
        And only indexable records are listed

      @REQ5
      Scenario: Search
        When the visitor searches for "<term>"
        Then the results contain only indexable records that match "<term>"
        And the results are in the visitor's locale where an approved version exists

      @REQ5
      Scenario: Search without results
        When the visitor searches for a term that matches no indexable record
        Then the page says that nothing was found

      @REQ6
      Scenario: Artefact page
        When the visitor opens the page of "<artefact>"
        Then the page shows its era with a link
        And the page shows its approved museum location if one exists
        And the page lists related approved content

      @REQ6 @REQ4
      Scenario: Artefact without an approved location
        Given "<artefact>" has no approved location
        When the visitor opens the page of "<artefact>"
        Then the location is shown as not available

      @REQ27
      Scenario Outline: Status decides what is listed and found
        Given the environment is "<environment>"
        And a record has status "<status>"
        Then the record is listed and found by search: "<listed>"

        Examples: all six statuses in both environments (Section 7 visibility matrix)
          | environment | status          | listed |
          | public      | Draft           | no        |
          | public      | Pending Review  | no        |
          | public      | Demo Approved   | no        |
          | public      | Public Approved | yes       |
          | public      | Rejected        | no        |
          | public      | Withdrawn       | no        |
          | demo        | Draft           | no        |
          | demo        | Pending Review  | no        |
          | demo        | Demo Approved   | yes       |
          | demo        | Public Approved | yes       |
          | demo        | Rejected        | no        |
          | demo        | Withdrawn       | no        |

      @REQ17
      Scenario: Translation availability
        Given a record exists only in "en"
        When the visitor browses with locale "ar"
        Then the record is shown in English with a notice that the Arabic version is not available

## Interface contract (Section 10)

### Content endpoints (Section 10.4)

| Method and path                       | Use case | Returns                                          |
|:--------------------------------------|:---------|:-------------------------------------------------|
| `GET /api/v1/eras`                    | UC-4     | Eras                                             |
| `GET /api/v1/artefacts?era=&q=`       | UC-4     | Artefact list or search results                  |
| `GET /api/v1/artefacts/{artefact_id}` | UC-4     | Era, approved location, related content, sources |

Artefact page when only the English version is approved (`GET /api/v1/artefacts/{artefact_id}`):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "requested_locale": "ar",
      "locale": "en",
      "locale_status": "other_locale_only",
      "artefact": {
        "artefact_id": "a-001",
        "name": "...",
        "era": { "era_id": "e-001", "name": "..." },
        "location": { "status": "unavailable" },
        "description": "...",
        "updated_at": "2026-11-20T10:00:00Z",
        "is_stale": false,
        "related": [ { "type": "artefact", "id": "a-002", "name": "..." } ],
        "sources": [ { "title": "...", "source_url": "..." } ]
      }
    }

## Diagrams (Section 11)

![Activity diagram — visible content (applies to UC-4)](figures/figVisible.png)

*Activity diagram — visible content (applies to UC-4)*

A record that does not exist, a record that is not allowed here and a record with no approved text in any language all give the same response, so a visitor cannot tell a withdrawn record from a missing one.

## QA refinements (Section 9)

| ID    | Gap found in the draft                                      | Refinement                                                       | Requirement |
|:------|:------------------------------------------------------------|:-----------------------------------------------------------------|:------------|
| QA-16 | Browse and search could list records of any status          | The outline in 8.9 checks all six statuses in both environments  | REQ5, REQ27 |
| QA-31 | NFR5 promised a last update date that no API example showed | Place, artefact and tour pages carry `updated_at` and `is_stale` | NFR5        |
