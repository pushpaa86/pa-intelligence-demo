"""Quality tester agent: gives the team practice files whose right answer is known, and
reports what passed. She uses made-up files only. For real rooms she looks at nothing
but the date of the latest week. She never changes anything."""

import csv
import io
import random
from datetime import date, datetime, timedelta

import pandas as pd

from app import web
from app.agents import analyst, answerer, operations, social, sector, voice
from app.agents.checker import check, check_report
from app.agents.forecaster import forecast_next_period
from app.agents.llm import with_backup
from app.agents.manager import review
from app.agents.planner import biggest_problem, what_if
from app.data_pipeline import find_change
from app.importer import ImportProblem, convert, read_csv, read_excel

OLD_DAYS = 21
BACKUP_DAYS = 14


def _file(columns: list[str], rows: list[list]) -> str:
    out = io.StringIO()
    csv.writer(out).writerows([columns, *rows])
    return out.getvalue()


def _weeks(n: int = 8) -> list[str]:
    return [(date(2026, 9, 7) + timedelta(weeks=i)).isoformat() for i in range(n)]


def _table(text: str, measure: str):
    data = convert(read_csv(text))
    m = next(x for x in data.profile["measures"] if x["key"] == measure)
    return data, data.weekly[data.weekly["measure"] == measure].drop(columns="measure"), m


def _shop_file() -> str:
    return _file(["date", "product", "region", "units", "revenue"],
                 [[w, p, "UK", v, v * 10] for i, w in enumerate(_weeks())
                  for p, v in (("Tea", 100), ("Mugs", 100 if i < 4 else 50), ("Cups", 80 + i % 2))])


def shop():
    _, table, m = _table(_shop_file(), "sales")
    pick = review(table, m)["pick"]
    return pick and (pick["product"], pick["pct_change"], pick["status"]) == ("Mugs", -50.0, "urgent"), \
        "Mugs were made to fall 50%. The team chose Mugs."


def transport():
    text = _file(["week starting", "service", "area", "trips", "total fares", "cancelled trips", "late pickups"],
                 [[w, "Airport", a, 100, 5000, c, 2] for i, w in enumerate(_weeks())
                  for a, c in (("Leeds", 2), ("Luton", 2 if i < 4 else 15))])
    data, table, m = _table(text, "cancelled")
    pick = review(table, m)["pick"]
    keys = {"trips", "cancelled", "late"}
    rows = [{"measure": r.measure, "product": r.product, "region": r.region, "date": r.date.date(), "value": r.value}
            for r in data.weekly.itertuples() if r.measure in keys]
    advice = operations.plan(rows, keys, [])["suggestion"]
    return pick and pick["region"] == "Luton" and "Luton" in advice["why"], \
        "Cancelled trips were made to rise in Luton. The team and Gati both found Luton."


def health():
    text = _file(["week starting", "clinic", "site", "appointments", "waiting time"],
                 [[w, c, "North", 100, v] for i, w in enumerate(_weeks())
                  for c, v in (("Eyes", 10), ("Hearing", 10 if i < 4 else 14))])
    _, table, m = _table(text, "wait")
    pick = review(table, m)["pick"]
    return pick and pick["product"] == "Hearing" and pick["status"] == "urgent", \
        "Waiting times were made to rise at the Hearing clinic. The team knew that a rise is bad news."


def finished_report():
    _, table, m = _table(_shop_file(), "sales")
    page = analyst.write(table, table, m, forecast_next_period([]), None, [])
    rows = [{**r, "date": r["date"].date()} for r in table.to_dict("records")]
    good = check_report(page, rows, m)["passed"]
    page["tiles"][0]["change"] += 1
    return good and page["totals"]["now"] == 9220 and page["moves"][0]["name"] == "Mugs, UK" and not check_report(page, rows, m)["passed"], \
        "Pushpanjali's report gave the right total, and a wrong number put in on purpose was stopped."


