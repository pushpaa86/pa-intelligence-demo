"""Chitra studies posts. Views jump by luck: one reel can get a hundred times the next. So she
compares middle values, shuffles the posts to see how often luck alone gives the same gap, and
asks for more the more things she looks at. What does not pass is called "no clear difference".

Nothing here proves a cause. That is why she ends with one thing to test."""

import random
import re
from datetime import datetime, timedelta
from math import log
from statistics import median

SETTLE = timedelta(hours=48)  # views of newer posts are still climbing
LEAST = 20  # posts needed before she suggests from a pattern
YEAR = timedelta(days=365)  # a page changes; older posts are kept but not compared
GROUP = 5  # posts needed on each side of a comparison
SHUFFLES = 4000
CLEAR, MAYBE, SIZE = 0.05, 0.10, 1.3
TEST = 5  # posts in one test
MODE = "Middle values and shuffle tests (no AI). Your posts never leave the app."
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
RATES = [("likes", "likes", 100), ("saves", "saves", 1000), ("shares", "shares", 1000), ("follows", "new followers", 1000)]


def _length(s: float) -> str:
    return "under 15 seconds" if s < 15 else "15 to 30 seconds" if s < 30 else "30 to 45 seconds" if s < 45 else "45 to 90 seconds" if s < 90 else "over 90 seconds"


def _part(h: int) -> str:
    return "night (midnight to 6)" if h < 6 else "morning (6 to 12)" if h < 12 else "afternoon (12 to 5)" if h < 17 else "evening (5 to midnight)"


def _q(values: list[float], p: float) -> float:
    v = sorted(values)
    at = (len(v) - 1) * p
    low = int(at)
    return v[low] + (v[min(low + 1, len(v) - 1)] - v[low]) * (at - low)


def chance(a: list[float], b: list[float], seed: int = 7) -> float:
    """How often a random split of the same posts gives a gap at least this big. Logs, so that one huge post does not decide it."""
    x = [log(v + 1) for v in a + b]
    n, total = len(a), sum(x)
    gap = lambda s: abs(s / n - (total - s) / (len(x) - n))
    real, luck = gap(sum(x[:n])), random.Random(seed)
    return (1 + sum(gap(sum(luck.sample(x, n))) >= real - 1e-12 for _ in range(SHUFFLES))) / (SHUFFLES + 1)


def _when(group: list[dict], rest: list[dict]) -> float:
    """0.5: made over the same days as the rest. Near 0 or 1: all earlier or all later."""
    wins = sum((g["posted"] > r["posted"]) + 0.5 * (g["posted"] == r["posted"]) for g in group for r in rest)
    return wins / (len(group) * len(rest))


def compare(posts: list[dict], timed: bool = True) -> list[dict]:
    """Every group with enough posts against all the others."""
    kinds = {"topic": lambda p: p["topic"] or None, "length": lambda p: _length(p["seconds"]) if p["seconds"] else None,
             "day": lambda p: "weekend" if p["posted"].weekday() > 4 else "weekday",
             "time": lambda p: _part(p["posted"].hour) if timed else None,
             "title": lambda p: ("a question in the caption" if "?" in p["title"] else "no question in the caption") if p["title"] else None}
    out = []
    for kind, of in kinds.items():
        known = [p for p in posts if of(p)]
        names = sorted({of(p) for p in known})
        for name in names[:1] if len(names) == 2 else names:  # two groups are one comparison
            group, rest = [p for p in known if of(p) == name], [p for p in known if of(p) != name]
            if len(group) < GROUP or len(rest) < GROUP:
                continue
            a, b = [p["views"] for p in group], [p["views"] for p in rest]
            if len(names) == 2 and median(a) < median(b):
                name, group, rest, a, b = names[1], rest, group, b, a
            out.append({"kind": kind, "name": name, "posts": len(a), "others": len(b), "middle": median(a), "middle_others": median(b),
                        "times": round((median(a) + 1) / (median(b) + 1), 2), "chance": chance(a, b), "when": round(_when(group, rest), 2)})
    # The more comparisons, the more often one looks good by luck. Holm's rule pays for that.
    left = len(out)
    worst = 0.0
    for c in sorted(out, key=lambda c: c["chance"]):
        worst = max(worst, min(1.0, c["chance"] * left))
        c["fair_chance"], left = round(worst, 4), left - 1
    for c in out:
        big = c["times"] >= SIZE or c["times"] <= 1 / SIZE
        apart = not 0.15 <= c["when"] <= 0.85
        c["verdict"] = "clear" if big and c["fair_chance"] <= CLEAR and not apart else "maybe" if big and c["chance"] <= MAYBE else "none"
        c["note"] = ("These posts are almost all " + ("newer" if c["when"] > 0.85 else "older") + " than the others, so the page may have changed rather than this.") if apart and big else ""
        c["chance"] = round(c["chance"], 4)
    return sorted(out, key=lambda c: (("clear", "maybe", "none").index(c["verdict"]), -c["times"]))


