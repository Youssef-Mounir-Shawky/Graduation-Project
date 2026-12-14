// =====================================================================
// NileGuard - FIELD NODE, ALL-IN-ONE (upload once, pick the test from a menu)
// =====================================================================
// Type a number + Enter in the Serial Monitor (115200 baud, "Newline"):
//
//   1  FULL + relay auto-cycling   sensors + LoRa packet every 10 s, relay clicks
//                                  5 s ON / 5 s OFF and every switch is power-checked
//   2  FULL, relay kept OFF        sensors + LoRa packet every 10 s, relay never moves
//   3  PI LINK                     sensors + LoRa every 10 s, relay moves ONLY when the
//                                  Pi says so (valve command), with auto-close safety
//   4  RELAY click test only       relay ON/OFF every 1 s, nothing else
//   5  SENSORS only                prints DHT22 + soil every 2 s, sends nothing
//   6  LoRa LINK test              sends "hello" every 2 s, prints everything it hears
//
// Other Serial Monitor commands:
//   m      show this menu again           on / off  relay by hand (not in mode 1)
//   send   send one reading now           p         ping the Pi (Pi answers "gpong")
//   stats  power-check summary
//
// The chosen mode is SAVED: after a reset / power cut the node comes back in it.
// In EVERY mode the node keeps listening, so from the Pi (ssh) you can always:
//   ping 1        -> node blinks its blue LED 3x and answers "pong"
//   mode 1 3      -> switch node 1 to mode 3 remotely (no USB needed)
//   on 1 30 / off 1  -> relay (only obeyed in mode 3)
//
// Built-in BLUE LED (GPIO2, nothing external on it):
//   1 short flash  = node SENT a packet
//   3 quick blinks = node RECEIVED a packet from the Pi
//
// Pins (pin map v2): DHT22 D4 | Soil AO D34 | Relay D22 -> 1k -> NPN (HIGH = ON)
//   LoRa SX1278: SCK 18, MISO 19, MOSI 23, NSS 5, RST 21, DIO0 17 | VCC 3.3V ONLY
// Radio: 433 MHz, SF7, BW125, CR4/5, sync 0x12, CRC on (same as nileguard_gateway.py)
// =====================================================================
#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>
#include <Preferences.h>
#include "esp_system.h"

#define DHTPIN     4
#define SOILPIN    34
#define RELAY_PIN  22
#define LED_PIN    2
#define LORA_SS    5
#define LORA_RST   21
#define LORA_DIO0  17

// ---------------- settings ----------------
const int   NODE_ID = 1;
const char* ZONE    = "A";
const unsigned long SEND_INTERVAL_MS = 10000;  // modes 1-3: reading every 10 s
const unsigned long CYCLE_ON_S  = 5;           // mode 1 relay ON time
const unsigned long CYCLE_OFF_S = 5;           // mode 1 relay OFF time
const unsigned long DEFAULT_OPEN_S = 60;       // valve open time if none given
const unsigned long MAX_OPEN_S     = 1800;     // never open longer than 30 min
const int SOIL_JUMP_LIMIT = 150;               // power check: max soil change per switch
const int SUMMARY_EVERY   = 20;                // power summary every 20 switches

int SOIL_RAW_DRY = 0;      // calibrate: raw value in dry air
int SOIL_RAW_WET = 4095;   // calibrate: raw value in water

enum { M_FULL_RELAY = 1, M_FULL_NORELAY, M_PI_LINK, M_RELAY_ONLY, M_SENSORS_ONLY, M_LORA_LINK };
const char* MODE_NAME[] = { "", "FULL + relay auto-cycling (power test)", "FULL, relay kept OFF",
                            "PI LINK (Pi controls the relay)", "RELAY click test only",
                            "SENSORS only (nothing sent)", "LoRa LINK test (hello every 2 s)" };

// ---------------- state ----------------
DHT dht(DHTPIN, DHT22);
Preferences prefs;
RTC_NOINIT_ATTR uint32_t bootCount;

int  mode = M_PI_LINK;
bool loraOk = false;
bool relayOn = false;
unsigned long relayChangedAt = 0, valveOpenForMs = 0;
unsigned long lastTick = 0;          // per-mode timer
unsigned long seq = 0, helloCount = 0, pingCount = 0;

struct Stats { int switches = 0, dhtFail = 0, loraFail = 0, soilJumps = 0, maxJump = 0; } st;

