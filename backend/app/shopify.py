"""Reads weekly visits, baskets, checkouts and orders by country from the owner's own Shopify shop.

It can ask one fixed question, which is written below, and it never writes. No customer, name,
address or order is ever asked for. The keys come from the environment: never from the screen,
a file or the database. Without keys, the connection is simply off."""

import asyncio
import json
import os
import re
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from app.db import LoadedData, Note, SessionLocal, WeeklyRecord
from app.demo import DEMO
from app.growing import add
from app.importer import ImportProblem, convert, save
from app.rooms import ROOMS, _current
from app.team import LONDON

API = "2026-10"
WEEKS = 12
MOST_ROWS = 1000  # Shopify stops here, so a full page means some are missing
EVERY = 6 * 3600
QUESTION = ("FROM sessions SHOW sessions, sessions_with_cart_additions, sessions_that_reached_checkout, sessions_that_completed_checkout "
            f"GROUP BY session_country TIMESERIES week SINCE startOfWeek(-{WEEKS}w) UNTIL today ORDER BY week ASC LIMIT {MOST_ROWS}")
QUERY = '{ shopifyqlQuery(query: "%s") { parseErrors tableData { rows } } shop { ianaTimezone } }' % QUESTION
COLUMNS = {"sessions": "Visits", "sessions_with_cart_additions": "Baskets", "sessions_that_reached_checkout": "Checkouts",
           "sessions_that_completed_checkout": "Orders"}
