"""Scope checks, JWT checks on WebSockets, and the sample's WebSocket routes."""

import asyncio
import hashlib
import hmac
import json
import time

import pytest
from cheema import AsyncTestClient, TestClient, status
from test_v110_features import HOST, _b64, _clear_orders, _place, make_token

from cheema_api_sample.core.config import settings
from cheema_api_sample.core.security import JWT_ISSUER
from cheema_api_sample.main import app

LIVE = "/api/v2/orders/live"
WS_BASE = "/api/v1/advanced"


def token(**claims) -> str:
    """An HS256 JWT with the sample's issuer, a 10-minute expiry and any extra claims."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = {"sub": "sam", "iss": JWT_ISSUER, "exp": int(time.time()) + 600, **claims}
    body = {name: value for name, value in body.items() if value is not None}  # exp=None leaves it out
    payload = _b64(json.dumps(body).encode())
    signature = hmac.new(settings.JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def bearer(value: str) -> dict[str, str]:
    return {**HOST, "authorization": f"Bearer {value}"}


@pytest.fixture
def client():
    with TestClient(app) as running:
        _clear_orders()
        yield running


# -- require_scopes() ------------------------------------------------------------------------------


def test_sales_report_needs_the_orders_report_scope(client):
    order = _place(client)
    assert client.get("/api/v2/orders/report", headers=HOST).status_code == status.HTTP_401_UNAUTHORIZED

    no_scope = client.get("/api/v2/orders/report", headers=bearer(make_token("staff")))
    assert no_scope.status_code == status.HTTP_403_FORBIDDEN
    assert no_scope.json()["missing"] == ["orders:report"]

    allowed = client.get("/api/v2/orders/report?days=1", headers=bearer(token(scope="orders:read orders:report")))
    assert allowed.status_code == status.HTTP_200_OK, allowed.text
    body = allowed.json()
    assert body["days"] == 1
    assert body["totals"][0]["orders"] == 1
    assert body["totals"][0]["revenue"] == order["total"]


# -- WebSockets ------------------------------------------------------------------------------------


def run(scenario):
    async def main():
        async with AsyncTestClient(app) as ws_client:
            await scenario(ws_client)

    asyncio.run(main())


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"token": "not-a-jwt"},
        {"token": token(exp=int(time.time()) - 60)},
        {"token": token(exp=None)},
    ],
    ids=["no token", "malformed", "expired", "no expiry"],
)
def test_live_orders_refuses_a_missing_or_bad_token(params):
    async def scenario(c):
        with pytest.raises(RuntimeError):
            await c.websocket_connect(LIVE, headers=HOST, params=params)

    run(scenario)


def test_live_orders_sends_order_events_to_a_signed_in_client():
    async def scenario(c):
        socket = await c.websocket_connect(LIVE, headers=HOST, params={"token": make_token("staff")})
        assert await socket.receive_json() == {"event": "hello", "user": "sam"}

        csrf = (await c.get("/api/v1/advanced/whoami", headers=HOST)).json()["csrf_token"]
        order = {"customer": "lee", "item_name": "Lamp", "quantity": 1, "unit_price": 12.0}
        placed = await c.post("/api/v2/orders/", json=order, headers={**HOST, "x-csrf-token": csrf})
        assert placed.status_code == status.HTTP_201_CREATED, placed.text

        event = await asyncio.wait_for(socket.receive_json(), timeout=3)
        assert event["event"] == "order.placed"
        assert event["order"]["id"] == placed.json()["id"]
        await socket.close()

    run(scenario)


def test_chat_socket_picks_a_subprotocol():
    async def scenario(c):
        socket = await c.websocket_connect(f"{WS_BASE}/ws/alice", headers=HOST, subprotocols=["json.v1"])
        await socket.send_text("hi")
        assert await socket.receive_text() == "alice:hi (json.v1)"

    run(scenario)


def test_secure_socket_needs_a_token():
    async def scenario(c):
        socket = await c.websocket_connect(f"{WS_BASE}/ws-secure", headers=HOST, params={"token": "abc"})
        assert await socket.receive_text() == "token:abc"
        with pytest.raises(RuntimeError):
            await c.websocket_connect(f"{WS_BASE}/ws-secure", headers=HOST)

    run(scenario)


def test_room_messages_reach_everyone_in_the_room():
    async def scenario(c):
        listener = await c.websocket_connect(f"{WS_BASE}/ws/room/lobby", headers=HOST)
        speaker = await c.websocket_connect(f"{WS_BASE}/ws/room/lobby", headers=HOST)
        await speaker.send_text("hello")
        assert await asyncio.wait_for(listener.receive_text(), timeout=3) == "[lobby] hello"
        await listener.close()

    run(scenario)
