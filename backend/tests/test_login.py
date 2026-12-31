"""Signing in. Every route must be closed by default, and nobody may see another team's floor."""
import json

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app import auth
from app.db import Attempt, Person, SessionLocal, SignIn
from app.main import app
from app.rooms import ROOMS
from tests.test_api import client as private  # noqa: F401

GOOD = "correct horse battery"


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv("LOGIN_REQUIRED", "1")
    yield
    s = SessionLocal()
    for t in (Person, SignIn, Attempt):
        s.query(t).delete()
    s.commit()
    s.close()


def browser(room="practice"):
    return TestClient(app, headers={"X-Room": room})


def owner():
    c = browser()
    r = c.post("/auth/setup", json={"code": auth.SETUP_CODE, "name": "Asha", "email": "Asha@Example.com", "password": GOOD})
    assert r.status_code == 200, r.text
    return c


def member(boss, role="editor", floors=("transport",), email="ben@example.com"):
    assert boss.post("/auth/people", json={"name": "Ben", "email": email, "password": "first password", "role": role, "floors": list(floors)}).status_code == 200
    c = browser(floors[0])
    assert c.post("/auth/sign-in", json={"email": email, "password": "first password"}).json()["must_change"]
    assert c.get("/team").status_code == 403  # the first password must be changed
    assert c.post("/auth/password", json={"now": "first password", "new": GOOD}).status_code == 200
    return c


def test_every_route_is_closed_to_a_stranger():
    c, checked = browser(), 0
    for r in app.routes:
        if isinstance(r, APIRoute) and r.path not in auth.OPEN:
            for method in r.methods - {"HEAD"}:
                path = r.path.replace("{agent}", "marketer").replace("{person}", "1")
                assert c.request(method, path, json={}).status_code == 401, (method, r.path)
                checked += 1
    assert checked > 30


def test_setup_needs_the_code_and_works_once():
    c = browser()
    assert c.get("/auth/me").json() == {"required": True, "setup": True, "person": None}
    body = {"code": "wrong", "name": "Eve", "email": "e@example.com", "password": GOOD}
    assert c.post("/auth/setup", json=body).status_code == 401
    owner()
    assert c.post("/auth/setup", json={**body, "code": auth.SETUP_CODE}).status_code == 409


def test_sign_in_out_and_wrong_passwords():
    owner()
    c = browser()
    assert c.post("/auth/sign-in", json={"email": "asha@example.com", "password": GOOD}).status_code == 200
    assert c.get("/data").status_code == 200
    stolen = dict(c.cookies)
    c.post("/auth/sign-out")
    assert TestClient(app, cookies=stolen).get("/data").status_code == 401  # the old cookie is dead
    known = [c.post("/auth/sign-in", json={"email": "asha@example.com", "password": "nope"}) for _ in range(6)]
    unknown = [c.post("/auth/sign-in", json={"email": "nobody@example.com", "password": "nope"}) for _ in range(6)]
    assert [r.status_code for r in known] == [401] * 5 + [429] == [r.status_code for r in unknown]
    assert known[0].json() == unknown[0].json()
    assert c.post("/auth/sign-in", json={"email": "asha@example.com", "password": GOOD}).status_code == 429


def test_nothing_secret_is_stored_or_sent():
    c = owner()
    s = SessionLocal()
    p, t = s.query(Person).first(), s.query(SignIn).first()
    s.close()
    assert GOOD not in p.password and t.token != c.cookies[auth.COOKIE]
    assert "password" not in json.dumps(c.get("/auth/people").json())
    backup = json.dumps(c.post("/history/backup").json())
    assert p.password not in backup and "asha@example.com" not in backup and t.token not in backup
    r = browser().post("/auth/sign-in", json={"email": "asha@example.com", "password": GOOD}, headers={"X-Forwarded-Proto": "https"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie


def test_an_editor_sees_only_their_own_floor():
    boss = owner()
    c = member(boss)
    assert [r["key"] for r in c.get("/team").json()["rooms"]] == ["transport"]
    for floor in [*(set(ROOMS) - {"transport"}), "nonsense"]:
        assert c.get("/data", headers={"X-Room": floor}).status_code == 403
    assert c.post("/history/backup").status_code == 403 and c.get("/auth/people").status_code == 403
    csv = "week,service,area,trips\n" + "".join(f"2026-11-{d},Ride,East,{n}\n" for d, n in (("02", 40), ("09", 50)))
    assert c.post("/data/upload", json={"name": "t", "csv": csv}).status_code == 200
    assert c.get("/history").json()["versions"][0]["note"].endswith("By Ben.")


def test_a_viewer_can_run_the_team_but_change_nothing():
    c = member(owner(), "viewer", ("practice",))
    p = c.get("/manager/review").json()["pick"]
    assert c.get("/analysis/full", params={"region": p["region"], "product": p["product"]}).status_code == 200
    assert c.post("/analyst/report", json={}).status_code == 200
    for path, body in (("/data/upload", {"name": "x", "csv": "a"}), ("/data/sample", {}), ("/data/settings", {}), ("/history/back", {"version": 1}), ("/research/reviews", {})):
        assert c.post(path, json=body).status_code == 403


def test_removing_someone_works_at_once_and_an_owner_always_remains():
    boss = owner()
    c = member(boss)
    people = boss.get("/auth/people").json()["people"]
    assert boss.delete(f"/auth/people/{people[1]['id']}").status_code == 200
    assert c.get("/team").status_code == 401
    assert boss.delete(f"/auth/people/{people[0]['id']}").status_code == 409
    assert boss.post(f"/auth/people/{people[0]['id']}", json={"role": "viewer", "floors": ["practice"]}).status_code == 409


def test_a_new_password_signs_out_other_browsers():
    a = owner()
    b = browser()
    b.post("/auth/sign-in", json={"email": "asha@example.com", "password": GOOD})
    assert a.post("/auth/password", json={"now": GOOD, "new": "another long password"}).status_code == 200
    assert b.get("/data").status_code == 401 and a.get("/data").status_code == 200
    assert a.post("/auth/password", json={"now": "another long password", "new": "short"}).status_code == 422


def test_without_the_switch_nothing_changes(monkeypatch):
    monkeypatch.delenv("LOGIN_REQUIRED")
    assert browser().get("/auth/me").json()["required"] is False and browser().get("/data").status_code == 200
    assert browser().get("/auth/people").status_code == 404
