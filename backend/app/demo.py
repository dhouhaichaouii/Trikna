from datetime import timedelta
from math import sin

from sqlalchemy import select

from .config import DEMO_STATION, PUBLIC_DEMO, SOURCE, iso, now, setting
from .db import Alert, CitizenReport, DeviceEvent, Maintenance, Observation, Station, StationConfig, User
from .monitoring import risk
from .schema import StationSettings, Telemetry
from .security import password_hash

LOCATIONS = [
    ("Oued Medjerda", "Jendouba", 36.50, 8.79),
    ("Oued Miliane", "Ben Arous", 36.66, 10.22),
    ("Oued Zeroud", "Kairouan", 35.58, 10.01),
    ("Oued El Kebir", "Nabeul", 36.48, 10.72),
    ("Oued Rmel", "Zaghouan", 36.37, 10.12),
    ("Oued Gabès", "Gabès", 33.89, 10.10),
]


def seed(db):
    user = setting("DEMO_USER", "expert")
    if not db.get(User, user):
        db.add(User(username=user, password=password_hash(setting("DEMO_PASSWORD", "trikna-demo"))))
    if SOURCE != "SIMULATED":
        return
    anchor = now()
    for i, (name, region, lat, lon) in enumerate(LOCATIONS):
        sid = f"TRIKNA-{i+1:03}"
        if db.get(Station, sid):
            continue
        config = (StationSettings(warning=4, critical=5, stale_seconds=10, sampling_seconds=1)
                  if PUBLIC_DEMO and sid == DEMO_STATION
                  else StationSettings(stale_seconds=45 if i == 0 else 180)).model_dump()
        db.add(Station(id=sid, source=SOURCE, info={"name": name, "region": region, "latitude": lat,
                                                   "longitude": lon, "laboratory": i == 0}))
        db.flush()
        db.add(StationConfig(station_id=sid, options=config))
        timeline = sorted({-20 * 60 * tick for tick in range(505)} | {-60 * tick for tick in range(60)})
        for tick, seconds in enumerate(timeline):
            t = anchor + timedelta(seconds=seconds)
            surge = max(0, sin(tick * .044 + i)) ** 8 * (5 + 3 * i)
            level = round(max(.1, 4 + i * 1.5 + 1.2 * sin(tick * .18) + surge), 2)
            valid = tick % 199 != 20
            p = Telemetry(message_id=f"seed-{tick}", station_id=sid, timestamp=t, water_level_cm=level if valid else None,
                          flow_rate_l_min=round(level * .22, 2), sensor_valid=valid, battery_percent=max(30, 98 - tick % 40),
                          mains_available=True, power_source="EXTERNAL", lora_connected=True, rainfall_mm=round(surge * .4, 2),
                          rise_rate_cm_per_min=round(.2 * sin(tick * .18), 2), rssi_dbm=-72-i, snr_db=8,
                          firmware_version="simulator-v1", source=SOURCE).model_dump(mode="json")
            p["timestamp"] = iso(t)
            p["observed_risk"] = risk(p, config)
            db.add(Observation(station_id=sid, source=SOURCE, message_id=p["message_id"], timestamp=iso(t), received_at=iso(t), payload=p))
        past = iso(anchor - timedelta(days=2, hours=i))
        db.add(Alert(station_id=sid, timestamp=past, kind="warning_threshold",
                     data={"severity": "HIGH", "description": "Warning threshold exceeded", "resolved_at": iso(anchor - timedelta(days=2, hours=i-1))}))
        for event in ("communication_lost", "FIRMWARE_RESTART", "SENSOR_DISCONNECTED"):
            db.add(DeviceEvent(station_id=sid, timestamp=past, data={"type": event}))
        db.add(Maintenance(station_id=sid, timestamp=past, data={"description": "Demo sensor inspection"}))
    if not db.scalar(select(CitizenReport.id).limit(1)):
        db.add(CitizenReport(timestamp=iso(anchor-timedelta(days=1)), data={"category":"debris", "location":"Jendouba",
                                                                           "description":"Synthetic roadside debris report", "status":"pending", "source":"SIMULATED"}))
