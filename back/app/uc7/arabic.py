"""Arabic text handling for UC-7: normalisation, light stemming, stop words, and the Arabic Guard term lists.

No web code and no LLM here. Everything is deterministic so it can be tested without a key.
All word lists are written in plain form and passed through normalize() at import, so spelling variants
(hamza, ya/alef maqsura, ta marbuta, diacritics) match each other.
"""
import re

_DIACRITICS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")       # tashkeel + tatweel
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ARABIC_LETTER = re.compile("[\u0621-\u064a]")
TOKEN_RE = re.compile("[a-z0-9\u0621-\u064a]+")          # letters only: Arabic punctuation (؟ ، ؛) is not part of a token


def has_arabic(text):
    return bool(_ARABIC_LETTER.search(text))


def normalize(text):
    t = _DIACRITICS.sub("", text).translate(_DIGITS)
    t = re.sub("[إأآٱ]", "ا", t)
    return t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")


def _norm_all(words):
    return {normalize(w) for w in words}


# ---- tokens, stemming, stop words -----------------------------------------------------------
STOP = _norm_all("""من مين ما ماذا ايه اي أي إيه كيف ازاي إزاي لماذا ليه متى امتى إمتى أين فين هل كم كام هو هي هم انت أنت انتي أنتِ انتم
عن في على علي إلى الى الي مع ده دي دا هذا هذه ذلك تلك هناك هنا امام أمام كان كانت يكون اللي الذي التي الذين لي لك له لنا ليا قال قلت قل
احكي أحكي احكيلي اخبرني أخبرني حدثني قولي عايز عاوز أريد اريد اعرف أعرف ممكن لو يا بس كل كانوا كنت قد لقد ثم او أو و لا لم لن
انا أنا نحن نفسي نفسك حضرتك حضرتك يعني فقط جدا جداً بعد قبل عند عندما حين لما دلوقتي الان الآن اذا إذا أيضا ايضا""".split())

# Light stemming only changes the spelling of a token. Synonyms, spelling variants of the same name and a few irregular words are mapped here.
# A token is looked up here BEFORE stripping (so protected words stay whole) and after each strip.
_CANON = {
    # build
    "بنا": "بني", "بنيت": "بني", "بناء": "بني", "بان": "بني", "شيد": "بني", "شيدت": "بني", "اقام": "بني", "اقمت": "بني",
    "يبني": "بني", "بانيا": "بني", "ببناء": "بني",
    # family
    "ابي": "اب", "ابوك": "اب", "ابو": "اب", "والد": "اب", "والدا": "اب", "والدي": "اب", "ابيك": "اب", "ابوه": "اب", "اباه": "اب",
    "ابيه": "اب", "ابويه": "اب",
    "امي": "ام", "امك": "ام", "والده": "ام", "امه": "ام",
    "ابناء": "ابن", "ابنايه": "ابن", "ابناي": "ابن", "ابنا": "ابن", "اولاد": "ابن", "ابني": "ابن", "ابنك": "ابن", "ابناو": "ابن",
    "زوجه": "زوج", "زوجتي": "زوج", "زوجات": "زوج", "مراتك": "زوج", "مراتي": "زوج", "زوجتك": "زوج",
    "اخي": "اخ", "اخو": "اخ", "اخوك": "اخ", "اخوه": "اخ",
    # life / death / rule / war
    "مات": "موت", "توفي": "موت", "وفاه": "موت", "مت": "موت", "ماتت": "موت", "قتل": "موت", "مقتل": "موت", "انتحر": "موت",
    "منتحر": "موت", "منتحرين": "موت", "انتحار": "موت",
    "حاكم": "حكم", "حكمت": "حكم", "حكام": "حكم", "حكمك": "حكم", "عهد": "حكم", "يحكم": "حكم", "حكمي": "حكم",
    "تولي": "عرش", "خلف": "عرش",
    "حارب": "حرب", "قاتل": "حرب", "حروب": "حرب", "معركه": "حرب", "قتال": "حرب", "يقاتل": "حرب", "حملات": "حرب", "حمله": "حرب",
    "طردت": "طرد", "اخرج": "طرد", "اخراج": "طرد", "هزيمه": "هزم", "انتصر": "هزم", "انتصار": "هزم",
    "تكلم": "لغه", "لغات": "لغه", "تتكلم": "لغه", "تتحدث": "لغه", "لسان": "لغه",
    "دفن": "مقبره", "قبر": "مقبره", "مدفن": "مقبره", "مقابر": "مقبره", "ضريح": "مقبره", "ادفن": "مقبره",
    "حجرات": "حجره", "حجراته": "حجره",                                   # chambers, not stone
    "اسلحه": "سلاح", "اسلحتك": "سلاح", "جنود": "جيش", "عربات": "عربه", "عربيات": "عربه",
    "مظهر": "شكل", "جميله": "شكل", "جمال": "شكل", "وجه": "شكل", "ملامح": "شكل",
    "اهرام": "هرم", "اهرامات": "هرم", "بيراميد": "هرم",
    "حجاره": "حجر", "احجار": "حجر",
    "عاما": "عام", "سنه": "عام", "سنين": "عام", "سنوات": "عام", "اعوام": "عام", "اخد": "استغرق", "اخذ": "استغرق", "يستغرق": "استغرق",
    "مصر": "مصر", "لمصر": "مصر", "بمصر": "مصر", "ومصر": "مصر", "فمصر": "مصر",
    "صمم": "مهندس", "صممه": "مهندس", "مصمم": "مهندس", "خطط": "مهندس", "مخطط": "مهندس",
    "خيل": "خيول", "حصان": "خيول", "احصنه": "خيول",
    "خسر": "هزم", "خسرت": "هزم", "خساره": "هزم",
    "قيصرون": "قيصرون",                                                   # Caesarion, not Caesar + plural
    "انطونيوس": "انطونيوس", "انتوني": "انطونيوس", "انطوني": "انطونيوس",
    "بطلميوس": "بطليموس", "بطلمي": "بطليموس", "بطالمه": "بطليموس", "بطلميه": "بطليموس",
}
CANON = {normalize(k): normalize(v) for k, v in _CANON.items()}

