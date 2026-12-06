import pymongo.errors
from fastapi.testclient import TestClient

from api import health
from main import app

client = TestClient(app)


def test_liveness():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_with_database(database):
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_readiness_when_database_is_down(monkeypatch):
    class DownConnection:
        def ping(self, timeout_seconds):
            raise pymongo.errors.ServerSelectionTimeoutError("no servers")

    monkeypatch.setattr(health, "get_database_connection", lambda: DownConnection())

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "ServerSelectionTimeoutError"}


def test_readiness_when_database_is_not_configured(monkeypatch):
    def missing_configuration():
        raise RuntimeError("DB_URI environment variable must be set")

    monkeypatch.setattr(health, "get_database_connection", missing_configuration)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["database"] == "RuntimeError"
