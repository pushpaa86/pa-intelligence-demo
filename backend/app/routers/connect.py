"""The Connect page: sign in with Google or Instagram, read now, choose a place, disconnect."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app import auth, connect, shopify
from app.demo import DEMO
from app.rooms import room

router = APIRouter(prefix="/connect", tags=["connect"])
MARK = "pa_connect"
Provider = Literal["instagram", "youtube", "reviews", "website", "database"]


def _here(provider: str):
    if not connect.belongs(provider, room()):
        raise HTTPException(status_code=404, detail="This connection belongs to another floor.")


@router.get("")
def connections():
    allowed = auth.floors()
    shop = shopify.status()
    return {"demo": DEMO, "connections": connect.listed(room(), allowed), "shop": shop if shop["floor"] and shop["floor"] == room() and room() in allowed else None}


class StartIn(BaseModel):
    address: str  # the page's own address. Google and Instagram only accept one that was registered with them


@router.post("/{provider}/start")
def start(provider: Literal["instagram", "youtube", "reviews", "website"], body: StartIn, response: Response):
    _here(provider)
    try:
        url, mark = connect.begin(provider, body.address)
    except connect.ConnectProblem as e:
        raise HTTPException(status_code=409, detail=str(e))
    # Lax, because the person comes back from another website
    response.set_cookie(MARK, mark, max_age=connect.MINUTES * 60, httponly=True, samesite="lax", secure=body.address.startswith("https"), path="/")
    return {"go": url}


class LoginIn(BaseModel):
    kind: Literal["postgres", "mysql"]
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    database: str = Field(min_length=1, max_length=120)
    user: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=500)


@router.post("/database/login")
def database_login(body: LoginIn):
    _here("database")
    try:
        connect.open_database({**body.model_dump(), "host": body.host.strip()})
        return connect.database_tables()
    except connect.ConnectProblem as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/database/tables")
def database_tables():
    _here("database")
    try:
        return connect.database_tables()
    except connect.ConnectProblem as e:
        raise HTTPException(status_code=502, detail=str(e))


class FigureIn(BaseModel):
    column: str
    how: Literal["sum", "mean"] = "sum"


class PlanIn(BaseModel):
    table: str
    date: str
    item: str | None = None
    place: str | None = None
    figures: list[FigureIn] = Field([], max_length=6)
    rows: str | None = Field(None, max_length=40, pattern=r"^[\w '-]*$")  # a name for the number of rows, such as Bookings
    replace: bool = False


@router.post("/database/plan")
def database_plan(body: PlanIn):
    _here("database")
    plan = {**body.model_dump(), "rows": (body.rows or "").strip() or None}
    try:
        connect.plan_database(plan)
    except connect.ConnectProblem as e:
        raise HTTPException(status_code=422, detail=str(e))
    return refresh("database")


@router.get("/callback")
def callback(request: Request, state: str = "", code: str | None = None):
    """Open to everyone, because the sign-in cookie does not travel back from Google. The one-time state and the mark in the browser guard it."""
    provider, word = connect.finish(state, request.cookies.get(MARK, ""), code)
    back = RedirectResponse(f"/?connect={word}&with={provider}#app", status_code=303, headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
    back.delete_cookie(MARK, path="/")
    return back


@router.post("/{provider}/refresh")
def refresh(provider: Provider):
    _here(provider)
    try:
        connect.refresh(provider)
    except connect.ConnectProblem as e:
        raise HTTPException(status_code=502, detail=str(e))
    return connections()


class PlaceIn(BaseModel):
    place: str


@router.post("/{provider}/place")
def place(provider: Provider, body: PlaceIn):
    _here(provider)
    try:
        connect.choose(provider, body.place)
    except connect.ConnectProblem as e:
        raise HTTPException(status_code=422, detail=str(e))
    return refresh(provider)


@router.post("/{provider}/seen")
def seen(provider: Provider):
    _here(provider)
    connect.seen(provider)
    return connections()


@router.delete("/{provider}")
def disconnect(provider: Provider):
    _here(provider)
    return {"said": connect.forget(provider), **connections()}
