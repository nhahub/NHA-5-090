import json, re, html, base64, os, sys, hashlib
from collections import OrderedDict, defaultdict
ROOT = sys.argv[1]
RAW = os.path.join(ROOT, "_raw")
gem = json.load(open(os.path.join(RAW, "gem_raw_bundle.json"), encoding="utf-8"))
pnm = json.load(open(os.path.join(RAW, "pnm_raw_bundle.json"), encoding="utf-8"))
imgs = json.load(open(os.path.join(RAW, "gem_images_bundle.json"), encoding="utf-8"))
RET = gem["retrieved_at"][:10]

def wj(path, obj):
    p = os.path.join(ROOT, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=2)
def wl(path, rows):
    p = os.path.join(ROOT, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
def strip_html(s):
    s = re.sub(r"</p>\s*<p>", "\n\n", s or ""); s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s); s = re.sub(r"\n{3,}", "\n\n", s)
    return "\n".join(l.strip() for l in s.split("\n")).strip()
def num(v):
    m = re.match(r"\s*([\d.]+)\s*(cm|سم)", v or "")
    return float(m.group(1)) if m else None

# ---------- images ----------
img_index = {}
ext_of = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
def save_img(url, folder, stem):
    if url in img_index: return img_index[url]["local_path"]
    rec = imgs.get(url)
    if not rec: return None
    ext = ext_of.get(rec["type"], url.rsplit(".", 1)[-1].lower())
    rel = f"images/gem/{folder}/{stem}.{ext}"
    data = base64.b64decode(rec["b64"])
    p = os.path.join(ROOT, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(data)
    img_index[url] = {"local_path": rel, "source_url": url, "mime": rec["type"], "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return rel

# ---------- GEM galleries ----------
pages = gem["pages"]
GAL = ["hanging-obelisk", "grand-hall", "grand-stairs", "tutankhamun-galleries", "main-galleries", "khufus-boats-museum"]
gal_names = {}
galleries = []
for i, g in enumerate(GAL):
    rec = OrderedDict(gallery_id=f"gal-{i+1:02d}", slug=g)
    en, ar = pages.get(f"https://gem.eg/en/collection/{g}/", {}), pages.get(f"https://gem.eg/ar/collection/{g}/", {})
    rec["name"] = {"en": en["title"].split(" - ", 1)[-1], "ar": ar["title"].split(" - ", 1)[-1]}
    gal_names[rec["name"]["en"]] = rec["gallery_id"]
    ten, tar = en["data"].get("themes@data-themes", []), ar["data"].get("themes@data-themes", [])
    tar_by = {t["id"]: t for t in tar}
    themes = []
    for t in ten:
        a = tar_by.get(t["id"], {})
        img_url = t["image"]["desktopURL"].split("?")[0]
        themes.append(OrderedDict(theme_id=f"theme-{t['id']}", slug=t["url"].rstrip("/").split("/")[-1],
            title={"en": t["title"], "ar": a.get("title")},
            description={"en": strip_html(t["brief"]), "ar": strip_html(a.get("brief", ""))},
            image={"local_path": save_img(img_url, "themes", f"{g}__{t['url'].rstrip('/').split('/')[-1]}"),
                   "source_url": img_url, "alt": {"en": t["imageDescription"].strip(), "ar": (a.get("imageDescription") or "").strip()}},
            source_url={"en": "https://gem.eg" + t["url"], "ar": "https://gem.eg" + a.get("url", t["url"].replace("/en/", "/ar/"))}))
    rec["themes"] = themes
    rec["highlight_artefact_slugs"] = [l.rsplit("/", 1)[-1] for l in en.get("links", []) if "/collection/artefacts/" in l]
    rec["source_url"] = {"en": f"https://gem.eg/en/collection/{g}/", "ar": f"https://gem.eg/ar/collection/{g}/"}
    galleries.append(rec)

# ---------- GEM artefacts ----------
ERA = {"New Kingdom": "new-kingdom", "Middle Kingdom": "middle-kingdom", "Late Period": "late-period", "Ptolemaic": "ptolemaic", "Graeco-Roman": "graeco-roman"}
collection_highlights = ["the-golden-burial-mask-of-tutankhamun","statuette-of-a-falcon","obelisk-of-king-ramesses-ii","model-of-funerary-boat-of-ukhhotep","statue-of-god-ptah-king-ramesses-ii-and-sekhmet","pyramidion-of-an-obelisk-of-queen-hatshepsut","golden-throne","mummy-mask-of-mesehti"]
artefacts = []
for n, slug in enumerate(sorted(gem["artefacts"], key=lambda s: int(gem["artefacts"][s]["en"]["gem_number"]))):
    e, a = gem["artefacts"][slug]["en"], gem["artefacts"][slug].get("ar", {})
    aid = f"gem-{int(e['gem_number']):05d}"
    images = []
    seen = set()
    for k, im in enumerate(e.get("images", [])):
        if im["url"] in seen: continue
        seen.add(im["url"])
        ar_alt = next((x["alt"] for x in a.get("images", []) if x["url"] == im["url"]), None)
        images.append({"local_path": save_img(im["url"], "artefacts", f"{aid}_{slug}_{len(images)+1}"), "source_url": im["url"], "alt": {"en": im["alt"], "ar": ar_alt}})
    dims = OrderedDict()
    for k, v in (e.get("dimensions") or {}).items(): dims[k + "_cm"] = num(v)
    gid = gal_names.get(e["collection"])
    artefacts.append(OrderedDict(
        artefact_id=aid, slug=slug, gem_number=int(e["gem_number"]),
        name={"en": e["name"], "ar": a.get("name")},
        alternative_names={"en": e.get("alt_names", []), "ar": a.get("alt_names", [])},
        gallery={"gallery_id": gid, "en": e["collection"], "ar": a.get("collection")},
        era={"era_id": ERA.get(e["period"]), "en": e["period"], "ar": a.get("period")},
        dynasty={"number": int(e["dynasty"]) if e.get("dynasty") else None, "ar": a.get("dynasty")},
        provenance={"region": {"en": e.get("region"), "ar": a.get("region")}, "area": {"en": e.get("area"), "ar": a.get("area")}},
        material={"en": e.get("material"), "ar": a.get("material")},
        dimensions=dims,
        description={"en": e.get("description"), "ar": a.get("description")},
        images=images,
        is_collection_highlight=slug in collection_highlights,
        source_url={"en": f"https://gem.eg/en/collection/artefacts/{slug}", "ar": f"https://gem.eg/ar/collection/artefacts/{slug}"},
        governance={"source": "Grand Egyptian Museum official website (gem.eg)", "publisher": "Grand Egyptian Museum",
                    "approval_status": "Draft", "language_status": {"en": "available", "ar": "available" if a.get("description") else "missing"},
                    "owner_reviewer": None, "updated_at": RET, "rights": "© Grand Egyptian Museum. No open licence stated; for internal project use. Confirm reuse rights before public release."}))
slug2id = {x["slug"]: x["artefact_id"] for x in artefacts}
for g in galleries: g["highlight_artefact_ids"] = [slug2id[s] for s in g.pop("highlight_artefact_slugs") if s in slug2id]

eras = OrderedDict()
for x in artefacts:
    k = x["era"]["era_id"]
    eras.setdefault(k, {"era_id": k, "name": {"en": x["era"]["en"], "ar": x["era"]["ar"]}, "dynasties": set(), "artefact_ids": []})
    if x["dynasty"]["number"]: eras[k]["dynasties"].add(x["dynasty"]["number"])
    eras[k]["artefact_ids"].append(x["artefact_id"])
eras = [dict(v, dynasties=sorted(v["dynasties"])) for v in eras.values()]

wj("gem_website/artefacts.json", {"source": "https://gem.eg/en/collection/", "retrieved_at": gem["retrieved_at"], "count": len(artefacts), "artefacts": artefacts})
wj("gem_website/galleries.json", {"source": "https://gem.eg/en/collection/", "retrieved_at": gem["retrieved_at"], "count": len(galleries), "galleries": galleries})
wj("gem_website/eras.json", {"note": "Derived from the 'Period' field of the GEM artefact pages (only eras present in the 19 published artefacts).", "eras": eras})

# ---------- PNM ----------
LIC = "CC BY 4.0 — Persons and Names of the Middle Kingdom and early New Kingdom (PNM), A. Ilin-Tomich, Johannes Gutenberg University Mainz, https://pnm.uni-mainz.de, doi:10.5281/zenodo.1411391"
FIELD = {"Text": "text_type", "Script": "script", "Date": "date", "Origin": "origin", "Bibliography": "bibliography", "Alternative inv.": "alternative_inventory_numbers",
         "Erroneous inv.": "erroneous_inventory_numbers", "PM": "porter_moss_reference", "Type": "object_type", "Subtype": "object_subtype", "Material": "material",
         "Size": "size", "Provenance": "provenance", "Find group": "find_group", "Workshop": "workshop", "Produced at": "produced_at", "External links": "external_links", "Note": "note"}
by_id = OrderedDict()
for r in pnm["rows"]:
    o = by_id.get(r["id"])
    if o:
        if r["inv"] and r["inv"] not in o["gem_inventory_numbers"]: o["gem_inventory_numbers"].append(r["inv"])
        continue
    det = pnm["details"].get(str(r["id"]), {"fields": {}, "people": []})
    f = OrderedDict()
    for k, v in det["fields"].items():
        key = FIELD.get(k.split(" ", 1)[-1] if k.split(" ", 1)[0] in ("object", "text") and k not in FIELD else k, re.sub(r"\W+", "_", k.lower()).strip("_"))
        if key in f and f[key] != v: key = key + "_2"
        f[key] = v
    for k in ("alternative_inventory_numbers", "erroneous_inventory_numbers"):
        if k in f: f[k] = [s.strip() for s in f[k].split(";") if s.strip()]
    if "bibliography" in f: f["bibliography"] = [s.strip() for s in f["bibliography"].split("; ") if s.strip()]
    people = []
    for p in det["people"]:
        lab = p["label"]; role = re.findall(r"\((owner|patron|dedicator|donor|addressee|author)\)", lab)
        rels = [x for x in p["relations"] if not x.startswith(("Children", "Parents", "Siblings"))]
        people.append(OrderedDict(display=re.sub(r"\s*\((owner|patron|dedicator|donor|addressee|author)\)", "", lab).strip(), role=role[0] if role else None,
            gender=p["gender"], titles_and_names=p["titles_names"], relations=rels))
    by_id[r["id"]] = OrderedDict(
        pnm_object_id=r["id"], object_designation=r["object"], gem_inventory_numbers=[r["inv"]] if r["inv"] else [],
        summary=OrderedDict(type=r["type"] or None, material=r["material"] or None, size_mm=r["size_mm"] or None, text=r["text"] or None,
                            date=r["date"] or None, provenance=r["provenance"] or None, origin_or_production=r["origin"] or None, owner=r["owner"] or None),
        details=f, people=people, source_url=f"https://pnm.uni-mainz.de/inscription/{r['id']}",
        governance={"source": "PNM database (Johannes Gutenberg University Mainz)", "license": "CC BY 4.0", "approval_status": "Draft", "language_status": {"en": "available", "ar": "missing"}, "updated_at": RET})
objs = list(by_id.values())
coll = {"pnm_collection_id": 266, "short_name": "GEM", "full_name": "Grand Egyptian Museum", "name_local": "المتحف المصري الكبير", "location": "Cairo",
        "inscribed_objects_in_database": 252, "list_rows": len(pnm["rows"]), "unique_objects_extracted": len(objs), "website": "https://www.visit-gem.com/en/home",
        "references": {"trismegistos_collection_id": "4356", "thot_id": "thot-4030"}, "source_url": "https://pnm.uni-mainz.de/collection/266",
        "license": LIC, "retrieved_at": pnm["retrieved_at"],
        "transliteration_note": "Names, titles and owners are in Egyptological transliteration (Unicode: ꜣ ꜥ ḥ ḫ ẖ š ḏ ṯ ⸗). Dates use Egyptological dynasty/reign notation; SIP = Second Intermediate Period, MFR = Middle Egypt/Fayum region code used by PNM."}
wj("pnm_mainz/collection.json", coll)
wj("pnm_mainz/inscribed_objects.json", {"collection": coll, "count": len(objs), "objects": objs})
wl("pnm_mainz/inscribed_objects.jsonl", objs)

# ---------- training: RAG chunks ----------
chunks = []
def ch(cid, chunk_no, loc, title, text, meta):
    chunks.append(OrderedDict(chunk_id=f"{cid}#{loc}-{chunk_no}", content_id=cid, locale=loc, title=title, text=text, **meta))
L = {"en": {"gal": "Gallery", "era": "Period", "dyn": "Dynasty", "num": "GEM number", "reg": "Provenance", "mat": "Material", "dim": "Dimensions"},
     "ar": {"gal": "المجموعة", "era": "الحقبة", "dyn": "الأسرة", "num": "رقم الأثر", "reg": "المنشأ", "mat": "مادة الصنع", "dim": "الأبعاد"}}
DIMN = {"en": {"height_cm": "height", "width_cm": "width", "length_cm": "length", "diameter_cm": "diameter", "depth_cm": "depth"},
        "ar": {"height_cm": "الارتفاع", "width_cm": "العرض", "length_cm": "الطول", "diameter_cm": "القطر", "depth_cm": "العمق"}}
for x in artefacts:
    for loc in ("en", "ar"):
        if not x["description"][loc]: continue
        l = L[loc]; dn = x["dynasty"]["number"] if loc == "en" else x["dynasty"]["ar"]
        facts = [f"{l['num']}: {x['gem_number']}", f"{l['gal']}: {x['gallery'][loc]}", f"{l['era']}: {x['era'][loc]}"]
        if dn: facts.append(f"{l['dyn']}: {dn}")
        prov = ", ".join(v for v in (x["provenance"]["area"][loc], x["provenance"]["region"][loc]) if v)
        if prov: facts.append(f"{l['reg']}: {prov}")
        if x["material"][loc]: facts.append(f"{l['mat']}: {x['material'][loc]}")
        if x["dimensions"]: facts.append(f"{l['dim']}: " + ", ".join(f"{DIMN[loc][k]} {v:g} {'cm' if loc=='en' else 'سم'}" for k, v in x["dimensions"].items()))
        text = f"{x['name'][loc]}\n" + "\n".join(facts) + "\n\n" + x["description"][loc]
        ch(x["artefact_id"], 1, loc, x["name"][loc], text, {"content_type": "artefact", "era_id": x["era"]["era_id"], "gallery_id": x["gallery"]["gallery_id"],
           "source_url": x["source_url"][loc], "source": "gem.eg", "approval_status": "Draft"})
for g in galleries:
    for t in g["themes"]:
        for loc in ("en", "ar"):
            if t["description"][loc]:
                ch(t["theme_id"], 1, loc, f"{g['name'][loc]} — {t['title'][loc]}", f"{g['name'][loc]} — {t['title'][loc]}\n\n{t['description'][loc]}",
                   {"content_type": "gallery_theme", "era_id": None, "gallery_id": g["gallery_id"], "source_url": t["source_url"][loc], "source": "gem.eg", "approval_status": "Draft"})
for o in objs:
    s, d = o["summary"], o["details"]
    parts = [f"{o['object_designation']} (Grand Egyptian Museum" + (f", GEM inv. {', '.join(o['gem_inventory_numbers'])}" if o["gem_inventory_numbers"] else "") + ")"]
    for lab, v in (("Object type", " — ".join(v for v in (d.get("object_type") or s["type"], d.get("object_subtype")) if v)), ("Material", s["material"]), ("Size", d.get("size")),
                   ("Text", s["text"]), ("Script", d.get("script")), ("Date", d.get("date") or s["date"]), ("Provenance", d.get("provenance") or s["provenance"]),
                   ("Origin", d.get("origin") or s["origin_or_production"]), ("Find group", d.get("find_group")), ("Workshop", d.get("workshop")), ("Owner", s["owner"])):
        if v: parts.append(f"{lab}: {v}")
    if o["people"]:
        parts.append("People named: " + "; ".join(p["display"] + (f" ({p['role']})" if p["role"] else "") for p in o["people"]))
    ch(f"pnm-{o['pnm_object_id']}", 1, "en", o["object_designation"], "\n".join(parts),
       {"content_type": "inscribed_object", "era_id": "middle-kingdom-to-early-new-kingdom", "gallery_id": None, "source_url": o["source_url"], "source": "pnm.uni-mainz.de (CC BY 4.0)", "approval_status": "Draft"})
wl("training/rag_chunks.jsonl", chunks)

# ---------- training: grounded QA ----------
qa = []
def q(cid, loc, question, answer, src, kind):
    qa.append(OrderedDict(id=f"qa-{len(qa)+1:05d}", content_id=cid, locale=loc, task=kind, question=question, answer=answer,
        evidence=[{"content_id": cid, "chunk_id": f"{cid}#{loc}-1", "locale": loc}], citations=[{"source_url": src}], expected_specialist="era_historian", expected_guard_decision="allow"))
for x in artefacts:
    n_en, n_ar = x["name"]["en"], x["name"]["ar"]; se, sa = x["source_url"]["en"], x["source_url"]["ar"]; i = x["artefact_id"]
    q(i, "en", f"What period does the {n_en} date to?", f"The {n_en} dates to the {x['era']['en']}" + (f", Dynasty {x['dynasty']['number']}." if x["dynasty"]["number"] else "."), se, "fact_lookup")
    q(i, "en", f"What is the {n_en} made of?", f"It is made of {x['material']['en'].lower() if x['material']['en'] else 'an unrecorded material'}.", se, "fact_lookup")
    q(i, "en", f"Where in the Grand Egyptian Museum is the {n_en} displayed?", f"It is part of the {x['gallery']['en']} collection.", se, "fact_lookup")
    prov = ", ".join(v for v in (x["provenance"]["area"]["en"], x["provenance"]["region"]["en"]) if v)
    if prov: q(i, "en", f"Where was the {n_en} found?", f"Its recorded provenance is {prov}.", se, "fact_lookup")
    q(i, "en", f"Tell me about the {n_en}.", x["description"]["en"], se, "description")
    if n_ar and x["description"]["ar"]:
        q(i, "ar", f"إلى أي حقبة يعود {n_ar}؟", f"يعود {n_ar} إلى {x['era']['ar']}" + (f"، الأسرة {x['dynasty']['ar']}." if x["dynasty"]["ar"] else "."), sa, "fact_lookup")
        if x["material"]["ar"]: q(i, "ar", f"مما صُنع {n_ar}؟", f"صُنع من {x['material']['ar']}.", sa, "fact_lookup")
        q(i, "ar", f"أين يُعرض {n_ar} في المتحف المصري الكبير؟", f"يُعرض ضمن مجموعة {x['gallery']['ar']}.", sa, "fact_lookup")
        q(i, "ar", f"حدثني عن {n_ar}.", x["description"]["ar"], sa, "description")
for o in objs:
    cid = f"pnm-{o['pnm_object_id']}"; s, d = o["summary"], o["details"]
    if s["date"]: q(cid, "en", f"What date is given for {o['object_designation']}?", f"PNM dates {o['object_designation']} to {d.get('date') or s['date']}.", o["source_url"], "fact_lookup")
    if s["owner"]: q(cid, "en", f"Who is the owner named on {o['object_designation']}?", f"The owner is recorded (in transliteration) as {s['owner']}.", o["source_url"], "fact_lookup")
    if s["provenance"]: q(cid, "en", f"Where does {o['object_designation']} come from?", f"Its provenance is {d.get('provenance') or s['provenance']}.", o["source_url"], "fact_lookup")
wl("training/qa_grounded.jsonl", qa)

# ---------- images index ----------
wj("images/images_index.json", {"count": len(img_index), "rights": "© Grand Egyptian Museum; no open licence stated. Internal project use; confirm rights before publishing.", "images": list(img_index.values())})
print(json.dumps({"artefacts": len(artefacts), "galleries": len(galleries), "themes": sum(len(g["themes"]) for g in galleries), "eras": len(eras),
                  "pnm_objects": len(objs), "people": sum(len(o["people"]) for o in objs), "chunks": len(chunks), "qa": len(qa), "images": len(img_index)}))
