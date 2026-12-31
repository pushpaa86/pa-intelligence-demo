"""What-if sums, and marking old forecasts. Checked by hand on small files."""
import pytest

from tests.test_api import client, no_key  # noqa: F401
from tests.test_growing import send, trips


@pytest.fixture(autouse=True)
def base():
    send(trips(0, 8, {"East": 50, "West": 30}), "first", add=False)
    yield
    client.post("/data/sample")


def ask(**q):
    return client.get("/planner/what-if", params=q)


def test_price_and_trips_together():
    r = ask(region="East", product="Ride", amount=-10, price=25).json()
    assert (r["now"], r["then"], r["whole_now"], r["whole_then"]) == (1000, 1125, 1600, 1725)
    assert "£125 more, which is better" in r["text"] and "lose up to 20.0% of trips" in r["balance"] and "not a forecast" in r["warning"]


def test_a_price_cut_says_what_is_needed():
    assert "25.0% more trips" in ask(amount=0, price=-20).json()["balance"]


def test_everything_and_nothing():
    assert ask(amount=10).json()["then"] == 1760
    assert "Move a slider" in ask().json()["text"]


def test_a_count_has_no_price_and_more_can_be_bad_news():
    client.post("/data/settings", json={"watch": "trips"})
    r = ask(amount=10, price=50).json()
    assert r["then"] == 88 and not r["has_price"] and r["balance"] is None
    client.post("/data/sample", json={"which": "hospital"})
    client.post("/data/settings", json={"watch": "wait"})
    r = ask(amount=10).json()
    assert r["then"] > r["now"] and r["text"].endswith("which is worse.")


@pytest.mark.parametrize("q,code", [({"amount": 500}, 422), ({"price": -100}, 422), ({"region": "Nowhere", "product": "Ride"}, 404)])
def test_impossible_questions_are_refused(q, code):
    assert ask(**q).status_code == code


def test_what_a_recovery_is_worth_reaches_the_report():
    send(trips(8, 4, {"East": 50, "West": 10}))
    w = client.get("/planner/worth", params={"region": "West", "product": "Ride"}).json()
    assert w["suggestion"]["gain"] == 400 and "£400 a week more" in w["text"]
    full = client.get("/analysis/full", params={"region": "West", "product": "Ride"}).json()
    page = client.post("/analyst/report", json={"region": "West", "product": "Ride", "investigation": full["investigation"], "decision": full["decision"]}).json()
    assert "£400 a week more" in page["worth"]["worth"]
    assert client.get("/planner/worth", params={"region": "East", "product": "Ride"}).json()["suggestion"] is None


def test_forecasts_are_marked_when_the_week_arrives():
    client.get("/analysis/forecast", params={"region": "East", "product": "Ride"})
    client.get("/analysis/forecast", params={"region": "East", "product": "Ride"})  # asked twice, kept once
    before = client.get("/forecasts/marked").json()["checked"]
    send(trips(8, 1, {"East": 40, "West": 30}))
    r = client.get("/forecasts/marked").json()
    assert r["checked"] == before + 1
    mine = next(x for x in r["latest"] if x["week"] == "2026-11-30")
    assert (mine["forecast"], mine["real"]) == (1000, 800)
