from dotenv import load_dotenv

load_dotenv()  # picks up backend/.env locally; no-op if using Codespaces secrets

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agents.llm import has_key
from app.demo import read_only
from app.importer import NoData
from app.rooms import RoomMiddleware
from app.routers import analysis, analyst, data, manager, quality, research, specialists, team
from app.seed import seed_if_empty


@asynccontextmanager
async def lifespan(_app):
    seed_if_empty()
    yield


app = FastAPI(
    title="PA Intelligence API",
    description=(
        "A team of agents that finds what changed in weekly figures, checks its own "
        "numbers and recommends one next step, for any sector."
    ),
    version="0.4.0",
    lifespan=lifespan,
    dependencies=[Depends(read_only)],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # fine for local/dev; tighten before any real deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(RoomMiddleware)


@app.exception_handler(NoData)
def empty_room(_request, e):
    return JSONResponse(status_code=404, content={"detail": str(e)})


app.include_router(analysis.router)
app.include_router(team.router)
app.include_router(manager.router)
app.include_router(data.router)
app.include_router(specialists.router)
app.include_router(research.router)
app.include_router(analyst.router)
app.include_router(quality.router)


@app.get("/")
def root():
    return {"status": "ok", "service": "pa-intelligence-api", "phase": 2}


@app.get("/health")
def health():
    return {"status": "healthy", "ai_enabled": has_key()}
