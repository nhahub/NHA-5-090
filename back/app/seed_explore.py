"""Small bilingual demo catalogue transcribed from official GEM pages.

This content is only served in the demo environment. Public deployments use the
approval-filtered PostgreSQL views instead.
"""
from __future__ import annotations

from typing import Any

_ITEMS: tuple[dict[str, Any], ...] = (
    {
        "slug": "colossal-statue-of-ramesses-ii", "name": "Colossal Statue of Ramesses II",
        "name_ar": "التمثال الضخم لرمسيس الثاني",
        "description": "A colossal granite statue that originally stood at the temple of Ptah in Memphis. Two royal children are carved behind the king's legs.",
        "description_ar": "تمثال ضخم من الجرانيت كان قائمًا عند معبد الإله بتاح في منف، ونُقش أميراْن خلف ساقي الملك.",
        "era": "New Kingdom", "era_ar": "الدولة الحديثة", "dynasty": "19",
        "collection": "Grand Hall", "collection_ar": "البهو العظيم", "gem_number": "1",
        "url": "https://gem.eg/en/collection/artefacts/colossal-statue-of-ramesses-ii",
    },
    {
        "slug": "standing-statue-of-king-thutmose-iii", "name": "Standing Statue of King Thutmose III",
        "name_ar": "تمثال الملك تحتمس الثالث واقفًا",
        "image_url": "/api/v1/artefact-images/IMG_5742-Medium_jpeg.rf.MwrlcD004vMiU6XSwmCG.jpg",
        "description": "A granite royal statue discovered at the Great Temple of Amun at Karnak. The GEM notes that it may have first been made for Hatshepsut and later reinscribed for Thutmose III.",
        "description_ar": "تمثال ملكي من الجرانيت عُثر عليه في معبد آمون بالكرنك. وتشير صفحة المتحف إلى احتمال صنعه أولًا لحتشبسوت ثم إعادة نقش اسم تحتمس الثالث عليه.",
        "era": "New Kingdom", "era_ar": "الدولة الحديثة", "dynasty": "18",
        "collection": "Grand Stairs", "collection_ar": "الدرج العظيم", "gem_number": "3771",
        "url": "https://gem.eg/en/collection/artefacts/standing-statue-of-king-thutmose-iii",
    },
    {
        "slug": "seated-statue-of-goddess-sekhmet", "name": "Seated Statue of Goddess Sekhmet",
        "name_ar": "تمثال الإلهة سخمت جالسة",
        "description": "A granite statue of Sekhmet, a goddess associated with protection of the king. This example is displayed in the Grand Stairs collection.",
        "description_ar": "تمثال من الجرانيت للإلهة سخمت المرتبطة بحماية الملك، معروض ضمن مجموعة الدرج العظيم.",
        "era": "New Kingdom", "era_ar": "الدولة الحديثة", "dynasty": "18",
        "collection": "Grand Stairs", "collection_ar": "الدرج العظيم", "gem_number": "45251",
        "url": "https://gem.eg/en/collection/artefacts/seated-statue-of-goddess-sekhmet",
    },
)


def demo_eras(locale: str) -> list[dict[str, Any]]:
    era_name = "الدولة الحديثة" if locale == "ar" else "New Kingdom"
    return [{"era_id": "new-kingdom", "slug": "new-kingdom", "name": era_name,
             "summary": None, "start_year": -1550, "end_year": -1070,
             "updated_at": None, "is_stale": False}]


def demo_artefacts(locale: str) -> list[dict[str, Any]]:
    items = []
    for item in _ITEMS:
        items.append({
            "artefact_id": item["slug"], "slug": item["slug"],
            "name": item["name_ar"] if locale == "ar" else item["name"],
            "description": item["description_ar"] if locale == "ar" else item["description"],
            "image_storage_key": None, "image_alt": None,
            "era_id": "new-kingdom", "era_slug": "new-kingdom",
            "era_name": item["era_ar"] if locale == "ar" else item["era"],
            "image_url": item.get("image_url"),
            "place_id": None, "location_name": item["collection_ar"] if locale == "ar" else item["collection"],
            "gem_number": item["gem_number"], "source_url": item["url"],
            "updated_at": None, "is_stale": False,
        })
    return items


def demo_artefact(slug: str, locale: str) -> dict[str, Any] | None:
    return next((item for item in demo_artefacts(locale) if item["slug"] == slug), None)


def demo_artefact_relations(slug: str, locale: str) -> list[dict[str, str]]:
    return [{"artefact_id": item["slug"], "name": item["name"]}
            for item in demo_artefacts(locale) if item["slug"] != slug]
