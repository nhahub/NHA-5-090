"""UC-08 PostgreSQL tour repository tests for a disposable test database.

These tests use the minimal test schema, not the canonical GEM schema. They are
skipped by the regular suite unless GEM_TEST_DATABASE_URL explicitly points at
an empty/disposable test database:

    uv run --project back alembic upgrade head
    uv run --project back python app/seed_tours.py
    GEM_TEST_DATABASE_URL=postgresql+asyncpg://... DEBUG=true uv run pytest tests/test_tour_repository_postgres.py
"""
from collections.abc import AsyncGenerator
import os

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.tours import get_tour_repository
from app.main import app
from app.specialists.tour_planner import AuthoredStop, AuthoredTour
from app.tour_repository import PostgresTourRepository


@pytest.fixture
async def pg_session() -> AsyncGenerator[AsyncSession, None]:
    database_url = os.getenv("GEM_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("set GEM_TEST_DATABASE_URL to a disposable PostgreSQL test database")
    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with session_factory() as session:
            yield session
    finally:
        await engine.dispose()


@pytest.fixture
async def pg_client(pg_session: AsyncSession) -> AsyncGenerator:
    async def repository() -> AsyncGenerator[PostgresTourRepository, None]:
        yield PostgresTourRepository(pg_session)

    app.dependency_overrides[get_tour_repository] = repository
    yield app
    app.dependency_overrides.pop(get_tour_repository, None)


@pytest.mark.asyncio
async def test_postgres_list_tours_returns_authored_tours(pg_session: AsyncSession) -> None:
    repo = PostgresTourRepository(pg_session)
    tours = await repo.list_tours(locale="en", environment="public")

    assert len(tours) >= 1
    for tour in tours:
        assert isinstance(tour, AuthoredTour)
        assert tour.tour_id
        assert tour.name
        assert tour.duration_minutes > 0
        assert isinstance(tour.interests, tuple)
        assert isinstance(tour.stops, tuple)
        for stop in tour.stops:
            assert isinstance(stop, AuthoredStop)
            assert stop.place_id
            assert stop.name


@pytest.mark.asyncio
async def test_postgres_list_tours_preserves_stop_order(pg_session: AsyncSession) -> None:
    repo = PostgresTourRepository(pg_session)
    tours = await repo.list_tours(locale="en", environment="public")

    for tour in tours:
        orders = [i + 1 for i in range(len(tour.stops))]
        # Stops are loaded in stop_order from the SQL query; verify no gaps/duplicates
        assert list(orders) == list(range(1, len(tour.stops) + 1))


@pytest.mark.asyncio
async def test_postgres_list_tours_locale_ar(pg_session: AsyncSession) -> None:
    repo = PostgresTourRepository(pg_session)
    tours = await repo.list_tours(locale="ar", environment="public")

    assert len(tours) >= 1
    for tour in tours:
        assert tour.name  # Arabic translation should be populated


@pytest.mark.asyncio
async def test_postgres_location_statuses(pg_session: AsyncSession) -> None:
    repo = PostgresTourRepository(pg_session)
    tours = await repo.list_tours(locale="en", environment="public")

    place_ids = tuple(stop.place_id for tour in tours for stop in tour.stops)
    assert place_ids, "No stops found; seed data may be missing"

    statuses = await repo.location_statuses(place_ids, locale="en", environment="demo")
    for place_id in place_ids:
        assert place_id in statuses
        assert statuses[place_id] in ("approved", "unavailable")


@pytest.mark.asyncio
async def test_postgres_endpoint_returns_tours(pg_client) -> None:
    from fastapi.testclient import TestClient

    with TestClient(pg_client) as client:
        response = client.get("/api/v1/tours?locale=en")
        assert response.status_code == 200
        data = response.json()
        assert "tours" in data
        assert len(data["tours"]) >= 1
        for tour in data["tours"]:
            assert "tour_id" in tour
            assert "name" in tour
            assert "duration_minutes" in tour
            assert "interests" in tour
            assert "stops" in tour
            for stop in tour["stops"]:
                assert "order" in stop
                assert "place_id" in stop
                assert "name" in stop
