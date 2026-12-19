import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _resolve_env_file() -> Path:
    explicit_file = os.getenv("ENV_FILE")
    if explicit_file:
        explicit_path = Path(explicit_file)
        return explicit_path if explicit_path.is_absolute() else PROJECT_ROOT / explicit_path
    return PROJECT_ROOT / f".env.{os.getenv('APP_ENV', 'dev')}"


def _to_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _to_date(value: str | None) -> date | None:
    """Parse an ISO date such as 2026-12-01; an empty value means "not set"."""
    if value is None or not value.strip():
        return None
    return date.fromisoformat(value.strip())


def _split_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _is_prod_env(app_env: str) -> bool:
    return app_env.strip().lower() in {"prod", "production"}


def _validate_production_secrets(
    app_env: str, session_secret: str, jwt_secret: str, docs_token: str, ops_token: str, webhook_secret: str
) -> None:
    if not _is_prod_env(app_env):
        return

    weak_values = {
        "",
        "replace-with-strong-secret",
        "replace-with-strong-jwt-secret",
        "replace-docs-token",
        "dev-session-secret",
        "dev-secret",
        "demo-docs",
        "replace-ops-token",
        "demo-ops",
        "replace-webhook-secret",
        "dev-webhook-secret",
    }
    if any(value in weak_values for value in (session_secret, jwt_secret, docs_token, ops_token, webhook_secret)):
        raise RuntimeError(
            "Production settings are unsafe. "
            "Configure strong SESSION_SECRET, JWT_SECRET, DOCS_TOKEN, OPS_TOKEN and WEBHOOK_SECRET values."
        )


env_file_path = _resolve_env_file()
_load_env_file(env_file_path)


@dataclass(frozen=True)
class Settings:
    APP_NAME: str
    VERSION: str
    API_V1_PREFIX: str
    API_V2_PREFIX: str
    API_V1_DEPRECATED_ON: date | None
    API_V1_SUNSET_ON: date | None
    API_V1_MIGRATION_URL: str | None
    DOCS_URL: str
    REDOC_URL: str
    OPENAPI_URL: str
    APP_ENV: str
    DEBUG: bool
    ENV_FILE: str
    SESSION_SECRET: str
    JWT_SECRET: str
    DOCS_TOKEN: str
    OPS_TOKEN: str
    WEBHOOK_SECRET: str
    AUDIT_CHAIN_KEY: str | None
    ALLOWED_HOSTS: list[str]
    CORS_ALLOW_ORIGINS: list[str]
    ENABLE_HTTPS_REDIRECT: bool
    ENABLE_DOCS: bool
    COOKIE_HTTPS_ONLY: bool
    PROBLEM_DETAILS: bool
    LOG_FORMAT: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        app_env = os.getenv("APP_ENV", "dev")
        is_prod = _is_prod_env(app_env)
        session_secret = os.getenv("SESSION_SECRET", "dev-session-secret")
        jwt_secret = os.getenv("JWT_SECRET", "dev-secret")
        docs_token = os.getenv("DOCS_TOKEN", "demo-docs")
        ops_token = os.getenv("OPS_TOKEN", "demo-ops")
        webhook_secret = os.getenv("WEBHOOK_SECRET", "dev-webhook-secret")
        audit_chain_key = os.getenv("AUDIT_CHAIN_KEY", "").strip() or None
        _validate_production_secrets(app_env, session_secret, jwt_secret, docs_token, ops_token, webhook_secret)
        if is_prod and audit_chain_key in {"replace-audit-chain-key", "dev-audit-chain-key"}:
            raise RuntimeError("Production settings are unsafe. Set a strong AUDIT_CHAIN_KEY, or leave it empty.")

        return cls(
            APP_NAME=os.getenv("APP_NAME", "Cheema API Sample"),
            VERSION=os.getenv("APP_VERSION", "0.1.0"),
            API_V1_PREFIX=os.getenv("API_V1_PREFIX", "/api/v1"),
            API_V2_PREFIX=os.getenv("API_V2_PREFIX", "/api/v2"),
            API_V1_DEPRECATED_ON=_to_date(os.getenv("API_V1_DEPRECATED_ON")),
            API_V1_SUNSET_ON=_to_date(os.getenv("API_V1_SUNSET_ON")),
            API_V1_MIGRATION_URL=os.getenv("API_V1_MIGRATION_URL") or None,
            DOCS_URL=os.getenv("DOCS_URL", "/docs"),
            REDOC_URL=os.getenv("REDOC_URL", "/redoc"),
            OPENAPI_URL=os.getenv("OPENAPI_URL", "/openapi.json"),
            APP_ENV=app_env,
            DEBUG=_to_bool(os.getenv("DEBUG"), default=False),
            ENV_FILE=str(env_file_path),
            SESSION_SECRET=session_secret,
            JWT_SECRET=jwt_secret,
            DOCS_TOKEN=docs_token,
            OPS_TOKEN=ops_token,
            WEBHOOK_SECRET=webhook_secret,
            AUDIT_CHAIN_KEY=audit_chain_key,
            ALLOWED_HOSTS=_split_csv(os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver")),
            CORS_ALLOW_ORIGINS=_split_csv(os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:3000")),
            ENABLE_HTTPS_REDIRECT=_to_bool(os.getenv("ENABLE_HTTPS_REDIRECT"), default=False),
            ENABLE_DOCS=_to_bool(os.getenv("ENABLE_DOCS"), default=not is_prod),
            COOKIE_HTTPS_ONLY=_to_bool(os.getenv("COOKIE_HTTPS_ONLY"), default=is_prod),
            PROBLEM_DETAILS=_to_bool(os.getenv("PROBLEM_DETAILS"), default=True),
            LOG_FORMAT=os.getenv("LOG_FORMAT", "").strip().lower() or None,
        )


settings = Settings.from_env()
