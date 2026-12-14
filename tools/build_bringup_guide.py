"""Builds NileGuard_Node_Bringup_Guide.pdf AND .md (v4, 2026-12-07) from one content list.

Run:  python tools/build_bringup_guide.py      (from the Current folder or anywhere)
Needs: matplotlib, reportlab. Diagrams come from tools/diagrams.py.
Edit CONTENT below, re-run, both files regenerate together, so they can't drift apart.
"""
import os
import tempfile

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

import diagrams
import diagrams_power
import power_calcs

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.dirname(HERE)
PDF = os.path.join(OUT_DIR, "NileGuard_Node_Bringup_Guide.pdf")
MD = os.path.join(OUT_DIR, "NileGuard_Node_Bringup_Guide.md")
TITLE = "NileGuard Field Node - Bring-Up Guide (v4)"
VERSION_LINE = "v4 (2026-12-07)"
R = power_calcs.compute()          # every power number in Stage 10 comes from here
SP = power_calcs.SPEC

# --------------------------------------------------------------------------
# CONTENT. Block types: h1 h2 p bullets steps table code pass warn note img pb
# Inline markup: <b>..</b> <i>..</i> <font face='Mono'>..</font> (also used for md)
# --------------------------------------------------------------------------
C = []
def h1(t): C.append(("h1", t))
def h2(t): C.append(("h2", t))
def p(t): C.append(("p", t))
def bullets(*t): C.append(("bullets", t))
def steps(*t): C.append(("steps", t))
def table(*rows): C.append(("table", rows))
def code(t): C.append(("code", t))
def ok(t): C.append(("pass", t))
def warn(t): C.append(("warn", t))
def note(t): C.append(("note", t))
def img(name, w=13.2): C.append(("img", (name, w)))
def pb(): C.append(("pb", None))

M = "<font face='Mono'>"
E = "</font>"

C.append(("title", None))
p("<b>Goal:</b> reach <b>NODE-M1</b> (N1-N2, bench powered up) and <b>NODE-M2</b> (N3-N5, core "
  "behavior proven), plus <b>GW-M1</b> (G1-G2, gateway testable without real hardware). One small stage "
  "at a time, with a pass/fail test after every stage. Written for zero prior electronics experience.")
p("<b>Your node board:</b> 30-pin ESP32-WROOM-32 DevKit (CP2102 USB chip). <b>Your gateway:</b> "
  "Raspberry Pi Zero W V1.1 (original Zero W, not Zero 2 W), sold <b>without header pins</b>.")
h2("What changed in v4 (2026-12-07) - battery works, power rows, the valve")
bullets(
    "<b>Battery power works.</b> On the battery, the relay cycled every 5 s with the LED solid (sketch "
    "<b>NileGuard_Battery_StepTest</b>), and then the Pi switched the relay over LoRa from its web page "
    "(<b>NileGuard_Battery_PiTest</b>). Both passed <b>with no capacitors fitted</b>: the 11-28 failure was the "
    "wiring resistance of the long side rails, and the short power rows fixed it (Stage 10).",
    "<b>No more side rails.</b> Power now goes through four plain breadboard <b>rows</b> (Stage 2): the buck's + and - "
    "each go into one row, and from there one jumper to the ESP32 and one to the relay (and the transistor's emitter on "
    "that GND row). The ESP32's 3V3 pin and a GND pin feed two more rows for the sensors and the LoRa module. "
    "<b>Every signal pin is unchanged</b> (pin map v2).",
    "<b>Stage 8c - the real valve:</b> a 12 V solenoid valve on its own 3S pack, switched by the relay's COM + NO "
    "contacts, with a fuse and a 1N4007 diode. New diagram. No second buck converter is needed: the relay's '5 V' is "
    "only its coil.",
    "<b>New LED rule</b> for the battery sketches: solid = OK, fast flashing = it restarted by itself (power problem), "
    "slow flashing = LoRa not answering (Stage 10.9).",
    "<b>Pi gateway starts by itself at boot</b> (a systemd service, Stage 9d): plug in power, no laptop or SSH needed.",
    "Sketches now live in the project folder: <b>Current\\firmware</b>.",
)
h2("What changed in v3 (2026-11-28) - battery power redesigned")
bullets(
    "<b>Stage 10 is rewritten</b> as a full power design with datasheet limits, calculations, a schematic and a "
    "breadboard close-up. Bench finding: the node ran on USB but kept restarting on the buck converter, and no "
    "packet ever reached the Pi.",
    "<b>Most likely cause</b> (confirm with the free test in 10.3a before buying parts): the ESP32 board's own "
    "3.3V regulator (AMS1117 on Espressif's reference board; check yours) needs VIN of at least "
    f"<b>{R['vin_min_guaranteed']:.1f} V</b> in the datasheet's worst case. From a 5.0V buck that leaves only "
    f"{R['drop_budget_V']:.2f} V that the wiring may lose. "
    f"The breadboard path measured about <b>{R['r_meas_ohm']:.1f} ohm</b>, enough to pull VIN to about "
    f"{R['vin_pred_peak']:.1f} V at peak load.",
    "<b>Fix: no voltage increase.</b> The buck stays at 5.0V. What changes: short star wiring, capacitors at the parts "
    "they protect, a 1 uF reset-delay capacitor on EN, and a 10k pull-down on the relay transistor.",
    "<b>Firmware NileGuard_Battery_PiTest</b> now reports its own restarts with no Serial Monitor. The LED shows "
    "the reason at power-up, and the Pi shows lifetime brownout and freeze counters.",
)
h2("What changed in v2 (2026-11-14)")
bullets(
    "<b>The ESP32 now sits ON the breadboard</b>, straddling the centre gap, instead of beside it. "
    "Only 3 pins on its VIN side are used (VIN, GND, D34); everything else is on the 3V3 side.",
    "<b>New pins:</b> LoRa RST <b>D14 -> D21</b>, LoRa DIO0 <b>D27 -> TX2 (GPIO17)</b>, relay IN <b>D26 -> D22</b>. "
    "Old sketches will not work with the new wiring; the sketches in Current\\firmware are already updated.",
    "<b>Two power rails:</b> 3.3V rail (sensors + LoRa) and a separate 5V rail (relay only).",
    "<b>Relay is driven through an NPN transistor.</b> Bench finding: driving this 5V active-low relay "
    "straight from a 3.3V ESP32 pin leaves it stuck ON (leak current), and running the relay on 3.3V is "
    "too weak to pull the coil in. The transistor fixes both.",
    "<b>Soil sensor is a 4-pin resistive module</b> (not capacitive). Dry ~ 0 raw, wet ~ 4095 raw: "
    "calibration direction is dry = LOW, wet = HIGH.",
    "<b>Pi:</b> needs a 2x20 header soldered first; OS is chosen with Raspberry Pi Imager's device "
    "filter (32-bit), not by hunting for a 'Bullseye' entry.",
)
h2("How to read the diagrams")
p("ESP32 in the middle, pins labelled exactly as printed on your board (antenna at the top, USB at the "
  "bottom). Yellow pin = used. Dark-red pin = <b>do not use</b>. Colours: <font color='#d62828'><b>red</b></font> = 3.3V, "
  "<font color='#e85d04'><b>orange-red</b></font> = 5V, <b>black</b> = GND, <font color='#1f6fd1'><b>blue</b></font> = sensor signal, "
  "<font color='#2a9d4b'><b>green</b></font> = SPI, <font color='#f08c00'><b>orange</b></font> = control, "
  "<font color='#999999'><b>grey</b></font> = wired in an earlier stage. A dot means connected; lines that "
  "cross without a dot are not connected.")
pb()

h1("Stage 0 - Safety rules (read once, keep forever)")
bullets(
    "<b>One power source at a time.</b> Espressif: the board must be powered from \"one and only one\" of USB, "
    "the 5V/VIN pin or the 3V3 pin, \"otherwise the board and/or the power supply source can be damaged\". "
    "To upload code: unplug the buck from VIN first, then plug in USB.",
    "<b>Battery power always goes through the buck</b> (set to 5.0V) into VIN. Never connect the raw pack "
    "(6-8.4V) to anything on the breadboard, and never feed the 3V3 pin or the 3V3 row.",
    "<b>The 12 V valve pack never touches the breadboard.</b> It only goes to the relay's COM/NO screw terminals "
    "and the valve (Stage 8c).",
    "<b>Trim the buck with NOTHING connected to its output</b>, measure it, then connect. The 5V side must stay "
    "4.75-5.25V. The relay's absolute limit is 6.5V, and the ESP32 module's is 3.6V on its 3.3V side.",
    "<b>LoRa module = 3.3V only.</b> 5V destroys it. On the Pi: pin 1, never pin 2 or 4.",
    "<b>Never connect the 3V3 row to the 5V row</b>, and never put a + and a GND in the same row (that shorts the supply).",
    "<b>Never transmit LoRa without its antenna attached.</b>",
    "Read each module's own pin labels before plugging in - pin order varies between makers.",
    "Check polarity (VCC/GND) before every power-up. Unplug USB before rewiring.",
    "Pins <b>D2, D15</b> (boot pins) and <b>TX0, RX0</b> (USB serial) are off-limits.",
)

