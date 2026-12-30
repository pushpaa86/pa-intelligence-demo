"""One web address for the whole app: the built website, with the API under /api.
Used for the public demo: PUBLIC_DEMO=1 uvicorn app.public:site"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.main import app, lifespan

WEBSITE = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@asynccontextmanager
async def start(_site):
    async with lifespan(app):
        yield


site = FastAPI(lifespan=start, docs_url=None, redoc_url=None, openapi_url=None)
site.mount("/api", app)
site.mount("/", StaticFiles(directory=WEBSITE, html=True), name="website")
