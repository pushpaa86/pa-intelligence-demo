"""Connects a business's own accounts: YouTube, Instagram, Google reviews and website visits.

The person signs in on Google's or Instagram's own page, so their password never comes here.
We only ever read. What we keep is the permission they gave, locked (see keep.py). It is never
shown, never put in a backup and never written to a log."""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from app import database, keep, posts, reviews, side
from app.db import Connection, LoadedData, Post, PostFile, Review, ReviewFile, SessionLocal, SideFigure, WeeklyRecord
from app.demo import DEMO
from app.growing import add
from app.importer import ImportProblem, change, convert, save
from app.rooms import ROOMS, _current, room
from app.team import LONDON

logging.getLogger("httpx").setLevel(logging.WARNING)  # its normal log line holds the whole address, and Instagram puts the key there

HOUR = 3600
WEEKS = 12
MOST_POSTS = 200
KEEP_DAYS = 30  # Google: what we could not read again for 30 days has to go
MINUTES = 10  # to finish signing in
GOOGLE = "https://www.googleapis.com/auth/"
GRAPH = "https://graph.instagram.com"
IG = f"{GRAPH}/v25.0"
PROVIDERS = {
    "instagram": {"name": "Instagram", "kind": "posts", "with": "instagram", "every": 6 * HOUR, "scopes": ["instagram_business_basic", "instagram_business_manage_insights"],
                  "reads": "Your posts, views, likes, comments, saves and shares", "needs": "A Business or Creator account. It is free to switch in Instagram."},
    "youtube": {"name": "YouTube", "kind": "posts", "with": "google", "every": 6 * HOUR, "scopes": [GOOGLE + "youtube.readonly", GOOGLE + "yt-analytics.readonly"],
                "reads": "Your videos, views, likes, comments and new subscribers", "needs": "The Google account that owns the channel."},
    "reviews": {"name": "Google reviews", "kind": "reviews", "with": "google", "every": HOUR, "scopes": [GOOGLE + "business.manage"],
                "reads": "Star ratings and what customers wrote. Names are not kept", "needs": "The Google account that manages the business on Google Maps."},
    "website": {"name": "Website visits", "kind": "weekly", "with": "google", "every": 6 * HOUR, "scopes": [GOOGLE + "analytics.readonly"],
                "reads": "Weekly visits, baskets, checkouts and orders, and where visitors came from", "needs": "Google Analytics on the website."},
    "database": {"name": "Company database", "kind": "weekly", "with": "database", "every": 6 * HOUR, "scopes": [],
                 "reads": "Weekly totals from one table you choose, such as sales, trips or bookings", "needs": "A read-only login for a PostgreSQL or MySQL database. Your IT person can make one."},
}
KEYS = {"google": ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"), "instagram": ("INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET")}
STARS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}
_waiting: dict[str, dict] = {}  # sign-ins that have started and not come back yet
_one_at_a_time = threading.Lock()


class ConnectProblem(RuntimeError):
    """A reason the person can understand. It never holds a key or the other side's own reply."""


class SignInAgain(ConnectProblem):
    """The permission has ended or was taken back."""


def _now() -> datetime:
    return datetime.now(LONDON).replace(tzinfo=None, microsecond=0)


def _key(provider: str, which: int) -> str:
    if PROVIDERS[provider]["with"] == "database":
        return keep.own_key()
    return os.environ.get(KEYS[PROVIDERS[provider]["with"]][which], "").strip()


def ready(provider: str) -> bool:
    """Has the app itself been registered with Google or Instagram? A database needs no registering."""
    return not DEMO and bool(_key(provider, 0) and _key(provider, 1))


def belongs(provider: str, floor: str) -> bool:
    """Posts live on the social floor. Everything else lives with the business it is about."""
    return floor == "social" if PROVIDERS[provider]["kind"] == "posts" else floor in ROOMS and floor not in ("social", "research", "quality")


