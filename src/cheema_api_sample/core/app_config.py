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


@dataclass(frozen=True)
class McpSettings:
    resource_url: str = "http://localhost:8000/mcp"
    # Tools from other MCP servers (1.2.1). Each one is off while its address is empty.
    genie_space: str = ""
    genie_host: str = ""
    cortex_database: str = ""
    cortex_schema: str = ""
    cortex_server: str = ""
    cortex_account: str = ""
    cortex_read_only: tuple[str, ...] = ()
    remote_url: str = ""
    remote_prefix: str = "docs_"
    # Folder of approved tool fingerprints, one JSON file per server. Empty keeps them in memory.
    pins_dir: str = ""


@dataclass(frozen=True)
class LimitSettings:
    request_timeout: timedelta = timedelta(seconds=10)
    max_body_kb: int = 1024
    max_concurrency: int = 200
    requests_per_minute: int = 120


@dataclass(frozen=True)
class UploadSettings:
    folder: str = "data/uploads"
    max_file_kb: int = 512
    allowed_types: tuple[str, ...] = ("text/plain", "text/csv", "application/pdf", "image/png", "image/jpeg")


@dataclass(frozen=True)
class AssistantSettings:
    # Pages the assistant may fetch for a question; empty allows any public host.
    fetch_allowed_hosts: tuple[str, ...] = ()
    fetch_timeout: timedelta = timedelta(seconds=5)
    fetch_max_kb: int = 512
    # Programs the assistant may suggest commands for.
    allowed_programs: tuple[str, ...] = ("git",)
    # Hosts that links in the assistant's replies may point to.
    link_hosts: tuple[str, ...] = ("example.com", "*.example.com")


@dataclass(frozen=True)
class JobSettings:
    workers_in_app: bool = True
    workers: int = 2
    receipt_retries: int = 3


@dataclass(frozen=True)
class ReportSettings:
    daily_cron: str = "0 2 * * *"
    timezone: str = "UTC"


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
mcp_settings: McpSettings = bind_settings(McpSettings, app_config.get("mcp"), prefix="mcp")
limit_settings: LimitSettings = bind_settings(LimitSettings, app_config.get("limits"), prefix="limits")
upload_settings: UploadSettings = bind_settings(UploadSettings, app_config.get("uploads"), prefix="uploads")
assistant_settings: AssistantSettings = bind_settings(
    AssistantSettings, app_config.get("assistant"), prefix="assistant"
)
job_settings: JobSettings = bind_settings(JobSettings, app_config.get("jobs"), prefix="jobs")
report_settings: ReportSettings = bind_settings(ReportSettings, app_config.get("reports"), prefix="reports")

SETTINGS_SECTIONS = {
    DatabaseSettings: "database",
    OrderSettings: "orders",
    ShippingSettings: "shipping",
    OpsSettings: "ops",
    McpSettings: "mcp",
    LimitSettings: "limits",
    UploadSettings: "uploads",
    AssistantSettings: "assistant",
    JobSettings: "jobs",
    ReportSettings: "reports",
}
