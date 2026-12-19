"""py-cheema-api 1.2.0: order routes, ops info, a resource and a prompt served to AI agents over MCP
(core/agents.py), tested the way an agent calls them with MCPTestClient."""

import base64
import hashlib
import hmac
import json
import sqlite3
import time

import pytest
from cheema.testing import MCPError, MCPTestClient

from cheema_api_sample.core.app_config import mcp_settings
from cheema_api_sample.core.config import settings
from cheema_api_sample.core.security import JWT_ISSUER
from cheema_api_sample.db.database import DATABASE_PATH
from cheema_api_sample.main import app

HOST = {"host": "localhost"}
OPS = {"x-ops-token": settings.OPS_TOKEN}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def agent_token(*, scope: str = "orders:read", aud: str | None = None) -> str:
    """An HS256 JWT for an agent, with the MCP endpoint as its audience."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = {
        "sub": "agent",
        "iss": JWT_ISSUER,
        "aud": aud or mcp_settings.resource_url,
        "scope": scope,
        "exp": int(time.time()) + 600,
    }
    payload = _b64(json.dumps(claims).encode())
    signature = hmac.new(settings.JWT_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def _reset_orders() -> int:
    with sqlite3.connect(DATABASE_PATH) as db:
        db.execute("DELETE FROM orders")
        cur = db.execute(
            "INSERT INTO orders (customer, item_name, quantity, unit_price, status, created_at, updated_at)"
            " VALUES ('ana', 'Desk lamp', 2, 19.5, 'placed', datetime('now'), datetime('now'))"
        )
        return cur.lastrowid


@pytest.fixture
def agent():
    with MCPTestClient(app, token=agent_token(), headers=HOST) as mcp:
        yield mcp


def test_agents_see_only_the_chosen_read_only_tools(agent):
    tools = {t["name"]: t for t in agent.list_tools()}
    assert sorted(tools) == [
        "get_circuit_breakers",
        "get_health",
        "get_info",
        "get_metrics",
        "get_order",
        "get_scheduled_tasks",
        "list_orders",
        "order_summary",
        "sales_report",
    ]
    assert all(t["annotations"]["readOnlyHint"] for t in tools.values())
    assert tools["get_order"]["inputSchema"]["required"] == ["order_id"]


def test_an_agent_looks_up_orders(agent):
    order_id = _reset_orders()
    listed = agent.call_tool("list_orders", {"status": "placed"})
    assert listed["isError"] is False, listed
    assert listed["structuredContent"]["count"] == 1
    found = agent.call_tool("get_order", {"order_id": order_id})
    assert found["structuredContent"]["customer"] == "ana"
    missing = agent.call_tool("get_order", {"order_id": order_id + 1000})
    assert missing["isError"] is True and "404" in missing["content"][0]["text"]
    contents = agent.read_resource(f"orders://orders/{order_id}")
    assert json.loads(contents[0]["text"])["item_name"] == "Desk lamp"


def test_the_endpoint_needs_a_token_for_this_audience():
    with MCPTestClient(app, headers=HOST) as anonymous:
        with pytest.raises(MCPError) as info:
            anonymous.list_tools()
        assert info.value.status == 401
    with MCPTestClient(app, token=agent_token(aud="https://other.example.com/mcp"), headers=HOST) as wrong:
        with pytest.raises(MCPError) as info:
            wrong.list_tools()
        assert info.value.status == 401


def test_route_scopes_still_apply_to_tool_calls():
    with MCPTestClient(app, token=agent_token(), headers=HOST) as reader:
        with pytest.raises(MCPError) as info:
            reader.call_tool("sales_report", {"days": 7})
        assert info.value.status == 403
    with MCPTestClient(app, token=agent_token(scope="orders:read orders:report"), headers=HOST) as reporter:
        result = reporter.call_tool("sales_report", {"days": 7})
        assert result["isError"] is False, result
        assert result["structuredContent"]["days"] == 7


def test_ops_tools_use_the_actuator_token():
    with MCPTestClient(app, token=agent_token(), headers=HOST) as no_ops:
        # health is public on the actuator; metrics needs the x-ops-token header as well.
        # Since 1.2.1 the actuator's refusal is a tool error that names forward_headers, not a 401
        # from the MCP endpoint, so the agent knows its own token was fine.
        assert no_ops.call_tool("get_health")["structuredContent"]["status"] in ("UP", "DOWN")
        refused = no_ops.call_tool("get_metrics")
        assert refused["isError"] is True
        assert "HTTP 401" in refused["content"][0]["text"]
        assert "forward_headers" in refused["content"][0]["text"]
    with MCPTestClient(app, token=agent_token(), headers={**HOST, **OPS}) as ops:
        metrics = ops.call_tool("get_metrics")
        assert metrics["isError"] is False, metrics
        breakers = ops.call_tool("get_circuit_breakers")
        assert breakers["isError"] is False, breakers


def test_the_prompt_walks_through_a_slow_orders_check(agent):
    assert [p["name"] for p in agent.list_prompts()] == ["investigate_slow_orders"]
    prompt = agent.get_prompt("investigate_slow_orders", {"window": "30m"})
    assert "30m" in prompt["messages"][0]["content"]["text"]
