from datetime import timedelta
import csv
from io import StringIO
import json

import pytest

from backend.app import api, monitoring, prediction, security
from backend.app.config import iso, now
from backend.app.db import Station, StationConfig
from backend.app.schema import StationSettings
from .test_platform import platform, API

SID = "TRIKNA-LAB"
KEY = {"X-Device-Key":"hardware-test-key"}


@pytest.fixture
def hardware(platform, monkeypatch, tmp_path):
    with api.Session.begin() as db:
        db.add(Station(id=SID, source="HARDWARE", info={"name":"Lab","region":"Laboratory","latitude":None,
            "longitude":None,"laboratory":True,"hardware_profile":"ESP32","tank_height_cm":16.9}))
        db.flush()
        db.add(StationConfig(station_id=SID,options=StationSettings(warning=6,critical=12,
            stale_seconds=5,reference_distance_cm=22).model_dump()))
    for module in (api, monitoring, security, prediction):
        monkeypatch.setattr(module,"SOURCE","HARDWARE")
    monkeypatch.setattr(security,"SIM_ENABLED",False)
    monkeypatch.setenv("DEVICE_KEYS_JSON",json.dumps({SID:KEY["X-Device-Key"]}))
    monkeypatch.setenv("MODEL_PATH",str(tmp_path/"missing"))
    return platform


def message(identifier, level, **values):
    return {"station_id":SID,"source":"HARDWARE","message_id":identifier,"timestamp":iso(),
            "water_level_cm":level,"sensor_valid":level is not None,"firmware_version":"bench-test",
            "distance_cm":22-level if level is not None else None,"lora_connected":True,**values}


def test_direct_wifi_telemetry_without_optional_instruments(hardware):
    client, expert = hardware
    with api.Session.begin() as db:
        db.get(StationConfig, SID).options = StationSettings(
            warning=4, critical=5, sampling_seconds=1, reference_distance_cm=25
        ).model_dump()

    payload = {
        "station_id": SID,
        "source": "HARDWARE",
        "message_id": "wifi-only",
        "timestamp": iso(),
        "water_level_cm": 5.2,
        "distance_cm": 19.8,
        "sensor_valid": True,
        "red_led_active": True,
        "firmware_version": "wifi-test",
    }
    response = client.post(API + "/telemetry", json=payload, headers=KEY)
    assert response.status_code == 200
    assert response.json() == {"message_id": "wifi-only", "duplicate": False, "live": True}

    with api.Session.begin() as db:
        stored = monitoring.latest(db, SID)
        assert stored.message_id == payload["message_id"]
        assert stored.payload["water_level_cm"] == 5.2
        for field in ("lora_connected", "rssi_dbm", "snr_db", "flow_rate_l_min",
                      "rainfall_mm", "battery_percent", "battery_voltage_v"):
            assert stored.payload[field] is None
        monitoring.reconcile(db)

    station = client.get(f"{API}/stations/{SID}/latest", headers=expert).json()
    assert station["health"] == "ONLINE"
    assert station["risk"] == "CRITICAL"
    assert "communication_loss" not in {alert["type"] for alert in station["alerts"]}


def test_station_a_lora_module_detection_is_fresh_and_independent_of_transport(hardware, monkeypatch):
    client, expert = hardware
    base = f"{API}/stations/{SID}"
    acquired = now()
    clock = acquired
    monkeypatch.setattr(monitoring, "now", lambda: clock)

    def health():
        return client.get(base + "/health", headers=expert).json()

    assert health()["lora_module_detected"] is None
    for offset, value in enumerate((True, False, None, True)):
        stamp = acquired + timedelta(seconds=offset)
        clock = stamp
        response = client.post(API + "/telemetry", headers=KEY, json=message(
            f"lora-module-{offset}", 2, timestamp=iso(stamp), communication_mode="WIFI_DIRECT",
            lora_connected=False, lora_module_detected=value))
        assert response.status_code == 200
        snapshot = health()
        assert snapshot["lora_module_detected"] is value
        assert snapshot["communication_state"] == "WIFI_DIRECT"

    clock += timedelta(seconds=10)
    assert health()["lora_module_detected"] is None
    latest = client.get(base + "/history?limit=1", headers=expert).json()["items"][0]
    assert latest["lora_module_detected"] is True

    legacy = message("legacy-lora-module", 2, timestamp=iso(clock), communication_mode="LORA_RELAY")
    assert client.post(API + "/telemetry", headers=KEY, json=legacy).status_code == 200
    assert health()["lora_module_detected"] is None
    assert health()["communication_state"] == "LORA_RELAY"
    invalid = {**legacy, "message_id": "invalid-module-status", "lora_module_detected": "true"}
    assert client.post(API + "/telemetry", headers=KEY, json=invalid).status_code == 422


