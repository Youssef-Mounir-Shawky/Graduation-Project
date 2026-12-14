#!/usr/bin/env python3
"""
NileGuard - Raspberry Pi Zero W LoRa GATEWAY (SX1278, 433 MHz)

Receives reading packets from the ESP32 field node, prints them with signal
strength, catches lost packets (seq gaps) and node reboots (brownouts!), logs
everything to CSV, lets you switch the node's relay, and serves a live web
page you can open from the laptop or a phone on the same Wi-Fi/hotspot:

    http://nileguard-gw.local:8080

Run:
    python3 nileguard_gateway.py             # gateway + web page on port 8080
    python3 nileguard_gateway.py --check     # only test the SPI wiring, then exit
    python3 nileguard_gateway.py --port 9000 # web page on another port
    python3 nileguard_gateway.py --no-web    # terminal only
    python3 nileguard_gateway.py --fake 2    # NO radio: 2 simulated nodes (G2 mock
                                             # traffic - also runs on a Windows laptop)

Cloud upload (G4/G5): put cloud_config.json next to this script (copy
cloud_config.example.json).  No file = cloud off, everything else unchanged.
Contract with the backend team: Current/cloud_contract/README.md

Keyboard commands while it runs (type and press Enter):
    on 1 30    -> relay ON on node 1 for 30 s (auto-OFF after that; default 60 s)
    off 1      -> relay OFF
    read 1     -> ask node 1 for a reading right now
    ping 1     -> link test: node blinks its blue LED 3x and answers "pong"
    mode 1 3   -> (only for NileGuard_Node_AllInOne) switch its test mode
    stats / help / quit

Works with these ESP32 sketches:
    NileGuard_Battery_PiTest  (headless, battery - relay always under Pi control)
    NileGuard_Node_AllInOne   (menu sketch - relay obeys the Pi only in mode 3)

Wiring (SX1278 -> Pi PHYSICAL pin numbers):
    VCC  -> 1  (3.3V)  NEVER 2 or 4 (5V kills the module)
    GND  -> 6
    MOSI -> 19 (GPIO10)     MISO -> 21 (GPIO9)     SCK -> 23 (GPIO11)
    NSS  -> 24 (GPIO8/CE0)  RST  -> 15 (GPIO22)    DIO0 -> 11 (GPIO17)
    Antenna attached BEFORE power.

Radio settings MUST match the ESP32:
    433 MHz, SF7, BW 125 kHz, CR 4/5, sync word 0x12, preamble 8, CRC on.

Only needs python3-spidev (apt) and the Python standard library.
"""

import argparse
import collections
import csv
import datetime
import json
import os
import queue
import select
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import random

spidev = None            # imported only when the real radio is used (not with --fake)

# ----------------------------------------------------------------- settings
FREQ_HZ = 433_000_000
RST_BCM = 22                 # physical pin 15
SPI_BUS, SPI_DEV = 0, 0      # /dev/spidev0.0  (NSS on physical pin 24 / CE0)
ACK_TIMEOUT_S = 2.5          # wait this long for the node's answer before retrying
CMD_RETRIES = 3
WEB_PORT = 8080
REBOOT_AFTER_RELAY_S = 15    # a reboot this soon after a relay switch = probably power sag

DATA_DIR = Path.home() / "nileguard"
CSV_PATH = DATA_DIR / "readings.csv"
RAW_LOG = DATA_DIR / "packets.log"

# ----------------------------------------------------------------- SX127x registers
REG_FIFO, REG_OP_MODE = 0x00, 0x01
REG_FRF_MSB, REG_FRF_MID, REG_FRF_LSB = 0x06, 0x07, 0x08
REG_PA_CONFIG, REG_OCP, REG_LNA = 0x09, 0x0B, 0x0C
REG_FIFO_ADDR_PTR, REG_FIFO_TX_BASE, REG_FIFO_RX_BASE = 0x0D, 0x0E, 0x0F
REG_FIFO_RX_CURRENT, REG_IRQ_FLAGS, REG_RX_NB_BYTES = 0x10, 0x12, 0x13
REG_HOP_CHANNEL = 0x1C
REG_PKT_SNR, REG_PKT_RSSI = 0x19, 0x1A
REG_MODEM_CONFIG_1, REG_MODEM_CONFIG_2 = 0x1D, 0x1E
REG_PREAMBLE_MSB, REG_PREAMBLE_LSB, REG_PAYLOAD_LENGTH = 0x20, 0x21, 0x22
REG_MODEM_CONFIG_3 = 0x26
REG_DETECTION_OPTIMIZE, REG_DETECTION_THRESHOLD = 0x31, 0x37
REG_SYNC_WORD, REG_DIO_MAPPING_1, REG_VERSION, REG_PA_DAC = 0x39, 0x40, 0x42, 0x4D

LORA = 0x80
MODE_SLEEP, MODE_STDBY, MODE_TX, MODE_RX_CONT = 0x00, 0x01, 0x03, 0x05
IRQ_TX_DONE, IRQ_CRC_ERR, IRQ_RX_DONE = 0x08, 0x20, 0x40


