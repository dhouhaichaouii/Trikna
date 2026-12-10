from datetime import timedelta
import json

import pytest

from backend.app import api, prediction, weather_config
from backend.app.config import iso, now
from backend.app.nexus_features import FEATURE_NAMES, inputs
from .test_hardware import hardware, message, API, KEY, SID
from .test_platform import platform


def configuration():
    return {"feature_profile":"nexus_weather_v2", "feature_names":list(FEATURE_NAMES),
            "sampling_interval_seconds":1,"sampling_tolerance_seconds":.2,"name":"test-classifier","version":"fixture",
            "output_kind":"binary_threshold_crossing","event_threshold_cm":5,"horizons_seconds":[30]}


def test_weather_inference_records_assumptions_without_height(hardware, monkeypatch, tmp_path):
    client, expert = hardware
    (tmp_path/"manifest.json").write_text(json.dumps(configuration()))
    (tmp_path/"adapter.py").write_text("def predict(path, features, offsets):\n    assert len(features)==22\n    return [features[-1]/100]\n")
    monkeypatch.setenv("MODEL_PATH",str(tmp_path))
    anchor = now()-timedelta(seconds=1.2)
    def add(i):
        frame = message(f"sample-{i}", 2-i*.04, timestamp=iso(anchor-timedelta(seconds=i)))
        assert client.post(API+"/telemetry",json=frame,headers=KEY).status_code == 200
    add(0)
    base = API+"/stations/"+SID+"/predictions"
    result = client.post(base+"/run",json={},headers=expert).json()
    assert "23 valid" in result["reason"]
    for i in range(22,0,-1):
        add(i)
    weather = dict(weather_config.FIXED_WEATHER_MM_H)
    with monkeypatch.context() as unconfigured:
        unconfigured.setattr(weather_config, "FIXED_WEATHER_MM_H", dict.fromkeys(weather))
        result = client.post(base+"/run",json={},headers=expert).json()
        assert "not configured" in result["reason"]
    add(-1)
    with api.Session.begin() as db:
        result = prediction.refresh_hardware(db)[0][1]
    assert result["available"], result["reason"]
    assert result["source"] == "REAL_MODEL" and result["points"] == []
    assert result["probability_points"][0]["crossing_probability"] == .40
    assert result["probability_points"][0]["target_timestamp"] == iso(anchor+timedelta(seconds=31))
    assert result["weather_assumptions"] == {"source":"FIXED_DEMO_ASSUMPTION","unit":"mm/h","features":weather}
    assert client.get(base,headers=expert).json()["weather_assumptions"]["features"] == weather


def test_exact_feature_order_and_gap_check(monkeypatch):
    monkeypatch.setattr(weather_config,"FIXED_WEATHER_MM_H",dict.fromkeys(weather_config.FIXED_WEATHER_MM_H,10))
    anchor = now()
    history = [{"timestamp":iso(anchor-timedelta(seconds=i)), "water_level_cm":30-i} for i in range(23)]
    values, _ = inputs(history,configuration())
    assert values[:5] == [29,28,1,26,1]
    assert values[-5:] == [0,10,10,10,10]
    history[5]["water_level_cm"] = None
    with pytest.raises(ValueError,match="23 valid"):
        inputs(history,configuration())
