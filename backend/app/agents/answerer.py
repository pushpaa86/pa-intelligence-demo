"""Uttara answers questions typed in plain words. No AI model: she looks for the kind of question,
the names and the weeks in it, and works the answer out from the figures.

Every number she says is kept as a `fact`, and Satya works each one out again from the raw rows
before the answer is shown (`checker.check_answer`). When the figures cannot answer, she says so."""

import difflib
import re
from datetime import date, timedelta

import pandas as pd

from app.agents.analyst import _combine, _gaps, _tiny, totals
from app.agents.forecaster import forecast_next_period
from app.agents.manager import label, review
from app.agents.planner import LIMIT, what_if
from app.data_pipeline import FEW, PERIOD_WEEKS, WINDOW_WEEKS, _unnamed, combo_change, find_change
from app.sectors import PRESETS, each_week, show, tidy, worse

MODE = "Built-in rules (no AI). Nothing you type leaves the app or is saved."
MONTHS = "january february march april may june july august september october november december".split()
NUMBERS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
DAYS = r"today|yesterday|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|hour|hourly|morning|evening|daily"
UP = r"up|rise|rises|rose|risen|rising|increase\w*|grow\w*|grew|gain\w*|improv\w*|higher|better|climb\w*"
DOWN = r"down|fall|falls|fell|fallen|falling|drop\w*|declin\w*|decreas\w*|los(?:e|es|ing|t)|lower|less|shrink\w*|shrunk|slow|slows|slowed|slowing|slower|reduc\w*"
# Things people ask about that weekly figures rarely hold. Only used when the file has no such figure.
ABSENT = {"profit": "profit", "margin": "profit", "margins": "profit", "cost": "costs", "costs": "costs", "expense": "costs", "expenses": "costs",
          "stock": "stock", "inventory": "stock", "staff": "staff", "employee": "staff", "employees": "staff", "salary": "pay", "wages": "pay",
          "tax": "tax", "vat": "tax", "refund": "refunds", "refunds": "refunds", "competitor": "competitors", "competitors": "competitors",
          "driver": "single drivers", "drivers": "single drivers", "customer": "single customers", "customers": "single customers",
          "weather": "weather", "rain": "weather", "review": "reviews", "reviews": "reviews", "complaint": "complaints", "complaints": "complaints"}
ELSEWHERE = {"weather": " Ritu looks at weather and holidays on the Research floor.", "reviews": " Bhavna reads reviews on the Research floor.",
             "complaints": " Bhavna reads reviews on the Research floor."}
COMMON = set("""a about after all altogether am an and any anything are area areas around as at average be because been before being best better between big bigger biggest both business but by
can change changed changes changing clinic clinics compare compared comparing could day days did difference different do does doing done down each earlier else ever every everything expect explain far few
fewer fewest figure figures file for forecast from get getting give go goes going good got had happen happened happening has have he hello help her here hey hi high higher highest his how i if in into is it item
items its just know largest last latest least less like list little long look low lower lowest made make making many may me might money month months more most much my need needs new next no not now number numbers of off on
one only or other our out over overall part past people per percent perform performance performing place places please predict price prices problem problems product products put question really recent recently region regions right route same say see
seen service services she should show since single site sites smallest so some source sources still such take tell than thanks that the their them then there these they thing things this those time to together too top total totals trend trends
under until up us use very was way we week weekly weeks well were what whats when where which while who whole why will with would year years yes yet you your happens cause caused causes reason reasons come did didnt dont doesnt isnt focus
priority advice recommend attention first trust reliable accurate correct data popular selling sold sell sells earn earned earning made worst bad worse steady stable growing ones two three four five six ten twelve half amount raise raised raising increase cut
versus vs against smaller larger great poor ok okay fine everything longest shortest longer shorter quarter per each busiest quietest slowest hello list tell happens""".split()) | set(MONTHS) | {m[:3] for m in MONTHS}


class Unsure(Exception):
    """She cannot answer. The words are for the person who asked."""
    def __init__(self, text: str, choices: list[str] | None = None):
        super().__init__(text)
        self.text, self.choices = text, choices or []


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def _words(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower().replace("'", "").replace("\u2019", ""))]


_COMMON = {_stem(w) for w in COMMON} | {_stem(w) for p in (UP, DOWN) for w in re.findall(r"[a-z]+", re.sub(r"\\w\*|\(.*?\)", "", p))}


def _day(d) -> str:
    return f"{d.day} {d:%B}"


