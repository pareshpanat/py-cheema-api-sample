"""py-cheema-api 1.0.5 features used by the sample: Annotated parameters and dependencies, Path() and
parameter constraints, `response: Response`, the `status` module, `Cheema(lifespan=...)`, app metadata,
`app.openapi()` and the `cheema` command line."""

import json
import subprocess
import sys
from datetime import datetime

import cheema
from cheema import TestClient, status

from cheema_api_sample.core.config import PROJECT_ROOT
from cheema_api_sample.main import app
from cheema_api_sample.services.item_service import item_service

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def _csrf_headers() -> dict[str, str]:
    token = client.get("/api/v1/advanced/whoami", headers=DEFAULT_HEADERS).json()["csrf_token"]
    return {**DEFAULT_HEADERS, "x-csrf-token": token}


def _reset_items():
    item_service._items = []
    item_service._next_id = 1


def test_path_constraint_rejects_item_id_below_one():
    response = client.get("/api/v2/items/0", headers=DEFAULT_HEADERS)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    assert response.headers["content-type"].startswith("application/problem+json")


def test_annotated_query_aliases_read_and_check_paging_params():
    _reset_items()
    headers = _csrf_headers()
    for name in ("a", "b", "c"):
        client.post("/api/v2/items/", headers=headers, json={"name": name})

    page = client.get("/api/v2/items/", params={"limit": "1", "offset": "1"}, headers=DEFAULT_HEADERS).json()
    assert [item["name"] for item in page["items"]] == ["b"]

    for params in ({"limit": "0"}, {"limit": "101"}, {"offset": "-1"}, {"limit": "many"}):
        response = client.get("/api/v2/items/", params=params, headers=DEFAULT_HEADERS)
        assert response.status_code == 422, params


def test_create_item_uses_response_parameter_and_response_model():
    _reset_items()
    response = client.post(
        "/api/v2/items/",
        headers=_csrf_headers(),
        json={"name": "widget", "description": "blue"},
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert response.headers["location"] == "/api/v2/items/1"
    assert response.json() == {"id": 1, "name": "widget", "description": "blue"}


def test_annotated_dependency_alias_and_path_constraint():
    response = client.get("/api/v1/advanced/hello/cheema", headers={**DEFAULT_HEADERS, "user-agent": "pytest"})
    assert response.status_code == 200
    assert response.json() == {"hello": "cheema", "ua": "pytest"}

    too_long = client.get(f"/api/v1/advanced/hello/{'x' * 41}", headers=DEFAULT_HEADERS)
    assert too_long.status_code == 422


def test_annotated_query_list_and_header_constraints():
    response = client.get("/api/v1/advanced/search?tags=a&tags=b", headers={**DEFAULT_HEADERS, "x-trace-id": "abc-123"})
    assert response.status_code == 200
    assert response.json() == {"tags": ["a", "b"], "trace_id": "abc-123"}

    no_header = client.get("/api/v1/advanced/search", params={"tags": "a"}, headers=DEFAULT_HEADERS)
    assert no_header.json() == {"tags": ["a"], "trace_id": None}

    bad_header = client.get(
        "/api/v1/advanced/search",
        params={"tags": "a"},
        headers={**DEFAULT_HEADERS, "x-trace-id": "not valid!"},
    )
    assert bad_header.status_code == 422


def test_lifespan_state_is_available_while_the_app_runs():
    with TestClient(app) as running:
        first = running.get("/api/v2/system/info", headers=DEFAULT_HEADERS)
        second = running.get("/api/v2/system/info", headers=DEFAULT_HEADERS)

    assert first.status_code == 200
    body = second.json()
    assert body["framework"] == "py-cheema-api"
    assert body["framework_version"] == cheema.__version__
    datetime.fromisoformat(body["started_at"])
    assert body["uptime_seconds"] >= 0
    # The first request filled the cache (a miss); the second one read it (a hit).
    assert body["cache"]["misses"] >= 1
    assert body["cache"]["hits"] >= 1
    assert body["cache"]["max_entries"] == 256


def test_openapi_has_app_metadata_and_parameter_constraints():
    doc = app.openapi()
    info = doc["info"]
    assert info["description"] == "Sample app demonstrating advanced py-cheema-api capabilities."
    assert info["license"]["name"] == "MIT"
    assert info["contact"]["name"] == "API support"
    assert info["x-docs-auth-header"] == "x-docs-token"
    assert "system" in {tag["name"] for tag in doc["tags"]}

    params = {p["name"]: p["schema"] for p in doc["paths"]["/api/v2/items/"]["get"]["parameters"]}
    assert params["limit"]["minimum"] == 1
    assert params["limit"]["maximum"] == 100
    assert params["offset"]["minimum"] == 0

    # py-cheema-api 1.0.6 drops the ":int" converter from OpenAPI paths; 1.0.5 kept it.
    item_path = doc["paths"].get("/api/v2/items/{item_id}") or doc["paths"]["/api/v2/items/{item_id:int}"]
    item_id = next(p for p in item_path["get"]["parameters"] if p["name"] == "item_id")
    assert item_id["in"] == "path"
    assert item_id["schema"]["minimum"] == 1


def test_cheema_cli_prints_version_and_exports_openapi():
    version = subprocess.run(
        [sys.executable, "-m", "cheema", "--version"], capture_output=True, text=True, check=True
    )
    assert cheema.__version__ in version.stdout + version.stderr

    exported = subprocess.run(
        [sys.executable, "-m", "cheema", "openapi", "--app-dir", "src", "cheema_api_sample.main:app"],
        capture_output=True,
        text=True,
        check=True,
        cwd=PROJECT_ROOT,
    )
    assert json.loads(exported.stdout)["info"]["title"] == app.openapi()["info"]["title"]
