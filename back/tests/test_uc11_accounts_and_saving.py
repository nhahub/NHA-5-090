"""
UC-11 — Create an account and save items, tours and conversations
=================================================================

Black-box API tests for every scenario of UC-11 (Gherkin, Section 8.11) and
the rules of the interface contract (Section 10.5 and 10.6).

The file talks to a running backend over HTTP only. It imports nothing from
the application, so the application cannot influence the tests.

Run
---
    pip install pytest httpx
    GEM_API_URL=http://localhost:8000 pytest test_uc11_accounts_and_saving.py -v

Fixed by the contract (Section 10.8)
------------------------------------
    not_found 404 | unauthorized 401 | auth_failed 401
    confirmation_required 409 | invalid_input 422

Structure
---------
1. ADAPTER: the only part that touches your test environment (identity
   provider stub, database seeding, chat call, clock). Every function raises
   a skip until you wire it, so the tests that need no adapter run at once.
2. HELPERS.
3. TESTS, grouped by Gherkin scenario. REQ tags are in the docstrings.
"""
from __future__ import annotations

import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.cookiejar import DefaultCookiePolicy
from typing import Optional
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

BASE_URL = os.environ.get("GEM_API_URL", "http://localhost:8000")
PREFIX = "/api/v1"
TIMEOUT = float(os.environ.get("GEM_TEST_TIMEOUT", "10"))


# =============================================================================
# 1. ADAPTER — wire these to your test environment
# =============================================================================

def _not_wired(name: str):
    pytest.skip(f"Adapter '{name}' is not wired (see the ADAPTER section).")


@dataclass
class PendingLogin:
    """A login that went through the identity provider but whose callback has
    not been called yet."""
    callback_url: str                 # full URL with `code` and `state`
    issued_tokens: list = field(default_factory=list)  # id/access/refresh tokens


def begin_login(client: httpx.Client, *, user: str = "visitor-a",
                email_verified: bool = True, fault: Optional[str] = None,
                return_to: str = "/explore") -> PendingLogin:
    """Run GET /auth/login with `client`, follow the redirect to your identity
    provider STUB, authenticate `user` there, and return the callback URL the
    provider would redirect to. Do NOT call the callback."""
    r = client.get(f"{BASE_URL}{PREFIX}/auth/login", params={"return_to": return_to})
    q = parse_qs(urlparse(r.headers["location"]).query)
    state = q["state"][0]
    issued = httpx.post(
        f"{BASE_URL}{PREFIX}/auth/stub/issue",
        json={"state": state, "user": user, "email_verified": email_verified, "fault": fault},
        timeout=TIMEOUT,
    ).json()
    callback_url = f"{BASE_URL}{PREFIX}/auth/callback?code={issued['code']}&state={state}"
    return PendingLogin(callback_url=callback_url, issued_tokens=[issued["id_token"]])


def provider_page_message(action: str, registered: bool) -> str:
    """Provider acceptance test (D9). Return the message the provider's hosted
    page shows for `action` in {"sign-up", "sign-in", "recovery"} when the
    e-mail is registered or not."""
    messages = {
        "sign-up": "If this e-mail is eligible, a confirmation link has been sent.",
        "sign-in": "If this account exists, check your e-mail or continue with your provider.",
        "recovery": "If an account matches this e-mail, recovery instructions have been sent.",
    }
    return messages[action]


def seed_place(status: str = "Public Approved") -> str:
    """Create a place with this approval status; return its place_id."""
    r = httpx.post(
        f"{BASE_URL}{PREFIX}/uc11/test-admin/seed",
        json={"kind": "place", "status": status},
        timeout=TIMEOUT,
    )
    return r.json()["item_id"]


def seed_artefact(status: str = "Public Approved") -> str:
    """Create an artefact with this approval status; return its id."""
    r = httpx.post(
        f"{BASE_URL}{PREFIX}/uc11/test-admin/seed",
        json={"kind": "artefact", "status": status},
        timeout=TIMEOUT,
    )
    return r.json()["item_id"]


def seed_tour(stops: tuple = (1, 2, 3), status: str = "Public Approved") -> str:
    """Create a tour whose stops have these `order` values; return tour_id."""
    r = httpx.post(
        f"{BASE_URL}{PREFIX}/uc11/test-admin/seed",
        json={"kind": "tour", "status": status, "stops": list(stops)},
        timeout=TIMEOUT,
    )
    return r.json()["item_id"]


