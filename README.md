# cheema-api-sample

Production-focused Python REST API starter built with `py-cheema-api`.

py-cheema-api documentation: https://pycheemaapi.devconsole.org/

Use this repository as a template for building and publishing your own API service with:
- layered project structure (`api`, `schemas`, `services`, `core`)
- environment-based configuration
- middleware stack (request IDs, logging, metrics, CORS, host validation, sessions, CSRF)
- auth examples (API key, bearer, JWT, OAuth2)
- API versioning (`/api/v1` deprecated next to `/api/v2`) with `Deprecation`/`Sunset`/`Link` headers
- RFC 9457 problem-details errors (`application/problem+json`)
- `Annotated` parameters and dependencies, with `Path()`/`Query()` constraints
- startup and shutdown in one `lifespan` context manager
- an orders service on SQLite with migrations, config files and profiles, route caching, feature flags,
  roles, an audit log, translations, events, retries and a circuit breaker, scheduled jobs and app commands
- ops endpoints and an admin dashboard under `/actuator`
- an MCP endpoint for AI agents, with tools from Databricks Genie, Snowflake Cortex and other MCP servers
- the production security check, security headers, signed webhooks, upload checks by content, safe outbound
  requests, guards for a language model, log redaction and a tamper-evident audit log
- HTML pages with Jinja2 templates, static files and `url_for()` links
- `cheema dev` / `cheema run` to serve the app
- API tests + lint-ready setup for CI

Requires **py-cheema-api 1.5.3** or newer, installed from PyPI. Python 3.11 to 3.15.

## 1. Quick Start

```powershell
python -m venv .venv
.venv\Scripts\activate
Copy-Item .env.example .env.dev
```

Install dependencies (choose one):

Option A (recommended for contributors, uses `pyproject.toml`):

```powershell
pip install -e ".[dev]"
```

Option B (requirements file workflow):

```powershell
pip install -r requirements.txt
```

Run in development:

```powershell
$env:APP_ENV = "dev"
cheema dev --app-dir src cheema_api_sample.main:app
```

`cheema dev` serves on `127.0.0.1:8000` and restarts when a `.py` file changes (add
`--reload-include "*.html"` to also restart on template edits; Jinja2 already picks up template changes
without a restart). `uvicorn --app-dir src cheema_api_sample.main:app --reload` still works too.

Home page (dev): `http://127.0.0.1:8000/`
API docs (dev): `http://127.0.0.1:8000/docs`

## 2. Project Layout

```text
src/cheema_api_sample/
  api/v1/routes/      # v1 HTTP endpoints (health, items, advanced)
  api/v2/routes/      # v2 HTTP endpoints (paged items, lookup, Location header, category tree, system info,
                      # orders, file uploads, carrier webhooks, an order assistant)
  api/versions.py     # app.include_version() for v1 and v2
  core/config.py      # env/config loading and validation
  core/app_config.py  # config/app*.toml loaded with profiles, bound to typed settings classes
  core/events.py      # app.on()/app.emit() listeners and the broadcast channel for live order events
  core/jobs.py        # durable job queue (order receipts) and the daily cron job
  core/ops.py         # audit log, actuator + admin dashboard, scheduled job, startup hook, app commands
  core/agents.py      # MCP endpoint for AI agents: order tools, ops tools, a resource, a prompt, and tools
                      # from Genie, Cortex and other MCP servers
  core/robots.py      # a small extension (app.use_extension) that serves /robots.txt
  core/security.py    # JWT staff login and the admin > staff > viewer role hierarchy
  core/lifespan.py    # startup/shutdown: values shared through app.state
  core/problems.py    # problem type URIs for RFC 9457 errors
  config/             # app.toml, app-dev.toml, app-prod.toml and banner.txt
  db/                 # SQLite database and versioned SQL migrations (db/migrations/V001__*.sql)
  locales/            # en/fr/es translations for the orders endpoints
  schemas/            # request/response models
  services/           # business logic layer (orders, a stand-in shipping carrier, language model guards)
  web/                # HTML pages: Jinja2 templates, static files, page routes
  public_site.py      # a second app mounted at /public: compression, response cache, in-memory job queue
  secure_app.py       # a small app with SecurityPolicy.strict(): every route needs auth unless @public
  main.py             # app setup + middleware + router mounting
tests/
```

## 3. Configuration

Configuration resolution order:
1. OS environment variables
2. `ENV_FILE` (if set)
3. `.env.<APP_ENV>` (default: `.env.dev`)

