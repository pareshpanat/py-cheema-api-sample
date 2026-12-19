"""A small app with every production protection turned on (py-cheema-api 1.2.1).

``main.py`` keeps the default production check, which warns, and opts in to refusing to start.
This app goes further with ``SecurityPolicy.strict()``, for a new service where every route can
be checked from day one:

- ``startup_check="refuse"``: in production mode the app won't start with a weak secret, CORS open
  to every site, public docs or an MCP endpoint without auth. The error lists each fix.
  ``CHEEMA_SECURITY_CHECK=warn`` lets it start anyway, for the day a fix has to wait.
- ``deny_by_default=True``: every route needs an auth check (``jwt_auth``, ``api_key_auth``,
  ``require_roles``, or your own marked ``@auth_check``) unless it is marked ``@public``.
- ``headers=True``: ``SecurityHeadersMiddleware`` (nosniff, frame and referrer policies, a strict
  CSP on JSON, HSTS on HTTPS, ``no-store`` on signed-in replies).
- ``allowed_hosts=[...]``: other ``Host`` headers get a 400.

Production mode is on with ``CHEEMA_ENV=production``, a ``prod`` profile, ``cheema run --production``
or ``Cheema(production=True)``. Check the settings before you deploy, in any environment (CI does):

    cheema security --factory --app-dir src cheema_api_sample.secure_app:create_app

``cheema security`` uses the app's own policy, here already strict. ``--strict`` checks an app
that isn't as if it were, routes without auth included.

The ``secure_app_*`` names keep this app's settings apart from the main sample's.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from cheema import (
    Cheema,
    Depends,
    HTTPError,
    ProxyHeadersMiddleware,
    RateLimitMiddleware,
    Request,
    SecurityPolicy,
    api_key_auth,
    auth_check,
    jwt_auth,
    public,
    rate_limit_key,
    status,
)

from cheema_api_sample.core.config import settings


def create_app(
    secret: str | None = None,
    *,
    api_keys: Sequence[str] = (),
    allowed_hosts: Sequence[str] | None = None,
    production: bool | None = True,
) -> Cheema:
    """Build the app. ``secret`` signs the JWTs (``SECURE_APP_JWT_SECRET``, else ``JWT_SECRET``)."""
    secret = secret or os.getenv("SECURE_APP_JWT_SECRET") or settings.JWT_SECRET
    keys = set(api_keys) or {k for k in os.getenv("SECURE_APP_API_KEYS", "").split(",") if k}
    hosts = list(allowed_hosts) if allowed_hosts is not None else settings.ALLOWED_HOSTS

    async def docs_token(req: Request) -> bool:
        return req.headers.get("x-docs-token") == settings.DOCS_TOKEN

    app = Cheema(
        title="Secure-by-default sample",
        version=settings.VERSION,
        production=production,
        security=SecurityPolicy.strict(allowed_hosts=hosts),
        # Docs need a token too; without docs_auth the check reports them as public.
        docs_auth=docs_token,
        redact_secrets=True,
    )
    user = jwt_auth(secret, issuer="secure-sample")
    partner_key = api_key_auth("x-api-key")

    @auth_check
    async def partner(key: str = Depends(partner_key)) -> str:
        # Your own check counts as auth once it is marked @auth_check.
        if key not in keys:
            raise HTTPError(status.HTTP_401_UNAUTHORIZED, "Unknown API key")
        return key

    @app.get("/health")
    @public
    async def health():
        return {"ok": True}

    @app.get("/me")
    async def me(claims=Depends(user)):
        return {"sub": claims.get("sub")}

    @app.get("/partner/orders")
    async def partner_orders(key=Depends(partner)):
        return {"orders": [], "partner": key[:4] + "..."}

    app.use_asgi(ProxyHeadersMiddleware())
    # One bucket per signed-in caller (a hash of the token) or per address for anonymous calls.
    app.use_asgi(RateLimitMiddleware(max_requests=300, window_seconds=60, key_func=rate_limit_key))
    return app
