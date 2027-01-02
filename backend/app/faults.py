"""When the app itself breaks, this keeps a note of it, so problems are seen and not lost.
Only the kind of error and the line of code are kept. The error's own message is not,
because it can contain someone's figures."""

import traceback
from datetime import datetime
from pathlib import Path

from app.db import Fault, SessionLocal
from app.demo import DEMO
from app.rooms import ROOMS
from app.team import LONDON

KEEP = 100
_APP = Path(__file__).resolve().parent


def _where(e: BaseException) -> str:
    """The last line of our own code that was running."""
    ours = [f for f in traceback.extract_tb(e.__traceback__) if Path(f.filename).resolve().is_relative_to(_APP)]
    return f"{Path(ours[-1].filename).name}, line {ours[-1].lineno}" if ours else "outside the app's own code"


def note(kind: str, place: str, doing: str, room: str) -> None:
    """The same fault again adds one to its count instead of filling the list."""
    now = datetime.now(LONDON).replace(tzinfo=None, microsecond=0)
    session = SessionLocal()
    try:
        same = session.query(Fault).filter_by(kind=kind[:80], place=place[:120], doing=doing[:120], room=room, seen=False).first()
        if same:
            same.times, same.last = same.times + 1, now
        else:
            session.add(Fault(kind=kind[:80], place=place[:120], doing=doing[:120], room=room, first=now, last=now, times=1, seen=False))
            session.flush()
            for old in session.query(Fault).order_by(Fault.id.desc()).offset(KEEP).all():
                session.delete(old)
        session.commit()
    finally:
        session.close()


def note_crash(e: BaseException, doing: str, room: str) -> None:
    try:
        note(type(e).__name__, _where(e), doing, room if room in ROOMS else next(iter(ROOMS)))
    except Exception:  # if the database is the thing that broke, the server log still has it
        print("The fault could not be saved.", flush=True)


def unseen(rooms: set) -> list[dict]:
    if DEMO:  # visitors do not need our faults
        return []
    session = SessionLocal()
    try:
        rows = session.query(Fault).filter(Fault.seen.is_(False), Fault.room.in_(rooms)).order_by(Fault.last.desc()).limit(20).all()
        return [{"id": f.id, "kind": f.kind, "place": f.place, "doing": f.doing, "floor": ROOMS[f.room]["name"], "times": f.times,
                 "last": f.last.isoformat(timespec="minutes")} for f in rows]
    finally:
        session.close()


def hide(rooms: set, ids: list[int]) -> None:
    """Hidden, not deleted. If it happens again, it is shown again."""
    session = SessionLocal()
    try:
        session.query(Fault).filter(Fault.id.in_(ids), Fault.room.in_(rooms)).update({"seen": True}, synchronize_session=False)
        session.commit()
    finally:
        session.close()


def since(when: datetime) -> int:
    session = SessionLocal()
    try:
        return session.query(Fault).filter(Fault.last >= when).count()
    finally:
        session.close()
