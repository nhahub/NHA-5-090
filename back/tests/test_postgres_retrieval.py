"""PostgreSQL retrieval adapter tests using a fake async session."""
from types import SimpleNamespace

import pytest

from app.retrieval import PostgresRetrievalEngine


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, result_sets):
        self.result_sets = list(result_sets)
        self.calls = []

    async def execute(self, statement, params):
        self.calls.append((str(statement), params))
        return FakeResult(self.result_sets.pop(0))


def row(*, chunk_id="chunk-1", locale="en", status="public_approved", era_id=None, excerpt="Khufu was a king."):
    return {
        "content_id": "content-1", "chunk_id": chunk_id, "source_id": "source-1",
        "source_title": "Museum source", "source_url": "https://example.test/source",
        "locale": locale, "excerpt": excerpt, "approval_status": status,
        "museum_scope": "gem", "era_id": era_id,
    }


@pytest.mark.asyncio
async def test_postgres_retrieval_maps_provenance_and_filter_params():
    session = FakeSession([[row()]])
    result = await PostgresRetrievalEngine(session).retrieve(
        "Tell me about Khufu", locale="en", environment="public", era_id="era-uuid"
    )

    assert result.evidence[0].source_url == "https://example.test/source"
    assert result.evidence[0].excerpt == "Khufu was a king."
    sql, params = session.calls[0]
    assert "indexable_chunks" in sql
    assert params == {"locale": "en", "museum_scope": "gem", "era_id": "era-uuid", "environment": "public"}


@pytest.mark.asyncio
async def test_postgres_retrieval_uses_locale_fallback_only_after_no_primary_match():
    session = FakeSession([[], [row(locale="ar", excerpt="الملك خوفو")]])
    result = await PostgresRetrievalEngine(session).retrieve(
        "خوفو", locale="en", environment="public"
    )

    assert result.other_locale is True
    assert result.evidence[0].locale == "ar"
    assert len(session.calls) == 2
    assert session.calls[0][1]["locale"] == "en"
    assert session.calls[1][1]["locale"] == "ar"
