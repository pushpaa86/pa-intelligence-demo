"""The morning page: one look across every floor, with what needs a person first.
It only gathers what the team already works out, and it leaves the example files out."""

import json
from datetime import date, datetime

from sqlalchemy import func

from app import connect, faults, shopify
from app.agents.analyst import _headline, _tiny, _tone, totals
from app.agents.manager import label, review
from app.agents.tester import BACKUP_DAYS, OLD_DAYS
from app.data_pipeline import _periods, _usable, all_rows, weekly_table
from app.db import Experiment, LoadedData, QualityReport, SessionLocal, WeeklyRecord
from app.importer import context
from app.rooms import ROOMS, _current
from app.sectors import each_week, show
from app.seed import EXAMPLES
from app.team import LONDON
from app.versions import last_backup

TRY_DAYS = 14  # after this, ask how an action went
_EXAMPLE_NAMES = {e[2] for e in EXAMPLES.values()}


def _days(n: int) -> str:
    return f"{n} {'day' if n == 1 else 'days'}"


def _card(kind: str, i: dict, table, m: dict, key: str, name: str, checked: int) -> dict:
    """One change as a card: what moved, by how much, and how the team knows."""
    earlier, recent = _periods(_usable(table[(table["region"] == i["region"]) & (table["product"] == i["product"])], m))
    before, now = float(earlier["value"].mean()), float(recent["value"].mean())
    n, w = len(recent), len(earlier)
    weeks = f"the latest {n} weeks" if n > 1 else "the latest week"
    return {"id": f"{key}|{i['region']}|{i['product']}|{kind}", "kind": kind, "room": key, "floor": name, "region": i["region"], "product": i["product"],
            "title": f"{label(i['product'], i['region'])}: {show(abs(i['change']), m)}{each_week(m)} {'less' if i['change'] < 0 else 'more'}",
            "text": f"{m['name']} went from {show(before, m)} to {show(now, m)}{each_week(m)} on average ({i['pct_change']:+}%).",
            "how": [f"Dhara added up the figures for each week, up to the week of {table['date'].max():%Y-%m-%d}.",
                    f"Netra compared {weeks} with the {w} {'week' if w == 1 else 'weeks'} before, for {checked} {'item' if checked == 1 else 'items'}.",
                    "This one " + {"act": "fell far enough, for long enough, to need you now." if i["change"] < 0 else "rose far enough, for long enough, to need you now.",
                                   "watch": "got worse by 5% or more, so it is worth watching.", "good": "improved the most."}[kind],
                    "The reason is not known yet. Ask the team to look into it."]}


def _floor(session, loaded: LoadedData, today: date) -> tuple[dict, list[dict], list[dict]]:
    """One floor's line and main number, what on it needs a person, and its cards."""
    key, name = loaded.room, ROOMS[loaded.room]["name"]
    needs, cards, number = [], [], None

    def need(rank, text, card=False):
        needs.append({"rank": rank, "room": key, "floor": name, "text": text, "card": card})
    ctx = context()
    m, left = ctx["measure"], ctx.get("leave_out") or {}
    rows = all_rows(m["key"], left)
    line, tone, pick = "There are too few weeks to compare yet.", "same", None
    if not rows.empty and rows["date"].nunique() >= 2:
        t = totals(rows, m)
        line, tone = _headline(t, m), _tone(t["now"] - t["before"], m, (t["now"] - t["before"]) / t["before"] * 100 if t["before"] > 0 else None)
        tone = "small" if _tiny(t, m) else tone
        pct = round((t["now"] - t["before"]) / t["before"] * 100, 1) if t["before"] > 0 and tone != "small" else None
        number = {"name": m["name"], "value": show(t["now"], m), "weeks": t["weeks"], "series": [w["value"] for w in t["series"]],
                  "change": None if pct is None else "No change" if abs(pct) < 1 else f"{'Up' if pct > 0 else 'Down'} {abs(pct)}%"}
        table = weekly_table(m["key"])
        found = review(table, m, left)
        pick = found["pick"]
        solid = [i for i in found["problems"] if not i["small_numbers"]][:3]
        cards = [_card("act" if i["status"] == "urgent" else "watch", i, table, m, key, name, found["checked"]) for i in solid]
        if found["best"]:
            cards.append(_card("good", found["best"], table, m, key, name, found["checked"]))
        if pick and pick["status"] == "watch":  # a good total must not hide this
            line += (f" To watch: {label(pick['product'], pick['region'])}, {show(abs(pick['change']), m)}{each_week(m)} "
                     f"{'less' if pick['change'] < 0 else 'more'} ({pick['pct_change']:+}%).")
    if pick and pick["status"] == "urgent":
        side = "less" if pick["change"] < 0 else "more"
        need(2, f"{label(pick['product'], pick['region'])} is the most urgent change: {show(abs(pick['change']), m)}{each_week(m)} {side} "
                f"({pick['pct_change']:+}%). Start a review to look into it.", card=bool(cards))
    latest = session.query(func.max(WeeklyRecord.date)).filter(WeeklyRecord.room == key).scalar()
    age = max((today - latest).days - 6, 0) if latest else None
    if age is not None and age > OLD_DAYS:
        need(3, f"The latest week ended {_days(age)} ago. Please add newer figures.")
    for e in session.query(Experiment).filter(Experiment.room == key, Experiment.status == "doing"):
        tried = (today - e.started).days
        if tried >= TRY_DAYS:
            need(4, f"You have been trying \"{e.action.rstrip('.')}\" for {_days(tried)}. Please say how it went.")
    return {"room": key, "name": name, "line": line, "tone": tone, "age": age, "number": number}, needs, cards


