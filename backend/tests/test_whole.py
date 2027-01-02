from datetime import date, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import posts, reviews, side
from app.agents.whole import report
from app.db import LoadedData, Note, Post, PostFile, Review, ReviewFile, SessionLocal, SideFigure, WeeklyRecord
from app.main import app
from app.rooms import _current

END = date(2026, 12, 21)
WEEKS = [END - timedelta(weeks=i) for i in range(7, -1, -1)]
M = {"sales": {"key": "sales", "name": "Sales", "unit": "£", "good": "up", "how": "sum"}, "visits": {"key": "visits", "name": "Visits", "unit": "visits", "good": "up", "how": "sum"},
     "baskets": {"key": "baskets", "name": "Baskets", "unit": "baskets", "good": "up", "how": "sum"}, "late": {"key": "late", "name": "Late deliveries", "unit": "late deliveries", "good": "down", "how": "sum"}}
STEP = {"sales": "buy", "visits": "come", "baskets": "choose", "late": "happy"}


def sig(key, before, now, weeks=WEEKS):
    return {"id": key, "step": STEP[key], "source": key, "m": M[key], "weeks": dict(zip(weeks, [before] * 4 + [now] * 4))}


def test_it_finds_the_first_step_that_went_wrong():
    fewer = report([sig("sales", 1000, 700), sig("visits", 400, 280)], "sales")
    assert fewer["headline"] == "Sales went down 30%." and "Fewer people reached you" in fewer["why"] and fewer["checked"]
    page = report([sig("sales", 1000, 700), sig("visits", 400, 400), sig("baskets", 100, 60)], "sales")
    assert "As many people came" in page["why"] and "Baskets down 40%".lower() in page["why"].lower()
    till = report([sig("sales", 1000, 700), sig("visits", 400, 410)], "sales", "stock and prices")
    assert till["why"] == "As many people came, but fewer bought." and till["action"] == "Check stock and prices."


def test_it_says_when_it_cannot_see():
    out = report([sig("sales", 1000, 700)], "sales")
    assert "cannot see yet" in out["why"]
    old = report([sig("sales", 1000, 700), sig("visits", 400, 100, [w - timedelta(weeks=20) for w in WEEKS])], "sales")
    assert "cannot see yet" in old["why"] and old["steps"][1]["rows"][0]["state"] == "missing"  # other weeks are never compared


def test_rising_problems_come_first_and_cause_is_never_claimed():
    out = report([sig("sales", 1000, 700), sig("visits", 400, 400), sig("late", 20, 50)], "sales", "stock")
    assert out["action"] == "Look at the late deliveries first. Then: check stock." and "late deliveries up 150%" in out["why"]
    assert "does not prove" in out["note"] and "because" not in " ".join((out["headline"], out["why"], out["action"]))


def test_a_warning_shows_before_sales_move_and_small_numbers_are_not_judged():
    assert "Visits may follow" not in (w := report([sig("sales", 1000, 1000), sig("visits", 400, 200)], "sales"))["why"] and "Sales may follow later" in w["why"]
    assert report([sig("visits", 3, 1)], "visits")["headline"] == "Visits: too few to judge yet."
    assert report([], None)["headline"] == "There is nothing to join yet."


@pytest.fixture
def floor():
    c = TestClient(app, headers={"X-Room": "transport"})

    def wipe():
        s = SessionLocal()
        for t in (LoadedData, WeeklyRecord, SideFigure, Review, ReviewFile):
            s.query(t).filter(t.room == "transport").delete()
        for t in (Post, PostFile):
            s.query(t).filter(t.room == "social").delete()
        s.query(Note).filter(Note.key == "pages transport").delete()
        s.commit()
        s.close()
    wipe()
    yield c
    wipe()


def test_every_source_of_one_business_meets_in_one_report(floor):
    rows = "\n".join(f"{w},Airport,{100 if i < 4 else 60}" for i, w in enumerate(WEEKS))
    assert floor.post("/data/upload", json={"name": "Trips", "csv": f"Week starting,Service,Trips\n{rows}"}).status_code == 200
    token = _current.set("transport")
    try:
        side.save("Website visits (connected)", {"visits": {w: 300.0 for w in WEEKS}})
        low = [{"Review": "late", "Rating": 1, "Date": str(w + timedelta(days=d))} for i, w in enumerate(WEEKS) for d in range(3 if i < 4 else 7)]
        reviews.save(pd.DataFrame(low), "My reviews")
    finally:
        _current.reset(token)
    token = _current.set("social")
    try:
        posts.save(pd.DataFrame([{"Posted": f"{w} 18:30", "Title": "x", "Views": 5} for w in WEEKS]), "Reels", "Instagram")
    finally:
        _current.reset(token)
    out = floor.get("/whole").json()
    assert out["headline"] == "Trips went down 40%." and "As many people came" in out["why"] and "low reviews up 133.3%" in out["why"]
    assert out["pages"] == {"have": ["Instagram"], "chosen": []} and not out["steps"][0]["rows"]  # a page is only used once a person says it belongs here
    out = floor.post("/whole/pages", json={"pages": ["Instagram", "Made up"]}).json()
    assert out["pages"]["chosen"] == ["Instagram"] and out["steps"][0]["rows"][0]["name"] == "Instagram posts" and out["sources"] == 4
    assert TestClient(app, headers={"X-Room": "practice"}).get("/whole").json()["pages"]["chosen"] == []


def test_google_reviews_stay_out_until_google_agrees(floor):
    token = _current.set("transport")
    try:
        reviews.save(pd.DataFrame([{"Review": "x", "Rating": 1, "Date": "2026-12-22"}]), "Google reviews (connected)")
    finally:
        _current.reset(token)
    out = floor.get("/whole").json()
    assert "until Google agrees" in out["kept_out"] and not any(s["rows"] for s in out["steps"])
