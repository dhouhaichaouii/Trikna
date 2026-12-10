"""Artifact-backed Station A classifier and independent predictive alert state."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import logging
from math import isclose, isfinite
from pathlib import Path

from sqlalchemy import func, select

from .config import iso, now, setting
from .db import Observation, Prediction
from .feature_engineering import FEATURE_NAMES, HISTORY_LENGTH, LOOKBACK_SECONDS, prepare_features
from .monitoring import condition, observations, options
from .weather_config import assumptions

PROFILE = "C_22_masquage_pluie"
TARGET = "target_30s"
MODEL_FILE = "xgb_flood_30s.json"
META_FILE = "xgb_flood_30s_meta.json"
logger = logging.getLogger(__name__)
ACTUATOR_STATION = "TRIKNA-LAB"


def predicted_risk(score, threshold):
    if (type(score) not in (int, float) or not 0 <= score <= 1
            or type(threshold) not in (int, float) or not .30 < threshold < .80):
        return "UNKNOWN"
    if score >= .80:
        return "CRITICAL"
    if score >= threshold:
        return "HIGH"
    return "MODERATE" if score >= .30 else "NORMAL"


def actuator_command(result, checked_at):
    if result["station_id"] != ACTUATOR_STATION or not result["available"]:
        return None
    risk = predicted_risk(result["score"], result["classification_threshold"])
    if risk == "UNKNOWN":
        return None
    issued = datetime.fromisoformat(result["generated_at"])
    acquired = datetime.fromisoformat(result["input_timestamp"])
    validity = result.get("actuator_validity_ms")
    if validity is None:
        return None
    expiry = acquired + timedelta(milliseconds=validity)
    if not acquired <= issued <= checked_at < expiry:
        return None
    active = risk in {"HIGH", "CRITICAL"} and result["anticipatory_alert_confirmed"]
    identity = f'{result["station_id"]}:{result["observation_id"]}:{result["model_version"]}:{result["generated_at"]}'
    return {
        "command_id": sha256(identity.encode()).hexdigest(),
        "station_id": result["station_id"], "predicted_risk_level": risk,
        "predicted_alert_active": active, "red_led_requested": active, "buzzer_requested": active,
        "issued_at": iso(issued), "expires_at": iso(expiry), "validity_ms": validity,
        "input_timestamp": iso(acquired), "boot_id": result["boot_id"],
    }


def actuator_validity_ms():
    try:
        value = int(setting("ACTUATOR_COMMAND_VALIDITY_MS", "5000"))
        if 0 < value <= 10000:
            return value
    except ValueError:
        pass
    return 5000


@dataclass(frozen=True)
class Classifier:
    model: object
    features: tuple[str, ...]
    version: str
    horizon: int
    level_threshold: float
    score_threshold: float
    confirmations: int

    def score(self, vector):
        import pandas as pd

        frame = pd.DataFrame([vector], columns=list(self.features))
        score = float(self.model.predict_proba(frame[list(self.features)])[:, 1][0])
        if not isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid classifier probability")
        return score


def model_directory():
    return setting("XGB_MODEL_DIR", "").strip()


def load_classifier(directory):
    from xgboost import XGBClassifier

    root = Path(directory)
    metadata = json.loads((root / META_FILE).read_bytes())
    model_data = (root / MODEL_FILE).read_bytes()
    features = tuple(metadata["features"])
    if features != FEATURE_NAMES:
        raise ValueError("metadata feature order does not match the 22 training features")
    horizon, target = metadata["horizon_seconds"], metadata["target"]
    level, threshold, confirmations = metadata["level_alert_cm"], metadata["threshold"], metadata["k_confirm"]
    if (type(horizon) is not int or horizon != 30 or target != TARGET or level != 5
            or type(threshold) not in (int, float) or not isclose(threshold, .59, rel_tol=0, abs_tol=1e-15)
            or type(confirmations) is not int or confirmations != 3):
        raise ValueError("metadata target, horizon, level, score or confirmation rule is incompatible")
    native = json.loads(model_data)
    if native["learner"]["objective"]["name"] != "binary:logistic":
        raise ValueError("artifact is not a binary logistic classifier")
    model = XGBClassifier(n_jobs=1)
    model.load_model(bytearray(model_data))
    if tuple(model.feature_names_in_) != features or model.n_features_in_ != len(features) or tuple(model.classes_) != (0, 1):
        raise ValueError("artifact feature order, dimension or class labels are incompatible")
    return Classifier(model, features, "sha256:" + sha256(model_data).hexdigest()[:16],
                      horizon, float(level), float(threshold), confirmations)


@lru_cache(maxsize=1)
def startup_model(directory):
    try:
        return load_classifier(directory), None
    except FileNotFoundError:
        return None, "XGBoost JSON model or metadata unavailable"
    except (KeyError, ValueError, TypeError) as exc:
        return None, f"XGBoost artifact incompatible: {exc}"
    except Exception:
        logger.exception("XGBoost artifact could not be loaded")
        return None, "XGBoost artifact or compatible runtime unavailable"


def saved_prediction(db, station_id):
    return db.scalar(select(Prediction).where(Prediction.station_id == station_id,
        Prediction.data["model_profile"].as_string() == PROFILE).order_by(Prediction.id.desc()).limit(1))


def score_history(db, station_id, limit):
    rows = db.scalars(select(Prediction).where(
        Prediction.station_id == station_id,
        Prediction.data["model_profile"].as_string() == PROFILE,
        Prediction.data["available"].as_boolean().is_(True),
        Prediction.data["score"].as_float().is_not(None),
    ).order_by(Prediction.id.desc()).limit(limit)).all()
    fields = ("generated_at", "input_timestamp", "score", "classification_threshold")
    return [{**{field: row.data[field] for field in fields}, "id": row.id,
             "predicted_risk_level": predicted_risk(row.data["score"], row.data["classification_threshold"])}
            for row in reversed(rows)]


def acquisition_query(db, station_id, generated):
    return observations(db, station_id, end=iso(generated)).where(Observation.received_at <= iso(generated))


def unavailable_reason(recent, settings, generated):
    if recent is None or generated - datetime.fromisoformat(recent.timestamp) >= timedelta(seconds=settings["stale_seconds"]):
        return "No recent acquisition"
    if not recent.payload["sensor_valid"] or recent.payload.get("water_level_cm") is None:
        return "Water sensor unavailable"
    if recent.payload.get("fault_code") == "PREDICTION_UNAVAILABLE":
        return "Device reports prediction unavailable"
    return None


def changed_boot(previous, boot_id):
    return bool(previous and previous["boot_id"] and boot_id and previous["boot_id"] != boot_id)


def result_template(station_id, generated, model, recent):
    timestamp = recent.timestamp if recent else None
    return {
        "station_id": station_id, "source": "REAL_MODEL", "model_profile": PROFILE,
        "model_name": PROFILE, "model_version": model.version if model else None,
        "generated_at": iso(generated), "input_timestamp": timestamp,
        "input_second": iso(datetime.fromisoformat(timestamp).replace(microsecond=0)) if timestamp else None,
        "observation_id": recent.id if recent else None,
        "boot_id": recent.payload.get("boot_id") if recent else None,
        "available": False, "reason": None, "data_quality": "UNAVAILABLE", "points": [],
        "probability_points": [], "lead_time_seconds": None, "score": None,
        "predicted_risk_level": "UNKNOWN",
        "classification_threshold": model.score_threshold if model else None,
        "horizon_seconds": model.horizon if model else None, "target": TARGET,
        "confirmation_required": model.confirmations if model else None,
        "confirmation_count": 0, "anticipatory_alert_confirmed": False,
        "water_level_filtered_cm": None, "weather_assumptions": None,
    }


def confirmation_count(previous, result, model):
    if result["score"] < model.score_threshold:
        return 0
    if not previous or not previous["available"] or previous["model_version"] != model.version:
        return 1
    elapsed = datetime.fromisoformat(result["input_second"]) - datetime.fromisoformat(previous["input_second"])
    reboot = changed_boot(previous, result["boot_id"])
    return previous["confirmation_count"] + 1 if elapsed == timedelta(seconds=1) and not reboot else 1


def evaluate(db, station_id, generated, settings, model, recent, previous):
    result = result_template(station_id, generated, model, recent)
    if previous and not result["boot_id"]:
        result["boot_id"] = previous["boot_id"]
    fault = unavailable_reason(recent, settings, generated)
    if fault:
        return {**result, "reason": fault}
    acquired = datetime.fromisoformat(recent.timestamp)
    start = iso(acquired - timedelta(seconds=HISTORY_LENGTH + LOOKBACK_SECONDS))
    rows = db.scalars(acquisition_query(db, station_id, generated).where(
        Observation.id <= recent.id, Observation.timestamp >= start,
        Observation.timestamp <= recent.timestamp))
    # The query enforces the real receipt cutoff; anchoring the grid at the
    # acquisition avoids letting HTTP latency advance the model's input second.
    history = [{**row.payload, "timestamp": row.timestamp} for row in rows]
    try:
        prepared = prepare_features(history, as_of=acquired, stale_seconds=settings["stale_seconds"])
        result["water_level_filtered_cm"] = prepared.features["level_cm"]
        result["weather_assumptions"] = assumptions()
        if not prepared.hydraulic_ready:
            return {**result, "reason": "Waiting for 21 consecutive filtered levels"}
        if prepared.prediction_vector is None:
            return {**result, "reason": "Required model features or operational conditions unavailable"}
        if max(recent.payload["water_level_cm"], result["water_level_filtered_cm"]) >= model.level_threshold:
            return {**result, "reason": "Current level is outside the below-threshold training domain"}
        score = model.score(prepared.prediction_vector)
    except Exception:
        logger.exception("Station %s XGBoost feature preparation or inference failed", station_id)
        return {**result, "reason": "XGBoost features or inference unavailable"}
    result.update(available=True, data_quality="VALID", score=score,
                  predicted_risk_level=predicted_risk(score, model.score_threshold),
                  actuator_validity_ms=actuator_validity_ms())
    count = confirmation_count(previous, result, model)
    result.update(confirmation_count=count, anticipatory_alert_confirmed=count >= model.confirmations)
    result["probability_points"] = [{
        "target_timestamp": iso(acquired + timedelta(seconds=model.horizon)),
        "horizon": model.horizon, "unit": "seconds", "crossing_probability": score,
        "event_threshold_cm": model.level_threshold,
    }]
    return result


def record(db, result):
    station_id = result["station_id"]
    db.add(Prediction(station_id=station_id, timestamp=result["generated_at"], data=result))
    events = [("prediction.updated", result)]
    condition(db, station_id, "predicted_flood", result["anticipatory_alert_confirmed"],
              result["generated_at"], events, details={"predicted_risk_level": result["predicted_risk_level"]})
    return events


def refresh_station(db, station_id):
    # Serialize predictions per station across PostgreSQL sessions without taking
    # the station row lock used by ingestion.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext("xgb:" + station_id))))
    generated = now()
    query = acquisition_query(db, station_id, generated)
    recent = db.scalar(query.limit(1))
    saved = saved_prediction(db, station_id)
    previous = saved.data if saved else None
    model, error = startup_model(model_directory())
    settings = options(db, station_id)
    reason = error or unavailable_reason(recent, settings, generated)
    if reason:
        result = {**result_template(station_id, generated, model, recent), "reason": reason}
        if previous and previous["reason"] == reason and previous["observation_id"] == result["observation_id"]:
            return previous, []
        return result, record(db, result)
    if previous:
        cutoff = iso(generated - timedelta(seconds=settings["stale_seconds"]))
        since = (Observation.id > previous["observation_id"] if previous["observation_id"] is not None
                 else Observation.received_at >= previous["generated_at"])
        pending = db.scalars(query.where(since, Observation.timestamp > cutoff)
                             .order_by(None).order_by(Observation.id)).all()
    else:
        first_second = iso(datetime.fromisoformat(recent.timestamp).replace(microsecond=0))
        first = db.scalar(query.where(Observation.timestamp >= first_second)
                          .order_by(None).order_by(Observation.id).limit(1))
        same_boot = not first.payload.get("boot_id") or not recent.payload.get("boot_id") or (
            first.payload["boot_id"] == recent.payload["boot_id"]
        )
        pending = [first if same_boot else recent]
    events = []
    for candidate in pending:
        second = iso(datetime.fromisoformat(candidate.timestamp).replace(microsecond=0))
        if previous and previous["input_second"] and second <= previous["input_second"]:
            # A fault or restart still resets confirmation in an already processed second.
            reset = unavailable_reason(candidate, settings, generated)
            if changed_boot(previous, candidate.payload.get("boot_id")):
                reset = "Device restarted"
            if reset and candidate.timestamp > previous["input_timestamp"]:
                previous = {**result_template(station_id, generated, model, candidate), "reason": reset}
                events.extend(record(db, previous))
            continue
        previous = evaluate(db, station_id, generated, settings, model, candidate, previous)
        events.extend(record(db, previous))
    return previous, events


def current_prediction(db, station_id, command_for=None):
    generated = now()
    model, error = startup_model(model_directory())
    recent = db.scalar(acquisition_query(db, station_id, generated).limit(1))
    settings = options(db, station_id)
    reason = error or unavailable_reason(recent, settings, generated)
    saved = saved_prediction(db, station_id)
    if reason is None and saved:
        if changed_boot(saved.data, recent.payload.get("boot_id")):
            reason = "Device restarted"
        elif recent.payload["water_level_cm"] >= model.level_threshold:
            reason = "Current level is outside the below-threshold training domain"
        elif saved.data["available"] and (
            generated - datetime.fromisoformat(saved.data["input_timestamp"]) >= timedelta(seconds=settings["stale_seconds"])
        ):
            reason = "Prediction input is no longer recent"
    if reason is None and saved and saved.data["model_version"] == model.version:
        result = saved.data
    else:
        result = {**result_template(station_id, generated, model, recent),
                  "reason": reason or "Waiting for a prediction with the loaded model"}
    reason_codes = {
        "No recent acquisition": "DISCONNECTED",
        "Water sensor unavailable": "SENSOR_FAULT",
        "Waiting for 21 consecutive filtered levels": "COLLECTING",
        "Device restarted": "COLLECTING",
        "Current level is outside the below-threshold training domain": "CRITICAL_REACHED",
    }
    reason_code = None if result["available"] else (
        "MODEL_UNAVAILABLE" if error else reason_codes.get(result["reason"], "PREDICTION_UNAVAILABLE")
    )
    weather = result["weather_assumptions"]
    if weather is None:
        try:
            weather = assumptions()
        except ValueError:
            pass
    risk = predicted_risk(result["score"], result["classification_threshold"]) if result["available"] else "UNKNOWN"
    # Use the same decision for both interfaces. A later frame is allowed only
    # within the next acquisition second while the asynchronous worker catches up.
    command = None
    if (risk != "UNKNOWN" and recent and result["input_timestamp"] <= recent.timestamp
            and (command_for is None or command_for == recent.timestamp)):
        if datetime.fromisoformat(recent.timestamp).replace(microsecond=0) - datetime.fromisoformat(
            result["input_second"]
        ) <= timedelta(seconds=1):
            command = actuator_command(result, generated)
        if command and recent.id != result["observation_id"]:
            intervening = db.scalars(acquisition_query(db, station_id, generated).where(
                Observation.timestamp > result["input_timestamp"], Observation.timestamp <= recent.timestamp))
            if any(unavailable_reason(row, settings, generated)
                   or row.payload["water_level_cm"] >= model.level_threshold
                   or (row.payload.get("boot_id") and row.payload["boot_id"] != result["boot_id"])
                   for row in intervening):
                command = None
    return {**result, "predicted_risk_level": risk, "actuator_command": command,
            "reason_code": reason_code, "model_available": model is not None,
            "event_threshold_cm": model.level_threshold if model else None, "checked_at": iso(generated),
            "weather_assumptions": weather}
