from cheema import TestClient

from cheema_api_sample.main import app
from cheema_api_sample.services.item_service import item_service

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}
PROBLEM_JSON = "application/problem+json"


def _csrf_headers() -> dict[str, str]:
    whoami = client.get("/api/v1/advanced/whoami", headers=DEFAULT_HEADERS)
    token = whoami.json()["csrf_token"]
    return {**DEFAULT_HEADERS, "x-csrf-token": token}


def test_unknown_route_is_a_problem():
    response = client.get("/does-not-exist", headers=DEFAULT_HEADERS)
    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["type"] == "about:blank"
    assert body["title"] == "Not Found"
    assert body["status"] == 404
    assert body["instance"] == "/does-not-exist"


def test_http_error_with_problem_type():
    item_service._items = []
    response = client.post("/api/v1/items/", headers=_csrf_headers(), json={"name": "forbidden"})
    assert response.status_code == 400
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["type"] == "https://example.com/problems/forbidden-item-name"
    assert body["title"] == "Bad Request"
    assert body["detail"] == "Invalid item name"
    assert body["name"] == "forbidden"


def test_validation_error_keeps_errors_list():
    response = client.post("/api/v1/items/", headers=_csrf_headers(), json={"name": ""})
    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["detail"] == "Validation Error"
    assert body["errors"][0]["loc"] == ["body", "name"]


def test_typed_http_error_from_advanced_demo():
    response = client.get("/api/v1/advanced/demo-error", headers=DEFAULT_HEADERS)
    assert response.status_code == 409
    assert response.headers["content-type"] == PROBLEM_JSON
    assert response.json()["detail"] == "Conflict example"


def test_middleware_errors_use_problem_details_too():
    # TrustedHostMiddleware rejects unknown hosts with the same format.
    response = client.get("/api/v2/health/", headers={"host": "evil.example.com"})
    assert response.status_code == 400
    assert response.headers["content-type"] == PROBLEM_JSON


def test_openapi_documents_problem_responses():
    spec = client.get("/openapi.json", headers=DEFAULT_HEADERS).json()
    responses = spec["paths"]["/api/v2/items/"]["post"]["responses"]
    assert PROBLEM_JSON in responses["422"]["content"]