class ResetPin:
    """Drives the SX1278 RST pin. Tries gpiozero, then the `pinctrl` tool.
    If neither works the module still runs (it resets itself at power-up)."""

    def __init__(self, bcm):
        self.bcm, self.dev, self.how = bcm, None, None
        try:
            from gpiozero import DigitalOutputDevice
            self.dev = DigitalOutputDevice(bcm, initial_value=True)
            self.how = "gpiozero"
        except Exception:
            if subprocess.run(["which", "pinctrl"], capture_output=True).returncode == 0:
                self.how = "pinctrl"

    def pulse(self):
        if self.how == "gpiozero":
            self.dev.off(); time.sleep(0.01); self.dev.on(); time.sleep(0.01)
        elif self.how == "pinctrl":
            subprocess.run(["pinctrl", "set", str(self.bcm), "op", "dl"]); time.sleep(0.01)
            subprocess.run(["pinctrl", "set", str(self.bcm), "op", "dh"]); time.sleep(0.01)
        else:
            print("   (no GPIO library found - skipping hardware reset, usually fine)")


class SX1278:
    def __init__(self):
        global spidev
        try:
            import spidev
        except ImportError:
            sys.exit("spidev missing. Run:  sudo apt install -y python3-spidev")
        self.spi = spidev.SpiDev()
        self.spi.open(SPI_BUS, SPI_DEV)
        self.spi.max_speed_hz = 1_000_000
        self.spi.mode = 0
        self.rst = ResetPin(RST_BCM)

    def r(self, addr):
        return self.spi.xfer2([addr & 0x7F, 0])[1]

    def w(self, addr, val):
        self.spi.xfer2([addr | 0x80, val & 0xFF])

    def mode(self, m):
        self.w(REG_OP_MODE, LORA | m)

    def version(self):
        return self.r(REG_VERSION)

    def init(self):
        self.rst.pulse()
        v = self.version()
        if v != 0x12:
            return v
        # LoRa mode can only be switched on while asleep
        self.w(REG_OP_MODE, MODE_SLEEP); time.sleep(0.01)
        self.mode(MODE_SLEEP); time.sleep(0.01)
        frf = (FREQ_HZ << 19) // 32_000_000
        self.w(REG_FRF_MSB, frf >> 16); self.w(REG_FRF_MID, frf >> 8); self.w(REG_FRF_LSB, frf)
        self.w(REG_FIFO_TX_BASE, 0); self.w(REG_FIFO_RX_BASE, 0)
        self.w(REG_LNA, self.r(REG_LNA) | 0x03)       # LNA boost
        self.w(REG_MODEM_CONFIG_1, 0x72)               # BW125, CR4/5, explicit header
        self.w(REG_MODEM_CONFIG_2, 0x74)               # SF7, CRC ON
        self.w(REG_MODEM_CONFIG_3, 0x04)               # auto AGC
        self.w(REG_PREAMBLE_MSB, 0); self.w(REG_PREAMBLE_LSB, 8)
        self.w(REG_SYNC_WORD, 0x12)
        self.w(REG_DETECTION_OPTIMIZE, 0xC3); self.w(REG_DETECTION_THRESHOLD, 0x0A)
        self.w(REG_PA_DAC, 0x84); self.w(REG_OCP, 0x2B); self.w(REG_PA_CONFIG, 0x8F)  # 17 dBm PA_BOOST
        self.w(REG_DIO_MAPPING_1, 0x00)                # DIO0 = RxDone
        self.mode(MODE_STDBY)
        self.start_rx()
        return v

    def start_rx(self):
        self.w(REG_FIFO_ADDR_PTR, 0)
        self.mode(MODE_RX_CONT)

    def poll(self):
        """Returns (bytes, rssi, snr, crc_ok, crc_present) or None."""
        flags = self.r(REG_IRQ_FLAGS)
        if not flags & IRQ_RX_DONE:
            return None
        self.w(REG_IRQ_FLAGS, 0xFF)                    # clear all IRQ flags
        n = self.r(REG_RX_NB_BYTES)
        self.w(REG_FIFO_ADDR_PTR, self.r(REG_FIFO_RX_CURRENT))
        data = bytes(self.spi.xfer2([REG_FIFO] + [0] * n)[1:]) if n else b""
        snr_raw = self.r(REG_PKT_SNR)
        snr = (snr_raw - 256 if snr_raw > 127 else snr_raw) / 4
        rssi = self.r(REG_PKT_RSSI) - 164                # 433 MHz = LF port
        crc_present = bool(self.r(REG_HOP_CHANNEL) & 0x40)
        crc_ok = not (flags & IRQ_CRC_ERR)
        return data, rssi, snr, crc_ok, crc_present

    def send(self, text):
        data = text.encode()
        self.mode(MODE_STDBY)
        self.w(REG_FIFO_ADDR_PTR, 0)
        self.spi.xfer2([REG_FIFO | 0x80] + list(data))
        self.w(REG_PAYLOAD_LENGTH, len(data))
        self.w(REG_IRQ_FLAGS, 0xFF)
        self.mode(MODE_TX)
        t0 = time.time()
        while not self.r(REG_IRQ_FLAGS) & IRQ_TX_DONE:
            if time.time() - t0 > 2:
                print("!! TX timeout - radio did not finish sending")
                break
            time.sleep(0.005)
        self.w(REG_IRQ_FLAGS, 0xFF)
        self.start_rx()


