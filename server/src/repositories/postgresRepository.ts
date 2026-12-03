import type { Pool } from "pg";
import type {
  Alert,
  EnvironmentalComparison,
  EnvironmentalObservation,
  EnvironmentalParameter,
  EnvironmentalSource,
  Crop,
  Fao56DecisionAudit,
  Fao56SensorReading,
  Fao56SensorReadingInput,
  Fao56WaterBalance,
  ConfirmedIrrigationEvent,
  NileGuardRepository,
  Node,
  Reading,
  ScheduleEntry,
  User,
  ValveControl,
  ValveState,
  Zone,
  ZoneSnapshot,
} from "../domain/types.js";

type Row = Record<string, unknown>;

function date(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  return value instanceof Date ? value.toISOString() : new Date(String(value)).toISOString();
}

function numeric(value: unknown): number {
  return Number(value);
}

function nullableNumeric(value: unknown): number | null {
  return value === null || value === undefined ? null : numeric(value);
}

function mapUser(row: Row): User {
  return {
    id: String(row.id),
    name: String(row.name),
    email: String(row.email),
    phoneNumber: String(row.phone_number),
    passwordHash: String(row.password_hash),
    role: row.role as User["role"],
    createdAt: date(row.created_at) ?? new Date(0).toISOString(),
  };
}

function mapCrop(row: Row): Crop {
  return {
    id: String(row.id),
    name: String(row.name),
    moistureThresholdPercent: numeric(row.moisture_threshold_percent),
    moistureTargetMinPercent: numeric(row.moisture_target_min_percent),
    moistureTargetMaxPercent: numeric(row.moisture_target_max_percent),
    stages: row.stages as string[],
  };
}

function mapZone(row: Row): Zone {
  return {
    id: String(row.id),
    name: String(row.name),
    cropId: String(row.crop_id),
    soilType: String(row.soil_type),
    growthStage: String(row.growth_stage),
    plantingDate: date(row.planting_date)?.slice(0, 10) ?? "",
    nodeId: row.node_id ? String(row.node_id) : null,
    moistureTargetMinPercent: numeric(row.moisture_target_min_percent),
    moistureTargetMaxPercent: numeric(row.moisture_target_max_percent),
  };
}

function mapNode(row: Row): Node {
  return {
    id: String(row.id),
    zoneId: String(row.zone_id),
    gatewayId: String(row.gateway_id),
    lastSeenAt: date(row.last_seen_at),
    batteryMv: numeric(row.battery_mv),
    lastSequence: numeric(row.last_sequence),
    latitude: nullableNumeric(row.latitude),
    longitude: nullableNumeric(row.longitude),
  };
}

function mapReading(row: Row): Reading {
  return {
    id: `${String(row.node_id)}-${String(row.sequence)}`,
    node_id: String(row.node_id),
    zone: String(row.zone_id),
    moisture: nullableNumeric(row.soil_moisture_percent),
    temp: nullableNumeric(row.air_temperature_c),
    shortwave_radiation_w_m2: nullableNumeric(row.shortwave_radiation_w_m2),
    humidity: nullableNumeric(row.relative_humidity_percent),
    battery_mv: numeric(row.battery_mv),
    seq: numeric(row.sequence),
    gateway_id: String(row.gateway_id),
    timestamp: date(row.measured_at) ?? new Date(0).toISOString(),
    received_at: date(row.received_at) ?? new Date(0).toISOString(),
    data_source: row.data_source as Reading["data_source"],
  };
}

function mapValve(row: Row): ValveControl {
  return {
    state: row.state as ValveControl["state"],
    mode: row.mode as ValveControl["mode"],
    updatedAt: date(row.updated_at) ?? new Date(0).toISOString(),
    updatedBy: row.updated_by ? String(row.updated_by) : null,
  };
}

const zoneSelect = `
  SELECT z.id, z.name, z.crop_id, st.id AS soil_type, z.growth_stage, z.planting_date,
         n.id AS node_id, z.moisture_target_min_percent, z.moisture_target_max_percent
  FROM nileguard.zones z
  JOIN nileguard.soil_types st ON st.id = z.soil_type_id
  LEFT JOIN nileguard.nodes n ON n.zone_id = z.id
`;

const readingSelect = `
  SELECT node_id, zone_id, gateway_id, measured_at, received_at,
         soil_moisture_percent, air_temperature_c, shortwave_radiation_w_m2,
         relative_humidity_percent, battery_mv, sequence, data_source
  FROM nileguard.sensor_readings
`;

