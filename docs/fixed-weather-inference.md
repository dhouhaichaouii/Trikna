# Fixed weather assumptions for laboratory inference

Set the four `None` values in `backend/app/weather_config.py` to the approved laboratory demonstration constants. Rebuild and restart the API after editing the file. Values are read from a single immutable module configuration and remain fixed during the run. The application records the exact vector, unit and `FIXED_DEMO_ASSUMPTION` in each successful model prediction. These values describe a model assumption and are never added to station rainfall telemetry.

## Dataset evidence

The available adjacent files are `data_weather/ml_weather_dataset.csv`, `data_weather/feature_columns_weather.txt`, and the generator, filter, feature and target scripts under `code/`. The saved trained model and original training notebook were not located in this workspace or the attachments.

| Column | Aggregation over forecast intensity | Units | Observed CSV min–max |
| --- | --- | --- | --- |
| rain_forecast_mean_10s | Mean over the next 10 one-second bins | mm/h | 0–99.7072945 |
| rain_forecast_mean_20s | Mean over the next 20 one-second bins | mm/h | 0–99.7072945 |
| rain_forecast_mean_30s | Mean over the next 30 one-second bins | mm/h | 0–99.7072945 |
| rain_forecast_max_30s | Maximum over the next 30 one-second bins | mm/h | 0–99.9229359 |

The forecast windows use `plan[t:t+H]` (half-open). The generator keeps intensities between 0 and 100 mm/h, and the backend checks that bound and the consistency of the overlapping means with the maximum. The observed training-file extrema above describe the CSV, and do not specify a demo value. Setting the same intensity for all four fields represents a constant intensity profile if that is the chosen assumption.

## Deploy the existing model

1. Obtain the notebook, the fitted model, and any fitted scaler or pipeline. Verify the model's saved feature order, preprocessing, class IDs, target definition and forecast horizon. The available training CSV ends with the binary label `target_30s`. Its target script uses a 5 cm threshold over the next 30 seconds and excludes rows already above that threshold.
2. Use `ai/artifacts/nexus-weather.manifest.example.json` as a starting point only after verifying that the artifact matches the dataset. Save the verified copy as `manifest.json`. Set the timing tolerance to a validated value less than one second. The example deliberately leaves it unset. Set the ESP32 to the actual one-second sampling period used by the dataset and verify the recorded timestamps.
3. Supply `adapter.py` in the same model directory. Its `predict(model_dir, features, offsets_seconds)` must load the actual saved preprocessing and model in their original order. For a binary classifier it must select the model's verified positive class and return a probability in `[0,1]` for each declared horizon. Use trained feature names when constructing the estimator input. A classifier's result is displayed separately from water levels, and never drives observed risk or the LED.
4. Enable the hardware deployment and wait for 23 consecutive valid measured samples: 21 feature rows plus two real samples to warm the trailing three-point median of the earliest row. The runtime uses the dataset's ordered lags, rise rates in cm/s, rolling means, population standard deviations, and five-second acceleration. The dataset preparation forward-filled up to two missing raw rows. The hardware profile deliberately waits for complete measured history instead of filling missing heights. Use the saved pipeline for additional normalization or preprocessing established by the notebook.
5. Check the Predictions screen or `GET /api/v1/stations/{id}/predictions`. The existing hardware worker runs automatically after new measurements. Missing constants, missing model files, incompatible output, or an incomplete sensor window produces unavailable status. A height-regression artifact requires verified target metadata and uses the water-level contract.

No external meteorological data source, weather controls, rainfall device or flow-rate sensor is used by this profile.
