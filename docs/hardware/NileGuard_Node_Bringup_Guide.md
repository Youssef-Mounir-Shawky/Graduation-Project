# NileGuard - Field Node + Gateway Bring-Up Guide, v4 (2026-12-07)

_Generated from tools/build_bringup_guide.py - edit that, not this file. Diagrams are in the PDF version._

**Goal:** reach **NODE-M1** (N1-N2, bench powered up) and **NODE-M2** (N3-N5, core behavior proven), plus **GW-M1** (G1-G2, gateway testable without real hardware). One small stage at a time, with a pass/fail test after every stage. Written for zero prior electronics experience.

**Your node board:** 30-pin ESP32-WROOM-32 DevKit (CP2102 USB chip). **Your gateway:** Raspberry Pi Zero W V1.1 (original Zero W, not Zero 2 W), sold **without header pins**.


### What changed in v4 (2026-12-07) - battery works, power rows, the valve

- **Battery power works.** On the battery, the relay cycled every 5 s with the LED solid (sketch **NileGuard_Battery_StepTest**), and then the Pi switched the relay over LoRa from its web page (**NileGuard_Battery_PiTest**). Both passed **with no capacitors fitted**: the 11-28 failure was the wiring resistance of the long side rails, and the short power rows fixed it (Stage 10).
- **No more side rails.** Power now goes through four plain breadboard **rows** (Stage 2): the buck's + and - each go into one row, and from there one jumper to the ESP32 and one to the relay (and the transistor's emitter on that GND row). The ESP32's 3V3 pin and a GND pin feed two more rows for the sensors and the LoRa module. **Every signal pin is unchanged** (pin map v2).
- **Stage 8c - the real valve:** a 12 V solenoid valve on its own 3S pack, switched by the relay's COM + NO contacts, with a fuse and a 1N4007 diode. New diagram. No second buck converter is needed: the relay's '5 V' is only its coil.
- **New LED rule** for the battery sketches: solid = OK, fast flashing = it restarted by itself (power problem), slow flashing = LoRa not answering (Stage 10.9).
- **Pi gateway starts by itself at boot** (a systemd service, Stage 9d): plug in power, no laptop or SSH needed.
- Sketches now live in the project folder: **Current\firmware**.


### What changed in v3 (2026-11-28) - battery power redesigned

- **Stage 10 is rewritten** as a full power design with datasheet limits, calculations, a schematic and a breadboard close-up. Bench finding: the node ran on USB but kept restarting on the buck converter, and no packet ever reached the Pi.
- **Most likely cause** (confirm with the free test in 10.3a before buying parts): the ESP32 board's own 3.3V regulator (AMS1117 on Espressif's reference board; check yours) needs VIN of at least **4.6 V** in the datasheet's worst case. From a 5.0V buck that leaves only 0.40 V that the wiring may lose. The breadboard path measured about **3.6 ohm**, enough to pull VIN to about 4.1 V at peak load.
- **Fix: no voltage increase.** The buck stays at 5.0V. What changes: short star wiring, capacitors at the parts they protect, a 1 uF reset-delay capacitor on EN, and a 10k pull-down on the relay transistor.
- **Firmware NileGuard_Battery_PiTest** now reports its own restarts with no Serial Monitor. The LED shows the reason at power-up, and the Pi shows lifetime brownout and freeze counters.


### What changed in v2 (2026-11-14)

- **The ESP32 now sits ON the breadboard**, straddling the centre gap, instead of beside it. Only 3 pins on its VIN side are used (VIN, GND, D34); everything else is on the 3V3 side.
- **New pins:** LoRa RST **D14 -> D21**, LoRa DIO0 **D27 -> TX2 (GPIO17)**, relay IN **D26 -> D22**. Old sketches will not work with the new wiring; the sketches in Current\firmware are already updated.
- **Two power rails:** 3.3V rail (sensors + LoRa) and a separate 5V rail (relay only).
- **Relay is driven through an NPN transistor.** Bench finding: driving this 5V active-low relay straight from a 3.3V ESP32 pin leaves it stuck ON (leak current), and running the relay on 3.3V is too weak to pull the coil in. The transistor fixes both.
- **Soil sensor is a 4-pin resistive module** (not capacitive). Dry ~ 0 raw, wet ~ 4095 raw: calibration direction is dry = LOW, wet = HIGH.
- **Pi:** needs a 2x20 header soldered first; OS is chosen with Raspberry Pi Imager's device filter (32-bit), not by hunting for a 'Bullseye' entry.


### How to read the diagrams

ESP32 in the middle, pins labelled exactly as printed on your board (antenna at the top, USB at the bottom). Yellow pin = used. Dark-red pin = **do not use**. Colours: **red** = 3.3V, **orange-red** = 5V, **black** = GND, **blue** = sensor signal, **green** = SPI, **orange** = control, **grey** = wired in an earlier stage. A dot means connected; lines that cross without a dot are not connected.


## Stage 0 - Safety rules (read once, keep forever)

- **One power source at a time.** Espressif: the board must be powered from "one and only one" of USB, the 5V/VIN pin or the 3V3 pin, "otherwise the board and/or the power supply source can be damaged". To upload code: unplug the buck from VIN first, then plug in USB.
- **Battery power always goes through the buck** (set to 5.0V) into VIN. Never connect the raw pack (6-8.4V) to anything on the breadboard, and never feed the 3V3 pin or the 3V3 row.
- **The 12 V valve pack never touches the breadboard.** It only goes to the relay's COM/NO screw terminals and the valve (Stage 8c).
- **Trim the buck with NOTHING connected to its output**, measure it, then connect. The 5V side must stay 4.75-5.25V. The relay's absolute limit is 6.5V, and the ESP32 module's is 3.6V on its 3.3V side.
- **LoRa module = 3.3V only.** 5V destroys it. On the Pi: pin 1, never pin 2 or 4.
- **Never connect the 3V3 row to the 5V row**, and never put a + and a GND in the same row (that shorts the supply).
- **Never transmit LoRa without its antenna attached.**
- Read each module's own pin labels before plugging in - pin order varies between makers.
- Check polarity (VCC/GND) before every power-up. Unplug USB before rewiring.
- Pins **D2, D15** (boot pins) and **TX0, RX0** (USB serial) are off-limits.


## Software setup (one time)


### ESP32 - Arduino IDE

