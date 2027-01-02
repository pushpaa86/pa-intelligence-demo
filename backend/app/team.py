"""The team: who the agents are, what each is assigned, and a record of their work.
To rename an agent, change it here; the app, office and daily log all follow."""

import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.db import AgentRun, SessionLocal
from app.rooms import ROOMS, room

LONDON = ZoneInfo("Europe/London")

TEAM = [
    {"id": "manager", "name": "Netra", "title": "Manager", "job": "Checks every figure and gives the team its task",
     "must_not": "Make the final decision; that is yours", "uses_ai": False},
    {"id": "data", "name": "Dhara", "title": "Data", "job": "Fetches and cleans the figures",
     "must_not": "Fill in missing figures", "uses_ai": False},
    {"id": "investigator", "name": "Anvesha", "title": "Investigator", "job": "Finds where and when it changed",
     "must_not": "Claim a cause the data cannot show", "uses_ai": True},
    {"id": "forecaster", "name": "Bhavi", "title": "Forecaster", "job": "Projects the next week",
     "must_not": "Claim high confidence on a short history", "uses_ai": False},
    {"id": "checker", "name": "Satya", "title": "Checker", "job": "Checks Anvesha's figures against the data",
     "must_not": "Pass a figure it cannot trace", "uses_ai": False},
    {"id": "decision", "name": "Nirnaya", "title": "Decision", "job": "Recommends one next step",
     "must_not": "Act on its own; a person decides", "uses_ai": True},
    {"id": "planner", "name": "Kalpana", "title": "What-if Planner", "job": "Shows what a change would do to the figures, before you try it",
     "must_not": "Promise a result or guess how customers will react", "uses_ai": False},
    {"id": "analyst", "name": "Pushpanjali", "title": "Senior Data Analyst", "job": "Turns the team's checked work into a one-page report and dashboard",
     "must_not": "Change or make up figures, hide bad news or send a report to anyone", "uses_ai": False},
    {"id": "answerer", "name": "Uttara", "title": "Questions", "job": "Answers questions you type, from your checked figures only",
     "must_not": "Guess, use a figure Satya cannot trace or keep what you typed", "uses_ai": False},
    {"id": "marketer", "name": "Prachar", "title": "Marketing", "job": "Suggests one free action a week and checks if it worked",
     "must_not": "Post, message or spend; you do that", "uses_ai": False},
    {"id": "operations", "name": "Gati", "title": "Operations", "job": "Finds where trips are cancelled or late and suggests one check a week",
     "must_not": "Contact anyone, change bookings or blame a person", "uses_ai": False},
    {"id": "social", "name": "Chitra", "title": "Social Media", "job": "Studies your reels and videos and suggests one thing to test in the next five",
     "must_not": "Promise views, post anything or call luck a pattern", "uses_ai": False},
    {"id": "season", "name": "Ritu", "title": "Season and Events", "job": "Finds holidays, festivals and weather that may be linked to a change",
     "must_not": "Say an event caused the change", "uses_ai": False},
    {"id": "voice", "name": "Bhavna", "title": "Customer Voice", "job": "Reads reviews and finds what people like and complain about",
     "must_not": "Reply to customers, make up reviews or show names", "uses_ai": False},
    {"id": "sector", "name": "Khoj", "title": "Sector Research", "job": "Compares the business with official figures for its sector",
     "must_not": "Use a figure without its source, or send private figures out", "uses_ai": False},
    {"id": "tester", "name": "Pariksha", "title": "Quality Tester", "job": "Tests the team every day with files whose right answer is known",
     "must_not": "Change anything, hide a failure or use private figures", "uses_ai": False},
]


def here() -> list[dict]:
    """The people who work in this room."""
    return [a for a in TEAM if a["id"] in ROOMS[room()]["team"]]


def record(agent: str, task: str, work, at: str | None = None):
    """Run one piece of work and keep a record of it, whether it succeeds or fails.
    `at` is the room to log it in, if not this one."""
    started = datetime.now(LONDON).replace(tzinfo=None)
    clock = time.perf_counter()
    status, confidence, mode = "failed", None, None
    try:
        result = work()
        status, confidence, mode = "done", result.get("confidence"), result.get("mode")
        return result
    finally:
        session = SessionLocal()
        try:
            session.add(AgentRun(room=at or room(), agent=agent, task=task, started=started, status=status,
                                 confidence=confidence, mode=mode,
                                 ms=round((time.perf_counter() - clock) * 1000)))
            session.commit()
        finally:
            session.close()


def daily_log(day: date | None = None) -> dict:
    day = day or datetime.now(LONDON).date()
    start = datetime.combine(day, datetime.min.time())
    session = SessionLocal()
    try:
        runs = (session.query(AgentRun)
                .filter(AgentRun.room == room(), AgentRun.started >= start, AgentRun.started < start + timedelta(days=1))
                .order_by(AgentRun.id.desc()).all())
    finally:
        session.close()
    names = {a["id"]: a["name"] for a in TEAM}
    agents = []
    for a in here():
        mine = [r for r in runs if r.agent == a["id"]]
        agents.append({**a, "done": sum(r.status == "done" for r in mine),
                       "failed": sum(r.status == "failed" for r in mine),
                       "last_task": mine[0].task if mine else None})
    return {
        "date": day.isoformat(),
        "agents": agents,
        "runs": [{"time": r.started.strftime("%H:%M:%S"), "name": names.get(r.agent, r.agent),
                  "task": r.task, "status": r.status, "confidence": r.confidence,
                  "mode": r.mode, "ms": r.ms} for r in runs[:100]],
    }