def _source(provider: str) -> str:
    return f"{PROVIDERS[provider]['name']} (connected)"


# ---- talking to the other side ----

def _call(method: str, url: str, *, retry: bool = True, **what) -> dict:
    try:
        r = httpx.request(method, url, timeout=30, follow_redirects=False, **what)
    except httpx.HTTPError:
        raise ConnectProblem("It did not answer. It will be tried again later.") from None
    try:
        body = r.json() if r.content else {}
    except ValueError:
        body = {}
    if r.status_code == 200 and isinstance(body, dict):
        return body
    error = body.get("error") if isinstance(body, dict) else None
    code = error.get("code") if isinstance(error, dict) else error
    if r.status_code == 401 or code in (190, "invalid_grant"):
        raise SignInAgain("The permission has ended. Please connect again.")
    if r.status_code == 429 or code in (4, 17):
        raise ConnectProblem("It is busy. It will be tried again later.")
    if r.status_code == 403:
        raise ConnectProblem("It refused. This account may not have access, or the app is still waiting for approval.")
    raise ConnectProblem("It could not answer. It will be tried again later.")


def _google(token: str, url: str, **params) -> dict:
    return _call("GET", url, params=params, headers={"Authorization": f"Bearer {token}"})


def _pages(get, name: str, most: int = 2000) -> list[dict]:
    """Every page of a list. `get` is asked with the token of the next page."""
    out, more = [], None
    while True:
        body = get(more)
        out += body.get(name, [])
        more = body.get("nextPageToken")
        if not more or len(out) >= most:
            return out[:most]


# ---- signing in ----

def begin(provider: str, address: str) -> tuple[str, str]:
    """Where to send the person, and a mark for their browser, so nobody else can finish this sign-in."""
    if not ready(provider):
        raise ConnectProblem("This connection is not switched on yet.")
    if not re.fullmatch(r"https://[a-z0-9.-]+(:\d+)?|http://(localhost|127\.0\.0\.1)(:\d+)?", address):
        raise ConnectProblem("This page's address cannot be used for signing in.")
    for old in [k for k, v in _waiting.items() if v["until"] < time.time()]:
        _waiting.pop(old, None)
    state, mark, back = secrets.token_urlsafe(32), secrets.token_urlsafe(32), f"{address}/api/connect/callback"
    _waiting[state] = {"provider": provider, "room": room(), "mark": hashlib.sha256(mark.encode()).hexdigest(), "back": back, "until": time.time() + MINUTES * 60}
    p = PROVIDERS[provider]
    ask = {"client_id": _key(provider, 0), "redirect_uri": back, "response_type": "code", "state": state}
    if p["with"] == "google":
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({**ask, "scope": " ".join(p["scopes"]), "access_type": "offline", "prompt": "consent select_account"}), mark
    return "https://www.instagram.com/oauth/authorize?" + urlencode({**ask, "scope": ",".join(p["scopes"]), "force_reauth": "true"}), mark


def finish(state: str, mark: str, code: str | None) -> tuple[str, str]:
    """The person is back. Returns the provider and a word: ok, cancelled, expired, permission or failed."""
    w = _waiting.pop(state, None)
    if w is None or w["until"] < time.time() or not hmac.compare_digest(hashlib.sha256(mark.encode()).hexdigest(), w["mark"]):
        return "", "expired"
    provider = w["provider"]
    if not code:
        return provider, "cancelled"
    try:
        ticket = _google_ticket(provider, code, w["back"]) if PROVIDERS[provider]["with"] == "google" else _instagram_ticket(provider, code, w["back"])
    except ConnectProblem:
        return provider, "failed"
    if ticket is None:
        return provider, "permission"
    session = SessionLocal()
    try:
        session.merge(Connection(room=w["room"], provider=provider, ticket=keep.close(ticket, _key(provider, 1)), made=_now(), account=None, place=None,
                                 places=None, last=None, tried=None, said=None, problem=None, alert=None))
        session.commit()
    finally:
        session.close()
    return provider, "ok"


