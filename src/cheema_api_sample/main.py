from cheema import (
    Cheema,
    CORSMiddleware,
    CSRFMiddleware,
    GZipMiddleware,
    HTTPSRedirectMiddleware,
    MemorySessionBackend,
    MetricsMiddleware,
    PrometheusMiddleware,
    ProxyHeadersMiddleware,
    Request,
    RequestIDMiddleware,
    SessionMiddleware,
    StructuredLoggingMiddleware,
    TrustedHostMiddleware,
)

from cheema_api_sample.api.v1.routes.advanced import register_websocket_routes
from cheema_api_sample.api.v1.routes.advanced import router as advanced_router
from cheema_api_sample.api.v1.routes.health import router as health_router
from cheema_api_sample.api.v1.routes.items import router as items_router
from cheema_api_sample.core.config import settings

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
)

app.include_router(health_router, prefix=f"{settings.API_V1_PREFIX}/health", tags=["health"])
app.include_router(items_router, prefix=f"{settings.API_V1_PREFIX}/items", tags=["items"])
app.include_router(advanced_router, prefix=f"{settings.API_V1_PREFIX}/advanced", tags=["advanced"])
register_websocket_routes(app, f"{settings.API_V1_PREFIX}/advanced")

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
    doc["info"]["description"] = "Sample app demonstrating advanced py-cheema-api capabilities."
    doc["info"]["x-docs-auth-header"] = "x-docs-token"
    return doc


@app.exception_handler(ValueError)
async def value_error_handler(_req: Request, exc: ValueError):
    return {"error": str(exc), "kind": "value_error"}
