from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select, update

from .config import SOURCE, iso, now, station_stale_seconds
from .db import Alert, DeviceEvent, Observation, Station, StationConfig
from .schema import StationSettings

RANK = dict(UNKNOWN=-1, NORMAL=0, MODERATE=1, HIGH=2, CRITICAL=3)
KINDS = {
    "rising_water": ("MODERATE", "Water level rising quickly"),
    "warning_threshold": ("HIGH", "Warning threshold exceeded"),
    "critical_threshold": ("CRITICAL", "Critical threshold exceeded"),
    "sensor_disconnected": ("HIGH", "Water sensor disconnected"),
    "invalid_measurement": ("HIGH", "Invalid water measurement"),
    "frozen_sensor": ("HIGH", "Frozen sensor values"),
    "low_battery": ("MODERATE", "Low battery"),
    "power_interruption": ("MODERATE", "External power interrupted"),
    "communication_loss": ("HIGH", "Station communication lost"),
    "communication_restored": ("NORMAL", "Station communication restored"),
    "firmware_restart": ("MODERATE", "Firmware restarted"),
    "prediction_unavailable": ("MODERATE", "Prediction unavailable"),
}


def station(db, station_id):
    row = db.get(Station, station_id)
    if not row or row.source != SOURCE:
        raise HTTPException(404, "Station not found")
    return row


def options(db, station_id):
    record = db.get(StationConfig, station_id)
    settings = record.options if record else StationSettings().model_dump()
    return {**settings, "stale_seconds": station_stale_seconds(station_id, SOURCE, settings["stale_seconds"])}


def observations(db, station_id, start=None, end=None):
    q = select(Observation).where(Observation.station_id == station_id, Observation.source == SOURCE)
    if start:
        q = q.where(Observation.timestamp >= start)
    if end:
        q = q.where(Observation.timestamp <= end)
    return q.order_by(Observation.timestamp.desc(), Observation.id.asc())


def observation(row):
    return {**row.payload, "received_at": row.received_at}


def latest(db, station_id):
    return db.scalar(observations(db, station_id).limit(1))


def stale(row, settings):
    return not row or now() - datetime.fromisoformat(row.timestamp) >= timedelta(seconds=settings["stale_seconds"])


def risk(payload, settings, previous="UNKNOWN"):
    if not payload or not payload["sensor_valid"] or payload["water_level_cm"] is None:
        return "UNKNOWN"
    level = payload["water_level_cm"]
    if payload["local_alert_state"] == "CRITICAL" or level >= settings["critical"] - (0.5 if previous == "CRITICAL" else 0):
        return "CRITICAL"
    if level >= settings["warning"] - (0.5 if previous in {"HIGH", "CRITICAL"} else 0):
        return "HIGH"
    if level >= .75 * settings["warning"] or (payload["rise_rate_cm_per_min"] or 0) >= 2:
        return "MODERATE"
    return "NORMAL"


def alert_dict(row):
    return {"id": row.id, "station_id": row.station_id, "timestamp": row.timestamp, "type": row.kind,
            "active": row.active_key is not None, "acknowledged_by": row.acknowledged_by, **row.data}


def alerts_for(db, station_id=None):
    q = select(Alert).join(Station).where(Station.source == SOURCE).order_by(Alert.timestamp.desc(), Alert.id.desc())
    return q.where(Alert.station_id == station_id) if station_id else q


def snapshot(db, row, public=False):
    settings = options(db, row.id)
    reading = latest(db, row.id)
    p = observation(reading) if reading else None
    old = stale(reading, settings)
    disconnected = row.source == "SIMULATED" and p is not None and p.get("lora_connected") is False
    communication_state = "DISCONNECTED" if old else p.get("communication_mode") or "UNKNOWN"
    observed = "UNKNOWN" if old or disconnected else risk(p, settings, p.get("observed_risk", "UNKNOWN"))
    health = "OFFLINE" if old or disconnected else "FAULT" if not p["sensor_valid"] else (
        "DEGRADED" if p["mains_available"] is False or (p["battery_percent"] is not None and p["battery_percent"] <= 20) else "ONLINE")
    active = db.scalars(alerts_for(db, row.id).where(Alert.active_key.is_not(None))).all()
    result = {"id": row.id, "source": row.source, "authority_road_status": None, **row.info, "risk": observed, "health": health,
              "stale": old, "last_update": reading.timestamp if reading else None, "active_alerts": len(active),
              "communication_state": communication_state}
    if public:
        result["latest"] = ({k: p[k] for k in ("water_level_cm", "rainfall_mm", "timestamp", "sensor_valid")} if p else None)
        result["warnings"] = [a.data["description"] for a in active if a.kind in {"communication_loss", "warning_threshold", "critical_threshold", "rising_water"}]
    else:
        result.update(latest=p, settings=settings, alerts=[alert_dict(a) for a in active])
    return result


def condition(db, station_id, kind, active, timestamp, events, instant=False):
    key = f"{station_id}/{kind}"
    row = db.scalar(select(Alert).where(Alert.active_key == key))
    if row and not active:
        row.active_key = None
        row.data = {**row.data, "resolved_at": timestamp}
        events.append(("alert.updated", alert_dict(row)))
    if active and not row:
        severity, description = KINDS[kind]
        row = Alert(station_id=station_id, timestamp=timestamp, kind=kind, active_key=None if instant else key,
                    data={"severity": severity, "description": description, "resolved_at": timestamp if instant else None})
        db.add(row)
        db.flush()
        events.append(("alert.created", alert_dict(row)))


