import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_api_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_failure_returns_503_without_leaking_details(client):
    class BrokenSession:
        def execute(self, _statement):
            raise OperationalError("SELECT 1", {}, Exception("secret-host refused connection"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()

    response = client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}


@pytest.mark.integration
def test_real_database_is_reachable(client):
    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"