def _google_ticket(provider: str, code: str, back: str) -> dict | None:
    got = _call("POST", "https://oauth2.googleapis.com/token", data={"client_id": _key(provider, 0), "client_secret": _key(provider, 1), "code": code, "grant_type": "authorization_code", "redirect_uri": back})
    if not set(PROVIDERS[provider]["scopes"]) <= set(got.get("scope", "").split()) or not got.get("refresh_token"):
        return None  # a box was left unticked on Google's page
    return {"refresh": got["refresh_token"]}


def _instagram_ticket(provider: str, code: str, back: str) -> dict | None:
    got = _call("POST", "https://api.instagram.com/oauth/access_token", data={"client_id": _key(provider, 0), "client_secret": _key(provider, 1), "code": code.removesuffix("#_"), "grant_type": "authorization_code", "redirect_uri": back})
    got = got["data"][0] if got.get("data") else got
    given = got.get("permissions", "")
    if not set(PROVIDERS[provider]["scopes"]) <= set(given if isinstance(given, list) else given.split(",")) or not got.get("access_token"):
        return None
    long = _call("GET", f"{GRAPH}/access_token", params={"grant_type": "ig_exchange_token", "client_secret": _key(provider, 1), "access_token": got["access_token"]})
    return {"access": long["access_token"], "made": time.time(), "until": time.time() + int(long.get("expires_in", 0))}


def _token(c: Connection):
    """A key that works now. Google's last an hour; Instagram's last 60 days and are renewed each week."""
    secret = _key(c.provider, 1)
    t = keep.open_(c.ticket, secret)
    if t is None:
        raise SignInAgain("The app's own key was changed. Please connect again.")
    if c.provider == "database":
        return t
    if "refresh" in t:
        return _call("POST", "https://oauth2.googleapis.com/token", data={"client_id": _key(c.provider, 0), "client_secret": secret, "refresh_token": t["refresh"], "grant_type": "refresh_token"})["access_token"]
    if time.time() > t["until"]:
        raise SignInAgain("The permission has ended. Please connect again.")
    if time.time() - t["made"] > 7 * 86400:
        new = _call("GET", f"{GRAPH}/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": t["access"]})
        t = {"access": new["access_token"], "made": time.time(), "until": time.time() + int(new["expires_in"])}
        c.ticket = keep.close(t, secret)
    return t["access"]


# ---- what each one reads. Each returns the account's name and what was done ----