h1("Software setup (one time)")
h2("ESP32 - Arduino IDE")
steps(
    "Install <b>Arduino IDE 2.x</b> (arduino.cc).",
    "File -> Preferences -> Additional Boards Manager URLs: "
    f"{M}https://espressif.github.io/arduino-esp32/package_esp32_index.json{E}",
    "Boards Manager -> install <b>esp32 by Espressif Systems</b> (bench uses 3.3.x).",
    "Libraries: <b>DHT sensor library</b>, <b>Adafruit Unified Sensor</b>, <b>LoRa</b> (sandeepmistry).",
    "USB driver: this board's chip is <b>CP2102</b>. If no COM port appears, install the official Silicon "
    f"Labs driver ({M}pnputil /add-driver silabser.inf /install{E}). Expect to redo this on any new PC.",
    "Tools -> Board -> <b>ESP32 Dev Module</b>; Tools -> Port -> the CP210x COM port. Serial Monitor at <b>115200</b>.",
)
h2("Raspberry Pi - Imager + SSH")
p("See Stage 9. Tools: Raspberry Pi Imager (flashes the card) and VS Code's Remote - SSH extension (edits code on the Pi).")
pb()

h1("Stage 1 - ESP32 alive")
p("<b>Wiring:</b> none. Plug the ESP32 into the PC by USB. Sketch: <b>NileGuard_Stage1_Alive</b>.")
code('void setup() { Serial.begin(115200); }\nvoid loop()  { Serial.println("ESP32 alive"); delay(1000); }')
ok("Serial Monitor prints \"ESP32 alive\" once a second; the board's power LED is on.")
note("Fails? Wrong COM port or missing CP2102 driver - not wiring, nothing is wired yet.")

h1("Stage 2 - seat the ESP32 and build the four power rows")
steps(
    "<b>Seat the ESP32 across the centre gap</b>: one row of pins on the a-e side, the other on the f-j side. "
    "If both pin rows land on the same side, every row shorts a left pin to a right pin - check before USB.",
    "Each pin now owns a breadboard row; the free hole(s) next to it are where its wire goes.",
    "<b>Pick four EMPTY rows</b> away from the ESP32's pins (not the side rails). The 5 holes of one row are one "
    "metal strip inside the board, so everything plugged into a row is connected: a row is a small, short rail.",
)
img("stage2")
table(["Row", "Fed by", "Taps off it (one jumper each)"],
      ["<b>5V row</b>", "buck <b>OUT+</b> (5.0 V)", "ESP32 <b>VIN</b>; relay <b>VCC</b> (Stage 5)"],
      ["<b>GND row</b> (buck side)", "buck <b>OUT-</b>", "ESP32 <b>GND</b> (VIN side); relay <b>GND</b>; transistor <b>emitter</b> (Stage 5)"],
      ["<b>3V3 row</b>", "ESP32 <b>3V3</b> pin", "DHT22 VCC, soil VCC, LoRa VCC (Stages 3, 4, 7)"],
      ["<b>GND row</b> (3V3 side)", "ESP32 <b>GND</b> (3V3 side)", "DHT22, soil and LoRa GND"])
p("This is <b>parallel</b> wiring: the ESP32 and the relay each take 5 V straight from the 5V row, and the buck "
  "supplies both currents added together. The two GND rows are joined through the ESP32 itself (its two GND pins "
  "are connected on the board); the extra wire between them at the bottom of the diagram is an optional backup.")
ok("Multimeter on DC volts, red probe in the 5V row, black in its GND row: <b>~5.0 V</b>, no minus sign. "
   "Then 3V3 row to its GND row: <b>~3.3 V</b>.")
warn("Never join the 5V row and the 3V3 row. Unplug immediately if either reading is wrong.")
note("<b>Uploading code over USB:</b> pull the buck's OUT+ jumper first (one power source at a time, Stage 0). "
     "On USB the board's VIN pin feeds the 5V row from the USB side instead, so the relay still works on the bench.")
pb()

h1("Stage 3 - DHT22 (temperature / humidity)")
p("Your breakout's pin order is <b>GND / VCC / DATA</b> (left to right, read from its own silkscreen). "
  "Sketch: <b>NileGuard_Stage3_DHT22</b>.")
img("stage3")
table(["DHT22 pin", "Goes to"], ["VCC", "3V3 row"], ["GND", "GND row (3V3 side)"], ["DATA", "<b>D4</b>"])
ok("Serial prints temperature and humidity every 2 s; breathing on the sensor raises humidity.")
note("\"Failed to read\"? Most often a bad jumper: a female end pushed into a breadboard hole makes no contact. "
     "Use male-to-female with the male end in the breadboard.")
pb()

h1("Stage 4 - soil moisture sensor (4-pin resistive)")
p("The module has VCC / GND / DO / AO. <b>DO is not used.</b> AO must go to D34 because the safe analog inputs "
  "(D32-D39) are all on the VIN side - this is one of only three VIN-side pins used. "
  "Sketch: <b>NileGuard_Stage4_SoilSensor</b>.")
img("stage4")
table(["Soil pin", "Goes to"], ["VCC", "3V3 row"], ["GND", "GND row (3V3 side)"], ["AO", "<b>D34</b> (left side)"], ["DO", "leave empty"])
ok("A number prints every second and it <b>changes clearly</b> when the probe goes into water. Which direction "
   "is not settled yet: on 2026-11-01 open air read ~0, on 2026-12-07 it read ~4090. Either the module reads HIGH "
   "when dry, or AO is touching/swapped with VCC. The 1-minute dip test in Stage 6.2 decides it.")
note("Resistive probes corrode over weeks in wet soil - fine for the bench, re-evaluate before field deployment.")
pb()

h1("Stage 5 - relay (N2's click test) - NODE-M1 ends here")
h2("Already proven by hand (2026-11-14)")
p("With relay VCC on 5V and GND connected: IN unplugged = OFF (red LED only); IN touched to GND = click, "
  "green LED on, COM-NO closes. That satisfies N2's \"relay audibly clicks when driven directly\": "
  "<b>NODE-M1 (N1 + N2) is done.</b> One of the two relay boards is dead on arrival (no LEDs ever) - set it aside.")
h2("Driving it from the ESP32: use an NPN transistor")
p("A 3.3V ESP32 pin can't cleanly release this 5V active-low board (it sticks ON), and the coil won't pull in "
  "at 3.3V. A transistor reproduces exactly what worked by hand: it connects IN to GND (ON) or leaves it "
  "unconnected (OFF).")
img("stage5")
table(["Part / pin", "Goes to"],
      ["Relay VCC", "<b>5V row</b>"], ["Relay GND", "GND row (buck side)"],
      ["ESP32 <b>D22</b>", "1k resistor (brown-black-red) -> transistor <b>base</b>"],
      ["Transistor <b>emitter</b>", "GND row (buck side)"], ["Transistor <b>collector</b>", "relay <b>IN</b>"])
warn("Transistor leg order differs by part (2N2222, BC547 and S8050 are not all the same). Look up E-B-C for the "
     "exact number printed on yours before wiring. Leave COM / NO / NC unwired for now.")
p(f"Sketch: <b>NileGuard_Stage5_Relay</b>, with {M}USE_TRANSISTOR 1{E} (HIGH = ON). Multimeter on continuity "
  "across <b>COM + NO</b>.")
ok("Click every 2 s, green LED follows the Serial Monitor's ON/OFF, COM-NO beeps only while ON.")
note("COM+NC is the opposite pair (closed while OFF). The valve will use COM + NO so it stays shut on any reset or power loss.")
pb()

h1("Stage 6 - N3: calibrate the soil sensor for real")
h2("6.1 What the sensor actually measures")
p("The two prongs measure how easily current flows through whatever is between them. That depends on the water, "
  "but also on the <b>salts and fertilizer</b> dissolved in it, the <b>soil type</b>, how <b>tightly packed</b> the "
  "soil is, and how <b>deep</b> the prongs go. So:")
bullets(
    "<b>Open air is not 'dry soil'.</b> Air conducts nothing, so it reads one extreme of the scale. Dry soil still "
    "conducts a little and reads somewhat in from that end.",
    "<b>A glass of water is not 'wet soil'.</b> Tap water, distilled water and soaked soil all read differently. "
    "A glass of water is only a quick check that the sensor responds.",
    "So <b>calibrate in the same soil the node will sit in</b>, at the same depth. Calibrating in air and water "
    "would make 0% and 100% mean nothing in the field.",
)
h2("6.2 First: which way does yours go? (1 minute)")
steps(
    "Watch the raw number with the probe in the air.",
    "Dip the prongs (only the prongs, never the module board) into a glass of water.",
    "Note whether the number goes <b>down</b> or <b>up</b> (either can be right; it only sets which of DRY/WET is "
    "the larger number). "
    "If it does not move at all, check the wiring: AO -> D34, VCC -> 3V3 row, GND -> GND row, and the two wires "
    "between the probe and the little board.",
)
h2("6.3 The two calibration points")
table(["Point", "How to make it", "Means"],
      ["<b>DRY</b> (0%)", "A cup of the field's soil, <b>dried</b> for 2-3 days in the sun (or 1-2 h in a low oven), "
       "pressed down about as firmly as in the field", "too dry: the plant is stressed"],
      ["<b>WET</b> (100%)", "The same soil, watered until water pools on top, then left to <b>drain for ~30 min</b> "
       "(cup with holes in the bottom)", "<b>field capacity</b>: the most water the soil can hold after draining, "
       "the useful 'full' point for irrigation"])
steps(
    "Mark a depth line on the probe (e.g. 3 cm) and always push it in to that line.",
    "For each cup: push in, wait 10 s, read the number (the PiTest packet shows it as moisture=). Pull out, push in "
    "at a different spot, read again. <b>3 readings per cup, take the average.</b> Wipe the prongs between cups.",
    "Write both averages down (dry and wet) with the date and the soil used.",
    f"Put them in the sketch: {M}SOIL_RAW_DRY = &lt;dry average&gt;; SOIL_RAW_WET = &lt;wet average&gt;;{E} and "
    "re-flash. The sketch's map() works in either direction, so it does not matter which number is larger.",
    "Optional third point (better curve): weigh 200 g of the dry soil, add 30 g of water (= 15% by weight), mix, "
    "read it. If it lands far from where a straight line between DRY and WET would put it, tell the cloud pair: "
    "the decision engine should use the curve, not a straight line.",
    "Cross-check the DHT22 against any reference thermometer / hygrometer (a phone weather reading is a weak but "
    "acceptable bench check).",
)
ok("Two (or three) averaged numbers recorded, and the % on the Pi's page reads ~0 in the dry cup and ~100 in the "
   "drained wet cup.")
