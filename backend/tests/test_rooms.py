from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.actions import judge
from app.agents.operations import plan
from app.db import Experiment, SessionLocal
from app.main import app
from app.seed import FOLDER
from tests.test_api import client as practice, no_key  # noqa: F401

transport = TestClient(app, headers={"X-Room": "transport"})
NOVEMBER = "Week,Service,Area,Trips,Total fares\n" + "".join(
    f"2026-11-{d},Airport transfer,East,{n},{n * 20}\n" for d, n in (("02", 45), ("09", 40), ("16", 52), ("23", 60)))


@pytest.fixture(autouse=True)
def clean():
    yield
    s = SessionLocal()
    s.query(Experiment).delete()
    s.commit()
    s.close()
    practice.post("/data/sample")


def _taxi_rows():
    transport.post("/data/upload", json={"name": "t.csv", "csv": (FOLDER / "sample_transport.csv").read_text()})


def test_rooms_never_mix():
    before = practice.get("/data").json()
    transport.post("/data/upload", json={"name": "Taxi firm", "csv": NOVEMBER})
    transport.get("/manager/review")
    assert practice.get("/data").json() == before
    assert transport.get("/data").json()["name"] == "Taxi firm"
    assert TestClient(app, headers={"X-Room": "nonsense"}).get("/data").json() == before
    assert all("fares" not in r["task"] for r in practice.get("/team/log").json()["runs"][:1])
    assert {a["id"] for a in transport.get("/team").json()["agents"]} >= {"operations"}
    assert "marketer" not in {a["id"] for a in transport.get("/team").json()["agents"]}


def test_an_empty_room_says_so():
    from app.db import LoadedData, WeeklyRecord
    s = SessionLocal()
    s.query(LoadedData).filter(LoadedData.room == "transport").delete()
    s.query(WeeklyRecord).filter(WeeklyRecord.room == "transport").delete()
    s.commit()
    s.close()
    for path in ("/data", "/analysis/items", "/manager/review", "/specialist/operations/plan"):
        r = transport.get(path)
        assert r.status_code == 404 and "no figures yet" in r.json()["detail"]


def test_practice_files_cannot_replace_real_figures():
    transport.post("/data/upload", json={"name": "Taxi firm", "csv": NOVEMBER})
    assert transport.get("/data/options").json()["examples"] == []
    assert transport.post("/data/sample", json={"which": "taxi"}).status_code == 404
    assert transport.get("/data").json()["name"] == "Taxi firm"


def test_gati_finds_the_worst_spot():
    _taxi_rows()
    p = transport.get("/specialist/operations/plan").json()
    s = p["suggestion"]
    assert s["region"] == "Heathrow" and s["focus"] in ("cancelled", "late") and s["target"] < 20
    assert len(p["table"]["rows"]) == 4 and p["warnings"] == []


def test_gati_is_honest_when_nothing_was_recorded():
    transport.post("/data/upload", json={"name": "Taxi firm", "csv": NOVEMBER})
    p = transport.get("/specialist/operations/plan").json()
    assert p["suggestion"]["focus"] == "record" and "40 and 60 trips" in p["suggestion"]["why"]
    assert p["table"]["rows"][0][2:] == ["not recorded", "not recorded"] and "4 weeks" in p["warnings"][0]
    assert transport.post("/specialist/operations/start").json()["active"]  # only the person can say how it went
    assert transport.get("/specialist/operations/plan").json()["active"]
    done = transport.post("/specialist/operations/finish", json={"outcome": "worked", "note": "Mondays"}).json()
    assert done["history"][0]["note"] == "Mondays"


def test_a_lower_number_needs_a_full_week_to_count():
    e = {"started": date(2026, 11, 11), "measure": "late", "product": "Ride", "region": "East", "target": 5, "better": "down"}
    row = {"measure": "late", "product": "Ride", "region": "East", "date": date(2026, 11, 9), "value": 2}
    assert judge(e, [row], date(2026, 11, 9)) == "doing"  # the starting week is not proof
    assert judge(e, [row, {**row, "date": date(2026, 11, 16), "value": 4}], date(2026, 11, 16)) == "worked"
    assert judge(e, [row, {**row, "date": date(2026, 11, 16), "value": 9}], date(2026, 11, 16)) == "missed"


def test_few_trips_are_not_judged():
    rows = [{"measure": k, "product": "Ride", "region": "East", "date": date(2026, 11, d), "value": v}
            for d in (2, 9, 16, 23) for k, v in (("trips", 3), ("cancelled", 1))]
    assert plan(rows, {"trips", "cancelled"}, [])["suggestion"]["focus"] == "busy"


def test_an_older_database_gets_rooms(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, inspect, text

    from app import db
    old = create_engine(f"sqlite:///{tmp_path}/old.db")
    with old.begin() as c:
        c.execute(text("CREATE TABLE loaded_data (id INTEGER PRIMARY KEY, name VARCHAR)"))
        c.execute(text("INSERT INTO loaded_data (name) VALUES ('x')"))
    monkeypatch.setattr(db, "engine", old)
    db.init_db()
    db.init_db()
    with old.begin() as c:
        assert "room" in {x["name"] for x in inspect(c).get_columns("loaded_data")}
        assert c.execute(text("SELECT room FROM loaded_data")).scalar() == "practice"


def test_manager_studies_a_win_before_tiny_numbers():
    import pandas as pd
    from app.agents.manager import review
    weeks = pd.date_range("2026-10-05", periods=8, freq="7D")
    def rows(name, values):
        return [{"date": w, "product": name, "region": "All", "value": v} for w, v in zip(weeks, values)]
    m = {"key": "visits", "name": "Visits", "unit": "", "how": "sum", "good": "up"}
    from app.sectors import RETAIL_SALES
    m = {**RETAIL_SALES, **m}
    table = pd.DataFrame(rows("Tiny", [1, 1, 1, 1, 0, 0, 1, 0]) + rows("Growing", [50] * 4 + [90] * 4))
    r = review(table, m)
    assert r["pick"]["product"] == "Growing" and "learn from the best" in r["reason"]
    r = review(pd.concat([table, pd.DataFrame(rows("Falling", [90] * 4 + [50] * 4))]), m)
    assert r["pick"]["product"] == "Falling"
