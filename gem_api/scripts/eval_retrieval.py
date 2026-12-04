"""Retrieval evaluation: keyword vs vector vs hybrid, same-language and cross-language, plus 'no source' questions.
Run: GEM_EVAL_DSN="dbname=gem_eval" python scripts/eval_retrieval.py     (needs Postgres+pgvector and the e5 model, see README)
Questions about the 6 records that have no in-character line are in the on-topic 'no source' group (they must not be answered in the character's voice).
English questions below were written for this evaluation after the Arabic work and were not used to tune anything.
Threshold (min_sim) is chosen on the even-numbered items and reported on the odd-numbered items."""
import os, sys, pathlib, statistics
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tests"))
from gem_uc7_api import core
from gem_uc7_api.embed import OnnxE5Embedder
from gem_uc7_api.store import PgStore
import test_arabic as ta

K, A, C = "khufu", "ahmose-i", "cleopatra-vii"
EN = [
 (K,"kh-1","Was your father King Sneferu?"),(K,"kh-1","Which dynasty did you belong to?"),(K,"kh-2","What is the largest building you built?"),
 (K,"kh-2","Are you the one who made the Giza pyramid?"),(K,"kh-3","Is the pyramid where you were buried?"),(K,"kh-3","Who planned the pyramid's design?"),
 (K,"kh-4","Where did the stone for the pyramid come from?"),(K,"kh-5","How many years did it take to finish the pyramid?"),(K,"kh-5","What was the pyramid called in your time?"),
 (K,"kh-6","Who was your mother?"),(K,"kh-6","Which of your sons became pharaoh?"),(K,"kh-7","What is the Khufu ship?"),
 
 (A,"ah-1","Did you drive out the Hyksos?"),(A,"ah-2","Did you chase the Hyksos into Palestine?"),(A,"ah-3","Did you fight in the south?"),
 (A,"ah-4","What did you do to organise the country after the war?"),(A,"ah-5","Who was your wife?"),(A,"ah-6","Did you use chariots?"),
 (A,"ah-7","How did your father die?"),
 (C,"cl-2","Which language did you speak at home?"),(C,"cl-3","How did you meet Caesar?"),(C,"cl-4","Do you have a son?"),(C,"cl-5","Were you Antony's ally?"),
 (C,"cl-6","Who won the battle at Actium?"),(C,"cl-7","How did you die?"),(C,"cl-8","Were you Egyptian or Greek?"),(C,"cl-10","Who was your father?"),
]
AR = ta.TUNED + ta.FRESH_OK + ta.FRESH_MISS
NEG_EN = [(K,"What is your favourite food?"),(A,"Do you like music?"),(C,"What is your favourite colour?"),(K,"How old are you?"),(C,"Do you have any pets?"),
          (A,"What do you eat for breakfast?"),(K,"Tell me a joke"),(A,"Which sport do you play?"),(K,"Are you afraid of snakes?"),(C,"Where do you live?")]
HARD_EN = [(K,"How long did you rule?"),(K,"Are you remembered as a cruel king?"),(A,"When did you reign?"),(A,"Where was your mummy found?"),(A,"How do we know about your reign?"),(C,"What did you look like?"),
           (K,"How tall was the Great Pyramid?"),(K,"What was your wife's name?"),(C,"What were the names of your daughters?"),(C,"How many ships fought at Actium?"),
           (C,"What did you wear?"),(A,"How many soldiers did you have?")]
NEG_AR = [(K,"ما هو طعامك المفضل؟"),(A,"هل تحب الموسيقى؟"),(C,"ما لونك المفضل؟"),(K,"كم عمرك؟"),(A,"ما هي هوايتك المفضلة؟"),(C,"هل لديك حيوان أليف؟"),
          (A,"ماذا تأكل في الفطور؟"),(K,"هل تخاف من الثعابين؟"),(A,"أي رياضة تمارس؟"),(C,"أين تسكنين؟")]
HARD_AR = [(K,"كم كان ارتفاع الهرم الأكبر؟"),(K,"ما اسم زوجتك؟"),(C,"ما أسماء بناتك؟"),(C,"كم سفينة شاركت في أكتيوم؟"),(C,"ماذا كنتِ ترتدين؟"),(A,"كم جنديا كان لديك؟")]

RECORDS, SOURCES = core.load_corpus()
APPROVED = [dict(r, status="Demo Approved") for r in RECORDS]
POOL = core.indexable(APPROVED, "demo")
emb = OnnxE5Embedder()
store = PgStore(os.environ["GEM_EVAL_DSN"], emb)
store.reindex(APPROVED, force=True)
ST = {"Demo Approved"}

