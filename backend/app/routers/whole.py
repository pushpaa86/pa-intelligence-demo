"""Gathers what every connected source says about one business, for Netra's joined report."""

import json
from datetime import timedelta

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import auth, connect, side
from app.agents import whole
from app.data_pipeline import all_rows
from app.db import Note, Review, ReviewFile, SessionLocal
from app.importer import NoData, context
from app.posts import files, load
from app.rooms import ROOMS, _current, room
from app.sectors import PRESETS
from app.team import record

router = APIRouter(prefix="/whole", tags=["joined report"])
VISITS = {m["key"]: m for m in PRESETS["website"]["measures"]}


def _monday(d):
    return d - timedelta(days=d.weekday())


def _business():
    if room() in ("social", "research", "quality"):
        raise HTTPException(status_code=404, detail="Please choose a business.")


def _pages() -> list[str]:
    """The social pages a person said belong to this business. None until they say so."""
    session = SessionLocal()
    try:
        row = session.get(Note, f"pages {room()}")
        return json.loads(row.value) if row else []
    finally:
        session.close()


def _social(chosen: list[str]) -> tuple[list[str], list[dict]]:
    if "social" not in ROOMS or "social" not in auth.floors():
        return [], []
    token = _current.set("social")
    try:
        here = [f for f in files() if not f["sample"]]
        out = []
        for f in here:
            if f["platform"] not in chosen:
                continue
            rows = load(f["platform"])
            if not rows:
                continue
            first, last = _monday(rows[0]["posted"].date()), _monday(f["counted"].date()) - timedelta(weeks=1)  # the last finished week
            weeks = {first + timedelta(weeks=i): 0.0 for i in range((last - first).days // 7 + 1)}
            for p in rows:
                w = _monday(p["posted"].date())
                if w in weeks:
                    weeks[w] += 1
            out.append({"id": f"posts {f['platform']}", "step": "seen", "source": f["platform"], "weeks": weeks,
                        "m": {"key": "posts", "name": f"{f['platform']} posts", "unit": "posts", "good": "up", "how": "sum"}})
        return [f["platform"] for f in here], out
    finally:
        _current.reset(token)


def _reviews() -> tuple[list[dict], str | None]:
    session = SessionLocal()
    try:
        file = session.query(ReviewFile).filter(ReviewFile.room == room()).first()
        if file is None:
            return [], None
        if file.name == connect._source("reviews"):  # Google's rules limit combining its reviews with other data
            return [], "Google reviews are kept out of this report until Google agrees that we may combine them. Bhavna reads them on the research floor."
        rows = session.query(Review.date, Review.rating).filter(Review.room == room(), Review.date.isnot(None), Review.rating.isnot(None)).all()
    finally:
        session.close()
    if not rows:
        return [], "Your reviews have no dates, so they cannot be matched to weeks."
    days = [_monday(d) for d, _ in rows]
    weeks = {min(days) + timedelta(weeks=i): 0.0 for i in range((max(days) - min(days)).days // 7 + 1)}
    for (d, r) in rows:
        weeks[_monday(d)] += r <= 2
    return [{"id": "reviews", "step": "happy", "source": "Reviews", "weeks": weeks, "m": {"key": "low", "name": "Low reviews", "unit": "low reviews", "good": "down", "how": "sum"}}], None


def _figures() -> tuple[list[dict], str | None, str, str | None]:
    try:
        ctx = context()
    except NoData:
        return [], None, "", None
    out = []
    for m in ctx["measures"]:
        df = all_rows(m["key"], ctx.get("leave_out"))
        if df.empty:
            continue
        by = df.groupby("date")["value"].agg("sum" if m["how"] == "sum" else "mean")
        out.append({"id": m["key"], "step": whole.step(m), "source": ctx["name"], "m": m, "weeks": {_monday(pd.Timestamp(d).date()): float(v) for d, v in by.items()}})
    sells = [s for s in out if s["step"] == "buy"]
    main = next((s for s in sells if s["id"] == ctx["measure"]["key"]), sells[0] if sells else next((s for s in out if s["id"] == ctx["measure"]["key"]), None))
    return out, main and main["id"], (main and main["m"].get("check")) or "", ctx["name"]


@router.get("")
def joined(log: bool = False):
    _business()
    chosen = _pages()

    def work():
        figures, main, check, name = _figures()
        beside = [{"id": f"side {k}", "step": whole.step(VISITS[k]), "source": source, "m": VISITS[k], "weeks": weeks} for (source, k), weeks in side.load().items() if k in VISITS]
        have, social = _social(chosen)
        low, kept_out = _reviews()
        out = whole.report(figures + beside + social + low, main, check)
        return {**out, "business": name, "pages": {"have": have, "chosen": [p for p in chosen if p in have]}, "kept_out": kept_out}
    out = record("manager", "Joined every source into one report", work) if log else work()
    if not out["checked"]:
        raise HTTPException(status_code=409, detail="Satya could not match one of the figures, so the joined report is held back.")
    return out


class PagesIn(BaseModel):
    pages: list[str]


@router.post("/pages")
def pages(body: PagesIn):
    """Which social pages are about this business. A personal page should not be counted as the shop's."""
    _business()
    known = {"Instagram", "YouTube", "TikTok", "Facebook"}
    session = SessionLocal()
    try:
        session.merge(Note(key=f"pages {room()}", value=json.dumps(sorted(known & set(body.pages)))))
        session.commit()
    finally:
        session.close()
    return joined()
