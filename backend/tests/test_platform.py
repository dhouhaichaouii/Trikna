from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import api, main, monitoring, security, simulation
from backend.app.config import SIM_KEY, iso, now
from backend.app.db import Station, database
from simulator.main import Edge, Gateway


SID = "TRIKNA-001"
API = "/api/v1"
DEVICE = {"X-Device-Key": SIM_KEY}


@pytest.fixture
def platform(tmp_path, monkeypatch):
    engine, sessions = database(f"sqlite:///{(tmp_path/'test.db').as_posix()}")
    monkeypatch.setattr(main, "engine", engine)
    for module in (main, api, simulation):
        monkeypatch.setattr(module, "Session", sessions)
    with TestClient(main.app) as client:
        reply = client.post(API+"/auth/login", json={"username":"expert","password":"trikna-demo"})
        yield client, {"Authorization": "Bearer "+reply.json()["access_token"]}
    engine.dispose()


def message(name, level, **fields):
    return {"message_id": name, "station_id": SID, "timestamp": iso(now()+timedelta(seconds=1)),
            "water_level_cm": level, "sensor_valid": level is not None, "lora_connected": True,
            "firmware_version": "test", "source": "SIMULATED", **fields}


def test_server_time_returns_uncached_unix_milliseconds(platform, monkeypatch):
    client, _ = platform
    monkeypatch.setattr(api, "time_ns", lambda: 1_800_000_000_123_456_789)
    response = client.get(API + "/time")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"unix_time_ms": 1_800_000_000_123}


def test_ingestion_risk_alerts_and_kpis(platform):
    client, expert = platform
    assert client.get(API+"/dashboard/overview").status_code == 401
    assert client.post(API+"/telemetry", json=message("bad", 1)).status_code == 401
    assert client.post(API+"/telemetry", json=message("spoof", 1, source="HARDWARE"), headers=DEVICE).status_code == 409
    assert client.post(API+"/telemetry", json=message("normal", 5), headers=DEVICE).json()["live"]
    new = message("flood", 24, timestamp=iso(now()+timedelta(seconds=2)))
    old = message("delayed", 6, timestamp=iso(now()-timedelta(minutes=3)))
    batch = client.post(API+"/telemetry/batch", headers=DEVICE, json=[new,old,new])
    assert batch.status_code == 200
    assert [x["live"] for x in batch.json()] == [True, False, False]
    assert batch.json()[-1]["duplicate"]
    view = client.get(API+"/dashboard/overview",headers=expert).json()
    assert view["station_count"] == 6 and view["station"]["risk"] == "CRITICAL"
    assert view["station"]["latest"]["message_id"] == "flood"
    assert view["critical_alerts"] >= 1
    rows = client.get(API+"/alerts?severity=CRITICAL&status=active",headers=expert).json()
    assert len(rows)==1
    ack = client.post(API+f"/alerts/{rows[0]['id']}/acknowledge",headers=expert).json()
    assert ack["acknowledged_by"] == "expert" and ack["active"] and ack["resolved_at"] is None
    invalid = message("invalid", None, fault_code="SENSOR_DISCONNECTED",timestamp=iso(now()+timedelta(seconds=3)))
    assert client.post(API+"/telemetry",json=invalid,headers=DEVICE).status_code==200
    snapshot = client.get(API+f"/stations/{SID}/latest",headers=expert).json()
    assert snapshot["risk"]=="UNKNOWN" and snapshot["latest"]["water_level_cm"] is None
    public = client.get(API+"/public/stations").json()[0]
    assert "battery_percent" not in public["latest"] and "settings" not in public


def test_buffer_backup_staleness_and_recovery(platform, monkeypatch):
    client, expert = platform
    edge = Edge(noise=0)
    gateway = Gateway(client)
    gateway.client = type("Adapter", (), {"post":lambda _,path,**kwargs: client.post(API+"/"+path,headers=DEVICE,**kwargs)})()
    settings = {"warning":10,"critical":20}
    msg, virtual = edge.sample("lora_loss",{"water_level_cm":25,"mains_available":False,"low_battery":True},settings,1,SID)
    assert virtual["buzzer"] and virtual["led"]=="RED" and msg.power_source=="BATTERY"
    gateway.upload(edge,msg)
    assert len(edge.buffer)==1
    monkeypatch.setattr("backend.app.monitoring.now",lambda:now()+timedelta(minutes=10))
    main.check_links()
    stale = client.get(API+f"/stations/{SID}/health",headers=expert).json()
    assert stale["health"]=="OFFLINE" and stale["risk"]=="UNKNOWN"
    assert stale["latest"]["message_id"]!=msg.message_id
    monkeypatch.setattr("backend.app.monitoring.now",now)
    recovery, _ = edge.sample("lora_restored",{"mains_available":False,"low_battery":True},settings,1,SID)
    gateway.upload(edge,recovery)
    assert not edge.buffer
    rows = client.get(API+f"/stations/{SID}/history?limit=4",headers=expert).json()["items"]
    buffered = next(row for row in rows if row["message_id"]==msg.message_id)
    assert buffered["timestamp"]==iso(msg.timestamp)
    result = client.get(API+f"/stations/{SID}/latest",headers=expert).json()
    assert result["health"]=="DEGRADED"
    assert {"low_battery","power_interruption"} <= {a["type"] for a in result["alerts"]}