note("Resistive prongs slowly corrode while current flows, which shifts the numbers over weeks. Re-check the DRY/WET "
     "points before a field test; a capacitive sensor avoids this (shopping list).")

h1("Stage 7 - N4: LoRa radio transmits a reading")
p("SX1278 433 MHz. <b>VCC on the 3V3 row only. Antenna attached before power.</b> Sketches: "
  "<b>NileGuard_Stage7_LoRa</b>, then <b>NileGuard_Combined_Test</b> (DHT22 + soil + LoRa).")
img("stage7")
table(["SX1278 pin", "ESP32 pin", "Note"],
      ["VCC", "3V3 row", "never 5V"], ["GND", "GND row (3V3 side)", ""],
      ["MOSI", "<b>D23</b>", "SPI"], ["MISO", "<b>D19</b>", "SPI"], ["SCK", "<b>D18</b>", "SPI"],
      ["NSS / CS", "<b>D5</b>", "SPI chip-select"],
      ["RST", "<b>D21</b>", "moved from D14 in v2"], ["DIO0", "<b>TX2</b> (GPIO17)", "moved from D27 in v2"])
code("LoRa.setPins(5, 21, 17);   // NSS, RST, DIO0\nif (!LoRa.begin(433E6)) { /* check wiring */ }")
ok("\"LoRa init OK\", then \"LoRa sent: node_id=1,zone=A,moisture=...,seq=N\" every 3 s, no resets.")
note("N4 is only formally done when the gateway (G3) receives and parses these packets - see Stage 9 + 11.")
pb()

h1("Stage 8 - N5: command in, relay out, confirm back - NODE-M2 ends here")
p("Firmware that (1) listens for a LoRa command packet, (2) drives D22 to match, (3) replies with the state "
  "actually reached. First pass: relay output side unwired, same click test as Stage 5. The command source "
  "is the Pi gateway (Stage 11) - no second ESP32 needed.")
h2("8a - full node test WITHOUT the Pi (power distribution)")
p("Sketch <b>NileGuard_Node_Full</b>: sensors + LoRa packet every 10 s, and the relay cycles by itself (5 s ON / "
  "5 s OFF). Every switch is checked: soil reading just before vs. 150 ms after (the soil sensor runs off 3.3V, so a "
  "jump means the 3.3V rail sagged), LoRa chip still answering, DHT22 still reading, and at boot whether the last "
  "reset was a brownout. A PASS/FAIL summary prints every 20 switches. Serial Monitor: on / off / auto / send / stats.")
ok("Summary says POWER DISTRIBUTION: PASS and the boot line never says BROWNOUT. Bench result 2026-11-23 on USB "
   "power: 40 + 14 switches, soil jump 0-22 counts (limit 150), 0 DHT22 failures, 0 LoRa dropouts, no brownout.")
h2("8b - with the Pi")
p("Sketch <b>NileGuard_Node_Pi</b> (USB) or <b>NileGuard_Battery_PiTest</b> (battery, no Serial Monitor): same sensors "
  "+ packets, but the relay only moves on a command from the gateway "
  "(<font face='Mono'>cmd=valve,node_id=1,state=1,dur=60,cid=N</font>) and answers "
  "<font face='Mono'>ack=N,node_id=1,valve=1</font>. Auto-closes after dur seconds: a safety timer, so a lost "
  "OFF command can never leave the valve open forever.")
ok("2026-12-07, on battery: the Pi's web page ON/OFF buttons switched the relay over LoRa and the ack came back.")
h2("8c - the real valve (12 V, own pack)")
p("The relay has two separate sides. The <b>coil side</b> (VCC / GND / IN) is the '5 V' part, wired in Stage 5. "
  "The <b>contact side</b> (COM / NO / NC screw terminals) is just a switch, rated <b>10 A at 30 V DC</b> on the "
  "SRD-05VDC relay (check the text printed on yours). So the 12 V valve goes through the contacts directly: "
  "<b>no second buck converter</b>.")
img("valve", 16.0)
table(["From", "To", "Why"],
      ["Valve pack <b>+</b>", "fuse -> relay <b>COM</b>", "the fuse protects the wires if anything shorts; put it as close to the pack as possible"],
      ["Relay <b>NO</b>", "valve <b>+</b>", "NO = open while the relay is off: the valve stays shut on any reset"],
      ["Valve <b>-</b>", "valve pack <b>-</b>", "closes the loop"],
      ["<b>1N4007</b> across the valve", "band (cathode) on the valve's +, other leg on -",
       "absorbs the coil's voltage spike when it switches off; without it the contacts spark"],
      ["Relay <b>NC</b>", "nothing", ""])
steps(
    "Everything off. Wire the 12 V loop exactly as above, screw terminals tight. Leave the valve pack disconnected.",
    "Meter on continuity: valve pack + and - must <b>not</b> beep (no short). The ESP32's GND and the pack's - must "
    "<b>not</b> beep either: the two circuits are separate.",
    "Connect the pack. Measure it: 10.0-12.6 V (3S). Power the node, press ON on the Pi page.",
    "Listen for the relay click and the valve's own clunk; measure ~12 V across the valve while ON, 0 V while OFF.",
)
p("<b>Fuse size:</b> meter on ohms across the disconnected valve; valve current = 12.6 V / ohms (20 ohm -> 0.63 A). "
  "Up to ~0.8 A use a <b>2 A</b> fuse, 0.8-1.5 A use <b>3 A</b>. Easiest part: an automotive blade fuse (mini/ATM or ATO, "
  "rated 32 V) in an inline holder; a 5x20 mm glass fuse works too. Normal (fast) type is fine. The 3S BMS also cuts "
  "off on a short, so a short test you are watching can run without the fuse, but never an unattended one (N9, field). "
  "Check the 1N4007 with the meter on diode mode: ~0.5-0.7 V one way, OL the other.")
warn("If the valve's label shows + and -, follow it: some valves have a diode built in, and then polarity matters. "
     "Do not connect the valve pack's - to any breadboard GND row.")
note("The valve is pressure-operated (needs ~2 m water head). A click with no flow from a low bucket is expected, not a bug. "
     "N5 also wants the ack to report the state the valve <b>actually reached</b>; today the ack reports the commanded "
     "state. A flow sensor or reed switch would close that gap.")
pb()

h1("Stage 9 - G1: Raspberry Pi Zero W gateway")
h2("9a - flash the card (Raspberry Pi Imager)")
steps(
    "Device: <b>Raspberry Pi Zero</b>. OS: the <b>Raspberry Pi OS Lite (32-bit)</b> entry Imager offers for that device. "
    "(64-bit images do not run on the Zero W's ARMv6 chip; letting Imager filter by device avoids picking one.)",
    "Storage: the microSD card. <b>Everything on it is erased</b> - back it up first.",
    "Edit settings: hostname <b>nileguard-gw</b>; username + password (write them down); Wi-Fi name + password, "
    "country <b>EG</b> - the Zero W only joins <b>2.4 GHz</b> networks; Services -> enable SSH (password).",
    "Write, eject, insert into the Pi.",
)
note("If the Pi won't boot or the card corrupts later and the card claims an unusually large capacity, suspect a "
     "fake-capacity card and use a known-good 16-32 GB one.")
h2("9b - boot and connect")
steps(
    "Power into the micro-USB port labelled <b>PWR</b> (the one at the board's end), not <b>USB</b>. A phone charger is fine.",
    "Wait ~90 s (first boot is slow), then on the PC: " + f"{M}ssh &lt;user&gt;@nileguard-gw.local{E}",
    f"{M}sudo raspi-config{E} -> Interface Options -> <b>SPI</b> -> enable; reboot.",
    f"Check: {M}ls /dev/spidev*{E} lists spidev0.0.",
)
ok("SSH login works and /dev/spidev0.0 exists. Software half of G1 done.")
h2("9c - header pins (your board has none)")
p("Solder a <b>2x20 male header</b> (2.54 mm): long pins up on the chip side, solder from the underside, SD card "
  "removed, nothing plugged in. Minimum alternative: single pins in just the 8 holes below. Then continuity-check "
  "that pin 1 does not beep against pin 2 or pin 6.")
h2("9c.1 - soldering: work from the UNDERSIDE (everything is mirrored)")
p("You solder on the side with no chips. Seen from there the header is mirrored: <b>pin 1 is at the RIGHT end</b>, "
  "next to the microSD slot, on the row further from the board edge. The 8 coloured pads are the ones the LoRa module "
  "uses - make sure those 8 are shiny cone-shaped joints that do not touch their neighbours.")
img("pi_zero_w_underside", 15.5)
h2("9c.2 - wiring the SX1278 to the Pi Zero W")
p("Turn the board chip-side up (SD slot on the LEFT, header along the TOP edge). The header has two rows of 20. "
  "<b>Physical pin numbers</b> count in zig-zag: the row nearer the middle of the board is 1, 3, 5 ... 39 (odd), the row "
  "along the edge is 2, 4, 6 ... 40 (even). <b>Pin 1 is the square pad at the SD-card end, on the inner row.</b> "
  "So pin 2 is right next to it on the edge row, pin 6 is the third pin along the edge row, and pins 19/21/23 are the "
  "10th/11th/12th pins along the inner row, with pin 24 directly beside pin 23 on the edge row.")
