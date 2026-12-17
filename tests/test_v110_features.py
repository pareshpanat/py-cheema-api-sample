"""py-cheema-api 1.1.0 features used by the sample: config files and typed settings, a SQLite database
with versioned migrations, route caching, table exports, feature flags, role checks, audit events,
translations, app events, retry/timeout/circuit breaker, the actuator, scheduled jobs, commands and
JSON logs."""

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import time

import pytest
from cheema import TestClient, status
from cheema.appconfig import ConfigError, bind_settings

from cheema_api_sample.core.app_config import OrderSettings, load_app_config
from cheema_api_sample.core.config import PROJECT_ROOT, settings
from cheema_api_sample.core.events import broadcast, event_counts
from cheema_api_sample.core.problems import EXPRESS_NOT_AVAILABLE, ORDER_NOT_CANCELLABLE
from cheema_api_sample.core.security import JWT_ISSUER
from cheema_api_sample.db.database import DATABASE_PATH
from cheema_api_sample.main import app
from cheema_api_sample.services.carrier import carrier, carrier_breaker

HOST = {"host": "localhost"}
OPS = {**HOST, "x-ops-token": settings.OPS_TOKEN}
ORDER = {"customer": "ana", "item_name": "Desk lamp", "quantity": 2, "unit_price": 19.5}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(*roles: str, sub: str = "sam") -> str:
    """An HS256 JWT signed with JWT_SECRET, as an identity provider would issue it."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = {"sub": sub, "roles": list(roles), "iss": JWT_ISSUER, "exp": int(time.time()) + 600}
    payload = _b64(json.dumps(claims).encode())
    signature = hmac.new(settings.JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def _clear_orders() -> None:
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute("DELETE FROM orders")


@pytest.fixture
def client():
    """A running app (startup has opened the database and applied the migrations), with no orders."""
    with TestClient(app) as running:
        _clear_orders()
        carrier.reset()
        carrier_breaker.reset()
        yield running
        app.features.clear()


def _csrf(client) -> dict[str, str]:
    token = client.get("/api/v1/advanced/whoami", headers=HOST).json()["csrf_token"]
    return {**HOST, "x-csrf-token": token}


def _place(client, **changes) -> dict:
    response = client.post("/api/v2/orders/", json={**ORDER, **changes}, headers=_csrf(client))
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()


# -- config files, profiles and typed settings -----------------------------------------------------


def test_settings_come_from_app_toml_and_the_dev_profile(client):
    body = client.get("/api/v2/orders/settings", headers=HOST).json()
    # app-dev.toml overrides app.toml; keep_cancelled_days keeps the app.toml default.
    assert body == {"keep_cancelled_days": 30, "cleanup_every_minutes": 5, "summary_cache_seconds": 5}
    assert app.config.profiles == ("dev",)
    assert app.config.sources["orders.cleanup_every_minutes"].endswith("app-dev.toml")


def test_app_variables_override_files_and_bad_values_are_reported(monkeypatch):
    monkeypatch.setenv("APP_ORDERS__KEEP_CANCELLED_DAYS", "7")
    config = load_app_config()
    assert bind_settings(OrderSettings, config.get("orders"), prefix="orders").keep_cancelled_days == 7

    monkeypatch.setenv("APP_ORDERS__KEEP_CANCELLED_DAYS", "a week")
    with pytest.raises(ConfigError, match="orders.keep_cancelled_days"):
        bind_settings(OrderSettings, load_app_config().get("orders"), prefix="orders", strict=True)


# -- database, migrations, translations, audit and events ------------------------------------------


def test_migrations_ran_at_startup(client):
    body = client.get("/actuator/migrations", headers=OPS).json()
    assert body["current_version"] == 3
    assert [m["name"] for m in body["migrations"]] == ["create_orders", "add_shipping_method", "create_receipts"]
    assert all(m["state"] == "applied" and m["reversible"] for m in body["migrations"])


def test_place_and_read_an_order(client):
    published = broadcast.published
    response = client.post("/api/v2/orders/", json=ORDER, headers=_csrf(client))

    assert response.status_code == status.HTTP_201_CREATED
    order = response.json()
    assert response.headers["location"] == f"/api/v2/orders/{order['id']}"
    assert order["total"] == 39.0
    assert order["shipping"] == "standard"
    assert order["status_text"] == "Placed"

    fetched = client.get(response.headers["location"], headers=HOST).json()
    assert fetched["id"] == order["id"]
    # Listeners run in the background; by the next request they have run.
    assert event_counts["order.placed"] >= 1
    assert broadcast.published > published

    events = app.audit.query(action="order.placed", limit=1)
    assert events[0].actor == "ana"
    assert events[0].target == str(order["id"])


def test_missing_order_is_a_problem_details_404(client):
    response = client.get("/api/v2/orders/999", headers=HOST)
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.headers["content-type"].startswith("application/problem+json")


def test_status_text_follows_the_callers_language(client):
    order = _place(client)
    path = f"/api/v2/orders/{order['id']}"

    assert client.get(f"{path}?lang=fr", headers=HOST).json()["status_text"] == "Passée"
    spanish = client.get(path, headers={**HOST, "accept-language": "es-MX,es;q=0.9"}).json()
    assert spanish["status_text"] == "Realizado"

    listing = client.get("/api/v2/orders/?lang=fr", headers=HOST).json()
    assert listing["count_text"] == "1 commande"


def test_every_language_has_every_message():
    assert app.translations.missing() == {}


# -- feature flags -----------------------------------------------------------------------------


def test_express_shipping_follows_its_flag(client):
    assert _place(client, shipping="express")["shipping"] == "express"

    app.features.set("express-shipping", False)
    response = client.post("/api/v2/orders/", json={**ORDER, "shipping": "express"}, headers=_csrf(client))
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["type"] == EXPRESS_NOT_AVAILABLE


def test_partial_rollout_gives_each_customer_a_stable_answer():
    app.features.set("express-shipping", True, rollout=25)
    try:
        answers = {f"customer-{i}": app.features.enabled("express-shipping", key=f"customer-{i}") for i in range(200)}
        assert answers == {k: app.features.enabled("express-shipping", key=k) for k in answers}
        assert 20 < sum(answers.values()) < 80
    finally:
        app.features.clear()


def test_export_can_be_switched_off(client):
    _place(client)
    assert client.get("/api/v2/orders/export", headers=HOST).status_code == status.HTTP_200_OK

    app.features.set("order-export", False)
    assert client.get("/api/v2/orders/export", headers=HOST).status_code == status.HTTP_404_NOT_FOUND


# -- exports -----------------------------------------------------------------------------------


def test_export_streams_json_csv_or_ndjson(client):
    _place(client)
    _place(client, customer="bo", quantity=1)

    as_json = client.get("/api/v2/orders/export", headers=HOST)
    assert [row["customer"] for row in as_json.json()] == ["ana", "bo"]

    as_csv = client.get("/api/v2/orders/export?format=csv", headers=HOST)
    assert as_csv.headers["content-type"].startswith("text/csv")
    assert 'filename="orders.csv"' in as_csv.headers["content-disposition"]
    lines = as_csv.text.strip().splitlines()
    assert lines[0] == "id,customer,item_name,quantity,unit_price,total,shipping,status,created_at"
    assert len(lines) == 3

    as_ndjson = client.get("/api/v2/orders/export", headers={**HOST, "accept": "application/x-ndjson"})
    assert [json.loads(line)["total"] for line in as_ndjson.text.strip().splitlines()] == [39.0, 19.5]


# -- route cache ---------------------------------------------------------------------------------


def test_summary_is_cached_until_an_order_changes(client):
    _place(client)
    first = client.get("/api/v2/orders/summary", headers=HOST)
    assert first.json() == {"orders": 1, "placed": 1, "cancelled": 0, "revenue": 39.0}
    etag = first.headers["etag"]

    # A row written behind the app's back doesn't show while the cached answer is fresh...
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute(
            "INSERT INTO orders (customer, item_name, quantity, unit_price, created_at, updated_at)"
            " VALUES ('x', 'y', 1, 1.0, '2026-01-01', '2026-01-01')"
        )
    assert client.get("/api/v2/orders/summary", headers=HOST).json()["orders"] == 1
    not_modified = client.get("/api/v2/orders/summary", headers={**HOST, "if-none-match": etag})
    assert not_modified.status_code == status.HTTP_304_NOT_MODIFIED

    # ...and placing an order through the API clears the "orders" tag.
    _place(client)
    assert client.get("/api/v2/orders/summary", headers=HOST).json()["orders"] == 3


# -- role checks and audit events -------------------------------------------------------------------


def test_only_staff_can_cancel_and_each_try_is_audited(client):
    order = _place(client)
    path = f"/api/v2/orders/{order['id']}/cancel"
    headers = _csrf(client)

    assert client.post(path, headers=headers).status_code == status.HTTP_401_UNAUTHORIZED

    viewer = client.post(path, headers={**headers, "authorization": f"Bearer {make_token('viewer', sub='vic')}"})
    assert viewer.status_code == status.HTTP_403_FORBIDDEN
    assert viewer.json()["required"] == ["staff"]
    assert app.audit.query(action="auth.forbidden", limit=1)[0].actor == "vic"

    # admin includes staff through the role hierarchy.
    admin = client.post(path, headers={**headers, "authorization": f"Bearer {make_token('admin', sub='ada')}"})
    assert admin.status_code == status.HTTP_200_OK
    assert admin.json()["status"] == "cancelled"
    cancelled = app.audit.query(action="order.cancelled", limit=1)[0]
    assert (cancelled.actor, cancelled.outcome) == ("ada", "success")

    again = client.post(path, headers={**headers, "authorization": f"Bearer {make_token('staff')}"})
    assert again.status_code == status.HTTP_409_CONFLICT
    assert again.json()["type"] == ORDER_NOT_CANCELLABLE
    assert event_counts["order.cancelled"] >= 1


# -- retry, timeout and circuit breaker ----------------------------------------------------------


def test_shipping_quote_retries_a_dropped_connection(client):
    order = _place(client, quantity=3)
    carrier.fail_next = 1

    response = client.get(f"/api/v2/orders/{order['id']}/shipping-quote", headers=HOST)
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "order_id": order["id"],
        "carrier": "Example Parcel",
        "shipping": "standard",
        "price": 5.99,
        "days": 5,
    }
    assert carrier.calls == 2


def test_slow_carrier_answers_504(client):
    order = _place(client)
    carrier.delay = 1.0  # the tests set the carrier timeout to 200 ms

    response = client.get(f"/api/v2/orders/{order['id']}/shipping-quote", headers=HOST)
    assert response.status_code == status.HTTP_504_GATEWAY_TIMEOUT


def test_circuit_opens_while_the_carrier_is_down(client):
    order = _place(client)
    path = f"/api/v2/orders/{order['id']}/shipping-quote"
    carrier.down = True

    for _ in range(carrier_breaker.failure_threshold):
        assert client.get(path, headers=HOST).status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    calls = carrier.calls

    rejected = client.get(path, headers=HOST)
    assert rejected.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert int(rejected.headers["retry-after"]) > 0
    assert carrier.calls == calls  # the carrier wasn't called while the circuit was open

    breakers = client.get("/actuator/circuitbreakers", headers=OPS).json()
    assert breakers["circuitBreakers"]["carrier"]["state"] == "open"
    assert "order-reports" in breakers["bulkheads"]
    health = client.get("/actuator/health", headers=OPS).json()
    assert health["components"]["carrier"]["status"] == "DOWN"


# -- actuator and scheduled jobs ------------------------------------------------------------------


def test_actuator_health_is_public_and_the_rest_needs_the_ops_token(client):
    public = client.get("/actuator/health", headers=HOST)
    assert public.json() == {"status": "UP"}

    detailed = client.get("/actuator/health", headers=OPS).json()
    assert detailed["components"]["db"]["status"] == "UP"

    assert client.get("/actuator/info", headers=HOST).json()["app"]["environment"] == "dev"
    for endpoint in ("metrics", "env", "features", "auditevents", "admin/data"):
        assert client.get(f"/actuator/{endpoint}", headers=HOST).status_code == status.HTTP_401_UNAUTHORIZED

    # The dashboard page holds no data; everything it shows comes from endpoints that need the token.
    assert client.get("/actuator/admin", headers=HOST).headers["content-type"].startswith("text/html")
    summary = client.get("/actuator/admin/data", headers=OPS).json()
    assert summary["status"] == "UP"
    assert summary["profiles"] == ["dev"]


def test_actuator_env_masks_secrets(client):
    body = json.dumps(client.get("/actuator/env", headers=OPS).json())
    assert settings.JWT_SECRET not in body
    assert settings.OPS_TOKEN not in body


def test_cleanup_job_is_scheduled(client):
    body = client.get("/actuator/scheduledtasks", headers=OPS).json()
    job = body["schedulers"]["scheduler"]["jobs"][0]
    assert job["name"] == "purge-cancelled-orders"
    assert job["trigger"] == {"type": "every", "seconds": 300.0}
    assert body["schedulers"]["scheduler"]["lock"] == "sqlite"


# -- commands, migrations CLI and JSON logs -----------------------------------------------------------


def _run(args: list[str], tmp_path, **env: str) -> subprocess.CompletedProcess:
    environment = {**os.environ, "APP_ENV": "dev", "APP_DATABASE__PATH": str(tmp_path / "cli.db"), **env}
    return subprocess.run(
        [sys.executable, *args], capture_output=True, text=True, check=True, cwd=PROJECT_ROOT, env=environment
    )


def test_seed_command_and_migrate_status(tmp_path):
    app_args = ["--app-dir", "src", "--app", "cheema_api_sample.main:app"]
    seeded = _run(["-m", "cheema", "cmd", *app_args, "seed-orders", "--count", "3"], tmp_path)
    assert json.loads(seeded.stdout) == {"added": 3}

    migrations = _run(["-m", "cheema", "migrate", "status", "--json", *app_args], tmp_path)
    assert "add_shipping_method" in migrations.stdout

    with sqlite3.connect(tmp_path / "cli.db") as db:
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 3


def test_json_logs_write_one_access_line_per_request(tmp_path):
    script = (
        "import sys\n"
        "sys.path.insert(0, 'src')\n"
        "from cheema import TestClient\n"
        "from cheema_api_sample.main import app\n"
        "with TestClient(app) as c:\n"
        "    c.get('/api/v2/health/', headers={'host': 'localhost'})\n"
    )
    result = _run(["-c", script], tmp_path, LOG_FORMAT="json")
    lines = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    access = [line for line in lines if line.get("logger") == "cheema.access"]
    assert len(access) == 1
    assert access[0]["http"]["status_code"] == 200
    assert access[0]["request_id"]
    # The plain-text lines from StructuredLoggingMiddleware are off with JSON logs.
    assert not [line for line in result.stdout.splitlines() if line.startswith("[http]")]
