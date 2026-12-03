# NileGuard: how the gateway talks to the cloud

> Gateway code: [`gateway/`](../gateway). Backend endpoints: [`server/src/http/gatewayRoutes.ts`](../server/src/http/gatewayRoutes.ts).

**Module 2 (gateway) ↔ Module 3/4 (backend + dashboard). Agreed format, December 2026.**

Design rule: **the hardware side stays as simple as possible.** The ESP32 firmware does not change.
The Pi forwards what the node sends. The backend handles mapping, duplicates and decisions.

There are only two endpoints. Both use one shared key in a header.

---

## 1. Readings go UP

```
POST /api/gateway/readings
X-Api-Key: <GATEWAY_API_KEY>
Content-Type: application/json
```

```json
{
  "gateway_id": "nileguard-gw",
  "readings": [
    {
      "node_id": 1,
      "zone": "A",
      "seq": 57,
      "seq_epoch": 485420,
      "boots": 3,
      "moist_pct": 19.0,
      "moisture": 812,
      "temp": 27.4,
      "humidity": 49.1,
      "valve": 0,
      "rst": "POWERON",
      "up": 570,
      "bo": 0,
      "wdt": 0,
      "rssi": -71,
      "snr": 9.5,
      "lost_before_this": 0,
      "received_at": "2026-12-03T20:24:26.687Z"
    }
  ]
}
```

This is the node's LoRa packet (`node_id=1,zone=A,moisture=812,moist_pct=19,...`) turned into JSON numbers,
plus what the Pi adds (`rssi`, `snr`, `received_at`).

