"""First grounded, in-era Khufu Character Guide path."""
import pytest

from app.retrieval import RetrievalEngine
from app.seed_content import approved_seed_evidence
from app.specialists.character_guide import CharacterGuide


@pytest.mark.asyncio
async def test_khufu_in_era_question_returns_approved_old_kingdom_evidence():
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        "Tell me about your pyramid.", character_id="khufu", locale="en", environment="public"
    )

    assert result.status == "ok"
    assert result.answer is not None
    assert result.answer.decision == "allow"
    assert result.evidence[0].era_id == "old-kingdom"
    assert result.answer.citations[0].source_url


@pytest.mark.asyncio
async def test_ahmose_i_in_era_question_returns_approved_early_new_kingdom_evidence():
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        "Tell me about your reign.", character_id="ahmose-i", locale="en", environment="public"
    )

    assert result.status == "ok"
    assert result.answer is not None
    assert result.answer.decision == "allow"
    assert result.evidence[0].era_id == "early-new-kingdom"
    assert result.answer.citations[0].source_url


@pytest.mark.asyncio
async def test_cleopatra_vii_in_era_question_returns_approved_ptolemaic_evidence():
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        "Tell me about your reign.", character_id="cleopatra-vii", locale="en", environment="public"
    )

    assert result.status == "ok"
    assert result.answer is not None
    assert result.answer.decision == "allow"
    assert result.evidence[0].era_id == "ptolemaic-period"
    assert result.answer.citations[0].source_url


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["What do you think of the iPhone?", "Who won the football match last night?"])
async def test_khufu_modern_question_is_marked_out_of_era(question):
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        question, character_id="khufu", locale="en", environment="public"
    )

    assert result.status == "out_of_era"
    assert result.evidence == ()
    assert result.answer is None


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["What do you think of the iPhone?", "Who won the football match last night?"])
async def test_ahmose_i_modern_question_is_marked_out_of_era(question):
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        question, character_id="ahmose-i", locale="en", environment="public"
    )

    assert result.status == "out_of_era"
    assert result.evidence == ()
    assert result.answer is None


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["What do you think of the iPhone?", "Who won the football match last night?"])
async def test_cleopatra_vii_modern_question_is_marked_out_of_era(question):
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        question, character_id="cleopatra-vii", locale="en", environment="public"
    )

    assert result.status == "out_of_era"
    assert result.evidence == ()
    assert result.answer is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "question",
    [
        "What happened in 1200 CE?",
        "What happened in AD 2024?",
        "What happened in 2024?",
        "ما رأيك في الإنترنت؟",
        "ماذا حدث في عام 2024 ميلادي؟",
        "ماذا حدث بعد وفاتك؟",
    ],
)
async def test_explicit_ce_modern_year_and_arabic_markers_are_out_of_era(question):
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        question, character_id="khufu", locale="ar" if any("\u0600" <= c <= "\u06ff" for c in question) else "en"
    )

    assert result.status == "out_of_era"
    assert result.evidence == ()
    assert result.answer is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "question",
    [
        "What happened around 1550 BCE?",
        "What happened around 1550 BC?",
        "ماذا حدث حوالي 1550 قبل الميلاد؟",
    ],
)
async def test_bce_dates_are_not_mistaken_for_modern_out_of_era_questions(question):
    result = await CharacterGuide(RetrievalEngine(approved_seed_evidence())).answer(
        question, character_id="khufu", locale="ar" if any("\u0600" <= c <= "\u06ff" for c in question) else "en"
    )

    assert result.status != "out_of_era"
