import type { Pool } from "pg";
import { config } from "../config.js";
import { openMeteoWeatherService } from "./weatherService.js";

const syncIntervalMs = 6 * 60 * 60 * 1000;
const dailyEt0Variable = "et0_fao_evapotranspiration";
const farmLocationId = "farm-default";

interface FarmLocation {
  latitude: number;
  longitude: number;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Unknown error.";
}

async function resolveFarmLocation(): Promise<FarmLocation> {
  const locations = await openMeteoWeatherService.listLocations();
  const location = locations.find(({ id }) => id === config.weatherDefaultLocation);
  if (!location) {
    throw new Error(`Configured weather location '${config.weatherDefaultLocation}' was not resolved.`);
  }
  return { latitude: location.latitude, longitude: location.longitude };
}

function dateRange(now: Date): { startDate: string; endDate: string } {
  const end = new Date(now);
  end.setUTCHours(0, 0, 0, 0);
  end.setUTCDate(end.getUTCDate() - 1);
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - 29);
  return {
    startDate: start.toISOString().slice(0, 10),
    endDate: end.toISOString().slice(0, 10),
  };
}

async function fetchDailyEt0(
  location: FarmLocation,
  fetcher: typeof fetch,
  now: Date,
): Promise<Array<[string, number]>> {
  const { startDate, endDate } = dateRange(now);
  const parameters = new URLSearchParams({
    latitude: String(location.latitude),
    longitude: String(location.longitude),
    daily: dailyEt0Variable,
    start_date: startDate,
    end_date: endDate,
    timezone: "auto",
  });
  const url = config.weatherProxyUrl
    ? `${config.weatherProxyUrl}/archive?${parameters.toString()}`
    : `https://archive-api.open-meteo.com/v1/archive?${parameters.toString()}`;
  const response = await fetcher(url, {
    signal: AbortSignal.timeout(config.weatherRequestTimeoutMs),
    ...(config.weatherProxyUrl
      ? { headers: { Authorization: `Bearer ${config.weatherProxyToken}` } }
      : {}),
  });
  if (!response.ok) {
    throw new Error(`Open-Meteo archive API returned HTTP ${response.status}.`);
  }

  let payload: unknown;
  try {
    payload = await response.json() as unknown;
  } catch {
    throw new Error("Open-Meteo returned invalid JSON.");
  }
  if (!isRecord(payload) || !isRecord(payload.daily)) {
    throw new Error("Open-Meteo returned an incomplete daily ET₀ response.");
  }
  const times = payload.daily.time;
  const values = payload.daily[dailyEt0Variable];
  if (!Array.isArray(times) || !Array.isArray(values) || times.length === 0 || times.length !== values.length) {
    throw new Error("Open-Meteo returned an incomplete daily ET₀ response.");
  }

  return times.flatMap((day, index): Array<[string, number]> => {
    const dayTimestamp = typeof day === "string" ? Date.parse(`${day}T00:00:00.000Z`) : Number.NaN;
    if (typeof day !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(day)
      || !Number.isFinite(dayTimestamp)
      || new Date(dayTimestamp).toISOString().slice(0, 10) !== day) {
      throw new Error("Open-Meteo returned an invalid daily date.");
    }
    const et0 = values[index];
    if (et0 === null) return [];
    if (typeof et0 !== "number" || !Number.isFinite(et0) || et0 < 0) {
      throw new Error("Open-Meteo returned an invalid daily ET₀ value.");
    }
    return [[`${day}T00:00:00.000Z`, et0]];
  });
}

export async function syncDailyEt0(
  database: Pool,
  fetcher: typeof fetch = fetch,
  now = new Date(),
  locationResolver: () => Promise<FarmLocation> = resolveFarmLocation,
): Promise<void> {
  try {
    const location = await locationResolver();
    const dailyValues = await fetchDailyEt0(location, fetcher, now);
    if (!dailyValues.length) return;

    const parameters: unknown[] = [];
    const rows = dailyValues.map(([measuredAt, et0]) => {
      const offset = parameters.length;
      parameters.push(farmLocationId, measuredAt, et0);
      return `($${offset + 1}, $${offset + 2}, $${offset + 3})`;
    });
    await database.query(
      `INSERT INTO nileguard.daily_et0 (location_id, measured_at, et0_mm)
       VALUES ${rows.join(", ")}
       ON CONFLICT (location_id, measured_at) DO UPDATE SET
         et0_mm = EXCLUDED.et0_mm,
         fetched_at = now()`,
      parameters,
    );
  } catch (error) {
    console.error(`Daily FAO-56 ET₀ update failed for ${farmLocationId}: ${errorMessage(error)}`);
  }
}

export function startDailyEt0Sync(database: Pool): () => Promise<void> {
  let activeRun: Promise<void> | undefined;
  const run = () => {
    if (activeRun) return;
    activeRun = syncDailyEt0(database)
      .catch((error: unknown) => {
        console.error(`Daily FAO-56 ET₀ sync could not load the default weather location: ${errorMessage(error)}`);
      })
      .finally(() => {
        activeRun = undefined;
      });
  };

  run();
  const timer = setInterval(run, syncIntervalMs);
  timer.unref();
  return async () => {
    clearInterval(timer);
    await activeRun;
  };
}
