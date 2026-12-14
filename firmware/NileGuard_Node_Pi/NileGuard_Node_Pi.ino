// =====================================================================
// NileGuard - FIELD NODE, Pi-gateway version (relay driven by the Raspberry Pi)
// (Standalone version without the Pi: NileGuard_Node_Full)
// =====================================================================
// What it does, forever:
//   1. Every SEND_INTERVAL_MS it reads the DHT22 + soil sensor and sends a
//      reading packet over LoRa to the Raspberry Pi gateway:
//        node_id=1,zone=A,moisture=1234,moist_pct=30,temp=25.10,humidity=60.20,valve=0,seq=7
//   2. Between sends it LISTENS for a command from the gateway:
//        cmd=valve,node_id=1,state=1,dur=60,cid=5
//      (state 1 = open/relay ON, 0 = close; dur = auto-close after N seconds)
//   Link test without the relay:  cmd=ping,node_id=1,cid=5  ->  pong=5,node_id=1,rssi=-40
//   Built-in BLUE LED: 1 short flash = reading sent, 3 quick blinks = something received from the Pi
//      It drives the relay, then replies with the state it actually reached:
//        ack=5,node_id=1,valve=1
//   3. Safety: relay is OFF at boot, and always auto-closes after `dur`
//      seconds (capped at MAX_OPEN_S) even if the "close" command is lost.
//
// You can also test the relay WITHOUT the Pi: type  on  /  off  in the
// Serial Monitor (115200 baud, "Newline" line ending).
//
// Pins (pin map v2 - same as the bring-up guide):
//   DHT22 DATA -> D4        Soil AO -> D34 (resistive, dry ~0, wet ~4095)
//   Relay: D22 -> 1k -> NPN base (HIGH = relay ON)
//   LoRa SX1278: SCK 18, MISO 19, MOSI 23, NSS 5, RST 21, DIO0 17 (TX2)
//               VCC on 3.3V ONLY. Antenna on BEFORE power.
//
// Libraries (already installed): DHT sensor library, Adafruit Unified
// Sensor, LoRa (sandeepmistry).
// Radio settings MUST match the Pi (nileguard_gateway.py):
//   433 MHz, SF7, BW 125 kHz, CR 4/5, sync word 0x12, preamble 8, CRC ON
// =====================================================================

#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>

// ---------------- pins ----------------
#define DHTPIN     4
#define DHTTYPE    DHT22
#define SOILPIN    34
#define RELAY_PIN  22
#define LED_PIN    2    // built-in blue LED on the DevKit (nothing external on D2)
#define LORA_SS    5
#define LORA_RST   21
#define LORA_DIO0  17

// ---------------- settings ----------------
const int   NODE_ID = 1;
const char* ZONE    = "A";
const long  LORA_FREQ = 433E6;

const unsigned long SEND_INTERVAL_MS = 10000;   // one reading every 10 s
const unsigned long DEFAULT_OPEN_S   = 60;      // if a command has no dur=
const unsigned long MAX_OPEN_S       = 1800;    // never stay open > 30 min

// Soil calibration (YOUR sensor is inverted: dry = low, wet = high).
// Put the sensor in dry air -> note the raw value -> SOIL_RAW_DRY.
// Put it in a glass of water -> note the raw value -> SOIL_RAW_WET.
int SOIL_RAW_DRY = 0;
int SOIL_RAW_WET = 4095;

// ---------------- state ----------------
DHT dht(DHTPIN, DHTTYPE);
bool loraOk = false;
unsigned long seq = 0;
unsigned long lastSend = 0;

bool valveOpen = false;
unsigned long valveOpenedAt = 0;
unsigned long valveOpenForMs = 0;

// ---------------------------------------------------------------------
void setRelay(bool on, unsigned long seconds) {
  digitalWrite(RELAY_PIN, on ? HIGH : LOW);
  valveOpen = (digitalRead(RELAY_PIN) == HIGH);   // the state the pin really reached
  if (valveOpen) {
    if (seconds == 0) seconds = DEFAULT_OPEN_S;
    if (seconds > MAX_OPEN_S) seconds = MAX_OPEN_S;
    valveOpenedAt = millis();
    valveOpenForMs = seconds * 1000UL;
    Serial.printf(">> RELAY ON  (valve open, auto-close in %lu s)\n", seconds);
  } else {
    Serial.println(">> RELAY OFF (valve closed)");
  }
}

int readSoilRaw() {
  long sum = 0;
  for (int i = 0; i < 10; i++) {    // average 10 reads to calm the noise
    sum += analogRead(SOILPIN);
    delay(2);
  }
  return sum / 10;
}

int soilPercent(int raw) {
  long pct = map(raw, SOIL_RAW_DRY, SOIL_RAW_WET, 0, 100);
  return constrain(pct, 0, 100);
}

// Get "value" for "key" out of "a=1,key=value,c=3". Returns "" if missing.
String getField(const String& msg, const String& key) {
  String probe = "," + msg;
  String needle = "," + key + "=";
  int start = probe.indexOf(needle);
  if (start < 0) return "";
  start += needle.length();
  int end = probe.indexOf(',', start);
  if (end < 0) end = probe.length();
  return probe.substring(start, end);
}

void loraSend(const String& msg) {
  if (!loraOk) return;
  LoRa.beginPacket();
  LoRa.print(msg);
  LoRa.endPacket();          // blocks until sent (~60 ms at SF7)
}

