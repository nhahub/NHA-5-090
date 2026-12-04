"""Read-only, approved public content endpoints."""
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.config import settings
from app.db import AsyncSessionLocal
from app.seed_explore import demo_artefact, demo_artefact_relations, demo_artefacts, demo_eras

router = APIRouter(tags=["content"])


HOME_CONTENT = {
    "en": {
        "story": {
            "title": "Grand Egyptian Museum",
            "text": "Discover the stories of ancient Egypt at the Grand Egyptian Museum.",
        },
        "featured_section": {
            "locale": "en",
            "title": "A museum beside the pyramids",
            "text": "The Grand Egyptian Museum welcomes visitors beside the Giza pyramids, connecting Egypt's ancient heritage with a new place to explore.",
            "locale_status": "available",
        },
        "main_image": {
            "url": "https://images.unsplash.com/photo-1568322445389-f64ac2515020?auto=format&fit=crop&w=1600&q=85",
            "alt": "The pyramids of Giza, near the Grand Egyptian Museum.",
        },
        "primary_action": {"label": "Explore the museum", "target": "/map"},
        "visit_info_url": "https://gem.eg/en/visit/",
    },
    "ar": {
        "story": {
            "title": "المتحف المصري الكبير",
            "text": "اكتشف حكايات مصر القديمة في المتحف المصري الكبير.",
        },
        "featured_section": {
            "locale": "en",
            "title": "A museum beside the pyramids",
            "text": "The Grand Egyptian Museum welcomes visitors beside the Giza pyramids, connecting Egypt's ancient heritage with a new place to explore.",
            "locale_status": "unavailable",
        },
        "main_image": {
            "url": "https://images.unsplash.com/photo-1568322445389-f64ac2515020?auto=format&fit=crop&w=1600&q=85",
            "alt": "أهرامات الجيزة بالقرب من المتحف المصري الكبير.",
        },
        "primary_action": {"label": "استكشف المتحف", "target": "/map"},
        "visit_info_url": "https://gem.eg/visit/",
    },
}


@router.get("/content/health")
async def content_health() -> dict[str, str]:
    """Health endpoint placeholder for content router."""
    return {"status": "ok", "router": "content"}


@router.get("/api/v1/home")
async def get_home(
    locale: Literal["en", "ar"] = Query(default="en"),
) -> dict[str, object]:
    """Return the localized, approved content for the GEM home page."""
    return {
        "contract_version": "1.0",
        "request_id": str(uuid4()),
        "requested_locale": locale,
        "locale": locale,
        "locale_status": "available",
        "home": HOME_CONTENT[locale],
    }


async def _fetch_rows(statement: str, params: dict[str, object]) -> list[dict[str, object]]:
    if settings.content_retrieval_backend != "postgres":
        return []
    async with AsyncSessionLocal() as session:
        result = await session.execute(text(statement), params)
        return [dict(row) for row in result.mappings().all()]


@router.get("/api/v1/eras")
async def list_eras(locale: Literal["en", "ar"] = Query(default="en")) -> dict[str, object]:
    """Return indexable eras and reviewed translations only."""
    rows = demo_eras(locale) if settings.content_retrieval_backend == "seed" and settings.content_environment == "demo" else await _fetch_rows(
        "SELECT id::text AS era_id, slug, name, summary, start_year, end_year, updated_at, is_stale "
        "FROM public_eras WHERE locale = :locale ORDER BY start_year NULLS LAST, name",
        {"locale": locale},
    )
    return {"contract_version": "1.0", "request_id": str(uuid4()), "requested_locale": locale,
            "locale": locale, "locale_status": "available", "items": rows}