// =====================================================================
// helpers
// =====================================================================
void blinkLed(int times, int onMs, int offMs) {
  for (int i = 0; i < times; i++) {
    digitalWrite(LED_PIN, HIGH); delay(onMs);
    digitalWrite(LED_PIN, LOW);  if (i < times - 1) delay(offMs);
  }
}

int soilAvg() {
  long s = 0;
  for (int i = 0; i < 16; i++) { s += analogRead(SOILPIN); delay(2); }
  return s / 16;
}

int soilPercent(int raw) { return constrain(map(raw, SOIL_RAW_DRY, SOIL_RAW_WET, 0, 100), 0, 100); }

uint8_t loraVersion() {
  digitalWrite(LORA_SS, LOW);
  SPI.transfer(0x42);
  uint8_t v = SPI.transfer(0x00);
  digitalWrite(LORA_SS, HIGH);
  return v;
}

String getField(const String& msg, const String& key) {   // "a=1,key=v,c=3" -> "v"
  String probe = "," + msg, needle = "," + key + "=";
  int s = probe.indexOf(needle);
  if (s < 0) return "";
  s += needle.length();
  int e = probe.indexOf(',', s);
  return probe.substring(s, e < 0 ? probe.length() : e);
}

void loraSend(const String& msg) {
  if (!loraOk) { Serial.println("   (LoRa not working - nothing sent: " + msg + ")"); return; }
  LoRa.beginPacket(); LoRa.print(msg); LoRa.endPacket();
  Serial.println(">> TO PI   : " + msg);
  blinkLed(1, 40, 0);
}

void printMenu() {
  Serial.println();
  Serial.println("================ NileGuard node menu ================");
  for (int m = 1; m <= 6; m++)
    Serial.printf("  %d  %s%s\n", m, MODE_NAME[m], m == mode ? "   <== CURRENT" : "");
  Serial.println("  ---");
  Serial.println("  m = menu | send = reading now | p = ping the Pi | stats | on / off = relay by hand");
  Serial.println("  Blue LED: 1 flash = sent, 3 blinks = received from Pi");
  Serial.println("=====================================================");
}

void printStats() {
  bool pass = st.dhtFail == 0 && st.loraFail == 0 && st.soilJumps == 0;
  Serial.println("\n----------- POWER CHECK SUMMARY -----------");
  Serial.printf("relay switches     : %d (no reboot during them)\n", st.switches);
  Serial.printf("DHT22 failed reads : %d\n", st.dhtFail);
  Serial.printf("LoRa chip dropouts : %d\n", st.loraFail);
  Serial.printf("soil jumps > %d   : %d (biggest %d)\n", SOIL_JUMP_LIMIT, st.soilJumps, st.maxJump);
  Serial.println(pass ? "POWER DISTRIBUTION: PASS" : "POWER DISTRIBUTION: FAIL - see lines marked !!");
  Serial.println("-------------------------------------------\n");
}

// Relay switch. With check=true it also verifies nothing else suffered (mode 1).
void setRelay(bool on, const char* why, bool check, unsigned long openSeconds = 0) {
  int before = check ? soilAvg() : 0;
  digitalWrite(RELAY_PIN, on ? HIGH : LOW);
  relayOn = (digitalRead(RELAY_PIN) == HIGH);
  relayChangedAt = millis();
  if (relayOn) {
    if (openSeconds == 0) openSeconds = DEFAULT_OPEN_S;
    if (openSeconds > MAX_OPEN_S) openSeconds = MAX_OPEN_S;
    valveOpenForMs = openSeconds * 1000UL;
  }
  if (!check) {
    if (relayOn && mode != M_RELAY_ONLY)
      Serial.printf("** RELAY ON  (%s) - auto-close in %lu s\n", why, openSeconds);
    else
      Serial.printf("** RELAY %s (%s)\n", relayOn ? "ON " : "OFF", why);
    return;
  }
  delay(150);                                   // measure during the switching transient
  int after = soilAvg();
  int jump = abs(after - before);
  bool loraBad = loraOk && loraVersion() != 0x12;
  st.switches++;
  if (jump > st.maxJump) st.maxJump = jump;
  if (jump > SOIL_JUMP_LIMIT) st.soilJumps++;
  if (loraBad) st.loraFail++;
  Serial.printf("** RELAY %-3s (%s) | soil %d -> %d (jump %d)%s | LoRa chip %s\n",
                relayOn ? "ON" : "OFF", why, before, after, jump,
                jump > SOIL_JUMP_LIMIT ? " !! 3.3V RAIL SAG" : "",
                !loraOk ? "not initialised" : (loraBad ? "!! NOT ANSWERING" : "ok"));
  if (st.switches % SUMMARY_EVERY == 0) printStats();
}

