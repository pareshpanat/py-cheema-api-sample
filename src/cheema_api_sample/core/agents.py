"""Tools for AI agents over MCP (py-cheema-api 1.2.0).

``/mcp`` serves a few order routes as tools that Claude and other agents can call, plus read-only
ops tools from the actuator, an order resource and a ready-made prompt.

- Nothing is a tool until it's chosen here, and only read routes are offered (no ``allow_writes``),
  so an agent can look but can't place or cancel orders.
- The endpoint needs a JWT from the sample's issuer whose audience (``aud``) is
  ``mcp.resource_url`` from config/app.toml. Without one, agents get a 401 that tells them where to
  sign in. Each tool call then runs through the app with the same token, so a route's own checks
  still apply: the sales report tool still needs the ``orders:report`` scope.
- Ops tools call the actuator's routes. The ``x-ops-token`` header is passed on to them, so the
  actuator's own token still decides who reads metrics.
- Each tool call is an ``mcp.tool_call`` audit event.
- Tools from other MCP servers (1.2.1): ``add_data_tools()`` offers a Databricks Genie space
  (``genie_*``), a Snowflake-managed MCP server with Cortex Analyst and Cortex Search (``cortex_*``)
  and any other MCP server, each when ``[mcp]`` in config/app.toml names it. They're called through
  this endpoint, so the same sign-in, audit log and limits apply. They're pinned: a tool whose
  name, description or schema changes after it was first listed is refused until you approve it,
  so a server can't slip new instructions to the agent later.

Connect Claude Code to a running app with:

    claude mcp add --transport http orders http://localhost:8000/mcp --header "Authorization: Bearer $TOKEN"

or, with no server running, over stdio:

    claude mcp add orders -e MCP_TOKEN=$TOKEN -- \
        cheema mcp --app-dir src cheema_api_sample.main:app --token-env MCP_TOKEN
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from cheema import Cheema, jwt_auth
from cheema.actuator import Actuator
from cheema.mcp import MCPServer
from cheema.mcp.remote import RemoteServer

from cheema_api_sample.api.v2.routes.orders import get_order, list_orders, order_summary, sales_report
from cheema_api_sample.core.app_config import McpSettings, mcp_settings, ops_settings
from cheema_api_sample.core.config import settings
from cheema_api_sample.core.security import JWT_ISSUER

MCP_PATH = "/mcp"

# The same issuer and secret as the rest of the app; add_mcp() also checks aud == resource_url.
agent_auth = jwt_auth(settings.JWT_SECRET, issuer=JWT_ISSUER)


def add_data_tools(mcp: MCPServer, config: McpSettings, environ: Mapping[str, str] = os.environ) -> list[RemoteServer]:
    """Offer tools from the MCP servers that ``config`` names: Genie, Cortex and one other.

    Tokens come from ``DATABRICKS_TOKEN``, ``SNOWFLAKE_PAT`` and ``REMOTE_MCP_TOKEN``. Nothing
    connects here: each server's tools are listed when an agent first asks, so a slow or stopped
    server never holds up startup. With ``pins_dir`` set, the approved fingerprints are kept in
    ``<pins_dir>/<server>.json``; commit that folder, so a tool that changed is caught on the first
    listing after a deploy. ``server.approve()`` (after you've checked a changed tool) writes it.
    """

    def pins(name: str) -> Path | None:
        return Path(config.pins_dir) / f"{name}.json" if config.pins_dir else None

    servers = []
    if config.genie_space:
        # Genie only reads data, so its tools are offered as read-only: genie_query_space_<space>.
        servers.append(
            mcp.add_databricks_genie(
                config.genie_space,
                host=config.genie_host or None,
                token=environ.get("DATABRICKS_TOKEN"),
                pins=pins("genie"),
            )
        )
    if config.cortex_server:
        # Snowflake doesn't mark tools read-only; only those in cortex_read_only are offered,
        # since this endpoint doesn't allow writes.
        servers.append(
            mcp.add_snowflake_cortex(
                config.cortex_database,
                config.cortex_schema,
                config.cortex_server,
                account=config.cortex_account or None,
                token=environ.get("SNOWFLAKE_PAT"),
                token_type="PROGRAMMATIC_ACCESS_TOKEN",
                read_only=list(config.cortex_read_only),
                pins=pins("cortex"),
            )
        )
    if config.remote_url:
        servers.append(
            mcp.add_remote(
                config.remote_url,
                prefix=config.remote_prefix,
                token=environ.get("REMOTE_MCP_TOKEN"),
                pins=pins("remote"),
            )
        )
    return servers


def register_agents(app: Cheema, actuator: Actuator) -> None:
    mcp = app.add_mcp(
        MCP_PATH,
        instructions=(
            "Tools for a small shop's orders. Use list_orders and get_order to look orders up, "
            "order_summary for totals, and get_health or get_metrics when something seems slow."
        ),
        auth=agent_auth,
        resource_url=mcp_settings.resource_url,
        scopes=["orders:read"],
        forward_headers=[ops_settings.token_header],
    )

    # Routes as tools. The routes live in api/v2/routes/orders.py; marking them here keeps the
    # agent setup in one place. name= gives short tool names (the app's operation ids are long).
    mcp.expose(list_orders, name="list_orders", description="List orders. Filter by status (placed or cancelled).")
    mcp.expose(get_order, name="get_order", description="Look up one order by id, with its item, total and status.")
    mcp.expose(order_summary, name="order_summary", description="Order counts and revenue across all orders.")
    mcp.expose(sales_report, name="sales_report", description="Daily sales totals. Needs the orders:report scope.")

    # One order as a resource agents can read by address: orders://orders/42
    mcp.expose_resource(get_order, uri="orders://orders/{order_id}", name="order")

    # Read-only ops tools: get_health, get_info, get_metrics, get_circuit_breakers, get_scheduled_tasks.
    mcp.add_ops(actuator, include=["health", "info", "metrics", "circuitbreakers", "scheduledtasks"])

    @mcp.prompt(title="Investigate slow orders")
    def investigate_slow_orders(window: str = "1h"):
        """Steps to find out why order requests got slow."""
        return (
            f"Orders feel slow over the last {window}. Call get_metrics and look at the p95 latency of the "
            "/api/v2/orders routes, then get_circuit_breakers to see whether the carrier breaker is open, "
            "then get_health. Say what you found and what you would check next."
        )

    # Genie, Cortex and other MCP servers, when config/app.toml names them (off by default).
    add_data_tools(mcp, mcp_settings)
