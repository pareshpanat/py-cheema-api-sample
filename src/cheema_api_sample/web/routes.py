"""HTML pages rendered with Jinja2 templates."""

from __future__ import annotations

from cheema import APIRouter, HTTPError, Request

from cheema_api_sample.core.problems import ITEM_NOT_FOUND
from cheema_api_sample.services.item_service import item_service
from cheema_api_sample.web.templating import templates

router = APIRouter()


@router.get("/", include_in_schema=False)
async def welcome(req: Request):
    return templates.TemplateResponse(
        req,
        "index.html",
        {"versions": req.app.api_versions, "items": item_service.list_items(limit=10)},
    )


@router.get("/items/{item_id:int}", include_in_schema=False)
async def item_page(req: Request, item_id: int):
    item = item_service.get_item(item_id)
    if item is None:
        raise HTTPError(404, "Item not found", {"item_id": item_id}, problem_type=ITEM_NOT_FOUND)
    return templates.TemplateResponse(req, "item.html", {"item": item})
