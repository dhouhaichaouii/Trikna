import asyncio
import csv
from datetime import datetime, timedelta
from io import BytesIO, StringIO
from itertools import pairwise
from time import time_ns
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError
from pydantic import AwareDatetime
from sqlalchemy import func, select, text

from .config import PUBLIC_DEMO, SIM_ENABLED, SOURCE, classifier_enabled, iso, now, setting, station_stale_seconds
from .db import Alert, Audit, CitizenReport, DeviceEvent, Maintenance, Prediction, Session, Station, StationConfig, User
from .monitoring import alert_dict, alerts_for, condition, ingest, measurement_limit, observation_series, observations, options, snapshot, station
from .prediction import forecast
from .realtime import publish
from .public_demo import PHOTO_LIMIT, REPORT_LIMIT
from .schema import ForecastRequest, Login, ReportStatus, StationId, StationSettings, Telemetry
from . import xgb_prediction
from .security import expert, ingest_identity, token, verify_password

router = APIRouter()
Operator = Annotated[str, Depends(expert)]
Categories = Literal["flooded_road", "ford", "rising_oued", "debris", "bridge", "other"]


def audit(db, actor, action, target):
    db.add(Audit(timestamp=iso(), data={"actor": actor, "action": action, "target": str(target)}))


def all_stations(db, public=False):
    return [snapshot(db, s, public) for s in db.scalars(select(Station).where(Station.source == SOURCE).order_by(Station.id))]


@router.get("/health", tags=["System"])
def health():
    with Session() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "source": SOURCE, "simulation_enabled": SIM_ENABLED,
            **({"public_demo": True} if PUBLIC_DEMO else {})}


