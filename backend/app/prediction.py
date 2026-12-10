from abc import ABC, abstractmethod
from datetime import datetime, timedelta
import importlib.util
import json
import math
from pathlib import Path

from sqlalchemy import select

from .config import SOURCE, classifier_enabled, iso, now, setting
from .db import Prediction, Station
from .monitoring import latest, observations, options, stale
from .nexus_features import inputs as nexus_inputs
from .schema import ForecastRequest
from . import xgb_prediction

SECONDS = {"seconds": 1, "minutes": 60, "hours": 3600}


class PredictionProvider(ABC):
    source = "BASELINE"
    version = "1"
    name = "persistence"

    @abstractmethod
    def predict(self, history, offsets):
        """Return water levels in cm for the requested offsets in seconds."""


class PersistencePredictionProvider(PredictionProvider):
    def predict(self, history, offsets):
        return [history[0]["water_level_cm"] for _ in offsets]


class TrendPredictionProvider(PredictionProvider):
    name = "trend"

    def predict(self, history, offsets):
        a, b = history[0], history[min(3, len(history) - 1)]
        delta = (datetime.fromisoformat(a["timestamp"]) - datetime.fromisoformat(b["timestamp"])).total_seconds()
        rate = (a["water_level_cm"] - b["water_level_cm"]) / delta if delta else 0
        return [max(0, min(3000, a["water_level_cm"] + rate * offset)) for offset in offsets]


class MockPredictionProvider(TrendPredictionProvider):
    source = "MOCK"
    name = "demo-trend"

    def predict(self, history, offsets):
        return [max(0, min(3000, value + .2 * math.sin(offset / 600))) for value, offset in
                zip(super().predict(history, offsets), offsets)]


