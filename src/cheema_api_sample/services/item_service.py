from cheema_api_sample.schemas.item import ItemCreate


class ItemService:
    def __init__(self):
        self._items: list[dict] = []
        self._next_id = 1

    def list_items(self, *, limit: int = 50, offset: int = 0) -> list[dict]:
        return self._items[offset:offset + limit]

    def count(self) -> int:
        return len(self._items)

    def get_item(self, item_id: int) -> dict | None:
        return next((item for item in self._items if item["id"] == item_id), None)

    def create_item(self, payload: ItemCreate) -> dict:
        item = {"id": self._next_id, "name": payload["name"], "description": payload.get("description")}
        self._items.append(item)
        self._next_id += 1
        return item


item_service = ItemService()