void setMode(int m, const char* source) {
  if (m < 1 || m > 6) { Serial.println("Mode must be 1-6. Type m for the menu."); return; }
  if (relayOn) setRelay(false, "mode change", false);   // always start a mode with the valve closed
  mode = m;
  prefs.putInt("mode", m);
  st = Stats();
  lastTick = millis() - 100000UL;                        // start the new mode right away
  relayChangedAt = millis();
  Serial.printf("\n######## MODE %d: %s  (set from %s, saved) ########\n", m, MODE_NAME[m], source);
  if (m == M_FULL_RELAY) Serial.println("Listen for a click every 5 s. Summary every 20 switches, or type stats.");
  if (m == M_PI_LINK)    Serial.println("On the Pi type: ping 1   or   on 1 10   (relay ON 10 s)");
  if (m == M_LORA_LINK)  Serial.println("The Pi should print HELLO #1, #2, #3 ... every 2 s.");
}

// ---------------------------------------------------------------------
void sendReading() {
  float h = dht.readHumidity(), t = dht.readTemperature();
  int raw = soilAvg();
  if (isnan(t) || isnan(h)) st.dhtFail++;
  seq++;
  Serial.printf("\nSoil %d (%d%%) | %s | relay %s\n", raw, soilPercent(raw),
                (isnan(t) || isnan(h)) ? "!! DHT22 FAILED TO READ" : (String(t, 1) + " C, " + String(h, 1) + " %RH").c_str(),
                relayOn ? "ON" : "OFF");
  loraSend("node_id=" + String(NODE_ID) + ",zone=" + String(ZONE) +
           ",moisture=" + String(raw) + ",moist_pct=" + String(soilPercent(raw)) +
           ",temp=" + (isnan(t) ? String("-999") : String(t, 2)) +
           ",humidity=" + (isnan(h) ? String("-999") : String(h, 2)) +
           ",valve=" + String(relayOn ? 1 : 0) + ",mode=" + String(mode) + ",seq=" + String(seq));
}

void printSensorsOnly() {
  float h = dht.readHumidity(), t = dht.readTemperature();
  int raw = soilAvg();
  Serial.printf("Soil raw %4d (%3d%%)  |  ", raw, soilPercent(raw));
  if (isnan(t) || isnan(h)) Serial.println("DHT22: FAILED TO READ");
  else Serial.printf("Temp %.1f C  Humidity %.1f %%\n", t, h);
}

// ---------------------------------------------------------------------
// Everything that arrives over LoRa (works in every mode)
void handleRadio() {
  if (!loraOk) return;
  int size = LoRa.parsePacket();
  if (size <= 0) return;
  String msg;
  while (LoRa.available()) msg += (char)LoRa.read();
  int rssi = LoRa.packetRssi();
  Serial.printf("<< FROM PI : %s   (RSSI %d dBm, SNR %.1f)\n", msg.c_str(), rssi, LoRa.packetSnr());
  blinkLed(3, 80, 80);

  if (getField(msg, "gpong") != "") {
    Serial.printf("   LINK OK BOTH WAYS: Pi heard us at %s dBm, we heard the Pi at %d dBm\n",
                  getField(msg, "rssi").c_str(), rssi);
    return;
  }
  String cmd = getField(msg, "cmd");
  if (cmd == "" || getField(msg, "node_id").toInt() != NODE_ID) return;   // not for us
  String cid = getField(msg, "cid");
  delay(50);                                                             // let the Pi switch to receive

  if (cmd == "ping") {
    loraSend("pong=" + cid + ",node_id=" + String(NODE_ID) + ",rssi=" + String(rssi) + ",mode=" + String(mode));
  } else if (cmd == "mode") {
    int m = getField(msg, "mode").toInt();
    loraSend("ack=" + cid + ",node_id=" + String(NODE_ID) + ",mode=" + String((m >= 1 && m <= 6) ? m : mode));
    if (m >= 1 && m <= 6) setMode(m, "the Pi");
  } else if (cmd == "valve") {
    String s = getField(msg, "state");
    if (mode == M_PI_LINK && (s == "0" || s == "1")) {
      setRelay(s == "1", "Pi command", false, getField(msg, "dur").toInt());
      loraSend("ack=" + cid + ",node_id=" + String(NODE_ID) + ",valve=" + String(relayOn ? 1 : 0));
    } else {
      Serial.println("   (valve commands are only obeyed in mode 3 - type 3, or 'mode 1 3' on the Pi)");
      loraSend("ack=" + cid + ",node_id=" + String(NODE_ID) + ",valve=" + String(relayOn ? 1 : 0) +
               ",err=not_mode3,mode=" + String(mode));
    }
  }
}

