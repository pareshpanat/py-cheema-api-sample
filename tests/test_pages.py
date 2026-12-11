import pytest
from cheema import NoMatchFound, TestClient

from cheema_api_sample.main import app
from cheema_api_sample.services.item_service import item_service

client = TestClient(app)
DEFAULT_HEADERS = {"host": "localhost"}


def _reset_items(*names: str):
    item_service._items = []
    item_service._next_id = 1
    for name in names:
        item_service.create_item({"name": name, "description": f"about {name}"})


def test_welcome_page_links_are_built_with_url_for():
    _reset_items("widget")
    response = client.get("/", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert 'href="/static/site.css"' in response.text
    assert 'href="/api/v1/health/"' in response.text
    assert 'href="/api/v2/health/"' in response.text
    assert 'href="/items/1"' in response.text
    assert "deprecated" in response.text


def test_welcome_page_uses_context_processor_values():
    response = client.get("/", headers=DEFAULT_HEADERS)
    assert "<span class=\"env\">dev</span>" in response.text


def test_item_page_renders_template():
    _reset_items("widget")
    response = client.get("/items/1", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert "<h1>widget</h1>" in response.text
    # url_for() inside a template gives an absolute URL.
    assert 'href="http://localhost/api/v2/items/1"' in response.text


def test_item_page_for_missing_item_is_404():
    _reset_items()
    response = client.get("/items/99", headers=DEFAULT_HEADERS)
    assert response.status_code == 404


def test_static_files_are_served():
    response = client.get("/static/site.css", headers=DEFAULT_HEADERS)
    assert response.status_code == 200
    assert "font-family" in response.text


def test_url_path_for_static_and_unknown_names():
    assert app.url_path_for("static", path="site.css") == "/static/site.css"
    assert app.url_path_for("item_page", item_id=3) == "/items/3"
    with pytest.raises(NoMatchFound):
        app.url_path_for("no_such_route")
