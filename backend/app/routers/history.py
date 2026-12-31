"""File history and backup. Both are for the private office only."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.demo import DEMO
from app.importer import status
from app.versions import CannotRestore, backup, go_back, last_backup, restore, versions

router = APIRouter(prefix="/history", tags=["history"])


@router.get("")
def history():
    return {"versions": [] if DEMO else versions(), "last_backup": None if DEMO else last_backup()}


class BackIn(BaseModel):
    version: int


@router.post("/back")
def back(body: BackIn):
    """Undo: puts an earlier version of this floor's figures back."""
    try:
        go_back(body.version)
    except CannotRestore as e:
        raise HTTPException(status_code=404, detail=str(e))
    return status()


@router.post("/backup")
def download():
    """The whole office as one file, for the person to keep somewhere safe."""
    return backup()


@router.post("/restore")
def put_back(body: dict):
    try:
        return restore(body)
    except CannotRestore as e:
        raise HTTPException(status_code=422, detail=str(e))
