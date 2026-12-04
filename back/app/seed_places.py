"""Approved GEM place records used until the places repository is available."""
from app.contracts.map_explorer import ApprovedPlace

SOURCE_TITLE = {
    "en": "GEM Collection — Grand Egyptian Museum",
    "ar": "مجموعات المتحف المصري الكبير",
}

_GALLERIES = (
    {
        "place_id": "hanging-obelisk",
        "name": {"en": "Hanging Obelisk", "ar": "المسلة المُعلقة"},
        "aliases": {"en": ("The Hanging Obelisk", "Obelisk"), "ar": ("المسلة",)},
        "area_name": {"en": "Forecourt Plaza", "ar": "ساحة المدخل"},
        "nearby_place_ids": ("grand-hall", "khufus-boats-museum"),
    },
    {
        "place_id": "grand-hall",
        "name": {"en": "Grand Hall", "ar": "البهو العظيم"},
        "aliases": {"en": ("The Grand Hall",), "ar": ("البهو",)},
        "area_name": {"en": "Main Entrance Concourse", "ar": "بهو المدخل الرئيس"},
        "nearby_place_ids": ("hanging-obelisk", "grand-stairs"),
    },
    {
        "place_id": "grand-stairs",
        "name": {"en": "Grand Stairs", "ar": "الدَّرج العظيم"},
        "aliases": {"en": ("Grand Staircase", "The Grand Stairs"), "ar": ("الدرج",)},
        "area_name": {"en": "Main Entrance Concourse", "ar": "بهو المدخل الرئيس"},
        "nearby_place_ids": ("grand-hall", "main-galleries"),
    },
    {
        "place_id": "main-galleries",
        "name": {"en": "Main Galleries", "ar": "قاعات العرض الرئيسة"},
        "aliases": {"en": ("Main Gallery",), "ar": ("قاعات العرض",)},
        "area_name": {"en": "Upper Galleries Wing", "ar": "جناح قاعات العرض العلوي"},
        "nearby_place_ids": ("grand-stairs", "tutankhamun-galleries"),
    },
    {
        "place_id": "tutankhamun-galleries",
        "name": {"en": "Tutankhamun Galleries", "ar": "قاعات عرض كنوز توت عنخ آمون"},
        "aliases": {"en": ("Tutankhamun Gallery",), "ar": ("قاعات توت عنخ آمون",)},
        "area_name": {"en": "Upper Galleries Wing", "ar": "جناح قاعات العرض العلوي"},
        "nearby_place_ids": ("main-galleries",),
    },
    {
        "place_id": "khufus-boats-museum",
        "name": {"en": "Khufu's Boats Museum", "ar": "متحف مراكب الملك خوفو"},
        "aliases": {"en": ("Khufu Boats Museum", "Boats Museum"), "ar": ("متحف مراكب خوفو",)},
        "area_name": {"en": "Museum Grounds", "ar": "حدائق المتحف"},
        "nearby_place_ids": ("hanging-obelisk",),
    },
)


def approved_seed_places() -> tuple[ApprovedPlace, ...]:
    """Return the six published GEM galleries with authored areas and stored neighbours."""
    return tuple(
        ApprovedPlace(
            place_id=gallery["place_id"],
            name=gallery["name"][locale],
            aliases=gallery["aliases"][locale],
            locale=locale,
            approval_status="demo_approved",
            source_id=f"gem-collection-{gallery['place_id']}",
            source_title=SOURCE_TITLE[locale],
            source_url=f"https://gem.eg/{locale}/collection/{gallery['place_id']}/",
            source_locale=locale,
            area_name=gallery["area_name"][locale],
            nearby_place_ids=gallery["nearby_place_ids"],
        )
        for locale in ("en", "ar")
        for gallery in _GALLERIES
    )
