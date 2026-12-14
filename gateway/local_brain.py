"""NileGuard gateway - local memory (G6) and local irrigation rule (G8).

Standard library only (sqlite3, json). Used by nileguard_gateway.py; only the
gateway's MAIN LOOP calls into this module, so one thread owns the database.

G6  Registry   - every node this gateway has heard: zone, first/last seen,
                 last battery/RSSI/boot, and its control MODE. Survives restarts
                 (registry.db in the data dir). The web page lists nodes from here
                 right after a restart, and the main loop uses last_seen to flag
                 nodes that went silent (input for G9 later).

G8  LocalRule  - "soil below X% -> open, above Y% -> close", running on the Pi
                 with no cloud. Deliberately simple and deliberately careful:
                   * OFF unless local_rules.json says "enabled": true
                   * acts only on nodes whose mode is "automatic"; any manual
                     ON/OFF (web, keyboard) switches that node back to "manual"
                     -> manual always wins, same rule as the backend's valve modes
                   * hysteresis (open below on_below_pct, close above off_above_pct)
                   * every ON carries dur=max_on_s, so the NODE shuts the valve by
                     itself even if the gateway dies mid-irrigation
                   * min_off_s between closing and re-opening (protects valve/relay)
                   * skips readings whose raw value sits at the ADC limits
                     (0 / 4095 = disconnected or shorted sensor, not soil)
                   * never runs while cloud valve sync controls the valves
                     (two controllers would fight); G9 will switch over on a
                     real cloud outage
"""
import json
import sqlite3
import time
from pathlib import Path

MODES = ("manual", "automatic")
SILENT_AFTER_S = 60          # node sends every 10 s; 60 s of silence = 5+ missed packets
RAW_STUCK_LOW, RAW_STUCK_HIGH = 5, 4090


class Registry:
    def __init__(self, path):
        self.db = sqlite3.connect(str(path))
        self.db.execute("""CREATE TABLE IF NOT EXISTS nodes (
            node_id    TEXT PRIMARY KEY,
            zone       TEXT,
            mode       TEXT NOT NULL DEFAULT 'manual',
            first_seen REAL,
            last_seen  REAL,
            last_rssi  INTEGER,
            battery_mv INTEGER,
            boots      INTEGER,
            mac        TEXT UNIQUE)""")
        self.db.commit()

    def all(self):
        cur = self.db.execute("SELECT node_id, zone, mode, first_seen, last_seen, last_rssi, battery_mv, boots, mac "
                              "FROM nodes ORDER BY CAST(node_id AS INTEGER)")
        keys = [d[0] for d in cur.description]
        return [dict(zip(keys, row)) for row in cur.fetchall()]

    def get(self, node_id):
        for n in self.all():
            if n["node_id"] == str(node_id):
                return n
        return None

    def seen(self, node_id, fields, rssi):
        """Record a reading. `fields` = the parsed packet (strings)."""
        t = time.time()

        def as_int(v):
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
        mv = as_int(fields.get("battery_mv"))
        self.db.execute("""INSERT INTO nodes (node_id, zone, first_seen, last_seen, last_rssi, battery_mv, boots)
                           VALUES (?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(node_id) DO UPDATE SET
                             zone = COALESCE(excluded.zone, nodes.zone),
                             last_seen = excluded.last_seen,
                             last_rssi = excluded.last_rssi,
                             battery_mv = CASE WHEN excluded.battery_mv > 0 THEN excluded.battery_mv
                                               ELSE nodes.battery_mv END,
                             boots = COALESCE(excluded.boots, nodes.boots)""",
                        (str(node_id), fields.get("zone"), t, t, as_int(rssi), mv, as_int(fields.get("boots"))))
        self.db.commit()

    def set_mode(self, node_id, mode):
        if mode not in MODES:
            raise ValueError(mode)
        t = time.time()
        self.db.execute("""INSERT INTO nodes (node_id, mode, first_seen) VALUES (?, ?, ?)
                           ON CONFLICT(node_id) DO UPDATE SET mode = excluded.mode""", (str(node_id), mode, t))
        self.db.commit()

    def mode(self, node_id):
        n = self.get(node_id)
        return n["mode"] if n else "manual"


