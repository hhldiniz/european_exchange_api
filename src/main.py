import logging
import re
import time
import uuid

import requests
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from api.health import router as health_router
from api.routes import router
from config import Config
from util.logging_config import configure_logging, request_id_var

configure_logging()
# Stable name whether the module runs as `main` (uvicorn CLI) or `__main__` (python main.py)
logger = logging.getLogger("api.access")

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
# Requests that would flood the logs (container healthchecks) are logged at DEBUG
_QUIET_PATHS = {"/health", "/health/ready"}

app = FastAPI(title="European Exchange API",
              description="Euro foreign exchange reference rates published by the European Central Bank")
app.include_router(router)
app.include_router(health_router)
# Rate lists are highly repetitive JSON (a one year range is ~1 MB, compressing ~10x); compress for clients that accept it
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    incoming_id = request.headers.get(REQUEST_ID_HEADER, "")
    request_id = incoming_id if _VALID_REQUEST_ID.match(incoming_id) else uuid.uuid4().hex
    token = request_id_var.set(request_id)
    start = time.perf_counter()
    fields = {"method": request.method, "path": request.url.path,
              "client_ip": request.client.host if request.client else None}
    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error while processing request",
                             extra={**fields, "duration_ms": round((time.perf_counter() - start) * 1000, 2)})
            response = JSONResponse(status_code=500, content={"detail": "Internal Server Error"})
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        level = logging.DEBUG if request.url.path in _QUIET_PATHS and response.status_code < 500 else logging.INFO
        logger.log(level, "Request completed",
                   extra={**fields, "status_code": response.status_code, "duration_ms": duration_ms})
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
    finally:
        request_id_var.reset(token)


@app.exception_handler(ValueError)
def handle_value_error(_: Request, exc: ValueError) -> JSONResponse:
    logger.info("Rejected request", extra={"error": str(exc)})
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(requests.RequestException)
def handle_upstream_error(_: Request, exc: requests.RequestException) -> JSONResponse:
    logger.warning("Upstream request failed", extra={"error_type": type(exc).__name__, "error": str(exc)})
    return JSONResponse(status_code=502, content={"detail": f"Upstream request failed: {type(exc).__name__}"})


if __name__ == "__main__":
    uvicorn.run(app, host=Config.HOST.value, port=int(Config.PORT.value), log_config=None)
