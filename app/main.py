from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.db import engine
from app.core.logging import configure_logging

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    yield
    await engine.dispose()


app = FastAPI(
    title="Rexy Social Media Autopilot API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health", tags=["ops"])
async def health() -> dict:
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
async def ready() -> dict:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.get("/metrics", tags=["ops"])
async def metrics() -> Response:
    """
    §22 mandates OpenTelemetry traces + metrics. That requires an OTel
    Collector endpoint to export to, which isn't part of this local-dev
    build; this placeholder keeps the documented route shape so a real
    Prometheus/OTel exporter can be dropped in without a routing change.
    """
    return Response(content="# OpenTelemetry/Prometheus exporter not configured\n", media_type="text/plain")
