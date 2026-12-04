"""API /me router for UC-11 (favourites, tour progress, preferences, conversations)."""
from __future__ import annotations

import json
import secrets
from typing import Any, Optional
from uuid import uuid4

from fastapi import APIRouter, Cookie, Header, Request
from fastapi.responses import JSONResponse

from app.api.auth import BROWSER_COOKIE, SESSION_COOKIE
from app.uc11_store import (
    add_favourite,
    consume_confirmation_and_save,
    create_confirmation_token,
    create_conversation,
    expire_confirmation_token_in_db,
    expire_session_in_db,
    get_item,
    get_saved_conversation,
    get_session,
    get_tour_progress,
    list_favourites,
    list_saved_conversations,
    remove_favourite,
    seed_item,
    set_item_status,
    set_locale,
    set_tour_progress,
)

router = APIRouter(tags=["me"])
me_test_router = APIRouter(tags=["me-test"])


def _err(status_code: int, code: str, message: str, request_id: Optional[str] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "contract_version": "1.0",
            "request_id": request_id or str(uuid4()),
            "error": {"code": code, "message": message},
        },
    )


def _require_session(
    gem_session: Optional[str],
    x_csrf_token: Optional[str] = None,
    require_csrf: bool = False,
) -> tuple[Optional[dict[str, Any]], Optional[JSONResponse]]:
    sess = get_session(gem_session)
    if not sess:
        return None, _err(401, "unauthorized", "Authentication required.")
    if require_csrf and (not x_csrf_token or x_csrf_token != sess["csrf_token"]):
        return None, _err(403, "csrf_failed", "Invalid or missing CSRF token.")
    return sess, None


@router.get("/api/v1/me")
async def get_me(gem_session: Optional[str] = Cookie(default=None)) -> Any:
    sess, err = _require_session(gem_session)
    if err:
        return err
    return {
        "display_name": sess["display_name"],
        "locale": sess["locale"],
        "request_id": str(uuid4()),
    }


@router.get("/api/v1/me/favourites")
async def get_favourites(gem_session: Optional[str] = Cookie(default=None)) -> Any:
    sess, err = _require_session(gem_session)
    if err:
        return err
    return {"items": list_favourites(sess["account_id"]), "request_id": str(uuid4())}


