export type UserRole = "admin" | "operator";
export type ValveState = "on" | "off";
export type OperatingMode = "automatic" | "manual";
export type RecommendationAction = "irrigate" | "do_not_irrigate" | "hold";
export type AlertType = "low_moisture" | "sensor_offline" | "irrigation_manual";
export type DataSource = "synthetic" | "gateway";
export type EnvironmentalParameter =
  | "soil_moisture"
  | "air_temperature"
  | "relative_humidity"
  | "shortwave_radiation";
export type EnvironmentalSource = "hardware" | "open-meteo" | "synthetic";
export type ComparisonStatus =
  | "CONSISTENT"
  | "CONFLICT"
  | "HARDWARE_MISSING"
  | "WEATHER_MISSING"
  | "STALE_READING"
  | "INVALID_READING";
export type Awaitable<T> = T | Promise<T>;

export interface EnvironmentalObservation {
  id: string;
  zoneId: string;
  parameter: EnvironmentalParameter;
  value: number | null;
  unit: string;
  source: EnvironmentalSource;
  measuredAt: string;
  receivedAt: string;
  isValid: boolean;
  isStale: boolean;
  locationId: string | null;
}

export interface EnvironmentalComparison {
  id: string;
  zoneId: string;
  parameter: EnvironmentalParameter;
  hardwareObservationId: string | null;
  weatherObservationId: string | null;
  status: ComparisonStatus;
  difference: number | null;
  tolerance: number | null;
  selectedObservationId: string | null;
  selectedSource: EnvironmentalSource | null;
  comparedAt: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
  phoneNumber: string;
  passwordHash: string;
  role: UserRole;
  createdAt: string;
}

export interface Crop {
  id: string;
  name: string;
  moistureThresholdPercent: number;
  moistureTargetMinPercent: number;
  moistureTargetMaxPercent: number;
  stages: readonly string[];
}

export interface Zone {
  id: string;
  name: string;
  cropId: string;
  soilType: string;
  growthStage: string;
  plantingDate: string;
  nodeId: string | null;
  moistureTargetMinPercent: number;
  moistureTargetMaxPercent: number;
}

export interface Node {
  id: string;
  zoneId: string;
  gatewayId: string;
  lastSeenAt: string | null;
  batteryMv: number;
  lastSequence: number;
  latitude?: number | null;
  longitude?: number | null;
}

export interface Reading {
  id: string;
  node_id: string;
  zone: string;
  moisture: number | null;
  temp: number | null;
  shortwave_radiation_w_m2: number | null;
  humidity: number | null;
  battery_mv: number;
  seq: number;
  gateway_id: string;
  timestamp: string;
  received_at: string;
  data_source: DataSource;
}

export interface ValveControl {
  state: ValveState;
  mode: OperatingMode;
  updatedAt: string;
  updatedBy: string | null;
}

export interface ZoneSnapshot {
  zone: Zone;
  crop: Crop;
  node: Node | null;
  latestReading: Reading | null;
  valve: ValveControl;
}

export interface Fao56CropProfile {
  id: string;
  kcInitial: number;
  kcMid: number;
  kcEnd: number;
  initialDays: number;
  developmentDays: number;
  midDays: number;
  lateDays: number;
  depletionFractionAtEto5: number;
  provisional: boolean;
}

export interface Fao56SoilHydraulics {
  fieldCapacity: number | null;
  wiltingPoint: number | null;
  source: string;
}

export interface Fao56ZoneConfiguration {
  cropProfileId: string | null;
  latitude: number | null;
  longitude: number | null;
  rootDepthM: number | null;
  targetDepletionMm: number | null;
  irrigationEfficiency: number | null;
  areaM2: number | null;
  measuredFlowLpm: number | null;
  maximumDepthMm: number | null;
  maximumVolumeLitres: number | null;
  maximumRuntimeMinutes: number | null;
  runoffFraction: number | null;
  runoffEvidence: string | null;
  capillaryRiseMmPerDay: number | null;
  capillaryRiseEvidence: string | null;
  sensorMinimumCount: number | null;
  sensorMaximumAgeMinutes: number | null;
  sensorCorrectionWeight: number | null;
  forecastMinimumProbabilityPercent: number | null;
  forecastMinimumEffectiveRainMm: number | null;
  forecastMaximumDaysAhead: number | null;
  irrigationHistoryVerified: boolean;
}

