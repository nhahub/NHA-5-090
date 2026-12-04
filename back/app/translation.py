"""Narrow machine-translation adapter for explicitly flagged chat fallback."""
from __future__ import annotations


class MachineTranslator:
    """Translate approved evidence without changing its provenance reference.

    This starter adapter intentionally supports only the seeded approved excerpt.
    A provider-backed implementation can replace it without changing the Guard
    contract, because the Guard continues to validate the original excerpt.
    """

    _TRANSLATIONS = {
        (
            "King Khufu, known to the Greeks as Cheops, was the builder of the Great Pyramid of Giza.",
            "ar",
        ): "الملك خوفو، المعروف لدى الإغريق باسم خوفوپس، هو باني الهرم الأكبر بالجيزة.",
        (
            "Khufu was a king of the Fourth Dynasty.",
            "ar",
        ): "كان خوفو ملكًا من الأسرة الرابعة.",
        (
            "الملك خوفو، المعروف لدى الإغريق باسم خوفوپس، هو باني الهرم الأكبر بالجيزة.",
            "en",
        ): "King Khufu, known to the Greeks as Cheops, was the builder of the Great Pyramid of Giza.",
    }

    def translate(self, text: str, *, target_locale: str) -> str | None:
        """Return a machine translation or decline rather than inventing one."""
        return self._TRANSLATIONS.get((text, target_locale))
