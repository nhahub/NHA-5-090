"""UC-11 persistent store, OIDC/PKCE test stub, session, CSRF, and confirmation tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

_DB_PATH = Path(os.environ.get("UC11_DB_PATH", str(Path(__file__).resolve().parent.parent / ".uc11_state.db")))
_LOCK = threading.Lock()
_OIDC_ISSUER = os.environ.get("UC11_OIDC_ISSUER", "https://stub-idp.local")
_OIDC_AUDIENCE = os.environ.get("UC11_OIDC_AUDIENCE", "gem-visitor-app")


def _get_oidc_secret() -> str:
    secret = os.environ.get("UC11_OIDC_STUB_SECRET")
    if not secret:
        raise RuntimeError("UC11_OIDC_STUB_SECRET must be set explicitly in test mode")
    return secret


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _LOCK, _conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS login_states (
                state TEXT PRIMARY KEY,
                nonce TEXT NOT NULL,
                browser_token TEXT NOT NULL,
                return_to TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS auth_codes (
                code TEXT PRIMARY KEY,
                id_token TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                csrf_token TEXT NOT NULL,
                expires_at REAL NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS accounts (
                account_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                locale TEXT NOT NULL DEFAULT 'en'
            );
            CREATE TABLE IF NOT EXISTS items (
                kind TEXT NOT NULL,
                item_id TEXT NOT NULL,
                status TEXT NOT NULL,
                stops_json TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY (kind, item_id)
            );
            CREATE TABLE IF NOT EXISTS favourites (
                account_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                item_id TEXT NOT NULL,
                PRIMARY KEY (account_id, kind, item_id)
            );
            CREATE TABLE IF NOT EXISTS tour_progress (
                account_id TEXT NOT NULL,
                tour_id TEXT NOT NULL,
                visited_stops_json TEXT NOT NULL,
                PRIMARY KEY (account_id, tour_id)
            );
            CREATE TABLE IF NOT EXISTS conversations (
                conv_id TEXT PRIMARY KEY,
                browser_token TEXT,
                account_id TEXT,
                saved INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS confirmation_tokens (
                token TEXT PRIMARY KEY,
                conv_id TEXT NOT NULL,
                account_id TEXT NOT NULL,
                expires_at REAL NOT NULL,
                used INTEGER NOT NULL DEFAULT 0
            );
            """
        )