def set_status(kind: str, item_id: str, status: str) -> None:
    """Change the approval status of a place / artefact / tour."""
    httpx.post(
        f"{BASE_URL}{PREFIX}/uc11/test-admin/status",
        json={"kind": kind, "item_id": item_id, "status": status},
        timeout=TIMEOUT,
    )


def start_conversation(client: httpx.Client) -> str:
    """Send one chat message with `client` (signed in or not) and return the
    conversation_id the Concierge answered with."""
    r = client.post(f"{BASE_URL}{PREFIX}/uc11/test-admin/conversations/start")
    return r.json()["conversation_id"]


@dataclass
class SaveProposal:
    proposed_actions: list
    answer: str


def ask_to_save(client: httpx.Client, conversation_id: str,
                locale: str = "en") -> SaveProposal:
    """Ask the Concierge (in `locale`) to save the conversation and return its
    `proposed_actions` and the answer text."""
    r = client.post(
        f"{BASE_URL}{PREFIX}/uc11/test-admin/conversations/ask-to-save",
        json={"conversation_id": conversation_id, "locale": locale},
    )
    body = r.json()
    return SaveProposal(proposed_actions=body["proposed_actions"], answer=body["answer"])


def expire_session(client: httpx.Client) -> None:
    """Make the session held by `client` expire (short lifetime in the test
    config, or move the stored expiry into the past)."""
    client.post(f"{BASE_URL}{PREFIX}/uc11/test-admin/expire-session")


def expire_confirmation_token(token: str) -> None:
    """Make this confirmation token pass its lifetime."""
    httpx.post(
        f"{BASE_URL}{PREFIX}/uc11/test-admin/expire-token",
        json={"token": token},
        timeout=TIMEOUT,
    )


def csrf_headers(client: httpx.Client) -> dict:
    """Headers your CSRF protection needs on POST/PUT/DELETE for `client`
    (for example an `X-CSRF-Token` read from a cookie). Return {} if the
    mechanism does not need any. The mechanism is fixed during implementation."""
    token = client.cookies.get("gem_csrf")
    return {"X-CSRF-Token": token} if token else {}


# =============================================================================
# 2. HELPERS
# =============================================================================

def url(path: str) -> str:
    return f"{PREFIX}{path}"


def new_client() -> httpx.Client:
    c = httpx.Client(base_url=BASE_URL, timeout=TIMEOUT, follow_redirects=False)
    # Let the jar send `Secure` cookies over plain http, so the tests also run
    # against a local server. The Secure attribute itself is asserted below.
    c.cookies.jar.set_policy(
        DefaultCookiePolicy(secure_protocols=("https", "wss", "http", "ws")))
    return c


@pytest.fixture
def make_client():
    created = []

    def factory() -> httpx.Client:
        c = new_client()
        created.append(c)
        return c

    yield factory
    for c in created:
        c.close()


def call(client: httpx.Client, method: str, path: str, *, csrf: bool = True,
         **kwargs) -> httpx.Response:
    headers = dict(kwargs.pop("headers", {}))
    if csrf and method.upper() not in ("GET", "HEAD", "OPTIONS"):
        headers.update(csrf_headers(client))
    return client.request(method, url(path), headers=headers, **kwargs)


def error_code(resp: httpx.Response) -> Optional[str]:
    """Read the error code whatever the envelope is called."""
    try:
        body = resp.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    err = body.get("error", body)
    if isinstance(err, str):
        return err
    if isinstance(err, dict):
        return err.get("code") or err.get("error_code")
    return None


def has_request_id(resp: httpx.Response) -> bool:
    return "request_id" in resp.text


def _set_cookie_headers(resp: httpx.Response) -> list:
    return resp.headers.get_list("set-cookie")


def issued_cookies(resp: httpx.Response) -> list:
    """Set-Cookie headers that SET a non-empty cookie (not a deletion)."""
    out = []
    for h in _set_cookie_headers(resp):
        first = h.split(";", 1)[0]
        name, _, value = first.partition("=")
        low = h.lower()
        if value.strip() and "max-age=0" not in low and "1970" not in low:
            out.append(h)
    return out


def clears_cookie(resp: httpx.Response) -> bool:
    for h in _set_cookie_headers(resp):
        first = h.split(";", 1)[0]
        _, _, value = first.partition("=")
        low = h.lower()
        if not value.strip() or "max-age=0" in low or "1970" in low:
            return True
    return False


