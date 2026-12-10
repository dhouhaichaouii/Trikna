"""Build training-compatible features without invoking a model."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from statistics import mean, pstdev

from . import weather_config
from .preprocessing import AcquisitionFilter, LOOKBACK_SECONDS

LAGS = (1, 3, 5, 10, 20)
WINDOWS = (5, 10, 20)
HISTORY_LENGTH = max(LAGS) + 1
HYDRAULIC_FEATURE_NAMES = (
    "level_cm",
    *(name for lag in LAGS for name in (f"lag_{lag}s_cm", f"rise_rate_{lag}s_cm_s")),
    *(name for width in WINDOWS for name in (f"mean_{width}s_cm", f"std_{width}s_cm")),
    "acceleration_5s_cm_s2",
)
WEATHER_FEATURE_NAMES = tuple(weather_config.FIXED_WEATHER_MM_H)
FEATURE_NAMES = HYDRAULIC_FEATURE_NAMES + WEATHER_FEATURE_NAMES


@dataclass(frozen=True)
class FeatureResult:
    features: dict[str, float | None]
    filtered_history: tuple[float | None, ...]
    hydraulic_ready: bool
    feature_ready: bool
    operational_ready: bool
    weather_source: str | None

    @property
    def prediction_vector(self) -> tuple[float, ...] | None:
        if not (self.feature_ready and self.operational_ready):
            return None
        return tuple(self.features[name] for name in FEATURE_NAMES)


def finite(value):
    return value is not None and isfinite(value)


def hydraulic_features(filtered_levels):
    """Calculate one row from consecutive filtered slots, oldest to newest."""
    levels = tuple(value if finite(value) else None for value in filtered_levels[-HISTORY_LENGTH:])
    current = levels[-1] if levels else None
    values = {"level_cm": current}

    def previous(lag):
        return levels[-(lag + 1)] if len(levels) > lag else None

    def rate(level, prior, lag):
        return (level - prior) / lag if level is not None and prior is not None else None

    for lag in LAGS:
        prior = previous(lag)
        values[f"lag_{lag}s_cm"] = prior
        values[f"rise_rate_{lag}s_cm_s"] = rate(current, prior, lag)
    for width in WINDOWS:
        window = levels[-width:]
        complete = len(window) == width and all(value is not None for value in window)
        values[f"mean_{width}s_cm"] = mean(window) if complete else None
        values[f"std_{width}s_cm"] = pstdev(window) if complete else None
    values["acceleration_5s_cm_s2"] = rate(
        values["rise_rate_5s_cm_s"], rate(previous(5), previous(10), 5), 5
    )
    return values


def aware(value):
    timestamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if timestamp.utcoffset() is None:
        raise ValueError("Feature timestamps must include a timezone")
    return timestamp.astimezone(UTC)


def available_acquisitions(history, as_of):
    acquisitions = []
    for reading in history:
        timestamp = aware(reading["timestamp"])
        received_at = reading.get("received_at")
        if timestamp <= as_of and (received_at is None or aware(received_at) <= as_of):
            acquisitions.append((timestamp, reading))
    acquisitions.sort(key=lambda entry: entry[0])
    return acquisitions


def filtered_grid(acquisitions, as_of):
    # Keep the newest known boot. Missing boot IDs alone do not imply a restart.
    start = 0
    boot = None
    for index, (_, reading) in enumerate(acquisitions):
        candidate = reading.get("boot_id")
        if candidate:
            if boot and boot != candidate:
                start = index
            boot = candidate

    end_second = int(as_of.replace(microsecond=0).timestamp())
    first_second = end_second - (HISTORY_LENGTH - 1) - LOOKBACK_SECONDS
    slots = {}
    for timestamp, reading in acquisitions[start:]:
        second = int(timestamp.replace(microsecond=0).timestamp())
        if second >= first_second:
            raw = reading.get("water_level_cm") if reading["sensor_valid"] else None
            slots.setdefault(second, raw)

    preprocessor = AcquisitionFilter()
    grid = [
        preprocessor.push(as_of.replace(microsecond=0) - timedelta(seconds=end_second - second),
                          slots.get(second)).filtered
        for second in range(first_second, end_second + 1)
    ]
    return tuple(grid[-HISTORY_LENGTH:])


def prepare_features(history, *, as_of: datetime, stale_seconds: float = 10, weather=None) -> FeatureResult:
    """Prepare features for one station as of the supplied prediction instant.

    Readings use the telemetry field names. Provide server receipt times when
    replaying history so a late report cannot affect an earlier prediction.
    """
    as_of = aware(as_of)
    acquisitions = available_acquisitions(history, as_of)
    grid = filtered_grid(acquisitions, as_of)
    values = hydraulic_features(grid)
    hydraulic_ready = all(finite(level) for level in grid) and all(finite(value) for value in values.values())

    constants = weather_config.FIXED_WEATHER_MM_H if weather is None else weather
    for name in WEATHER_FEATURE_NAMES:
        value = constants.get(name)
        values[name] = value if type(value) in (int, float) and isfinite(value) and value >= 0 else None
    weather_ready = all(values[name] is not None for name in WEATHER_FEATURE_NAMES)

    operational_ready = False
    if acquisitions:
        timestamp, latest = acquisitions[-1]
        operational_ready = (
            latest["sensor_valid"] and finite(latest.get("water_level_cm"))
            and as_of - timestamp < timedelta(seconds=stale_seconds)
        )
    return FeatureResult(
        values, grid, hydraulic_ready, hydraulic_ready and weather_ready, operational_ready,
        weather_config.WEATHER_SOURCE if weather_ready else None,
    )
