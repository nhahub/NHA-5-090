"""UC-7 corpus + Arabic retrieval regression tests (ported from gem_uc7_api/tests/test_arabic.py; the HTTP/LLM tests were not ported)."""
import re
import pytest
from app.uc7 import arabic, corpus as core

RECORDS, SOURCES = core.load_corpus()
EN = [r for r in RECORDS if r["locale"] == "en"]
AR = [r for r in RECORDS if r["locale"] == "ar"]
APPROVED = [dict(r, status="Demo Approved") for r in RECORDS]        # test fixture: pretend a named reviewer approved them
AR_APPROVED = [r for r in APPROVED if r["locale"] == "ar"]


# ---- the Arabic corpus is a faithful, Draft mirror of the English one ---------------------------------
def test_arabic_corpus_mirrors_english_records():
    assert [r["content_id"][:-3] for r in AR] == [r["content_id"] for r in EN]
    for e, a in zip(EN, AR):
        assert (a["character_id"], a["source_id"]) == (e["character_id"], e["source_id"])      # same source, no new source
        assert (a["voice"] is None) == (e["voice"] is None)                                     # scholarly-only records stay unspoken
        assert a["status"] == "Draft" and a["locale"] == "ar" and a["chunk_id"].endswith("-ar-0")


def test_arabic_facts_carry_the_same_numbers_as_english():
    """Cheap fidelity check: no number appears or disappears in translation (ordinals like 16th are written in words in Arabic)."""
    num = lambda t: sorted(re.findall(r"(?<![\w])\d+(?![\w])", t))
    for e, a in zip(EN, AR):
        assert num(e["text"]) == num(a["text"]), e["content_id"]


def test_arabic_voice_lines_contain_nothing_out_of_era():
    by_id = {c: core.CHARACTERS[c] for c in core.CHARACTERS}
    for r in AR:
        if r["voice"]:
            assert not core.out_of_era(r["voice"], by_id[r["character_id"]]), r["content_id"]


# ---- normalisation and stemming -----------------------------------------------------------------------
def test_normalisation_makes_spelling_variants_equal():
    assert arabic.normalize("أَحْمَس") == arabic.normalize("احمس") and arabic.normalize("مصريّة") == arabic.normalize("مصرية")
    assert arabic.normalize("٤٧") == "47" and "؟" not in arabic.TOKEN_RE.findall("الهرم؟")[0]
    assert core._toks("الهرمُ الأكبر؟") == core._toks("هرم اكبر")


# ---- retrieval -----------------------------------------------------------------------------------------
# These questions were used while tuning the stemmer and synonym table: they are a regression set, not a quality measurement.
TUNED = [
    ("khufu", "kh-1", "من هو خوفو؟"), ("khufu", "kh-2", "مين اللي بنى الهرم الاكبر؟"), ("khufu", "kh-3", "من هو مهندس الهرم؟"),
    ("khufu", "kh-4", "ايه اللي حصل في وادي الجرف؟"), ("khufu", "kh-5", "كام سنة اخد بناء الهرم؟"), ("khufu", "kh-6", "من هم أبناؤك؟"),
    ("khufu", "kh-7", "ماذا تعرف عن مركب خوفو؟"), ("ahmose-i", "ah-1", "هل طردت الهكسوس؟"), ("ahmose-i", "ah-2", "ما هي شاروهين؟"),
    ("ahmose-i", "ah-3", "هل حاربت في النوبة؟"), ("ahmose-i", "ah-4", "كيف أعدت بناء مصر؟"), ("ahmose-i", "ah-5", "من هو والدك؟"),
    ("ahmose-i", "ah-6", "ليه اخترت طيبة عاصمة؟"), ("ahmose-i", "ah-7", "كيف مات أبوك؟"), ("cleopatra-vii", "cl-1", "من أنتِ؟"),
    ("cleopatra-vii", "cl-2", "ما هي اللغات التي تتحدثينها؟"), ("cleopatra-vii", "cl-3", "هل قابلتِ يوليوس قيصر؟"),
    ("cleopatra-vii", "cl-4", "من هو قيصرون؟"), ("cleopatra-vii", "cl-5", "اتحالفتي مع انطونيوس؟"), ("cleopatra-vii", "cl-6", "ماذا حدث في أكتيوم؟"),
    ("cleopatra-vii", "cl-7", "ماذا حدث لمصر بعد موتك؟"), ("cleopatra-vii", "cl-8", "ما هو أصلك العرقي؟"), ("cleopatra-vii", "cl-10", "متى ولدتِ؟"),
]


def top(question, char):
    return [r["chunk_id"].replace("-ar-0", "") for r in core.search(question, AR_APPROVED, char, "ar")]


@pytest.mark.parametrize("char,rid,q", TUNED)
def test_arabic_question_retrieves_its_record_first(char, rid, q):
    assert top(q, char)[:1] == [rid]


# Written once, after tuning, and not tuned on: 13 of 19 are first and 15 of 19 are in the top 3. The six misses are kept visible here
# as expected failures. They show where keyword search stops (synonyms, paraphrase) and what embeddings are meant to fix.
FRESH_OK = [
    ("khufu", "kh-1", "هل كان والدك سنفرو؟"), ("khufu", "kh-2", "ما أكبر مبنى شيدته؟"), ("khufu", "kh-5", "كم استغرق بناء الهرم؟"),
    ("ahmose-i", "ah-1", "هل أنت مؤسس الأسرة الثامنة عشرة؟"), ("ahmose-i", "ah-2", "أين سقطت شاروهين؟"),
    ("ahmose-i", "ah-3", "هل تحالف ملك النوبة مع الهكسوس؟"), ("ahmose-i", "ah-4", "هل رممت المعابد؟"), ("ahmose-i", "ah-5", "من هي أحمس نفرتاري؟"),
    ("cleopatra-vii", "cl-2", "هل تكلمتِ اليونانية؟"), ("cleopatra-vii", "cl-3", "من هو بطليموس الرابع عشر؟"),
    ("cleopatra-vii", "cl-5", "من كان يسيطر على شرق روما؟"), ("cleopatra-vii", "cl-7", "هل سقطت مصر تحت الحكم الروماني؟"),
    ("cleopatra-vii", "cl-10", "من هو أوليتس؟"),
]
FRESH_MISS = [
    ("khufu", "kh-4", "أين سُجّلت شحنات الحجر؟"), ("khufu", "kh-6", "مين هما ولادك اللي بقوا ملوك؟"), ("ahmose-i", "ah-6", "كيف طردت الهكسوس من الدلتا؟"),
    ("cleopatra-vii", "cl-1", "كم سنة حكمتِ مصر؟"), ("cleopatra-vii", "cl-4", "من وريثك؟"), ("cleopatra-vii", "cl-6", "متى غزا الرومان مصر؟"),
]


@pytest.mark.parametrize("char,rid,q", FRESH_OK)
def test_untuned_arabic_questions_that_work_today(char, rid, q):
    assert top(q, char)[:1] == [rid]


@pytest.mark.xfail(reason="keyword retrieval limit, see comment above", strict=False)
@pytest.mark.parametrize("char,rid,q", FRESH_MISS)
def test_known_retrieval_gaps(char, rid, q):
    assert top(q, char)[:1] == [rid]


@pytest.mark.parametrize("char,q", [("khufu", "ما هو طعامك المفضل؟"), ("ahmose-i", "هل تحب الموسيقى؟"), ("cleopatra-vii", "ما لونك المفضل؟"),
                                    ("khufu", "كم عمرك؟")])
def test_arabic_question_without_a_source_gets_no_evidence(char, q):
    assert top(q, char) == []