def test_hardware_rate_uses_acquisition_history_across_read_endpoints(hardware, monkeypatch):
    client, expert = hardware
    start = now().replace(microsecond=0) - timedelta(seconds=25)
    monkeypatch.setattr(monitoring, "now", lambda: start + timedelta(seconds=19))
    cases = [
        ("first", 2, 0, "a", None),
        ("rising", 2.5, 1, "a", 15),
        ("falling", 2, 2, "a", -15),
        ("stable", 2, 3, "a", 0),
        ("fault", None, 4, "a", None),
        ("recovered", 4, 5, "a", 0),
        ("after-gap", 5, 15, "a", None),
        ("reboot", 6, 16, "b", None),
        ("short-interval", 6.5, 16.1, "b", None),
        ("current", 7, 18.1, "b", 0),
    ]
    for name, level, seconds, boot, _ in cases:
        payload = message(name, level, timestamp=iso(start + timedelta(seconds=seconds)), boot_id=boot,
                          rise_rate_cm_per_min=999, communication_mode="WIFI_DIRECT")
        if name == "current":
            payload["local_alert_active"] = True
        assert client.post(API + "/telemetry", headers=KEY, json=payload).status_code == 200
    endpoint = f"{API}/stations/{SID}"
    history = client.get(endpoint + "/history", headers=expert).json()["items"]
    assert [(r["message_id"], r["rise_rate_cm_per_min"]) for r in reversed(history)] == [
        (name, rate) for name, _, _, _, rate in cases
    ]
    bounded = client.get(endpoint + "/history", headers=expert, params={
        "start": iso(start + timedelta(seconds=1)), "end": iso(start + timedelta(seconds=1)), "limit": 1
    }).json()["items"]
    assert bounded[0]["rise_rate_cm_per_min"] == 15
    fault = next(row for row in history if row["message_id"] == "fault")
    assert (fault["water_level_cm"], fault["water_level_filled_cm"], fault["water_level_filtered_cm"]) == (None, 2, 2)
    assert fault["is_imputed"] and fault["rise_rate_cm_per_min"] is None
    dashboard = client.get(API + "/dashboard/overview", headers=expert).json()
    assert dashboard["station"]["latest"]["rise_rate_cm_per_min"] == 0
    assert dashboard["station"]["latest"]["water_level_filtered_cm"] == 6
    assert dashboard["station"]["latest"]["local_alert_active"] is True
    assert history[1]["local_alert_active"] is None

    report = client.get(API + "/reports/summary", headers=expert, params={"station_id": SID}).json()
    assert report["maximum_cm"] == 7
    assert report["maximum_filtered_cm"] == 6
    assert report["maximum_rise_rate_cm_per_min"] == 15
    assert next(row for row in report["levels"] if row["message_id"] == "after-gap")["gap_before"] is True
    exported = client.get(API + "/reports/export", headers=expert, params={"station_id": SID})
    rows = {row["message_id"]: row for row in csv.DictReader(StringIO(exported.text))}
    assert float(rows["falling"]["rise_rate_cm_per_min"]) == -15
    assert rows["after-gap"]["rise_rate_cm_per_min"] == ""

    monkeypatch.setattr(monitoring, "now", lambda: start + timedelta(seconds=28.1))
    station = client.get(endpoint + "/health", headers=expert).json()
    assert station["latest"]["rise_rate_cm_per_min"] is None
    assert station["communication_state"] == "DISCONNECTED"

    with api.Session.begin() as db:
        stored = monitoring.latest(db, SID)
        assert stored.payload["water_level_cm"] == 7
        assert stored.payload["rise_rate_cm_per_min"] == 999
        assert "water_level_filtered_cm" not in stored.payload