class FakeRadio:
    """G2 mock traffic: behaves like SX1278 but invents node packets in the
    exact firmware format (NileGuard_Battery_PiTest) and answers commands like
    the real node does.  Lets the whole gateway + cloud path be tested with no
    hardware.  Simulates ~3 % lost packets and a DHT failure now and then."""

    def __init__(self, n_nodes, interval=5.0, boots_file=None):
        self.interval = interval
        boots = 1                    # like the real node: boots survives restarts (here: a file)
        if boots_file:
            try:
                boots = int(Path(boots_file).read_text()) + 1
            except (OSError, ValueError):
                pass
            Path(boots_file).parent.mkdir(parents=True, exist_ok=True)
            Path(boots_file).write_text(str(boots))
        self.nodes = {i: {"seq": 0, "valve": 0, "off_at": None, "boots": boots, "up0": time.time(),
                          "next": time.time() + random.uniform(0.5, interval), "soil": random.uniform(20, 45)}
                      for i in range(1, n_nodes + 1)}
        self.inbox = collections.deque()

    def version(self):
        return 0x12

    def init(self):
        return 0x12

    def mode(self, m):
        pass

    def _reading(self, i):
        n = self.nodes[i]
        n["seq"] += 1
        n["soil"] = min(95, max(5, n["soil"] + (2.5 if n["valve"] else -0.3) + random.uniform(-0.4, 0.4)))
        raw = int(n["soil"] * 40.95)
        dht_fail = random.random() < 0.02
        t = "-999" if dht_fail else f"{random.uniform(24, 31):.2f}"
        h = "-999" if dht_fail else f"{random.uniform(40, 60):.2f}"
        zone = "A" if i % 2 else "B"
        return (f"node_id={i},zone={zone},moisture={raw},moist_pct={int(n['soil'])},temp={t},humidity={h},"
                f"valve={n['valve']},seq={n['seq']},boots={n['boots']},rst=POWERON,"
                f"up={int(time.time() - n['up0'])},bo=0,wdt=0")

    def poll(self):
        t = time.time()
        for i, n in self.nodes.items():
            if n["off_at"] and t >= n["off_at"]:
                n["valve"], n["off_at"] = 0, None
            if t >= n["next"]:
                n["next"] = t + self.interval
                text = self._reading(i)
                if random.random() < 0.03:             # "lost in the air"
                    continue
                self.inbox.append(text)
        if self.inbox:
            return self.inbox.popleft().encode(), random.randint(-95, -60), round(random.uniform(-2, 10), 1), True, True
        return None

    def send(self, text):
        f = parse(text)
        try:
            i = int(f.get("node_id", 0))
        except ValueError:
            return
        if i not in self.nodes or random.random() < 0.05:   # unknown node / command lost
            return
        n, cid, cmd = self.nodes[i], f.get("cid"), f.get("cmd")
        if cmd == "valve":
            n["valve"] = 1 if f.get("state") == "1" else 0
            n["off_at"] = time.time() + int(f.get("dur", 60)) if n["valve"] else None
            self.inbox.append(f"ack={cid},node_id={i},valve={n['valve']}")
        elif cmd == "ping":
            self.inbox.append(f"pong={cid},node_id={i},rssi={random.randint(-90, -60)},mode=3")
        elif cmd == "read":
            self.inbox.append(self._reading(i))
        elif cmd == "mode":
            self.inbox.append(f"ack={cid},node_id={i},mode=3")


# ----------------------------------------------------------------- helpers
def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def parse(text):
    out = {}
    for part in text.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


CSV_FIELDS = ["time", "node_id", "zone", "moisture", "moist_pct", "temp", "humidity",
              "battery_mv", "valve", "seq", "boots", "rst", "up", "bo", "wdt", "txto", "rssi", "snr", "lost_before_this"]


def prepare_csv():
    """If readings.csv was written by an older version (different columns),
    move it aside so new rows never land under the wrong header."""
    if not CSV_PATH.exists():
        return
    with CSV_PATH.open() as f:
        header = f.readline().strip().split(",")
    if header != CSV_FIELDS:
        old = CSV_PATH.with_name(f"readings_old_{datetime.datetime.now():%Y%m%d_%H%M%S}.csv")
        CSV_PATH.rename(old)
        print(f"(old CSV had different columns - moved to {old.name})")


