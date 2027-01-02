"""Connecting accounts, tested with made-up answers. Nothing here reaches Google or Instagram."""
import json
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from app import connect, posts, reviews, side
from app.db import Connection, LoadedData, Post, PostFile, Review, ReviewFile, SessionLocal, WeeklyRecord
from app.main import app
from app.rooms import _current
from app.today import page
from app.versions import backup

SECRET, REFRESH, SHORT, LONG = "google-secret-x", "refresh-key-x", "short-key-x", "long-key-x"
HIDDEN = (SECRET, REFRESH, SHORT, LONG, "ig-secret-x", "access-key-x")
HOME = {"address": "https://office.example"}
BIZ = {"X-Room": "transport"}
SOCIAL = {"X-Room": "social"}


def _clear():
    s = SessionLocal()
    s.query(Connection).delete()
    for t in (Review, ReviewFile, LoadedData, WeeklyRecord):
        s.query(t).filter(t.room == "transport").delete()
    for t in (Post, PostFile):
        s.query(t).filter(t.room == "social").delete()
    s.commit()
    s.close()


@pytest.fixture(autouse=True)
def world(monkeypatch):
    for k, v in {"GOOGLE_CLIENT_ID": "gid", "GOOGLE_CLIENT_SECRET": SECRET, "INSTAGRAM_APP_ID": "iid", "INSTAGRAM_APP_SECRET": "ig-secret-x"}.items():
        monkeypatch.setenv(k, v)
    _clear()
    w = {"sent": [], "answers": {}}
    every = " ".join(s for p in connect.PROVIDERS.values() for s in p["scopes"])
    w["answers"] = {
        "oauth2.googleapis.com/token": {"access_token": "access-key-x", "refresh_token": REFRESH, "scope": every, "expires_in": 3599},
        "oauth2.googleapis.com/revoke": {},
        "api.instagram.com/oauth/access_token": {"data": [{"access_token": SHORT, "user_id": "1", "permissions": "instagram_business_basic,instagram_business_manage_insights"}]},
        "graph.instagram.com/access_token": {"access_token": LONG, "expires_in": 5184000},
        "v1/accounts": {"accounts": [{"name": "accounts/1"}]},
        "accounts/1/locations": {"locations": [{"name": "locations/7", "title": "Blue Cafe", "storefrontAddress": {"addressLines": ["1 High Road"]}}]},
        "/reviews": {"reviews": [{"starRating": "FIVE", "comment": "Lovely dosa", "reviewer": {"displayName": "Secret Person"}, "createTime": "2026-12-01T10:00:00.123456789Z"},
                                 {"starRating": "ONE", "comment": "Cold food, call 07700 900123", "createTime": "2026-12-02T10:00:00Z"}, {"starRating": "FOUR", "createTime": "2026-12-02T10:00:00Z"}]},
    }

    def request(method, url, **what):
        w["sent"].append((method, url, what))
        key = max((k for k in w["answers"] if url.endswith(k)), key=len, default=None)
        reply = w["answers"].get(key, {"error": {"code": 1}})
        reply = reply(what) if callable(reply) else reply
        code, body = reply if isinstance(reply, tuple) else (200 if key else 500, reply)
        return httpx.Response(code, json=body)
    monkeypatch.setattr(connect.httpx, "request", request)
    yield w
    _clear()


def sign_in(provider, head, code="a-code", client=None):
    c = client or TestClient(app, base_url="https://office.example", follow_redirects=False)
    go = c.post(f"/connect/{provider}/start", json=HOME, headers=head).json()["go"]
    state = parse_qs(urlparse(go).query)["state"][0]
    return c, go, c.get("/connect/callback", params={"state": state, **({"code": code} if code else {"error": "access_denied"})})


def row(c, provider, head):
    return next(x for x in c.get("/connect", headers=head).json()["connections"] if x["key"] == provider)


def test_a_restaurant_connects_its_google_reviews(world):
    c, go, back = sign_in("reviews", BIZ)
    q = parse_qs(urlparse(go).query)
    assert q["redirect_uri"] == ["https://office.example/api/connect/callback"] and q["access_type"] == ["offline"] and SECRET not in go
    assert back.headers["location"] == "/?connect=ok&with=reviews#app"
    assert c.post("/connect/reviews/refresh", headers=BIZ).status_code == 200
    now = row(c, "reviews", BIZ)["connection"]
    assert now["account"] == "Blue Cafe, 1 High Road" and now["said"] == "Read 3 reviews, 2 with words." and not now["alert"]
    token = _current.set("transport")
    try:
        name, kept = reviews.load()
    finally:
        _current.reset(token)
    assert name == "Google reviews (connected)" and [r["rating"] for r in kept] == [5, 1]
    assert "Secret Person" not in json.dumps(kept) and "07700" not in json.dumps(kept)