img("pi_zero_w_wiring", 16.0)
p("<b>What each wire does:</b>")
bullets(
    "<b>VCC -> pin 1 (3.3V)</b>: powers the radio. The SX1278 is a 3.3V chip; pins 2 and 4 are 5V and will destroy it.",
    "<b>GND -> pin 6</b>: common ground. Without it nothing else works.",
    "<b>MOSI -> pin 19, MISO -> pin 21, SCK -> pin 23</b>: the SPI bus. The Pi sends on MOSI, the radio answers on "
    "MISO, SCK is the clock that times every bit.",
    "<b>NSS -> pin 24 (CE0)</b>: chip-select. The Pi pulls it low to say 'I am talking to you'. It is what makes the "
    "radio appear as <font face='Mono'>/dev/spidev0.0</font>.",
    "<b>RST -> pin 15 (GPIO22)</b>: lets the gateway program reset the radio at start-up.",
    "<b>DIO0 -> pin 11 (GPIO17)</b>: the radio raises it when a packet arrives. Wired for completeness; the gateway "
    "program reads the same flag over SPI, so a bad DIO0 wire will not stop reception.",
)
p("<b>Jumpers:</b> the Pi header and most SX1278 breakouts both have male pins, so use <b>female-to-female</b> jumper "
  "wires. Power the Pi through <b>PWR IN</b> (the micro-USB at the corner), never with the LoRa module's wires.")
warn("Antenna on BEFORE power. Transmitting with no antenna can damage the SX1278. Double-check VCC is on pin 1, not "
     "pin 2, before plugging in.")
table(["SX1278 pin", "Pi physical pin", "Note"],
      ["VCC", "<b>1</b> (3.3V)", "never 2 or 4 (5V)"], ["GND", "<b>6</b>", ""],
      ["MOSI", "<b>19</b> (GPIO10)", ""], ["MISO", "<b>21</b> (GPIO9)", ""], ["SCK", "<b>23</b> (GPIO11)", ""],
      ["NSS / CS", "<b>24</b> (GPIO8 / CE0)", ""], ["RST", "<b>15</b> (GPIO22)", ""], ["DIO0", "<b>11</b> (GPIO17)", ""])
ok("G1 complete: Pi boots, SSH + SPI work, SX1278 wired to the header with antenna attached.")
h2("9d - run without a laptop (auto-start, done 2026-12-07)")
p("The gateway program is installed as a <b>systemd service</b> called <b>nileguard-gateway</b>: it starts on its "
  "own at boot and restarts itself if it crashes. So the Pi only needs power: a <b>5 V / 2 A phone charger</b> in "
  "the <b>PWR</b> micro-USB port. A power bank also works if it has an always-on / low-current mode (many switch "
  "themselves off under a load as light as a Pi Zero).")
table(["Do", "Command (over ssh)"],
      ["See if it is running", f"{M}systemctl status nileguard-gateway{E}"],
      ["Watch its live log", f"{M}sudo journalctl -u nileguard-gateway -f{E}"],
      ["Stop it (before running it by hand)", f"{M}sudo systemctl stop nileguard-gateway{E}"],
      ["Start / restart it", f"{M}sudo systemctl restart nileguard-gateway{E}"])
note("<b>Boot time:</b> measured 2 min 25 s on 2026-12-07 (single-core Pi Zero; NetworkManager joining Wi-Fi took "
     "56 s, cloud-init 30 s). cloud-init only did the first-boot setup, so it is now switched off "
     f"({M}/etc/cloud/cloud-init.disabled{E}). New boot time: <b>not measured yet</b> - reboot once with the "
     "hotspot screen open, then run systemd-analyze. Wi-Fi settings live in /etc/netplan and are not affected. "
     f"<b>If the Pi ever fails to rejoin Wi-Fi:</b> put the SD card in the PC, open the boot partition, and add "
     f"{M} cloud-init=enabled{E} to the end of the single line in cmdline.txt; cloud-init then runs again from the "
     "card's network-config file.")
note("Under the service there is no keyboard, so use the web page (nileguard-gw.local:8080) for ON/OFF. Two copies "
     "of the gateway cannot share the radio: stop the service before running the script by hand. The Pi joins the "
     "iPhone hotspot at boot; keep the hotspot screen open while it starts. In the field it needs the farm's Wi-Fi or "
     "a 4G router instead.")
pb()

h1("Stage 9e - plug and play: the gateway's Wi-Fi setup mode")
p("In the real system nobody connects to the Pi. The gateway sends readings <b>out</b> to the cloud and asks the "
  "cloud for valve commands (outbound HTTPS only, so it works behind any router, no port forwarding), and the farmer "
  "uses the cloud dashboard from anywhere. The page at nileguard-gw.local:8080 is for bench work and maintenance. "
  "What the gateway does need is <b>internet at any farm</b>, without a laptop or a password typed in beforehand. "
  f"That is the service <b>nileguard-wifi-setup</b> ({M}wifi_setup.py{E}):")
steps(
    "At power-up the Pi waits <b>90 s</b> for any Wi-Fi it already knows.",
    "None found: it scans the nearby networks, then makes its own Wi-Fi <b>NileGuard-Setup-XXXX</b> "
    "(XXXX = end of its MAC address), password <b>nileguard</b> - print both on the gateway's label.",
    "Join it with a phone or laptop: the 'sign in to network' popup opens the setup page by itself, like hotel "
    "Wi-Fi (or open http://4.3.2.1). (How: every web address points at the Pi, and the OS's own connectivity check "
    "gets redirected to the setup page. The network is run by wpa_supplicant + dnsmasq offering WPA-PSK only, because "
    "an Android phone could not join NetworkManager's own hotspot.)",
    "Pick the farm's network, type its password, press <b>Connect the gateway</b>. The setup network disappears "
    "(the phone's popup may close), and the Pi joins the farm Wi-Fi and remembers it for good.",
    "Wrong password: the setup network comes back within about a minute with the reason on the page.",
    "Nobody uses it for 10 min: it switches off, retries the known networks for 90 s, and repeats. So the gateway can "
    "never lock itself out - if the usual Wi-Fi was only switched off, it reconnects as soon as it is back.",
    "Wi-Fi lost for more than 3 min while running: setup mode comes back until it is fixed.",
)
note("The LoRa side keeps running the whole time: readings are kept, and the local rule (G8) keeps irrigating "
     "without internet. Install on the Pi: " + f"{M}bash ~/nileguard/install_wifi_setup.sh{E}" + ". Log: "
     f"{M}sudo journalctl -u nileguard-wifi-setup -f{E}. Technician only: the page itself is at http://4.3.2.1. Test the page on any PC without touching its network: "
     f"{M}python wifi_setup.py --dry-run --port 8081{E}. A USB 4G dongle (HiLink type) would remove the need for "
     "farm Wi-Fi entirely; not bought yet.")
pb()

h1("Stage 10 - battery power, designed and calculated (v3, 2026-11-28)")
p("Chain: <b>2x18650 (2S) -> 2S BMS -> MP1584 buck at 5.0V -> 5V row + GND row (the star point) -> (A) ESP32 VIN, "
  "(B) relay.</b> The ESP32's own regulator makes 3.3V for the LoRa radio and the sensors (3V3 row).")
ok("<b>2026-12-07: battery power works.</b> Wired with the four power rows of Stage 2. Step 1, sketch "
   "<b>NileGuard_Battery_StepTest</b> (TEST_LORA = false): relay ON/OFF every 5 s on the battery, LED solid the whole "
   "time. Step 2: <b>NileGuard_Battery_PiTest</b> on the battery with LoRa, switched from the Pi's web page. "
   "<b>No capacitors were fitted</b> (none of C1-C6).")
note("<b>What that proves:</b> the 2026-11-28 restart loop was the <b>wiring resistance</b> (the long side rails, "
     "~3.6 ohm measured), exactly the first row of the 10.3a table. Short rows with one jumper per part fixed it on "
     "their own. The capacitors in 10.4-10.7 are now <b>margin, not the fix</b>: fit them before the 24 h soak (N9), "
     "before LoRa range tests at 17 dBm (today's firmware sends at 10 dBm), and before the field, where a sagging "
     "battery leaves less headroom.")
p("<b>Battery step test</b> (sketch <b>NileGuard_Battery_StepTest</b>, no Serial Monitor needed): flash it over USB, "
  "unplug USB, connect the battery. Step 1 with <font face='Mono'>TEST_LORA = false</font> runs the ESP32 + relay "
  "only. Step 2 with <font face='Mono'>true</font> also checks the LoRa chip and sends a packet on every relay switch. "
  "LED: solid = OK; fast flashing forever = the ESP32 restarted by itself (brownout / freeze), relay held OFF; slow "
  "flashing forever = LoRa stopped answering. Unplug and replug the battery to clear it.")
note("<b>What happened on the bench (2026-11-28).</b> On USB the node ran perfectly: packets every 10 s at "
     "-42 dBm. On the buck it went into a restart loop (the blue LED repeating its start-up blinks), and not one "
     "packet reached the Pi, not even an answer to a ping. Measured: buck <b>5.10V</b> with nothing connected, "
     "<b>4.81V</b> at the ESP32's VIN pin with the node running. The rest of this stage explains that with "
     "datasheet numbers and fixes it <b>without raising the buck voltage</b>.")

