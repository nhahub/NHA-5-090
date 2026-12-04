"""Small, source-backed approved corpus used until the database adapter is available."""
from app.contracts.retrieval import EvidenceItem


KHUFU_SOURCE_URL = "https://egymonuments.gov.eg/en/collections/khufu-statue-2"
KHUFU_SOURCE_TITLE = "Khufu Statue — Ministry of Tourism and Antiquities"
AHMOSE_SOURCE_URL = "https://www.metmuseum.org/toah/hd/nking/hd_nking.htm"
AHMOSE_SOURCE_TITLE = "Egypt in the New Kingdom — The Metropolitan Museum of Art"
CLEOPATRA_SOURCE_URL = "https://www.metmuseum.org/pt/perspectives/egyptian-ptolemaic-art-installation"
CLEOPATRA_SOURCE_TITLE = "Nile and Newcomers: Egyptian Ptolemaic Art — The Metropolitan Museum of Art"


def approved_seed_evidence() -> tuple[EvidenceItem, ...]:
    """Return the first bilingual GEM-scope historical records with provenance."""
    return (
        EvidenceItem(
            content_id="khufu-history-v1",
            chunk_id="khufu-history-en-1",
            source_id="ministry-khufu-statue-2",
            source_title=KHUFU_SOURCE_TITLE,
            source_url=KHUFU_SOURCE_URL,
            locale="en",
            excerpt="King Khufu, known to the Greeks as Cheops, was the builder of the Great Pyramid of Giza.",
            approval_status="public_approved",
            museum_scope="gem",
            era_id="old-kingdom",
        ),
        EvidenceItem(
            content_id="ahmose-history-v1",
            chunk_id="ahmose-history-en-1",
            source_id="met-new-kingdom",
            source_title=AHMOSE_SOURCE_TITLE,
            source_url=AHMOSE_SOURCE_URL,
            locale="en",
            excerpt="Ahmose I reunited Egypt and ushered in the New Kingdom, founding Dynasty 18.",
            approval_status="public_approved",
            museum_scope="gem",
            era_id="early-new-kingdom",
        ),
        EvidenceItem(
            content_id="cleopatra-history-v1",
            chunk_id="cleopatra-history-en-1",
            source_id="met-ptolemaic-egypt",
            source_title=CLEOPATRA_SOURCE_TITLE,
            source_url=CLEOPATRA_SOURCE_URL,
            locale="en",
            excerpt="Cleopatra VII came to the throne in 51 B.C. as the last of the Ptolemies.",
            approval_status="public_approved",
            museum_scope="gem",
            era_id="ptolemaic-period",
        ),
        EvidenceItem(
            content_id="khufu-history-v1",
            chunk_id="khufu-history-ar-1",
            source_id="ministry-khufu-statue-2",
            source_title=KHUFU_SOURCE_TITLE,
            source_url=KHUFU_SOURCE_URL,
            locale="ar",
            excerpt="الملك خوفو، المعروف لدى الإغريق باسم خوفوپس، هو باني الهرم الأكبر بالجيزة.",
            approval_status="public_approved",
            museum_scope="gem",
            era_id="old-kingdom",
        ),
    )
