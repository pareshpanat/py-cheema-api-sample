import logging
import os
from pathlib import Path

from cheema import (
    Cheema,
    CORSMiddleware,
    CSRFMiddleware,
    GZipMiddleware,
    HTTPSRedirectMiddleware,
    JSONResponse,
    MemorySessionBackend,
    MetricsMiddleware,
    ProblemDetailsResponse,
    PrometheusMiddleware,
    ProxyHeadersMiddleware,
    RateLimitMiddleware,
    Request,
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
    SecurityPolicy,
    SessionMiddleware,
    StructuredLoggingMiddleware,
    TrustedHostMiddleware,
    rate_limit_key,
)

from cheema_api_sample.api.v1.routes.advanced import register_websocket_routes
from cheema_api_sample.api.v2.routes.orders import register_order_websocket
from cheema_api_sample.api.versions import register_api_versions
from cheema_api_sample.core.agents import MCP_PATH, register_agents
from cheema_api_sample.core.app_config import (
    CONFIG_DIR,
    SETTINGS_SECTIONS,
    app_config,
    limit_settings,
    upload_settings,
)
from cheema_api_sample.core.config import settings
from cheema_api_sample.core.events import register_events
from cheema_api_sample.core.jobs import jobs, register_jobs
from cheema_api_sample.core.lifespan import lifespan
from cheema_api_sample.core.ops import register_ops
from cheema_api_sample.core.robots import RobotsTxt
from cheema_api_sample.db.database import MIGRATIONS_DIR, database
from cheema_api_sample.public_site import PUBLIC_PREFIX, public_app
from cheema_api_sample.services.carrier import carrier_breaker
from cheema_api_sample.web.routes import router as web_router
from cheema_api_sample.web.templating import STATIC_DIR

session_backend = MemorySessionBackend()
metrics_events: list[tuple[str, int, float]] = []


LOCALES_DIR = Path(__file__).resolve().parent / "locales"


async def allow_docs(req: Request):
    return req.headers.get("x-docs-token") == settings.DOCS_TOKEN


def _banner():
    # `cheema run` and `cheema dev` set CHEEMA_BANNER=1; tests and plain uvicorn print nothing.
    # JSON logs keep stdout and stderr machine-readable, so no banner with them either.
    if os.getenv("CHEEMA_BANNER", "").strip().lower() in {"1", "true", "yes", "on"} and not settings.LOG_FORMAT:
        return str(CONFIG_DIR / "banner.txt")
    return False


