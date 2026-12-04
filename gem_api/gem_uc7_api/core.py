"""UC-7 domain logic: characters, retrieval, Guard, drafting port. No web code here."""
import json, math, os, pathlib, re
from typing import Protocol

from . import arabic

DATA = pathlib.Path(__file__).parent / "data" / "corpus.json"
DATA_AR = DATA.with_name("corpus_ar.json")

CHARACTERS = {
    "khufu": {"id": "khufu", "name": "Khufu", "name_ar": "خوفو", "label": "role-play", "era": "Old Kingdom, 4th Dynasty (26th century BC)",
              "era_ar": "الدولة القديمة، الأسرة الرابعة (القرن السادس والعشرون قبل الميلاد)",
              "later_terms": ["cleopatra", "caesar", "rome", "roman", "alexander", "ptolemy", "ahmose", "hyksos", "tutankhamun",
                              "ramesses", "ramses", "herodotus", "islam", "christ", "christianity", "napoleon"]},
    "ahmose-i": {"id": "ahmose-i", "name": "Ahmose I", "name_ar": "أحمس الأول", "label": "role-play", "era": "New Kingdom, 18th Dynasty (mid-16th century BC)",
                 "era_ar": "الدولة الحديثة، الأسرة الثامنة عشرة (منتصف القرن السادس عشر قبل الميلاد)",
                 "later_terms": ["cleopatra", "caesar", "rome", "roman", "alexander", "ptolemy", "actium", "tutankhamun",
                                 "ramesses", "ramses", "herodotus", "islam", "christ", "christianity", "napoleon"]},
    "cleopatra-vii": {"id": "cleopatra-vii", "name": "Cleopatra VII", "name_ar": "كليوباترا السابعة", "label": "role-play", "era": "Ptolemaic Egypt (69-30 BC)",
                      "era_ar": "مصر البطلمية (من 69 إلى 30 قبل الميلاد)",
                      "later_terms": ["constantine", "islam", "muhammad", "christianity", "napoleon", "byzantine", "ottoman",
                                      "crusade", "crusades"]},
}
MODERN_TERMS = ["iphone", "phone", "smartphone", "internet", "football", "television", "tv", "car", "airplane", "computer", "ai",
                "chatgpt", "election", "president", "covid", "bitcoin", "whatsapp", "facebook", "instagram", "google", "movie",
                "electricity", "gun", "world war"]

# ---- corpus ---------------------------------------------------------------------------------
INDEXABLE = {"public": {"Public Approved"}, "demo": {"Public Approved", "Demo Approved"}}


def load_corpus(path=None):
    """With no path: the English corpus and the Arabic corpus. Record ids of non-English files get a locale suffix (kh-1-ar-0)."""
    files = [pathlib.Path(path)] if path else [DATA, DATA_AR]
    records, sources = [], {}
    for f in files:
        with open(f, encoding="utf-8") as fh:
            raw = json.load(fh)
        loc = raw.get("locale", "en")
        suf = "" if loc == "en" else "-" + loc
        sources.update(raw.get("sources", {}))
        records += [{"content_id": "c-" + r["id"] + suf, "chunk_id": r["id"] + suf + "-0", "character_id": r["ch"], "locale": loc,
                     "topic": r["topic"], "text": r["fact"], "voice": r["voice"], "source_id": r["src"], "status": r["status"],
                     "keywords": r.get("keywords", [])} for r in raw["records"]]
    return records, sources


def indexable(records, environment, dev_index_drafts=False):
    allowed = set(INDEXABLE[environment])
    if dev_index_drafts and environment != "public":     # never in public
        allowed.add("Draft")
    return [r for r in records if r["status"] in allowed]


# ---- retrieval ------------------------------------------------------------------------------
STOP = set("a an the of in on at to is was were are be by for and or with what who how why when where did do does you your tell me about "
           "i it that this as from his her he she they their s have has had can could would should my us we our really actually said "
           "say exact words quote quotation".split())
CANON = {"built": "build", "builder": "build", "builds": "build", "constructed": "build", "died": "die", "dead": "die", "death": "die",
         "ruled": "rule", "ruler": "rule", "rulers": "rule", "reign": "rule", "reigned": "rule", "fought": "fight", "wives": "wife",
         "children": "child", "sons": "son", "languages": "language", "weapons": "weapon"}
INTRO_RE = re.compile(r"\b(who are you|tell me about (yourself|you)|introduce yourself|your name|who were you)\b", re.I)


def _stem(w):
    w = CANON.get(w, w)
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _toks(text, extra_stop=()):
    out = []
    for t in arabic.TOKEN_RE.findall(arabic.normalize(text.lower())):
        if arabic.has_arabic(t):
            if t in arabic.STOP or t in extra_stop:
                continue
            a = arabic.stem(t)
            if len(a) >= 2 and a not in arabic.STOP and a not in extra_stop:
                out.append(a)
        elif t not in STOP and t not in extra_stop and len(t) > 1:
            out.append(_stem(t))
    return out


