# UC-2 — Browse and filter the museum-area map

## Summary

|                     |                                                                                                                  |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 4, weight 26 (Section 5)                                                                                    |
| Goal                | Browse and filter the museum-area map                                                                            |
| Primary actor       | Visitor                                                                                                          |
| Supporting systems  | Map data source                                                                                                  |
| Linked requirements | REQ3, REQ4, REQ17, REQ29                                                                                         |
| Delivery            | Only if time remains: Home and Explore pages, Leaflet map, tours UI, accounts, voice (tasks 20–24, Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                                                                                              | Type          | Priority | Weight |
|:------|:-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:--------------|:---------|:-------|
| REQ3  | Visitors can browse and filter a museum-area map of places by category                                                                                                                                                   | Functional    | P1       | 6      |
| REQ4  | A place page shows approved details and nearby places; missing map facts are shown as unavailable                                                                                                                        | Functional    | P1       | 6      |
| REQ17 | Arabic RTL and English LTR throughout; the visitor is always told which language a source is in; a machine-translated chat answer is labelled “machine translation, not reviewed” and cites the original-language source | Quality       | P0       | 7      |
| REQ29 | Target: WCAG 2.2 Level AA for the chat UI in the first slice, and for every other page when it is built. Core journeys work by keyboard with visible focus, sufficient contrast and labelled controls                    | Accessibility | P0       | 7      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.7)

    Feature: Browse and filter the museum-area map

      Background:
        Given the approved place records are loaded
        And the visitor opens the map page

      @REQ3
      Scenario: Filter places by category
        When the visitor selects the category "<category>"
        Then only places in "<category>" are shown
        And the number of places shown is displayed

      @REQ3 @REQ29
      Scenario: The map is not the only way in
        Then the same places and filters are available as a list
        And every place can be opened with the keyboard

      @REQ4
      Scenario: Place without a map position
        Given the place "<place>" has no approved map position
        Then "<place>" appears in the list without a marker
        And a note states that its map position is not available

      @REQ3
      Scenario: Open a place
        When the visitor selects "<place>"
        Then a summary of "<place>" is shown with a link to its page

## Interface contract (Section 10)

### Content endpoint (Section 10.4)

| Method and path                | Use case | Returns                                                |
|:-------------------------------|:---------|:-------------------------------------------------------|
| `GET /api/v1/places?category=` | UC-2     | Places with category and approved map position, if any |

List response (`GET /api/v1/places?category=&limit=&cursor=`):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "requested_locale": "en",
      "locale": "en",
      "locale_status": "available",
      "items": [
        { "place_id": "p-001", "name": "...", "category": "...", "map_position": { "status": "unavailable" } }
      ],
      "next_cursor": null
    }

## Diagrams (Section 11)

![Activity diagram — visible content (applies to UC-2)](figures/figVisible.png)

*Activity diagram — visible content (applies to UC-2)*

A record that does not exist, a record that is not allowed here and a record with no approved text in any language all give the same response, so a visitor cannot tell a withdrawn record from a missing one.

## QA refinements (Section 9)

| ID    | Gap found in the draft                    | Refinement                                                               | Requirement |
|:------|:------------------------------------------|:-------------------------------------------------------------------------|:------------|
| QA-14 | The map was the only way to reach a place | The same places and filters exist as a list that works with the keyboard | REQ3, REQ29 |