void sendReading() {
  float humidity = dht.readHumidity();
  float tempC    = dht.readTemperature();
  int soilRaw    = readSoilRaw();
  int soilPct    = soilPercent(soilRaw);
  seq++;

  String packet = "node_id=" + String(NODE_ID) +
                  ",zone=" + String(ZONE) +
                  ",moisture=" + String(soilRaw) +
                  ",moist_pct=" + String(soilPct) +
                  ",temp=" + (isnan(tempC) ? String("-999") : String(tempC, 2)) +
                  ",humidity=" + (isnan(humidity) ? String("-999") : String(humidity, 2)) +
                  ",valve=" + String(valveOpen ? 1 : 0) +
                  ",seq=" + String(seq);

  Serial.println();
  Serial.printf("Soil raw %d (%d%%)   ", soilRaw, soilPct);
  if (isnan(tempC) || isnan(humidity)) Serial.println("DHT22: FAILED TO READ (sent -999)");
  else Serial.printf("Temp %.2f C   Humidity %.2f %%\n", tempC, humidity);

  loraSend(packet);
  blinkLed(1, 40, 0);                                          // "I sent a reading"
  Serial.print(loraOk ? "LoRa SENT: " : "LoRa OFF, would send: ");
  Serial.println(packet);
}

// Blue LED: short flash = packet SENT, 3 quick blinks = packet RECEIVED from the Pi.
void blinkLed(int times, int onMs, int offMs) {
  for (int i = 0; i < times; i++) {
    digitalWrite(LED_PIN, HIGH); delay(onMs);
    digitalWrite(LED_PIN, LOW);  if (i < times - 1) delay(offMs);
  }
}

void handleCommand(const String& msg, int rssi) {
  Serial.printf("LoRa RECEIVED (RSSI %d): %s\n", rssi, msg.c_str());

  String cmd = getField(msg, "cmd");
  if (cmd == "") return;                                       // not a command
  blinkLed(3, 80, 80);                                         // "I heard the Pi"
  if (cmd == "ping") {                                         // link test, relay untouched
    if (getField(msg, "node_id").toInt() != NODE_ID) return;
    delay(50);
    String pong = "pong=" + getField(msg, "cid") + ",node_id=" + String(NODE_ID) +
                  ",rssi=" + String(rssi);
    loraSend(pong);
    Serial.print("LoRa SENT pong: ");
    Serial.println(pong);
    return;
  }
  if (cmd != "valve") return;
  if (getField(msg, "node_id").toInt() != NODE_ID) {           // for another node
    Serial.println("   (command is for a different node - ignored)");
    return;
  }
  String stateStr = getField(msg, "state");
  if (stateStr != "0" && stateStr != "1") {
    Serial.println("   (bad state= value - ignored)");
    return;
  }
  unsigned long dur = getField(msg, "dur").toInt();
  String cid = getField(msg, "cid");

  setRelay(stateStr == "1", dur);

  delay(50);   // give the gateway time to switch back into receive
  String ack = "ack=" + cid + ",node_id=" + String(NODE_ID) +
               ",valve=" + String(valveOpen ? 1 : 0);
  loraSend(ack);
  Serial.print("LoRa SENT ack: ");
  Serial.println(ack);
}

void handleSerial() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  line.toLowerCase();
  if (line == "on")       setRelay(true, DEFAULT_OPEN_S);
  else if (line == "off") setRelay(false, 0);
  else if (line == "send") sendReading();
  else if (line.length()) Serial.println("Commands: on | off | send");
}

// ---------------------------------------------------------------------
void setup() {
  // Relay first: make sure the valve is CLOSED before anything else happens.
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  digitalWrite(RELAY_PIN, LOW);

  Serial.begin(115200);
  delay(1000);
  Serial.println();
  Serial.println("=== NileGuard field node - full firmware ===");
  Serial.printf("Node %d, zone %s, reading every %lu s\n", NODE_ID, ZONE, SEND_INTERVAL_MS / 1000);

  analogReadResolution(12);
  dht.begin();

  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (LoRa.begin(LORA_FREQ)) {
    // These are the library defaults; written out so they are easy to match on the Pi.
    LoRa.setSpreadingFactor(7);
    LoRa.setSignalBandwidth(125E3);
    LoRa.setCodingRate4(5);
    LoRa.setPreambleLength(8);
    LoRa.setSyncWord(0x12);
    LoRa.enableCrc();
    loraOk = true;
    Serial.println("LoRa init OK (433 MHz, SF7, BW125, CR4/5, sync 0x12, CRC on)");
  } else {
    // Keep running so the sensors + relay still work and you can see which part failed.
    Serial.println("LoRa init FAILED - check SCK/MISO/MOSI/NSS/RST/DIO0 wires, VCC on 3.3V.");
  }

  Serial.println("Type on / off / send in this window to test without the Pi.");
  lastSend = millis() - SEND_INTERVAL_MS + 2000;   // first reading after ~2 s
}

void loop() {
  unsigned long now = millis();

  // 1) Time for a reading?
  if (now - lastSend >= SEND_INTERVAL_MS) {
    lastSend = now;
    sendReading();
  }

  // 2) Anything received from the gateway?  (parsePacket also keeps the radio listening)
  if (loraOk) {
    int size = LoRa.parsePacket();
    if (size > 0) {
      String msg;
      while (LoRa.available()) msg += (char)LoRa.read();
      handleCommand(msg, LoRa.packetRssi());
    }
  }

  // 3) Safety auto-close
  if (valveOpen && (millis() - valveOpenedAt >= valveOpenForMs)) {
    Serial.println("Auto-close timer reached.");
    setRelay(false, 0);
  }

  // 4) Manual test commands from the Serial Monitor
  handleSerial();
}
