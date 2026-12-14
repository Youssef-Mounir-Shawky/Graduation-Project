# NileGuard Field Node — Wiring & Power Research Notes

Research pass across ~25 independent sources (ESP32 battery-power guides, SX1278/LoRa
interfacing tutorials, soil-moisture + DHT22 sensor guides, relay/solenoid-valve driving
guides, breadboard prototyping guides, ESP32 deep-sleep/battery-life guides, and real
battery-powered LoRa field-node projects on GitHub/Hackaday) done to settle how to wire
and power a standalone, battery-powered Module 1 field node for NODE-M1/M2. Full source
list at the bottom.

## 1. Power — two separate rails, confirmed independently, no charger needed yet

Multiple independent sources landed on the same rule we'd already arrived at:
**never share the valve's power supply with the microcontroller's rail.** One guide put
it bluntly: *"Never share the solenoid's power supply with Arduino's 5V rail."*
(bc-robotics.com)

- **Logic rail**: 2x 18650 cells in series (~7.4V, swappable, no charger) → straight into
  the ESP32 DevKit's **VIN/5V** pin. This works because the DevKit's onboard regulator
  (usually an AMS1117-3.3) needs the input to sit at least ~1.1–1.3V above 3.3V to work
  reliably — 7.4V (down to ~6.0V as the cells drain) is comfortably above that, so no
  extra buck converter is actually required for the ESP32 itself. **Correction to what I
  said last time**: you don't need a separate 5V regulator module just to feed the ESP32.
- **But the relay still wants real, stable 5V** on its own VCC pin, and a DevKit's "5V"
  pin is *not* guaranteed to be true 5V — on most boards it's just wired straight to
  whatever you feed VIN, unregulated. So either: (a) use a relay module explicitly rated
  to run on 3.3–5V logic-trigger (common, check the listing before buying), powered off
  the ESP32's onboard 3V3 pin, or (b) keep one small 5V buck module just for the relay's
  power pin if you want a "5V" rated relay to work reliably. Either is fine — (a) is
  simpler and avoids buying anything extra.
- **Valve rail**: 3x 18650 cells in series (~11.1V) → only ever touches the relay's
  COM/NO terminals and the valve. Never connects to the ESP32 at all.
- Charging: deliberately out of scope for NODE-M1/M2, confirmed as the right call — swap
  dead cells for charged ones, solve recharging infrastructure later (GP2-adjacent).

## 2. Pin map (same assignment shows up independently across circuitstate.com,
how2electronics.com, electropeak.com, esp32io.com, and several others — this is the
de facto standard layout, not something we invented)

| Signal | ESP32 GPIO | Notes |
|---|---|---|
| Soil sensor AOUT | GPIO34 | Input-only ADC1 pin, safe choice, doesn't conflict with anything else |
| DHT22 DATA | GPIO4 | Needs a 10kΩ pull-up to 3.3V if the breakout board doesn't already have one |
| Relay IN (control) | GPIO26 | Low-current digital output, totally safe pin |
| LoRa SCK | GPIO18 | SPI clock |
| LoRa MISO | GPIO19 | SPI data in |
| LoRa MOSI | GPIO23 | SPI data out |
| LoRa NSS/CS | GPIO5 | SPI chip-select |
| LoRa RST | GPIO14 | Hardware reset line |
| LoRa DIO0 | GPIO2 | Interrupt line — **see caution below**, this is one of ESP32's 5 boot-strapping pins |

## 3. Wiring, subsystem by subsystem, plain English

**Power**
- 2-cell 18650 holder (+/−) → ESP32 **VIN** and **GND** pins directly. No regulator
  needed for the ESP32 itself.
- 3-cell 18650 holder (+/−) → goes nowhere near the ESP32. Its **+** wire goes to the
  relay's **COM** terminal; its **−** wire goes to the valve's return wire (see below).

**Soil sensor** (3 wires: VCC, GND, AOUT)
- VCC → ESP32 3.3V · GND → ESP32 GND · AOUT → GPIO34

**DHT22** (3 wires: VCC, DATA, GND)
- VCC → 3.3V · GND → GND · DATA → GPIO4 (+ 10kΩ pull-up resistor from DATA to 3.3V if
  not already on the breakout board)

**Relay → Valve** (this is the part that actually moves water)
- Relay **IN** → ESP32 GPIO26 (this is the only wire connecting the relay to the logic
  side at all)
- Relay **VCC/GND** → either the ESP32's 3.3V rail (if your relay module explicitly
  supports 3.3V trigger/coil) or your small 5V source
