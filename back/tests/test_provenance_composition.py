"""UC-05 claim provenance and citation composition tests."""
from app.composition import Claim, compose_history_answer
from app.contracts.retrieval import EvidenceItem
from app.guard import Guard


EVIDENCE = EvidenceItem(
    content_id="content-1",
    chunk_id="chunk-1",
    source_id="source-1",
    source_title="GEM approved source",
    source_url="https://example.test/source-1",
    locale="en",
    excerpt="Khufu was a king of the Fourth Dynasty.",
    approval_status="public_approved",
    museum_scope="gem",
)


def test_supported_evidence_becomes_an_allowed_answer_with_citation():
    answer = compose_history_answer((EVIDENCE,), locale="en")

    assert answer.decision == "allow"
    assert answer.text == EVIDENCE.excerpt
    assert answer.citations[0].source_url == EVIDENCE.source_url


def test_no_evidence_becomes_qualified_without_a_citation():
    answer = compose_history_answer((), locale="en")

    assert answer.decision == "qualify"
    assert answer.citations == ()


def test_provenance_guard_removes_a_fabricated_claim():
    result = Guard.check_provenance(
        (Claim("claim-1", "Khufu built a spaceship.", ("chunk-1",)),), (EVIDENCE,)
    )

    assert result.allowed_claim_ids == ()


def test_other_locale_evidence_is_machine_translated_and_still_checked_against_source():
    answer = compose_history_answer((EVIDENCE,), locale="ar")

    assert answer.decision == "allow"
    assert answer.translation_status == "machine_translated"
    assert answer.text.startswith("machine translation, not reviewed")
    assert answer.claims[0].source_text == EVIDENCE.excerpt
