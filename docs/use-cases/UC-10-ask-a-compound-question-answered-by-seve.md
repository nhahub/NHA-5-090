# UC-10 — Ask a compound question answered by several specialists

## Summary

|                     |                                                                                       |
|:--------------------|:--------------------------------------------------------------------------------------|
| Priority            | Rank 9, weight 17 (Section 5)                                                         |
| Goal                | Ask a compound question answered by several specialists                               |
| Primary actor       | Any visitor                                                                           |
| Supporting systems  | LLM provider                                                                          |
| Linked requirements | REQ8, REQ13, REQ18                                                                    |
| Delivery            | First deliverable: UC-5, UC-6 and UC-10 plus the foundations they need (Section 6.1). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                                                     | Type          | Priority | Weight |
|:------|:------------------------------------------------------------------------------------------------------------------------------------------------|:--------------|:---------|:-------|
| REQ8  | Concierge classifies intent and calls only the specialists the routing table in Appendix A.4 requires for it; specialists never call each other | Architectural | P2       | 5      |
| REQ13 | A compound question can use several specialists and the Concierge combines them into one answer                                                 | Functional    | P2       | 5      |
| REQ18 | Every generated visitor answer passes the Safety and Provenance Guard (allow, qualify, clarify, redirect, block)                                | Security      | P0       | 7      |

REQ27, REQ28 and REQ29 apply across every use case (Section 4.2).

## Behaviour specification (Gherkin, Section 8.3)

    Feature: Compound question across specialists

      @REQ8 @REQ13 @REQ18
      Scenario: History and location in one question
        Given "<artefact>" has an approved record and an approved place
        When the visitor asks about "<artefact>" and where it is displayed
        Then the Concierge plan lists "Era Historian" and "Map Explorer"
        And each specialist is called once by the Concierge
        And neither specialist calls the other
        And the Guard checks the combined answer once
        And the answer contains the historian citations and the approved location

      @REQ13 @REQ18 @REQ24
      Scenario: One specialist fails
        Given the "Map Explorer" returns an error
        When the visitor asks about "<artefact>" and where it is displayed
        Then the response status is "partial"
        And the answer contains the historical part with citations
        And the answer states that the location part is unavailable
        And the Guard checks the partial answer before it is shown
        And the Guard request marks the answer as "partial"

      @REQ8
      Scenario: Specialist-to-specialist call is rejected
        When a specialist tries to call another specialist
        Then the call is refused
        And the attempt is recorded in the trace

## Interface contract (Section 10)

### Partial answers (Section 10.2)

`completeness` is `complete` or `partial`. A partial answer (UC-10, one specialist failed) is checked by the Guard like any other answer before it is shown.

The public endpoint and the Guard request are the same as in UC-5; see the UC-5 chapter.

## Diagrams (Section 11)

![Sequence diagram — compound question (UC-10)](figures/figSeqCompound.png)

*Sequence diagram — compound question (UC-10)*

The Guard checks the input before any specialist is called. The Concierge then calls each specialist once and sends the combined answer to the Guard, which decides before anything reaches the visitor. If one specialist fails, only the partial answer goes to the Guard, marked `completeness: partial`. Specialists never call each other.

Every generated answer of this use case also passes the Safety and Provenance Guard, whose decision flow is shown in Figure (UC-5, Diagrams section).

## QA refinements (Section 9)

| ID    | Gap found in the draft                                                                 | Refinement                                                                         | Requirement  |
|:------|:---------------------------------------------------------------------------------------|:-----------------------------------------------------------------------------------|:-------------|
| QA-05 | The compound question had no failure path                                              | New scenario: status `partial`, with the failed part reported as unavailable       | REQ13, REQ24 |
| QA-22 | A partial answer (one specialist failed) might reach the visitor without a Guard check | The Guard checks the partial answer; the Guard request has `completeness: partial` | REQ13, REQ18 |