- Relay **COM** → valve battery pack's **+**
- Relay **NO** ("normally open") → valve's **+** wire
- Valve's **−** wire → straight back to valve battery pack's **−**
- **New finding, this was missing before**: solder a **1N4007 diode across the valve's
  two coil terminals**, cathode (banded end) toward the valve's **+** wire. A solenoid
  valve is an inductive load — when the relay cuts power, the collapsing magnetic field
  generates a voltage spike that will weld the relay's contacts shut within a few hundred
  cycles if there's no diode to absorb it. This is a ~5 EGP part, cheap insurance,
  genuinely necessary.

**LoRa module**
- VCC → 3.3V **only** — multiple sources explicitly warn the SX1278 is not 5V-tolerant
  and will be damaged by it
- GND → GND
- SCK/MISO/MOSI/NSS/RST/DIO0 → GPIO18/19/23/5/14/2 as in the table above

## 4. Things we were missing, caught by this research pass

1. **Flyback diode on the valve** (above) — genuinely was missing, not optional.
2. **GPIO2 caution**: it's one of ESP32's 5 "strapping pins" (GPIO0, 2, 5, 12, 15),
   sampled at power-on to decide boot mode. GPIO2 specifically must read LOW at boot.
   Every LoRa tutorial we found still uses it for DIO0 anyway (it's just an interrupt
   input, nothing drives it high during boot in this wiring), so it's the de facto
   standard and should be fine — but if you ever see random boot failures/bootloops,
   this is the first pin to suspect, and GPIO12 is explicitly called "the most dangerous
   strapping pin" if you ever need a spare GPIO (avoid it entirely).
3. **Breadboard current limit**: breadboards are only rated for roughly ≤1A. Our valve
   draws under 1A so it's technically within spec, but best practice from multiple
   sources is to keep the relay's COM/NO/valve/battery loop on direct wire splices
   rather than routed through the breadboard's thin internal spring contacts, and only
   use the breadboard for the low-current logic side (ESP32, sensors, LoRa, relay's IN
   pin). Keeps the high-current loop physically separate and more reliable.
4. **DevKit "deep sleep" is not what the ESP32 chip's datasheet promises**: the bare
   chip draws 10–150µA in deep sleep, but a generic DevKit board (onboard USB-serial
   chip + power LED + regulator quiescent draw) draws around **6.5mA** even in deep
   sleep — about 650x worse. This doesn't block NODE-M1/M2 (bench proving), but it's the
   reason N6/N11's real battery-life numbers will come in far short of the chip's
   datasheet spec unless we either desolder the DevKit's power LED or move to a board
   designed for battery use. Worth knowing before N11, not an issue today.

## 4a. Update — 2S logic pack needs a buck converter, not a bare VIN feed

Follow-up research pass (Oct 2026) sharpened item 1 above. The claim that "no extra buck
converter is required" was too optimistic once the SX1278's actual transmit current is
accounted for:

- The SX1278 Ra-02 draws **~120mA at +20dBm during TX** — independently confirmed across
  probots.co.in, nicerf.com, and the module's own datasheet. Added to the ESP32's own
  active-mode draw, total 3.3V-rail current during a transmit burst can approach/exceed
  150mA.
- Multiple independent sources (espboards.dev troubleshooting guide, Adafruit forums,
  Arduino forum) flag **>150mA on the 3.3V rail as the point where a bare-board onboard
  LDO (no heatsink, no airflow) starts overheating and brownout-resetting**, and
  separately recommend not feeding VIN above ~6–7V for reliability margin even below that
  current threshold.
- This risk lands exactly on **C1** (radio TX) — the one operation the node can't afford
  to glitch during a demo or in the field.
- **Fix**: a small 5V buck converter module (MP1584/LM2596-class, ~25–50 EGP) between the
  2S pack and the DevKit's VIN pin, stepping 7.4–8.4V down to a clean 5V first. This cuts
  the onboard LDO's heat load roughly in half, removes the TX-burst brownout risk, and
  also means less of the pack's energy is wasted as heat overall — so real-world runtime
  comes out *longer* than relying on the bare LDO, not shorter. Added to the shopping list.
- A series resistor is **not** a substitute here — its voltage drop scales with current,
  so it would sag the ESP32's supply *more* right when a TX burst spikes current, instead
  of holding it steady. Wrong tool for this job.

## 4b. Compatibility verification pass (Oct 2026, ~35 sources) — three real findings

Full node+gateway BOM cross-checked for electrical compatibility against the exact
milestone tasks in `NileGuard_Build_Plan.tex` (N1–N5, G1–G3). Most of the design holds up;
three things needed fixing or flagging.

