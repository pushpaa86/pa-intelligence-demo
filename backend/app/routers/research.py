"""The research floor. The browser says which team it is for with X-Room; the work is
logged on the research floor. Only that team's figures are read."""

import base64
import binascii

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app import reviews
from app.agents import season, sector, voice
from app.agents.manager import label, review
from app.data_pipeline import weekly_table
from app.importer import ImportProblem, context, read_csv, read_excel
from app.rooms import ROOMS, room
from app.routers.analysis import _figures
from app.seed import sample_reviews as load_sample
from app.team import record

router = APIRouter(prefix="/research", tags=["research"])


def _log(agent: str, what: str, work):
    return record(agent, f"{ROOMS[room()]['name']}: {what}", work, at="research")


@router.get("/topic")
def topic():
    """What the team most needs looked into: the same item Netra would choose."""
    m = context()["measure"]
    pick = review(weekly_table(m["key"]), m, context().get("leave_out"))["pick"]
    name, _ = reviews.load()
    return {"pick": pick and {"region": pick["region"], "product": pick["product"], "label": label(pick["product"], pick["region"]),
                              "pct_change": pick["pct_change"]},
            "measure": m["name"], "reviews": name}


@router.get("/season")
def season_research(region: str = Query(...), product: str = Query(...)):
    d, _ = _figures(region, product)
    return _log("season", label(product, region), lambda: season.research(d["weekly_series"], region, product))


@router.get("/sector")
def sector_research(region: str = Query(...), product: str = Query(...)):
    d, ctx = _figures(region, product)
    return _log("sector", label(product, region), lambda: sector.research(d, ctx["sector"], ctx["measure"], ctx["item"]))


@router.get("/reviews")
def review_research():
    name, rows = reviews.load()
    if not rows:
        raise HTTPException(status_code=404, detail="This team has no reviews yet.")
    return _log("voice", f"read {len(rows):,} reviews", lambda: {"name": name, **voice.research(rows)})


class ReviewsIn(BaseModel):
    name: str = "Reviews"
    csv: str | None = None
    xlsx: str | None = None  # base64


@router.post("/reviews")
def upload_reviews(body: ReviewsIn):
    try:
        raw = read_excel(base64.b64decode(body.xlsx, validate=True)) if body.xlsx is not None else read_csv(body.csv or "")
        return {"saved": reviews.save(raw, body.name)}
    except (ImportProblem, binascii.Error) as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/reviews/sample")
def sample_reviews():
    """Real public reviews of a clothes shop. Only for the practice floor, so they are never mistaken for a team's own."""
    if room() != "practice":
        raise HTTPException(status_code=404, detail="Example reviews are only for the practice floor.")
    return {"saved": load_sample()}
