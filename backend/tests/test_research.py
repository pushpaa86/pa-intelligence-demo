from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import web
from app.agents import season, sector, voice
from app.main import app

client = TestClient(app)
P = {"X-Room": "practice"}
M = {"key": "sales", "name": "Sales", "good": "up", "how": "sum", "unit": "£"}


def _series(start, values):
    d = date.fromisoformat(start)
    return [{"date": (d + timedelta(days=7 * i)).isoformat(), "value": v} for i, v in enumerate(values)]


def _ons(monkeypatch, values):
    months = [{"date": f"2026 {k}", "year": "2026", "value": str(v)} for k, v in values.items()]
    monkeypatch.setattr(web, "get_json", lambda url: {"months": months, "description": {"title": "Test index"}})


def test_calendar_knows_the_big_days():
    names = lambda d, c: {e["name"] for e in season.events(date.fromisoformat(d), c)}
    assert "Black Friday" in names("2026-11-23", "GB")
    assert {"Christmas Day", "Christmas Eve"} <= names("2026-12-21", "GB")
    assert "Diwali" in names("2026-11-02", "IN") and "Diwali" in names("2026-11-02", "GB")
    assert "Mother's Day" in names("2026-03-09", "GB") and "Mother's Day" in names("2026-05-04", "US")
    assert "Easter Sunday" in names("2027-03-22", "GB")
    assert names("2026-06-08", "GB") == set()


def test_ritu_links_carefully_and_looks_ahead():
    r = season.research(_series("2026-11-02", [100, 102, 99, 180]), "All", "Gifts")
    assert "Black Friday" in r["summary"] and "does not prove" in r["summary"]
    assert any("UK calendar" in n for n in r["notes"])  # says what it assumed
    quiet = season.research(_series("2026-06-01", [100, 102, 60, 61]), "All", "Gifts")
    assert "found no holiday" in quiet["summary"]


def test_weather_sends_only_a_position_and_dates(monkeypatch):
    asked = []

    def fake(url):
        asked.append(url)
        days = [(date(2026, 6, 1) + timedelta(days=i)).isoformat() for i in range(35)]
        return {"daily": {"time": days, "precipitation_sum": [10.0 if 14 <= i < 21 else 1.0 for i in range(35)],
                          "temperature_2m_max": [20.0] * 35}}

    monkeypatch.setattr(web, "get_json", fake)
    r = season.research(_series("2026-06-01", [4321, 4322, 1234, 1235, 1236]), "Gatwick", "Airport transfer", date(2026, 12, 1))
    assert "much wetter than usual in Gatwick" in r["summary"]
    assert "4321" not in asked[0] and "transfer" not in asked[0].lower()


@pytest.mark.parametrize("oct_, nov, words", [(100, 100.4, "probably in this business"), (100, 85, "whole sector may explain"),
                                              (100, 104, "opposite way")])
def test_khoj_compares_with_the_sector(monkeypatch, oct_, nov, words):
    _ons(monkeypatch, {"SEP": 99, "OCT": oct_, "NOV": nov})
    d = {"region": "All", "product": "Tea", "weeks_compared": 4, "pct_change": -25.0,
         "weekly_series": _series("2026-10-05", [100] * 4 + [75] * 4)}
    r = sector.research(d, "retail", M)
    assert words in r["summary"] and "October 2026 and November 2026" in r["summary"] and r["sources"][0]["url"].startswith("https://www.ons.gov.uk")


def test_khoj_does_not_judge_a_month_that_is_not_published(monkeypatch):
    _ons(monkeypatch, {"SEP": 100, "OCT": 100.2})
    d = {"region": "All", "product": "Tea", "weeks_compared": 2, "pct_change": 47.0,
         "weekly_series": _series("2026-11-02", [100, 100, 147, 147])}
    r = sector.research(d, "retail", M)
    assert "not out yet" in r["summary"] and "probably" not in r["summary"]


def test_khoj_admits_what_it_cannot_do(monkeypatch):
    d = {"region": "All", "product": "India", "weeks_compared": 1, "pct_change": 5, "weekly_series": _series("2026-10-05", [1, 2])}
    assert "only have official UK figures" in sector.research(d, "website", M)["summary"]

    def down(url):
        raise web.NoAnswer("down")
    monkeypatch.setattr(web, "get_json", down)
    assert "did not answer" in sector.research({**d, "product": "Tea"}, "retail", M)["summary"]


def test_a_group_of_countries_is_not_treated_as_the_uk(monkeypatch):
    monkeypatch.setattr(web, "get_json", lambda url: pytest.fail("nothing should be looked up"))
    s = _series("2026-11-02", [100, 102, 99, 180])
    d = {"region": "Other countries", "product": "Bag", "weeks_compared": 2, "pct_change": 60, "weekly_series": s}
    assert "cannot compare a group of countries" in sector.research(d, "retail", M)["summary"]
    r = season.research(s, "Other countries", "Bag")
    assert "UK" not in r["summary"] + r["plan"] and "several countries" in r["notes"][0]


def test_bhavna_understands_plain_reviews():
    assert voice.feeling("Terrible service, the driver was rude and very late.") == "negative"
    assert voice.feeling("Lovely friendly staff, I would definitely recommend them!") == "positive"
    assert voice.feeling("It is a box.") == "neutral"
    assert voice.score("not good") < voice.score("good")


def test_reviews_are_kept_by_room_with_private_details_hidden():
    csv = "Customer name,Rating,Review\n" + "Anna Smith,1,The driver was rude and late. Email me at anna@x.com or +44 7700 900123\n" * 5
    h = {"X-Room": "transport"}
    assert client.post("/research/reviews", json={"name": "r", "csv": csv}, headers=h).json() == {"saved": 5}
    r = client.get("/research/reviews", headers=h)
    assert r.status_code == 200 and "Anna" not in r.text and "anna@" not in r.text and "7700" not in r.text
    assert r.json()["fix"] and r.json()["confidence"] == "low"
    assert client.get("/research/reviews", headers={"X-Room": "web"}).status_code == 404
    log = client.get("/team/log", headers={"X-Room": "research"}).json()
    assert log["runs"][0]["name"] == "Bhavna" and [a["name"] for a in log["agents"]] == ["Ritu", "Bhavna", "Khoj"]


def test_a_file_without_reviews_is_refused():
    assert client.post("/research/reviews", json={"csv": "a,b\n1,2\n"}, headers=P).status_code == 422


def test_sample_reviews_are_scored_against_their_stars():
    assert client.post("/research/reviews/sample", headers={"X-Room": "transport"}).status_code == 404
    client.post("/research/reviews/sample", headers=P)
    r = client.get("/research/reviews", headers=P).json()
    assert r["reviews"] == 300 and r["checked"]["right_pct"] >= 80


def test_topic_is_what_the_manager_would_pick():
    client.post("/data/sample", json={"which": "taxi"}, headers=P)
    t = client.get("/research/topic", headers=P).json()
    assert t["pick"]["label"] and client.get("/manager/review", headers=P).json()["pick"]["product"] == t["pick"]["product"]
    client.post("/data/sample", headers=P)  # leave the practice floor as other tests expect it
    client.get("/manager/review", headers=P)
