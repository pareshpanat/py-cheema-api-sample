"""A self-referencing model (needs py-cheema-api 1.0.4)."""

from __future__ import annotations

from cheema import Model, field


class Category(Model):
    name: str = field(min_len=1, max_len=100)
    children: list[Category] | None = None


class CategorySummary(Model):
    name: str
    total: int
    depth: int
