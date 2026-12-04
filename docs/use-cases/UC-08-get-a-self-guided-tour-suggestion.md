# UC-8 — Get a self-guided tour suggestion
note "planner somehow take from concriege a previous messages from others agents or on chat"
## Summary

|                     |                                                                  |
|:--------------------|:-----------------------------------------------------------------|
| Priority            | Rank 7, weight 22 (Section 5)                                    |
| Goal                | Get a self-guided tour suggestion                                |
| Primary actor       | Tourist                                                          |
| Supporting systems  | LLM provider                                                     |
| Linked requirements | REQ8, REQ12, REQ18, REQ19                                        |
| Delivery            | Remaining delivery order 3: Tour Planner, task 13 (Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                        | Type          | Priority | Weight |
|:------|:---------------------------------------------------------------------------------------------------------------------------------------------------|:--------------|:---------|:-------|
| REQ8  | Concierge classifies intent and calls only the specialists the routing table in Appendix A.4 requires for it; specialists never call each other    | Architectural | P2       | 5      |
| REQ12 | Tour Planner selects an authored tour by time and interest and explains each stop                                                                  | Functional    | P4       | 3      |
| REQ18 | Every generated visitor answer passes the Safety and Provenance Guard (allow, qualify, clarify, redirect, block)                                   | Security      | P0       | 7      |
| REQ19 | Every factual claim is supported by at least one approved source that directly substantiates it; otherwise it is qualified or reported unavailable | Security      | P0       | 7      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.5)

    Feature: Get a self-guided tour suggestion

      Background:
        Given authored tours exist with a duration, interests and ordered stops
        And the visitor has opened the chat with locale "en"

      @REQ12 @REQ18
      Scenario: Tour chosen by time and interest
        When the visitor says they have "<minutes>" minutes and are interested in "<interest>"
        Then the Concierge routes the intent to the "Tour Planner"
        And the Planner selects one authored tour that fits within "<minutes>" minutes
        And the selected tour matches "<interest>"
        And each stop that has approved content has a reason
        And the Guard decision is "allow"

      @REQ12
      Scenario: Several tours fit, one is chosen by a fixed rule
        Given several authored tours fit within "<minutes>" minutes and match "<interest>"
        When the Planner selects a tour
        Then it selects the tour with the highest interest match, counted as the number of the visitor's stated interests that appear in the tour's interests
        And if the match is equal it selects the longest tour that fits within "<minutes>" minutes
        And if the duration is also equal it selects the lowest tour_id
        And the same question always gives the same tour

      @REQ12 @REQ19
      Scenario: No invented stops
        When the Planner returns a tour
        Then every stop belongs to an authored tour
        And no stop is added, removed or reordered by the Planner

      @REQ12 @REQ19
      Scenario: Stop reasons are grounded
        When the Planner writes the reason for a stop
        Then the reason is based on approved indexable content about that stop
        And the reason has a citation
        And a stop with no approved content is listed without a reason
        And the answer says that no approved description is available for it

      @REQ12
      Scenario: No tour fits the available time
        Given no authored tour fits within "<minutes>" minutes
        When the visitor says they have "<minutes>" minutes
        Then the answer says that no authored tour fits
        And the answer lists the durations of the available tours

      @REQ12
      Scenario Outline: Missing information
        When the visitor asks for a tour without giving <missing>
        Then the Guard decision is "clarify"
        And the answer asks for <missing>

        Examples:
          | missing     |
          | the time    |
          | an interest |

      @REQ4 @REQ12
      Scenario: Stop without an approved location
        Given the place of a stop has no approved location
        Then the stop is listed with a note that its location is not available

## Interface contract (Section 10)

### Chat extension for tours (Section 10.5)

- `tour`: `{ "tour_id", "name", "stops" }`, present when the Tour Planner answered. Every stop comes from an authored tour. Each stop has a reason that the Planner writes from approved content, and the citations of the answer support it.

### Tour Planner request and response (Section 10.2)

