export type Risk = 'NORMAL' | 'MODERATE' | 'HIGH' | 'CRITICAL' | 'UNKNOWN'
export type CommunicationMode = 'WIFI_DIRECT' | 'LORA_RELAY'
export type CommunicationState = CommunicationMode | 'DISCONNECTED' | 'UNKNOWN'
export type PublicStation = {
  id: string; name: string; source: 'HARDWARE' | 'SIMULATED'; available: boolean; last_update: string | null;
  latest: { water_level_cm: number | null } | null; risk: Risk;
  predicted_risk_level: Risk; anticipatory_alert_confirmed: boolean;
}
export type Reading = {
  timestamp: string; message_id: string; received_at: string; water_level_cm: number | null; flow_rate_l_min: number | null;
  water_level_filled_cm?: number | null; water_level_filtered_cm?: number | null;
  is_imputed?: boolean; filter_reset?: boolean;
  rise_rate_cm_per_min: number | null; rainfall_mm: number | null; sensor_valid: boolean; battery_percent: number | null;
  battery_voltage_v: number | null; power_source: string; mains_available: boolean | null; lora_connected: boolean | null;
  rssi_dbm: number | null; snr_db: number | null; local_alert_state: string; firmware_version: string;
  communication_mode?: CommunicationMode | null;
  lora_module_detected?: boolean | null;
  local_alert_active?: boolean | null; gap_before?: boolean;
  fault_code: string | null; observed_risk: Risk; source: string
  distance_cm?: number | null; red_led_active?: boolean | null; gateway_received_at?: string | null
}
export type Settings = { warning: number; critical: number; stale_seconds: number; sampling_seconds: number; reference_distance_cm?: number | null }
export type Alert = { id: number; timestamp: string; station_id: string; type: string; severity: Risk; description: string; active: boolean; acknowledged_by: string | null; resolved_at: string | null; predicted_risk_level?: Risk }
export type RecordItem = { id: number; timestamp: string; type?: string; description?: string }
export type Station = {
  id: string; name: string; region: string; latitude: number | null; longitude: number | null; source: string; laboratory: boolean;
  hardware_profile?: string; tank_height_cm?: number; max_water_level_cm?: number; ramp_height_cm?: number;
  health: string; risk: Risk; stale: boolean; latest: Reading | null; last_update: string | null; active_alerts: number; authority_road_status: string | null;
  communication_state?: CommunicationState;
  public_demo?: boolean; classifier_enabled?: boolean;
  lora_module_detected?: boolean | null;
  settings: Settings; alerts?: Alert[]; warnings?: string[]; events?: RecordItem[]; maintenance?: RecordItem[]
}
export type Overview = { station: Station | null; stations: Station[]; station_count: number; healthy: number; health_percent: number | null;
  active_alerts: number; critical_alerts: number; unacknowledged: number; rainfall_mm: number | null; recent_alerts: Alert[] }
export type History = { items: Reading[]; total: number }
export type Prediction = {
  source: string; model_name: string; model_version: string | null; generated_at: string; available: boolean; reason: string | null;
  data_quality: string; lead_time_seconds: number | null; points: { target_timestamp: string; horizon: number; unit: string; water_level_cm: number; threshold: string | null }[]
  probability_points?: { target_timestamp: string; horizon: number; unit: string; crossing_probability: number; event_threshold_cm: number }[]
  weather_assumptions?: { source: 'FIXED_DEMO_ASSUMPTION'; unit: 'mm/h'; features: Record<string,number> } | null
}
export type PredictionReason = 'DISCONNECTED' | 'SENSOR_FAULT' | 'COLLECTING' | 'CRITICAL_REACHED' | 'MODEL_UNAVAILABLE' | 'PREDICTION_UNAVAILABLE'
export type ClassifierPrediction = Prediction & {
  water_level_filtered_cm?: number | null;
  model_available: boolean; reason_code: PredictionReason | null; checked_at: string;
  event_threshold_cm: number | null; classification_threshold: number | null; horizon_seconds: number | null;
  input_timestamp: string | null; score: number | null;
  confirmation_count: number; confirmation_required: number | null; anticipatory_alert_confirmed: boolean;
  predicted_risk_level: Risk;
  actuator_command: {
    command_id: string; station_id: string; predicted_risk_level: Risk; predicted_alert_active: boolean;
    red_led_requested: boolean; buzzer_requested: boolean; issued_at: string; expires_at: string; validity_ms: number;
    input_timestamp: string; boot_id: string | null;
  } | null;
}
export type ScoreHistory = { items: {
  id: number; generated_at: string; input_timestamp: string; score: number; classification_threshold: number; predicted_risk_level: Risk;
}[] }
export type Report = { count: number; invalid: number; availability: number | null; maximum_cm: number | null;
  maximum_filtered_cm?: number | null;
  maximum_rise_rate_cm_per_min?: number | null;
  communication_interruptions: number; maintenance: RecordItem[]; alerts: Alert[]; levels: Reading[]; source: string }
export type CitizenReport = { id: number; timestamp: string; category: string; location: string; description: string; status: string; has_photo: boolean; source: string }
export type Simulation = { status: string; scenario: string; speed: number; virtual: Partial<{ water_level_cm: number; flow_rate_l_min: number; battery_percent: number;
  led: string; buzzer: boolean; sensor_valid: boolean; lora_connected: boolean; mains_available: boolean; buffered: number; timestamp: string }> }