function mapEnvironmentalObservation(row: Row): EnvironmentalObservation {
  return {
    id: String(row.id),
    zoneId: String(row.zone_id),
    parameter: row.parameter as EnvironmentalParameter,
    value: nullableNumeric(row.value),
    unit: String(row.unit),
    source: row.source as EnvironmentalSource,
    measuredAt: date(row.measured_at) ?? new Date(0).toISOString(),
    receivedAt: date(row.received_at) ?? new Date(0).toISOString(),
    isValid: Boolean(row.is_valid),
    isStale: Boolean(row.is_stale),
    locationId: row.location_id ? String(row.location_id) : null,
  };
}

function mapEnvironmentalComparison(row: Row): EnvironmentalComparison {
  return {
    id: String(row.id),
    zoneId: String(row.zone_id),
    parameter: row.parameter as EnvironmentalParameter,
    hardwareObservationId: row.hardware_observation_id === null ? null : String(row.hardware_observation_id),
    weatherObservationId: row.weather_observation_id === null ? null : String(row.weather_observation_id),
    status: row.status as EnvironmentalComparison["status"],
    difference: nullableNumeric(row.difference),
    tolerance: nullableNumeric(row.tolerance),
    selectedObservationId: row.selected_observation_id === null ? null : String(row.selected_observation_id),
    selectedSource: row.selected_source as EnvironmentalSource | null,
    comparedAt: date(row.compared_at) ?? new Date(0).toISOString(),
  };
}

export class PostgresRepository implements NileGuardRepository {
  constructor(private readonly database: Pool) {}

  async checkConnection(): Promise<void> {
    await this.database.query("SELECT 1");
  }

  async listUsers(): Promise<User[]> {
    const result = await this.database.query("SELECT * FROM nileguard.users ORDER BY created_at, id");
    return result.rows.map(mapUser);
  }

  async getUserById(id: string): Promise<User | undefined> {
    const result = await this.database.query("SELECT * FROM nileguard.users WHERE id = $1", [id]);
    return result.rows[0] ? mapUser(result.rows[0]) : undefined;
  }

  async getUserByEmail(email: string): Promise<User | undefined> {
    const result = await this.database.query("SELECT * FROM nileguard.users WHERE lower(email) = lower($1)", [email]);
    return result.rows[0] ? mapUser(result.rows[0]) : undefined;
  }

  async addUser(user: User): Promise<void> {
    await this.database.query(
      `INSERT INTO nileguard.users (id, name, email, phone_number, password_hash, role, created_at)
       VALUES ($1, $2, $3, $4, $5, $6, $7)`,
      [user.id, user.name, user.email.toLowerCase(), user.phoneNumber, user.passwordHash, user.role, user.createdAt],
    );
  }

  async updateUser(
    id: string,
    changes: Partial<Pick<User, "name" | "email" | "phoneNumber" | "passwordHash" | "role">>,
  ): Promise<User | undefined> {
    const columns: Record<keyof typeof changes, string> = {
      name: "name",
      email: "email",
      phoneNumber: "phone_number",
      passwordHash: "password_hash",
      role: "role",
    };
    const entries = Object.entries(changes).filter((entry) => entry[1] !== undefined);
    if (!entries.length) return this.getUserById(id);
    const values = entries.map(([key, value]) => key === "email" ? String(value).toLowerCase() : value);
    const assignments = entries.map(([key], index) => `${columns[key as keyof typeof changes]} = $${index + 1}`);
    values.push(new Date().toISOString(), id);
    const result = await this.database.query(
      `UPDATE nileguard.users SET ${assignments.join(", ")}, updated_at = $${values.length - 1}
       WHERE id = $${values.length} RETURNING *`,
      values,
    );
    return result.rows[0] ? mapUser(result.rows[0]) : undefined;
  }

  async deleteUser(id: string): Promise<boolean> {
    const result = await this.database.query(
      "DELETE FROM nileguard.users WHERE id = $1",
      [id],
    );
    return (result.rowCount ?? 0) > 0;
  }

  async listCrops(): Promise<Crop[]> {
    const result = await this.database.query("SELECT * FROM nileguard.crops ORDER BY name");
    return result.rows.map(mapCrop);
  }

  async getCrop(id: string): Promise<Crop | undefined> {
    const result = await this.database.query("SELECT * FROM nileguard.crops WHERE id = $1", [id]);
    return result.rows[0] ? mapCrop(result.rows[0]) : undefined;
  }

  async listZones(): Promise<Zone[]> {
    const result = await this.database.query(`${zoneSelect} ORDER BY z.name`);
    return result.rows.map(mapZone);
  }

  async getZone(id: string): Promise<Zone | undefined> {
    const result = await this.database.query(`${zoneSelect} WHERE z.id = $1`, [id]);
    return result.rows[0] ? mapZone(result.rows[0]) : undefined;
  }