def _local(text: str) -> datetime:
    return datetime.fromisoformat(re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", text.replace("Z", "+00:00"))).astimezone(LONDON).replace(tzinfo=None, microsecond=0)


def _save_posts(rows: list[dict], provider: str) -> str:
    """Topics a person gave their posts by hand are kept, because the platform does not know them."""
    if not rows:
        raise ConnectProblem("This account has no posts with views yet.")
    name = PROVIDERS[provider]["name"]
    mine = {p["posted"].replace(second=0): p for p in posts.load(name)} if not any(f["sample"] for f in posts.files()) else {}
    topics = posts._topics(pd.Series([r["Title"] for r in rows]))
    for r, topic in zip(rows, topics):
        old = mine.get(datetime.fromisoformat(r["Posted"]).replace(second=0), {})
        r["Topic"] = old.get("topic") or topic
        for k, c in (("follows", "Follows"), ("watched", "Watched"), ("seconds", "Seconds")):
            r[c] = r.get(c) if r.get(c) is not None else old.get(k)
    n = posts.save(pd.DataFrame(rows), _source(provider), name)["posts"]
    return f"Read {n} {'post' if n == 1 else 'posts'}."


def _read_youtube(c: Connection, token: str) -> tuple[str, str]:
    api = "https://www.googleapis.com/youtube/v3/"
    channel = next(iter(_google(token, api + "channels", part="snippet,contentDetails", mine="true").get("items", [])), None)
    if channel is None:
        raise ConnectProblem("This Google account has no YouTube channel. Connect with the account that owns the channel.")
    uploads = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [x["contentDetails"]["videoId"] for x in _pages(lambda more: _google(token, api + "playlistItems", part="contentDetails", playlistId=uploads, maxResults=50, **({"pageToken": more} if more else {})), "items", MOST_POSTS)]
    videos = [v for i in range(0, len(ids), 50) for v in _google(token, api + "videos", part="snippet,contentDetails,statistics", id=",".join(ids[i:i + 50])).get("items", [])]
    more = {}
    try:  # these figures come two or three days late, and the rest is useful without them
        r = _google(token, "https://youtubeanalytics.googleapis.com/v2/reports", ids="channel==MINE", startDate="2005-02-14", endDate=date.today().isoformat(),
                    metrics="views,shares,subscribersGained,averageViewPercentage", dimensions="video", sort="-views", maxResults=200)
        more = {row[0]: row[2:] for row in r.get("rows", [])}
    except SignInAgain:
        raise
    except ConnectProblem:
        pass
    rows = []
    for v in videos:
        s = v.get("statistics", {})
        if "viewCount" in s:
            shares, follows, watched = more.get(v["id"], (None, None, None))
            rows.append({"Posted": _local(v["snippet"]["publishedAt"]).isoformat(), "Title": v["snippet"]["title"], "Seconds": _length(v["contentDetails"].get("duration", "")), "Views": s["viewCount"],
                         "Likes": s.get("likeCount"), "Comments": s.get("commentCount"), "Shares": shares, "Follows": follows, "Watched": watched})
    return channel["snippet"]["title"], _save_posts(rows, "youtube")


def _length(text: str) -> float | None:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text)
    return float(sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1)))) or None if m else None


def _read_instagram(c: Connection, token: str) -> tuple[str, str]:
    ask = lambda path, **p: _call("GET", f"{IG}/{path}", params={**p, "access_token": token})
    me = ask("me", fields="username")
    media, after = [], None
    while len(media) < MOST_POSTS:
        page = ask("me/media", fields="id,caption,timestamp,like_count,comments_count", limit=50, **({"after": after} if after else {}))
        media += page.get("data", [])
        after = page.get("paging", {}).get("cursors", {}).get("after") if page.get("paging", {}).get("next") else None
        if not after:
            break
    rows, refused = [], None
    for m in media[:MOST_POSTS]:
        try:
            found = {x["name"]: x["values"][0]["value"] for x in ask(f"{m['id']}/insights", metric="views,saved,shares").get("data", []) if x.get("values")}
        except SignInAgain:
            raise
        except ConnectProblem as e:  # one old post can have no figures. If none has, the reason is shown
            refused = e
            continue
        if "views" in found:
            rows.append({"Posted": _local(m["timestamp"]).isoformat(), "Title": m.get("caption", ""), "Views": found["views"], "Likes": m.get("like_count"),
                         "Comments": m.get("comments_count"), "Saves": found.get("saved"), "Shares": found.get("shares")})
    if not rows and refused:
        raise refused
    if len(rows) < len(media[:MOST_POSTS]) / 2:
        raise ConnectProblem("Instagram gave figures for fewer than half of the posts, so nothing was changed.")
    return f"@{me.get('username', 'account')}", _save_posts(rows, "instagram")


def _choose(c: Connection, found: list[dict], none: str) -> dict:
    """One place is used straight away. With several, the person chooses."""
    if not found:
        raise ConnectProblem(none)
    c.places = found
    picked = next((x for x in found if x["id"] == c.place), found[0] if len(found) == 1 else None)
    if picked is None:
        c.place = None
        raise ConnectProblem("Please choose which one to read.")
    c.place = picked["id"]
    return picked