def load_rules(path):
    """local_rules.json -> dict, or a disabled default when the file is missing."""
    p = Path(path)
    if not p.exists():
        return {"enabled": False, "nodes": {}, "_why": f"{p.name} not found"}
    cfg = json.loads(p.read_text(encoding="utf-8"))
    cfg.setdefault("enabled", False)
    cfg.setdefault("nodes", {})
    for node, r in cfg["nodes"].items():
        for k in ("on_below_pct", "off_above_pct"):
            if k not in r:
                raise ValueError(f"local_rules.json node {node}: missing {k}")
        if not r["on_below_pct"] < r["off_above_pct"]:
            raise ValueError(f"local_rules.json node {node}: on_below_pct must be < off_above_pct (hysteresis)")
        r.setdefault("max_on_s", 600)
        r.setdefault("min_off_s", 900)
        r["max_on_s"] = max(10, min(int(r["max_on_s"]), 1800))   # node firmware caps at 1800 s anyway
    return cfg


class LocalRule:
    def __init__(self, cfg, registry, queue_cmd, event, cloud_controls_valves):
        self.cfg = cfg
        self.reg = registry
        self.queue_cmd = queue_cmd                       # (action, node, arg) -> main loop issues it
        self.event = event
        self.cloud_controls_valves = cloud_controls_valves   # () -> bool
        self.last_off = {}                               # node -> time the rule (or node) closed the valve
        self.warned = set()

    def _warn_once(self, key, text):
        if key not in self.warned:
            self.warned.add(key)
            self.event(text, "warn")

    def status(self, node_id):
        """Short text for the web page."""
        if not self.cfg.get("enabled"):
            return "local rule disabled (" + self.cfg.get("_why", "enabled=false in local_rules.json") + ")"
        r = self.cfg["nodes"].get(str(node_id))
        if not r:
            return "no local rule for this node"
        if self.cloud_controls_valves():
            return "local rule paused: cloud valve sync is in control"
        return (f"local rule: open below {r['on_below_pct']}%, close above {r['off_above_pct']}%, "
                f"max {r['max_on_s']} s on, {r['min_off_s']} s rest")

    def on_reading(self, node_id, f):
        node = str(node_id)
        if not self.cfg.get("enabled") or self.reg.mode(node) != "automatic":
            return
        r = self.cfg["nodes"].get(node)
        if not r:
            return self._warn_once(("norule", node), f"node {node} is in automatic mode but local_rules.json "
                                                     f"has no thresholds for it - nothing will happen")
        if self.cloud_controls_valves():
            return self._warn_once("cloud", "local rule paused: cloud valve sync is controlling the valves")
        try:
            raw, pct = int(f["moisture"]), int(f["moist_pct"])
        except (KeyError, ValueError):
            return
        if raw <= RAW_STUCK_LOW or raw >= RAW_STUCK_HIGH:
            return self._warn_once(("stuck", node), f"local rule skipping node {node}: soil raw {raw} is at the "
                                                    f"sensor's limit (disconnected/shorted?), not trusting it")
        self.warned.discard(("stuck", node))
        valve_on = f.get("valve") == "1"
        now = time.time()
        if not valve_on and pct < r["on_below_pct"]:
            rest = now - self.last_off.get(node, 0)
            if rest < r["min_off_s"]:
                return
            self.event(f"AUTO (local rule): node {node} soil {pct}% < {r['on_below_pct']}% -> valve ON for up to "
                       f"{r['max_on_s']} s", "ok")
            self.queue_cmd("on", node, str(r["max_on_s"]))
        elif valve_on and pct > r["off_above_pct"]:
            self.event(f"AUTO (local rule): node {node} soil {pct}% > {r['off_above_pct']}% -> valve OFF", "ok")
            self.queue_cmd("off", node, None)
            self.last_off[node] = now
        elif not valve_on and node not in self.last_off:
            self.last_off[node] = 0

    def valve_closed(self, node_id):
        """The node reported valve=0 after being on (auto-off timer or command)."""
        self.last_off[str(node_id)] = time.time()
