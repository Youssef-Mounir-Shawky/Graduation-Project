CREATE TABLE IF NOT EXISTS nileguard.fao56_crop_profiles (
  id TEXT PRIMARY KEY,
  crop_id TEXT NOT NULL REFERENCES nileguard.crops(id) ON UPDATE CASCADE ON DELETE RESTRICT,
  kc_initial NUMERIC(5, 3) NOT NULL CHECK (kc_initial >= 0),
  kc_mid NUMERIC(5, 3) NOT NULL CHECK (kc_mid >= 0),
  kc_end NUMERIC(5, 3) NOT NULL CHECK (kc_end >= 0),
  initial_days INTEGER NOT NULL CHECK (initial_days > 0),
  development_days INTEGER NOT NULL CHECK (development_days > 0),
  mid_days INTEGER NOT NULL CHECK (mid_days > 0),
  late_days INTEGER NOT NULL CHECK (late_days > 0),
  depletion_fraction_at_eto5 NUMERIC(4, 3) NOT NULL CHECK (depletion_fraction_at_eto5 BETWEEN 0 AND 1),
  provisional BOOLEAN NOT NULL DEFAULT true,
  source TEXT NOT NULL,
  UNIQUE (crop_id, id)
);

INSERT INTO nileguard.fao56_crop_profiles (
  id, crop_id, kc_initial, kc_mid, kc_end, initial_days, development_days,
  mid_days, late_days, depletion_fraction_at_eto5, provisional, source
) VALUES
  ('tomato-arid-jan', 'tomato', 0.600, 1.150, 0.800, 30, 40, 40, 25, 0.400, true, 'FAO-56 Tables 11, 12; provisional guide profile'),
  ('potato-semiarid-jan', 'potato', 0.500, 1.150, 0.750, 25, 30, 30, 30, 0.350, true, 'FAO-56 Tables 11, 12; provisional guide profile'),
  ('potato-semiarid-nov', 'potato', 0.500, 1.150, 0.750, 25, 30, 45, 30, 0.350, true, 'FAO-56 Tables 11, 12; provisional guide profile')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS nileguard.fao56_soil_hydraulics (
  soil_type_id TEXT PRIMARY KEY,
  field_capacity NUMERIC(6, 4),
  wilting_point NUMERIC(6, 4),
  field_capacity_min NUMERIC(6, 4) NOT NULL,
  field_capacity_max NUMERIC(6, 4) NOT NULL,
  wilting_point_min NUMERIC(6, 4) NOT NULL,
  wilting_point_max NUMERIC(6, 4) NOT NULL,
  source TEXT NOT NULL,
  configured_at TIMESTAMPTZ,
  CHECK (
    (field_capacity IS NULL AND wilting_point IS NULL AND configured_at IS NULL)
    OR (
      field_capacity IS NOT NULL
      AND wilting_point IS NOT NULL
      AND configured_at IS NOT NULL
      AND field_capacity > wilting_point
      AND wilting_point >= 0
      AND field_capacity <= 1
    )
  ),
  CHECK (field_capacity_min < field_capacity_max),
  CHECK (wilting_point_min < wilting_point_max)
);

INSERT INTO nileguard.fao56_soil_hydraulics (
  soil_type_id, field_capacity, wilting_point, field_capacity_min,
  field_capacity_max, wilting_point_min, wilting_point_max, source
) VALUES
  ('loam', NULL, NULL, 0.2000, 0.3000, 0.0700, 0.1700, 'FAO-56 Table 19 range; not a site measurement'),
  ('sandy_loam', NULL, NULL, 0.1800, 0.2800, 0.0600, 0.1600, 'FAO-56 Table 19 range; not a site measurement')
ON CONFLICT (soil_type_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS nileguard.fao56_zone_configuration (
  zone_id TEXT PRIMARY KEY REFERENCES nileguard.zones(id) ON DELETE CASCADE,
  crop_profile_id TEXT REFERENCES nileguard.fao56_crop_profiles(id) ON DELETE RESTRICT,
  latitude NUMERIC(9, 6),
  longitude NUMERIC(9, 6),
  root_depth_m NUMERIC(6, 3),
  target_depletion_mm NUMERIC(8, 2),
  irrigation_efficiency NUMERIC(5, 4),
  area_m2 NUMERIC(12, 2),
  measured_flow_lpm NUMERIC(10, 3),
  maximum_depth_mm NUMERIC(8, 2),
  maximum_volume_litres NUMERIC(12, 2),
  maximum_runtime_minutes NUMERIC(10, 2),
  runoff_fraction NUMERIC(5, 4),
  runoff_evidence TEXT,
  capillary_rise_mm_per_day NUMERIC(8, 3),
  capillary_rise_evidence TEXT,
  sensor_minimum_count INTEGER,
  sensor_maximum_age_minutes INTEGER,
  sensor_correction_weight NUMERIC(4, 3),
  forecast_minimum_probability_percent NUMERIC(5, 2),
  forecast_minimum_effective_rain_mm NUMERIC(8, 2),
  forecast_maximum_days_ahead INTEGER,
  irrigation_history_verified BOOLEAN NOT NULL DEFAULT false,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90),
  CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180),
  CHECK (root_depth_m IS NULL OR root_depth_m > 0),
  CHECK (target_depletion_mm IS NULL OR target_depletion_mm >= 0),
  CHECK (irrigation_efficiency IS NULL OR irrigation_efficiency BETWEEN 0.01 AND 1),
  CHECK (area_m2 IS NULL OR area_m2 > 0),
  CHECK (measured_flow_lpm IS NULL OR measured_flow_lpm > 0),
  CHECK (maximum_depth_mm IS NULL OR maximum_depth_mm > 0),
  CHECK (maximum_volume_litres IS NULL OR maximum_volume_litres > 0),
  CHECK (maximum_runtime_minutes IS NULL OR maximum_runtime_minutes > 0),
  CHECK (runoff_fraction IS NULL OR runoff_fraction BETWEEN 0 AND 1),
  CHECK (
    runoff_fraction IS NULL
    OR length(trim(COALESCE(runoff_evidence, ''))) > 0
  ),
  CHECK (capillary_rise_mm_per_day IS NULL OR capillary_rise_mm_per_day >= 0),
  CHECK (
    capillary_rise_mm_per_day IS NULL
    OR length(trim(COALESCE(capillary_rise_evidence, ''))) > 0
  ),
  CHECK (sensor_minimum_count IS NULL OR sensor_minimum_count > 0),
  CHECK (sensor_maximum_age_minutes IS NULL OR sensor_maximum_age_minutes > 0),
  CHECK (sensor_correction_weight IS NULL OR sensor_correction_weight BETWEEN 0 AND 1),
  CHECK (forecast_minimum_probability_percent IS NULL OR forecast_minimum_probability_percent BETWEEN 0 AND 100),
  CHECK (forecast_minimum_effective_rain_mm IS NULL OR forecast_minimum_effective_rain_mm >= 0),
  CHECK (forecast_maximum_days_ahead IS NULL OR forecast_maximum_days_ahead > 0)
);

