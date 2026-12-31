"""What-if agent: shows what a change would do to the weekly figures. Arithmetic only.
She starts from the average of the latest weeks and never guesses how people would react:
where that matters, she says how much could be lost before the change stops paying."""

import pandas as pd

from app.agents.manager import label
from app.data_pipeline import PERIOD_WEEKS, WINDOW_WEEKS, combo_change
from app.sectors import each_week, show, worse

LIMIT = 90  # percent, either way


def _latest(rows: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """The latest weeks, the same ones the rest of the team compares."""
    rows = rows[rows["date"] > rows["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
    weeks = sorted(rows["date"].unique())
    n = min(PERIOD_WEEKS, max(1, len(weeks) // 2))
    return rows[rows["date"].isin(weeks[-n:])], n


def _average(g: pd.DataFrame, m: dict, weeks: int) -> float:
    if m["how"] == "sum":
        return float(g["value"].sum()) / weeks
    n = g["count"].fillna(0)
    return float((g["value"] * n).sum() / n.sum()) if m.get("counted") and n.sum() > 0 else float(g["value"].mean())


def _priced(m: dict) -> bool:
    return m["unit"] == "£" and bool(m.get("counted"))


def _word(m: dict) -> str:
    return m["counted"] if _priced(m) else m["name"].lower()


def suggest(pick: dict | None, m: dict) -> dict | None:
    """The question worth asking first: what is it worth to put the problem right?"""
    if not pick or not worse(pick["change"], m) or abs(pick["pct_change"]) < 5:
        return None
    name = label(pick["product"], pick["region"])
    side = "more" if pick["change"] < 0 else "less"
    return {"region": pick["region"], "product": pick["product"], "gain": round(abs(pick["change"]), 2),
            "text": f"If {name} went back to its earlier level, that would be {show(abs(pick['change']), m)}{each_week(m)} {side}."}


def what_if(rows: pd.DataFrame, m: dict, region: str | None, product: str | None, amount: float, price: float = 0) -> dict:
    """`amount` and `price` are changes in percent, for one item or, with none given, for everything."""
    now, weeks = _latest(rows)
    now = now.assign(value=now["value"].astype(float))
    chosen = now if product is None else now[(now["product"] == product) & (now["region"] == region)]
    if chosen.empty:
        raise ValueError("There are no recent figures for this one.")
    price = price if _priced(m) else 0
    factor = (1 + amount / 100) * (1 + price / 100)
    changed = now.assign(value=now["value"].where(~now.index.isin(chosen.index), now["value"] * factor))
    a, b = _average(chosen, m, weeks), _average(changed.loc[chosen.index], m, weeks)
    whole_a, whole_b = _average(now, m, weeks), _average(changed, m, weeks)
    name = "Everything" if product is None else label(product, region)
    steps = [f"{_word(m)} {amount:+g}%"] if amount else []
    steps += [f"average price {price:+g}%"] if price else []
    diff = round(b - a, 6)
    if not steps:
        text = f"{name} is at {show(a, m)}{each_week(m)} now. Move a slider to try a change."
    else:
        good = "the same" if abs(diff) < 0.005 else "worse" if worse(diff, m) else "better"
        text = (f"{name}, with {' and '.join(steps)}: {show(a, m)} would become {show(b, m)}{each_week(m)}. "
                + ("That is the same." if good == "the same" else f"That is {show(abs(diff), m)} {'more' if diff > 0 else 'less'}, which is {good}."))
    balance = None
    if price > 0:
        lose = (1 - 1 / (1 + price / 100)) * 100
        balance = f"If the price goes up {price:g}%, you could lose up to {lose:.1f}% of {m['counted']} before you take less money than now."
    elif price < 0:
        need = (1 / (1 + price / 100) - 1) * 100
        balance = f"If the price goes down {-price:g}%, you would need {need:.1f}% more {m['counted']} just to take the same money as now."
    return {"name": name, "text": text, "balance": balance, "now": round(a, 2), "then": round(b, 2), "whole_now": round(whole_a, 2),
            "whole_then": round(whole_b, 2), "weeks": weeks, "has_price": _priced(m), "word": _word(m),
            "warning": "This is arithmetic, not a forecast. It cannot know how customers would react.",
            "confidence": None, "mode": "Built-in rules (no AI)"}


def biggest_problem(table: pd.DataFrame, m: dict, region: str, product: str) -> dict | None:
    c = combo_change(table[(table["region"] == region) & (table["product"] == product)], m)
    return suggest({"region": region, "product": product, **c}, m) if c and not c["small_numbers"] else None