def log_csv(row):
    new = not CSV_PATH.exists()
    with CSV_PATH.open("a", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if new:
            wr.writeheader()
        wr.writerow(row)


CLOUD = None          # cloud_link.CloudLink when cloud_config.json exists
REG = None            # local_brain.Registry  (G6: nodes remembered across restarts)
RULE = None           # local_brain.LocalRule (G8: local irrigation rule, off unless configured)


def forward_to_cloud(reading):
    """G4: queue the reading in the Pi's outbox; cloud_link uploads it
    (batched, retried, never dropped). Format: cloud_contract/README.md"""
    if CLOUD:
        CLOUD.enqueue_reading(reading)


def cloud_queue_cmd(action, node, arg):
    """Valve sync thread -> main loop (it owns the radio), like a web button."""
    STATE.commands.put((action, node, arg, "cloud"))


def cloud_node_valve(node):
    """What node <node> last REPORTED for its relay: '1', '0' or None."""
    with STATE.lock:
        return STATE.nodes.get(node, {}).get("valve")


# ----------------------------------------------------------------- shared state (terminal + web)
class State:
    """Everything the web page shows. The radio loop writes it, the web thread
    reads it - always under `lock`. The web thread NEVER touches the radio:
    it only drops commands into `commands`, and the main loop sends them."""

    def __init__(self):
        self.lock = threading.Lock()
        self.commands = queue.Queue()
        self.nodes = {}                                   # node_id -> latest info
        self.readings = collections.deque(maxlen=50)      # newest last
        self.events = collections.deque(maxlen=60)        # newest last
        self.stats = {"rx": 0, "sent": 0, "lost": 0, "crc_bad": 0}
        self.pending = None
        self.started = now()

    def event(self, text, level="info"):
        line = f"[{now()}] {text}"
        print(line)
        with self.lock:
            self.events.append({"t": now(), "text": text, "level": level})

    def node(self, node_id):
        return self.nodes.setdefault(node_id, {"node_id": node_id})

    def snapshot(self):
        with self.lock:
            nodes = []
            for n in self.nodes.values():
                d = dict(n)
                d["ago"] = round(time.time() - n["last_seen"]) if "last_seen" in n else None
                if n.get("relay_on_until") and n.get("valve") == "1":
                    d["auto_off_in"] = max(0, round(n["relay_on_until"] - time.time()))
                d.setdefault("mode", "manual")
                d["rule"] = RULE.status(n["node_id"]) if RULE else ""
                nodes.append(d)
            return {
                "now": now(), "started": self.started, "stats": dict(self.stats),
                "nodes": nodes, "readings": list(self.readings)[::-1],
                "events": list(self.events)[::-1],
                "pending": (self.pending or {}).get("msg"),
                "cloud": CLOUD.snapshot() if CLOUD else None,
            }


STATE = State()


def build_cmd(action, node, arg, cid):
    """Turn a user action into a LoRa command string (or an error text)."""
    if action == "ping":
        return f"cmd=ping,node_id={node},cid={cid}", None
    if action == "read":
        return f"cmd=read,node_id={node},cid={cid}", None
    if action == "mode":
        if arg not in MODES:
            return None, "Usage:  mode <node> <1-6>     e.g.  mode 1 3"
        return f"cmd=mode,node_id={node},mode={arg},cid={cid}", None
    if action in ("on", "off"):
        dur = arg if (arg and arg.isdigit()) else "60"
        state = "1" if action == "on" else "0"
        return f"cmd=valve,node_id={node},state={state},dur={dur},cid={cid}", None
    return None, "Unknown command - type help"


# ----------------------------------------------------------------- web page
PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NileGuard Gateway</title>
<style>
:root{--bg:#f4f6f5;--card:#fff;--ink:#1c2420;--mute:#66706b;--line:#dde3e0;
--ok:#1f8a4c;--off:#8a939a;--warn:#b26a00;--bad:#c0392b;--acc:#0b6e66}
@media (prefers-color-scheme:dark){:root{--bg:#111614;--card:#1a211e;--ink:#e6ece9;
--mute:#93a09a;--line:#2b3531;--ok:#3ccf7a;--off:#6b757b;--warn:#f0a43a;--bad:#ff6b5b;--acc:#3fc1b5}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:16px}
h1{font-size:20px;margin:0 0 2px}.sub{color:var(--mute);font-size:13px;margin-bottom:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.tile{border:1px solid var(--line);border-radius:10px;padding:10px}
.tile .k{color:var(--mute);font-size:12px}.tile .v{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums}
.tile .u{font-size:13px;color:var(--mute);font-weight:400}
.relay{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:12px}
.pill{padding:6px 14px;border-radius:999px;font-weight:700;color:#fff;background:var(--off)}
.pill.on{background:var(--ok)}
button{font:inherit;padding:9px 16px;border-radius:9px;border:1px solid var(--line);
background:var(--card);color:var(--ink);cursor:pointer}
button.on{background:var(--ok);color:#fff;border-color:var(--ok)}
button.off{background:var(--bad);color:#fff;border-color:var(--bad)}
button:disabled{opacity:.5}
input{font:inherit;width:70px;padding:8px;border-radius:9px;border:1px solid var(--line);background:var(--card);color:var(--ink)}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.meta{color:var(--mute);font-size:13px;margin-top:10px}
.warn{color:var(--warn)}.bad{color:var(--bad)}.okc{color:var(--ok)}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--mute);font-weight:600}
.ev{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;max-height:260px;overflow:auto}
.ev div{padding:2px 0;border-bottom:1px dashed var(--line)}
h2{font-size:15px;margin:0 0 10px}
.banner{padding:10px 12px;border-radius:10px;border:1px solid var(--warn);color:var(--warn);margin-bottom:14px;display:none}
</style></head><body><main>
<h1>NileGuard gateway</h1>
<div class="sub" id="sub">connecting...</div>
<div class="banner" id="banner"></div>
<div id="nodes"></div>
<div class="card"><h2>Recent readings</h2><div class="tbl"><table id="rd"></table></div></div>
<div class="card"><h2>Radio log</h2><div class="ev" id="ev"></div></div>
<script>
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num=(v,d=1)=>(v===undefined||v===null||v===''||v==='-999')?'--':Number(v).toFixed(d);
let durs={};
async function cmd(node,action,arg){
  const r=await fetch('/api/cmd',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({node,action,arg})});
  if(!r.ok) alert(await r.text()); refresh();
}
function nodeCard(n){
  const on=n.valve==='1', stale=n.ago!==null&&n.ago>60;
  const d=durs[n.node_id]??60;
  return `<div class="card"><div class="row" style="justify-content:space-between">
   <h2 style="margin:0">Node ${esc(n.node_id)} &middot; zone ${esc(n.zone||'?')}</h2>
   <span class="${stale?'bad':'okc'}">${n.ago===null?'never heard':(stale?'SILENT ':'')+'last heard '+n.ago+' s ago'}</span></div>
  <div class="grid" style="margin-top:10px">
   <div class="tile"><div class="k">Temperature</div><div class="v">${num(n.temp)}<span class="u"> &deg;C</span></div></div>
   <div class="tile"><div class="k">Humidity</div><div class="v">${num(n.humidity)}<span class="u"> %RH</span></div></div>
   <div class="tile"><div class="k">Soil moisture</div><div class="v">${n.moist_pct??'--'}<span class="u"> % (raw ${esc(n.moisture??'--')})</span></div></div>
   <div class="tile"><div class="k">Battery</div><div class="v ${(+n.battery_mv>0&&+n.battery_mv<6600)?'bad':((+n.battery_mv>0&&+n.battery_mv<7000)?'warn':'')}">${(+n.battery_mv>0)?(n.battery_mv/1000).toFixed(2):'--'}<span class="u"> ${(+n.battery_mv>0)?'V (2S pack)':'not measured'}</span></div></div>
   <div class="tile"><div class="k">Signal</div><div class="v">${esc(n.rssi??'--')}<span class="u"> dBm, SNR ${esc(n.snr??'--')}</span></div></div>
  </div>
  <div class="relay"><span class="pill ${on?'on':''}">RELAY ${on?'ON':'OFF'}</span>
   ${on&&n.auto_off_in!==undefined?`<span class="meta" style="margin:0">auto-OFF in ~${n.auto_off_in} s</span>`:''}
   <span class="row">
    <button class="on" onclick="cmd('${n.node_id}','on',$('#d${n.node_id}').value)">Turn ON</button>
    for <input id="d${n.node_id}" type="number" min="1" max="1800" value="${d}" oninput="durs['${n.node_id}']=this.value"> s
    <button class="off" onclick="cmd('${n.node_id}','off')">Turn OFF</button>
    <button onclick="cmd('${n.node_id}','read')">Read now</button>
    <button onclick="cmd('${n.node_id}','ping')">Ping</button></span></div>
  <div class="relay"><span class="pill ${n.mode==='automatic'?'on':''}">${n.mode==='automatic'?'AUTOMATIC':'MANUAL'}</span>
   ${n.mode==='automatic'?`<button onclick="cmd('${n.node_id}','manual')">Switch to manual</button>`
     :`<button onclick="cmd('${n.node_id}','auto')">Switch to automatic</button>`}
   <span class="meta" style="margin:0">${esc(n.rule??'')}${n.mode==='automatic'?' &middot; any ON/OFF press switches back to manual':''}</span></div>
  <div class="meta">packet #${esc(n.seq??'--')} &middot; boot #${esc(n.boots??'?')}
   (last start: <span class="${n.rst==='BROWNOUT'?'bad':''}">${esc(n.rst??'?')}</span>) &middot; up ${esc(n.up??'?')} s
   &middot; lost ${n.lost??0} &middot; reboots seen ${n.reboots??0}<br>
   lifetime: <span class="${(+n.bo||0)>0?'bad':''}">brownouts ${esc(n.bo??'?')}</span> &middot;
   <span class="${(+n.wdt||0)>0?'warn':''}">freezes (watchdog) ${esc(n.wdt??'?')}</span> &middot;
   <span class="${(+n.txto||0)>0?'warn':''}">radio resets since boot ${esc(n.txto??'-')}</span></div></div>`;
}
async function refresh(){
  let s; try{ s=await (await fetch('/api/state')).json(); }catch(e){ $('#sub').textContent='gateway not reachable - is the script running?'; return; }
  const st=s.stats;
  $('#sub').textContent=`${s.now} - received ${st.rx}, sent ${st.sent}, lost ${st.lost}, corrupted ${st.crc_bad}`+(s.pending?` - waiting for answer to: ${s.pending}`:'')
   +(s.cloud?` - cloud ${s.cloud.online===false?'DOWN':s.cloud.online?'OK':'...'}, queued ${s.cloud.queued}, uploaded ${s.cloud.uploaded}`:' - cloud off');
  if(document.activeElement&&document.activeElement.tagName==='INPUT') {} else
  $('#nodes').innerHTML=s.nodes.length?s.nodes.map(nodeCard).join(''):'<div class="card">No node heard yet. Power the ESP32 - first packet arrives ~3 s after it boots.</div>';
  const b=s.nodes.find(n=>n.rst==='BROWNOUT');
  $('#banner').style.display=b?'block':'none';
  if(b) $('#banner').textContent=`Node ${b.node_id} last restarted because of a BROWNOUT: the supply voltage dipped (often when the relay switches). Check the buck output under load and the common GND.`;
  $('#rd').innerHTML='<tr><th>time</th><th>node</th><th>temp</th><th>hum</th><th>soil %</th><th>raw</th><th>relay</th><th>#</th><th>RSSI</th></tr>'+
   s.readings.map(r=>`<tr><td>${esc(r.time.slice(11))}</td><td>${esc(r.node_id)}</td><td>${num(r.temp)}</td><td>${num(r.humidity)}</td><td>${esc(r.moist_pct)}</td><td>${esc(r.moisture)}</td><td>${r.valve==='1'?'<b class=okc>ON</b>':'OFF'}</td><td>${esc(r.seq)}</td><td>${esc(r.rssi)}</td></tr>`).join('');
  $('#ev').innerHTML=s.events.map(e=>`<div class="${e.level==='bad'?'bad':e.level==='warn'?'warn':''}">${esc(e.t.slice(11))} ${esc(e.text)}</div>`).join('');
}
refresh(); setInterval(refresh,2000);
</script></main></body></html>"""


class WebHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):          # keep the terminal clean
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self._send(200, json.dumps(STATE.snapshot()))
        else:
            self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/api/cmd":
            return self._send(404, "not found", "text/plain")
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n) or b"{}")
            action = str(req.get("action", ""))
            node = str(req.get("node", "1"))
            arg = req.get("arg")
            arg = str(arg) if arg is not None else None
        except Exception:
            return self._send(400, "bad request", "text/plain")
        if action not in ("on", "off", "read", "ping", "mode", "auto", "manual") or not node.isdigit():
            return self._send(400, "unknown action", "text/plain")
        STATE.commands.put((action, node, arg, "web"))
        self._send(200, '{"queued":true}')


def start_web(port):
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", port), WebHandler)
    except OSError as e:
        print(f"!! web page NOT started (port {port}: {e}) - terminal still works")
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Web page: http://nileguard-gw.local:{port}   (same Wi-Fi/hotspot as the Pi)")


# ----------------------------------------------------------------- main
def check_only(radio):
    v = radio.version()
    print(f"SX1278 version register (0x42) = 0x{v:02X}")
    if v == 0x12:
        print("PASS - SPI wiring and the LoRa chip are OK.")
        return 0
    if v in (0x00, 0xFF):
        print("FAIL - nothing answering on SPI. Check: SPI enabled (ls /dev/spidev*),\n"
              "       VCC on pin 1, GND pin 6, MOSI 19, MISO 21, SCK 23, NSS 24,\n"
              "       and re-check the solder joints on those header pins.")
    else:
        print("FAIL - unexpected value: probably a loose/shorted MISO or SCK wire.")
    return 1


def handle_packet(text, rssi, snr, send):
    S = STATE
    f = parse(text)
    node = f.get("node_id", "?")
    stats = S.stats

    if "nping" in f:                                   # node pinged us -> answer
        S.event(f"node {node} is pinging the gateway -> answering")
        time.sleep(0.05)
        send(f"gpong={f['nping']},node_id={node},rssi={rssi}")
    elif "pong" in f:
        S.event(f"PONG from node {node}: link OK both ways. Pi heard node at {rssi} dBm, "
                f"node heard Pi at {f.get('rssi')} dBm.", "ok")
        if S.pending and f["pong"] == str(S.pending["cid"]):
            S.pending = None
    elif "ack" in f:
        if "err" in f:
            S.event(f"ACK #{f['ack']}: node REFUSED - it is in mode {f.get('mode')}; valve commands "
                    f"only work in mode 3. Type:  mode {node} 3", "warn")
        elif "valve" in f:
            on = f["valve"] == "1"
            S.event(f"ACK #{f['ack']}: node {node} relay is now {'ON (valve OPEN)' if on else 'OFF (valve CLOSED)'}", "ok")
            with S.lock:                               # update the page right away, not at next reading
                n = S.node(node)
                if n.get("valve") == "1" and not on and RULE:
                    RULE.valve_closed(node)
                n["valve"] = f["valve"]
                n["relay_changed_at"] = time.time()
                if on and S.pending and "dur=" in S.pending["msg"]:
                    n["relay_on_until"] = time.time() + int(parse(S.pending["msg"]).get("dur", 60))
        elif "mode" in f:
            S.event(f"ACK #{f['ack']}: node {node} is in mode {f['mode']} ({MODES.get(f['mode'], '?')})")
        if S.pending and f["ack"] == str(S.pending["cid"]):
            S.pending = None
    elif "hello" in f:
        S.event(f"HELLO #{f['hello']} from node {node} (mode 6 link test)")
    elif "seq" in f and "node_id" in f:
        seq = int(f["seq"])
        lost = 0
        notes = []
        with S.lock:
            n = S.node(node)
            prev_seq, prev_boots = n.get("seq"), n.get("boots")
        rebooted = (prev_boots is not None and f.get("boots") not in (None, prev_boots)) or \
                   (prev_seq is not None and seq <= int(prev_seq))
        if rebooted:
            reason = f.get("rst", "?")
            since = time.time() - n.get("relay_changed_at", 0)
            msg = f"!! NODE {node} REBOOTED (reason={reason}, boot #{f.get('boots', '?')})"
            if since < REBOOT_AFTER_RELAY_S:
                msg += f" - {since:.0f} s after a relay switch: the supply probably sagged"
            elif reason == "BROWNOUT":
                msg += " - supply voltage dipped"
            S.event(msg, "bad")
            with S.lock:
                n["reboots"] = n.get("reboots", 0) + 1
        elif prev_seq is not None and seq > int(prev_seq) + 1:
            lost = seq - int(prev_seq) - 1
            stats["lost"] += lost
            notes.append(f"<-- {lost} packet(s) LOST")
        relay = "ON" if f.get("valve") == "1" else "OFF"
        S.event(f"READING node {node} #{seq}: {f.get('temp')} C, {f.get('humidity')} %RH, "
                f"soil {f.get('moist_pct', '?')}% (raw {f.get('moisture')}), relay {relay}, "
                + (f"batt {int(f['battery_mv']) / 1000:.2f} V, " if str(f.get('battery_mv', '-1')).lstrip('-').isdigit() and int(f.get('battery_mv', '-1')) > 0 else "")
                + (f"RADIO RESETS {f['txto']}, " if str(f.get('txto', '0')) not in ('0', '') else "")
                + f"RSSI {rssi} {' '.join(notes)}", "warn" if notes else "info")
        row = dict(f, time=now(), rssi=rssi, snr=snr, lost_before_this=lost)
        with S.lock:
            closed = n.get("valve") == "1" and f.get("valve") == "0"
            if n.get("valve") != f.get("valve"):
                n["relay_changed_at"] = time.time()
            if f.get("valve") != "1":
                n.pop("relay_on_until", None)
            was_silent = n.pop("silent_warned", False)
            n.update(f)
            n.update(rssi=rssi, snr=snr, last_seen=time.time(), lost=n.get("lost", 0) + lost)
            S.readings.append(row)
        if was_silent:
            S.event(f"node {node} is talking again", "ok")
        log_csv(row)
        forward_to_cloud(row)
        if REG:
            REG.seen(node, f, rssi)
        if RULE:
            if closed:
                RULE.valve_closed(node)
            RULE.on_reading(node, f)
        p = S.pending
        if p and p["msg"].startswith("cmd=read,") and parse(p["msg"]).get("node_id") == node:
            S.pending = None
    else:
        S.event(f"(unrecognised packet from node {node})", "warn")


def check_silent_nodes():
    """G6/G9 input: warn once when a known node stops talking."""
    import local_brain
    t = time.time()
    with STATE.lock:
        quiet = [(nid, n) for nid, n in STATE.nodes.items()
                 if n.get("last_seen") and not n.get("silent_warned")
                 and t - n["last_seen"] > local_brain.SILENT_AFTER_S]
        for _, n in quiet:
            n["silent_warned"] = True
    for nid, n in quiet:
        STATE.event(f"!! node {nid} SILENT for {t - n['last_seen']:.0f} s (powered off, out of range, "
                    f"or frozen?)", "bad")


def main():
    global DATA_DIR, CSV_PATH, RAW_LOG, CLOUD, REG, RULE
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only test SPI wiring, then exit")
    ap.add_argument("--port", type=int, default=WEB_PORT, help="web page port (default 8080)")
    ap.add_argument("--no-web", action="store_true", help="don't start the web page")
    ap.add_argument("--fake", type=int, metavar="N", default=0,
                    help="no radio: simulate N nodes (G2 mock traffic, works on any PC)")
    ap.add_argument("--fake-interval", type=float, default=5.0, help="seconds between fake readings")
    ap.add_argument("--cloud-config", default=str(Path(__file__).with_name("cloud_config.json")),
                    help="cloud settings file (missing = cloud upload off)")
    ap.add_argument("--data-dir", default=str(DATA_DIR), help="where CSV/log/outbox go")
    ap.add_argument("--rules", default=str(Path(__file__).with_name("local_rules.json")),
                    help="local irrigation rule file (missing = local rule off)")
    args = ap.parse_args()

    DATA_DIR = Path(args.data_dir)
    CSV_PATH, RAW_LOG = DATA_DIR / "readings.csv", DATA_DIR / "packets.log"

    radio = FakeRadio(args.fake, args.fake_interval, DATA_DIR / "fake_boots.txt") if args.fake else SX1278()
    if args.check:
        sys.exit(check_only(radio))

    v = radio.init()
    if v != 0x12:
        check_only(radio)
        sys.exit(1)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prepare_csv()
    print("=== NileGuard gateway ===")
    if args.fake:
        print(f"FAKE RADIO: {args.fake} simulated node(s), a reading every {args.fake_interval:g} s each")
    else:
        print("LoRa OK: 433 MHz, SF7, BW125, CR4/5, sync 0x12, CRC on. Listening...")
    cfg = None
    try:
        import cloud_link
        cfg = cloud_link.load_config(args.cloud_config)
    except Exception as e:
        print(f"!! cloud config problem ({e}) - running WITHOUT cloud upload")
    if cfg:
        CLOUD = cloud_link.CloudLink(cfg, DATA_DIR / "outbox.db", STATE.event,
                                     cloud_queue_cmd, cloud_node_valve)
        CLOUD.start()
    else:
        print("Cloud upload OFF (no cloud_config.json) - local CSV + web page only")

    import local_brain
    REG = local_brain.Registry(DATA_DIR / "registry.db")
    with STATE.lock:                                   # nodes known from earlier runs show up at once
        for r in REG.all():
            n = STATE.node(r["node_id"])
            n.update({k: str(v) for k, v in r.items() if k in ("zone", "battery_mv", "boots") and v is not None})
            n["mode"] = r["mode"]
            if r["last_seen"]:
                n["last_seen"] = r["last_seen"]
                n["silent_warned"] = True              # don't shout about nodes that were off while we were
    try:
        rules = local_brain.load_rules(args.rules)
    except Exception as e:
        print(f"!! local_rules.json problem ({e}) - local rule OFF")
        rules = {"enabled": False, "nodes": {}, "_why": "local_rules.json has an error"}
    RULE = local_brain.LocalRule(rules, REG, lambda a, nd, arg: STATE.commands.put((a, nd, arg, "auto")),
                                 STATE.event, lambda: bool(CLOUD and CLOUD.cfg.get("valve_sync")))
    print(f"Node registry: {len(REG.all())} known node(s). "
          + ("Local rule ON for nodes " + ", ".join(rules["nodes"]) if rules.get("enabled")
             else "Local rule OFF (" + rules.get("_why", "enabled=false") + ")"))
    print(f"Logging to {CSV_PATH}")
    if not args.no_web:
        start_web(args.port)
    print(HELP)

    S = STATE
    cid = 0
    interactive = sys.stdin.isatty() and os.name != "nt"   # select() on stdin is Unix-only

    def send(msg):
        radio.send(msg)
        S.stats["sent"] += 1
        S.event(f"-> TO NODE   : {msg}")

    def issue(action, node, arg, source):
        nonlocal cid
        if action in ("auto", "manual"):               # control mode: no radio involved
            mode = "automatic" if action == "auto" else "manual"
            REG.set_mode(node, mode)
            with S.lock:
                S.node(node)["mode"] = mode
            S.event(f"node {node} -> {mode.upper()} mode ({source})" +
                    ("" if mode == "manual" else f" - {RULE.status(node)}"), "ok")
            return
        if action in ("on", "off") and source in ("web", "keyboard") and REG.mode(node) == "automatic":
            REG.set_mode(node, "manual")               # manual always wins over the local rule
            with S.lock:
                S.node(node)["mode"] = "manual"
            S.event(f"manual {action.upper()} pressed: node {node} back to MANUAL mode")
        cid += 1
        msg, err = build_cmd(action, node, arg, cid)
        if err:
            print(err)
            return
        if source in ("web", "cloud", "auto"):
            S.event(f"({source} asked: {action} node {node}{' ' + arg if arg else ''})")
        send(msg)
        S.pending = {"cid": cid, "msg": msg, "tries": 1, "sent_at": time.time()}

    last_silence_check = 0
    while True:
        if time.time() - last_silence_check > 5:
            last_silence_check = time.time()
            check_silent_nodes()
        # ---------- receive ----------
        pkt = radio.poll()
        if pkt:
            data, rssi, snr, crc_ok, crc_present = pkt
            text = data.decode("utf-8", errors="replace")
            with RAW_LOG.open("a") as fh:
                fh.write(f"{now()}\trssi={rssi}\tsnr={snr}\tcrc_ok={crc_ok}\t{text}\n")
            if not crc_ok:
                S.stats["crc_bad"] += 1
                S.event(f"<- CORRUPTED packet dropped (CRC error), RSSI {rssi} dBm", "warn")
            else:
                S.stats["rx"] += 1
                print(f"[{now()}] <- FROM NODE : {text}   (RSSI {rssi} dBm, SNR {snr})")
                if not crc_present:
                    print("   !! node sent WITHOUT CRC - it is running an old sketch")
                handle_packet(text, rssi, snr, send)

        # ---------- retry / give up on a pending command ----------
        p = S.pending
        if p and time.time() - p["sent_at"] > ACK_TIMEOUT_S:
            if p["tries"] < CMD_RETRIES:
                p["tries"] += 1
                p["sent_at"] = time.time()
                print(f"   no answer yet - resending (try {p['tries']}/{CMD_RETRIES})")
                send(p["msg"])
            else:
                S.event(f"!! command #{p['cid']} got NO ANSWER after {CMD_RETRIES} tries. "
                        f"Is the node powered, antenna on, sketch NileGuard_Battery_PiTest uploaded?", "bad")
                S.pending = None

        # ---------- commands from the web page (only when nothing is pending) ----------
        if not S.pending:
            try:
                issue(*S.commands.get_nowait())
            except queue.Empty:
                pass

        # ---------- keyboard ----------
        if interactive and select.select([sys.stdin], [], [], 0)[0]:
            parts = sys.stdin.readline().strip().lower().split()
            node = parts[1] if len(parts) > 1 else "1"
            arg = parts[2] if len(parts) > 2 else None
            if not parts:
                pass
            elif parts[0] in ("quit", "exit", "q"):
                break
            elif parts[0] in ("help", "h", "?", "m"):
                print(HELP)
            elif parts[0] == "stats":
                st = S.stats
                print(f"   totals: received {st['rx']}, sent {st['sent']}, lost {st['lost']}, "
                      f"corrupted {st['crc_bad']}")
            elif parts[0] in ("on", "off", "read", "ping", "mode", "auto", "manual"):
                issue(parts[0], node, arg, "keyboard")
            else:
                print("Unknown command - type help")

        time.sleep(0.01)

    radio.mode(MODE_SLEEP)
    print("bye")


MODES = {"1": "FULL + relay auto-cycling", "2": "FULL, relay OFF", "3": "PI LINK (Pi controls relay)",
         "4": "RELAY click test", "5": "SENSORS only", "6": "LoRa LINK test (hello)"}

HELP = """
-------------------------- gateway commands --------------------------
  on 1 30       relay ON on node 1 for 30 s (auto-OFF after; default 60, max 1800)
  off 1         relay OFF
  read 1        ask node 1 for a reading right now
  ping 1        link test: node blinks its blue LED 3x and answers PONG
  mode 1 <n>    only for the AllInOne sketch (Battery_PiTest always obeys)
  auto 1        node 1 -> AUTOMATIC: local rule (local_rules.json) may open/close it
  manual 1      node 1 -> MANUAL (default; any on/off also switches back to manual)
  stats         packet counters          help   this list        quit
  Same controls on the web page:  http://nileguard-gw.local:8080
----------------------------------------------------------------------
"""


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped")
