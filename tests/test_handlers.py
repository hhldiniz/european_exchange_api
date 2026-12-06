import json

from handlers import history
from handlers.currency import get_currencies


def _sns_event(message: dict) -> dict:
    return {"Records": [{"Sns": {"Message": json.dumps(message)}}]}


def test_history_handler_reads_sns_message(monkeypatch):
    received = {}

    def fake_latest(base, symbols):
        received.update(base=base, symbols=symbols)
        return "[]"

    monkeypatch.setattr(history, "get_currency_latest", fake_latest)

    response = history.get_history_lambda_handler(_sns_event({"action": "latest", "symbols": "usd, brl"}), None)

    assert response["statusCode"] == 200
    assert received == {"base": "EUR", "symbols": ["USD", "BRL"]}


def test_history_handler_direct_invocation(monkeypatch):
    received = {}

    def fake_history(base, start_at, end_at, symbols):
        received.update(base=base, start_at=start_at, end_at=end_at, symbols=symbols)
        return "[]"

    monkeypatch.setattr(history, "get_currency_history", fake_history)

    response = history.get_history_lambda_handler(
        {"action": "history", "base": "USD", "start_at": "2024-01-01", "end_at": "2024-01-31"}, None)

    assert response["statusCode"] == 200
    assert received == {"base": "USD", "start_at": "2024-01-01", "end_at": "2024-01-31", "symbols": None}


def test_history_handler_missing_dates_is_bad_request():
    response = history.get_history_lambda_handler({"action": "history"}, None)
    assert response["statusCode"] == 400


def test_history_handler_unknown_action_is_bad_request():
    assert history.get_history_lambda_handler({"action": "foo"}, None)["statusCode"] == 400


def test_get_currencies_body_key(monkeypatch):
    import requests

    class FakeResponse:
        content = b"<currencies/>"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(requests, "get", lambda **_: FakeResponse())

    response = get_currencies({}, None)

    assert response["statusCode"] == 200
    assert response["body"] == {"currencies": "<currencies/>"}
