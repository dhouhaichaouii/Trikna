"""Provision one registered hardware crossing after applying migrations."""
import argparse
import os
import re

from sqlalchemy import select

from .config import SOURCE, station_stale_seconds
from .db import Session, Station, StationConfig
from .schema import StationSettings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("station_id", nargs="?", default=os.getenv("DEVICE_STATION_ID"))
    parser.add_argument("name", nargs="?", default=os.getenv("HARDWARE_STATION_NAME"))
    for flag, variable in (
        ("--reference-distance", "HARDWARE_REFERENCE_DISTANCE_CM"),
        ("--warning", "HARDWARE_WARNING_CM"),
        ("--critical", "HARDWARE_CRITICAL_CM"),
    ):
        default = os.getenv(variable)
        parser.add_argument(flag, type=float, default=default, required=default is None)
    parser.add_argument("--stale-seconds", type=int, default=45)
    parser.add_argument("--sampling-seconds", type=float, default=os.getenv("HARDWARE_SAMPLING_SECONDS", "2"))
    args = parser.parse_args()
    if SOURCE != "HARDWARE":
        parser.error("Provisioning requires DATA_MODE=HARDWARE")
    if not args.station_id or not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,39}",args.station_id):
        parser.error("Invalid station ID")
    if not args.name:
        parser.error("Station name is required")
    tank_height = 16.9
    max_level = 10.0 if args.station_id == "TRIKNA-LAB" else tank_height
    if args.critical > max_level or args.reference_distance <= args.critical:
        parser.error("Critical threshold must fit the measurement range and be below the calibrated reference distance")
    stale_seconds = station_stale_seconds(args.station_id, SOURCE, args.stale_seconds)
    thresholds = StationSettings(warning=args.warning, critical=args.critical, stale_seconds=stale_seconds,
                                 sampling_seconds=args.sampling_seconds, reference_distance_cm=args.reference_distance)
    with Session.begin() as db:
        if db.scalar(select(Station.id).where(Station.source == SOURCE, Station.id != args.station_id).limit(1)):
            parser.error("The hardware database already has a different physical station")
        existing = db.get(Station, args.station_id)
        if existing and existing.source != SOURCE:
            parser.error("Station ID belongs to a simulated station")
        db.merge(Station(id=args.station_id, source=SOURCE, info={"name":args.name, "region":"Laboratory",
                 "latitude":None, "longitude":None, "laboratory":True, "hardware_profile":"ESP32 · HC-SR04 · Wi-Fi · red LED",
                 "tank_height_cm":tank_height, "max_water_level_cm":max_level, "ramp_height_cm":8.8}))
        db.flush()
        db.merge(StationConfig(station_id=args.station_id, options=thresholds.model_dump()))
    print(args.station_id)


if __name__ == "__main__":
    main()
