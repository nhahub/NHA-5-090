# UC-1 — Discover GEM and open official visit information

## Summary

|                     |                                                                                                                  |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 4, weight 26 (Section 5)                                                                                    |
| Goal                | Discover GEM and open official visit information                                                                 |
| Primary actor       | Tourist                                                                                                          |
| Supporting systems  | none shown in the use case diagram                                                                               |
| Linked requirements | REQ1, REQ2, REQ17, REQ29                                                                                         |
| Delivery            | Only if time remains: Home and Explore pages, Leaflet map, tours UI, accounts, voice (tasks 20–24, Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                                                                                              | Type          | Priority | Weight |
|:------|:-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:--------------|:---------|:-------|
| REQ1  | Home page presents the GEM story with a main image and one clear primary action, in Arabic and English                                                                                                                   | Functional    | P1       | 6      |
| REQ2  | Official visit information is reachable by a handoff link; the app never sells tickets                                                                                                                                   | Functional    | P1       | 6      |
| REQ17 | Arabic RTL and English LTR throughout; the visitor is always told which language a source is in; a machine-translated chat answer is labelled “machine translation, not reviewed” and cites the original-language source | Quality       | P0       | 7      |
| REQ29 | Target: WCAG 2.2 Level AA for the chat UI in the first slice, and for every other page when it is built. Core journeys work by keyboard with visible focus, sufficient contrast and labelled controls                    | Accessibility | P0       | 7      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.6)

    Feature: Discover GEM

      Background:
        Given the visitor opens the home page

      @REQ1 @REQ29
      Scenario: Story-led home page
        Then the page shows the GEM story with a main image
        And every image has a text alternative
        And exactly one primary action is visible without scrolling

      @REQ2
      Scenario: Official visit information
        When the visitor selects the visit information link
        Then the official GEM visit page opens in a new tab
        And the app shows no ticket purchase or payment form

      @REQ17
      Scenario Outline: Language and direction
        When the visitor selects locale "<locale>"
        Then the page text direction is "<direction>"
        And the page content is shown in "<locale>"

        Examples:
          | locale | direction |
          | ar     | rtl       |
          | en     | ltr       |

      @REQ17
      Scenario: Content not available in the chosen language
        Given a section has approved content only in "en"
        When the visitor selects locale "ar"
        Then the section is shown in English
        And a notice states that the Arabic version is not available

      @REQ29
      Scenario: Keyboard use
        When the visitor uses only the keyboard
        Then every control can be reached and used
        And the focused control is always visible

## Interface contract (Section 10)

### Content endpoint (Section 10.4)

| Method and path    | Use case | Returns                                                                                  |
|:-------------------|:---------|:-----------------------------------------------------------------------------------------|
| `GET /api/v1/home` | UC-1     | Story text, main image with text alternative, one primary action, visit-information link |

Home (`GET /api/v1/home`):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "requested_locale": "en",
      "locale": "en",
      "locale_status": "available",
      "home": {
        "story": { "title": "...", "text": "..." },
        "main_image": { "url": "...", "alt": "..." },
        "primary_action": { "label": "...", "target": "/map" },
        "visit_info_url": "..."
      }
    }

## Diagrams (Section 11)

![Activity diagram — visible content (applies to UC-1)](figures/figVisible.png)

*Activity diagram — visible content (applies to UC-1)*

A record that does not exist, a record that is not allowed here and a record with no approved text in any language all give the same response, so a visitor cannot tell a withdrawn record from a missing one.

## QA refinements (Section 9)

| ID    | Gap found in the draft                                       | Refinement                                                                                                                                                                                                                 | Requirement |
|:------|:-------------------------------------------------------------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:------------|
| QA-13 | “Strong imagery” and “clear next action” could not be tested | REQ1 now says “main image” and “one primary action”. Checks: a main image, a text alternative on every image, and exactly one primary action visible without scrolling. Image quality is a content-review task, not a test | REQ1, REQ29 |
