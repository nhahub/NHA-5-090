"""Contract tests for the public UC-01 home content endpoint."""

from uuid import UUID

import pytest


@pytest.mark.parametrize("locale,direction", [("en", "ltr"), ("ar", "rtl")])
def test_home_returns_localized_approved_content(client, locale, direction):
    response = client.get(f"/api/v1/home?locale={locale}")

    assert response.status_code == 200
    body = response.json()
    assert body["contract_version"] == "1.0"
    assert UUID(body["request_id"])
    assert body["requested_locale"] == locale
    assert body["locale"] == locale
    assert body["locale_status"] == "available"
    assert body["home"]["story"]["title"]
    assert body["home"]["featured_section"]["locale"] == "en"
    assert body["home"]["featured_section"]["locale_status"] == ("available" if locale == "en" else "unavailable")
    assert body["home"]["main_image"]["url"].startswith("https://")
    assert body["home"]["main_image"]["alt"]
    assert body["home"]["primary_action"]["target"] == "/map"
    assert body["home"]["visit_info_url"].startswith("https://")
