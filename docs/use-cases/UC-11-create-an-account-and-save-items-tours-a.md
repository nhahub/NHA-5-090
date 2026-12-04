# UC-11 — Create an account and save items, tours and conversations

## Summary

|                     |                                                                                                                  |
|:--------------------|:-----------------------------------------------------------------------------------------------------------------|
| Priority            | Rank 12, weight 4 (Section 5)                                                                                    |
| Goal                | Create an account and save items, tours and conversations                                                        |
| Primary actor       | Visitor                                                                                                          |
| Supporting systems  | Identity provider                                                                                                |
| Linked requirements | REQ15, REQ25                                                                                                     |
| Delivery            | Only if time remains: Home and Explore pages, Leaflet map, tours UI, accounts, voice (tasks 20–24, Section 6.5). |

### Linked requirements (Section 3)

| ID    | Requirement                                                                                                   | Type       | Priority | Weight |
|:------|:--------------------------------------------------------------------------------------------------------------|:-----------|:---------|:-------|
| REQ15 | Visitors can sign up, sign in, recover access and save favourites, tours, language and conversations          | Functional | P5       | 2      |
| REQ25 | Persistent actions need authorization and explicit visitor confirmation; account data is isolated per visitor | Security   | P5       | 2      |

REQ27, REQ28 and REQ29 are cross-cutting. Where each one applies is defined in Section 4.2. For UC-11, REQ29 applies because accounts are a visitor-facing screen. REQ28 does not apply, because no endpoint of this use case goes through `/chat` or the voice endpoints. Section 4.2 does not list UC-11 for REQ27, so the visibility rule for saved items is stated in this use case (see "Saved items and visibility").

## Definitions and rules

**Terms.** A *favourite tour* is a tour the visitor keeps in the favourites list. *Tour progress* is the list of stops the visitor has visited. They are separate: one does not create the other.

**Account identity.** The backend identifies an account by the pair of the provider's issuer and the provider's subject identifier. The e-mail address is never used as the account identifier. The backend keeps no password and no password hash.

**Login.** One login endpoint serves both sign-up and sign-in. The visitor chooses between them on the hosted page of the identity provider.

**ID token.** The callback does not create a session on a valid `code` and `state` alone. The backend also validates the ID token it receives: the signature, the issuer, the audience, the expiry and the `nonce`. It creates a session only if all of these hold and the provider reports the e-mail as verified.

**Session.** The session lifetime and the idle timeout are configuration values. An expired session gives `unauthorized` on every `me` endpoint. A used session identifier is not accepted again after sign-out.

**Sign-out.** `POST /api/v1/auth/sign-out` ends the application session on the server and clears the session cookie. It does not sign the visitor out of the identity provider. Saved data stays with the account.

**Conversation ownership.** A conversation belongs to the browser session that started it. A conversation started before sign-in can be saved after sign-in from the same browser. Knowing a `conversation_id` is never enough to save or read a conversation, and a visitor can never attach another visitor's conversation to their account.

**Saved items and visibility.** Favourites point at places, artefacts and tours. A saved item is shown only while it is indexable in the current environment (Section 7 visibility matrix); an item that has been withdrawn or is not visible here is left out of the list without any sign of it. Adding a favourite for an item that does not exist or is not indexable gives `not_found`.