def test_a_new_low_review_reaches_the_today_page_until_it_is_dealt_with(world):
    c, *_ = sign_in("reviews", BIZ)
    c.post("/connect/reviews/refresh", headers=BIZ)
    world["answers"]["/reviews"]["reviews"].append({"starRating": "TWO", "comment": "Slow", "createTime": (datetime.now() + timedelta(hours=2)).isoformat() + "Z"})
    c.post("/connect/reviews/refresh", headers=BIZ)
    wants = [n for n in page({"transport"}, office=False)["needs"] if n.get("page") == "connect"]
    assert len(wants) == 1 and wants[0]["text"].startswith("1 new Google review has 1 or 2 stars")
    assert page({"social"}, office=False)["needs"] == [] or all(n.get("page") != "connect" for n in page({"social"}, office=False)["needs"])
    c.post("/connect/reviews/seen", headers=BIZ)
    assert row(c, "reviews", BIZ)["connection"]["alert"] is None


def test_with_several_places_the_person_chooses(world):
    world["answers"]["accounts/1/locations"]["locations"].append({"name": "locations/8", "title": "Red Cafe"})
    c, *_ = sign_in("reviews", BIZ)
    assert "choose" in c.post("/connect/reviews/refresh", headers=BIZ).json()["detail"]
    assert c.post("/connect/reviews/place", json={"place": "accounts/9/locations/9"}, headers=BIZ).status_code == 422
    assert c.post("/connect/reviews/place", json={"place": "accounts/1/locations/8"}, headers=BIZ).status_code == 200
    assert row(c, "reviews", BIZ)["connection"]["account"] == "Red Cafe"


def test_keys_are_never_shown_kept_plain_or_backed_up(world):
    c, *_ = sign_in("reviews", BIZ)
    shown = c.post("/connect/reviews/refresh", headers=BIZ).text + c.get("/connect", headers=BIZ).text
    s = SessionLocal()
    kept = " ".join(str(getattr(x, k.name)) for x in s.query(Connection) for k in Connection.__table__.columns)
    s.close()
    everything = shown + kept + json.dumps(backup())
    assert not [h for h in HIDDEN if h in everything] and "connections" not in backup()["tables"]


def test_nobody_else_can_finish_a_sign_in(world):
    c = TestClient(app, base_url="https://office.example", follow_redirects=False)
    go = c.post("/connect/reviews/start", json=HOME, headers=BIZ).json()["go"]
    state = parse_qs(urlparse(go).query)["state"][0]
    stranger = TestClient(app, base_url="https://office.example", follow_redirects=False)
    assert "connect=expired" in stranger.get("/connect/callback", params={"state": state, "code": "x"}).headers["location"]
    assert "connect=expired" in c.get("/connect/callback", params={"state": state, "code": "x"}).headers["location"]  # used once
    assert "connect=expired" in c.get("/connect/callback", params={"state": "made-up", "code": "x"}).headers["location"]
    assert world["sent"] == []


def test_saying_no_or_unticking_a_box_connects_nothing(world):
    c, _, back = sign_in("reviews", BIZ, code=None)
    assert "connect=cancelled" in back.headers["location"]
    world["answers"]["oauth2.googleapis.com/token"]["scope"] = "openid"
    assert "connect=permission" in sign_in("reviews", BIZ)[2].headers["location"]
    assert row(c, "reviews", BIZ)["connection"] is None


def test_instagram_keeps_the_topics_a_person_gave(world):
    token = _current.set("social")
    try:
        import pandas as pd
        posts.save(pd.DataFrame([{"Posted": "2026-12-01 18:30", "Title": "Old name", "Topic": "Ramayana", "Views": 5, "Follows": 9}]), "My file", "Instagram")
    finally:
        _current.reset(token)
    world["answers"] |= {
        "v25.0/me": {"username": "stories"}, "me/media": {"data": [{"id": "55", "caption": "New name", "timestamp": "2026-12-01T18:30:20+0000", "like_count": 7, "comments_count": 1},
                                                                   {"id": "56", "timestamp": "2026-07-01T17:30:00+0000", "like_count": 1, "comments_count": 0}]},
        "55/insights": {"data": [{"name": "views", "values": [{"value": 900}]}, {"name": "shares", "values": [{"value": 40}]}]},
        "56/insights": {"data": [{"name": "views", "values": [{"value": 20}]}]}}
    c, go, back = sign_in("instagram", SOCIAL, code="a-code#_")
    assert "connect=ok" in back.headers["location"] and row(c, "instagram", BIZ)["replaces"]
    assert next(w for _, u, w in world["sent"] if "api.instagram.com" in u)["data"]["code"] == "a-code"
    assert c.post("/connect/instagram/refresh", headers=SOCIAL).status_code == 200
    token = _current.set("social")
    try:
        old, new = posts.load("Instagram")
    finally:
        _current.reset(token)
    assert (new["topic"], new["follows"], new["views"], new["shares"]) == ("Ramayana", 9, 900, 40)
    assert old["posted"] == datetime(2026, 7, 1, 18, 30)  # London summer time
    assert row(c, "instagram", BIZ)["connection"]["account"] == "@stories"