  async addZone(zone: Zone): Promise<void> {
    await this.database.query(
      `INSERT INTO nileguard.zones (
         id, name, crop_id, soil_type_id, growth_stage, planting_date,
         moisture_target_min_percent, moisture_target_max_percent
       ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
      [zone.id, zone.name, zone.cropId, zone.soilType, zone.growthStage, zone.plantingDate,
        zone.moistureTargetMinPercent, zone.moistureTargetMaxPercent],
    );
    await this.database.query(
      "INSERT INTO nileguard.valve_controls (zone_id, state, mode) VALUES ($1, 'off', 'automatic')",
      [zone.id],
    );
  }

  async updateZone(id: string, changes: Partial<Omit<Zone, "id">>): Promise<Zone | undefined> {
    const mapping: Record<string, string> = {
      name: "name",
      cropId: "crop_id",
      soilType: "soil_type_id",
      growthStage: "growth_stage",
      plantingDate: "planting_date",
      moistureTargetMinPercent: "moisture_target_min_percent",
      moistureTargetMaxPercent: "moisture_target_max_percent",
    };
    const entries = Object.entries(changes).filter(([key, value]) => key !== "nodeId" && value !== undefined);
    if (entries.length) {
      const values = entries.map(([, value]) => value);
      values.push(id);
      const assignments = entries.map(([key], index) => `${mapping[key]} = $${index + 1}`);
      const updated = await this.database.query(
        `UPDATE nileguard.zones SET ${assignments.join(", ")} WHERE id = $${values.length} RETURNING id`,
        values,
      );
      if (!updated.rowCount) return undefined;
    }
    return this.getZone(id);
  }

  async deleteZone(id: string): Promise<boolean> {
    const result = await this.database.query("DELETE FROM nileguard.zones WHERE id = $1", [id]);
    return (result.rowCount ?? 0) > 0;
  }

  async listNodes(): Promise<Node[]> {
    const result = await this.database.query("SELECT * FROM nileguard.nodes ORDER BY id");
    return result.rows.map(mapNode);
  }

  async getNode(id: string): Promise<Node | undefined> {
    const result = await this.database.query("SELECT * FROM nileguard.nodes WHERE id = $1", [id]);
    return result.rows[0] ? mapNode(result.rows[0]) : undefined;
  }

  async addNode(node: Node): Promise<void> {
    const client = await this.database.connect();
    try {
      await client.query("BEGIN");
      await client.query("INSERT INTO nileguard.gateways (id) VALUES ($1) ON CONFLICT (id) DO NOTHING", [node.gatewayId]);
      await client.query(
        `INSERT INTO nileguard.nodes (
           id, zone_id, gateway_id, last_seen_at, battery_mv, last_sequence, latitude, longitude
         ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
        [
          node.id, node.zoneId, node.gatewayId, node.lastSeenAt, node.batteryMv,
          node.lastSequence, node.latitude ?? null, node.longitude ?? null,
        ],
      );
      await client.query("COMMIT");
    } catch (error) {
      await client.query("ROLLBACK");
      throw error;
    } finally {
      client.release();
    }
  }

  async updateNode(id: string, changes: Partial<Omit<Node, "id">>): Promise<Node | undefined> {
    const mapping: Record<string, string> = {
      zoneId: "zone_id",
      gatewayId: "gateway_id",
      lastSeenAt: "last_seen_at",
      batteryMv: "battery_mv",
      lastSequence: "last_sequence",
      latitude: "latitude",
      longitude: "longitude",
    };
    const entries = Object.entries(changes).filter(([, value]) => value !== undefined);
    if (!entries.length) return this.getNode(id);
    const client = await this.database.connect();
    try {
      await client.query("BEGIN");
      if (changes.gatewayId) {
        await client.query("INSERT INTO nileguard.gateways (id) VALUES ($1) ON CONFLICT (id) DO NOTHING", [changes.gatewayId]);
      }
      const values = entries.map(([, value]) => value);
      values.push(id);
      const assignments = entries.map(([key], index) => `${mapping[key]} = $${index + 1}`);
      const result = await client.query(
        `UPDATE nileguard.nodes SET ${assignments.join(", ")} WHERE id = $${values.length} RETURNING *`,
        values,
      );
      await client.query("COMMIT");
      return result.rows[0] ? mapNode(result.rows[0]) : undefined;
    } catch (error) {
      await client.query("ROLLBACK");
      throw error;
    } finally {
      client.release();
    }
  }