Important variables:
- `APP_ENV`: `dev` or `prod`
- `SESSION_SECRET`, `JWT_SECRET`, `DOCS_TOKEN`
- `ALLOWED_HOSTS`, `CORS_ALLOW_ORIGINS`
- `ENABLE_HTTPS_REDIRECT`, `COOKIE_HTTPS_ONLY`, `ENABLE_DOCS`
- `API_V1_PREFIX`, `API_V2_PREFIX`: where each API version is served
- `API_V1_DEPRECATED_ON`, `API_V1_SUNSET_ON` (ISO dates) and `API_V1_MIGRATION_URL`: mark v1 deprecated;
  leave empty to serve v1 as a normal version (the default in `.env.prod`)
- `PROBLEM_DETAILS`: `true` (default) for RFC 9457 errors, `false` for the `{"error": ..., "detail": ...}` shape
- `OPS_TOKEN`: the `x-ops-token` header value that opens the `/actuator` endpoints and the admin dashboard
- `WEBHOOK_SECRET`: the secret the carrier signs its webhooks with; two values separated by a comma while you rotate
- `AUDIT_CHAIN_KEY`: HMAC key for the audit log's chain; leave empty to chain with plain SHA-256
- `DATABRICKS_TOKEN`, `SNOWFLAKE_PAT`, `REMOTE_MCP_TOKEN`: tokens for the MCP servers named in `[mcp]`, when you
  turn them on
- `LOG_FORMAT`: empty for plain logs, or `json` (the default in `.env.prod`), `datadog`, `gcp` or another preset for one JSON
  line per log record, access lines included
- `BROADCAST_URL`: `memory://` (default) keeps live order events in one process; use `redis://host:6379/0`
  (`pip install "py-cheema-api[redis]"`) to share them across workers

App settings in `src/cheema_api_sample/config/`:
- `app.toml` holds the database path, order and shipping settings, the ops header and feature flags, plus
  `[limits]` (request timeout, body size, concurrency, requests per minute), `[uploads]` (folder, size and
  allowed types), `[jobs]` (workers, receipt retries), `[reports]` (when the daily report runs),
  `[mcp]` (the agent endpoint and the Genie, Cortex and other MCP servers it can offer) and `[assistant]`
  (which pages and links the order assistant may use)
- `app-dev.toml` and `app-prod.toml` are profiles layered on top, picked by `APP_ENV`
- any key can be overridden with an `APP_` environment variable, `__` between levels:
  `APP_ORDERS__KEEP_CANCELLED_DAYS=7`, `APP_DATABASE__PATH=/var/lib/sample/sample.db`
- each section is bound to a frozen dataclass at startup (`app.add_settings(..., strict=True)`),
  so a misspelled key or a wrong type stops the app with a clear message

Production safety:
- if `APP_ENV=prod`, startup fails when secrets (including `OPS_TOKEN` and `WEBHOOK_SECRET`) are weak/default
- `APP_ENV=prod` also turns on py-cheema-api's production mode (through the `prod` config profile), and
  `SecurityPolicy(startup_check="refuse")` in `main.py` stops the app on any unsafe setting it finds: a weak
  secret, CORS open to every site, public docs, an MCP endpoint without auth, debug mode
- docs/OpenAPI are disabled by default in production (`ENABLE_DOCS=false`)

## 4. Run for Production

Example local production-like run:

```powershell
$env:APP_ENV = "prod"
$env:ENV_FILE = ".env.prod"
cheema run --app-dir src cheema_api_sample.main:app --workers 2
```

`cheema run` uses production defaults: `0.0.0.0:8000`, no reload, proxy headers trusted.

Before you deploy, check the settings as production mode will (CI does this on every push):

```powershell
cheema security --app-dir src cheema_api_sample.main:app
```

It prints each finding with its fix and exits with code 1 when one would stop the app. Run with
`APP_ENV=dev` it lists the dev secrets and the public docs, which is expected. If a fix has to wait,
`CHEEMA_SECURITY_CHECK=warn` lets the app start and only logs the findings.

Recommended deployment pattern:
- run behind a reverse proxy / ingress (Nginx, Envoy, ALB, etc.)
- terminate TLS at the edge
- pass trusted proxy headers
- use a real session backend instead of in-memory storage
- keep the `data/` folder (SQLite databases and uploaded files) on a persistent volume, or switch to `PostgresDatabase`
- point a readiness probe at `GET /ready`: 503 while the database, the job store or the carrier is unavailable
  (with `ENABLE_HTTPS_REDIRECT=true`, have the probe send `X-Forwarded-Proto: https`; a 307 counts as ready)
