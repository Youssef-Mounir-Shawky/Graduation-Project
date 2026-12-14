"""Power design v3 diagrams (2026-11-28) for the bring-up guide's Stage 10.

draw_power_schematic(path, r)  - full schematic, numbers from power_calcs.compute()
draw_power_breadboard(path)    - close-up of which breadboard hole gets what
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

from diagrams import COL

P5, P3, G, S, BAT, CAPC = COL["pwr5"], COL["pwr"], COL["gnd"], COL["ctl"], "#b8860b", "#7a1f00"


def _blk(ax, x0, y0, x1, y1, title, sub="", fc="#eef2f7", tc="#111"):
    ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle="round,pad=0.03",
                                fc=fc, ec="#444", lw=1.1, zorder=2))
    ax.text((x0 + x1) / 2, y1 - 0.15, title, ha="center", va="top", fontsize=8.6, weight="bold",
            color=tc, zorder=3)
    if sub:
        ax.text((x0 + x1) / 2, y1 - 0.48, sub, ha="center", va="top", fontsize=6.8, color="#333",
                zorder=3, linespacing=1.25)


def _wire(ax, pts, col, lw=2.2, z=3):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=col, lw=lw, solid_joinstyle="round", solid_capstyle="round", zorder=z)


def _dot(ax, x, y, col):
    ax.plot(x, y, "o", ms=5.5, color=col, zorder=5)


def _cap(ax, x, ytop, ybot, polar=True):
    """Vertical capacitor, + at ytop, - at ybot. Polarised = thick bottom plate + '+' mark."""
    ym = (ytop + ybot) / 2
    _wire(ax, [(x, ytop), (x, ym + 0.07)], "#555", 1.4)
    _wire(ax, [(x, ym - 0.07), (x, ybot)], "#555", 1.4)
    ax.plot([x - 0.17, x + 0.17], [ym + 0.07, ym + 0.07], color="#111", lw=2.2, zorder=4)
    ax.plot([x - 0.17, x + 0.17], [ym - 0.07, ym - 0.07], color="#111", lw=4.0 if polar else 2.2, zorder=4)
    if polar:
        ax.text(x - 0.25, ym + 0.2, "+", fontsize=8, ha="center", va="center", weight="bold")


def _res_v(ax, x, ytop, ybot, label, side="right"):
    ym = (ytop + ybot) / 2
    _wire(ax, [(x, ytop), (x, ybot)], "#555", 1.4)
    ax.add_patch(Rectangle((x - 0.08, ym - 0.22), 0.16, 0.44, fc="#e9c46a", ec="#333", zorder=5))
    dx, ha = (0.16, "left") if side == "right" else (-0.16, "right")
    ax.text(x + dx, ym, label, fontsize=6.6, ha=ha, va="center", weight="bold", zorder=6, linespacing=1.15)


def _npn(ax, cx, cy, rad=0.36):
    """NPN symbol. Returns (base, collector, emitter) attachment points."""
    ax.add_patch(Circle((cx, cy), rad, fc="white", ec="#333", lw=1.2, zorder=4))
    bar_x = cx - 0.1
    ax.plot([bar_x, bar_x], [cy - 0.2, cy + 0.2], color="#111", lw=2.2, zorder=5)          # base bar
    ax.plot([cx - rad, bar_x], [cy, cy], color="#111", lw=1.4, zorder=5)                   # base lead
    ax.plot([bar_x, cx + 0.2], [cy + 0.08, cy + 0.3], color="#111", lw=1.4, zorder=5)     # collector
    ax.plot([bar_x, cx + 0.2], [cy - 0.08, cy - 0.3], color="#111", lw=1.4, zorder=5)     # emitter
    ax.annotate("", xy=(cx + 0.2, cy - 0.3), xytext=(cx + 0.05, cy - 0.2),
                arrowprops=dict(arrowstyle="-|>", color="#111", lw=1.2), zorder=6)
    ax.text(cx + 0.3, cy + 0.36, "C", fontsize=6.5, weight="bold")
    ax.text(cx + 0.3, cy - 0.5, "E", fontsize=6.5, weight="bold")
    ax.text(cx - rad - 0.05, cy + 0.12, "B", fontsize=6.5, ha="right", weight="bold")
    return (cx - rad, cy), (cx + 0.2, cy + 0.3), (cx + 0.2, cy - 0.3)


def draw_power_schematic(path, r):
    fig, ax = plt.subplots(figsize=(14.5, 9.4))
    ax.set_xlim(0, 15.2); ax.set_ylim(-0.25, 9.6); ax.axis("off"); ax.set_aspect("equal")
    ax.text(0.1, 9.5, "NileGuard node - power design v3 (battery).  Buck stays at 5.0 V.",
            fontsize=12.5, weight="bold", va="top")
    ax.text(0.1, 9.08, "Star layout: each branch gets its OWN wires from the buck output. "
            "Capacitors sit AT the part they protect.", fontsize=8.3, color="#444", va="top")

    # ---------------- source chain ----------------
    _blk(ax, 0.2, 6.3, 1.9, 8.4, "2 x 18650", f"2S pack\n{r['pack_v_min']:.1f} - {r['pack_v_max']:.1f} V\n"
         f"~{r['pack_Wh']:.0f} Wh (2.5 Ah cells)", "#fff3d6")
    _blk(ax, 2.5, 6.3, 3.9, 8.4, "2S BMS", "cell protection\nonly - NOT a\nregulator", "#f1f1f1")
    _blk(ax, 5.0, 6.3, 6.9, 8.4, "Buck MP1584", "IN 4.5-28 V\nOUT = 5.00 V\n(trim once,\nthen leave it)", "#ffe1cc")
    yP, yG = 7.85, 6.75
    _wire(ax, [(1.9, yP), (2.5, yP)], BAT); _wire(ax, [(1.9, yG), (2.5, yG)], G)
    _wire(ax, [(3.9, yP), (4.15, yP)], BAT)
    ax.plot([4.15, 4.55], [yP, yP + 0.22], color="#333", lw=1.8, zorder=4)
    ax.plot(4.15, yP, "o", ms=4, color="#333"); ax.plot(4.6, yP, "o", ms=4, color="#333")
    ax.text(4.37, yP + 0.38, "switch\n(optional)", fontsize=6.3, ha="center", va="bottom")
    _wire(ax, [(4.6, yP), (5.0, yP)], BAT); _wire(ax, [(3.9, yG), (5.0, yG)], G)
    ax.text(4.45, 6.48, "6-8.4 V", fontsize=6.5, ha="center", color="#8a6d00")

    SX, GX = 7.6, 8.0                      # star +5V column, star GND column
    _wire(ax, [(6.9, yP), (SX, yP)], P5, 3); _wire(ax, [(6.9, yG), (GX, yG)], G, 3)
    _dot(ax, SX, yP, P5); _dot(ax, GX, yG, G)
    ax.text(SX - 0.05, yP + 0.22, "STAR +5V", fontsize=7, weight="bold", color=P5, ha="center")
    ax.text(6.98, yG - 0.12, "STAR GND", fontsize=7, weight="bold", va="top")

    # ---------------- ESP32 ----------------
    EX0, EX1, EY0, EY1 = 9.3, 11.6, 3.3, 8.6
    _blk(ax, EX0, EY0, EX1, EY1, "ESP32 DevKit", "", "#2b2b2b", "white")
    ax.add_patch(FancyBboxPatch((9.8, 5.55), 1.3, 0.85, boxstyle="round,pad=0.02", fc="#555", ec="#999", zorder=3))
    ax.text(10.45, 5.98, "AMS1117-3.3\n(on the board)", fontsize=6.5, ha="center", va="center", color="white", zorder=4)
    ax.text(10.45, 5.3, f"needs VIN >= {r['vin_min_guaranteed']:.1f} V\n(datasheet worst case)", fontsize=6.3,
            ha="center", va="top", color="#ffd166", zorder=4)
    yEN, yVIN, yGL, yD22 = 8.1, 6.95, 6.25, 4.0
    y33, yGR = 7.35, 6.65
    for n, y in {"EN": yEN, "VIN": yVIN, "GND": yGL, "D22": yD22}.items():
        ax.plot(EX0, y, "o", ms=5, color="#ffd166", zorder=6)
        ax.text(EX0 + 0.12, y, n, fontsize=7, color="white", va="center", weight="bold", zorder=6)
    for n, y in {"3V3": y33, "GND": yGR}.items():
        ax.plot(EX1, y, "o", ms=5, color="#ffd166", zorder=6)
        ax.text(EX1 - 0.12, y, n, fontsize=7, color="white", va="center", ha="right", weight="bold", zorder=6)

    # pair A
    _wire(ax, [(SX, yP), (SX, yVIN), (EX0, yVIN)], P5, 3)
    _wire(ax, [(GX, yG), (GX, yGL), (EX0, yGL)], G, 3)
    for x, pol in ((8.55, True), (8.95, False)):
        _cap(ax, x, yVIN, yGL, pol); _dot(ax, x, yVIN, P5); _dot(ax, x, yGL, G)
    ax.text(8.75, yGL - 0.12, "C1 470uF/16V\n+ C2 0.1uF", fontsize=6.4, ha="center", va="top", color=CAPC,
            weight="bold")
    ax.text(SX - 0.12, (yP + yVIN) / 2, "pair A\n<= 10 cm", fontsize=6.3, ha="right", va="center", color=P5,
            weight="bold")

    # EN cap
    _wire(ax, [(EX0, yEN), (8.75, yEN)], "#555", 1.4)
    _cap(ax, 8.75, yEN, 7.45); _wire(ax, [(8.75, 7.45), (8.3, 7.45), (8.3, yGL)], G, 1.4); _dot(ax, 8.3, yGL, G)
    ax.text(8.5, 8.33, "C6 1uF  EN -> GND", fontsize=6.4, ha="center", color=CAPC, weight="bold")

    # ---------------- 3.3 V branch ----------------
    _blk(ax, 13.1, 6.2, 15.0, 8.4, "SX1278 LoRa", "VDD 1.8-3.7 V\nTX 17 dBm: 87 mA\nabs max 3.9 V", "#e9e4f5")
    _wire(ax, [(EX1, y33), (13.1, y33)], P3, 2.6); _wire(ax, [(EX1, yGR), (13.1, yGR)], G, 2.6)
    for x, pol in ((12.4, True), (12.8, False)):
        _cap(ax, x, y33, yGR, pol); _dot(ax, x, y33, P3); _dot(ax, x, yGR, G)
    ax.text(12.6, 7.5, "C4 100uF\n+ C5 0.1uF", fontsize=6.3, ha="center", va="bottom",
            color=CAPC, weight="bold")
    _blk(ax, 13.1, 4.75, 15.0, 5.75, "DHT22", "3.3 V, ~1.5 mA", "#dff0ff")
    _blk(ax, 13.1, 3.45, 15.0, 4.45, "Soil (resistive)", "3.3 V, < 10 mA", "#f3ead9")
    _wire(ax, [(11.95, y33), (11.95, 5.45), (13.1, 5.45)], P3, 1.6); _dot(ax, 11.95, y33, P3)
    _wire(ax, [(11.95, 5.45), (11.95, 4.15), (13.1, 4.15)], P3, 1.6); _dot(ax, 11.95, 5.45, P3)
    _wire(ax, [(12.2, yGR), (12.2, 5.05), (13.1, 5.05)], G, 1.6); _dot(ax, 12.2, yGR, G)
    _wire(ax, [(12.2, 5.05), (12.2, 3.75), (13.1, 3.75)], G, 1.6); _dot(ax, 12.2, 5.05, G)
    ax.text(12.5, 3.15, "3.3 V from the ESP32's 3V3 pin -\nnever from the 5 V side", fontsize=6.2,
            ha="center", va="top", color=P3)

    # ---------------- pair B -> relay ----------------
    RX0, RX1, RY0, RY1 = 4.4, 7.0, 0.3, 2.9
    _blk(ax, RX0, RY0, RX1, RY1, "Relay module", f"Songle SRD-05VDC\ncoil 71-89 mA, pulls in\n"
         f"at <= {r['relay_pickup_V']:.2f} V, max {r['relay_vmax_V']:.1f} V\nIN is active-LOW", "#cfe2ff")
    yRV, yRG, yRI = 2.45, 1.8, 1.0
    for n, y in {"VCC": yRV, "GND": yRG, "IN": yRI}.items():
        ax.plot(RX1, y, "o", ms=5, color="#333", zorder=6)
        ax.text(RX1 - 0.1, y, n, fontsize=7, ha="right", va="center", weight="bold", zorder=6)
    _wire(ax, [(SX, yVIN), (SX, yRV), (RX1, yRV)], P5, 2.6); _dot(ax, SX, yVIN, P5)
    _wire(ax, [(GX, yGL), (GX, yRG), (RX1, yRG)], G, 2.6); _dot(ax, GX, yGL, G)
    ax.text(SX - 0.12, 4.4, "pair B\n(relay's\nown wires)", fontsize=6.3, ha="right", va="center", color=P5,
            weight="bold")
    _cap(ax, 7.3, yRV, yRG); _dot(ax, 7.3, yRV, P5); _dot(ax, 7.3, yRG, G)
    ax.text(7.3, yRV + 0.12, "C3 100uF", fontsize=6.3, ha="center", va="bottom", color=CAPC, weight="bold")

    # ---------------- relay driver ----------------
    b, c, e = _npn(ax, 9.3, 1.55)
    _wire(ax, [(EX0, yD22), (8.45, yD22), (8.45, 3.15)], S, 1.8)
    _res_v(ax, 8.45, 3.15, 2.3, "R1\n1k", "left")
    _wire(ax, [(8.45, 2.3), (8.45, b[1]), b], S, 1.6); _dot(ax, 8.45, b[1], S)
    _res_v(ax, 8.45, b[1], 0.35, "R2 10k\npull-down", "left")
    _wire(ax, [c, (10.1, c[1]), (10.1, -0.05), (7.25, -0.05), (7.25, yRI), (RX1, yRI)], S, 1.6)  # under everything
    _wire(ax, [e, (e[0], 0.35), (8.45, 0.35)], G, 1.6)
    _wire(ax, [(8.45, 0.35), (GX, 0.35), (GX, yRG)], G, 1.6); _dot(ax, GX, yRG, G); _dot(ax, 8.45, 0.35, G)
    ax.text(10.3, 1.2, f"Ib = {r['ib_mA']:.1f} mA = {r['gpio_pct']:.0f}% of the\n"
            "GPIO's 40 mA limit. R2 holds the\nrelay OFF while the ESP32 boots.", fontsize=6.3, va="center",
            color="#333")

    # ---------------- numbers panel ----------------
    ax.add_patch(FancyBboxPatch((0.2, 0.3), 3.9, 5.6, boxstyle="round,pad=0.03", fc="#fbfbf3", ec="#999", zorder=1))
    lines = [("Worst-case currents (datasheets)", True),
             (f"3.3 V rail, LoRa TX 17 dBm: {r['i33_tx17']:.0f} mA", False),
             (f"5 V total, relay ON too: {r['i5_peak17']:.0f} mA", False),
             (f"battery at 6.0 V: {r['i_batt_peak_A'] * 1000:.0f} mA peak", False),
             ("", False),
             ("Why it reset on the buck", True),
             (f"VIN must stay >= {r['vin_min_guaranteed']:.1f} V (AMS1117)", False),
             (f"from 5.0 V that leaves {r['drop_budget_V']:.2f} V to lose", False),
             (f"-> wiring must be <= {r['r_path_max_ohm']:.1f} ohm", False),
             (f"measured ~{r['r_meas_ohm']:.1f} ohm (5.10 -> 4.81 V)", False),
             (f"-> VIN falls to ~{r['vin_pred_peak']:.1f} V at peak load", False),
             ("", False),
             ("With this design", True),
             (f"wiring ~{r['r_target_ohm']:.1f} ohm -> VIN {r['vin_target_peak']:.2f} V", False),
             (f"= {r['margin_target_V']:.2f} V above the limit", False),
             ("", False),
             ("Safe ranges", True),
             ("5 V node: 4.75-5.25 V (relay max 6.5)", False),
             ("3V3 node: 3.0-3.6 V; never feed it", False)]
    y = 5.68
    for t, bold in lines:
        ax.text(0.38, y, t, fontsize=6.9, weight="bold" if bold else "normal", va="top",
                color="#1b5e3b" if bold else "#222")
        y -= 0.275

    lx = 0.3
    for col, lab in [(P5, "5 V"), (P3, "3.3 V"), (G, "GND"), (S, "control"), (BAT, "battery")]:
        ax.plot([lx, lx + 0.35], [0.05, 0.05], color=col, lw=3)
        ax.text(lx + 0.42, 0.05, lab, fontsize=7, va="center")
        lx += 0.95
    ax.text(10.4, 0.05, "Dot = connected. Crossing lines without a dot are NOT connected.", fontsize=6.3,
            color="#555", va="top")
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_power_breadboard(path):
    fig, ax = plt.subplots(figsize=(13.5, 7.4))
    ax.set_xlim(0, 14.7); ax.set_ylim(0, 7.9); ax.axis("off"); ax.set_aspect("equal")
    ax.text(0.1, 7.85, "Breadboard close-up - bottom (USB) end of the ESP32, battery power v4",
            fontsize=12, weight="bold", va="top")
    ax.text(0.1, 7.45, "Grey strip = one breadboard row (its 5 holes are connected). Four EMPTY rows; one short jumper from "
            "each to the matching ESP32 pin (gold).", fontsize=8.2, color="#444", va="top")

    def row(y, x0, holes, label=None, label_right=False):
        ax.add_patch(Rectangle((x0, y - 0.22), 3.4, 0.44, fc="#ececec", ec="#bbb", zorder=1))
        for i in range(5):
            ax.add_patch(Rectangle((x0 + 0.25 + i * 0.66, y - 0.08), 0.16, 0.16, fc="#888", ec="none", zorder=2))
        if label:
            ax.text(x0 + 3.5 if label_right else x0 - 0.1, y, label, fontsize=8,
                    ha="left" if label_right else "right", va="center", weight="bold")
        for i, (txt, col) in holes.items():
            hx = x0 + 0.33 + i * 0.66
            ax.plot(hx, y, "o", ms=7, color=col, zorder=4)
            up = i % 2 == 0
            ax.text(hx, y + (0.27 if up else -0.27), txt, fontsize=6.3, ha="center",
                    va="bottom" if up else "top", color=col, weight="bold", zorder=5)
        return [x0 + 0.33 + i * 0.66 for i in range(5)]

    # ESP32 body
    ax.add_patch(FancyBboxPatch((4.75, 1.0), 3.6, 4.3, boxstyle="round,pad=0.05", fc="#1d1d1d", ec="#000"))
    ax.text(6.55, 1.2, "USB end", fontsize=8, ha="center", color="#ddd")
    ax.text(6.55, 4.75, "ESP32 DevKit\n(bottom end)", fontsize=9, ha="center", va="center", color="white", weight="bold")
    ax.text(6.55, 4.0, "EN pin = TOP-left pin\n(antenna end) - step 5", fontsize=7, ha="center", va="center",
            color="#ffd166")

    yV, yG = 2.2, 3.4
    L = row(yV, 1.0, {4: ("VIN pin", "#b08900"), 3: ("buck OUT+", P5), 2: ("C1 + leg", CAPC),
                      1: ("relay VCC", P5), 0: ("C2", CAPC)}, "5V row")
    row(yG, 1.0, {4: ("GND pin", "#b08900"), 3: ("buck OUT-", G), 2: ("C1 stripe", CAPC),
                  1: ("relay GND", G), 0: ("C2", CAPC)}, "GND row")
    R = row(yV, 8.8, {0: ("3V3 pin", "#b08900"), 1: ("LoRa VCC", P3), 2: ("DHT22/soil VCC", P3)}, "3V3 row", True)
    row(yG, 8.8, {0: ("GND pin", "#b08900"), 1: ("LoRa GND", G), 2: ("DHT22/soil GND", G)}, "GND row", True)
    for (x0, x1, y) in [(L[4], 4.85, yV), (L[4], 4.85, yG), (8.25, R[0], yV), (8.25, R[0], yG)]:
        ax.plot([x0, x1], [y, y], color="#b08900", lw=2.2, zorder=3)
        ax.add_patch(Circle((4.85 if x1 == 4.85 else 8.25, y), 0.09, fc="#ffd166", ec="#ccc", zorder=6))

    # caps spanning the two rows (they plug into both rows)
    for x, lab in [(L[2], "C1\n470uF"), (L[0], "C2\n0.1uF")]:
        ax.plot([x, x], [yV, yG], color=CAPC, lw=6, alpha=0.3, zorder=3)
        ax.text(x + 0.12, (yV + yG) / 2, lab, fontsize=6.2, ha="left", va="center", color=CAPC, weight="bold")

    # buck
    ax.add_patch(FancyBboxPatch((0.3, 4.75), 2.3, 1.45, boxstyle="round,pad=0.03", fc="#ffe1cc", ec="#444"))
    ax.text(1.45, 5.75, "Buck (5.0 V)", fontsize=8.5, ha="center", weight="bold")
    ax.text(1.45, 5.3, "OUT+      OUT-", fontsize=7.5, ha="center")
    _wire(ax, [(0.95, 4.75), (0.95, 4.35), (L[3] + 0.05, 4.35), (L[3] + 0.05, yV + 0.0)], P5, 2.4)
    _wire(ax, [(1.95, 4.75), (1.95, 4.05), (L[3] - 0.08, 4.05), (L[3] - 0.08, yG)], G, 2.4)
    ax.text(2.75, 5.3, "short + thick:\n2 jumpers side by side\nif yours are thin", fontsize=6.4, color="#444",
            va="center")

    # relay pair B
    _wire(ax, [(L[1], yV), (L[1], 0.7), (0.75, 0.7)], P5, 2.0)
    _wire(ax, [(L[1], yG), (L[1], 3.95), (0.12, 3.95), (0.12, 1.3)], G, 2.0)   # goes UP, never across VIN row
    ax.add_patch(FancyBboxPatch((0.05, 0.45), 0.7, 0.85, boxstyle="round,pad=0.02", fc="#cfe2ff", ec="#444"))
    ax.text(0.4, 0.87, "relay\nC3 at\nits pins", fontsize=6, ha="center", va="center")

    # LoRa
    _wire(ax, [(R[1], yV), (R[1], 1.25), (13.1, 1.25)], P3, 2.0)
    _wire(ax, [(R[1], yG), (R[1], 4.3), (13.1, 4.3)], G, 2.0)
    ax.add_patch(FancyBboxPatch((13.1, 0.95), 1.5, 3.65, boxstyle="round,pad=0.03", fc="#e9e4f5", ec="#444"))
    ax.text(13.85, 2.8, "SX1278\nLoRa\n\nC4 100uF\n+ C5 0.1uF\nright across\nits VCC-GND\npins", fontsize=6.5,
            ha="center", va="center")

    notes = ["1  Buck OUT+ into the 5V row, OUT- into its GND row; one short jumper each to the VIN / GND pins. No side rails.",
             "2  C1 470 uF: long leg (+) in the 5V row, striped leg (-) in the GND row. C2 0.1 uF beside it.",
             "3  Relay VCC/GND = their OWN jumpers from these two rows (pair B); C3 100 uF at the relay pins.",
             "4  3V3 pin + a GND pin -> the 3V3 row and its GND row: LoRa, DHT22, soil all tap off them. C4 + C5 at the LoRa.",
             "5  C6 1 uF from the EN row (top-left pin) to GND.     6  R2 10k from transistor base to GND.",
             "7  Transistor emitter -> the buck-side GND row. The 12 V valve pack never touches these rows (Stage 8c)."]
    y = 7.0
    for t in notes:
        ax.text(4.5, y, t, fontsize=7.0, va="top", color="#222")
        y -= 0.26
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_valve(path):
    """Stage 8c: 12 V valve circuit switched by the relay contacts (COM + NO), 1N4007 flyback."""
    V12 = "#8e24aa"
    fig, ax = plt.subplots(figsize=(10.5, 5.6))
    ax.set_xlim(0, 13.2); ax.set_ylim(0, 7.0); ax.axis("off"); ax.set_aspect("equal")
    ax.text(0.1, 6.9, "Stage 8c - the real valve: 12 V pack switched by the relay contacts",
            fontsize=12, weight="bold", va="top")

    _blk(ax, 0.3, 1.6, 2.6, 4.6, "Valve pack (3S)", "3x18650 + 3S BMS\n10.0-12.6 V\n(its own pack,\nnot the node's 2S)",
         fc="#f3e5f5")
    ax.text(2.7, 4.12, "+", fontsize=11, weight="bold", color=V12)
    ax.text(2.7, 2.3, "-", fontsize=13, weight="bold")

    # + -> fuse -> COM
    _wire(ax, [(2.6, 4.0), (3.5, 4.0)], V12)
    ax.add_patch(Rectangle((3.5, 3.82), 1.0, 0.36, fc="#fff3c4", ec="#333", zorder=4))
    ax.text(4.0, 4.0, "fuse 2 A", fontsize=7, ha="center", va="center", zorder=5)
    _wire(ax, [(4.5, 4.0), (5.6, 4.0)], V12)

    # relay module
    _blk(ax, 5.6, 2.6, 8.2, 5.4, "Relay module", "coil side (VCC / GND / IN)\nis wired in Stage 5:\n5V row + NPN on D22\n\n"
         "contacts: 10 A @ 30 V DC\n('5V' = coil only)", fc="#cfe2ff")
    for n, y in [("NO", 4.6), ("COM", 4.0), ("NC", 3.4)]:
        ax.add_patch(Rectangle((5.48, y - 0.11), 0.2, 0.22, fc="#3a7bd5", ec="#234", zorder=4))
        ax.text(5.42, y + 0.2, n, fontsize=7, ha="right", va="center", weight="bold")
    ax.text(5.42, 3.12, "NC: leave empty", fontsize=6.5, ha="right", color="#555")

    # NO -> valve +
    _wire(ax, [(5.48, 4.6), (5.2, 4.6), (5.2, 5.9), (10.0, 5.9), (10.0, 4.2)], V12)
    _blk(ax, 9.3, 2.4, 11.3, 4.2, "Solenoid valve", "12 V DC\n2 terminals", fc="#e0f2f1")
    ax.text(10.12, 4.42, "+", fontsize=10, weight="bold", color=V12)
    ax.text(10.12, 2.05, "-", fontsize=12, weight="bold")

    # valve - -> pack -
    _wire(ax, [(10.0, 2.4), (10.0, 1.1), (3.0, 1.1), (3.0, 2.0), (2.6, 2.0)], G)

    # flyback diode across the valve: cathode (band) on +
    _wire(ax, [(10.0, 5.15), (12.3, 5.15), (12.3, 3.75)], V12, 1.8)
    _wire(ax, [(12.3, 2.85), (12.3, 1.6), (10.0, 1.6)], G, 1.8)
    _dot(ax, 10.0, 5.15, V12); _dot(ax, 10.0, 1.6, G)
    ax.add_patch(plt.Polygon([(12.05, 2.85), (12.55, 2.85), (12.3, 3.65)], fc="#333", zorder=4))
    ax.plot([12.02, 12.58], [3.7, 3.7], color="#111", lw=3, zorder=4)
    ax.text(12.7, 3.3, "1N4007\nband (cathode)\n-> + side", fontsize=7, va="center")

    note = ("This 12 V circuit has NO wire to the ESP32, the 5V row or any GND row.\n"
            "The relay contacts are the only link, and they are isolated from the coil.\n"
            "Use NO: the valve is closed whenever the relay is off, the node resets or the battery dies.")
    ax.text(0.3, 0.55, note, fontsize=7.6, va="center", color="#333")
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_batt_divider(path):
    """Stage 10.11: 2S pack -> 100k -> D35 -> 47k -> GND, with the voltages at full / mid / empty."""
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    ax.set_xlim(0, 13.2); ax.set_ylim(0, 6.8); ax.axis("off"); ax.set_aspect("equal")
    ax.text(0.1, 6.7, "Stage 10.11 - battery voltage divider (battery_mv on D35)", fontsize=12, weight="bold", va="top")

    _blk(ax, 0.3, 2.2, 2.7, 5.0, "2S pack + BMS", "6.0-8.4 V\n(same wire as\nthe buck's IN+)", fc="#fff3c4")
    _blk(ax, 0.3, 0.3, 2.7, 1.6, "buck IN- / OUT-", "= ESP32 GND", fc="#eeeeee")
    PK = BAT
    _wire(ax, [(2.7, 4.6), (5.0, 4.6), (5.0, 4.3)], PK)
    ax.text(3.0, 4.75, "row X: ONLY this jumper + the 100k leg", fontsize=7, color="#7a5c00")
    _res_v(ax, 5.0, 4.3, 3.3, "R_top\n100k")
    _wire(ax, [(5.0, 3.3), (5.0, 2.7)], S)
    _dot(ax, 5.0, 3.0, S)
    ax.text(5.15, 2.95, "row M (middle point)", fontsize=7, color="#333", va="top")
    _res_v(ax, 5.0, 2.7, 1.7, "R_bottom\n47k")
    _wire(ax, [(5.0, 1.7), (5.0, 0.95), (2.7, 0.95)], G)
    _wire(ax, [(5.0, 3.0), (8.3, 3.0)], S)
    _blk(ax, 8.3, 2.0, 10.4, 4.0, "ESP32", "D35 (GPIO35)\ninput-only ADC1", fc="#d9e2ec")
    _cap(ax, 7.2, 3.0, 1.6, polar=False)
    _wire(ax, [(7.2, 1.6), (7.2, 0.95), (5.0, 0.95)], G, 1.6)
    ax.text(7.35, 2.2, "0.1 uF\n(optional)", fontsize=6.8, color="#555")

    rows = [("pack", "at D35"), ("8.4 V full", "2.69 V"), ("7.4 V", "2.37 V"), ("6.0 V empty", "1.92 V")]
    for i, (a, b) in enumerate(rows):
        w = "bold" if i == 0 else "normal"
        ax.text(10.9, 5.0 - i * 0.42, a, fontsize=7.6, weight=w)
        ax.text(12.3, 5.0 - i * 0.42, b, fontsize=7.6, weight=w)
    ax.text(10.9, 3.05, "V_pin = V_pack x 47 / 147\nlimit: never above 3.6 V", fontsize=7, color="#a33")
    ax.text(0.3, 6.05, "Raw pack voltage enters the breadboard ONLY through the 100k. Check row M < 3.0 V before "
            "connecting D35.", fontsize=7.8, color="#333")
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def draw_batt_breadboard(path):
    """Stage 10.11: what to plug where. Each grey bar is one breadboard row (all its holes are joined)."""
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    ax.set_xlim(0, 13); ax.set_ylim(0, 7.6); ax.axis("off"); ax.set_aspect("equal")
    ax.text(0.1, 7.5, "Stage 10.11 - on the breadboard (each grey bar = one row, its holes are joined)",
            fontsize=11.5, weight="bold", va="top")

    def row(y, name):
        ax.add_patch(FancyBboxPatch((3.6, y - 0.22), 5.4, 0.44, boxstyle="round,pad=0.02", fc="#e9e9e9", ec="#999"))
        for i in range(10):
            ax.plot(3.95 + i * 0.52, y, "o", ms=3.4, color="#888", zorder=2)
        ax.text(9.2, y, name, fontsize=8.6, va="center", weight="bold")

    def hx(i):
        return 3.95 + i * 0.52

    def part(i, y1, y2, label, color, body):
        x = hx(i)
        ax.plot([x, x], [y1, y2], color="#555", lw=1.6, zorder=3)
        mid = (y1 + y2) / 2
        ax.add_patch(FancyBboxPatch((x - 0.17, mid - 0.4), 0.34, 0.8, boxstyle="round,pad=0.03",
                                    fc=body, ec="#444", zorder=4))
        for yy in (y1, y2):
            ax.plot(x, yy, "o", ms=6, color="#222", zorder=5)
        ax.text(x + 0.28, mid, label, fontsize=8, va="center", color=color, weight="bold", zorder=5)

    def jumper(x0, y0, x1, y1, color):
        ax.plot([x0, x1], [y0, y1], color=color, lw=2.6, zorder=3, solid_capstyle="round")
        ax.plot(x1, y1, "o", ms=6, color=color, zorder=5)

    row(5.8, "row X"); row(3.6, "row M (middle)"); row(1.4, "GND row (buck side)")
    part(1, 5.8, 3.6, "100k\nbrown black yellow", "#222", "#e8d3a8")
    part(2, 3.6, 1.4, "47k\nyellow violet orange", "#222", "#e8d3a8")
    part(7, 3.6, 1.4, "0.1 uF\nceramic '104'", "#8a4b00", "#f0a63c")

    def box(x, y, w, h, text, fc):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=fc, ec="#444"))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8.4)

    box(0.2, 5.35, 2.3, 0.9, "pack +\n(buck IN+)", "#fff3c4")
    jumper(2.55, 5.8, hx(0), 5.8, "#c0392b")
    box(10.7, 4.25, 2.0, 0.9, "ESP32\npin D35", "#d9e2ec")
    jumper(10.65, 4.7, hx(9), 3.6, "#d4a300")
    ax.text(0.2, 0.55, "1. Fit both resistors and the capacitor with the battery OFF.  2. Battery on: row M to GND must be "
            "under 3 V.\n3. Battery off, then add the yellow wire to D35. The resistors and '104' have no + or - side.",
            fontsize=8, va="center", color="#333")
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)
