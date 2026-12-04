"""UC-05 Era Historian evidence boundaries."""
import pytest

from app.contracts.retrieval import EvidenceItem
from app.retrieval import RetrievalEngine
from app.specialists.era_historian import EraHistorian, HistoryRequest


def _evidence(**overrides: object) -> EvidenceItem:
    values: dict[str, object] = {
        "content_id": "content-1",
        "chunk_id": "chunk-1",
        "source_id": "source-1",
        "source_title": "Approved GEM source",
        "source_url": "https://example.test/sources/1",
        "locale": "en",
        "excerpt": "Khufu was a king of the Fourth Dynasty.",
        "approval_status": "public_approved",
        "museum_scope": "gem",
        "era_id": "old-kingdom",
    }
    values.update(overrides)
    return EvidenceItem(**values)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("environment", "approval_status", "retrieved"),
    [
        ("public", "draft", False), ("public", "pending_review", False),
        ("public", "demo_approved", False), ("public", "public_approved", True),
        ("public", "rejected", False), ("public", "withdrawn", False),
        ("demo", "draft", False), ("demo", "pending_review", False),
        ("demo", "demo_approved", True), ("demo", "public_approved", True),
        ("demo", "rejected", False), ("demo", "withdrawn", False),
    ],
)
async def test_visibility_matrix_filters_every_status(environment, approval_status, retrieved):
    historian = EraHistorian(RetrievalEngine([_evidence(approval_status=approval_status)]))

    result = await historian.retrieve_evidence(
        HistoryRequest(query="Khufu", locale="en", environment=environment)
    )

    assert bool(result.evidence) is retrieved


@pytest.mark.asyncio
async def test_other_locale_is_used_only_when_requested_locale_has_no_evidence():
    historian = EraHistorian(RetrievalEngine([_evidence(locale="en")]))

    result = await historian.retrieve_evidence(
        HistoryRequest(query="Khufu", locale="ar", environment="public")
    )

    assert result.other_locale is True
    assert result.evidence[0].locale == "en"


@pytest.mark.asyncio
async def test_scope_and_era_are_filters_not_hints():
    historian = EraHistorian(
        RetrievalEngine([_evidence(museum_scope="other"), _evidence(content_id="content-2", era_id="new-kingdom")])
    )

    result = await historian.retrieve_evidence(
        HistoryRequest(query="Khufu", locale="en", environment="public", era_id="old-kingdom")
    )

    assert result.evidence == ()