  async deleteNode(id: string): Promise<boolean> {
    const result = await this.database.query("DELETE FROM nileguard.nodes WHERE id = $1", [id]);
    return (result.rowCount ?? 0) > 0;
  }

  async getLatestReading(zoneId: string): Promise<Reading | undefined> {
    const result = await this.database.query(
      `${readingSelect} WHERE zone_id = $1 ORDER BY measured_at DESC, id DESC LIMIT 1`,
      [zoneId],
    );
    return result.rows[0] ? mapReading(result.rows[0]) : undefined;
  }

  async listReadings(zoneId: string | undefined, since: Date | undefined, limit: number): Promise<Reading[]> {
    const conditions: string[] = [];
    const values: unknown[] = [];
    if (zoneId) {
      values.push(zoneId);
      conditions.push(`zone_id = $${values.length}`);
    }
    if (since) {
      values.push(since);
      conditions.push(`measured_at >= $${values.length}`);
    }
    values.push(limit);
    const where = conditions.length ? `WHERE ${conditions.join(" AND ")}` : "";
    const result = await this.database.query(
      `${readingSelect} ${where} ORDER BY measured_at DESC, id DESC LIMIT $${values.length}`,
      values,
    );
    return result.rows.map(mapReading).reverse();
  }

  async recordReading(reading: Reading): Promise<void> {
    const client = await this.database.connect();
    try {
      await client.query("BEGIN");
      const nodeResult = await client.query(
        "SELECT last_sequence FROM nileguard.nodes WHERE id = $1 FOR UPDATE",
        [reading.node_id],
      );
      if (!nodeResult.rowCount) throw new Error(`Node '${reading.node_id}' disappeared before telemetry was stored.`);
      if (reading.seq <= numeric(nodeResult.rows[0].last_sequence)) {
        throw new Error("STALE_SEQUENCE");
      }
      await client.query(
        `INSERT INTO nileguard.sensor_readings (
           node_id, zone_id, gateway_id, measured_at, received_at,
           soil_moisture_percent, air_temperature_c, shortwave_radiation_w_m2,
           relative_humidity_percent, battery_mv, sequence, data_source
         ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)`,
        [reading.node_id, reading.zone, reading.gateway_id, reading.timestamp, reading.received_at,
          reading.moisture, reading.temp, reading.shortwave_radiation_w_m2, reading.humidity,
          reading.battery_mv, reading.seq, reading.data_source],
      );
      await client.query(
        "UPDATE nileguard.nodes SET last_sequence = $2, last_seen_at = $3, battery_mv = $4 WHERE id = $1",
        [reading.node_id, reading.seq, reading.received_at, reading.battery_mv],
      );
      await client.query("COMMIT");
    } catch (error) {
      await client.query("ROLLBACK");
      throw error;
    } finally {
      client.release();
    }
  }

  async recordEnvironmentalObservation(
    observation: Omit<EnvironmentalObservation, "id">,
  ): Promise<EnvironmentalObservation> {
    const result = await this.database.query(
      `INSERT INTO nileguard.environmental_observations (
         zone_id, parameter, value, unit, source, measured_at, received_at, is_valid, is_stale, location_id
       ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
       RETURNING *`,
      [observation.zoneId, observation.parameter, observation.value, observation.unit,
        observation.source, observation.measuredAt, observation.receivedAt,
        observation.isValid, observation.isStale, observation.locationId],
    );
    return mapEnvironmentalObservation(result.rows[0]);
  }

  async getLatestEnvironmentalObservation(
    zoneId: string,
    parameter: EnvironmentalParameter,
    source: EnvironmentalSource,
  ): Promise<EnvironmentalObservation | undefined> {
    const result = await this.database.query(
      `SELECT * FROM nileguard.environmental_observations
       WHERE zone_id = $1 AND parameter = $2 AND source = $3
       ORDER BY measured_at DESC, id DESC LIMIT 1`,
      [zoneId, parameter, source],
    );
    return result.rows[0] ? mapEnvironmentalObservation(result.rows[0]) : undefined;
  }

  async listEnvironmentalObservations(zoneId: string, limit = 500): Promise<EnvironmentalObservation[]> {
    const result = await this.database.query(
      `SELECT * FROM nileguard.environmental_observations
       WHERE zone_id = $1 ORDER BY measured_at DESC, id DESC LIMIT $2`,
      [zoneId, limit],
    );
    return result.rows.map(mapEnvironmentalObservation);
  }

