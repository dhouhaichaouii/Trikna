from datetime import timedelta
import json
from pathlib import Path

import pytest
import numpy as np

from backend.app import api, monitoring, prediction, xgb_prediction
from backend.app.config import iso, now
from backend.app.db import Prediction
from backend.app.feature_engineering import FEATURE_NAMES
from sqlalchemy import func, select

from .test_hardware import API, KEY, SID, hardware, message
from .test_platform import platform

MODELS = Path(__file__).resolve().parents[2] / "models"
PREDICTIONS = f"{API}/stations/{SID}/predictions"


def test_native_model_preserves_reference_joblib_scores():
    model = xgb_prediction.load_classifier(MODELS)
    fixture = Path(__file__).with_name("fixtures") / "xgb_reference_scores.json"
    reference = json.loads(fixture.read_text())
    assert model.features == FEATURE_NAMES
    assert (model.horizon, model.level_threshold, model.confirmations) == (30, 5, 3)
    assert model.model.get_booster().attr("best_iteration") == "131"
    for row in reference:
        assert model.score([row["features"][name] for name in FEATURE_NAMES]) == pytest.approx(
            row["probability"], abs=1e-8
        )


def test_score_threshold_is_inclusive_and_a_low_score_resets_confirmation():
    classifier = xgb_prediction.Classifier(None, FEATURE_NAMES, "test", 30, 5, .5900000000000001, 3)
    previous = {"available": True, "model_version": "test", "confirmation_count": 2,
                "input_second": "2026-12-10T12:00:00Z", "boot_id": "a"}
    result = {"input_second": "2026-12-10T12:00:01Z", "boot_id": "a", "score": classifier.score_threshold}
    assert xgb_prediction.confirmation_count(previous, result, classifier) == 3
    assert xgb_prediction.confirmation_count(previous, {**result, "score": .589}, classifier) == 0


@pytest.fixture
def classifier_station(hardware, monkeypatch):
    client, expert = hardware
    start = now().replace(microsecond=0) - timedelta(seconds=30)
    clock = [start]
    monkeypatch.setattr(xgb_prediction, "now", lambda: clock[0])
    monkeypatch.setattr(monitoring, "now", lambda: clock[0])
    monkeypatch.setattr(monitoring, "iso", lambda value=None: iso(value or clock[0]))
    monkeypatch.setenv("XGB_MODEL_DIR", str(MODELS))
    vectors = []

    class Scorer:
        def predict_proba(self, frame):
            assert tuple(frame.columns) == FEATURE_NAMES
            vectors.append(tuple(frame.iloc[0]))
            return np.array([[1 - .5900000000000001, .5900000000000001]])

    classifier = xgb_prediction.Classifier(Scorer(), FEATURE_NAMES, "test", 30, 5, .5900000000000001, 3)
    monkeypatch.setattr(xgb_prediction, "startup_model", lambda directory: (classifier, None))

    def send(second, identifier=None, level=2, boot_id="boot-1", **extra):
        acquired = start + timedelta(seconds=second)
        clock[0] = acquired + timedelta(milliseconds=100)
        body = message(identifier or f"sample-{second}", level, timestamp=iso(acquired), boot_id=boot_id, **extra)
        return client.post(API + "/telemetry", headers=KEY, json=body)

    def refresh():
        with api.Session.begin() as db:
            return prediction.refresh_hardware(db)

    return client, expert, send, refresh, vectors, clock, start


