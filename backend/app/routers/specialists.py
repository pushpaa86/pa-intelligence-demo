"""The agents who suggest one action at a time: marketing and operations."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import actions
from app.agents import marketer, operations
from app.data_pipeline import weekly_table
from app.importer import context
from app.rooms import ROOMS, room
from app.team import record

router = APIRouter(prefix="/specialist", tags=["specialists"])
Agent = Literal["marketer", "operations"]
STEPS = {k for k, _ in marketer.STEPS}


def _rows(agent: str) -> tuple[dict, set, list[dict]]:
    if agent not in ROOMS[room()]["team"]:
        raise HTTPException(status_code=404, detail="This agent does not work in this room.")
    ctx = context()
    have = {m["key"] for m in ctx["measures"]}
    if agent == "marketer" and not STEPS <= have:
        raise HTTPException(status_code=404, detail="The marketing agent needs weekly visits, baskets, checkouts and orders.")
    if agent == "operations" and "trips" not in have:
        raise HTTPException(status_code=404, detail="The operations agent needs weekly trips.")
    use = STEPS if agent == "marketer" else have & {"trips", "cancelled", "late"}
    rows = [{"measure": k, "product": r.product, "region": r.region, "date": r.date.date(), "value": r.value}
            for k in sorted(use) for r in weekly_table(k).itertuples()]
    return ctx, use, rows


def _plan(agent: str) -> dict:
    ctx, use, rows = _rows(agent)
    tried = actions.history(agent, rows)
    if agent == "marketer":
        places = {r["product"] for r in rows}
        busiest = max(sorted(places), key=lambda p: sum(r["value"] for r in rows if r["measure"] == "visits" and r["product"] == p))
        out = marketer.plan(rows, ctx.get("target") if ctx.get("target") in places else busiest, tried)
    else:
        out = operations.plan(rows, use, tried)
    out["active"] = next((e for e in tried if e["status"] == "doing"), None)
    out["history"] = [e for e in reversed(tried) if e["status"] != "doing"]
    return out


@router.get("/{agent}/plan")
def get_plan(agent: Agent):
    """What they found, and the one thing to try next."""
    _rows(agent)  # a clear refusal is not a failed task
    task = "Looked for the step that loses people" if agent == "marketer" else "Looked for cancelled and late trips"
    return record(agent, task, lambda: _plan(agent))


@router.post("/{agent}/start")
def start(agent: Agent):
    """The person agrees to try the current suggestion."""
    now = _plan(agent)
    if now["active"]:
        raise HTTPException(status_code=409, detail="Finish the action you are trying first.")
    actions.begin(agent, now["suggestion"])
    return _plan(agent)


class FinishIn(BaseModel):
    outcome: Literal["worked", "missed"]
    note: str = Field(default="", max_length=500)


@router.post("/{agent}/finish")
def finish(agent: Agent, body: FinishIn):
    """The person says how it went, without waiting for the figures."""
    if not actions.finish(agent, body.outcome, body.note):
        raise HTTPException(status_code=404, detail="There is no action in progress.")
    return _plan(agent)