@router.get("/time", tags=["System"])
def server_time(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"unix_time_ms": time_ns() // 1_000_000}


@router.post("/auth/login", tags=["Authentication"])
def login(body: Login):
    if PUBLIC_DEMO and body.username != setting("DEMO_USER", "jury-demo"):
        raise HTTPException(401, "Invalid username or password")
    with Session.begin() as db:
        user = db.get(User, body.username)
        if not user or not verify_password(body.password, user.password):
            raise HTTPException(401, "Invalid username or password")
        audit(db, user.username, "login", user.username)
        return {"access_token": token(user.username), "token_type": "bearer"}


@router.get("/auth/me", tags=["Authentication"])
def me(actor: Operator):
    return {"username": actor, "role": "operator"}


@router.get("/public/stations", tags=["Citizen"])
def public_stations():
    show_lab = setting("HARDWARE_PUBLIC_LAB_ENABLED", "false").strip().lower() == "true"
    with Session() as db:
        result = []
        rows = db.scalars(select(Station).where(Station.source == SOURCE).order_by(Station.id))
        for row in rows:
            if row.source == "HARDWARE" and row.info.get("laboratory") and not (
                show_lab and row.id == "TRIKNA-LAB"
            ):
                continue
            data = snapshot(db, row, public=True)
            latest = data["latest"]
            available = (data["health"] != "OFFLINE" and latest is not None
                         and latest["sensor_valid"] and latest["water_level_cm"] is not None)
            forecast = (
                xgb_prediction.current_prediction(db, row.id)
                if available and classifier_enabled(row.id, row.source) else None
            )
            result.append({
                "id": row.id,
                "name": data["name"],
                "source": row.source,
                "available": available,
                "latest": {"water_level_cm": latest["water_level_cm"] if available else None} if latest else None,
                "risk": data["risk"] if available else "UNKNOWN",
                "last_update": data["last_update"],
                "predicted_risk_level": forecast["predicted_risk_level"] if forecast else "UNKNOWN",
                "anticipatory_alert_confirmed": bool(forecast and forecast["available"] and
                                                     forecast["anticipatory_alert_confirmed"]),
            })
        return result


@router.get("/stations", tags=["Monitoring"])
def stations(actor: Operator):
    with Session() as db:
        return all_stations(db)


@router.get("/dashboard/overview", tags=["Monitoring"])
def overview(actor: Operator, station_id: StationId | None = None):
    with Session() as db:
        stations = all_stations(db)
        row = next((s for s in stations if not station_id or s["id"] == station_id), None)
        recent = db.scalars(alerts_for(db).limit(8)).all()
        healthy = sum(s["health"] == "ONLINE" for s in stations)
        active = [a for s in stations for a in s["alerts"]]
        rain = []
        if row and SOURCE == "SIMULATED":
            for obs in db.scalars(observations(db, row["id"], iso(now()-timedelta(hours=6)))):
                if obs.payload["rainfall_mm"] is not None:
                    rain.append(obs.payload["rainfall_mm"])
        return {"station": row, "stations": stations, "station_count": len(stations), "healthy": healthy,
                "health_percent": round(100*healthy/len(stations)) if stations else None,
                "active_alerts": len(active), "critical_alerts": sum(a["severity"] == "CRITICAL" for a in active),
                "unacknowledged": sum(not a["acknowledged_by"] for a in active),
                "rainfall_mm": round(sum(rain), 2) if rain else None, "recent_alerts": [alert_dict(a) for a in recent]}


@router.get("/stations/{station_id}", tags=["Monitoring"])
@router.get("/stations/{station_id}/latest", tags=["Monitoring"])
def station_detail(station_id: StationId, actor: Operator):
    with Session() as db:
        return snapshot(db, station(db, station_id))


def records(db, model, sid, lower=None, upper=None, limit=100):
    q = select(model).where(model.station_id == sid).order_by(model.timestamp.desc())
    if lower:
        q = q.where(model.timestamp >= lower)
    if upper:
        q = q.where(model.timestamp <= upper)
    if limit:
        q = q.limit(limit)
    return [{"id": r.id, "timestamp": r.timestamp, **r.data} for r in db.scalars(q)]


@router.get("/stations/{station_id}/health", tags=["Monitoring"])
def station_health(station_id: StationId, actor: Operator):
    with Session() as db:
        return {**snapshot(db, station(db, station_id)), "events": records(db, DeviceEvent, station_id),
                "maintenance": records(db, Maintenance, station_id)}


@router.patch("/stations/{station_id}/settings", tags=["Configuration"])
def settings(station_id: StationId, body: StationSettings, actor: Operator):
    if PUBLIC_DEMO:
        raise HTTPException(403, "Station settings are read-only in the public demo")
    with Session.begin() as db:
        row = station(db, station_id)
        limit = measurement_limit(row.info)
        if row.info.get("hardware_profile") and limit is not None and body.critical > limit:
            raise HTTPException(422, "Threshold exceeds the configured measurement limit")
        if row.info.get("hardware_profile") and (body.reference_distance_cm is None or body.reference_distance_cm <= body.critical):
            raise HTTPException(422, "Reference distance must exceed the critical threshold")
        body.stale_seconds = station_stale_seconds(station_id, row.source, body.stale_seconds)
        db.merge(StationConfig(station_id=station_id, options=body.model_dump()))
        audit(db, actor, "station.settings", station_id)
    return body


def ingest_messages(messages, key):
    credentials = [ingest_identity(message.station_id, key) for message in messages]
    # Ordering locks by station prevents opposing multi-station batches from deadlocking.
    ordered = sorted(enumerate(messages), key=lambda item: item[1].station_id)
    results, events = {}, []
    with Session.begin() as db:
        for index, message in ordered:
            results[index], emitted = ingest(db, message, credentials[index])
            events.extend(emitted)
    return [results[index] for index in range(len(messages))], events


@router.post("/telemetry", tags=["Ingestion"])
async def telemetry(body: Telemetry, x_device_key: str = Header("")):
    result, events = await asyncio.to_thread(ingest_messages, [body], x_device_key)
    publish(events)
    if body.source == "HARDWARE" and body.station_id == xgb_prediction.ACTUATOR_STATION and xgb_prediction.model_directory():
        command = None
        if result[0]["live"]:
            command = await asyncio.to_thread(telemetry_command, body)
        result[0]["actuator_command"] = command
    return result[0]


def telemetry_command(body):
    # Ingestion has already committed. Read the worker decision without running inference here.
    with Session() as db:
        return xgb_prediction.current_prediction(db, body.station_id, command_for=iso(body.timestamp))["actuator_command"]


@router.post("/telemetry/batch", tags=["Ingestion"])
async def batch(body: Annotated[list[Telemetry], Body(min_length=1, max_length=500)], x_device_key: str = Header("")):
    result, events = await asyncio.to_thread(ingest_messages, body, x_device_key)
    publish(events)
    return result


def date_bounds(start, end):
    if start and end and start > end:
        raise HTTPException(422, "Start must precede end")
    return iso(start) if start else None, iso(end) if end else None


@router.get("/stations/{station_id}/telemetry", tags=["History"])
@router.get("/stations/{station_id}/history", tags=["History"])
def history(station_id: StationId, actor: Operator, start: AwareDatetime | None = None, end: AwareDatetime | None = None,
            limit: int = Query(100, ge=1, le=4000), offset: int = Query(0, ge=0)):
    with Session() as db:
        station(db, station_id)
        q = observations(db, station_id, *date_bounds(start, end))
        total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
        rows = db.scalars(q.limit(limit).offset(offset)).all()
        return {"items": observation_series(db, rows), "total": total}


@router.get("/stations/{station_id}/predictions", tags=["Predictions"])
def predictions(station_id: StationId, actor: Operator):
    with Session() as db:
        row_station = station(db, station_id)
        if classifier_enabled(station_id, row_station.source):
            return xgb_prediction.current_prediction(db, station_id)
        current = snapshot(db, row_station)
        row = db.scalar(select(Prediction).where(Prediction.station_id == station_id).order_by(Prediction.id.desc()).limit(1))
        if row and row.data["available"] and current["risk"] == "UNKNOWN":
            return {**row.data, "available": False, "data_quality": "UNAVAILABLE", "points": [], "probability_points": [],
                    "lead_time_seconds": None, "reason": "Current station observations are unavailable"}
        return row.data if row else None


@router.get("/stations/{station_id}/predictions/history", tags=["Predictions"])
def prediction_history(station_id: StationId, actor: Operator, limit: int = Query(300, ge=1, le=1200)):
    with Session() as db:
        row = station(db, station_id)
        return {"items": xgb_prediction.score_history(db, station_id, limit)
                if row.source == "HARDWARE" or classifier_enabled(station_id, row.source) else []}


def run_forecast(station_id, body, actor):
    if SOURCE == "HARDWARE" and body.mode not in (None, "REAL_MODEL"):
        raise HTTPException(422, "Hardware stations only support the configured real model")
    with Session.begin() as db:
        row_station = station(db, station_id)
        if classifier_enabled(station_id, row_station.source):
            if body.unit not in (None, "seconds") or body.horizons not in (None, [30]):
                raise HTTPException(422, "The XGBoost classifier uses a fixed 30-second horizon")
            output, events = xgb_prediction.refresh_station(db, station_id)
            audit(db, actor, "prediction.run", station_id)
            return output, events
        output = forecast(db, station_id, body)
        events = []
        condition(db, station_id, "prediction_unavailable", not output["available"], output["generated_at"], events)
        audit(db, actor, "prediction.run", station_id)
    return output, events


@router.post("/stations/{station_id}/predictions/run", tags=["Predictions"])
async def run_prediction(station_id: StationId, body: ForecastRequest, actor: Operator):
    output, events = await asyncio.to_thread(run_forecast, station_id, body, actor)
    publish(events if output.get("model_profile") == xgb_prediction.PROFILE else [*events, ("prediction.updated", output)])
    return output


@router.get("/alerts", tags=["Alerts"])
def alerts(actor: Operator, station_id: StationId | None = None, severity: str | None = None,
           status: Literal["active", "resolved", "acknowledged", "unacknowledged"] | None = None,
           start: AwareDatetime | None = None, end: AwareDatetime | None = None):
    lower, upper = date_bounds(start, end)
    with Session() as db:
        q = alerts_for(db, station_id)
        if lower:
            q = q.where(Alert.timestamp >= lower)
        if upper:
            q = q.where(Alert.timestamp <= upper)
        if severity:
            q = q.where(Alert.data["severity"].as_string() == severity)
        filters = {"active": Alert.active_key.is_not(None), "resolved": Alert.active_key.is_(None),
                   "acknowledged": Alert.acknowledged_by.is_not(None), "unacknowledged": Alert.acknowledged_by.is_(None)}
        if status:
            q = q.where(filters[status])
        return [alert_dict(a) for a in db.scalars(q.limit(500))]


def get_alert(db, alert_id):
    row = db.get(Alert, alert_id)
    if not row:
        raise HTTPException(404, "Alert not found")
    station(db, row.station_id)
    return row


@router.get("/alerts/{alert_id}", tags=["Alerts"])
def alert(alert_id: int, actor: Operator):
    with Session() as db:
        return alert_dict(get_alert(db, alert_id))


@router.post("/alerts/{alert_id}/acknowledge", tags=["Alerts"])
async def acknowledge(alert_id: int, actor: Operator):
    def save():
        with Session.begin() as db:
            row = get_alert(db, alert_id)
            if not row.acknowledged_by:
                row.acknowledged_by = actor
                row.data = {**row.data, "acknowledged_at": iso()}
                audit(db, actor, "alert.acknowledge", alert_id)
            return alert_dict(row)
    result = await asyncio.to_thread(save)
    publish([("alert.updated", result)])
    return result


def image_bytes(payload):
    try:
        with Image.open(BytesIO(payload)) as image:
            if image.format not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 16_000_000:
                raise ValueError
            output = BytesIO()
            image.convert("RGB").save(output, "JPEG", quality=85)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "Upload a valid PNG, JPEG or WebP image") from None


