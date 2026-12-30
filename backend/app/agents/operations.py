"""Operations agent: finds the service and area with the most cancelled or late trips,
suggests one thing to check this week, and later sees whether it improved.

Plain rules. He never contacts anyone, never changes a booking, and never blames a
person: the figures show where and when, not who."""

from app.actions import next_action

ENOUGH_TRIPS = 30  # fewer than this in four weeks and a rate says little
LIMIT = {"cancelled": 0.05, "late": 0.10}  # the share of trips from which it deserves a look
WORD = {"cancelled": "cancelled trips", "late": "late pickups"}

IDEAS = {
    "cancelled": ["Read the reason for every cancelled trip on {where} last week and count the most common one.",
                  "Compare the day and time of cancelled trips on {where} with how many drivers were on shift."],
    "late": ["List last week's late pickups on {where} with the day and time, and look for one pattern.",
             "Check whether the busiest hour on {where} leaves enough travel time between jobs."],
    "record": ["Next week, note every cancelled trip and every pickup more than 10 minutes late, with the reason.",
               "Ask the office which day felt hardest last week, and count that day's cancelled and late trips."],
    "busy": ["Check that enough drivers are free for a week as busy as your busiest one: {peak:.0f} trips on {where}.",
             "Look at which days made the busiest week on {where} busy, and plan the shifts for them first."],
}
TITLE = {"cancelled": "Bring cancellations down", "late": "Bring late pickups down",
         "record": "Start recording what goes wrong", "busy": "Be ready for the busiest weeks"}


def _percent(part, whole) -> str:
    return "not recorded" if part is None else f"{part / whole * 100:.1f}%" if whole else "0.0%"


def plan(rows: list[dict], measures: set[str], tried: list[dict]) -> dict:
    dates = sorted({r["date"] for r in rows})
    recent = set(dates[-4:])
    n = len(recent)
    spots = {}
    for r in rows:
        s = spots.setdefault((r["product"], r["region"]), {"weeks": {}, "trips": 0, "cancelled": None, "late": None})
        if r["measure"] == "trips":
            s["weeks"][r["date"]] = r["value"]
        if r["date"] in recent and r["measure"] in ("trips", "cancelled", "late"):
            s[r["measure"]] = (s[r["measure"]] or 0) + r["value"]

    table, found = [], []
    for (product, region), s in sorted(spots.items(), key=lambda x: -x[1]["trips"]):
        name = product if region == "All" else f"{product}, {region}"
        booked = s["trips"] + (s["cancelled"] or 0)
        table.append([name, f"{s['trips'] / n:.0f}", _percent(s["cancelled"], booked), _percent(s["late"], s["trips"])])
        for k, whole in (("cancelled", booked), ("late", s["trips"])):
            if s[k] is not None and s["trips"] >= ENOUGH_TRIPS and s[k] / whole >= LIMIT[k]:
                found.append((s[k] / whole / LIMIT[k], k, product, region, name, s[k] / n, s[k] / whole))

    if found:
        _, focus, product, region, where, weekly, rate = max(found)
        target = float(int(weekly * 0.75))
        why = (f"On {where}, {rate * 100:.1f}% of trips were {'cancelled' if focus == 'cancelled' else 'picked up late'} "
               f"in the latest {n} weeks: about {weekly:.0f} a week.")
        goal = {"measure": focus, "target": target, "aim": f"No more than {target:.0f} {WORD[focus]} in one week on {where}"}
    else:
        (product, region), top = max(spots.items(), key=lambda x: x[1]["trips"])
        where = product if region == "All" else f"{product}, {region}"
        low, peak = min(top["weeks"].values()), max(top["weeks"].values())
        focus = "busy" if measures & {"cancelled", "late"} else "record"
        why = f"{where} moved between {low:.0f} and {peak:.0f} trips a week. "
        why += "Cancelled and late trips are low." if focus == "busy" else \
            "Cancelled and late trips are not in the file, so I cannot see whether busy weeks cause problems."
        goal = {"measure": "", "target": 0.0, "aim": "You tell me what you found"}
    peak = max(spots[(product, region)]["weeks"].values(), default=0)
    ideas = [a.format(where=where, peak=peak) for a in IDEAS[focus]]
    return {
        "table": {"head": [f"Latest {n} weeks", "Trips a week", "Cancelled", "Late"], "rows": table},
        "warnings": [f"Only {len(dates)} weeks of figures, so treat this as a first look. Twelve weeks or more is better."]
        if len(dates) < 8 else [],
        "suggestion": {"focus": focus, "title": TITLE[focus], "why": why, "action": next_action(ideas, focus, tried),
                       "product": product, "region": region, "better": "down", **goal},
        "mode": "Built-in rules (no AI)",
    }
