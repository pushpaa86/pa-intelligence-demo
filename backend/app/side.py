"""Weekly totals from a second source, kept beside a business's own figures instead of being mixed into them.
A taxi company's trips stay its figures; its website visits wait here for the joined report."""

from datetime import date

from app.db import SessionLocal, SideFigure
from app.rooms import room


def save(source: str, weeks: dict[str, dict[date, float]]) -> None:
    """Replaces what this source gave before."""
    session = SessionLocal()
    try:
        session.query(SideFigure).filter_by(room=room(), source=source).delete()
        session.add_all(SideFigure(room=room(), source=source, measure=m, week=w, value=v) for m, by in weeks.items() for w, v in by.items())
        session.commit()
    finally:
        session.close()


def load() -> dict[tuple[str, str], dict[date, float]]:
    session = SessionLocal()
    try:
        out: dict = {}
        for r in session.query(SideFigure).filter(SideFigure.room == room()).order_by(SideFigure.week):
            out.setdefault((r.source, r.measure), {})[r.week] = r.value
        return out
    finally:
        session.close()