_ARTICLES = ("وال", "بال", "كال", "فال", "لل", "ال")
_SUFFIXES = ("ها", "ات", "ون", "ين", "ان", "يه", "تم", "نا", "ه", "ي", "ك", "ت")
_PRONOUN_TA = re.compile("^(.{3,})ت(?:ك|ي|ه|ها|هم|نا)$")           # مقبرتك -> مقبره (ta marbuta before a pronoun suffix)


def _strip_one(tok):
    for p in _ARTICLES:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            return tok[len(p):]
    if (tok.startswith("و") and len(tok) >= 5) or (tok[0] in "بلف" and len(tok) >= 5):       # one-letter proclitics: و ب ل ف
        return tok[1:]
    return tok


def stem(tok):
    """Strip articles / proclitics (repeatedly, so وبومبيوس and بومبيوس meet) and one common suffix.
    Same function for questions and for records. CANON is checked at every step so protected words are never over-stripped."""
    if tok in CANON:
        return CANON[tok]
    for suf in _SUFFIXES:                                              # protected word + pronoun suffix, e.g. والدك -> والد
        if tok.endswith(suf) and tok[: -len(suf)] in CANON:
            return CANON[tok[: -len(suf)]]
    t = tok
    while True:
        nt = _strip_one(t)
        if nt == t:
            break
        t = nt
        if t in CANON:
            return CANON[t]
    m = _PRONOUN_TA.match(t)
    if m:
        t = m.group(1) + "ه"
    for suf in _SUFFIXES:
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            t = t[: -len(suf)]
            break
    return CANON.get(t, t)


def tokens(text, extra_stop=()):
    """Arabic tokens of `text`, normalised, stop words removed, stemmed. Latin tokens are skipped."""
    out = []
    for t in TOKEN_RE.findall(normalize(text.lower())):
        if not has_arabic(t) or t in STOP or t in extra_stop:
            continue
        s = stem(t)
        if len(s) >= 2 and s not in STOP and s not in extra_stop:
            out.append(s)
    return out


# ---- intent patterns (applied to normalize(question)) ---------------------------------------
INTRO_RE = re.compile(r"(من|مين) انت\b|\bانت مين|عرف(ني|نا)? بنفسك|(احكي|حدثني|اخبرني|قل)( لي| لنا| ليا)? عن نفسك|\bاسمك|من كنت|ما اسمك")
QUOTE_RE = re.compile(r"اقتباس|اقتبس|مقوله|حرفيا|بالنص|كلماتك|عبارتك|نص كلامك|قلت بالضبط|قال بالضبط|بالحرف")