export interface Fao56SensorReading {
  sensorId: string;
  rawValue: number;
  installationDepthM: number;
  spatialWeight: number;
  calibrationSlope: number | null;
  calibrationIntercept: number | null;
  calibrated: boolean;
  representative: boolean;
  measuredAt: string;
  isValid: boolean;
}

export interface Fao56WaterBalance {
  zoneId: string;
  depletionMm: number;
  balanceDate: string;
  initializedFromSensor: boolean;
}

export interface ConfirmedIrrigationEvent {
  id: string;
  zoneId: string;
  startedAt: string;
  endedAt: string | null;
  grossDepthMm: number;
  netDepthMm: number;
  volumeLitres: number | null;
  confirmationSource: "operator" | "controller";
  confirmedBy: string | null;
}

export interface Fao56SensorReadingInput {
  sensorId: string;
  zoneId: string;
  gatewayId: string;
  rawValue: number;
  measuredAt: string;
}

export interface Fao56DecisionAudit {
  zoneId: string;
  evaluatedAt: string;
  action: RecommendationAction;
  reason: string;
  inputsAndResults: Record<string, unknown>;
}

export interface Fao56Diagnostics {
  readiness: "ready" | "configuration_required" | "insufficient_data" | "sensor_error";
  cropProfileId: string | null;
  cropProfileProvisional: boolean | null;
  growthStage: string;
  daysAfterPlanting: number | null;
  kc: number | null;
  depletionFraction: number | null;
  etoMm: number | null;
  etcMm: number | null;
  adjustedEtcMm: number | null;
  tawMm: number | null;
  rawMm: number | null;
  modeledDepletionMm: number | null;
  currentDepletionMm: number | null;
  sensorDepletionMm: number | null;
  sensorModelDiscrepancyMm: number | null;
  ks: number | null;
  sensorAssessment: Record<string, unknown>;
  forecastAssessment: Record<string, unknown>;
  irrigationAmount: Record<string, unknown> | null;
  uncertainty: string[];
}

export interface Recommendation {
  zoneId: string;
  action: RecommendationAction;
  status: "READY" | "INSUFFICIENT_DATA" | "SENSOR_ERROR";
  recommendedValveState: ValveState | null;
  effectiveValveState: ValveState;
  mode: OperatingMode;
  reason: string;
  evaluatedAt: string;
  model: "soil-moisture-v2" | "fao56-v1";
  executionAllowed: boolean;
  fao56?: Fao56Diagnostics;
  inputs: {
    moisturePercent: number | null;
    moistureSource: EnvironmentalSource | null;
    temperatureCelsius: number | null;
    temperatureSource: EnvironmentalSource | null;
    humidityPercent: number | null;
    humiditySource: EnvironmentalSource | null;
    shortwaveRadiationWm2: number | null;
    shortwaveRadiationSource: EnvironmentalSource | null;
    vaporPressureDeficitKpa: number | null;
    moistureThresholdPercent: number;
    growthStage: string;
    soilType: string;
  };
}

export interface Alert {
  id: string;
  type: AlertType;
  zoneId: string;
  zoneName: string;
  severity: "info" | "warning" | "critical";
  title: string;
  reason: string;
  createdAt: string;
  acknowledged: boolean;
}

export interface ScheduleEntry {
  id: string;
  zoneId: string;
  zoneName: string;
  startAt: string;
  durationMinutes: number;
  method: string;
  status: "scheduled" | "running" | "completed";
}

