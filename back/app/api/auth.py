"""API auth router for UC-11 (OIDC/PKCE test stub, session cookie, sign-out)."""
from __future__ import annotations

import secrets
from typing import Optional
from urllib.parse import urlencode
from uuid import uuid4

from fastapi import APIRouter, Cookie, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.uc11_store import (
    consume_login_state,
    create_login_state,
    create_session,
    exchange_auth_code,
    issue_auth_code,
    revoke_session,
    verify_id_token,
)

router = APIRouter(tags=["auth"])
auth_test_router = APIRouter(tags=["auth-test"])

SESSION_COOKIE = "gem_session"
BROWSER_COOKIE = "gem_browser"
CSRF_COOKIE = "gem_csrf"


def _auth_failed(message: str = "Authentication failed.") -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={
            "contract_version": "1.0",
            "request_id": str(uuid4()),
            "error": {"code": "auth_failed", "message": message},
        },
    )


@router.get("/auth/health")
async def auth_health() -> dict[str, str]:
    """Health endpoint placeholder for auth router."""
    return {"status": "ok", "router": "auth"}


@router.get("/api/v1/auth/login")
async def auth_login(
    request: Request,
    return_to: str = Query(default="/explore"),
    gem_browser: Optional[str] = Cookie(default=None),
) -> RedirectResponse:
    """Redirect browser to the hosted OIDC provider login page with PKCE."""
    browser_token = gem_browser or secrets.token_urlsafe(24)
    state, nonce, code_challenge = create_login_state(browser_token, return_to)
    base = str(request.base_url).rstrip("/")
    params = urlencode(
        {
            "response_type": "code",
            "client_id": "gem-visitor-app",
            "redirect_uri": f"{base}/api/v1/auth/callback",
            "scope": "openid profile email",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    resp = RedirectResponse(url=f"https://stub-idp.local/authorize?{params}", status_code=302)
    resp.set_cookie(BROWSER_COOKIE, browser_token, httponly=True, samesite="lax")
    return resp


@router.get("/api/v1/auth/callback", response_model=None)
async def auth_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    gem_browser: Optional[str] = Cookie(default=None),
) -> RedirectResponse | JSONResponse:
    """Validate OIDC callback, ID token, and create server-side session."""
    if not code or not state:
        return _auth_failed("Missing code or state.")
    state_info = consume_login_state(state, gem_browser)
    if not state_info:
        return _auth_failed("Invalid or reused state.")
    id_token = exchange_auth_code(code)
    if not id_token:
        return _auth_failed("Invalid authorization code.")
    claims = verify_id_token(id_token, expected_nonce=state_info["nonce"])
    if not claims:
        return _auth_failed("Invalid ID token.")
    if not claims.get("email_verified"):
        return JSONResponse(
            status_code=403,
            content={
                "contract_version": "1.0",
                "request_id": str(uuid4()),
                "error": {
                    "code": "email_not_verified",
                    "message": "Please confirm your e-mail address before signing in.",
                },
            },
        )
    account_id = f"{claims['iss']}|{claims['sub']}"
    session_id, csrf_token = create_session(account_id, str(claims.get("name", "Visitor")), gem_browser)
    resp = RedirectResponse(url=state_info["return_to"], status_code=302)
    resp.set_cookie(SESSION_COOKIE, session_id, httponly=True, secure=True, samesite="lax")
    resp.set_cookie(CSRF_COOKIE, csrf_token, httponly=False, secure=True, samesite="lax")
    return resp


@router.post("/api/v1/auth/sign-out")
async def auth_sign_out(
    gem_session: Optional[str] = Cookie(default=None),
) -> JSONResponse:
    """End the application session on the server and clear the session cookie."""
    revoke_session(gem_session)
    resp = JSONResponse(status_code=200, content={"signed_out": True, "request_id": str(uuid4())})
    resp.delete_cookie(SESSION_COOKIE)
    resp.delete_cookie(CSRF_COOKIE)
    return resp


@auth_test_router.post("/api/v1/auth/stub/issue")
async def auth_stub_issue(payload: dict) -> dict:
    """Test-only OIDC stub helper to issue an auth code for a given state."""
    code, id_token = issue_auth_code(
        state=str(payload["state"]),
        user=str(payload.get("user", "visitor-a")),
        email_verified=bool(payload.get("email_verified", True)),
        fault=payload.get("fault"),
    )
    return {"code": code, "id_token": id_token}