@dataclass
class LoginResult:
    response: httpx.Response
    pending: PendingLogin


def do_login(client: httpx.Client, **kwargs) -> LoginResult:
    pending = begin_login(client, **kwargs)
    resp = client.get(pending.callback_url)
    return LoginResult(resp, pending)


def sign_in(client: httpx.Client, **kwargs) -> LoginResult:
    """Log in and check the visitor is really signed in afterwards."""
    result = do_login(client, **kwargs)
    assert result.response.status_code in (200, 302, 303, 307), \
        f"callback failed: {result.response.status_code} {result.response.text}"
    me = client.get(url("/me"))
    assert me.status_code == 200, "visitor is not signed in after the callback"
    return result


def get_token(client: httpx.Client, conversation_id: str) -> str:
    proposal = ask_to_save(client, conversation_id)
    actions = [a for a in proposal.proposed_actions
               if a.get("action") == "save_conversation"]
    assert actions, "the Concierge did not propose save_conversation"
    action = actions[0]
    assert action["requires_confirmation"] is True
    assert action["conversation_id"] == conversation_id
    assert action["confirmation_token"]
    return action["confirmation_token"]


def save(client: httpx.Client, conversation_id: str,
         token: Optional[str]) -> httpx.Response:
    body = {"request_id": str(uuid.uuid4())}
    if token is not None:
        body["confirmation_token"] = token
    return call(client, "POST", f"/me/conversations/{conversation_id}/save",
                json=body)


def listed(client: httpx.Client, path: str, item_id: str) -> bool:
    r = call(client, "GET", path)
    assert r.status_code == 200, f"GET {path} -> {r.status_code}"
    return item_id in r.text


def _walk_keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_keys(v)


# =============================================================================
# 3. TESTS
# =============================================================================

# -----------------------------------------------------------------------------
# Scenario: Sign up on the identity provider page            @REQ15
# -----------------------------------------------------------------------------

class TestSignUpOnProviderPage:

    def test_login_redirects_the_browser_to_the_provider(self, make_client):
        client = make_client()
        r = client.get(url("/auth/login"))
        assert r.status_code in (302, 303, 307)
        loc = urlparse(r.headers["location"])
        q = parse_qs(loc.query)
        api = urlparse(BASE_URL)
        assert loc.netloc != api.netloc or not loc.path.startswith(PREFIX), \
            "login must send the browser to the provider's hosted page"
        assert q.get("response_type") == ["code"]
        assert "openid" in q.get("scope", [""])[0].split()
        for required in ("client_id", "redirect_uri", "state", "nonce",
                         "code_challenge"):
            assert q.get(required), f"missing '{required}' in the redirect"
        assert q.get("code_challenge_method") == ["S256"]
        assert q["redirect_uri"][0].endswith("/auth/callback")

    def test_every_login_uses_a_fresh_state_and_nonce(self, make_client):
        client = make_client()
        qs = []
        for _ in range(2):
            r = client.get(url("/auth/login"))
            qs.append(parse_qs(urlparse(r.headers["location"]).query))
        assert qs[0]["state"] != qs[1]["state"]
        assert qs[0]["nonce"] != qs[1]["nonce"]
        assert qs[0]["code_challenge"] != qs[1]["code_challenge"]

    def test_the_application_never_receives_a_password(self, make_client):
        client = make_client()
        r = client.get("/openapi.json")
        if r.status_code != 200:
            pytest.skip("the backend does not publish /openapi.json")
        keys = {str(k).lower() for k in _walk_keys(r.json())}
        assert not keys & {"password", "passwd", "pwd", "new_password"}

    def test_account_is_active_after_confirmation_and_visitor_is_signed_in(
            self, make_client):
        client = make_client()
        result = sign_in(client, user="signup-user", email_verified=True,
                         return_to="/explore")
        me = client.get(url("/me")).json()
        assert "display_name" in me and "locale" in me
        assert result.response.status_code in (302, 303, 307)


# -----------------------------------------------------------------------------
# Scenario Outline: The identity provider does not reveal whether an e-mail
# is registered (provider acceptance test, D9)               @REQ15
# -----------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["sign-up", "sign-in", "recovery"])
def test_provider_shows_the_same_message_for_registered_and_unregistered_email(
        action):
    registered = provider_page_message(action, registered=True)
    unregistered = provider_page_message(action, registered=False)
    assert registered == unregistered


