from cheema import TestClient

from cheema_api_sample.main import app

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def test_welcome_page_returns_html():
    response = client.get("/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert response.headers.get("content-type") == "text/html; charset=utf-8"
    assert "<h1>" in response.text


def test_welcome_page_excluded_from_openapi():
    spec = client.get("/openapi.json", headers=DEFAULT_HEADERS).json()
    assert "/" not in spec.get("paths", {})


def test_status_route_requires_docs_token():
    response = client.get("/admin/status", headers=DEFAULT_HEADERS)
    assert response.status_code == 401


def test_status_route_with_valid_token():
    response = client.get(
        "/admin/status",
        headers={**DEFAULT_HEADERS, "x-docs-token": "demo-docs"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "routes" in body
    assert any(route["path"] == "/api/v1/items/" for route in body["routes"])
