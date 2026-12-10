from datetime import UTC, datetime, timedelta
import threading

import httpx
import pytest

from gateway import main
from gateway.config import Settings
from gateway.main import Frame


def test_receiver_time_and_optional_fields():
    captured = datetime.now(UTC)
    radio = captured-timedelta(seconds=6)
    sample = Frame(station_id="TRIKNA-LAB",boot_id="0123456789abcdef",sequence=4,device_uptime_ms=1000,
                   age_ms=80,radio_received_ms=int(radio.timestamp()*1000),sensor_valid=True,
                   distance_cm=19,water_level_cm=3,red_led_active=False,local_alert_state="NORMAL",firmware_version="test")
    record = sample.telemetry("TRIKNA-LAB",captured)
    assert record.timestamp < record.radio_received_at < record.gateway_received_at
    assert record.radio_received_at-record.timestamp == timedelta(milliseconds=80)
    assert record.message_id == "0123456789abcdef-4"
    assert record.flow_rate_l_min is None and record.battery_percent is None
    with pytest.raises(ValueError):
        sample.telemetry("OTHER",captured)
    with pytest.raises(ValueError):
        sample.model_copy(update={"distance_cm":None}).telemetry("TRIKNA-LAB",captured)


def test_outbox_retries_original_record_after_api_failure(tmp_path, monkeypatch):
    database = tmp_path/"queue.db"
    settings = Settings("COM-test",115200,"http://local.test/api/v1","fixture-key","TRIKNA-LAB",database)
    payload = '{"message_id":"same-after-retry","timestamp":"2026-01-01T01:00:00Z"}'
    with main.open_queue(database) as db:
        db.execute("INSERT INTO outbox (id,payload) VALUES (?,?)",("fixture",payload))
    attempts = []
    stop = threading.Event()

    def respond(request):
        attempts.append(request.content.decode())
        assert request.headers["X-Device-Key"] == "fixture-key"
        if len(attempts) == 1:
            return httpx.Response(503)
        stop.set()
        return httpx.Response(200,json={"duplicate":True})

    client = httpx.Client
    monkeypatch.setattr(main.httpx,"Client",lambda **kw:client(transport=httpx.MockTransport(respond),**kw))
    monkeypatch.setattr(stop,"wait",lambda seconds:stop.is_set())
    main.deliver(settings,stop)
    assert attempts == [payload,payload]
    with main.open_queue(database) as db:
        assert db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0
