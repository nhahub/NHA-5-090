# Tours Audit Report (UC-8 & UC-9)

## 1. Currently Implemented & Working
- **Backend:** `back/app/api/tours.py` (`GET /api/v1/tours`, `GET /api/v1/tours/{tour_id}`), `back/app/specialists/tour_planner.py`, `back/app/seed_tours.py`, `back/app/tour_repository.py`.
- **Frontend:** `front/src/features/tour/TourFollower.tsx` (tour selection, ordered stops, mark/remove visited, completion announcement, `localStorage` persistence for signed-out visitors, and authenticated `fetchTourProgress` / `updateTourProgress` + tour favourites).
- **Tests:** `tests/test_tour_planner.py` (13 passed), `tests/test_uc09_tour_endpoints.py` (10 passed), `front/tests/tour/tour.test.tsx` (7 passed).

## 2. Incomplete / Missing
- **PostgreSQL Tour Repository:** `tests/test_tour_repository_postgres.py` (5 tests) is skipped when PostgreSQL is unavailable; `seed_tours.py` is used by default.
- **Map Integration:** Stop `map_position` is `unavailable` in seed mode until map coordinates are populated in PostgreSQL.
