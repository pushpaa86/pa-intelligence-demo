"""The morning page and the app's own faults."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import faults
from app.agents import manager
from app.db import Experiment, Fault, LoadedData, SessionLocal, WeeklyRecord
from app.main import app
from app.today import page

FLOOR = "transport"
client = TestClient(app, headers={"X-Room": FLOOR}, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def tidy():
    def empty():
        s = SessionLocal()
        s.query(Fault).delete()
        for t in (WeeklyRecord, LoadedData, Experiment):
            s.query(t).filter(t.room == FLOOR).delete()
        s.commit()
        s.close()
    empty()
    yield
    empty()


def load(last=50):
    rows = [(w, a, last if a == "East" and w >= 4 else 100) for w in range(8) for a in ("East", "West")]
    csv = "week,service,area,trips\n" + "\n".join(f"{date(2026, 10, 5) + timedelta(weeks=w)},Ride,{a},{n}" for w, a, n in rows)
    assert client.post("/data/upload", json={"name": "t", "csv": csv}).status_code == 200


def mine(p):
    return [n["text"] for n in p["needs"] if n["room"] == FLOOR]


def test_the_page_says_what_is_urgent_and_what_is_old():
    load()
    p = page({FLOOR}, datetime(2026, 12, 1, 9))
    line = next(f for f in p["floors"] if f["room"] == FLOOR)
    assert p["hello"] == "Good morning" and line["tone"] == "worse" and "went down 25.0%" in line["line"]
    assert len(mine(p)) == 1 and "Ride, East" in mine(p)[0] and "50 trips a week less (-50.0%)" in mine(p)[0]
    later = mine(page({FLOOR}, datetime(2027, 1, 20, 19)))
    assert any("ended 52 days ago" in t for t in later)


def test_quiet_figures_need_nobody():
    load(last=100)
    p = page({FLOOR}, datetime(2026, 12, 1, 9), office=False)
    assert p["needs"] == [] and p["summary"] == "Nothing needs you today."


def test_a_good_total_does_not_hide_a_fall():
    rows = [(w, a, n if w >= 4 else 100) for w in range(8) for a, n in (("East", 88), ("West", 150))]
    csv = "week,service,area,trips\n" + "\n".join(f"{date(2026, 10, 5) + timedelta(weeks=w)},Ride,{a},{n}" for w, a, n in rows)
    client.post("/data/upload", json={"name": "t", "csv": csv})
    p = page({FLOOR}, datetime(2026, 12, 1, 9), office=False)
    assert p["floors"][0]["tone"] == "better" and "To watch: Ride, East" in p["floors"][0]["line"]


def test_an_action_left_too_long_is_asked_about():
    load(last=100)
    s = SessionLocal()
    s.add(Experiment(room=FLOOR, agent="operations", focus="late", action="Call drivers early.", product="Ride", region="East", measure="", target=1, better="down", started=date(2026, 11, 10)))
    s.commit()
    s.close()
    assert any('"Call drivers early" for 21 days' in t for t in mine(page({FLOOR}, datetime(2026, 12, 1))))


def test_only_allowed_floors_and_no_examples_are_shown():
    load()
    assert [f["room"] for f in page({FLOOR, "practice"}, datetime(2026, 12, 1))["floors"]] == [FLOOR]  # practice holds an example
    assert FLOOR not in str(page({"practice"}, datetime(2026, 12, 1)))


def test_a_crash_is_noted_without_its_words(monkeypatch):
    load()
    def broken(*a, **k):
        raise ValueError("secret figure 12345")
    monkeypatch.setattr("app.routers.manager.review", broken)
    for _ in range(2):
        r = client.get("/manager/review")
        assert r.status_code == 500 and "12345" not in r.text and "figures are safe" in r.json()["detail"]
    out = client.get("/faults")
    f, = out.json()["faults"]
    assert (f["kind"], f["doing"], f["times"]) == ("ValueError", "GET /manager/review", 2) and f["place"].startswith("manager.py, line")
    assert "12345" not in out.text
    assert "hit a problem 2 times" in client.get("/today").json()["needs"][0]["text"]
    assert faults.since(datetime(2020, 1, 1)) == 1 and faults.unseen({"practice"}) == []
    assert client.post("/faults/seen", json={"ids": [f["id"]]}).json()["faults"] == []
    client.get("/manager/review")
    assert client.get("/faults").json()["faults"][0]["times"] == 1  # it is shown again
    assert manager.review is not broken


def test_the_browser_can_report_names_only():
    assert client.post("/faults/browser", json={"kind": "TypeError", "place": "the Report part"}).status_code == 200
    for bad in ({"kind": "Type Error £500", "place": "x"}, {"kind": "TypeError", "place": "sales were £500"}, {"kind": "TypeError", "place": "<b>"}):
        assert client.post("/faults/browser", json=bad).status_code == 422


def test_cards_say_what_moved_and_how_the_team_knows():
    load()
    p = page({FLOOR}, datetime(2026, 12, 1, 9), office=False)
    card, = p["cards"]
    assert card["kind"] == "act" and (card["product"], card["region"]) == ("Ride", "East")
    assert card["title"] == "Ride, East: 50 trips a week less" and "from 100 trips to 50 trips a week" in card["text"]
    assert "for 2 items" in " ".join(card["how"]) and "not known yet" in card["how"][-1]
    assert p["needs"][0]["card"] is True  # so the page does not say it twice
    number = p["floors"][0]["number"]
    assert number["value"] == "600 trips" and number["change"] == "Down 25.0%" and len(number["series"]) == 8


def test_good_news_and_things_to_watch_get_cards_too():
    rows = [(w, a, n if w >= 4 else 100) for w in range(8) for a, n in (("East", 88), ("West", 150))]
    csv = "week,service,area,trips\n" + "\n".join(f"{date(2026, 10, 5) + timedelta(weeks=w)},Ride,{a},{n}" for w, a, n in rows)
    client.post("/data/upload", json={"name": "t", "csv": csv})
    p = page({FLOOR}, datetime(2026, 12, 1, 9), office=False)
    assert [(c["kind"], c["region"]) for c in p["cards"]] == [("watch", "East"), ("good", "West")]