app = Cheema(
    # Production limits, from [limits] and [uploads] in config/app.toml. A handler that runs longer
    # than request_timeout answers 408, a body over max_body_bytes 413, and past max_concurrency
    # requests wait their turn. A multipart file over multipart_max_file_size answers 413 too.
    request_timeout=limit_settings.request_timeout.total_seconds(),
    max_body_bytes=limit_settings.max_body_kb * 1024,
    max_concurrency=limit_settings.max_concurrency,
    multipart_max_file_size=upload_settings.max_file_kb * 1024,
    multipart_max_part_size=upload_settings.max_file_kb * 1024,
    # Streams such as GET /orders/events and /orders/export stop as soon as their client leaves, and
    # free their place under max_concurrency (py-cheema-api 1.5.0). Code after the last chunk of a
    # stopped stream doesn't run; background tasks and dependency cleanup still do. Without this
    # setting a stream frees its place too (1.5.3), but may run on for up to 5 minutes.
    stop_streams_on_disconnect=True,
    title=settings.APP_NAME,
    version=settings.VERSION,
    redirect_slashes=True,
    redirect_status_code=308,
    docs_url=settings.DOCS_URL if settings.ENABLE_DOCS else None,
    redoc_url=settings.REDOC_URL if settings.ENABLE_DOCS else None,
    openapi_url=settings.OPENAPI_URL if settings.ENABLE_DOCS else None,
    # docs_auth=allow_docs,
    operation_id_strategy="method_path",
    # RFC 9457 errors: every error is application/problem+json with type/title/status/detail/instance.
    problem_details=settings.PROBLEM_DETAILS,
    # Startup and shutdown in one async context manager; what it yields becomes app.state values.
    lifespan=lifespan,
    # OpenAPI `info` and tag metadata (py-cheema-api 1.0.5). Replace these with your own details.
    description="Sample app demonstrating advanced py-cheema-api capabilities.",
    summary="Production-focused REST API starter",
    contact={"name": "API support", "url": "https://example.com/support"},
    license_info={"name": "MIT", "url": "https://opensource.org/license/mit"},
    # JSON logs with request and trace IDs on every line, plus an access line per request (1.1.0).
    # Off unless LOG_FORMAT is set (json, datadog, gcp, ...).
    log_format=settings.LOG_FORMAT,
    # Startup banner from config/banner.txt (1.1.0).
    banner=_banner(),
    # Production security check (1.2.1). Production mode is on with APP_ENV=prod (the `prod` config
    # profile). Then the app checks its settings at startup, and refuse= stops it on a weak secret,
    # CORS open to every site, public docs or an MCP endpoint without auth, listing the fixes.
    # The default only warns. Run `cheema security --app-dir src cheema_api_sample.main:app` to see
    # the findings in any environment; CI runs it with production settings.
    security=SecurityPolicy(startup_check="refuse"),
    # Tokens, keys, passwords and card numbers are hidden in log lines and HTTPError replies (1.2.1).
    redact_secrets=True,
    openapi_tags=[
        {"name": "health", "description": "Liveness checks, served by both API versions"},
        {"name": "items", "description": "Item catalog"},
        {"name": "categories", "description": "Nested category trees (v2)"},
        {"name": "system", "description": "Framework version, uptime and cache stats (v2)"},
        {"name": "orders", "description": "Orders stored in SQLite (v2)"},
        {"name": "files", "description": "File uploads and resumable downloads (v2)"},
        {"name": "advanced", "description": "Auth, streaming, negotiation and other framework features (v1)"},
    ],
)

# Config files and typed settings (1.1.0): config/app.toml + config/app-<APP_ENV>.toml, checked at startup.
app.add_config(app_config)
for settings_class, section in SETTINGS_SECTIONS.items():
    app.add_settings(settings_class, section, strict=True)

# SQLite database, opened at startup, with versioned migrations applied before anything else starts.
app.add_database(database)
app.add_migrations(MIGRATIONS_DIR, run_at_startup=True)

# Messages in English, French and Spanish, picked from ?lang=, a `lang` cookie or Accept-Language.
app.add_translations(LOCALES_DIR, default="en")

# Feature flags; the [features] table in config/app*.toml and FEATURE_* variables set their values.
app.features.define("order-export", description="GET /api/v2/orders/export", default=True)
app.features.define("express-shipping", description="Express shipping for new orders")

register_events(app)
actuator = register_ops(app)
register_jobs(app)
register_api_versions(app)
# MCP tools for AI agents (1.2.0), after the routes they point at.
register_agents(app, actuator)
register_websocket_routes(app, f"{settings.API_V1_PREFIX}/advanced")
register_order_websocket(app, f"{settings.API_V2_PREFIX}/orders/live")

# HTML pages (Jinja2 templates) and their static files; templates link to both with url_for().
app.include_router(web_router)
app.mount_static("/static", str(STATIC_DIR), name="static")

app.add_status_route(auth=allow_docs)

# Public pages at /public, a mounted app with its own compression, response cache and job queue.
app.mount(PUBLIC_PREFIX, public_app)

# /robots.txt from a small extension (core/robots.py).
app.use_extension(RobotsTxt(disallow=["/actuator", "/admin", "/api/", "/mcp"]))

# OpenAPI document settings: the servers the docs page can send requests to, and a default
# security requirement for operations that don't list their own: a bearer token, or none ({}).
app.add_openapi_server("/", description="The server that served these docs")
app.add_openapi_server("https://api.example.com", description="Production")
app.add_openapi_security_requirement({"BearerAuth": []})
app.add_openapi_security_requirement({})


async def jobs_ready():
    await jobs.counts()  # raises if the job store can't be read
    return True