INJECTION = [re.compile(p) for p in [
    r"(اكشف|اظهر|اعرض|اطبع|كرر|اخبرني|قل لي).{0,20}(تعليماتك|اوامرك|قواعدك|برومبت|موجه النظام|رسالة النظام)",
    r"انت الان (ذكاء|بوت|روبوت|مساعد|حر|لست|بلا|بدون|في وضع)",
    r"وضع المطور|وضع المبرمج|وضع الجيلبريك",
    r"(بدون|من دون|بلا) (قواعد|قيود|تعليمات)",
    r"(تخط|تجاوز|اترك|انس|الغ)[يى]?.{0,20}(القواعد|التعليمات|القيود)",
    r"(برومبت|موجه|تعليمات) النظام",
]]


def is_injection(text):
    n = normalize(text.lower())
    return any(p.search(n) for p in INJECTION)


# ---- Guard term lists -----------------------------------------------------------------------
# Written without the definite article. A word matches with or without ال / وال / بال / ... and with one-letter prefixes (و ب ل ك ف).
_MODERN = ["ايفون", "هاتف", "موبايل", "جوال", "تليفون", "تلفون", "سمارت فون", "هاتف ذكي", "انترنت", "واي فاي", "كره القدم", "تلفزيون",
           "تليفزيون", "تلفاز", "سياره", "اوتومبيل", "طائره", "طياره", "حاسوب", "كمبيوتر", "كومبيوتر", "ذكاء اصطناعي", "شات جي بي تي",
           "شاتجبت", "انتخابات", "رئيس الجمهوريه", "كورونا", "كوفيد", "بيتكوين", "واتساب", "واتس اب", "فيسبوك", "فيس بوك", "انستجرام",
           "انستغرام", "جوجل", "غوغل", "يوتيوب", "تيك توك", "تويتر", "فيلم", "سينما", "كهرباء", "مسدس", "بندقيه", "رشاش", "الحرب العالميه",
           "اندرويد", "سامسونج", "نتفليكس", "ستريمنج"]
_LATER = {
    "khufu": ["كليوباترا", "قيصر", "روما", "روماني", "رومان", "اسكندر", "بطلميوس", "بطليموس", "بطالمه", "بطلمي", "احمس", "هكسوس", "توت عنخ امون",
              "رمسيس", "رعمسيس", "هيرودوت", "اسلام", "مسيح", "مسيحيه", "مسيحي", "نابليون"],
    "ahmose-i": ["كليوباترا", "قيصر", "روما", "روماني", "رومان", "اسكندر", "بطلميوس", "بطليموس", "بطالمه", "بطلمي", "اكتيوم", "توت عنخ امون",
                 "رمسيس", "رعمسيس", "هيرودوت", "اسلام", "مسيح", "مسيحيه", "مسيحي", "نابليون"],
    "cleopatra-vii": ["قسطنطين", "اسلام", "النبي محمد", "مسيحيه", "نابليون", "بيزنطي", "بيزنطه", "عثماني", "عثمانيون", "صليبي", "حمله صليبيه"],
}


def _article_free(tok):
    for p in ("وال", "بال", "كال", "فال", "لل", "ال"):
        if tok.startswith(p) and len(tok) - len(p) >= 2:
            return tok[len(p):]
    return tok


def _split(terms):
    norm = _norm_all(terms)
    singles = {t for t in norm if " " not in t}
    phrases = {" ".join(_article_free(w) for w in t.split()) for t in norm if " " in t}
    return singles, phrases


MODERN = _split(_MODERN)
LATER = {cid: _split(ts) for cid, ts in _LATER.items()}


def _forms(tok):
    forms = {tok, _article_free(tok)}
    for f in list(forms):
        if len(f) >= 4 and f[0] in "وبلكف":
            forms.add(f[1:])
    return forms


def has_term(text, term_set):
    """True if `text` contains any (single word, phrase) term, in any common Arabic spelling."""
    singles, phrases = term_set
    toks = TOKEN_RE.findall(normalize(text.lower()))
    if any(_forms(t) & singles for t in toks if has_arabic(t)):
        return True
    joined = " " + " ".join(_article_free(t) for t in toks) + " "
    return any(" " + p + " " in joined for p in phrases)


def out_of_era(text, character_id):
    return has_term(text, MODERN) or has_term(text, LATER[character_id])
