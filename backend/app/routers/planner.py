"""What-if questions, and how past forecasts turned out."""

from fastapi import APIRouter, HTTPException, Query

from app.agents.planner import LIMIT, biggest_problem, what_if
from app.data_pipeline import all_rows, weekly_table
from app.forecasts import marked
from app.importer import context
from app.team import record

router = APIRouter(tags=["planner"])


@router.get("/planner/worth")
def worth(region: str = Query(...), product: str = Query(...)):
    """What it would be worth to put the team's problem right."""
    m = context()["measure"]

    def work():
        found = biggest_problem(weekly_table(m["key"]), m, region, product)
        return {"suggestion": found, "text": found["text"] if found else "Nothing here needs putting right, so there is no loss to win back.",
                "mode": "Built-in rules (no AI)"}
    return record("planner", "Worked out what a recovery is worth", work)


@router.get("/planner/what-if")
def ask(region: str | None = None, product: str | None = None,
        amount: float = Query(0, ge=-LIMIT, le=LIMIT), price: float = Query(0, ge=-LIMIT, le=LIMIT)):
    ctx = context()
    m = ctx["measure"]
    rows = all_rows(m["key"], ctx.get("leave_out") if product is None else None)
    if rows.empty:
        raise HTTPException(status_code=404, detail="There are no figures to plan with.")
    try:
        return what_if(rows.reset_index(drop=True), m, region, product, amount, price)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/forecasts/marked")
def track_record():
    """How right or wrong the forecasts were, once the real week arrived."""
    return marked(context()["measure"]["key"])