1. Install **Arduino IDE 2.x** (arduino.cc).
2. File -> Preferences -> Additional Boards Manager URLs: `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
3. Boards Manager -> install **esp32 by Espressif Systems** (bench uses 3.3.x).
4. Libraries: **DHT sensor library**, **Adafruit Unified Sensor**, **LoRa** (sandeepmistry).
5. USB driver: this board's chip is **CP2102**. If no COM port appears, install the official Silicon Labs driver (`pnputil /add-driver silabser.inf /install`). Expect to redo this on any new PC.
6. Tools -> Board -> **ESP32 Dev Module**; Tools -> Port -> the CP210x COM port. Serial Monitor at **115200**.


### Raspberry Pi - Imager + SSH

See Stage 9. Tools: Raspberry Pi Imager (flashes the card) and VS Code's Remote - SSH extension (edits code on the Pi).


## Stage 1 - ESP32 alive

**Wiring:** none. Plug the ESP32 into the PC by USB. Sketch: **NileGuard_Stage1_Alive**.

```cpp
void setup() { Serial.begin(115200); }
void loop()  { Serial.println("ESP32 alive"); delay(1000); }
```

**PASS:** Serial Monitor prints "ESP32 alive" once a second; the board's power LED is on.

> Fails? Wrong COM port or missing CP2102 driver - not wiring, nothing is wired yet.


## Stage 2 - seat the ESP32 and build the four power rows

1. **Seat the ESP32 across the centre gap**: one row of pins on the a-e side, the other on the f-j side. If both pin rows land on the same side, every row shorts a left pin to a right pin - check before USB.
2. Each pin now owns a breadboard row; the free hole(s) next to it are where its wire goes.
3. **Pick four EMPTY rows** away from the ESP32's pins (not the side rails). The 5 holes of one row are one metal strip inside the board, so everything plugged into a row is connected: a row is a small, short rail.

_[diagram: stage2 - see PDF]_

| Row | Fed by | Taps off it (one jumper each) |
|---|---|---|
| **5V row** | buck **OUT+** (5.0 V) | ESP32 **VIN**; relay **VCC** (Stage 5) |
| **GND row** (buck side) | buck **OUT-** | ESP32 **GND** (VIN side); relay **GND**; transistor **emitter** (Stage 5) |
| **3V3 row** | ESP32 **3V3** pin | DHT22 VCC, soil VCC, LoRa VCC (Stages 3, 4, 7) |
| **GND row** (3V3 side) | ESP32 **GND** (3V3 side) | DHT22, soil and LoRa GND |

This is **parallel** wiring: the ESP32 and the relay each take 5 V straight from the 5V row, and the buck supplies both currents added together. The two GND rows are joined through the ESP32 itself (its two GND pins are connected on the board); the extra wire between them at the bottom of the diagram is an optional backup.

**PASS:** Multimeter on DC volts, red probe in the 5V row, black in its GND row: **~5.0 V**, no minus sign. Then 3V3 row to its GND row: **~3.3 V**.

> **WARNING:** Never join the 5V row and the 3V3 row. Unplug immediately if either reading is wrong.

> **Uploading code over USB:** pull the buck's OUT+ jumper first (one power source at a time, Stage 0). On USB the board's VIN pin feeds the 5V row from the USB side instead, so the relay still works on the bench.


## Stage 3 - DHT22 (temperature / humidity)

Your breakout's pin order is **GND / VCC / DATA** (left to right, read from its own silkscreen). Sketch: **NileGuard_Stage3_DHT22**.

_[diagram: stage3 - see PDF]_

| DHT22 pin | Goes to |
|---|---|
| VCC | 3V3 row |
| GND | GND row (3V3 side) |
| DATA | **D4** |

**PASS:** Serial prints temperature and humidity every 2 s; breathing on the sensor raises humidity.

> "Failed to read"? Most often a bad jumper: a female end pushed into a breadboard hole makes no contact. Use male-to-female with the male end in the breadboard.


## Stage 4 - soil moisture sensor (4-pin resistive)

The module has VCC / GND / DO / AO. **DO is not used.** AO must go to D34 because the safe analog inputs (D32-D39) are all on the VIN side - this is one of only three VIN-side pins used. Sketch: **NileGuard_Stage4_SoilSensor**.

_[diagram: stage4 - see PDF]_

| Soil pin | Goes to |
|---|---|
| VCC | 3V3 row |
| GND | GND row (3V3 side) |
| AO | **D34** (left side) |
| DO | leave empty |

**PASS:** A number prints every second and it **changes clearly** when the probe goes into water. Which direction is not settled yet: on 2026-11-01 open air read ~0, on 2026-12-07 it read ~4090. Either the module reads HIGH when dry, or AO is touching/swapped with VCC. The 1-minute dip test in Stage 6.2 decides it.

> Resistive probes corrode over weeks in wet soil - fine for the bench, re-evaluate before field deployment.


## Stage 5 - relay (N2's click test) - NODE-M1 ends here


### Already proven by hand (2026-11-14)

With relay VCC on 5V and GND connected: IN unplugged = OFF (red LED only); IN touched to GND = click, green LED on, COM-NO closes. That satisfies N2's "relay audibly clicks when driven directly": **NODE-M1 (N1 + N2) is done.** One of the two relay boards is dead on arrival (no LEDs ever) - set it aside.


### Driving it from the ESP32: use an NPN transistor

A 3.3V ESP32 pin can't cleanly release this 5V active-low board (it sticks ON), and the coil won't pull in at 3.3V. A transistor reproduces exactly what worked by hand: it connects IN to GND (ON) or leaves it unconnected (OFF).

_[diagram: stage5 - see PDF]_

| Part / pin | Goes to |
|---|---|
| Relay VCC | **5V row** |
| Relay GND | GND row (buck side) |
| ESP32 **D22** | 1k resistor (brown-black-red) -> transistor **base** |
| Transistor **emitter** | GND row (buck side) |
| Transistor **collector** | relay **IN** |

> **WARNING:** Transistor leg order differs by part (2N2222, BC547 and S8050 are not all the same). Look up E-B-C for the exact number printed on yours before wiring. Leave COM / NO / NC unwired for now.

Sketch: **NileGuard_Stage5_Relay**, with `USE_TRANSISTOR 1` (HIGH = ON). Multimeter on continuity across **COM + NO**.

**PASS:** Click every 2 s, green LED follows the Serial Monitor's ON/OFF, COM-NO beeps only while ON.

> COM+NC is the opposite pair (closed while OFF). The valve will use COM + NO so it stays shut on any reset or power loss.


## Stage 6 - N3: calibrate the soil sensor for real


### 6.1 What the sensor actually measures

The two prongs measure how easily current flows through whatever is between them. That depends on the water, but also on the **salts and fertilizer** dissolved in it, the **soil type**, how **tightly packed** the soil is, and how **deep** the prongs go. So:

- **Open air is not 'dry soil'.** Air conducts nothing, so it reads one extreme of the scale. Dry soil still conducts a little and reads somewhat in from that end.
- **A glass of water is not 'wet soil'.** Tap water, distilled water and soaked soil all read differently. A glass of water is only a quick check that the sensor responds.
- So **calibrate in the same soil the node will sit in**, at the same depth. Calibrating in air and water would make 0% and 100% mean nothing in the field.


### 6.2 First: which way does yours go? (1 minute)

1. Watch the raw number with the probe in the air.
2. Dip the prongs (only the prongs, never the module board) into a glass of water.
3. Note whether the number goes **down** or **up** (either can be right; it only sets which of DRY/WET is the larger number). If it does not move at all, check the wiring: AO -> D34, VCC -> 3V3 row, GND -> GND row, and the two wires between the probe and the little board.


### 6.3 The two calibration points

| Point | How to make it | Means |
|---|---|---|
| **DRY** (0%) | A cup of the field's soil, **dried** for 2-3 days in the sun (or 1-2 h in a low oven), pressed down about as firmly as in the field | too dry: the plant is stressed |
| **WET** (100%) | The same soil, watered until water pools on top, then left to **drain for ~30 min** (cup with holes in the bottom) | **field capacity**: the most water the soil can hold after draining, the useful 'full' point for irrigation |

1. Mark a depth line on the probe (e.g. 3 cm) and always push it in to that line.
2. For each cup: push in, wait 10 s, read the number (the PiTest packet shows it as moisture=). Pull out, push in at a different spot, read again. **3 readings per cup, take the average.** Wipe the prongs between cups.
3. Write both averages down (dry and wet) with the date and the soil used.
4. Put them in the sketch: `SOIL_RAW_DRY = <dry average>; SOIL_RAW_WET = <wet average>;` and re-flash. The sketch's map() works in either direction, so it does not matter which number is larger.
5. Optional third point (better curve): weigh 200 g of the dry soil, add 30 g of water (= 15% by weight), mix, read it. If it lands far from where a straight line between DRY and WET would put it, tell the cloud pair: the decision engine should use the curve, not a straight line.
6. Cross-check the DHT22 against any reference thermometer / hygrometer (a phone weather reading is a weak but acceptable bench check).

**PASS:** Two (or three) averaged numbers recorded, and the % on the Pi's page reads ~0 in the dry cup and ~100 in the drained wet cup.

> Resistive prongs slowly corrode while current flows, which shifts the numbers over weeks. Re-check the DRY/WET points before a field test; a capacitive sensor avoids this (shopping list).


## Stage 7 - N4: LoRa radio transmits a reading

SX1278 433 MHz. **VCC on the 3V3 row only. Antenna attached before power.** Sketches: **NileGuard_Stage7_LoRa**, then **NileGuard_Combined_Test** (DHT22 + soil + LoRa).

_[diagram: stage7 - see PDF]_

| SX1278 pin | ESP32 pin | Note |
|---|---|---|
| VCC | 3V3 row | never 5V |
| GND | GND row (3V3 side) |  |
| MOSI | **D23** | SPI |
| MISO | **D19** | SPI |
| SCK | **D18** | SPI |
| NSS / CS | **D5** | SPI chip-select |
| RST | **D21** | moved from D14 in v2 |
| DIO0 | **TX2** (GPIO17) | moved from D27 in v2 |

```cpp
LoRa.setPins(5, 21, 17);   // NSS, RST, DIO0
if (!LoRa.begin(433E6)) { /* check wiring */ }
```

**PASS:** "LoRa init OK", then "LoRa sent: node_id=1,zone=A,moisture=...,seq=N" every 3 s, no resets.

> N4 is only formally done when the gateway (G3) receives and parses these packets - see Stage 9 + 11.


## Stage 8 - N5: command in, relay out, confirm back - NODE-M2 ends here

Firmware that (1) listens for a LoRa command packet, (2) drives D22 to match, (3) replies with the state actually reached. First pass: relay output side unwired, same click test as Stage 5. The command source is the Pi gateway (Stage 11) - no second ESP32 needed.


### 8a - full node test WITHOUT the Pi (power distribution)

Sketch **NileGuard_Node_Full**: sensors + LoRa packet every 10 s, and the relay cycles by itself (5 s ON / 5 s OFF). Every switch is checked: soil reading just before vs. 150 ms after (the soil sensor runs off 3.3V, so a jump means the 3.3V rail sagged), LoRa chip still answering, DHT22 still reading, and at boot whether the last reset was a brownout. A PASS/FAIL summary prints every 20 switches. Serial Monitor: on / off / auto / send / stats.

**PASS:** Summary says POWER DISTRIBUTION: PASS and the boot line never says BROWNOUT. Bench result 2026-11-23 on USB power: 40 + 14 switches, soil jump 0-22 counts (limit 150), 0 DHT22 failures, 0 LoRa dropouts, no brownout.


### 8b - with the Pi

Sketch **NileGuard_Node_Pi** (USB) or **NileGuard_Battery_PiTest** (battery, no Serial Monitor): same sensors + packets, but the relay only moves on a command from the gateway (`cmd=valve,node_id=1,state=1,dur=60,cid=N`) and answers `ack=N,node_id=1,valve=1`. Auto-closes after dur seconds: a safety timer, so a lost OFF command can never leave the valve open forever.

**PASS:** 2026-12-07, on battery: the Pi's web page ON/OFF buttons switched the relay over LoRa and the ack came back.


### 8c - the real valve (12 V, own pack)

The relay has two separate sides. The **coil side** (VCC / GND / IN) is the '5 V' part, wired in Stage 5. The **contact side** (COM / NO / NC screw terminals) is just a switch, rated **10 A at 30 V DC** on the SRD-05VDC relay (check the text printed on yours). So the 12 V valve goes through the contacts directly: **no second buck converter**.

_[diagram: valve - see PDF]_

| From | To | Why |
|---|---|---|
| Valve pack **+** | fuse -> relay **COM** | the fuse protects the wires if anything shorts; put it as close to the pack as possible |
| Relay **NO** | valve **+** | NO = open while the relay is off: the valve stays shut on any reset |
| Valve **-** | valve pack **-** | closes the loop |
| **1N4007** across the valve | band (cathode) on the valve's +, other leg on - | absorbs the coil's voltage spike when it switches off; without it the contacts spark |
| Relay **NC** | nothing |  |

1. Everything off. Wire the 12 V loop exactly as above, screw terminals tight. Leave the valve pack disconnected.
2. Meter on continuity: valve pack + and - must **not** beep (no short). The ESP32's GND and the pack's - must **not** beep either: the two circuits are separate.
3. Connect the pack. Measure it: 10.0-12.6 V (3S). Power the node, press ON on the Pi page.
4. Listen for the relay click and the valve's own clunk; measure ~12 V across the valve while ON, 0 V while OFF.

**Fuse size:** meter on ohms across the disconnected valve; valve current = 12.6 V / ohms (20 ohm -> 0.63 A). Up to ~0.8 A use a **2 A** fuse, 0.8-1.5 A use **3 A**. Easiest part: an automotive blade fuse (mini/ATM or ATO, rated 32 V) in an inline holder; a 5x20 mm glass fuse works too. Normal (fast) type is fine. The 3S BMS also cuts off on a short, so a short test you are watching can run without the fuse, but never an unattended one (N9, field). Check the 1N4007 with the meter on diode mode: ~0.5-0.7 V one way, OL the other.

> **WARNING:** If the valve's label shows + and -, follow it: some valves have a diode built in, and then polarity matters. Do not connect the valve pack's - to any breadboard GND row.

> The valve is pressure-operated (needs ~2 m water head). A click with no flow from a low bucket is expected, not a bug. N5 also wants the ack to report the state the valve **actually reached**; today the ack reports the commanded state. A flow sensor or reed switch would close that gap.


## Stage 9 - G1: Raspberry Pi Zero W gateway


### 9a - flash the card (Raspberry Pi Imager)

1. Device: **Raspberry Pi Zero**. OS: the **Raspberry Pi OS Lite (32-bit)** entry Imager offers for that device. (64-bit images do not run on the Zero W's ARMv6 chip; letting Imager filter by device avoids picking one.)
2. Storage: the microSD card. **Everything on it is erased** - back it up first.
3. Edit settings: hostname **nileguard-gw**; username + password (write them down); Wi-Fi name + password, country **EG** - the Zero W only joins **2.4 GHz** networks; Services -> enable SSH (password).
4. Write, eject, insert into the Pi.

> If the Pi won't boot or the card corrupts later and the card claims an unusually large capacity, suspect a fake-capacity card and use a known-good 16-32 GB one.


### 9b - boot and connect

1. Power into the micro-USB port labelled **PWR** (the one at the board's end), not **USB**. A phone charger is fine.
2. Wait ~90 s (first boot is slow), then on the PC: `ssh <user>@nileguard-gw.local`
3. `sudo raspi-config` -> Interface Options -> **SPI** -> enable; reboot.
4. Check: `ls /dev/spidev*` lists spidev0.0.

**PASS:** SSH login works and /dev/spidev0.0 exists. Software half of G1 done.


### 9c - header pins (your board has none)

Solder a **2x20 male header** (2.54 mm): long pins up on the chip side, solder from the underside, SD card removed, nothing plugged in. Minimum alternative: single pins in just the 8 holes below. Then continuity-check that pin 1 does not beep against pin 2 or pin 6.


### 9c.1 - soldering: work from the UNDERSIDE (everything is mirrored)

You solder on the side with no chips. Seen from there the header is mirrored: **pin 1 is at the RIGHT end**, next to the microSD slot, on the row further from the board edge. The 8 coloured pads are the ones the LoRa module uses - make sure those 8 are shiny cone-shaped joints that do not touch their neighbours.

_[diagram: pi_zero_w_underside - see PDF]_


### 9c.2 - wiring the SX1278 to the Pi Zero W

Turn the board chip-side up (SD slot on the LEFT, header along the TOP edge). The header has two rows of 20. **Physical pin numbers** count in zig-zag: the row nearer the middle of the board is 1, 3, 5 ... 39 (odd), the row along the edge is 2, 4, 6 ... 40 (even). **Pin 1 is the square pad at the SD-card end, on the inner row.** So pin 2 is right next to it on the edge row, pin 6 is the third pin along the edge row, and pins 19/21/23 are the 10th/11th/12th pins along the inner row, with pin 24 directly beside pin 23 on the edge row.

_[diagram: pi_zero_w_wiring - see PDF]_

**What each wire does:**

- **VCC -> pin 1 (3.3V)**: powers the radio. The SX1278 is a 3.3V chip; pins 2 and 4 are 5V and will destroy it.
- **GND -> pin 6**: common ground. Without it nothing else works.
- **MOSI -> pin 19, MISO -> pin 21, SCK -> pin 23**: the SPI bus. The Pi sends on MOSI, the radio answers on MISO, SCK is the clock that times every bit.
- **NSS -> pin 24 (CE0)**: chip-select. The Pi pulls it low to say 'I am talking to you'. It is what makes the radio appear as `/dev/spidev0.0`.
- **RST -> pin 15 (GPIO22)**: lets the gateway program reset the radio at start-up.
- **DIO0 -> pin 11 (GPIO17)**: the radio raises it when a packet arrives. Wired for completeness; the gateway program reads the same flag over SPI, so a bad DIO0 wire will not stop reception.

**Jumpers:** the Pi header and most SX1278 breakouts both have male pins, so use **female-to-female** jumper wires. Power the Pi through **PWR IN** (the micro-USB at the corner), never with the LoRa module's wires.

> **WARNING:** Antenna on BEFORE power. Transmitting with no antenna can damage the SX1278. Double-check VCC is on pin 1, not pin 2, before plugging in.

| SX1278 pin | Pi physical pin | Note |
|---|---|---|
| VCC | **1** (3.3V) | never 2 or 4 (5V) |
| GND | **6** |  |
| MOSI | **19** (GPIO10) |  |
| MISO | **21** (GPIO9) |  |
| SCK | **23** (GPIO11) |  |
| NSS / CS | **24** (GPIO8 / CE0) |  |
| RST | **15** (GPIO22) |  |
| DIO0 | **11** (GPIO17) |  |

**PASS:** G1 complete: Pi boots, SSH + SPI work, SX1278 wired to the header with antenna attached.


### 9d - run without a laptop (auto-start, done 2026-12-07)

The gateway program is installed as a **systemd service** called **nileguard-gateway**: it starts on its own at boot and restarts itself if it crashes. So the Pi only needs power: a **5 V / 2 A phone charger** in the **PWR** micro-USB port. A power bank also works if it has an always-on / low-current mode (many switch themselves off under a load as light as a Pi Zero).

| Do | Command (over ssh) |
|---|---|
| See if it is running | `systemctl status nileguard-gateway` |
| Watch its live log | `sudo journalctl -u nileguard-gateway -f` |
| Stop it (before running it by hand) | `sudo systemctl stop nileguard-gateway` |
| Start / restart it | `sudo systemctl restart nileguard-gateway` |

> **Boot time:** measured 2 min 25 s on 2026-12-07 (single-core Pi Zero; NetworkManager joining Wi-Fi took 56 s, cloud-init 30 s). cloud-init only did the first-boot setup, so it is now switched off (`/etc/cloud/cloud-init.disabled`). New boot time: **not measured yet** - reboot once with the hotspot screen open, then run systemd-analyze. Wi-Fi settings live in /etc/netplan and are not affected. **If the Pi ever fails to rejoin Wi-Fi:** put the SD card in the PC, open the boot partition, and add ` cloud-init=enabled` to the end of the single line in cmdline.txt; cloud-init then runs again from the card's network-config file.

> Under the service there is no keyboard, so use the web page (nileguard-gw.local:8080) for ON/OFF. Two copies of the gateway cannot share the radio: stop the service before running the script by hand. The Pi joins the iPhone hotspot at boot; keep the hotspot screen open while it starts. In the field it needs the farm's Wi-Fi or a 4G router instead.


## Stage 9e - plug and play: the gateway's Wi-Fi setup mode

In the real system nobody connects to the Pi. The gateway sends readings **out** to the cloud and asks the cloud for valve commands (outbound HTTPS only, so it works behind any router, no port forwarding), and the farmer uses the cloud dashboard from anywhere. The page at nileguard-gw.local:8080 is for bench work and maintenance. What the gateway does need is **internet at any farm**, without a laptop or a password typed in beforehand. That is the service **nileguard-wifi-setup** (`wifi_setup.py`):

1. At power-up the Pi waits **90 s** for any Wi-Fi it already knows.
2. None found: it scans the nearby networks, then makes its own Wi-Fi **NileGuard-Setup-XXXX** (XXXX = end of its MAC address), password **nileguard** - print both on the gateway's label.
3. Join it with a phone or laptop: the 'sign in to network' popup opens the setup page by itself, like hotel Wi-Fi (or open http://4.3.2.1). (How: every web address points at the Pi, and the OS's own connectivity check gets redirected to the setup page. The network is run by wpa_supplicant + dnsmasq offering WPA-PSK only, because an Android phone could not join NetworkManager's own hotspot.)
4. Pick the farm's network, type its password, press **Connect the gateway**. The setup network disappears (the phone's popup may close), and the Pi joins the farm Wi-Fi and remembers it for good.
5. Wrong password: the setup network comes back within about a minute with the reason on the page.
6. Nobody uses it for 10 min: it switches off, retries the known networks for 90 s, and repeats. So the gateway can never lock itself out - if the usual Wi-Fi was only switched off, it reconnects as soon as it is back.
7. Wi-Fi lost for more than 3 min while running: setup mode comes back until it is fixed.

> The LoRa side keeps running the whole time: readings are kept, and the local rule (G8) keeps irrigating without internet. Install on the Pi: `bash ~/nileguard/install_wifi_setup.sh`. Log: `sudo journalctl -u nileguard-wifi-setup -f`. Technician only: the page itself is at http://4.3.2.1. Test the page on any PC without touching its network: `python wifi_setup.py --dry-run --port 8081`. A USB 4G dongle (HiLink type) would remove the need for farm Wi-Fi entirely; not bought yet.


## Stage 10 - battery power, designed and calculated (v3, 2026-11-28)

Chain: **2x18650 (2S) -> 2S BMS -> MP1584 buck at 5.0V -> 5V row + GND row (the star point) -> (A) ESP32 VIN, (B) relay.** The ESP32's own regulator makes 3.3V for the LoRa radio and the sensors (3V3 row).

**PASS:** **2026-12-07: battery power works.** Wired with the four power rows of Stage 2. Step 1, sketch **NileGuard_Battery_StepTest** (TEST_LORA = false): relay ON/OFF every 5 s on the battery, LED solid the whole time. Step 2: **NileGuard_Battery_PiTest** on the battery with LoRa, switched from the Pi's web page. **No capacitors were fitted** (none of C1-C6).

> **What that proves:** the 2026-11-28 restart loop was the **wiring resistance** (the long side rails, ~3.6 ohm measured), exactly the first row of the 10.3a table. Short rows with one jumper per part fixed it on their own. The capacitors in 10.4-10.7 are now **margin, not the fix**: fit them before the 24 h soak (N9), before LoRa range tests at 17 dBm (today's firmware sends at 10 dBm), and before the field, where a sagging battery leaves less headroom.

**Battery step test** (sketch **NileGuard_Battery_StepTest**, no Serial Monitor needed): flash it over USB, unplug USB, connect the battery. Step 1 with `TEST_LORA = false` runs the ESP32 + relay only. Step 2 with `true` also checks the LoRa chip and sends a packet on every relay switch. LED: solid = OK; fast flashing forever = the ESP32 restarted by itself (brownout / freeze), relay held OFF; slow flashing forever = LoRa stopped answering. Unplug and replug the battery to clear it.

> **What happened on the bench (2026-11-28).** On USB the node ran perfectly: packets every 10 s at -42 dBm. On the buck it went into a restart loop (the blue LED repeating its start-up blinks), and not one packet reached the Pi, not even an answer to a ping. Measured: buck **5.10V** with nothing connected, **4.81V** at the ESP32's VIN pin with the node running. The rest of this stage explains that with datasheet numbers and fixes it **without raising the buck voltage**.


### 10.1 What each part can take (datasheet limits)

| Part | Limit that matters | Source |
|---|---|---|
| 2x18650 in series | 6.0 V (empty) to 8.4 V (full), 3.0-4.2 V per cell | Li-ion standard |
| 2S BMS (blue board) | protection only; passes the pack voltage through unchanged | - |
| MP1584 buck | input 4.5-28 V, output 0.8-25 V, 3 A max | [MP] |
| AMS1117-3.3 (ON the ESP32 board) | dropout 1.1 V typ / **1.3 V max** -> needs VIN >= **4.6 V**; absolute max input 15 V; needs 22 uF on its output (already on the board). **Check yours:** read the 3-pin chip near the USB port. 'AMS1117' = this row. 'ME6211', 'SPX3819', 'RT9013' etc. are low-dropout parts that need only ~3.5 V, so VIN headroom would NOT be the cause on such a board. | [AMS], [DEVKIT] (reference board) |
| ESP32-WROOM-32 module | 3.0-3.6 V (absolute max **3.6 V**); its supply must be able to give >= 0.5 A | [WROOM] Tables 12-13 |
| ESP32 CPU, radio off | 30-68 mA at 240 MHz, dual core | [ESP32] Table 4-2 |
| ESP32 brownout detector | resets the chip if its 3.3 V drops below ~2.43 V | [IDF] |
| SX1278 LoRa | 1.8-3.7 V (absolute max **3.9 V**). RX 11.5 mA; TX **87 mA at 17 dBm**, 120 mA at 20 dBm (20 dBm only at 1% duty) | [SX] Table 6, 5.4.3 |
| Relay SRD-05VDC-SL-C | coil 70 ohm / 71.4 mA (0.36 W) or 55 ohm / 89.3 mA (0.45 W); pulls in at <= 3.75 V; max **6.5 V**; operate time 10 ms | [SRD] |
| DHT22 / soil module | ~1.5 mA / < 10 mA (estimates, small either way) | estimate |


### 10.2 Current budget (worst case)

| Rail | What draws from it | Current |
|---|---|---|
| 3.3 V (ESP32 3V3 pin) | ESP32 + LoRa listening + DHT22 + soil + LEDs | 94 mA |
| 3.3 V, radio sending | LoRa TX at 17 dBm instead of listening | **170 mA** (202 at 20 dBm) |
| 5 V (buck output) | 3.3 V rail (a linear regulator passes the same current) + AMS1117's own 10 mA + relay coil and LED | **275 mA** peak |
| Battery | 5 V x 275 mA / 85% efficiency / 6.0 V (empty pack) | 269 mA peak |

So the buck runs at about **9%** of its 3 A rating, and the AMS1117 dissipates (5.0 - 3.3) V x 170 mA = **0.29 W**, about +26 C (SOT-223, ~90 C/W). Nothing is overloaded. The problem is **voltage headroom**, not current capacity.


### 10.3 Why it failed on the buck - the calculation

1. The AMS1117 keeps 3.3 V only while VIN >= 3.3 + 1.3 = **4.6 V** (worst case; ~4.4 V typical).
2. From a 5.0 V buck, the wires and breadboard contacts may therefore lose at most 0.40 V at 275 mA. That means **R_path <= 1.46 ohm**, counting the + and - wires together.
3. Measured: 5.10 V open, 4.81 V at VIN while running (current not measured; estimated ~80 mA from the datasheets). So R_path = 0.29 V / 0.08 A = **~3.6 ohm**, about 2.5 times too much. Worn breadboard springs, thin Dupont jumpers and long side rails easily add up to ohms.
4. At peak load (radio sending and relay on): VIN = 5.10 - 3.6 x 0.275 = **~4.1 V**. That is below 4.6 V, so the 3.3 V side sags to ~3.0 V or lower.
5. These are steady-state numbers. The real dip is deeper for a moment, because the radio switches its power amplifier on within microseconds and the long wires (and the buck's control loop) cannot follow that fast. Then either the ESP32 brownout-resets, or the radio glitches mid-send and the sketch freezes until the watchdog restarts it. Both match the restart loop seen on the bench.
6. USB worked because its path is short circuit-board copper from a stiff supply, so the same current loses almost no voltage.


### 10.3a Prove it first - free test, no new parts (10 minutes)

The numbers above rest on two things not yet measured: the node's real current, and which regulator your board has. Note too that the node froze once on USB as well (boot #14, watchdog). So test before buying anything:

1. Re-check the buck with **nothing** connected to its output: it must read **5.0 V**. It was turned up to 5.4 V on 2026-11-28; turn it back down.
2. Read the marking on the ESP32's regulator chip (see 10.1).
3. Wire the buck with the **shortest jumpers you have**: OUT+ into a free hole of the VIN pin's row, OUT- into a free hole of the GND row next to VIN, nothing through the side rails. Pull the relay's VCC jumper for now.
4. Battery on, node running. Measure buck OUT+/OUT- and then the ESP32's VIN/GND pins, within a few seconds of each other. Write both numbers down.
5. Watch the Pi page for 2 minutes.

| Result | Means |
|---|---|
| VIN now ~4.9 V or more AND packets arrive | Confirmed: wiring resistance was the cause. The capacitors and R2 in 10.4-10.7 make it robust. Build those next, then put the relay back. |
| VIN still well below the buck reading | A bad hole or jumper is still in the path. Swap jumpers and holes one by one until the two readings match within 0.1 V. |
| VIN fine (>= 4.85 V) but it still restarts | NOT a headroom problem. Read the LED restart code (10.9) and send it with photos of the wiring, before buying parts. |

> **WARNING:** **Why not just turn the buck up?** 5.4 V would buy 0.4 V and treat the symptom, not the cause. The trimmer screw on these buck boards can reach the battery voltage (up to 8.4 V), and the relay's absolute limit is 6.5 V. Keep it at **5.0 V** and remove the resistance instead. With ~0.3 ohm of wiring, VIN stays at 4.92 V at peak: **0.32 V of margin** above the AMS1117's worst case.


### 10.4 The design

_[diagram: power_v3 - see PDF]_

- **Star wiring.** Pair A (buck -> ESP32 VIN/GND) and pair B (buck -> relay) each get their own wires from the buck output, so the relay's current never flows through the ESP32's supply wires.
- **Short and thick.** Pair A is at most 10 cm long. If your jumpers are thin, use two side by side.
- **Capacitors at the parts they protect** (C1-C5, sized in 10.5). They cover the fast part of each load step.
- **C6 1 uF from EN to GND.** Delays the ESP32's start until the supply has settled (10.5). This fixes "only starts after I press EN".
- **R2 10k from the transistor base to GND.** Holds the relay OFF while the ESP32 boots (10.6).
- **LoRa TX power 10 dBm on the bench**, already in the firmware. Use 17 dBm for range tests only after 10.8 passes, and **never 20 dBm**: the datasheet limits it to 1% duty.


### 10.5 Capacitors - what they can and cannot do

| Question | Calculation | Result |
|---|---|---|
| Can a capacitor carry a whole transmission? | one packet = 127 bytes -> 210 ms on air (Semtech formula, SF7/BW125); C = I x t / dV = 0.087 A x 0.210 s / 0.2 V | **91,427 uF**, impossible. Capacitors do not replace good wiring. |
| How big at the LoRa module? | cover the load step until the regulator reacts (~50 us): C = 0.087 A x 50 us / 0.05 V | 87 uF -> **C4 = 100 uF** + C5 = 0.1 uF ceramic |
| How big at ESP32 VIN? | radio + relay step, ~100 us for the buck: C = 0.18 A x 100 us / 0.1 V | 182 uF -> **C1 = 470 uF** (2.5x margin) + C2 = 0.1 uF |
| Relay? | same idea for the coil switching on (71-89 mA) | **C3 = 100 uF** at the relay pins |
| Why add 0.1 uF ceramics? | electrolytics have ~0.3-1 ohm internal resistance (ESR) and react slowly | the ceramic handles the fastest spikes |
| EN reset delay | board as built: 10k x 0.1 uF = 1 ms. Espressif recommends 10k x 1 uF. Adding C6: tau = 11 ms | chip starts ~15 ms after power is stable, not while the buck is still rising |

- **Voltage rating at least 2x the rail:** use **16 V** parts on both rails (5 V needs >= 10 V, 3.3 V needs >= 6.3 V).
- **Polarity:** the electrolytic's **striped side is minus (GND)**, and the long leg is plus. A reversed electrolytic can bulge or burst.
- **Do not overdo it.** All the capacitors on the buck output together (~700 uF) are normal for these modules. Don't go above ~1000 uF: the buck has to charge it all at switch-on.


### 10.6 Relay driver check (NPN on D22)

| Quantity | Calculation | Value |
|---|---|---|
| Base current | (3.3 - 0.7) V / 1k, minus 0.7 V / 10k into R2 | **2.53 mA** |
| Share of the GPIO limit | 2.53 / 40 mA (ESP32 IOH at max drive) | 6%, fine |
| Current the transistor sinks | module input: (5 - 1.2 V opto LED - 0.2 V) / ~1k (assumed module resistor) | ~3.6 mA |
| Forced beta | 3.6 / 2.53 | 1.4, deep saturation (fully ON) |
| If the module had no opto (bare coil) | 89.3 mA / 2.53 mA | 35, still OK for 2N2222 / S8050 |
| Relay pull-in | 75% of 5 V (datasheet) | <= 3.75 V, so the relay is NOT the weak point |

**Why R2 (10k pull-down):** from reset until setup() runs, D22 is not driven, and the transistor's base floats. Stray pickup can half-switch the relay. Each relay click pulls current from the same supply, which can cause another restart: a loop. R2 holds the base at 0 V until the code takes over. Also check that your relay module has its own flyback diode next to the coil. Most do. If yours has none, solder a 1N4007 across the coil (band to the + side).


### 10.7 Build it

_[diagram: power_bb - see PDF]_

1. **Everything off.** Disconnect the battery and USB.
2. **Buck alone:** battery to buck IN, nothing on OUT. Measure OUT and set exactly **5.00 V** (4.95-5.05 V). Disconnect the battery again.
3. Remove the old wires that fed VIN or the relay through the long side rails.
4. **Pair A:** buck OUT+ into the **5V row**, buck OUT- into its **GND row** (Stage 2), then ONE short jumper from each row to the ESP32's VIN and GND pins, at most 10 cm. These two empty rows are the star point: with the ESP32 seated, its own pin rows have only 1-2 free holes, too few for everything. One extra contact is fine.
5. **C1 470 uF/16 V** across the 5V and GND rows: long leg in the 5V row, stripe in the GND row. **C2 0.1 uF** beside it.
6. **Pair B:** relay VCC and GND jumpers from those same two rows (the transistor's emitter also goes to that GND row). **C3 100 uF** across the relay's VCC/GND.
7. **3V3 side:** ESP32 3V3 pin -> the **3V3 row**, an ESP32 GND pin (3V3 side) -> its **GND row**. LoRa, DHT22 and soil sensor each take VCC/GND from those two rows. **C4 100 uF + C5 0.1 uF** across the LoRa module's VCC/GND, as close to the module as possible.
8. **C6 1 uF**: EN row (top-left pin, antenna end) to GND. **R2 10k**: transistor base to GND.
9. **Continuity check, before any power** (meter on beep): VIN-GND, 3V3-GND and VIN-3V3 must not give a **steady** beep. A short chirp that stops by itself is just the capacitors charging from the meter: fine. A beep that keeps going means a short: find it before powering up.


### 10.8 Power-up test - measure, don't guess

| # | Do / measure | Must read | If not |
|---|---|---|---|
| 1 | Pack voltage (BMS output), node running | >= 7.0 V | charge the cells (below ~6.8 V they are nearly empty) |
| 2 | Buck OUT+/OUT- vs. ESP32 VIN/GND pins | difference <= 0.1 V; VIN >= 4.85 V | pair A too long or thin, or a bad hole: move or double it |
| 3 | ESP32 3V3 pin to GND | 3.25-3.35 V | > 3.6 V: power off and check for a 5 V-to-3.3 V short |
| 4 | Blue LED | solid ON within a few seconds (3 quick dips when a Pi command arrives) | see 10.9 |
| 5 | Pi web page (nileguard-gw.local:8080) | readings every 10 s, boot number constant, brownouts/freezes not rising | see 10.9 |
| 6 | Web page: relay ON for 30 s, measure VIN meanwhile | click; VIN still >= 4.8 V; no reboot in the log | relay branch: pair B, C3, R2 |
| 7 | Leave it 30 min | no REBOOTED lines in the radio log | note the time and pattern, then see 10.9 |

**PASS:** All 7 rows pass on the battery: battery power is done, and N4/N5 work without USB.


### 10.9 If it still restarts - the node tells you why

LED rule since v4 (NileGuard_Battery_StepTest and NileGuard_Battery_PiTest): **solid = OK, flashing = problem.**

| What you see | Meaning | Next step |
|---|---|---|
| Solid ON | running, LoRa answering, no restart since power-on | - |
| 3 quick dips to OFF, then solid | a command from the Pi arrived (PiTest) | - |
| **Fast** flashing that never stops | the ESP32 restarted **by itself**: BROWNOUT (3.3 V side dipped below ~2.4 V) or WATCHDOG (froze, usually the radio mid-send). PiTest keeps running and reports it; StepTest stops with the relay OFF | 10.8 rows 1-2 (battery, pair A, C1); LoRa VCC/GND, C4/C5, antenna |
| **Slow** flashing | LoRa radio not answering on SPI (PiTest retries every 5 s and goes solid if it recovers) | SPI wiring (Stage 7 table), LoRa on the 3V3 row |
| Flicker / dark, again and again | boot loop: power vanishes before the sketch even starts | BMS tripped or battery flat: measure the pack; buck output |
| Works once you unplug the relay's VCC jumper | the relay branch disturbs the supply | R2, C3, pair B wiring |

Unplug and replug the battery to clear a flashing state. With PiTest the same reason also appears on the Pi's web page (last start = BROWNOUT / TASK_WDT, plus lifetime counters) once any packet gets through.


### 10.10 Battery life with the current firmware

Always awake, packet every 10 s, relay on 10% of the time: about 83 mA at 5 V, i.e. 0.49 W from the pack. 2x 2500 mAh cells = 18.5 Wh, 80% usable -> **~30 hours**. Good enough for bench and field-day tests. For weeks in the field the node must deep-sleep between readings (task N6; the ESP32 datasheet lists deep sleep at microamps).


### 10.11 Battery voltage measurement (battery_mv) - why and how

**Why it is needed.** The node runs from a battery that has to be swapped or recharged (core feature C7), and the agreed packet format includes **battery_mv**. Without it nobody knows the battery is low until the BMS cuts the power and the node simply vanishes, possibly with the valve's last command half-done. With it, the Pi's page (and later the cloud) shows the pack voltage in every packet and can warn days ahead.

**Why two resistors.** The ESP32's analog pins can only read up to about 3.1 V, and anything above 3.6 V damages the chip. The 2S pack is 6.0-8.4 V. A **voltage divider** (two resistors in series between pack + and GND) gives a fixed fraction of the pack voltage at its middle point: `V_pin = V_pack x R_bottom / (R_top + R_bottom)`. The firmware multiplies back up. There is no way around it: the ESP32 cannot see the pack voltage otherwise, because everything it is powered from (5 V, 3.3 V) is regulated and stays flat until the very end.

| Choice | Value | Why |
|---|---|---|
| R_top / R_bottom | **100k / 47k** | 8.4 V x 47 / 147 = **2.69 V** at the pin: inside the ADC's good range, below the 3.6 V limit |
| Current it wastes | 8.4 V / 147k = **57 uA** | ~1.4 mAh a day: 0.05% of a 2500 mAh pack, negligible |
| Pin | **D35** (GPIO35) | input-only, ADC1 (works with Wi-Fi/radio), not a boot pin: no caveats |
| Only have 10k? | **two 10k in series** on top, one 10k below | ratio 1/3: 8.4 V -> 2.80 V; wastes 280 uA (still fine). Set BATT_R_TOP = 20000, BATT_R_BOTTOM = 10000 |
| Capacitor (owned) | **0.1 uF ceramic, marked 104**, D35 to GND | steadier readings (the firmware also averages 16 samples). Do **not** use the big electrolytics here (470 / 100 uF): they belong on the power rows |

_[diagram: batt_divider - see PDF]_

_[diagram: batt_breadboard - see PDF]_

1. **Battery disconnected.**
2. Pick an **empty row X**. Put one leg of the **100k** in row X, the other leg in another empty row M (the middle point).
3. Put the **47k** from row M to the **GND row (buck side)**.
4. Run a jumper from **pack +** (the BMS output, the same point as the buck's IN+) into row X. Row X holds **only** this jumper and the 100k leg: it is the one place raw pack voltage enters the breadboard, and the 100k limits it to microamps.
5. Do **not** connect D35 yet. Connect the battery and measure row M to GND: it must read **under 3.0 V** (about pack voltage / 3.1). If it reads the full pack voltage, the 47k is not connected: fix it first.
6. Disconnect the battery, jumper row M -> **D35**.
7. In NileGuard_Battery_PiTest set `BATT_DIVIDER_FITTED = true` (and the resistor values if different). Flash.
8. Check: the Pi's page Battery tile vs. your multimeter on the pack. Within about 3% is good (resistor tolerance and the ADC). If it is consistently off by the same %, scale BATT_R_BOTTOM slightly to match.

**How much is left** (approximate, read with a light load; a voltage gauge is rough):

| Pack voltage | Remaining |
|---|---|
| 8.4 V | 100 % |
| 7.9 V | about 75 % |
| 7.6 V | about 50 % |
| 7.4 V | about 25 % |
| 7.0 V or less | nearly empty - charge |

> **WARNING:** Never connect pack + directly to D35 or to any row used by anything else: 8.4 V on a pin destroys the ESP32. Raw pack voltage enters the breadboard only through the 100k.

> Later: the 3S valve pack can be watched the same way (pack + -> 100k -> D32 -> 27k -> GND: 12.6 V -> 2.68 V), so the Pi can warn before the valve gets too weak to open (below ~10.5 V).


### 10.12 Only if 10.8 still fails after the rebuild

Give the radio its **own 3.3 V regulator** fed from the 5 V star, e.g. a small AMS1117-3.3 module, with C4/C5 at its output, and connect only its GND to the common ground. The radio's 87 mA bursts then never touch the ESP32's regulator. This is the clean fix and still needs **no** buck voltage change.


## Stage 11 - real node -> gateway link (GW-M2)

Working since 2026-11-23 on USB power, and since **2026-12-07 on battery**. On the Pi, the **nileguard-gateway** service (Stage 9d; the script is `~/nileguard/nileguard_gateway.py`) receives readings, logs them to `~/nileguard/readings.csv`, and serves a live page at **http://nileguard-gw.local:8080** with relay ON/OFF, Read-now and Ping buttons. Node sketch for this: **NileGuard_Battery_PiTest**. Every packet carries temperature, humidity, soil, relay state, a sequence number (lost-packet check), the boot number and the reason for the last restart.

1. Control from the web page. Relay ON always auto-switches OFF after the given time (default 60 s, max 30 min). Keyboard commands (`on 1 30` / `off 1` / `read 1` / `ping 1`) only work when the script is run by hand over ssh, with the service stopped.
2. N4 done when seq increases with no gaps on battery power (Stage 10.8 row 7).
3. N5 done when the web page's ON/OFF click arrives, the relay clicks, and the ack shows the new state (relay part passed 2026-12-07; the real valve is Stage 8c).


## Shopping list (status 2026-12-07)

| Item | Why | Priority |
|---|---|---|
| 1N4007 diodes (a few) | Valve flyback, Stage 8c - required before the valve is connected | **Now** |
| Inline fuse holder + 2 A fuse (blade or glass) | Valve pack protection, Stage 8c | **Now** |
| 3S Li-ion charger (12.6 V) and a 2S charger (8.4 V) | A BMS protects cells but does not charge them | **Now** |
| Capacitive soil moisture sensor v1.2 (3.3 V) | Resistive probe corrodes in real soil within weeks (N1, N11) | Soon |
| Resistors 100k + 47k (or 200k + 100k) | Battery voltage divider to GPIO35 for battery_mv (contract field) | Soon |
| Electrolytic capacitors 16 V: 1x 470 uF, 2x 100 uF (+1 spare each) | C1, C3, C4 - margin (not needed to pass, 2026-12-07) | Before the 24 h soak |
| Ceramic capacitors 0.1 uF (code 104), 3-5 pcs | C2, C5 - fast spikes | Before the 24 h soak |
| 1 uF capacitor (ceramic, or electrolytic >= 10 V) | C6 - EN start-up delay | Before the 24 h soak |
| 10k resistors (brown-black-orange) | R2 - relay pull-down | **Now** |
| Solid-core hook-up wire, 22 AWG (or thicker jumpers) | Short, low-resistance pair A / pair B | **Now** |
| 2x20 male pin header, 2.54 mm | Pi header - DONE (soldered 2026-11) | done |
| NPN transistors (2N2222 / BC547 / S8050) + 1k resistors, a few each | Relay drive from the ESP32 (Stage 5/8) | have |
| 1-channel 5V relay module | Replace the dead-on-arrival unit / spare | Soon |
| Buck converter MP1584 - owned; a 2nd one or an AMS1117-3.3 module | Spare / Stage 10.11 radio regulator | Optional |
| 3x18650 + 3S BMS (valve pack) | Stage 8c - have | have |
| Thermo-hygrometer | Better DHT22 cross-check for N3 | Optional |
| INA219 current sensor | Easier N6 sleep-current measurement | Optional |


## Quick reference - pin map v2

| Signal | ESP32 pin | Board side |
|---|---|---|
| Soil AO | D34 (GPIO34) | VIN side |
| 5V row (buck +) -> ESP32 + relay | VIN | VIN side |
| GND rows | GND (both pins) | both |
| 3V3 row -> sensors + LoRa | 3V3 | 3V3 side |
| DHT22 DATA | D4 | 3V3 side |
| Battery sense (planned, divider) | D35 (GPIO35, input-only ADC1) | VIN side |
| Relay drive (via NPN) | D22 | 3V3 side |
| LoRa MOSI / MISO / SCK / NSS | D23 / D19 / D18 / D5 | 3V3 side |
| LoRa RST | D21 | 3V3 side |
| LoRa DIO0 | TX2 (GPIO17) | 3V3 side |
| Spare | RX2 (GPIO16) | 3V3 side |
| Do not use | D2, D15, TX0, RX0 | 3V3 side |


## Sources (read 2026-11-28)

Tags used in Stage 10. Values marked 'estimate' or 'assumed' in Stage 10 are not from a datasheet. Measure them if they matter. All calculations live in tools/power_calcs.py (run it to print them).

| Tag | Document | Where |
|---|---|---|
| [ESP32] | Espressif ESP32 Series Datasheet v5.3, Table 4-2 power modes | documentation.espressif.com/esp32_datasheet_en.pdf |
| [WROOM] | Espressif ESP32-WROOM-32 Datasheet v3.8, Tables 12-14 | documentation.espressif.com/esp32-wroom-32_datasheet_en.pdf |
| [DEVKIT] | ESP32-DevKitC V4 user guide ("one and only one" power source) + schematic (AMS1117-3.3, BAT760 diode on USB 5V, 10k/0.1 uF on EN). This is Espressif's 38-pin REFERENCE board; our 30-pin clone may use different parts, so check the regulator marking (10.1) | docs.espressif.com/projects/esp-dev-kits (esp32-devkitc); dl.espressif.com/dl/schematics/esp32_devkitc_v4_sch.pdf |
| [HDG] | Espressif hardware design guidelines: EN RC delay R = 10k, C = 1 uF; 10 uF + 0.1 uF decoupling | docs.espressif.com/projects/esp-hardware-design-guidelines |
| [IDF] | ESP-IDF Kconfig, brownout detector level 0 = 2.43 V +/- 0.05 | esp-idf components/esp_system Kconfig |
| [AMS] | Advanced Monolithic Systems AMS1117 datasheet: dropout 1.1 typ / 1.3 V max, 15 V max input, 22 uF output | mikrocontroller.net/attachment/426034/AMS1117.pdf |
| [SX] | Semtech SX1276/77/78/79 datasheet Rev 7: Table 6 currents, VDD 1.8-3.7 V, 5.4.3 (+20 dBm at 1% duty) | cdn.sparkfun.com/assets/7/7/3/2/2/SX1276_Datasheet.pdf |
| [SRD] | Songle SRD relay datasheet, coil data chart (5 V: 70 ohm/71.4 mA, 55 ohm/89.3 mA; pull-in 75%) | cdn.shopify.com/s/files/1/0695/1347/8453/files/SRDsongle.pdf |
| [MP] | Monolithic Power MP1584: 4.5-28 V in, 3 A, 1.5 MHz | monolithicpower.com (MP1584 product page) |
| field reports | RadioLib troubleshooting (radio resets on TX = weak supply); breadboard contact-resistance measurements (Digi-Key forum, EEVblog); ESP32 + battery brownouts (esp32.com) | github.com/jgromes/RadioLib/wiki/Troubleshooting-Guide; forum.digikey.com; eevblog.com; esp32.com |

Generated by tools/build_bringup_guide.py (+ tools/diagrams.py, tools/diagrams_power.py, tools/power_calcs.py). Edit those and re-run; don't hand-edit this file. Bench history and findings: NileGuard_Node_Wiring_Log.tex.