def test_calibrated_range_limits_new_measurements_without_hiding_history(hardware):
    client, expert = hardware
    endpoint = f"{API}/stations/{SID}"
    assert client.post(API + "/telemetry", headers=KEY, json=message("before-calibration", 13)).status_code == 200
    with api.Session.begin() as db:
        station = db.get(Station, SID)
        station.info = {**station.info, "max_water_level_cm": 10}
        config = db.get(StationConfig, SID)
        config.options = {**config.options, "warning": 4, "critical": 5, "reference_distance_cm": 12}
    station = client.get(endpoint, headers=expert).json()
    assert station["max_water_level_cm"] == 10
    assert station["settings"]["reference_distance_cm"] == 12
    assert client.patch(endpoint + "/settings", headers=expert,
                        json={**station["settings"], "critical": 11}).status_code == 422
    assert client.post(API + "/telemetry", headers=KEY, json=message("above-range", 10.01)).status_code == 422
    assert client.post(API + "/telemetry", headers=KEY, json=message("at-limit", 10)).status_code == 200
    history = client.get(endpoint + "/history", headers=expert).json()["items"]
    assert [r["water_level_cm"] for r in history] == [10, 13]


def test_communication_switches_without_replacing_duplicate_or_delayed_measurements(hardware):
    client, expert = hardware
    endpoint = f"{API}/stations/{SID}/latest"
    first = now() - timedelta(seconds=3)
    direct = message("direct", 4, timestamp=iso(first), communication_mode="WIFI_DIRECT",
                     lora_connected=False)
    relay = message("relay", 4, timestamp=iso(first + timedelta(seconds=1)),
                    communication_mode="LORA_RELAY", rssi_dbm=-74, snr_db=8)
    returned = message("return", 4, timestamp=iso(first + timedelta(seconds=2)),
                       communication_mode="WIFI_DIRECT")
    for payload in (direct, relay, returned):
        response = client.post(API + "/telemetry", json=payload, headers=KEY)
        assert response.status_code == 200
        assert response.json() == {"message_id": payload["message_id"], "duplicate": False, "live": True}
        station = client.get(endpoint, headers=expert).json()
        assert station["communication_state"] == payload["communication_mode"]
        assert station["latest"]["communication_mode"] == payload["communication_mode"]
        assert station["latest"]["rssi_dbm"] == payload.get("rssi_dbm")
        assert station["latest"]["snr_db"] == payload.get("snr_db")
        assert station["health"] == "ONLINE"
        assert "communication_loss" not in {a["type"] for a in station["alerts"]}

    repeat = client.post(API + "/telemetry", headers=KEY, json={**returned, "communication_mode": "LORA_RELAY"})
    assert repeat.json() == {"message_id": "return", "duplicate": True, "live": False}
    delayed = {**relay, "message_id": "delayed-relay"}
    assert client.post(API + "/telemetry", json=delayed, headers=KEY).json()["live"] is False
    station = client.get(endpoint, headers=expert).json()
    assert station["communication_state"] == "WIFI_DIRECT"
    assert station["latest"]["message_id"] == "return"