def rid(r): return r["content_id"].removeprefix("c-").removesuffix("-ar")
def rid(r): return r["content_id"].removeprefix("c-").removesuffix("-ar")
VOICED = {rid(r) for r in POOL if r["voice"]}      # records without an in-character line (kh-8, kh-9, ah-8, ah-9, ah-10, cl-9) are never served
def top_sims(q, ch):           # best similarity per content id, across both languages
    best = {}
    for _c, content, _l, sim in store.search(q, ch, ST, top_k=60):
        k = content.removeprefix("c-").removesuffix("-ar")
        if k in VOICED: best[k] = max(best.get(k, -1), sim)
    return sorted(best.items(), key=lambda x: -x[1])
def kw(q, ch, loc): return [rid(r) for r in core.search(q, POOL, ch, loc)]
def vec(q, ch, loc): return [k for k, _ in top_sims(q, ch)]
def hyb(q, ch, loc, ms): return [rid(r) for r in core.hybrid_search(q, POOL, ch, loc, store, min_sim=ms)]

SETS = {"AR question, AR corpus": [(c, r, q, "ar") for c, r, q in AR], "EN question, EN corpus": [(c, r, q, "en") for c, r, q in EN],
        "AR question, EN corpus (cross)": [(c, r, q, "en") for c, r, q in AR], "EN question, AR corpus (cross)": [(c, r, q, "ar") for c, r, q in EN]}
def score(fn, items):
    t1 = t3 = 0
    for c, r, q, loc in items:
        res = fn(q, c, loc); t1 += res[:1] == [r]; t3 += r in res[:3]
    return t1, t3, len(items)

def hyb(q, ch, loc, ms=None, kwf=0.5): return [rid(r) for r in core.hybrid_search(q, POOL, ch, loc, store, min_sim=ms, kw_weight=kwf)]
def pct(a, n): return f"{a}/{n} ({a / n:.0%})"

print(f"== answerable questions: first result correct / correct in top 3   (hybrid = defaults: min_sim {core.VECTOR_MIN_SIM}, keyword weight 0.5)")
print(f"{'set':34}{'keyword':>16}{'vector only':>16}{'hybrid':>16}")
for name, items in SETS.items():
    cells = []
    for fn in (kw, vec, lambda q, c, l: hyb(q, c, l)):
        a, b, n = score(fn, items); cells.append(f"{a}/{b} of {n}")
    print(f"{name:34}{cells[0]:>16}{cells[1]:>16}{cells[2]:>16}")
print("(vector only has no threshold; keyword cannot answer across languages)")

NEG = {"no source, unrelated (EN)": [(c, q, "en") for c, q in NEG_EN], "no source, unrelated (AR)": [(c, q, "ar") for c, q in NEG_AR],
       "no source, on-topic (EN)": [(c, q, "en") for c, q in HARD_EN], "no source, on-topic (AR)": [(c, q, "ar") for c, q in HARD_AR]}
print("\n== questions with no stored answer: correctly returned nothing (hybrid, defaults)")
for name, items in NEG.items():
    print(f"  {name:28}{pct(sum(hyb(q, c, l) == [] for c, q, l in items), len(items))}")
print("  'on-topic' = near a stored record but asking for a fact that is not stored (e.g. height of the pyramid): similarity cannot tell these apart.")

pos = [top_sims(q, c)[0][1] for c, r, q in AR + EN]
ne = [top_sims(q, c)[0][1] for c, q in NEG_EN + NEG_AR]; nh = [top_sims(q, c)[0][1] for c, q in HARD_EN + HARD_AR]
f = lambda xs: f"min {min(xs):.3f}  median {statistics.median(xs):.3f}  max {max(xs):.3f}"
print("\n== best cosine similarity per question (e5 scores are compressed: unrelated text still scores ~0.7)")
print("  answerable      ", f(pos)); print("  no source, unrel", f(ne)); print("  no source, topic", f(nh))

ANS = [(c, r, q, "ar") for c, r, q in AR] + [(c, r, q, "en") for c, r, q in EN] + [(c, r, q, "en") for c, r, q in AR] + [(c, r, q, "ar") for c, r, q in EN]
NE = NEG["no source, unrelated (EN)"] + NEG["no source, unrelated (AR)"]
print("\n== min_sim trade-off, items split in two halves (first half = tuning, second = held out). keyword weight 0.5")
print("min_sim | first-result-correct  unrelated-rejected  (tuning)   |   (held-out)")
for ms in (0.0, 0.76, 0.78, 0.80, 0.82, 0.84):
    row = []
    for part in (0, 1):
        a = sum(hyb(q, c, l, ms)[:1] == [r] for c, r, q, l in ANS[part::2]) / len(ANS[part::2])
        n = sum(hyb(q, c, l, ms) == [] for c, q, l in NE[part::2]) / len(NE[part::2]); row.append(f"{a:5.0%} {n:5.0%}")
    print(f"  {ms:4}  |  {row[0]}      |  {row[1]}")
