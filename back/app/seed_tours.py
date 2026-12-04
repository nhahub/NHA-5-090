"""Seed the minimal UC-08 PostgreSQL integration-test schema only.

Use only with the disposable test database initialized by
``001_create_tour_schema.py``. This fixture does not match the canonical GEM
schema in ``docs/database/data_base.sql`` and is not production seed data.
"""
from __future__ import annotations

import asyncio

from sqlalchemy import text

from app.db import AsyncSessionLocal

TOURS_SEED = [
    {
        "tour_id": "tour-egyptian-highlights",
        "title_en": "Egyptian Highlights",
        "title_ar": "أبرز معالم مصر",
        "duration_minutes": 60,
        "interests": ["history", "architecture"],
        "stops_en": [
            ("place-khufu-statue", "Khufu Statue"),
            ("place-ahmose-stele", "Ahmose Stele"),
        ],
        "stops_ar": [
            ("place-khufu-statue", "تمثال خوفو"),
            ("place-ahmose-stele", "ستلة أخمس"),
        ],
        "place_statuses": {
            "place-khufu-statue": "verified",
            "place-ahmose-stele": "verified",
        },
    },
    {
        "tour_id": "tour-new-kingdom",
        "title_en": "New Kingdom Treasures",
        "title_ar": "كنوز الدولة الحديثة",
        "duration_minutes": 45,
        "interests": ["history"],
        "stops_en": [
            ("place-cleopatra-bust", "Cleopatra Bust"),
        ],
        "stops_ar": [
            ("place-cleopatra-bust", "تمثال كليوباترا"),
        ],
        "place_statuses": {
            "place-cleopatra-bust": "verified",
        },
    },
    {
        "tour_id": "tour-short-walk",
        "title_en": "Short Gallery Walk",
        "title_ar": "جولة قصيرة في الصالة",
        "duration_minutes": 30,
        "interests": ["architecture"],
        "stops_en": [
            ("place-unavailable-spot", "Closed Gallery"),
        ],
        "stops_ar": [
            ("place-unavailable-spot", "الصالة المغلقة"),
        ],
        "place_statuses": {
            "place-unavailable-spot": "unavailable",
        },
    },
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        for tour in TOURS_SEED:
            tour_id = tour["tour_id"]
            await session.execute(
                text("""
                INSERT INTO tours (id, duration_minutes)
                VALUES (:tour_id, :duration_minutes)
                ON CONFLICT (id) DO UPDATE SET duration_minutes = EXCLUDED.duration_minutes
                """),
                {"tour_id": tour_id, "duration_minutes": tour["duration_minutes"]},
            )

            for locale, title in (("en", tour["title_en"]), ("ar", tour["title_ar"])):
                await session.execute(
                    text("""
                    INSERT INTO tour_translations (tour_id, locale, title, review_status)
                    VALUES (:tour_id, :locale, :title, 'reviewed')
                    ON CONFLICT (tour_id, locale) DO UPDATE
                    SET title = EXCLUDED.title, review_status = EXCLUDED.review_status
                    """),
                    {"tour_id": tour_id, "locale": locale, "title": title},
                )

            await session.execute(
                text("""
                INSERT INTO approved_content (id, ref_tour_id, approval_status)
                VALUES (:content_id, :tour_id, 'public_approved')
                ON CONFLICT (ref_tour_id) DO UPDATE
                SET approval_status = EXCLUDED.approval_status
                """),
                {"content_id": f"content-{tour_id}", "tour_id": tour_id},
            )

            for interest_slug in tour["interests"]:
                interest_id = f"interest-{interest_slug}"
                await session.execute(
                    text("""
                    INSERT INTO interests (id, slug)
                    VALUES (:interest_id, :slug)
                    ON CONFLICT (id) DO NOTHING
                    """),
                    {"interest_id": interest_id, "slug": interest_slug},
                )
                await session.execute(
                    text("""
                    INSERT INTO tour_interests (tour_id, interest_id)
                    VALUES (:tour_id, :interest_id)
                    ON CONFLICT (tour_id, interest_id) DO NOTHING
                    """),
                    {"tour_id": tour_id, "interest_id": interest_id},
                )

            seen_places = set()
            for index, ((place_id, name_en), (_, name_ar)) in enumerate(
                zip(tour["stops_en"], tour["stops_ar"]), start=1
            ):
                if place_id in seen_places:
                    continue
                seen_places.add(place_id)

                position_status = tour["place_statuses"].get(place_id, "unavailable")
                await session.execute(
                    text("""
                    INSERT INTO places (id, position_status)
                    VALUES (:place_id, :position_status)
                    ON CONFLICT (id) DO UPDATE SET position_status = EXCLUDED.position_status
                    """),
                    {"place_id": place_id, "position_status": position_status},
                )

                for locale, name in (("en", name_en), ("ar", name_ar)):
                    await session.execute(
                        text("""
                        INSERT INTO place_translations (place_id, locale, name)
                        VALUES (:place_id, :locale, :name)
                        ON CONFLICT (place_id, locale) DO UPDATE SET name = EXCLUDED.name
                        """),
                        {"place_id": place_id, "locale": locale, "name": name},
                    )

                if position_status == "verified":
                    await session.execute(
                        text("""
                        INSERT INTO approved_content (id, ref_place_id, approval_status)
                        VALUES (:content_id, :place_id, 'public_approved')
                        ON CONFLICT (id) DO NOTHING
                        """),
                        {
                            "content_id": f"content-{place_id}",
                            "place_id": place_id,
                        },
                    )

            for index, (place_id, _) in enumerate(tour["stops_en"], start=1):
                await session.execute(
                    text("""
                    INSERT INTO tour_stops (id, tour_id, place_id, stop_order)
                    VALUES (:stop_id, :tour_id, :place_id, :stop_order)
                    ON CONFLICT (id) DO UPDATE SET stop_order = EXCLUDED.stop_order
                    """),
                    {
                        "stop_id": f"stop-{tour_id}-{index}",
                        "tour_id": tour_id,
                        "place_id": place_id,
                        "stop_order": index,
                    },
                )

        await session.commit()
        print(f"Seeded {len(TOURS_SEED)} tours into PostgreSQL.")


if __name__ == "__main__":
    asyncio.run(seed())
