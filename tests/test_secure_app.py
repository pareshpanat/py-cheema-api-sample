"""secure_app.py: a small app with SecurityPolicy.strict() (py-cheema-api 1.2.1). It refuses
unsafe settings, needs auth on every route unless it is @public, adds security headers and checks
the Host header."""

import base64
import hashlib
import hmac
import json
import secrets
import time

import pytest
from cheema import TestClient, status

from cheema_api_sample.secure_app import create_app

SECRET = secrets.token_urlsafe(48)
HOST = {"host": "api.example.com"}


def token(sub: str = "ana") -> str:
    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = {"sub": sub, "iss": "secure-sample", "exp": int(time.time()) + 600}
    payload = b64(json.dumps(claims).encode())
    signature = hmac.new(SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{b64(signature)}"


def build(**kwargs):
    options = {"secret": SECRET, "api_keys": ["partner-key-1"], "allowed_hosts": ["api.example.com"]}
    return create_app(**{**options, **kwargs})


def test_a_well_set_up_app_starts_in_production():
    app = build()
    assert app.production is True
    assert app.security_report() == []
    with TestClient(app) as client:
        health = client.get("/health", headers=HOST)
        assert health.status_code == status.HTTP_200_OK
        assert health.headers["x-frame-options"] == "DENY"
        assert health.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"

        assert client.get("/me", headers=HOST).status_code == status.HTTP_401_UNAUTHORIZED
        me = client.get("/me", headers={**HOST, "authorization": f"Bearer {token()}"})
        assert me.json() == {"sub": "ana"}
        assert me.headers["cache-control"] == "no-store"

        partner = client.get("/partner/orders", headers={**HOST, "x-api-key": "partner-key-1"})
        assert partner.status_code == status.HTTP_200_OK
        assert client.get("/partner/orders", headers={**HOST, "x-api-key": "guess"}).status_code == 401

        # allowed_hosts adds TrustedHostMiddleware.
        assert client.get("/health", headers={"host": "evil.example"}).status_code == status.HTTP_400_BAD_REQUEST


def test_a_route_without_auth_stops_the_app():
    app = build()

    @app.get("/export")
    async def export():  # forgot the auth dependency
        return {"rows": []}

    assert [f.code for f in app.security_report()] == ["route_without_auth"]
    # The test client reports the failed startup as a RuntimeError carrying InsecureSettingsError's message.
    with pytest.raises(RuntimeError, match="route_without_auth"):
        with TestClient(app):
            pass


def test_a_weak_secret_stops_the_app(monkeypatch):
    with pytest.raises(RuntimeError, match="weak_secret"):
        with TestClient(build(secret="changeme")):
            pass
    # CHEEMA_SECURITY_CHECK=warn starts it anyway, for the day a fix has to wait.
    monkeypatch.setenv("CHEEMA_SECURITY_CHECK", "warn")
    with TestClient(build(secret="changeme")) as client:
        assert client.get("/health", headers=HOST).status_code == status.HTTP_200_OK


def test_outside_production_nothing_is_checked_or_added():
    app = build(secret="changeme", production=False)
    with TestClient(app) as client:
        health = client.get("/health", headers=HOST)
        assert health.status_code == status.HTTP_200_OK
        assert "x-frame-options" not in health.headers
