"""The senior data analyst's report. Satya checks it before it leaves her desk."""

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.agents.analyst import totals, write
from app.agents.checker import check, check_report
from app.agents.decision import decide
from app.agents.forecaster import forecast_next_period
from app.agents.investigator import investigate
from app.agents.manager import label
from app.agents.planner import biggest_problem
from app.data_pipeline import WINDOW_WEEKS, all_rows, history, unnamed_note, weekly_table
from app.importer import context
from app.rooms import ROOMS, room
from app.routers.analysis import _figures
from app.routers.specialists import _plan
from app.team import record

router = APIRouter(prefix="/analyst", tags=["analyst"])


class ReportIn(BaseModel):
    """What the team just finished, if they looked into one item."""
    region: str | None = None
    product: str | None = None
    investigation: dict | None = None
    decision: dict | None = None


def _finding(body: ReportIn) -> dict:
    """The team's words, with every figure traced again. If a sentence from the AI holds a figure
    that is not in the data, the plain built-in wording is used in its place, and it says so."""
    d, ctx = _figures(body.region, body.product)
    m = ctx["measure"]
    guess = forecast_next_period(history(m["key"], body.region, body.product, m), d["small_numbers"])
    inv, dec = body.investigation or {}, body.decision or {}
    known = [guess.get("forecast"), guess.get("average_miss_pct")]
    first = check(d, inv, m["unit"])
    second = check(d, {"explanation": dec.get("recommendation", "")}, m["unit"], known)
    note = ""
    if not (first["passed"] and second["passed"] and inv.get("explanation") and dec.get("recommendation")):
        inv = investigate(d, None, m, private=True)
        dec = decide(d, inv, guess, check(d, inv, m["unit"]), m, private=True)
        note = " This part uses the plain built-in wording, because a figure in the first version could not be traced."
        if not check(d, inv, m["unit"])["passed"]:
            raise HTTPException(status_code=409, detail="The report was held back, because a figure could not be traced to the data.")
    level = dec.get("confidence")
    worth = biggest_problem(weekly_table(m["key"]), m, body.region, body.product)
    return {"region": body.region, "product": body.product, "worth": worth["text"] if worth else "", "gain": worth["gain"] if worth else None,
            "name": label(body.product, body.region), "why": inv["explanation"] + note, "next": dec["recommendation"],
            "confidence": level if level in ("low", "medium", "high") else "low"}


def _also() -> list[str]:
    """One line from the marketing or operations agent, when this floor has one."""
    out = []
    for agent, name in (("marketer", "Prachar"), ("operations", "Gati")):
        if agent in ROOMS[room()]["team"]:
            try:
                out.append(f"{_plan(agent)['suggestion']['title']} ({name}'s card has the details).")
            except HTTPException:
                pass  # this data is not for them
    return out


def _recent(measure: str) -> float:
    rows = all_rows(measure)
    return rows[rows["date"] > rows["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]["value"].sum()


def build(body: ReportIn) -> dict:
    ctx = context()
    m = ctx["measure"]
    rows, table = all_rows(m["key"], ctx.get("leave_out")), weekly_table(m["key"])
    table = table[~table["product"].isin(ctx.get("leave_out") or {})]
    if rows.empty or rows["date"].nunique() < 2:
        raise HTTPException(status_code=404, detail="There are too few figures for a report.")
    guess = forecast_next_period(totals(rows, m, every_week=True)["series"])
    out = write(rows, table, m, guess, _finding(body) if body.product and body.region else None, _also())
    out["unrecorded"] = unnamed_note(m["key"], m["name"]).replace("so I left them out", "so they are in the totals but not in this chart").strip()
    left = [k for k in (ctx.get("leave_out") or {}) if k in set(weekly_table(m["key"])["product"])]
    raw = [{"date": r.date.date(), "region": r.region, "product": r.product, "value": r.value, "count": r.count} for r in rows.itertuples(index=False)]
    checked = check_report(out, raw, m, float(weekly_table(m["key"])["value"].sum()), float(_recent(m["key"])))
    if not checked["passed"]:
        raise HTTPException(status_code=409, detail="The report was held back. These did not match the data: " + ", ".join(checked["problems"][:5]) + ".")
    return {**out, "source": ctx["name"], "sample": ctx["sample"], "private": ctx["private"], "measure": m,
            "left_out": f"Left out: {', '.join(left)}." if left else "", "figures_checked": checked["figures_checked"]}


@router.post("/report")
def report(body: ReportIn):
    return record("analyst", "Finished report and dashboard", lambda: build(body))
