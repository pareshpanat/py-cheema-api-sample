from cheema import TestClient

from cheema_api_sample.main import app

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def _csrf_headers() -> dict[str, str]:
    whoami = client.get("/api/v1/advanced/whoami", headers=DEFAULT_HEADERS)
    token = whoami.json()["csrf_token"]
    return {**DEFAULT_HEADERS, "x-csrf-token": token}


def test_category_tree_is_summarized():
    tree = {"name": "root", "children": [{"name": "a", "children": [{"name": "b"}]}, {"name": "c"}]}
    response = client.post("/api/v2/categories/", headers=_csrf_headers(), json=tree)
    assert response.status_code == 200
    assert response.json() == {"name": "root", "total": 4, "depth": 3}


def test_nested_category_is_validated():
    tree = {"name": "root", "children": [{"name": ""}]}
    response = client.post("/api/v2/categories/", headers=_csrf_headers(), json=tree)
    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "children", 0, "name"]


def test_category_schema_refers_to_itself():
    schemas = client.get("/openapi.json", headers=DEFAULT_HEADERS).json()["components"]["schemas"]
    assert schemas["Category"]["properties"]["children"]["items"] == {"$ref": "#/components/schemas/Category"}
