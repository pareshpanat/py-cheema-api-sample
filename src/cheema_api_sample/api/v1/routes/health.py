from __future__ import annotations

from cheema import APIRouter

from cheema_api_sample.core.config import settings

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/", summary="Health check")
async def health_check():
    return {
        "status": "ok",
        "environment": settings.APP_ENV,
        "debug": settings.DEBUG,
    }
