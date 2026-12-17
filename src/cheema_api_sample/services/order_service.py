"""Orders kept in SQLite, written as plain SQL with the connection helpers (py-cheema-api 1.1.0).

Every function takes the connection the route got from ``use_database()``, so a route that asks
for ``Tx`` runs all of its calls in one transaction.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from cheema import SQLiteConnection

from cheema_api_sample.schemas.order import OrderCreate

ORDER_COLUMNS = "id, customer, item_name, quantity, unit_price, shipping, status, created_at, updated_at"
EXPORT_COLUMNS = ["id", "customer", "item_name", "quantity", "unit_price", "total", "shipping", "status", "created_at"]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _with_total(row: dict) -> dict:
    return {**row, "total": round(row["quantity"] * row["unit_price"], 2)}


async def create_order(conn: SQLiteConnection, payload: OrderCreate | dict) -> dict:
    now = _now()
    order_id = await conn.execute_returning_id(
        "INSERT INTO orders (customer, item_name, quantity, unit_price, shipping, status, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, 'placed', ?, ?)",
        (
            payload["customer"],
            payload["item_name"],
            payload["quantity"],
            payload["unit_price"],
            payload.get("shipping", "standard"),
            now,
            now,
        ),
    )
    return await get_order(conn, order_id)


async def get_order(conn: SQLiteConnection, order_id: int) -> dict | None:
    row = await conn.fetch_one(f"SELECT {ORDER_COLUMNS} FROM orders WHERE id = ?", (order_id,))
    return _with_total(row) if row else None


async def list_orders(
    conn: SQLiteConnection, *, status: str | None = None, limit: int = 50, offset: int = 0
) -> list[dict]:
    if status:
        rows = await conn.fetch_all(
            f"SELECT {ORDER_COLUMNS} FROM orders WHERE status = ? ORDER BY id LIMIT ? OFFSET ?", (status, limit, offset)
        )
    else:
        rows = await conn.fetch_all(f"SELECT {ORDER_COLUMNS} FROM orders ORDER BY id LIMIT ? OFFSET ?", (limit, offset))
    return [_with_total(row) for row in rows]


async def iterate_orders(conn: SQLiteConnection) -> AsyncIterator[dict]:
    """Every order, read in batches, so an export of a large table never sits in memory."""
    async for row in conn.iterate(f"SELECT {ORDER_COLUMNS} FROM orders ORDER BY id"):
        yield _with_total(row)


async def cancel_order(conn: SQLiteConnection, order_id: int) -> int:
    return await conn.execute(
        "UPDATE orders SET status = 'cancelled', updated_at = ? WHERE id = ? AND status = 'placed'", (_now(), order_id)
    )


async def summary(conn: SQLiteConnection) -> dict:
    row = await conn.fetch_one(
        "SELECT COUNT(*) AS orders,"
        " COALESCE(SUM(status = 'placed'), 0) AS placed,"
        " COALESCE(SUM(status = 'cancelled'), 0) AS cancelled,"
        " COALESCE(SUM(CASE WHEN status = 'placed' THEN quantity * unit_price ELSE 0 END), 0) AS revenue"
        " FROM orders"
    )
    return {**row, "revenue": round(row["revenue"], 2)}


async def daily_totals(conn: SQLiteConnection, *, days: int) -> list[dict]:
    """Placed orders and revenue per day (UTC) for the last ``days`` days, newest first."""
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    rows = await conn.fetch_all(
        "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS orders, SUM(quantity * unit_price) AS revenue"
        " FROM orders WHERE status = 'placed' AND created_at >= ? GROUP BY day ORDER BY day DESC",
        (since,),
    )
    return [{**row, "revenue": round(row["revenue"], 2)} for row in rows]


async def record_receipt(conn: SQLiteConnection, order: dict, *, attempts: int) -> None:
    """Save the receipt once; a job that runs again for the same order changes nothing."""
    await conn.execute(
        "INSERT OR IGNORE INTO receipts (order_id, customer, total, attempts, sent_at) VALUES (?, ?, ?, ?, ?)",
        (order["id"], order["customer"], order["total"], attempts, _now()),
    )


async def get_receipt(conn: SQLiteConnection, order_id: int) -> dict | None:
    return await conn.fetch_one(
        "SELECT order_id, customer, total, attempts, sent_at FROM receipts WHERE order_id = ?", (order_id,)
    )


async def purge_cancelled(conn: SQLiteConnection, *, older_than_days: int) -> int:
    cutoff = (datetime.now(UTC) - timedelta(days=older_than_days)).isoformat()
    return await conn.execute("DELETE FROM orders WHERE status = 'cancelled' AND updated_at < ?", (cutoff,))


async def delete_all(conn: SQLiteConnection) -> int:
    await conn.execute("DELETE FROM receipts")
    return await conn.execute("DELETE FROM orders")
