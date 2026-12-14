"""Wiring diagrams for the NileGuard field-node bring-up guide (v2 pins, v4 power rows 2026-12-07).

v4: the four vertical lines are plain breadboard ROWS, not the side rails. The buck feeds
the 5V row + its GND row; ESP32 VIN, relay VCC and the transistor's emitter tap off those.
The ESP32's 3V3 pin + a GND pin feed the 3V3 row + its GND row for sensors and LoRa.

Model: the 30-pin ESP32 DevKit is SEATED on the breadboard straddling the
centre gap. Pin order below is copied from the real board's silkscreen
(photo 2026-11-14), top of board = antenna end, bottom = USB end.

Every wire carries the stage that introduces it. draw_stage(n) shows wires
from earlier stages in light grey, wires of stage n in colour, and hides
later stages.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

LEFT = ["EN", "VP", "VN", "D34", "D35", "D32", "D33", "D25", "D26", "D27",
        "D14", "D12", "D13", "GND", "VIN"]
RIGHT = ["D23", "D22", "TX0", "RX0", "D21", "D19", "D18", "D5", "TX2", "RX2",
         "D4", "D2", "D15", "GND", "3V3"]
AVOID = {"D2", "D15", "TX0", "RX0"}  # boot strapping / USB serial

COL = {"pwr": "#d62828", "pwr5": "#e85d04", "gnd": "#111111",
       "sig": "#1f6fd1", "spi": "#2a9d4b", "ctl": "#f08c00", "old": "#c8c8c8"}

BX0, BX1, BY0, BY1 = 5.0, 7.0, 1.0, 7.0
R33, RGR, R5, RGL = 7.8, 8.1, 4.2, 3.9  # rail x positions
RAIL_Y0, RAIL_Y1 = 0.55, 7.42


def py(i):
    return 6.6 - i * 0.37


def lp(name):
    return (BX0, py(LEFT.index(name)))


def rp(name, nth=0):
    idx = [i for i, n in enumerate(RIGHT) if n == name][nth]
    return (BX1, py(idx))


# module pin positions -------------------------------------------------------
LORA = {"x": 9.0, "y0": 4.55, "pins": ["VCC", "GND", "MOSI", "RST", "MISO", "SCK", "NSS", "DIO0"]}
DHT = {"x": 9.0, "y0": 2.75, "pins": ["VCC", "DATA", "GND"]}
SOIL = {"x": 9.0, "y0": 0.85, "pins": ["VCC", "GND", "DO", "AO"]}


def mpin(mod, name):
    i = mod["pins"].index(name)
    n = len(mod["pins"])
    top = mod["y0"] + 0.25 + (n - 1) * 0.36
    return (mod["x"], top - i * 0.36)


RELAY = {"x1": 2.3, "pins": {"IN": 4.15, "GND": 3.75, "VCC": 3.35}}

# wires: (stage, colour key, list of points, dots-at)
WIRES = []


def w(stage, col, pts, dots=()):
    WIRES.append((stage, col, pts, dots))


def build():
    WIRES.clear()
    # Stage 2: power rails
    vin = lp("VIN"); gl = lp("GND"); v33 = rp("3V3"); gr = rp("GND")
    w(2, "pwr5", [vin, (R5, vin[1])], [(R5, vin[1])])
    w(2, "gnd", [gl, (RGL, gl[1])], [(RGL, gl[1])])
    w(2, "pwr", [v33, (R33, v33[1])], [(R33, v33[1])])
    w(2, "gnd", [gr, (RGR, gr[1])], [(RGR, gr[1])])
    w(2, "gnd", [(RGL, 0.35), (RGR, 0.35)], [(RGL, 0.35), (RGR, 0.35)])

    # Stage 3: DHT22 on D4
    d4 = rp("D4"); dd = mpin(DHT, "DATA")
    w(3, "pwr", [mpin(DHT, "VCC"), (R33, mpin(DHT, "VCC")[1])], [(R33, mpin(DHT, "VCC")[1])])
    w(3, "gnd", [mpin(DHT, "GND"), (RGR, mpin(DHT, "GND")[1])], [(RGR, mpin(DHT, "GND")[1])])
    w(3, "sig", [d4, (8.55, d4[1]), (8.55, dd[1]), dd])

    # Stage 4: soil sensor AO on D34 (left side) routed under the board
    d34 = lp("D34"); ao = mpin(SOIL, "AO")
    w(4, "pwr", [mpin(SOIL, "VCC"), (R33, mpin(SOIL, "VCC")[1])], [(R33, mpin(SOIL, "VCC")[1])])
    w(4, "gnd", [mpin(SOIL, "GND"), (RGR, mpin(SOIL, "GND")[1])], [(RGR, mpin(SOIL, "GND")[1])])
    w(4, "sig", [d34, (4.6, d34[1]), (4.6, 0.7), (8.75, 0.7), (8.75, ao[1]), ao])

    # Stage 5: relay through NPN transistor, D22 drives base via 1k
    d22 = rp("D22")
    base = (2.82, 5.6); coll = (3.25, 5.27); emit = (3.25, 5.93)
    w(5, "pwr5", [(RELAY["x1"], RELAY["pins"]["VCC"]), (R5, RELAY["pins"]["VCC"])], [(R5, RELAY["pins"]["VCC"])])
    w(5, "gnd", [(RELAY["x1"], RELAY["pins"]["GND"]), (RGL, RELAY["pins"]["GND"])], [(RGL, RELAY["pins"]["GND"])])
    w(5, "ctl", [d22, (7.45, d22[1]), (7.45, 8.0), (2.6, 8.0), (2.6, 5.6), base])
    w(5, "ctl", [(RELAY["x1"], RELAY["pins"]["IN"]), (3.25, RELAY["pins"]["IN"]), coll])
    w(5, "gnd", [emit, (3.25, 6.3), (RGL, 6.3)], [(RGL, 6.3)])

    # Stage 7: LoRa
    spi = [("D18", "SCK"), ("D19", "MISO"), ("D23", "MOSI"), ("D5", "NSS")]
    ctl = [("D21", "RST"), ("TX2", "DIO0")]
    w(7, "pwr", [mpin(LORA, "VCC"), (R33, mpin(LORA, "VCC")[1])], [(R33, mpin(LORA, "VCC")[1])])
    w(7, "gnd", [mpin(LORA, "GND"), (RGR, mpin(LORA, "GND")[1])], [(RGR, mpin(LORA, "GND")[1])])
    lanes = {"D23": 8.3, "D21": 8.38, "D19": 8.46, "D18": 8.54, "D5": 8.62, "TX2": 8.7}
    for pin, mp in spi + ctl:
        a = rp(pin); b = mpin(LORA, mp); lx = lanes[pin]
        w(7, "spi" if (pin, mp) in spi else "ctl", [a, (lx, a[1]), (lx, b[1]), b])
    return WIRES


def _module(ax, mod, title, sub, show, colour="#e9e4f5"):
    if not show:
        return
    n = len(mod["pins"])
    h = 0.5 + (n - 1) * 0.36
    ax.add_patch(FancyBboxPatch((mod["x"], mod["y0"]), 2.5, h, boxstyle="round,pad=0.02",
                                fc=colour, ec="#555", lw=1))
    ax.text(mod["x"] + 1.65, mod["y0"] + h / 2, title + ("\n" + sub if sub else ""),
            ha="center", va="center", fontsize=8.5, weight="bold")
    for p in mod["pins"]:
        x, y = mpin(mod, p)
        ax.plot(x, y, "o", ms=3.5, color="#333")
        ax.text(x + 0.1, y, p, fontsize=7, va="center")


def draw_stage(stage, path, title):
    build()
    fig, ax = plt.subplots(figsize=(10.5, 7.2))
    ax.set_xlim(-0.3, 11.7); ax.set_ylim(-0.1, 8.95); ax.axis("off")
    ax.set_aspect("equal")
    ax.text(0.05, 8.9, title, fontsize=12, weight="bold", va="top")

    # power rows (v4: plain breadboard rows, not the side rails; each line = one row's metal strip)
    if stage >= 2:
        for x, c, lab in [(R33, COL["pwr"], "3V3 row"), (RGR, COL["gnd"], "GND row"),
                          (R5, COL["pwr5"], "5V row"), (RGL, COL["gnd"], "GND row")]:
            ax.plot([x, x], [RAIL_Y0, RAIL_Y1], color=c, lw=3, alpha=0.35, solid_capstyle="butt")
            ax.text(x, RAIL_Y1 + 0.08, lab, rotation=90, fontsize=7, ha="center", va="bottom", color=c)
        # the buck converter feeds the 5V row and its GND row directly (battery power)
        c2 = 1.0 if stage == 2 else 0.45
        ax.add_patch(FancyBboxPatch((0.05, 6.95), 2.3, 0.6, boxstyle="round,pad=0.02",
                                    fc="#fde2c8", ec="#555", alpha=c2))
        ax.text(1.2, 7.25, "Buck OUT 5.0 V\n(battery -> BMS -> buck)", fontsize=6.0, ha="center",
                va="center", weight="bold", alpha=c2)
        ax.plot([2.35, R5], [7.38, 7.38], color=COL["pwr5"] if stage == 2 else COL["old"], lw=2, zorder=3)
        ax.plot(R5, 7.38, "o", ms=5, color=COL["pwr5"] if stage == 2 else COL["old"], zorder=4)
        ax.plot([2.35, RGL], [7.12, 7.12], color=COL["gnd"] if stage == 2 else COL["old"], lw=2, zorder=3)
        ax.plot(RGL, 7.12, "o", ms=5, color=COL["gnd"] if stage == 2 else COL["old"], zorder=4)

    # ESP32 board
    ax.add_patch(FancyBboxPatch((BX0 + 0.05, BY0), BX1 - BX0 - 0.1, BY1 - BY0,
                                boxstyle="round,pad=0.05", fc="#1d1d1d", ec="#000"))
    ax.add_patch(Rectangle((5.55, 6.15), 0.9, 0.75, fc="#b9b9b9", ec="#777"))
    ax.text(6.0, 6.52, "ESP32", fontsize=8, ha="center", va="center", weight="bold")
    ax.text(6.0, 1.15, "USB", fontsize=7, ha="center", color="#ddd")
    used = set()
    for st, col, pts, dots in build():
        if st <= stage:
            used.add(pts[0])
    for side, names, x, ha, dx in [("L", LEFT, BX0, "left", 0.12), ("R", RIGHT, BX1, "right", -0.12)]:
        for i, n in enumerate(names):
            y = py(i)
            p = (x, y)
            active = p in used
            avoid = n in AVOID
            fc = "#ffd166" if active else ("#666" if not avoid else "#7a2e2e")
            ax.add_patch(Circle(p, 0.075, fc=fc, ec="#ccc", lw=0.6, zorder=5))
            ax.text(x + dx, y, n, fontsize=6.6, ha=ha, va="center",
                    color="#fff" if active else ("#ff9a9a" if avoid else "#aaa"),
                    weight="bold" if active else "normal", zorder=6)
    ax.text(6.0, 0.02, "red pins = do not use (D2, D15 boot pins; TX0/RX0 = USB serial)",
            fontsize=6.5, ha="center", color="#a33")

    # modules
    _module(ax, DHT, "DHT22", "temp/humid.", stage >= 3, "#dff0ff")
    _module(ax, SOIL, "Soil", "resistive", stage >= 4, "#f3ead9")
    _module(ax, LORA, "SX1278 LoRa", "433 MHz\n3.3V ONLY", stage >= 7, "#e9e4f5")
    if stage >= 5:
        ax.add_patch(FancyBboxPatch((0.25, 2.95), 2.05, 1.45, boxstyle="round,pad=0.02",
                                    fc="#cfe2ff", ec="#555"))
        ax.text(1.05, 3.68, "Relay\n5V, active-low", fontsize=8.5, ha="center", va="center", weight="bold")
        for n, y in RELAY["pins"].items():
            ax.plot(RELAY["x1"], y, "o", ms=3.5, color="#333")
            ax.text(RELAY["x1"] - 0.08, y, n, fontsize=7, ha="right", va="center")
        for i, n in enumerate(["NO", "COM", "NC"]):
            y = 4.1 - i * 0.4
            ax.add_patch(Rectangle((0.08, y - 0.1), 0.17, 0.2, fc="#3a7bd5", ec="#234"))
            ax.text(0.03, y, n, fontsize=6, ha="right", va="center")
        ax.text(0.2, 2.72, "valve later: COM + NO", fontsize=6.5, color="#555")
        # transistor + resistor
        ax.add_patch(Circle((3.15, 5.6), 0.33, fc="#fff", ec="#333", lw=1, zorder=4))
        ax.text(3.15, 5.6, "NPN", fontsize=6.5, ha="center", va="center", zorder=6)
        ax.text(3.32, 5.05, "C", fontsize=7, weight="bold"); ax.text(3.32, 6.0, "E", fontsize=7, weight="bold")
        ax.text(2.7, 5.4, "B", fontsize=7, weight="bold")
        ax.add_patch(Rectangle((2.53, 6.55), 0.14, 0.45, fc="#e9c46a", ec="#333", zorder=6))
        ax.text(2.45, 6.78, "1k", fontsize=7, ha="right", va="center", weight="bold")
        ax.text(1.0, 5.6, "2N2222 / BC547 / S8050\nflat face toward you:\ncheck YOUR part's\nE-B-C order", fontsize=6.5,
                ha="center", color="#555")

    # wires
    for st, col, pts, dots in build():
        if st > stage:
            continue
        c = COL[col] if st == stage else COL["old"]
        lw = 2.0 if st == stage else 1.4
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=c, lw=lw, solid_joinstyle="round", zorder=3 if st == stage else 2)
        for d in dots:
            ax.plot(*d, "o", ms=5, color=c, zorder=4)

    # legend
    lx = 0.1
    for key, lab in [("pwr", "3.3V"), ("pwr5", "5V"), ("gnd", "GND"), ("sig", "signal"),
                     ("spi", "SPI"), ("ctl", "control"), ("old", "earlier stage")]:
        ax.plot([lx, lx + 0.3], [8.45, 8.45], color=COL[key], lw=3)
        ax.text(lx + 0.35, 8.45, lab, fontsize=7, va="center")
        lx += 0.95 if key != "old" else 0
    ax.text(0.1, 8.2, "Lines that cross without a dot are NOT connected.", fontsize=7, color="#555")
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_pi_header(path):
    used = {1: ("VCC (3.3V)", "pwr"), 6: ("GND", "gnd"), 11: ("DIO0 (GPIO17)", "ctl"),
            15: ("RST (GPIO22)", "ctl"), 19: ("MOSI (GPIO10)", "spi"), 21: ("MISO (GPIO9)", "spi"),
            23: ("SCK (GPIO11)", "spi"), 24: ("NSS (GPIO8/CE0)", "spi")}
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.set_xlim(-0.5, 21.5); ax.set_ylim(-5.3, 3.9); ax.axis("off"); ax.set_aspect("equal")
    ax.add_patch(FancyBboxPatch((-0.3, -1.4), 21.2, 3.0, boxstyle="round,pad=0.05", fc="#2f7d32", ec="#1b4d1d"))
    ax.text(10.3, 3.75, "Raspberry Pi Zero W - 40-pin header (chip side up, SD-card slot on the LEFT, header along the TOP edge)",
            ha="center", fontsize=10, weight="bold")
    ax.text(16.0, 1.75, "board edge", fontsize=7, color="#cfe8cf", ha="center")
    for col in range(20):
        for row in range(2):
            pin = col * 2 + (1 if row == 1 else 2)  # row1 = bottom row (odd pins), row0 = top row (even)
            x = col + 0.5
            y = -0.5 if row == 1 else 0.7
            info = used.get(pin)
            c = COL[info[1]] if info else "#d4af37"
            if pin == 1:
                ax.add_patch(Rectangle((x - 0.28, y - 0.28), 0.56, 0.56, fc=c, ec="k", zorder=3))
            else:
                ax.add_patch(Circle((x, y), 0.26 if info else 0.2, fc=c, ec="k" if info else "#8a7", zorder=3))
            if info:
                ty = -1.75 - {1: 0, 11: 0, 15: 1, 19: 0, 21: 1, 23: 2}[pin] * 0.95 if row == 1 else 1.9 + (0.0 if pin == 6 else 0.0)
                ax.plot([x, x], [y, ty + (0.25 if row == 1 else -0.25)], color=c, lw=1.2)
                ax.text(x, ty, f"pin {pin}\n{info[0]}", fontsize=6.6, ha="center",
                        va="top" if row == 1 else "bottom", color="#111")
    ax.text(20.9, -0.5, "odd", fontsize=6.5, va="center"); ax.text(20.9, 0.7, "even", fontsize=6.5, va="center")
    ax.text(10.3, -5.1, "Pin 1 = the SQUARE pad. NEVER put LoRa VCC on pin 2 or 4 (those are 5V).",
            ha="center", fontsize=8, color="#b00", weight="bold")
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Raspberry Pi Zero W, drawn to scale (65 x 30 mm, official mechanical drawing):
# mounting holes 3.5 mm in from each corner, 40-pin header centred on x = 32.5,
# its two rows 3.5 mm in from the top edge; mini-HDMI x = 12.4, USB x = 41.4,
# PWR IN x = 54.0 on the bottom edge; microSD slot on the left edge, camera
# connector on the right edge.
# ---------------------------------------------------------------------------
PI_W, PI_H = 65.0, 30.0
PI_LORA = [  # (SX1278 label, Pi physical pin, colour key, signal name)
    ("VCC", 1, "pwr", "3.3V"), ("GND", 6, "gnd", "GND"), ("DIO0", 11, "ctl", "GPIO17"),
    ("RST", 15, "ctl", "GPIO22"), ("MOSI", 19, "spi", "GPIO10 MOSI"), ("MISO", 21, "spi", "GPIO9 MISO"),
    ("SCK", 23, "spi", "GPIO11 SCLK"), ("NSS", 24, "spi", "GPIO8 CE0")]
PI_FIXED = {2: "5V", 4: "5V", 1: "3V3", 17: "3V3", 6: "GND", 9: "GND", 14: "GND", 20: "GND", 25: "GND",
            30: "GND", 34: "GND", 39: "GND"}


def pi_pin_xy(pin, mirror=False):
    """Centre of a header pin in board mm, top view (mirror=True: seen from underneath)."""
    col = (pin - 1) // 2
    x = 32.5 + (col - 9.5) * 2.54
    if mirror:
        x = PI_W - x
    y = PI_H - 3.5 + (1.27 if pin % 2 == 0 else -1.27)  # even pins = outer row (board edge)
    return x, y


def _pi_board(ax, mirror=False):
    ax.add_patch(FancyBboxPatch((0, 0), PI_W, PI_H, boxstyle="round,pad=0,rounding_size=3",
                                fc="#2e7d32" if not mirror else "#3d8b40", ec="#1b4d1d", lw=1.5))
    for hx in (3.5, PI_W - 3.5):
        for hy in (3.5, PI_H - 3.5):
            ax.add_patch(Circle((hx, hy), 1.4, fc="white", ec="#c9b458", lw=2))
    f = (lambda x: PI_W - x) if mirror else (lambda x: x)
    # bottom-edge connectors (they sit on the top side, still visible from below as outlines)
    for x, w, label in ((12.4, 11.2, "mini-HDMI"), (41.4, 7.6, "USB\n(data)"), (54.0, 7.6, "PWR IN\n(power here)")):
        ax.add_patch(Rectangle((f(x) - w / 2, -1.2), w, 5.0, fc="#b0b0b0" if not mirror else "none",
                               ec="#555", ls="-" if not mirror else "--"))
        ax.text(f(x), -2.4, label, ha="center", va="top", fontsize=6.5,
                color="#b00" if "PWR" in label else "#222", weight="bold" if "PWR" in label else "normal")
    # microSD slot (left edge, top view) / camera connector (right edge)
    ax.add_patch(Rectangle((f(0) - (0 if not mirror else 12), 9.5), 12, 11, fc="#9e9e9e" if not mirror else "none",
                           ec="#555", ls="-" if not mirror else "--"))
    ax.text(f(6), 15, "microSD\nslot", ha="center", va="center", fontsize=6.5)
    ax.add_patch(Rectangle((f(PI_W) - (4 if not mirror else 0), 9.0), 4, 12,
                           fc="#f2f2f2" if not mirror else "none", ec="#555", ls="-" if not mirror else "--"))
    ax.text(f(PI_W - 6.5), 15, "camera", ha="center", va="center", fontsize=6, rotation=90, color="#ddd")
    if not mirror:
        ax.add_patch(Rectangle((21, 9), 12, 12, fc="#333", ec="#111"))
        ax.text(27, 15, "BCM2835\n(main chip)", ha="center", va="center", fontsize=6, color="#eee")
    # header outline
    x0 = min(pi_pin_xy(1, mirror)[0], pi_pin_xy(40, mirror)[0]) - 1.6
    ax.add_patch(Rectangle((x0, PI_H - 6.4), 20 * 2.54 + 0.6, 5.8, fc="#1a1a1a" if not mirror else "none",
                           ec="#c9b458", lw=1))


def _pi_pins(ax, mirror, used):
    for pin in range(1, 41):
        x, y = pi_pin_xy(pin, mirror)
        c = COL[used[pin]] if pin in used else "#d4af37"
        r = 0.78 if pin in used else 0.55
        if pin == 1:
            ax.add_patch(Rectangle((x - 0.85, y - 0.85), 1.7, 1.7, fc=c, ec="white", lw=1.2, zorder=4))
        else:
            ax.add_patch(Circle((x, y), r, fc=c, ec="#d4af37" if pin in used else "#6b5", lw=1.2, zorder=4))


def draw_pi_zero_w_wiring(path):
    """Top view of the real board + SX1278 module, every wire drawn to its exact header pin."""
    used = {pin: colk for _, pin, colk, _ in PI_LORA}
    fig, ax = plt.subplots(figsize=(10.5, 8.2))
    ax.set_xlim(-11, 69); ax.set_ylim(-9, 60); ax.set_aspect("equal"); ax.axis("off")
    _pi_board(ax)
    _pi_pins(ax, False, used)
    ax.text(32.5, 10.5 - 6.0, "Raspberry Pi Zero W  (TOP view: chips facing you)", ha="center", fontsize=9,
            color="white", weight="bold")
    # pin-1 / pin-2 callouts
    x1, y1 = pi_pin_xy(1); x2, y2 = pi_pin_xy(2)
    ax.annotate("pin 1\n(square pad)\n= 3.3V", (x1 - 0.9, y1), (-10.5, 34), fontsize=7.5, color="#b00",
                weight="bold", arrowprops=dict(arrowstyle="->", color="#b00"))
    ax.text(x2 + 1.3, y2 + 1.5, "pin 2 (5V)", fontsize=6.5, color="#ffb3b3")

    # SX1278 module, pads ordered to match the header left -> right
    mx0, mx1, my0, my1 = 6.0, 60.0, 44.0, 54.0
    ax.add_patch(FancyBboxPatch((mx0, my0), mx1 - mx0, my1 - my0, boxstyle="round,pad=0.4",
                                fc="#e9e4f5", ec="#555", lw=1.2))
    ax.text((mx0 + mx1) / 2, my1 - 2.6, "SX1278 LoRa module (433 MHz)", ha="center", fontsize=10, weight="bold")
    ax.text((mx0 + mx1) / 2, my1 + 2.3, "antenna: screw it on BEFORE power", ha="center", fontsize=8,
            color="#b00", weight="bold")
    ax.plot([(mx0 + mx1) / 2] * 2, [my1 + 0.4, my1 + 1.5], color="#555", lw=2)
    n = len(PI_LORA)
    for i, (lab, pin, colk, sig) in enumerate(PI_LORA):
        px = mx0 + 3.5 + i * (mx1 - mx0 - 7) / (n - 1)
        hx, hy = pi_pin_xy(pin)
        c = COL[colk]
        lane = 33.0 + (n - 1 - i) * 1.25             # own lane; ordered so no two wires cross
        if pin % 2:                                   # inner-row pin: step into the gap between columns first
            xs, ys = [hx, hx - 1.27, hx - 1.27, px, px], [hy, hy + 1.27, lane, lane, my0]
        else:
            xs, ys = [hx, hx, px, px], [hy, lane, lane, my0]
        ax.plot(xs, ys, color=c, lw=2.2, solid_capstyle="round", zorder=3)
        ax.plot(px, my0, "o", ms=6, color=c, mec="k", zorder=5)
        ax.text(px, my0 + 1.6, lab, ha="center", fontsize=8.5, weight="bold")
        ax.text(px, my0 + 4.2, f"-> pin {pin}\n{sig}", ha="center", fontsize=6.5, color="#333")
    ax.text(32.5, -7.5, "Wires go from the module's pin with that LABEL to the Pi pin shown. Your module's pins may be "
            "in a different order - always match by the printed label, never by position.",
            ha="center", fontsize=7.5, wrap=True)
    for i, (k, t) in enumerate([("pwr", "3.3V power"), ("gnd", "ground"), ("spi", "SPI data"),
                                ("ctl", "control (RST / DIO0)")]):
        ax.plot([1 + i * 16, 4 + i * 16], [58.5, 58.5], color=COL[k], lw=3)
        ax.text(5 + i * 16, 58.5, t, va="center", fontsize=7.5)
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_pi_zero_w_underside(path):
    """Underside view, for soldering the header: everything is MIRRORED (pin 1 is on the right)."""
    used = {pin: colk for _, pin, colk, _ in PI_LORA}
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.set_xlim(-4, 69); ax.set_ylim(-8, 40); ax.set_aspect("equal"); ax.axis("off")
    _pi_board(ax, mirror=True)
    _pi_pins(ax, True, used)
    ax.text(32.5, 15, "UNDERSIDE view - where you solder.\nEverything is MIRRORED:\npin 1 is at the RIGHT end,\n"
            "next to the microSD slot.", ha="center", va="center", fontsize=8, color="white", weight="bold")
    for pin in (1, 2, 39, 40):
        x, y = pi_pin_xy(pin, True)
        even = pin % 2 == 0
        ax.text(x, PI_H + 1.0 if even else y - 2.9, f"pin {pin}", ha="center", fontsize=7.5,
                color="#111" if even else "white", weight="bold")
    ax.text(32.5, 36.5, "Coloured pads = the 8 you must solder well for the LoRa module (solder all 40 if you can).",
            ha="center", fontsize=8)
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    for s, t in [(2, "Stage 2 - power rails"), (3, "Stage 3 - DHT22"), (4, "Stage 4 - soil sensor"),
                 (5, "Stage 5 - relay via NPN transistor"), (7, "Stage 7 - SX1278 LoRa")]:
        draw_stage(s, f"{out}/stage{s}.png", t)
    draw_pi_header(f"{out}/pi_header.png")
