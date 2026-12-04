# Artifact-to-Image Mapping Report (Implemented)

## 1. Inspected Sources
- **Artifact Data:** `back/app/seed_explore.py` (`_ARTEFACTS`, 3 demo artefacts).
- **Image Dataset:** `data/Grand Egyptian Museum Augment.coco/test/_annotations.coco.json` (63 images, 6 COCO categories).
- **Frontend:** `front/src/features/explore/ArtefactsPage.tsx` (exported as `Explore` in `front/src/features/explore/index.ts`, wired to `Artefacts & eras` tab in `App.tsx`).

## 2. Implementation Summary
- **Static Image Serving:** Mounted `data/Grand Egyptian Museum Augment.coco/test` at `/api/v1/artefact-images` in `back/app/main.py` (no image files copied or duplicated).
- **Total artifact records:** 3
- **Correctly linked images:** 1
  - `standing-statue-of-king-thutmose-iii` (`Standing Statue of King Thutmose III`) → `/api/v1/artefact-images/IMG_5742-Medium_jpeg.rf.MwrlcD004vMiU6XSwmCG.jpg` (`200 OK`, `image/jpeg`).
- **Ambiguous mappings (left unmapped):** 1 (`colossal-statue-of-ramesses-ii` vs COCO `Statue of Ramesses II`).
- **Unmatched artifacts (graceful fallback):** 1 (`seated-statue-of-goddess-sekhmet` — renders `"No image available"` placeholder).
- **Duplicate mappings:** 0
