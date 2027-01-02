"""Turns an uploaded CSV or Excel file into clean weekly figures, for any sector.

Accepts common column names, adds daily or per-order rows up into weeks, and
leaves out a part-finished first or last week, which would otherwise look like a
sudden fall. Everything it changed or skipped is reported back to the person.
"""

import io
import json
import re
from dataclasses import dataclass

import pandas as pd

from app import sectors
from app.db import LoadedData, SessionLocal, WeeklyRecord
from app.rooms import room
from app.versions import keep, keep_first
from app.xlsx import read_xlsx

MAX_CHARS = 10_000_000
MAX_ROWS = 200_000
COLUMNS = ["date", "region", "product", "measure", "value", "count"]


class NoData(LookupError):
    """The room is empty."""


class ImportProblem(ValueError):
    """Something in the file that the person can fix."""


@dataclass
class Imported:
    weekly: pd.DataFrame
    profile: dict
    notes: list


def _numbers(col: pd.Series) -> pd.Series:
    return pd.to_numeric(col.astype(str).str.replace(r"[£$€,%\s]", "", regex=True), errors="coerce")


def _dates(col: pd.Series) -> tuple[pd.Series, str]:
    text = col.astype(str).str.strip()
    if text.str.fullmatch(r"\d{5}(\.\d+)?").mean() > 0.5:  # how Excel stores dates
        return pd.Timestamp("1899-12-30") + pd.to_timedelta(pd.to_numeric(text, errors="coerce"), unit="D"), "Excel dates"
    if text.str.match(r"\d{4}-\d").mean() > 0.5:
        return pd.to_datetime(text, errors="coerce", format="ISO8601", utc=True).dt.tz_localize(None), "year first"
    uk = pd.to_datetime(text, errors="coerce", format="mixed", dayfirst=True)
    parts = text.str.extract(r"^(\d{1,2})[/.-](\d{1,2})[/.-]")
    if (pd.to_numeric(parts[1], errors="coerce") > 12).any() and not (pd.to_numeric(parts[0], errors="coerce") > 12).any():
        return pd.to_datetime(text, errors="coerce", format="mixed", dayfirst=False), "month first (US style)"
    return uk, "day first (UK style)"


def read_csv(text: str) -> pd.DataFrame:
    if len(text) > MAX_CHARS:
        raise ImportProblem("The file is too large. Please keep it under 10 MB.")
    try:
        return pd.read_csv(io.StringIO(text), dtype=str, sep=None, engine="python", nrows=MAX_ROWS + 1)
    except Exception as e:
        raise ImportProblem("This file could not be read as a CSV.") from e


def read_excel(data: bytes) -> pd.DataFrame:
    if len(data) > MAX_CHARS:
        raise ImportProblem("The file is too large. Please keep it under 10 MB.")
    try:
        return read_xlsx(data)
    except Exception as e:
        raise ImportProblem("This file could not be read as an Excel (.xlsx) file.") from e


