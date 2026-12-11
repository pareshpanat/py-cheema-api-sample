"""Routers that make up API v1. They are registered under one version in ``api/versions.py``."""

from cheema_api_sample.api.v1.routes.advanced import router as advanced_router
from cheema_api_sample.api.v1.routes.health import router as health_router
from cheema_api_sample.api.v1.routes.items import router as items_router

v1_routers = [health_router, items_router, advanced_router]