@router.put("/api/v1/me/favourites/{kind}/{item_id}")
async def put_favourite(
    kind: str,
    item_id: str,
    gem_session: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> Any:
    sess, err = _require_session(gem_session, x_csrf_token, require_csrf=True)
    if err:
        return err
    item = get_item(kind, item_id)
    if not item or item["status"] != "Public Approved":
        return _err(404, "not_found", "Item not found.")
    add_favourite(sess["account_id"], kind, item_id)
    return {"saved": True, "request_id": str(uuid4())}


@router.delete("/api/v1/me/favourites/{kind}/{item_id}")
async def delete_favourite(
    kind: str,
    item_id: str,
    gem_session: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> Any:
    sess, err = _require_session(gem_session, x_csrf_token, require_csrf=True)
    if err:
        return err
    remove_favourite(sess["account_id"], kind, item_id)
    return {"deleted": True, "request_id": str(uuid4())}


@router.get("/api/v1/me/preferences")
async def get_preferences(gem_session: Optional[str] = Cookie(default=None)) -> Any:
    sess, err = _require_session(gem_session)
    if err:
        return err
    return {"locale": sess["locale"], "request_id": str(uuid4())}


@router.put("/api/v1/me/preferences")
async def put_preferences(
    payload: dict[str, Any],
    gem_session: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> Any:
    sess, err = _require_session(gem_session, x_csrf_token, require_csrf=True)
    if err:
        return err
    locale = payload.get("locale")
    if locale not in ("en", "ar"):
        return _err(422, "invalid_input", "Unsupported locale.")
    set_locale(sess["account_id"], locale)
    return {"locale": locale, "request_id": str(uuid4())}


@router.get("/api/v1/me/tours/{tour_id}/progress")
async def get_me_tour_progress(
    tour_id: str,
    gem_session: Optional[str] = Cookie(default=None),
) -> Any:
    sess, err = _require_session(gem_session)
    if err:
        return err
    return {"tour_id": tour_id, "visited_stops": get_tour_progress(sess["account_id"], tour_id)}


@router.put("/api/v1/me/tours/{tour_id}/progress")
async def put_me_tour_progress(
    tour_id: str,
    payload: dict[str, Any],
    gem_session: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> Any:
    sess, err = _require_session(gem_session, x_csrf_token, require_csrf=True)
    if err:
        return err
    tour = get_item("tour", tour_id)
    if not tour:
        return _err(404, "not_found", "Tour not found.")
    valid_stops = set(json.loads(tour["stops_json"]))
    visited = payload.get("visited_stops", [])
    if not isinstance(visited, list) or any(s not in valid_stops for s in visited):
        return _err(422, "invalid_input", "Invalid stop in visited_stops.")
    set_tour_progress(sess["account_id"], tour_id, visited)
    return {"tour_id": tour_id, "visited_stops": visited}


@router.get("/api/v1/me/conversations")
async def get_conversations(gem_session: Optional[str] = Cookie(default=None)) -> Any:
    sess, err = _require_session(gem_session)
    if err:
        return err
    return {"conversations": list_saved_conversations(sess["account_id"]), "request_id": str(uuid4())}


@router.get("/api/v1/me/conversations/{conv_id}")
async def get_conversation(
    conv_id: str,
    gem_session: Optional[str] = Cookie(default=None),
) -> Any:
    sess, err = _require_session(gem_session)
    if err:
        return err
    found = get_saved_conversation(sess["account_id"], conv_id)
    if not found:
        return _err(404, "not_found", "Conversation not found.")
    return {"conversation_id": found, "request_id": str(uuid4())}


@router.post("/api/v1/me/conversations/{conv_id}/save")
async def save_conversation(
    conv_id: str,
    payload: dict[str, Any],
    gem_session: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None),
) -> Any:
    sess, err = _require_session(gem_session, x_csrf_token, require_csrf=True)
    if err:
        return err
    req_id = str(payload.get("request_id") or uuid4())
    outcome = consume_confirmation_and_save(conv_id, sess["account_id"], payload.get("confirmation_token"))
    if outcome == "not_found":
        return _err(404, "not_found", "Conversation not found.", request_id=req_id)
    if outcome == "confirmation_required":
        return _err(409, "confirmation_required", "Valid confirmation token required.", request_id=req_id)
    return {"saved": True, "conversation_id": conv_id, "request_id": req_id}


# --- UC-11 Test-Adapter Endpoints ---


@me_test_router.post("/api/v1/uc11/test-admin/seed")
async def test_seed_item(payload: dict[str, Any]) -> dict[str, str]:
    item_id = str(payload.get("item_id") or uuid4())
    seed_item(str(payload["kind"]), item_id, str(payload.get("status", "Public Approved")), payload.get("stops"))
    return {"item_id": item_id}


@me_test_router.post("/api/v1/uc11/test-admin/status")
async def test_set_status(payload: dict[str, Any]) -> dict[str, bool]:
    set_item_status(str(payload["kind"]), str(payload["item_id"]), str(payload["status"]))
    return {"ok": True}


@me_test_router.post("/api/v1/uc11/test-admin/conversations/start")
async def test_start_conversation(
    gem_session: Optional[str] = Cookie(default=None),
    gem_browser: Optional[str] = Cookie(default=None),
) -> JSONResponse:
    sess = get_session(gem_session)
    browser_token = gem_browser or secrets.token_urlsafe(24)
    conv_id = create_conversation(browser_token, sess["account_id"] if sess else None)
    resp = JSONResponse(status_code=200, content={"conversation_id": conv_id})
    if not gem_browser:
        resp.set_cookie(BROWSER_COOKIE, browser_token, httponly=True, secure=True, samesite="lax")
    return resp


@me_test_router.post("/api/v1/uc11/test-admin/conversations/ask-to-save")
async def test_ask_to_save(
    payload: dict[str, Any],
    gem_session: Optional[str] = Cookie(default=None),
) -> dict[str, Any]:
    sess = get_session(gem_session)
    if not sess:
        return {"proposed_actions": [], "answer": "Please sign in first to save your conversation."}
    conv_id = str(payload["conversation_id"])
    token = create_confirmation_token(conv_id, sess["account_id"])
    if not token:
        return {"proposed_actions": [], "answer": "Conversation not found."}
    return {
        "proposed_actions": [
            {
                "action": "save_conversation",
                "requires_confirmation": True,
                "conversation_id": conv_id,
                "confirmation_token": token,
            }
        ],
        "answer": "Would you like me to save this conversation?",
    }


@me_test_router.post("/api/v1/uc11/test-admin/expire-session")
async def test_expire_session(gem_session: Optional[str] = Cookie(default=None)) -> dict[str, bool]:
    if gem_session:
        expire_session_in_db(gem_session)
    return {"ok": True}


@me_test_router.post("/api/v1/uc11/test-admin/expire-token")
async def test_expire_token(payload: dict[str, Any]) -> dict[str, bool]:
    expire_confirmation_token_in_db(str(payload["token"]))
    return {"ok": True}
