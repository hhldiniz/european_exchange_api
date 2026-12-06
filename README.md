## Exchange Api 
Api based on exchange.io api functionalities made from scratch. You can found more about this api on [Exchange Rates Api Site](https://exchangeratesapi.io/)

### Project structure
- `src/`: application code. Add it to `PYTHONPATH` (or use `--app-dir src`), because modules import each other from that root (e.g. `from repository.currency_repository import CurrencyRepository`)
    - `main.py`: FastAPI application
    - `api/`: routes and response schemas
    - `repository/`, `dao/`, `model/`: data access to MongoDB and the ECB rates
    - `util/`: database connection and providers, responses, helpers
- `tests/`: unit tests

### Requirements
- Python 3.11+ (CI runs 3.13)
### Instructions Development
- Install packages
    > pip install -r requirements-dev.txt
- Setting up envs
    - The application reads its configuration from these environment variables:
        ```
        HOST = "127.0.0.1"                   # address the server binds to (use 0.0.0.0 inside containers)
        PORT = "8080"
        ENVIRONMENT = "PROD"                 # any other value uses a local MongoDB at mongodb://localhost:27017
        DB_URI = "mongodb://host:27017"      # MongoDB connection string, required when ENVIRONMENT is PROD
        DB_USER = "user"                     # optional, if the credentials are not part of DB_URI
        DB_PASSWORD = "password"             # optional
        DB_NAME = "name"
        LOG_LEVEL = "INFO"                   # DEBUG, INFO, WARNING, ERROR
        LOG_FORMAT = "json"                  # json (one JSON object per line) or text (human readable)
        ```
### Running the API
> uvicorn --app-dir src main:app --reload

or, using `HOST` and `PORT`:
> cd src && python main.py

Interactive docs are served at `/docs` and the OpenAPI schema at `/openapi.json`.

| Endpoint | Query parameters | Description |
|---|---|---|
| `GET /latest` | `base` (default `EUR`), `symbols` (e.g. `USD,BRL`) | Rates of the latest available date |
| `GET /history` | `start_at`, `end_at` (`YYYY-MM-DD`, required), `base`, `symbols` | Rates for every date in the range |
| `GET /currencies` | | Currency list (XML) |
| `GET /health` | | Liveness: `200 {"status": "ok"}` while the process is serving requests |
| `GET /health/ready` | | Readiness: pings MongoDB (2 s timeout), `200` when reachable, otherwise `503` |

Invalid parameters return `400`/`422`, and upstream failures return `502`.

### Running with Docker
> docker build -t european-exchange-api .

> docker run -p 8080:8080 -e ENVIRONMENT=PROD -e DB_URI="mongodb://host:27017" -e DB_NAME=euroapi european-exchange-api

The image runs as a non-root user and listens on `0.0.0.0:$PORT` (default `8080`). Its healthcheck calls `/health`, which doesn't depend on MongoDB, so a database outage doesn't mark the container unhealthy. Use `/health/ready` for readiness probes. Pass the database settings with `-e` (or `--env-file .env`). Don't bake them into the image.

### Running with Docker Compose (API + MongoDB)
> docker compose up --build

This starts the API at `http://localhost:8080` (docs at `/docs`) and a `mongo:8` database.
- The API waits until MongoDB passes its healthcheck before starting.
- Data is stored in the `mongo-data` volume. Use `docker compose down -v` to wipe it.
- MongoDB runs without authentication and is published only on `127.0.0.1:27017`, so this stack is meant for local development.
- Optional variables: `API_PORT` (default `8080`), `MONGO_PORT` (default `27017`), `DB_NAME` (default `euroapi`), `LOG_LEVEL` (default `INFO`), `LOG_FORMAT` (default `json`).

### Logging
Logs go to stdout as one JSON object per line. Set `LOG_FORMAT=text` for a human-readable format during development.
- Each line has `timestamp`, `level`, `logger` and `message`, plus contextual fields such as `collection`, `records` or `error_type`.
- Each request is logged by `api.access` with `method`, `path`, `status_code`, `duration_ms` and `client_ip`.
- Every line logged while handling a request carries the same `request_id`. It is taken from the `X-Request-ID` header when the header is valid, otherwise generated, and returned in the response's `X-Request-ID` header.
- Requests to `/health` are logged at `DEBUG`, so container healthchecks stay out of the `INFO` logs. Database operations are also logged at `DEBUG`.

```json
{"timestamp": "2026-12-06T01:01:31.285+00:00", "level": "INFO", "logger": "api.access", "message": "Request completed", "method": "GET", "path": "/history", "client_ip": "127.0.0.1", "status_code": 400, "duration_ms": 9.23, "request_id": "demo-1"}
```

### Performance notes
- **Indexes:** the API creates the MongoDB indexes it relies on at first use: `currency (historical_date desc, currency_code)` and `cache (is_valid, timestamp desc)`. `createIndex` is idempotent and is allowed by the `readWrite` role.
- **Rate refresh:** rates are refreshed from the ECB at most once per hour. Each process remembers the cache expiry, so requests in between don't query the cache collection. Once the database holds recent data, refreshes download the 90-day file instead of the full ~8 MB history.
- **Currency list:** `/currencies` keeps the upstream list in memory for 24 h. If the upstream is unreachable, it serves the last copy.
- **Compression:** responses over 1 KB are gzip-compressed for clients that send `Accept-Encoding: gzip`.

### Running tests
> pytest

`pytest.ini` already adds `src/` to the import path.