- tune `[limits]` in `config/app.toml`: a slow handler answers 408, a large body 413, too many requests 429

Background jobs run inside the web process by default. To run them on their own, set
`APP_JOBS__WORKERS_IN_APP=false` for the web process and start a worker next to it:

```powershell
cheema worker --app-dir src cheema_api_sample.main:app
cheema worker --app-dir src cheema_api_sample.main:app --burst   # run what is due, then exit
```

The worker also runs the scheduled jobs (the cleanup and the daily report); a SQLite lock stops two
processes running the same one.

## 5. Quality Checks

```powershell
ruff check .
pytest -q
cheema security --app-dir src cheema_api_sample.main:app   # with production settings, see section 4
```

Export the OpenAPI document (for client generators or contract checks) and check the framework version:

```powershell
cheema openapi --app-dir src cheema_api_sample.main:app --output openapi.json
cheema --version
```

GitHub Actions CI is included at `.github/workflows/ci.yml`.

## 6. Included Endpoints

Pages (Jinja2 templates):
- `GET /` — HTML home page: API versions, health checks and items, all linked with `url_for()`
- `GET /items/{item_id}` — HTML page for one item
- `GET /static/site.css` — static files (`mount_static(..., name="static")`)

Core:
- `GET /admin/status` — ops status endpoint (route table, middleware stack, uptime); gated by the same `x-docs-token` header as `/docs`
- `GET /api/v1/health/`, `GET /api/v2/health/` — one handler serving both versions
- `GET /api/v1/items/` — supports `?limit=&offset=` pagination
- `POST /api/v1/items/`
- `GET /api/v2/items/` — `{"items": [...], "total": n, "next": "<url or null>"}`
- `GET /api/v2/items/{item_id}`
- `POST /api/v2/items/` — returns `201` with a `Location` header
- `POST /api/v2/categories/` — validates a nested category tree
- `GET /api/v2/system/info` — framework version, uptime and cache stats from values the lifespan created

Advanced examples:
- `GET /api/v1/advanced/whoami`
- `GET /api/v1/advanced/negotiate`
- `GET /api/v1/advanced/stream`
- `GET /api/v1/advanced/sse`
- `POST /api/v1/advanced/users`
- `GET /api/v1/advanced/secure/jwt`
- `WS /api/v1/advanced/ws/{name}` — echo with the `chat.v1` / `json.v1` subprotocols
- `WS /api/v1/advanced/ws-secure?token=...` — closes with 1008 when the token is missing
- `WS /api/v1/advanced/ws/room/{room}` — messages reach everyone in the room
- `GET /metrics`

Orders (py-cheema-api 1.1.0; `POST` calls need the `x-csrf-token` header, as the other forms do):
- `GET /api/v2/orders/` and `POST /api/v2/orders/` — list and place orders (`201` with a `Location` header)
- `GET /api/v2/orders/{order_id}` — one order; `status_text` follows `Accept-Language` (en, fr, es)
- `POST /api/v2/orders/{order_id}/cancel` — needs a staff JWT (`Authorization: Bearer ...` with a `staff` or `admin` role)
- `GET /api/v2/orders/summary` — cached for 30 seconds (5 in dev), with an `ETag`; placing or cancelling an order clears it
- `GET /api/v2/orders/export?format=csv` — CSV, JSON, NDJSON or XLSX download, behind the `order-export` feature flag
- `GET /api/v2/orders/{order_id}/shipping-quote` — calls the stand-in carrier with a timeout, retries and a circuit breaker
- `GET /api/v2/orders/events` — server-sent events for every order placed or cancelled
- `GET /api/v2/orders/settings` — the order settings bound from `config/app.toml`
- `GET /api/v2/orders/{order_id}/receipt` — the receipt a background job writes for each new order; 404 until it has run
- `GET /api/v2/orders/report?days=7` — daily sales; needs a JWT whose `scope` claim includes `orders:report`
- `WS /api/v2/orders/live?token=<JWT>` — order events as JSON; closes with 1008 when the token is missing, expired or invalid

Files (staff JWT and `x-csrf-token` needed):
- `POST /api/v2/files/` — multipart upload (`file` and an optional `note`); 413 over `[uploads] max_file_kb`, 415 for
  other types, and 415 when the file's bytes aren't the type it was sent as
- `GET /api/v2/files/{file_id}` — download with `ETag` and `Range` support (206), so a broken download can resume