h2("10.1 What each part can take (datasheet limits)")
table(["Part", "Limit that matters", "Source"],
      ["2x18650 in series", f"{R['pack_v_min']:.1f} V (empty) to {R['pack_v_max']:.1f} V (full), 3.0-4.2 V per cell",
       "Li-ion standard"],
      ["2S BMS (blue board)", "protection only; passes the pack voltage through unchanged", "-"],
      ["MP1584 buck", "input 4.5-28 V, output 0.8-25 V, 3 A max", "[MP]"],
      ["AMS1117-3.3 (ON the ESP32 board)", f"dropout {SP['ams_dropout_typ']} V typ / <b>{SP['ams_dropout_max']} V max</b> "
       f"-> needs VIN >= <b>{R['vin_min_guaranteed']:.1f} V</b>; absolute max input 15 V; needs 22 uF on its output "
       "(already on the board). <b>Check yours:</b> read the 3-pin chip near the USB port. 'AMS1117' = this row. "
       "'ME6211', 'SPX3819', 'RT9013' etc. are low-dropout parts that need only ~3.5 V, so VIN headroom would NOT "
       "be the cause on such a board.", "[AMS], [DEVKIT] (reference board)"],
      ["ESP32-WROOM-32 module", "3.0-3.6 V (absolute max <b>3.6 V</b>); its supply must be able to give >= 0.5 A",
       "[WROOM] Tables 12-13"],
      ["ESP32 CPU, radio off", f"{SP['esp_run_mA_typ']}-{SP['esp_run_mA_max']} mA at 240 MHz, dual core", "[ESP32] Table 4-2"],
      ["ESP32 brownout detector", f"resets the chip if its 3.3 V drops below ~{SP['esp_bod_V']} V", "[IDF]"],
      ["SX1278 LoRa", f"1.8-3.7 V (absolute max <b>3.9 V</b>). RX {SP['sx_rx_mA']} mA; TX <b>{SP['sx_tx17_mA']} mA at 17 dBm</b>, "
       f"{SP['sx_tx20_mA']} mA at 20 dBm (20 dBm only at 1% duty)", "[SX] Table 6, 5.4.3"],
      ["Relay SRD-05VDC-SL-C", f"coil 70 ohm / 71.4 mA (0.36 W) or 55 ohm / 89.3 mA (0.45 W); "
       f"pulls in at &lt;= {R['relay_pickup_V']:.2f} V; max <b>{R['relay_vmax_V']:.1f} V</b>; operate time 10 ms", "[SRD]"],
      ["DHT22 / soil module", f"~{SP['dht_mA']} mA / &lt; {SP['soil_mA']} mA (estimates, small either way)", "estimate"])

h2("10.2 Current budget (worst case)")
table(["Rail", "What draws from it", "Current"],
      ["3.3 V (ESP32 3V3 pin)", "ESP32 + LoRa listening + DHT22 + soil + LEDs", f"{R['i33_idle']:.0f} mA"],
      ["3.3 V, radio sending", "LoRa TX at 17 dBm instead of listening", f"<b>{R['i33_tx17']:.0f} mA</b> ({R['i33_tx20']:.0f} at 20 dBm)"],
      ["5 V (buck output)", "3.3 V rail (a linear regulator passes the same current) + AMS1117's own 10 mA + relay coil and LED",
       f"<b>{R['i5_peak17']:.0f} mA</b> peak"],
      ["Battery", f"5 V x {R['i5_peak17']:.0f} mA / {SP['buck_eff']:.0%} efficiency / 6.0 V (empty pack)",
       f"{R['i_batt_peak_A'] * 1000:.0f} mA peak"])
p(f"So the buck runs at about <b>{R['buck_util_pct']:.0f}%</b> of its 3 A rating, and the AMS1117 dissipates "
  f"(5.0 - 3.3) V x {R['i33_tx17']:.0f} mA = <b>{R['ams_p_W']:.2f} W</b>, about +{R['ams_dT']:.0f} C (SOT-223, ~90 C/W). "
  "Nothing is overloaded. The problem is <b>voltage headroom</b>, not current capacity.")

h2("10.3 Why it failed on the buck - the calculation")
steps(
    f"The AMS1117 keeps 3.3 V only while VIN >= 3.3 + {SP['ams_dropout_max']} = <b>{R['vin_min_guaranteed']:.1f} V</b> "
    f"(worst case; ~{R['vin_min_typical']:.1f} V typical).",
    f"From a 5.0 V buck, the wires and breadboard contacts may therefore lose at most "
    f"{R['drop_budget_V']:.2f} V at {R['i5_peak17']:.0f} mA. That means <b>R_path &lt;= {R['r_path_max_ohm']:.2f} ohm</b>, "
    "counting the + and - wires together.",
    f"Measured: 5.10 V open, 4.81 V at VIN while running (current not measured; estimated ~{SP['meas_idle_mA']} mA "
    "from the datasheets). So "
    f"R_path = 0.29 V / 0.08 A = <b>~{R['r_meas_ohm']:.1f} ohm</b>, about 2.5 times too much. Worn breadboard springs, "
    "thin Dupont jumpers and long side rails easily add up to ohms.",
    f"At peak load (radio sending and relay on): VIN = 5.10 - {R['r_meas_ohm']:.1f} x {R['i5_peak17'] / 1000:.3f} = "
    f"<b>~{R['vin_pred_peak']:.1f} V</b>. That is below 4.6 V, so the 3.3 V side sags to ~{R['v33_pred_peak']:.1f} V "
    "or lower.",
    "These are steady-state numbers. The real dip is deeper for a moment, because the radio switches its "
    "power amplifier on within microseconds and the long wires (and the buck's control loop) cannot follow that fast. "
    "Then either the ESP32 brownout-resets, or the radio glitches mid-send and the sketch freezes until the "
    "watchdog restarts it. Both match the restart loop seen on the bench.",
    "USB worked because its path is short circuit-board copper from a stiff supply, so the same current loses "
    "almost no voltage.",
)
h2("10.3a Prove it first - free test, no new parts (10 minutes)")
p("The numbers above rest on two things not yet measured: the node's real current, and which regulator your "
  "board has. Note too that the node froze once on USB as well (boot #14, watchdog). So test before buying anything:")
steps(
    "Re-check the buck with <b>nothing</b> connected to its output: it must read <b>5.0 V</b>. It was turned up to 5.4 V "
    "on 2026-11-28; turn it back down.",
    "Read the marking on the ESP32's regulator chip (see 10.1).",
    "Wire the buck with the <b>shortest jumpers you have</b>: OUT+ into a free hole of the VIN pin's row, OUT- into a "
    "free hole of the GND row next to VIN, nothing through the side rails. Pull the relay's VCC jumper for now.",
    "Battery on, node running. Measure buck OUT+/OUT- and then the ESP32's VIN/GND pins, within a few seconds of "
    "each other. Write both numbers down.",
    "Watch the Pi page for 2 minutes.",
)
table(["Result", "Means"],
      ["VIN now ~4.9 V or more AND packets arrive", "Confirmed: wiring resistance was the cause. The capacitors and "
       "R2 in 10.4-10.7 make it robust. Build those next, then put the relay back."],
      ["VIN still well below the buck reading", "A bad hole or jumper is still in the path. Swap jumpers and holes "
       "one by one until the two readings match within 0.1 V."],
      ["VIN fine (>= 4.85 V) but it still restarts", "NOT a headroom problem. Read the LED restart code (10.9) and "
       "send it with photos of the wiring, before buying parts."])

warn("<b>Why not just turn the buck up?</b> 5.4 V would buy 0.4 V and treat the symptom, not the cause. The trimmer screw "
     "on these buck boards can reach the battery voltage (up to 8.4 V), and the relay's absolute limit is "
     f"{R['relay_vmax_V']:.1f} V. Keep it at <b>5.0 V</b> and remove the resistance instead. "
     f"With ~{R['r_target_ohm']} ohm of wiring, VIN stays at {R['vin_target_peak']:.2f} V at peak: "
     f"<b>{R['margin_target_V']:.2f} V of margin</b> above the AMS1117's worst case.")

h2("10.4 The design")
img("power_v3", 17.0)
bullets(
    "<b>Star wiring.</b> Pair A (buck -> ESP32 VIN/GND) and pair B (buck -> relay) each get their own wires from "
    "the buck output, so the relay's current never flows through the ESP32's supply wires.",
    "<b>Short and thick.</b> Pair A is at most 10 cm long. If your jumpers are thin, use two side by side.",
    "<b>Capacitors at the parts they protect</b> (C1-C5, sized in 10.5). They cover the fast part of each load step.",
    "<b>C6 1 uF from EN to GND.</b> Delays the ESP32's start until the supply has settled (10.5). This fixes \"only starts "
    "after I press EN\".",
    "<b>R2 10k from the transistor base to GND.</b> Holds the relay OFF while the ESP32 boots (10.6).",
    "<b>LoRa TX power 10 dBm on the bench</b>, already in the firmware. Use 17 dBm for range tests only after 10.8 passes, "
    "and <b>never 20 dBm</b>: the datasheet limits it to 1% duty.",
)

h2("10.5 Capacitors - what they can and cannot do")
table(["Question", "Calculation", "Result"],
      ["Can a capacitor carry a whole transmission?",
       f"one packet = {SP['packet_bytes']} bytes -> {R['toa_s'] * 1000:.0f} ms on air (Semtech formula, SF7/BW125); "
       f"C = I x t / dV = 0.087 A x {R['toa_s']:.3f} s / 0.2 V",
       f"<b>{R['c_holdup_whole_burst_uF']:,.0f} uF</b>, impossible. Capacitors do not replace good wiring."],
      ["How big at the LoRa module?",
       f"cover the load step until the regulator reacts (~50 us): C = 0.087 A x 50 us / 0.05 V",
       f"{R['c_lora_step_uF']:.0f} uF -> <b>C4 = 100 uF</b> + C5 = 0.1 uF ceramic"],
      ["How big at ESP32 VIN?",
       "radio + relay step, ~100 us for the buck: C = 0.18 A x 100 us / 0.1 V",
       f"{R['c_vin_step_uF']:.0f} uF -> <b>C1 = 470 uF</b> (2.5x margin) + C2 = 0.1 uF"],
      ["Relay?", "same idea for the coil switching on (71-89 mA)", "<b>C3 = 100 uF</b> at the relay pins"],
      ["Why add 0.1 uF ceramics?", "electrolytics have ~0.3-1 ohm internal resistance (ESR) and react slowly",
       "the ceramic handles the fastest spikes"],
      ["EN reset delay", f"board as built: 10k x 0.1 uF = {R['en_tau_board_ms']:.0f} ms. Espressif recommends "
       f"10k x 1 uF. Adding C6: tau = {R['en_tau_new_ms']:.0f} ms",
       f"chip starts ~{R['en_release_new_ms']:.0f} ms after power is stable, not while the buck is still rising"])