def looked_at(posts: list[dict], now: datetime) -> list[dict]:
    """Settled posts of the last 12 months, or all settled posts when there are too few of those."""
    settled = [p for p in posts if now - p["posted"] >= SETTLE]
    recent = [p for p in settled if now - p["posted"] <= YEAR]
    return recent if len(recent) >= LEAST else settled


def topics(posts: list[dict]) -> list[dict]:
    out = []
    for name in sorted({p["topic"] for p in posts if p["topic"]}):
        g = [p for p in posts if p["topic"] == name]
        row = {"name": name, "posts": len(g), "known": sum(p["likes"] is not None for p in g), "middle": median(p["views"] for p in g), "best": max(p["views"] for p in g)}
        for key, _, per in RATES:
            seen = [p for p in g if p[key] is not None]
            views = sum(p["views"] for p in seen)
            row[key] = round(sum(p[key] for p in seen) / views * per, 2) if views else None
        out.append(row)
    return sorted(out, key=lambda r: -r["middle"])


def next_post(posts: list[dict]) -> dict | None:
    """Half of the posts land in this range. Checked by hiding each post and guessing it from the 20 before."""
    v = [p["views"] for p in posts]
    if len(v) < 10:
        return None
    spread = lambda past: (_q(past, 0.25), _q(past, 0.75))
    tries = [(spread(v[max(0, i - 20):i]), v[i]) for i in range(10, len(v))]
    low, high = spread(v[-20:])
    return {"low": low, "high": high, "middle": median(v[-20:]), "tested": len(tries), "inside": sum(a <= x <= b for (a, b), x in tries)}


def judge(test: dict, posts: list[dict], now: datetime) -> dict:
    """Did the test work? Only settled posts made after it started count."""
    since = [p for p in posts if p["posted"] >= test["started"]]
    mine = [p["views"] for p in since if now - p["posted"] >= SETTLE and (not test["topic"] or p["topic"] == test["topic"])]
    before = [p["views"] for p in posts if p["posted"] < test["started"]][-20:]
    out = {"made": len(since), "ready": len(mine), "needed": TEST, "before": median(before) if before else None, "after": median(mine) if mine else None, "result": "doing"}
    if len(mine) >= TEST and len(before) >= GROUP:
        p = chance(mine, before)
        up = (out["after"] + 1) / (out["before"] + 1)
        out |= {"times": round(up, 2), "chance": round(p, 3), "result": "worked" if up >= SIZE and p <= MAYBE else "worse" if up <= 1 / SIZE and p <= MAYBE else "same"}
    return out


def suggest(found: list[dict], rows: list[dict], n: int) -> dict:
    """One thing to change, and everything else the same."""
    if n < LEAST:
        return {"kind": "more", "name": "", "action": f"Post {LEAST - n} more first. With {n} posts, any pattern could be luck.", "why": f"I need at least {LEAST} posts that are 2 days old or more.", "topic": ""}
    good = [c for c in found if c["verdict"] != "none" and c["times"] > 1 and not c["name"].startswith("no ")]
    how = {"topic": "about \"{}\"", "length": "{} long", "day": "on a {}", "time": "in the {}", "title": "with {}"}
    if good:
        c = next((c for c in good if c["verdict"] == "clear"), good[0])
        name = c["name"].split(" (")[0] if c["kind"] == "time" else c["name"].replace("under 15", "under 15") if c["kind"] == "length" else c["name"]
        what = how[c["kind"]].format(name) if not (c["kind"] == "length" and name.startswith(("under", "over"))) else name
        why = f"Posts {what} had {c['times']} times the views of your others: {c['middle']:,.0f} against {c['middle_others']:,.0f} for the middle post."
        why += " This passed the luck test." if c["fair_chance"] <= CLEAR else " It may still be luck, so test it."
        return {"kind": c["kind"], "name": c["name"], "action": f"Make your next {TEST} posts {what}. Keep everything else the same.", "why": (why + " " + c["note"]).strip(), "topic": c["name"] if c["kind"] == "topic" else ""}
    fans = [r for r in rows if r["posts"] >= GROUP and r["follows"]]
    if len(fans) > 1:
        r = max(fans, key=lambda r: r["follows"])
        return {"kind": "topic", "name": r["name"], "topic": r["name"], "action": f"Make your next {TEST} posts about \"{r['name']}\". Keep everything else the same.",
                "why": f"No group clearly gets more views. This one brings the most new followers: {r['follows']} for every 1,000 views."}
    return {"kind": "open", "name": "", "topic": "", "action": f"Pick one topic for your next {TEST} posts, so that it can be compared.", "why": "No group is clearly better yet, and your posts have too few with the same topic."}