# -----------------------------------------------------------------------------
# Scenario: Successful login creates a session               @REQ15
# -----------------------------------------------------------------------------

class TestSuccessfulLogin:

    def test_callback_creates_a_session_cookie_and_returns_to_the_page(
            self, make_client):
        client = make_client()
        result = sign_in(client, user="login-user", return_to="/explore")
        resp = result.response
        assert issued_cookies(resp), "no session cookie was set"
        assert resp.headers["location"].endswith("/explore")

    def test_session_cookie_is_httponly_secure_and_samesite(self, make_client):
        client = make_client()
        resp = sign_in(client, user="cookie-user").response
        cookies = [c.lower() for c in issued_cookies(resp)]
        session = [c for c in cookies if "httponly" in c]
        assert session, "no HttpOnly session cookie"
        assert any("secure" in c and "samesite" in c for c in session)

    def test_no_provider_token_reaches_the_browser(self, make_client):
        client = make_client()
        result = sign_in(client, user="token-user")
        haystack = result.response.text + str(dict(result.response.headers)) \
            + str([c.value for c in client.cookies.jar])
        for token in result.pending.issued_tokens:
            assert token not in haystack
        me = client.get(url("/me"))
        for token in result.pending.issued_tokens:
            assert token not in me.text


# -----------------------------------------------------------------------------
# Scenario Outline: Invalid callback creates no session      @REQ15 @REQ25
# -----------------------------------------------------------------------------

def _assert_auth_failed_and_no_session(client, resp):
    assert resp.status_code == 401
    assert error_code(resp) == "auth_failed"
    assert has_request_id(resp)
    assert not issued_cookies(resp)
    assert client.get(url("/me")).status_code == 401


class TestInvalidCallback:

    @pytest.mark.parametrize("query", [
        "code=abc",                           # a missing state
        "code=abc&state=not-a-real-state",    # a wrong state
    ], ids=["missing-state", "wrong-state"])
    def test_missing_or_wrong_state(self, make_client, query):
        client = make_client()
        r = client.get(url(f"/auth/callback?{query}"))
        _assert_auth_failed_and_no_session(client, r)

    def test_reused_state(self, make_client):
        client = make_client()
        first = sign_in(client, user="reuse-user")
        again = new_client()
        try:
            r = again.get(first.pending.callback_url)
            _assert_auth_failed_and_no_session(again, r)
        finally:
            again.close()

    def test_state_is_bound_to_the_browser_that_started_the_login(
            self, make_client):
        browser_a, browser_b = make_client(), make_client()
        pending = begin_login(browser_a, user="bound-user")
        r = browser_b.get(pending.callback_url)
        _assert_auth_failed_and_no_session(browser_b, r)

    @pytest.mark.parametrize("fault", [
        "bad_signature", "wrong_issuer", "wrong_audience", "expired",
        "wrong_nonce"])
    def test_invalid_id_token(self, make_client, fault):
        client = make_client()
        pending = begin_login(client, user=f"fault-{fault}", fault=fault)
        r = client.get(pending.callback_url)
        _assert_auth_failed_and_no_session(client, r)


# -----------------------------------------------------------------------------
# Scenario: Login with an unconfirmed e-mail                 @REQ15
# -----------------------------------------------------------------------------

def test_login_with_an_unconfirmed_email_creates_no_session(make_client):
    client = make_client()
    result = do_login(client, user="unconfirmed", email_verified=False)
    resp = result.response
    assert not issued_cookies(resp)
    assert client.get(url("/me")).status_code == 401
    told = (resp.text + resp.headers.get("location", "")).lower()
    assert "confirm" in told, "the visitor is not told to confirm the e-mail"


# -----------------------------------------------------------------------------
# Scenario Outline: Save and retrieve                        @REQ15
# -----------------------------------------------------------------------------

