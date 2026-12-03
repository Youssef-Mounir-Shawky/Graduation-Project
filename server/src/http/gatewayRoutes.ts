// Simple gateway endpoints (Module 2 <-> Module 3 contract, Dec 2026).
//
// Designed so the hardware side stays dumb: the Raspberry Pi gateway forwards
// each LoRa packet almost exactly as the ESP32 sent it, authenticated with ONE
// shared API key. All mapping (LoRa node number -> node/zone row) happens here.
//
//   POST /api/gateway/readings   header X-Api-Key   -> store readings
//   GET  /api/gateway/valves     header X-Api-Key   -> desired valve state per LoRa node
//
// Mapping rule: LoRa node_id 1  <->  nodes.id "lora-1"  (create it once with
// POST /api/nodes { "id": "lora-1", "zone_id": "...", "gateway_id": "gateway-demo" }).
//
// The gateway only looks at the HTTP status: 2xx = done, anything else = retry
// later. So this handler never rejects a batch because of ONE bad reading; it
// skips that reading and reports it in the response instead.
import { timingSafeEqual } from "node:crypto";
import { Router } from "express";
import type { RequestHandler } from "express";
import { z } from "zod";
import type { NileGuardRepository, Reading } from "../domain/types.js";
import { config } from "../config.js";
import { applyAutomaticRecommendation, evaluateRecommendations, type DecisionEngine } from "../services/decisionEngine.js";
import { persistHardwareObservations } from "../services/environmentalReadings.js";
import { ApiError } from "./errors.js";

const SEQ_PER_BOOT = 1_000_000;
const num = z.number().finite().nullable().optional();

const gatewayReadingSchema = z.object({
  node_id: z.number().int().min(1).max(65_535),
  seq: z.number().int().min(0),
  boots: z.number().int().min(0).optional(),
  seq_epoch: z.number().int().min(0).max(1_000_000_000).optional(),
  received_at: z.iso.datetime().optional(),
  moist_pct: num,
  temp: num,
  humidity: num,
  battery_mv: num,
  valve: z.number().int().min(0).max(1).optional(),
}).passthrough();          // extra diagnostic fields (rssi, rst, up, ...) are allowed and ignored

const batchSchema = z.object({
  gateway_id: z.string().min(1).max(80),
  readings: z.array(z.unknown()).min(1).max(200),
});

export const requireGatewayApiKey: RequestHandler = (request, _response, next) => {
  const given = Buffer.from(request.header("x-api-key") ?? "");
  const expected = Buffer.from(config.gatewayApiKey);
  if (given.length !== expected.length || !timingSafeEqual(given, expected)) {
    next(new ApiError(401, "INVALID_GATEWAY_KEY", "Missing or wrong X-Api-Key."));
    return;
  }
  next();
};

export function createGatewayRouter(repository: NileGuardRepository, decisionEngine: DecisionEngine): Router {
  const router = Router();

  router.post("/gateway/readings", requireGatewayApiKey, async (request, response) => {
    const batch = batchSchema.parse(request.body);
    const result = { stored: 0, duplicates: 0, unknown_nodes: [] as number[], invalid: 0 };
    const touchedZones = new Set<string>();

    for (const raw of batch.readings) {
      const parsed = gatewayReadingSchema.safeParse(raw);
      if (!parsed.success) { result.invalid += 1; continue; }
      const r = parsed.data;
      const node = await repository.getNode(`lora-${r.node_id}`);
      if (!node) {
        if (!result.unknown_nodes.includes(r.node_id)) result.unknown_nodes.push(r.node_id);
        continue;
      }
      // The node's seq restarts at 1 on every ESP32 reboot. The gateway adds
      // seq_epoch (minutes since 2026, raised on every node reboot), so this
      // number only ever goes up for a node.
      const seq = (r.seq_epoch ?? r.boots ?? 0) * SEQ_PER_BOOT + r.seq;
      if (seq < 1 || seq <= node.lastSequence) { result.duplicates += 1; continue; }

      const now = Date.now();
      const at = r.received_at ? Date.parse(r.received_at) : now;
      const timestamp = new Date(at > now + 5 * 60_000 ? now : at).toISOString();
      const battery = r.battery_mv ?? 0;
      const reading: Reading = {
        id: `${node.id}-${seq}`,
        node_id: node.id,
        zone: node.zoneId,
        moisture: r.moist_pct ?? null,
        temp: r.temp ?? null,
        shortwave_radiation_w_m2: null,
        humidity: r.humidity ?? null,
        battery_mv: Math.max(0, Math.min(10_000, Math.round(battery))),
        seq,
        gateway_id: node.gatewayId,
        timestamp,
        received_at: new Date().toISOString(),
        data_source: "gateway",
      };
      try {
        await repository.recordReading(reading);
      } catch (error) {
        if (error instanceof Error && error.message === "STALE_SEQUENCE") { result.duplicates += 1; continue; }
        throw error;                       // real DB problem -> 500 -> gateway retries later
      }
      await persistHardwareObservations(repository, reading);
      touchedZones.add(node.zoneId);
      result.stored += 1;
    }

    // Run the decision engine once per zone, on its newest reading (not once per backlog row).
    for (const zoneId of touchedZones) {
      const recommendation = (await evaluateRecommendations(repository, decisionEngine, zoneId))[0];
      if (recommendation) await applyAutomaticRecommendation(repository, recommendation);
    }
    response.status(200).json({ data: result });
  });

  router.get("/gateway/valves", requireGatewayApiKey, async (_request, response) => {
    const valves = [];
    for (const node of await repository.listNodes()) {
      const match = /^lora-(\d+)$/.exec(node.id);
      if (!match) continue;
      const snapshot = await repository.getZoneSnapshot(node.zoneId);
      if (!snapshot) continue;
      valves.push({ node_id: Number(match[1]), state: snapshot.valve.state, mode: snapshot.valve.mode });
    }
    response.status(200).json({ data: { valves } });
  });

  return router;
}