def test_predictions_public_reports_and_restart(platform):
    client, expert = platform
    start = client.post(API+"/telemetry",headers=DEVICE,json=message("fresh",12,timestamp=iso())).status_code
    assert start==200
    path = API+f"/stations/{SID}/predictions/run"
    for model, baseline in [("MOCK","trend"),("BASELINE","persistence"),("BASELINE","trend")]:
        data = client.post(path,headers=expert,json={"mode":model,"baseline":baseline}).json()
        assert data["available"] and data["source"]==model and data["points"]
    assert not client.post(path,headers=expert,json={"mode":"REAL_MODEL"}).json()["available"]
    stations = client.get(API + "/public/stations").json()
    assert stations and all(row["source"] == "SIMULATED" for row in stations)
    assert client.get(API + "/routes/options").status_code == 404
    assert client.post(API + "/routes/check", json={}).status_code == 404
    form = {"category":"ford","description":"Water across the crossing","location":"Jendouba"}
    rejected = client.post(API+"/citizen-reports",data=form,files={"photo":("fake.png",b"not png","image/png")})
    assert rejected.status_code==422
    report = client.post(API+"/citizen-reports",data=form)
    assert report.status_code==201
    rid = report.json()["id"]
    path = API+f"/citizen-reports/{rid}/status"
    assert client.patch(path,json={"status":"verified"}).status_code==401
    assert client.patch(path,json={"status":"verified"},headers=expert).json()["status"]=="verified"
    export = client.get(API+f"/reports/export?station_id={SID}",headers=expert)
    assert export.status_code==200 and "message_id" in export.text and "fresh" in export.text
    with TestClient(main.app) as restarted:
        data = restarted.get(API+f"/stations/{SID}/latest",headers=expert).json()
        assert data["latest"]["message_id"]=="fresh"


def test_websocket_auth_and_telemetry(platform):
    client, expert = platform
    with client.websocket_connect("/ws/monitoring") as ws:
        ws.send_json({"token":expert["Authorization"].split()[1]})
        assert ws.receive_json()["type"]=="connected"
        client.post(API+"/telemetry",headers=DEVICE,json=message("broadcast",8))
        assert ws.receive_json()["type"]=="telemetry.updated"


def test_simulation_controls(platform):
    client, expert = platform
    url = API+"/simulation"
    assert client.post(url+"/pause").status_code==401
    assert client.post(url+"/pause",headers=expert).json()["status"]=="paused"
    assert client.post(url+"/scenario",headers=expert,json={"scenario":"critical"}).json()["scenario"]=="critical"
    assert client.get(url+"/worker",headers=DEVICE).json()["settings"]["critical"]==20
    assert client.post(url+"/reset",headers=expert).json()["status"]=="stopped"


def test_source_separation_and_device_specific_credentials(platform, monkeypatch):
    client, expert = platform
    with api.Session.begin() as db:
        db.add(Station(id="FIELD-001",source="HARDWARE",info={"name":"Field crossing","region":"Test",
                      "latitude":36.8,"longitude":10.18,"laboratory":False}))
    assert all(s["source"]=="SIMULATED" for s in client.get(API+"/stations",headers=expert).json())
    for module in (api, monitoring, security):
        monkeypatch.setattr(module, "SOURCE", "HARDWARE")
    monkeypatch.setattr(security, "SIM_ENABLED", False)
    monkeypatch.setenv("DEVICE_KEYS_JSON",'{"FIELD-001":"field-test-key"}')
    assert [s["id"] for s in client.get(API+"/stations",headers=expert).json()]==["FIELD-001"]
    valid = message("field-1",4,station_id="FIELD-001",source="HARDWARE")
    headers = {"X-Device-Key":"field-test-key"}
    assert client.post(API+"/telemetry",headers=DEVICE,json=valid).status_code==401
    assert client.post(API+"/telemetry",headers=headers,json={**valid,"station_id":SID}).status_code==401
    assert client.post(API+"/telemetry",headers=headers,json={**valid,"source":"SIMULATED"}).status_code==409
    assert client.post(API+"/telemetry",headers=headers,json=valid).status_code==200
    values = client.get(API+"/stations/FIELD-001/history",headers=expert).json()["items"]
    assert [r["source"] for r in values]==["HARDWARE"]


def test_edge_seed_and_local_hysteresis():
    settings = {"warning":10,"critical":20}
    first, second = Edge(seed=7), Edge(seed=7)
    for _ in range(5):
        a, _ = first.sample("normal",{},settings,1,SID)
        b, _ = second.sample("normal",{},settings,1,SID)
        assert a.water_level_cm==b.water_level_cm
    _, high = first.sample("lora_loss",{"water_level_cm":21},settings,1,SID)
    _, held = first.sample("lora_loss",{"water_level_cm":19.7},settings,1,SID)
    _, lowered = first.sample("lora_loss",{"water_level_cm":19.2},settings,1,SID)
    assert high["led"]==held["led"]=="RED" and lowered["led"]=="AMBER"
