from datetime import date

from fastapi import APIRouter

from app.auth import floors
from app.demo import DEMO
from app.rooms import ROOMS
from app.team import daily_log, here

router = APIRouter(prefix="/team", tags=["team"])


@router.get("")
def team():
    return {"demo": DEMO, "agents": here(), "rooms": [{"key": k, "name": r["name"], "about": r["about"], "floor": i}
                                       for i, (k, r) in enumerate(ROOMS.items(), 1) if k in floors()]}


@router.get("/log")
def log(day: date | None = None):
    """Each agent's assignment and the work recorded on one day (today if not given), in this room."""
    return daily_log(day)
