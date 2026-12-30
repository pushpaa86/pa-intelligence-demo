from datetime import date

import pytest

from app.actions import judge
from app.agents.marketer import plan
from app.db import Experiment, SessionLocal
from tests.test_api import client as practice, no_key  # noqa: F401
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app, headers={"X-Room": "web"})


@pytest.fixture(autouse=True)
def clean():
    yield
    s = SessionLocal()
    s.query(Experiment).delete()
    s.commit()
    s.close()
    client.post("/data/sample", json={"which": "website"})


def _rows(**places):
    """place=(visits, baskets, checkouts, orders) a week, for four weeks"""
    return [{"measure": k, "product": p.replace("_", " "), "region": "All", "date": date(2026, 11, d), "value": v}
            for p, four in places.items() for d in (2, 9, 16, 23)
            for k, v in zip(("visits", "baskets", "checkouts", "orders"), four)]


@pytest.mark.parametrize("india,expected", [
    ((5, 0, 0, 0), "audience"), ((50, 1, 0, 0), "product"), ((50, 10, 2, 1), "basket"),
    ((50, 10, 8, 2), "payment"), ((50, 10, 8, 5), "grow")])
def test_the_first_weak_step_is_chosen(india, expected):
    assert plan(_rows(India=india), "India", [])["suggestion"]["focus"] == expected


def test_nobody_buying_comes_before_everything_else():
    rows = _rows(India=(5, 0, 0, 0), United_Kingdom=(50, 10, 4, 0))
    assert plan(rows, "India", [])["suggestion"]["focus"] == "checkout"
    worked = [{"focus": "checkout", "status": "worked", "action": "x"}]
    assert plan(rows, "India", worked)["suggestion"]["focus"] == "audience"


def test_a_result_is_only_called_missed_after_a_full_week():
    e = {"started": date(2026, 11, 11), "measure": "visits", "product": "India", "region": "", "target": 20, "better": "up"}
    rows = [{"measure": "visits", "product": "India", "region": "All", "date": date(2026, 11, 9), "value": 3}]
    assert judge(e, rows, date(2026, 11, 9)) == "doing"
    assert judge(e, rows, date(2026, 11, 16)) == "missed"
    assert judge(e, rows + [{**rows[0], "date": date(2026, 11, 16), "value": 21}], date(2026, 11, 16)) == "worked"


def test_try_one_action_at_a_time_and_learn_from_it():
    first = client.get("/specialist/marketer/plan").json()["suggestion"]["action"]
    assert client.post("/specialist/marketer/start").json()["active"]["action"] == first
    assert client.post("/specialist/marketer/start").status_code == 409
    after = client.post("/specialist/marketer/finish", json={"outcome": "missed", "note": "Payment page said no methods"}).json()
    assert after["active"] is None and after["history"][0]["note"].startswith("Payment page")
    assert after["suggestion"]["focus"] == "basket" and after["suggestion"]["action"] != first
    client.post("/specialist/marketer/start")
    assert client.post("/specialist/marketer/finish", json={"outcome": "worked"}).json()["suggestion"]["focus"] == "basket"
    assert client.post("/specialist/marketer/finish", json={"outcome": "worked"}).status_code == 404


def test_the_place_to_sell_to_can_be_changed():
    client.post("/data/settings", json={"target": "Email"})
    assert client.get("/specialist/marketer/plan").json()["place"] == "Email"


def test_other_data_gets_a_plain_refusal():
    assert practice.get("/specialist/marketer/plan").status_code == 404


def test_a_step_that_used_to_work_is_mended_first():
    from datetime import date, timedelta
    from app.agents.marketer import plan
    rows = [{"measure": k, "product": "Google", "region": "All", "date": date(2026, 9, 7) + timedelta(weeks=i), "value": v}
            for i in range(12) for k, v in {"visits": 400, "baskets": 40, "checkouts": 22 if i < 8 else 10, "orders": 14 if i < 8 else 6}.items()]
    s = plan(rows, "Google", [])["suggestion"]
    assert s["focus"] == "basket" and "25% of baskets" in s["why"] and "55% before" in s["why"] and s["target"] == 22
    steady = plan([{**r, "date": r["date"]} for r in rows if r["date"] < date(2026, 11, 2)], "Google", [])["suggestion"]
    assert steady["focus"] == "grow" and steady["target"] == 16
