# FAO-56 irrigation decision engine

## Safety and readiness

The API now selects the FAO-56 decision engine instead of the prior crop-moisture-percentage trigger. The engine is deliberately fail-closed: a zone without measured soil properties, calibrated representative probes, root depth, verified irrigation history, runoff/capillary-rise assumptions, and zone hydraulics receives `hold` with `INSUFFICIENT_DATA`. FAO-56 calculations do not authorize a valve command; `executionAllowed` remains false while physical valve control is uncommissioned. A complete configuration can produce an advisory recommendation while its selected crop profile is still marked provisional; the response and audit explicitly flag that uncertainty.

The current deployment therefore does **not** make operational FAO-56 recommendations yet. This is intentional: the supplied field values were reported as not ready/unknown. The backend preserves that uncertainty rather than substituting generic soil ranges, the old sensor percentage trigger, or assumed hardware values.

## Provisional reference profiles

Migration `009-fao56-decision-engine.sql` stores crop coefficients and stage lengths in `fao56_crop_profiles`; these are editable reference data, not hardcoded decision branches:

| Profile | Kc initial/mid/end | Stage lengths (days) | p at ETc = 5 mm/day |
| --- | --- | --- | --- |
| Tomato, arid January | 0.60 / 1.15 / 0.80 | 30 / 40 / 40 / 25 | 0.40 |
| Potato, semi-arid January | 0.50 / 1.15 / 0.75 | 25 / 30 / 30 / 30 | 0.35 |
| Potato, semi-arid November | 0.50 / 1.15 / 0.75 | 25 / 30 / 45 / 30 | 0.35 |

Tomato's late-season Kc of 0.80 is a provisional midpoint within the FAO-56 0.70–0.90 range. The profile rows are marked provisional. `ready` means the calculation had sufficient data to produce an advisory result; it does not mean the profile is locally validated or authorize actuation.

`fao56_soil_hydraulics` records FAO-56 Table 19 reference ranges for loam and sandy loam. FC and WP remain `NULL` until measured field values are entered. A generic `sandy` soil label is intentionally not silently treated as sandy loam.

## Calculation rules

`server/src/services/fao56.ts` implements the reusable backend equations:

- Kc follows the four crop stages, interpolating linearly during development and late season (FAO-56 Eq. 66).
- ETc = Kc × ETo; TAW = 1000 × (FC − WP) × Zr; RAW = p × TAW; Ks follows Eq. 84 and adjusted ETc = Ks × ETc.
- The root-zone balance follows Eq. 85 and is bounded to [0, TAW]. Surplus water beyond field capacity is reported as deep percolation; unmet deficit beyond TAW is surfaced rather than hidden.
- Sensor-derived depletion follows Eq. 87. Only fresh, valid, calibrated, configured representative readings contribute; the configured minimum sample count is enforced and readings are spatially weighted.
- Net depth is `max(0, Dr − Dtarget)` and cannot exceed Dr. Gross depth divides by irrigation efficiency. Water volume uses 1 mm over 1 m² = 1 litre; runtime uses measured L/min. Configured safety caps are checked.

## Water-balance assumptions and data entry

- Rainfall runoff is approximated as a configured fraction of daily precipitation. This is a site-specific simplification, not a universal FAO-56 runoff equation; the fraction requires recorded supporting evidence.
- Capillary rise is a configured daily depth. A zero value also requires evidence that groundwater is below the effective root zone. Unknown values block the assessment.
- Deep percolation is not guessed: the bucket balance reports water in excess of field capacity as deep percolation after subtracting runoff. Water deficits below the wilting-point bound are reported as unmet demand.
- Sensor readings use sensor-specific calibration and configured spatial weights. The weighted volumetric moisture is treated as representative of the active root zone; poor coverage or stale readings fail validation.
- `POST /api/zones/:zoneId/fao56/sensors/:sensorId/readings` accepts gateway-authenticated raw probe values only when the calibrated probe and its gateway/zone assignment exist in PostgreSQL. `POST /api/zones/:zoneId/fao56/irrigation-events` records operator-confirmed net/gross depths, volume, and confirming user. These records are used only as confirmed history, never as assumed future irrigation.
- Crop profiles, measured soil values, zone configuration, and sensor calibration are maintained in the FAO-56 reference/configuration tables in migration 009. The demo in-memory repository intentionally has no configured probes and cannot produce an operational recommendation.

## Weather and forecast policy

The weather service now requests Open-Meteo's daily FAO reference ET (`et0_fao_evapotranspiration`) alongside daily precipitation. Historical ETo/precipitation must come from the Open-Meteo Historical Weather API, whose past values are gridded reanalysis rather than a direct on-farm rain gauge. That source distinction must be retained when historical balance ingestion is connected.

Forecast rain is separate from historical balance. Effective rain requires a configured runoff fraction; forecast deferral additionally requires explicit minimum probability, effective depth, and horizon policy. FAO-56 does not prescribe one universal forecast probability or deferral threshold. With no selected policy, or incomplete probability data, the engine must not defer an otherwise due irrigation. Capillary rise remains unknown unless configured; zero requires evidence that groundwater is below the active root zone. Deep percolation is calculated only for water surplus after the configured runoff input.

## Database configuration and remaining commissioning

Migration 009 adds the crop/soil reference tables, nullable per-zone parameters, calibrated sensor definitions and readings, one balance row per zone, decision audit storage, and confirmed irrigation event storage. Migrations run in filename order at database setup. No zone is seeded with guessed coordinates, soil FC/WP, root depth, area, efficiency, flow, runoff, capillary rise, sensor calibration, or safety limits.

Before the engine can produce a ready recommendation, NileGuard still needs:

1. Lab-measured FC/WP for each zone soil and the actual texture designation (including whether existing `sandy` zones are sandy loam).
2. The selected crop profile/season, field root depth, and validated local Kc profile.
3. Zone coordinates, area, application efficiency, measured flow, and all required depth/volume/runtime caps.
4. Probe identities, linear calibration coefficients, installation depths/weights, representative coverage, and a field-confirmed aggregation policy.
5. Verified irrigation-event reporting, daily observed/reanalysis balance updates, and runoff/capillary-rise inputs.
6. An explicit forecast-deferral policy if forecast rain should postpone an otherwise due event.
7. A commissioned controller with command acknowledgement before any automatic actuation is enabled.

Until that configuration and daily data ingestion are completed, the API audit trail explains why the decision is held and the existing valve state is not changed automatically.