## Behaviour specification (Gherkin, Section 8.11)

    Feature: Create an account and save items

      @REQ15
      Scenario: Sign up on the identity provider page
        When the visitor chooses to sign up
        Then the browser is sent to the hosted page of the identity provider
        And the application never receives the password
        And the account becomes active only after e-mail confirmation
        And after confirmation the visitor returns to the application signed in

      @REQ15
      Scenario Outline: The identity provider does not reveal whether an e-mail is registered
        When the visitor uses <action> on the provider's page with a registered and with an unregistered e-mail
        Then the message shown is the same in both cases

        Examples:
          | action   |
          | sign-up  |
          | sign-in  |
          | recovery |

      @REQ15
      Scenario: Successful login creates a session
        Given the visitor signed in on the provider's page
        When the provider redirects back with a valid code and state
        And the ID token is valid
        Then the backend creates a session and sets a session cookie
        And no provider token is sent to the browser
        And the visitor returns to the page they came from

      @REQ15 @REQ25
      Scenario Outline: Invalid callback creates no session
        When the callback arrives with <problem>
        Then the result is "auth_failed"
        And no session is created

        Examples:
          | problem                                          |
          | a missing state                                  |
          | a wrong state                                    |
          | a reused state                                   |
          | an ID token with a wrong signature               |
          | an ID token for another issuer or audience       |
          | an expired ID token                              |
          | an ID token whose nonce does not match the login |

      @REQ15
      Scenario: Login with an unconfirmed e-mail
        Given the visitor has not confirmed their e-mail
        When the provider redirects back to the callback
        Then no session is created
        And the visitor is told that e-mail confirmation is required

      @REQ15
      Scenario Outline: Save and retrieve
        Given the visitor is signed in
        When the visitor saves a "<item>"
        And the visitor signs in on another device
        Then the "<item>" is available

        Examples:
          | item           |
          | favourite      |
          | favourite tour |
          | tour progress  |
          | language       |
          | conversation   |

      @REQ15 @REQ27
      Scenario: A withdrawn favourite is not listed
        Given the visitor has saved the place "<place>" as a favourite
        And the place is no longer indexable in the current environment
        When the visitor lists their favourites
        Then "<place>" is not in the list
        And nothing reveals that it exists or what its status is

      @REQ15 @REQ27
      Scenario: A favourite cannot be added for an item that is not visible
        Given the visitor is signed in
        When the visitor adds a favourite for an item that does not exist or is not indexable
        Then the result is "not_found"
        And nothing is saved

      @REQ25
      Scenario: Saving a conversation needs confirmation
        When the Concierge proposes the action "save_conversation"
        Then nothing is saved
        And the conversation is saved only after the visitor confirms

      @REQ25
      Scenario Outline: A confirmation token cannot be reused or used late
        Given the visitor received a confirmation token for a conversation
        When the visitor submits the token <case>
        Then the result is "confirmation_required"
        And nothing is saved again

        Examples:
          | case                    |
          | a second time           |
          | after its lifetime ends |

      @REQ25
      Scenario: A conversation started before sign-in can be saved after sign-in
        Given the visitor started a conversation without being signed in
        And the visitor then signs in from the same browser
        When the visitor confirms saving that conversation
        Then the conversation is saved to the visitor's account

      @REQ25
      Scenario: Another visitor's data is not reachable
        Given visitor "A" owns a conversation
        When visitor "B" requests that conversation by its ID
        Then the result is "not_found"
        And no data of visitor "A" is returned

      @REQ25
      Scenario: A conversation ID alone does not give ownership
        Given a conversation belongs to another browser session
        When a signed-in visitor asks to save it using only its ID
        Then the result is "not_found"
        And the conversation is not added to the visitor's account

      @REQ25
      Scenario: Signed-out visitor
        When a signed-out visitor requests a saved item
        Then the result is "unauthorized"

      @REQ25
      Scenario: Expired session
        Given the visitor's session has expired
        When the visitor requests their saved conversations
        Then the result is "unauthorized"
        And no private data is returned

      @REQ25
      Scenario: Sign-out ends the application session
        Given the visitor is signed in
        When the visitor signs out
        Then the session is ended on the server and the cookie is cleared
        And the old session no longer gives access to any "me" endpoint
        And the saved data of the visitor is not deleted

      @REQ25
      Scenario: Signed-out visitor asks to save a conversation
        Given the visitor is not signed in
        When the visitor asks to save the conversation
        Then the Concierge proposes no save action
        And the answer asks the visitor to sign in first

The identity provider is not selected yet. These scenarios hold for any provider that meets the acceptance criteria in Appendix A.5 (D9).

## Interface contract (Section 10)

### Proposed action (Section 10.5)

- `proposed_actions`: actions the Concierge suggests. Nothing in this list has been carried out.

Proposed action to save a conversation:

    {
      "proposed_actions": [
        {
          "action": "save_conversation",
          "conversation_id": "b2f6c1d0-8a3e-4c55-a1f2-0e9d7c6b5a43",
          "requires_confirmation": true,
          "confirmation_token": "..."
        }
      ]
    }

### Account and saved-item endpoints (Section 10.6)

Sign-up, sign-in, e-mail confirmation and account recovery happen on pages hosted by the identity provider (OpenID Connect, authorization code flow with PKCE). The application never receives, stores or logs a password. After a successful login the backend creates its own session and sets a session cookie, so the rest of the API does not depend on the provider. The backend checks the session on every request and never takes the visitor ID from the request body.

| Method and path                                                                     | Purpose                                                                                                                                                                                  |
|:------------------------------------------------------------------------------------|:-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `GET /api/v1/auth/login`                                                            | Starts sign-in or sign-up: creates `state`, `nonce` and a PKCE challenge, then redirects the browser to the hosted page of the identity provider                                         |
| `GET /api/v1/auth/callback`                                                         | Receives `code` and `state` from the provider, checks them, exchanges the code for tokens, validates the ID token, creates the session and redirects to the page the visitor came from |
| `POST /api/v1/auth/sign-out`                                                        | Ends the application session on the server and clears the cookie                                                                                                                         |
| `GET /api/v1/me`                                                                    | The signed-in visitor: `display_name` and `locale`. Gives `unauthorized` without a valid session                                                                                         |
| `GET /api/v1/me/favourites, PUT and DELETE /api/v1/me/favourites/{type}/{id}`       | Favourite places, artefacts and tours                                                                                                                                                    |
| `GET, PUT /api/v1/me/preferences`                                                   | Language and similar settings                                                                                                                                                            |
| `GET, PUT /api/v1/me/tours/{tour_id}/progress`                                      | Tour progress of a signed-in visitor                                                                                                                                                     |
| `GET /api/v1/me/conversations` and `GET /api/v1/me/conversations/{conversation_id}` | Saved conversations of the signed-in visitor only                                                                                                                                        |
| `POST /api/v1/me/conversations/{conversation_id}/save`                              | Save a conversation; needs a `confirmation_token`                                                                                                                                        |