def convert(raw: pd.DataFrame, sector: str = "auto", least: int = 2, business: str = "") -> Imported:
    """`business` is the person's own word for what they do. `least` is the fewest weeks accepted: one is enough when it is added to older figures."""
    if raw.empty:
        raise ImportProblem("The file has no rows.")
    if len(raw) > MAX_ROWS:
        raise ImportProblem(f"The file has more than {MAX_ROWS:,} rows. Please split it.")

    named = {}
    for c in raw.columns:
        named.setdefault(sectors.tidy(c), c)
    sector = sector if sector in sectors.PRESETS else sectors.detect(set(named))
    preset = sectors.PRESETS[sector]

    def find(names):
        return next((named[n] for n in names if n in named), None)

    date, place = find(sectors.DATE), find(sectors.PLACE)
    item = find([preset["item"]] + sectors.ITEM)
    own_word = sector == "general"
    if item is None and sector != "retail":  # any other word for what is counted: exhibit, pitch, animal
        item = next((c for c in raw.columns if c not in (date, place) and _numbers(raw[c]).notna().mean() < 0.1 and raw[c].notna().mean() > 0.5
                     and 1 <= raw[c].nunique() <= max(60, len(raw) // 3)), None)
        own_word = item is not None
    if item is None and place is not None and sector in ("website", "general"):
        item, place, own_word = place, None, True  # visits by country: the country is what is compared
    wanted = _measures(raw, preset, find, used={date, place, item})
    whole = item is None and bool(wanted) and sector != "retail"  # only a date and numbers: the business as one
    missing = [n for n, c in (("date", date), (preset["item"], item or whole)) if not c]
    if not wanted:
        missing.append("quantity and revenue (or price)" if sector == "retail" else "a column of numbers to watch")
    if missing:
        raise ImportProblem(f"Missing column: {', '.join(missing)}. Found: {', '.join(map(str, raw.columns[:12]))}.")

    when, style = _dates(raw[date])
    base = pd.DataFrame({"date": when, "product": "Everything" if whole else raw[item].astype("string").str.strip().str.slice(0, 120),
                         "region": raw[place].astype("string").str.strip().str.slice(0, 80) if place is not None else "All"})
    notes, parts, kept = [f"Dates were read as {style}."], [], []
    problem = None
    for m, value, count in wanted:
        df = base.assign(value=value, count=count if count is not None else 0.0)
        try:
            weekly, extra = _weekly(df, m, least)
        except ImportProblem as e:
            problem = problem or e
            continue
        parts.append(weekly.assign(measure=m["key"], count=weekly["count"] if count is not None else None))
        kept.append(m)
        notes += [n for n in extra if n not in notes]
    if not kept:
        raise problem

    profile = {"sector": sector, "label": business or preset["label"],
               "item": sectors.tidy(item) if own_word else preset["item"],
               "place": sectors.tidy(place) if sector == "general" and place is not None else preset["place"], "measures": kept}
    return Imported(pd.concat(parts, ignore_index=True)[COLUMNS], profile, notes)


def _measures(raw, preset, find, used) -> list:
    """Each figure the file holds, as (measure, values, counts)."""
    out = []
    for spec in preset["measures"]:
        col, count = find(spec["columns"]), find(spec["count"]) if "count" in spec else None
        m = {k: v for k, v in spec.items() if k not in ("columns", "count")}
        n = _numbers(raw[count]) if count is not None else None
        if m["key"] == "sales":  # a shop file needs quantities, and may give a price instead of a total
            price = find(sectors.PRICE)
            used |= {count, price}
            if count is None or (col is None and price is None):
                continue
            values = _numbers(raw[col]) if col is not None else n * _numbers(raw[price])
        elif col is None:
            continue
        else:
            values = _numbers(raw[col])
        if m["unit"] == "£" and count is not None:
            m["counted"] = sectors.tidy(count) if m["key"] != "sales" else "units"
        used |= {col}
        out.append((m, values, n if m["unit"] == "£" else None))
    if preset["measures"] and not out:
        return out
    if preset["label"] != sectors.PRESETS["retail"]["label"]:
        for c in raw.columns:
            values = _numbers(raw[c])
            if c not in used and values.notna().mean() > 0.5 and len(out) < 8:
                out.append((sectors.from_heading(c), values, None))
    return out


def _weekly(df: pd.DataFrame, m: dict, least: int = 2) -> tuple[pd.DataFrame, list]:
    good, notes = df.replace("", None).dropna(), []
    if len(good) < len(df):
        notes.append(f"{len(df) - len(good)} of {len(df)} rows were left out of {m['name']} "
                     "because a value was missing or unreadable.")
    if good.empty:
        raise ImportProblem("No row had a readable date, name and figure.")
    good = good.copy()
    daily = good["date"].dt.dayofweek.nunique() > 1
    first, last = good["date"].min().normalize(), good["date"].max().normalize()
    good["date"] = good["date"].dt.normalize() - pd.to_timedelta(good["date"].dt.dayofweek, unit="D")
    if daily:
        notes.append("Rows were added up into weeks starting on Monday.")
        partial = []
        if first.dayofweek != 0:
            partial.append(good["date"].min())
        if last.dayofweek != 6:
            partial.append(good["date"].max())
        whole = good[~good["date"].isin(partial)]
        if whole["date"].nunique() >= least:
            if partial:
                notes.append("Part-finished weeks at the start or end were left out.")
            good = whole
        elif least == 1:
            if (last - first).days < 4:
                raise ImportProblem("This file covers only a few days of one week. Please add it when the week is finished.")
            notes.append(f"The rows run from {first.day} {first:%B} to {last.day} {last:%B}. If the week was not finished, add it again later.")
    if good["date"].nunique() < least:
        raise ImportProblem("At least two weeks of figures are needed to see a change.")
    if good["date"].drop_duplicates().sort_values().diff().dt.days.median() > 7:
        raise ImportProblem("The figures are too far apart. Please use weekly or daily figures, not monthly.")
    weekly = good.groupby(["date", "region", "product"], as_index=False).agg(value=("value", m["how"]), count=("count", "sum"))
    return (_add_zero_weeks(weekly, df, notes) if m["how"] == "sum" else weekly), notes


def _add_zero_weeks(weekly: pd.DataFrame, original: pd.DataFrame, notes: list) -> pd.DataFrame:
    """A file often has no row for a week when nothing happened. Without this, a product
    that stopped selling would look as if it simply had no data. Weeks where a row
    existed but could not be read stay missing, because the true figure is unknown.
    Averages, such as waiting time, are never filled in with zero."""
    weeks = pd.date_range(weekly["date"].min(), weekly["date"].max(), freq="7D")
    if not weekly["date"].isin(weeks).all():
        return weekly
    unread = original[original.replace("", None).isna().any(axis=1)].dropna(subset=["date"])
    start = unread["date"].dt.normalize() - pd.to_timedelta(unread["date"].dt.dayofweek, unit="D")
    unknown = set(zip(start, unread["product"]))
    known = set(zip(weekly["date"], weekly["region"], weekly["product"]))
    first = weekly.groupby(["region", "product"])["date"].min()
    extra = [(w, r, p, 0.0, 0.0) for (r, p), f in first.items() for w in weeks
             if w > f and (w, r, p) not in known and (w, p) not in unknown]
    if extra:
        notes.append("Weeks with no row count as zero.")
        weekly = pd.concat([weekly, pd.DataFrame(extra, columns=["date", "region", "product", "value", "count"])],
                           ignore_index=True)
    return weekly


def save(data: Imported, name: str, sample: bool = False, private: bool = True,
         watching: str | None = None, note: str | None = None) -> None:
    """Replaces the current data, all or nothing. What was there before is kept, so it can be undone."""
    session = SessionLocal()
    try:
        keep_first(session)
        session.query(WeeklyRecord).filter(WeeklyRecord.room == room()).delete()
        session.query(LoadedData).filter(LoadedData.room == room()).delete()
        session.add_all(
            WeeklyRecord(room=room(), date=r.date.date(), region=r.region, product=r.product, measure=r.measure,
                         value=None if pd.isna(r.value) else float(r.value),
                         count=None if pd.isna(r.count_) else float(r.count_))
            for r in data.weekly.rename(columns={"count": "count_"}).itertuples(index=False))
        session.add(LoadedData(room=room(), name=re.sub(r"[\x00-\x1f]", " ", name)[:120], sample=sample, private=private,
                               profile=json.dumps(data.profile), watching=watching or data.profile["measures"][0]["key"]))
        session.flush()
        keep(session, note or f"Loaded {name[:120]}")
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def change(watch: str | None = None, good: str | None = None, private: bool | None = None,
           target: str | None = None) -> None:
    """Changes what is watched, whether higher is better, or the privacy switch."""
    session = SessionLocal()
    try:
        row = session.query(LoadedData).filter(LoadedData.room == room()).first()
        if row is None:
            raise ImportProblem("This room has no figures yet.")
        profile = json.loads(row.profile)
        if watch is not None:
            if watch not in [m["key"] for m in profile["measures"]]:
                raise ImportProblem("That figure is not in the file.")
            row.watching = watch
        if good is not None:
            for m in profile["measures"]:
                if m["key"] == row.watching:
                    m["good"] = good
            row.profile = json.dumps(profile)
        if target is not None:
            row.profile = json.dumps({**profile, "target": target})
        if private is not None:
            row.private = private
        session.commit()
    finally:
        session.close()


def context() -> dict:
    """The words for the loaded data, the measure being watched, and the privacy switch."""
    session = SessionLocal()
    try:
        row = session.query(LoadedData).filter(LoadedData.room == room()).first()
        if row is None:
            raise NoData("This room has no figures yet. Upload a file to start.")
        profile = json.loads(row.profile)
        return {**profile, "name": row.name, "sample": row.sample, "private": row.private,
                "measure": next(m for m in profile["measures"] if m["key"] == row.watching)}
    finally:
        session.close()


def status() -> dict:
    ctx = context()
    session = SessionLocal()
    try:
        rows = session.query(WeeklyRecord).filter(WeeklyRecord.room == room(), WeeklyRecord.measure == ctx["measure"]["key"])
        dates = [d for (d,) in rows.with_entities(WeeklyRecord.date).distinct()]
        items = rows.with_entities(WeeklyRecord.product).distinct().count()
    finally:
        session.close()
    return {**ctx, "items": sectors.plural(ctx["item"]) if items != 1 else ctx["item"], "item_count": items,
            "weeks": len(dates),
            "from": min(dates).isoformat() if dates else None, "to": max(dates).isoformat() if dates else None}