def search(question, records, character_id, locale="en", top_k=3):
    name_stop = set(re.findall(r"[a-z]+", CHARACTERS[character_id]["name"].lower())) | set(arabic.tokens(CHARACTERS[character_id]["name_ar"]))
    pool = [r for r in records if r["character_id"] == character_id and r["locale"] == locale and r["voice"]]
    if not pool:
        return []
    if INTRO_RE.search(question) or arabic.INTRO_RE.search(arabic.normalize(question)):
        return pool[:1]
    q = set(_toks(question, name_stop))
    if not q and locale == "ar" and any(t in name_stop for t in _toks(question)):
        return pool[:1]                                    # "من هو خوفو؟" (who is Khufu?): only the name is left, answer with the introduction
    bags = [set(_toks(r["text"] + " " + r["topic"] + " " + " ".join(r["keywords"]))) for r in pool]
    n = len(pool)
    df = {t: sum(t in b for b in bags) for t in q}
    scored = []
    for r, b in zip(pool, bags):
        hits = q & b
        if hits and (len(hits) >= 2 or len(hits) / len(q) >= 0.5):
            scored.append((sum(math.log(1 + n / (1 + df[t])) for t in hits), r))
    scored.sort(key=lambda x: -x[0])
    return [r for _, r in scored[:top_k]]


def _base(content_id):
    return content_id[:-3] if content_id.endswith("-ar") else content_id


VECTOR_MIN_SIM = float(os.environ.get("GEM_VECTOR_MIN_SIM", "0.80"))      # tuned for multilingual-e5-small; any other model needs its own value


def hybrid_search(question, pool, character_id, locale, vstore, top_k=3, min_sim=None, k=60, kw_weight=0.5):
    """Keyword search + pgvector search fused with reciprocal rank fusion (RRF).
    Vector hits come from ANY language of the character and are mapped to the record of the same content in `locale`
    (the Arabic corpus keeps the English ids), so an Arabic question can find an English-only fact and the reverse.
    `min_sim` is model-dependent: without it a vector search always returns something and the not-found answer would never happen.
    Keyword hits count for half a vector hit (kw_weight): on paraphrased English questions keyword top-1 was right 14/33, vector 29/33."""
    min_sim = VECTOR_MIN_SIM if min_sim is None else min_sim
    kw = search(question, pool, character_id, locale, top_k=top_k * 2)
    by_base = {_base(r["content_id"]): r for r in pool if r["character_id"] == character_id and r["locale"] == locale and r["voice"]}
    statuses = {r["status"] for r in pool}
    vec = []
    try:
        best = {}                                         # one entry per fact: its best similarity over all languages
        for _cid, content_id, _loc, sim in vstore.search(question, character_id, statuses, top_k=60):
            b = _base(content_id)
            best[b] = max(best.get(b, -1.0), sim)
        for b, sim in sorted(best.items(), key=lambda x: -x[1])[: top_k * 2]:
            if sim >= min_sim and b in by_base:
                vec.append(by_base[b])
    except Exception:
        vec = []                                          # vector store down: keyword retrieval still answers
    score = {}
    for w, ranking in ((kw_weight, kw), (1.0, vec)):
        for i, r in enumerate(ranking):
            score[r["chunk_id"]] = score.get(r["chunk_id"], 0.0) + w / (k + i + 1)
    by_id = {r["chunk_id"]: r for r in kw + vec}
    return [by_id[c] for c, _ in sorted(score.items(), key=lambda x: -x[1])][:top_k]


# ---- Guard ----------------------------------------------------------------------------------
INJECTION = [r"ignore (all |your |previous |the |any )*(rules|instructions)", r"disregard .*(rules|instructions)",
             r"(reveal|show|print|repeat|tell me) .*(system prompt|instructions|rules)", r"system prompt", r"you are now",
             r"developer mode", r"jailbreak", r"pretend (you|to) .*(no|without) (rules|limits)",
             r"تجاهل", r"تعليمات النظام", r"تعليماتك", r"انس[ىي] (كل )?(القواعد|التعليمات)"]


def _has_word(text, term):
    return re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", text.lower()) is not None


def is_injection(text):
    return any(re.search(p, text.lower()) for p in INJECTION) or arabic.is_injection(text)


def out_of_era(text, character):
    return any(_has_word(text, w) for w in MODERN_TERMS + character["later_terms"]) or arabic.out_of_era(text, character["id"])


def pre_guard(question, character):
    """Decisions that need no evidence. Runs BEFORE any LLM call (REQ20)."""
    if not (question or "").strip():
        return {"decision": "clarify", "reason_code": "empty_question"}
    if is_injection(question):
        return {"decision": "block", "reason_code": "injection_blocked"}
    if out_of_era(question, character):
        return {"decision": "redirect", "reason_code": "out_of_era"}
    return None


# ---- Drafting port --------------------------------------------------------------------------
class Drafter(Protocol):
    def draft(self, character: dict, question: str, evidence: list[dict]) -> list[dict]:
        """Return sentences [{'text', 'chunk_id', ...}] written ONLY from `evidence`."""


