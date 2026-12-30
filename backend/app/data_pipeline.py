"""Loads the figure being watched and works out what changed.

Column names are the same for every sector: `product` is the thing being compared
(product, service, clinic), `region` is where, `value` is the figure watched and
`count` is the units or trips behind a money figure.
"""

import re

import pandas as pd
from sqlalchemy.orm import Session

from app.db import SessionLocal, WeeklyRecord
from app.rooms import room
from app.sectors import RETAIL_SALES, worse

WINDOW_WEEKS = 12
PERIOD_WEEKS = 4
FEW = 30  # below this many trips, visits or cancellations in both periods, chance alone can look like a trend


def load_records(measure: str, session: Session | None = None) -> pd.DataFrame:
    """Every weekly record for one measure, including any with a missing figure."""
    owns = session is None
    session = session or SessionLocal()
    try:
        rows = session.query(WeeklyRecord).filter(WeeklyRecord.room == room(), WeeklyRecord.measure == measure).all()
        return pd.DataFrame([{"date": r.date, "region": r.region, "product": r.product,
                              "value": r.value, "count": r.count} for r in rows])
    finally:
        if owns:
            session.close()


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Drops rows with no figure: a gap is never filled in with a guess."""
    if df.empty:
        return df
    df = df.assign(date=pd.to_datetime(df["date"]))
    df = df.dropna(subset=["value"]).copy()
    return df.astype({"value": float, "count": float})


_UNKNOWN = re.compile(r"(^|.*\b)(not recorded|not known|not given|not set|unknown|unassigned|unspecified|missing|blank|n/?a|tbc)$", re.I)


def _unnamed(df: pd.DataFrame) -> pd.Series:
    """Rows filed under "unknown". Fewer of them means better recording, not lost business."""
    bad = {n for n in {*df["region"], *df["product"]} if _UNKNOWN.fullmatch(str(n).strip())}
    return df["region"].isin(bad) | df["product"].isin(bad)


def unnamed_note(measure: str, name: str) -> str:
    """What was left out because nobody wrote down where it belongs."""
    df = clean(load_records(measure))
    if df.empty:
        return ""
    df = df[df["date"] > df["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
    bad = df[_unnamed(df) & (df["value"] > 0)]
    if bad.empty:
        return ""
    share = bad["value"].sum() / df["value"].sum() * 100
    last, end = bad["date"].max(), df["date"].max()
    note = f" {'Under 1' if share < 1 else round(share)}% of {name.lower()} had no name or place recorded, so I left them out."
    if end - last >= pd.Timedelta(weeks=PERIOD_WEEKS):
        note += " They stop in the latest weeks, so part of a rise elsewhere may only be better recording."
    return note


def all_rows(measure: str, leave_out: dict | None = None) -> pd.DataFrame:
    """Every clean figure, for totals of the whole business. Rows with no name or place still
    count here: the money was earned, only the label is missing."""
    df = clean(load_records(measure))
    return df if df.empty else df[~df["product"].isin(leave_out or {})].sort_values("date")


def weekly_table(measure: str) -> pd.DataFrame:
    """Clean figures for the latest 12 weeks, so old history does not hide what is
    happening now. Rows filed under "unknown" are left out: see `unnamed_note`."""
    df = clean(load_records(measure))
    if not df.empty and not (bad := _unnamed(df)).all():
        df = df[~bad]
    if df.empty:
        return pd.DataFrame(columns=["date", "region", "product", "value", "count"])
    return df[df["date"] > df["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)].sort_values("date")


def history(measure: str, region: str, product: str, m: dict = RETAIL_SALES) -> list[dict]:
    """Every week on record for one item and place. The forecast is tested on all of it."""
    df = clean(load_records(measure))
    if df.empty:
        return []
    g = _usable(df[(df["region"] == region) & (df["product"] == product)], m)
    return [{"date": d.strftime("%Y-%m-%d"), "value": float(v)} for d, v in zip(g["date"], g["value"])]


def _usable(g: pd.DataFrame, m: dict) -> pd.DataFrame:
    """Where more is better, start at the first week above zero: a change from nothing
    has no percentage. Where less is better, a week of zero is good news, so it counts."""
    g = g.sort_values("date")
    return g[(g["value"] > 0).cummax()] if m["good"] == "up" else g


def _periods(g: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The latest 4 weeks and the 4 before them, or two equal halves of a shorter history."""
    n = min(PERIOD_WEEKS, len(g) // 2)
    return g.iloc[-2 * n:-n], g.iloc[-n:]


def combo_change(g: pd.DataFrame, m: dict = RETAIL_SALES) -> dict | None:
    """Average now against the average before, for one item and place. None if there is
    too little to compare. Averages are used because one large order can make a single
    week look like a boom or a crash."""
    g = _usable(g, m)
    if len(g) < 2:
        return None
    earlier, recent = _periods(g)
    before, now = float(earlier["value"].mean()), float(recent["value"].mean())
    if before <= 0:
        return None
    pct = round((now - before) / before * 100, 1)
    middle = earlier["value"].median()
    share = float(((recent["value"] < middle) if m["good"] == "up" else (recent["value"] > middle)).mean())
    few = m["unit"] != "£" and m["how"] == "sum" and earlier["value"].sum() + recent["value"].sum() < FEW
    return {"pct_change": pct, "change": round(now - before, 2), "small_numbers": bool(few),
            "status": _status(pct if m["good"] == "up" else -pct, share, few)}


def _status(score: float, share: float, few: bool) -> str:
    """`score` is the change, with minus meaning worse. Urgent needs a big move that most
    recent weeks share, in numbers large enough to trust."""
    if score <= -20 and share >= 0.75 and not few:
        return "urgent"
    if score <= -5:
        return "watch"
    return "better" if score >= 5 else "steady"


def find_change(df: pd.DataFrame, region: str, product: str, m: dict = RETAIL_SALES) -> dict:
    """The change for one item and place, plus the evidence: the weekly figures, and how
    closely related combinations moved."""
    subset = _usable(df[(df["region"] == region) & (df["product"] == product)], m)
    change = combo_change(subset, m)
    if change is None:
        raise ValueError(f"Not enough figures to compare for {product}, {region}")
    earlier, recent = _periods(subset)

    related = df[(df["region"] == region) != (df["product"] == product)]  # shares exactly one
    comparisons = []
    for (r, p), g in related.groupby(["region", "product"]):
        other = combo_change(g, m)
        if other:
            comparisons.append({"region": r, "product": p, **other})
    comparisons.sort(key=lambda c: -abs(c["change"]))

    priced = m["unit"] == "£" and bool(m.get("counted"))

    def price(period):
        n = period["count"].sum()
        return round(float(period["value"].sum() / n), 4) if priced and n > 0 else None

    top = subset.loc[subset["value"].idxmax()]
    above = subset[subset["value"] > 0]["date"].max()
    return {
        "region": region,
        "product": product,
        "timing": {
            "highest_week": top["date"].strftime("%Y-%m-%d"),
            "highest_week_value": float(top["value"]),
            "last_week_above_zero": above.strftime("%Y-%m-%d"),
            "weeks_at_zero_since_then": int((subset["date"] > above).sum()),
        },
        "weeks_compared": len(recent),
        "average_before": round(float(earlier["value"].mean()), 2),
        "average_now": round(float(recent["value"].mean()), 2),
        "price_before": price(earlier),
        "price_now": price(recent),
        **change,
        "got_worse": worse(change["change"], m),
        "weeks_missing": max(0, (df["date"].max() - subset["date"].min()).days // 7 + 1 - len(subset)),
        "weekly_series": [
            {"date": d.strftime("%Y-%m-%d"), "value": float(v), "count": float(n) if priced else None}
            for d, v, n in zip(subset["date"], subset["value"], subset["count"])
        ],
        "comparisons": comparisons[:3],
    }
