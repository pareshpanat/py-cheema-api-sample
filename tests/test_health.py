from cheema_api_sample.main import app


def test_health_check():
    from cheema import TestClient

    client = TestClient(app)
    response = client.get("/api/v1/health/", headers={"host": "localhost"})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "environment": "dev",
        "debug": True,
    }
