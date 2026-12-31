"""Bhavi's track record: every forecast is kept, and marked when the real week arrives."""

from datetime import date, datetime, timedelta

from app.db import Prediction, SessionLocal, WeeklyRecord
from app.rooms import room
from app.team import LONDON

SHOWN = 6


def remember(measure: str, region: str, product: str, series: list[dict], result: dict) -> None:
    """One forecast for each item and week. A newer one made before the week arrives replaces it."""
    if not series or result.get("forecast") is None:
        return
    week = date.fromisoformat(series[-1]["date"]) + timedelta(days=7)
    session = SessionLocal()
    try:
        key = {"room": room(), "measure": measure, "region": region, "product": product, "week": week}
        row = session.query(Prediction).filter_by(**key).first() or Prediction(**key)
        row.value, row.confidence, row.made = result["forecast"], result["confidence"], datetime.now(LONDON).replace(tzinfo=None, microsecond=0)
        session.add(row)
        session.commit()
    finally:
        session.close()


def marked(measure: str) -> dict:
    """Forecasts whose week has arrived, against what really happened."""
    session = SessionLocal()
    try:
        rows = session.query(Prediction, WeeklyRecord.value).join(WeeklyRecord, (
            (WeeklyRecord.room == Prediction.room) & (WeeklyRecord.measure == Prediction.measure) & (WeeklyRecord.region == Prediction.region)
            & (WeeklyRecord.product == Prediction.product) & (WeeklyRecord.date == Prediction.week))).filter(
            Prediction.room == room(), Prediction.measure == measure, WeeklyRecord.value.isnot(None)).order_by(Prediction.week.desc(), Prediction.id).all()
    finally:
        session.close()
    real = sum(abs(v) for _, v in rows)
    miss = sum(abs(p.value - v) for p, v in rows)
    return {"checked": len(rows), "miss_pct": round(miss / real * 100, 1) if real else None,
            "latest": [{"week": p.week.isoformat(), "region": p.region, "product": p.product, "forecast": p.value, "real": v} for p, v in rows[:SHOWN]]}
