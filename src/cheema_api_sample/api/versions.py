"""API versioning with ``app.include_version()``.

Each version's routers are served under that version's prefix (``/api/v1``, ``/api/v2``). Route
names get a ``"<version>:"`` prefix (``url_for("v2:get_item", item_id=1)``) and OpenAPI operation
ids a ``<version>_`` prefix, so the same endpoint name can exist in both versions.

When ``API_V1_DEPRECATED_ON`` / ``API_V1_SUNSET_ON`` / ``API_V1_MIGRATION_URL`` are set, every v1
response carries ``Deprecation`` (RFC 9745), ``Sunset`` (RFC 8594) and ``Link: <...>; rel="deprecation"``
headers, and v1 operations are marked deprecated in OpenAPI.
"""

from cheema import Cheema

from cheema_api_sample.api.v1.router import v1_routers
from cheema_api_sample.api.v2.router import v2_routers
from cheema_api_sample.core.config import settings


def register_api_versions(app: Cheema) -> None:
    v1_options = {
        "prefix": settings.API_V1_PREFIX,
        "deprecated": settings.API_V1_DEPRECATED_ON or False,
        "sunset": settings.API_V1_SUNSET_ON,
        "link": settings.API_V1_MIGRATION_URL,
    }
    for router in v1_routers:
        app.include_version("v1", router, **v1_options)

    for router in v2_routers:
        app.include_version("v2", router, prefix=settings.API_V2_PREFIX)
