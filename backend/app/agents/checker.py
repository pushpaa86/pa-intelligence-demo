"""Checker agent: traces every figure in the Investigator's text back to the data,
including numbers written without a £ or % sign. Plain code on purpose: an AI
should not mark its own homework. It also checks dates and counts of weeks. It cannot
tell whether the reasoning is right."""

import re
from datetime import date, timedelta

_POUNDS = re.compile(r"£\s?(\d[\d,]*(?:\.\d+)?)")
_PERCENT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?(?:%|per ?cent)")
_DATE = re.compile(r"\d{4}-\d\d-\d\d|\b\d{1,2}(?:st|nd|rd|th)?\s(?=(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec))"
                   r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s\d{1,2}\b|\b(?:19|20)\d\d\b")
_BARE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_M = "(" + "|".join(_MONTHS) + ")[a-z]*"
_DAY_FIRST = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s(?:of\s)?" + _M)
_DAY_LAST = re.compile(r"\b" + _M + r"\s(\d{1,2})\b")
_ISO = re.compile(r"\b(\d{4}-\d\d-\d\d)\b")
_VAGUE = re.compile(r"\b(?:early|mid|late)[\s-]" + _M, re.I)  # cannot be checked
_WORDS = "one two three four five six seven eight nine ten eleven twelve".split()
_WEEKS = re.compile(r"\b(\d{1,2}|" + "|".join(_WORDS) + r")\s(?:[a-z]+\s){0,2}weeks\b", re.I)
SMALL = 12  # whole numbers up to here are usually counts of weeks


def _known(d: dict) -> tuple[list[float], list[float]]:
    s = d["weekly_series"]
    values = [w["value"] for w in s]
    amounts = values + [w["value"] / w["count"] for w in s if w.get("count")]
    amounts += [abs(b - a) for a in values for b in values] + [sum(values)]
    before, now = d["average_before"], d["average_now"]
    amounts += [before, now, abs(now - before), d.get("price_before") or 0, d.get("price_now") or 0]
    percents = [abs(d["pct_change"])] + [abs(c["pct_change"]) for c in d["comparisons"]]
    percents += [abs(b / a - 1) * 100 for i, a in enumerate(values) if a for b in values[i + 1:]]
    if d.get("price_before") and d.get("price_now"):
        percents.append(abs(d["price_now"] / d["price_before"] - 1) * 100)
    return amounts, percents


def _matches(raw: str, known: list[float]) -> bool:
    """A figure may be rounded, but only as far as it was written: £76 can be £76.32,
    18.2 cannot be 18.6."""
    decimals = len(raw.partition(".")[2])
    value = float(raw.replace(",", ""))
    return any(abs(value - k) <= 0.5 * 10 ** -decimals + 0.011 for k in known)


def _timing_problems(text: str, data: dict) -> tuple[int, list[str]]:
    starts = [date.fromisoformat(w["date"]) for w in data["weekly_series"] if "date" in w]
    days = {s + timedelta(days=i) for s in starts for i in range(7)}
    named = {(d.day, _MONTHS[d.month - 1]) for d in days}
    found, problems = 0, []
    for m in _ISO.finditer(text):
        found += 1
        if m.group(1) not in {d.isoformat() for d in days}:
            problems.append(m.group(0))
    for pattern, day, month in ((_DAY_FIRST, 1, 2), (_DAY_LAST, 2, 1)):
        for m in pattern.finditer(text):
            found += 1
            if (int(m.group(day)), m.group(month)[:3].title()) not in named:
                problems.append(m.group(0))
    problems += [m.group(0) for m in _VAGUE.finditer(text)]
    counts = {1, data.get("weeks_compared"), data.get("weeks_missing"), len(starts),
              data.get("timing", {}).get("weeks_at_zero_since_then")}
    for m in _WEEKS.finditer(text):
        found += 1
        word = m.group(1).lower()
        if (int(word) if word.isdigit() else _WORDS.index(word) + 1) not in counts:
            problems.append(m.group(0))
    return found, problems


def check(data: dict, investigation: dict, unit: str = "") -> dict:
    text = str(investigation.get("explanation", ""))
    amounts, percents = _known(data)
    if unit == "%":  # the figure itself is a percentage
        percents = percents + amounts
    found, problems = 0, []
    for pattern, known, form in ((_POUNDS, amounts, "£{}"), (_PERCENT, percents, "{}%")):
        for raw in pattern.findall(text):
            found += 1
            if not _matches(raw, known):
                problems.append(form.format(raw))
    timed, wrong = _timing_problems(text, data)
    found += timed
    problems += wrong
    rest = text
    for name in {data["product"], data["region"]} | {c[k] for c in data["comparisons"] for k in ("product", "region")}:
        rest = rest.replace(name, " ")  # a name can hold a number
    for pattern in (_POUNDS, _PERCENT, _DATE):
        rest = pattern.sub(" ", rest)
    counts = [w["count"] for w in data["weekly_series"] if w.get("count") is not None]
    measured = re.compile(r"\s(?:" + "|".join(map(re.escape, unit.lower().split())) + r")\b", re.I) if unit.strip("£ ") else None
    for m in _BARE.finditer(rest):
        raw = m.group(0).rstrip(",")
        value = float(raw.replace(",", ""))
        if value <= SMALL and value.is_integer() and not (measured and measured.match(rest, m.end())):
            continue  # "2 of the clinics": not a figure from the data
        found += 1
        if not _matches(raw, amounts + percents + counts):
            problems.append(raw)
    return {"passed": not problems, "figures_checked": found, "problems": problems}
