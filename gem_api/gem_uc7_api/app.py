"""POST /api/v1/chat (Report Section 10.1 + 10.5) for UC-7 characters."""
import hashlib, os, threading, time, uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from . import core

CONTRACT_VERSION = "1.0"


@dataclass
class Settings:
    """Configuration values (Appendix A.5, D1/D2). Tests read these, never hard-code."""
    max_message_chars: int = 1000
    rate_limit_per_minute: int = 20
    idempotency_seconds: int = 600
    environment: str = "demo"
    dev_index_drafts: bool = field(default_factory=lambda: os.environ.get("GEM_DEV_INDEX_DRAFTS") == "1")


class ApiError(Exception):
    def __init__(self, status, code, message, request_id, retry_after=None):
        self.status, self.code, self.message, self.request_id, self.retry_after = status, code, message, request_id, retry_after


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")      # unknown fields (e.g. a client-sent "era") are ignored, never trusted
    request_id: uuid.UUID
    conversation_id: Optional[uuid.UUID] = None
    locale: str
    message: str
    character_id: Optional[str] = None


class RateLimiter:
    def __init__(self, limit, clock, window=60.0):
        self.limit, self.clock, self.window, self.hits, self.lock = limit, clock, window, {}, threading.Lock()

    def check(self, key):
        """Returns None if allowed, else seconds to wait."""
        now = self.clock()
        with self.lock:
            q = [t for t in self.hits.get(key, []) if now - t < self.window]
            if len(q) >= self.limit:
                self.hits[key] = q
                return max(1, int(self.window - (now - q[0])) + 1)
            q.append(now)
            self.hits[key] = q
        return None


class IdempotencyStore:
    def __init__(self, ttl, clock):
        self.ttl, self.clock, self.items, self.lock = ttl, clock, {}, threading.Lock()

    @staticmethod
    def fingerprint(req):
        return hashlib.sha256(f"{req.locale}|{req.character_id}|{req.message}".encode()).hexdigest()

    def begin(self, rid, fp):
        """('new'|'in_progress'|'done'|'reused', stored_response)"""
        now = self.clock()
        with self.lock:
            e = self.items.get(rid)
            if e and now - e["ts"] >= self.ttl:
                e = None
            if e is None:
                self.items[rid] = {"fp": fp, "state": "in_progress", "resp": None, "ts": now}
                return "new", None
            if e["fp"] != fp:
                return "reused", None
            return ("done", e["resp"]) if e["state"] == "done" else ("in_progress", None)

    def finish(self, rid, resp):
        with self.lock:
            self.items[rid].update(state="done", resp=resp)

    def abort(self, rid):
        with self.lock:
            self.items.pop(rid, None)


def create_app(settings: Optional[Settings] = None, records=None, sources=None, drafter=None,
               clock: Callable[[], float] = time.time, vstore=None) -> FastAPI:
    settings = settings or Settings()
    if records is None:
        records, sources = core.load_corpus()
    drafter = drafter or core.TemplateDrafter()
    limiter = RateLimiter(settings.rate_limit_per_minute, clock)
    store = IdempotencyStore(settings.idempotency_seconds, clock)
    app = FastAPI(title="GEM Concierge — UC-7 character chat", docs_url=None, redoc_url=None)

    def err(e: ApiError):
        body = {"request_id": e.request_id, "error": {"code": e.code, "message": e.message}}
        headers = {}
        if e.retry_after is not None:
            body["error"]["retry_after_seconds"] = e.retry_after
            headers["Retry-After"] = str(e.retry_after)
        return JSONResponse(body, status_code=e.status, headers=headers)

    async def safe_request_id(request: Request) -> str:
        try:
            return str(uuid.UUID((await request.json())["request_id"]))
        except Exception:
            return str(uuid.uuid4())

    async def rate_limit(request: Request):
        sid = request.headers.get("x-session-id")
        key = f"s:{sid}" if sid else f"ip:{request.client.host if request.client else 'unknown'}"
        wait = limiter.check(key)
        if wait is not None:
            raise ApiError(429, "rate_limited", "Too many requests. Try again later.", await safe_request_id(request), wait)

    @app.exception_handler(ApiError)
    async def _api_error(request, e):
        return err(e)

    @app.exception_handler(RequestValidationError)
    async def _validation(request, e):
        return err(ApiError(422, "invalid_input", "A field is missing, empty or not supported.", await safe_request_id(request)))

    @app.exception_handler(Exception)
    async def _internal(request, e):                  # no internal detail, no stack trace, no message text
        return err(ApiError(500, "internal_error", "Something went wrong. Please try again.", await safe_request_id(request)))

    @app.post("/api/v1/chat", dependencies=[Depends(rate_limit)])
    def chat(req: ChatRequest):
        rid = str(req.request_id)
        if req.locale not in ("ar", "en") or not req.message.strip():
            raise ApiError(422, "invalid_input", "A field is missing, empty or not supported.", rid)
        if len(req.message) > settings.max_message_chars:
            raise ApiError(422, "message_too_long", "The message is too long.", rid)
        if req.character_id not in core.CHARACTERS:
            raise ApiError(422, "invalid_input", "character_id must be khufu, ahmose-i or cleopatra-vii in this build.", rid)

        state, stored = store.begin(rid, store.fingerprint(req))
        if state == "reused":
            raise ApiError(422, "request_id_reused", "This request_id was already used with a different message.", rid)
        if state == "in_progress":
            raise ApiError(409, "duplicate_in_progress", "This request is still being processed.", rid)
        if state == "done":
            return stored                              # stored first response, no second LLM call

        try:
            guard, plan_status, text, citations = core.answer_character(
                req.message, req.character_id, req.locale, records, sources, drafter,
                settings.environment, settings.dev_index_drafts, vstore)
            c = core.CHARACTERS[req.character_id]       # era comes from stored config only
            resp = {"contract_version": CONTRACT_VERSION, "request_id": rid, "trace_id": str(uuid.uuid4()), "status": "ok",
                    "conversation_id": str(req.conversation_id) if req.conversation_id else None,
                    "answer": {"text": text, "locale": req.locale, "translation_status": "original"},
                    "character": {"id": c["id"], "label": c["label"], "era": core.era_for(c, req.locale)},
                    "citations": citations,
                    "guard": {"decision": guard["decision"], "reason_code": guard["reason_code"]},
                    "trace": {"plan": [{"specialist": "character_guide", "status": plan_status}]},
                    "proposed_actions": []}
        except BaseException:
            store.abort(rid)                            # a failed request can be retried
            raise
        store.finish(rid, resp)
        return resp

    return app