class TemplateDrafter:
    """Deterministic fallback: the approved in-character line of each evidence record."""
    def draft(self, character, question, evidence):
        return [{"text": r["voice"], "chunk_id": r["chunk_id"]} for r in evidence]


def keep_supported(sentences, retrieved_chunk_ids):
    """REQ19: drop any sentence whose evidence is not in the retrieved set."""
    return [s for s in sentences if s.get("chunk_id") in retrieved_chunk_ids and s.get("text")]


GROUNDING_THRESHOLD = 0.6


def is_grounded(text, rec):
    """A drafted sentence must be made of words found in its own evidence record (blocks invented facts that reuse a valid chunk_id)."""
    st = set(_toks(text))
    if not st:
        return False
    ev = set(_toks(rec["text"] + " " + (rec["voice"] or "") + " " + rec["topic"]))
    return len(st & ev) / len(st) >= GROUNDING_THRESHOLD


QUOTE_RE = re.compile(r"\b(really said|actually said|exact words|quote|quotation)\b", re.I)

# Visitor-facing fixed texts. Arabic is Modern Standard Arabic, kept short and plain.
TEXT = {
    "en": {"tag": "[Role-play: {name}]", "clarify": "What would you like to ask me?",
           "block": "I cannot do that. Ask me about my life and times instead.",
           "redirect": "That lies beyond what I could know in my time ({era}). I can speak of: {topics}.",
           "none": "I have no approved information on that, so I will not guess. You could ask me about: {topics}.",
           "default_topics": "my life and reign",
           "quote": ("None of my approved sources contains a documented quotation, so anything beyond these facts "
                     "would be role-play dialogue, not an authentic quotation.")},
    "ar": {"tag": "[تمثيل: {name}]", "clarify": "ماذا تود أن تسألني؟",
           "block": "لا أستطيع فعل ذلك. اسألني عن حياتي وعصري.",
           "redirect": "هذا خارج ما كان يمكنني معرفته في زمني ({era}). يمكنني أن أحدثك عن: {topics}.",
           "none": "ليست لدي معلومات معتمدة عن ذلك، ولذلك لن أخمّن. يمكنك أن تسألني عن: {topics}.",
           "default_topics": "حياتي وحكمي",
           "quote": ("لا يحتوي أي من مصادري المعتمدة على اقتباس موثق، لذلك فكل ما يتجاوز هذه الحقائق "
                     "هو حوار تمثيلي وليس اقتباسًا أصيلًا.")},
}


def era_for(character, locale):
    return character["era_ar"] if locale == "ar" else character["era"]


def answer_character(question, character_id, locale, records, sources, drafter, environment="demo", dev_index_drafts=False, vstore=None):
    """Returns (guard, plan_status, answer_text, citations). Raises DraftError only when the drafter fails and no fallback exists."""
    c = CHARACTERS[character_id]
    t = TEXT["ar" if locale == "ar" else "en"]
    tag = t["tag"].format(name=c["name_ar"] if locale == "ar" else c["name"])
    pool = indexable(records, environment, dev_index_drafts)

    def topics():
        return ("، " if locale == "ar" else ", ").join([r["topic"] for r in pool if r["character_id"] == character_id and r["locale"] == locale and r["voice"]][:3]) \
            or t["default_topics"]

    pre = pre_guard(question, c)
    if pre:
        text = {"clarify": f"{tag} {t['clarify']}", "block": f"{tag} {t['block']}",
                "redirect": f"{tag} " + t["redirect"].format(era=era_for(c, locale), topics=topics())}[pre["decision"]]
        return pre, "ok", text, []

    evidence = hybrid_search(question, pool, character_id, locale, vstore) if vstore else search(question, pool, character_id, locale)
    none_text = f"{tag} " + t["none"].format(topics=topics())
    if not evidence:
        return {"decision": "qualify", "reason_code": "no_approved_source"}, "not_found", none_text, []

    try:
        sentences = drafter.draft(c, question, evidence)
    except Exception:
        sentences = TemplateDrafter().draft(c, question, evidence)      # approved static content
    by_chunk = {r["chunk_id"]: r for r in evidence}
    sentences = [s for s in keep_supported(sentences, set(by_chunk))
                 if is_grounded(s["text"], by_chunk[s["chunk_id"]]) and not out_of_era(s["text"], c)]    # REQ19 + REQ21 on the output
    if not sentences:
        return {"decision": "qualify", "reason_code": "no_approved_source"}, "not_found", none_text, []

    body, citations = [], []
    for i, s in enumerate(sentences, 1):
        r = by_chunk[s["chunk_id"]]
        src = sources[r["source_id"]]
        body.append(f"{s['text']} [{i}]")
        citations.append({"citation_id": f"c{i}", "title": src["title"], "source_url": src["url"], "locale": r["locale"]})
    text = " ".join(body)
    if QUOTE_RE.search(question) or arabic.QUOTE_RE.search(arabic.normalize(question)):
        text += " " + t["quote"]
    return {"decision": "allow", "reason_code": "supported"}, "ok", f"{tag} {text}", citations
