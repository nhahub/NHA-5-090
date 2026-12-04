# GEM agent training data (extracted 2026-11-27)

Sources:
1. https://gem.eg/en/collection/ (all galleries, themes and every artefact page linked from them, English + Arabic)
2. https://gem.eg/en/collection/main-galleries/artefacts/ ("View All" list: empty on the website, which shows "Coming soon, see the mobile app". Same for the other galleries' "View All" pages and the theme sub-pages.)
3. https://pnm.uni-mainz.de/collection/266 (all 253 list rows + every object detail page)

## Folder layout
| Path | Contents |
|---|---|
| `gem_website/artefacts.json` | 19 artefacts, bilingual: GEM number, gallery, era, dynasty, provenance, material, numeric dimensions (cm), description, images, source URLs, governance block (REQ27) |
| `gem_website/galleries.json` | 6 galleries, 15 themes (bilingual descriptions, banner image), highlight artefact IDs |
| `gem_website/eras.json` | 5 eras derived from artefact periods, with dynasties and artefact IDs |
| `pnm_mainz/collection.json` | PNM collection record for GEM (licence, Trismegistos/THOT IDs) |
| `pnm_mainz/inscribed_objects.json` / `.jsonl` | 252 unique inscribed objects (253 list rows; object 20821 has 2 GEM inv. nos.): summary, full detail fields, bibliography, 1,671 people with titles, names, gender, family relations |
| `training/rag_chunks.jsonl` | 320 retrieval chunks (`chunk_id`, `content_id`, `locale`, `text`, `era_id`, `gallery_id`, `source_url`, `approval_status`) matching the Era Historian evidence contract |
| `training/qa_grounded.jsonl` | 849 template-generated, source-grounded Q&A pairs (EN + AR) with evidence and citations, for evaluation or fine-tuning |
| `images/gem/artefacts/`, `images/gem/themes/` | 43 full-resolution photos (35 artefact, 8 theme banners), indexed in `images/images_index.json` (source URL, sha256) |
| `_raw/` | Untouched extraction bundles, so everything can be re-derived |
| `scripts/build_dataset.py` | `python3 build_dataset.py <dataset_root>` rebuilds everything from `_raw/` |

## Notes
- IDs: GEM artefacts `gem-<GEM number>`; PNM objects `pnm-<id>`; chunk IDs `<content_id>#<locale>-1`.
- Every record starts as `approval_status: "Draft"`. A reviewer must promote it (Demo Approved / Public Approved) before indexing, per the project's visibility matrix.
- PNM names and titles are in Egyptological transliteration (ꜣ ꜥ ḥ ḫ ẖ š ḏ ṯ ⸗). PNM has English only, so its `language_status.ar` is `missing`.
- QA answers are built only from extracted fields: no model-generated facts.

## Rights
- PNM: CC BY 4.0. Credit "Persons and Names of the Middle Kingdom and early New Kingdom, A. Ilin-Tomich, JGU Mainz, doi:10.5281/zenodo.1411391".
- GEM text and photos: © Grand Egyptian Museum, with no open licence stated. Fine for internal course and project training, but confirm rights before any public release.