This is the internal, in-process contract between Concierge and Tour Planner; it is not a separate HTTP endpoint. The visitor-facing chat response is defined separately in Section 10.5. The Planner writes the reasons from approved content, so each stop carries its own evidence:

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "trace_id": "9a7e41c2-0d3b-4f6a-8e15-2b6c7d8e9f01",
      "locale": "en",
      "deadline_ms": 5000,
      "specialist": "tour_planner",
      "data": {
        "time_minutes": 60,
        "interest": ["history"],
        "conversation": [
          { "role": "visitor", "content": "I am interested in history." },
          { "role": "concierge", "content": "How much time do you have for your tour?" },
          { "role": "visitor", "content": "I have 60 minutes." }
        ]
      }
    }

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "trace_id": "9a7e41c2-0d3b-4f6a-8e15-2b6c7d8e9f01",
      "specialist": "tour_planner",
      "status": "ok",
      "message": "Here is the Egyptian Highlights tour.",
      "data": {
        "tour_id": "t-001",
        "name": "...",
        "stops": [
          {
            "order": 1,
            "place_id": "p-001",
            "name": "...",
            "reason": "...",
            "evidence": [ { "content_id": "...", "chunk_id": "...", "locale": "en" } ]
          },
          { "order": 2, "place_id": "p-002", "name": "...", "reason": null, "evidence": [] }
        ]
      },
      "citations": [
        {
          "citation_id": "c1",
          "title": "Approved GEM source",
          "source_url": "https://example.org/source",
          "locale": "en"
        }
      ],
      "provenance": { "source_ids": ["s-010"], "approval_status": ["Demo Approved"] },
      "error": null
    }

When required request criteria are missing, the Planner returns `status: "clarify"` and identifies only the missing fields. For example:

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "trace_id": "9a7e41c2-0d3b-4f6a-8e15-2b6c7d8e9f01",
      "specialist": "tour_planner",
      "status": "clarify",
      "message": "Please tell me how much time you have.",
      "data": { "missing_fields": ["time"] },
      "citations": [],
      "provenance": { "source_ids": [], "approval_status": null },
      "error": null
    }

When no authored tour fits, the Planner returns `status: "not_found"` and the distinct authored durations it can offer:

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "trace_id": "9a7e41c2-0d3b-4f6a-8e15-2b6c7d8e9f01",
      "specialist": "tour_planner",
      "status": "not_found",
      "message": "No authored tour fits the available time.",
      "data": { "available_durations": [30, 45, 60] },
      "citations": [],
      "provenance": { "source_ids": [], "approval_status": null },
      "error": null
    }

The Planner reads the authored tours from the repository. A stop with no approved content has `reason: null` and an empty `evidence` list, and the Concierge says that no approved description is available for it.

`provenance.approval_status` is `null` when no evidence source is cited. Otherwise, it is a list of the distinct evidence approval labels (`"Public Approved"` and/or `"Demo Approved"`) in first-seen order.

### Content endpoint (Section 10.4)

| Method and path     | Use case   | Returns                                    |
|:--------------------|:-----------|:-------------------------------------------|
| `GET /api/v1/tours` | UC-8, UC-9 | Authored tours with duration and interests |

## Diagrams (Section 11)

![Activity diagram — tour selection (UC-8)](figures/figTour.png)

*Activity diagram — tour selection (UC-8)*

The Planner either asks for the missing information, reports that no tour fits, or selects one authored tour by a fixed rule and passes it to the Guard. The same question always gives the same tour.

![Activity diagram — visible content (applies to UC-8)](figures/figVisible.png)

*Activity diagram — visible content (applies to UC-8)*

A record that does not exist, a record that is not allowed here and a record with no approved text in any language all give the same response, so a visitor cannot tell a withdrawn record from a missing one.

Every generated answer of this use case also passes the Safety and Provenance Guard, whose decision flow is shown in Figure (UC-5, Diagrams section).

## QA refinements (Section 9)

| ID    | Gap found in the draft                                                                                 | Refinement                                                                                                                                                                                                                            | Requirement  |
|:------|:-------------------------------------------------------------------------------------------------------|:--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:-------------|
| QA-12 | “Tour chosen by time and interest” had no fit rule                                                     | The Planner picks only an authored tour that fits the stated time and matches the interest; it never adds, removes or reorders stops; the reason for each stop is written by the Planner from approved content and carries a citation | REQ12        |
| QA-23 | Several tours could fit the time and interest, with no rule for choosing one                           | Fixed order: highest interest match, then longest tour that fits, then lowest `tour_id`; the same question gives the same tour                                                                                                        | REQ12        |
| QA-27 | UC-6 and UC-8 produce generated answers but were not linked to REQ18, and UC-6 was not linked to REQ22 | Links and scenario tags added; the use case weights in Section 5 are recalculated                                                                                                                                                     | REQ18, REQ22 |
