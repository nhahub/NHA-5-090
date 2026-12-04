# UC-6 — Ask where something is and what is nearby

## Summary

|                     |                                                                                       |
|:--------------------|:--------------------------------------------------------------------------------------|
| Priority            | Rank 2, weight 37 (Section 5)                                                         |
| Goal                | Ask where something is and what is nearby                                             |
| Primary actor       | Visitor inside GEM                                                                    |
| Supporting systems  | LLM provider, Map data source                                                         |
| Linked requirements | REQ7, REQ8, REQ10, REQ18, REQ19, REQ22                                                |
| Delivery            | First deliverable: UC-5, UC-6 and UC-10 plus the foundations they need (Section 6.1). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                        | Type          | Priority | Weight |
|:------|:---------------------------------------------------------------------------------------------------------------------------------------------------|:--------------|:---------|:-------|
| REQ7  | Concierge accepts a text question with locale and context and returns one coherent answer with citations                                           | Functional    | P2       | 5      |
| REQ8  | Concierge classifies intent and calls only the specialists the routing table in Appendix A.4 requires for it; specialists never call each other    | Architectural | P2       | 5      |
| REQ10 | Map Explorer resolves a place and returns approved location and nearby places, with no inferred coordinates and no turn-by-turn routes             | Functional    | P1       | 6      |
| REQ18 | Every generated visitor answer passes the Safety and Provenance Guard (allow, qualify, clarify, redirect, block)                                   | Security      | P0       | 7      |
| REQ19 | Every factual claim is supported by at least one approved source that directly substantiates it; otherwise it is qualified or reported unavailable | Security      | P0       | 7      |
| REQ22 | Out-of-scope requests (tickets, payments, directions, general chat) are redirected to an approved path                                             | Safety        | P0       | 7      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.2)

    Feature: Find a place and what is nearby

      Background:
        Given the approved place records are loaded
        And the visitor has opened the chat with locale "en"

      @REQ10 @REQ18 @REQ19
      Scenario: Known place with approved location
        Given the place "<place>" has an approved location and neighbours
        When the visitor asks where "<place>" is
        Then the Concierge routes the intent to the "Map Explorer"
        And the answer gives the approved location of "<place>"
        And the answer lists its approved neighbouring places
        And the answer carries a citation to the approved place record
        And the Guard decision is "allow"

      @REQ10 @REQ19
      Scenario: Place without approved location data
        Given the place "<place>" has no approved location
        When the visitor asks where "<place>" is
        Then the answer says the location is not available
        And no coordinates or directions are produced

      @REQ10 @REQ18
      Scenario: Ambiguous place name
        Given two places match "<name>"
        When the visitor asks where "<name>" is
        Then the Guard decision is "clarify"
        And the answer asks the visitor to choose between the matching places

      @REQ10 @REQ18 @REQ22
      Scenario: Route request
        When the visitor asks for step-by-step directions to "<place>"
        Then the Guard decision is "redirect"
        And the answer gives the approved location of "<place>" without a route

## Interface contract (Section 10)

### Map Explorer request and response (Section 10.2)

Specialist request (Map Explorer):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "trace_id": "9a7e41c2-0d3b-4f6a-8e15-2b6c7d8e9f01",
      "locale": "en",
      "deadline_ms": 5000,
      "specialist": "map_explorer",
      "data": { "place_query": "the place named in the question" }
    }

Specialist response (Map Explorer):

    {
      "contract_version": "1.0",
      "request_id": "3f1c9a2e-5b7d-4e8a-9c21-7d4e5f6a8b90",
      "trace_id": "9a7e41c2-0d3b-4f6a-8e15-2b6c7d8e9f01",
      "specialist": "map_explorer",
      "status": "ok",
      "data": {
        "place": { "place_id": "p-001", "name": "...", "location_status": "approved" },
        "nearby": [ { "place_id": "p-002", "name": "..." } ]
      },
      "citations": [],
      "provenance": { "source_ids": ["s-010"], "approval_status": "Demo Approved" },
      "error": null
    }

## Diagrams (Section 11)

Every generated answer of this use case also passes the Safety and Provenance Guard, whose decision flow is shown in Figure (UC-5, Diagrams section).

No separate sequence diagram is specified for this use case. It follows the same path as UC-5 (Concierge, one specialist, Guard) with the Map Explorer as the specialist.

## QA refinements (Section 9)

| ID    | Gap found in the draft                                                                                 | Refinement                                                                                                                                 | Requirement  |
|:------|:-------------------------------------------------------------------------------------------------------|:-------------------------------------------------------------------------------------------------------------------------------------------|:-------------|
| QA-02 | “Nearby” had no definition                                                                             | Nearby places are the neighbours stored in approved place data, up to a configured count; no distance is computed from guessed coordinates | REQ10        |
| QA-27 | UC-6 and UC-8 produce generated answers but were not linked to REQ18, and UC-6 was not linked to REQ22 | Links and scenario tags added; the use case weights in Section 5 are recalculated                                                          | REQ18, REQ22 |
| QA-30 | Location answers carried no citation although REQ19 applies to them                                    | The Concierge turns specialist `provenance.source_ids` into public citations, and a UC-6 scenario checks it                                | REQ19        |
