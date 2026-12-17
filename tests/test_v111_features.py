"""py-cheema-api 1.1.1 security defaults, as this sample meets them: JWTs must carry an expiry,
CSV exports escape cells that a spreadsheet would run as formulas, and the HTTPS redirect only
sends people to the sample's own hosts."""

import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import textwrap

import pytest
from cheema import TestClient, status
from test_v110_features import HOST, _csrf, _place, make_token

from cheema_api_sample.core.config import PROJECT_ROOT, settings
from cheema_api_sample.core.security import JWT_ISSUER
from cheema_api_sample.main import app


def _token_without_expiry(*roles: str) -> str:
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    claims = {"sub": "sam", "roles": list(roles), "iss": JWT_ISSUER}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    signature = hmac.new(settings.JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


@pytest.fixture
def client():
    with TestClient(app) as running:
        yield running


def test_a_token_without_an_expiry_is_refused(client):
    order = _place(client)
    path = f"/api/v2/orders/{order['id']}/cancel"
    headers = _csrf(client)

    no_exp = client.post(path, headers={**headers, "authorization": f"Bearer {_token_without_expiry('admin')}"})
    assert no_exp.status_code == status.HTTP_401_UNAUTHORIZED

    # Tokens issued with an `exp` claim, as make_token() does, still work.
    with_exp = client.post(path, headers={**headers, "authorization": f"Bearer {make_token('admin')}"})
    assert with_exp.status_code == status.HTTP_200_OK


def test_csv_export_escapes_cells_that_look_like_formulas(client):
    _place(client, customer="=1+2")

    as_csv = client.get("/api/v2/orders/export?format=csv", headers=HOST).text
    assert ",'=1+2," in as_csv

    # JSON and NDJSON keep the value as it was sent; only CSV is meant for spreadsheets.
    as_json = client.get("/api/v2/orders/export", headers=HOST).json()
    assert any(row["customer"] == "=1+2" for row in as_json)


def test_https_redirect_only_goes_to_allowed_hosts():
    # ENABLE_HTTPS_REDIRECT is read when main.py is imported, so check it in a fresh interpreter.
    script = textwrap.dedent(
        """
        from cheema import TestClient
        from cheema_api_sample.main import app

        client = TestClient(app)
        own = client.get("/api/v1/health", headers={"host": "localhost"})
        other = client.get("/api/v1/health", headers={"host": "evil.example"})
        print(own.status_code, own.headers.get("location"), other.status_code)
        """
    )
    env = {**os.environ, "APP_ENV": "dev", "ENABLE_HTTPS_REDIRECT": "true"}
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    code, location, other_code = result.stdout.strip().splitlines()[-1].split()
    assert code == "307"
    assert location == "https://localhost/api/v1/health"
    assert other_code == "400"
