import os
from datetime import UTC, datetime

from dotenv import load_dotenv

load_dotenv()


def now():
    return datetime.now(UTC)


def iso(value=None):
    return (value or now()).astimezone(UTC).isoformat(timespec="microseconds")


def setting(key, default):
    return os.getenv(key, default)


def station_stale_seconds(station_id, source, configured):
    return 10 if source == "HARDWARE" and station_id == "TRIKNA-LAB" else configured


MODE = setting("DATA_MODE", "SIMULATION")
SOURCE = {"SIMULATION": "SIMULATED", "HARDWARE": "HARDWARE"}[MODE]
DATABASE = setting("DATABASE_URL", "sqlite:///./trikna.db")
JWT_SECRET = setting("JWT_SECRET", "local-demo-jwt-key-change-before-deploy")
SIM_KEY = setting("SIMULATOR_API_KEY", "local-demo-simulator-key")
SIM_ENABLED = MODE == "SIMULATION" and setting("SIMULATION_ENABLED", "true").lower() == "true"
if MODE == "HARDWARE" and (not os.getenv("DEMO_PASSWORD") or len(JWT_SECRET) < 32 or JWT_SECRET.startswith("local-demo")):
    raise RuntimeError("Set an operator password and a non-demo JWT secret for hardware mode")
if MODE == "HARDWARE" and (not os.getenv("DATABASE_URL") or DATABASE == "sqlite:///./trikna.db"):
    raise RuntimeError("Set DATABASE_URL to a dedicated hardware database")
