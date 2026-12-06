import requests
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.health import router as health_router
from api.routes import router
from config import Config

app = FastAPI(title="European Exchange API",
              description="Euro foreign exchange reference rates published by the European Central Bank")
app.include_router(router)
app.include_router(health_router)


@app.exception_handler(ValueError)
def handle_value_error(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(requests.RequestException)
def handle_upstream_error(_: Request, exc: requests.RequestException) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": f"Upstream request failed: {type(exc).__name__}"})


if __name__ == "__main__":
    uvicorn.run(app, host=Config.HOST.value, port=int(Config.PORT.value))
