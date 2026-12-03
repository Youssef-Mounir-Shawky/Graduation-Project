"""
NileGuard gateway -> cloud link (Module 2: G4 upload, G5 valve sync).

THE WHOLE CONTRACT (details: Current/cloud_contract/README.md)

  UP    POST {cloud_url}/api/gateway/readings      header  X-Api-Key: <api_key>
        {"gateway_id": "gw-1", "readings": [ {packet fields as numbers + received_at}, ... ]}

  DOWN  GET  {cloud_url}/api/gateway/valves        header  X-Api-Key: <api_key>
        {"data": {"valves": [{"node_id": 1, "state": "on"}, ...]}}

  Gateway rule: any 2xx = delivered, delete from the queue.  Anything else
  (no internet, 401, 500, timeout ...) = keep it and try again later.

Each reading carries seq_epoch (see _epoch) so the server can order readings
across node reboots.  The backend maps LoRa node 1 to its node "lora-1", ignores duplicates and
unknown nodes, and decides everything else.  The Pi needs only cloud_url + api_key.

  * Every reading is saved in a SQLite outbox on the Pi first, uploaded
    oldest-first in batches.  Outage = readings wait.  Nothing is dropped.
  * One reading per node every `send_every_s` (default 60 s) goes up; ALL
    readings still go to the local CSV.  A valve change is always sent.
  * Standard library only.  These threads never touch the radio: valve
    commands are queued for the main loop, same as web-page buttons.
"""

import datetime
import json
import shutil
import socket
import sqlite3
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HTTP_TIMEOUT_S = 30      # Render free tier + Neon sleep when idle: the first request can be slow
BACKOFF_MAX_S = 60
BATCH = 50
# packet fields sent as numbers; anything else (rst=POWERON, zone=A) stays text
INT_FIELDS = ("node_id", "seq", "boots", "moisture", "valve", "up", "bo", "wdt", "battery_mv",
              "rssi", "lost_before_this")
FLOAT_FIELDS = ("moist_pct", "temp", "humidity", "snr")
SKIP_FIELDS = ("time",)  # local-time CSV column, replaced by received_at (UTC)
EPOCH_START = 1_767_225_600   # 2026-01-01 UTC; seq_epoch = minutes since then


def utc_iso():
    d = datetime.datetime.now(datetime.timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


def _num(v, kind):
    """'27.40' -> 27.4 ;  '-999' (sensor failed) / '' / junk -> None"""
    try:
        x = kind(float(v))
    except (TypeError, ValueError):
        return None
    return None if x == -999 else x


def clock_synced():
    """The Pi Zero has no clock battery: until NTP syncs, its time is wrong.
    Then we leave received_at out and the server uses its own time."""
    if not shutil.which("timedatectl"):
        return True                                    # a PC: trust its clock
    try:
        return subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                              capture_output=True, text=True, timeout=5).stdout.strip() == "yes"
    except Exception:
        return True


def packet_to_json(f, synced, epoch):
    """Parsed LoRa packet (all strings) -> the JSON object we upload."""
    out = {"seq_epoch": epoch}
    for k, v in f.items():
        if k in SKIP_FIELDS:
            continue
        if k in INT_FIELDS:
            out[k] = _num(v, int)
        elif k in FLOAT_FIELDS:
            out[k] = _num(v, float)
        else:
            out[k] = v
    if synced:
        out["received_at"] = utc_iso()
    return out


def load_config(path):
    """-> config dict, or None when the file doesn't exist (cloud upload off)."""
    p = Path(path)
    if not p.exists():
        return None
    cfg = json.loads(p.read_text(encoding="utf-8"))
    for k in ("cloud_url", "api_key"):
        if not cfg.get(k):
            raise ValueError(f"{p.name}: '{k}' is missing")
    cfg["cloud_url"] = cfg["cloud_url"].rstrip("/")
    cfg.setdefault("gateway_id", socket.gethostname())
    cfg.setdefault("send_every_s", 60)
    cfg.setdefault("valve_sync", True)
    cfg.setdefault("valve_lease_s", 300)
    cfg.setdefault("poll_seconds", 10)
    cfg.setdefault("min_auto_switch_s", 60)
    return cfg