Webhooks and the order assistant (py-cheema-api 1.2.1):
- `POST /api/v2/webhooks/carrier` — shipping updates signed with `WEBHOOK_SECRET` (`X-Signature`, `X-Timestamp`);
  400 without the headers, 401 for a wrong signature or an old timestamp, 409 for a replay; no CSRF token needed
- `POST /api/v2/assistant/prompt` — the prompt the app would send to a model; fetches `page_url` only from public https hosts
- `POST /api/v2/assistant/sql` — runs SQL a model wrote, only as one read-only SELECT on `orders` or `receipts`
- `POST /api/v2/assistant/reply` — a model's reply as safe HTML with secrets hidden, and its links checked
  (staff JWT and `x-csrf-token` needed for all three)

Public pages (`/public`, a mounted app):
- `GET /public/welcome?lang=fr` — an HTML page, compressed and cached for 30 seconds
- `GET /public/time` — a value the handler caches in the same store
- `POST /public/newsletter` — signs up an address and queues a welcome email on an in-memory job queue (`202`)
- `GET /public/newsletter/jobs/{job_id}` — where that job stands
- `GET /public/context` — request details built with `ClassDepends`; sent as `Cache-Control: private`
- `GET /robots.txt` — from a small extension

Readiness:
- `GET /ready` — 200 when the database, the job store and the carrier circuit are fine, 503 otherwise

Ops (`/actuator`):
- `GET /actuator/health` — public, for load balancers; `/actuator/health/liveness` and `/readiness` too
- `GET /actuator/admin` — admin dashboard; it asks for the ops token and reads everything below with it
- `info`, `metrics`, `prometheus`, `loggers`, `env` (secrets masked), `mappings`, `startup`, `scheduledtasks`,
  `circuitbreakers`, `features`, `auditevents`, `migrations`, `threaddump` — all need the `x-ops-token` header

## 7. py-cheema-api 1.0.3 Features in This Sample

| Feature | Where to look |
|---|---|
| Run command: `cheema dev` / `cheema run` | Quick Start, section 4, `Dockerfile` |
| `url_for()` / `url_path_for()` | `api/v2/routes/items.py` (`next` link, `Location` header), `web/templates/*.html` |
| `Jinja2Templates` | `web/templating.py` (with a context processor), `web/routes.py`, `web/templates/` |
| Problem details (RFC 9457) | `Cheema(problem_details=...)` in `main.py`, `core/problems.py`, `HTTPError(..., problem_type=...)` |
| API versioning | `api/versions.py` (`app.include_version()`), `api/v1/router.py`, `api/v2/router.py` |

API versioning:
- Each version's routers are registered with `app.include_version("v1", router, prefix="/api/v1", ...)`.
- Route names get a version prefix (`url_for("v2:get_item", item_id=1)`) and OpenAPI operation ids a
  `v1_`/`v2_` prefix, so both versions can have a `list_items` endpoint.
- With the dates in `.env.dev`, every v1 response carries:

```text
Deprecation: @1796083200
Sunset: Wed, 30 Jun 2027 00:00:00 GMT
Link: <https://example.com/docs/migrate-to-v2>; rel="deprecation"; type="text/html"
```

Problem details: every error (including 404s for unknown routes, validation errors and middleware
rejections) is `application/problem+json`:

```json
{
  "type": "https://example.com/problems/item-not-found",
  "title": "Not Found",
  "status": 404,
  "detail": "Item not found",
  "instance": "/api/v2/items/42",
  "item_id": 42
}
```

### New in py-cheema-api 1.0.4

| Feature | Where to look |
|---|---|
| `from __future__ import annotations` in route and model modules | `schemas/`, `api/v*/routes/`, `web/routes.py` |
| Self-referencing models (`children: list[Category]`) | `schemas/category.py`, `api/v2/routes/categories.py` |

