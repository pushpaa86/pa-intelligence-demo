"""Sector researcher: is it only this business, or everyone? Compares the business with
free official figures from the Office for National Statistics (ONS)."""

import re
from datetime import date, timedelta

from app import web
from app.places import country_name, locate

ONS = "https://www.ons.gov.uk"
SERIES = {
    "retail": ("shop sales in Great Britain", "/businessindustryandtrade/retailindustry/timeseries/j5ek/drsi"),
    "transport": ("UK transport and storage", "/economy/economicoutputandproductivity/output/timeseries/s2kz/ios1"),
    "health": ("UK health and social care", "/economy/grossdomesticproductgdp/timeseries/ecys/mgdp"),
    "food": ("UK hotels, cafes and restaurants", "/economy/grossdomesticproductgdp/timeseries/ecyh/mgdp"),
    "general": ("the whole UK economy", "/economy/grossdomesticproductgdp/timeseries/ecy2/mgdp"),
}
_FOOD = re.compile(r"\b(hotels?|rooms?|restaurants?|cafes?|coffee|takeaway|tables?|covers|menu)\b", re.I)
_MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def _middle(weeks: list[dict]) -> tuple[int, int]:
    first, last = (date.fromisoformat(weeks[i]["date"]) for i in (0, -1))
    day = first + (last + timedelta(days=6) - first) / 2
    return day.year, day.month


def _before(month: tuple) -> tuple:
    return (month[0] - 1, 12) if month[1] == 1 else (month[0], month[1] - 1)


def _name(month: tuple) -> str:
    return f"{date(month[0], month[1], 1):%B %Y}"


def research(d: dict, sector: str, m: dict, words: str = "") -> dict:
    """`d` is what the Data agent found: the change, and the weekly figures behind it."""
    place = locate(d["region"], d["product"])
    base = {"mode": "Built-in rules (no AI)", "sources": [], "notes": []}
    if place["country"] != "GB":
        return {**base, "summary": f"I only have official UK figures so far, so I cannot compare {country_name(place['country'])}."}
    key = "food" if _FOOD.search(f"{words} {d['product']}") else sector if sector in SERIES else "general"
    what, path = SERIES[key]
    try:
        body = web.get_json(f"{ONS}{path}/data")
        index = {(int(x["year"]), _MONTHS.index(x["date"].split()[1][:3].upper()) + 1): float(x["value"])
                 for x in body["months"] if x["value"]}
    except (web.NoAnswer, KeyError, ValueError, IndexError):
        return {**base, "summary": "The ONS website did not answer, so I have nothing to compare with. Please try again later."}

    n, series = d["weeks_compared"], d["weekly_series"]
    now, then = _middle(series[-n:]), _middle(series[-2 * n:-n])
    notes = ["ONS figures have normal seasonal ups and downs taken out. Yours do not."]
    same_time = now in index
    if not same_time:
        wanted, now = now, max(index)
        notes.append(f"The ONS has not published {_name(wanted)} yet, so I used the latest month it has.")
    if then >= now or then not in index:
        then = _before(now)
    if then not in index:
        return {**base, "summary": "The ONS has no figures for these months."}
    change = round((index[now] / index[then] - 1) * 100, 1)
    year = (now[0] - 1, now[1])
    yearly = round((index[now] / index[year] - 1) * 100, 1) if year in index else None
    mine = d["pct_change"]
    flat = abs(change) < 1.5
    moved = "stayed about the same" if flat else f"{'rose' if change > 0 else 'fell'} {abs(change)}%"
    summary = f"Between {_name(then)} and {_name(now)}, {what} {moved}."
    if m["good"] == "up" and m["how"] == "sum":
        yours = f"{m['name']} here changed {mine:+}%"
        if not same_time:
            verdict = f"{yours}, but the official figures for those weeks are not out yet, so I cannot say if it is only you. Check again next month."
        elif abs(mine) < 5:
            verdict = f"{yours}, so there is no big difference to explain."
        elif flat:
            verdict = f"{yours}, so the reason is probably in this business, not the sector."
        elif (mine > 0) != (change > 0):
            verdict = f"{yours}, the opposite way, so the reason is probably in this business."
        elif abs(change) >= abs(mine) / 2:
            verdict = f"{yours}, so the whole sector may explain much of it."
        else:
            verdict = f"{yours}, much more than the sector, so only a small part may come from the sector."
        summary += " " + verdict
    else:
        notes.append(f"There is no official figure like {m['name'].lower()}, so this is only background.")
    if place["assumed"]:
        notes.append("The figures do not name a country, so I used UK figures.")
    return {**base, "summary": summary, "sector_change": change, "sector_change_year": yearly, "your_change": mine,
            "notes": notes, "sources": [{"name": f"ONS: {body.get('description', {}).get('title') or what}", "url": ONS + path}]}