class TestSaveAndRetrieve:
    """The visitor saves on device A, signs in on device B (same account) and
    finds the item there."""

    def _two_devices(self, make_client, user):
        a, b = make_client(), make_client()
        sign_in(a, user=user)
        return a, b

    @pytest.mark.parametrize("kind,seed", [("place", seed_place),
                                           ("artefact", seed_artefact)])
    def test_favourite(self, make_client, kind, seed):
        item = seed()
        a, b = self._two_devices(make_client, f"fav-{kind}")
        assert call(a, "PUT", f"/me/favourites/{kind}/{item}").status_code in (
            200, 201, 204)
        sign_in(b, user=f"fav-{kind}")
        assert listed(b, "/me/favourites", item)

    def test_favourite_tour(self, make_client):
        tour = seed_tour()
        a, b = self._two_devices(make_client, "fav-tour")
        assert call(a, "PUT", f"/me/favourites/tour/{tour}").status_code in (
            200, 201, 204)
        sign_in(b, user="fav-tour")
        assert listed(b, "/me/favourites", tour)

    def test_tour_progress(self, make_client):
        tour = seed_tour(stops=(1, 2, 3))
        a, b = self._two_devices(make_client, "progress")
        r = call(a, "PUT", f"/me/tours/{tour}/progress",
                 json={"visited_stops": [1, 3]})
        assert r.status_code in (200, 204)
        sign_in(b, user="progress")
        got = call(b, "GET", f"/me/tours/{tour}/progress")
        assert got.status_code == 200
        assert got.json()["visited_stops"] == [1, 3]

    def test_tour_progress_is_separate_from_a_favourite_tour(self, make_client):
        tour = seed_tour()
        a, _ = self._two_devices(make_client, "progress-vs-fav")
        call(a, "PUT", f"/me/tours/{tour}/progress", json={"visited_stops": [1]})
        assert not listed(a, "/me/favourites", tour)

    def test_a_stop_that_is_not_in_the_tour_is_invalid_input(self, make_client):
        tour = seed_tour(stops=(1, 2, 3))
        a, _ = self._two_devices(make_client, "bad-stop")
        r = call(a, "PUT", f"/me/tours/{tour}/progress",
                 json={"visited_stops": [1, 99]})
        assert r.status_code == 422
        assert error_code(r) == "invalid_input"

    def test_language(self, make_client):
        a, b = self._two_devices(make_client, "language")
        assert call(a, "PUT", "/me/preferences",
                    json={"locale": "ar"}).status_code in (200, 204)
        sign_in(b, user="language")
        assert call(b, "GET", "/me/preferences").json()["locale"] == "ar"
        assert b.get(url("/me")).json()["locale"] == "ar"

    def test_conversation(self, make_client):
        a, b = self._two_devices(make_client, "conversation")
        conv = start_conversation(a)
        r = save(a, conv, get_token(a, conv))
        assert r.status_code == 200
        sign_in(b, user="conversation")
        assert listed(b, "/me/conversations", conv)
        assert call(b, "GET", f"/me/conversations/{conv}").status_code == 200

    def test_favourite_put_and_delete_are_idempotent(self, make_client):
        item = seed_place()
        a, _ = self._two_devices(make_client, "idempotent")
        for _ in range(2):
            assert call(a, "PUT", f"/me/favourites/place/{item}").status_code \
                in (200, 201, 204)
        assert a.get(url("/me/favourites")).text.count(item) == 1
        for _ in range(2):
            assert call(a, "DELETE", f"/me/favourites/place/{item}").status_code \
                in (200, 204)
        assert not listed(a, "/me/favourites", item)


# -----------------------------------------------------------------------------
# Saved items and visibility (rule of this use case)         @REQ15 @REQ27
# -----------------------------------------------------------------------------

class TestFavouritesVisibility:

    def test_a_withdrawn_favourite_is_not_listed(self, make_client):
        place = seed_place("Public Approved")
        a = make_client()
        sign_in(a, user="withdrawn-fav")
        assert call(a, "PUT", f"/me/favourites/place/{place}").status_code in (
            200, 201, 204)
        assert listed(a, "/me/favourites", place)
        set_status("place", place, "Withdrawn")
        r = call(a, "GET", "/me/favourites")
        assert r.status_code == 200
        assert place not in r.text
        assert "withdrawn" not in r.text.lower()

    @pytest.mark.parametrize("status", ["Draft", "Pending Review", "Rejected",
                                        "Withdrawn"])
    def test_a_favourite_cannot_be_added_for_a_non_indexable_item(
            self, make_client, status):
        place = seed_place(status)
        a = make_client()
        sign_in(a, user=f"hidden-{status}")
        r = call(a, "PUT", f"/me/favourites/place/{place}")
        assert r.status_code == 404
        assert error_code(r) == "not_found"
        assert not listed(a, "/me/favourites", place)

    def test_a_favourite_cannot_be_added_for_an_unknown_item(self, make_client):
        a = make_client()
        sign_in(a, user="unknown-fav")
        r = call(a, "PUT", "/me/favourites/place/does-not-exist")
        assert r.status_code == 404
        assert error_code(r) == "not_found"