Upgrading your own project from 1.0.3? Read the
[upgrade notes](https://pycheemaapi.devconsole.org/docs/releases/#upgrading-from-103-or-earlier): if you use string
annotations, validation that used to be skipped now runs.

### New in py-cheema-api 1.0.5

| Feature | Where to look |
|---|---|
| `Annotated` parameters and reusable aliases (`ItemId = Annotated[int, Path(ge=1)]`) | `api/v2/routes/items.py`, `api/v1/routes/advanced.py` (`hello`, `search`) |
| `Annotated` dependency aliases (`UserAgent = Annotated[str, Depends(get_user_agent)]`) | `api/v1/routes/advanced.py`, `api/v2/routes/system.py` |
| `Path()` and `ge`/`le`/`min_length`/`max_length`/`pattern` on markers (`422` when broken, shown in OpenAPI) | `api/v2/routes/items.py` (`limit`, `offset`, `item_id`), `advanced.py` (`x-trace-id` header) |
| `response: Response` to set headers while returning plain data (so `response_model` still applies) | `create_item` in `api/v2/routes/items.py` (`Location` header) |
| `from cheema import status` | `api/v2/routes/items.py`, `api/v1/routes/advanced.py` |
| `Cheema(lifespan=...)`; a yielded dict becomes `app.state` | `core/lifespan.py`, read with `app_state_dependency()` in `api/v2/routes/system.py` |
| `MemoryCache` LRU eviction, `sweep_interval=`, `get_or_set()` once per key, `stats()` | `core/lifespan.py`, `api/v2/routes/system.py` |
| App metadata: `description`, `summary`, `contact`, `license_info`, `openapi_tags` | `Cheema(...)` in `main.py` |
| `app.openapi()`, `cheema openapi` and `cheema --version` | section 5, `.github/workflows/ci.yml`, `tests/test_v105_features.py` |

Tests that need the lifespan's values enter the client: `with TestClient(app) as client: ...`. A client used
without `with` doesn't run startup or shutdown.

Upgrading your own project from 1.0.4? Read the
[upgrade notes](https://pycheemaapi.devconsole.org/docs/releases/#upgrading-from-104-or-earlier): apps mounted with
`app.mount()` now get startup and shutdown, and Starlette-based ones get the full path.

### New in py-cheema-api 1.1.0

The orders service (`api/v2/routes/orders.py`) shows most of 1.1.0 working together. None of it needs another
server: the database, audit log and scheduler lock are SQLite files in `data/`.

| Feature | Where to look |
|---|---|
| Config files with profiles, `APP_` overrides and typed settings (`load_config`, `app.add_config`, `app.add_settings`, `use_settings`) | `config/`, `core/app_config.py`, `main.py`, `GET /api/v2/orders/settings` |
| SQLite database with pooled connections and transactions (`SQLiteDatabase`, `use_database(transaction=True)`) | `db/database.py`, `services/order_service.py` |
| SQL migrations run at startup, with down scripts (`app.add_migrations`, `cheema migrate status`) | `db/migrations/`, `main.py` |
| Route caching with tags and an `ETag` (`RouteCache`, `app.cache.invalidate`) | `order_summary` and `create_order` in `api/v2/routes/orders.py` |
| File exports (`table_response`: CSV, JSON, NDJSON, XLSX) | `export_orders` in `api/v2/routes/orders.py` |
| Feature flags from config, with a percentage rollout (`require_feature`, `app.features`) | `[features]` in `config/app.toml`, `export_orders`, `create_order` |
| JWT roles with a hierarchy (`jwt_auth`, `require_roles`, `RoleHierarchy`) | `core/security.py`, `cancel_order` |
| Audit log in SQLite and the log (`AuditLog`, `app.audit`) | `core/ops.py`, `create_order`, `cancel_order`, `GET /actuator/auditevents` |
| Translations with plurals (`app.add_translations`, `use_translator`) | `locales/`, `get_order`, `list_orders` |
| Events and live updates (`app.on`, `app.emit`, `Broadcast`, `broadcast.sse`) | `core/events.py`, `GET /api/v2/orders/events` |
| Timeout, retry, circuit breaker and bulkhead decorators | `services/carrier.py`, `shipping_quote`, `order_summary` |
| Actuator endpoints and the admin dashboard (`app.add_actuator`) | `core/ops.py`, `/actuator/admin` |
| Scheduled jobs with a lock, so only one worker runs each (`Scheduler`, `SQLiteLock`, `app.every`) | `purge_cancelled_orders` in `core/ops.py` |
| Startup banner, `after_startup` hook and app commands (`@app.command`) | `config/banner.txt`, `core/ops.py` |
| Structured access logs (`Cheema(log_format="json")`) | `LOG_FORMAT` in `.env.prod`, `main.py` |

App commands run with the app's database and settings:

```powershell
cheema cmd --app-dir src --app cheema_api_sample.main:app seed-orders --count 25 --customer demo
cheema cmd --app-dir src --app cheema_api_sample.main:app purge-orders --days 7
cheema migrate status --app-dir src --app cheema_api_sample.main:app
```

The shipping carrier in `services/carrier.py` is a stand-in that can be told to fail or slow down, so the
tests can show retries, timeouts and the circuit breaker opening. Replace it with your real carrier client and
keep the decorators.

Upgrading your own project from 1.0.6? Read the
[upgrade notes](https://pycheemaapi.devconsole.org/docs/releases/#upgrading-from-106). In this sample the
only change was the access log: with `log_format` set, py-cheema-api writes its own line per request, so
`main.py` quiets uvicorn's access log and skips the sample's own print line.

### New in py-cheema-api 1.1.1

1.1.1 is a security release. The sample ran on it unchanged; it now also passes `allowed_hosts` to the HTTPS
redirect, and `tests/test_v111_features.py` shows the new defaults working here.

| What changed in 1.1.1 | What it means for this sample |
|---|---|
| A JWT with no `exp` claim gets a 401 | Issue staff tokens with an expiry, as `make_token()` in the tests does. `cancel_order` refuses a token without one |
| CSV exports put a `'` in front of cells that start with `=`, `+`, `-` or `@` | `GET /api/v2/orders/export?format=csv` writes a customer named `=1+2` as `'=1+2`, so a spreadsheet won't run it. JSON and NDJSON keep the value as sent |
| `CORSMiddleware(allow_credentials=True)` stops at startup with `allow_origins` set to `["*"]` | Keep `CORS_ALLOW_ORIGINS` a list of your own origins; `*` now fails at startup |
| Session cookies made by 1.1.0 aren't accepted | People signed in through `/api/v1/advanced/session/login` sign in again once |
| `HTTPSRedirectMiddleware` answers a malformed `Host` with a 400 and takes `allowed_hosts` | `main.py` passes `ALLOWED_HOSTS`, so the redirect only goes to your own hosts |
| The `/docs` and `/redoc` pages load pinned Swagger UI and ReDoc versions | Nothing to change |

Upgrading your own project from 1.1.0? Read the
[upgrade notes](https://pycheemaapi.devconsole.org/docs/releases/#upgrading-from-110).

### Uploads, background jobs, scopes and limits

These use features py-cheema-api already had that the sample didn't show before.

| Feature | Where to look |
|---|---|
| File uploads: `UploadFile = File()`, `Form()`, size limits (`multipart_max_file_size`) | `api/v2/routes/files.py`, `[uploads]` in `config/app.toml`, `tests/test_files.py` |
| Downloads with `FileResponse`: `ETag`, `Accept-Ranges`, `206` for `Range` | `GET /api/v2/files/{file_id}` |
| Durable jobs: `JobQueue(SQLiteJobStore(...))`, `RetryPolicy`, idempotency keys, `app.add_job_queue()` | `core/jobs.py`; each order queues a `send_receipt` job, `tests/test_jobs.py` |
| `cheema worker` and `--burst` | Section 4; `test_cheema_worker_runs_the_jobs_when_the_app_does_not` |
| Cron jobs: `@app.cron("0 2 * * *", timezone="UTC")` | `daily-sales-report` in `core/jobs.py`, `[reports]` in `config/app.toml` |
| Scope checks: `require_scopes("orders:report", user=staff_auth)` | `GET /api/v2/orders/report`, `tests/test_scopes_websockets.py` |
| JWT checks on WebSockets: `websocket_jwt_auth()` | `WS /api/v2/orders/live` |
| WebSocket tests with `AsyncTestClient.websocket_connect()` | `tests/test_scopes_websockets.py` |
| Request timeout, body size and concurrency limits (`Cheema(request_timeout=..., max_body_bytes=..., max_concurrency=...)`) | `main.py`, `[limits]` in `config/app.toml`, `tests/test_limits.py` |
| Rate limiting: `RateLimitMiddleware` (429 with `Retry-After`) | `main.py` |
| Readiness route: `app.add_readiness_route("/ready", extra_checks=...)` | `main.py`, `GET /ready` |

Try the upload and a resumed download. `make_token()` in the tests shows how to make a staff token, and
`curl -c cookies.txt http://localhost:8000/api/v1/advanced/whoami` returns the CSRF token:

```powershell
curl -F "file=@notes.txt;type=text/plain" -F "note=March invoice" -H "Authorization: Bearer $TOKEN" -H "x-csrf-token: $CSRF" -b cookies.txt http://localhost:8000/api/v2/files/
curl -H "Authorization: Bearer $TOKEN" -H "Range: bytes=100-" http://localhost:8000/api/v2/files/<id>
```

### New in py-cheema-api 1.2.0: tools for AI agents

`core/agents.py` serves part of the app to Claude and other AI agents over MCP, at `/mcp`. An agent can
look orders up and check how the app is doing, but it can't place or cancel orders: only read routes are
offered.

| What agents get | How it's set up |
|---|---|
| `list_orders`, `get_order`, `order_summary`, `sales_report` | `mcp.expose(...)` on the order routes, with short tool names |
| `get_health`, `get_info`, `get_metrics`, `get_circuit_breakers`, `get_scheduled_tasks` | `mcp.add_ops(actuator, include=[...])` over the actuator |
| The resource `orders://orders/{order_id}` | `mcp.expose_resource(get_order, ...)` |
| The prompt `investigate_slow_orders` | `@mcp.prompt()` |

Signing in works like the rest of the app:

- `/mcp` needs a JWT from the sample's issuer whose audience (`aud`) is `resource_url` in the `[mcp]`
  section of `config/app.toml`. Without one, agents get a 401 that tells them where to sign in.
- Each tool call runs through the app with the agent's token, so `sales_report` still needs the
  `orders:report` scope, and `get_metrics` still needs the `x-ops-token` header (it's passed on with
  `forward_headers`).
- Tool calls are recorded as `mcp.tool_call` audit events.
- `/mcp` is left out of the CSRF check, because agents send a bearer token, not cookies.

`agent_token()` in `tests/test_mcp.py` shows how to make an agent token. Connect Claude Code to a running
app, or have it start the app itself over stdio:

```powershell
claude mcp add --transport http orders http://localhost:8000/mcp --header "Authorization: Bearer $TOKEN"
claude mcp add orders -e MCP_TOKEN=$TOKEN -- cheema mcp --app-dir src cheema_api_sample.main:app --token-env MCP_TOKEN
```

`cheema mcp --app-dir src cheema_api_sample.main:app --check` lists what the endpoint offers.
`tests/test_mcp.py` tests the tools the way an agent calls them, with `MCPTestClient`.

### New in py-cheema-api 1.2.1: security by default, and data tools for agents

1.2.1 has no breaking changes. The sample ran on it with one test change: when the actuator refuses an ops
tool, agents now get a tool error that names `forward_headers`, not a 401 for their own token.

Production mode and security helpers:

| Feature | Where to look |
|---|---|
| Production check: `SecurityPolicy(startup_check="refuse")`, on with `APP_ENV=prod` | `main.py`, section 4, `tests/test_v121_security.py` |
| `cheema security` and `app.security_report()` | CI's security step, section 4 |
| `SecurityPolicy.strict()`: `deny_by_default`, `@public`, `@auth_check`, `headers=True`, `allowed_hosts` | `secure_app.py`, `tests/test_secure_app.py` |
| `SecurityHeadersMiddleware` on every response | `main.py` |
| `rate_limit_key`: a rate limit per signed-in caller, or per address | `main.py`, `secure_app.py` |
| `Cheema(redact_secrets=True)`: tokens and keys hidden in logs and error replies | `main.py`, `test_tokens_are_hidden_in_log_lines` |
| `verify_webhook()` and `sign_webhook()`: signatures, old timestamps and replays | `api/v2/routes/webhooks.py` |
| `check_upload()` and `safe_filename()`: a file's real type from its bytes | `api/v2/routes/files.py` |
| `cheema.outbound.afetch()`: no private, loopback or cloud metadata addresses | `POST /api/v2/assistant/prompt` |
| `cheema.llm`: `untrusted()`, `UNTRUSTED_NOTICE`, `check_sql()`, `safe_argv()`, `check_url()`, `safe_html()`, `redact_secrets()` | `services/assistant.py`, `api/v2/routes/assistant.py` |
| `AuditLog(chain=True, chain_key=...)` and `audit.verify()` | `core/ops.py`, `cheema cmd ... verify-audit` |

Tools from other MCP servers, offered on `/mcp` with the same sign-in, audit log and limits as the sample's own.
Each one is off until `[mcp]` in `config/app.toml` names it:

| Server | Settings | Token |
|---|---|---|
| A Databricks Genie space (`genie_*` tools, read-only) | `genie_space`, `genie_host` | `DATABRICKS_TOKEN` |
| A Snowflake-managed MCP server with Cortex Analyst and Cortex Search (`cortex_*`) | `cortex_database`, `cortex_schema`, `cortex_server`, `cortex_account`, `cortex_read_only` | `SNOWFLAKE_PAT` |
| Any other MCP server over Streamable HTTP | `remote_url`, `remote_prefix` | `REMOTE_MCP_TOKEN` |

Remote tools are pinned. A tool whose name, description or schema changes after it was first listed is
refused until you approve it, so a server can't slip new instructions to the agent later. Set
`pins_dir = "config/mcp-pins"` and commit that folder to keep the approved fingerprints across deploys;
`approve()` on the server `add_data_tools()` returns writes them. `tests/test_mcp_remote.py` runs all of this
against a stand-in for Genie on 127.0.0.1; no Databricks or Snowflake account is needed.

Turning on the chained audit log in a project with an existing audit file: start a new file
(`data/sample-audit.db`), because `verify()` reports each event from before the chain as having no chain link.

Upgrading your own project from 1.2.0? Read the
[upgrade notes](https://pycheemaapi.devconsole.org/docs/releases/#upgrading-from-120).

### New in py-cheema-api 1.5.0

The sample turns on one new setting, `Cheema(stop_streams_on_disconnect=True)` in `main.py`: the order event
stream and the exports stop as soon as their client leaves. `tests/test_v150_features.py` shows it.

1.5.0 changes some behaviour. The sample's code needed no change for it, but check these in your own project:

- requests with an API key header are no longer cached
- `check_sql()` refuses more, such as dollar quoting and tables named in unusual ways
- a `response_model` given as a name now filters replies
- a request can't set a `ClassVar` of a `Model`

The [upgrade notes](https://pycheemaapi.devconsole.org/docs/releases/#upgrading-from-140) list every change
and the way back where there is one.

### New in py-cheema-api 1.5.3

1.5.3 closes security holes, so it is now the minimum version. The sample's code needed no change for it.
Check these in your own project:

- scopes are checked on every use of a sign-in dependency, also when one request uses it twice
- an optional sign-in (`auto_error=False`) used as an `auth=` gate now refuses callers it finds nobody for
- a list, dict or model as a parameter default is copied for each request
- templates named `.html.j2` or `.jinja2` escape their values
- a stream whose client has left is stopped after 5 minutes; the sample stops it at once
  (`stop_streams_on_disconnect=True`)

The [upgrade notes](https://pycheemaapi.devconsole.org/docs/releases#upgrading-from-152) list every change.

### Features the framework's old example showed

py-cheema-api 1.2.1 removed its `examples/app.py` in favour of this repository. These features were only
in that file, and now have a place here:

| Feature | Where to look |
|---|---|
| `CompressionMiddleware` (gzip, deflate, Brotli with the `brotli` package) | `public_site.py` |
| `ResponseCacheMiddleware` sharing a `MemoryCache` with handlers | `public_site.py`, `GET /public/welcome` and `/public/time` |
| `HTMLResponse` with `response_class=` | `GET /public/welcome` |
| `InMemoryJobQueue`, `add_state_resource()`, `app_state_dependency()` | `POST /public/newsletter` |
| `ClassDepends` and `dependency_group()` | `GET /public/context` |
| `HTTPException` (the same class as `HTTPError`) | `POST /public/newsletter` (409) |
| `app.mount()` for a second Cheema app with its own middleware and OpenAPI | `main.py`, `public_site.py` |
| `use_extension()` | `core/robots.py`, `GET /robots.txt` |
| `add_openapi_server()`, `add_openapi_security_requirement()` | `main.py` |
| `set_openapi_reuse_parameters()` | `public_site.py`, `/public/openapi.json` |

`tests/test_public_site.py` covers them.

## 8. Publishing Checklist

- Update `pyproject.toml` project metadata and repository URLs
- Replace placeholder secrets in `.env.prod`, including `OPS_TOKEN`, `WEBHOOK_SECRET` and `AUDIT_CHAIN_KEY`
- Run `cheema security` with your production settings
- Confirm `ALLOWED_HOSTS` and `CORS_ALLOW_ORIGINS` for your domains
- Add your license year/owner in `LICENSE`
- Enable branch protection and CI required checks in GitHub
- Point `PROBLEM_BASE_URL` in `core/problems.py` and `API_V1_MIGRATION_URL` at your own docs

## 9. Contributing and Security

- Contribution guide: `CONTRIBUTING.md`
- Security policy: `SECURITY.md`

## 10. Docker

Build image:

```powershell
docker build -t cheema-api-sample:latest .
```

Run container:

```powershell
docker run --rm -p 8000:8000 --env-file .env.dev -e APP_ENV=dev cheema-api-sample:latest
```

Run with Compose:

```powershell
docker compose up --build
```

Production-style container run:
- use `.env.prod` (with strong secrets)
- set `APP_ENV=prod`
- run behind a reverse proxy/ingress with TLS termination
