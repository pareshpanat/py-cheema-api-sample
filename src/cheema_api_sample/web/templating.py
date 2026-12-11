"""Jinja2 templates (needs the ``py-cheema-api[templates]`` extra).

``url_for()`` and ``url_path_for()`` are available in every template, so pages link to routes
and static files by name instead of hard-coded paths.
"""

from pathlib import Path

from cheema import Jinja2Templates, Request

from cheema_api_sample.core.config import settings

WEB_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"


def site_context(_req: Request) -> dict:
    """Context processor: values every page can use."""
    return {
        "app_name": settings.APP_NAME,
        "app_env": settings.APP_ENV,
        "docs_url": settings.DOCS_URL if settings.ENABLE_DOCS else None,
    }


templates = Jinja2Templates(directory=str(TEMPLATES_DIR), context_processors=[site_context])