def test_youtube_works_even_without_the_late_figures(world):
    world["answers"] |= {
        "v3/channels": {"items": [{"snippet": {"title": "My channel"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]},
        "v3/playlistItems": {"items": [{"contentDetails": {"videoId": "v1"}}]},
        "v3/videos": {"items": [{"id": "v1", "snippet": {"title": "A short", "publishedAt": "2026-12-01T10:00:00Z"}, "contentDetails": {"duration": "PT1M5S"}, "statistics": {"viewCount": "300", "likeCount": "9"}}]}}
    c, *_ = sign_in("youtube", SOCIAL)
    assert c.post("/connect/youtube/refresh", headers=SOCIAL).status_code == 200
    world["answers"]["v2/reports"] = {"rows": [["v1", 300, 2, 4, 61.5]]}
    c.post("/connect/youtube/refresh", headers=SOCIAL)
    token = _current.set("social")
    try:
        p = posts.load("YouTube")[0]
    finally:
        _current.reset(token)
    assert (p["views"], p["seconds"], p["shares"], p["follows"], p["watched"]) == (300, 65, 2, 4, 61.5)


def report(first, days):
    return {"rows": [{"dimensionValues": [{"value": (first + timedelta(days=i)).strftime("%Y%m%d")}, {"value": s}], "metricValues": [{"value": v} for v in ("10", "3", "2", "1")]}
                     for i in range(days) for s in ("Organic Search", "Direct")]}


def test_only_finished_website_weeks_count():
    t = connect.weeks(report(date(2026, 12, 14), 20), date(2027, 1, 2))
    assert set(t["Week starting"]) == {"2026-12-14", "2026-12-21"} and set(t["Visits"]) == {"70"} and set(t["Orders"]) == {"7"}


def test_website_visits_load_and_never_mix_with_other_figures(world):
    monday = date.today() - timedelta(days=date.today().weekday())
    world["answers"] |= {"v1beta/accountSummaries": {"accountSummaries": [{"propertySummaries": [{"property": "properties/3", "displayName": "My site"}]}]},
                         "properties/3:runReport": report(monday - timedelta(weeks=4), 28)}
    c, *_ = sign_in("website", BIZ)
    assert c.post("/connect/website/refresh", headers=BIZ).status_code == 200
    d = c.get("/data", headers=BIZ).json()
    assert d["weeks"] == 4 and d["private"] and {m["key"] for m in d["measures"]} == {"visits", "baskets", "checkouts", "orders"}
    assert c.post("/connect/website/refresh", headers=BIZ).status_code == 200
    s = SessionLocal()
    s.query(LoadedData).filter(LoadedData.room == "transport").update({"name": "Trips from the company"})
    s.commit()
    s.close()
    assert c.post("/connect/website/refresh", headers=BIZ).status_code == 200  # kept beside them, for the joined report
    token = _current.set("transport")
    try:
        beside = side.load()
    finally:
        _current.reset(token)
    assert c.get("/data", headers=BIZ).json()["name"] == "Trips from the company" and set(beside[("Website visits (connected)", "visits")].values()) == {140.0}


def test_disconnecting_takes_back_the_permission_and_what_came_with_it(world):
    c, *_ = sign_in("reviews", BIZ)
    c.post("/connect/reviews/refresh", headers=BIZ)
    out = c.delete("/connect/reviews", headers=BIZ).json()
    assert out["said"] == "Disconnected." and any("revoke" in u for _, u, _w in world["sent"])
    assert row(c, "reviews", BIZ)["connection"] is None
    token = _current.set("transport")
    try:
        assert reviews.load() == (None, [])
    finally:
        _current.reset(token)


def test_a_broken_connection_says_so_and_changes_nothing(world):
    c, *_ = sign_in("reviews", BIZ)
    c.post("/connect/reviews/refresh", headers=BIZ)
    world["answers"]["oauth2.googleapis.com/token"] = (400, {"error": "invalid_grant"})
    assert "connect again" in c.post("/connect/reviews/refresh", headers=BIZ).json()["detail"]
    now = row(c, "reviews", BIZ)["connection"]
    assert now["problem"] and now["last"] and any("connect again" in n["text"] for n in page({"transport"}, office=False)["needs"])
    s = SessionLocal()
    assert s.query(Review).filter(Review.room == "transport").count() == 2
    s.query(Connection).update({"last": datetime(2026, 1, 1), "tried": datetime(2026, 1, 1)})  # not read for more than 30 days
    s.commit()
    connect.read_due()
    assert s.query(Review).filter(Review.room == "transport").count() == 0
    s.close()


def test_each_connection_stays_on_its_own_floor_and_needs_registering_first(monkeypatch):
    c = TestClient(app)
    assert c.post("/connect/instagram/start", json=HOME, headers=BIZ).status_code == 404
    assert c.post("/connect/reviews/start", json=HOME, headers=SOCIAL).status_code == 404
    assert c.post("/connect/reviews/start", json={"address": "http://elsewhere.example"}, headers=BIZ).status_code == 409
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET")
    assert not row(c, "reviews", BIZ)["ready"] and c.post("/connect/reviews/start", json=HOME, headers=BIZ).status_code == 409
