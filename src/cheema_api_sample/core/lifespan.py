"""App startup and shutdown with ``Cheema(lifespan=...)`` (py-cheema-api 1.0.5).

The lifespan is an async context manager: code before ``yield`` runs once at startup and code after
it runs at shutdown. A yielded dict becomes ``app.state`` values, which handlers read with
``app_state_dependency()`` (see ``api/v2/routes/system.py``).

Startup order: ``add_state_resource()`` resources, this lifespan, ``on_event("startup")`` handlers,
then mounted apps. Shutdown runs in reverse.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from cheema import Cheema, MemoryCache


@asynccontextmanager
async def lifespan(app: Cheema) -> AsyncIterator[dict]:
    # One in-memory cache for the whole app. When it is full the least recently used entry goes
    # first, and expired entries are swept every 60 seconds while it is written to.
    cache = MemoryCache(max_entries=256, sweep_interval=60)
    yield {"started_at": datetime.now(UTC), "cache": cache}
    await cache.clear()
