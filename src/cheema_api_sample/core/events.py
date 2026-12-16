"""App events and a broadcast channel for order updates (py-cheema-api 1.1.0).

- ``await app.emit("order.placed", order)`` runs the ``@app.on(...)`` listeners in the background;
  they stay in the worker that emitted them.
- ``broadcast.publish("orders", ...)`` reaches every subscriber of the channel, and
  ``GET /api/v2/orders/events`` streams it as server-sent events. With the default
  ``BROADCAST_URL=memory://`` that is this process only; set ``BROADCAST_URL=redis://host:6379/0``
  (``pip install "py-cheema-api[redis]"``) to reach every worker and server.
"""

from __future__ import annotations

import os
from collections import Counter

from cheema import Broadcast, Cheema, Event

ORDERS_CHANNEL = "orders"

broadcast = Broadcast(os.getenv("BROADCAST_URL") or "memory://")

# Counts of each event this worker has seen, shown by GET /api/v2/system/info.
event_counts: Counter[str] = Counter()


def register_events(app: Cheema) -> None:
    app.add_broadcast(broadcast)

    @app.on("order.*")
    async def count_order_events(event: Event):
        event_counts[event.name] += 1

    @app.on("order.*")
    async def publish_order_event(event: Event):
        await broadcast.publish(ORDERS_CHANNEL, {"event": event.name, "order": event.data})
