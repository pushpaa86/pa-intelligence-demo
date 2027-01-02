from dotenv import load_dotenv

load_dotenv()  # picks up backend/.env locally; no-op if using Codespaces secrets

import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from app import auth as login
from app import connect as links
from app import shopify
from app.agents.llm import has_key
from app.demo import DEMO, read_only
from app.faults import note_crash
from app.importer import NoData
from app.rooms import RoomMiddleware
from app.routers import analysis, analyst, ask, auth, connect, customers, data, history, manager, planner, quality, research, shop, social, specialists, team, today, whole
from app.seed import seed_if_empty


@asynccontextmanager
async def lifespan(_app):
    seed_if_empty()
    if login.required():
        print(f"Sign-in is on. Setup code for the first owner: {login.SETUP_CODE}", flush=True)
    reading = asyncio.create_task(shopify.keep_reading()) if shopify.on() else None
    linked = None if DEMO else asyncio.create_task(links.keep_reading())
    yield
    for job in (reading, linked):
        if job:
            job.cancel()


app = FastAPI(
    title="PA Intelligence API",
    description=(
        "A team of agents that finds what changed in weekly figures, checks its own "
        "numbers and recommends one next step, for any sector."
    ),
    version="0.4.0",
    lifespan=lifespan,
    dependencies=[Depends(read_only), Depends(login.guard)],
    openapi_url=None if login.required() else "/openapi.json",  # no list of routes for strangers
)

app.add_middleware(RoomMiddleware)


@app.exception_handler(NoData)
def empty_room(_request, e):
    return JSONResponse(status_code=404, content={"detail": str(e)})


@app.exception_handler(Exception)
def broke(request, e):
    """Anything nobody expected. The person gets a plain sentence, and the office gets a note."""
    route = request.scope.get("route")
    note_crash(e, f"{request.method} {route.path if route else 'unknown'}", request.headers.get("x-room", ""))
    return JSONResponse(status_code=500, content={"detail": "Something in the app broke. Your figures are safe, and a note of it has been kept. Please try again."})


app.include_router(analysis.router)
app.include_router(team.router)
app.include_router(manager.router)
app.include_router(data.router)
app.include_router(specialists.router)
app.include_router(research.router)
app.include_router(analyst.router)
app.include_router(history.router)
app.include_router(auth.router)
app.include_router(planner.router)
app.include_router(ask.router)
app.include_router(social.router)
app.include_router(quality.router)
app.include_router(today.router)
app.include_router(shop.router)
app.include_router(connect.router)
app.include_router(whole.router)
app.include_router(customers.router)


@app.get("/")
def root():
    return {"status": "ok", "service": "pa-intelligence-api", "phase": 2}


@app.get("/health")
def health():
    return {"status": "healthy", "ai_enabled": has_key()}
