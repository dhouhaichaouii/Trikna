export type Risk = 'NORMAL' | 'MODERATE' | 'HIGH' | 'CRITICAL' | 'UNKNOWN'
export type CommunicationMode = 'WIFI_DIRECT' | 'LORA_RELAY'
export type CommunicationState = CommunicationMode | 'DISCONNECTED' | 'UNKNOWN'
export type Reading = {
  timestamp: string; message_id: string; received_at: string; water_level_cm: number | null; flow_rate_l_min: number | null;
  rise_rate_cm_per_min: number | null; rainfall_mm: number | null; sensor_valid: boolean; battery_percent: number | null;
  battery_voltage_v: number | null; power_source: string; mains_available: boolean | null; lora_connected: boolean | null;
  rssi_dbm: number | null; snr_db: number | null; local_alert_state: string; firmware_version: string;
  communication_mode?: CommunicationMode | null;
  fault_code: string | null; observed_risk: Risk; source: string
  distance_cm?: number | null; red_led_active?: boolean | null; gateway_received_at?: string | null
}
export type Settings = { warning: number; critical: number; stale_seconds: number; sampling_seconds: number; reference_distance_cm?: number | null }
export type Alert = { id: number; timestamp: string; station_id: string; type: string; severity: Risk; description: string; active: boolean; acknowledged_by: string | null; resolved_at: string | null }
export type RecordItem = { id: number; timestamp: string; type?: string; description?: string }
export type Station = {
  id: string; name: string; region: string; latitude: number | null; longitude: number | null; source: string; laboratory: boolean;
  hardware_profile?: string; tank_height_cm?: number; ramp_height_cm?: number;
  health: string; risk: Risk; stale: boolean; latest: Reading | null; last_update: string | null; active_alerts: number; authority_road_status: string | null;
  communication_state?: CommunicationState;
  settings: Settings; alerts?: Alert[]; warnings?: string[]; events?: RecordItem[]; maintenance?: RecordItem[]
}
export type Overview = { station: Station | null; stations: Station[]; station_count: number; healthy: number; health_percent: number | null;
  active_alerts: number; critical_alerts: number; unacknowledged: number; rainfall_mm: number | null; recent_alerts: Alert[] }
export type History = { items: Reading[]; total: number }
export type Prediction = {
  source: string; model_name: string; model_version: string; generated_at: string; available: boolean; reason: string | null;
  data_quality: string; lead_time_seconds: number | null; points: { target_timestamp: string; horizon: number; unit: string; water_level_cm: number; threshold: string | null }[]
  probability_points?: { target_timestamp: string; horizon: number; unit: string; crossing_probability: number; event_threshold_cm: number }[]
  weather_assumptions?: { source: 'FIXED_DEMO_ASSUMPTION'; unit: 'mm/h'; features: Record<string,number> } | null
}
export type Report = { count: number; invalid: number; availability: number | null; maximum_cm: number | null;
  communication_interruptions: number; maintenance: RecordItem[]; alerts: Alert[]; levels: Reading[]; source: string }
export type CitizenReport = { id: number; timestamp: string; category: string; location: string; description: string; status: string; has_photo: boolean; source: string }
export type DemoRoute = { name: string; geometry: [number, number][]; crossings: Station[]; risk: Risk; last_update: string | null; available: boolean; distance_m?: number; duration_seconds?: number }
export type Simulation = { status: string; scenario: string; speed: number; virtual: Partial<{ water_level_cm: number; flow_rate_l_min: number; battery_percent: number;
  led: string; buzzer: boolean; sensor_valid: boolean; lora_connected: boolean; mains_available: boolean; buffered: number; timestamp: string }> }