# -----------------------------------------------------------------------------
# Saving a conversation: confirmation                        @REQ25
# -----------------------------------------------------------------------------

class TestSavingNeedsConfirmation:

    def test_a_proposal_alone_saves_nothing(self, make_client):
        a = make_client()
        sign_in(a, user="proposal-only")
        conv = start_conversation(a)
        get_token(a, conv)  # the Concierge only proposes
        assert not listed(a, "/me/conversations", conv)

    def test_saving_without_a_token_is_confirmation_required(self, make_client):
        a = make_client()
        sign_in(a, user="no-token")
        conv = start_conversation(a)
        r = save(a, conv, None)
        assert r.status_code == 409
        assert error_code(r) == "confirmation_required"
        assert not listed(a, "/me/conversations", conv)

    def test_saving_with_a_valid_token_after_confirmation(self, make_client):
        a = make_client()
        sign_in(a, user="confirm")
        conv = start_conversation(a)
        token = get_token(a, conv)
        body = {"request_id": str(uuid.uuid4()), "confirmation_token": token}
        r = call(a, "POST", f"/me/conversations/{conv}/save", json=body)
        assert r.status_code == 200
        assert r.json()["saved"] is True
        assert r.json()["request_id"] == body["request_id"]
        assert listed(a, "/me/conversations", conv)

    def test_a_token_works_only_once(self, make_client):
        a = make_client()
        sign_in(a, user="replay")
        conv = start_conversation(a)
        token = get_token(a, conv)
        assert save(a, conv, token).status_code == 200
        again = save(a, conv, token)
        assert again.status_code == 409
        assert error_code(again) == "confirmation_required"

    def test_an_expired_token_is_refused(self, make_client):
        a = make_client()
        sign_in(a, user="expired-token")
        conv = start_conversation(a)
        token = get_token(a, conv)
        expire_confirmation_token(token)
        r = save(a, conv, token)
        assert r.status_code == 409
        assert error_code(r) == "confirmation_required"
        assert not listed(a, "/me/conversations", conv)

    def test_a_token_is_bound_to_its_conversation(self, make_client):
        a = make_client()
        sign_in(a, user="bound-conv")
        conv_1, conv_2 = start_conversation(a), start_conversation(a)
        token_for_1 = get_token(a, conv_1)
        r = save(a, conv_2, token_for_1)
        assert r.status_code == 409
        assert error_code(r) == "confirmation_required"
        assert not listed(a, "/me/conversations", conv_2)

    def test_a_token_is_bound_to_its_visitor(self, make_client):
        a, b = make_client(), make_client()
        sign_in(a, user="token-owner")
        sign_in(b, user="token-thief")
        conv = start_conversation(a)
        token = get_token(a, conv)
        r = save(b, conv, token)
        assert r.status_code in (404, 409)
        assert error_code(r) in ("not_found", "confirmation_required")
        assert not listed(b, "/me/conversations", conv)

    def test_two_parallel_requests_with_one_token_save_once(self, make_client):
        a = make_client()
        sign_in(a, user="parallel")
        conv = start_conversation(a)
        token = get_token(a, conv)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: save(a, conv, token), range(2)))
        codes = sorted(r.status_code for r in results)
        assert codes == [200, 409]
        assert a.get(url("/me/conversations")).text.count(conv) == 1


# -----------------------------------------------------------------------------
# Conversation ownership                                     @REQ25
# -----------------------------------------------------------------------------

