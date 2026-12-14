#!/usr/bin/env python3
"""NileGuard gateway - Wi-Fi setup mode (plug and play).

The gateway must get online at any farm without a laptop or a pre-typed
password. This service does what smart plugs do:

  1. At boot, give NetworkManager BOOT_WAIT_S to join any Wi-Fi it already knows.
  2. If nothing connects, scan the nearby networks, then turn the Pi's Wi-Fi into
     an access point "NileGuard-Setup-XXXX" (password on the gateway label).
  3. A phone that joins it gets the setup page automatically (captive portal:
     every DNS name points at the Pi, every web path returns the page).
  4. The person picks their network and types its password. The Pi drops the
     setup network, joins theirs and keeps it for good (NetworkManager profile).
     Wrong password -> the setup network comes back with an error message.
  5. Nobody uses the setup network for SETUP_WINDOW_S -> it switches off and the
     known networks are retried for RETRY_KNOWN_S, then setup again, forever.
     So a gateway can never lock itself out: if the usual Wi-Fi was simply off,
     it reconnects by itself as soon as that Wi-Fi is back.
  6. While online, losing Wi-Fi for LOST_BEFORE_SETUP_S starts setup mode again.

The LoRa gateway (nileguard_gateway.py) keeps running the whole time: readings
are queued and the local rule (G8) keeps irrigating without internet.

Runs as root (it changes network settings) from nileguard-wifi-setup.service.
Standard library + nmcli only. Test the page on any PC without touching the
network:   python wifi_setup.py --dry-run --port 8081
"""
import argparse
import html
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

IFACE = "wlan0"
AP_CON = "NileGuard-Setup"            # old NetworkManager hotspot profile (no longer used, removed at start)
AP_PASSWORD = "nileguard"            # printed on the gateway label (WPA2 needs >= 8 characters)
AP_IP = "4.3.2.1"                    # looks public on purpose: Samsung phones skip the login popup for private IPs
COUNTRY = "EG"
RUN_DIR = "/run/nileguard-ap"          # exists only while we hold the radio
BOOT_WAIT_S = 90
SETUP_WINDOW_S = 600
RETRY_KNOWN_S = 90
LOST_BEFORE_SETUP_S = 180
JOIN_WAIT_S = 45
DASH_PORT = 8080                     # nileguard_gateway.py web page
TRIGGER = "/run/nileguard-setup-now"   # `sudo touch` it to start setup mode while online (test / future button)

DRY = False
STATE = {"phase": "starting", "networks": [], "error": "", "ssid": "", "joined": "", "since": time.time()}
JOBS = queue.Queue()                 # (ssid, password) from the web page -> main loop
AP_PROCS = []                        # wpa_supplicant and dnsmasq of the setup network


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] wifi-setup: {msg}", flush=True)


def nmcli(*args, timeout=60):
    if DRY:
        log("(dry-run) nmcli " + " ".join(a if a != STATE.get("_pw") else "***" for a in args))
        return 0, ""
    try:
        p = subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return 1, str(e)


def split_terse(line):
    """nmcli -t output: fields joined by ':' with ':' and '\\' escaped by '\\'."""
    parts = re.split(r"(?<!\\):", line)
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in parts]


def online():
    """True when wlan0 is connected to a REAL network (not our own setup AP)."""
    if DRY:
        return False
    rc, out = nmcli("-t", "-f", "DEVICE,STATE,CONNECTION", "device")
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 3 and f[0] == IFACE and f[1] == "connected" and f[2] != AP_CON:
            return True
    return False


def scan():
    if DRY:
        return [{"ssid": "Farm-WiFi", "signal": 78, "secure": True},
                {"ssid": "Izzy iphone ;)", "signal": 61, "secure": True},
                {"ssid": "Guest", "signal": 30, "secure": False}]
    nmcli("device", "wifi", "rescan", "ifname", IFACE, timeout=20)
    time.sleep(4)
    rc, out = nmcli("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", IFACE)
    best = {}
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) < 3 or not f[0] or f[0].startswith("NileGuard-Setup"):
            continue
        sig = int(f[1]) if f[1].isdigit() else 0
        if f[0] not in best or sig > best[f[0]]["signal"]:
            best[f[0]] = {"ssid": f[0], "signal": sig, "secure": f[2] not in ("", "--")}
    return sorted(best.values(), key=lambda n: -n["signal"])


