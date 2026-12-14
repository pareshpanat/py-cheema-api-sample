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
    Request,
    RequestIDMiddleware,
    SessionMiddleware,
    StructuredLoggingMiddleware,
    TrustedHostMiddleware,
)

from cheema_api_sample.api.v1.routes.advanced import register_websocket_routes
from cheema_api_sample.api.versions import register_api_versions
from cheema_api_sample.core.config import settings
from cheema_api_sample.core.lifespan import lifespan
from cheema_api_sample.web.routes import router as web_router
from cheema_api_sample.web.templating import STATIC_DIR

session_backend = MemorySessionBackend()
metrics_events: list[tuple[str, int, float]] = []


async def allow_docs(req: Request):
    return req.headers.get("x-docs-token") == settings.DOCS_TOKEN


app = Cheema(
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
    openapi_tags=[
        {"name": "health", "description": "Liveness checks, served by both API versions"},
        {"name": "items", "description": "Item catalog"},
        {"name": "categories", "description": "Nested category trees (v2)"},
        {"name": "system", "description": "Framework version, uptime and cache stats (v2)"},
        {"name": "advanced", "description": "Auth, streaming, negotiation and other framework features (v1)"},
    ],
)

register_api_versions(app)
register_websocket_routes(app, f"{settings.API_V1_PREFIX}/advanced")

# HTML pages (Jinja2 templates) and their static files; templates link to both with url_for().
app.include_router(web_router)
app.mount_static("/static", str(STATIC_DIR), name="static")

app.add_status_route(auth=allow_docs)

app.use_asgi(RequestIDMiddleware())
app.use_asgi(ProxyHeadersMiddleware())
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
app.use_asgi(CSRFMiddleware(cookie_name="cheema_csrf", same_site="Lax", https_only=settings.COOKIE_HTTPS_ONLY))

if settings.ENABLE_HTTPS_REDIRECT:
    app.use_asgi(HTTPSRedirectMiddleware())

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
