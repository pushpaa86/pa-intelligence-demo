"""Adds a new file to the figures already in a room: a week at a time, or older months.

A week in the new file replaces the same week for the same figure, so a corrected file can
be sent again safely. Everything it did is reported back in plain words."""

import json

import pandas as pd

from app import sectors
from app.db import LoadedData, SessionLocal, WeeklyRecord
from app.importer import COLUMNS, Imported, ImportProblem, NoData, convert, save
from app.rooms import room


def _existing() -> tuple[dict, pd.DataFrame]:
    session = SessionLocal()
    try:
        row = session.query(LoadedData).filter(LoadedData.room == room()).first()
        if row is None:
            raise NoData("This room has no figures yet. Upload a file to start.")
        rows = session.query(WeeklyRecord).filter(WeeklyRecord.room == room()).all()
        table = pd.DataFrame([{c: getattr(r, c) for c in COLUMNS} for r in rows], columns=COLUMNS)
        return ({"profile": json.loads(row.profile), "name": row.name, "private": row.private, "watching": row.watching, "sample": row.sample},
                table.assign(date=pd.to_datetime(table["date"])))
    finally:
        session.close()


def _fill(joined: pd.DataFrame, old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """An item missing from a whole file had nothing that week, so it counts as zero. A gap
    inside a file was already judged when that file was read, so it is left as it was."""
    extra = []
    first = joined.groupby(["region", "product"])["date"].min()
    have = set(zip(joined["date"], joined["region"], joined["product"]))
    for part in (old, new):
        started = part.groupby(["region", "product"])["date"].min()
        for w in part["date"].unique():
            for key, begin in first.items():
                if w > begin and (w, *key) not in have and (key not in started.index or w < started[key]):
                    extra.append((w, *key, 0.0, 0.0))
                    have.add((w, *key))
    if not extra:
        return joined
    added = pd.DataFrame(extra, columns=["date", "region", "product", "value", "count"])
    if joined["count"].isna().all():
        added["count"] = None
    return pd.concat([joined, added.assign(measure=joined["measure"].iloc[0])[COLUMNS].astype(joined.dtypes.to_dict(), errors="ignore")], ignore_index=True)


def _dates(weeks) -> str:
    text = [f"{w.day} {w:%B %Y}" for w in sorted(weeks)]
    return text[0] if len(text) == 1 else f"{text[0]} to {text[-1]}"


def add(raw: pd.DataFrame, name: str, private: bool = True) -> list[str]:
    now, table = _existing()
    profile = now["profile"]
    found = sectors.detect({sectors.tidy(c) for c in raw.columns})
    if found != "general" and found != profile["sector"]:
        raise ImportProblem(f"This file looks like \"{sectors.PRESETS[found]['label']}\", but these figures are \"{profile['label']}\". "
                            "Check the file, or choose to replace everything.")
    data = convert(raw, profile["sector"], least=1)
    old_keys, new_keys = [m["key"] for m in profile["measures"]], [m["key"] for m in data.profile["measures"]]
    if not set(old_keys) & set(new_keys):
        raise ImportProblem("The new file has none of the figures already here: " + ", ".join(m["name"] for m in profile["measures"]) + ".")

    before, notes, parts = set(table["date"]), list(data.notes), []
    known = set(zip(table["region"], table["product"]))
    measures = {m["key"]: dict(m) for m in data.profile["measures"]} | {m["key"]: dict(m) for m in profile["measures"]}
    for key, m in measures.items():
        old, new = (t[t["measure"] == key] for t in (table, data.weekly))
        if m.get("counted") and not new.empty and new["count"].isna().all():
            m.pop("counted")  # half the counts would give a wrong average price
            notes.append(f"The new file has no count for {m['name'].lower()}, so average prices are no longer shown.")
        old = old[~old["date"].isin(set(new["date"]))]
        joined = pd.concat([p for p in (old, new) if not p.empty], ignore_index=True)
        parts.append(_fill(joined, old, new) if m["how"] == "sum" and not old.empty and not new.empty else joined)
    whole = pd.concat(parts, ignore_index=True)[COLUMNS]

    weeks = set(data.weekly["date"])
    fresh, again = weeks - before, weeks & before
    done = []
    if fresh:
        done.append(f"Added {len(fresh)} new {'week' if len(fresh) == 1 else 'weeks'}: {_dates(fresh)}.")
    if again:
        done.append(f"Updated {len(again)} {'week' if len(again) == 1 else 'weeks'} that {'was' if len(again) == 1 else 'were'} already here: {_dates(again)}.")
    every = sorted(set(whole["date"]))
    gaps = [w for w in pd.date_range(every[0], every[-1], freq="7D") if w not in set(every)]
    if gaps:
        notes.append(f"There are no figures for {len(gaps)} {'week' if len(gaps) == 1 else 'weeks'} in between ({_dates(gaps)}). Add a file for them if you have one.")
    names = sorted({p if r == "All" else f"{p}, {r}" for r, p in set(zip(data.weekly["region"], data.weekly["product"])) - known})
    if names:
        notes.append(f"New here: {', '.join(names[:5])}{' and others' if len(names) > 5 else ''}. If one is only a different spelling, correct the file and add it again.")
    stopped = [measures[k]["name"] for k in old_keys if k not in new_keys]
    if stopped:
        notes.append(f"Not in the new file: {', '.join(stopped)}.")
    more = [measures[k]["name"] for k in new_keys if k not in old_keys]
    if more:
        notes.append(f"New figures to watch: {', '.join(more)}.")
    order = old_keys + [k for k in new_keys if k not in old_keys]
    save(Imported(whole, {**profile, "measures": [measures[k] for k in order]}, notes), now["name"], now["sample"],
         now["private"] or private, now["watching"], f"{' '.join(done)} From {name[:120]}")
    return done + notes
