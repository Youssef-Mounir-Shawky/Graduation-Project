export type Fao56Stage = "initial" | "development" | "mid" | "late";

export interface Fao56CropProfile {
  kcInitial: number;
  kcMid: number;
  kcEnd: number;
  initialDays: number;
  developmentDays: number;
  midDays: number;
  lateDays: number;
  depletionFractionAtEto5: number;
}

export interface Fao56SensorSample {
  value: number;
  depthM: number;
  weight: number;
  calibrated: boolean;
  valid: boolean;
  measuredAt: string;
}

export interface Fao56SensorAssessment {
  depletionMm: number | null;
  acceptedSamples: number;
  rejectedSamples: number;
  reason: string;
}

export interface Fao56DailyWeather {
  date: string;
  etoMm: number;
  precipitationMm: number;
  precipitationProbabilityPercent: number | null;
}

export interface Fao56ForecastPolicy {
  minimumProbabilityPercent: number;
  minimumEffectiveRainMm: number;
  maximumDaysAhead: number;
}

export interface Fao56ForecastAssessment {
  simulatedDepletionMm: number | null;
  defersIrrigation: boolean;
  uncertain: boolean;
  effectiveRainfallMm: number;
  reason: string;
}

export interface Fao56SafetyLimits {
  maximumDepthMm: number | null;
  maximumVolumeLitres: number | null;
  maximumRuntimeMinutes: number | null;
}

export interface Fao56IrrigationAmount {
  netDepthMm: number;
  grossDepthMm: number;
  volumeLitres: number | null;
  runtimeMinutes: number | null;
  withinSafetyLimits: boolean;
}

function requireFinite(name: string, value: number): void {
  if (!Number.isFinite(value)) throw new RangeError(`${name} must be finite.`);
}

function requireNonNegative(name: string, value: number): void {
  requireFinite(name, value);
  if (value < 0) throw new RangeError(`${name} must not be negative.`);
}

export function cropCoefficientForDay(profile: Fao56CropProfile, dayAfterPlanting: number): number {
  const stageLengths = [
    profile.initialDays,
    profile.developmentDays,
    profile.midDays,
    profile.lateDays,
  ];
  stageLengths.forEach((value, index) => {
    requireFinite(`stage length ${index + 1}`, value);
    if (value <= 0) throw new RangeError("Crop stage lengths must be greater than zero.");
  });
  [profile.kcInitial, profile.kcMid, profile.kcEnd].forEach((value) => requireNonNegative("Kc", value));
  requireNonNegative("day after planting", dayAfterPlanting);

  if (dayAfterPlanting < profile.initialDays) return profile.kcInitial;
  let day = dayAfterPlanting - profile.initialDays;
  if (day < profile.developmentDays) {
    return profile.kcInitial + (profile.kcMid - profile.kcInitial) * (day / profile.developmentDays);
  }
  day -= profile.developmentDays;
  if (day < profile.midDays) return profile.kcMid;
  day -= profile.midDays;
  if (day < profile.lateDays) {
    return profile.kcMid + (profile.kcEnd - profile.kcMid) * (day / profile.lateDays);
  }
  return profile.kcEnd;
}

export function totalAvailableWaterMm(fieldCapacity: number, wiltingPoint: number, rootDepthM: number): number {
  requireFinite("field capacity", fieldCapacity);
  requireFinite("wilting point", wiltingPoint);
  requireFinite("root depth", rootDepthM);
  if (fieldCapacity <= wiltingPoint || wiltingPoint < 0 || fieldCapacity > 1) {
    throw new RangeError("Soil water contents must satisfy 0 <= wilting point < field capacity <= 1.");
  }
  if (rootDepthM <= 0) throw new RangeError("Root depth must be greater than zero.");
  return 1000 * (fieldCapacity - wiltingPoint) * rootDepthM;
}

