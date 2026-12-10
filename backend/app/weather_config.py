"""Laboratory-only model inputs, in mm/h. Set all four before the demo."""
import math
from types import MappingProxyType

WEATHER_SOURCE = "FIXED_DEMO_ASSUMPTION"

# These are already aggregated features, not a time series or observations.
FIXED_WEATHER_MM_H = MappingProxyType({
    "rain_forecast_mean_10s": None,
    "rain_forecast_mean_20s": None,
    "rain_forecast_mean_30s": None,
    "rain_forecast_max_30s": None,
})


def assumptions():
    values = dict(FIXED_WEATHER_MM_H)
    if any(v is None for v in values.values()):
        raise ValueError("Fixed demo weather constants are not configured")
    if any(type(v) not in (float, int) or not math.isfinite(v) or not 0 <= v <= 100 for v in values.values()):
        raise ValueError("Fixed demo weather constants must be finite values in [0, 100] mm/h")
    first, second, third, maximum = values.values()
    block_means = first, 2*second-first, 3*third-2*second
    if any(v < -1e-9 or v > maximum+1e-9 for v in block_means):
        raise ValueError("Fixed demo weather means are inconsistent with the 30-second maximum")
    return {"source": WEATHER_SOURCE, "unit": "mm/h", "features": values}