def test_communication_freshness_for_legacy_and_fault_measurements(hardware, monkeypatch):
    client, expert = hardware
    endpoint = f"{API}/stations/{SID}/health"
    station = client.get(endpoint, headers=expert).json()
    assert station["communication_state"] == "DISCONNECTED"
    assert station["settings"]["stale_seconds"] == 10
    assert not station["alerts"]

    acquired = now()
    legacy = message("legacy", 4, timestamp=iso(acquired))
    response = client.post(API + "/telemetry", json=legacy, headers=KEY)
    assert response.status_code == 200
    assert client.get(endpoint, headers=expert).json()["latest"]["communication_mode"] is None
    with api.Session.begin() as db:
        stored = monitoring.latest(db, SID)
        # Simulate an observation stored before the field existed.
        stored.payload = {key: value for key, value in stored.payload.items() if key != "communication_mode"}
    assert client.get(endpoint, headers=expert).json()["communication_state"] == "UNKNOWN"

    for mode in ("DISCONNECTED", "UNKNOWN", "LORA"):
        response = client.post(API + "/telemetry", headers=KEY, json={**legacy, "communication_mode": mode})
        assert response.status_code == 422

    monkeypatch.setattr(monitoring, "now", lambda: acquired + timedelta(seconds=9, milliseconds=999))
    assert client.get(endpoint, headers=expert).json()["communication_state"] == "UNKNOWN"
    monkeypatch.setattr(monitoring, "now", lambda: acquired + timedelta(seconds=10))
    with api.Session.begin() as db:
        events = monitoring.reconcile(db)
    assert ("station.status_changed", {"station_id": SID, "offline": True}) in events
    overview = client.get(API + "/dashboard/overview", headers=expert).json()
    assert overview["station"]["communication_state"] == "DISCONNECTED"
    assert overview["station"]["health"] == "OFFLINE"

    monkeypatch.setattr(monitoring, "now", now)
    fault = message("fault", None, communication_mode="WIFI_DIRECT", fault_code="NO_ECHO")
    assert client.post(API + "/telemetry", headers=KEY, json=fault).status_code == 200
    station = client.get(endpoint, headers=expert).json()
    assert station["health"] == "FAULT"
    assert station["communication_state"] == "WIFI_DIRECT"
    assert "communication_loss" not in {a["type"] for a in station["alerts"]}

    response = client.patch(f"{API}/stations/{SID}/settings", headers=expert,
                            json={**station["settings"], "stale_seconds": 45})
    assert response.status_code == 200
    assert response.json()["stale_seconds"] == 10


def test_physical_profile_critical_fault_loss_and_csv(hardware, monkeypatch):
    client, expert = hardware
    public = client.get(API+"/public/stations").json()
    assert public == []
    dashboard = client.get(API+"/dashboard/overview",headers=expert).json()
    assert dashboard["station_count"]==1 and dashboard["station"]["latest"] is None
    assert client.post(API+"/telemetry",json=message("invalid",4,distance_cm=-2),headers=KEY).status_code==422
    critical = message("critical",14,red_led_active=True,local_alert_state="CRITICAL")
    assert client.post(API+"/telemetry",json=critical,headers=KEY).json()["live"]
    assert client.post(API+"/telemetry",json=critical,headers=KEY).json()["duplicate"]
    delayed = message("older",3,timestamp=iso(now()-timedelta(seconds=30)))
    assert not client.post(API+"/telemetry",json=delayed,headers=KEY).json()["live"]
    base = API+"/stations/"+SID
    current = client.get(base+"/latest",headers=expert).json()
    assert current["risk"]=="CRITICAL" and current["health"]=="ONLINE"
    assert current["latest"]["flow_rate_l_min"] is None and current["latest"]["battery_percent"] is None
    fault = message("no-echo",None,red_led_active=True,local_alert_state="FAULT",fault_code="NO_ECHO")
    assert client.post(API+"/telemetry",json=fault,headers=KEY).status_code==200
    current = client.get(base+"/latest",headers=expert).json()
    assert current["risk"]=="UNKNOWN" and current["health"]=="FAULT"
    assert {"critical_threshold","invalid_measurement"} <= {a["type"] for a in current["alerts"]}
    clock = now()
    monkeypatch.setattr(monitoring,"now",lambda:clock+timedelta(seconds=10))
    with api.Session.begin() as db:
        monitoring.reconcile(db)
    current = client.get(base+"/latest",headers=expert).json()
    assert current["health"]=="OFFLINE" and current["risk"]=="UNKNOWN"
    assert {"communication_loss","critical_threshold"} <= {a["type"] for a in current["alerts"]}
    monkeypatch.setattr(monitoring,"now",now)
    assert client.post(API+"/telemetry",json=message("recover",2,red_led_active=False),headers=KEY).status_code==200
    current = client.get(base+"/latest",headers=expert).json()
    assert current["health"]=="ONLINE" and not current["alerts"]
    result = client.get(API+"/reports/export",params={"station_id":SID},headers=expert)
    assert "red_led_active" in result.text and "older" in result.text
    assert "simulator-v1" not in result.text