export function readilyAvailableWaterMm(depletionFraction: number, tawMm: number): number {
  requireFinite("depletion fraction", depletionFraction);
  requireNonNegative("TAW", tawMm);
  if (depletionFraction < 0 || depletionFraction > 1) {
    throw new RangeError("Depletion fraction must be between zero and one.");
  }
  return depletionFraction * tawMm;
}

export function adjustedDepletionFraction(depletionFractionAtEto5: number, etcMmPerDay: number): number {
  requireFinite("depletion fraction", depletionFractionAtEto5);
  requireNonNegative("ETc", etcMmPerDay);
  if (depletionFractionAtEto5 < 0 || depletionFractionAtEto5 > 1) {
    throw new RangeError("Depletion fraction must be between zero and one.");
  }
  return Math.max(0.1, Math.min(0.8, depletionFractionAtEto5 + 0.04 * (5 - etcMmPerDay)));
}

export function waterStressCoefficient(depletionMm: number, tawMm: number, rawMm: number): number {
  requireNonNegative("root-zone depletion", depletionMm);
  requireNonNegative("TAW", tawMm);
  requireNonNegative("RAW", rawMm);
  if (rawMm > tawMm || depletionMm > tawMm) {
    throw new RangeError("RAW and depletion must not exceed TAW.");
  }
  if (depletionMm <= rawMm) return 1;
  if (tawMm === rawMm) return 0;
  return Math.max(0, Math.min(1, (tawMm - depletionMm) / (tawMm - rawMm)));
}

export function updateRootZoneDepletion(input: {
  previousDepletionMm: number;
  tawMm: number;
  adjustedEtcMm: number;
  precipitationMm: number;
  runoffMm: number;
  netIrrigationMm: number;
  capillaryRiseMm: number;
}): { depletionMm: number; deepPercolationMm: number; unmetDemandMm: number } {
  requireNonNegative("previous depletion", input.previousDepletionMm);
  requireNonNegative("TAW", input.tawMm);
  requireNonNegative("adjusted ETc", input.adjustedEtcMm);
  requireNonNegative("precipitation", input.precipitationMm);
  requireNonNegative("runoff", input.runoffMm);
  requireNonNegative("net irrigation", input.netIrrigationMm);
  requireNonNegative("capillary rise", input.capillaryRiseMm);
  if (input.previousDepletionMm > input.tawMm || input.runoffMm > input.precipitationMm) {
    throw new RangeError("Depletion must not exceed TAW and runoff must not exceed precipitation.");
  }

  const unbounded = input.previousDepletionMm
    - (input.precipitationMm - input.runoffMm)
    - input.netIrrigationMm
    - input.capillaryRiseMm
    + input.adjustedEtcMm;
  const deepPercolationMm = Math.max(0, -unbounded);
  const depletionMm = Math.min(input.tawMm, Math.max(0, unbounded));
  const unmetDemandMm = Math.max(0, unbounded - input.tawMm);
  return { depletionMm, deepPercolationMm, unmetDemandMm };
}

