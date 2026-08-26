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


def test_create_item_returns_all_fields():
    _reset_items()
    response = client.post(
        "/api/v1/items/",
        headers=_csrf_headers(),
        json={"name": "widget", "description": "a widget"},
    )
    assert response.status_code == 201
    assert response.json() == {"id": 1, "name": "widget", "description": "a widget"}


def test_create_item_without_description_defaults_to_null():
    _reset_items()
    response = client.post(
        "/api/v1/items/",
        headers=_csrf_headers(),
        json={"name": "gadget"},
    )
    assert response.status_code == 201
    assert response.json() == {"id": 1, "name": "gadget", "description": None}


def test_create_item_rejects_forbidden_name():
    _reset_items()
    response = client.post(
        "/api/v1/items/",
        headers=_csrf_headers(),
        json={"name": "forbidden"},
    )
    assert response.status_code == 400


def test_list_items_empty():
    _reset_items()
    response = client.get("/api/v1/items/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert response.json() == []


def test_list_items_returns_created_items():
    _reset_items()
    headers = _csrf_headers()
    client.post("/api/v1/items/", headers=headers, json={"name": "widget"})
    client.post("/api/v1/items/", headers=headers, json={"name": "gadget"})

    response = client.get("/api/v1/items/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    names = [item["name"] for item in response.json()]
    assert names == ["widget", "gadget"]


def test_list_items_pagination():
    _reset_items()
    headers = _csrf_headers()
    for name in ("a", "b", "c"):
        client.post("/api/v1/items/", headers=headers, json={"name": name})

    response = client.get("/api/v1/items/", params={"limit": "1", "offset": "1"}, headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    names = [item["name"] for item in response.json()]
    assert names == ["b"]


def test_list_items_default_limit_and_offset():
    _reset_items()
    response = client.get("/api/v1/items/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
