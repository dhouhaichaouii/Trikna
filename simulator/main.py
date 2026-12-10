"""Run with python -m simulator.main. The simulator writes via HTTP only."""
import argparse
import csv
from datetime import datetime, timedelta
import logging
import os
import random
import time
from collections import deque
from uuid import uuid4

import httpx
from dotenv import load_dotenv

from backend.app.config import PUBLIC_DEMO, iso, now
from backend.app.schema import Telemetry
from .scenarios import SCENARIOS

log = logging.getLogger("trikna.simulator")


class Edge:
    def __init__(self, seed=42, maximum=30, noise=.12, battery=92, duration=45, level_scale=1):
        self.rng = random.Random(seed)
        self.maximum, self.noise, self.initial_battery, self.duration = maximum, noise, battery, duration
        self.level = 5
        self.level_scale = level_scale
        self.tick = 0
        self.buffer = []
        self.scenario = None
        self.local = "NORMAL"
        self.recent = deque(maxlen=8)

    def sample(self, scenario, manual, settings, interval, sid):
        if scenario != self.scenario:
            self.scenario, self.tick = scenario, 0
            self.recent.clear()
        t = min(1, self.tick * interval / self.duration)
        targets = {"slow_rise": 5+11*t, "rapid_flood": 5+25*t, "critical": 22+8*t,
                   "recession": 25-21*t, "frozen": 7, "lora_loss": 5+25*t}
        target = targets.get(scenario, 5) * self.level_scale
        noise = self.rng.gauss(0, self.noise) if scenario != "frozen" else 0
        level = round(min(self.maximum, max(0, manual.get("water_level_cm", target+noise))), 2)
        self.recent.append(level)
        elapsed = interval * (len(self.recent)-1)
        rate = round(max(-3000, min(3000, 60*(level-self.recent[0])/elapsed)), 2) if elapsed else 0
        self.level = level
        connected = manual.get("lora_connected", scenario != "lora_loss")
        mains = manual.get("mains_available", scenario != "power_loss")
        fault = {"sensor_disconnected":"SENSOR_DISCONNECTED", "invalid":"INVALID", "frozen":"FROZEN",
                 "prediction_unavailable":"PREDICTION_UNAVAILABLE"}.get(scenario)
        if scenario == "restart" and self.tick == 0:
            fault = "FIRMWARE_RESTART"
        valid = manual.get("sensor_valid", fault not in {"SENSOR_DISCONNECTED", "INVALID", "FROZEN"})
        if not valid and fault is None:
            fault = "SENSOR_DISCONNECTED"
        if valid and fault in {"SENSOR_DISCONNECTED", "INVALID", "FROZEN"}:
            fault = None
        battery = 12 if manual.get("low_battery", scenario == "low_battery") else max(0, self.initial_battery - (0 if mains else self.tick*.05))
        active = "FAULT" if not valid else "CRITICAL" if level >= settings["critical"] - (.5 if self.local == "CRITICAL" else 0) else (
            "WARNING" if level >= settings["warning"] - (.5 if self.local in {"WARNING","CRITICAL"} else 0) else "NORMAL")
        self.local = active
        flow = round(manual.get("flow_rate_l_min", level*.22), 2)
        self.tick += 1
        msg = Telemetry(message_id=uuid4().hex, station_id=sid, timestamp=now(), water_level_cm=level if valid else None,
                        flow_rate_l_min=flow, rise_rate_cm_per_min=rate if valid else None, sensor_valid=valid,
                        battery_percent=battery, battery_voltage_v=round(3.3+.9*battery/100, 2), mains_available=mains,
                        power_source="EXTERNAL" if mains else "BATTERY", lora_connected=connected, rssi_dbm=-72 if connected else None,
                        snr_db=8.5 if connected else None, local_alert_active=active in {"WARNING","CRITICAL"},
                        local_alert_state=active, fault_code=fault, source="SIMULATED", firmware_version="simulator-v1")
        virtual = {"water_level_cm": level, "flow_rate_l_min": flow, "sensor_valid": valid, "lora_connected": connected,
                   "mains_available": mains, "battery_percent": battery, "led": {"NORMAL":"TEAL", "WARNING":"AMBER"}.get(active,"RED"),
                   "buzzer": active in {"WARNING","CRITICAL"}}
        return msg, virtual