def planning():
    _, table, m = _table(_shop_file(), "sales")
    r = what_if(table, m, "UK", "Tea", -10, 25)
    lost = biggest_problem(table, m, "UK", "Mugs")["gain"]
    return (r["now"], r["then"]) == (1000, 1125) and "20.0%" in r["balance"] and lost == 500, \
        "Kalpana worked out a price rise, and what a recovery is worth, to the pound."


def questions():
    data, table, m = _table(_shop_file(), "sales")
    ctx = {**data.profile, "measure": m}
    ask = lambda q: answerer.answer(q, ctx, {"sales": table})[0]
    total, fall, unknown = ask("How much did Mugs make in the latest 4 weeks?"), ask("Why did sales fall?"), ask("How much profit did we make?")
    return "£2,000" in total["answer"] and fall["look"] == {"region": "UK", "product": "Mugs"} and unknown["kind"] == "not sure", \
        "Uttara gave the right total, found the item that fell, and said so when the file could not answer."


def posts():
    luck, now = random.Random(5), datetime(2026, 12, 20, 12)
    page = [{"posted": now - timedelta(days=3 + i), "title": "x", "topic": t, "seconds": 30.0, "views": float(round(luck.uniform(700, 1300) * (4 if t == "Snacks" else 1))), **dict.fromkeys(("likes", "comments", "saves", "shares", "follows", "watched"))}
            for i, t in enumerate(luck.choice(["Snacks", "Sweets", "Tips"]) for _ in range(60))]
    plain = [{**p, "views": float(round(luck.uniform(700, 1300)))} for p in page]
    found, quiet = social.study(page, now), social.study(plain, now)
    return found["suggestion"]["topic"] == "Snacks" and not social.check(found, page, now) and not any(c["verdict"] == "clear" for c in quiet["compared"]), \
        "Chitra found the topic that does better, and stayed quiet when every topic was the same."


def calm():
    text = _file(["date", "product", "units", "revenue"], [[w, "Tea", 10, 100 + i % 2] for i, w in enumerate(_weeks())])
    _, table, m = _table(text, "sales")
    return review(table, m)["pick"] is None, "Nothing changed in this file, and the team did not invent a problem."


def forecasts():
    def next_after(values):
        return forecast_next_period([{"date": "", "value": v} for v in values])["forecast"]
    return next_after([100 + 10 * i for i in range(20)]) == 300 and next_after([100, 200] * 10) == 150, \
        "A steady rise and a zigzag were both forecast correctly."


def false_number():
    _, table, m = _table(_shop_file(), "sales")
    d = find_change(table, "UK", "Mugs", m)
    good = check(d, {"explanation": "Mugs fell 50% from £1,000 to £500 a week."}, m["unit"])
    bad = check(d, {"explanation": "Mugs fell 50% from £1,000 to £777 a week."}, m["unit"])
    return good["passed"] and not bad["passed"], "Satya accepted the true figures and caught a false £777."


def reviews():
    known = [("The staff were rude and the food was cold.", "negative"), ("Broken after two days, a waste of money.", "negative"),
             ("Terrible service, we waited an hour.", "negative"), ("Excellent quality and very comfortable.", "positive"),
             ("Great value, I love it and would buy it again.", "positive"), ("Lovely friendly staff and delicious food!", "positive")]
    right = sum(voice.feeling(t) == f for t, f in known)
    return right == len(known), f"Bhavna read {right} of {len(known)} plain reviews correctly."


def broken_files():
    files = ["", "hello", "date,product\n2026-01-05,Tea\n", "product,revenue,units\nTea,5,1\n",
             "date,product,units,revenue\nnever,Tea,x,y\n", "date,product,units,revenue\n2026-01-05,Tea,1,5\n"]
    refused = 0
    for text in files:
        try:
            convert(read_csv(text))
        except ImportProblem:
            refused += 1
    try:
        read_excel(b"this is not Excel")
    except ImportProblem:
        refused += 1
    return refused == len(files) + 1, f"{refused} of {len(files) + 1} broken files were refused with a clear message."


def private_details():
    text = voice.hide_private("Write to sam@example.com or +44 7700 900123, or see www.example.com, thanks @sam")
    return not any(x in text for x in ("sam@", "7700", "www.", "@sam")), "Emails, phone numbers, links and @names were hidden."


