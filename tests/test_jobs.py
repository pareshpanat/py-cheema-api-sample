"""Durable background jobs, `cheema worker` and the daily cron job (core/jobs.py)."""

import asyncio
import logging
import sqlite3
import time

import pytest
from cheema import AsyncTestClient, RetryPolicy, TestClient, status
from test_v110_features import HOST, OPS, _clear_orders, _place, _run

from cheema_api_sample.core.jobs import jobs, queue_receipt
from cheema_api_sample.core.problems import ORDER_NOT_FOUND, RECEIPT_NOT_SENT
from cheema_api_sample.db.database import DATABASE_PATH
from cheema_api_sample.main import app


@pytest.fixture
def client():
    with TestClient(app) as running:
        _clear_orders()
        yield running


def _wait_for_receipt(client, order_id: int, seconds: float = 5.0):
    deadline = time.monotonic() + seconds
    while True:
        response = client.get(f"/api/v2/orders/{order_id}/receipt", headers=HOST)
        if response.status_code == status.HTTP_200_OK or time.monotonic() > deadline:
            return response
        time.sleep(0.1)


def test_each_new_order_gets_a_receipt_from_a_background_job(client):
    order = _place(client)
    response = _wait_for_receipt(client, order["id"])
    assert response.status_code == status.HTTP_200_OK, response.text
    receipt = response.json()
    assert receipt["order_id"] == order["id"]
    assert receipt["customer"] == "ana"
    assert receipt["total"] == order["total"]
    assert receipt["attempts"] >= 1


def test_receipt_not_sent_yet_and_unknown_orders(client):
    # An order written straight to the database has no job queued, so its receipt never comes.
    with sqlite3.connect(DATABASE_PATH) as db:
        order_id = db.execute(
            "INSERT INTO orders (customer, item_name, quantity, unit_price, status, created_at, updated_at)"
            " VALUES ('bo', 'Mug', 1, 4.5, 'placed', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
        ).lastrowid
    pending = client.get(f"/api/v2/orders/{order_id}/receipt", headers=HOST)
    assert pending.status_code == status.HTTP_404_NOT_FOUND
    assert pending.json()["type"] == RECEIPT_NOT_SENT

    missing = client.get("/api/v2/orders/999999/receipt", headers=HOST)
    assert missing.json()["type"] == ORDER_NOT_FOUND


def test_a_receipt_is_queued_once_and_a_failing_job_is_retried_then_kept():
    async def scenario():
        async with AsyncTestClient(app):
            # The idempotency key stops the same receipt being queued twice.
            assert await queue_receipt(424242) == await queue_receipt(424242)

            # No order 999999: every try fails, then the job stays in the store as failed.
            job_id = await jobs.enqueue(
                "send_receipt", {"order_id": 999999}, retry=RetryPolicy(max_retries=1, base_delay=0.05)
            )
            for _ in range(100):
                job = await jobs.get_job(job_id)
                if job.status == "failed":
                    break
                await asyncio.sleep(0.05)
            assert job.status == "failed"
            assert job.attempts == 2
            assert "order 999999 not found" in job.error
            assert job_id in [failed.id for failed in await jobs.failed_jobs()]

    asyncio.run(scenario())


def test_cheema_worker_runs_the_jobs_when_the_app_does_not(tmp_path):
    no_workers = {"APP_JOBS__WORKERS_IN_APP": "false"}
    script = (
        "import sys\n"
        "sys.path[:0] = ['src', 'tests']\n"
        "from cheema import TestClient\n"
        "from test_v110_features import HOST, _place\n"
        "from cheema_api_sample.main import app\n"
        "with TestClient(app) as c:\n"
        "    order = _place(c)\n"
        "    print(c.get(f\"/api/v2/orders/{order['id']}/receipt\", headers=HOST).status_code)\n"
    )
    placed = _run(["-c", script], tmp_path, **no_workers)
    assert placed.stdout.strip().splitlines()[-1] == "404"  # queued, but nothing ran it

    worker = _run(["-m", "cheema", "worker", "--app-dir", "src", "cheema_api_sample.main:app", "--burst"], tmp_path)
    assert "ran 1 job(s)" in worker.stderr
    with sqlite3.connect(tmp_path / "cli.db") as db:
        assert db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0] == 1


def test_daily_sales_report_runs_on_a_cron_schedule(caplog):
    async def scenario():
        async with AsyncTestClient(app) as client:
            response = await client.get("/actuator/scheduledtasks", headers=OPS)
            listed = response.json()["schedulers"]["scheduler"]["jobs"]
            report = next(job for job in listed if job["name"] == "daily-sales-report")
            assert report["trigger"] == {"type": "cron", "expression": "0 2 * * *", "timezone": "UTC"}

            # Run it now instead of waiting for 02:00 UTC.
            with caplog.at_level(logging.INFO, logger="cheema.events"):
                await app.schedulers["scheduler"].run_now("daily-sales-report")

    asyncio.run(scenario())
    assert any(record.getMessage() == "orders.daily_report" for record in caplog.records)