class RealModelPredictionProvider(PredictionProvider):
    source = "REAL_MODEL"
    name = "configured-model"

    def __init__(self, path):
        self.path = Path(path)
        self.weather_assumptions = None
        self.output_kind = "water_level_cm"
        self.event_threshold_cm = None

    def manifest(self):
        return json.loads((self.path / "manifest.json").read_text(encoding="utf-8"))

    def predict(self, history, offsets):
        manifest = self.manifest()
        self.name, self.version = manifest["name"], manifest["version"]
        if offsets != manifest["horizons_seconds"]:
            raise ValueError("Unsupported model horizons")
        default_output = None if SOURCE == "HARDWARE" else "water_level_cm"
        nexus = manifest.get("feature_profile") == "nexus_weather_v2"
        self.output_kind = manifest.get("output_kind", default_output)
        if self.output_kind != "water_level_cm" and not (nexus and self.output_kind == "binary_threshold_crossing"):
            raise ValueError("Model output is incompatible with the water-level forecast contract")
        if nexus:
            features, self.weather_assumptions = nexus_inputs(history, manifest)
            if self.output_kind == "binary_threshold_crossing":
                self.event_threshold_cm = manifest.get("event_threshold_cm")
                if not isinstance(self.event_threshold_cm, (int, float)) or not 0 < self.event_threshold_cm <= 3000:
                    raise ValueError("Model requires a valid training event threshold")
                if features[0] >= self.event_threshold_cm:
                    raise ValueError("Model is outside its below-threshold training domain")
        spec = importlib.util.spec_from_file_location("trikna_model_adapter", self.path / "adapter.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if nexus:
            return module.predict(self.path, features, offsets)
        if hasattr(module, "preprocess_history"):
            times = [row["timestamp"] for row in history]
            history = module.preprocess_history(self.path, [dict(row) for row in history])
            if [row["timestamp"] for row in history] != times:
                raise ValueError("Preprocessing must preserve measurement times and order")
        features = []
        anchor = datetime.fromisoformat(history[0]["timestamp"])
        def read(field, lag):
            if SOURCE == "HARDWARE" and field == "flow_rate_l_min":
                raise ValueError("Model requires flow rate. Retrain for the hardware profile")
            if lag < 0:
                raise ValueError("Negative feature lag")
            target = anchor - timedelta(seconds=lag)
            row = next((r for r in history if datetime.fromisoformat(r["timestamp"]) <= target), None)
            if not row or row.get(field) is None or (target - datetime.fromisoformat(row["timestamp"])).total_seconds() > manifest["sampling_tolerance_seconds"]:
                raise ValueError("Feature unavailable")
            return row[field]

        step = manifest.get("sampling_interval_seconds", 0)
        minimum = manifest.get("minimum_history_samples", 1)
        if not isinstance(minimum, int) or not 1 <= minimum <= 2000:
            raise ValueError("Invalid minimum history")
        if minimum > 1:
            if not 0 <= manifest["sampling_tolerance_seconds"] < step:
                raise ValueError("Continuous history needs a sampling period and a smaller tolerance")
            for i in range(minimum):
                read("water_level_cm", i*step)
        for field in manifest["features"]:
            lag = field["lag_seconds"]
            operation = field.get("aggregation", "value")
            if operation in {"lag_rate", "lag_acceleration"}:
                span = field["span_seconds"]
                if span <= 0:
                    raise ValueError("Derivative interval must be positive")
                current = read(field["field"], lag)
                previous = read(field["field"], lag+span)
                value = (current-previous)/span
                if operation == "lag_acceleration":
                    earlier = read(field["field"], lag+2*span)
                    value = (value-(previous-earlier)/span)/span
                features.append(value * field.get("scale", 1))
                continue
            count = field.get("samples", 1)
            if not isinstance(count, int) or not 1 <= count <= 2000:
                raise ValueError("Invalid rolling sample count")
            if count > 1 and not 0 <= manifest["sampling_tolerance_seconds"] < step:
                raise ValueError("Rolling inputs need a sampling period and a smaller tolerance")
            values = [read(field["field"], lag+i*step) for i in range(count)]
            if operation == "value" and count != 1:
                raise ValueError("Unaggregated input requires one sample")
            reducers = {"value":lambda samples:samples[0], "mean":lambda samples:sum(samples)/len(samples),
                        "min":min, "max":max, "std":lambda samples:(sum((x-sum(samples)/len(samples))**2 for x in samples)/len(samples))**.5}
            features.append(reducers[operation](values) * field.get("scale", 1))
        return module.predict(self.path, features, offsets)


def forecast(db, station_id, request):
    generated = now()
    mode = "REAL_MODEL" if SOURCE == "HARDWARE" else request.mode or setting("PREDICTION_MODE", "MOCK")
    unit = request.unit or setting("FORECAST_UNIT", "seconds")
    providers = {"MOCK": MockPredictionProvider(), "BASELINE": TrendPredictionProvider() if request.baseline == "trend"
                 else PersistencePredictionProvider(), "REAL_MODEL": RealModelPredictionProvider(setting("MODEL_PATH", "") or ".missing-model")}
    provider = providers.get(mode)
    result = {"station_id": station_id, "generated_at": iso(generated), "source": provider.source if provider else mode,
              "model_name": provider.name if provider else "unavailable", "model_version": provider.version if provider else None, "available": False,
              "reason": None, "data_quality": "UNAVAILABLE", "points": [], "lead_time_seconds": None, "uncertainty": None,
              "weather_assumptions": None, "probability_points": [],
              "configuration": request.model_dump(exclude_none=True)}
    recent = latest(db, station_id)
    settings = options(db, station_id)
    if provider is None:
        result["reason"] = "Unsupported server prediction mode"
    elif not recent or stale(recent, settings) or not recent.payload["sensor_valid"] or recent.payload["lora_connected"] is False or recent.payload["fault_code"] == "PREDICTION_UNAVAILABLE":
        result["reason"] = "No fresh, valid input or prediction service unavailable"
    else:
        try:
            if SOURCE == "HARDWARE":
                unit = "seconds"
                horizons = provider.manifest()["horizons_seconds"]
            else:
                horizons = request.horizons or list(map(int, setting("FORECAST_HORIZONS", "30,60,120").split(",")))
            offsets = [h * SECONDS[unit] for h in horizons]
            if any(not 0 < v <= 604800 for v in offsets) or offsets != sorted(set(offsets)):
                raise ValueError("Forecast horizons must be positive, ordered and unique")
            rows = db.scalars(observations(db, station_id, end=iso(generated)).limit(2000))
            nexus = isinstance(provider, RealModelPredictionProvider) and provider.manifest().get("feature_profile") == "nexus_weather_v2"
            history = [r.payload if r.payload["sensor_valid"] else {**r.payload, "water_level_cm": None}
                       for r in rows if nexus or r.payload["sensor_valid"]]
            if nexus and (not history or history[0]["timestamp"] != recent.timestamp):
                raise ValueError("Waiting for a valid sensor observation on the inference time grid")
            target_base = datetime.fromisoformat(history[0]["timestamp"]) if nexus else generated
            if nexus and target_base+timedelta(seconds=offsets[0]) <= generated:
                raise ValueError("Waiting for a sensor observation with an unexpired model horizon")
            values = list(provider.predict(history, offsets))
            classifier = isinstance(provider, RealModelPredictionProvider) and provider.output_kind == "binary_threshold_crossing"
            upper = 1 if classifier else 3000
            if len(values) != len(offsets) or any(not math.isfinite(v) or not 0 <= v <= upper for v in values):
                raise ValueError("Invalid prediction output")
            result.update(available=True, data_quality="VALID", model_name=provider.name, model_version=provider.version)
            if isinstance(provider, RealModelPredictionProvider):
                result["weather_assumptions"] = provider.weather_assumptions
            if nexus:
                result["input_timestamp"] = iso(target_base)
            for h, offset, value in zip(horizons, offsets, values):
                if classifier:
                    result["probability_points"].append({"target_timestamp": iso(target_base + timedelta(seconds=offset)),
                        "horizon": h, "unit": unit, "crossing_probability": float(value),
                        "event_threshold_cm": provider.event_threshold_cm})
                    continue
                threshold = "CRITICAL" if value >= settings["critical"] else "WARNING" if value >= settings["warning"] else None
                result["points"].append({"target_timestamp": iso(target_base + timedelta(seconds=offset)), "horizon": h,
                                         "unit": unit, "water_level_cm": round(value, 2), "threshold": threshold})
                if threshold and result["lead_time_seconds"] is None:
                    result["lead_time_seconds"] = 0 if recent.payload["water_level_cm"] >= settings[threshold.lower()] else offset
        except FileNotFoundError:
            result["reason"] = "Model artifacts unavailable"
        except ValueError as exc:
            known = ("Model requires", "Model output is incompatible", "Fixed demo weather",
                     "Waiting for", "NEXUS", "Model is outside")
            result["reason"] = str(exc) if str(exc).startswith(known) else "Model or required features incompatible"
        except Exception:
            result["reason"] = "Model, configuration or required features unavailable"
    db.add(Prediction(station_id=station_id, timestamp=iso(generated), data=result))
    return result


def refresh_demo(db):
    events = []
    cutoff = iso(now()-timedelta(minutes=1))
    for sid in db.scalars(select(Station.id).where(Station.source == "SIMULATED")):
        if classifier_enabled(sid, "SIMULATED"):
            _, emitted = xgb_prediction.refresh_station(db, sid)
            events.extend(emitted)
            continue
        prior = db.scalar(select(Prediction).where(Prediction.station_id == sid).order_by(Prediction.id.desc()).limit(1))
        recent = latest(db, sid)
        if recent and not stale(recent, options(db, sid)) and (
            not prior or prior.timestamp < cutoff
            or recent.payload["fault_code"] == "PREDICTION_UNAVAILABLE" and prior.data["available"]
        ):
            request = ForecastRequest.model_validate(prior.data.get("configuration", {})) if prior else ForecastRequest()
            events.append(("prediction.updated", forecast(db, sid, request)))
    return events


def refresh_hardware(db):
    events = []
    for sid in db.scalars(select(Station.id).where(Station.source == "HARDWARE")):
        if xgb_prediction.model_directory():
            _, emitted = xgb_prediction.refresh_station(db, sid)
            events.extend(emitted)
            continue
        recent = latest(db, sid)
        prior = db.scalar(select(Prediction).where(Prediction.station_id == sid).order_by(Prediction.id.desc()).limit(1))
        if not recent or (prior and recent.received_at <= prior.timestamp and not (
            prior.data["available"] and stale(recent, options(db, sid))
        )):
            continue
        events.append(("prediction.updated", forecast(db, sid, ForecastRequest())))
    return events