CREATE TABLE IF NOT EXISTS nileguard.fao56_soil_moisture_sensors (
  id TEXT PRIMARY KEY,
  zone_id TEXT NOT NULL REFERENCES nileguard.zones(id) ON DELETE CASCADE,
  installation_depth_m NUMERIC(6, 3) NOT NULL CHECK (installation_depth_m > 0),
  spatial_weight NUMERIC(8, 4) NOT NULL DEFAULT 1 CHECK (spatial_weight > 0),
  calibration_slope NUMERIC(12, 8),
  calibration_intercept NUMERIC(12, 8),
  raw_unit TEXT NOT NULL,
  calibrated_at TIMESTAMPTZ,
  representative BOOLEAN NOT NULL DEFAULT false,
  UNIQUE (zone_id, id),
  CHECK (
    (calibration_slope IS NULL AND calibration_intercept IS NULL AND calibrated_at IS NULL)
    OR (
      calibration_slope IS NOT NULL
      AND calibration_intercept IS NOT NULL
      AND calibrated_at IS NOT NULL
    )
  )
);

CREATE TABLE IF NOT EXISTS nileguard.fao56_sensor_readings (
  id BIGSERIAL PRIMARY KEY,
  sensor_id TEXT NOT NULL REFERENCES nileguard.fao56_soil_moisture_sensors(id) ON DELETE CASCADE,
  raw_value NUMERIC(12, 6) NOT NULL,
  measured_at TIMESTAMPTZ NOT NULL,
  received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  is_valid BOOLEAN NOT NULL DEFAULT true
);
CREATE INDEX IF NOT EXISTS fao56_sensor_readings_sensor_time_idx
  ON nileguard.fao56_sensor_readings (sensor_id, measured_at DESC);

CREATE TABLE IF NOT EXISTS nileguard.fao56_zone_water_balance (
  zone_id TEXT PRIMARY KEY REFERENCES nileguard.zones(id) ON DELETE CASCADE,
  depletion_mm NUMERIC(8, 3) NOT NULL CHECK (depletion_mm >= 0),
  balance_date DATE NOT NULL,
  initialized_from_sensor BOOLEAN NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS nileguard.fao56_decision_runs (
  id BIGSERIAL PRIMARY KEY,
  zone_id TEXT NOT NULL REFERENCES nileguard.zones(id) ON DELETE CASCADE,
  evaluated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  action TEXT NOT NULL CHECK (action IN ('irrigate', 'do_not_irrigate', 'hold')),
  reason TEXT NOT NULL,
  inputs_and_results JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS fao56_decision_runs_zone_time_idx
  ON nileguard.fao56_decision_runs (zone_id, evaluated_at DESC);

CREATE TABLE IF NOT EXISTS nileguard.confirmed_irrigation_events (
  id TEXT PRIMARY KEY,
  zone_id TEXT NOT NULL REFERENCES nileguard.zones(id) ON DELETE CASCADE,
  started_at TIMESTAMPTZ NOT NULL,
  ended_at TIMESTAMPTZ,
  gross_depth_mm NUMERIC(8, 3) NOT NULL CHECK (gross_depth_mm >= 0),
  net_depth_mm NUMERIC(8, 3) NOT NULL CHECK (net_depth_mm >= 0),
  volume_litres NUMERIC(12, 2),
  confirmation_source TEXT NOT NULL CHECK (confirmation_source IN ('operator', 'controller')),
  confirmed_by TEXT,
  recorded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (ended_at IS NULL OR ended_at >= started_at),
  CHECK (net_depth_mm <= gross_depth_mm)
);
CREATE INDEX IF NOT EXISTS confirmed_irrigation_events_zone_time_idx
  ON nileguard.confirmed_irrigation_events (zone_id, started_at DESC);
