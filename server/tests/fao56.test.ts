import assert from "node:assert/strict";
import { describe, it } from "node:test";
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
} from "../src/services/fao56.js";

const tomato: Fao56CropProfile = {
  kcInitial: 0.6,
  kcMid: 1.15,
  kcEnd: 0.8,
  initialDays: 30,
  developmentDays: 40,
  midDays: 40,
  lateDays: 25,
  depletionFractionAtEto5: 0.4,
};

describe("FAO-56 calculations", () => {
  it("interpolates Kc through development and late-season stages", () => {
    assert.equal(cropCoefficientForDay(tomato, 0), 0.6);
    assert.equal(cropCoefficientForDay(tomato, 50), 0.875);
    assert.equal(cropCoefficientForDay(tomato, 90), 1.15);
    assert.equal(cropCoefficientForDay(tomato, 122.5), 0.975);
    assert.equal(cropCoefficientForDay(tomato, 200), 0.8);
  });

  it("calculates TAW, adjusted RAW, and the water-stress coefficient", () => {
    const taw = totalAvailableWaterMm(0.3, 0.12, 0.5);
    assert.equal(taw, 90);
    const p = adjustedDepletionFraction(0.4, 5);
    const raw = readilyAvailableWaterMm(p, taw);
    assert.equal(raw, 36);
    assert.equal(waterStressCoefficient(36, taw, raw), 1);
    assert.equal(waterStressCoefficient(63, taw, raw), 0.5);
  });

  it("balances rainfall and derives deep percolation without exceeding TAW", () => {
    assert.deepEqual(updateRootZoneDepletion({
      previousDepletionMm: 40,
      tawMm: 90,
      adjustedEtcMm: 10,
      precipitationMm: 20,
      runoffMm: 5,
      netIrrigationMm: 0,
      capillaryRiseMm: 0,
    }), { depletionMm: 35, deepPercolationMm: 0, unmetDemandMm: 0 });

    assert.deepEqual(updateRootZoneDepletion({
      previousDepletionMm: 40,
      tawMm: 90,
      adjustedEtcMm: 0,
      precipitationMm: 60,
      runoffMm: 0,
      netIrrigationMm: 0,
      capillaryRiseMm: 0,
    }), { depletionMm: 0, deepPercolationMm: 20, unmetDemandMm: 0 });
  });

  it("rejects uncalibrated or unrepresentative sensors and aggregates valid probes", () => {
    const now = Date.parse("2026-01-10T12:00:00Z");
    const samples = [
      { value: 0.2, depthM: 0.2, weight: 1, calibrated: true, valid: true, measuredAt: "2026-01-10T11:00:00Z" },
      { value: 0.24, depthM: 0.4, weight: 1, calibrated: true, valid: true, measuredAt: "2026-01-10T11:30:00Z" },
      { value: 0.8, depthM: 0.2, weight: 1, calibrated: false, valid: true, measuredAt: "2026-01-10T11:00:00Z" },
    ];
    const result = sensorEstimatedDepletionMm(0.3, 0.1, 0.5, samples, {
      minimumSamples: 2,
      maximumAgeMs: 2 * 60 * 60_000,
      now,
    });
    assert.equal(result.acceptedSamples, 2);
    assert.equal(result.rejectedSamples, 1);
    assert.ok(Math.abs((result.depletionMm ?? 0) - 40) < 1e-9);

    const insufficient = sensorEstimatedDepletionMm(0.3, 0.1, 0.5, samples.slice(0, 1), {
      minimumSamples: 2,
      maximumAgeMs: 2 * 60 * 60_000,
      now,
    });
    assert.equal(insufficient.depletionMm, null);
  });

  it("does not defer irrigation on forecast rain without an explicit policy", () => {
    const result = assessForecast({
      currentDepletionMm: 50,
      tawMm: 90,
      rawMm: 36,
      profile: tomato,
      dayAfterPlanting: 50,
      days: [{ date: "2026-01-10", etoMm: 5, precipitationMm: 8, precipitationProbabilityPercent: 90 }],
      runoffFraction: 0.2,
      capillaryRiseMmPerDay: 0,
      policy: null,
    });
    assert.equal(result.defersIrrigation, false);
    assert.equal(result.uncertain, true);
  });

  it("does not defer irrigation when a configured forecast policy lacks probability data", () => {
    const result = assessForecast({
      currentDepletionMm: 50,
      tawMm: 90,
      rawMm: 36,
      profile: tomato,
      dayAfterPlanting: 50,
      days: [{ date: "2026-01-10", etoMm: 5, precipitationMm: 8, precipitationProbabilityPercent: null }],
      runoffFraction: 0.2,
      capillaryRiseMmPerDay: 0,
      policy: {
        minimumProbabilityPercent: 70,
        minimumEffectiveRainMm: 5,
        maximumDaysAhead: 1,
      },
    });
    assert.equal(result.defersIrrigation, false);
    assert.equal(result.uncertain, true);
  });

  it("computes depth, volume, and runtime, and flags a safety-cap breach", () => {
    const amount = calculateIrrigationAmount({
      depletionMm: 40,
      targetDepletionMm: 5,
      irrigationEfficiency: 0.7,
      zoneAreaM2: 100,
      flowLitresPerMinute: 20,
      safetyLimits: { maximumDepthMm: 40, maximumVolumeLitres: 50, maximumRuntimeMinutes: 5 },
    });
    assert.equal(amount.netDepthMm, 35);
    assert.equal(amount.grossDepthMm, 50);
    assert.equal(amount.volumeLitres, 5000);
    assert.equal(amount.runtimeMinutes, 250);
    assert.equal(amount.withinSafetyLimits, false);
  });
});
