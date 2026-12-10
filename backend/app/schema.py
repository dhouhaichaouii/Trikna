from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

StationId = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{2,39}$")]
CommunicationMode = Literal["WIFI_DIRECT", "LORA_RELAY"]


class Telemetry(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schema_version: Literal["1.0"] = "1.0"
    message_id: str = Field(min_length=1, max_length=128)
    station_id: StationId
    timestamp: AwareDatetime
    water_level_cm: float | None = Field(None, ge=0, le=3000)
    distance_cm: float | None = Field(None, gt=0, le=3000)
    red_led_active: bool | None = None
    gateway_received_at: AwareDatetime | None = None
    radio_received_at: AwareDatetime | None = None
    timestamp_origin: Literal["DEVICE_UTC", "RECEIVER_ESTIMATED"] | None = None
    boot_id: str | None = Field(None, max_length=32)
    sequence: int | None = Field(None, ge=0, le=4294967295)
    device_uptime_ms: int | None = Field(None, ge=0)
    flow_rate_l_min: float | None = Field(None, ge=0, le=1e7)
    rise_rate_cm_per_min: float | None = Field(None, ge=-3000, le=3000)
    rainfall_mm: float | None = Field(None, ge=0, le=2000)
    sensor_valid: bool
    battery_percent: float | None = Field(None, ge=0, le=100)
    battery_voltage_v: float | None = Field(None, ge=0, le=100)
    mains_available: bool | None = None
    power_source: Literal["EXTERNAL", "BATTERY", "UNKNOWN"] = "UNKNOWN"
    lora_connected: bool | None = None
    communication_mode: CommunicationMode | None = None
    rssi_dbm: float | None = Field(None, ge=-160, le=0)
    snr_db: float | None = Field(None, ge=-40, le=40)
    local_alert_active: bool = False
    local_alert_state: Literal["NORMAL", "WARNING", "CRITICAL", "FAULT", "UNKNOWN"] = "UNKNOWN"
    fault_code: str | None = Field(None, max_length=60)
    rule_version: str = Field("demo-v1", max_length=60)
    firmware_version: str = Field(..., min_length=1, max_length=60)
    source: Literal["SIMULATED", "HARDWARE"]

    @model_validator(mode="after")
    def validate_measurement(self):
        if self.timestamp > datetime.now(UTC) + timedelta(seconds=30):
            raise ValueError("Measurement timestamp is ahead of server time")
        if self.sensor_valid and self.water_level_cm is None:
            raise ValueError("A valid water sensor requires a water level")
        if self.radio_received_at and self.radio_received_at < self.timestamp:
            raise ValueError("Radio reception precedes measurement")
        return self


class StationSettings(BaseModel):
    warning: float = Field(10, gt=0, le=3000)
    critical: float = Field(20, gt=0, le=3000)
    stale_seconds: int = Field(45, ge=5, le=86400)
    sampling_seconds: float = Field(2, ge=.25, le=3600)
    reference_distance_cm: float | None = Field(None, gt=0, le=3000)

    @model_validator(mode="after")
    def thresholds(self):
        if self.warning >= self.critical:
            raise ValueError("Warning must be lower than critical")
        return self


class ForecastRequest(BaseModel):
    mode: Literal["MOCK", "BASELINE", "REAL_MODEL"] | None = None
    baseline: Literal["trend", "persistence"] = "trend"
    horizons: list[int] | None = Field(None, min_length=1, max_length=24)
    unit: Literal["seconds", "minutes", "hours"] | None = None


class RouteRequest(BaseModel):
    departure: str = Field(min_length=2, max_length=80)
    destination: str = Field(min_length=2, max_length=80)
    departure_time: AwareDatetime
    transport: Literal["car", "motorcycle", "bicycle", "walking", "public transport"]


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class ReportStatus(BaseModel):
    status: Literal["pending", "verified", "rejected"]