def test_ready_confirmation_dedup_and_observed_alert_coexistence(classifier_station):
    client, expert, send, refresh, calls, _, _ = classifier_station
    for second in range(20):
        assert send(second).status_code == 200
        refresh()
    assert not calls
    assert client.get(PREDICTIONS, headers=expert).json()["reason"] == "Waiting for 21 consecutive filtered levels"
    for second, expected_count in ((20, 1), (21, 2), (22, 3)):
        assert send(second).status_code == 200
        refresh()
        result = client.get(PREDICTIONS, headers=expert).json()
        assert result["confirmation_count"] == expected_count
        assert result["anticipatory_alert_confirmed"] is (expected_count == 3)
        assert result["points"] == []
        assert result["probability_points"][0]["horizon"] == 30
    assert len(calls) == 3 and calls[-1][-4:] == (40.,) * 4
    history = client.get(PREDICTIONS + "/history?limit=2", headers=expert).json()["items"]
    assert len(history) == 2
    assert all(item["score"] == .5900000000000001 for item in history)
    assert history[0]["input_timestamp"] < history[1]["input_timestamp"]
    assert client.get(PREDICTIONS + "/history").status_code == 401
    duplicate = send(22)
    assert duplicate.json()["duplicate"]
    assert refresh() == []
    assert send(22.2).status_code == 200
    assert refresh() == []
    assert len(calls) == 3

    assert send(23, level=6, local_alert_state="CRITICAL").status_code == 200
    refresh()
    active = client.get(API + "/alerts?status=active", headers=expert).json()
    assert "critical_threshold" in {alert["type"] for alert in active}
    assert "predicted_flood" not in {alert["type"] for alert in active}
    all_alerts = client.get(API + "/alerts", headers=expert).json()
    assert "predicted_flood" in {alert["type"] for alert in all_alerts}
    assert client.get(PREDICTIONS, headers=expert).json()["confirmation_count"] == 0


def test_worker_processes_consecutive_seconds_and_resets_after_fault_gap_and_reboot(classifier_station):
    client, expert, send, refresh, calls, clock, start = classifier_station
    for second in range(21):
        send(second)
    refresh()
    send(21)
    send(22)
    events = refresh()
    assert [data["confirmation_count"] for event, data in events if event == "prediction.updated"] == [2, 3]
    assert len(calls) == 3
    send(22.5, level=None, fault_code="NO_ECHO")
    assert not client.get(PREDICTIONS, headers=expert).json()["available"]
    refresh()
    assert client.get(PREDICTIONS, headers=expert).json()["confirmation_count"] == 0
    send(23)
    refresh()
    assert client.get(PREDICTIONS, headers=expert).json()["confirmation_count"] == 1
    send(25)
    refresh()
    assert client.get(PREDICTIONS, headers=expert).json()["confirmation_count"] == 1
    send(25.5, boot_id="boot-2")
    refresh()
    assert not client.get(PREDICTIONS, headers=expert).json()["available"]
    send(26, boot_id="boot-2")
    refresh()
    assert client.get(PREDICTIONS, headers=expert).json()["reason"] == "Waiting for 21 consecutive filtered levels"
    clock[0] = start + timedelta(seconds=36.1)
    assert not client.get(PREDICTIONS, headers=expert).json()["available"]
    assert refresh()
    with api.Session.begin() as db:
        assert db.scalar(select(func.count(Prediction.id))) >= 7


def test_missing_or_incompatible_artifacts_do_not_block_ingestion(hardware, monkeypatch, tmp_path):
    client, expert = hardware
    monkeypatch.setenv("XGB_MODEL_DIR", str(tmp_path))
    assert client.post(API + "/telemetry", headers=KEY, json=message("frame", 2)).status_code == 200
    result = client.post(PREDICTIONS + "/run", headers=expert, json={}).json()
    assert not result["available"] and result["points"] == []
    assert "unavailable" in result["reason"]
    (tmp_path / xgb_prediction.META_FILE).write_text("{}")
    (tmp_path / xgb_prediction.MODEL_FILE).write_text("{}")
    xgb_prediction.startup_model.cache_clear()
    result = client.get(PREDICTIONS, headers=expert).json()
    assert not result["available"] and "incompatible" in result["reason"]
    assert result["reason_code"] == "MODEL_UNAVAILABLE" and result["model_available"] is False
