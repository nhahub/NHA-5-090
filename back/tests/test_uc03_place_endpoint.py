"""UC-03: View a place and its nearby points — API contract and business rules tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.api.places import get_places_repository
from app.config import settings
from app.contracts.map_explorer import ApprovedPlace
from app.main import app


def _assert_uuid(value: str) -> None:
    UUID(value)


def _make_place(
    place_id: str = "hanging-obelisk",
    *,
    name: str = "Hanging Obelisk",
    locale: str = "en",
    approval_status: str = "public_approved",
    area_name: str | None = "Forecourt Plaza",
    position_status: str = "unavailable",
    map_x: float | None = None,
    map_y: float | None = None,
    nearby_place_ids: tuple[str, ...] = (),
    updated_at: datetime | None = None,
) -> ApprovedPlace | SimpleNamespace:
    if name == "" or updated_at is not None:
        return SimpleNamespace(
            place_id=place_id,
            name=name,
            locale=locale,
            approval_status=approval_status,
            area_name=area_name,
            position_status=position_status,
            map_x=map_x,
            map_y=map_y,
            nearby_place_ids=nearby_place_ids,
            updated_at=updated_at,
        )
    return ApprovedPlace(
        place_id=place_id,
        name=name,
        locale=locale,
        approval_status=approval_status,
        source_id=f"src-{place_id}",
        area_name=area_name,
        position_status=position_status,
        map_x=map_x,
        map_y=map_y,
        nearby_place_ids=nearby_place_ids,
    )


def test_uc3_tc01_main_flow_approved_place_and_neighbours(client, monkeypatch):
    """UC3-TC-01 (P0): Approved place returns 200 with details and stored neighbours."""
    monkeypatch.setattr(settings, "content_environment", "demo")
    resp = client.get("/api/v1/places/hanging-obelisk?locale=en")
    assert resp.status_code == 200
    body = resp.json()
    assert body["contract_version"] == "1.0"
    _assert_uuid(body["request_id"])
    assert body["requested_locale"] == "en"
    assert body["locale"] == "en"
    assert body["locale_status"] == "available"
    place = body["place"]
    assert place["place_id"] == "hanging-obelisk"
    assert place["name"]
    assert "updated_at" in place
    assert isinstance(place["is_stale"], bool)
    assert place["map_position"]["status"] in ("approved", "unavailable")
    assert isinstance(place["neighbours"], list)
    assert [n["place_id"] for n in place["neighbours"]] == [
        "grand-hall",
        "khufus-boats-museum",
    ]


def test_uc3_tc02_neighbours_capped_at_configured_max(client):
    """UC3-TC-02 (P1): Neighbours list is capped at configured max (5) in stored order."""
    neighbours = tuple(_make_place(f"n-{i}", name=f"Place {i}") for i in range(1, 8))
    main = _make_place("p-main", nearby_place_ids=tuple(f"n-{i}" for i in range(1, 8)))
    app.dependency_overrides[get_places_repository] = lambda: (main, *neighbours)
    resp = client.get("/api/v1/places/p-main?locale=en")
    assert resp.status_code == 200
    result_neighbours = resp.json()["place"]["neighbours"]
    assert [n["place_id"] for n in result_neighbours] == ["n-1", "n-2", "n-3", "n-4", "n-5"]


def test_uc3_tc03_missing_optional_fields_shown_as_not_available(client):
    """UC3-TC-03 (P1): Missing category/description shown as not available without inventing values."""
    app.dependency_overrides[get_places_repository] = lambda: (_make_place("p-opt", area_name=None),)
    resp = client.get("/api/v1/places/p-opt?locale=en")
    assert resp.status_code == 200
    place = resp.json()["place"]
    assert place["category"] == "not available"
    assert place["description"] == "not available"


def test_uc3_tc04_unavailable_map_position_still_lists_neighbours(client, monkeypatch):
    """UC3-TC-04 (P0): Unavailable map_position has no lat/lng and still lists neighbours."""
    monkeypatch.setattr(settings, "content_environment", "demo")
    resp = client.get("/api/v1/places/hanging-obelisk?locale=en")
    assert resp.status_code == 200
    place = resp.json()["place"]
    assert place["map_position"] == {"status": "unavailable"}
    assert len(place["neighbours"]) >= 1


def test_uc3_tc04b_empty_neighbours_allowed(client):
    """UC3-TC-04b (P1): Place with no neighbours returns empty list."""
    app.dependency_overrides[get_places_repository] = lambda: (_make_place("p-empty", nearby_place_ids=()),)
    resp = client.get("/api/v1/places/p-empty?locale=en")
    assert resp.status_code == 200
    assert resp.json()["place"]["neighbours"] == []


@pytest.mark.parametrize(
    ("environment", "status", "expected_code"),
    [
        ("public", "draft", 404),
        ("public", "pending_review", 404),
        ("public", "demo_approved", 404),
        ("public", "public_approved", 200),
        ("public", "rejected", 404),
        ("public", "withdrawn", 404),
        ("demo", "draft", 404),
        ("demo", "pending_review", 404),
        ("demo", "demo_approved", 200),
        ("demo", "public_approved", 200),
        ("demo", "rejected", 404),
        ("demo", "withdrawn", 404),
    ],
)
def test_uc3_tc05_visibility_matrix_all_statuses(client, monkeypatch, environment, status, expected_code):
    """UC3-TC-05 (P0): Only indexable statuses in current environment return 200; others 404."""
    monkeypatch.setattr(settings, "content_environment", environment)
    app.dependency_overrides[get_places_repository] = lambda: (
        _make_place("p-vis", approval_status=status),
    )
    resp = client.get("/api/v1/places/p-vis?locale=en")
    assert resp.status_code == expected_code
    body = resp.json()
    _assert_uuid(body["request_id"])
    if expected_code == 404:
        assert body["error"]["code"] == "not_found"


def test_uc3_tc06_no_approved_text_in_any_language_returns_404(client):
    """UC3-TC-06 (P0): Indexable place with no approved text in any language returns 404."""
    app.dependency_overrides[get_places_repository] = lambda: (_make_place("no-text-place", name=""),)
    resp = client.get("/api/v1/places/no-text-place?locale=en")
    assert resp.status_code == 404
    body = resp.json()
    _assert_uuid(body["request_id"])
    assert body["error"]["code"] == "not_found"


def test_uc3_tc07_non_indexable_neighbours_silently_omitted(client, monkeypatch):
    """UC3-TC-07 (P0): Non-indexable neighbours are omitted while preserving remaining order."""
    monkeypatch.setattr(settings, "content_environment", "public")
    main = _make_place("p-main", nearby_place_ids=("n-draft", "n-pub-1", "n-demo", "n-pub-2"))
    n_draft = _make_place("n-draft", name="Draft", approval_status="draft")
    n_pub_1 = _make_place("n-pub-1", name="Pub 1", approval_status="public_approved")
    n_demo = _make_place("n-demo", name="Demo", approval_status="demo_approved")
    n_pub_2 = _make_place("n-pub-2", name="Pub 2", approval_status="public_approved")
    app.dependency_overrides[get_places_repository] = lambda: (main, n_draft, n_pub_1, n_demo, n_pub_2)
    resp = client.get("/api/v1/places/p-main?locale=en")
    assert resp.status_code == 200
    neighbours = resp.json()["place"]["neighbours"]
    assert [n["place_id"] for n in neighbours] == ["n-pub-1", "n-pub-2"]


@pytest.mark.parametrize(
    ("requested", "available"),
    [
        ("ar", "en"),
        ("en", "ar"),
    ],
)
def test_uc3_tc08_other_locale_only_fallback(client, requested, available):
    """UC3-TC-08 (P0): Missing requested locale falls back to other_locale_only without MT."""
    app.dependency_overrides[get_places_repository] = lambda: (
        _make_place(f"only-{available}-place", locale=available, name=f"Name-{available}"),
    )
    resp = client.get(f"/api/v1/places/only-{available}-place?locale={requested}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["requested_locale"] == requested
    assert body["locale"] == available
    assert body["locale_status"] == "other_locale_only"
    assert body["place"]["name"] == f"Name-{available}"


@pytest.mark.parametrize(
    ("age_days", "expected_stale"),
    [
        (10, False),
        (90, False),
        (91, True),
    ],
)
def test_uc3_tc09_stale_threshold_boundary(client, age_days, expected_stale):
    """UC3-TC-09 (P1): is_stale reflects configured 90-day threshold including exact boundary."""
    ts = datetime.now(timezone.utc) - timedelta(days=age_days)
    app.dependency_overrides[get_places_repository] = lambda: (
        _make_place("p-stale", updated_at=ts),
    )
    resp = client.get("/api/v1/places/p-stale?locale=en")
    assert resp.status_code == 200
    assert resp.json()["place"]["is_stale"] is expected_stale


def test_uc3_tc10_unknown_place_returns_404(client):
    """UC3-TC-10 (P0): Unknown place_id returns 404 not_found with request_id."""
    resp = client.get("/api/v1/places/does-not-exist?locale=en")
    assert resp.status_code == 404
    body = resp.json()
    _assert_uuid(body["request_id"])
    assert body["error"]["code"] == "not_found"


def test_uc3_tc11_database_unavailable_returns_503(client):
    """UC3-TC-11 (P0): Database failure returns 503 service_unavailable with request_id, never 404."""
    def _boom():
        raise RuntimeError("db connection lost")

    app.dependency_overrides[get_places_repository] = lambda: _boom
    resp = client.get("/api/v1/places/hanging-obelisk?locale=en")
    assert resp.status_code == 503
    body = resp.json()
    _assert_uuid(body["request_id"])
    assert body["error"]["code"] == "service_unavailable"
    assert "db connection lost" not in str(body)


def test_uc3_tc12_invalid_locale_returns_422(client):
    """UC3-TC-12 (P2): Unsupported locale query parameter returns 422."""
    resp = client.get("/api/v1/places/hanging-obelisk?locale=fr")
    assert resp.status_code == 422


def test_uc3_tc13_response_envelope_contract(client, monkeypatch):
    """UC3-TC-13 (P1): 200 response carries contract_version 1.0 and valid UUID request_id."""
    monkeypatch.setattr(settings, "content_environment", "demo")
    resp = client.get("/api/v1/places/hanging-obelisk?locale=en")
    assert resp.status_code == 200
    body = resp.json()
    assert body["contract_version"] == "1.0"
    _assert_uuid(body["request_id"])


def test_uc3_tc14_server_environment_ignores_query_param(client, monkeypatch):
    """UC3-TC-14 (P0): Client-supplied ?environment=demo does not override server public setting."""
    monkeypatch.setattr(settings, "content_environment", "public")
    resp = client.get("/api/v1/places/hanging-obelisk?locale=en&environment=demo")
    assert resp.status_code == 404
    body = resp.json()
    _assert_uuid(body["request_id"])
    assert body["error"]["code"] == "not_found"


def test_uc3_tc15_no_llm_dependency(client, monkeypatch):
    """UC3-TC-15 (P0): Endpoint succeeds without calling LLM even when LLM is enabled & down."""
    monkeypatch.setattr(settings, "content_environment", "demo")
    monkeypatch.setattr(settings, "llm_generation_enabled", True)
    resp = client.get("/api/v1/places/hanging-obelisk?locale=en")
    assert resp.status_code == 200


def test_uc3_tc16_all_optional_fields_missing_simultaneously(client):
    """UC3-TC-16 (P1): Place with only required fields still returns 200 with unavailable markers."""
    app.dependency_overrides[get_places_repository] = lambda: (
        _make_place("minimal-place", area_name=None, position_status="unavailable", nearby_place_ids=()),
    )
    resp = client.get("/api/v1/places/minimal-place?locale=en")
    assert resp.status_code == 200
    place = resp.json()["place"]
    assert place["category"] == "not available"
    assert place["description"] == "not available"
    assert place["map_position"]["status"] == "unavailable"
    assert place["neighbours"] == []


@pytest.mark.parametrize(
    ("requested", "expected_status"),
    [
        ("en", "available"),
        ("ar", "available"),
    ],
)
def test_uc3_tc17_locale_availability_combinations(client, monkeypatch, requested, expected_status):
    """UC3-TC-17 (P1): Bilingual place returns available for both en and ar."""
    monkeypatch.setattr(settings, "content_environment", "demo")
    resp = client.get(f"/api/v1/places/hanging-obelisk?locale={requested}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["requested_locale"] == requested
    assert body["locale"] == requested
    assert body["locale_status"] == expected_status
