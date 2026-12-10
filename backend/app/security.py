import hashlib
import hmac
import json
import secrets
from datetime import timedelta

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import JWT_SECRET, SIM_ENABLED, SIM_KEY, SOURCE, now, setting

bearer = HTTPBearer(auto_error=False)


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600_000)
    return f"{salt}:{hashed.hex()}"


def verify_password(password, stored):
    return hmac.compare_digest(password_hash(password, stored.split(":")[0]), stored)


def token(username):
    return jwt.encode({"sub": username, "exp": now() + timedelta(hours=8)}, JWT_SECRET, algorithm="HS256")


def subject(value):
    try:
        return jwt.decode(value, JWT_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})["sub"]
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Expert authentication required") from None


def expert(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not auth:
        raise HTTPException(401, "Expert authentication required")
    return subject(auth.credentials)


def ingest_identity(station_id, key):
    if SIM_ENABLED and hmac.compare_digest(key, SIM_KEY):
        return "SIMULATED"
    station_keys = json.loads(setting("DEVICE_KEYS_JSON", "{}"))
    gateway_station = setting("DEVICE_STATION_ID", "")
    if SOURCE == "HARDWARE" and station_id == gateway_station:
        station_keys.setdefault(station_id, setting("DEVICE_API_KEY", ""))
    expected = station_keys.get(station_id)
    if SOURCE == "HARDWARE" and expected and hmac.compare_digest(key, expected):
        return "HARDWARE"
    raise HTTPException(401, "Invalid station credential")


def simulation_worker(key: str = Header("", alias="X-Device-Key")):
    if not SIM_ENABLED or not hmac.compare_digest(key, SIM_KEY):
        raise HTTPException(401, "Simulator authentication required")
