import type {
  Fao56Diagnostics,
  Fao56SensorReading,
  NileGuardRepository,
  Recommendation,
  ZoneSnapshot,
} from "../domain/types.js";
import {
  adjustedDepletionFraction,
  assessForecast,
  calculateIrrigationAmount,
  cropCoefficientForDay,
  readilyAvailableWaterMm,
  sensorEstimatedDepletionMm,
  totalAvailableWaterMm,
  updateRootZoneDepletion,
  waterStressCoefficient,
  type Fao56CropProfile,
  type Fao56DailyWeather,
  type Fao56SensorSample,
} from "./fao56.js";
import { isNodeOnline, isReadingFresh } from "./telemetry.js";
import {
  openMeteoWeatherService,
  WeatherServiceError,
  type OpenMeteoWeather,
  type WeatherService,
} from "./weatherService.js";
import type { DecisionEngine } from "./decisionEngine.js";

function shiftDate(date: string, days: number): string {
  const timestamp = Date.parse(`${date}T00:00:00Z`);
  if (!Number.isFinite(timestamp)) throw new RangeError(`Invalid calendar date '${date}'.`);
  return new Date(timestamp + days * 86_400_000).toISOString().slice(0, 10);
}

function daysBetween(start: string, end: string): number {
  return Math.floor((Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000);
}

function localDate(timeZone: string, value = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(value);
  const part = (name: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === name)?.value;
  return `${part("year")}-${part("month")}-${part("day")}`;
}

function seriesValue(weather: OpenMeteoWeather, field: string, index: number): number | null {
  const value = weather.daily[field]?.[index];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function forecastDays(weather: OpenMeteoWeather, startIndex: number): Fao56DailyWeather[] {
  const dates = weather.daily.time ?? [];
  const days: Fao56DailyWeather[] = [];
  for (let index = startIndex; index < dates.length; index += 1) {
    const date = dates[index];
    const etoMm = seriesValue(weather, "et0_fao_evapotranspiration", index);
    const precipitationMm = seriesValue(weather, "precipitation_sum", index);
    if (typeof date !== "string" || etoMm === null || precipitationMm === null) continue;
    days.push({
      date,
      etoMm,
      precipitationMm,
      precipitationProbabilityPercent: seriesValue(weather, "precipitation_probability_max", index),
    });
  }
  return days;
}

function sensorSamples(readings: readonly Fao56SensorReading[]): Fao56SensorSample[] {
  return readings.map((reading) => ({
    value: reading.calibrationSlope === null || reading.calibrationIntercept === null
      ? Number.NaN
      : reading.rawValue * reading.calibrationSlope + reading.calibrationIntercept,
    depthM: reading.installationDepthM,
    weight: reading.spatialWeight,
    calibrated: reading.calibrated && reading.representative,
    valid: reading.isValid,
    measuredAt: reading.measuredAt,
  }));
}

function profileForCalculation(profile: NonNullable<Awaited<ReturnType<NileGuardRepository["getFao56Configuration"]>>["profile"]>): Fao56CropProfile {
  return {
    kcInitial: profile.kcInitial,
    kcMid: profile.kcMid,
    kcEnd: profile.kcEnd,
    initialDays: profile.initialDays,
    developmentDays: profile.developmentDays,
    midDays: profile.midDays,
    lateDays: profile.lateDays,
    depletionFractionAtEto5: profile.depletionFractionAtEto5,
  };
}

export class Fao56DecisionEngine implements DecisionEngine {
  constructor(private readonly weatherService: WeatherService = openMeteoWeatherService) {}

  async evaluate(repository: NileGuardRepository, snapshot: ZoneSnapshot): Promise<Recommendation> {
    const evaluatedAt = new Date().toISOString();
    const configuration = await repository.getFao56Configuration(snapshot.zone.id);
    const sensorReadings = await repository.listFao56SensorReadings(snapshot.zone.id);
    const balance = await repository.getFao56WaterBalance(snapshot.zone.id);
    const hardwareMoisture = await repository.getLatestEnvironmentalObservation(
      snapshot.zone.id,
      "soil_moisture",
      "hardware",
    );
    const nodeOnline = isNodeOnline(snapshot.node);
    const latestReadingFresh = snapshot.latestReading ? isReadingFresh(snapshot.latestReading) : false;
    const missing: string[] = [];

    if (!nodeOnline) missing.push("an online field node (node telemetry is stale or unavailable)");
    if (!latestReadingFresh) missing.push("a fresh field-node reading (the latest reading is missing or stale)");
    if (!configuration.profile) missing.push("a selected FAO-56 crop-stage profile");
    if (!configuration.soil
      || configuration.soil.fieldCapacity === null
      || configuration.soil.wiltingPoint === null) {
      missing.push("measured field capacity and wilting point for this soil");
    }
    if (!configuration.zone) {
      missing.push("zone-level FAO-56 configuration");
    } else {
      const requiredZoneValues = [
        "latitude",
        "longitude",
        "rootDepthM",
        "targetDepletionMm",
        "irrigationEfficiency",
        "areaM2",
        "measuredFlowLpm",
        "maximumDepthMm",
        "maximumVolumeLitres",
        "maximumRuntimeMinutes",
        "runoffFraction",
        "capillaryRiseMmPerDay",
        "sensorMinimumCount",
        "sensorMaximumAgeMinutes",
        "sensorCorrectionWeight",
      ] as const;
      for (const key of requiredZoneValues) {
        if (configuration.zone[key] === null) missing.push(key);
      }
      if (configuration.zone.runoffFraction !== null && !configuration.zone.runoffEvidence?.trim()) {
        missing.push("documented runoff assumption");
      }
      if (configuration.zone.capillaryRiseMmPerDay !== null && !configuration.zone.capillaryRiseEvidence?.trim()) {
        missing.push("documented capillary-rise assumption");
      }
      if (!configuration.zone.irrigationHistoryVerified) missing.push("verified irrigation-history reporting");
    }
    const calibratedReadings = sensorReadings.filter((reading) =>
      reading.isValid
      && reading.calibrated
      && reading.representative
      && reading.calibrationSlope !== null
      && reading.calibrationIntercept !== null);
    if (!calibratedReadings.length) missing.push("fresh calibrated representative soil-moisture readings");
    if (!balance && !calibratedReadings.length) missing.push("an initial sensor-derived root-zone water balance");
    if (hardwareMoisture && !hardwareMoisture.isValid) missing.push("a valid soil-moisture sensor reading");

    if (missing.length) {
      const reason = `FAO-56 assessment is on hold until configured data are available: ${[...new Set(missing)].join("; ")}. No threshold-based fallback or valve command is used.`;
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: hardwareMoisture && !hardwareMoisture.isValid ? "sensor_error" : "configuration_required",
        uncertainty: [...new Set(missing)],
      });
    }

    const zoneConfig = configuration.zone!;
    const soil = configuration.soil!;
    const selectedProfile = configuration.profile!;
    const profile = profileForCalculation(selectedProfile);
    const fieldCapacity = soil.fieldCapacity!;
    const wiltingPoint = soil.wiltingPoint!;
    const rootDepthM = zoneConfig.rootDepthM!;
    const tawMm = totalAvailableWaterMm(fieldCapacity, wiltingPoint, rootDepthM);
    if (zoneConfig.targetDepletionMm! > tawMm) {
      const reason = `FAO-56 assessment is on hold because target depletion ${zoneConfig.targetDepletionMm} mm exceeds TAW ${tawMm.toFixed(1)} mm.`;
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "configuration_required",
        uncertainty: ["target depletion exceeds total available water"],
      });
    }
    if (balance && balance.depletionMm > tawMm) {
      const reason = `FAO-56 assessment is on hold because stored depletion ${balance.depletionMm} mm exceeds TAW ${tawMm.toFixed(1)} mm.`;
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "configuration_required",
        uncertainty: ["stored root-zone balance is outside the configured soil/root-depth capacity"],
      });
    }
    const samples = sensorSamples(sensorReadings);
    const sensorOptions = {
      minimumSamples: zoneConfig.sensorMinimumCount!,
      maximumAgeMs: zoneConfig.sensorMaximumAgeMinutes! * 60_000,
    };

    let weather: OpenMeteoWeather;
    try {
      weather = await this.weatherService.getWeather(
        undefined,
        zoneConfig.latitude!,
        zoneConfig.longitude!,
      );
    } catch (error) {
      if (!(error instanceof WeatherServiceError)) throw error;
      const reason = `FAO-56 assessment is on hold because Open-Meteo weather is unavailable: ${error.message}`;
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "insufficient_data",
        uncertainty: [error.code, "No weather value was substituted."],
      });
    }

    const today = localDate(weather.location.timezone ?? "UTC");
    const yesterday = shiftDate(today, -1);
    if (balance && balance.balanceDate > today) {
      const reason = `FAO-56 assessment is on hold because stored balance date ${balance.balanceDate} is after the field date ${today}.`;
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "configuration_required",
        uncertainty: ["stored root-zone balance has a future date"],
      });
    }
    const days = weather.daily.time ?? [];
    const todayIndex = days.findIndex((date) => date === today);
    const etoToday = todayIndex >= 0 ? seriesValue(weather, "et0_fao_evapotranspiration", todayIndex) : null;
    if (todayIndex < 0 || etoToday === null) {
      const reason = "FAO-56 assessment is on hold because today's daily FAO reference ETo is unavailable.";
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "insufficient_data",
        uncertainty: ["daily FAO reference ETo is missing or invalid"],
      });
    }

    const localDayAfterPlanting = daysBetween(snapshot.zone.plantingDate, today);
    if (localDayAfterPlanting < 0) {
      const reason = "FAO-56 assessment is on hold because the planting date is after the current field date.";
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "configuration_required",
        uncertainty: ["planting date is in the future"],
      });
    }
    const kc = cropCoefficientForDay(profile, localDayAfterPlanting);
    const potentialEtcMm = kc * etoToday;
    const depletionFraction = adjustedDepletionFraction(profile.depletionFractionAtEto5, potentialEtcMm);
    const rawMm = readilyAvailableWaterMm(depletionFraction, tawMm);

    let modeledDepletionMm: number;
    let balanceDate: string;
    let initializedFromSensor = false;
    const dailyBalanceInputs: Array<Record<string, unknown>> = [];
    const eventInputs: Array<Record<string, unknown>> = [];

    if (!balance) {
      const initialSensor = sensorEstimatedDepletionMm(fieldCapacity, wiltingPoint, rootDepthM, samples, {
        ...sensorOptions,
        now: Date.now(),
      });
      if (initialSensor.depletionMm === null) {
        const reason = `FAO-56 assessment is on hold: ${initialSensor.reason}`;
        return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
          readiness: "sensor_error",
          sensorAssessment: { ...initialSensor },
          uncertainty: [initialSensor.reason],
        });
      }
      modeledDepletionMm = initialSensor.depletionMm;
      balanceDate = today;
      initializedFromSensor = true;
    } else {
      modeledDepletionMm = balance.depletionMm;
      balanceDate = balance.balanceDate;
      if (balanceDate < yesterday) {
        if (!this.weatherService.getHistoricalDaily) {
          const reason = "FAO-56 assessment is on hold because historical daily ETo/precipitation retrieval is unavailable.";
          return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
            readiness: "insufficient_data",
            uncertainty: ["historical daily weather service is not configured"],
          });
        }
        let historical: Awaited<ReturnType<NonNullable<WeatherService["getHistoricalDaily"]>>>;
        try {
          historical = await this.weatherService.getHistoricalDaily(
            zoneConfig.latitude!,
            zoneConfig.longitude!,
            shiftDate(balanceDate, 1),
            yesterday,
          );
        } catch (error) {
          if (!(error instanceof WeatherServiceError)) throw error;
          const reason = `FAO-56 assessment is on hold because historical Open-Meteo data are unavailable: ${error.message}`;
          return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
            readiness: "insufficient_data",
            uncertainty: [error.code, "No historical weather value was substituted."],
          });
        }
        const expectedDays = daysBetween(shiftDate(balanceDate, 1), yesterday) + 1;
        const historicalStartDate = shiftDate(balanceDate, 1);
        if (historical.days.length !== expectedDays
          || historical.days.some((day, index) => day.date !== shiftDate(historicalStartDate, index))) {
          const reason = "FAO-56 assessment is on hold because historical daily weather has missing dates.";
          return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
            readiness: "insufficient_data",
            uncertainty: ["historical daily ETo/precipitation series is incomplete"],
          });
        }
        const events = await repository.listConfirmedIrrigationEvents(
          snapshot.zone.id,
          `${shiftDate(balanceDate, -1)}T00:00:00.000Z`,
          `${shiftDate(yesterday, 2)}T00:00:00.000Z`,
        );
        const timeZone = weather.location.timezone ?? "UTC";
        for (const day of historical.days) {
          const dayIndex = daysBetween(snapshot.zone.plantingDate, day.date);
          const dailyKc = cropCoefficientForDay(profile, Math.max(0, dayIndex));
          const dailyPotentialEtc = dailyKc * day.etoMm;
          const dailyP = adjustedDepletionFraction(profile.depletionFractionAtEto5, dailyPotentialEtc);
          const dailyRaw = readilyAvailableWaterMm(dailyP, tawMm);
          const dailyKs = waterStressCoefficient(modeledDepletionMm, tawMm, dailyRaw);
          const dayEvents = events.filter((event) => localDate(timeZone, new Date(event.startedAt)) === day.date);
          const netIrrigationMm = dayEvents.reduce((sum, event) => sum + event.netDepthMm, 0);
          const update = updateRootZoneDepletion({
            previousDepletionMm: modeledDepletionMm,
            tawMm,
            adjustedEtcMm: dailyKs * dailyPotentialEtc,
            precipitationMm: day.precipitationMm,
            runoffMm: day.precipitationMm * zoneConfig.runoffFraction!,
            netIrrigationMm,
            capillaryRiseMm: zoneConfig.capillaryRiseMmPerDay!,
          });
          modeledDepletionMm = update.depletionMm;
          balanceDate = day.date;
          dailyBalanceInputs.push({
            ...day,
            cropCoefficient: dailyKc,
            depletionFraction: dailyP,
            potentialEtcMm: dailyPotentialEtc,
            rawMm: dailyRaw,
            stressCoefficient: dailyKs,
            netIrrigationMm,
            runoffMm: day.precipitationMm * zoneConfig.runoffFraction!,
            capillaryRiseMm: zoneConfig.capillaryRiseMmPerDay,
            deepPercolationMm: update.deepPercolationMm,
            unmetDemandMm: update.unmetDemandMm,
            depletionMm: update.depletionMm,
          });
          eventInputs.push(...dayEvents.map((event) => ({ ...event })));
        }
      }
    }

    const sensorAssessment = sensorEstimatedDepletionMm(fieldCapacity, wiltingPoint, rootDepthM, samples, {
      ...sensorOptions,
      now: Date.now(),
    });
    if (sensorAssessment.depletionMm === null) {
      const reason = `FAO-56 assessment is on hold: ${sensorAssessment.reason}`;
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "sensor_error",
        sensorAssessment: { ...sensorAssessment },
        uncertainty: [sensorAssessment.reason],
      });
    }
    const sensorModelDiscrepancyMm = sensorAssessment.depletionMm - modeledDepletionMm;
    const correctionWeight = zoneConfig.sensorCorrectionWeight!;
    const currentDepletionMm = balance
      ? (1 - correctionWeight) * modeledDepletionMm + correctionWeight * sensorAssessment.depletionMm
      : sensorAssessment.depletionMm;
    balanceDate = today;
    await repository.saveFao56WaterBalance({
      zoneId: snapshot.zone.id,
      depletionMm: currentDepletionMm,
      balanceDate,
      initializedFromSensor: initializedFromSensor || balance?.initializedFromSensor === true,
    });

    const futureDays = forecastDays(weather, todayIndex + 1);
    const expectedFutureDays = days.length - todayIndex - 1;
    if (expectedFutureDays < 1
      || futureDays.length !== expectedFutureDays
      || futureDays.some((day, index) => day.date !== days[todayIndex + index + 1])) {
      const reason = "FAO-56 assessment is on hold because forecast ETo or precipitation is missing for one or more future days.";
      return this.hold(repository, snapshot, evaluatedAt, configuration, sensorReadings, balance, reason, {
        readiness: "insufficient_data",
        uncertainty: ["forecast daily ETo/precipitation series is incomplete"],
      });
    }
    const forecastPolicy = zoneConfig.forecastMinimumProbabilityPercent === null
      || zoneConfig.forecastMinimumEffectiveRainMm === null
      || zoneConfig.forecastMaximumDaysAhead === null
      ? null
      : {
        minimumProbabilityPercent: zoneConfig.forecastMinimumProbabilityPercent,
        minimumEffectiveRainMm: zoneConfig.forecastMinimumEffectiveRainMm,
        maximumDaysAhead: zoneConfig.forecastMaximumDaysAhead,
      };
    const forecastAssessment = assessForecast({
      currentDepletionMm,
      tawMm,
      rawMm,
      profile,
      dayAfterPlanting: localDayAfterPlanting + 1,
      days: futureDays,
      runoffFraction: zoneConfig.runoffFraction,
      capillaryRiseMmPerDay: zoneConfig.capillaryRiseMmPerDay,
      policy: forecastPolicy,
    });
    const ks = waterStressCoefficient(currentDepletionMm, tawMm, rawMm);
    const adjustedEtcMm = ks * potentialEtcMm;
    const shouldIrrigate = currentDepletionMm >= rawMm && !forecastAssessment.defersIrrigation;
    let action: Recommendation["action"] = shouldIrrigate ? "irrigate" : "do_not_irrigate";
    let irrigationAmount = null;
    if (shouldIrrigate) {
      const amount = calculateIrrigationAmount({
        depletionMm: currentDepletionMm,
        targetDepletionMm: zoneConfig.targetDepletionMm!,
        irrigationEfficiency: zoneConfig.irrigationEfficiency!,
        zoneAreaM2: zoneConfig.areaM2!,
        flowLitresPerMinute: zoneConfig.measuredFlowLpm!,
        safetyLimits: {
          maximumDepthMm: zoneConfig.maximumDepthMm,
          maximumVolumeLitres: zoneConfig.maximumVolumeLitres,
          maximumRuntimeMinutes: zoneConfig.maximumRuntimeMinutes,
        },
      });
      irrigationAmount = amount;
      if (!amount.withinSafetyLimits) action = "hold";
    }
    const provisionalWarning = selectedProfile.provisional
      ? ["crop-stage profile is a provisional FAO-56 starting point and needs local validation"]
      : [];
    const forecastWarning = forecastAssessment.uncertain ? [forecastAssessment.reason] : [];
    const uncertainty = [...provisionalWarning, ...forecastWarning];
    const reason = action === "hold"
      ? "FAO-56 indicates an irrigation amount above a configured safety limit; hold for operator review."
      : action === "irrigate"
        ? `Root-zone depletion ${currentDepletionMm.toFixed(1)} mm reached RAW ${rawMm.toFixed(1)} mm. ${forecastAssessment.reason}`
        : currentDepletionMm >= rawMm
          ? `Root-zone depletion reached RAW, but configured forecast rainfall is sufficient and timely. ${forecastAssessment.reason}`
          : `Root-zone depletion ${currentDepletionMm.toFixed(1)} mm is below RAW ${rawMm.toFixed(1)} mm; continue monitoring.`;
    const diagnostics: Fao56Diagnostics = {
      readiness: "ready",
      cropProfileId: selectedProfile.id,
      cropProfileProvisional: selectedProfile.provisional,
      growthStage: snapshot.zone.growthStage,
      daysAfterPlanting: localDayAfterPlanting,
      kc,
      depletionFraction,
      etoMm: etoToday,
      etcMm: potentialEtcMm,
      adjustedEtcMm,
      tawMm,
      rawMm,
      modeledDepletionMm,
      currentDepletionMm,
      sensorDepletionMm: sensorAssessment.depletionMm,
      sensorModelDiscrepancyMm,
      ks,
      sensorAssessment: { ...sensorAssessment },
      forecastAssessment: {
        ...forecastAssessment,
        days: futureDays,
        policy: forecastPolicy,
      },
      irrigationAmount: irrigationAmount ? { ...irrigationAmount } : null,
      uncertainty,
    };
    const valve = await repository.getValve(snapshot.zone.id);
    const recommendation: Recommendation = {
      zoneId: snapshot.zone.id,
      action,
      status: action === "hold" ? "INSUFFICIENT_DATA" : "READY",
      recommendedValveState: null,
      effectiveValveState: valve?.state ?? "off",
      mode: valve?.mode ?? "automatic",
      reason,
      evaluatedAt,
      model: "fao56-v1",
      executionAllowed: false,
      fao56: diagnostics,
      inputs: {
        moisturePercent: null,
        moistureSource: null,
        temperatureCelsius: null,
        temperatureSource: null,
        humidityPercent: null,
        humiditySource: null,
        shortwaveRadiationWm2: null,
        shortwaveRadiationSource: null,
        vaporPressureDeficitKpa: null,
        moistureThresholdPercent: snapshot.crop.moistureThresholdPercent,
        growthStage: snapshot.zone.growthStage,
        soilType: snapshot.zone.soilType,
      },
    };
    await repository.recordFao56Decision({
      zoneId: snapshot.zone.id,
      evaluatedAt,
      action,
      reason,
      inputsAndResults: {
        configuration,
        weather: {
          source: weather.source,
          historicalSource: "open-meteo-reanalysis",
          location: weather.location,
          retrievedAt: weather.retrieved_at,
          observedBalanceInputs: dailyBalanceInputs,
          confirmedIrrigationEvents: eventInputs,
        },
        sensorReadings,
        previousBalance: balance ?? null,
        recommendation,
      },
    });
    return recommendation;
  }

  private async hold(
    repository: NileGuardRepository,
    snapshot: ZoneSnapshot,
    evaluatedAt: string,
    configuration: Awaited<ReturnType<NileGuardRepository["getFao56Configuration"]>>,
    sensorReadings: Fao56SensorReading[],
    balance: Awaited<ReturnType<NileGuardRepository["getFao56WaterBalance"]>>,
    reason: string,
    details: Partial<Fao56Diagnostics>,
  ): Promise<Recommendation> {
    const valve = await repository.getValve(snapshot.zone.id);
    const diagnostics: Fao56Diagnostics = {
      readiness: details.readiness ?? "insufficient_data",
      cropProfileId: configuration.profile?.id ?? null,
      cropProfileProvisional: configuration.profile?.provisional ?? null,
      growthStage: snapshot.zone.growthStage,
      daysAfterPlanting: null,
      kc: null,
      depletionFraction: null,
      etoMm: null,
      etcMm: null,
      adjustedEtcMm: null,
      tawMm: null,
      rawMm: null,
      modeledDepletionMm: balance?.depletionMm ?? null,
      currentDepletionMm: balance?.depletionMm ?? null,
      sensorDepletionMm: null,
      sensorModelDiscrepancyMm: null,
      ks: null,
      sensorAssessment: details.sensorAssessment ?? {
        acceptedSamples: sensorReadings.filter((reading) => reading.isValid && reading.calibrated && reading.representative).length,
        rejectedSamples: sensorReadings.filter((reading) => !reading.isValid || !reading.calibrated || !reading.representative).length,
        reason: "A usable root-zone sensor estimate is not available.",
      },
      forecastAssessment: details.forecastAssessment ?? {
        simulatedDepletionMm: null,
        defersIrrigation: false,
        uncertain: true,
        reason: "Forecast assessment is unavailable; forecast rain cannot defer irrigation.",
      },
      irrigationAmount: null,
      uncertainty: details.uncertainty ?? [reason],
    };
    const recommendation: Recommendation = {
      zoneId: snapshot.zone.id,
      action: "hold",
      status: details.readiness === "sensor_error" ? "SENSOR_ERROR" : "INSUFFICIENT_DATA",
      recommendedValveState: null,
      effectiveValveState: valve?.state ?? "off",
      mode: valve?.mode ?? "automatic",
      reason,
      evaluatedAt,
      model: "fao56-v1",
      executionAllowed: false,
      fao56: diagnostics,
      inputs: {
        moisturePercent: null,
        moistureSource: null,
        temperatureCelsius: null,
        temperatureSource: null,
        humidityPercent: null,
        humiditySource: null,
        shortwaveRadiationWm2: null,
        shortwaveRadiationSource: null,
        vaporPressureDeficitKpa: null,
        moistureThresholdPercent: snapshot.crop.moistureThresholdPercent,
        growthStage: snapshot.zone.growthStage,
        soilType: snapshot.zone.soilType,
      },
    };
    await repository.recordFao56Decision({
      zoneId: snapshot.zone.id,
      evaluatedAt,
      action: "hold",
      reason,
      inputsAndResults: {
        configuration,
        sensorReadings,
        existingBalance: balance ?? null,
        recommendation,
      },
    });
    return recommendation;
  }
}
