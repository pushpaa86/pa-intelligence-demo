"""The try, measure, learn loop shared by the marketing and operations agents. One action
at a time, so a result means something. A person does it; the figures judge it."""

from datetime import date, datetime, timedelta

from app.db import Experiment, SessionLocal
from app.rooms import room
from app.team import LONDON


def judge(e: dict, rows: list[dict], latest: date) -> str:
    """'worked' or 'missed' only when the figures can show it. Until then the honest
    answer is 'doing'. Raising a number can succeed in the starting week; lowering one
    needs a full week afterwards. With no measure, only the person can say."""
    if not e["measure"]:
        return "doing"
    week = e["started"] - timedelta(days=e["started"].weekday())
    first = week if e["better"] == "up" else week + timedelta(days=7)
    weeks: dict = {}
    for r in rows:
        if r["measure"] == e["measure"] and r["product"] == e["product"] and r["date"] >= first \
                and e["region"] in ("", r["region"]):
            weeks[r["date"]] = weeks.get(r["date"], 0) + r["value"]
    if any(v >= e["target"] if e["better"] == "up" else v <= e["target"] for v in weeks.values()):
        return "worked"
    return "missed" if latest >= week + timedelta(days=7) and (weeks or e["better"] == "up") else "doing"


def _mine(session, agent):
    return session.query(Experiment).filter(Experiment.room == room(), Experiment.agent == agent).order_by(Experiment.id)


def history(agent: str, rows: list[dict]) -> list[dict]:
    latest = max(r["date"] for r in rows)
    session = SessionLocal()
    try:
        tried = _mine(session, agent).all()
        for e in tried:
            if e.status == "doing":
                e.status = judge({"started": e.started, "measure": e.measure, "product": e.product, "region": e.region,
                                  "target": e.target, "better": e.better}, rows, latest)
        session.commit()
        return [{"id": e.id, "focus": e.focus, "action": e.action, "started": e.started.isoformat(),
                 "status": e.status, "note": e.note} for e in tried]
    finally:
        session.close()


def begin(agent: str, s: dict) -> None:
    session = SessionLocal()
    try:
        session.add(Experiment(room=room(), agent=agent, focus=s["focus"], action=s["action"], product=s["product"],
                               region=s["region"], measure=s["measure"], target=s["target"], better=s["better"],
                               started=datetime.now(LONDON).date()))
        session.commit()
    finally:
        session.close()


def finish(agent: str, outcome: str, note: str) -> bool:
    session = SessionLocal()
    try:
        e = _mine(session, agent).filter(Experiment.status == "doing").first()
        if e is None:
            return False
        e.status, e.note = outcome, note.strip()
        session.commit()
        return True
    finally:
        session.close()


def next_action(options: list[str], focus: str, tried: list[dict]) -> str:
    """The first idea not tried yet, then round again."""
    done = [e["action"] for e in tried if e["focus"] == focus]
    return next((a for a in options if a not in done), options[len(done) % len(options)])
