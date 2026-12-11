from cheema import TestClient

from cheema_api_sample.main import app

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def test_both_versions_are_registered():
    versions = app.api_versions
    assert versions["v1"]["prefix"] == "/api/v1"
    assert versions["v1"]["deprecated"] is True
    assert versions["v2"]["prefix"] == "/api/v2"
    assert versions["v2"]["deprecated"] is False


def test_v1_responses_carry_deprecation_headers():
    response = client.get("/api/v1/health/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    # 2026-12-01 and 2027-06-30 come from API_V1_DEPRECATED_ON / API_V1_SUNSET_ON in .env.dev
    assert response.headers["deprecation"] == "@1796083200"
    assert response.headers["sunset"] == "Wed, 30 Jun 2027 00:00:00 GMT"
    assert '<https://example.com/docs/migrate-to-v2>; rel="deprecation"' in response.headers["link"]


def test_v2_responses_have_no_deprecation_headers():
    response = client.get("/api/v2/health/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert "deprecation" not in response.headers
    assert "sunset" not in response.headers


def test_shared_handler_serves_both_versions():
    v1 = client.get("/api/v1/health/", headers=DEFAULT_HEADERS)
    v2 = client.get("/api/v2/health/", headers=DEFAULT_HEADERS)
    assert v1.json() == v2.json()


def test_route_names_are_namespaced_per_version():
    assert app.url_path_for("v1:list_items") == "/api/v1/items/"
    assert app.url_path_for("v2:list_items") == "/api/v2/items/"
    assert app.url_path_for("v2:get_item", item_id=7) == "/api/v2/items/7"


def test_openapi_marks_v1_deprecated_and_prefixes_operation_ids():
    spec = client.get("/openapi.json", headers=DEFAULT_HEADERS).json()
    v1_list = spec["paths"]["/api/v1/items/"]["get"]
    v2_list = spec["paths"]["/api/v2/items/"]["get"]
    assert v1_list["deprecated"] is True
    assert not v2_list.get("deprecated", False)
    assert v1_list["operationId"].startswith("v1_")
    assert v2_list["operationId"].startswith("v2_")
