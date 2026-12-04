# GEM Smoke Test Report

**Execution Date:** 2026-12-04

## 1. Backend Smoke Tests (5 / 5 Passed)
Command (from `D:\GEM\back`):
```powershell
py -3.14 -m pytest -p no:cacheprovider -v `
  tests/test_basic.py::test_app_health `
  "tests/test_home_content.py::test_home_returns_localized_approved_content[en-ltr]" `
  tests/test_uc02_uc04_content_api.py::test_uc02_places_returns_empty_contract_until_content_backend_is_ready `
  tests/test_uc03_place_endpoint.py::test_uc3_tc01_main_flow_approved_place_and_neighbours `
  tests/e2e/test_uc10_chat_api.py::test_uc10_api_history_and_location_ok
```
Result: `5 passed, 1 warning in 0.80s`.

## 2. Frontend Smoke Tests (5 / 5 Passed)
Command (from `D:\GEM\front`):
```powershell
npx vitest run --reporter=verbose `
  tests/home/home.test.tsx `
  tests/places/place-detail.test.tsx `
  tests/chat/chat.test.tsx `
  tests/auth/account.test.tsx `
  tests/tour/tour.test.tsx `
  -t "shows a main image|UC3-FE-01|keeps citations|renders signed-in user|lists the stops"
```

## 3. Prerequisites
- Python 3.14 (`pytest`, FastAPI) in `back/`.
- Node.js + `npm ci` (`vitest`) in `front/`.
- No external services, OIDC credentials, or HTTPS setup required.