export interface NileGuardRepository {
  listUsers(): Awaitable<User[]>;
  getUserById(id: string): Awaitable<User | undefined>;
  getUserByEmail(email: string): Awaitable<User | undefined>;
  addUser(user: User): Awaitable<void>;
  updateUser(
    id: string,
    changes: Partial<Pick<User, "name" | "email" | "phoneNumber" | "passwordHash" | "role">>,
  ): Awaitable<User | undefined>;
  deleteUser(id: string): Awaitable<boolean>;
  listCrops(): Awaitable<Crop[]>;
  getCrop(id: string): Awaitable<Crop | undefined>;
  listZones(): Awaitable<Zone[]>;
  getZone(id: string): Awaitable<Zone | undefined>;
  addZone(zone: Zone): Awaitable<void>;
  updateZone(id: string, changes: Partial<Omit<Zone, "id">>): Awaitable<Zone | undefined>;
  deleteZone(id: string): Awaitable<boolean>;
  listNodes(): Awaitable<Node[]>;
  getNode(id: string): Awaitable<Node | undefined>;
  addNode(node: Node): Awaitable<void>;
  updateNode(id: string, changes: Partial<Omit<Node, "id">>): Awaitable<Node | undefined>;
  deleteNode(id: string): Awaitable<boolean>;
  getLatestReading(zoneId: string): Awaitable<Reading | undefined>;
  listReadings(zoneId: string | undefined, since: Date | undefined, limit: number): Awaitable<Reading[]>;
  recordReading(reading: Reading): Awaitable<void>;
  recordEnvironmentalObservation(observation: Omit<EnvironmentalObservation, "id">): Awaitable<EnvironmentalObservation>;
  getLatestEnvironmentalObservation(
    zoneId: string,
    parameter: EnvironmentalParameter,
    source: EnvironmentalSource,
  ): Awaitable<EnvironmentalObservation | undefined>;
  listEnvironmentalObservations(zoneId: string, limit?: number): Awaitable<EnvironmentalObservation[]>;
  recordEnvironmentalComparison(comparison: Omit<EnvironmentalComparison, "id">): Awaitable<EnvironmentalComparison>;
  listEnvironmentalComparisons(zoneId: string, limit?: number): Awaitable<EnvironmentalComparison[]>;
  getFao56Configuration(zoneId: string): Awaitable<{
    profile: Fao56CropProfile | null;
    soil: Fao56SoilHydraulics | null;
    zone: Fao56ZoneConfiguration | null;
  }>;
  listFao56SensorReadings(zoneId: string, limit?: number): Awaitable<Fao56SensorReading[]>;
  recordFao56SensorReading(reading: Fao56SensorReadingInput): Awaitable<boolean>;
  getFao56WaterBalance(zoneId: string): Awaitable<Fao56WaterBalance | undefined>;
  saveFao56WaterBalance(balance: Fao56WaterBalance): Awaitable<void>;
  recordFao56Decision(audit: Fao56DecisionAudit): Awaitable<void>;
  recordConfirmedIrrigationEvent(event: ConfirmedIrrigationEvent): Awaitable<void>;
  listConfirmedIrrigationEvents(zoneId: string, from: string, to: string): Awaitable<ConfirmedIrrigationEvent[]>;
  getValve(zoneId: string): Awaitable<ValveControl | undefined>;
  setManualValve(zoneId: string, state: ValveState, userId: string): Awaitable<ValveControl | undefined>;
  clearManualValve(zoneId: string): Awaitable<ValveControl | undefined>;
  setAutomaticValve(zoneId: string, state: ValveState): Awaitable<ValveControl | undefined>;
  listSchedule(): Awaitable<ScheduleEntry[]>;
  getZoneSnapshot(zoneId: string): Awaitable<ZoneSnapshot | undefined>;
  listZoneSnapshots(): Awaitable<ZoneSnapshot[]>;
  simulateReading(zoneId: string): Awaitable<Reading>;
}

export interface AuthenticatedUser {
  id: string;
  email: string;
  role: UserRole;
}
