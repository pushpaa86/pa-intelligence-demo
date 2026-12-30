from fastapi import APIRouter
from pydantic import BaseModel

from app.agents.manager import label, report, review
from app.data_pipeline import unnamed_note, weekly_table
from app.importer import context
from app.team import record

router = APIRouter(prefix="/manager", tags=["manager"])


@router.get("/review")
def review_all():
    """Checks everything and picks the one the team should look at first."""
    m = context()["measure"]

    def work():
        out = review(weekly_table(m["key"]), m, context().get("leave_out"))
        return {**out, "reason": out["reason"] + unnamed_note(m["key"], m["name"])}
    return record("manager", f"Checked all {m['name'].lower()}", work)


class ReportIn(BaseModel):
    region: str
    product: str
    decision: dict
    check: dict


@router.post("/report")
def make_report(body: ReportIn):
    return record("manager", f"Report on {label(body.product, body.region)}",
                  lambda: report(body.region, body.product, body.decision, body.check))
