# cheema-api-sample

Production-focused Python REST API starter built with `py-cheema-api`.

Use this repository as a template for building and publishing your own API service with:
- layered project structure (`api`, `schemas`, `services`, `core`)
- environment-based configuration
- middleware stack (request IDs, logging, metrics, CORS, host validation, sessions, CSRF)
- auth examples (API key, bearer, JWT, OAuth2)
- API tests + lint-ready setup for CI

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
uvicorn --app-dir src cheema_api_sample.main:app --reload
```

API docs (dev): `http://127.0.0.1:8000/docs`

## 2. Project Layout

```text
src/cheema_api_sample/
  api/v1/routes/      # HTTP endpoints
  core/config.py      # env/config loading and validation
  schemas/            # request/response models
  services/           # business logic layer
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

Production safety:
- if `APP_ENV=prod`, startup fails when secrets are weak/default
- docs/OpenAPI are disabled by default in production (`ENABLE_DOCS=false`)

## 4. Run for Production

Example local production-like run:

```powershell
$env:APP_ENV = "prod"
$env:ENV_FILE = ".env.prod"
uvicorn --app-dir src cheema_api_sample.main:app --host 0.0.0.0 --port 8000
```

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

GitHub Actions CI is included at `.github/workflows/ci.yml`.

## 6. Included Endpoints

Core:
- `GET /` — HTML welcome page (links to docs and health check)
- `GET /admin/status` — ops status endpoint (route table, middleware stack, uptime); gated by the same `x-docs-token` header as `/docs`
- `GET /api/v1/health/`
- `GET /api/v1/items/` — supports `?limit=&offset=` pagination
- `POST /api/v1/items/`

Advanced examples:
- `GET /api/v1/advanced/whoami`
- `GET /api/v1/advanced/negotiate`
- `GET /api/v1/advanced/stream`
- `GET /api/v1/advanced/sse`
- `POST /api/v1/advanced/users`
- `GET /api/v1/advanced/secure/jwt`
- `WS /api/v1/advanced/ws/{name}`
- `GET /metrics`

## 7. Publishing Checklist

- Update `pyproject.toml` project metadata and repository URLs
- Replace placeholder secrets in `.env.prod`
- Confirm `ALLOWED_HOSTS` and `CORS_ALLOW_ORIGINS` for your domains
- Add your license year/owner in `LICENSE`
- Enable branch protection and CI required checks in GitHub

## 8. Contributing and Security

- Contribution guide: `CONTRIBUTING.md`
- Security policy: `SECURITY.md`

## 9. Docker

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
