from cheema_api_sample.schemas.item import Item, ItemCreate


class ItemService:
    def __init__(self):
        self._items: list[dict] = []
        self._next_id = 1

    def list_items(self) -> list[dict]:
        return self._items

    def create_item(self, payload: ItemCreate) -> dict:
        item = Item(id=self._next_id, name=payload["name"], description=payload.get("description"))
        self._items.append(item)
        self._next_id += 1
        return item


item_service = ItemService()
