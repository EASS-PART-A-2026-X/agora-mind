"""POST /items/check: validate one item before the scenario is created.

The set-up chat asks for an item one answer at a time; this lets it check the
item as soon as its numbers are in, with the same rules (and the same 422
sentences) as POST /scenarios.
"""

from fastapi import APIRouter

from app.models import ItemCheckPublic, ItemCreate

router = APIRouter(tags=["items"])


@router.post("/items/check", response_model=ItemCheckPublic)
def check_item(payload: ItemCreate) -> ItemCheckPublic:
    del payload  # validated by FastAPI; reaching here means it is fine
    return ItemCheckPublic(ok=True)