  async recordEnvironmentalComparison(
    comparison: Omit<EnvironmentalComparison, "id">,
  ): Promise<EnvironmentalComparison> {
    const result = await this.database.query(
      `INSERT INTO nileguard.environmental_comparisons (
         zone_id, parameter, hardware_observation_id, weather_observation_id, status,
         difference, tolerance, selected_observation_id, selected_source, compared_at
       ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
       RETURNING *`,
      [comparison.zoneId, comparison.parameter, comparison.hardwareObservationId,
        comparison.weatherObservationId, comparison.status, comparison.difference,
        comparison.tolerance, comparison.selectedObservationId, comparison.selectedSource,
        comparison.comparedAt],
    );
    return mapEnvironmentalComparison(result.rows[0]);
  }

  async listEnvironmentalComparisons(zoneId: string, limit = 500): Promise<EnvironmentalComparison[]> {
    const result = await this.database.query(
      `SELECT * FROM nileguard.environmental_comparisons
       WHERE zone_id = $1 ORDER BY compared_at DESC, id DESC LIMIT $2`,
      [zoneId, limit],
    );
    return result.rows.map(mapEnvironmentalComparison);
  }

  async getFao56Configuration(zoneId: string) {
    const result = await this.database.query(
      `SELECT
         profile.id AS profile_id,
         profile.kc_initial, profile.kc_mid, profile.kc_end,
         profile.initial_days, profile.development_days, profile.mid_days, profile.late_days,
         profile.depletion_fraction_at_eto5, profile.provisional,
         config.crop_profile_id, config.latitude, config.longitude, config.root_depth_m,
         config.target_depletion_mm, config.irrigation_efficiency, config.area_m2,
         config.measured_flow_lpm, config.maximum_depth_mm, config.maximum_volume_litres,
         config.maximum_runtime_minutes, config.runoff_fraction, config.runoff_evidence,
         config.capillary_rise_mm_per_day, config.capillary_rise_evidence,
         config.sensor_minimum_count, config.sensor_maximum_age_minutes,
         config.sensor_correction_weight, config.forecast_minimum_probability_percent,
         config.forecast_minimum_effective_rain_mm, config.forecast_maximum_days_ahead,
         config.irrigation_history_verified
       FROM nileguard.zones z
       LEFT JOIN nileguard.fao56_zone_configuration config ON config.zone_id = z.id
       LEFT JOIN nileguard.fao56_crop_profiles profile
         ON profile.id = config.crop_profile_id AND profile.crop_id = z.crop_id
       WHERE z.id = $1`,
      [zoneId],
    );
    if (!result.rows[0]) return { profile: null, soil: null, zone: null };
    const row = result.rows[0] as Row;
    const soilResult = await this.database.query(
      `SELECT field_capacity, wilting_point, source
       FROM nileguard.fao56_soil_hydraulics
       WHERE soil_type_id = (SELECT soil_type_id FROM nileguard.zones WHERE id = $1)`,
      [zoneId],
    );
    const hasProfile = row.profile_id !== null;
    return {
      profile: hasProfile ? {
        id: String(row.profile_id),
        kcInitial: numeric(row.kc_initial),
        kcMid: numeric(row.kc_mid),
        kcEnd: numeric(row.kc_end),
        initialDays: numeric(row.initial_days),
        developmentDays: numeric(row.development_days),
        midDays: numeric(row.mid_days),
        lateDays: numeric(row.late_days),
        depletionFractionAtEto5: numeric(row.depletion_fraction_at_eto5),
        provisional: Boolean(row.provisional),
      } : null,
      soil: soilResult.rows[0] ? {
        fieldCapacity: nullableNumeric(soilResult.rows[0].field_capacity),
        wiltingPoint: nullableNumeric(soilResult.rows[0].wilting_point),
        source: String(soilResult.rows[0].source),
      } : null,
      zone: {
        cropProfileId: row.crop_profile_id === null ? null : String(row.crop_profile_id),
        latitude: nullableNumeric(row.latitude),
        longitude: nullableNumeric(row.longitude),
        rootDepthM: nullableNumeric(row.root_depth_m),
        targetDepletionMm: nullableNumeric(row.target_depletion_mm),
        irrigationEfficiency: nullableNumeric(row.irrigation_efficiency),
        areaM2: nullableNumeric(row.area_m2),
        measuredFlowLpm: nullableNumeric(row.measured_flow_lpm),
        maximumDepthMm: nullableNumeric(row.maximum_depth_mm),
        maximumVolumeLitres: nullableNumeric(row.maximum_volume_litres),
        maximumRuntimeMinutes: nullableNumeric(row.maximum_runtime_minutes),
        runoffFraction: nullableNumeric(row.runoff_fraction),
        runoffEvidence: row.runoff_evidence === null ? null : String(row.runoff_evidence),
        capillaryRiseMmPerDay: nullableNumeric(row.capillary_rise_mm_per_day),
        capillaryRiseEvidence: row.capillary_rise_evidence === null ? null : String(row.capillary_rise_evidence),
        sensorMinimumCount: nullableNumeric(row.sensor_minimum_count),
        sensorMaximumAgeMinutes: nullableNumeric(row.sensor_maximum_age_minutes),
        sensorCorrectionWeight: nullableNumeric(row.sensor_correction_weight),
        forecastMinimumProbabilityPercent: nullableNumeric(row.forecast_minimum_probability_percent),
        forecastMinimumEffectiveRainMm: nullableNumeric(row.forecast_minimum_effective_rain_mm),
        forecastMaximumDaysAhead: nullableNumeric(row.forecast_maximum_days_ahead),
        irrigationHistoryVerified: Boolean(row.irrigation_history_verified),
      },
    };
  }

