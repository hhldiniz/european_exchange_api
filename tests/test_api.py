import pytest
import requests
from fastapi.testclient import TestClient

from api.routes import get_currency_repository
from main import app


@pytest.fixture
def client(repository):
    app.dependency_overrides[get_currency_repository] = lambda: repository
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _rates(body):
    return {(item["currency_code"], item["historical_date"]): round(item["rate"], 6) for item in body}


def test_latest_defaults_to_euro(client):
    response = client.get("/latest")

    assert response.status_code == 200
    assert _rates(response.json()) == {("USD", "2024-12-02"): 1.2, ("BRL", "2024-12-02"): 6.0,
                                       ("EUR", "2024-12-02"): 1.0}


def test_latest_with_base_and_symbols(client):
    response = client.get("/latest", params={"base": "usd", "symbols": "brl, eur"})

    assert response.status_code == 200
    assert _rates(response.json()) == {("BRL", "2024-12-02"): 5.0, ("EUR", "2024-12-02"): round(1 / 1.2, 6)}


def test_history(client):
    response = client.get("/history", params={"start_at": "2024-01-01", "end_at": "2024-01-31", "symbols": "USD"})

    assert response.status_code == 200
    assert response.json() == [{"currency_code": "USD", "rate": 1.1, "historical_date": "2024-01-15",
                                "timestamp": response.json()[0]["timestamp"], "friendly_name": "USD"}]


def test_history_requires_dates(client):
    assert client.get("/history").status_code == 422


def test_history_rejects_invalid_date(client):
    assert client.get("/history", params={"start_at": "2024/01/01", "end_at": "2024-01-31"}).status_code == 422


def test_history_rejects_inverted_range(client):
    response = client.get("/history", params={"start_at": "2024-02-01", "end_at": "2024-01-01"})
    assert response.status_code == 400


def test_unknown_base_is_bad_request(client):
    response = client.get("/latest", params={"base": "XYZ"})

    assert response.status_code == 400
    assert "XYZ" in response.json()["detail"]


def test_invalid_base_format_is_rejected(client):
    assert client.get("/latest", params={"base": "EURO"}).status_code == 422


def test_currencies_proxies_xml(monkeypatch):
    class FakeResponse:
        content = b"<currencies/>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(requests, "get", lambda **_: FakeResponse())

    response = TestClient(app).get("/currencies")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    assert response.text == "<currencies/>"


def test_currencies_upstream_failure_is_bad_gateway(monkeypatch):
    def fail(**_):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(requests, "get", fail)

    assert TestClient(app).get("/currencies").status_code == 502


def test_openapi_lists_endpoints():
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    assert {"/latest", "/history", "/currencies", "/health", "/health/ready"} <= set(paths)


def test_currencies_are_cached(monkeypatch):
    calls = []

    class FakeResponse:
        content = b"<currencies/>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(requests, "get", lambda **_: calls.append(1) or FakeResponse())
    test_client = TestClient(app)

    assert [test_client.get("/currencies").status_code for _ in range(3)] == [200, 200, 200]

    assert len(calls) == 1


def test_currencies_serves_stale_copy_when_upstream_fails(monkeypatch):
    from api import routes

    def fail(**_):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(requests, "get", fail)
    monkeypatch.setattr(routes, "_currencies_cache", (0.0, b"<currencies>old</currencies>"))

    response = TestClient(app).get("/currencies")

    assert response.status_code == 200
    assert response.text == "<currencies>old</currencies>"


def test_gzip_applies_above_threshold(monkeypatch):
    rows = [{"currency_code": "USD", "rate": 1.0, "historical_date": "2024-01-01", "timestamp": 0.0,
             "friendly_name": "USD"}] * 100

    class FakeRepository:
        @staticmethod
        def get_latest(base, symbols):
            from model.currency import Currency
            return [Currency().from_dict(row) for row in rows]

    app.dependency_overrides[get_currency_repository] = lambda: FakeRepository()
    try:
        response = TestClient(app).get("/latest", headers={"Accept-Encoding": "gzip"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    assert len(response.json()) == 100
