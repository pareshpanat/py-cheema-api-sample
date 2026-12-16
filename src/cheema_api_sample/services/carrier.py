"""A pretend shipping carrier, called with retry, timeout and a circuit breaker (py-cheema-api 1.1.0).

Real carriers are other HTTP services that can be slow or down. The decorators below wrap the call:

- ``@timeout`` gives each try its own time limit (504 when it runs out),
- ``@retry`` tries again on a dropped connection, with backoff,
- the ``CircuitBreaker`` stops calling the carrier while it keeps failing (503 with ``Retry-After``).

Order matters: every try gets its own timeout, the retries happen inside the breaker, and the
breaker counts one failure only after all tries fail. ``/actuator/circuitbreakers`` shows its state.

``FakeCarrier`` stands in for the real client so the sample runs with no network; replace it with
your carrier's SDK or an HTTP call.
"""

from __future__ import annotations

import asyncio

from cheema import CircuitBreaker, bulkhead, retry, timeout

from cheema_api_sample.core.app_config import shipping_settings

PRICES = {"standard": (4.99, 5), "express": (14.99, 1)}


class FakeCarrier:
    def __init__(self) -> None:
        self.down = False  # every call fails while True
        self.fail_next = 0  # the next N calls fail, then calls work again
        self.delay = 0.0  # seconds each call takes
        self.calls = 0

    async def quote(self, *, quantity: int, shipping: str) -> dict:
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.down or self.fail_next > 0:
            self.fail_next = max(0, self.fail_next - 1)
            raise ConnectionError("carrier unreachable")
        base, days = PRICES[shipping]
        return {"carrier": "Example Parcel", "price": round(base + 0.5 * (quantity - 1), 2), "days": days}

    def reset(self) -> None:
        self.__init__()


carrier = FakeCarrier()

carrier_breaker = CircuitBreaker(
    "carrier",
    failure_threshold=shipping_settings.failure_threshold,
    reset_timeout=shipping_settings.reset_after.total_seconds(),
)


@carrier_breaker
@retry(attempts=shipping_settings.attempts, on=ConnectionError, backoff=0.05, max_backoff=1.0)
@timeout(shipping_settings.timeout.total_seconds())
async def fetch_quote(*, quantity: int, shipping: str) -> dict:
    return await carrier.quote(quantity=quantity, shipping=shipping)


@bulkhead(shipping_settings.max_concurrent_reports, name="order-reports")
async def build_report(build):
    """Run ``build()`` with at most ``max_concurrent_reports`` reports at once (503 when full)."""
    return await build()
