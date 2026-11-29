ALTER TABLE nileguard.nodes
  ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION,
  ADD CONSTRAINT nodes_latitude_range_check
    CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90),
  ADD CONSTRAINT nodes_longitude_range_check
    CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180),
  ADD CONSTRAINT nodes_weather_coordinates_pair_check
    CHECK ((latitude IS NULL) = (longitude IS NULL));

CREATE TABLE IF NOT EXISTS nileguard.daily_et0 (
  id BIGSERIAL PRIMARY KEY,
  node_id TEXT NOT NULL REFERENCES nileguard.nodes(id) ON DELETE CASCADE,
  location_id TEXT NOT NULL,
  measured_at TIMESTAMPTZ NOT NULL,
  et0_mm NUMERIC(10, 4) NOT NULL CHECK (et0_mm >= 0),
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (node_id, measured_at)
);

CREATE INDEX IF NOT EXISTS daily_et0_location_time_idx
  ON nileguard.daily_et0 (location_id, measured_at DESC);
