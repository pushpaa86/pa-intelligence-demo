"""Signing in, for when a business uses the app. Off unless LOGIN_REQUIRED=1.

Owners manage people and see every floor. Editors work on the floors they are given.
Viewers can look and run the team there, but change nothing. Passwords are never stored:
only a salted scrypt hash is, and sign-in tokens are stored as hashes too."""

import hashlib
import hmac
import json
import os
import re
import secrets
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from app.db import Attempt, Person, SessionLocal, SignIn
from app.demo import ALLOWED, DEMO
from app.rooms import ROOMS, room

COOKIE = "pa_session"
DAYS = 7
LEAST = 10  # characters in a password
TRIES, WINDOW = 5, timedelta(minutes=15)
ROLES = ("owner", "editor", "viewer")
OPEN = {"/", "/health", "/auth/me", "/auth/setup", "/auth/sign-in", "/auth/sign-out", "/connect/callback"}
OWNER_ONLY = ("/auth/people", "/history/backup", "/history/restore")
SETUP_CODE = os.environ.get("SETUP_CODE") or secrets.token_hex(4)
_DUMMY = "00" * 16 + "$" + "00" * 32

who: ContextVar[dict | None] = ContextVar("who", default=None)


def required() -> bool:
    return not DEMO and os.environ.get("LOGIN_REQUIRED") == "1"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _scrypt(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32).hex()


def hash_password(password: str) -> str:
    if len(password) < LEAST:
        raise HTTPException(status_code=422, detail=f"Please use a password of at least {LEAST} characters.")
    if len(password) > 200:
        raise HTTPException(status_code=422, detail="Please use a shorter password.")
    salt = secrets.token_hex(16)
    return f"{salt}${_scrypt(password, salt)}"


def _matches(password: str, saved: str) -> bool:
    salt, _, right = saved.partition("$")
    return hmac.compare_digest(_scrypt(password[:200], salt), right)


def tidy_email(email: str) -> str:
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 200:
        raise HTTPException(status_code=422, detail="Please enter a full email address.")
    return email


def _token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def about(p: Person) -> dict:
    floors = list(ROOMS) if p.role == "owner" else [f for f in json.loads(p.floors) if f in ROOMS]
    return {"id": p.id, "name": p.name, "email": p.email, "role": p.role, "floors": floors, "must_change": p.must_change}


def slow_down(session, key: str) -> None:
    """Five wrong tries in 15 minutes, then wait. The same answer for real and made-up emails."""
    since = _now() - WINDOW
    session.query(Attempt).filter(Attempt.at < since).delete()
    if session.query(Attempt).filter(Attempt.key == key).count() >= TRIES:
        session.commit()
        raise HTTPException(status_code=429, detail="Too many wrong tries. Please wait 15 minutes and try again.")


def wrong(session, key: str, message: str):
    session.add(Attempt(key=key, at=_now()))
    session.commit()
    raise HTTPException(status_code=401, detail=message)


def check_password(session, email: str, password: str) -> Person:
    slow_down(session, email)
    p = session.query(Person).filter(Person.email == email).first()
    if not _matches(password, p.password if p else _DUMMY) or p is None:
        wrong(session, email, "The email or password is not right.")
    session.query(Attempt).filter(Attempt.key == email).delete()
    return p


def open_session(session, p: Person) -> str:
    raw = secrets.token_urlsafe(32)
    session.query(SignIn).filter(SignIn.expires < _now()).delete()
    session.add(SignIn(token=_token(raw), person=p.id, expires=_now() + timedelta(days=DAYS)))
    return raw


def current(request: Request) -> dict | None:
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    session = SessionLocal()
    try:
        found = session.get(SignIn, _token(raw))
        if found is None or found.expires < _now():
            return None
        p = session.get(Person, found.person)
        return about(p) if p else None
    finally:
        session.close()


def close_session(raw: str | None) -> None:
    session = SessionLocal()
    try:
        if raw:
            session.query(SignIn).filter(SignIn.token == _token(raw)).delete()
            session.commit()
    finally:
        session.close()


async def guard(request: Request):
    """Runs before every request, so a route added later is closed unless it is listed as open."""
    if not required():
        return
    path = request.scope["route"].path
    if path in OPEN:
        return
    me = current(request)
    if me is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    who.set(me)
    if path == "/auth/password":
        return
    if me["must_change"]:
        raise HTTPException(status_code=403, detail="Please choose your own password first.")
    if path.startswith(OWNER_ONLY):
        if me["role"] != "owner":
            raise HTTPException(status_code=403, detail="Only an owner can do this.")
        return
    if room() not in me["floors"]:
        raise HTTPException(status_code=403, detail="You do not have access to this floor.")
    if me["role"] == "viewer" and request.method != "GET" and path not in ALLOWED | {"/faults/browser"}:
        raise HTTPException(status_code=403, detail="You can look, but not change anything. Please ask an owner.")


def floors() -> set:
    """The floors this person may see. Without a login, all of them."""
    me = who.get()
    return set(me["floors"]) if me else set(ROOMS)


def signature() -> str:
    me = who.get()
    return f" By {me['name']}." if me else ""
