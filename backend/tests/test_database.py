"""The database connection. Parts that need a real server run only when TEST_PG or TEST_MYSQL gives one: host,port,database,user,password"""
import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import database, keep
from app.db import Connection, DataVersion, LoadedData, SessionLocal, WeeklyRecord
from app.main import app

H = {"X-Room": "transport"}
client = TestClient(app, headers=H)
REAL = [(k, os.environ[e].split(",")) for k, e in (("postgres", "TEST_PG"), ("mysql", "TEST_MYSQL")) if os.environ.get(e)]
LOGIN = {"kind": "postgres", "host": "db.example.com", "port": 5432, "database": "d", "user": "u", "password": "pw-secret-x"}


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setattr(keep, "FILE", tmp_path / "connect.key")
    monkeypatch.delenv("CONNECT_KEY", raising=False)

    def wipe():
        s = SessionLocal()
        for t in (Connection, LoadedData, WeeklyRecord, DataVersion):
            s.query(t).filter(t.room == "transport").delete()
        s.commit()
        s.close()
    wipe()
    yield
    wipe()


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "10.0.0.5", "169.254.169.254", "::1", "0.0.0.0", "192.168.1.1"])
def test_our_own_network_cannot_be_reached(host):
    r = client.post("/connect/database/login", json={**LOGIN, "host": host})
    assert r.status_code == 422 and "private network" in r.json()["detail"]


def test_odd_addresses_are_refused():
    assert client.post("/connect/database/login", json={**LOGIN, "host": "db.example.com sslmode=disable"}).status_code == 422


TABLE = [{"id": "public.trips", "schema": "public", "name": "trips", "dates": ["day"], "numbers": ["fare"], "words": ["service"]}]
PLAN = {"table": "public.trips", "date": "day", "item": "service", "place": None, "figures": [{"column": "fare", "how": "sum"}], "rows": None}


@pytest.mark.parametrize("change", [{"table": "public.users"}, {"date": "day; DROP TABLE trips"}, {"item": "password"}, {"figures": [{"column": "fare) FROM users--", "how": "sum"}]}, {"figures": []}])
def test_only_listed_names_are_used(change):
    with pytest.raises(database.DatabaseProblem):
        database.check({**PLAN, **change}, TABLE)


def test_personal_columns_are_not_offered():
    assert all(database.PERSONAL.search(c) for c in ("customer_email", "Phone", "card_number", "first_name", "home_address", "date_of_birth"))
    assert not any(database.PERSONAL.search(c) for c in ("service", "pickup_area", "fare", "booked_on", "product_name"))


def test_it_is_asked_not_to_connect_before_signing_in():
    assert client.post("/connect/database/plan", json=PLAN).status_code == 422
    assert client.post("/connect/database/start", json={"address": "https://a.example"}).status_code == 422


@pytest.mark.skipif(not REAL, reason="needs a real database")
@pytest.mark.parametrize("kind,at", REAL, ids=[k for k, _ in REAL])
def test_a_real_database_from_login_to_disconnect(kind, at, monkeypatch):
    monkeypatch.setenv("CONNECT_PRIVATE_DATABASES", "1")
    login = {"kind": kind, **dict(zip(("host", "port", "database", "user", "password"), at))}
    assert "not right" in client.post("/connect/database/login", json={**login, "password": "wrong"}).json()["detail"]
    out = client.post("/connect/database/login", json=login)
    assert out.status_code == 200, out.text
    t = next(t for t in out.json()["tables"] if t["name"] == "bookings")
    assert "customer_email" not in t["words"] and t["dates"] == ["picked_up"] and set(t["numbers"]) == {"fare", "minutes_late"}
    plan = {"table": t["id"], "date": "picked_up", "item": "service", "place": "area", "figures": [{"column": "fare", "how": "sum"}, {"column": "minutes_late", "how": "mean"}], "rows": "Trips"}
    r = client.post("/connect/database/plan", json=plan)
    assert r.status_code == 200, r.text
    c = next(x for x in r.json()["connections"] if x["key"] == "database")["connection"]
    assert c["said"].startswith("Read 12 weeks from bookings") and "read-only one" not in c["said"]
    s = SessionLocal()
    rows = s.query(WeeklyRecord).filter(WeeklyRecord.room == "transport").all()
    monday = date.today() - timedelta(days=date.today().weekday())
    assert max(r.date for r in rows) == monday - timedelta(weeks=1)  # the week that is not finished is left out
    assert sum(r.value for r in rows if "rip" in r.measure) == 12 * 7 * 2
    fares = [r.value for r in rows if "fare" in r.measure and r.date == monday - timedelta(weeks=1)]
    assert sorted(fares) == [70.0, 140.0]
    assert at[4] not in s.query(Connection).first().ticket
    before = s.query(DataVersion).filter(DataVersion.room == "transport").count()
    s.close()
    assert "Nothing new" in client.post("/connect/database/refresh").text
    s = SessionLocal()
    assert s.query(DataVersion).filter(DataVersion.room == "transport").count() == before
    s.query(LoadedData).filter(LoadedData.room == "transport").update({"name": "My own file"})
    s.commit()
    s.close()
    assert "tick the box" in client.post("/connect/database/refresh").json()["detail"]
    assert client.post("/connect/database/plan", json={**plan, "replace": True}).status_code == 200
    with database._Link(login) as db:
        with pytest.raises(database.DatabaseProblem):
            db.ask("DELETE FROM bookings")
    assert client.delete("/connect/database").json()["said"] == "Disconnected."
    assert client.get("/data").json()["weeks"] == 12
