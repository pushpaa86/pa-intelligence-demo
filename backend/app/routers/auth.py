"""Signing in, and the people an owner lets in."""

import hmac
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import auth
from app.db import Person, SessionLocal, SignIn
from app.rooms import ROOMS

router = APIRouter(prefix="/auth", tags=["sign in"])


def _on():
    if not auth.required():
        raise HTTPException(status_code=404, detail="Signing in is switched off.")


def _give(response: Response, request: Request, raw: str):
    https = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0] == "https"
    response.set_cookie(auth.COOKIE, raw, max_age=auth.DAYS * 86400, httponly=True, samesite="strict", secure=https, path="/")


def _owners(session) -> int:
    return session.query(Person).filter(Person.role == "owner").count()


@router.get("/me")
def me(request: Request):
    if not auth.required():
        return {"required": False, "setup": False, "person": None}
    session = SessionLocal()
    try:
        empty = _owners(session) == 0
    finally:
        session.close()
    return {"required": True, "setup": empty, "person": auth.current(request)}


class SetupIn(BaseModel):
    code: str
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str


@router.post("/setup")
def setup(body: SetupIn, request: Request, response: Response):
    """Makes the first owner. The code is in the server's log, so a stranger cannot get here first."""
    _on()
    session = SessionLocal()
    try:
        if _owners(session):
            raise HTTPException(status_code=409, detail="This office already has an owner. Please sign in.")
        auth.slow_down(session, "setup")
        if not hmac.compare_digest(body.code.strip().encode(), auth.SETUP_CODE.encode()):
            auth.wrong(session, "setup", "The setup code is not right.")
        p = Person(name=body.name.strip(), email=auth.tidy_email(body.email), password=auth.hash_password(body.password),
                   role="owner", floors="[]", must_change=False)
        session.add(p)
        session.flush()
        _give(response, request, auth.open_session(session, p))
        session.commit()
        return auth.about(p)
    finally:
        session.close()


class SignInIn(BaseModel):
    email: str
    password: str


@router.post("/sign-in")
def sign_in(body: SignInIn, request: Request, response: Response):
    _on()
    session = SessionLocal()
    try:
        p = auth.check_password(session, body.email.strip().lower()[:200], body.password)
        _give(response, request, auth.open_session(session, p))
        session.commit()
        return auth.about(p)
    finally:
        session.close()


@router.post("/sign-out")
def sign_out(request: Request, response: Response):
    auth.close_session(request.cookies.get(auth.COOKIE))
    response.delete_cookie(auth.COOKIE, path="/")
    return {"signed_out": True}


class PasswordIn(BaseModel):
    now: str
    new: str


@router.post("/password")
def password(body: PasswordIn, request: Request, response: Response):
    """Choosing a new password signs this person out everywhere else."""
    _on()
    session = SessionLocal()
    try:
        p = auth.check_password(session, auth.who.get()["email"], body.now)
        if body.new == body.now:
            raise HTTPException(status_code=422, detail="Please choose a different password.")
        p.password, p.must_change = auth.hash_password(body.new), False
        session.query(SignIn).filter(SignIn.person == p.id).delete()
        _give(response, request, auth.open_session(session, p))
        session.commit()
        return auth.about(p)
    finally:
        session.close()


Role = Literal["owner", "editor", "viewer"]


class PersonIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str
    password: str  # a first password, changed at the first sign-in
    role: Role = "viewer"
    floors: list[str] = []


class PersonChange(BaseModel):
    role: Role
    floors: list[str] = []


def _floors(role: str, floors: list[str]) -> str:
    if set(floors) - set(ROOMS):
        raise HTTPException(status_code=422, detail="That floor does not exist.")
    if role != "owner" and not floors:
        raise HTTPException(status_code=422, detail="Please choose at least one floor.")
    return json.dumps([f for f in ROOMS if f in floors])


@router.get("/people")
def people():
    _on()
    session = SessionLocal()
    try:
        return {"people": [auth.about(p) for p in session.query(Person).order_by(Person.id)]}
    finally:
        session.close()


@router.post("/people")
def add_person(body: PersonIn):
    _on()
    session = SessionLocal()
    try:
        email = auth.tidy_email(body.email)
        if session.query(Person).filter(Person.email == email).first():
            raise HTTPException(status_code=409, detail="This person already has access.")
        session.add(Person(name=body.name.strip(), email=email, password=auth.hash_password(body.password), role=body.role,
                           floors=_floors(body.role, body.floors), must_change=True))
        session.commit()
    finally:
        session.close()
    return people()


@router.post("/people/{person}")
def change_person(person: int, body: PersonChange):
    _on()
    session = SessionLocal()
    try:
        p = session.get(Person, person)
        if p is None:
            raise HTTPException(status_code=404, detail="This person is not on the list.")
        if p.role == "owner" and body.role != "owner" and _owners(session) == 1:
            raise HTTPException(status_code=409, detail="The office needs at least one owner.")
        p.role, p.floors = body.role, _floors(body.role, body.floors)
        session.commit()
    finally:
        session.close()
    return people()


@router.delete("/people/{person}")
def remove_person(person: int):
    _on()
    session = SessionLocal()
    try:
        p = session.get(Person, person)
        if p is None:
            raise HTTPException(status_code=404, detail="This person is not on the list.")
        if p.role == "owner" and _owners(session) == 1:
            raise HTTPException(status_code=409, detail="The office needs at least one owner.")
        session.query(SignIn).filter(SignIn.person == p.id).delete()
        session.delete(p)
        session.commit()
    finally:
        session.close()
    return people()
