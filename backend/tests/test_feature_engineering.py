from datetime import UTC, datetime, timedelta
from random import Random

import pytest

from backend.app import weather_config
from backend.app.feature_engineering import (
    FEATURE_NAMES, HYDRAULIC_FEATURE_NAMES, WEATHER_FEATURE_NAMES, hydraulic_features, prepare_features,
)

START = datetime(2026, 12, 10, tzinfo=UTC)


def at(second):
    return START + timedelta(seconds=second)


def reading(second, level=None, boot="a", valid=True, received=None):
    result = {
        "timestamp": at(second).isoformat(), "water_level_cm": float(second if level is None else level),
        "sensor_valid": valid, "boot_id": boot,
    }
    if received is not None:
        result["received_at"] = at(received).isoformat()
    return result


def weather():
    # Software test fixture, deliberately not configured in the application.
    return dict(zip(WEATHER_FEATURE_NAMES, (1.0, 2.0, 3.0, 4.0)))


def test_feature_order_and_reference_pandas_parity():
    pd = pytest.importorskip("pandas")
    np = pytest.importorskip("numpy")
    generator = Random(82)
    levels = [generator.uniform(0, 10) for _ in range(80)]
    levels[29] = None
    h = pd.Series(levels, dtype=float)
    reference = pd.DataFrame({"level_cm": h})
    for lag in (1, 3, 5, 10, 20):
        reference[f"lag_{lag}s_cm"] = h.shift(lag)
        reference[f"rise_rate_{lag}s_cm_s"] = (h - h.shift(lag)) / lag
    for window in (5, 10, 20):
        rolling = h.rolling(window, min_periods=window)
        reference[f"mean_{window}s_cm"] = rolling.mean()
        reference[f"std_{window}s_cm"] = rolling.std(ddof=0)
    v = reference["rise_rate_5s_cm_s"]
    reference["acceleration_5s_cm_s2"] = (v - v.shift(5)) / 5
    columns = list(reference)
    assert len(columns) == 18 and tuple(columns) == HYDRAULIC_FEATURE_NAMES
    for name in ("rain_forecast_mean_10s", "rain_forecast_mean_20s", "rain_forecast_mean_30s", "rain_forecast_max_30s"):
        reference[name] = weather()[name]
    assert len(reference.columns) == 22 and tuple(reference.columns) == FEATURE_NAMES
    expected_ready = h.notna().rolling(21, min_periods=21).sum().eq(21) & np.isfinite(reference).all(axis=1)
    actual = pd.DataFrame([hydraulic_features(levels[:i + 1]) for i in range(len(levels))], dtype=float)
    pd.testing.assert_frame_equal(actual, reference[columns], rtol=1e-12, atol=1e-12)
    actual_ready = h.notna().rolling(21, min_periods=21).sum().eq(21) & np.isfinite(actual).all(axis=1)
    pd.testing.assert_series_equal(actual_ready, expected_ready)


def test_readiness_is_separate_from_configuration_and_station_health():
    history = [reading(i, 2) for i in range(21)]
    early = prepare_features(history, as_of=at(19))
    assert not early.hydraulic_ready and not early.feature_ready
    unconfigured = prepare_features(history, as_of=at(20), weather=dict.fromkeys(WEATHER_FEATURE_NAMES))
    assert unconfigured.hydraulic_ready and unconfigured.operational_ready
    assert not unconfigured.feature_ready and unconfigured.prediction_vector is None

    ready = prepare_features(history, as_of=at(20))
    assert ready.feature_ready and ready.operational_ready
    assert tuple(ready.features) == FEATURE_NAMES
    assert ready.prediction_vector[-4:] == (40.0, 40.0, 40.0, 40.0)
    assert ready.weather_source == weather_config.WEATHER_SOURCE == "FIXED_DEMO_ASSUMPTION"
    for invalid in (None, float("nan"), float("inf"), -1):
        constants = weather()
        constants[WEATHER_FEATURE_NAMES[0]] = invalid
        assert not prepare_features(history, as_of=at(20), weather=constants).feature_ready

    fault = prepare_features([*history, reading(21, valid=False)], as_of=at(21))
    assert fault.feature_ready and not fault.operational_ready and fault.prediction_vector is None
    assert fault.filtered_history[-1] == 2
    stale = prepare_features(history, as_of=at(30))
    assert not stale.operational_ready and stale.prediction_vector is None


def test_short_and_long_gaps_keep_the_one_second_grid_and_reboot_starts_a_new_history():
    history = [reading(i) for i in range(21) if i not in (11, 12)]
    short = prepare_features(history, as_of=at(20), weather=weather())
    assert short.feature_ready
    assert short.filtered_history[10:14] == (9, 10, 10, 10)

    resumed = history + [reading(i) for i in range(26, 47)]
    during_gap = prepare_features(resumed, as_of=at(24), weather=weather())
    assert during_gap.filtered_history[-4:] == (20, 20, None, None)
    assert not during_gap.feature_ready
    assert not prepare_features(resumed, as_of=at(45), weather=weather()).feature_ready
    assert prepare_features(resumed, as_of=at(46), weather=weather()).feature_ready

    reboot = history + [reading(21, 50, boot=None)] + [reading(i, 3, boot="b") for i in range(22, 43)]
    just_restarted = prepare_features(reboot, as_of=at(22), weather=weather())
    assert just_restarted.filtered_history == (None,) * 20 + (3,)
    assert not prepare_features(reboot, as_of=at(41), weather=weather()).feature_ready
    assert prepare_features(reboot, as_of=at(42), weather=weather()).feature_ready


def test_irregular_acquisitions_and_late_arrivals_do_not_leak_future_information():
    visible = [reading(i + .4, i) for i in range(21) if i != 19]
    visible.append(reading(10.9, 999))
    expected = prepare_features(visible, as_of=at(20.5), weather=weather())
    actual = prepare_features(
        [reading(19.4, 600, received=21), *reversed(visible), reading(20.8, 600, boot="b"), reading(21, 600)],
        as_of=at(20.5), weather=weather(),
    )
    assert actual == expected
    assert actual.feature_ready
    assert actual.filtered_history[10] == 9
    assert actual.filtered_history[-2:] == (18, 18)
