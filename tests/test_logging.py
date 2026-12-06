import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from api import routes
from main import app
from util.logging_config import configure_logging


@pytest.fixture
def log_output():
    stream = io.StringIO()
    configure_logging(level="DEBUG", log_format="json", stream=stream)

    def records():
        return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]

    yield records
    configure_logging()


def test_json_formatter_includes_extra_fields_and_exception(log_output):
    logger = logging.getLogger("tests.logging")
    logger.info("Something happened", extra={"collection": "currency", "count": 3})
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        logger.exception("It failed")

    info, error = log_output()
    assert info["level"] == "INFO"
    assert info["logger"] == "tests.logging"
    assert info["message"] == "Something happened"
    assert info["collection"] == "currency" and info["count"] == 3
    assert "timestamp" in info and "request_id" not in info
    assert error["level"] == "ERROR"
    assert "RuntimeError: boom" in error["exception"]


def test_uvicorn_color_message_is_dropped(log_output):
    logging.getLogger("uvicorn.error").info("Started server process [%d]", 1,
                                            extra={"color_message": "Started server process [\x1b[36m%d\x1b[0m]"})
    (record,) = log_output()
    assert record["message"] == "Started server process [1]" and "color_message" not in record


def test_text_format_appends_fields():
    stream = io.StringIO()
    try:
        configure_logging(level="INFO", log_format="text", stream=stream)
        logging.getLogger("tests.logging").info("Hello", extra={"count": 2})
    finally:
        configure_logging()

    line = stream.getvalue().strip()
    assert "INFO" in line and "tests.logging: Hello" in line and "[count=2]" in line


def test_configure_logging_is_idempotent():
    root = logging.getLogger()
    configure_logging()
    configure_logging()
    assert sum(1 for h in root.handlers if getattr(h, "_european_exchange_api_handler", False)) == 1


def test_request_is_logged_with_request_id(log_output, monkeypatch):
    def fake_latest(base, symbols):
        logging.getLogger("tests.endpoint").info("Inside endpoint")
        return []

    class FakeRepository:
        get_latest = staticmethod(fake_latest)

    app.dependency_overrides[routes.get_currency_repository] = lambda: FakeRepository()
    try:
        response = TestClient(app).get("/latest", headers={"X-Request-ID": "abc-123"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "abc-123"
    records = log_output()
    inside = next(r for r in records if r["message"] == "Inside endpoint")
    completed = next(r for r in records if r["message"] == "Request completed")
    # The request id set by the middleware reaches code running in the threadpool
    assert inside["request_id"] == "abc-123"
    assert completed["request_id"] == "abc-123"
    assert completed["logger"] == "api.access"
    assert completed["method"] == "GET" and completed["path"] == "/latest"
    assert completed["status_code"] == 200 and completed["level"] == "INFO"
    assert isinstance(completed["duration_ms"], float)


def test_invalid_request_id_is_replaced(log_output):
    response = TestClient(app).get("/health", headers={"X-Request-ID": "bad id\nwith newline"})

    request_id = response.headers["X-Request-ID"]
    assert request_id != "bad id\nwith newline" and len(request_id) == 32
    completed = next(r for r in log_output() if r["message"] == "Request completed")
    # Healthcheck requests are logged at DEBUG to keep container healthchecks out of the INFO logs
    assert completed["level"] == "DEBUG" and completed["request_id"] == request_id


def test_unhandled_error_is_logged_and_returns_500(log_output):
    def broken():
        raise RuntimeError("unexpected")

    app.dependency_overrides[routes.get_currency_repository] = broken
    try:
        response = TestClient(app).get("/latest")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    records = log_output()
    error = next(r for r in records if r["message"] == "Unhandled error while processing request")
    assert error["level"] == "ERROR" and "RuntimeError: unexpected" in error["exception"]
    assert error["request_id"] == response.headers["X-Request-ID"]
    completed = next(r for r in records if r["message"] == "Request completed")
    assert completed["status_code"] == 500