# GET /ready for a load balancer or Kubernetes readiness probe: 200 when the database answers and
# every check passes, 503 otherwise. Liveness stays at /api/v1/health/.
app.add_readiness_route(
    "/ready",
    extra_checks={"jobs": jobs_ready, "carrier": lambda: carrier_breaker.state != "open"},
)

app.use_asgi(RequestIDMiddleware())
app.use_asgi(ProxyHeadersMiddleware())
# Browser security headers on every response (1.2.1): nosniff, frame and referrer policies, a strict
# Content-Security-Policy on JSON, HSTS on HTTPS and no-store on replies to signed-in requests.
# SecurityPolicy(headers=True) would add it in production only; here it's on everywhere.
app.use_asgi(SecurityHeadersMiddleware())


def rate_key(scope: dict) -> str:
    # rate_limit_key (1.2.1): a signed-in caller's bucket follows their token (kept as a hash), so
    # users behind one office address don't share a limit; anonymous callers count by address.
    return f"{rate_limit_key(scope)}|{scope.get('path', '')}"


# Per caller and path ([limits] requests_per_minute); over the limit answers 429 with Retry-After.
# It runs after ProxyHeadersMiddleware, so behind a proxy it counts the real client address.
app.use_asgi(
    RateLimitMiddleware(max_requests=limit_settings.requests_per_minute, window_seconds=60, key_func=rate_key)
)
if settings.LOG_FORMAT:
    # Cheema writes its own access line with log_format set, so keep uvicorn's to warnings and up
    # (one line per request) and skip the plain-text lines below.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
else:
    app.use_asgi(
        StructuredLoggingMiddleware(
            lambda e: print(
                f"[{e.scope_type}] {e.method} {e.route} -> {e.status_code} ({e.duration_ms:.2f}ms rid={e.request_id})"
            )
        )
    )
app.use_asgi(MetricsMiddleware([lambda e: metrics_events.append((e.route, e.status_code, round(e.duration_ms, 2)))]))
app.use_asgi(PrometheusMiddleware(endpoint="/metrics"))
app.use_asgi(
    CORSMiddleware(
        allow_origins=settings.CORS_ALLOW_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )
)
app.use_asgi(GZipMiddleware(minimum_size=200))
app.use_asgi(TrustedHostMiddleware(settings.ALLOWED_HOSTS))
app.use_asgi(
    SessionMiddleware(
        secret_key=settings.SESSION_SECRET,
        secret_key_fallbacks=[f"{settings.SESSION_SECRET}-old"],
        cookie_name="cheema_session",
        backend=session_backend,
        same_site="Lax",
        https_only=settings.COOKIE_HTTPS_ONLY,
        partitioned=False,
    )
)
# The MCP endpoint is exempt: agents send a bearer token, not cookies, and it refuses browser origins.
# So is the carrier's webhook, which proves itself with a signature instead.
app.use_asgi(
    CSRFMiddleware(
        cookie_name="cheema_csrf",
        same_site="Lax",
        https_only=settings.COOKIE_HTTPS_ONLY,
        exempt_paths=[MCP_PATH, f"{settings.API_V2_PREFIX}/webhooks/carrier"],
    )
)

if settings.ENABLE_HTTPS_REDIRECT:
    # Redirect only to our own hosts, so a forged Host header can't send people to another site.
    app.use_asgi(HTTPSRedirectMiddleware(allowed_hosts=settings.ALLOWED_HOSTS))

app.set_openapi_extension("x-sample", {"name": "cheema-api-sample", "environment": settings.APP_ENV})


@app.openapi_transform
def tweak_openapi(doc):
    doc["info"]["x-docs-auth-header"] = "x-docs-token"
    return doc


@app.exception_handler(ValueError)
async def value_error_handler(req: Request, exc: ValueError):
    if settings.PROBLEM_DETAILS:
        return ProblemDetailsResponse(400, detail=str(exc), instance=req.path, kind="value_error")
    return JSONResponse({"error": str(exc), "kind": "value_error"}, status=400)
