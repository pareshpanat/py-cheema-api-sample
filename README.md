# cheema-api-sample

Production-focused Python REST API starter built with `py-cheema-api`.

Use this repository as a template for building and publishing your own API service with:
- layered project structure (`api`, `schemas`, `services`, `core`)
- environment-based configuration
- middleware stack (request IDs, logging, metrics, CORS, host validation, sessions, CSRF)
- auth examples (API key, bearer, JWT, OAuth2)
- API versioning (`/api/v1` deprecated next to `/api/v2`) with `Deprecation`/`Sunset`/`Link` headers
- RFC 9457 problem-details errors (`application/problem+json`)
- FastAPI-style `Annotated` parameters and dependencies, with `Path()`/`Query()` constraints
- startup and shutdown in one `lifespan` context manager
- HTML pages with Jinja2 templates, static files and `url_for()` links
- `cheema dev` / `cheema run` to serve the app
- API tests + lint-ready setup for CI

Requires **py-cheema-api 1.0.5** or newer, installed from PyPI. Python 3.11 to 3.15.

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
  api/v2/routes/      # v2 HTTP endpoints (paged items, lookup, Location header, category tree, system info)
  api/versions.py     # app.include_version() for v1 and v2
  core/config.py      # env/config loading and validation
  core/lifespan.py    # startup/shutdown: values shared through app.state
  core/problems.py    # problem type URIs for RFC 9457 errors
  schemas/            # request/response models
  services/           # business logic layer
  web/                # HTML pages: Jinja2 templates, static files, page routes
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

Production safety:
- if `APP_ENV=prod`, startup fails when secrets are weak/default
- docs/OpenAPI are disabled by default in production (`ENABLE_DOCS=false`)

## 4. Run for Production

Example local production-like run:

```powershell
$env:APP_ENV = "prod"
$env:ENV_FILE = ".env.prod"
cheema run --app-dir src cheema_api_sample.main:app --workers 2
```

`cheema run` uses production defaults: `0.0.0.0:8000`, no reload, proxy headers trusted.

Recommended deployment pattern:
- run behind a reverse proxy / ingress (Nginx, Envoy, ALB, etc.)
- terminate TLS at the edge
- pass trusted proxy headers
- use a real session backend instead of in-memory storage

## 5. Quality Checks

```powershell
ruff check .
pytest -q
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
- `WS /api/v1/advanced/ws/{name}`
- `GET /metrics`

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
[upgrade notes](https://github.com/pareshpanat/py-cheema-api#upgrading-from-103-or-earlier): if you use string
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
[upgrade notes](https://github.com/pareshpanat/py-cheema-api#upgrading-from-104-or-earlier): apps mounted with
`app.mount()` now get startup and shutdown, and Starlette-based ones get the full path.

## 8. Publishing Checklist

- Update `pyproject.toml` project metadata and repository URLs
- Replace placeholder secrets in `.env.prod`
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
