# Legacy level-forecast adapter

The default HARDWARE deployment runs the bundled XGBoost classifier using `XGB_MODEL_DIR`. See the [current prediction pipeline and test metrics](../README.md#artificial-intelligence-pipeline) and [fixed weather assumptions](fixed-weather-inference.md). The remainder of this page documents the optional level-regression adapter for deployments using `MODEL_PATH` without the configured classifier.

The legacy REAL_MODEL adapter uses `horizons_seconds` from its manifest and the fallback worker checks for observations about every four seconds. This path needs an externally supplied regression artifact and adapter. A manifest feature requiring `flow_rate_l_min` is rejected for the laboratory profile.

For a rolling feature, specify `samples` and `aggregation` (`mean`, `min`, `max`, or population `std`) in its manifest entry, and set the matching `sampling_interval_seconds` on the manifest. Each lag uses the most recent valid observation at or before its exact target time and must satisfy the configured tolerance. Keep requested lags, feature order and scales identical to training. Weather input needs a separately validated source and time alignment.

For a level derivative on the trained time grid, use `aggregation: "lag_rate"` or `"lag_acceleration"` with `span_seconds`, `lag_seconds` and the level field. A manifest can require a contiguous window with `minimum_history_samples`. If the model was trained with causal ultrasonic filtering, expose `preprocess_history(model_dir, history)` in the trusted adapter. It receives observations in descending order and must preserve the timestamps and ordering. Match the training filter and avoid information from samples after each feature's time.

The laboratory feature pipeline uses a one-second grid, a 21-sample valid window, lag-based slopes, population rolling standard deviation and five-second acceleration. The bundled classifier uses a binary threshold-crossing target at 30 seconds through its own backend integration. The legacy adapter expects `output_kind: "water_level_cm"` and rejects classifier artifacts.

The available providers are MOCK, BASELINE with persistence or trend, and REAL_MODEL. A provider returns ordered water levels in cm for requested forecast offsets. Forecast records include generation and target timestamps, model identity, source, quality, threshold markers and estimated lead time. The current providers leave uncertainty unset. Mock values are synthetic.

Set `FORECAST_HORIZONS` to ordered comma-separated positive integers and `FORECAST_UNIT` to seconds, minutes or hours. The default lab demo uses 30, 60 and 120 seconds. For field-style display the expert page supports 1, 2 and 3 hours. These are different horizons and require compatible inputs and artifacts.

## Connect the final trained model

1. Export the model and its matching preprocessing artifacts. Record exact input ordering, units, sample interval, feature definitions and output horizons.
2. Build the manifest below in a deployment-controlled directory and set `MODEL_PATH` to the directory. In Compose mount the directory read-only into the API container, for example at `/models/trikna`, and use that container path.
3. Implement `adapter.py` in that directory with `predict(model_dir, features, offsets_seconds)`. Load the trusted artifacts, apply the matching preprocessing, and return a sequence of finite predicted levels in centimeters, one per offset. Declare the runtime dependencies required by the artifacts. The adapter is trusted Python deployment code.
4. Set `PREDICTION_MODE=REAL_MODEL` and matching horizon variables, or select REAL_MODEL in the expert page for a station. Run against known fixture inputs with known outputs. Missing artifacts, invalid features, short observation windows and unsupported offsets produce an unavailable result. Inspect that result before enabling any operational use.
5. Validate on held-out flood episodes. Record numerical error, alert metrics, warning lead time and calibration only when measured. Threshold rules continue to drive observed flood risk.

```json
{
  "name": "example-artifact-name",
  "version": "artifact-version",
  "output_kind": "water_level_cm",
  "horizons_seconds": [30, 60, 120],
  "sampling_tolerance_seconds": 3,
  "features": [
    {"field": "water_level_cm", "lag_seconds": 0, "scale": 1},
    {"field": "water_level_cm", "lag_seconds": 10, "scale": 1},
    {"field": "rise_rate_cm_per_min", "lag_seconds": 0, "scale": 1}
  ]
}
```

The feature list above illustrates manifest syntax. The feature builder selects past observations at or before each requested lag and rejects samples outside the tolerance. Features are passed in manifest order. Configure the actual model's features and units. For time windows, weather joins, sequence inputs or calibrated uncertainty, extend the provider to build the required features with their recorded availability times. Both observation and weather inputs must have been available at forecast generation time.
