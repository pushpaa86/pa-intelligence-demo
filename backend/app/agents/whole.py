"""Netra's joined report: one business seen from every side at once.

Customers move through five steps: they see you, they come, they choose, they buy, they are happy.
She compares the same four weeks with the four before on each step, and looks for the first step that went wrong.
Plain rules. Things that changed together are never called cause and effect."""

import re
from datetime import date, timedelta

import pandas as pd

from app.data_pipeline import PERIOD_WEEKS, combo_change
from app.sectors import each_week, show

STEPS = [("seen", "People see you"), ("come", "They come"), ("choose", "They choose"), ("buy", "They buy"), ("happy", "They are happy")]
STEP = {"visits": "come", "baskets": "choose", "checkouts": "choose", "enquiries": "come", "viewings": "choose", "quotes": "choose"}
CHECK = {"seen": "Look at which posts you stopped making, and post the kind that worked before.", "come": "Look at where visitors used to come from, and what changed there.",
         "choose": "Open your own website on a phone. Check prices, photos and the delivery price.", "buy": "Try to buy something yourself, all the way to the end."}


def step(m: dict) -> str:
    return "happy" if m["good"] == "down" else STEP.get(m["key"], "buy")


def compare(signals: list[dict], main: str | None) -> dict:
    """Each signal: id, step, source, m (the measure) and weeks {Monday: value}. All are judged on the same weeks: the latest the main figure has."""
    lead = next((s for s in signals if s["id"] == main), None)
    ready = [s for s in signals if s["weeks"]]
    if lead is None or not lead["weeks"]:
        lead = max(ready, key=lambda s: max(s["weeks"]), default=None)
    if lead is None:
        return {"end": None, "rows": []}
    end, span = max(lead["weeks"]), [max(lead["weeks"]) - timedelta(weeks=i) for i in range(2 * PERIOD_WEEKS)][::-1]
    rows = []
    for s in signals:
        row = {"id": s["id"], "step": s["step"], "source": s["source"], "name": s["m"]["name"], "main": s["id"] == main, "good": s["m"]["good"]}
        have = [s["weeks"].get(w) for w in span]
        if any(v is None for v in have):
            rows.append({**row, "state": "missing", "text": "No figures for these weeks."})
            continue
        before, now = sum(have[:PERIOD_WEEKS]) / PERIOD_WEEKS, sum(have[PERIOD_WEEKS:]) / PERIOD_WEEKS
        change = combo_change(pd.DataFrame({"date": pd.to_datetime(span), "value": have}), {**s["m"], "good": "down"})  # "down" keeps weeks of zero in
        row |= {"before": before, "now": now, "text": f"{show(now, s['m'])}{each_week(s['m'])}. Before: {show(before, s['m'])}."}
        if change is None or change["small_numbers"]:
            rows.append({**row, "state": "few", "pct": None})
            continue
        pct = change["pct_change"]
        good = pct if s["m"]["good"] == "up" else -pct
        rows.append({**row, "pct": pct, "state": "better" if good >= 5 else "worse" if good <= -5 else "steady"})
    return {"end": end, "rows": rows}


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _moved(rows: list[dict]) -> str:
    return _list([f"{r['name'].lower()} {'up' if r['pct'] > 0 else 'down'} {abs(r['pct']):g}%" for r in rows])


def report(signals: list[dict], main: str | None, check: str = "") -> dict:
    out = compare(signals, main)
    rows, end = out["rows"], out["end"]
    at = lambda *steps: [r for r in rows if r["step"] in steps and r["state"] in ("better", "worse", "steady")]
    bad = lambda *steps: [r for r in at(*steps) if r["state"] == "worse"]
    lead = next((r for r in rows if r["main"]), None)
    came, happy = at("seen", "come"), bad("happy")
    why = ""
    if end is None:
        headline, action = "There is nothing to join yet.", "Connect an account or add a file first."
    elif lead is None or lead["state"] in ("few", "missing"):
        early = bad("seen", "come", "choose")
        name = lead["name"] if lead else "The main figure"
        headline = f"{name}: too few to judge yet."
        why = f"Before that, {_moved(early)}." if early else "Nothing we can judge got clearly worse." if at("seen", "come", "choose", "happy") else ""
        action = CHECK[early[0]["step"]] if early else "Bring more people first, then the numbers can be compared."
    elif lead["state"] == "worse":
        headline = f"{lead['name']} went {'up' if lead['pct'] > 0 else 'down'} {abs(lead['pct']):g}%."
        fewer, chose = bad("come") or bad("seen"), bad("choose")
        if lead["step"] != "buy":
            action = f"Check {check}." if check else CHECK.get(lead["step"], "Look at the latest problems first.")
        elif fewer:
            why, action = f"Fewer people reached you in the same weeks: {_moved(fewer)}.", CHECK[fewer[0]["step"]]
        elif at("come") and chose:
            why, action = f"As many people came, but fewer went on to buy: {_moved(chose)}.", CHECK["choose"]
        elif at("come"):
            why, action = "As many people came, but fewer bought.", f"Check {check}." if check else CHECK["buy"]
        else:
            why, action = "We cannot see yet whether fewer people came, or the same number came and bought less.", f"Check {check}." if check else CHECK["buy"]
        others = [r for r in happy if not r["main"]]
        if others:
            why += f" Problems rose in the same weeks: {_moved(others)}."
            action = f"Look at the {others[0]['name'].lower()} first. Then: {action[0].lower()}{action[1:]}"
    else:
        headline = f"{lead['name']} went {'up' if lead['pct'] > 0 else 'down'} {abs(lead['pct']):g}%." if lead["state"] == "better" else f"{lead['name']} stayed about the same."
        warn, grew = [r for r in bad("seen", "come", "choose", "happy") if not r["main"]], [r for r in came if r["state"] == "better"]
        if warn:
            why = f"But watch this: {_moved(warn)}. {lead['name']} may follow later."
            action = CHECK.get(warn[0]["step"], f"Look at the {warn[0]['name'].lower()} first.")
        else:
            why = f"More people reached you in the same weeks: {_moved(grew)}." if grew else "Nothing else we can see got clearly worse."
            action = "Keep doing what you did in these weeks, and write down what it was."
    text = " ".join((headline, why, action))
    known = {f"{abs(r['pct']):g}" for r in rows if r.get("pct") is not None}
    lost = [n for n in re.findall(r"\d[\d.]*(?=%)", text) if n not in known]
    return {"headline": headline, "why": why.strip(), "action": action, "end": end.isoformat() if end else None, "start": (end - timedelta(weeks=PERIOD_WEEKS - 1)).isoformat() if end else None,
            "checked": not lost, "sources": len({r["source"] for r in rows if r["state"] != "missing"}),
            "steps": [{"key": k, "name": n, "rows": [{x: r.get(x) for x in ("name", "source", "state", "pct", "text", "main")} for r in rows if r["step"] == k]} for k, n in STEPS],
            "note": "These changes happened in the same weeks. That does not prove one caused the other."}
