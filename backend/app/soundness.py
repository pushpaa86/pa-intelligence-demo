"""Is the data good enough to act on? Dhara looks for the faults that most often mislead people.
She points at them and never corrects a figure herself."""

import difflib
import re
from datetime import date

import pandas as pd

from app.data_pipeline import WINDOW_WEEKS, _unnamed, clean, load_records
from app.sectors import show

OLD_DAYS = 21
SPIKE = 4  # times the usual week


def _same_name(a: str, b: str) -> bool:
    x, y = (re.sub(r"[^a-z0-9]", "", s.lower()) for s in (a, b))
    if x == y:
        return True
    if re.findall(r"\d+", a) != re.findall(r"\d+", b) or min(len(x), len(y)) < 6:
        return False
    one, two = a.lower().split(), b.lower().split()
    left, right = " ".join(w for w in one if w not in two), " ".join(w for w in two if w not in one)
    # "clock green" and "clock red" share most letters but are different things
    return min(len(left), len(right)) >= 4 and difflib.SequenceMatcher(None, left, right).ratio() >= 0.85


def _alike(names: set[str]) -> list[tuple[str, str]]:
    names = sorted(names)[:200]
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if _same_name(a, b)]


def _week(d) -> str:
    return f"{d.day} {d:%B %Y}"


def look(m: dict, sample: bool = False, today: date | None = None, leave_out: dict | None = None) -> dict:
    """`leave_out` names items the team already ignores, such as our own test visits."""
    df = clean(load_records(m["key"]))
    df = df if df.empty else df[~df["product"].isin(leave_out or {})]
    if df.empty:
        return {"checks": [], "summary": "There are no figures to check.", "level": "low"}
    checks = []

    def add(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})
    weeks = sorted(df["date"].unique())
    n = len(weeks)
    add("Enough history", "pass" if n >= WINDOW_WEEKS else "warn",
        f"{n} weeks. " + ("Enough to compare and to test forecasts." if n >= WINDOW_WEEKS else
                          "Enough to compare, but forecasts need 12 weeks or more to be trusted." if n >= 8 else "Too few to be sure of a change. Aim for 8 weeks, then 12."))
    empty = [w for w in pd.date_range(weeks[0], weeks[-1], freq="7D") if w not in set(weeks)]
    recent = df[df["date"] > df["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
    have, first = set(zip(recent["region"], recent["product"], recent["date"])), recent.groupby(["region", "product"])["date"].min()
    holes = sum(w > f and (*k, w) not in have for k, f in first.items() for w in recent["date"].unique())
    missing = []
    if empty:
        missing.append(f"{len(empty)} {'week has' if len(empty) == 1 else 'weeks have'} no figures at all, from {_week(empty[0])}.")
    if holes:
        missing.append(f"{holes} weekly {'figure is' if holes == 1 else 'figures are'} missing for single items.")
    add("No missing weeks", "warn" if missing else "pass", " ".join(missing) or "Every week is there.")
    bad = recent[_unnamed(recent)]
    share = bad["value"].sum() / recent["value"].sum() * 100 if recent["value"].sum() > 0 else 0
    add("Everything has a name and place", "warn" if share > 0 else "pass",
        f"{'Under 1' if share < 1 else round(share)}% of {m['name'].lower()} has no name or place recorded." if share > 0 else "Nothing is filed under unknown.")
    alike = _alike(set(df["product"])) + _alike(set(df["region"]))
    add("No doubled names", "warn" if alike else "pass",
        "These may be the same thing spelled twice: " + "; ".join(f"{a} and {b}" for a, b in alike[:3]) + "." if alike else "No two names look like the same thing.")
    odd = []
    for (region, product), g in recent.groupby(["region", "product"]):
        usual = g["value"].median()
        if len(g) < 5 or usual <= 0:
            continue
        top = g.loc[g["value"].idxmax()]
        if top["value"] > SPIKE * usual and top["value"] > 0.1 * recent["value"].sum() / recent["date"].nunique():
            odd.append((top["value"] / usual, product if region == "All" else f"{product}, {region}", top))
    odd.sort(key=lambda x: -x[0])
    add("No strange jumps", "warn" if odd else "pass",
        "Please check: " + "; ".join(f"{name} was {show(t['value'], m)} in the week of {_week(t['date'])}, {times:.0f} times its usual week" for times, name, t in odd[:3]) + "."
        if odd else "No single week is more than 4 times an item's usual week.")
    minus = int((df["value"] < 0).sum())
    add("No figures below zero", "warn" if minus else "pass",
        f"{minus} weekly {'figure is' if minus == 1 else 'figures are'} below zero. These may be refunds." if minus else "None are below zero.")
    if not sample:
        age = ((today or date.today()) - weeks[-1].date()).days - 6
        add("Up to date", "warn" if age > OLD_DAYS else "pass", f"The latest week ended {max(age, 0)} days ago." + (" Please add newer figures." if age > OLD_DAYS else ""))
    faults = sum(c["status"] == "warn" for c in checks)
    level = "high" if faults == 0 else "medium" if faults <= 2 else "low"
    words = {"high": "This data looks good enough to act on.", "medium": "Usable, with care.", "low": "Please improve this data before a big decision."}[level]
    return {"checks": checks, "level": level, "summary": words + (f" {faults} of {len(checks)} checks {'needs' if faults == 1 else 'need'} a look." if faults else f" All {len(checks)} checks passed.")}
