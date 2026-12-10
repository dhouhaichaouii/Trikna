from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from simulator.scenarios import SCENARIOS
from .config import PUBLIC_DEMO, SIM_ENABLED, iso
from .db import Audit, Session, SimulationSession
from .monitoring import options
from .realtime import publish
from .security import expert, simulation_worker

router = APIRouter(tags=["Simulation"])
DEFAULT = {"status": "running", "scenario": "normal", "speed": 1, "revision": 0, "reset": 0, "manual": {}, "virtual": {}}


class Controls(BaseModel):
    scenario: str | None = None
    speed: float | None = Field(None, ge=.25, le=20)
    water_level_cm: float | None = Field(None, ge=0, le=100)
    flow_rate_l_min: float | None = Field(None, ge=0, le=100)
    lora_connected: bool | None = None
    mains_available: bool | None = None
    sensor_valid: bool | None = None
    low_battery: bool | None = None


class Virtual(BaseModel):
    revision: int
    water_level_cm: float
    flow_rate_l_min: float
    sensor_valid: bool
    lora_connected: bool
    mains_available: bool
    battery_percent: float
    led: Literal["TEAL", "AMBER", "RED"]
    buzzer: bool
    buffered: int


def session(db, lock=False):
    if not SIM_ENABLED:
        raise HTTPException(404, "Simulation is disabled")
    row = db.get(SimulationSession, 1)
    if not row:
        raise HTTPException(503, "Simulator initializing")
    if lock:
        db.execute(update(SimulationSession).where(SimulationSession.id == 1).values(timestamp=row.timestamp))
        db.refresh(row)
    return row


def initialize(db):
    if SIM_ENABLED and db.get(SimulationSession, 1) is None:
        db.add(SimulationSession(id=1, timestamp=iso(), data=DEFAULT))


@router.get("/scenarios")
def scenarios(actor: str = Depends(expert)):
    return SCENARIOS


@router.get("/status")
def status(actor: str = Depends(expert)):
    with Session() as db:
        return session(db).data


@router.get("/worker", dependencies=[Depends(simulation_worker)])
def worker():
    with Session() as db:
        return {**session(db).data, "settings": options(db, "TRIKNA-001")}


@router.post("/worker", dependencies=[Depends(simulation_worker)])
def state(payload: Virtual):
    with Session.begin() as db:
        row = session(db, True)
        if payload.revision == row.data["revision"]:
            row.data = {**row.data, "virtual": {**payload.model_dump(), "timestamp": iso()}}
    return {"ok": True}


@router.post("/{action}")
async def control(action: Literal["start", "pause", "stop", "reset", "scenario", "controls"], body: Controls | None = None,
                  actor: str = Depends(expert)):
    input_data = (body or Controls()).model_dump(exclude_none=True)
    scenario = input_data.pop("scenario", None)
    speed = input_data.pop("speed", None)
    if PUBLIC_DEMO and speed not in (None, 1):
        raise HTTPException(422, "Public demo sampling runs at real-time speed")
    if scenario and scenario not in SCENARIOS:
        raise HTTPException(422, "Unknown scenario")
    with Session.begin() as db:
        row = session(db, True)
        data = {**row.data, "revision": row.data["revision"] + 1}
        if action == "reset":
            data = {**DEFAULT, "status": "stopped", "revision": data["revision"], "reset": data["reset"] + 1}
        else:
            if action in {"start", "pause", "stop"}:
                data["status"] = {"start": "running", "pause": "paused", "stop": "stopped"}[action]
            if scenario:
                data.update(scenario=scenario, manual={})
            if speed:
                data["speed"] = speed
            data["manual"] = {**data["manual"], **input_data}
        row.data = data
        db.add(Audit(timestamp=iso(), data={"actor": actor, "action": f"simulation.{action}"}))
    publish([("simulation.status_changed", {"status": data["status"], "scenario": data["scenario"]})])
    return data