class CloudLink:
    def __init__(self, cfg, db_path, log, queue_cmd=None, node_valve=None):
        """log(text, level)                 print + show on the Pi web page
        queue_cmd(action, lora_id, arg)     hand a valve command to the radio loop
        node_valve(lora_id) -> '0'/'1'/None what the node last REPORTED"""
        self.cfg, self.log = cfg, log
        self.queue_cmd, self.node_valve = queue_cmd, node_valve
        self.db_lock = threading.Lock()
        self.db = sqlite3.connect(str(db_path), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, "
                        "body TEXT NOT NULL, created REAL NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS epochs(node TEXT PRIMARY KEY, epoch INTEGER NOT NULL)")
        self.db.commit()
        self.wake = threading.Event()
        self.last_sent = {}                 # node -> (time, valve) of the last reading queued
        self.synced, self.synced_checked = True, 0
        self.valve_memory = {}              # node -> {"on_sent": t, "off_sent": t}
        self.warned_unknown = set()
        self.epochs = {}                    # node -> [epoch, last_seq, last_boots]
        self.dup_warned = 0
        self.status = {"online": None, "last_ok": None, "last_error": None,
                       "uploaded": 0, "duplicates": 0, "valve_sync": cfg["valve_sync"]}

    # ------------------------------------------------------------ used by the gateway
    def start(self):
        threading.Thread(target=self._uploader, daemon=True, name="cloud-up").start()
        if self.cfg["valve_sync"] and self.queue_cmd:
            threading.Thread(target=self._valve_sync, daemon=True, name="cloud-valves").start()
        self.log(f"cloud link ON -> {self.cfg['cloud_url']} (1 reading/node every "
                 f"{self.cfg['send_every_s']} s, valve sync {'ON' if self.cfg['valve_sync'] else 'off'}, "
                 f"{self.backlog()} queued from before)")

    def enqueue_reading(self, f):
        """f = parsed reading packet (strings) from the radio loop."""
        node = f.get("node_id")
        if node is None or "seq" not in f:
            return
        now = time.time()
        last_t, last_valve = self.last_sent.get(node, (0, None))
        if now - last_t < self.cfg["send_every_s"] and f.get("valve") == last_valve:
            return                                     # rate limit - the CSV still has it
        epoch = self._epoch(node, f)
        self.last_sent[node] = (now, f.get("valve"))
        if now - self.synced_checked > 60:
            self.synced, self.synced_checked = clock_synced(), now
        with self.db_lock:
            self.db.execute("INSERT INTO outbox(body, created) VALUES(?,?)",
                            (json.dumps(packet_to_json(f, self.synced, epoch)), now))
            self.db.commit()
        self.wake.set()

    def _epoch(self, node, f):
        """seq restarts at 1 when an ESP32 reboots (and most sketches don't send
        boots), so the server could not tell new readings from old ones.  The
        Pi gives every node an always-rising seq_epoch instead: minutes since
        2026 when the gateway first hears it, bumped whenever the node reboots
        (seq went down or boots changed).  Server: order = seq_epoch*1e6 + seq.
        Needs no firmware change; the last epoch is saved in outbox.db."""
        seq, boots = _num(f.get("seq"), int) or 0, f.get("boots")
        st = self.epochs.get(node)
        if st is None or seq <= st[1] or boots != st[2]:
            if st is None:                                   # first packet since the gateway started
                with self.db_lock:
                    row = self.db.execute("SELECT epoch FROM epochs WHERE node=?", (node,)).fetchone()
                prev = row[0] if row else -1
            else:
                prev = st[0]
            epoch = max(int((time.time() - EPOCH_START) // 60), prev + 1)
            st = [epoch, seq, boots]
            self.epochs[node] = st
            with self.db_lock:                               # saved: a Pi restart can't reuse it
                self.db.execute("INSERT OR REPLACE INTO epochs(node, epoch) VALUES(?,?)", (node, epoch))
                self.db.commit()
        st[1] = seq
        return st[0]

    def backlog(self):
        with self.db_lock:
            return self.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def snapshot(self):
        return dict(self.status, queued=self.backlog(), url=self.cfg["cloud_url"],
                    clock_synced=self.synced)

    # ------------------------------------------------------------ HTTP
    def _http(self, method, path, body=None):
        """-> (status, data).  status 0 = no answer (no internet / DNS / timeout)."""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.cfg["cloud_url"] + path, data=data, method=method)
        req.add_header("X-Api-Key", self.cfg["api_key"])
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:
                raw = r.read()
                return r.status, (json.loads(raw).get("data") if raw else None)
        except urllib.error.HTTPError as e:
            try:
                return e.code, (json.loads(e.read() or b"{}").get("error") or {})
            except ValueError:
                return e.code, {}
        except Exception as e:
            return 0, {"message": f"{type(e).__name__}: {e}"}

    def _mark(self, ok, err=None):
        was = self.status["online"]
        self.status["online"] = ok
        if ok:
            self.status["last_ok"], self.status["last_error"] = utc_iso(), None
            if was is False:
                self.log(f"cloud link BACK - uploading {self.backlog()} queued reading(s)", "ok")
        elif err != self.status["last_error"]:
            self.status["last_error"] = err
            self.log(f"cloud: {err} - readings stay queued on the Pi", "bad")

    @staticmethod
    def _why(status, data):
        if status == 0:
            return f"no connection ({(data or {}).get('message')})"
        hint = " - check api_key in cloud_config.json" if status == 401 else ""
        return f"HTTP {status} {(data or {}).get('code', '')} {(data or {}).get('message', '')}{hint}".strip()

    # ------------------------------------------------------------ uploader (G4)
    def _upload_batch(self):
        """True = sent a batch (maybe more waiting), False = queue empty."""
        with self.db_lock:
            rows = self.db.execute("SELECT id, body FROM outbox ORDER BY id LIMIT ?", (BATCH,)).fetchall()
        if not rows:
            return False
        status, data = self._http("POST", "/api/gateway/readings", {
            "gateway_id": self.cfg["gateway_id"], "readings": [json.loads(b) for _, b in rows]})
        if not 200 <= status < 300:
            self._mark(False, self._why(status, data))
            raise _Backoff()
        with self.db_lock:
            self.db.executemany("DELETE FROM outbox WHERE id=?", [(i,) for i, _ in rows])
            self.db.commit()
        self._mark(True)
        data = data or {}
        self.status["uploaded"] += data.get("stored", 0)
        self.status["duplicates"] += data.get("duplicates", 0)
        if data.get("duplicates") and time.time() - self.dup_warned > 600:
            self.dup_warned = time.time()
            self.log(f"cloud ignored {data['duplicates']} reading(s) as already-seen. Normal right after "
                     f"an outage; if it keeps happening, a node's seq is going backwards", "warn")
        for n in data.get("unknown_nodes", []):
            if n not in self.warned_unknown:
                self.warned_unknown.add(n)
                self.log(f"cloud does not know LoRa node {n} yet - ask the backend team to add "
                         f"node 'lora-{n}' to a zone (its readings are only in the Pi CSV until then)", "warn")
        return True

    def _uploader(self):
        delay = 2
        while True:
            try:
                while self._upload_batch():
                    delay = 2
                self.wake.wait(5)
                self.wake.clear()
            except _Backoff:
                time.sleep(delay)
                delay = min(delay * 2, BACKOFF_MAX_S)
            except Exception as e:                       # never let the thread die
                self.log(f"cloud uploader error: {e}", "bad")
                time.sleep(5)

    # ------------------------------------------------------------ valve sync (G5)
    def _valve_sync(self):
        """The cloud says per node 'on' or 'off'; the gateway makes the real valve
        match.  'on' goes out with a LEASE (valve_lease_s) refreshed at half-lease,
        so if the Pi or the internet dies the node's own timer closes the valve."""
        lease = int(self.cfg["valve_lease_s"])
        while True:
            try:
                status, data = self._http("GET", "/api/gateway/valves")
                if not 200 <= status < 300:
                    if self.status["online"] is not False:       # uploader may have said it already
                        self._mark(False, "valve sync: " + self._why(status, data))
                elif self.backlog() <= 3:          # with a backlog the cloud is deciding on old data
                    self._mark(True)
                    for v in (data or {}).get("valves", []):
                        if v.get("state") in ("on", "off") and v.get("node_id") is not None:
                            self._reconcile(str(v["node_id"]), v["state"], v.get("mode"), lease)
            except Exception as e:
                self.log(f"valve sync error: {e}", "bad")
            time.sleep(self.cfg["poll_seconds"])

    def _reconcile(self, node, want, mode, lease):
        mem = self.valve_memory.setdefault(node, {"on_sent": 0, "off_sent": 0, "flipped": 0})
        is_on = self.node_valve(node) == "1" if self.node_valve else False
        now = time.time()
        flip = (want == "on") != is_on
        # Protect the relay + power supply: an AUTOMATIC decision may not flip the
        # same valve more than once per min_auto_switch_s (the server's threshold can
        # chatter around the trigger).  A farmer's MANUAL command always goes at once.
        if flip and mode != "manual" and now - mem["flipped"] < self.cfg["min_auto_switch_s"]:
            return
        if flip:
            mem["flipped"] = now
        if want == "on" and (not is_on or now - mem["on_sent"] > lease / 2):
            if now - mem["on_sent"] > 15:                  # don't spam the radio
                mem["on_sent"] = now
                self.queue_cmd("on", node, str(lease))
        elif want == "off" and is_on and now - mem["off_sent"] > 15:
            mem["off_sent"], mem["on_sent"] = now, 0
            self.queue_cmd("off", node, None)


class _Backoff(Exception):
    pass