def page(allowed: set, now: datetime | None = None, office: bool = True) -> dict:
    """`allowed` is the floors this person may see. `office` adds what concerns the whole office."""
    now = now or datetime.now(LONDON).replace(tzinfo=None)
    today, floors, needs, cards = now.date(), [], [], []
    session = SessionLocal()
    try:
        for loaded in sorted(session.query(LoadedData).all(), key=lambda r: list(ROOMS).index(r.room) if r.room in ROOMS else -1):
            if loaded.room not in ROOMS or loaded.room not in allowed or loaded.sample or (loaded.name in _EXAMPLE_NAMES and not loaded.private):
                continue
            token = _current.set(loaded.room)
            try:
                line, wants, more = _floor(session, loaded, today)
            finally:
                _current.reset(token)
            floors.append(line)
            needs += wants
            cards += more
        if office and "quality" in allowed:
            r = session.query(QualityReport).order_by(QualityReport.id.desc()).first()
            failed = [c["name"] for c in json.loads(r.report)["checks"] if c["status"] == "fail"] if r else []
            if failed:
                needs.append({"rank": 1, "room": "quality", "floor": ROOMS["quality"]["name"],
                              "text": f"Pariksha's latest test failed: {', '.join(failed[:3])}. Do not trust the advice until this is fixed."})
    finally:
        session.close()
    shop = shopify.status()
    if shop["on"] and shop["problem"] and shop["floor"] in allowed:
        needs.append({"rank": 3, "room": shop["floor"], "floor": ROOMS[shop["floor"]]["name"], "text": f"The shop could not be read. {shop['problem']}"})
    needs += connect.needs(allowed)
    broken = sum(f["times"] for f in faults.unseen(allowed))
    if broken:
        needs.append({"rank": 0, "room": None, "floor": "The app", "text": f"The app hit a problem {'once' if broken == 1 else f'{broken} times'}. The details are at the top of the page."})
    if office and floors:
        last = last_backup()
        old = (today - date.fromisoformat(last[:10])).days if last else None
        if old is None or old > BACKUP_DAYS:
            needs.append({"rank": 5, "room": None, "floor": "The office",
                          "text": ("No backup has been downloaded yet." if old is None else f"The last backup is {_days(old)} old.") + " Open \"File history and backup\" on any floor with figures."})
    needs.sort(key=lambda n: n["rank"])
    hello = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
    count = len(needs)
    summary = "Nothing needs you today." if not count else f"{count} {'thing needs' if count == 1 else 'things need'} you."
    text = "\n".join([f"PA Intelligence, {now.day} {now:%B %Y}", summary, *(f"- {n['floor']}: {n['text']}" for n in needs), "",
                      *(f"{f['name']}: {f['line']}" for f in floors)]).strip()
    return {"hello": hello, "date": today.isoformat(), "summary": summary, "needs": [{k: v for k, v in n.items() if k != "rank"} for n in needs],
            "floors": floors, "cards": sorted(cards, key=lambda c: ("act", "watch", "good").index(c["kind"])), "text": text}
