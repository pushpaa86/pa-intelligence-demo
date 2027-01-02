"""The quality floor: run the tests, and look back at earlier days."""

import json
from datetime import datetime, timedelta

from fastapi import APIRouter
from sqlalchemy import func

from app import faults
from app.agents import tester
from app.db import AgentRun, LoadedData, QualityReport, SessionLocal, WeeklyRecord
from app.rooms import ROOMS
from app.team import LONDON, record
from app.versions import last_backup

router = APIRouter(prefix="/quality", tags=["quality"])
_REST = timedelta(minutes=1)


def _real_rooms(session) -> list[dict]:
    out = []
    for loaded in session.query(LoadedData).filter(LoadedData.sample.is_(False)):
        latest = session.query(func.max(WeeklyRecord.date)).filter(WeeklyRecord.room == loaded.room).scalar()
        if loaded.private and latest and loaded.room in ROOMS:  # public examples are old on purpose
            out.append({"name": ROOMS[loaded.room]["name"], "latest": latest})
    return out


def _history(session) -> list[dict]:
    rows = session.query(QualityReport).order_by(QualityReport.id.desc()).limit(14).all()
    return [{"when": r.made.isoformat(timespec="minutes"), **json.loads(r.report)["count"]} for r in rows]


def run_now() -> dict:
    now = datetime.now(LONDON).replace(tzinfo=None)
    session = SessionLocal()
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        failed = session.query(AgentRun).filter(AgentRun.status == "failed", AgentRun.agent != "tester",
                                                AgentRun.room.in_(list(ROOMS)),
                                                AgentRun.started >= midnight).count()
        rooms = _real_rooms(session)
        out = record("tester", f"Tested the team with {len(tester.CHECKS)} known answers", lambda: tester.run(rooms, failed, now.date(), last_backup(), faults.since(midnight)), at="quality")
        session.add(QualityReport(made=now, report=json.dumps(out)))
        session.commit()
        return {**out, "when": now.isoformat(timespec="minutes"), "history": _history(session)}
    finally:
        session.close()


def _latest() -> tuple[datetime, dict] | None:
    session = SessionLocal()
    try:
        r = session.query(QualityReport).order_by(QualityReport.id.desc()).first()
        return r and (r.made, {**json.loads(r.report), "when": r.made.isoformat(timespec="minutes"), "history": _history(session)})
    finally:
        session.close()


def run_if_new_day():
    """Once a day, the first time the app is used that day."""
    last = _latest()
    today = datetime.now(LONDON).date()
    return last[1] if last and last[0].date() == today else run_now()


@router.get("/report")
def report():
    return run_if_new_day()


@router.post("/run")
def run():
    """Run the tests again. Asked twice in a minute, it gives the same report."""
    last = _latest()
    if last and datetime.now(LONDON).replace(tzinfo=None) - last[0] < _REST:
        return last[1]
    return run_now()
