"""USB serial to authenticated TRIKNA ingestion, with a durable HTTP outbox."""
from datetime import UTC, datetime, timedelta
import json
import logging
import sqlite3
import threading
import time

import httpx
import serial
from pydantic import BaseModel, ConfigDict, Field

from backend.app.schema import StationId, Telemetry
from .config import Settings

log = logging.getLogger("trikna.gateway")


class Frame(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    station_id: StationId
    boot_id: str = Field(pattern=r"^[0-9a-f]{16}$")
    sequence: int = Field(ge=0, le=4294967295)
    device_uptime_ms: int = Field(ge=0)
    age_ms: int = Field(ge=0, le=30_000)
    radio_received_ms: int = Field(gt=0)
    distance_cm: float | None = None
    water_level_cm: float | None = None
    rise_rate_cm_per_min: float | None = None
    sensor_valid: bool
    local_alert_state: str
    red_led_active: bool
    fault_code: str | None = None
    firmware_version: str
    rssi_dbm: float | None = None
    snr_db: float | None = None

    def telemetry(self, station, received):
        if self.station_id != station:
            raise ValueError("Packet belongs to a different station")
        radio_at = datetime.fromtimestamp(self.radio_received_ms / 1000, UTC)
        if radio_at > received + timedelta(seconds=2):
            raise ValueError("Receiver clock is ahead of the host")
        if not self.sensor_valid and (self.water_level_cm is not None or self.rise_rate_cm_per_min is not None):
            raise ValueError("Invalid measurement must omit height and rise rate")
        if self.sensor_valid and self.distance_cm is None:
            raise ValueError("Valid ultrasonic measurement requires distance")
        return Telemetry(station_id=self.station_id, message_id=f"{self.boot_id}-{self.sequence}",
                         timestamp=radio_at-timedelta(milliseconds=self.age_ms),
                         radio_received_at=radio_at, gateway_received_at=received,
                         timestamp_origin="RECEIVER_ESTIMATED", boot_id=self.boot_id,
                         sequence=self.sequence, device_uptime_ms=self.device_uptime_ms,
                         distance_cm=self.distance_cm, water_level_cm=self.water_level_cm,
                         rise_rate_cm_per_min=self.rise_rate_cm_per_min, sensor_valid=self.sensor_valid,
                         local_alert_state=self.local_alert_state, local_alert_active=self.red_led_active,
                         red_led_active=self.red_led_active, fault_code=self.fault_code,
                         firmware_version=self.firmware_version, rssi_dbm=self.rssi_dbm, snr_db=self.snr_db,
                         lora_connected=True, source="HARDWARE")


def open_queue(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, payload TEXT NOT NULL, error TEXT)")
    return db


def deliver(settings, stop):
    with open_queue(settings.queue) as db, httpx.Client(timeout=5) as client:
        while not stop.is_set():
            item = db.execute("SELECT id,payload FROM outbox WHERE error IS NULL ORDER BY rowid LIMIT 1").fetchone()
            if item is None:
                stop.wait(.25)
                continue
            uid, payload = item
            try:
                reply = client.post(settings.url+"/telemetry", content=payload, headers={
                    "Content-Type":"application/json", "X-Device-Key":settings.key})
                if reply.status_code in (400, 409, 413, 422):
                    error = f"HTTP {reply.status_code}"
                    log.error("Quarantined packet %s: %s", uid, error)
                    with db:
                        db.execute("UPDATE outbox SET error=? WHERE id=?", (error,uid))
                    continue
                reply.raise_for_status()
                with db:
                    db.execute("DELETE FROM outbox WHERE id=?", (uid,))
                log.info("Ingested %s%s", uid, " (duplicate acknowledged)" if reply.json().get("duplicate") else "")
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Ingestion failed for %s, preserving packet: %s", uid, exc)
                stop.wait(3)


def receive(settings, stop):
    with open_queue(settings.queue) as db:
        while not stop.is_set():
            try:
                with serial.Serial(settings.port, settings.baud, timeout=.4, write_timeout=1) as port:
                    log.info("Connected to %s at %d baud", settings.port, settings.baud)
                    port.reset_input_buffer()
                    next_sync = 0
                    pending = bytearray()
                    while not stop.is_set():
                        if time.monotonic() >= next_sync:
                            port.write(f"TRIKNA_SYNC {time.time_ns()//1_000_000}\n".encode("ascii"))
                            next_sync = time.monotonic() + 5
                        pending.extend(port.read_until(size=2048))
                        if not pending.endswith(b"\n"):
                            if len(pending) > 2048:
                                pending.clear()
                            continue
                        line = bytes(pending)
                        pending.clear()
                        if not line.lstrip().startswith(b'{'):
                            continue
                        received = datetime.now(UTC)
                        try:
                            data = json.loads(line)
                            if not isinstance(data, dict) or data.pop("type", None) != "trikna.telemetry.v1":
                                continue
                            sample = Frame.model_validate(data).telemetry(settings.station, received)
                            with db:
                                db.execute("INSERT OR IGNORE INTO outbox (id,payload) VALUES (?,?)",
                                           (sample.station_id+"/"+sample.message_id,sample.model_dump_json()))
                        except (ValueError, OverflowError, OSError) as exc:
                            log.warning("Ignored invalid serial telemetry: %s", exc)
            except serial.SerialException as exc:
                log.warning("Serial connection unavailable: %s", exc)
                stop.wait(2)


def main():
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = Settings.load()
    if not settings.key or not settings.port or not settings.station:
        raise SystemExit("Configure the COM port, station and device key")
    stop = threading.Event()
    sender = threading.Thread(target=deliver, args=(settings,stop), daemon=True)
    sender.start()
    try:
        receive(settings, stop)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        sender.join(timeout=6)


if __name__ == "__main__":
    main()
