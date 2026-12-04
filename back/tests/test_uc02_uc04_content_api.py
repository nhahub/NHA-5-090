"""API contract tests for the data-independent UC-2 and UC-4 endpoints."""

from uuid import UUID


def test_uc02_places_returns_empty_contract_until_content_backend_is_ready(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "content_retrieval_backend", "seed")
    response = client.get("/api/v1/places?locale=ar&category=gallery")

    assert response.status_code == 200
    body = response.json()
    assert UUID(body["request_id"])
    assert body["requested_locale"] == "ar"
    assert body["items"] == []
    assert body["categories"] == []


def test_uc04_eras_and_artefacts_return_empty_until_content_backend_is_ready(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "content_retrieval_backend", "seed")
    eras = client.get("/api/v1/eras?locale=en")
    artefacts = client.get("/api/v1/artefacts?locale=en&era=new-kingdom&q=mask")

    assert eras.status_code == 200
    assert eras.json()["items"] == []
    assert UUID(eras.json()["request_id"])
    assert artefacts.status_code == 200
    assert artefacts.json()["items"] == []
    assert UUID(artefacts.json()["request_id"])


def test_uc04_unknown_artefact_detail_is_not_found(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "content_retrieval_backend", "seed")
    response = client.get("/api/v1/artefacts/missing?locale=ar")

    assert response.status_code == 404


def test_demo_environment_serves_bilingual_seed_content(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "content_retrieval_backend", "seed")
    monkeypatch.setattr(settings, "content_environment", "demo")
    places = client.get("/api/v1/places?locale=ar")
    eras = client.get("/api/v1/eras?locale=ar")
    artefacts = client.get("/api/v1/artefacts?locale=en&q=Ramesses")
    detail = client.get("/api/v1/artefacts/colossal-statue-of-ramesses-ii?locale=en")

    assert places.status_code == 200
    assert len(places.json()["items"]) == 6
    assert all(item["map_position"]["status"] == "unavailable" for item in places.json()["items"])
    assert eras.json()["items"][0]["name"] == "الدولة الحديثة"
    assert len(artefacts.json()["items"]) == 1
    assert detail.json()["artefact"]["location"]["name"] == "البهو العظيم"
    assert detail.json()["artefact"]["source_url"].startswith("https://gem.eg/")