@router.post("/citizen-reports", status_code=201, tags=["Citizen"])
async def submit_report(category: Annotated[Categories, Form()], location: Annotated[str, Form(min_length=3, max_length=200)],
                        description: Annotated[str, Form(min_length=5, max_length=2000)], photo: UploadFile | None = None):
    if len(location.strip()) < 3 or len(description.strip()) < 5:
        raise HTTPException(422, "Location and description are required")
    image = None
    if photo and photo.filename:
        if photo.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise HTTPException(415, "Unsupported photo type")
        limit = PHOTO_LIMIT if PUBLIC_DEMO else 5_000_000
        payload = await photo.read(limit + 1)
        if len(payload) > limit:
            raise HTTPException(413, "Photo exceeds the upload limit" if PUBLIC_DEMO else "Photo exceeds 5 MB")
        image = await asyncio.to_thread(image_bytes, payload)
        if PUBLIC_DEMO and len(image) > limit:
            raise HTTPException(413, "Processed photo exceeds the upload limit")
    with Session.begin() as db:
        if PUBLIC_DEMO and db.scalar(select(func.count()).select_from(CitizenReport)) >= REPORT_LIMIT:
            raise HTTPException(429, "Public demo report capacity reached")
        report = CitizenReport(timestamp=iso(), photo=image, data={"category": category, "location": location.strip(),
                              "description": description.strip(), "status": "pending", "source": "CITIZEN"})
        db.add(report)
        db.flush()
        report_id = report.id
    publish([("citizen_report.created", {"report_id": report_id})])
    return {"id": report_id, "status": "pending"}