**1. Soil sensor ADC range — verify empirically in N3, don't assume either way.**
The Capacitive Soil Moisture Sensor V1.2 outputs 0–3.0V (datasheet: ~1.2V wet to ~3.0V
dry). Raw ESP-IDF defaults to 0dB attenuation (~1.1V max), which would clip this sensor's
whole range — but sources disagree on whether the Arduino-ESP32 core's `analogRead()`
already defaults to 11dB (full 0–3.3V) before any explicit call, and Espressif's own docs
don't state the OneShot-mode default plainly. **Don't trust either claim — check in N3
itself**: print `analogRead()` in bone-dry and fully-saturated soil per N3's own test
plan. If both read pinned near 4095 with no spread, add one line in `setup()`:
`analogSetAttenuation(ADC_11db);` — trivial, and this exact function is covered in
Espressif's official docs plus dozens of tutorials, so there's no ambiguity on *how* to
fix it if it's needed, only on whether it's needed. 2-minute check either way.
(docs.espressif.com/projects/arduino-esp32 ADC page, randomnerdtutorials.com,
how2electronics.com, electronicwings.com, mikroelectron.com product page)

**2. Relay VCC should move off the 3.3V rail onto the new 5V node (serves N5's reliability).**
The SRD-05VDC-SL-C's trigger/IN pin accepts 3.3–5V fine (matches GPIO26 directly), but its
coil + optocoupler VCC is spec'd for a real 5V — running it off 3.3V can give a weaker,
less certain click, especially once the LED/resistor stand-in (`NileGuard_Node_Wiring_Log.tex`'s
N2 bench test, which worked at 3.3V) is replaced by the actual 12V solenoid's heavier
inductive load, and especially as the 2S pack sags under a simultaneous LoRa TX burst.
N5's whole point is a *trustworthy* reported valve state — a marginal relay click is
exactly the failure mode that would undermine it. Good news: the wiring log already notes
`esp:5V` as "connected but currently unused, isolated column" — and now that the buck
converter (added above) feeds the DevKit's VIN at a clean, regulated 5V, that previously-
inert `esp:5V` pin is a genuine 5V source for the first time. Recommend: move relay
`VCC` from the `tp` (3.3V) rail to `esp:5V` once building past the LED-stand-in stage.
(docs.cirkitdesigner.com relay specs, ebay SRD-05VDC-SL-C listing)

**3. Gateway-side SX1278↔Pi Zero 2W wiring isn't documented yet — here it is, with the one
real hazard flagged, before G1/G3 get built:**

| SX1278 pin | Pi Zero 2 W pin | Notes |
|---|---|---|
| VCC | **Pin 1 (3.3V)** | **Not Pin 2/4 (5V)** — the SX1278 is not 5V-tolerant (same constraint as the node side), and Pi GPIO is separately not 5V-tolerant either, so a 5V miswire here risks damaging both boards at once. |
| GND | Pin 6 (GND) | |
| MOSI | GPIO10 (Pin 19) | SPI0 |
| MISO | GPIO9 (Pin 21) | SPI0 |
| SCK | GPIO11 (Pin 23) | SPI0 |
| NSS/CS | GPIO8 / CE0 (Pin 24) | |
| RST | any free GPIO | |
| DIO0 | any free GPIO with interrupt support | |

(docs.cirkitdesigner.com Pi Zero 2W, elektroda.com GPIO reference, pinouthub.com)

**Everything else checked out as already correct:**
- 1N4007 flyback diode: 1A continuous / 1000V reverse comfortably covers a solenoid's
  typical 200–500mA draw (ultralibrarian.com, ctksemi.com, industrialmonitordirect.com).
- MP1584 buck converter: 4.5–28V input covers the 2S pack's 6.0–8.4V range with margin;
  3A max / 1.5A continuous output is far above the ~250–300mA worst-case combined load
  (ESP32 active + SX1278 TX burst + relay coil) — same module can safely feed the relay's
  5V VCC off the same rail (finding 2 above) without needing a second converter.
- DHT22 pull-up: breakout board already has one built in, matches what's actually wired
  in the log (randomnerdtutorials.com, esp32.com forum).
- Pi Zero 2 W PSU (5V/2.5A) and microSD (Class 10, 16GB) specs in the shopping list match
  the official product brief and documented SD performance ceiling exactly — no change
  needed (raspberrypi.com product brief, raspberrypi.com SD card docs, bret.dk benchmarks).
- Solenoid valve current (~200–500mA for a ½" valve) sits well inside both the relay's
  switching rating and the 3S pack's BMS headroom (community.home-assistant.io,
  chillelec.com, forum.arduino.cc).

## 4c. Valve is confirmed pressure-operated — plan N5/N9's water source accordingly

The ¾" valve actually bought (KING SHENG, DC12V, labeled "有压力常闭型" ---
pressure-type normally-closed) confirms what the online spec sheet already
implied (0.02–0.8MPa rated range): this is a diaphragm/pilot-operated valve,
not a direct-acting one. The solenoid only lifts a small pilot; line
pressure does the rest of the opening/sealing. Below its minimum rated
pressure it may not actuate reliably even though the relay clicks exactly
as expected — a failure mode that looks electrical but isn't.

