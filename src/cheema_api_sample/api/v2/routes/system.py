"""Values created by the app's lifespan, read with ``Annotated`` dependency aliases (1.0.5)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

import cheema
from cheema import APIRouter, MemoryCache, Model, app_state_dependency

router = APIRouter(prefix="/system", tags=["system"])

# Reusable aliases: any handler can take `started_at: StartedAt` or `cache: AppCache`.
StartedAt = Annotated[datetime, app_state_dependency("started_at", expected_type=datetime)]
AppCache = Annotated[MemoryCache, app_state_dependency("cache", expected_type=MemoryCache)]


class CacheStats(Model):
    size: int
    max_entries: int
    hits: int
    misses: int
    sets: int
    evictions: int
    expirations: int


class SystemInfo(Model):
    framework: str
    framework_version: str
    started_at: datetime
    uptime_seconds: float
    cache: CacheStats


async def _framework_info() -> dict[str, str]:
    return {"framework": "py-cheema-api", "framework_version": cheema.__version__}


@router.get("/info", response_model=SystemInfo, summary="Framework version, uptime and cache stats")
async def system_info(started_at: StartedAt, cache: AppCache):
    # get_or_set() runs the factory once per key, even when many requests miss at the same time.
    framework = await cache.get_or_set("system:framework", _framework_info, ttl=300)
    return {
        **framework,
        # Sent as ISO 8601 text: response_model validation in py-cheema-api 1.0.5 accepts a datetime
        # field as a string, not as a datetime object.
        "started_at": started_at.isoformat(),
        "uptime_seconds": round((datetime.now(UTC) - started_at).total_seconds(), 3),
        "cache": cache.stats(),
    }