class Gateway:
    def __init__(self, client):
        self.client = client

    def upload(self, edge, message):
        edge.buffer.append(message)
        if PUBLIC_DEMO and len(edge.buffer) > 120:
            del edge.buffer[0]
        if not message.lora_connected:
            return
        while edge.buffer:
            chunk = edge.buffer[:500]
            result = self.client.post("telemetry/batch", json=[m.model_dump(mode="json") for m in chunk])
            result.raise_for_status()
            del edge.buffer[:len(chunk)]


def replay(client, path, sid, speed):
    with open(path, encoding="utf-8-sig", newline="") as source:
        previous = None
        for row in csv.DictReader(source):
            timestamp = datetime.fromisoformat(row["timestamp"])
            if previous:
                time.sleep(max(0, (timestamp-previous).total_seconds()/speed))
            previous = timestamp
            level = row["water_level_cm"]
            msg = Telemetry(message_id=row.get("message_id") or f"csv-{iso(timestamp)}", station_id=sid, timestamp=timestamp,
                            water_level_cm=float(level) if level else None, sensor_valid=bool(level),
                            source="SIMULATED", firmware_version="csv-replay-v1")
            client.post("telemetry", json=msg.model_dump(mode="json")).raise_for_status()


def run(args, client):
    def new_edges():
        return [Edge(args.seed+i, args.maximum, args.noise, args.battery, args.duration, args.level_scale)
                for i in range(args.stations)]

    edges = new_edges()
    gateway = Gateway(client)
    reset = None
    state = None
    while True:
        try:
            response = client.get("simulation/worker")
            response.raise_for_status()
            state = response.json()
        except httpx.HTTPError as exc:
            log.warning("Control API unavailable: %s", exc)
        if not state:
            time.sleep(2)
            continue
        if reset is not None and reset != state["reset"]:
            edges = new_edges()
        reset = state["reset"]
        if state["status"] != "running":
            time.sleep(.5)
            continue
        interval = args.interval or state["settings"]["sampling_seconds"]
        for i, edge in enumerate(edges):
            sid = args.station if i == 0 else f"TRIKNA-{i+1:03}"
            scenario = (args.scenario or state["scenario"]) if i == 0 else ("normal","slow_rise","critical","normal","normal")[i-1]
            msg, virtual = edge.sample(scenario, state["manual"] if i == 0 else {}, state["settings"], interval, sid)
            try:
                gateway.upload(edge, msg)
            except httpx.HTTPError as exc:
                log.warning("Telemetry buffered for %s: %s", sid, exc)
            if i == 0:
                try:
                    client.post("simulation/worker", json={**virtual, "buffered": len(edge.buffer), "revision": state["revision"]}).raise_for_status()
                except httpx.HTTPError as exc:
                    log.warning("Virtual state unavailable: %s", exc)
        time.sleep(interval/(args.speed or state["speed"]))


def main():
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if os.getenv("DATA_MODE", "SIMULATION") != "SIMULATION" or os.getenv("SIMULATION_ENABLED", "true").lower() != "true":
        return
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.getenv("SIMULATOR_API_URL", "http://127.0.0.1:8000/api/v1/"))
    parser.add_argument("--station", default="TRIKNA-001")
    parser.add_argument("--stations", type=int, choices=range(1,7), default=6)
    parser.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--interval", type=float)
    parser.add_argument("--speed", type=float)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--duration", type=float, default=45)
    parser.add_argument("--maximum", type=float, default=30)
    parser.add_argument("--noise", type=float, default=.12)
    parser.add_argument("--level-scale", type=float, default=1)
    parser.add_argument("--battery", type=float, default=92)
    parser.add_argument("--csv")
    args = parser.parse_args()
    if any(v is not None and v <= 0 for v in (args.interval,args.speed,args.duration,args.maximum,args.level_scale)) or args.noise < 0 or not 0 <= args.battery <= 100:
        parser.error("Invalid simulator limits")
    with httpx.Client(base_url=args.url.rstrip("/")+"/", headers={"X-Device-Key":os.getenv("SIMULATOR_API_KEY","local-demo-simulator-key")}, timeout=5) as client:
        if args.csv:
            replay(client, args.csv, args.station, args.speed or 1)
        else:
            run(args, client)


if __name__ == "__main__":
    main()
