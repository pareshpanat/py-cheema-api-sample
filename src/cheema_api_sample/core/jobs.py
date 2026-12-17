"""Durable background jobs and a daily cron job (py-cheema-api 1.1.0).

- ``JobQueue(SQLiteJobStore(...))`` keeps jobs in SQLite, so a job queued before a restart still runs
  after it. Each order queues one ``send_receipt`` job; the idempotency key stops it being queued twice.
- ``RetryPolicy`` retries a failing job with a growing delay; once the retries are used up the job stays
  in the store as failed (``jobs.failed_jobs()``, ``jobs.replay(id)``).
- ``app.add_job_queue(jobs, workers=...)`` runs the workers inside the web process. Set
  ``[jobs] workers_in_app = false`` and run them on their own with
  ``cheema worker --app-dir src cheema_api_sample.main:app`` (``--burst`` runs what is due, then exits).
- ``@app.cron(...)`` runs the daily sales report at a fixed time, from ``[reports]`` in config/app.toml.
"""

from __future__ import annotations

from cheema import Cheema, JobQueue, RetryPolicy, SQLiteJobStore

from cheema_api_sample.core.app_config import job_settings, report_settings
from cheema_api_sample.db.database import database, sibling_file
from cheema_api_sample.services import order_service

jobs = JobQueue(SQLiteJobStore(sibling_file("-jobs.db")), name="orders", workers=job_settings.workers)

RECEIPT_RETRY = RetryPolicy(max_retries=job_settings.receipt_retries, base_delay=0.5, max_delay=10)


async def queue_receipt(order_id: int) -> str:
    """Queue the receipt for an order and return the job id."""
    return await jobs.enqueue(
        "send_receipt", {"order_id": order_id}, retry=RECEIPT_RETRY, idempotency_key=f"receipt:{order_id}"
    )


@jobs.job("send_receipt")
async def send_receipt(payload: dict, job) -> dict:
    # A real app would email the customer here. The sample writes the receipt to the database.
    async with database.acquire() as conn:
        order = await order_service.get_order(conn, payload["order_id"])
        if order is None:
            # Raising marks this try as failed; RECEIPT_RETRY tries again later. That also covers a
            # worker that picks the job up before the order's transaction has committed.
            raise LookupError(f"order {payload['order_id']} not found")
        await order_service.record_receipt(conn, order, attempts=job.attempts)
    return {"order_id": order["id"], "sent_to": order["customer"]}


def register_jobs(app: Cheema) -> None:
    app.add_job_queue(jobs, workers=job_settings.workers_in_app)

    @app.cron(report_settings.daily_cron, timezone=report_settings.timezone, name="daily-sales-report")
    async def daily_sales_report():
        async with database.acquire() as conn:
            days = await order_service.daily_totals(conn, days=1)
        app.log_event(
            "orders.daily_report",
            orders=sum(day["orders"] for day in days),
            revenue=round(sum(day["revenue"] for day in days), 2),
        )
