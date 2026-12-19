"""Public pages served at ``/public`` by a second, smaller Cheema app mounted in ``main.py``.

A mounted app keeps its own middleware, app state and OpenAPI document, so anonymous, cacheable
pages can be compressed and cached without touching the signed-in API. It shows the features that
the rest of the sample doesn't use:

- ``CompressionMiddleware``: gzip or deflate (and Brotli when the ``brotli`` package is installed),
  picked from ``Accept-Encoding``.
- ``ResponseCacheMiddleware``: anonymous GET replies are kept for 30 seconds in a ``MemoryCache``
  that the handlers can use too. Requests with a cookie or an ``Authorization`` header are never
  served from or stored in it, and the main app's session middleware gives each browser a cookie,
  so the cache pays off for clients without cookies: crawlers, link previews and uptime checks.
  A reply that depends on anything besides the path, query and ``Accept`` header must say
  ``Cache-Control: private``, as ``/context`` does.
- ``HTMLResponse``: ``response_class=HTMLResponse`` sends a returned string as ``text/html``.
- ``InMemoryJobQueue`` started by ``add_state_resource()`` at startup and stopped at shutdown,
  read in handlers with ``app_state_dependency()``. Jobs live in memory; for jobs that must survive
  a restart, see the durable queue in ``core/jobs.py``.
- ``ClassDepends`` builds a class from the request, and ``dependency_group()`` bundles
  dependencies to reuse on several routes.
- ``HTTPException``, the same class as ``HTTPError`` under another name.
- ``set_openapi_reuse_parameters()``: a parameter used on several routes is written once under
  ``components/parameters`` in this app's ``/public/openapi.json``.

The main app's ASGI middleware (trusted hosts, sessions, CSRF, rate limits) runs before the request
reaches this app, so ``POST /public/newsletter`` still needs the CSRF token.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from cheema import (
    Cheema,
    ClassDepends,
    CompressionMiddleware,
    Header,
    HTMLResponse,
    HTTPException,
    InMemoryJobQueue,
    MemoryCache,
    Model,
    Query,
    Request,
    Response,
    ResponseCacheMiddleware,
    app_state_dependency,
    dependency_group,
    field,
    status,
)

from cheema_api_sample.core.config import settings

PUBLIC_PREFIX = "/public"

# One store for the response cache and for handlers that cache values themselves.
page_cache = MemoryCache(max_entries=256)
subscribers: set[str] = set()
welcome_emails: list[str] = []
page_renders = {"welcome": 0}


async def allow_docs(req: Request) -> bool:
    return req.headers.get("x-docs-token") == settings.DOCS_TOKEN


public_app = Cheema(
    title=f"{settings.APP_NAME} public pages",
    version=settings.VERSION,
    docs_url=None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.ENABLE_DOCS else None,
    docs_auth=allow_docs,
)
public_app.set_openapi_reuse_parameters(True)
public_app.use_asgi(CompressionMiddleware(minimum_size=200, prefer=["br", "gzip", "deflate"]))
public_app.use_asgi(ResponseCacheMiddleware(ttl_seconds=30, cache=page_cache))


# -- the in-memory job queue, as app state ------------------------------------------------
async def start_mailer(app: Cheema) -> InMemoryJobQueue:
    queue = InMemoryJobQueue()
    queue.register("newsletter.welcome", lambda payload: welcome_emails.append(payload["email"]) or payload)
    await queue.start(workers=1)
    return queue


async def stop_mailer(queue: InMemoryJobQueue, app: Cheema) -> None:
    await queue.stop()


public_app.add_state_resource("mailer", start_mailer, cleanup=stop_mailer)
Mailer = Annotated[InMemoryJobQueue, app_state_dependency("mailer", expected_type=InMemoryJobQueue)]


# -- dependencies -------------------------------------------------------------------------
Lang = Annotated[str, Query(default="en", pattern="^(en|fr|es)$", description="Page language")]


async def client_version(x_client_version: str = Header(alias="x-client-version", default="unknown")) -> str:
    return x_client_version


async def client_platform(x_client_platform: str = Header(alias="x-client-platform", default="web")) -> str:
    return x_client_platform


# Both headers, on every route that lists the group.
client_headers = dependency_group(client_version, client_platform)


class VisitContext:
    """Built from the request for each call, by ClassDepends(VisitContext)."""

    def __init__(self, req: Request, version: str = Header(alias="x-client-version", default="unknown")):
        self.path = req.path
        self.client_version = version
        self.request_id = req.request_id


GREETINGS = {"en": "Welcome to the shop", "fr": "Bienvenue dans la boutique", "es": "Bienvenido a la tienda"}


# -- routes -------------------------------------------------------------------------------
@public_app.get("/welcome", response_class=HTMLResponse, summary="A plain HTML page, cached for 30 seconds")
async def welcome(lang: Lang = "en"):
    page_renders["welcome"] += 1
    return f"<h1>{GREETINGS[lang]}</h1><p>Sign up for news at <code>POST {PUBLIC_PREFIX}/newsletter</code>.</p>"


@public_app.get("/time", summary="Server time, from the shared cache")
async def server_time(lang: Lang = "en"):
    # Repeat calls within 30 seconds get the same value, from the handler's cache or the response cache.
    value = await page_cache.get_or_set(f"time:{lang}", lambda: datetime.now(UTC).isoformat(), ttl=30)
    return {"time": value, "lang": lang}


class SignupIn(Model):
    email: str = field(min_len=3, max_len=254, regex=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@public_app.post("/newsletter", status_code=status.HTTP_202_ACCEPTED, summary="Sign up; the welcome email is a job")
async def newsletter_signup(body: SignupIn, mailer: Mailer):
    email = body["email"].lower()
    if email in subscribers:
        raise HTTPException(status.HTTP_409_CONFLICT, "That address is already signed up")
    subscribers.add(email)
    job_id = await mailer.enqueue("newsletter.welcome", {"email": email}, idempotency_key=f"welcome:{email}")
    return {"job_id": job_id}


@public_app.get("/newsletter/jobs/{job_id}", summary="Where a welcome email job stands")
async def newsletter_job(job_id: str, mailer: Mailer):
    job = mailer.get_job(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return {"id": job.id, "status": job.status, "attempts": job.attempts}


@public_app.get("/context", dependencies=[client_headers], summary="What the server knows about this visit")
async def visit_context(response: Response, ctx=ClassDepends(VisitContext), lang: Lang = "en"):
    # The cache keys replies by path, query and Accept only. This reply depends on request headers,
    # so it says private, and ResponseCacheMiddleware leaves it out.
    response.headers["cache-control"] = "private, no-store"
    return {"path": ctx.path, "client_version": ctx.client_version, "request_id": ctx.request_id, "lang": lang}
