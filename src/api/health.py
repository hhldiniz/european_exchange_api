import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from util.db_connection import DatabaseConnection

logger = logging.getLogger(__name__)

DATABASE_PING_TIMEOUT_SECONDS = 2.0

router = APIRouter(prefix="/health", tags=["health"])


def get_database_connection() -> DatabaseConnection:
    return DatabaseConnection()


@router.get("", summary="Liveness check")
def liveness() -> dict[str, str]:
    """Answers as long as the process is serving requests. It does not touch external dependencies."""
    return {"status": "ok"}


@router.get("/ready", summary="Readiness check (MongoDB)", response_class=JSONResponse,
            responses={503: {"description": "MongoDB is not reachable or not configured"}})
def readiness() -> JSONResponse:
    try:
        # Created inside the try block: a missing configuration (e.g. DB_URI) must report 503, not crash with 500
        get_database_connection().ping(DATABASE_PING_TIMEOUT_SECONDS)
    except Exception as e:
        logger.warning("Database readiness check failed", extra={"error_type": type(e).__name__, "error": str(e)})
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": type(e).__name__})
    return JSONResponse(content={"status": "ok", "database": "ok"})
