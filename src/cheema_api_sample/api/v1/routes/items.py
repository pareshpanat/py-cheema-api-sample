from __future__ import annotations

from cheema import APIRouter, HTTPError, Query

from cheema_api_sample.core.problems import FORBIDDEN_ITEM_NAME
from cheema_api_sample.schemas.item import Item, ItemCreate
from cheema_api_sample.services.item_service import item_service

router = APIRouter(prefix="/items", tags=["items"])


@router.get("/", response_model=list[Item], summary="List items")
async def list_items(
    limit: int = Query(default=50, description="Max items to return"),
    offset: int = Query(default=0, description="Items to skip"),
):
    return item_service.list_items(limit=limit, offset=offset)


@router.post("/", response_model=Item, status_code=201, summary="Create item")
async def create_item(payload: ItemCreate):
    if payload["name"].lower() == "forbidden":
        raise HTTPError(400, "Invalid item name", {"name": payload["name"]}, problem_type=FORBIDDEN_ITEM_NAME)
    return item_service.create_item(payload)
