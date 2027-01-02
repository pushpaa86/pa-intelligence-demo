"""The shop connection, tested with made-up answers. Nothing here reaches Shopify."""
import json
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app import shopify
from app.db import DataVersion, LoadedData, Note, SessionLocal, WeeklyRecord
from app.main import app
from app.today import page

FLOOR = shopify.floor()
client = TestClient(app, headers={"X-Room": FLOOR})
SECRET = "do-not-show-this"


def answer(weeks=("2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23"), visits=10, **places):
    places = places or {"India": visits, "Canada": 5}
    rows = [{"week": w, "session_country": p, "sessions": str(n), "sessions_with_cart_additions": "2", "sessions_that_reached_checkout": "1",
             "sessions_that_completed_checkout": "0"} for w in weeks for p, n in places.items()]
    return {"data": {"shopifyqlQuery": {"parseErrors": [], "tableData": {"rows": rows}}, "shop": {"ianaTimezone": "Asia/Kolkata"}}}


@pytest.fixture(autouse=True)
def shop(monkeypatch):
    for k, v in zip(shopify.NAMES, ("my-shop", "an-id", SECRET)):
        monkeypatch.setenv(k, v)
    s = SessionLocal()
    for t in (WeeklyRecord, LoadedData, DataVersion):
        s.query(t).filter(t.room == FLOOR).delete()
    s.query(Note).filter(Note.key == "shopify").delete()
    s.commit()
    s.close()
    shopify._token.update(value=None, until=0)
    world = {"sent": [], "reply": (200, answer()), "token": (200, {"access_token": "t0ken", "expires_in": 86399})}

    def post(url, **what):
        world["sent"].append((url, what))
        code, body = world["token"] if url.endswith("access_token") else world["reply"]
        return httpx.Response(code, json=body)
    monkeypatch.setattr(shopify.httpx, "post", post)
    yield world
    s = SessionLocal()
    s.query(Note).filter(Note.key == "shopify").delete()
    for t in (WeeklyRecord, LoadedData, DataVersion):
        s.query(t).filter(t.room == FLOOR).delete()
    s.commit()
    s.close()
    client.post("/data/sample", json={"which": client.get("/data/options").json()["examples"][0]["key"]} if client.get("/data/options").json()["examples"] else {})


def test_it_loads_then_adds_only_what_is_new(shop):
    assert client.post("/shop/refresh").json()["said"] == "Loaded 4 weeks."
    d = client.get("/data").json()
    assert d["weeks"] == 4 and d["private"] and {m["key"] for m in d["measures"]} == {"visits", "baskets", "checkouts", "orders"}
    before = len(client.get("/history").json()["versions"])
    assert "Nothing new" in client.post("/shop/refresh").json()["said"]
    assert len(client.get("/history").json()["versions"]) == before  # the undo list is not filled with copies
    shop["reply"] = (200, answer(weeks=("2026-11-23", "2026-11-30")))
    assert client.post("/shop/refresh").json()["said"].startswith("Added 1 new week: 30 November 2026.")
    assert client.get("/data").json()["weeks"] == 5


def test_an_unfinished_week_is_left_out():
    data = answer(weeks=("2026-12-21", "2026-12-28"))["data"]
    assert set(shopify.table(data, date(2026, 12, 31))["Week starting"]) == {"2026-12-21"}
    assert len(set(shopify.table(data, date(2027, 1, 4))["Week starting"])) == 2


def test_it_only_reads_and_asks_for_no_customer(shop):
    client.post("/shop/refresh")
    assert "mutation" not in shopify.QUERY and "customer" not in shopify.QUERY.lower()
    assert all(u.startswith("https://my-shop.myshopify.com/admin/") for u, _ in shop["sent"])
    assert [json.dumps(w).count(SECRET) for _, w in shop["sent"]] == [1, 0]
    client.post("/shop/refresh")
    assert len(shop["sent"]) == 3  # the day pass is used again


@pytest.mark.parametrize("name", ["evil.com", "a/b", "my-shop.myshopify.com.evil.com", "x@y", ""])
def test_the_keys_go_only_to_shopify(shop, monkeypatch, name):
    monkeypatch.setenv("SHOPIFY_SHOP", name)
    assert client.post("/shop/refresh").status_code == 502 and shop["sent"] == []


@pytest.mark.parametrize("token,reply,words", [
    ((400, {"error": "app_not_installed"}), None, "not installed"),
    ((401, {"error": SECRET}), None, "did not accept the keys"),
    (None, (200, {"errors": [{"message": f"Access denied for shopifyqlQuery {SECRET}"}]}), "read_reports"),
    (None, (200, {"data": {"shopifyqlQuery": {"parseErrors": ["bad"], "tableData": None}, "shop": {"ianaTimezone": "Asia/Kolkata"}}}), "needs an update"),
    (None, (200, {"data": {"odd": 1}}), "expected form"),
    (None, (500, {}), "could not answer"),
])
def test_when_shopify_says_no_the_figures_stay(shop, token, reply, words):
    client.post("/shop/refresh")
    before = client.get("/data").json()
    if token:
        shopify._token["value"] = None
        shop["token"] = token
    if reply:
        shop["reply"] = reply
    r = client.post("/shop/refresh")
    assert r.status_code == 502 and words in r.json()["detail"] and SECRET not in r.text
    state = client.get("/shop")
    assert words in state.json()["problem"] and state.json()["last"] and SECRET not in state.text
    assert client.get("/data").json() == before
    assert any(words in n["text"] for n in page({FLOOR})["needs"])


def test_other_floors_know_nothing_of_the_shop():
    other = TestClient(app, headers={"X-Room": "practice"})
    assert other.get("/shop").json() == {"on": False, "floor": None} and other.post("/shop/refresh").status_code == 404


def test_without_keys_it_is_off(monkeypatch):
    monkeypatch.delenv("SHOPIFY_CLIENT_SECRET")
    assert client.get("/shop").json()["on"] is False and client.post("/shop/refresh").status_code == 502
