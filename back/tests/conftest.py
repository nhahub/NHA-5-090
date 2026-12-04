"""Pytest test configuration and fixtures placeholder."""
import pytest
from fastapi.testclient import TestClient

from app.api.chat import get_idempotency_store, get_rate_limit_store, rate_limiter
from app.config import settings
from app.idempotency import AsyncInMemoryIdempotencyStore
from app.main import app
from app.rate_limit import AsyncInMemoryRateLimiter


@pytest.fixture
def client() -> TestClient:
    """Test client fixture."""
    store = AsyncInMemoryIdempotencyStore(window_seconds=settings.idempotency_window_seconds)
    rate_limiter.clear()
    app.dependency_overrides[get_idempotency_store] = lambda: store
    app.dependency_overrides[get_rate_limit_store] = lambda: AsyncInMemoryRateLimiter(rate_limiter)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    rate_limiter.clear()


@pytest.fixture(autouse=True)
def _hermetic_character_settings(monkeypatch):
    """Tests assume the shipped defaults; a developer's local back/.env (e.g. CHARACTER_RETRIEVAL_BACKEND=uc7) must not change them."""
    monkeypatch.setattr(settings, "character_retrieval_backend", "seed")
    monkeypatch.setattr(settings, "content_environment", "public")
    monkeypatch.setattr(settings, "uc7_embeddings", "none")
    monkeypatch.setattr(settings, "uc7_dev_index_drafts", False)

