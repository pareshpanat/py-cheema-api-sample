import json

from cheema import TestClient

from cheema_api_sample.main import app

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def _csrf_headers() -> dict[str, str]:
    whoami = client.get("/api/v1/advanced/whoami", headers=DEFAULT_HEADERS)
    token = whoami.json()["csrf_token"]
    return {**DEFAULT_HEADERS, "x-csrf-token": token}


def test_advanced_negotiate_json_default():
    response = client.get("/api/v1/advanced/negotiate", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert response.json() == {"message": "json"}


def test_advanced_plain_note():
    response = client.post(
        "/api/v1/advanced/plain-note",
        headers={**_csrf_headers(), "content-type": "text/plain"},
        content="hello cheema",
    )
    assert response.status_code == 200
    assert response.json() == {"note": "hello cheema"}


def test_advanced_create_user_validation_and_success():
    ok = client.post(
        "/api/v1/advanced/users",
        headers={**_csrf_headers(), "content-type": "application/json"},
        content=json.dumps({"fullName": "Paresh", "age": 28}),
    )
    assert ok.status_code == 200
    assert ok.json() == {"id": 1, "name": "Paresh", "age": 28}

    bad = client.post(
        "/api/v1/advanced/users",
        headers={**_csrf_headers(), "content-type": "application/json"},
        content=json.dumps({"fullName": "admin", "age": 21}),
    )
    assert bad.status_code == 422
    assert bad.headers["content-type"] == "application/problem+json"
    assert bad.json()["detail"] == "Validation Error"