bullets(
    "<b>Voltage rating at least 2x the rail:</b> use <b>16 V</b> parts on both rails (5 V needs >= 10 V, 3.3 V needs >= 6.3 V).",
    "<b>Polarity:</b> the electrolytic's <b>striped side is minus (GND)</b>, and the long leg is plus. A reversed "
    "electrolytic can bulge or burst.",
    "<b>Do not overdo it.</b> All the capacitors on the buck output together (~700 uF) are normal for these modules. "
    "Don't go above ~1000 uF: the buck has to charge it all at switch-on.",
)

h2("10.6 Relay driver check (NPN on D22)")
table(["Quantity", "Calculation", "Value"],
      ["Base current", "(3.3 - 0.7) V / 1k, minus 0.7 V / 10k into R2", f"<b>{R['ib_mA']:.2f} mA</b>"],
      ["Share of the GPIO limit", f"{R['ib_mA']:.2f} / 40 mA (ESP32 IOH at max drive)", f"{R['gpio_pct']:.0f}%, fine"],
      ["Current the transistor sinks", "module input: (5 - 1.2 V opto LED - 0.2 V) / ~1k (assumed module resistor)",
       f"~{R['ic_opto_mA']:.1f} mA"],
      ["Forced beta", f"{R['ic_opto_mA']:.1f} / {R['ib_mA']:.2f}",
       f"{R['beta_forced_opto']:.1f}, deep saturation (fully ON)"],
      ["If the module had no opto (bare coil)", f"89.3 mA / {R['ib_mA']:.2f} mA",
       f"{R['beta_forced_coil']:.0f}, still OK for 2N2222 / S8050"],
      ["Relay pull-in", "75% of 5 V (datasheet)", f"&lt;= {R['relay_pickup_V']:.2f} V, so the relay is NOT the weak point"])
p("<b>Why R2 (10k pull-down):</b> from reset until setup() runs, D22 is not driven, and the transistor's base "
  "floats. Stray pickup can half-switch the relay. Each relay click pulls current from the same supply, which can "
  "cause another restart: a loop. R2 holds the base at 0 V until the code takes over. Also check that your relay "
  "module has its own flyback diode next to the coil. Most do. If yours has none, solder a 1N4007 across the coil "
  "(band to the + side).")

h2("10.7 Build it")
img("power_bb", 16.5)
steps(
    "<b>Everything off.</b> Disconnect the battery and USB.",
    "<b>Buck alone:</b> battery to buck IN, nothing on OUT. Measure OUT and set exactly <b>5.00 V</b> "
    "(4.95-5.05 V). Disconnect the battery again.",
    "Remove the old wires that fed VIN or the relay through the long side rails.",
    "<b>Pair A:</b> buck OUT+ into the <b>5V row</b>, buck OUT- into its <b>GND row</b> (Stage 2), then ONE short "
    "jumper from each row to the ESP32's VIN and GND pins, at most 10 cm. These two empty rows are the star point: "
    "with the ESP32 seated, its own pin rows have only 1-2 free holes, too few for everything. One extra contact is fine.",
    "<b>C1 470 uF/16 V</b> across the 5V and GND rows: long leg in the 5V row, stripe in the GND row. "
    "<b>C2 0.1 uF</b> beside it.",
    "<b>Pair B:</b> relay VCC and GND jumpers from those same two rows (the transistor's emitter also goes to that GND "
    "row). <b>C3 100 uF</b> across the relay's VCC/GND.",
    "<b>3V3 side:</b> ESP32 3V3 pin -> the <b>3V3 row</b>, an ESP32 GND pin (3V3 side) -> its <b>GND row</b>. LoRa, "
    "DHT22 and soil sensor each take VCC/GND from those two rows. <b>C4 100 uF + C5 0.1 uF</b> across the LoRa "
    "module's VCC/GND, as close to the module as possible.",
    "<b>C6 1 uF</b>: EN row (top-left pin, antenna end) to GND. <b>R2 10k</b>: transistor base to GND.",
    "<b>Continuity check, before any power</b> (meter on beep): VIN-GND, 3V3-GND and VIN-3V3 must not give a "
    "<b>steady</b> beep. A short chirp that stops by itself is just the capacitors charging from the meter: fine. "
    "A beep that keeps going means a short: find it before powering up.",
)

h2("10.8 Power-up test - measure, don't guess")
table(["#", "Do / measure", "Must read", "If not"],
      ["1", "Pack voltage (BMS output), node running", ">= 7.0 V", "charge the cells (below ~6.8 V they are nearly empty)"],
      ["2", "Buck OUT+/OUT- vs. ESP32 VIN/GND pins", "difference &lt;= 0.1 V; VIN >= 4.85 V", "pair A too long or thin, or a bad hole: move or double it"],
      ["3", "ESP32 3V3 pin to GND", "3.25-3.35 V", "> 3.6 V: power off and check for a 5 V-to-3.3 V short"],
      ["4", "Blue LED", "solid ON within a few seconds (3 quick dips when a Pi command arrives)", "see 10.9"],
      ["5", "Pi web page (nileguard-gw.local:8080)", "readings every 10 s, boot number constant, brownouts/freezes not rising",
       "see 10.9"],
      ["6", "Web page: relay ON for 30 s, measure VIN meanwhile", "click; VIN still >= 4.8 V; no reboot in the log",
       "relay branch: pair B, C3, R2"],
      ["7", "Leave it 30 min", "no REBOOTED lines in the radio log", "note the time and pattern, then see 10.9"])
ok("All 7 rows pass on the battery: battery power is done, and N4/N5 work without USB.")

h2("10.9 If it still restarts - the node tells you why")
p("LED rule since v4 (NileGuard_Battery_StepTest and NileGuard_Battery_PiTest): <b>solid = OK, flashing = problem.</b>")
table(["What you see", "Meaning", "Next step"],
      ["Solid ON", "running, LoRa answering, no restart since power-on", "-"],
      ["3 quick dips to OFF, then solid", "a command from the Pi arrived (PiTest)", "-"],
      ["<b>Fast</b> flashing that never stops", "the ESP32 restarted <b>by itself</b>: BROWNOUT (3.3 V side dipped "
       "below ~2.4 V) or WATCHDOG (froze, usually the radio mid-send). PiTest keeps running and reports it; "
       "StepTest stops with the relay OFF", "10.8 rows 1-2 (battery, pair A, C1); LoRa VCC/GND, C4/C5, antenna"],
      ["<b>Slow</b> flashing", "LoRa radio not answering on SPI (PiTest retries every 5 s and goes solid if it recovers)",
       "SPI wiring (Stage 7 table), LoRa on the 3V3 row"],
      ["Flicker / dark, again and again", "boot loop: power vanishes before the sketch even starts",
       "BMS tripped or battery flat: measure the pack; buck output"],
      ["Works once you unplug the relay's VCC jumper", "the relay branch disturbs the supply", "R2, C3, pair B wiring"])
p("Unplug and replug the battery to clear a flashing state. With PiTest the same reason also appears on the Pi's web "
  "page (last start = BROWNOUT / TASK_WDT, plus lifetime counters) once any packet gets through.")

h2("10.10 Battery life with the current firmware")
p(f"Always awake, packet every 10 s, relay on 10% of the time: about {R['i5_avg']:.0f} mA at 5 V, i.e. "
  f"{R['p_batt_avg_W']:.2f} W from the pack. 2x 2500 mAh cells = {R['pack_Wh']:.1f} Wh, 80% usable -> "
  f"<b>~{R['runtime_h']:.0f} hours</b>. Good enough for bench and field-day tests. For weeks in the field the node "
  "must deep-sleep between readings (task N6; the ESP32 datasheet lists deep sleep at microamps).")

h2("10.11 Battery voltage measurement (battery_mv) - why and how")
p("<b>Why it is needed.</b> The node runs from a battery that has to be swapped or recharged (core feature C7), "
  "and the agreed packet format includes <b>battery_mv</b>. Without it nobody knows the battery is low until the "
  "BMS cuts the power and the node simply vanishes, possibly with the valve's last command half-done. With it, the "
  "Pi's page (and later the cloud) shows the pack voltage in every packet and can warn days ahead.")
p("<b>Why two resistors.</b> The ESP32's analog pins can only read up to about 3.1 V, and anything above 3.6 V "
  "damages the chip. The 2S pack is 6.0-8.4 V. A <b>voltage divider</b> (two resistors in series between pack + and "
  "GND) gives a fixed fraction of the pack voltage at its middle point: "
  "<font face='Mono'>V_pin = V_pack x R_bottom / (R_top + R_bottom)</font>. The firmware multiplies back up. "
  "There is no way around it: the ESP32 cannot see the pack voltage otherwise, because everything it is powered "
  "from (5 V, 3.3 V) is regulated and stays flat until the very end.")