def private_data():
    asked = []
    with_backup(lambda: asked.append(1) or {}, lambda: {"mode": "rules"}, private=True)
    return not asked, "Private figures were not sent to the outside AI."


class CannotTest(RuntimeError):
    """Something outside the app stopped the test, so it neither passed nor failed."""


def official_figures():
    try:
        web.get_json(f"{sector.ONS}{sector.SERIES['general'][1]}/data")
        return True, "The ONS website answered."
    except web.NoAnswer as e:
        raise CannotTest("The ONS website did not answer. Khoj cannot compare until it does.") from e


CHECKS = [("Finds a fall in shop sales", shop), ("Finds cancelled trips", transport), ("Finds longer waiting times", health),
          ("Finished report is right", finished_report),
          ("What-if sums are right", planning),
          ("Answers typed questions", questions),
          ("Studies reels and videos", posts),
          ("Stays quiet when nothing changed", calm), ("Forecasts known patterns", forecasts), ("Catches a false number", false_number),
          ("Reads plain reviews", reviews), ("Refuses broken files", broken_files), ("Hides personal details", private_details),
          ("Keeps private figures inside", private_data), ("Official figures are reachable", official_figures)]


def freshness(rooms: list[dict], today: date) -> list[dict]:
    """`rooms` holds a name and the start of the latest week. Examples are old on purpose, so they are not sent here."""
    out = []
    for r in rooms:
        age = (today - r["latest"]).days - 6
        out.append({"name": f"Fresh figures: {r['name']}", "status": "warn" if age > OLD_DAYS else "pass",
                    "detail": f"The latest week ended {max(age, 0)} days ago." + (" Please add newer figures." if age > OLD_DAYS else "")})
    return out


def backup_check(last: str | None, today: date) -> dict:
    age = (today - date.fromisoformat(last[:10])).days if last else None
    if age is None:
        status, detail = "warn", "No backup has been downloaded yet. Open \"File history and backup\" and keep a copy on your own computer."
    else:
        status = "warn" if age > BACKUP_DAYS else "pass"
        detail = f"The last backup was downloaded {age} {'day' if age == 1 else 'days'} ago." + (" Please download a new one." if age > BACKUP_DAYS else "")
    return {"name": "A recent backup exists", "status": status, "detail": detail}


def run(rooms: list[dict], failed_tasks: int, today: date | None = None, backup: str | None = None, broke: int = 0) -> dict:
    results = []
    for name, test in CHECKS:
        try:
            ok, detail = test()
            status = "pass" if ok else "fail"
            if not ok:
                detail = "The answer was not the expected one."
        except CannotTest as e:
            status, detail = "warn", str(e)
        except Exception as e:  # a crash is a result to report, never to hide
            status, detail = "fail", f"It stopped with an error: {type(e).__name__}."
        results.append({"name": name, "status": status, "detail": detail})
    results += freshness(rooms, today or date.today())
    if rooms:  # only real figures need a backup
        results.append(backup_check(backup, today or date.today()))
    results.append({"name": "No failed tasks today", "status": "warn" if failed_tasks else "pass",
                    "detail": f"{failed_tasks} of today's tasks failed. See the daily log on each floor." if failed_tasks else "Every task the agents started today was finished."})
    results.append({"name": "The app did not break today", "status": "warn" if broke else "pass",
                    "detail": f"{broke} {'kind' if broke == 1 else 'kinds'} of error today. The details are at the top of the page." if broke else "No errors were noted today."})
    count = {s: sum(r["status"] == s for r in results) for s in ("pass", "warn", "fail")}
    if count["fail"]:
        summary = f"{count['fail']} of {len(results)} checks failed. Please fix these before you trust the advice."
    elif count["warn"]:
        summary = f"No check failed. {count['warn']} of {len(results)} {'needs' if count['warn'] == 1 else 'need'} your attention."
    else:
        summary = f"All {len(results)} checks passed."
    return {"checks": results, "count": count, "summary": summary, "mode": "Known answers and plain rules (no AI)"}
