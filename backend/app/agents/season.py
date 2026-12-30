"""Season and events agent: what was on in the week the figures moved most, and what
is coming next week? Holidays come from a calendar kept in the app. Weather is looked
up only for towns it knows. It says "may be linked", because two things happening
in the same week does not prove that one caused the other."""

import json
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from app import web
from app.places import country_name, locate

_HOLIDAYS = json.loads((Path(__file__).parent.parent / "holidays.json").read_text(encoding="utf-8"))
WEATHER = "https://archive-api.open-meteo.com/v1/archive"


def _easter(y: int) -> date:
    a, b, c = y % 19, y // 100, y % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(y, f // 31, f % 31 + 1)


def _special_days(y: int, country: str | None) -> dict:
    """Days that change what people buy and where they go, though many are not holidays."""
    thanksgiving = date(y, 11, 1) + timedelta(days=(3 - date(y, 11, 1).weekday()) % 7 + 21)
    may = date(y, 5, 1)
    out = {date(y, 2, 14): "Valentine's Day", _easter(y): "Easter Sunday", date(y, 10, 31): "Halloween",
           thanksgiving + timedelta(days=1): "Black Friday", thanksgiving + timedelta(days=4): "Cyber Monday",
           date(y, 12, 24): "Christmas Eve", date(y, 12, 31): "New Year's Eve"}
    mothers = _easter(y) - timedelta(days=21) if country in ("GB", "IE") else may + timedelta(days=(6 - may.weekday()) % 7 + 7)
    out[mothers] = "Mother's Day"
    if country in ("GB", "IE", "IN", "US", "CA"):  # large communities celebrate it
        out |= {date.fromisoformat(d): "Diwali" for d, n in _HOLIDAYS["IN"].items() if d.startswith(str(y)) and "Diwali" in n}
    return out


def events(start: date, country: str | None) -> list[dict]:
    """Holidays and special days in the seven days from `start`."""
    out = []
    for i in range(7):
        day = start + timedelta(days=i)
        names = [n.strip() for n in _HOLIDAYS.get(country, {}).get(day.isoformat(), "").split(";") if n.strip()]
        extra = _special_days(day.year, country).get(day)
        if extra and not any(extra.lower() in n.lower() for n in names):
            names.append(extra)
        out += [{"date": day.isoformat(), "name": n} for n in names]
    return out


def _weather(place: dict, weeks: list[date], week: date) -> dict | None:
    """How that week compared with the usual week in the same weeks of figures."""
    data = web.get_json(f"{WEATHER}?latitude={place['lat']}&longitude={place['lon']}&start_date={weeks[0]}"
                        f"&end_date={weeks[-1] + timedelta(days=6)}&daily=precipitation_sum,temperature_2m_max&timezone=auto")["daily"]
    rain, warm = dict(zip(data["time"], data["precipitation_sum"])), dict(zip(data["time"], data["temperature_2m_max"]))

    def total(w):
        days = [(w + timedelta(days=i)).isoformat() for i in range(7)]
        r, t = [rain.get(d) for d in days], [warm.get(d) for d in days]
        return None if None in r or None in t else (sum(r), sum(t) / 7)

    mine, others = total(week), [x for w in weeks if w != week and (x := total(w))]
    if not mine or len(others) < 3:
        return None
    usual_rain, usual_warm = median(o[0] for o in others), median(o[1] for o in others)
    odd = []
    if mine[0] >= 20 and mine[0] >= 2 * usual_rain:
        odd.append("much wetter than usual")
    if abs(mine[1] - usual_warm) >= 5:
        odd.append("much warmer than usual" if mine[1] > usual_warm else "much colder than usual")
    return {"rain_mm": round(mine[0]), "usual_rain_mm": round(usual_rain), "day_temp": round(mine[1]),
            "usual_day_temp": round(usual_warm), "unusual": odd}


def _join(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def research(series: list[dict], region: str, product: str, today: date | None = None) -> dict:
    """`series` is one item's weekly figures, oldest first."""
    place = locate(region, product)
    weeks = [date.fromisoformat(w["date"]) for w in series]
    values = [w["value"] for w in series]
    i = max(range(1, len(values)), key=lambda k: abs(values[k] - values[k - 1]))
    week, coming = weeks[i], weeks[-1] + timedelta(days=7)
    where = country_name(place["country"])
    then, ahead = events(week, place["country"]), events(coming, place["country"])
    notes, sources = [], ["Holiday calendar kept in the app (open-source \"holidays\" package)"]
    weather = None
    if place["country"] is None:
        where = "these countries"
        notes.append("This group mixes several countries, so I checked only days known in many of them, not local holidays.")
    if place["assumed"]:
        notes.append("The figures do not name a country, so I used the UK calendar.")
    if place["town"]:
        if weeks[-1] + timedelta(days=6) > (today or date.today()) - timedelta(days=2):
            notes.append("Weather for the latest days is not published yet.")
        else:
            try:
                weather = _weather(place, weeks, week)
                sources.append("Weather: Open-Meteo.com, from Copernicus ERA5 data")
            except (web.NoAnswer, KeyError, TypeError):
                notes.append("The weather website did not answer, so I left weather out.")
    else:
        notes.append("I need a town to check the weather, so I left it out.")

    move = "rise" if values[i] > values[i - 1] else "fall"
    found = []
    if then:
        found.append(f"That week had {_join([e['name'] for e in then])} in {where}")
    if weather and weather["unusual"]:
        found.append(f"it was {_join(weather['unusual'])} in {place['town']}")
    if found:
        text = " and ".join(found)
        summary = f"The biggest {move} came in the week of {week}. {text[0].upper() + text[1:]}. It may be linked, but this does not prove it."
    else:
        checked = "holiday, festival or unusual weather" if weather else "holiday or festival"
        summary = f"The biggest {move} came in the week of {week}. I found no {checked} that week, so look for another reason first."
    plan = (f"The next week, from {coming}, has {_join([e['name'] for e in ahead])}. Plan for a different week from normal."
            if ahead else f"The next week, from {coming}, has no holiday or big day in {where}.")
    return {"week": week.isoformat(), "events": then, "weather": weather, "town": place["town"], "next_week": coming.isoformat(),
            "next_events": ahead, "summary": summary, "plan": plan, "notes": notes, "sources": sources,
            "mode": "Built-in rules (no AI)"}
