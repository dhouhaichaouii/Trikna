from collections import defaultdict, deque
from datetime import timedelta
from hmac import compare_digest
from time import monotonic

from fastapi.responses import JSONResponse
from sqlalchemy import delete
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from .config import SIM_KEY, iso, now
from .db import Alert, Audit, CitizenReport, DeviceEvent, Observation, Prediction

PHOTO_LIMIT = 1024 * 1024
REPORT_LIMIT = 100
_requests = defaultdict(deque)


async def limit_writes(request, call_next):
    path = request.url.path.rstrip("/")
    if not path.startswith("/api/") or request.method not in {"POST", "PATCH", "PUT", "DELETE"}:
        return await call_next(request)
    if path in {"/api/v1/telemetry", "/api/v1/telemetry/batch", "/api/v1/simulation/worker"}:
        if not compare_digest(request.headers.get("x-device-key", "").encode(), SIM_KEY.encode()):
            return JSONResponse({"detail": "Invalid station credential"}, status_code=401)
        return await call_next(request)
    report = path == "/api/v1/citizen-reports" and request.method == "POST"
    length = request.headers.get("content-length", "")
    if report and not length.isdecimal():
        return JSONResponse({"detail": "A bounded request body is required"}, status_code=411)
    if length.isdecimal() and int(length) > (PHOTO_LIMIT + 16 * 1024 if report else 16 * 1024):
        return JSONResponse({"detail": "Demo request is too large"}, status_code=413)
    bucket = "report" if report else "login" if path == "/api/v1/auth/login" else "expert"
    limit = {"report": 10, "login": 40, "expert": 60}[bucket]
    hits = _requests[bucket]
    current = monotonic()
    while hits and hits[0] <= current - 60:
        hits.popleft()
    if len(hits) >= limit:
        return JSONResponse({"detail": "Public demo limit reached. Try again in a minute."},
                            status_code=429, headers={"Retry-After": "60"})
    hits.append(current)
    return await call_next(request)


class DemoFrontend(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or path.split("/", 1)[0] in {"api", "ws"} or "." in path.rsplit("/", 1)[-1]:
                raise
            return await super().get_response("index.html", scope)


def prune(db):
    cutoff = iso(now() - timedelta(hours=6))
    for model in (Observation, Prediction, DeviceEvent, Audit):
        db.execute(delete(model).where(model.timestamp < cutoff))
    db.execute(delete(Alert).where(Alert.timestamp < cutoff, Alert.active_key.is_(None)))
    db.execute(delete(CitizenReport).where(CitizenReport.timestamp < iso(now() - timedelta(hours=24))))
