"""Senior data analyst agent: puts the team's finished work into one page that is quick to
understand: four main numbers, two charts with one plain sentence each, and what to do next.
Plain rules, for any sector. She adds no figures of her own beyond simple totals, and
Satya works every one of them out again before the page is released."""

import pandas as pd

from app.agents.manager import label
from app.data_pipeline import FEW, PERIOD_WEEKS, WINDOW_WEEKS, combo_change
from app.sectors import each_week, show, worse

MOVES = 8


def _pct(before: float, now: float) -> float | None:
    return round((now - before) / before * 100, 1) if before > 0 else None


def _combine(g: pd.DataFrame, m: dict) -> float:
    """Totals are added up. Averages, such as waiting time, are weighted by the number of
    appointments when the file has it, so a tiny clinic does not count as much as a big one."""
    if m["how"] == "sum":
        return float(g["value"].sum())
    n = g["count"].fillna(0)
    return float((g["value"] * n).sum() / n.sum()) if m.get("counted") and n.sum() > 0 else float(g["value"].mean())


def _gaps(rows: pd.DataFrame, weeks: list) -> int:
    """Weekly figures missing from the weeks compared, for items that had already started."""
    have = set(zip(rows["product"], rows["region"], rows["date"]))
    first = rows.groupby(["product", "region"])["date"].min()
    return sum(w > f and (p, r, w) not in have for (p, r), f in first.items() for w in weeks)


def _moved(name: str, pct: float | None) -> str:
    if pct is None:
        return f"{name} cannot be compared, because the weeks before had none"
    if abs(pct) < 1:
        return f"{name} stayed about the same"
    return f"{name} went {'up' if pct > 0 else 'down'} {abs(pct)}%"


def _tone(change: float, m: dict, pct: float | None = None) -> str:
    if not change or (pct is not None and abs(pct) < 1):
        return "same"
    return "worse" if worse(change, m) else "better"


def _one(counted: str) -> str:
    """'number of trips' is counted one 'trip' at a time."""
    word = counted.removeprefix("number of ").removeprefix("completed ")
    return "item" if word in ("quantity", "qty", "lineitem quantity") else word.removesuffix("s")


