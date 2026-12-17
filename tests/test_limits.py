"""Production limits: request timeout, body size, rate limiting, and the readiness route."""

import json

import pytest
from cheema import TestClient, status
from test_v110_features import HOST, _place, _run

from cheema_api_sample.core.app_config import limit_settings
from cheema_api_sample.main import app
from cheema_api_sample.services.carrier import carrier, carrier_breaker


@pytest.fixture
def client():
    with TestClient(app) as running:
        carrier.reset()
        carrier_breaker.reset()
        yield running
        carrier.reset()
        carrier_breaker.reset()


def test_limits_come_from_the_config_file():
    assert app.request_timeout == limit_settings.request_timeout.total_seconds() == 10.0
    assert limit_settings.max_body_kb == 1024
    assert limit_settings.max_concurrency == 200


def test_ready_reports_the_database_and_each_check(client):
    ready = client.get("/ready", headers=HOST)
    assert ready.status_code == status.HTTP_200_OK
    body = ready.json()
    assert body["status"] == "ok"
    assert body["databases"]["main"]["ok"] is True
    assert body["checks"] == {"jobs": {"ok": True}, "carrier": {"ok": True}}
    assert ready.headers["cache-control"] == "no-store"


def test_ready_answers_503_while_the_carrier_circuit_is_open(client):
    order = _place(client)
    carrier.down = True
    for _ in range(carrier_breaker.failure_threshold):
        client.get(f"/api/v2/orders/{order['id']}/shipping-quote", headers=HOST)

    not_ready = client.get("/ready", headers=HOST)
    assert not_ready.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert not_ready.json()["checks"]["carrier"]["ok"] is False


# The limits are read when the app is imported, so these run the app in its own process with
# small limits set through APP_LIMITS__* variables.
LIMITS_SCRIPT = """
import json, sys
sys.path[:0] = ['src', 'tests']
from cheema import TestClient
from test_v110_features import HOST, _csrf, _place
from cheema_api_sample.main import app
from cheema_api_sample.services.carrier import carrier

results = {}
with TestClient(app) as c:
    health = [c.get('/api/v2/health/', headers=HOST) for _ in range(4)]
    results['health'] = [r.status_code for r in health]
    results['retry_after'] = health[-1].headers.get('retry-after')
    results['remaining'] = health[0].headers.get('x-ratelimit-remaining')

    order = _place(c)
    big = {'customer': 'ana', 'item_name': 'x' * 3000, 'quantity': 1, 'unit_price': 1}
    results['big_body'] = c.post('/api/v2/orders/', json=big, headers=_csrf(c)).status_code

    carrier.delay = 1.0  # slower than the 300 ms request timeout below
    results['slow'] = c.get(f"/api/v2/orders/{order['id']}/shipping-quote", headers=HOST).status_code
print(json.dumps(results))
"""


def test_rate_limit_body_size_and_request_timeout(tmp_path):
    limits = {
        "APP_LIMITS__REQUESTS_PER_MINUTE": "3",
        "APP_LIMITS__MAX_BODY_KB": "1",
        "APP_LIMITS__REQUEST_TIMEOUT": "300ms",
        "APP_SHIPPING__TIMEOUT": "5s",
    }
    result = _run(["-c", LIMITS_SCRIPT], tmp_path, **limits)
    results = json.loads(result.stdout.strip().splitlines()[-1])

    # Three requests a minute per address and path; the fourth waits for the window to pass.
    assert results["health"] == [200, 200, 200, 429]
    assert int(results["retry_after"]) > 0
    assert results["remaining"] == "2"
    assert results["big_body"] == status.HTTP_413_CONTENT_TOO_LARGE
    assert results["slow"] == status.HTTP_408_REQUEST_TIMEOUT