def _read_reviews(c: Connection, token: str) -> tuple[str, str]:
    accounts = _pages(lambda more: _google(token, "https://mybusinessaccountmanagement.googleapis.com/v1/accounts", **({"pageToken": more} if more else {})), "accounts")
    found = [{"id": f"{a['name']}/{x['name']}", "name": ", ".join([x.get("title", "No name"), *x.get("storefrontAddress", {}).get("addressLines", [])[:1]])}
             for a in accounts for x in _pages(lambda more, a=a: _google(token, f"https://mybusinessbusinessinformation.googleapis.com/v1/{a['name']}/locations", readMask="name,title,storefrontAddress", pageSize=100, **({"pageToken": more} if more else {})), "locations")]
    place = _choose(c, found, "This Google account does not manage a business on Google Maps.")
    got = _pages(lambda more: _google(token, f"https://mybusiness.googleapis.com/v4/{place['id']}/reviews", pageSize=50, **({"pageToken": more} if more else {})), "reviews")
    fresh = [STARS.get(r.get("starRating"), 0) for r in got if c.last and _local(r["createTime"]) > c.last]
    low = sum(0 < s <= 2 for s in fresh)
    if low:
        c.alert = f"{low} new Google {'review has' if low == 1 else 'reviews have'} 1 or 2 stars. Please read {'it' if low == 1 else 'them'} and reply."
    written = [{"Review": r["comment"], "Rating": STARS.get(r.get("starRating"))} for r in got if r.get("comment", "").strip()]
    if not got:
        raise ConnectProblem("This business has no Google reviews yet.")
    if written:
        reviews.save(pd.DataFrame(written), _source("reviews"))
    return place["name"], f"Read {len(got)} {'review' if len(got) == 1 else 'reviews'}, {len(written)} with words." + (f" {len(fresh)} new." if fresh else "")


def _read_website(c: Connection, token: str) -> tuple[str, str]:
    accounts = _pages(lambda more: _google(token, "https://analyticsadmin.googleapis.com/v1beta/accountSummaries", pageSize=200, **({"pageToken": more} if more else {})), "accountSummaries")
    found = [{"id": p["property"], "name": p.get("displayName", p["property"])} for a in accounts for p in a.get("propertySummaries", [])]
    place = _choose(c, found, "This Google account has no website in Google Analytics.")
    session = SessionLocal()
    try:
        here = session.query(LoadedData).filter(LoadedData.room == room()).first()
        other = here is not None and not here.sample and here.name != _source("website")
        empty = here is None or here.sample
    finally:
        session.close()
    r = _call("POST", f"https://analyticsdata.googleapis.com/v1beta/{place['id']}:runReport", headers={"Authorization": f"Bearer {token}"}, json={
        "dateRanges": [{"startDate": f"{WEEKS * 7 + 7}daysAgo", "endDate": "today"}], "dimensions": [{"name": "date"}, {"name": "sessionDefaultChannelGroup"}],
        "metrics": [{"name": m} for m in ("sessions", "addToCarts", "checkouts", "ecommercePurchases")], "limit": 100000})
    raw = weeks(r)
    if other:  # the business has its own figures, so the visits are kept beside them for the joined report
        t = raw.assign(**{k: raw[k].astype(float) for k in ("Visits", "Baskets", "Checkouts", "Orders")}).groupby("Week starting").sum(numeric_only=True)
        side.save(_source("website"), {k.lower(): {date.fromisoformat(w): float(v) for w, v in t[k].items()} for k in t.columns})
        return place["name"], f"Read {len(t)} weeks of visits. They are in the joined report on the Report page."
    if empty:
        save(convert(raw, "website"), _source("website"), private=True)
        return place["name"], f"Loaded {raw['Week starting'].nunique()} weeks."
    done = [n for n in add(raw, _source("website"), private=True) if n.startswith(("Added", "Updated"))]
    return place["name"], " ".join(done)


