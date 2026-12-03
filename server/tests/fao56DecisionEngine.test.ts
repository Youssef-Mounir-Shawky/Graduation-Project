import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type {
  Fao56DecisionAudit,
  Fao56SensorReading,
  Fao56WaterBalance,
} from "../src/domain/types.js";
import { MemoryRepository } from "../src/repositories/memoryRepository.js";
import { Fao56DecisionEngine } from "../src/services/fao56DecisionEngine.js";
import type { OpenMeteoWeather, WeatherService } from "../src/services/weatherService.js";

describe("FAO-56 decision engine", () => {
  it("reconciles sensor and model depletion, records a safe advisory amount, and never actuates", async () => {
    const repository = new MemoryRepository();
    await repository.updateZone("zone-tomato-loam", { plantingDate: "2020-01-01" });
    const snapshot = await repository.getZoneSnapshot("zone-tomato-loam");
    assert.ok(snapshot);

    const today = new Date().toISOString().slice(0, 10);
    const weather: OpenMeteoWeather = {
      source: "open-meteo",
      attribution: "Weather data by Open-Meteo.com",
      retrieved_at: new Date().toISOString(),
      location: { id: "zone", name: "Test field", latitude: 30, longitude: 31, timezone: "UTC" },
      units: { current: {}, hourly: {}, daily: {} },
      current: {},
      hourly: {},
      daily: {
        time: Array.from({ length: 7 }, (_value, index) => {
          const date = new Date(`${today}T00:00:00.000Z`);
          date.setUTCDate(date.getUTCDate() + index);
          return date.toISOString().slice(0, 10);
        }),
        et0_fao_evapotranspiration: [5, 5, 5, 5, 5, 5, 5],
        precipitation_sum: [0, 0, 0, 0, 0, 0, 0],
        precipitation_probability_max: [0, 0, 0, 0, 0, 0, 0],
      },
    };
    const weatherService: WeatherService = {
      listLocations: async () => [],
      getWeather: async () => weather,
    };
    const readings: Fao56SensorReading[] = [
      {
        sensorId: "probe-a",
        rawValue: 0.18,
        installationDepthM: 0.2,
        spatialWeight: 1,
        calibrationSlope: 1,
        calibrationIntercept: 0,
        calibrated: true,
        representative: true,
        measuredAt: new Date().toISOString(),
        isValid: true,
      },
      {
        sensorId: "probe-b",
        rawValue: 0.2,
        installationDepthM: 0.4,
        spatialWeight: 1,
        calibrationSlope: 1,
        calibrationIntercept: 0,
        calibrated: true,
        representative: true,
        measuredAt: new Date().toISOString(),
        isValid: true,
      },
    ];
    const configuration = {
      profile: {
        id: "tomato-test",
        kcInitial: 0.6,
        kcMid: 1.15,
        kcEnd: 0.8,
        initialDays: 30,
        developmentDays: 40,
        midDays: 40,
        lateDays: 25,
        depletionFractionAtEto5: 0.4,
        provisional: true,
      },
      soil: { fieldCapacity: 0.3, wiltingPoint: 0.1, source: "measured" },
      zone: {
        cropProfileId: "tomato-test",
        latitude: 30,
        longitude: 31,
        rootDepthM: 0.5,
        targetDepletionMm: 10,
        irrigationEfficiency: 0.8,
        areaM2: 100,
        measuredFlowLpm: 20,
        maximumDepthMm: 100,
        maximumVolumeLitres: 6000,
        maximumRuntimeMinutes: 300,
        runoffFraction: 0.1,
        runoffEvidence: "Field-tested runoff factor",
        capillaryRiseMmPerDay: 0,
        capillaryRiseEvidence: "Groundwater below root zone",
        sensorMinimumCount: 2,
        sensorMaximumAgeMinutes: 60,
        sensorCorrectionWeight: 0.5,
        forecastMinimumProbabilityPercent: 70,
        forecastMinimumEffectiveRainMm: 5,
        forecastMaximumDaysAhead: 2,
        irrigationHistoryVerified: true,
      },
    };
    const previousBalance: Fao56WaterBalance = {
      zoneId: snapshot.zone.id,
      depletionMm: 50,
      balanceDate: new Date(Date.parse(`${today}T00:00:00Z`) - 86_400_000).toISOString().slice(0, 10),
      initializedFromSensor: true,
    };
    let updatedBalance: Fao56WaterBalance | undefined;
    let audit: Fao56DecisionAudit | undefined;
    repository.getFao56Configuration = async () => configuration;
    repository.listFao56SensorReadings = async () => readings;
    repository.getFao56WaterBalance = async () => previousBalance;
    repository.saveFao56WaterBalance = async (value) => { updatedBalance = value; };
    repository.listConfirmedIrrigationEvents = async () => [];
    repository.recordFao56Decision = async (value) => { audit = value; };

    const recommendation = await new Fao56DecisionEngine(weatherService).evaluate(repository, snapshot);

    assert.equal(recommendation.action, "irrigate");
    assert.equal(recommendation.executionAllowed, false);
    assert.equal(recommendation.recommendedValveState, null);
    assert.equal(recommendation.fao56?.modeledDepletionMm, 50);
    assert.equal(recommendation.fao56?.currentDepletionMm, 52.5);
    assert.ok(Math.abs((recommendation.fao56?.sensorModelDiscrepancyMm ?? 0) - 5) < 1e-9);
    assert.equal(recommendation.fao56?.irrigationAmount?.netDepthMm, 42.5);
    assert.equal(updatedBalance?.depletionMm, 52.5);
    assert.equal(audit?.action, "irrigate");
    assert.ok(audit?.inputsAndResults);
  });
});
