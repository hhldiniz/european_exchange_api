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
- Optional variables: `API_PORT` (default `8080`), `MONGO_PORT` (default `27017`), `DB_NAME` (default `euroapi`).

### Running tests
> pytest

`pytest.ini` already adds `src/` to the import path.
