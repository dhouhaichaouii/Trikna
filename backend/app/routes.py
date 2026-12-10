from abc import ABC, abstractmethod
from math import isfinite
from unicodedata import normalize

import httpx
from fastapi import HTTPException

from .config import setting
from .monitoring import RANK, snapshot, station


class RouteProvider(ABC):
    @abstractmethod
    def routes(self, departure, destination):
        """Return geometries and monitored station identifiers."""


DEMO_ROUTES = {
    ("Tunis", "Jendouba"): [
        ("A3", [[36.80,10.18],[36.72,9.70],[36.58,9.01],[36.50,8.79]], ["TRIKNA-001"]),
        ("RN6", [[36.80,10.18],[36.83,9.48],[36.72,8.97],[36.50,8.79]], []),
    ],
    ("Tunis", "Nabeul"): [
        ("A1 · RN1", [[36.80,10.18],[36.66,10.22],[36.48,10.72],[36.45,10.74]], ["TRIKNA-002","TRIKNA-004"]),
        ("RN1 · C27", [[36.80,10.18],[36.70,10.35],[36.55,10.58],[36.45,10.74]], ["TRIKNA-004"]),
    ],
    ("Tunis", "Kairouan"): [
        ("RN3", [[36.80,10.18],[36.37,10.12],[35.58,10.01],[35.68,10.10]], ["TRIKNA-005","TRIKNA-003"]),
        ("A1 · RN2", [[36.80,10.18],[36.66,10.22],[36.03,10.41],[35.68,10.10]], ["TRIKNA-002"]),
    ],
}


def normalize_place(value):
    return "".join(c for c in normalize("NFKD", value.strip().casefold()) if c.isascii())


class MockRouteProvider(RouteProvider):
    def routes(self, departure, destination):
        pair = tuple(map(normalize_place, (departure, destination)))
        for names, routes in DEMO_ROUTES.items():
            ordered = tuple(map(normalize_place, names))
            if pair == ordered:
                return routes
            if pair == ordered[::-1]:
                return [(n,g[::-1],s[::-1]) for n,g,s in routes]
        raise HTTPException(404, "Demo routes connect Tunis with Jendouba, Nabeul or Kairouan")


def check(db, request, provider):
    results = []
    for name, geometry, ids in provider.routes(request.departure, request.destination):
        crossings = [snapshot(db, station(db, sid), public=True) for sid in ids]
        best = max((row["risk"] for row in crossings), key=RANK.get, default="UNKNOWN")
        results.append({"name": name, "geometry": geometry, "crossings": crossings, "risk": best,
                        "available": any(row["risk"] != "UNKNOWN" for row in crossings),
                        "last_update": max((row["last_update"] for row in crossings if row["last_update"]), default=None)})
    return {"source": "SIMULATED", "coverage": "Demo geometry. Coverage is limited to listed crossing observations. Conditions may change before departure.",
            "departure_time": request.departure_time, "transport": request.transport, "routes": results}


def routing_available():
    return bool(setting("GEOCODING_URL", "") and setting("ROUTING_URL", ""))


def check_real(request):
    if not routing_available():
        raise HTTPException(503, "Routing and geocoding providers are not configured")
    profile = {"car":"driving", "motorcycle":"driving", "bicycle":"cycling", "walking":"walking"}.get(request.transport)
    if not profile:
        raise HTTPException(422, "Transport mode unavailable from the configured route provider")
    try:
        with httpx.Client(timeout=6, headers={"User-Agent":"TRIKNA laboratory route client"}) as client:
            points = []
            for place in (request.departure, request.destination):
                response = client.get(setting("GEOCODING_URL", ""), params={"q":place, "format":"jsonv2", "limit":1, "countrycodes":"tn"})
                response.raise_for_status()
                matches = response.json()
                if not matches:
                    raise HTTPException(404, "A location was not found by the geocoding provider")
                lat, lon = float(matches[0]["lat"]), float(matches[0]["lon"])
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError("Invalid geocoding coordinates")
                points.append(f"{lon},{lat}")
            response = client.get(setting("ROUTING_URL","").rstrip("/") + f"/route/v1/{profile}/" + ";".join(points),
                                  params={"overview":"full", "geometries":"geojson", "alternatives":"false"})
            response.raise_for_status()
            route = response.json()["routes"][0]
            geometry = [[float(lat),float(lon)] for lon,lat in route["geometry"]["coordinates"]]
            distance, duration = float(route["distance"]), float(route["duration"])
            if len(geometry) < 2 or any(not (-90 <= lat <= 90 and -180 <= lon <= 180) for lat,lon in geometry) or not all(
                isfinite(v) and v >= 0 for v in (distance,duration)
            ):
                raise ValueError("Invalid route response")
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise HTTPException(503, "The configured route provider could not return a usable route") from exc
    return {"source":"ROUTING_PROVIDER", "coverage":"No monitored road crossing. The laboratory station is excluded.",
            "departure_time":request.departure_time, "transport":request.transport,
            "routes":[{"name":f"{request.departure} → {request.destination}", "geometry":geometry, "distance_m":distance,
                       "duration_seconds":duration, "crossings":[], "risk":"UNKNOWN", "available":False, "last_update":None}]}