@router.get("/citizen-reports", tags=["Citizen"])
def citizen_reports(actor: Operator):
    with Session() as db:
        return [{"id": r.id, "timestamp": r.timestamp, "has_photo": r.photo is not None, **r.data}
                for r in db.scalars(select(CitizenReport).order_by(CitizenReport.id.desc()).limit(200))
                if SOURCE == "SIMULATED" or r.data["source"] != "SIMULATED"]


def get_report(db, report_id):
    row = db.get(CitizenReport, report_id)
    if not row or (SOURCE == "HARDWARE" and row.data["source"] == "SIMULATED"):
        raise HTTPException(404, "Report not found")
    return row


@router.get("/citizen-reports/{report_id}/photo", tags=["Citizen"])
def citizen_photo(report_id: int, actor: Operator):
    with Session() as db:
        row = get_report(db, report_id)
        if not row.photo:
            raise HTTPException(404, "Photo not found")
        return Response(row.photo, media_type="image/jpeg")


@router.patch("/citizen-reports/{report_id}/status", tags=["Citizen"])
def review(report_id: int, body: ReportStatus, actor: Operator):
    with Session.begin() as db:
        row = get_report(db, report_id)
        row.data = {**row.data, "status": body.status, "reviewed_at": iso()}
        audit(db, actor, "report.review", report_id)
    return {"id": report_id, "status": body.status}