def study(posts: list[dict], now: datetime, timed: bool = True, test: dict | None = None) -> dict:
    """`now` is when the figures were taken, not today."""
    settled = looked_at(posts, now)
    if not settled:
        return {"posts": len(posts), "settled": 0, "suggestion": suggest([], [], 0), "mode": MODE, "confidence": "low", "headline": "These posts are less than 2 days old, so their views are still climbing."}
    views = [p["views"] for p in settled]
    total, top = sum(views), sorted(settled, key=lambda p: -p["views"])
    found, rows = compare(settled, timed), topics(settled)
    n3 = min(3, len(top))
    share = round(sum(p["views"] for p in top[:n3]) / total * 100) if total else 0
    rate = {}
    for key, name, per in RATES:
        seen = [p for p in settled if p[key] is not None]
        v = sum(p["views"] for p in seen)
        rate[key] = {"name": name, "per": per, "value": round(sum(p[key] for p in seen) / v * per, 2)} if v and sum(p[key] for p in seen) else None
    clear = [c for c in found if c["verdict"] == "clear"]
    sugg = suggest(found, rows, len(settled))
    weeks = max(1.0, min(4.0, (now - settled[0]["posted"]).days / 7))
    return {
        "posts": len(posts), "settled": len(settled), "new": sum(now - p["posted"] < SETTLE for p in posts), "older": sum(p["posted"] < settled[0]["posted"] for p in posts), "from": settled[0]["posted"].date().isoformat(), "to": posts[-1]["posted"].date().isoformat(),
        "headline": f"Your middle post gets {median(views):,.0f} views. Your top {n3} got {share}% of all views.",
        "middle": median(views), "total": total, "top_share": share, "rates": rate, "a_week": round(sum(now - p["posted"] <= timedelta(weeks=4) for p in posts) / weeks, 1),
        "top": [_short(p) for p in top[:5]], "topics": rows, "compared": found, "weak": [c["name"] for c in clear if c["times"] < 1 and c["kind"] == "topic"], "next": next_post(settled), "suggestion": sugg,
        "test": {**test, "started": test["started"].isoformat(), **judge(test, posts, now)} if test else None,
        "confidence": "high" if any((c["kind"], c["name"]) == (sugg["kind"], sugg["name"]) for c in clear) else "medium" if len(settled) >= LEAST else "low", "mode": MODE}


def _short(p: dict) -> dict:
    title = re.sub(r"\s*#\S+", "", p["title"]).strip() or p["title"]
    return {"title": title[:110] + ("…" if len(title) > 110 else ""), "topic": p["topic"], "posted": p["posted"].date().isoformat(), "views": p["views"], "likes": p["likes"], "follows": p["follows"]}


def check(out: dict, posts: list[dict], now: datetime) -> list[str]:
    """Satya's part: the figures again, written out the plain way."""
    settled = [p for p in posts if (now - p["posted"]).total_seconds() >= 48 * 3600]
    year = [p for p in settled if (now - p["posted"]).total_seconds() <= 365 * 86400]
    settled = year if len(year) >= 20 else settled
    wrong = []

    def middle(v):
        v = sorted(v)
        h = len(v) // 2
        return v[h] if len(v) % 2 else (v[h - 1] + v[h]) / 2
    if not settled:
        return wrong
    if out["middle"] != middle([p["views"] for p in settled]) or out["total"] != sum(p["views"] for p in settled):
        wrong.append("views")
    for r in out["topics"]:
        g = [p for p in settled if p["topic"] == r["name"]]
        if r["posts"] != len(g) or r["middle"] != middle([p["views"] for p in g]):
            wrong.append(r["name"])
        for key, _, per in RATES:
            if r[key] is not None:
                s = [(p[key], p["views"]) for p in g if p[key] is not None]
                if abs(r[key] - sum(a for a, _ in s) / sum(b for _, b in s) * per) > 0.0051:
                    wrong.append(f"{r['name']} {key}")
        for c in out["compared"]:
            if c["kind"] == "topic" and c["name"] == r["name"] and (c["middle"] != r["middle"] or c["posts"] != len(g)):
                wrong.append(c["name"])
    return wrong
