"""A nested request body: every level of the category tree is validated."""

from __future__ import annotations

from cheema import APIRouter

from cheema_api_sample.schemas.category import Category, CategorySummary

router = APIRouter(prefix="/categories", tags=["categories"])


def _measure(category: Category) -> tuple[int, int]:
    """Return (number of categories, depth) for a tree."""
    sizes = [_measure(child) for child in category.children or []]
    total = 1 + sum(count for count, _ in sizes)
    depth = 1 + max((level for _, level in sizes), default=0)
    return total, depth


@router.post("/", response_model=CategorySummary, summary="Summarize a category tree")
async def summarize_category(tree: Category):
    total, depth = _measure(tree)
    return {"name": tree.name, "total": total, "depth": depth}
