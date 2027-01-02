"""The connection to the owner's own Shopify shop. Only names and dates are shown, never a key."""

from fastapi import APIRouter, HTTPException

from app import shopify
from app.rooms import room

router = APIRouter(prefix="/shop", tags=["shop"])


@router.get("")
def shop():
    """Shown on one floor only, because the figures belong to that team."""
    here = shopify.status()
    return here if here["floor"] == room() else {"on": False, "floor": None}


@router.post("/refresh")
def refresh():
    if shopify.floor() != room():
        raise HTTPException(status_code=404, detail="The shop belongs to another floor.")
    try:
        return shopify.refresh()
    except shopify.ShopProblem as e:
        raise HTTPException(status_code=502, detail=str(e))
