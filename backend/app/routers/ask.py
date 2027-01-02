"""Questions in plain words. Uttara answers, and Satya checks before anyone sees it.
The words of the question are never kept: people may type names or private things."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.answerer import Asked, answer, ideas
from app.agents.checker import check_answer
from app.data_pipeline import all_rows
from app.importer import context
from app.team import record

router = APIRouter(tags=["ask"])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=300)


def _rows(ctx: dict) -> dict:
    return {m["key"]: all_rows(m["key"]) for m in ctx["measures"]}


def trace(out: dict, a: Asked, rows: dict, ctx: dict) -> dict:
    """Satya's part: every number again, from the raw rows."""
    raw = {k: [{"date": r.date.date(), "region": r.region, "product": r.product, "value": r.value, "count": r.count if r.count == r.count else 0} for r in g.itertuples(index=False)]
           for k, g in rows.items() if k in {f.get("key") for f in a.facts}}
    how = {m["key"]: m for m in ctx["measures"]}
    facts = [{**f, "average": how[f["key"]]["how"] != "sum", "weighed": bool(how[f["key"]].get("counted"))} if "key" in f else f for f in a.facts]
    texts = [out["answer"], *out["notes"], *(f"{r['value']} {r['note']}" for r in out["rows"])]
    names = {*a.rows["product"], *a.rows["region"], *(m["name"] for m in ctx["measures"])}
    return check_answer(texts, facts, raw, names, a.known, a.m["unit"])


@router.get("/ask/ideas")
def suggestions():
    ctx = context()
    return {"ideas": ideas(ctx, _rows(ctx)), "name": ctx["name"], "private": ctx["private"]}


@router.post("/ask")
def ask(body: Question):
    ctx = context()
    rows = _rows(ctx)

    def work():
        out, a = answer(body.question, ctx, rows)
        checked = 0
        if a:
            result = trace(out, a, rows, ctx)
            if not result["passed"]:
                raise HTTPException(status_code=409, detail="I worked out an answer, but Satya could not trace one of its figures, so I will not show it. Please ask in another way.")
            checked = result["figures_checked"]
        return {**out, "checked": checked, "confidence": out["sure"], "source": ctx["name"]}
    return record("answerer", "Answered a question", work)