def mac_suffix():
    try:
        with open(f"/sys/class/net/{IFACE}/address") as fh:
            return fh.read().strip().replace(":", "")[-4:].upper()
    except OSError:
        return "0000"


def ap_ssid():
    return f"NileGuard-Setup-{mac_suffix()}"


# The setup network is run by our own wpa_supplicant + dnsmasq, NOT a NetworkManager hotspot:
# NetworkManager also offers WPA-PSK-SHA256 and no setting removes it. An Android phone looped on
# that hotspot on the Pi Zero W and joined a WPA-PSK-only one; SHA256 is the likely reason.
def run(*args, timeout=30):
    if DRY:
        log("(dry-run) " + " ".join(args))
        return 0, ""
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return 1, str(e)


def spawn(*args):
    if DRY:
        log("(dry-run) start " + " ".join(args))
        return None
    proc = subprocess.Popen(args)          # their output goes to this service's journal
    AP_PROCS.append(proc)
    return proc


def wpa_config():
    return (f"country={COUNTRY}\n"
            "network={\n"
            f'    ssid="{ap_ssid()}"\n'
            "    mode=2\n"
            "    frequency=2412\n"
            "    key_mgmt=WPA-PSK\n"
            "    proto=RSN\n"
            "    pairwise=CCMP\n"
            "    group=CCMP\n"
            "    ieee80211w=0\n"
            "    wps_disabled=1\n"
            f'    psk="{AP_PASSWORD}"\n'
            "}\n")


def dnsmasq_args():
    return ("dnsmasq", "--keep-in-foreground", "--conf-file=/dev/null", "--no-resolv", "--log-facility=-",
            f"--interface={IFACE}", "--bind-interfaces", "--except-interface=lo",
            f"--dhcp-range={AP_IP.rsplit('.', 1)[0]}.10,{AP_IP.rsplit('.', 1)[0]}.254,1h", "--dhcp-authoritative",
            f"--dhcp-leasefile={RUN_DIR}/leases",
            f"--address=/#/{AP_IP}")                        # every name -> the Pi (captive portal)