  async listFao56SensorReadings(zoneId: string, limit = 100): Promise<Fao56SensorReading[]> {
    const result = await this.database.query(
      `SELECT DISTINCT ON (sensor.id)
         sensor.id AS sensor_id, sensor.installation_depth_m, sensor.spatial_weight,
         sensor.calibration_slope, sensor.calibration_intercept, sensor.calibrated_at,
         sensor.representative, reading.raw_value, reading.measured_at, reading.is_valid
       FROM nileguard.fao56_soil_moisture_sensors sensor
       JOIN nileguard.fao56_sensor_readings reading ON reading.sensor_id = sensor.id
       WHERE sensor.zone_id = $1
       ORDER BY sensor.id, reading.measured_at DESC, reading.id DESC
       LIMIT $2`,
      [zoneId, limit],
    );
    return result.rows.map((row: Row) => ({
      sensorId: String(row.sensor_id),
      rawValue: numeric(row.raw_value),
      installationDepthM: numeric(row.installation_depth_m),
      spatialWeight: numeric(row.spatial_weight),
      calibrationSlope: nullableNumeric(row.calibration_slope),
      calibrationIntercept: nullableNumeric(row.calibration_intercept),
      calibrated: row.calibrated_at !== null,
      representative: Boolean(row.representative),
      measuredAt: date(row.measured_at) ?? new Date(0).toISOString(),
      isValid: Boolean(row.is_valid),
    }));
  }

  async recordFao56SensorReading(reading: Fao56SensorReadingInput): Promise<boolean> {
    const result = await this.database.query(
      `INSERT INTO nileguard.fao56_sensor_readings (sensor_id, raw_value, measured_at)
       SELECT sensor.id, $4, $5
       FROM nileguard.fao56_soil_moisture_sensors sensor
       JOIN nileguard.nodes node ON node.zone_id = sensor.zone_id
       WHERE sensor.id = $1 AND sensor.zone_id = $2 AND node.gateway_id = $3
       RETURNING id`,
      [reading.sensorId, reading.zoneId, reading.gatewayId, reading.rawValue, reading.measuredAt],
    );
    return (result.rowCount ?? 0) > 0;
  }

  async getFao56WaterBalance(zoneId: string): Promise<Fao56WaterBalance | undefined> {
    const result = await this.database.query(
      "SELECT * FROM nileguard.fao56_zone_water_balance WHERE zone_id = $1",
      [zoneId],
    );
    const row = result.rows[0] as Row | undefined;
    return row ? {
      zoneId: String(row.zone_id),
      depletionMm: numeric(row.depletion_mm),
      balanceDate: date(row.balance_date)?.slice(0, 10) ?? "",
      initializedFromSensor: Boolean(row.initialized_from_sensor),
    } : undefined;
  }

  async saveFao56WaterBalance(balance: Fao56WaterBalance): Promise<void> {
    await this.database.query(
      `INSERT INTO nileguard.fao56_zone_water_balance
         (zone_id, depletion_mm, balance_date, initialized_from_sensor)
       VALUES ($1, $2, $3, $4)
       ON CONFLICT (zone_id) DO UPDATE SET
         depletion_mm = EXCLUDED.depletion_mm,
         balance_date = EXCLUDED.balance_date,
         initialized_from_sensor = EXCLUDED.initialized_from_sensor,
         updated_at = now()`,
      [balance.zoneId, balance.depletionMm, balance.balanceDate, balance.initializedFromSensor],
    );
  }

  async recordFao56Decision(audit: Fao56DecisionAudit): Promise<void> {
    await this.database.query(
      `INSERT INTO nileguard.fao56_decision_runs (zone_id, evaluated_at, action, reason, inputs_and_results)
       VALUES ($1, $2, $3, $4, $5::jsonb)`,
      [audit.zoneId, audit.evaluatedAt, audit.action, audit.reason, JSON.stringify(audit.inputsAndResults)],
    );
  }

