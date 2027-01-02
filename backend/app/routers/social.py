"""The social floor: posts from Instagram and YouTube, and one test at a time."""

import base64
import binascii
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import posts
from app.agents import social
from app.db import Note, SessionLocal
from app.importer import ImportProblem, read_csv, read_excel
from app.rooms import room
from app.seed import sample_posts
from app.team import LONDON, record

router = APIRouter(prefix="/social", tags=["social"])


def _only_here():
    if room() != "social":
        raise HTTPException(status_code=404, detail="Posts are kept on the social media floor.")


def _key(platform: str) -> str:
    return f"social test {platform}"


def _test(platform: str) -> dict | None:
    session = SessionLocal()
    try:
        row = session.get(Note, _key(platform))
        t = json.loads(row.value) if row else None
        return t and {**t, "started": datetime.fromisoformat(t["started"])}
    finally:
        session.close()


def _study(f: dict) -> dict:
    rows = posts.load(f["platform"])
    out = social.study(rows, f["counted"], f["timed"], _test(f["platform"]))
    if out["settled"] and social.check(out, rows, f["counted"]):
        raise HTTPException(status_code=409, detail="Satya could not match one of Chitra's figures, so the report is held back.")
    return {**out, "platform": f["platform"], "name": f["name"], "sample": f["sample"], "counted": f["counted"].isoformat(timespec="minutes"), "timed": f["timed"]}


@router.get("")
def report(platform: str | None = None):
    """What she finds for one platform, and which others are here."""
    _only_here()
    here = posts.files()
    f = next((x for x in here if x["platform"] == platform), here[0] if here else None)
    names = [x["platform"] for x in here]
    return {"platforms": names, "report": record("social", f"Studied {f['platform']} posts", lambda: _study(f)) if f else None}


class PostsIn(BaseModel):
    name: str = "Posts"
    platform: str | None = Field(None, pattern="^(Instagram|YouTube|TikTok|Facebook)$")
    csv: str | None = None
    xlsx: str | None = None  # base64


@router.post("/upload")
def upload(body: PostsIn):
    _only_here()
    try:
        raw = read_excel(base64.b64decode(body.xlsx, validate=True)) if body.xlsx is not None else read_csv(body.csv or "")
        return posts.save(raw, body.name, body.platform)
    except (ImportProblem, binascii.Error) as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/sample")
def sample():
    """The made-up cooking page. It never replaces real posts."""
    _only_here()
    if any(not f["sample"] for f in posts.files()):
        raise HTTPException(status_code=409, detail="Your own posts are here, so the example was not loaded.")
    return {"posts": sample_posts()}


class TestIn(BaseModel):
    platform: str
    start: bool


@router.post("/test")
def test(body: TestIn):
    """Start her suggestion as a test, or end the one that is running."""
    _only_here()
    f = next((x for x in posts.files() if x["platform"] == body.platform), None)
    if f is None:
        raise HTTPException(status_code=404, detail="There are no posts for that platform.")
    session = SessionLocal()
    try:
        row = session.get(Note, _key(body.platform))
        if not body.start:
            if row:
                session.delete(row)
        else:
            if row:
                raise HTTPException(status_code=409, detail="One test is already running. End it first, so the result means something.")
            s = _study(f)["suggestion"]
            if s["kind"] in ("more", "open"):
                raise HTTPException(status_code=409, detail=s["action"])
            session.add(Note(key=_key(body.platform), value=json.dumps({"action": s["action"], "kind": s["kind"], "name": s["name"], "topic": s["topic"],
                                                                         "started": datetime.now(LONDON).replace(tzinfo=None, microsecond=0).isoformat()})))
        session.commit()
    finally:
        session.close()
    return {"ok": True}