def weeks(report: dict, today: date | None = None) -> pd.DataFrame:
    """Days into finished weeks, Monday to Sunday. A half week at either end would look like a fall or a rise."""
    today = today or datetime.now(ZoneInfo(report.get("metadata", {}).get("timeZone", "Europe/London"))).date()
    this = today - timedelta(days=today.weekday())
    sums: dict = {}
    for row in report.get("rows", []):
        d = datetime.strptime(row["dimensionValues"][0]["value"], "%Y%m%d").date()
        monday = d - timedelta(days=d.weekday())
        if this - timedelta(weeks=WEEKS) <= monday < this:
            to = sums.setdefault((monday.isoformat(), row["dimensionValues"][1]["value"]), [0, 0, 0, 0])
            for i, m in enumerate(row["metricValues"]):
                to[i] += int(float(m["value"]))
    if not sums:
        raise ConnectProblem("The website has no finished week with visits yet.")
    return pd.DataFrame([{"Week starting": w, "Source": s, **dict(zip(("Visits", "Baskets", "Checkouts", "Orders"), map(str, v)))} for (w, s), v in sorted(sums.items())])


def _read_database(c: Connection, login: dict) -> tuple[str, str]:
    name = f"{login['database']} on {login['host']}"
    plan = login.get("plan")
    c.account = name
    if not plan:
        raise ConnectProblem("Please choose which table to read.")
    try:
        plan = database.check(plan, database.tables(login))
        raw = database.read(login, plan, _now().date())
        writes = database.can_write(login, plan)
    except database.DatabaseProblem as e:
        raise ConnectProblem(str(e)) from None
    session = SessionLocal()
    try:
        here = session.query(LoadedData).filter(LoadedData.room == room()).first()
        mine = here is not None and here.name == _source("database")
        if here is not None and not here.sample and not mine and not plan.get("replace"):
            raise ConnectProblem(f"This team already has figures ({here.name}). Choose the table again and tick the box to replace them.")
        kept = (json.loads(here.profile)["measures"], here.watching, here.private) if mine else None
        old = {(r.date, r.region, r.product, r.measure): r.value for r in session.query(WeeklyRecord).filter(WeeklyRecord.room == room())} if mine else {}
    finally:
        session.close()
    try:
        data = convert(raw, "auto")
    except ImportProblem:
        data = convert(raw, "general")
    new = {(r.date.date(), r.region, r.product, r.measure): r.value for r in data.weekly.itertuples(index=False)}
    weeks_read = raw["Week starting"].nunique()
    if mine and old.keys() == new.keys() and all(abs((old[k] or 0) - (new[k] or 0)) < 0.005 for k in new):
        said = "Nothing new. The figures are up to date."
    else:
        if kept:  # what the person set stays set
            good = {m["key"]: m["good"] for m in kept[0]}
            for m in data.profile["measures"]:
                m["good"] = good.get(m["key"], m["good"])
        watch = kept[1] if kept and kept[1] in [m["key"] for m in data.profile["measures"]] else None
        save(data, _source("database"), private=kept[2] if kept else True, watching=watch)
        said = f"Read {weeks_read} {'week' if weeks_read == 1 else 'weeks'} from {plan['name']}."
    if plan.get("replace"):  # the yes was for the figures that were here then, not for a file added later
        login["plan"] = {**login["plan"], "replace": False}
        c.ticket = keep.close(login, _key("database", 1))
    return name, said + (" This login can also change data. Please ask for a read-only one." if writes else "")


def open_database(login: dict) -> list[dict]:
    """Tries the login, and keeps it locked only if it works. Returns the tables to choose from."""
    if not ready("database"):
        raise ConnectProblem("This connection is switched off here.")
    try:
        found = database.tables(login)
    except database.DatabaseProblem as e:
        raise ConnectProblem(str(e)) from None
    if not found:
        raise ConnectProblem("This login can see no table with a date in it.")
    session = SessionLocal()
    try:
        session.merge(Connection(room=room(), provider="database", ticket=keep.close(login, _key("database", 1)), made=_now(), account=f"{login['database']} on {login['host']}", place=None, places=None,
                                 last=None, tried=_now(), said=None, problem="Please choose which table to read.", alert=None))
        session.commit()
    finally:
        session.close()
    return found


