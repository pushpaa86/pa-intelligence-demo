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


def check(data: dict, investigation: dict, unit: str = "", extra: list | None = None) -> dict:
    """`extra` holds other known figures the text may use, such as the forecast."""
    text = str(investigation.get("explanation", ""))
    amounts, percents = _known(data)
    more = [x for x in extra or [] if x is not None]
    amounts, percents = amounts + more, percents + more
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


def _close(a, b, within=0.011) -> bool:
    return a is not None and b is not None and abs(a - b) <= within


def _twice(rows: list[dict], m: dict) -> dict:
    """The report's totals worked out again from the raw rows, with plain sums and none of the
    analyst's code, so one mistake cannot hide in both."""
    last = max(r["date"] for r in rows)
    rows = [r for r in rows if (last - r["date"]).days < 84]
    weeks = sorted({r["date"] for r in rows})
    n = min(4, len(weeks) // 2)

    def total(days):
        mine = [r for r in rows if r["date"] in days]
        if m["how"] == "sum":
            return sum(r["value"] for r in mine)
        weights = [r["count"] or 0 for r in mine] if m.get("counted") else []
        if sum(weights) > 0:
            return sum(r["value"] * w for r, w in zip(mine, weights)) / sum(weights)
        return sum(r["value"] for r in mine) / len(mine)

    def count(days):
        return sum(r["count"] or 0 for r in rows if r["date"] in days)
    now, before = set(weeks[-n:]), set(weeks[-2 * n:-n])
    return {"series": [total({w}) for w in weeks], "now": total(now), "before": total(before),
            "count_now": count(now), "count_before": count(before), "weeks": weeks}


def _moved_twice(rows: list[dict], region: str, product: str, m: dict) -> tuple[float, float]:
    last = max(r["date"] for r in rows)
    mine = [r["value"] for r in sorted(rows, key=lambda r: r["date"])
            if (r["region"], r["product"]) == (region, product) and (last - r["date"]).days < 84]
    while m["good"] == "up" and mine and mine[0] <= 0:
        mine = mine[1:]
    n = min(4, len(mine) // 2)
    before, now = sum(mine[-2 * n:-n]) / n, sum(mine[-n:]) / n
    return now - before, (now - before) / before * 100


def check_report(report: dict, rows: list[dict], m: dict, named: float = 0, everything: float = 0) -> dict:
    """`named` is the part of `everything` that has a name and place recorded. Works out every figure in the finished report again. One that does not match stops the release."""
    true, t, problems, found = _twice(rows, m), report["totals"], [], 0

    def same(name, said, real, within=0.011):
        nonlocal found
        found += 1
        if not _close(said, real, within):
            problems.append(name)

    def pct(a, b):
        return (b - a) / a * 100 if a > 0 else None
    if len(t["series"]) != len(true["series"]):
        problems.append("the number of weeks")
    for w, real in zip(t["series"], true["series"]):
        same(f"the week of {w['date']}", w["value"], real)
    for key in ("now", "before", "count_now", "count_before"):
        if key in t:
            same(f"the total {key.replace('_', ' ')}", t[key], true[key])
    changes = {"total": pct(true["before"], true["now"]), "count": pct(true["count_before"], true["count_now"])}
    amounts = [*true["series"], true["now"], true["before"], true["count_now"], true["count_before"], t["gaps"]]
    percents = [abs(c) for c in changes.values() if c is not None]
    if true["count_before"] and true["count_now"]:
        a, b = true["before"] / true["count_before"], true["now"] / true["count_now"]
        changes["each"] = pct(a, b)
        amounts += [a, b]
        percents += [abs(changes["each"] or 0)]
    for tile in report["tiles"]:
        if tile["change"] is not None:
            same(f"the change in {tile['label'].lower()}", tile["change"], changes.get(tile["key"]), 0.051)
    items = len({(r["region"], r["product"]) for r in rows})
    found += 1
    if not len(report["moves"]) <= report["compared"] <= report["compared"] + report["too_small"] <= items:
        problems.append("the number of items")
    amounts += [report["compared"], report["too_small"]]
    for x in report["moves"]:
        change, p = _moved_twice(rows, x["region"], x["product"], m)
        same(f"the change for {x['name']}", x["change"], change)
        same(f"the percentage for {x['name']}", x["pct"], p, 0.051)
        amounts.append(abs(change))
        percents.append(abs(p))
    if report.get("worth"):
        change, _ = _moved_twice(rows, report["worth"]["region"], report["worth"]["product"], m)
        same("what a recovery is worth", report["worth"]["gain"], abs(change))
        amounts.append(abs(change))
    f = report["forecast"]
    amounts += [v for v in [f["forecast"]] if v is not None]
    percents += [v for v in [f["average_miss_pct"]] if v is not None]
    if everything:
        percents += [100 - named / everything * 100, 1]  # "under 1%"
    texts = [(report.get("worth") or {}).get("worth", ""), report.get("unrecorded", ""), report["headline"], report["detail"], report["weekly_note"], report["moves_note"], report["sure"]["text"]]
    texts += [tile["value"] for tile in report["tiles"] if tile["key"] not in ("better", "worse")]
    for text in texts:
        for x in report["moves"]:
            text = text.replace(x["name"], " ")
        text = text.replace(report.get("about") or "\0", " ")
        for pattern, known, form in ((_POUNDS, amounts, "£{}"), (_PERCENT, percents + (amounts if m["unit"] == "%" else []), "{}%")):
            for raw in pattern.findall(text):
                found += 1
                if not _matches(raw, known):
                    problems.append(form.format(raw))
            text = pattern.sub(" ", text)
        for hit in _BARE.finditer(_DATE.sub(" ", text)):
            value = float(hit.group(0).rstrip(",").replace(",", ""))
            if value <= SMALL and value.is_integer():
                continue
            found += 1
            if not _matches(hit.group(0).rstrip(","), amounts):
                problems.append(hit.group(0))
    return {"passed": not problems, "figures_checked": found, "problems": problems}


def check_answer(texts: list[str], facts: list[dict], raw: dict[str, list[dict]], names: set[str], known: list, unit: str = "") -> dict:
    """Uttara's answer. Each fact is worked out again from the raw rows with plain sums and none of
    her code. Then every number in her words must be one of the facts that came out the same."""
    good, problems, found = [], [], 0
    for i, f in enumerate(facts):
        found += f["op"] != "given"  # another agent's forecast is passed on, not checked
        op, said = f["op"], f["value"]
        if op in ("sum", "mean", "each", "count"):
            who, days = set(f["who"]), set(f["days"])
            mine = [r for r in raw[f["key"]] if (r["region"], r["product"]) in who and r["date"] in days]
            values, counts = [r["value"] for r in mine], [r["count"] or 0 for r in mine]
            if op == "mean":
                true = sum(values) / len(values)
            elif op == "count":
                true = sum(counts)
            elif op == "each":
                true = sum(values) / sum(counts)
            elif not f.get("average"):
                true = sum(values)
            else:
                true = sum(v * n for v, n in zip(values, counts)) / sum(counts) if f.get("weighed") and sum(counts) > 0 else sum(values) / len(values) if values else 0
        else:
            a, b = f.get("a"), f.get("b")
            true = {"pct": lambda: (b - a) / a * 100, "gap": lambda: abs(a - b), "share": lambda: a / b * 100 if b else 0,
                    "over": lambda: a / b, "times": lambda: a * b, "given": lambda: said}[op]()
            earlier = [g["value"] for g in facts[:i]]
            if op in ("pct", "gap", "share", "over", "times") and not all(any(_close(x, e) for e in earlier) or (op in ("over", "times") and x == b) for x in (a, b)):
                problems.append(op)  # it must be made from numbers that were checked themselves
        if _close(said, true, 0.051 if op == "pct" else 0.011):
            good.append(abs(true))
        else:
            problems.append(op)
    allowed = good + [abs(float(k)) for k in known]
    for text in texts:
        for name in sorted(names, key=len, reverse=True):
            text = text.replace(name, " ")
        for pattern in (_POUNDS, _PERCENT):
            for x in pattern.findall(text):
                if not _matches(x, allowed):
                    problems.append(x)
            text = pattern.sub(" ", text)
        for hit in _BARE.finditer(_DATE.sub(" ", text)):
            x = hit.group(0).rstrip(",")
            value = float(x.replace(",", ""))
            if not (value <= SMALL and value.is_integer()) and not _matches(x, allowed):
                problems.append(x)
    return {"passed": not problems, "figures_checked": found, "problems": problems}
