import assert from "node:assert/strict";
import { describe, it } from "node:test";
import type { Pool } from "pg";
import { syncDailyEt0 } from "../src/services/dailyEt0.js";

function fakeDatabase(
  writes: Array<{ sql: string; values: unknown[] }>,
): Pool {
  return {
    query: async (sql: string, values: unknown[] = []) => {
      writes.push({ sql, values });
      return { rows: [] };
    },
  } as unknown as Pool;
}

function response(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

describe("daily FAO-56 ET₀ ingestion", () => {
  it("backfills 30 days at the configured default location for the shared farm", async () => {
    const writes: Array<{ sql: string; values: unknown[] }> = [];
    const calls: URL[] = [];
    const database = fakeDatabase(writes);
    const days = Array.from({ length: 30 }, (_, index) =>
      new Date(Date.UTC(2026, 9, 30 + index)).toISOString().slice(0, 10),
    );

    await syncDailyEt0(database, async (input) => {
      calls.push(new URL(String(input)));
      return response({
        daily: {
          time: days,
          et0_fao_evapotranspiration: days.map((_day, index) => index / 10),
        },
      });
    }, new Date("2026-11-29T12:00:00.000Z"), async () => ({ latitude: 30.1, longitude: 31.2 }));

    assert.equal(calls.length, 1);
    assert.equal(calls[0].hostname, "archive-api.open-meteo.com");
    assert.equal(calls[0].pathname, "/v1/archive");
    assert.equal(calls[0].searchParams.get("latitude"), "30.1");
    assert.equal(calls[0].searchParams.get("longitude"), "31.2");
    assert.equal(calls[0].searchParams.get("daily"), "et0_fao_evapotranspiration");
    assert.equal(calls[0].searchParams.get("start_date"), "2026-10-30");
    assert.equal(calls[0].searchParams.get("end_date"), "2026-11-28");
    assert.equal(writes.length, 1);
    assert.match(writes[0].sql, /ON CONFLICT \(location_id, measured_at\) DO UPDATE/);
    assert.equal(writes[0].values.length / 3, 30);
    assert.ok(writes[0].values.every((_value, index) => index % 3 !== 0 || _value === "farm-default"));
    assert.deepEqual(writes[0].values.slice(0, 3), ["farm-default", "2026-10-30T00:00:00.000Z", 0]);
    assert.deepEqual(writes[0].values.slice(-3), ["farm-default", "2026-11-28T00:00:00.000Z", 2.9]);
  });

  it("handles archive API failures without writing substitute data", async () => {
    const writes: Array<{ sql: string; values: unknown[] }> = [];
    const database = fakeDatabase(writes);
    const errors: string[] = [];
    const originalError = console.error;
    console.error = (...parts: unknown[]) => errors.push(parts.join(" "));

    try {
      await syncDailyEt0(database, async (input) => {
        assert.equal(new URL(String(input)).pathname, "/v1/archive");
        return response({}, 503);
      }, new Date("2026-11-29T12:00:00.000Z"), async () => ({ latitude: 30, longitude: 31 }));
    } finally {
      console.error = originalError;
    }

    assert.equal(writes.length, 0);
    assert.match(errors[0], /farm-default.*HTTP 503/);
  });
});
