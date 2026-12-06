"""Structured logging setup.

Every record is written to stdout as one JSON object (``LOG_FORMAT=json``, default) or as a human readable line
(``LOG_FORMAT=text``). Values passed through ``extra=`` and the current request id are added as fields.
"""
import contextvars
import datetime
import json
import logging
import sys
from typing import Optional, TextIO

from config import Config

request_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("request_id", default=None)

# Attributes every LogRecord has; anything else on a record came from `extra=` and is logged as a field
# (plus uvicorn's ANSI colored copy of the message)
_RESERVED_ATTRIBUTES = set(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {
    "message", "asctime", "taskName", "color_message"}
_HANDLER_MARKER = "_european_exchange_api_handler"
UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


def _extra_fields(record: logging.LogRecord) -> dict:
    return {key: value for key, value in vars(record).items()
            if key not in _RESERVED_ATTRIBUTES and not key.startswith("_")}


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.datetime.fromtimestamp(record.created, tz=datetime.timezone.utc)
            .isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update({key: value for key, value in _extra_fields(record).items() if value is not None})
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    def __init__(self):
        super().__init__("%(asctime)s %(levelname)-8s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        fields = " ".join(f"{key}={value}" for key, value in _extra_fields(record).items() if value is not None)
        return f"{line} [{fields}]" if fields else line


def configure_logging(level: Optional[str] = None, log_format: Optional[str] = None,
                      stream: Optional[TextIO] = None) -> None:
    """Installs the log handler (stdout by default) on the root logger. Safe to call more than once."""
    level = (level or Config.LOG_LEVEL.value or "INFO").upper()
    log_format = (log_format or Config.LOG_FORMAT.value or "json").lower()

    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(TextFormatter() if log_format == "text" else JsonFormatter())
    handler.addFilter(RequestIdFilter())
    setattr(handler, _HANDLER_MARKER, True)

    root = logging.getLogger()
    for existing in [h for h in root.handlers if getattr(h, _HANDLER_MARKER, False)]:
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    # Uvicorn installs its own handlers; route its records through the root handler instead. Its access log is
    # replaced by the request logging middleware, which includes the duration and the request id.
    for name in UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    # pymongo logs every command at DEBUG, which would flood the output when LOG_LEVEL=DEBUG
    logging.getLogger("pymongo").setLevel(max(logging.getLevelName(level), logging.INFO))
