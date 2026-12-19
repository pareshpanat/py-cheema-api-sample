"""The public pages app mounted at /public (public_site.py), the robots.txt extension and the main
app's OpenAPI settings: features that only the framework's old example app showed before."""

import gzip
import time

import pytest
from cheema import HTTPError, HTTPException, TestClient, status
from test_v110_features import HOST, _csrf

from cheema_api_sample.core.robots import RobotsTxt
from cheema_api_sample.main import app
from cheema_api_sample.public_site import page_renders, public_app, welcome_emails


@pytest.fixture
def client():
    with TestClient(app) as running:
        yield running


def test_a_string_with_response_class_html_is_sent_as_html(client):
    page = client.get("/public/welcome?lang=fr", headers=HOST)
    assert page.status_code == status.HTTP_200_OK
    assert page.headers["content-type"].startswith("text/html")
    assert "<h1>Bienvenue dans la boutique</h1>" in page.text


def test_anonymous_replies_are_cached_and_signed_in_ones_are_not(client):
    def fresh_get(**headers):
        # A new client each time keeps no cookies, like a crawler or an uptime check.
        return TestClient(app).get("/public/welcome?lang=es", headers={**HOST, **headers})

    before = page_renders["welcome"]
    first, second = fresh_get(), fresh_get()
    assert first.text == second.text
    assert page_renders["welcome"] == before + 1  # the second reply came from the cache

    # A request with a cookie or Authorization header skips the cache.
    fresh_get(authorization="Bearer x")
    fresh_get(cookie="cheema_session=abc")
    assert page_renders["welcome"] == before + 3


def test_the_handler_can_use_the_same_cache(client):
    first = client.get("/public/time?lang=es", headers=HOST).json()
    time.sleep(0.01)
    assert client.get("/public/time?lang=es", headers=HOST).json() == first


def test_replies_are_compressed_when_the_client_accepts_it(client):
    # Replies under minimum_size (200 bytes) are sent as they are; this one is longer.
    big = client.get("/public/context", headers={**HOST, "accept-encoding": "gzip", "x-client-version": "v" * 400})
    assert big.headers["content-encoding"] == "gzip"
    assert ("v" * 400).encode() in gzip.decompress(big.content)
    plain_headers = {**HOST, "accept-encoding": "identity", "x-client-version": "v" * 400}
    plain = client.get("/public/context", headers=plain_headers)
    assert "content-encoding" not in plain.headers


def test_signup_queues_a_welcome_email_on_the_in_memory_queue(client):
    headers = _csrf(client)
    accepted = client.post("/public/newsletter", json={"email": "Ana@Example.com"}, headers=headers)
    assert accepted.status_code == status.HTTP_202_ACCEPTED, accepted.text
    job_id = accepted.json()["job_id"]

    for _ in range(50):
        job = client.get(f"/public/newsletter/jobs/{job_id}", headers=HOST).json()
        if job["status"] == "succeeded":
            break
        time.sleep(0.02)
    assert job["status"] == "succeeded"
    assert "ana@example.com" in welcome_emails

    # HTTPException is HTTPError under another name.
    again = client.post("/public/newsletter", json={"email": "ana@example.com"}, headers=headers)
    assert again.status_code == status.HTTP_409_CONFLICT
    assert HTTPException is HTTPError
    assert client.get("/public/newsletter/jobs/nope", headers=HOST).status_code == status.HTTP_404_NOT_FOUND


def test_signup_still_needs_the_csrf_token(client):
    refused = client.post("/public/newsletter", json={"email": "ben@example.com"}, headers=HOST)
    assert refused.status_code == status.HTTP_403_FORBIDDEN


def test_class_depends_and_a_dependency_group(client):
    body = client.get("/public/context", headers={**HOST, "x-client-version": "2.4.0"}).json()
    assert body["path"] == "/context"  # the mounted app sees its own path
    assert body["client_version"] == "2.4.0"
    assert body["request_id"]
    assert body["lang"] == "en"


def test_the_mounted_app_has_its_own_openapi_with_shared_parameters():
    doc = public_app.openapi()
    shared = doc["components"]["parameters"]
    lang = next(name for name, p in shared.items() if p["name"] == "lang")
    welcome_params = doc["paths"]["/welcome"]["get"]["parameters"]
    assert {"$ref": f"#/components/parameters/{lang}"} in welcome_params


def test_robots_txt_comes_from_an_extension(client):
    reply = client.get("/robots.txt", headers=HOST)
    assert reply.status_code == status.HTTP_200_OK
    assert "Disallow: /actuator\n" in reply.text
    assert isinstance(app.get_extension("robots-txt"), RobotsTxt)


def test_openapi_servers_and_default_security(client):
    doc = app.openapi()
    assert [s["url"] for s in doc["servers"]] == ["/", "https://api.example.com"]
    assert doc["security"] == [{"BearerAuth": []}, {}]