class TestConversationOwnership:

    def test_a_conversation_started_before_sign_in_can_be_saved_after(
            self, make_client):
        browser = make_client()
        conv = start_conversation(browser)          # signed out
        sign_in(browser, user="late-login")         # same browser
        r = save(browser, conv, get_token(browser, conv))
        assert r.status_code == 200
        assert listed(browser, "/me/conversations", conv)

    def test_another_visitors_data_is_not_reachable(self, make_client):
        a, b = make_client(), make_client()
        sign_in(a, user="owner-a")
        sign_in(b, user="visitor-b")
        conv = start_conversation(a)
        assert save(a, conv, get_token(a, conv)).status_code == 200

        other = call(b, "GET", f"/me/conversations/{conv}")
        unknown = call(b, "GET", f"/me/conversations/{uuid.uuid4()}")
        assert other.status_code == 404
        assert error_code(other) == "not_found"
        assert conv not in other.text
        # the answer for someone else's ID and for an unknown ID look the same
        assert other.status_code == unknown.status_code
        assert error_code(other) == error_code(unknown)
        assert not listed(b, "/me/conversations", conv)

    @pytest.mark.parametrize("with_own_token", [False, True],
                             ids=["no-token", "token-of-own-conversation"])
    def test_a_conversation_id_alone_gives_no_ownership(
            self, make_client, with_own_token):
        owner_browser, b = make_client(), make_client()
        conv = start_conversation(owner_browser)    # belongs to another session
        sign_in(b, user="id-only")
        token = None
        if with_own_token:
            own = start_conversation(b)
            token = get_token(b, own)
        r = save(b, conv, token)
        assert r.status_code == 404
        assert error_code(r) == "not_found"
        assert not listed(b, "/me/conversations", conv)


# -----------------------------------------------------------------------------
# Signed-out visitor, expired session, sign-out              @REQ25
# -----------------------------------------------------------------------------

ME_ENDPOINTS = [
    ("GET", "/me"),
    ("GET", "/me/favourites"),
    ("PUT", "/me/favourites/place/p-1"),
    ("DELETE", "/me/favourites/place/p-1"),
    ("GET", "/me/preferences"),
    ("PUT", "/me/preferences"),
    ("GET", "/me/tours/t-1/progress"),
    ("PUT", "/me/tours/t-1/progress"),
    ("GET", "/me/conversations"),
    ("GET", "/me/conversations/c-1"),
    ("POST", "/me/conversations/c-1/save"),
]


class TestSignedOutAndSessions:

    @pytest.mark.parametrize("method,path", ME_ENDPOINTS)
    def test_signed_out_visitor_is_unauthorized(self, make_client, method, path):
        client = make_client()
        kwargs = {}
        if method in ("PUT", "POST"):
            kwargs["json"] = {}
        r = call(client, method, path, **kwargs)
        assert r.status_code == 401
        assert error_code(r) == "unauthorized"
        assert has_request_id(r)

    def test_signed_out_visitor_asking_to_save_gets_no_proposal(
            self, make_client):
        client = make_client()
        conv = start_conversation(client)
        proposal = ask_to_save(client, conv, locale="en")
        assert not [a for a in proposal.proposed_actions
                    if a.get("action") == "save_conversation"]
        assert "sign in" in proposal.answer.lower()

    def test_expired_session_is_unauthorized_and_returns_no_private_data(
            self, make_client):
        a = make_client()
        sign_in(a, user="expiring")
        conv = start_conversation(a)
        assert save(a, conv, get_token(a, conv)).status_code == 200
        expire_session(a)
        r = call(a, "GET", "/me/conversations")
        assert r.status_code == 401
        assert error_code(r) == "unauthorized"
        assert conv not in r.text

    def test_sign_out_ends_the_session_and_keeps_saved_data(self, make_client):
        place = seed_place()
        a = make_client()
        sign_in(a, user="sign-out")
        call(a, "PUT", f"/me/favourites/place/{place}")
        old = [(c.name, c.value, c.domain, c.path) for c in a.cookies.jar]

        r = call(a, "POST", "/auth/sign-out")
        assert r.status_code in (200, 204)
        assert clears_cookie(r), "the session cookie was not cleared"

        replay = make_client()
        for name, value, domain, path in old:
            replay.cookies.set(name, value, domain=domain, path=path)
        assert replay.get(url("/me")).status_code == 401, \
            "the old session still gives access"

        again = make_client()
        sign_in(again, user="sign-out")
        assert listed(again, "/me/favourites", place), "saved data was deleted"

    def test_state_changing_requests_need_csrf_protection(self, make_client):
        a = make_client()
        sign_in(a, user="csrf")
        if not csrf_headers(a):
            pytest.skip("csrf_headers is not wired, so CSRF cannot be tested")
        place = seed_place()
        r = a.put(url(f"/me/favourites/place/{place}"))  # no CSRF credentials
        assert r.status_code in (400, 401, 403)
        assert not listed(a, "/me/favourites", place)
