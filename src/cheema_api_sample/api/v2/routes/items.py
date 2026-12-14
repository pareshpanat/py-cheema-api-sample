from __future__ import annotations

from typing import Annotated

from cheema import APIRouter, HTTPError, Path, Query, Request, Response, status

from cheema_api_sample.core.problems import FORBIDDEN_ITEM_NAME, ITEM_NOT_FOUND
from cheema_api_sample.schemas.item import Item, ItemCreate, ItemPage
from cheema_api_sample.services.item_service import item_service

router = APIRouter(prefix="/items", tags=["items"])

# Annotated style (py-cheema-api 1.0.5), as in FastAPI. Constraints such as ge/le return 422 when
# broken and appear in the OpenAPI schema. The aliases can be reused by any endpoint.
ItemId = Annotated[int, Path(ge=1, description="Item id")]
Limit = Annotated[int, Query(ge=1, le=100, description="Max items to return")]
Offset = Annotated[int, Query(ge=0, description="Items to skip")]


@router.get("/", response_model=ItemPage, summary="List items (paged)")
async def list_items(req: Request, limit: Limit = 50, offset: Offset = 0):
    items = item_service.list_items(limit=limit, offset=offset)
    total = item_service.count()
    next_url = None
    if offset + len(items) < total:
        # url_for() builds the link from the route name; "v2:" is the version's name prefix.
        next_url = f"{req.url_for('v2:list_items')}?limit={limit}&offset={offset + limit}"
    return {"items": items, "total": total, "next": next_url}


@router.get(
    "/{item_id:int}",
    response_model=Item,
    summary="Get one item",
    responses={404: {"description": "Item not found"}},
)
async def get_item(item_id: ItemId):
    item = item_service.get_item(item_id)
    if item is None:
        raise HTTPError(
            status.HTTP_404_NOT_FOUND, "Item not found", {"item_id": item_id}, problem_type=ITEM_NOT_FOUND
        )
    return item


@router.post(
    "/",
    response_model=Item,
    status_code=status.HTTP_201_CREATED,
    summary="Create item",
    response_description="The created item; the Location header points to it",
    responses={400: {"description": "Invalid item name"}},
)
async def create_item(req: Request, payload: ItemCreate, response: Response):
    if payload["name"].lower() == "forbidden":
        raise HTTPError(
            status.HTTP_400_BAD_REQUEST,
            "Invalid item name",
            {"name": payload["name"]},
            problem_type=FORBIDDEN_ITEM_NAME,
        )
    item = item_service.create_item(payload)
    # `response: Response` sets headers, cookies or the status code while the handler still
    # returns plain data, so response_model validation keeps working.
    response.headers["location"] = req.url_path_for("v2:get_item", item_id=item["id"])
    return item