  async recordConfirmedIrrigationEvent(event: ConfirmedIrrigationEvent): Promise<void> {
    await this.database.query(
      `INSERT INTO nileguard.confirmed_irrigation_events (
         id, zone_id, started_at, ended_at, gross_depth_mm, net_depth_mm,
         volume_litres, confirmation_source, confirmed_by
       ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)`,
      [event.id, event.zoneId, event.startedAt, event.endedAt, event.grossDepthMm,
        event.netDepthMm, event.volumeLitres, event.confirmationSource, event.confirmedBy],
    );
  }

  async listConfirmedIrrigationEvents(
    zoneId: string,
    from: string,
    to: string,
  ): Promise<ConfirmedIrrigationEvent[]> {
    const result = await this.database.query(
      `SELECT id, zone_id, started_at, ended_at, gross_depth_mm, net_depth_mm,
              volume_litres, confirmation_source, confirmed_by
       FROM nileguard.confirmed_irrigation_events
       WHERE zone_id = $1 AND started_at >= $2 AND started_at < $3
       ORDER BY started_at`,
      [zoneId, from, to],
    );
    return result.rows.map((row: Row) => ({
      id: String(row.id),
      zoneId: String(row.zone_id),
      startedAt: date(row.started_at) ?? new Date(0).toISOString(),
      endedAt: date(row.ended_at),
      grossDepthMm: numeric(row.gross_depth_mm),
      netDepthMm: numeric(row.net_depth_mm),
      volumeLitres: nullableNumeric(row.volume_litres),
      confirmationSource: String(row.confirmation_source) as ConfirmedIrrigationEvent["confirmationSource"],
      confirmedBy: row.confirmed_by === null ? null : String(row.confirmed_by),
    }));
  }

  async getValve(zoneId: string): Promise<ValveControl | undefined> {
    const result = await this.database.query("SELECT * FROM nileguard.valve_controls WHERE zone_id = $1", [zoneId]);
    return result.rows[0] ? mapValve(result.rows[0]) : undefined;
  }

  async setManualValve(zoneId: string, state: ValveState, userId: string): Promise<ValveControl | undefined> {
    const result = await this.database.query(
      `UPDATE nileguard.valve_controls
       SET state = $2, mode = 'manual', updated_at = now(), updated_by = $3
       WHERE zone_id = $1 RETURNING *`,
      [zoneId, state, userId],
    );
    return result.rows[0] ? mapValve(result.rows[0]) : undefined;
  }

  async clearManualValve(zoneId: string): Promise<ValveControl | undefined> {
    const result = await this.database.query(
      `UPDATE nileguard.valve_controls
       SET mode = 'automatic', updated_at = now(), updated_by = NULL
       WHERE zone_id = $1 RETURNING *`,
      [zoneId],
    );
    return result.rows[0] ? mapValve(result.rows[0]) : undefined;
  }

  async setAutomaticValve(zoneId: string, state: ValveState): Promise<ValveControl | undefined> {
    const result = await this.database.query(
      `UPDATE nileguard.valve_controls
       SET state = $2, updated_at = now(), updated_by = NULL
       WHERE zone_id = $1 AND mode = 'automatic' RETURNING *`,
      [zoneId, state],
    );
    return result.rows[0] ? mapValve(result.rows[0]) : this.getValve(zoneId);
  }

  async listSchedule(): Promise<ScheduleEntry[]> {
    const result = await this.database.query(
      `SELECT s.id, s.zone_id, z.name AS zone_name, s.start_at,
              s.duration_minutes, s.method, s.status
       FROM nileguard.irrigation_schedule s JOIN nileguard.zones z ON z.id = s.zone_id
       ORDER BY s.start_at`,
    );
    return result.rows.map((row: Row) => ({
      id: String(row.id),
      zoneId: String(row.zone_id),
      zoneName: String(row.zone_name),
      startAt: date(row.start_at) ?? new Date(0).toISOString(),
      durationMinutes: numeric(row.duration_minutes),
      method: String(row.method),
      status: row.status as ScheduleEntry["status"],
    }));
  }

  async getZoneSnapshot(zoneId: string): Promise<ZoneSnapshot | undefined> {
    const [zone, cropResult, nodeResult, reading, valve] = await Promise.all([
      this.getZone(zoneId),
      this.database.query(
        `SELECT c.* FROM nileguard.crops c JOIN nileguard.zones z ON z.crop_id = c.id WHERE z.id = $1`,
        [zoneId],
      ),
      this.database.query("SELECT n.* FROM nileguard.nodes n WHERE n.zone_id = $1", [zoneId]),
      this.getLatestReading(zoneId),
      this.getValve(zoneId),
    ]);
    const cropRow = cropResult.rows[0];
    if (!zone || !cropRow || !valve) return undefined;
    return {
      zone,
      crop: mapCrop(cropRow),
      node: nodeResult.rows[0] ? mapNode(nodeResult.rows[0]) : null,
      latestReading: reading ?? null,
      valve,
    };
  }

