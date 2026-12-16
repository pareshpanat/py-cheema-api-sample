"""Orders stored in SQLite, showing most of what py-cheema-api 1.1.0 added.

- ``Conn`` / ``Tx``: a pooled connection per request, and a transaction that commits when the
  handler returns (``db/database.py``); the table comes from versioned migrations.
- ``table_response()``: ``GET /orders/export`` streams JSON, CSV or NDJSON (``?format=`` or ``Accept``).
- ``cache=RouteCache(...)``: ``GET /orders/summary`` is served from the route cache, with an ``ETag``,
  until an order changes and the ``orders`` tag is cleared.
- ``require_feature()`` and ``app.features.enabled(..., key=...)``: the export can be switched off,
  and express shipping is rolled out to a share of customers.
- ``require_roles()`` and ``app.audit(...)``: only staff can cancel, and each try is recorded.
- ``use_translator()``: ``status_text`` in the caller's language.
- ``app.emit()`` and ``broadcast``: order events for listeners and for ``GET /orders/events``.
- ``fetch_quote()``: a carrier call behind retry, timeout and a circuit breaker.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from cheema import (
    APIRouter,
    EventSourceResponse,
    HTTPError,
    Model,
    Path,
    Query,
    Request,
    Response,
    RouteCache,
    Translator,
    require_feature,
    status,
    table_response,
    use_settings,
    use_translator,
)

from cheema_api_sample.core.app_config import OrderSettings, order_settings
from cheema_api_sample.core.events import ORDERS_CHANNEL, broadcast
from cheema_api_sample.core.problems import EXPRESS_NOT_AVAILABLE, ORDER_NOT_CANCELLABLE, ORDER_NOT_FOUND
from cheema_api_sample.core.security import StaffUser
from cheema_api_sample.db.database import Conn, Tx
from cheema_api_sample.schemas.order import Order, OrderCreate, OrderSummary, ShippingQuote
from cheema_api_sample.services import order_service
from cheema_api_sample.services.carrier import build_report, fetch_quote

router = APIRouter(prefix="/orders", tags=["orders"])

OrderId = Annotated[int, Path(ge=1, description="Order id")]
Lang = Annotated[Translator, use_translator()]
SUMMARY_TAG = "orders"


class OrderList(Model):
    orders: list[Order]
    count: int
    count_text: str


def _present(order: dict, t: Translator) -> dict:
    return {**order, "status_text": t(f"order.status.{order['status']}")}


def _not_found(order_id: int) -> HTTPError:
    return HTTPError(status.HTTP_404_NOT_FOUND, "Order not found", {"order_id": order_id}, problem_type=ORDER_NOT_FOUND)


@router.get("/", response_model=OrderList, summary="List orders")
async def list_orders(
    conn: Conn,
    t: Lang,
    order_status: Annotated[str | None, Query(alias="status", pattern="^(placed|cancelled)$")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    orders = await order_service.list_orders(conn, status=order_status, limit=limit, offset=offset)
    return {
        "orders": [_present(order, t) for order in orders],
        "count": len(orders),
        "count_text": t("order.count", count=len(orders)),
    }


@router.post(
    "/",
    response_model=Order,
    status_code=status.HTTP_201_CREATED,
    summary="Place an order",
    responses={400: {"description": "Express shipping isn't available for this customer yet"}},
)
async def create_order(req: Request, payload: OrderCreate, conn: Tx, t: Lang, response: Response):
    app = req.app
    # A stable percentage rollout: the same customer always gets the same answer.
    if payload.get("shipping") == "express" and not app.features.enabled("express-shipping", key=payload["customer"]):
        raise HTTPError(
            status.HTTP_400_BAD_REQUEST,
            "Express shipping isn't available for this customer yet",
            {"customer": payload["customer"]},
            problem_type=EXPRESS_NOT_AVAILABLE,
        )
    order = await order_service.create_order(conn, payload)
    app.audit(
        "order.placed", actor=payload["customer"], target=order["id"], details={"total": order["total"]}, request=req
    )
    await app.emit("order.placed", order)
    await app.cache.invalidate(tag=SUMMARY_TAG)
    response.headers["location"] = req.url_path_for("v2:get_order", order_id=order["id"])
    return _present(order, t)


@router.get(
    "/summary",
    response_model=OrderSummary,
    summary="Order counts and revenue (cached)",
    # The summary is the same for every caller, so requests that carry cookies or a token are
    # cached too (skip_authorized=False). Placing or cancelling an order clears the "orders" tag.
    cache=RouteCache(ttl=order_settings.summary_cache_seconds, tags=(SUMMARY_TAG,), skip_authorized=False),
)
async def order_summary(conn: Conn):
    # build_report() is a bulkhead: at most a few summaries are built at once, the rest get a 503.
    return await build_report(lambda: order_service.summary(conn))


@router.get(
    "/export",
    summary="Export orders as JSON, CSV or NDJSON",
    description="Pick the format with `?format=csv|ndjson|json` or the `Accept` header.",
    dependencies=[require_feature("order-export")],
)
async def export_orders(req: Request, conn: Conn):
    # Rows are read from the database in batches and streamed as they come.
    return table_response(
        req,
        order_service.iterate_orders(conn),
        columns=order_service.EXPORT_COLUMNS,
        filename="orders",
    )


@router.get("/events", summary="Order events as server-sent events")
async def order_events():
    return EventSourceResponse(broadcast.sse(ORDERS_CHANNEL, event="order", json_data=True))


@router.get("/settings", summary="Order settings from the config files")
async def current_settings(config: OrderSettings = use_settings(OrderSettings)):
    # Bound from config/app.toml, config/app-<APP_ENV>.toml and APP_ORDERS__* variables at startup.
    return asdict(config)


@router.get(
    "/{order_id:int}",
    response_model=Order,
    summary="Get one order",
    responses={404: {"description": "Order not found"}},
)
async def get_order(order_id: OrderId, conn: Conn, t: Lang):
    order = await order_service.get_order(conn, order_id)
    if order is None:
        raise _not_found(order_id)
    return _present(order, t)


@router.post(
    "/{order_id:int}/cancel",
    response_model=Order,
    summary="Cancel an order (staff only)",
    responses={401: {"description": "No token"}, 403: {"description": "Not staff"}, 409: {"description": "Not placed"}},
)
async def cancel_order(req: Request, order_id: OrderId, conn: Tx, t: Lang, me=StaffUser):
    changed = await order_service.cancel_order(conn, order_id)
    order = await order_service.get_order(conn, order_id)
    if order is None:
        raise _not_found(order_id)
    if not changed:
        req.app.audit(
            "order.cancelled", target=order_id, outcome="failure", details={"status": order["status"]}, request=req
        )
        raise HTTPError(
            status.HTTP_409_CONFLICT,
            "Only placed orders can be cancelled",
            {"order_id": order_id, "status": order["status"]},
            problem_type=ORDER_NOT_CANCELLABLE,
        )
    # The actor defaults to the user the role check let through (the token's "sub").
    req.app.audit("order.cancelled", target=order_id, request=req)
    await req.app.emit("order.cancelled", order)
    await req.app.cache.invalidate(tag=SUMMARY_TAG)
    return _present(order, t)


@router.get(
    "/{order_id:int}/shipping-quote",
    response_model=ShippingQuote,
    summary="Shipping quote from the carrier",
    responses={503: {"description": "Carrier circuit open"}, 504: {"description": "Carrier too slow"}},
)
async def shipping_quote(order_id: OrderId, conn: Conn):
    order = await order_service.get_order(conn, order_id)
    if order is None:
        raise _not_found(order_id)
    quote = await fetch_quote(quantity=order["quantity"], shipping=order["shipping"])
    return {"order_id": order_id, "shipping": order["shipping"], **quote}