class Asked:
    """One question, the figures it needs, and every number used in the answer."""

    def __init__(self, question: str, ctx: dict, rows: dict[str, pd.DataFrame]):
        self.raw, self.q = question, " ".join(re.sub(r"[^\w\s%£.,+-]", " ", question.lower().replace("'", "").replace("\u2019", "")).split())
        self.ctx, self.tokens = ctx, _words(question)
        self.m = self._measure(rows)
        self.rows = rows[self.m["key"]]
        if self.rows.empty:
            raise Unsure(f"There are no {self.m['name'].lower()} figures yet.")
        self.weeks = sorted(self.rows["date"].unique())
        self.facts, self.known, self.notes = [], [], []
        left = ctx.get("leave_out") or {}
        self.products, self.regions = self._names("product"), self._names("region")
        self.left_out = {k: why for k, why in left.items() if k not in self.products and k in set(self.rows["product"])}
        self.live = self.rows[~self.rows["product"].isin(self.left_out)]
        named = self.live if _unnamed(self.live).all() else self.live[~_unnamed(self.live)]
        self.table = named[named["date"] > self.live["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]

    # ---- reading the question
    def has(self, pattern: str) -> bool:
        return bool(re.search(rf"\b(?:{pattern})\b", self.q))

    def _measure(self, rows) -> dict:
        """The figure being asked about; the one being watched if the question does not say."""
        mine, found = self.ctx["measures"], []
        named = [set(_words(n)) for n in {n for g in rows.values() if len(g) for n in {*g["product"], *g["region"]}}]
        inside = set().union(*(w for w in named if len(w) > 1 and w <= set(self.tokens)))  # "City ride" is a name, not a count of rides
        tokens = [t for t in self.tokens if t not in inside]
        every = [(m, {tidy(m["name"]), *next((p["columns"] for s in PRESETS.values() for p in s["measures"] if p["key"] == m["key"]), [])}) for m in mine]
        have = {n for _, names in every for n in names}
        other = [(None, {n for n in (tidy(p["name"]), *p["columns"]) if n not in have}) for s in PRESETS.values() for p in s["measures"]]
        for m, names in every + other:
            fits = [set(_words(n)) for n in names if _words(n) and set(_words(n)) <= set(tokens)]
            if fits:
                found.append((m, max(fits, key=len)))
        found = [(m, w) for m, w in found if not any(w < x for _, x in found)]  # "cancelled trips" is not "trips"
        money = next((m for m in [self.ctx["measure"], *mine] if m["unit"] == "\u00a3"), None)
        self.said = bool(found)
        if self.has_word("price|charge") or re.search(r"\bper (?:trip|unit|order|appointment)\b|\baverage fare\b", self.q):
            return money or self.ctx["measure"]
        named = {m["key"]: m for m, _ in found if m}
        if len(named) > 1:
            raise Unsure("I can answer about one figure at a time. Which one first?", [f"How are {m['name'].lower()} doing?" for m in named.values()][:4])
        if named:
            return next(iter(named.values()))
        if self.has_word("money|earn|earned|made|make|revenue|income|turnover|sale|took|sell|sold|selling"):
            if money:
                return money
            if self.has_word("money|earn|earned|revenue|income|turnover|sale"):
                raise Unsure(f"Your file has no figures for money, so I cannot answer that. It has: {', '.join(m['name'].lower() for m in mine)}.")
        if found:
            word = " ".join(w for w in re.findall(r"[\w'\u2019]+", self.raw.lower()) if set(_words(w)) & found[0][1])
            raise Unsure(f"Your file has no figures for \"{word}\", so I cannot answer that. It has: {', '.join(m['name'].lower() for m in mine)}.")
        return self.ctx["measure"]

    def has_word(self, words: str) -> bool:
        return bool({_stem(w) for w in words.split("|")} & set(self.tokens))

    def _names(self, column: str) -> list[str]:
        """The products or places in the question. Unsure if several fit equally well."""
        names = [n for n in sorted(set(self.rows[column])) if n != "All"]
        plain = {w for m in self.ctx["measures"] for w in _words(m["name"])} | {_stem(self.ctx["item"]), _stem(self.ctx["place"])}
        small = ("the", "and", "of", "in", "for", "a", "to", "other", "with")
        parts = {n: [w for i, w in enumerate(ws) if w not in small or (len(w) == 1 and i == len(ws) - 1)] for n in names for ws in [_words(n)]}
        vocabulary = {w for ws in parts.values() for w in ws}
        said = set()
        for t in self.tokens:
            if t in vocabulary:
                said.add(t)
            elif len(t) >= 5 and t not in _COMMON and t not in plain:  # a small spelling mistake
                said |= set(difflib.get_close_matches(t, [v for v in vocabulary if len(v) >= 5], 1, 0.83))
        full = [n for n in names if parts[n] and set(parts[n]) <= said]
        full = [n for n in full if not any(set(parts[n]) < set(parts[o]) for o in full)]
        if full:
            return full
        said = {t for t in said if t not in _COMMON and t not in plain and not t.isdigit() and len(t) > 1}
        by = {t: [n for n in names if t in parts[n]] for t in said}
        alone = sorted({ns[0] for ns in by.values() if len(ns) == 1})
        if alone:
            return alone
        hits = {n: len(said & set(parts[n])) for n in names if said & set(parts[n])}
        best = [n for n, k in hits.items() if k == max(hits.values())]
        if len(best) > 1:
            raise Unsure(f"More than one name fits. Which one do you mean?" + (f" I show 6 of {len(best)}." if len(best) > 6 else ""),
                         [self._swap(sorted(said), n) for n in best[:6]])
        return best

    def _swap(self, said: list[str], name: str) -> str:
        """The same question with the full name in it."""
        out, done = [], False
        for word in self.raw.split():
            if (_words(word) or [""])[0] in said:
                if not done:
                    out.append(name + ("?" if word.endswith("?") else ""))
                    done = True
                continue
            out.append(word)
        return " ".join(out)

    def strangers(self) -> list[str]:
        """Words that look like a name but are nowhere in the file."""
        known = _COMMON | {w for n in {*self.rows["product"], *self.rows["region"]} for w in _words(n)} | {w for m in self.ctx["measures"] for w in _words(m["name"])}
        known |= {w for s in PRESETS.values() for p in s["measures"] for c in p["columns"] for w in _words(c)} | {_stem(self.ctx["item"]), _stem(self.ctx["place"])}
        found = []
        words = re.findall(r"[A-Za-z][\w'\u2019-]*", self.raw)
        for i, w in enumerate(words):
            s = (_words(w) or [""])[0]
            after = words[i - 1].lower() if i else ""
            if s in known or len(s) < 3 or re.fullmatch(f"{UP}|{DOWN}|{DAYS}|money|income|turnover|took|sale", w.lower()):
                continue
            if (w[0].isupper() and i) or after in ("in", "at", "for", "from", "of", "is", "are", "did", "was", "about"):
                found.append(w)
        return found

    def period(self) -> tuple[list, str] | None:
        """The weeks named in the question."""
        w, latest = self.weeks, self.weeks[-1]
        q = self.q
        if hit := re.search(r"\b(?:last|latest|past|recent|previous)\s(\d{1,3}|" + "|".join(NUMBERS) + r")\sweeks\b", q):
            n = NUMBERS.get(hit[1]) or int(hit[1])
            if n < 1:
                return None
            if n > len(w):
                self.notes.append(f"There are only {len(w)} weeks on file.")
                self.known.append(len(w))
            n = min(n, len(w))
            self.known.append(n)
            return w[-n:], f"in the latest {n} weeks" if n > 1 else f"in the week of {_day(latest)}"
        if hit := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s(?:of\s)?(" + "|".join(m[:3] for m in MONTHS) + r")[a-z]*\b", q):
            month = [m[:3] for m in MONTHS].index(hit[2]) + 1
            fits = [x for x in w for i in range(7) if ((x + timedelta(days=i)).month, (x + timedelta(days=i)).day) == (month, int(hit[1]))]
            if not fits:
                raise Unsure(f"There are no figures for {hit[1]} {MONTHS[month - 1].title()}. The file runs from {_day(w[0])} {w[0].year} to the week of {_day(latest)} {latest.year}.")
            return [fits[-1]], f"in the week of {_day(fits[-1])}"
        year = re.search(r"\b((?:19|20)\d\d)\b", q)
        if not year and (hit := re.search(r"\b(last|this|past) year\b", q)):
            year = [None, str(latest.year - (hit[1] != "this"))]
        for i, name in enumerate(MONTHS, 1):
            if re.search(rf"\b(?:{name}|{name[:3]})\b", q) and (name != "may" or re.search(r"\b(?:in|of|for|during|since)\smay\b|may\s(?:19|20)\d\d", q)):
                days = [x for x in w if x.month == i and (not year or x.year == int(year[1]))]
                if not days:
                    raise Unsure(f"There are no figures for {name.title()}{' ' + year[1] if year else ''}. The file runs from {_day(w[0])} {w[0].year} to the week of {_day(latest)} {latest.year}.")
                days = [x for x in days if x.year == days[-1].year]
                if re.search(r"\bsince\b", q):
                    return [x for x in w if x >= days[0]], f"since the week of {_day(days[0])}"
                return days, f"in the {len(days)} weeks that started in {name.title()}" if len(days) > 1 else f"in the week that started on {_day(days[0])}"
        if year:
            days = [x for x in w if x.year == int(year[1])]
            if not days:
                raise Unsure(f"There are no figures for {year[1]}. The file runs from {_day(w[0])} {w[0].year} to the week of {_day(latest)} {latest.year}.")
            self.known.append(len(days))
            return days, f"in the {len(days)} weeks on file from {year[1]}"
        if self.has("last week|latest week|this week|past week"):
            return [latest], f"in the latest week, which started on {_day(latest)}"
        if self.has("last month|this month|past month"):
            n = min(4, len(w))
            return w[-n:], f"in the latest {n} weeks"
        if self.has("last quarter|this quarter|past quarter"):
            n = min(13, len(w))
            self.known.append(n)
            return w[-n:], f"in the latest {n} weeks"
        if self.has("all time|ever|so far|altogether|in total|all weeks|whole file"):
            self.known.append(len(w))
            return w, f"in all {len(w)} weeks on file"
        return None

    # ---- the parts of the business
    def scope(self, products=None, regions=None) -> tuple[pd.DataFrame, str, tuple | None]:
        """The rows asked about, what to call them, and the item itself when it is only one."""
        ps, rs = self.products if products is None else products, self.regions if regions is None else regions
        g = self.rows if ps else self.live
        g = g[g["product"].isin(ps)] if ps else g
        g = g[g["region"].isin(rs)] if rs else g
        if g.empty:
            raise Unsure(f"There are no {self.m['name'].lower()} figures for {' and '.join([*ps, *rs])} together.")
        pairs = sorted(set(zip(g["product"], g["region"])))
        if len(pairs) == 1 and (ps or rs):
            return g, label(*pairs[0]), pairs[0]
        return g, " and ".join(ps) + (", " if ps and rs else "") + " and ".join(rs) if ps or rs else "", None

    def called(self, name: str) -> str:
        return f"{self.m['name']} for {name}" if name else self.m["name"]

    # ---- numbers, each one kept so that Satya can work it out again
    def total(self, g, days, m=None) -> float:
        m = m or self.m
        part = g[g["date"].isin(days)]
        v = _combine(part, m) if len(part) else 0.0
        self.facts.append({"op": "sum", "key": m["key"], "who": sorted(set(zip(g["region"], g["product"]))), "days": [pd.Timestamp(d).date() for d in days], "value": v})
        return v

    def mean(self, region, product, days) -> float:
        g = self.rows[(self.rows["region"] == region) & (self.rows["product"] == product) & self.rows["date"].isin(days)]
        v = float(g["value"].mean())
        self.facts.append({"op": "mean", "key": self.m["key"], "who": [(region, product)], "days": [pd.Timestamp(d).date() for d in days], "value": v})
        return v

    def percent(self, before: float, now: float) -> float | None:
        if before <= 0:
            return None
        v = round((now - before) / before * 100, 1)
        self.facts.append({"op": "pct", "a": before, "b": now, "value": v})
        return v

    def gap(self, a: float, b: float) -> float:
        self.facts.append({"op": "gap", "a": a, "b": b, "value": abs(b - a)})
        return abs(b - a)

    def share(self, part: float, whole: float) -> float:
        v = part / whole * 100 if whole else 0.0
        self.facts.append({"op": "share", "a": part, "b": whole, "value": v})
        return v

    def given(self, value, by: str):
        """A number another agent worked out, such as Bhavi's forecast."""
        self.facts.append({"op": "given", "by": by, "value": float(value)})
        return value

    def money(self, v: float) -> str:
        """Not "Trips: 48 trips"."""
        return show(v, self.m, unit=self.m["unit"].lower() != self.m["name"].lower())

    def usual(self) -> bool:
        """True when no weeks were named, or they are the ones the team compares anyway."""
        chosen = self.period()
        return not chosen or list(chosen[0]) == list(self.weeks[-min(PERIOD_WEEKS, len(self.weeks) // 2):])

    def missing(self, g, days):
        if n := _gaps(g, days):
            self.known.append(n)
            self.notes.append(f"{n} weekly {'figure is' if n == 1 else 'figures are'} missing for these weeks. I did not fill {'it' if n == 1 else 'them'} in, so the real answer may be different.")

    def series(self, g) -> list[dict]:
        g = g[g["date"] > g["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
        return [{"date": pd.Timestamp(d).strftime("%Y-%m-%d"), "value": round(_combine(x, self.m), 2)} for d, x in g.groupby("date")]


# ---- the answers

def _moved(a: Asked, g, name: str, one: tuple | None) -> dict:
    """What changed for one item, or for a whole group of them."""
    m = a.m
    if one:
        product, region = one
        window = g[g["date"] > g["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
        try:
            d = find_change(window, region, product, m)
        except ValueError:
            raise Unsure(f"There are too few weeks to compare for {name}.")
        days = [pd.Timestamp(w["date"]) for w in d["weekly_series"]]
        n = d["weeks_compared"]
        before, now = a.mean(region, product, days[-2 * n:-n]), a.mean(region, product, days[-n:])
        return {"before": before, "now": now, "pct": a.percent(before, now), "weeks": n, "each": each_week(m), "small": d["small_numbers"], "detail": d}
    if g["date"].nunique() < 2:
        raise Unsure("There are too few weeks to compare yet.")
    t = totals(g, m)
    days = [pd.Timestamp(w["date"]) for w in t["series"]]
    n = t["weeks"]
    before, now = a.total(g, days[-2 * n:-n]), a.total(g, days[-n:])
    a.missing(g, days[-2 * n:])
    return {"before": before, "now": now, "pct": a.percent(before, now), "weeks": n, "each": "", "small": _tiny(t, m), "detail": None}


def _sentence(a: Asked, c: dict, name: str) -> str:
    m, n = a.m, c["weeks"]
    span = f"{n} weeks" if n > 1 else "week"
    subject = a.called(name)
    was, is_ = a.money(c["before"]), a.money(c["now"])
    if c["small"]:
        return f"{subject}: {is_}{c['each']} in the latest {span}, against {was} in the {span} before. These numbers are small and can jump by chance, so I would not read much into them."
    if c["pct"] is None:
        return f"{subject}: {is_}{c['each']} in the latest {span}. The {span} before had none, so there is nothing to compare with."
    average = " on average" if c["each"] else ""
    if abs(c["pct"]) < 1:
        return f"{subject} stayed about the same: {is_}{c['each']}{average} in the latest {span}, against {was} in the {span} before."
    good = "" if m["good"] == "up" else " Here a lower figure is better."
    return f"{subject} went {'up' if c['pct'] > 0 else 'down'} {abs(c['pct'])}%: {is_}{c['each']}{average} in the latest {span}, against {was} in the {span} before.{good}"


def _parts(a: Asked, g) -> list[dict]:
    """How each item inside a group moved, biggest first. Small numbers are left out."""
    window = g[g["date"] > g["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
    items = []
    window = window[~_unnamed(window)]
    for (region, product), x in window.groupby(["region", "product"]):
        c = combo_change(x, a.m)
        if c and not c["small_numbers"]:
            items.append({"region": region, "product": product, "name": label(product, region), **c})
    return sorted(items, key=lambda i: -abs(i["change"]))


def _row(a: Asked, i: dict) -> dict:
    c = _moved(a, a.rows[(a.rows["region"] == i["region"]) & (a.rows["product"] == i["product"])], i["name"], (i["product"], i["region"]))
    size = a.gap(c["before"], c["now"])
    return {"name": i["name"], "value": f"{a.money(size)}{each_week(a.m)} {'less' if i['change'] < 0 else 'more'}", "note": f"{i['pct_change']:+}%",
            "tone": "worse" if worse(i["change"], a.m) else "better"}


def change(a: Asked) -> dict:
    g, name, one = a.scope()
    if not a.usual():
        return amount(a)
    c = _moved(a, g, name, one)
    out = {"answer": _sentence(a, c, name), "series": a.series(g), "sure": "low" if c["small"] else "high"}
    if not one:
        rows = [_row(a, i) for i in _parts(a, g)[:3] if abs(i["pct_change"]) >= 1]
        if len(rows) > 1:
            out |= {"rows": rows, "rows_title": "The biggest changes inside it"}
    return out


def why(a: Asked) -> dict:
    if not a.usual():
        out = amount(a)
        a.notes.append("I can only explain the latest weeks against the weeks just before them, not other dates.")
        return out
    g, name, one = a.scope()
    c = _moved(a, g, name, one)
    text = [_sentence(a, c, name)]
    asked_down, asked_up = a.has(DOWN), a.has(UP)
    rose = (c["pct"] or 0) > 0
    if not c["small"] and c["pct"] is not None and abs(c["pct"]) >= 1 and asked_down != asked_up and asked_up != rose:
        text = [f"{a.called(name)} did not go {'up' if asked_up else 'down'}.", *text]
    if one:
        look = one
        d = c["detail"]
    else:
        parts = _parts(a, g)
        want_up = asked_up if asked_up != asked_down else rose
        same = [i for i in parts if (i["change"] > 0) == want_up and abs(i["pct_change"]) >= 1]
        if not same:
            return {"answer": " ".join(text + ["No single item moved enough to explain it."]), "series": a.series(g), "sure": "low"}
        top = same[0]
        row = _row(a, top)
        text.append(f"The biggest {'rise' if want_up else 'fall'} inside it was {top['name']}: {row['value']} ({row['note']}).")
        look = (top["product"], top["region"])
        window = a.rows[(a.rows["product"] == look[0]) & (a.rows["region"] == look[1])]
        window = window[window["date"] > a.rows["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
        d = find_change(window, look[1], look[0], a.m)
    s = d["weekly_series"]
    way = 1 if d["change"] > 0 else -1  # a jump up does not explain a fall
    i = max(range(1, len(s)), key=lambda k: way * (s[k]["value"] - s[k - 1]["value"]))
    p, r = look
    x, y = a.mean(r, p, [pd.Timestamp(s[i - 1]["date"])]), a.mean(r, p, [pd.Timestamp(s[i]["date"])])
    text.append(f"The biggest single {'rise' if way > 0 else 'fall'} was in the week of {_day(date.fromisoformat(s[i]['date']))}: {a.money(x)} to {a.money(y)}.")
    if a.m["unit"] == "£" and a.m.get("counted") and d["price_before"] and d["price_now"] and min(d["price_before"], d["price_now"]) > 0:
        days, n = [pd.Timestamp(w["date"]) for w in s], d["weeks_compared"]
        was, now = _each(a, r, p, days[-2 * n:-n]), _each(a, r, p, days[-n:])
        text.append(f"The average price stayed at about £{now:,.2f}, so it came from the number of {a.m['counted']}, not the price." if abs(now / was - 1) < 0.02
                    else f"The average price moved from £{was:,.2f} to £{now:,.2f}, so the price is part of it.")
    text.append(f"The figures show where and when it changed. They cannot prove the reason, so please check {a.m['check']}.")
    return {"answer": " ".join(text), "series": a.series(g), "sure": "low" if c["small"] or d["small_numbers"] else "medium", "look": {"region": r, "product": p}}


def _each(a: Asked, region, product, days) -> float:
    """Average price: the money divided by the number sold."""
    g = a.rows[a.rows["date"].isin(days)]
    g = g if region is None else g[(g["region"] == region) & (g["product"] == product)]
    v = float(g["value"].sum() / g["count"].sum())
    a.facts.append({"op": "each", "key": a.m["key"], "who": sorted(set(zip(g["region"], g["product"]))), "days": [pd.Timestamp(d).date() for d in days], "value": v})
    return v


def movers(a: Asked, good: bool) -> dict:
    """Which items got better or worse."""
    g, name, _ = a.scope()
    if not a.usual():
        a.notes.append("I compared the latest weeks with the weeks just before them. I cannot do this for other dates yet.")
    parts = [i for i in _parts(a, g) if abs(i["pct_change"]) >= 5 and worse(i["change"], a.m) != good]
    word = "better" if good else "worse"
    if not parts:
        return {"answer": f"No item in {a.called(name).lower()} got clearly {word}. I compared the latest weeks with the weeks before, and left out very small numbers.", "sure": "high"}
    top = parts[0]
    row = _row(a, top)
    a.known.append(len(parts))
    return {"answer": f"{top['name']} got {word} by the most: {row['value']} on average ({row['note']})." + (f" {len(parts)} items got {word} in all." if len(parts) > 1 else f" It is the only one that got clearly {word}."),
            "rows": [_row(a, i) for i in parts[:5]] if len(parts) > 1 else [], "rows_title": f"{a.m['name']} that got {word}, a week on average" if a.m["how"] == "sum" else f"{a.m['name']} that got {word}",
            "look": None if good else {"region": top["region"], "product": top["product"]}, "sure": "high"}


def _share(a: Asked, v: float, whole: float) -> str:
    s = a.share(v, whole)
    return "under 1% of the total" if 0 < s < 1 else f"{s:.0f}% of the total"


def biggest(a: Asked, high: bool) -> dict:
    """The largest or smallest items. One level only: places if the question says places."""
    g, name, _ = a.scope()
    days, when = a.period() or (a.weeks[-min(4, len(a.weeks)):], f"in the latest {min(4, len(a.weeks))} weeks")
    g = g[g["date"].isin(days)]
    by = "region" if a.has_word(f"{a.ctx['place']}|place|area|region|where|location|site|branch|store|city|country") and g["region"].nunique() > 1 else "product"
    if g[by].nunique() < 2:
        by = "region" if by == "product" else "product"
    if g[by].nunique() < 2:
        raise Unsure(f"There is only one {a.ctx['item']} to look at here, so there is nothing to rank.")
    found = [(n, a.total(x, days)) for n, x in g.groupby(by)]
    unknown = set(g.loc[_unnamed(g.assign(**{"region" if by == "product" else "product": ""})), by])
    if unknown and len(found) > len(unknown):
        a.notes.append(f"Not ranked, because nobody wrote down which {a.ctx['place' if by == 'region' else 'item']} it was: " + ", ".join(f"{n} ({a.money(v)})" for n, v in found if n in unknown) + ".")
        found = [x for x in found if x[0] not in unknown]
    found.sort(key=lambda x: -x[1] if high else x[1])
    hit = re.search(r"\b(?:top|best|worst|biggest|bottom)\s(\d+)\b", a.q)
    size = min(max(int(hit[1]), 1), 10) if hit else 5
    whole = a.total(g, days) if a.m["how"] == "sum" else None
    rows = [{"name": n if n != "All" else "Everywhere", "value": a.money(v), "note": _share(a, v, whole) if whole else ""} for n, v in found[:size]]
    best = rows[0]
    share = f", {best['note']}" if best["note"] else ""
    return {"answer": f"{best['name']} had the {'highest' if high else 'lowest'} {a.m['name'].lower()} {when}: {best['value']}{share}.", "rows": rows,
            "rows_title": f"{'Highest' if high else 'Lowest'} first, {when}", "sure": "high"}


def amount(a: Asked) -> dict:
    g, name, _ = a.scope()
    days, when = a.period() or (a.weeks[-min(4, len(a.weeks)):], f"in the latest {min(4, len(a.weeks))} weeks")
    if g[g["date"].isin(days)].empty:
        raise Unsure(f"There are no figures for {name or 'this'} {when}.")
    now = a.total(g, days)
    a.missing(g, days)
    if a.m["how"] == "sum":
        text = f"{a.called(name)}: {a.money(now)} {when}."
        if len(days) > 1:
            average = now / len(days)
            a.facts.append({"op": "over", "a": now, "b": len(days), "value": average})
            text += f" That is about {a.money(average)} a week."
    else:
        text = f"{a.called(name)}: {a.money(now)} on average {when}."
    earlier = [w for w in a.weeks if w < days[0]][-len(days):]
    if len(earlier) == len(days) and not g[g["date"].isin(earlier)].empty and list(days) == [w for w in a.weeks if days[0] <= w <= days[-1]]:
        before = a.total(g, earlier)
        pct = a.percent(before, now)
        same = f"{len(days)} weeks" if len(days) > 1 else "week"
        a.known.append(len(days))
        if pct is not None and not (a.m["unit"] != "£" and a.m["how"] == "sum" and min(before, now) < FEW):
            text += f" The {same} before had {a.money(before)}, so it {'stayed about the same' if abs(pct) < 1 else f'''went {'up' if pct > 0 else 'down'} {abs(pct)}%'''}."
    return {"answer": text, "series": a.series(g), "sure": "high"}


def price(a: Asked) -> dict:
    if a.m["unit"] != "£" or not a.m.get("counted"):
        raise Unsure(f"I need money and a number sold to work out a price. {a.m['name']} does not have both.")
    g, name, _ = a.scope()
    days, when = a.period() or (a.weeks[-min(4, len(a.weeks)):], f"in the latest {min(4, len(a.weeks))} weeks")
    part = g[g["date"].isin(days)]
    if not part["count"].sum() > 0:
        raise Unsure("The number sold is missing for those weeks, so there is no average price.")
    v = float(part["value"].sum() / part["count"].sum())
    a.facts.append({"op": "each", "key": a.m["key"], "who": sorted(set(zip(g["region"], g["product"]))), "days": [pd.Timestamp(d).date() for d in days], "value": v})
    n = float(part["count"].sum())
    a.facts.append({"op": "count", "key": a.m["key"], "who": sorted(set(zip(g["region"], g["product"]))), "days": [pd.Timestamp(d).date() for d in days], "value": n})
    return {"answer": f"The average price{f' for {name}' if name else ''} was £{v:,.2f} {when}. That is {a.money(a.total(g, days))} divided by {n:,.0f} {a.m['counted']}.", "sure": "high"}


def when_was(a: Asked) -> dict:
    g, name, _ = a.scope()
    span = a.period()
    g = g[g["date"].isin(span[0])] if span else g
    weekly = [(d, _combine(x, a.m)) for d, x in g.groupby("date")]
    if len(weekly) < 2:
        raise Unsure("There is only one week to look at, so there is no highest or lowest.")
    low_first = a.has("lowest|worst|least|smallest|quietest|slowest|fewest|bad") if a.m["good"] == "up" else a.has("lowest|best|least|smallest|quietest|fewest")
    ends = {k: f(weekly, key=lambda x: x[1]) for k, f in (("highest", max), ("lowest", min))}
    say = {k: f"{a.money(a.total(g, [d]))} in the week of {_day(d)} {d.year}" for k, (d, _) in ends.items()}
    first, second = ("lowest", "highest") if low_first else ("highest", "lowest")
    a.known.append(len(weekly))
    return {"answer": f"{a.called(name)} {'were' if a.m['name'].endswith('s') else 'was'} {first} at {say[first]}. The {second} was {say[second]}. I looked at {len(weekly)} weeks.", "series": a.series(g), "sure": "high"}


def forecast(a: Asked) -> dict:
    if a.has("next month|next year|next quarter|next (?:\\d+|two|three|four|five|six|eight|ten|twelve) weeks|christmas|summer|winter|spring|autumn"):
        a.notes.append("Bhavi only forecasts one week ahead, because longer guesses from weekly figures are often wrong.")
    g, name, one = a.scope()
    if one:
        g = g.sort_values("date")
        g = g[(g["value"] > 0).cummax()] if a.m["good"] == "up" else g
        weekly = [{"date": str(d.date()), "value": float(v)} for d, v in zip(g["date"], g["value"])]
    else:
        weekly = totals(g, a.m, every_week=True)["series"]
    small = a.m["unit"] != "£" and a.m["how"] == "sum" and sum(w["value"] for w in weekly[-8:]) < FEW
    f = forecast_next_period(weekly, small)
    if f["forecast"] is None:
        raise Unsure(f"Bhavi cannot forecast this yet. {f['reason']}")
    last = a.total(g, [g["date"].max()])
    text = (f"Bhavi's forecast for {a.called(name).lower() if not name else a.called(name)} in the next week is {a.money(a.given(f['forecast'], 'Bhavi'))}. "
            f"The latest week had {a.money(last)}.")
    if f.get("average_miss_pct") is not None:
        a.known.append(f["tested_on_weeks"])
        text += f" Tested on {f['tested_on_weeks']} past weeks, this way of forecasting was out by {a.given(f['average_miss_pct'], 'Bhavi')}% on average."
    if f.get("warning"):
        text += f" {f['warning']}"
    return {"answer": text, "series": a.series(g), "next": f["forecast"], "sure": f["confidence"]}


def compare(a: Asked) -> dict:
    names = [("product", p) for p in a.products] if len(a.products) > 1 else [("region", r) for r in a.regions]
    days, when = a.period() or (a.weeks[-min(4, len(a.weeks)):], f"in the latest {min(4, len(a.weeks))} weeks")
    found = []
    for column, n in names[:4]:
        g, _, _ = a.scope(products=[n] if column == "product" else a.products, regions=[n] if column == "region" else a.regions)
        c = _moved(a, g, n, None) if g["date"].nunique() > 1 else None
        found.append((n, a.total(g, days), c))
    found.sort(key=lambda x: -x[1])
    top, low = found[0], found[-1]
    gap = a.gap(low[1], top[1])
    rows = [{"name": n, "value": a.money(v), "note": "" if not c or c["pct"] is None or c["small"] else f"{c['pct']:+}% against the weeks before"} for n, v, c in found]
    text = f"{top[0]} had more: {a.money(top[1])} against {a.money(low[1])} for {low[0]} {when}. The difference is {a.money(gap)}." if gap > 0.005 else f"{top[0]} and {low[0]} were the same {when}: {a.money(top[1])}."
    if a.m["good"] == "down":
        text += " Here a lower figure is better."
    return {"answer": text, "rows": rows, "rows_title": f"{a.m['name']} {when}", "sure": "high"}


def months(a: Asked, named: list[int]) -> dict:
    """Two or more months. They can hold 4 or 5 weeks, so the average week is compared."""
    g, name, _ = a.scope()
    year = re.search(r"\b((?:19|20)\d\d)\b", a.q)
    rows, found = [], []
    for i in named[:4]:
        days = [x for x in a.weeks if x.month == i and (not year or x.year == int(year[1]))]
        days = [x for x in days if x.year == days[-1].year]
        if not days or g[g["date"].isin(days)].empty:
            raise Unsure(f"There are no figures for {MONTHS[i - 1].title()}. The file runs from {_day(a.weeks[0])} {a.weeks[0].year} to the week of {_day(a.weeks[-1])} {a.weeks[-1].year}.")
        v = a.total(g, days)
        a.missing(g, days)
        if a.m["how"] == "sum":
            a.facts.append({"op": "over", "a": v, "b": len(days), "value": v / len(days)})
            v /= len(days)
        found.append((MONTHS[i - 1].title(), v))
        rows.append({"name": f"{MONTHS[i - 1].title()} {days[-1].year}", "value": f"{a.money(v)}{each_week(a.m)}", "note": f"{len(days)} {'week' if len(days) == 1 else 'weeks'}"})
    top, low = max(found, key=lambda x: x[1]), min(found, key=lambda x: x[1])
    return {"answer": f"{a.called(name)} {'were' if a.m['name'].endswith('s') else 'was'} higher in {top[0]}: {a.money(top[1])}{each_week(a.m)} on average, against {a.money(low[1])} in {low[0]}."
            + (" Here a lower figure is better." if a.m["good"] == "down" else ""), "rows": rows, "rows_title": f"{a.m['name']}, the average week", "sure": "high"}


def suppose(a: Asked, percent: float) -> dict:
    g, name, one = a.scope()
    if (a.products or a.regions) and not one:
        raise Unsure("Please name one item for a what-if question, or ask about everything.")
    on_price = a.has("price|prices|charge")
    if on_price and (a.m["unit"] != "£" or not a.m.get("counted")):
        raise Unsure("I need money and a number sold to try a new price, and this file does not have both.")
    down = a.has(f"{DOWN}|cut|cuts|discount")
    size = -abs(percent) if down else abs(percent)
    if abs(size) > LIMIT:
        raise Unsure(f"I can try changes of up to {LIMIT}% either way.")
    r = what_if(a.live.reset_index(drop=True), a.m, one and one[1], one and one[0], 0 if on_price else size, size if on_price else 0)
    days = a.weeks[-r["weeks"]:]
    now = a.total(g, days)
    if a.m["how"] == "sum":
        a.facts.append({"op": "over", "a": now, "b": len(days), "value": now / len(days)})
        now /= len(days)
    then = now * (1 + size / 100)
    a.facts.append({"op": "times", "a": now, "b": 1 + size / 100, "value": then})
    a.gap(now, then)
    a.known.append(abs(size))
    a.known += [float(x) for x in re.findall(r"\d+(?:\.\d+)?", r["balance"] or "")]
    return {"answer": " ".join(x for x in (r["text"], r["balance"], r["warning"]) if x), "sure": None, "page": "whatif"}


def advice(a: Asked) -> dict:
    found = review(a.table, a.m, None)
    p = found["pick"]
    if not p or not worse(p["change"], a.m):
        return {"answer": f"Nothing in {a.m['name'].lower()} needs you right now. No item got clearly worse in numbers large enough to trust.", "sure": "high"}
    i = {"region": p["region"], "product": p["product"], "name": label(p["product"], p["region"]), **p}
    row = _row(a, i)
    return {"answer": f"Look at {i['name']} first: {row['value']} on average ({row['note']}). Please check {a.m['check']}. Press \"Look into it\" and the team will study it and suggest one next step.",
            "look": {"region": p["region"], "product": p["product"]}, "sure": "medium" if p["status"] == "watch" else "high"}


def helps(a: Asked) -> dict:
    return {"answer": "I answer questions about the figures in your file: how much, what went up or down, why, which is the biggest, when it was highest, what next week may be, and \"what if\" questions. I use only your checked figures.", "sure": None}


def ideas(ctx: dict, rows: dict[str, pd.DataFrame]) -> list[str]:
    """Four questions that this file can answer."""
    m, out = ctx["measure"], []
    g = rows[m["key"]]
    left = ctx.get("leave_out") or {}
    g = g[~g["product"].isin(left)]
    if g.empty or g["date"].nunique() < 2:
        return []
    g = g if _unnamed(g).all() else g[~_unnamed(g)]  # nobody can act on "not recorded"
    word = m["name"].lower()
    recent = g[g["date"] > g["date"].max() - pd.Timedelta(weeks=WINDOW_WEEKS)]
    p = review(recent, m, None)["pick"]
    if p and p["product"] and abs(p["pct_change"]) >= 5:
        out.append(f"Why did {word} for {label(p['product'], p['region'])} go {'down' if p['change'] < 0 else 'up'}?")
    out.append(f"Total {word} in the latest 4 weeks?" if m["how"] == "sum" else f"What was the {word} in the latest 4 weeks?")
    out.append(f"Which {ctx['item']} has the highest {word}?" if g["product"].nunique() > 1 else f"Which {ctx['place']} has the highest {word}?" if g["region"].nunique() > 1 else f"When {'were' if word.endswith('s') else 'was'} {word} highest?")
    return [*out, f"What will {word} be next week?"][:4]


def _kind(a: Asked):
    q = a.q
    if a.has("except|excluding|exclude|without|apart from|ignoring|not including"):
        raise Unsure("I cannot leave things out of a question yet. Ask me about one name at a time.")
    if re.search(r"\b(?:more|less|over|under|above|below|fewer|greater|higher|lower)(?: than)? £? ?\d", q):
        raise Unsure("I cannot pick out figures above or below a number yet. Ask me for the top 10 instead.")
    if len(re.findall(r"\b\d{1,2}(?:st|nd|rd|th)?\s(?:of\s)?(?:" + "|".join(m[:3] for m in MONTHS) + ")", q)) > 1:
        raise Unsure("I can look at one date at a time. Ask me about one week, or name two months to compare.")
    named_months = [i for i, m in enumerate(MONTHS, 1) if re.search(rf"\b(?:{m}|{m[:3]})\b", q) and m != "may" or m == "may" and re.search(r"\b(?:in|of|and|to|with|from|vs) may\b|\bmay (?:and|to|with|vs)\b", q)]
    if len(named_months) > 1:
        return "compare", lambda: months(a, named_months)
    pct = re.search(r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent)", q)
    named = len(a.products) + len(a.regions)
    if a.has("what if|if we|if i|if the|if our|would happen|suppose") and pct:
        return "what if", lambda: suppose(a, float(pct[1]))
    if a.has("next week|next month|next year|next quarter|forecast|forecasts|predict|prediction|expect|will|next \\w+ weeks"):
        return "forecast", lambda: forecast(a)
    if a.has("what should|what do i do|what can i do|what to do|next step|focus|priority|advice|recommend|needs me|need attention|needs attention|biggest problem|main problem|everything ok|everything okay|everything fine|all ok"):
        return "advice", lambda: advice(a)
    if a.has("why|reason|reasons|cause|causes|caused|how come|explain|what happened|whats happened|whats behind"):
        return "why", lambda: why(a)
    if (len(a.products) > 1 or len(a.regions) > 1) and not a.has("together|combined|total"):
        return "compare", lambda: compare(a)
    if a.has("when|which week|what week|best week|worst week|busiest week|quietest week"):
        return "when", lambda: when_was(a)
    if a.has("average price|price per|per trip|per unit|per order|each cost|how much is each|average fare|prices?|per appointment"):
        return "price", lambda: price(a)
    ranks = a.has(f"which|what|who|where|list|top|best|worst|biggest|show|any|{_stem(a.ctx['item'])}s?|{_stem(a.ctx['place'])}s?")
    if ranks and a.has("highest|most|top|best|biggest|largest|longest|popular|bestselling|leading") and not a.has(f"{UP}|{DOWN}|doing|performing|improved") and not len(a.products) == 1:
        return "ranking", lambda: biggest(a, a.m["good"] == "up" or not a.has("best"))
    if ranks and a.has("lowest|least|smallest|fewest|shortest") and not len(a.products) == 1:
        return "ranking", lambda: biggest(a, False)
    if ranks and not named and a.has(f"which|worst|best|list|any|{_stem(a.ctx['item'])}s?|{_stem(a.ctx['place'])}s?|where|what (?:got|went|is|are|has)") and a.has(f"{UP}|{DOWN}|worst|worse|best|better|problem|problems|doing|performing|improved"):
        if a.has("worst|worse|problem|problems|badly"):
            return "movers", lambda: movers(a, False)
        if a.has("better|best|well|improv\\w*"):
            return "movers", lambda: movers(a, True)
        up = a.has(UP)
        return "movers", lambda: movers(a, up == (a.m["good"] == "up"))
    if a.has(f"{UP}|{DOWN}|change|changed|changes|trend|trends|compared|doing|performing|going|compare|how is|how are|hows"):
        return "change", lambda: change(a)
    if a.said or named or a.has("how much|how many|total|sum|made|make|earn|earned|took|money|income|turnover"):
        return "amount", lambda: amount(a) if a.has("how much|how many|total|made|make|earn|earned|took|money|what|show|number of|income|turnover|in|average") or a.period() else change(a)
    return None, None


def answer(question: str, ctx: dict, rows: dict[str, pd.DataFrame]) -> tuple[dict, Asked | None]:
    """The answer, and the numbers behind it for Satya. `rows` holds every clean figure of each measure."""
    base = {"rows": [], "rows_title": "", "series": [], "look": None, "choices": [], "next": None, "page": None, "sure": None, "kind": "not sure", "mode": MODE, "notes": [], "about": ""}
    if re.fullmatch(r"\W*(?:hi|hello|hey|help|thanks|thank you|what can (?:you|i) (?:do|ask|answer)|who are you|good \w+)\b.{0,20}", question.strip().lower()):
        return {**base, **helps(None), "kind": "help"}, None
    try:
        a = Asked(question, ctx, rows)
        words = [w for w in a.tokens if w in {_stem(k) for k in ABSENT}]
        have = {w for m in ctx["measures"] for w in _words(m["name"])}
        for w in words:
            if w not in have and not a.products and not a.regions:
                thing = next(v for k, v in ABSENT.items() if _stem(k) == w)
                raise Unsure(f"Your file has no figures for {thing}, so I cannot answer that. It has: {', '.join(m['name'].lower() for m in ctx['measures'])}.{ELSEWHERE.get(thing, '')}")
        if a.has(DAYS) and not a.has("what should|needs me|focus"):
            raise Unsure("Your figures are for whole weeks, so I cannot see single days or hours. Ask me about a week instead.")
        if strange := a.strangers():
            names = [n for n in dict.fromkeys([*a.live["region"], *a.live["product"]]) if n != "All"]
            raise Unsure(f"I could not find \"{strange[0]}\" in this file. I know these names: {', '.join(names[:6])}{' and more' if len(names) > 6 else ''}.")
        kind, work = _kind(a)
        if not work:
            raise Unsure("I am not sure what you mean, so I will not guess. Try one of these questions.", ideas(ctx, rows))
        out = {**base, **work(), "kind": kind}
    except Unsure as e:
        return {**base, "answer": e.text, "choices": e.choices}, None
    for p in a.products:
        if p in (ctx.get("leave_out") or {}):
            a.notes.append(f"{p} is left out of the totals ({ctx['leave_out'][p]}).")
    if a.left_out and not a.products:
        a.notes.append(f"Left out: {'; '.join(f'{k} ({why})' for k, why in a.left_out.items())}.")
    return {**out, "notes": a.notes, "about": a.m["name"], "measure": a.m}, a
