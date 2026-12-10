import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import sys

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .config import PUBLIC_DEMO, SIM_ENABLED, SOURCE, setting
from .db import Base, Session, engine
from .demo import seed
from .monitoring import reconcile
from .prediction import refresh_demo, refresh_hardware
from .realtime import publish, stream
from .simulation import initialize, router as simulation_router
from .public_demo import DemoFrontend, limit_writes, prune
from . import xgb_prediction

logger = logging.getLogger(__name__)


def startup():
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(engine)
    with Session.begin() as db:
        seed(db)
        initialize(db)
    if (SOURCE == "HARDWARE" or PUBLIC_DEMO) and xgb_prediction.model_directory():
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
        await asyncio.sleep(.5 if (SOURCE == "HARDWARE" or PUBLIC_DEMO) and xgb_prediction.model_directory() else 4)
        try:
            publish(await asyncio.to_thread(refresh_predictions))
        except Exception:
            logger.exception("Forecast refresh failed")


def prune_demo():
    with Session.begin() as db:
        prune(db)


async def run_public_simulator():
    while True:
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "simulator.main", "--url",
            f"http://127.0.0.1:{setting('PORT', '8000')}/api/v1/",
            "--stations", "1", "--interval", "1", "--speed", "1", "--maximum", "10", "--level-scale", "0.5",
        )
        try:
            await process.wait()
        finally:
            if process.returncode is None:
                process.terminate()
                await process.wait()
        await asyncio.sleep(3)


async def maintain_demo():
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(prune_demo)
        except Exception:
            logger.exception("Demo retention failed")


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(startup)
    tasks = [asyncio.create_task(watch())]
    if SIM_ENABLED or SOURCE == "HARDWARE":
        tasks.append(asyncio.create_task(watch_predictions()))
    if PUBLIC_DEMO:
        tasks.extend([asyncio.create_task(run_public_simulator()), asyncio.create_task(maintain_demo())])
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="TRIKNA Flood Monitoring", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[] if PUBLIC_DEMO else setting("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(","),
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type", "X-Device-Key"])
app.include_router(router, prefix="/api/v1")
app.include_router(simulation_router, prefix="/api/v1/simulation")


@app.exception_handler(HTTPException)
async def error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.websocket("/ws/monitoring")
async def monitoring(socket: WebSocket):
    await stream(socket)


if PUBLIC_DEMO:
    app.middleware("http")(limit_writes)
    app.mount("/", DemoFrontend(directory="/app/frontend-dist", html=True), name="public-demo")