def totals(rows: pd.DataFrame, m: dict, every_week: bool = False) -> dict:
    """The whole business: each week, and the latest weeks against the ones before.
    `every_week` keeps the whole history, for testing the forecast."""
    if not every_week:
        rows = rows[rows["date"] > rows["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
    weeks = sorted(rows["date"].unique())
    n = min(PERIOD_WEEKS, len(weeks) // 2)
    now, before = rows[rows["date"].isin(weeks[-n:])], rows[rows["date"].isin(weeks[-2 * n:-n])]
    out = {"weeks": n, "from": weeks[0].strftime("%Y-%m-%d"), "to": weeks[-1].strftime("%Y-%m-%d"),
           "series": [{"date": w.strftime("%Y-%m-%d"), "value": round(_combine(g, m), 2)} for w, g in rows.groupby("date")],
           "now": round(_combine(now, m), 6), "before": round(_combine(before, m), 6),
           "gaps": _gaps(rows, weeks[-2 * n:])}
    if m.get("counted") and m["unit"] == "£":
        c0, c1 = float(before["count"].sum()), float(now["count"].sum())
        out |= {"count_before": c0, "count_now": c1}
        if c0 > 0 and c1 > 0:
            out |= {"each_before": round(out["before"] / c0, 6), "each_now": round(out["now"] / c1, 6)}
    return out


def moves(table: pd.DataFrame, m: dict) -> tuple[list[dict], int]:
    """What went up or down, biggest first. Very small numbers are counted, not drawn."""
    found, small = [], 0
    for (region, product), g in table.groupby(["region", "product"]):
        c = combo_change(g, m)
        if c is None or c["small_numbers"]:
            small += 1
        else:
            found.append({"region": region, "product": product, "name": label(product, region), "change": c["change"],
                          "pct": c["pct_change"], "tone": _tone(c["change"], m), "status": c["status"]})
    return sorted(found, key=lambda x: -abs(x["change"])), small


def _shown(found: list[dict]) -> list[dict]:
    """The biggest changes, good and bad side by side, so that neither can hide the other."""
    good = [f for f in found if f["tone"] == "better"]
    bad = [f for f in found if f["tone"] != "better"]
    half = MOVES // 2
    keep = good[:max(half, MOVES - len(bad))] + bad[:max(half, MOVES - len(good))]
    return sorted(keep, key=lambda x: -abs(x["change"]))


def _tiny(t: dict, m: dict) -> bool:
    """From 9 visits to 32 is +256%, which sounds like a boom and is not one."""
    return m["unit"] != "£" and m["how"] == "sum" and min(t["before"], t["now"]) < FEW


def _tiles(t: dict, found: list, forecast: dict, m: dict) -> list[dict]:
    span = f"Latest {t['weeks']} weeks" if t["weeks"] > 1 else "Latest week"
    def tile(key, name, value, change=None, tone="same", note=span):
        return {"key": key, "label": name, "value": value, "change": change, "tone": tone, "note": note}
    pct = None if _tiny(t, m) else _pct(t["before"], t["now"])
    out = [tile("total", m["name"] if m["how"] == "sum" else f"{m['name']}, on average", show(t["now"], m), pct, _tone(t["now"] - t["before"], m, pct))]
    if "count_now" in t:
        word = m["counted"][:1].upper() + m["counted"][1:]
        moved = _pct(t["count_before"], t["count_now"])
        out.append(tile("count", word, f"{t['count_now']:,.0f}", moved, _tone(t["count_now"] - t["count_before"], {"good": "up"}, moved)))
    if "each_now" in t:  # a dearer or cheaper sale is neither good nor bad on its own
        out.append(tile("each", f"Average per {_one(m['counted'])}", f"£{t['each_now']:,.2f}", _pct(t["each_before"], t["each_now"])))
    for key, name, states in (("better", "Getting better", {"better"}), ("worse", "Getting worse", {"urgent", "watch"})):
        if len(out) < 3:
            out.append(tile(key, name, f"{sum(f['status'] in states for f in found)} of {len(found)}" if found else "Not known",
                            note="Moved 5% or more" if found else "Numbers too small to compare"))
    guess = forecast.get("forecast")
    out.append(tile("forecast", "Next week, forecast", show(guess, m) if guess is not None else "Too little data",
                    note=f"{forecast['confidence']} confidence".capitalize() if guess is not None else forecast.get("reason", "")))
    return out


def _headline(t: dict, m: dict) -> str:
    pct = _pct(t["before"], t["now"])
    span = f"{t['weeks']} weeks" if t["weeks"] > 1 else "week"
    if _tiny(t, m):
        return (f"{m['name']}: {show(t['now'], m)} in the latest {span}, against {show(t['before'], m)} in the {span} before. "
                "These numbers are small and can jump by chance, so no percentage is given.")
    text = f"{_moved(m['name'], pct)}: {show(t['now'], m)} in the latest {span}, against {show(t['before'], m)} in the {span} before."
    return text + (" Here a rise is bad news." if m["good"] == "down" and (pct or 0) >= 1 else "")


def _price(t: dict, m: dict) -> str:
    if "each_now" not in t:
        return ""
    c, p = _pct(t["count_before"], t["count_now"]), _pct(t["each_before"], t["each_now"])
    word = m["counted"][:1].upper() + m["counted"][1:]
    link = ", but" if c * p < 0 and min(abs(c), abs(p)) >= 1 else ", and"
    return f" {_moved(word, c)}{link} {_moved(f"the average per {_one(m['counted'])}", p)}, from £{t['each_before']:,.2f} to £{t['each_now']:,.2f}."


def _weekly_note(t: dict, m: dict) -> str:
    top, low = max(t["series"], key=lambda w: w["value"]), min(t["series"], key=lambda w: w["value"])
    if top["value"] == low["value"]:
        return f"Every week was the same, at {show(top['value'], m)}."
    note = f"The highest week was {top['date']} ({show(top['value'], m)}) and the lowest was {low['date']} ({show(low['value'], m)})."
    if t["gaps"]:
        note += f" {t['gaps']} weekly {'figure is' if t['gaps'] == 1 else 'figures are'} missing, so some weeks may be wrong."
    return note


def _moves_note(found: list, small: int, m: dict) -> str:
    good, bad = (next((f for f in found if f["tone"] == tone), None) for tone in ("better", "worse"))
    def say(f, word):
        side = "less" if f["change"] < 0 else "more"
        return f"Biggest {word}: {f['name']}, {show(abs(f['change']), m)}{each_week(m)} {side} ({f['pct']:+}%)."
    parts = [say(f, w) for f, w in ((good, "improvement"), (bad, "setback")) if f]
    if len(found) > MOVES:
        parts.append(f"{MOVES} of {len(found)} are shown: the biggest changes, good and bad.")
    if small:
        parts.append(f"{small} had too little to compare, so {'it is' if small == 1 else 'they are'} not shown.")
    return " ".join(parts) or "Nothing moved."


def _sure(confidence: str, t: dict, forecast: dict) -> dict:
    why = {"low": "Treat this as a first look, not proof.", "medium": "Good enough to act on in small steps.",
           "high": "The figures are steady and well tested."}[confidence]
    if forecast.get("average_miss_pct") is not None:
        why += f" When the forecast was tested on past weeks, it was out by {forecast['average_miss_pct']}% on average."
    if t["gaps"]:
        why += " Some weekly figures are missing."
    return {"level": confidence, "text": why}


def write(rows: pd.DataFrame, table: pd.DataFrame, m: dict, forecast: dict, finding: dict | None, also: list[str]) -> dict:
    """`rows` is every clean figure, `table` leaves out rows with no name or place.
    `finding` is the team's checked work on one item, if there was one."""
    t = totals(rows, m)
    found, small = moves(table, m)
    levels = [forecast["confidence"]] + ([finding["confidence"]] if finding else [])
    confidence = "low" if t["gaps"] or "low" in levels else "medium" if "medium" in levels else "high"
    return {
        "headline": _headline(t, m), "detail": _price(t, m).strip(), "totals": t, "tiles": _tiles(t, found, forecast, m),
        "forecast": {k: forecast.get(k) for k in ("forecast", "confidence", "average_miss_pct")},
        "weekly_note": _weekly_note(t, m), "moves": _shown(found), "compared": len(found), "too_small": small, "moves_note": _moves_note(found, small, m),
        "worth": {k: finding[k] for k in ("region", "product", "worth", "gain")} if finding and finding.get("gain") else None,
        "about": finding["name"] if finding else None,
        "why": (finding["why"] if finding else "The team did not look into one item this time.") + " The figures show where and when, not the reason.",
        "next": [finding["next"] if finding else "Keep watching these figures each week.", *also],
        "sure": _sure(confidence, t, forecast),
        "mode": "Built-in rules (no AI). Every figure was worked out twice.",
    }