NAMES = ("SHOPIFY_SHOP", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET")
_token = {"value": None, "until": 0.0}
_one_at_a_time = threading.Lock()


class ShopProblem(RuntimeError):
    """A reason the person can understand. It never holds a key or Shopify's own reply."""


def missing() -> list[str]:
    return [n for n in NAMES if not os.environ.get(n, "").strip()]


def on() -> bool:
    return not DEMO and not missing()


def floor() -> str:
    """The floor with a marketing agent, unless another one is chosen."""
    chosen = os.environ.get("SHOPIFY_FLOOR", "")
    return chosen if chosen in ROOMS else next(k for k, r in ROOMS.items() if "marketer" in r["team"] and k != "practice")


def _shop() -> str:
    """Only a Shopify address is accepted, so the keys can never be sent anywhere else."""
    name = os.environ["SHOPIFY_SHOP"].strip().lower().removeprefix("https://").rstrip("/").removesuffix(".myshopify.com")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
        raise ShopProblem("SHOPIFY_SHOP should be the shop's own myshopify.com name, such as my-shop.")
    return f"https://{name}.myshopify.com"


def _post(url: str, **what) -> httpx.Response:
    try:
        return httpx.post(url, timeout=30, follow_redirects=False, **what)
    except httpx.HTTPError as e:
        raise ShopProblem("Shopify did not answer. It will be tried again later.") from e


def _get_token(shop: str) -> str:
    if _token["value"] and time.time() < _token["until"]:
        return _token["value"]
    r = _post(f"{shop}/admin/oauth/access_token", data={
        "grant_type": "client_credentials", "client_id": os.environ["SHOPIFY_CLIENT_ID"].strip(), "client_secret": os.environ["SHOPIFY_CLIENT_SECRET"].strip()})
    if r.status_code != 200:
        why = {"app_not_installed": "The app is not installed on the shop yet.",
               "shop_not_permitted": "The app and the shop are not in the same Shopify organisation.",
               "application_cannot_be_found": "The client ID is not right."}
        raise ShopProblem(next((v for k, v in why.items() if k in r.text), "Shopify did not accept the keys. Check the shop name, client ID and client secret."))
    try:
        body = r.json()
        _token.update(value=body["access_token"], until=time.time() + int(body.get("expires_in", 3600)) - 300)
    except (ValueError, KeyError, TypeError) as e:
        raise ShopProblem("Shopify's answer could not be read.") from e
    return _token["value"]


def _ask() -> dict:
    shop = _shop()
    r = _post(f"{shop}/admin/api/{API}/graphql.json", json={"query": QUERY}, headers={"X-Shopify-Access-Token": _get_token(shop)})
    if r.status_code == 401:
        _token["value"] = None
        raise ShopProblem("Shopify no longer accepts the keys. The app may have been removed from the shop.")
    try:
        body = r.json()
    except ValueError as e:
        raise ShopProblem("Shopify's answer could not be read.") from e
    if r.status_code != 200 or body.get("errors"):
        text = json.dumps(body.get("errors", ""))
        if "THROTTLED" in text:
            raise ShopProblem("Shopify is busy. It will be tried again later.")
        if "ccess denied" in text or "ACCESS_DENIED" in text:
            raise ShopProblem("Shopify refused the report. The app needs the read_reports scope and customer data access, levels 1 and 2.")
        raise ShopProblem("Shopify could not answer the question.")
    return body["data"]


def table(data: dict, today: date | None = None) -> pd.DataFrame:
    """Finished weeks only, in the shop's own time zone. A half week would look like a fall."""
    try:
        answer = data["shopifyqlQuery"]
        if answer["parseErrors"]:
            raise ShopProblem("Shopify changed how its reports are asked for. The app needs an update.")
        rows = answer["tableData"]["rows"]
        today = today or datetime.now(ZoneInfo(data["shop"]["ianaTimezone"])).date()
        if len(rows) >= MOST_ROWS:
            raise ShopProblem("There are too many rows to read at once, so nothing was changed.")
        out = [{"Week starting": r["week"][:10], "Country": r["session_country"] or "Unknown", **{to: int(r[was]) for was, to in COLUMNS.items()}}
               for r in rows if date.fromisoformat(r["week"][:10]) + timedelta(days=7) <= today]
    except (KeyError, TypeError, ValueError) as e:
        raise ShopProblem("Shopify's answer was not in the expected form, so nothing was changed.") from e
    if not out:
        raise ShopProblem("The shop has no finished week with visits yet.")
    return pd.DataFrame(out).astype(str)


def _same(raw: pd.DataFrame) -> bool:
    """True when these weeks are already here. Saving them again would push older versions out of the history."""
    keys = {c.lower(): c for c in COLUMNS.values()}
    new = {(r["Week starting"], r["Country"], k): float(r[c]) for r in raw.to_dict("records") for k, c in keys.items()}
    session = SessionLocal()
    try:
        rows = session.query(WeeklyRecord).filter(WeeklyRecord.room == _current.get(), WeeklyRecord.date.in_({date.fromisoformat(w) for w in raw["Week starting"]})).all()
        old = {(r.date.isoformat(), r.product, r.measure): float(r.value or 0) for r in rows if r.measure in keys}
    finally:
        session.close()
    weeks_here = {k[0] for k in old}
    return set(raw["Week starting"]) <= weeks_here and all(old.get(k, 0) == new.get(k, 0) for k in old.keys() | new.keys())


def _write(**facts) -> None:
    session = SessionLocal()
    try:
        session.merge(Note(key="shopify", value=json.dumps(facts)))
        session.commit()
    finally:
        session.close()


def refresh() -> dict:
    """Reads the shop and adds what is new to its floor. If anything goes wrong, the figures stay as they were."""
    if not on():
        raise ShopProblem("The shop is not connected.")
    if not _one_at_a_time.acquire(blocking=False):
        raise ShopProblem("The shop is being read already.")
    token = _current.set(floor())
    when = datetime.now(LONDON).replace(tzinfo=None).isoformat(timespec="minutes")
    last = status().get("last")
    try:
        raw = table(_ask())
        session = SessionLocal()
        try:
            empty = session.query(LoadedData).filter(LoadedData.room == _current.get()).first() is None
        finally:
            session.close()
        if empty:
            save(convert(raw, "website"), "Shopify visits", private=True)
            said = f"Loaded {raw['Week starting'].nunique()} weeks."
        elif _same(raw):
            said = "Nothing new. The figures are up to date."
        else:
            said = " ".join(n for n in add(raw, "Shopify", private=True) if n.startswith(("Added", "Updated")))
        _write(last=when, said=said, problem=None)
    except (ShopProblem, ImportProblem) as e:
        _write(last=last, said=None, problem=str(e), tried=when)
        raise ShopProblem(str(e)) from None
    finally:
        _current.reset(token)
        _one_at_a_time.release()
    return status()


def status() -> dict:
    session = SessionLocal()
    try:
        found = session.get(Note, "shopify")
        facts = json.loads(found.value) if found else {}
    finally:
        session.close()
    return {"on": on(), "floor": floor() if not DEMO else None, "missing": missing(), "last": facts.get("last"), "said": facts.get("said"), "problem": facts.get("problem")}


async def keep_reading() -> None:
    """When the app starts, and every six hours while it is open."""
    while True:
        try:
            await asyncio.to_thread(refresh)
        except ShopProblem:
            pass  # it is written down, and shown on the floor and the morning page
        except Exception as e:
            from app.faults import note_crash
            note_crash(e, "Reading the shop", floor())
        await asyncio.sleep(EVERY)
