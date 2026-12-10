import asyncio
from contextlib import asynccontextmanager, suppress
import logging

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .config import SIM_ENABLED, SOURCE, setting
from .db import Base, Session, engine
from .demo import seed
from .monitoring import reconcile
from .prediction import refresh_demo, refresh_hardware
from .realtime import publish, stream
from .simulation import initialize, router as simulation_router
from . import xgb_prediction

logger = logging.getLogger(__name__)


def startup():
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
    with Session.begin() as db:
        seed(db)
        initialize(db)
    if SOURCE == "HARDWARE" and xgb_prediction.model_directory():
        _, error = xgb_prediction.startup_model(xgb_prediction.model_directory())
        if error:
            logger.warning("%s", error)


def check_links():
    with Session.begin() as db:
        return reconcile(db)


async def watch():
    while True:
        await asyncio.sleep(4)
        try:
            publish(await asyncio.to_thread(check_links))
        except Exception:
            logger.exception("Connectivity check failed")


def refresh_predictions():
    with Session.begin() as db:
        return refresh_hardware(db) if SOURCE == "HARDWARE" else refresh_demo(db)


async def watch_predictions():
    while True:
        await asyncio.sleep(.5 if SOURCE == "HARDWARE" and xgb_prediction.model_directory() else 4)
        try:
            publish(await asyncio.to_thread(refresh_predictions))
        except Exception:
            logger.exception("Forecast refresh failed")


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(startup)
    tasks = [asyncio.create_task(watch())]
    if SIM_ENABLED or SOURCE == "HARDWARE":
        tasks.append(asyncio.create_task(watch_predictions()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="TRIKNA Flood Monitoring", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=setting("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(","),
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type", "X-Device-Key"])
app.include_router(router, prefix="/api/v1")
app.include_router(simulation_router, prefix="/api/v1/simulation")


@app.exception_handler(HTTPException)
async def error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.websocket("/ws/monitoring")
async def monitoring(socket: WebSocket):
    await stream(socket)