@router.get("/api/v1/artefacts")
async def list_artefacts(
    locale: Literal["en", "ar"] = Query(default="en"),
    era: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=200),
) -> dict[str, object]:
    """Browse/search records through the approval-filtered public artefact view."""
    clauses = ["a.locale = :locale"]
    params: dict[str, object] = {"locale": locale}
    if era:
        clauses.append("e.slug = :era")
        params["era"] = era
    if q:
        clauses.append("(a.title ILIKE :query OR COALESCE(a.description, '') ILIKE :query)")
        params["query"] = f"%{q}%"
    if settings.content_retrieval_backend == "seed" and settings.content_environment == "demo":
        rows = [item for item in demo_artefacts(locale)
                if (not era or item["era_slug"] == era)
                and (not q or q.casefold() in item["name"].casefold() or q.casefold() in (item["description"] or "").casefold())]
    else:
        rows = await _fetch_rows(
        "SELECT a.id::text AS artefact_id, a.slug, a.title AS name, a.description, a.image_storage_key, "
        "a.image_alt, e.id::text AS era_id, e.slug AS era_slug, e.name AS era_name, "
        "a.place_id::text AS place_id, a.updated_at, a.is_stale "
        "FROM public_artefacts a JOIN public_eras e ON e.id = a.era_id AND e.locale = a.locale WHERE "
        + " AND ".join(clauses) + " ORDER BY a.title",
            params,
        )
    return {"contract_version": "1.0", "request_id": str(uuid4()), "requested_locale": locale,
            "locale": locale, "locale_status": "available", "items": rows}


@router.get("/api/v1/artefacts/{artefact_id}")
async def get_artefact(
    artefact_id: str,
    locale: Literal["en", "ar"] = Query(default="en"),
) -> dict[str, object]:
    """Return an approved artefact, its era, optional location, and approved relations."""
    if settings.content_retrieval_backend == "seed" and settings.content_environment == "demo":
        seeded = demo_artefact(artefact_id, locale)
        if not seeded:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="Artefact not found")
        artefact = dict(seeded)
        artefact["era"] = {"era_id": artefact.pop("era_id"), "slug": artefact.pop("era_slug"), "name": artefact.pop("era_name")}
        artefact["location"] = {"status": "available", "name": artefact.pop("location_name", None)}
        artefact["related"] = demo_artefact_relations(artefact_id, locale)
        return {"contract_version": "1.0", "request_id": str(uuid4()), "requested_locale": locale,
                "locale": locale, "locale_status": "available", "artefact": artefact}
    rows = await _fetch_rows(
        "SELECT a.id::text AS artefact_id, a.slug, a.title AS name, a.description, a.image_storage_key, "
        "a.image_alt, e.id::text AS era_id, e.slug AS era_slug, e.name AS era_name, "
        "p.name AS place_name, p.room_code, p.position_status AS location_status, "
        "a.updated_at, a.is_stale FROM public_artefacts a "
        "JOIN public_eras e ON e.id = a.era_id AND e.locale = a.locale "
        "LEFT JOIN public_places p ON p.id = a.place_id AND p.locale = a.locale "
        "WHERE a.id::text = :artefact_id AND a.locale = :locale LIMIT 1",
        {"artefact_id": artefact_id, "locale": locale},
    )
    if not rows:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Artefact not found")
    artefact = rows[0]
    relations = await _fetch_rows(
        "SELECT related.id::text AS artefact_id, related.title AS name "
        "FROM public_artefact_relations r JOIN public_artefacts related "
        "ON related.id = r.related_artefact_id AND related.locale = :locale "
        "WHERE r.artefact_id::text = :artefact_id ORDER BY r.sort_order",
        {"artefact_id": artefact_id, "locale": locale},
    )
    artefact["era"] = {"era_id": artefact.pop("era_id"), "slug": artefact.pop("era_slug"), "name": artefact.pop("era_name")}
    artefact["location"] = ({"status": artefact.pop("location_status"), "name": artefact.pop("place_name"),
                             "room_code": artefact.pop("room_code")} if artefact.get("place_name") else {"status": "unavailable"})
    artefact["related"] = relations
    return {"contract_version": "1.0", "request_id": str(uuid4()), "requested_locale": locale,
            "locale": locale, "locale_status": "available", "artefact": artefact}
