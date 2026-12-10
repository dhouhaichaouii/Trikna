"""Feature order and gap-free causal preprocessing from the available NEXUS dataset scripts."""
from datetime import datetime, timedelta
from statistics import median, pstdev

from .weather_config import FIXED_WEATHER_MM_H, assumptions

LAGS = (1, 3, 5, 10, 20)
WINDOWS = (5, 10, 20)
FEATURE_NAMES = (
    "level_cm",
    *(name for lag in LAGS for name in (f"lag_{lag}s_cm", f"rise_rate_{lag}s_cm_s")),
    *(name for width in WINDOWS for name in (f"mean_{width}s_cm", f"std_{width}s_cm")),
    "acceleration_5s_cm_s2",
    *FIXED_WEATHER_MM_H,
)


def inputs(history, manifest):
    if tuple(manifest["feature_names"]) != FEATURE_NAMES or manifest.get("sampling_interval_seconds") != 1:
        raise ValueError("NEXUS feature order or sampling interval does not match the dataset")
    tolerance = manifest["sampling_tolerance_seconds"]
    if not 0 <= tolerance < 1:
        raise ValueError("NEXUS sample tolerance must be less than one second")
    if not history:
        raise ValueError("Waiting for 23 valid consecutive one-second observations")
    observed = [(datetime.fromisoformat(row["timestamp"]), row["water_level_cm"]) for row in history]
    anchor = observed[0][0]
    raw = []
    # 21 filtered rows plus two real samples to warm up the causal median.
    for lag in range(23):
        target = anchor - timedelta(seconds=lag)
        closest = min(observed, key=lambda row: abs((row[0]-target).total_seconds()))
        if abs((closest[0]-target).total_seconds()) > tolerance or closest[1] is None:
            raise ValueError("Waiting for 23 valid consecutive one-second observations")
        raw.append(closest[1])
        observed.remove(closest)
        if not observed and lag < 22:
            raise ValueError("Waiting for 23 valid consecutive one-second observations")
    filtered = [median(raw[i:i+3]) for i in range(21)]
    values = [filtered[0]]
    for lag in LAGS:
        values.extend((filtered[lag], (filtered[0]-filtered[lag])/lag))
    for width in WINDOWS:
        window = filtered[:width]
        values.extend((sum(window)/width, pstdev(window)))
    values.append(((filtered[0]-filtered[5])-(filtered[5]-filtered[10]))/25)
    weather = assumptions()
    values.extend(weather["features"][name] for name in FIXED_WEATHER_MM_H)
    return values, weather
