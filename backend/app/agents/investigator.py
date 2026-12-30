"""Investigator agent: where and when did the change happen?

With an AI key set, a language model writes the explanation from the numbers it is
given. Without a key, or for private data, it uses the plain rules below, and says so
in `mode`.
"""

import json

from app.agents.llm import ask_json, with_backup
from app.sectors import RETAIL_SALES, each_week, show

_SYSTEM = """You are a careful analyst. Explain a change in one weekly figure using ONLY
the data supplied. Never invent figures, events or competitors. The data can show where
and when the change happened; it cannot prove the underlying cause, so say what is unknown.
`words` says what this organisation calls things: `measure` is the figure being watched,
`unit` is its unit, `item` is what `product` holds and `place` is what `region` holds.
`higher_is` says whether a higher figure is good or bad news: if it is bad, make clear that
a rise is a problem. Write 3 or 4 short sentences in plain English for a busy manager.
Start with the average before and now. If the unit is £, write amounts with a £ sign to
the nearest pound (unit prices to the penny); otherwise write the number, then the unit,
using one decimal place only if the number has one. Write changes with a % sign to one
decimal place, and dates like 24 October. Never mention field names, JSON or status labels.
For when things happened, use only the dates and counts in `timing` and `weeks_compared`:
never count weeks yourself, and never write early, mid or late before a month. Mention
missing weeks only if weeks_missing is above 0. If small_numbers is true, say the numbers
are too small to be sure. Respond as JSON with keys: explanation (string), confidence
(low/medium/high), assumptions (list of strings)."""


def _where(x: dict) -> str:
    return x["product"] if x["region"] == "All" else f"{x['product']} ({x['region']})"


def _rules(d: dict, m: dict) -> dict:
    series, n = d["weekly_series"], d["weeks_compared"]
    span = f"{n} weeks" if n > 1 else "week"
    parts = [f"{_where(d)} averaged {show(d['average_now'], m)}{each_week(m)} in the latest {span}, against "
             f"{show(d['average_before'], m)} in the {span} before: a change of {d['pct_change']}%."]
    if m["good"] == "down" and d["pct_change"] > 0:
        parts.append("Here a higher figure is worse.")
    i = max(range(1, len(series)), key=lambda k: abs(series[k]["value"] - series[k - 1]["value"]))
    a, b = series[i - 1], series[i]
    parts.append(f"The biggest single move was in the week of {b['date']}: "
                 f"{show(a['value'], m)} to {show(b['value'], m)}.")
    if m["unit"] == "£" and m.get("counted"):
        p0, p1 = d["price_before"], d["price_now"]
        if not p0 or not p1 or p0 < 0 or p1 < 0:
            parts.append("The average price could not be worked out for these weeks.")
        elif abs(p1 / p0 - 1) < 0.02:
            parts.append(f"The average price stayed at about £{p1:,.2f}, so the change came from the number of "
                         f"{m['counted']}, not price.")
        else:
            parts.append(f"The average price moved from £{p0:,.2f} to £{p1:,.2f}, so the price changed too.")
    if d["small_numbers"]:
        parts.append("These numbers are small, so normal ups and downs can look like a trend.")
    for c in d["comparisons"]:
        parts.append(f"{_where(c)} changed {c['pct_change']}% on the same comparison.")
    return {
        "explanation": " ".join(parts),
        "confidence": "medium" if len(series) >= 5 and not d["small_numbers"] else "low",
        "assumptions": ["The figures alone show where and when, not the underlying cause."],
        "mode": "Built-in rules (no AI used)",
    }


def investigate(data: dict, untraced: list[str] | None = None, m: dict = RETAIL_SALES, private: bool = False) -> dict:
    """`untraced` lists figures the Checker rejected, when the work is sent back."""
    user = json.dumps(data)
    if untraced:
        user += ("\n\nYour last answer used figures that are not in this data: "
                 + ", ".join(untraced[:10]) + ". Rewrite it using only figures from the data.")
    return with_backup(lambda: ask_json(_SYSTEM, user, ["explanation", "confidence"]),
                       lambda: _rules(data, m), private)