init_db()


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def sign_id_token(claims: dict[str, Any], secret: Optional[str] = None) -> str:
    signing_secret = secret if secret is not None else _get_oidc_secret()
    header = _b64u(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64u(json.dumps(claims).encode("utf-8"))
    sig = hmac.new(signing_secret.encode("utf-8"), f"{header}.{payload}".encode("ascii"), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64u(sig)}"


def verify_id_token(token: str, expected_nonce: str) -> Optional[dict[str, Any]]:
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
    except ValueError:
        return None
    expected_sig = hmac.new(
        _get_oidc_secret().encode("utf-8"),
        f"{header_b64}.{payload_b64}".encode("ascii"),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(_b64u(expected_sig), sig_b64):
        return None
    try:
        claims = json.loads(_b64u_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None
    if claims.get("iss") != _OIDC_ISSUER:
        return None
    if claims.get("aud") != _OIDC_AUDIENCE:
        return None
    if float(claims.get("exp", 0)) < time.time():
        return None
    if claims.get("nonce") != expected_nonce:
        return None
    return claims


def create_login_state(browser_token: str, return_to: str) -> tuple[str, str, str]:
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    code_challenge = _b64u(hashlib.sha256(secrets.token_bytes(32)).digest())
    with _LOCK, _conn() as conn:
        conn.execute(
            "INSERT INTO login_states (state, nonce, browser_token, return_to, used, created_at) VALUES (?, ?, ?, ?, 0, ?)",
            (state, nonce, browser_token, return_to, time.time()),
        )
    return state, nonce, code_challenge


def consume_login_state(state: str, browser_token: Optional[str]) -> Optional[dict[str, str]]:
    if not state or not browser_token:
        return None
    with _LOCK, _conn() as conn:
        row = conn.execute(
            "SELECT state, nonce, browser_token, return_to, used FROM login_states WHERE state = ?",
            (state,),
        ).fetchone()
        if not row or row["used"] != 0 or row["browser_token"] != browser_token:
            return None
        conn.execute("UPDATE login_states SET used = 1 WHERE state = ?", (state,))
        return {"nonce": row["nonce"], "return_to": row["return_to"]}


def issue_auth_code(state: str, user: str, email_verified: bool, fault: Optional[str]) -> tuple[str, str]:
    with _LOCK, _conn() as conn:
        row = conn.execute("SELECT nonce FROM login_states WHERE state = ?", (state,)).fetchone()
        nonce = row["nonce"] if row else "missing"
    now = time.time()
    claims: dict[str, Any] = {
        "iss": _OIDC_ISSUER if fault != "wrong_issuer" else "https://evil-idp.local",
        "sub": user,
        "aud": _OIDC_AUDIENCE if fault != "wrong_audience" else "wrong-client",
        "exp": now + 300 if fault != "expired" else now - 60,
        "nonce": nonce if fault != "wrong_nonce" else "wrong-nonce",
        "email_verified": email_verified,
        "name": f"Visitor {user}",
    }
    secret = _get_oidc_secret() if fault != "bad_signature" else "wrong-secret"
    id_token = sign_id_token(claims, secret=secret)
    code = secrets.token_urlsafe(24)
    with _LOCK, _conn() as conn:
        conn.execute("INSERT INTO auth_codes (code, id_token, used) VALUES (?, ?, 0)", (code, id_token))
    return code, id_token


def exchange_auth_code(code: str) -> Optional[str]:
    if not code:
        return None
    with _LOCK, _conn() as conn:
        row = conn.execute("SELECT id_token, used FROM auth_codes WHERE code = ?", (code,)).fetchone()
        if not row or row["used"] != 0:
            return None
        conn.execute("UPDATE auth_codes SET used = 1 WHERE code = ?", (code,))
        return str(row["id_token"])


def create_session(account_id: str, display_name: str, browser_token: Optional[str]) -> tuple[str, str]:
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    expires_at = time.time() + 3600
    with _LOCK, _conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO accounts (account_id, display_name, locale) VALUES (?, ?, 'en')",
            (account_id, display_name),
        )
        conn.execute(
            "INSERT INTO sessions (session_id, account_id, display_name, csrf_token, expires_at, revoked) VALUES (?, ?, ?, ?, ?, 0)",
            (session_id, account_id, display_name, csrf_token, expires_at),
        )
        if browser_token:
            conn.execute(
                "UPDATE conversations SET account_id = ? WHERE browser_token = ? AND account_id IS NULL",
                (account_id, browser_token),
            )
    return session_id, csrf_token


def get_session(session_id: Optional[str]) -> Optional[dict[str, Any]]:
    if not session_id:
        return None
    with _LOCK, _conn() as conn:
        row = conn.execute(
            """
            SELECT s.session_id, s.account_id, s.display_name, s.csrf_token, s.expires_at, s.revoked, a.locale
            FROM sessions s
            JOIN accounts a ON a.account_id = s.account_id
            WHERE s.session_id = ?
            """,
            (session_id,),
        ).fetchone()
        if not row or row["revoked"] != 0 or float(row["expires_at"]) < time.time():
            return None
        return dict(row)


def revoke_session(session_id: Optional[str]) -> None:
    if not session_id:
        return
    with _LOCK, _conn() as conn:
        conn.execute("UPDATE sessions SET revoked = 1 WHERE session_id = ?", (session_id,))


def expire_session_in_db(session_id: str) -> None:
    with _LOCK, _conn() as conn:
        conn.execute("UPDATE sessions SET expires_at = ? WHERE session_id = ?", (time.time() - 10, session_id))


def seed_item(kind: str, item_id: str, status: str, stops: list[int] | None = None) -> None:
    with _LOCK, _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO items (kind, item_id, status, stops_json) VALUES (?, ?, ?, ?)",
            (kind, item_id, status, json.dumps(stops or [])),
        )


def set_item_status(kind: str, item_id: str, status: str) -> None:
    with _LOCK, _conn() as conn:
        conn.execute("UPDATE items SET status = ? WHERE kind = ? AND item_id = ?", (status, kind, item_id))


def get_item(kind: str, item_id: str) -> Optional[dict[str, Any]]:
    with _LOCK, _conn() as conn:
        row = conn.execute(
            "SELECT kind, item_id, status, stops_json FROM items WHERE kind = ? AND item_id = ?",
            (kind, item_id),
        ).fetchone()
        return dict(row) if row else None


def add_favourite(account_id: str, kind: str, item_id: str) -> None:
    with _LOCK, _conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO favourites (account_id, kind, item_id) VALUES (?, ?, ?)",
            (account_id, kind, item_id),
        )


