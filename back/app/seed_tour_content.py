"""Approved authored tours over the seed places, used until the database is populated."""
from app.contracts.map_explorer import MapPosition
from app.contracts.tours import TourRecord, TourStopRecord

APPROVAL_STATUS = "demo_approved"
UPDATED_AT = "2026-11-27T09:14:00Z"

_TOURS = (
    {
        "tour_id": "monumental-threshold",
        "duration_minutes": 45,
        "interests": ("architecture", "monumental"),
        "name": {"en": "The Monumental Threshold", "ar": "العتبة المهيبة"},
        "stops": ("hanging-obelisk", "grand-hall", "grand-stairs"),
    },
    {
        "tour_id": "royal-journey",
        "duration_minutes": 90,
        "interests": ("kingship", "royal-image"),
        "name": {"en": "A Royal Journey", "ar": "رحلة ملكية"},
        "stops": ("grand-hall", "grand-stairs", "main-galleries", "tutankhamun-galleries"),
    },
    {
        "tour_id": "khufu-and-the-solar-barque",
        "duration_minutes": 60,
        "interests": ("old-kingdom", "boats"),
        "name": {"en": "Khufu and the Solar Barque", "ar": "خوفو ومركب الشمس"},
        "stops": ("hanging-obelisk", "khufus-boats-museum"),
    },
)

_PLACE_NAMES = {
    "hanging-obelisk": {"en": "Hanging Obelisk", "ar": "المسلة المُعلقة"},
    "grand-hall": {"en": "Grand Hall", "ar": "البهو العظيم"},
    "grand-stairs": {"en": "Grand Stairs", "ar": "الدَّرج العظيم"},
    "main-galleries": {"en": "Main Galleries", "ar": "قاعات العرض الرئيسة"},
    "tutankhamun-galleries": {"en": "Tutankhamun Galleries", "ar": "قاعات عرض كنوز توت عنخ آمون"},
    "khufus-boats-museum": {"en": "Khufu's Boats Museum", "ar": "متحف مراكب الملك خوفو"},
}


def approved_seed_tours() -> tuple[TourRecord, ...]:
    """Return the authored demo tours in both locales, with no inferred stop positions."""
    return tuple(
        TourRecord(
            tour_id=tour["tour_id"],
            slug=tour["tour_id"],
            name=tour["name"][locale],
            duration_minutes=tour["duration_minutes"],
            interests=tour["interests"],
            locale=locale,
            updated_at=UPDATED_AT,
            is_stale=False,
            stops=tuple(
                TourStopRecord(
                    order=order,
                    place_id=place_id,
                    name=_PLACE_NAMES[place_id][locale],
                    map_position=MapPosition(status="unavailable"),
                )
                for order, place_id in enumerate(tour["stops"], start=1)
            ),
        )
        for locale in ("en", "ar")
        for tour in _TOURS
    )
