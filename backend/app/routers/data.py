import base64
import binascii
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.importer import ImportProblem, change, convert, read_csv, read_excel, save, status
from app.sectors import PRESETS
from app.seed import EXAMPLES, examples, seed

router = APIRouter(prefix="/data", tags=["data"])


@router.get("")
def current():
    return status()


@router.get("/options")
def options():
    return {"sectors": [{"key": k, "name": p["label"]} for k, p in PRESETS.items()], "examples": examples()}


class UploadIn(BaseModel):
    name: str
    csv: str | None = None
    xlsx: str | None = None  # base64
    sector: str = "auto"
    private: bool = True


@router.post("/upload")
def upload(body: UploadIn):
    """Replaces the data with an uploaded CSV or Excel file. A bad file changes nothing."""
    try:
        if body.xlsx is not None:
            raw = read_excel(base64.b64decode(body.xlsx, validate=True))
        else:
            raw = read_csv(body.csv or "")
        data = convert(raw, body.sector)
    except (ImportProblem, binascii.Error) as e:
        raise HTTPException(status_code=422, detail=str(e))
    save(data, body.name or "Uploaded file", private=body.private)
    return {**status(), "notes": data.notes}


class SampleIn(BaseModel):
    which: str = "shop"


@router.post("/sample")
def sample(body: SampleIn = SampleIn()):
    """Loads one of the example files."""
    if body.which not in EXAMPLES or body.which not in [e["key"] for e in examples()]:
        raise HTTPException(status_code=404, detail="That example is not available.")
    return {"notes": seed(body.which), **status()}


class ChangeIn(BaseModel):
    watch: str | None = None
    good: Literal["up", "down"] | None = None
    private: bool | None = None
    target: str | None = None  # the country or place to sell to first


@router.post("/settings")
def settings(body: ChangeIn):
    """What to watch, whether higher is better, and whether an outside AI may see it."""
    try:
        change(body.watch, body.good, body.private, body.target)
    except ImportProblem as e:
        raise HTTPException(status_code=422, detail=str(e))
    return status()