table(["Choice", "Value", "Why"],
      ["R_top / R_bottom", "<b>100k / 47k</b>", "8.4 V x 47 / 147 = <b>2.69 V</b> at the pin: inside the ADC's good range, "
       "below the 3.6 V limit"],
      ["Current it wastes", "8.4 V / 147k = <b>57 uA</b>", "~1.4 mAh a day: 0.05% of a 2500 mAh pack, negligible"],
      ["Pin", "<b>D35</b> (GPIO35)", "input-only, ADC1 (works with Wi-Fi/radio), not a boot pin: no caveats"],
      ["Only have 10k?", "<b>two 10k in series</b> on top, one 10k below", "ratio 1/3: 8.4 V -> 2.80 V; wastes 280 uA "
       "(still fine). Set BATT_R_TOP = 20000, BATT_R_BOTTOM = 10000"],
      ["Capacitor (owned)", "<b>0.1 uF ceramic, marked 104</b>, D35 to GND", "steadier readings (the firmware also averages 16 "
       "samples). Do <b>not</b> use the big electrolytics here (470 / 100 uF): they belong on the power rows"])
img("batt_divider", 16.0)
img("batt_breadboard", 16.0)
steps(
    "<b>Battery disconnected.</b>",
    "Pick an <b>empty row X</b>. Put one leg of the <b>100k</b> in row X, the other leg in another empty row M (the middle point).",
    "Put the <b>47k</b> from row M to the <b>GND row (buck side)</b>.",
    "Run a jumper from <b>pack +</b> (the BMS output, the same point as the buck's IN+) into row X. Row X holds "
    "<b>only</b> this jumper and the 100k leg: it is the one place raw pack voltage enters the breadboard, and the "
    "100k limits it to microamps.",
    "Do <b>not</b> connect D35 yet. Connect the battery and measure row M to GND: it must read <b>under 3.0 V</b> "
    "(about pack voltage / 3.1). If it reads the full pack voltage, the 47k is not connected: fix it first.",
    "Disconnect the battery, jumper row M -> <b>D35</b>.",
    f"In NileGuard_Battery_PiTest set {M}BATT_DIVIDER_FITTED = true{E} (and the resistor values if different). Flash.",
    "Check: the Pi's page Battery tile vs. your multimeter on the pack. Within about 3% is good (resistor tolerance "
    "and the ADC). If it is consistently off by the same %, scale BATT_R_BOTTOM slightly to match.",
)
p("<b>How much is left</b> (approximate, read with a light load; a voltage gauge is rough):")
table(["Pack voltage", "Remaining"],
      ["8.4 V", "100 %"], ["7.9 V", "about 75 %"], ["7.6 V", "about 50 %"], ["7.4 V", "about 25 %"],
      ["7.0 V or less", "nearly empty - charge"])
warn("Never connect pack + directly to D35 or to any row used by anything else: 8.4 V on a pin destroys the ESP32. "
     "Raw pack voltage enters the breadboard only through the 100k.")
note("Later: the 3S valve pack can be watched the same way (pack + -> 100k -> D32 -> 27k -> GND: 12.6 V -> 2.68 V), "
     "so the Pi can warn before the valve gets too weak to open (below ~10.5 V).")

h2("10.12 Only if 10.8 still fails after the rebuild")
p("Give the radio its <b>own 3.3 V regulator</b> fed from the 5 V star, e.g. a small AMS1117-3.3 module, with C4/C5 "
  "at its output, and connect only its GND to the common ground. The radio's 87 mA bursts then never touch the "
  "ESP32's regulator. This is the clean fix and still needs <b>no</b> buck voltage change.")

h1("Stage 11 - real node -> gateway link (GW-M2)")
p("Working since 2026-11-23 on USB power, and since <b>2026-12-07 on battery</b>. On the Pi, the "
  "<b>nileguard-gateway</b> service (Stage 9d; the script is " + f"{M}~/nileguard/nileguard_gateway.py{E}) "
  "receives readings, logs them to " + f"{M}~/nileguard/readings.csv{E}" + ", and serves a live page at "
  "<b>http://nileguard-gw.local:8080</b> with relay ON/OFF, Read-now and Ping buttons. Node sketch for this: "
  "<b>NileGuard_Battery_PiTest</b>. Every packet carries temperature, humidity, soil, relay state, a sequence number "
  "(lost-packet check), the boot number and the reason for the last restart.")
steps(
    "Control from the web page. Relay ON always auto-switches OFF after the given time (default 60 s, max 30 min). "
    "Keyboard commands (" + f"{M}on 1 30{E}" + " / " + f"{M}off 1{E}" + " / " + f"{M}read 1{E}" + " / "
    + f"{M}ping 1{E}" + ") only work when the script is run by hand over ssh, with the service stopped.",
    "N4 done when seq increases with no gaps on battery power (Stage 10.8 row 7).",
    "N5 done when the web page's ON/OFF click arrives, the relay clicks, and the ack shows the new state "
    "(relay part passed 2026-12-07; the real valve is Stage 8c).",
)
pb()

h1("Shopping list (status 2026-12-07)")
table(["Item", "Why", "Priority"],
      ["1N4007 diodes (a few)", "Valve flyback, Stage 8c - required before the valve is connected", "<b>Now</b>"],
      ["Inline fuse holder + 2 A fuse (blade or glass)", "Valve pack protection, Stage 8c", "<b>Now</b>"],
      ["3S Li-ion charger (12.6 V) and a 2S charger (8.4 V)", "A BMS protects cells but does not charge them", "<b>Now</b>"],
      ["Capacitive soil moisture sensor v1.2 (3.3 V)", "Resistive probe corrodes in real soil within weeks (N1, N11)", "Soon"],
      ["Resistors 100k + 47k (or 200k + 100k)", "Battery voltage divider to GPIO35 for battery_mv (contract field)", "Soon"],
      ["Electrolytic capacitors 16 V: 1x 470 uF, 2x 100 uF (+1 spare each)", "C1, C3, C4 - margin (not needed to pass, 2026-12-07)", "Before the 24 h soak"],
      ["Ceramic capacitors 0.1 uF (code 104), 3-5 pcs", "C2, C5 - fast spikes", "Before the 24 h soak"],
      ["1 uF capacitor (ceramic, or electrolytic >= 10 V)", "C6 - EN start-up delay", "Before the 24 h soak"],
      ["10k resistors (brown-black-orange)", "R2 - relay pull-down", "<b>Now</b>"],
      ["Solid-core hook-up wire, 22 AWG (or thicker jumpers)", "Short, low-resistance pair A / pair B", "<b>Now</b>"],
      ["2x20 male pin header, 2.54 mm", "Pi header - DONE (soldered 2026-11)", "done"],
      ["NPN transistors (2N2222 / BC547 / S8050) + 1k resistors, a few each", "Relay drive from the ESP32 (Stage 5/8)", "have"],
      ["1-channel 5V relay module", "Replace the dead-on-arrival unit / spare", "Soon"],
      ["Buck converter MP1584 - owned; a 2nd one or an AMS1117-3.3 module", "Spare / Stage 10.11 radio regulator", "Optional"],
      ["3x18650 + 3S BMS (valve pack)", "Stage 8c - have", "have"],
      ["Thermo-hygrometer", "Better DHT22 cross-check for N3", "Optional"],
      ["INA219 current sensor", "Easier N6 sleep-current measurement", "Optional"])

h1("Quick reference - pin map v2")
table(["Signal", "ESP32 pin", "Board side"],
      ["Soil AO", "D34 (GPIO34)", "VIN side"],
      ["5V row (buck +) -> ESP32 + relay", "VIN", "VIN side"], ["GND rows", "GND (both pins)", "both"],
      ["3V3 row -> sensors + LoRa", "3V3", "3V3 side"], ["DHT22 DATA", "D4", "3V3 side"],
      ["Battery sense (planned, divider)", "D35 (GPIO35, input-only ADC1)", "VIN side"],
      ["Relay drive (via NPN)", "D22", "3V3 side"],
      ["LoRa MOSI / MISO / SCK / NSS", "D23 / D19 / D18 / D5", "3V3 side"],
      ["LoRa RST", "D21", "3V3 side"], ["LoRa DIO0", "TX2 (GPIO17)", "3V3 side"],
      ["Spare", "RX2 (GPIO16)", "3V3 side"],
      ["Do not use", "D2, D15, TX0, RX0", "3V3 side"])

h1("Sources (read 2026-11-28)")
p("Tags used in Stage 10. Values marked 'estimate' or 'assumed' in Stage 10 are not from a datasheet. Measure them "
  "if they matter. All calculations live in tools/power_calcs.py (run it to print them).")
table(["Tag", "Document", "Where"],
      ["[ESP32]", "Espressif ESP32 Series Datasheet v5.3, Table 4-2 power modes",
       "documentation.espressif.com/esp32_datasheet_en.pdf"],
      ["[WROOM]", "Espressif ESP32-WROOM-32 Datasheet v3.8, Tables 12-14", "documentation.espressif.com/esp32-wroom-32_datasheet_en.pdf"],
      ["[DEVKIT]", "ESP32-DevKitC V4 user guide (\"one and only one\" power source) + schematic (AMS1117-3.3, "
       "BAT760 diode on USB 5V, 10k/0.1 uF on EN). This is Espressif's 38-pin REFERENCE board; our 30-pin clone "
       "may use different parts, so check the regulator marking (10.1)", "docs.espressif.com/projects/esp-dev-kits (esp32-devkitc); "
       "dl.espressif.com/dl/schematics/esp32_devkitc_v4_sch.pdf"],
      ["[HDG]", "Espressif hardware design guidelines: EN RC delay R = 10k, C = 1 uF; 10 uF + 0.1 uF decoupling",
       "docs.espressif.com/projects/esp-hardware-design-guidelines"],
      ["[IDF]", "ESP-IDF Kconfig, brownout detector level 0 = 2.43 V +/- 0.05", "esp-idf components/esp_system Kconfig"],
      ["[AMS]", "Advanced Monolithic Systems AMS1117 datasheet: dropout 1.1 typ / 1.3 V max, 15 V max input, 22 uF output",
       "mikrocontroller.net/attachment/426034/AMS1117.pdf"],
      ["[SX]", "Semtech SX1276/77/78/79 datasheet Rev 7: Table 6 currents, VDD 1.8-3.7 V, 5.4.3 (+20 dBm at 1% duty)",
       "cdn.sparkfun.com/assets/7/7/3/2/2/SX1276_Datasheet.pdf"],
      ["[SRD]", "Songle SRD relay datasheet, coil data chart (5 V: 70 ohm/71.4 mA, 55 ohm/89.3 mA; pull-in 75%)",
       "cdn.shopify.com/s/files/1/0695/1347/8453/files/SRDsongle.pdf"],
      ["[MP]", "Monolithic Power MP1584: 4.5-28 V in, 3 A, 1.5 MHz", "monolithicpower.com (MP1584 product page)"],
      ["field reports", "RadioLib troubleshooting (radio resets on TX = weak supply); breadboard contact-resistance "
       "measurements (Digi-Key forum, EEVblog); ESP32 + battery brownouts (esp32.com)",
       "github.com/jgromes/RadioLib/wiki/Troubleshooting-Guide; forum.digikey.com; eevblog.com; esp32.com"])
