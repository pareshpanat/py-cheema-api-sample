"""Config files, profiles and typed settings (py-cheema-api 1.1.0).

``config/app.toml`` holds the defaults and ``config/app-<APP_ENV>.toml`` overrides them, so
``APP_ENV`` doubles as the config profile. Any key can be overridden with an ``APP_`` variable:
``APP_ORDERS__KEEP_CANCELLED_DAYS=7`` sets ``orders.keep_cancelled_days``.

The dataclasses below are checked when the app starts (``app.add_settings(..., strict=True)``), so
a typo or a bad value stops startup with one message listing every problem. Handlers get them with
``use_settings(OrderSettings)``; other code with ``app.get_settings(OrderSettings)``.

Secrets, hosts and docs settings stay in ``.env.<APP_ENV>`` and ``core/config.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from cheema import Config, load_config
from cheema.appconfig import bind_settings

from cheema_api_sample.core.config import settings

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"


@dataclass(frozen=True)
class DatabaseSettings:
    path: str = "data/sample.db"


@dataclass(frozen=True)
class OrderSettings:
    keep_cancelled_days: int = 30
    cleanup_every_minutes: int = 60
    summary_cache_seconds: int = 30


@dataclass(frozen=True)
class ShippingSettings:
    timeout: timedelta = timedelta(seconds=2)
    attempts: int = 3
    failure_threshold: int = 5
    reset_after: timedelta = timedelta(seconds=30)
    max_concurrent_reports: int = 4


@dataclass(frozen=True)
class OpsSettings:
    token_header: str = "x-ops-token"


def load_app_config() -> Config:
    # dotenv=False: core/config.py already loads .env.<APP_ENV>.
    return load_config("app", directory=CONFIG_DIR, profiles=settings.APP_ENV, dotenv=False)


app_config = load_app_config()

# A few values are needed while the app is being set up (before startup binds the settings), so
# they are bound here from the same config. Startup checks them again with the rest.
database_settings: DatabaseSettings = bind_settings(DatabaseSettings, app_config.get("database"), prefix="database")
order_settings: OrderSettings = bind_settings(OrderSettings, app_config.get("orders"), prefix="orders")
shipping_settings: ShippingSettings = bind_settings(ShippingSettings, app_config.get("shipping"), prefix="shipping")
ops_settings: OpsSettings = bind_settings(OpsSettings, app_config.get("ops"), prefix="ops")

SETTINGS_SECTIONS = {
    DatabaseSettings: "database",
    OrderSettings: "orders",
    ShippingSettings: "shipping",
    OpsSettings: "ops",
}
