"""Ops features added in py-cheema-api 1.1.0: actuator and admin dashboard, scheduled jobs,
after-startup hooks, ``cheema cmd`` commands and the audit log.

- ``/actuator/health`` (and ``/liveness``, ``/readiness``) and ``/actuator/info`` are public, for
  load balancers and probes. Everything else needs the ``x-ops-token`` header (``OPS_TOKEN``).
  The dashboard page at ``/actuator/admin`` holds no data itself: it asks for the token, keeps it
  in the browser tab until the tab closes, and sends it with every call for data.
- The cleanup job runs every ``orders.cleanup_every_minutes``. A SQLite lock beside the database
  makes it run once per slot even with ``cheema run --workers 4`` on one machine; use
  ``RedisLock("redis://...")`` when several machines share the work.
- Audit events go to a SQLite table that outlives restarts, and to the ``cheema.events`` log.
  The log is chained (1.2.1): each event carries the hash of the one before it, with an HMAC key
  from ``AUDIT_CHAIN_KEY`` when it is set, so an edited, removed or reordered event shows up in
  ``app.audit.verify()`` and ``cheema cmd ... verify-audit``.
"""

from __future__ import annotations

import logging

from cheema import (
    AuditLog,
    Cheema,
    LoggingAuditSink,
    Request,
    Scheduler,
    SQLiteAuditSink,
    SQLiteLock,
)
from cheema.actuator import Actuator

from cheema_api_sample.core.app_config import ops_settings, order_settings
from cheema_api_sample.core.config import settings
from cheema_api_sample.db.database import database, sibling_file
from cheema_api_sample.services import order_service
from cheema_api_sample.services.carrier import carrier_breaker

log = logging.getLogger("cheema_api_sample")

ACTUATOR_ENDPOINTS = [
    "health",
    "info",
    "metrics",
    "prometheus",
    "loggers",
    "env",
    "mappings",
    "startup",
    "scheduledtasks",
    "circuitbreakers",
    "features",
    "auditevents",
    "migrations",
    "threaddump",
    "admin",
]


def ops_only(req: Request) -> bool:
    return req.headers.get(ops_settings.token_header) == settings.OPS_TOKEN


def carrier_health() -> dict:
    info = carrier_breaker.info()
    return {
        "ok": carrier_breaker.state != "open",
        "state": carrier_breaker.state,
        "consecutive_failures": info["consecutive_failures"],
    }


def register_ops(app: Cheema) -> Actuator:
    app.use_audit(
        AuditLog(
            [SQLiteAuditSink(sibling_file("-audit.db")), LoggingAuditSink()],
            chain=True,
            chain_key=settings.AUDIT_CHAIN_KEY,
        )
    )

    actuator = app.add_actuator(
        "/actuator",
        include=ACTUATOR_ENDPOINTS,
        auth=ops_only,
        info={"app": {"environment": settings.APP_ENV}, "build": {"version": settings.VERSION}},
        health_checks={"carrier": carrier_health},
    )

    app.add_scheduler(Scheduler(lock=SQLiteLock(sibling_file("-scheduler.db"))))

    @app.every(minutes=order_settings.cleanup_every_minutes, jitter=10, timeout=60, name="purge-cancelled-orders")
    async def purge_cancelled_orders():
        async with database.acquire() as conn:
            removed = await order_service.purge_cancelled(conn, older_than_days=order_settings.keep_cancelled_days)
        if removed:
            app.log_event("orders.purged", removed=removed)

    @app.after_startup
    async def report_ready(app: Cheema):
        async with database.acquire() as conn:
            orders = await conn.fetch_val("SELECT COUNT(*) FROM orders", default=0)
        app.log_event("sample.ready", orders=orders, environment=settings.APP_ENV)

    @app.command()
    async def seed_orders(count: int = 10, *, customer: str = "demo", app=None):
        """Add example orders: cheema cmd --app-dir src --app cheema_api_sample.main:app seed-orders --count 5"""
        async with database.acquire() as conn:
            async with conn.transaction():
                for i in range(count):
                    payload = {
                        "customer": customer,
                        "item_name": f"Sample item {i + 1}",
                        "quantity": 1 + i % 3,
                        "unit_price": 9.5,
                    }
                    await order_service.create_order(conn, payload)
        return {"added": count}

    @app.command()
    async def verify_audit(app=None):
        """Check that no audit event was edited, removed or reordered: cheema cmd ... verify-audit"""
        problems = app.audit.verify()
        return {"ok": not problems, "problems": problems}

    @app.command()
    async def purge_orders(days: int = order_settings.keep_cancelled_days, app=None):
        """Remove cancelled orders older than --days now, without waiting for the scheduled job."""
        async with database.acquire() as conn:
            removed = await order_service.purge_cancelled(conn, older_than_days=days)
        return {"removed": removed}

    return actuator