  async listZoneSnapshots(): Promise<ZoneSnapshot[]> {
    const zones = await this.listZones();
    const snapshots = await Promise.all(zones.map((zone) => this.getZoneSnapshot(zone.id)));
    return snapshots.filter((snapshot): snapshot is ZoneSnapshot => snapshot !== undefined);
  }

  async simulateReading(zoneId: string): Promise<Reading> {
    const snapshot = await this.getZoneSnapshot(zoneId);
    if (!snapshot) throw new Error(`Cannot simulate a reading for unknown zone ${zoneId}.`);
    if (!snapshot.node) throw new Error(`Cannot simulate a reading for zone ${zoneId} without a registered node.`);
    const previous = snapshot.latestReading;
    const sequence = snapshot.node.lastSequence + 1;
    const timestamp = new Date().toISOString();
    const daylight = Math.max(0, Math.sin(((new Date().getHours() - 6) / 12) * Math.PI));
    const reading: Reading = {
      id: `${snapshot.node.id}-${sequence}`,
      node_id: snapshot.node.id,
      zone: zoneId,
      moisture: Math.max(12, Math.min(75, (previous?.moisture ?? 40) + (sequence % 2 ? -1 : 1))),
      temp: Number(((previous?.temp ?? 20) + (sequence % 2 ? -0.2 : 0.2)).toFixed(1)),
      shortwave_radiation_w_m2: Number((daylight * 750).toFixed(1)),
      humidity: Math.max(35, Math.min(90, (previous?.humidity ?? 65) + (sequence % 2 ? 1 : -1))),
      battery_mv: snapshot.node.batteryMv,
      seq: sequence,
      gateway_id: snapshot.node.gatewayId,
      timestamp,
      received_at: timestamp,
      data_source: "synthetic",
    };
    return reading;
  }
}

export async function buildAlerts(repository: NileGuardRepository): Promise<Alert[]> {
  const snapshots = await repository.listZoneSnapshots();
  const now = new Date();
  const alerts: Alert[] = [];
  for (const snapshot of snapshots) {
    const reading = snapshot.latestReading;
    if (!snapshot.node?.lastSeenAt || now.getTime() - Date.parse(snapshot.node.lastSeenAt) > 5 * 60_000
      || !reading || now.getTime() - Date.parse(reading.timestamp) > 5 * 60_000) {
      alerts.push({
        id: `offline-${snapshot.zone.id}`,
        type: "sensor_offline",
        zoneId: snapshot.zone.id,
        zoneName: snapshot.zone.name,
        severity: "warning",
        title: `${snapshot.zone.name} has no recent sensor data`,
        reason: !snapshot.node
          ? "No field node is registered to this zone, so irrigation decisions are on hold."
          : "The node is offline or the last sensor measurement is more than five minutes old, so irrigation decisions are on hold.",
        createdAt: snapshot.node?.lastSeenAt ?? now.toISOString(),
        acknowledged: false,
      });
      continue;
    }
    if (reading.moisture !== null && reading.moisture < snapshot.crop.moistureThresholdPercent) {
      alerts.push({
        id: `moisture-${snapshot.zone.id}`,
        type: "low_moisture",
        zoneId: snapshot.zone.id,
        zoneName: snapshot.zone.name,
        severity: "critical",
        title: `${snapshot.zone.name} soil moisture is low`,
        reason: `${snapshot.crop.name} soil moisture is ${reading.moisture}%, below its ${snapshot.crop.moistureThresholdPercent}% interim threshold.`,
        createdAt: reading.timestamp,
        acknowledged: false,
      });
    }
    if (snapshot.valve.mode === "manual") {
      alerts.push({
        id: `manual-${snapshot.zone.id}`,
        type: "irrigation_manual",
        zoneId: snapshot.zone.id,
        zoneName: snapshot.zone.name,
        severity: "info",
        title: `${snapshot.zone.name} is under manual irrigation control`,
        reason: `The valve is manually set to ${snapshot.valve.state}; automatic recommendations will not change it.`,
        createdAt: snapshot.valve.updatedAt,
        acknowledged: false,
      });
    }
  }
  return alerts.sort((left, right) => right.createdAt.localeCompare(left.createdAt));
}
