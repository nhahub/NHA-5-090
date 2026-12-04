"""End-to-end API tests for UC-10 compound questions through POST /api/v1/chat."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.chat import get_concierge, get_idempotency_store, get_llm_client
from app.idempotency import InMemoryIdempotencyStore
from app.concierge import Concierge
from app.contracts.map_explorer import ApprovedPlace
from app.contracts.retrieval import EvidenceItem
from app.main import app
from app.retrieval import RetrievalEngine
from app.specialists.era_historian import EraHistorian
from app.specialists.map_explorer import MapExplorer


def _payload(request_id: str, message: str, locale: str = "en") -> dict:
    return {
        "request_id": request_id,
        "locale": locale,
        "message": message,
    }


def _build_real_concierge(
    evidence: tuple[EvidenceItem, ...] | None = None,
    places: tuple[ApprovedPlace, ...] | None = None,
) -> Concierge:
    ev = evidence if evidence is not None else (
        EvidenceItem(
            content_id="c-khufu",
            chunk_id="c-khufu-chunk",
            source_id="s-khufu",
            source_title="GEM Official Guide",
            source_url="https://gem.example/khufu",
            locale="en",
            excerpt="Khufu was a king of the Fourth Dynasty.",
            approval_status="public_approved",
            museum_scope="gem",
        ),
    )
    pl = places if places is not None else (
        ApprovedPlace(
            place_id="p-khufu",
            name="Khufu Gallery",
            locale="en",
            approval_status="public_approved",
            area_name="Main Building, Level 2",
            source_id="s-place",
            source_title="GEM Map",
            source_url="https://gem.example/map",
        ),
    )
    return Concierge(
        era_historian=EraHistorian(RetrievalEngine(ev)),
        map_explorer=MapExplorer(pl),
    )


def test_uc10_api_history_and_location_ok(client):
    app.dependency_overrides[get_concierge] = lambda: _build_real_concierge()
    try:
        resp = client.post(
            "/api/v1/chat",
            json=_payload("11111111-1111-4111-8111-111111111111", "Tell me about Khufu and where is Khufu Gallery?"),
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["completeness"] == "complete"
    assert body["guard"]["decision"] == "allow"
    assert "Khufu was a king of the Fourth Dynasty." in body["answer"]["text"]
    assert "Khufu Gallery is in the Main Building, Level 2." in body["answer"]["text"]
    assert len(body["citations"]) == 2
    assert "trace_id" in body


def test_uc10_api_one_specialist_not_found_returns_partial(client):
    app.dependency_overrides[get_concierge] = lambda: _build_real_concierge(places=())
    try:
        resp = client.post(
            "/api/v1/chat",
            json=_payload("22222222-2222-4222-8222-222222222222", "Tell me about Khufu and where is Unknown Hall?"),
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "partial"
    assert body["completeness"] == "partial"
    assert body["guard"]["decision"] == "qualify"
    assert "The location is not available." in body["answer"]["text"]
    assert len(body["citations"]) == 1


def test_uc10_api_no_usable_result_returns_qualify_without_llm(client):
    class FailIfCalledLLM:
        is_configured = True

        async def generate(self, prompt: str, system_prompt: str | None = None) -> dict[str, str]:
            raise AssertionError("LLM must not be called when no usable result remains")

    app.dependency_overrides[get_concierge] = lambda: _build_real_concierge(evidence=(), places=())
    app.dependency_overrides[get_llm_client] = lambda: FailIfCalledLLM()
    try:
        resp = client.post(
            "/api/v1/chat",
            json=_payload("33333333-3333-4333-8333-333333333333", "Tell me about Khufu and where is Unknown Hall?"),
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["guard"]["decision"] == "qualify"
    assert body["citations"] == []
    assert body["answer"]["generated"] is False


def test_uc10_api_provider_error_returns_degraded_when_fallback_exists(client, monkeypatch):
    class BrokenLLM:
        is_configured = True

        async def generate(self, prompt: str, system_prompt: str | None = None) -> dict[str, str]:
            raise RuntimeError("secret-provider-stacktrace")

    monkeypatch.setattr("app.api.chat.settings.llm_generation_enabled", True)
    app.dependency_overrides[get_concierge] = lambda: _build_real_concierge()
    app.dependency_overrides[get_llm_client] = lambda: BrokenLLM()
    try:
        resp = client.post(
            "/api/v1/chat",
            json=_payload("44444444-4444-4444-8444-444444444444", "Tell me about Khufu and where is Unknown Hall?"),
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["answer"]["generated"] is False
    assert "King Khufu, known to the Greeks as Cheops, was the builder of the Great Pyramid of Giza." in body["answer"]["text"]
    assert len(body["citations"]) >= 1
    assert "secret-provider-stacktrace" not in str(body)


def test_uc10_api_provider_error_returns_503_when_no_fallback(client, monkeypatch):
    class BrokenLLM:
        is_configured = True

        async def generate(self, prompt: str, system_prompt: str | None = None) -> dict[str, str]:
            raise RuntimeError("secret-provider-stacktrace")

    monkeypatch.setattr("app.api.chat.settings.llm_generation_enabled", True)
    monkeypatch.setattr("app.uc10_adapters.FallbackAdapter.get", lambda self, key, default=None: None)
    app.dependency_overrides[get_concierge] = lambda: _build_real_concierge()
    app.dependency_overrides[get_llm_client] = lambda: BrokenLLM()
    try:
        resp = client.post(
            "/api/v1/chat",
            json=_payload("44444444-4444-4444-8444-444444444444", "Tell me about Khufu and where is Unknown Hall?"),
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 503
    body = resp.json()
    assert (
        body.get("error_code") == "service_unavailable"
        or body.get("error", {}).get("code") == "service_unavailable"
    )
    assert "secret-provider-stacktrace" not in str(body)
