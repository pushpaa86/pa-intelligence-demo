"""Earlier states of a room's figures, and a full backup of the office.

A version is saved after every change to the figures. Going back to one is itself a
change, so nothing is ever lost by pressing undo."""

import base64
import json
import zlib
from datetime import date, datetime

from sqlalchemy import Date, DateTime

from app.auth import signature
from app.db import AgentRun, CustomerStudy, DataVersion, Experiment, LoadedData, Note, Post, PostFile, Prediction, QualityReport, Review, ReviewFile, SessionLocal, SideFigure, WeeklyRecord, init_db
from app.rooms import ROOMS, room
from app.team import LONDON

KEEP = 12  # versions kept for each room
FORMAT = "pa-intelligence-backup-1"
TABLES = {t.__tablename__: t for t in (WeeklyRecord, LoadedData, Experiment, Review, ReviewFile, QualityReport, AgentRun, Prediction, Post, PostFile, SideFigure, CustomerStudy)}
LATER = {"posts", "post_files", "side_figures", "customer_studies"}  # added after the first backups were made, so an older backup may not have them


class CannotRestore(ValueError):
    """A reason the person can understand."""


def _now() -> datetime:
    return datetime.now(LONDON).replace(tzinfo=None, microsecond=0)


def _row(r) -> dict:
    out = {c.name: getattr(r, c.name) for c in r.__table__.columns if c.name != "id"}
    return {k: v.isoformat() if isinstance(v, (date, datetime)) else v for k, v in out.items()}


def _object(table, row: dict):
    """Back from JSON. Unknown columns are refused, so a wrong file cannot half-load."""
    columns = {c.name: c for c in table.__table__.columns if c.name != "id"}
    if not isinstance(row, dict) or set(row) - set(columns):
        raise CannotRestore("This file does not match this version of the app.")
    made = {}
    for k, v in row.items():
        kind = columns[k].type
        if v is not None and isinstance(kind, DateTime):
            v = datetime.fromisoformat(v)
        elif v is not None and isinstance(kind, Date):
            v = date.fromisoformat(v)
        made[k] = v
    return table(**made)


def _pack(data: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(data).encode())).decode()


def _unpack(text: str) -> dict:
    return json.loads(zlib.decompress(base64.b64decode(text)))


def _state(session) -> dict | None:
    loaded = session.query(LoadedData).filter(LoadedData.room == room()).first()
    if loaded is None:
        return None
    rows = session.query(WeeklyRecord).filter(WeeklyRecord.room == room()).order_by(WeeklyRecord.id).all()
    return {"loaded": _row(loaded), "rows": [_row(r) for r in rows]}


def keep(session, note: str) -> None:
    state = _state(session)
    if state is None:
        return
    session.add(DataVersion(room=room(), made=_now(), note=(note + signature())[:300], weeks=len({r["date"] for r in state["rows"]}), content=_pack(state)))
    session.flush()
    old = session.query(DataVersion).filter(DataVersion.room == room()).order_by(DataVersion.id.desc()).offset(KEEP).all()
    for v in old:
        session.delete(v)


def keep_first(session) -> None:
    """Figures loaded before the app kept versions are saved before their first change."""
    if session.query(DataVersion).filter(DataVersion.room == room()).first() is None:
        keep(session, "The figures that were already here")


def versions() -> list[dict]:
    session = SessionLocal()
    try:
        rows = session.query(DataVersion).filter(DataVersion.room == room()).order_by(DataVersion.id.desc()).all()
        return [{"id": v.id, "made": v.made.isoformat(timespec="minutes"), "note": v.note, "weeks": v.weeks, "current": i == 0}
                for i, v in enumerate(rows)]
    finally:
        session.close()


def go_back(version: int) -> None:
    session = SessionLocal()
    try:
        v = session.query(DataVersion).filter(DataVersion.room == room(), DataVersion.id == version).first()
        if v is None:
            raise CannotRestore("That version is no longer kept.")
        state, when = _unpack(v.content), v.made
        present = session.query(LoadedData).filter(LoadedData.room == room()).first()
        if present is not None and present.private:
            state["loaded"]["private"] = True  # undo never makes private figures less private
        session.query(WeeklyRecord).filter(WeeklyRecord.room == room()).delete()
        session.query(LoadedData).filter(LoadedData.room == room()).delete()
        session.add(_object(LoadedData, state["loaded"]))
        session.add_all(_object(WeeklyRecord, r) for r in state["rows"])
        session.flush()
        keep(session, f"Went back to the figures of {when.day} {when:%B %Y, %H:%M}")
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def backup() -> dict:
    """Everything the office holds, on every floor. It has no passwords or keys."""
    session = SessionLocal()
    try:
        out = {"format": FORMAT, "made": _now().isoformat(), "tables": {n: [_row(r) for r in session.query(t).all()] for n, t in TABLES.items()}}
        session.merge(Note(key="backup", value=out["made"]))
        session.commit()
        return out
    finally:
        session.close()


def last_backup() -> str | None:
    session = SessionLocal()
    try:
        found = session.get(Note, "backup")
        return found.value if found else None
    finally:
        session.close()


def restore(data: dict) -> dict:
    """Puts a backup in place of everything, all or nothing. Each floor's present figures
    are kept as a version first."""
    tables = data.get("tables") if isinstance(data, dict) else None
    if not isinstance(tables, dict) or data.get("format") != FORMAT or not set(TABLES) - LATER <= set(tables) <= set(TABLES):
        raise CannotRestore("This is not a PA Intelligence backup file.")
    from app.rooms import _current
    init_db()
    session = SessionLocal()
    try:
        try:
            made = {n: [_object(TABLES[n], r) for r in rows] for n, rows in tables.items()}
            for row in made["loaded_data"]:
                keys = [m["key"] for m in json.loads(row.profile)["measures"]]
                if row.watching not in keys:
                    raise CannotRestore("The backup file is damaged.")
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise e if isinstance(e, CannotRestore) else CannotRestore("The backup file is damaged.") from e
        for name in ROOMS:
            token = _current.set(name)
            try:
                keep_first(session)
            finally:
                _current.reset(token)
        for n, table in TABLES.items():
            if n in made:  # what an older backup never held is left alone
                session.query(table).delete()
                session.add_all(made[n])
        session.flush()
        for name in ROOMS:
            token = _current.set(name)
            try:
                keep(session, f"Restored from the backup of {data['made'][:10]}")
            finally:
                _current.reset(token)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return {"made": data["made"], "floors": len(made["loaded_data"]), "figures": len(made["weekly_records"])}