def remove_favourite(account_id: str, kind: str, item_id: str) -> None:
    with _LOCK, _conn() as conn:
        conn.execute(
            "DELETE FROM favourites WHERE account_id = ? AND kind = ? AND item_id = ?",
            (account_id, kind, item_id),
        )


def list_favourites(account_id: str) -> list[dict[str, str]]:
    with _LOCK, _conn() as conn:
        rows = conn.execute(
            """
            SELECT f.kind, f.item_id
            FROM favourites f
            JOIN items i ON i.kind = f.kind AND i.item_id = f.item_id
            WHERE f.account_id = ? AND i.status = 'Public Approved'
            """,
            (account_id,),
        ).fetchall()
        return [{"kind": r["kind"], "item_id": r["item_id"]} for r in rows]


def set_tour_progress(account_id: str, tour_id: str, visited_stops: list[int]) -> None:
    with _LOCK, _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO tour_progress (account_id, tour_id, visited_stops_json) VALUES (?, ?, ?)",
            (account_id, tour_id, json.dumps(visited_stops)),
        )


def get_tour_progress(account_id: str, tour_id: str) -> list[int]:
    with _LOCK, _conn() as conn:
        row = conn.execute(
            "SELECT visited_stops_json FROM tour_progress WHERE account_id = ? AND tour_id = ?",
            (account_id, tour_id),
        ).fetchone()
        return json.loads(row["visited_stops_json"]) if row else []


def set_locale(account_id: str, locale: str) -> None:
    with _LOCK, _conn() as conn:
        conn.execute("UPDATE accounts SET locale = ? WHERE account_id = ?", (locale, account_id))


def create_conversation(browser_token: Optional[str], account_id: Optional[str]) -> str:
    conv_id = str(uuid4())
    with _LOCK, _conn() as conn:
        conn.execute(
            "INSERT INTO conversations (conv_id, browser_token, account_id, saved) VALUES (?, ?, ?, 0)",
            (conv_id, browser_token, account_id),
        )
    return conv_id


def create_confirmation_token(conv_id: str, account_id: str) -> Optional[str]:
    with _LOCK, _conn() as conn:
        row = conn.execute("SELECT account_id FROM conversations WHERE conv_id = ?", (conv_id,)).fetchone()
        if not row or row["account_id"] != account_id:
            return None
        token = secrets.token_urlsafe(24)
        conn.execute(
            "INSERT INTO confirmation_tokens (token, conv_id, account_id, expires_at, used) VALUES (?, ?, ?, ?, 0)",
            (token, conv_id, account_id, time.time() + 300),
        )
        return token


def expire_confirmation_token_in_db(token: str) -> None:
    with _LOCK, _conn() as conn:
        conn.execute("UPDATE confirmation_tokens SET expires_at = ? WHERE token = ?", (time.time() - 10, token))


def consume_confirmation_and_save(conv_id: str, account_id: str, token: Optional[str]) -> str:
    """Atomically validate ownership + confirmation token and save conversation."""
    with _LOCK, _conn() as conn:
        conv = conn.execute("SELECT account_id FROM conversations WHERE conv_id = ?", (conv_id,)).fetchone()
        if not conv or conv["account_id"] != account_id:
            return "not_found"
        if not token:
            return "confirmation_required"
        tok = conn.execute(
            "SELECT conv_id, account_id, expires_at, used FROM confirmation_tokens WHERE token = ?",
            (token,),
        ).fetchone()
        if (
            not tok
            or tok["used"] != 0
            or tok["conv_id"] != conv_id
            or tok["account_id"] != account_id
            or float(tok["expires_at"]) < time.time()
        ):
            return "confirmation_required"
        conn.execute("UPDATE confirmation_tokens SET used = 1 WHERE token = ?", (token,))
        conn.execute("UPDATE conversations SET saved = 1 WHERE conv_id = ?", (conv_id,))
        return "ok"


def list_saved_conversations(account_id: str) -> list[str]:
    with _LOCK, _conn() as conn:
        rows = conn.execute(
            "SELECT conv_id FROM conversations WHERE account_id = ? AND saved = 1",
            (account_id,),
        ).fetchall()
        return [str(r["conv_id"]) for r in rows]


def get_saved_conversation(account_id: str, conv_id: str) -> Optional[str]:
    with _LOCK, _conn() as conn:
        row = conn.execute(
            "SELECT conv_id FROM conversations WHERE conv_id = ? AND account_id = ? AND saved = 1",
            (conv_id, account_id),
        ).fetchone()
        return str(row["conv_id"]) if row else None