export function sensorEstimatedDepletionMm(
  fieldCapacity: number,
  wiltingPoint: number,
  rootDepthM: number,
  samples: readonly Fao56SensorSample[],
  options: { minimumSamples: number; maximumAgeMs: number; now?: number },
): Fao56SensorAssessment {
  requireFinite("field capacity", fieldCapacity);
  requireFinite("wilting point", wiltingPoint);
  requireFinite("root depth", rootDepthM);
  const tawMm = totalAvailableWaterMm(fieldCapacity, wiltingPoint, rootDepthM);
  if (!Number.isInteger(options.minimumSamples) || options.minimumSamples < 1) {
    throw new RangeError("Minimum sensor sample count must be a positive integer.");
  }
  requireNonNegative("maximum sensor age", options.maximumAgeMs);

  const now = options.now ?? Date.now();
  const accepted = samples.filter((sample) => {
    const age = now - Date.parse(sample.measuredAt);
    return sample.calibrated
      && sample.valid
      && Number.isFinite(sample.value)
      && sample.value >= 0
      && sample.value <= 1
      && Number.isFinite(sample.depthM)
      && sample.depthM > 0
      && sample.depthM <= rootDepthM
      && Number.isFinite(sample.weight)
      && sample.weight > 0
      && Number.isFinite(age)
      && age >= 0
      && age <= options.maximumAgeMs;
  });
  if (accepted.length < options.minimumSamples) {
    return {
      depletionMm: null,
      acceptedSamples: accepted.length,
      rejectedSamples: samples.length - accepted.length,
      reason: `Only ${accepted.length} representative, calibrated readings passed validation; ${options.minimumSamples} are required.`,
    };
  }
  const totalWeight = accepted.reduce((sum, sample) => sum + sample.weight, 0);
  const weightedVwc = accepted.reduce((sum, sample) => sum + sample.value * sample.weight, 0) / totalWeight;
  const depletionMm = Math.max(0, Math.min(
    tawMm,
    1000 * (fieldCapacity - weightedVwc) * rootDepthM,
  ));
  return {
    depletionMm,
    acceptedSamples: accepted.length,
    rejectedSamples: samples.length - accepted.length,
    reason: `Aggregated ${accepted.length} representative calibrated readings using configured weights.`,
  };
}

export function assessForecast(input: {
  currentDepletionMm: number;
  tawMm: number;
  rawMm: number;
  profile: Fao56CropProfile;
  dayAfterPlanting: number;
  days: readonly Fao56DailyWeather[];
  runoffFraction: number | null;
  capillaryRiseMmPerDay: number | null;
  policy: Fao56ForecastPolicy | null;
}): Fao56ForecastAssessment {
  requireNonNegative("current depletion", input.currentDepletionMm);
  requireNonNegative("TAW", input.tawMm);
  requireNonNegative("RAW", input.rawMm);
  if (input.days.length === 0
    || input.runoffFraction === null
    || input.capillaryRiseMmPerDay === null
    || input.days.some((day) => (
    !Number.isFinite(day.etoMm)
    || day.etoMm < 0
    || !Number.isFinite(day.precipitationMm)
    || day.precipitationMm < 0
    || (day.precipitationProbabilityPercent !== null
      && (!Number.isFinite(day.precipitationProbabilityPercent)
        || day.precipitationProbabilityPercent < 0
        || day.precipitationProbabilityPercent > 100))
    ))) {
    return {
      simulatedDepletionMm: null,
      defersIrrigation: false,
      uncertain: true,
      effectiveRainfallMm: 0,
      reason: "Forecast or runoff data are unavailable or invalid; forecast rainfall cannot defer irrigation.",
    };
  }
  if (input.runoffFraction < 0 || input.runoffFraction > 1) {
    throw new RangeError("Runoff fraction must be between zero and one.");
  }
  if (input.policy) {
    requireFinite("minimum forecast probability", input.policy.minimumProbabilityPercent);
    requireNonNegative("minimum effective forecast rain", input.policy.minimumEffectiveRainMm);
    if (input.policy.minimumProbabilityPercent < 0
      || input.policy.minimumProbabilityPercent > 100
      || !Number.isInteger(input.policy.maximumDaysAhead)
      || input.policy.maximumDaysAhead < 1) {
      throw new RangeError("Forecast deferral policy values are outside their valid ranges.");
    }
  }
  let depletion = input.currentDepletionMm;
  let effectiveRainfallMm = 0;
  let meetsPolicy = false;
  const daysToSimulate = input.days.slice(0, input.policy?.maximumDaysAhead ?? input.days.length);
  const missingProbability = Boolean(input.policy)
    && daysToSimulate.some((day) => day.precipitationProbabilityPercent === null);
  for (const [index, day] of daysToSimulate.entries()) {
    const kc = cropCoefficientForDay(input.profile, input.dayAfterPlanting + index);
    const potentialEtc = kc * day.etoMm;
    const p = adjustedDepletionFraction(input.profile.depletionFractionAtEto5, potentialEtc);
    const raw = readilyAvailableWaterMm(p, input.tawMm);
    const ks = waterStressCoefficient(depletion, input.tawMm, raw);
    const effectiveRain = day.precipitationMm * (1 - input.runoffFraction);
    effectiveRainfallMm += effectiveRain;
    const update = updateRootZoneDepletion({
      previousDepletionMm: depletion,
      tawMm: input.tawMm,
      adjustedEtcMm: ks * potentialEtc,
      precipitationMm: day.precipitationMm,
      runoffMm: day.precipitationMm - effectiveRain,
      netIrrigationMm: 0,
      capillaryRiseMm: input.capillaryRiseMmPerDay,
    });
    depletion = update.depletionMm;
    if (input.policy
      && day.precipitationProbabilityPercent !== null
      && day.precipitationProbabilityPercent >= input.policy.minimumProbabilityPercent
      && effectiveRain >= input.policy.minimumEffectiveRainMm
      && depletion < raw) {
      meetsPolicy = true;
    }
  }
  if (!input.policy) {
    return {
      simulatedDepletionMm: depletion,
      defersIrrigation: false,
      uncertain: true,
      effectiveRainfallMm,
      reason: "Forecast water balance was simulated, but no forecast-deferral policy is configured; irrigation is not deferred.",
    };
  }
  return {
    simulatedDepletionMm: depletion,
    defersIrrigation: meetsPolicy && !missingProbability,
    uncertain: missingProbability,
    effectiveRainfallMm,
    reason: missingProbability
      ? "Forecast precipitation probability is missing for one or more days; only days with complete probability data can justify deferral."
      : meetsPolicy
        ? "Configured probability and effective-rain criteria indicate timely forecast rain; irrigation may be deferred."
        : "Forecast rain does not meet the configured probability, effective-rain, and timing criteria.",
  };
}