**Actionable number**: 0.02MPa ≈ 2m of gravity-feed head height (P = ρgh).
For N5 (relay drives valve, confirms actual state) and N9 (24h unattended
loop), either feed the valve from a tank/bucket elevated ~2m or more, or use
a pressurized tap/pump line. A bucket on a table/low shelf (under ~1m) is
likely below the valve's minimum operating pressure.

Also confirmed from the physical unit's own label: rated 1A (vs. the
listing's stated 500mA max) — take 1A as the conservative real draw; still
well inside the relay (10A), 3S BMS (8–10A), and 1N4007 diode's headroom,
no part needs upsizing.

## 5. Worth knowing, not a pivot right now

- **All-in-one ESP32+LoRa boards exist** (Heltec WiFi LoRa 32, TTGO LoRa32) — same ESP32
  chip plus an SX1276/SX1262 LoRa radio already wired internally, plus built-in LiPo
  charging circuitry, in one board. This would eliminate the entire "wire 6 LoRa pins by
  hand" step. Not suggesting switching now since parts are likely already bought/ordered
  for the separate ESP32 + Ra-02 approach — flagging only in case a second node build
  later makes this worth it.
- **MOSFET sensor power-gating**: real battery-powered field projects (several GitHub
  repos) cut sensor power entirely during sleep via a P-channel MOSFET on a GPIO, since a
  sensor idling at a few hundred µA for the full hour between readings can outweigh the
  MCU's own deep-sleep draw. This is an N6/N11-stage optimization, not needed for a
  bench-proving milestone.

## 6. Representative sources

- circuitstate.com — Interfacing RA-01/RA-02 SX1278 with ESP32
- how2electronics.com — Interfacing SX1278 Module with Arduino
- electropeak.com — Interfacing SX1278 with ESP32
- iotwebplanet.com — LoRa-02 SX1278 with ESP32 complete guide
- esp32io.com — Soil Moisture Sensor / Water-Liquid Valve / Temperature-Humidity Sensor tutorials
- stevezafeiriou.com — ESP32 Soil Moisture Sensor Guide; ESP32 DHT22 Sensor Setup
- newbiely.com — ESP32 / ESP32-C3 / Arduino Nano ESP32 Water-Liquid Valve tutorials
- bc-robotics.com — Controlling a Solenoid Valve with Arduino
- zbotic.in — Pneumatic Solenoid Valve Control Using Arduino and Relay; ESP32 Deep Sleep guides
- en.mirelay.com — Relay module guide: how to choose, wire, and use one
- forum.arduino.cc — ESP32 using 18650 Battery; Hooking up a solenoid to a relay
- esp32tutorials.com — Best Batteries and Power Supplies for ESP32
- sensbench.com — ESP32 Power FAQ
- jlcpcb.com — ESP32 Power Consumption Explained
- hubble.com — How to Achieve 2-Year Battery Life with ESP32; ESP32 Power Modes Explained
- deepbluembedded.com — ESP32 Power Consumption & Sleep Modes
- tastethecode.com — Sensor Power Switch Using ESP32 and P-Channel MOSFET
- github.com/whitakerz/Soil-Moisture — battery-powered soil moisture node, MOSFET-switched sensor ground
- github.com/Hiran-Perera/Smart_Agriculture — LoRa-based smart agriculture network, ESP32 nodes
- hackaday.io — LoRa-Based Agricultural Monitoring Node
- adafruit (lady ada) — Breadboards for Beginners
- playembedded.org — Breadboards explained: tips and tricks
- zbotic.in — Breadboard Power Supply: Build a 3.3V and 5V Rail Setup
- espboards.dev — ESP32 Strapping Pins List: Complete Guide
- esp32.co.uk — ESP32 Relay Boot Glitches: Active-Low Inputs, Pull Resistors and Safe Startup
- heltec.org — WiFi LoRa 32 V2/V3/V4 documentation