| Field | Meaning |
|---|---|
| `node_id` | LoRa node number (1, 2, 3, ...) |
| `seq` | Node's packet counter. **Restarts at 1 every time the ESP32 reboots** |
| `seq_epoch` | Added by the Pi. It only ever goes up for a node (it's raised on each node reboot). **Order readings by `seq_epoch × 1,000,000 + seq`** |
| `moist_pct` | Soil moisture % (calibrated on the node). `moisture` is the raw ADC value 0-4095 |
| `temp`, `humidity` | DHT22 °C and %RH. **`null` = the sensor failed on that reading** |
| `valve` | 1 = relay is ON right now (what the node *actually* did, not what it was asked) |
| `received_at` | UTC time the Pi heard the packet. **Left out** if the Pi's clock isn't synced yet; then use server time |
| everything else | Diagnostics (`boots`, `rst`, `up`, `rssi`, ...). Store or ignore, your choice. Not every node sketch sends them all |

- A batch holds up to 50 readings. After an outage it is oldest first.
- By default, the Pi uploads **1 reading per node every 60 s**, plus immediately when the valve changes.
  Every reading (every 10 s) stays in the Pi's own CSV.
- Battery voltage is not measured yet, so `battery_mv` is missing. Treat it as unknown, not as a dead battery.

**Answer:** any `2xx`, for example:

```json
{ "data": { "stored": 1, "duplicates": 0, "unknown_nodes": [], "invalid": 0 } }
```

### The only rule the gateway follows

| You answer | The gateway does |
|---|---|
| **2xx** | Done. Deletes those readings from its queue. |
| **anything else** (401, 500, timeout, no internet) | Keeps them and retries later (2 s → 60 s backoff). **Nothing is lost.** |

So **don't reject a whole batch because of one bad reading.** Skip it and answer 2xx.
Only return non-2xx for "try again later" problems: database down, wrong key.

## 2. Valve state comes DOWN

The Pi is behind a phone hotspot, so the cloud can't call it. The Pi asks every 10 s:

```
GET /api/gateway/valves
X-Api-Key: <GATEWAY_API_KEY>
```

```json
{ "data": { "valves": [ { "node_id": 1, "state": "on",  "mode": "manual" },
                        { "node_id": 2, "state": "off", "mode": "automatic" } ] } }
```

Return the state **you want** each valve to be in. The gateway makes the real valve match it:

- **`on`**: the Pi tells the node "ON for 5 minutes" and repeats that every 2.5 minutes while you keep saying `on`.
  If the internet, the Pi or the server dies, **the node closes the valve by itself within 5 min.** That's the safety.
- **`off`**: the Pi closes it.
- The real result comes back in the next reading's `valve` field. The dashboard should show *that* field. If the dashboard wants `on`
  and readings keep saying `valve: 0`, the valve or node is stuck. Show an alert.
- **Protecting the relay:** when `mode` is `automatic`, the gateway won't flip the same valve more than once a minute.
  `manual` (the farmer's button) always goes through immediately.

That's the whole contract.

---

## 3. What the backend team does (one-time, about 10 minutes)

The implementation is already in this branch (`gateway-integration`): `server/src/http/gatewayRoutes.ts` (new),
plus 1 line each in `server/src/config.ts` and `server/src/app.ts`. All 27 existing tests still pass.

**Do these in this order.** In production the server refuses to start if `GATEWAY_API_KEY` is missing or short,
and that would take the dashboard down too.

1. **First**, set the environment variable **`GATEWAY_API_KEY`** on Render to a long random string (32+ characters).
   Send it to the hardware team privately, not in the group chat or the repo.
2. **Then** merge this branch and deploy.
3. For each physical node, create a node whose id is **`lora-<number>`** in the zone it waters:
   `POST /api/nodes  { "id": "lora-1", "zone_id": "<zone>", "gateway_id": "gateway-demo" }` (admin).
   Until that node exists, its readings are skipped and returned in `unknown_nodes`. The Pi warns once.

What the new code does for you:
- It maps LoRa `node_id` 1 → node `lora-1` → its zone.
- It orders readings by `seq_epoch × 1,000,000 + seq`, so a node reboot never looks like old data.
- It treats a reading it has already seen as a duplicate (`duplicates`), not an error, because retries after an outage are normal.
- It runs your decision engine **once per zone per batch**, on the newest reading, not once per row of a backlog.
- The existing `/api/readings` with JWT node tokens is untouched. The dashboard keeps working as before.

### Requests from Module 2 (your side, not blocking)
1. **Hysteresis in auto mode.** Right now auto turns the valve on below 35% and off at 35%, so near the threshold it
   would flip every reading. Please switch off at the target minimum (40%) instead of at the trigger. The gateway's 1-minute guard
   is only a safety net.
2. **Show `valve` from readings** on the dashboard as the *actual* valve state, next to the desired state.
3. **`battery_mv` nullable** when we add battery measurement later. Until then it's missing, which the new code stores as `0`.

## 4. What the hardware side does

On the Pi, create `~/nileguard/cloud_config.json`:

```json
{ "cloud_url": "https://YOUR-API.onrender.com", "api_key": "<GATEWAY_API_KEY>" }
```

Restart `nileguard_gateway.py`. That's all. Without this file the gateway runs exactly as before (CSV + local web page only).

> **Bench work (battery/power debugging):** with valve sync on, the cloud controls the relay, and the Pi page's ON/OFF buttons
> get undone within ~10 s. While debugging power, add `"valve_sync": false` so only you switch the relay.
Optional keys: `send_every_s` (60), `valve_sync` (true), `valve_lease_s` (300), `poll_seconds` (10), `min_auto_switch_s` (60).

## 5. Testing without any hardware (either team)

```powershell
# terminal 1 - the backend (this branch). Locally the key defaults to
#   local-only-change-this-gateway-key  -> put that in gateway/cloud_config.json
npm run dev
# terminal 2 - the gateway on any laptop, 3 simulated nodes, no Pi, no LoRa
python gateway/nileguard_gateway.py --fake 3 --cloud-config gateway/cloud_config.json --data-dir gateway/gwtest
```

`--fake` simulates nodes in the exact firmware format. It includes lost packets, DHT failures, and nodes that answer valve commands.
Open `http://localhost:8080` for the gateway page. It shows the cloud status: online, readings queued, readings uploaded.

**Use a local or test database for this, not the shared Neon one.** Fake readings are stored as `data_source = gateway`.

Tested on 2026-12-03 against the team's real server code running **in-memory** (not yet against Neon/Render):

| Test | Result |
|---|---|
| Readings from nodes 1 and 2 stored in the right zones | ✅ |
| Node 3 not registered yet | ✅ skipped, warned once, other nodes unaffected |
| Server down for a while, gateway restarted meanwhile | ✅ 10 queued, all uploaded after reconnect, 0 lost |
| Dashboard override ON / OFF | ✅ valve followed within ~1-3 s |
| Lease refresh while ON | ✅ every 15 s with a 30 s test lease |
| Automatic mode near the threshold | ✅ limited to 1 flip/min (it was flipping every few seconds) |
| Node reboots and seq restarts at 1, gateway restarted right after | ✅ all new readings stored, none lost as "duplicates" |
| Existing backend test suite | ✅ 27/27 pass |
