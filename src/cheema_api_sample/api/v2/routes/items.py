from __future__ import annotations

from cheema import APIRouter, HTTPError, JSONResponse, Query, Request

from cheema_api_sample.core.problems import FORBIDDEN_ITEM_NAME, ITEM_NOT_FOUND
from cheema_api_sample.schemas.item import Item, ItemCreate, ItemPage
from cheema_api_sample.services.item_service import item_service

router = APIRouter(prefix="/items", tags=["items"])


@router.get("/", response_model=ItemPage, summary="List items (paged)")
async def list_items(
    req: Request,
    limit: int = Query(default=50, description="Max items to return"),
    offset: int = Query(default=0, description="Items to skip"),
):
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
async def get_item(item_id: int):
    item = item_service.get_item(item_id)
    if item is None:
        raise HTTPError(404, "Item not found", {"item_id": item_id}, problem_type=ITEM_NOT_FOUND)
    return item


# No response_model here: the handler returns a JSONResponse to set the Location header,
# and py-cheema-api only validates response_model on plain return values.
@router.post(
    "/",
    status_code=201,
    summary="Create item",
    response_description="The created item; the Location header points to it",
    responses={400: {"description": "Invalid item name"}},
)
async def create_item(req: Request, payload: ItemCreate):
    if payload["name"].lower() == "forbidden":
        raise HTTPError(400, "Invalid item name", {"name": payload["name"]}, problem_type=FORBIDDEN_ITEM_NAME)
    item = item_service.create_item(payload)
    location = req.url_path_for("v2:get_item", item_id=item["id"])
    return JSONResponse(item, status=201, headers=[(b"location", location.encode("latin1"))])
