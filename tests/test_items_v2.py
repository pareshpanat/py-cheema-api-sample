from cheema import TestClient

from cheema_api_sample.main import app
from cheema_api_sample.services.item_service import item_service

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def _csrf_headers() -> dict[str, str]:
    whoami = client.get("/api/v1/advanced/whoami", headers=DEFAULT_HEADERS)
    token = whoami.json()["csrf_token"]
    return {**DEFAULT_HEADERS, "x-csrf-token": token}


def _reset_items():
    item_service._items = []
    item_service._next_id = 1


def test_create_item_sets_location_header():
    _reset_items()
    response = client.post("/api/v2/items/", headers=_csrf_headers(), json={"name": "widget"})
    assert response.status_code == 201
    assert response.json() == {"id": 1, "name": "widget", "description": None}
    assert response.headers["location"] == "/api/v2/items/1"

    follow = client.get(response.headers["location"], headers=DEFAULT_HEADERS)
    assert follow.status_code == 200
    assert follow.json()["name"] == "widget"


def test_list_items_returns_paged_envelope_with_next_link():
    _reset_items()
    headers = _csrf_headers()
    for name in ("a", "b", "c"):
        client.post("/api/v2/items/", headers=headers, json={"name": name})

    first = client.get("/api/v2/items/", params={"limit": "2"}, headers=DEFAULT_HEADERS).json()
    assert [item["name"] for item in first["items"]] == ["a", "b"]
    assert first["total"] == 3
    assert first["next"] == "http://localhost/api/v2/items/?limit=2&offset=2"

    last = client.get("/api/v2/items/", params={"limit": "2", "offset": "2"}, headers=DEFAULT_HEADERS).json()
    assert [item["name"] for item in last["items"]] == ["c"]
    assert last["next"] is None


def test_get_missing_item_is_a_typed_problem():
    _reset_items()
    response = client.get("/api/v2/items/42", headers=DEFAULT_HEADERS)
    assert response.status_code == 404
    assert response.json()["type"] == "https://example.com/problems/item-not-found"
    assert response.json()["item_id"] == 42
