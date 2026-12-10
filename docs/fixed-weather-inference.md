# Fixed weather assumptions for laboratory inference

The validated `pluie_presente` demonstration for `C_22_masquage_pluie` uses `40.0` mm/h for all four weather inputs in `backend/app/weather_config.py`. They are fixed laboratory assumptions identified by `FIXED_DEMO_ASSUMPTION`. They do not enter station rainfall telemetry. Rebuild and restart the API after editing the file.

## Preparing features for a future integration

`backend.app.feature_engineering.prepare_features(history, as_of=...)` prepares the ordered 18 hydraulic and four configured weather features. It uses the existing causal filter on a one-second grid and excludes acquisitions dated or received after `as_of`. For historical replay, supply `received_at` as well as the acquisition `timestamp`. Pass observations of one station only. The newest known boot bounds the input history.

`hydraulic_ready` requires 21 consecutive filtered values and finite hydraulic features. `feature_ready` also requires all four constant weather inputs. The separate `operational_ready` flag checks freshness and sensor validity. `prediction_vector` is available only when both checks pass. The helper passes the constants through as configured and does not activate or execute the trained model.

## Dataset evidence

The available adjacent files are `data_weather/ml_weather_dataset.csv`, `data_weather/feature_columns_weather.txt`, and the generator, filter, feature and target scripts under `code/`. The original training notebook was not available. The provided fitted model was exported to native XGBoost JSON.

| Column | Aggregation over forecast intensity | Units | Observed CSV min–max |
| --- | --- | --- | --- |
| rain_forecast_mean_10s | Mean over the next 10 one-second bins | mm/h | 0–99.7072945 |
| rain_forecast_mean_20s | Mean over the next 20 one-second bins | mm/h | 0–99.7072945 |
| rain_forecast_mean_30s | Mean over the next 30 one-second bins | mm/h | 0–99.7072945 |
| rain_forecast_max_30s | Maximum over the next 30 one-second bins | mm/h | 0–99.9229359 |

The forecast windows use `plan[t:t+H]` (half-open). The generator keeps intensities between 0 and 100 mm/h, and the backend checks that bound and the consistency of the overlapping means with the maximum. The observed training-file extrema above describe the CSV, and do not specify a demo value. Setting the same intensity for all four fields represents a constant intensity profile if that is the chosen assumption.

## Classificateur C_22_masquage_pluie

La pile matérielle monte `models/` en lecture seule sous `XGB_MODEL_DIR`. Elle charge au démarrage le modèle natif `xgb_flood_30s.json` et ses métadonnées `xgb_flood_30s_meta.json`. Le JSON a été exporté avec XGBoost 3.4.1 à partir du fichier `.joblib` fourni. Le service conserve le modèle chargé en mémoire. La version exposée est dérivée de l'empreinte SHA-256 du JSON. Un artefact manquant ou incompatible rend le classificateur indisponible.

Le script de génération des cibles définit `target_30s` sur les instants **t+1 à t+30 inclus**. Le niveau vrai est sous 5 cm à t, puis atteint au moins 5 cm dans la fenêtre pour la classe positive. En exploitation, un niveau brut ou filtré déjà à 5 cm ou plus exclut l'acquisition du domaine du classificateur. La sortie est la probabilité de la classe 1, avec les 22 colonnes dans l'ordre d'entraînement et sans normalisation supplémentaire. La série de niveaux futurs `points` reste vide.

Le seuil de score est celui enregistré dans les métadonnées, `0.5900000000000001`. Le compteur augmente pour un score supérieur ou égal au seuil sur chaque seconde d'acquisition consécutive. Trois scores consécutifs ouvrent une alerte anticipée `predicted_flood`. Un score inférieur, une prédiction indisponible, une interruption de la série ou un redémarrage réinitialise la confirmation. Le notebook n'était pas présent pour vérifier d'autres détails de sa logique de confirmation. L'alerte anticipée et l'alerte critique observée sont enregistrées séparément.

Les résultats restent dans la table `predictions`. Les endpoints expert existants `GET /api/v1/stations/{station_id}/predictions` et `POST /api/v1/stations/{station_id}/predictions/run` exposent le score, le seuil, l'horizon, la confirmation, les horodatages, la provenance météo et la raison d'indisponibilité. Le déclenchement manuel réutilise la décision de la seconde déjà traitée.