p("Generated by tools/build_bringup_guide.py (+ tools/diagrams.py, tools/diagrams_power.py, tools/power_calcs.py). "
  "Edit those and re-run; don't hand-edit this file. Bench history and findings: NileGuard_Node_Wiring_Log.tex.")


# --------------------------------------------------------------------------
# PDF rendering
# --------------------------------------------------------------------------
GREEN = colors.HexColor("#1b5e3b")


def fonts():
    fdir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    pdfmetrics.registerFont(TTFont("Body", os.path.join(fdir, "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Body-B", os.path.join(fdir, "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Body-I", os.path.join(fdir, "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Body-BI", os.path.join(fdir, "arialbi.ttf")))
    pdfmetrics.registerFont(TTFont("Mono", os.path.join(fdir, "consola.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Body", normal="Body", bold="Body-B", italic="Body-I", boldItalic="Body-BI")


def styles():
    s = {}
    s["p"] = ParagraphStyle("p", fontName="Body", fontSize=9.6, leading=13.2, spaceAfter=5)
    s["h1"] = ParagraphStyle("h1", parent=s["p"], fontName="Body-B", fontSize=15, leading=19,
                             textColor=GREEN, spaceBefore=8, spaceAfter=7)
    s["h2"] = ParagraphStyle("h2", parent=s["p"], fontName="Body-B", fontSize=11.5, leading=15,
                             spaceBefore=6, spaceAfter=4)
    s["cell"] = ParagraphStyle("cell", parent=s["p"], fontSize=8.8, leading=11.5, spaceAfter=0)
    s["cellh"] = ParagraphStyle("cellh", parent=s["cell"], fontName="Body-B", textColor=colors.white)
    s["code"] = ParagraphStyle("code", fontName="Mono", fontSize=8.3, leading=10.5)
    s["big"] = ParagraphStyle("big", parent=s["p"], fontName="Body-B", fontSize=30, leading=36, textColor=GREEN)
    s["sub"] = ParagraphStyle("sub", parent=s["p"], fontSize=14, leading=19, textColor=colors.HexColor("#444"))
    return s


def boxed(par, bg, border):
    t = Table([[par]], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.8, border),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


def build_pdf(imgdir):
    fonts(); S = styles(); story = []
    for kind, val in C:
        if kind == "title":
            story += [Spacer(1, 1.2 * cm), Paragraph("NileGuard", S["big"]),
                      Paragraph(f"Field Node + Gateway - Beginner Bring-Up Guide, {VERSION_LINE}", S["sub"]),
                      Paragraph("Breadboard wiring, stage by stage, with a pass/fail test after every stage.", S["p"]),
                      Spacer(1, 0.4 * cm)]
        elif kind in ("h1", "h2", "p"):
            story.append(Paragraph(val, S[kind]))
        elif kind == "bullets":
            for b in val:
                story.append(Paragraph(b, S["p"], bulletText="\u2022"))
        elif kind == "steps":
            for i, b in enumerate(val, 1):
                story.append(Paragraph(b, S["p"], bulletText=f"{i}."))
        elif kind == "code":
            story.append(boxed(Preformatted(val, S["code"]), colors.HexColor("#f4f4f4"), colors.HexColor("#ccc")))
            story.append(Spacer(1, 5))
        elif kind == "pass":
            story.append(boxed(Paragraph("<b>PASS:</b> " + val, S["p"]), colors.HexColor("#e6f4ea"), GREEN))
            story.append(Spacer(1, 5))
        elif kind == "warn":
            story.append(boxed(Paragraph("<b>WARNING:</b> " + val, S["p"]), colors.HexColor("#fdecea"),
                               colors.HexColor("#c62828")))
            story.append(Spacer(1, 5))
        elif kind == "note":
            story.append(boxed(Paragraph(val, S["p"]), colors.HexColor("#fff8e1"), colors.HexColor("#e0b000")))
            story.append(Spacer(1, 5))
        elif kind == "table":
            hdr, *rows = val
            data = [[Paragraph(c, S["cellh"]) for c in hdr]] + [[Paragraph(c, S["cell"]) for c in r] for r in rows]
            t = Table(data, colWidths=[17 * cm / len(hdr)] * len(hdr), repeatRows=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), GREEN),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f7f4")]),
                                   ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bbb")),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            story += [t, Spacer(1, 7)]
        elif kind == "img":
            name, w = val
            from reportlab.lib.utils import ImageReader
            path = os.path.join(imgdir, name + ".png")
            iw, ih = ImageReader(path).getSize()
            width = w * cm
            story += [Image(path, width=width, height=width * ih / iw), Spacer(1, 6)]
        elif kind == "pb":
            story.append(PageBreak())

    def deco(canv, doc):
        canv.saveState(); canv.setFont("Body", 8); canv.setFillColor(colors.HexColor("#666"))
        canv.drawString(2 * cm, 1.2 * cm, TITLE)
        canv.drawRightString(19 * cm, 1.2 * cm, f"Page {doc.page}")
        canv.restoreState()

    doc = SimpleDocTemplate(PDF, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.7 * cm,
                            bottomMargin=1.8 * cm, title=TITLE, author="NileGuard team")
    doc.build(story, onFirstPage=deco, onLaterPages=deco)


# --------------------------------------------------------------------------
# Markdown rendering (plain-text companion)
# --------------------------------------------------------------------------
def to_md(t):
    import re
    t = re.sub(r"</?b>", "**", t)
    t = re.sub(r"</?i>", "*", t)
    t = re.sub(r"<font face='Mono'>(.*?)</font>", r"`\1`", t)
    t = re.sub(r"<font[^>]*>(.*?)</font>", r"\1", t)
    return t.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def build_md():
    out = []
    for kind, val in C:
        if kind == "title":
            out += [f"# NileGuard - Field Node + Gateway Bring-Up Guide, {VERSION_LINE}", "",
                    "_Generated from tools/build_bringup_guide.py - edit that, not this file. "
                    "Diagrams are in the PDF version._", ""]
        elif kind == "h1":
            out += ["", "## " + to_md(val), ""]
        elif kind == "h2":
            out += ["", "### " + to_md(val), ""]
        elif kind == "p":
            out += [to_md(val), ""]
        elif kind == "bullets":
            out += ["- " + to_md(b) for b in val] + [""]
        elif kind == "steps":
            out += [f"{i}. " + to_md(b) for i, b in enumerate(val, 1)] + [""]
        elif kind == "code":
            out += ["```cpp", val, "```", ""]
        elif kind == "pass":
            out += ["**PASS:** " + to_md(val), ""]
        elif kind == "warn":
            out += ["> **WARNING:** " + to_md(val), ""]
        elif kind == "note":
            out += ["> " + to_md(val), ""]
        elif kind == "table":
            hdr, *rows = val
            out += ["| " + " | ".join(to_md(c) for c in hdr) + " |", "|" + "---|" * len(hdr)]
            out += ["| " + " | ".join(to_md(c) for c in r) + " |" for r in rows] + [""]
        elif kind == "img":
            out += [f"_[diagram: {val[0]} - see PDF]_", ""]
    with open(MD, "w", encoding="utf8") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    tmp = tempfile.mkdtemp(prefix="ng_diag_")
    for s, t in [(2, "Stage 2 - the four power rows"), (3, "Stage 3 - DHT22 on D4"), (4, "Stage 4 - soil sensor on D34"),
                 (5, "Stage 5 - relay via NPN transistor on D22"), (7, "Stage 7 - SX1278 LoRa")]:
        diagrams.draw_stage(s, os.path.join(tmp, f"stage{s}.png"), t)
    diagrams.draw_pi_header(os.path.join(tmp, "pi_header.png"))
    diagrams.draw_pi_zero_w_wiring(os.path.join(tmp, "pi_zero_w_wiring.png"))
    diagrams.draw_pi_zero_w_underside(os.path.join(tmp, "pi_zero_w_underside.png"))
    diagrams_power.draw_power_schematic(os.path.join(tmp, "power_v3.png"), R)
    diagrams_power.draw_power_breadboard(os.path.join(tmp, "power_bb.png"))
    diagrams_power.draw_valve(os.path.join(tmp, "valve.png"))
    diagrams_power.draw_batt_divider(os.path.join(tmp, "batt_divider.png"))
    diagrams_power.draw_batt_breadboard(os.path.join(tmp, "batt_breadboard.png"))
    build_pdf(tmp)
    build_md()
    print("wrote", PDF)
    print("wrote", MD)