void handleSerial() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim(); line.toLowerCase();
  if (line.length() == 1 && line[0] >= '1' && line[0] <= '6') setMode(line[0] - '0', "Serial Monitor");
  else if (line == "m" || line == "menu" || line == "?") printMenu();
  else if (line == "send")  sendReading();
  else if (line == "stats") printStats();
  else if (line == "p" || line == "ping") loraSend("nping=" + String(++pingCount) + ",node_id=" + String(NODE_ID));
  else if (line == "on" || line == "off") {
    if (mode == M_FULL_RELAY || mode == M_RELAY_ONLY) Serial.println("Relay is automatic in this mode - pick 2 or 3 first.");
    else setRelay(line == "on", "by hand", false, DEFAULT_OPEN_S);
  }
  else if (line.length()) Serial.println("Unknown command. Type m for the menu.");
}

// =====================================================================
void setup() {
  pinMode(RELAY_PIN, OUTPUT); digitalWrite(RELAY_PIN, LOW);   // valve CLOSED first
  pinMode(LED_PIN, OUTPUT);   digitalWrite(LED_PIN, LOW);
  Serial.begin(115200);
  Serial.setTimeout(50);
  delay(1000);

  esp_reset_reason_t why = esp_reset_reason();
  if (why == ESP_RST_POWERON) bootCount = 0;
  bootCount++;
  Serial.println("\n\n=== NileGuard node - ALL-IN-ONE ===");
  Serial.printf("Node %d, zone %s, boot #%lu since power-on. ", NODE_ID, ZONE, (unsigned long)bootCount);
  Serial.println(why == ESP_RST_BROWNOUT ? "!! LAST RESET WAS A BROWNOUT (supply dipped) !!" : "Reset reason: normal.");

  analogReadResolution(12);
  dht.begin();
  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (LoRa.begin(433E6)) {
    LoRa.setSpreadingFactor(7); LoRa.setSignalBandwidth(125E3); LoRa.setCodingRate4(5);
    LoRa.setPreambleLength(8);  LoRa.setSyncWord(0x12);         LoRa.enableCrc();
    loraOk = true;
    Serial.println("LoRa init OK (433 MHz, SF7, BW125, CR4/5, sync 0x12, CRC on)");
  } else {
    Serial.println("!! LoRa init FAILED - check SCK/MISO/MOSI/NSS/RST/DIO0 wires, VCC on 3.3V");
  }

  prefs.begin("nileguard", false);
  mode = prefs.getInt("mode", M_PI_LINK);
  if (mode < 1 || mode > 6) mode = M_PI_LINK;
  printMenu();
  delay(1500);                                  // sensors settle after power-up
  setMode(mode, "saved setting");
}

void loop() {
  unsigned long now = millis();
  handleSerial();
  handleRadio();

  switch (mode) {
    case M_FULL_RELAY:
      if (now - lastTick >= SEND_INTERVAL_MS) { lastTick = now; sendReading(); }
      if (millis() - relayChangedAt >= (relayOn ? CYCLE_ON_S : CYCLE_OFF_S) * 1000UL)
        setRelay(!relayOn, "auto", true);
      break;

    case M_FULL_NORELAY:
    case M_PI_LINK:
      if (now - lastTick >= SEND_INTERVAL_MS) { lastTick = now; sendReading(); }
      break;

    case M_RELAY_ONLY:
      if (now - lastTick >= 1000) { lastTick = now; setRelay(!relayOn, "click test", false); }
      break;

    case M_SENSORS_ONLY:
      if (now - lastTick >= 2000) { lastTick = now; printSensorsOnly(); }
      break;

    case M_LORA_LINK:
      if (now - lastTick >= 2000) { lastTick = now; loraSend("hello=" + String(++helloCount) + ",node_id=" + String(NODE_ID)); }
      break;
  }

  // Safety: a relay opened by hand or by the Pi always closes by itself
  if (relayOn && mode != M_FULL_RELAY && mode != M_RELAY_ONLY && millis() - relayChangedAt >= valveOpenForMs) {
    Serial.println("Auto-close timer reached.");
    setRelay(false, "auto-close", false);
  }
}