export function calculateIrrigationAmount(input: {
  depletionMm: number;
  targetDepletionMm: number;
  irrigationEfficiency: number;
  zoneAreaM2: number;
  flowLitresPerMinute: number;
  safetyLimits: Fao56SafetyLimits;
}): Fao56IrrigationAmount {
  requireNonNegative("depletion", input.depletionMm);
  requireNonNegative("target depletion", input.targetDepletionMm);
  requireNonNegative("zone area", input.zoneAreaM2);
  requireNonNegative("flow rate", input.flowLitresPerMinute);
  requireFinite("irrigation efficiency", input.irrigationEfficiency);
  if (input.irrigationEfficiency <= 0 || input.irrigationEfficiency > 1) {
    throw new RangeError("Irrigation efficiency must be greater than zero and at most one.");
  }
  if (input.zoneAreaM2 === 0 || input.flowLitresPerMinute === 0) {
    throw new RangeError("Zone area and measured flow rate must be greater than zero.");
  }
  const netDepthMm = Math.min(input.depletionMm, Math.max(0, input.depletionMm - input.targetDepletionMm));
  const grossDepthMm = netDepthMm / input.irrigationEfficiency;
  const volumeLitres = grossDepthMm * input.zoneAreaM2;
  const runtimeMinutes = volumeLitres / input.flowLitresPerMinute;
  const { maximumDepthMm, maximumVolumeLitres, maximumRuntimeMinutes } = input.safetyLimits;
  const withinSafetyLimits = (maximumDepthMm === null || grossDepthMm <= maximumDepthMm)
    && (maximumVolumeLitres === null || volumeLitres <= maximumVolumeLitres)
    && (maximumRuntimeMinutes === null || runtimeMinutes <= maximumRuntimeMinutes);
  return { netDepthMm, grossDepthMm, volumeLitres, runtimeMinutes, withinSafetyLimits };
}