def connectivity(db, row, offline, timestamp, events):
    prior = db.scalar(select(Alert).where(Alert.active_key == f"{row.id}/communication_loss"))
    condition(db, row.id, "communication_loss", offline, timestamp, events)
    if bool(prior) != offline:
        name = "communication_lost" if offline else "communication_restored"
        db.add(DeviceEvent(station_id=row.id, timestamp=timestamp, data={"type": name}))
        if not offline:
            condition(db, row.id, "communication_restored", True, timestamp, events, instant=True)
        events.append(("station.status_changed", {"station_id": row.id, "offline": offline}))


def reconcile(db):
    events = []
    for row in db.scalars(select(Station).where(Station.source == SOURCE)).all():
        db.execute(update(Station).where(Station.id == row.id).values(source=row.source))
        recent = latest(db, row.id)
        if recent is None and row.source == "HARDWARE":
            continue
        offline = stale(recent, options(db, row.id)) or (
            row.source == "SIMULATED" and recent.payload.get("lora_connected") is False
        )
        connectivity(db, row, offline, iso(), events)
    return events


def ingest(db, message, source):
    row = station(db, message.station_id)
    if row.source != source or message.source != source:
        raise HTTPException(409, "Payload source does not match station credentials")
    # Acquire the station write lock before reading live state or checking deduplication.
    db.execute(update(Station).where(Station.id == row.id).values(source=row.source))
    duplicate = db.scalar(select(Observation.id).where(
        Observation.station_id == row.id, Observation.source == source, Observation.message_id == message.message_id))
    if duplicate is not None:
        return {"message_id": message.message_id, "duplicate": True, "live": False}, []
    previous = latest(db, row.id)
    ts = iso(message.timestamp)
    live = previous is None or ts > previous.timestamp
    settings = options(db, row.id)
    if row.info.get("hardware_profile") and message.sensor_valid and message.water_level_cm > row.info["tank_height_cm"]:
        raise HTTPException(422, "Measured height exceeds the configured laboratory tank")
    payload = message.model_dump(mode="json")
    payload["timestamp"] = ts
    prior = previous.payload if previous else {}
    payload["observed_risk"] = risk(payload, settings, prior.get("observed_risk", "UNKNOWN") if live else "UNKNOWN")
    record = Observation(station_id=row.id, source=source, message_id=message.message_id,
                         timestamp=ts, received_at=iso(), payload=payload)
    db.add(record)
    events = [("telemetry.updated", {"station_id": row.id, "live": live, "timestamp": ts})]
    if live and not stale(record, settings):
        category = payload["observed_risk"]
        fault = message.fault_code
        states = {
            "rising_water": message.sensor_valid and (message.rise_rate_cm_per_min or 0) >= 2,
            "warning_threshold": category in {"HIGH", "CRITICAL"},
            "critical_threshold": category == "CRITICAL",
            "sensor_disconnected": fault == "SENSOR_DISCONNECTED",
            "invalid_measurement": not message.sensor_valid and fault not in {"SENSOR_DISCONNECTED", "FROZEN"},
            "frozen_sensor": fault == "FROZEN",
            "low_battery": message.battery_percent is not None and message.battery_percent <= 20,
            "power_interruption": message.mains_available is False,
        }
        for kind, active in states.items():
            if category == "UNKNOWN" and kind in {"rising_water", "warning_threshold", "critical_threshold"}:
                continue
            condition(db, row.id, kind, active, ts, events)
        if fault == "PREDICTION_UNAVAILABLE":
            condition(db, row.id, "prediction_unavailable", True, ts, events)
        connectivity(db, row, row.source == "SIMULATED" and message.lora_connected is False, ts, events)
        rebooted = bool(message.boot_id and prior.get("boot_id") and message.boot_id != prior["boot_id"])
        if rebooted and fault != "FIRMWARE_RESTART":
            db.add(DeviceEvent(station_id=row.id, timestamp=ts, data={"type": "FIRMWARE_RESTART", "boot_id": message.boot_id}))
            condition(db, row.id, "firmware_restart", True, ts, events, instant=True)
        if fault != prior.get("fault_code"):
            if fault:
                db.add(DeviceEvent(station_id=row.id, timestamp=ts, data={"type": fault}))
                events.append(("device.fault", {"station_id": row.id, "fault": fault}))
            if prior.get("fault_code"):
                db.add(DeviceEvent(station_id=row.id, timestamp=ts, data={"type": "recovered", "fault": prior["fault_code"]}))
                events.append(("device.recovered", {"station_id": row.id, "fault": prior["fault_code"]}))
            if fault == "FIRMWARE_RESTART":
                condition(db, row.id, "firmware_restart", True, ts, events, instant=True)
        if category != prior.get("observed_risk"):
            events.append(("station.status_changed", {"station_id": row.id, "risk": category}))
    return {"message_id": message.message_id, "duplicate": False, "live": live}, events
