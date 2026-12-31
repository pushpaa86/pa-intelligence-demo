from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.agents.checker import check
from app.agents.decision import decide
from app.agents.forecaster import forecast_next_period
from app.agents.investigator import investigate
from app.agents.manager import label
from app.data_pipeline import find_change, history, weekly_table
from app.forecasts import remember
from app.importer import context
from app.team import record

router = APIRouter(prefix="/analysis", tags=["analysis"])


def _figures(region: str, product: str) -> tuple[dict, dict]:
    """The figures for one item and place, with the words the agents should use."""
    ctx = context()
    m = ctx["measure"]
    try:
        data = find_change(weekly_table(m["key"]), region, product, m)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    data["words"] = {"item": ctx["item"], "place": ctx["place"], "measure": m["name"], "unit": m["unit"],
                     "higher_is": "good" if m["good"] == "up" else "bad", "check": m["check"]}
    return data, ctx


def _run(agent: str, region: str, product: str, work):
    return record(agent, label(product, region), work)


@router.get("/items")
def items():
    """Every item and place that can be given to the team."""
    table = weekly_table(context()["measure"]["key"])
    return {"items": [{"region": r, "product": p} for r, p in sorted(set(zip(table["region"], table["product"])))]}


@router.get("/figures")
def figures(region: str = Query(...), product: str = Query(...)):
    """Data agent."""
    return _run("data", region, product, lambda: _figures(region, product)[0])


@router.get("/forecast")
def forecast(region: str = Query(...), product: str = Query(...)):
    """Forecaster agent."""
    d, ctx = _figures(region, product)
    m = ctx["measure"]
    series = history(m["key"], region, product, m)

    def work():
        out = forecast_next_period(series, d["small_numbers"])
        remember(m["key"], region, product, series, out)
        return out
    return _run("forecaster", region, product, work)


@router.get("/investigate")
def investigate_change(region: str = Query(...), product: str = Query(...),
                       untraced: list[str] = Query(default=[])):
    """Investigator agent. `untraced` is filled in when work is sent back."""
    d, ctx = _figures(region, product)
    return _run("investigator", region, product, lambda: investigate(d, untraced, ctx["measure"], ctx["private"]))


class CheckIn(BaseModel):
    region: str
    product: str
    investigation: dict


@router.post("/check")
def check_figures(body: CheckIn):
    """Checker agent."""
    d, ctx = _figures(body.region, body.product)
    return _run("checker", body.region, body.product, lambda: check(d, body.investigation, ctx["measure"]["unit"]))


class DecideIn(CheckIn):
    forecast: dict


@router.post("/decide")
def decide_next_step(body: DecideIn):
    """Decision agent. The figures are looked up and checked again here, not
    trusted from the browser."""
    d, ctx = _figures(body.region, body.product)
    m = ctx["measure"]
    return _run("decision", body.region, body.product, lambda: decide(
        d, body.investigation, body.forecast, check(d, body.investigation, m["unit"]), m, ctx["private"]))


@router.get("/full")
def full(region: str = Query(...), product: str = Query(...)):
    """The whole team in one call, for scripts and tests."""
    d = figures(region, product)
    f = forecast(region, product)
    inv = investigate_change(region, product, untraced=[])
    chk = check_figures(CheckIn(region=region, product=product, investigation=inv))
    if not chk["passed"]:  # one chance to correct the figures
        inv = investigate_change(region, product, untraced=chk["problems"])
        chk = check_figures(CheckIn(region=region, product=product, investigation=inv))
    dec = decide_next_step(DecideIn(region=region, product=product, investigation=inv, forecast=f))
    return {"figures": d, "investigation": inv, "forecast": f, "check": chk, "decision": dec}