def _login(session) -> tuple[Connection, dict]:
    c = session.get(Connection, (room(), "database"))
    t = keep.open_(c.ticket, _key("database", 1)) if c else None
    if t is None:
        raise ConnectProblem("This is not connected. Please connect again.")
    return c, t


def database_tables() -> dict:
    session = SessionLocal()
    try:
        _, login = _login(session)
        here = session.query(LoadedData).filter(LoadedData.room == room()).first()
        return {"tables": database.tables(login), "plan": login.get("plan"), "replaces": here.name if here and not here.sample and here.name != _source("database") else None}
    except database.DatabaseProblem as e:
        raise ConnectProblem(str(e)) from None
    finally:
        session.close()


def plan_database(plan: dict) -> None:
    session = SessionLocal()
    try:
        c, login = _login(session)
        database.check(plan, database.tables(login))
        c.ticket = keep.close({**login, "plan": plan}, _key("database", 1))
        session.commit()
    except database.DatabaseProblem as e:
        raise ConnectProblem(str(e)) from None
    finally:
        session.close()


READ = {"youtube": _read_youtube, "instagram": _read_instagram, "reviews": _read_reviews, "website": _read_website, "database": _read_database}


# ---- reading, choosing, disconnecting ----

def refresh(provider: str) -> None:
    """Reads one connection of this floor. If anything goes wrong, the figures stay as they were."""
    if not _one_at_a_time.acquire(timeout=90):
        raise ConnectProblem("Another connection is being read. Please try again in a minute.")
    session = SessionLocal()
    try:
        c = session.get(Connection, (room(), provider))
        if c is None:
            raise ConnectProblem("This is not connected.")
        problem, c.tried = None, _now()
        try:
            token = _token(c)
            session.commit()  # a renewed key is kept even if the reading fails
            c.account, c.said = READ[provider](c, token)
            c.last, c.problem = c.tried, None
        except (ConnectProblem, ImportProblem) as e:
            problem = c.problem = str(e)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            problem = c.problem = "The answer was not in the expected form, so nothing was changed."
        session.commit()
        if problem:
            raise ConnectProblem(problem)
    finally:
        session.close()
        _one_at_a_time.release()


def choose(provider: str, place: str) -> None:
    session = SessionLocal()
    try:
        c = session.get(Connection, (room(), provider))
        if c is None or place not in [x["id"] for x in c.places or []]:
            raise ConnectProblem("That is not on the list.")
        if place != c.place:
            c.place, c.last, c.alert = place, None, None
        session.commit()
    finally:
        session.close()


def forget(provider: str) -> str:
    """Takes the permission back and deletes the posts or reviews that came with it."""
    session = SessionLocal()
    told = True
    try:
        c = session.get(Connection, (room(), provider))
        if c is None:
            return "It was not connected."
        if PROVIDERS[provider]["with"] == "google":
            t = keep.open_(c.ticket, _key(provider, 1)) if _key(provider, 1) else None
            try:
                told = t is not None and _call("POST", "https://oauth2.googleapis.com/revoke", data={"token": t["refresh"]}) is not None
            except ConnectProblem:
                told = False
        else:
            told = provider == "database"  # Instagram has no way for us to do this. A database login is simply deleted here
        _drop(session, provider)
        session.delete(c)
        session.commit()
    finally:
        session.close()
    where = "Instagram's settings, under Website permissions" if provider == "instagram" else "your Google account, under Third-party apps"
    return "Disconnected." if told else f"Disconnected here. To remove the app on the other side too, open {where}."