def test_inference_contract_and_websocket(hardware, monkeypatch, tmp_path):
    client, expert = hardware
    with client.websocket_connect("/ws/monitoring") as socket:
        socket.send_json({"token":expert["Authorization"].split()[1]})
        assert socket.receive_json()["type"] == "connected"
        assert client.post(API+"/telemetry",json=message("forecast",4),headers=KEY).status_code==200
        assert socket.receive_json()["type"] == "telemetry.updated"
    endpoint = API+"/stations/"+SID+"/predictions/run"
    assert client.post(endpoint,json={"mode":"MOCK"},headers=expert).status_code==422
    missing = client.post(endpoint,json={},headers=expert).json()
    assert not missing["available"] and missing["source"]=="REAL_MODEL"
    (tmp_path/"adapter.py").write_text("def predict(path, features, offsets):\n    return [features[0]+1 for _ in offsets]\n")
    manifest = {"name":"fixture","version":"1","output_kind":"water_level_cm","horizons_seconds":[5,15],"sampling_tolerance_seconds":1,
                "features":[{"field":"flow_rate_l_min","lag_seconds":0}]}
    file = tmp_path/"manifest.json"
    file.write_text(json.dumps(manifest))
    monkeypatch.setenv("MODEL_PATH",str(tmp_path))
    assert "Retrain" in client.post(endpoint,json={},headers=expert).json()["reason"]
    manifest["features"][0]["field"] = "water_level_cm"
    file.write_text(json.dumps(manifest))
    client.post(API+"/telemetry",json=message("fresh-model",5),headers=KEY)
    with api.Session.begin() as db:
        events = prediction.refresh_hardware(db)
    assert events[0][1]["available"]
    assert [p["horizon"] for p in events[0][1]["points"]]==[5,15]


def test_removed_itinerary_endpoints_preserve_public_map_and_iot(hardware):
    client, _ = hardware
    assert client.get(API + "/routes/options").status_code == 404
    assert client.post(API + "/routes/check", json={}).status_code == 404
    assert client.get(API + "/public/stations").json() == []
    assert client.get(API + "/time").status_code == 200


def test_model_features_use_the_manifest_time_grid(tmp_path):
    manifest = {"name":"feature-contract-test","version":"1","output_kind":"water_level_cm","horizons_seconds":[5,10,15],
                "sampling_interval_seconds":1,"sampling_tolerance_seconds":.1,"minimum_history_samples":3,
                "features":[{"field":"water_level_cm","lag_seconds":0,"aggregation":"lag_rate","span_seconds":1},
                            {"field":"water_level_cm","lag_seconds":0,"aggregation":"lag_acceleration","span_seconds":1},
                            {"field":"water_level_cm","lag_seconds":0,"aggregation":"mean","samples":3}]}
    model = tmp_path/"manifest.json"
    model.write_text(json.dumps(manifest))
    (tmp_path/"adapter.py").write_text("def predict(path, features, offsets):\n    return features\n")
    anchor = now()
    history = [{"timestamp":iso(anchor-timedelta(seconds=i)), "water_level_cm":h} for i,h in enumerate([9,4,1])]
    provider = prediction.RealModelPredictionProvider(tmp_path)
    assert provider.predict(history,[5,10,15]) == [5,2,14/3]
    with pytest.raises(ValueError,match="Feature unavailable"):
        provider.predict(history[:2],[5,10,15])
    manifest["output_kind"] = "binary_threshold_crossing"
    model.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="output is incompatible"):
        provider.predict(history,[5,10,15])
