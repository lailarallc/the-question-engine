import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.routers import verdict


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def _empty_verdict_cache():
    """Each test starts and ends with no cached verdicts."""
    verdict._verdict_cache.clear()
    verdict._failed_at.clear()
    yield
    verdict._verdict_cache.clear()
    verdict._failed_at.clear()
