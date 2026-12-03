CREATE TEMP TABLE daily_et0_farm_rollup ON COMMIT DROP AS
SELECT measured_at, AVG(et0_mm)::NUMERIC(10, 4) AS et0_mm, MAX(fetched_at) AS fetched_at
FROM nileguard.daily_et0
GROUP BY measured_at;

DELETE FROM nileguard.daily_et0;

ALTER TABLE nileguard.daily_et0
  DROP CONSTRAINT IF EXISTS daily_et0_node_id_measured_at_key,
  DROP COLUMN node_id,
  ADD CONSTRAINT daily_et0_location_measured_at_key UNIQUE (location_id, measured_at);

INSERT INTO nileguard.daily_et0 (location_id, measured_at, et0_mm, fetched_at)
SELECT 'farm-default', measured_at, et0_mm, fetched_at
FROM daily_et0_farm_rollup
ON CONFLICT (location_id, measured_at) DO UPDATE SET
  et0_mm = EXCLUDED.et0_mm,
  fetched_at = EXCLUDED.fetched_at;
