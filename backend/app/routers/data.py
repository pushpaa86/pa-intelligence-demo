import base64
import binascii
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app.growing import add
from app.importer import ImportProblem, change, context, convert, read_csv, read_excel, save, status
from app.sectors import PRESETS, nearest, template
from app.soundness import look
from app.seed import EXAMPLES, examples, seed

router = APIRouter(prefix="/data", tags=["data"])


@router.get("")
def current():
    return status()


@router.get("/options")
def options():
    return {"sectors": [{"key": k, "name": p["label"]} for k, p in PRESETS.items()], "examples": examples()}


class BusinessIn(BaseModel):
    business: str = Field(min_length=2, max_length=60)


@router.post("/business")
def business(body: BusinessIn):
    """What the team would watch for a business in the person's own words. Nothing typed is kept."""
    key = nearest(body.business)
    if key == "social":
        return {"sector": key, "label": "Instagram and YouTube", "item": "post", "place": "", "watch": ["Views", "Likes", "Saves", "New followers"], "known": True}
    p = PRESETS[key]
    return {"sector": key, "label": p["label"], "item": p["item"], "place": p["place"], "known": key != "general", "watch": [m["name"] for m in p["measures"]]}


@router.get("/template/{sector}")
def file_template(sector: str):
    """A small file to type over."""
    if sector not in PRESETS:
        raise HTTPException(status_code=404, detail="There is no such sector.")
    return Response(template(sector), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="weekly_figures_{sector}.csv"'})


@router.get("/quality")
def quality():
    """Dhara's look at whether the data can be trusted."""
    ctx = context()
    return look(ctx["measure"], ctx["sample"] or not ctx["private"], leave_out=ctx.get("leave_out"))


class UploadIn(BaseModel):
    name: str
    csv: str | None = None
    xlsx: str | None = None  # base64
    sector: str = "auto"
    business: str = Field("", max_length=60)  # in their own words, when no sector fits
    private: bool = True
    add: bool = False  # add these weeks, instead of replacing everything


@router.post("/upload")
def upload(body: UploadIn):
    """Replaces the data with an uploaded CSV or Excel file, or adds its weeks. A bad file changes nothing."""
    try:
        if body.xlsx is not None:
            raw = read_excel(base64.b64decode(body.xlsx, validate=True))
        else:
            raw = read_csv(body.csv or "")
        if body.add:
            return {"notes": add(raw, body.name or "a file", body.private), **status()}
        own = " ".join(re.findall(r"[\w&'.,()-]+", body.business))
        data = convert(raw, body.sector, business=own)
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
