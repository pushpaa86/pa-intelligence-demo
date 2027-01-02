"""The morning page, and the app's own faults."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import auth, faults
from app.rooms import room
from app.today import page

router = APIRouter(tags=["today"])


def _whole_office() -> bool:
    """Backups are the owner's job. Without a login, everyone is the owner."""
    me = auth.who.get()
    return me is None or me["role"] == "owner"


@router.get("/today")
def today():
    return page(auth.floors(), office=_whole_office())


@router.get("/faults")
def list_faults():
    return {"faults": faults.unseen(auth.floors())}


class SeenIn(BaseModel):
    ids: list[int] = Field(max_length=100)


@router.post("/faults/seen")
def seen(body: SeenIn):
    faults.hide(auth.floors(), body.ids)
    return list_faults()


class BrowserFault(BaseModel):
    """Names only, so no figures can be sent by mistake."""
    kind: str = Field(pattern=r"^[A-Za-z]{1,40}$")
    place: str = Field(pattern=r"^[A-Za-z0-9_.:, -]{1,80}$")


@router.post("/faults/browser")
def from_browser(body: BrowserFault):
    faults.note(body.kind, body.place, "Showing the page", room())
    return {"noted": True}