def ap_up():
    conf = f"{RUN_DIR}/wpa.conf"
    if not DRY:
        os.makedirs(RUN_DIR, mode=0o700, exist_ok=True)
        with open(os.open(conf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
            fh.write(wpa_config())
    run("nmcli", "device", "set", IFACE, "managed", "no")
    run("systemctl", "stop", "wpa_supplicant.service")
    run("rfkill", "unblock", "wifi")
    run("ip", "link", "set", IFACE, "up")
    run("ip", "addr", "flush", "dev", IFACE)
    rc, out = run("ip", "addr", "add", f"{AP_IP}/24", "dev", IFACE)
    if rc == 0:
        wpa = spawn("wpa_supplicant", "-i", IFACE, "-D", "nl80211", "-c", conf)
        up = DRY
        for _ in range(20):
            if up or wpa.poll() is not None:
                break
            time.sleep(1)
            up = "type AP" in run("iw", "dev", IFACE, "info")[1]
        if up:
            spawn(*dnsmasq_args())
            if not DRY:
                time.sleep(2)
            if DRY or all(p.poll() is None for p in AP_PROCS):
                log(f"setup network '{ap_ssid()}' is up (password '{AP_PASSWORD}'), page at http://{AP_IP}/")
                return True
    log(f"could not start the setup network {out}".rstrip())
    ap_down()
    return False


def ap_down():
    """Stop the setup network and hand the radio back to NetworkManager. Safe to call twice."""
    if not DRY and not os.path.isdir(RUN_DIR):
        return                              # we do not hold the radio: never touch a live connection
    for proc in reversed(AP_PROCS):
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
    AP_PROCS.clear()
    run("ip", "addr", "flush", "dev", IFACE)
    run("systemctl", "start", "wpa_supplicant.service")
    run("nmcli", "device", "set", IFACE, "managed", "yes")
    if DRY:
        return
    for _ in range(20):                     # NetworkManager state 30 = usable (disconnected) or higher
        state = nmcli("-g", "GENERAL.STATE", "device", "show", IFACE)[1].split(" ")[0]
        if state.isdigit() and int(state) >= 30:
            break
        time.sleep(1)
    shutil.rmtree(RUN_DIR, ignore_errors=True)


def wait_online(seconds):
    end = time.time() + seconds
    while time.time() < end:
        if online():
            return True
        time.sleep(3)
    return False


def try_join(ssid, password):
    """Join a network and keep it. On failure remove the profile we just made."""
    name = f"wifi-{ssid}"[:60]
    nmcli("connection", "delete", name)
    STATE["_pw"] = password
    args = ["--wait", str(JOIN_WAIT_S), "device", "wifi", "connect", ssid, "ifname", IFACE, "name", name]
    if password:
        args[6:6] = ["password", password]
    nmcli("device", "wifi", "rescan", "ifname", IFACE, timeout=20)
    time.sleep(4)
    rc, out = nmcli(*args, timeout=JOIN_WAIT_S + 15)
    STATE.pop("_pw", None)
    if rc == 0 and (DRY or wait_online(10)):
        nmcli("connection", "modify", name, "connection.autoconnect", "yes",
              "connection.autoconnect-priority", "10")
        return True, ""
    nmcli("connection", "delete", name)
    nmcli("device", "disconnect", IFACE)   # else NetworkManager rejoins an older saved network at once
    reason = "wrong password?" if re.search(r"secrets|password|auth", out, re.I) else (out[-120:] or "no answer")
    return False, f"Could not join '{ssid}' ({reason})"


# --------------------------------------------------------------------------- setup page
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NileGuard gateway setup</title>
<style>
:root{{--bg:#f4f6f5;--card:#fff;--ink:#1c2420;--mute:#66706b;--line:#dde3e0;--acc:#0b6e66;--bad:#c0392b}}
@media (prefers-color-scheme:dark){{:root{{--bg:#111614;--card:#1a211e;--ink:#e6ece9;--mute:#93a09a;--line:#2b3531;--acc:#3fc1b5;--bad:#ff6b5b}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:460px;margin:0 auto;padding:16px}}h1{{font-size:21px;margin:6px 0 2px}}.sub{{color:var(--mute);font-size:14px;margin-bottom:14px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:14px}}
label.net{{display:flex;align-items:center;gap:10px;padding:10px 4px;border-bottom:1px solid var(--line)}}
label.net:last-child{{border-bottom:0}}.sig{{margin-left:auto;color:var(--mute);font-size:13px}}
input[type=text],input[type=password]{{width:100%;font:inherit;padding:11px;border-radius:9px;border:1px solid var(--line);background:var(--card);color:var(--ink)}}
button{{width:100%;font:inherit;font-weight:650;padding:12px;border-radius:10px;border:0;background:var(--acc);color:#fff;margin-top:12px}}
.err{{border-color:var(--bad);color:var(--bad)}}.small{{font-size:13px;color:var(--mute)}}
</style></head><body><main>
<h1>NileGuard gateway setup</h1><div class="sub">Gateway {gw} &middot; connect it to the farm's Wi-Fi</div>
{err}
<form method="post" action="/join"><div class="card">
{nets}
<label class="net"><input type="radio" name="ssid" value="__other__" {other_checked}> Other network:</label>
<input type="text" name="other" placeholder="Wi-Fi name (exactly as written)" autocapitalize="off" autocorrect="off">
</div><div class="card"><input type="password" name="password" id="pw" placeholder="Wi-Fi password">
<label class="small"><input type="checkbox" onclick="pw.type=this.checked?'text':'password'"> show password</label>
<button type="submit">Connect the gateway</button></div></form>
<div class="small">The gateway uses this network to reach the NileGuard cloud. Irrigation keeps working while you set it up.
This page closes by itself after 10 minutes without use.</div>
</main></body></html>"""

DONE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Connecting...</title><style>body{{font:16px/1.5 system-ui,sans-serif;max-width:460px;margin:0 auto;padding:20px}}</style></head>
<body><h2>Connecting to "{ssid}"...</h2><p>The setup network <b>{ap}</b> will now disappear and this page may close. That is normal.</p>
<p><b>Wrong password:</b> <b>{ap}</b> comes back within a minute. Join it again (some phones do this by themselves)
and the page will tell you what went wrong.</p><p>If it does not come back, the gateway is online.</p></body></html>"""


class Portal(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _redirect_foreign_host(self):
        """Phones/laptops detect a login page by fetching a known test URL
        (Windows www.msftconnecttest.com/connecttest.txt, Apple captive.apple.com,
        Android .../generate_204). Our DNS sends those names here; answering with
        a 302 REDIRECT (not the page itself) is what makes every OS show its
        'sign in to network' popup and open the setup page by itself."""
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        if host in (AP_IP, "localhost", "127.0.0.1", ""):
            return False
        self.send_response(302)
        self.send_header("Location", f"http://{AP_IP}/")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()
        return True

    def do_GET(self):                     # any path, any host name -> the setup page (captive portal)
        if self._redirect_foreign_host():
            return
        if self.path.startswith("/api/status"):
            st = {k: v for k, v in STATE.items() if not k.startswith("_")}
            data = json.dumps(st).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        nets = "".join(
            f'<label class="net"><input type="radio" name="ssid" value="{html.escape(n["ssid"], quote=True)}"'
            f'{" checked" if i == 0 else ""}> {html.escape(n["ssid"])}{" &#128274;" if n["secure"] else ""}'
            f'<span class="sig">{n["signal"]}%</span></label>'
            for i, n in enumerate(STATE["networks"]))
        err = f'<div class="card err">{html.escape(STATE["error"])}</div>' if STATE["error"] else ""
        self._send(PAGE.format(gw=html.escape(mac_suffix()), err=err, nets=nets or
                               '<div class="small">No networks found nearby - type the name below.</div>',
                               other_checked="" if STATE["networks"] else "checked"))

    def do_POST(self):
        if self._redirect_foreign_host():
            return
        if self.path != "/join":
            return self.do_GET()
        n = int(self.headers.get("Content-Length", 0) or 0)
        form = urllib.parse.parse_qs(self.rfile.read(min(n, 4096)).decode("utf-8", "replace"))
        ssid = (form.get("ssid") or [""])[0]
        if ssid == "__other__" or not ssid:
            ssid = (form.get("other") or [""])[0].strip()
        password = (form.get("password") or [""])[0]
        if not ssid or len(ssid) > 32 or (password and not 8 <= len(password) <= 63):
            STATE["error"] = "Pick a network (name up to 32 characters); a Wi-Fi password has 8 to 63 characters."
            return self.do_GET()
        self._send(DONE.format(ssid=html.escape(ssid), ap=html.escape(ap_ssid())))
        JOBS.put((ssid, password))


def start_portal(port):
    srv = ThreadingHTTPServer(("0.0.0.0", port), Portal)
    threading.Thread(target=srv.serve_forever, daemon=True, name="portal").start()
    return srv


class ToDashboard(BaseHTTPRequestHandler):
    """While online, the plain link (no port number) forwards to the gateway's web page."""
    def log_message(self, *a):
        pass

    def do_GET(self):
        host = urllib.parse.urlsplit("//" + (self.headers.get("Host") or "")).hostname or "nileguard-gw.local"
        if ":" in host:                   # IPv6 address
            host = f"[{host}]"
        self.send_response(302)
        self.send_header("Location", f"http://{host}:{DASH_PORT}{self.path}")
        self.send_header("Content-Length", "0")
        self.end_headers()


def start_redirect(port):
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", port), ToDashboard)
    except OSError as e:
        log(f"plain link not available (port {port}: {e})")
        return None
    threading.Thread(target=srv.serve_forever, daemon=True, name="redirect").start()
    return srv


def setup_mode(port):
    """One round of setup mode. Returns when online again or the window ran out."""
    STATE.update(phase="scanning", since=time.time())
    STATE["networks"] = scan()
    log(f"{len(STATE['networks'])} network(s) nearby: " + ", ".join(n["ssid"] for n in STATE["networks"][:8]))
    if not ap_up():
        STATE["phase"] = "ap-failed"
        return False
    STATE.update(phase="setup", since=time.time())
    srv = start_portal(port)
    try:
        end = time.time() + SETUP_WINDOW_S
        while time.time() < end:
            try:
                ssid, password = JOBS.get(timeout=2)
            except queue.Empty:
                continue
            log(f"joining '{ssid}' (asked from the setup page)")
            STATE.update(phase="joining", ssid=ssid)
            time.sleep(2)                 # let the phone receive the "connecting" page first
            ap_down()
            ok, err = try_join(ssid, password)
            if ok:
                STATE.update(phase="online", joined=ssid, error="")
                log(f"ONLINE on '{ssid}' - it is remembered for next time")
                return True
            log(err + " - setup network back on")
            STATE.update(error=err, networks=scan())
            if not ap_up():
                return False
            STATE["phase"] = "setup"
            end = time.time() + SETUP_WINDOW_S   # a person is actively trying: give them a fresh window
        log(f"nobody used setup mode for {SETUP_WINDOW_S // 60} min - retrying the known networks")
        return False
    finally:
        srv.shutdown()
        srv.server_close()
        if STATE["phase"] != "online":
            ap_down()


def main():
    global DRY, BOOT_WAIT_S, SETUP_WINDOW_S
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=80, help="setup page port (80 so phones open it by themselves)")
    ap.add_argument("--dry-run", action="store_true", help="serve the page only, change nothing (any PC)")
    ap.add_argument("--now", action="store_true", help="skip the boot wait and start setup mode at once")
    args = ap.parse_args()
    DRY = args.dry_run
    if DRY:
        BOOT_WAIT_S, SETUP_WINDOW_S = 0, 3600
        log(f"DRY RUN: page at http://localhost:{args.port}/ - nothing on this PC is changed")
        setup_mode(args.port)
        return

    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))   # "systemctl stop/restart" must restore the radio
    ap_down()                                 # left over from a crash or kill
    nmcli("connection", "delete", AP_CON)     # old hotspot profile
    if not args.now:
        STATE["phase"] = "waiting for a known Wi-Fi"
        log(f"waiting up to {BOOT_WAIT_S} s for a known Wi-Fi")
        if wait_online(BOOT_WAIT_S):
            log("online")
    lost_since = None
    redirect = None                           # port-80 forwarder, only while not in setup mode
    while True:
        if os.path.exists(TRIGGER):           # "setup now" request (ssh command today, a button later)
            os.remove(TRIGGER)
            log("setup mode requested by trigger file")
            args.now = True
        if not args.now and online():
            STATE.update(phase="online", error="")
            lost_since = None
            redirect = redirect or start_redirect(args.port)
            for _ in range(15):               # check the trigger every second while online
                if os.path.exists(TRIGGER):
                    break
                time.sleep(1)
            continue
        if not args.now:
            lost_since = lost_since or time.time()
            if time.time() - lost_since < LOST_BEFORE_SETUP_S and STATE["phase"] == "online":
                time.sleep(10)
                continue
        args.now = False
        if redirect:                          # the setup page needs the same port
            redirect.shutdown()
            redirect.server_close()
            redirect = None
        if setup_mode(args.port):
            lost_since = None
            continue
        STATE.update(phase="retrying known networks", since=time.time())
        nmcli("device", "connect", IFACE, timeout=RETRY_KNOWN_S)
        if wait_online(RETRY_KNOWN_S):
            log("back online on a known network")
            STATE.update(phase="online", error="")
            lost_since = None


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