Rules for login:

- `state` and `nonce` are single-use and bound to the browser that started the login. A callback with a missing, wrong or reused `state` gives `auth_failed` (401), and no session is created.

- The backend validates the ID token before creating a session: signature, issuer, audience, expiry and `nonce`. A token that fails any check gives `auth_failed` (401), and no session is created. If the provider does not report the e-mail as verified, no session is created and the visitor is told that e-mail confirmation is required.

- The tokens from the provider are used once in the callback and never sent to the browser. The browser holds only the session cookie.

- The backend keeps only the provider’s issuer and subject identifier and the visitor’s own data. It keeps no password and no password hash.

- Sign-up, e-mail confirmation and recovery run on the provider’s pages. A provider is accepted only if those pages do not reveal whether an e-mail is registered (Appendix A.5, D9).

Saved items:

- `GET /api/v1/me/favourites` lists them. `PUT /api/v1/me/favourites/{type}/{id}` adds one item and `DELETE` on the same path removes it. `type` is `place`, `artefact` or `tour`. Both calls are idempotent. The list holds only items that are indexable in the current environment, and a `PUT` for an item that does not exist or is not indexable gives `not_found`.

- `PUT /api/v1/me/preferences` replaces the whole object, for example `{ "locale": "ar" }`.

- `PUT /api/v1/me/tours/{tour_id}/progress` replaces the list of visited stops, for example `{ "visited_stops": [1, 3] }`, using the stop `order` values. `GET` returns the same shape. A value that is not a stop of that tour gives `invalid_input`. Tour progress is separate from a favourite tour.

Save request and response:

    {
      "request_id": "7d2e9b14-6c3a-4f08-b5e1-9a8c7d6e5f40",
      "confirmation_token": "..."
    }

    {
      "request_id": "7d2e9b14-6c3a-4f08-b5e1-9a8c7d6e5f40",
      "saved": true
    }

The token is issued with the proposed action for that conversation and that visitor, and it works once. Its lifetime is a configuration value. A token that is missing, already used or past its lifetime gives `confirmation_required`, and nothing is saved. Another visitor’s conversation ID, or the ID of a conversation that belongs to another browser session, returns `not_found`, not a permission error, so its existence is not revealed.

A signed-out visitor never receives a `save_conversation` proposal. The Concierge answers that the visitor must sign in first. A direct call to any `me` endpoint without a valid session returns `unauthorized`.

Because a session cookie identifies the visitor, every `POST`, `PUT` and `DELETE` request needs CSRF protection, and the cookie is `HttpOnly`, `Secure` and `SameSite`. The exact settings are fixed during implementation.

## Diagrams (Section 11)

![Sequence diagram — saving a conversation (UC-11)](figures/figSeqSave.png)

*Sequence diagram — saving a conversation (UC-11)*

The Concierge only proposes the save. The API runs it after the visitor confirms and the access check proves the visitor owns the conversation. Without a valid token the API returns `confirmation_required`. For another visitor’s conversation ID it returns `not_found`.

## QA refinements (Section 9)

| ID    | Gap found in the draft                                                                    | Refinement                                                                                                                                                     | Requirement  |
|:------|:------------------------------------------------------------------------------------------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------|:-------------|
| QA-18 | Sign-in and recovery messages could reveal whether an account exists                      | Sign-up, sign-in and recovery run on the identity provider’s pages, and a provider is accepted only if they do not reveal whether an e-mail is registered (D9) | REQ15, REQ25 |
| QA-19 | A saved conversation could be triggered by the model alone                                | The Concierge only proposes the action; it runs after the visitor confirms and the backend checks ownership                                                    | REQ25        |
| QA-24 | Sign-up with an e-mail already in use was not specified                                   | Handled on the provider’s sign-up page; the provider is accepted only if it shows the same message for a registered and an unregistered e-mail (D9)            | REQ15, REQ25 |
| QA-28 | The API took the password while the data model said it never leaves the identity provider | Hosted login with OpenID Connect; the backend handles no password and creates its own session                                                                  | REQ15, REQ25 |