def report_data(db, station_id, start, end):
    station(db, station_id)
    lo, hi = date_bounds(start, end)
    rows = db.scalars(observations(db, station_id, lo, hi)).all()
    readings = observation_series(db, rows)
    alerts = [alert_dict(r) for r in db.scalars(alerts_for(db, station_id)) if (not lo or r.timestamp >= lo) and (not hi or r.timestamp <= hi)]
    valid = [r for r in readings if r["sensor_valid"] and r["water_level_cm"] is not None]
    events = records(db, DeviceEvent, station_id, lo, hi, limit=None)
    maintenance = records(db, Maintenance, station_id, lo, hi, limit=None)
    report = {"station_id": station_id, "source": SOURCE, "count": len(readings), "invalid": len(readings)-len(valid),
            "availability": round(100*len(valid)/len(readings), 2) if readings else None,
            "maximum_cm": max((r["water_level_cm"] for r in valid), default=None),
            "communication_interruptions": sum(e["type"] == "communication_lost" for e in events),
            "maintenance": maintenance, "alerts": alerts}
    if SOURCE == "HARDWARE":
        report["maximum_filtered_cm"] = max(
            (r["water_level_filtered_cm"] for r in valid if r["water_level_filtered_cm"] is not None), default=None
        )
        report["maximum_rise_rate_cm_per_min"] = max(
            (r["rise_rate_cm_per_min"] for r in valid if r["rise_rate_cm_per_min"] is not None), default=None
        )
    return report, readings


def report_levels(readings, stale_seconds, hardware):
    step = max(1, (len(readings) + 599) // 600)
    if not hardware:
        return readings[::step]
    indices = list(range(0, len(readings), step))
    if indices and indices[-1] != len(readings) - 1:
        indices.append(len(readings) - 1)
    timeout = timedelta(seconds=stale_seconds)
    levels = []
    for newer, older in pairwise(indices):
        between = readings[newer:older + 1]
        gap = any(
            left.get("filter_reset") or not right["sensor_valid"] or right["water_level_cm"] is None
            or datetime.fromisoformat(left["timestamp"]) - datetime.fromisoformat(right["timestamp"]) >= timeout
            for left, right in pairwise(between)
        )
        levels.append({**readings[newer], "gap_before": gap})
    if indices:
        levels.append({**readings[indices[-1]], "gap_before": False})
    return levels


@router.get("/reports/summary", tags=["Reports"])
def summary(station_id: StationId, actor: Operator, start: AwareDatetime | None = None, end: AwareDatetime | None = None):
    with Session() as db:
        report, readings = report_data(db, station_id, start, end)
        report["levels"] = report_levels(readings, options(db, station_id)["stale_seconds"], SOURCE == "HARDWARE")
        return report


@router.get("/reports/export", tags=["Reports"])
def export(station_id: StationId, actor: Operator, start: AwareDatetime | None = None, end: AwareDatetime | None = None,
           kind: Literal["telemetry", "report"] = "telemetry"):
    with Session() as db:
        report, readings = report_data(db, station_id, start, end)
    buffer = StringIO()
    filtered_fields = ["water_level_filled_cm", "water_level_filtered_cm", "is_imputed"]
    if kind == "telemetry":
        fields = [*Telemetry.model_fields, "received_at", "observed_risk"]
        if SOURCE == "HARDWARE":
            fields.extend(filtered_fields)
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(reversed(readings))
    else:
        writer = csv.writer(buffer)
        writer.writerow(["metric", "value"])
        writer.writerows((k, v) for k, v in report.items() if k not in {"alerts", "maintenance"})
        writer.writerow(["alert", "timestamp", "severity", "active"])
        writer.writerows((a["type"], a["timestamp"], a["severity"], a["active"]) for a in report["alerts"])
        writer.writerow(["maintenance", "timestamp"])
        writer.writerows((m["description"], m["timestamp"]) for m in report["maintenance"])
        columns = ["measurement_timestamp", "water_level_cm", "sensor_valid", "source"]
        if SOURCE == "HARDWARE":
            columns.extend([*filtered_fields, "rise_rate_cm_per_min"])
        writer.writerow(columns)
        for row in reversed(readings):
            values = [row["timestamp"], row["water_level_cm"] if row["sensor_valid"] else None,
                      row["sensor_valid"], row["source"]]
            if SOURCE == "HARDWARE":
                values.extend(row[field] for field in [*filtered_fields, "rise_rate_cm_per_min"])
            writer.writerow(values)
    return Response(buffer.getvalue(), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={station_id}-{kind}.csv"})
