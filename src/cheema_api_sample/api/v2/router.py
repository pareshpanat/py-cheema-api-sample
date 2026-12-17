"""Routers that make up API v2.

v2 reuses v1's health check unchanged (the same handler serves both versions) and replaces the
items endpoints with a paged envelope, item lookup by id and a ``Location`` header on create. It also
adds a category-tree endpoint, a system-info endpoint that reads values created by the app's lifespan,
SQLite-backed orders (py-cheema-api 1.1.0) and file uploads.
"""

from cheema_api_sample.api.v1.routes.health import router as health_router
from cheema_api_sample.api.v2.routes.categories import router as categories_router
from cheema_api_sample.api.v2.routes.files import router as files_router
from cheema_api_sample.api.v2.routes.items import router as items_router
from cheema_api_sample.api.v2.routes.orders import router as orders_router
from cheema_api_sample.api.v2.routes.system import router as system_router

v2_routers = [health_router, items_router, categories_router, system_router, orders_router, files_router]