def _drop(session, provider: str) -> None:
    """Only what the connection brought. A file the person added is left alone."""
    session.query(SideFigure).filter_by(room=room(), source=_source(provider)).delete()
    if provider == "reviews" and session.query(ReviewFile).filter_by(room=room(), name=_source(provider)).first():
        session.query(Review).filter(Review.room == room()).delete()
        session.query(ReviewFile).filter(ReviewFile.room == room()).delete()
    elif PROVIDERS[provider]["kind"] == "posts" and session.query(PostFile).filter_by(room=room(), platform=PROVIDERS[provider]["name"], name=_source(provider)).first():
        for t in (Post, PostFile):
            session.query(t).filter(t.room == room(), t.platform == PROVIDERS[provider]["name"]).delete()


def _about(c: Connection) -> dict:
    when = lambda d: d and d.isoformat(timespec="minutes")
    return {"account": c.account, "place": c.place, "places": c.places if c.places and len(c.places) > 1 else [], "last": when(c.last), "said": c.said, "problem": c.problem, "alert": c.alert}


def listed(floor: str, allowed: set) -> list[dict]:
    """Every connection this person may use from this floor, and how each one is doing."""
    session = SessionLocal()
    try:
        out = []
        for key, p in PROVIDERS.items():
            at = "social" if p["kind"] == "posts" else floor if belongs(key, floor) else None
            c = session.get(Connection, (at, key)) if at in allowed else None
            posts_here = p["kind"] == "posts" and session.query(PostFile).filter_by(room="social", platform=p["name"], sample=False).first() if at in allowed else None
            own = bool(posts_here and posts_here.name != _source(key)) or bool(key == "reviews" and at in allowed and session.query(ReviewFile).filter(ReviewFile.room == at, ReviewFile.name != _source(key)).first())
            out.append({"key": key, **{k: p[k] for k in ("name", "kind", "reads", "needs")}, "hours": p["every"] // HOUR, "room": at, "floor": ROOMS[at]["name"] if at else None, "allowed": at in allowed if at else True,
                        "ready": ready(key), "replaces": own, "connection": _about(c) if c else None})
        return out
    finally:
        session.close()


def needs(allowed: set) -> list[dict]:
    """For the Today page: what stopped working, and low reviews that came in."""
    session = SessionLocal()
    try:
        return [{"rank": 3 if c.problem else 2, "room": c.room, "floor": ROOMS[c.room]["name"], "page": "connect",
                 "text": c.alert if not c.problem else f"{PROVIDERS[c.provider]['name']}: {c.problem}"}
                for c in session.query(Connection) if c.room in allowed and c.room in ROOMS and c.provider in PROVIDERS and (c.problem or c.alert)]
    finally:
        session.close()


def seen(provider: str) -> None:
    session = SessionLocal()
    try:
        c = session.get(Connection, (room(), provider))
        if c:
            c.alert = None
            session.commit()
    finally:
        session.close()


def read_due() -> None:
    now, session = _now(), SessionLocal()
    try:
        every = [(c.room, c.provider, c.tried, c.last or c.made) for c in session.query(Connection) if c.room in ROOMS and c.provider in PROVIDERS]
    finally:
        session.close()
    for floor, provider, tried, last in every:
        token = _current.set(floor)
        try:
            if ready(provider) and (tried is None or now - tried >= timedelta(seconds=PROVIDERS[provider]["every"])):
                try:
                    refresh(provider)
                    continue
                except ConnectProblem:
                    pass  # it is written down, and shown on the Connect and Today pages
            if now - last > timedelta(days=KEEP_DAYS):
                session = SessionLocal()
                try:
                    _drop(session, provider)
                    session.commit()
                finally:
                    session.close()
        except Exception as e:
            from app.faults import note_crash
            note_crash(e, f"Reading {PROVIDERS[provider]['name']}", floor)
        finally:
            _current.reset(token)


async def keep_reading() -> None:
    """While the app is open, looks every five minutes for a connection whose turn it is."""
    while True:
        await asyncio.to_thread(read_due)
        await asyncio.sleep(300)
