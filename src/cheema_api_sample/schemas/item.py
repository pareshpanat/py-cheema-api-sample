from cheema import Model, field


class ItemCreate(Model):
    name: str = field(min_len=1, max_len=100)
    description: str | None = None


class Item(Model):
    id: int
    name: str = field(min_len=1, max_len=100)
    description: str | None = None
