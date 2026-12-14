// =====================================================================
// NileGuard - FIELD NODE, BATTERY / HEADLESS Pi test
// =====================================================================
// Made to run on the battery pack, with NO USB and NO Serial Monitor.
// Everything you need to know shows up on the Raspberry Pi instead
// (terminal over ssh, or the web page  http://nileguard-gw.local:8080 ).
//
// What it does, forever:
//   * Every 10 s: reads DHT22 + soil, sends ONE packet to the Pi:
//       node_id=1,zone=A,moisture=812,moist_pct=19,temp=27.40,humidity=49.10,
//       battery_mv=7650,valve=0,seq=7,boots=3,rst=POWERON,up=70
//     battery_mv = pack voltage in mV, or -1 until the GPIO35 divider is fitted
//     valve = relay state the ESP32 commanded (1 = ON / valve open)
//     boots = how many times this board has started (kept across power cuts)
//     rst   = why it last started: POWERON, BROWNOUT (battery sagged!), SW, PANIC, WDT...
//     up    = seconds since that start
//   * Obeys the Pi:
//       cmd=valve,node_id=1,state=1,dur=60,cid=5 -> relay ON, auto-OFF after 60 s
//       cmd=valve,node_id=1,state=0,cid=6        -> relay OFF
//       cmd=read,node_id=1,cid=7                  -> send a reading right now
//       cmd=ping,node_id=1,cid=8                  -> answer pong (link test)
//     After a relay command it answers  ack=5,node_id=1,valve=1  and then
//     sends a fresh reading, so the Pi shows the new state at once.
//   * Safety: relay OFF at boot; always auto-OFF after dur (max 30 min),
//     even if the Pi's "off" never arrives.
//
// BLUE LED (on the ESP32 board) - same rule as the battery step test:
//   SOLID ON                   = everything OK (LoRa up, no self-restart)
//   3 quick dips to OFF        = heard a command from the Pi (then solid again)
//   FAST flashing, never stops = this ESP32 restarted on its own (BROWNOUT or
//                                WATCHDOG freeze) -> power problem. It KEEPS
//                                running and reporting, so the Pi still shows
//                                rst=BROWNOUT/TASK_WDT and the bo/wdt counters.
//                                Unplug + replug the battery to clear it.
//   SLOW flashing              = LoRa radio not answering (retries every 5 s;
//                                goes back to solid by itself if it recovers)
//   flicker / dark, repeating  = boot loop (power dies before the sketch runs)
//
// Pins (pin map v2): DHT22 D4 | Soil AO D34 | Relay D22 -> 1k -> NPN (HIGH = ON)
//   LoRa SX1278: SCK 18, MISO 19, MOSI 23, NSS 5, RST 21, DIO0 17 | VCC 3.3V ONLY
// Radio: 433 MHz, SF7, BW125, CR4/5, sync 0x12, preamble 8, CRC on
//        (same as nileguard_gateway.py on the Pi)
// Serial output (115200) still exists for debugging on USB, but nothing needs it.
// =====================================================================
#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>
#include <Preferences.h>
#include "esp_system.h"
#include "esp_task_wdt.h"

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
const long  LORA_FREQ = 433E6;
const unsigned long SEND_INTERVAL_MS = 10000;  // one reading every 10 s
const unsigned long DEFAULT_OPEN_S   = 60;     // relay ON time if the Pi gives none
const unsigned long MAX_OPEN_S       = 1800;   // never ON longer than 30 min
const unsigned long LORA_RETRY_MS    = 5000;   // retry the radio if it failed
const int  LORA_TX_DBM = 10;   // 10 dBm = ~1/3 the current of 17 dBm, plenty for a bench/room test.
                               // Raise to 17 for long-range field tests once power is solid.
const int  WDT_TIMEOUT_MS = 8000;  // frozen > 8 s (e.g. radio browned out mid-send) -> auto-restart

// Battery voltage (contract field battery_mv). Needs a divider on GPIO35:
//   pack + (BMS output, 6.0-8.4 V) -> 100k -> GPIO35 -> 47k -> GND
//   8.4 V full pack -> 2.69 V at the pin (GPIO35 reads up to ~3.1 V). Draws ~57 uA.
// Until those two resistors are wired, leave this false: the pin floats and
// reads noise, so the node sends battery_mv=-1 ("not measured") instead.
const bool  BATT_DIVIDER_FITTED = false;
const float BATT_R_TOP = 100000.0, BATT_R_BOTTOM = 47000.0;   // change if you use other values
#define BATT_PIN 35

int SOIL_RAW_DRY = 0;      // your resistive sensor: dry ~0
int SOIL_RAW_WET = 4095;   //                        wet ~4095

// ---------------- state ----------------
DHT dht(DHTPIN, DHT22);
Preferences prefs;

bool loraOk = false;
bool relayOn = false;
unsigned long relayOnAt = 0, relayOnForMs = 0;
unsigned long lastSend = 0, lastLoraTry = 0;
unsigned long seq = 0;
uint32_t boots = 0, brownouts = 0, freezes = 0;   // counted forever in flash (NVS)
const char* rstReason = "?";
bool selfReset = false;      // this boot came from a brownout / watchdog / crash

// =====================================================================
// Non-blocking LED status, called every loop(): solid = OK, flashing = problem.
void updateLed() {
  if (selfReset)      digitalWrite(LED_PIN, (millis() / 80)  % 2);   // FAST flash
  else if (!loraOk)   digitalWrite(LED_PIN, (millis() / 600) % 2);   // SLOW flash
  else                digitalWrite(LED_PIN, HIGH);                    // SOLID
}

void dipLed(int times) {     // short OFF dips on top of solid = activity
  for (int i = 0; i < times; i++) {
    digitalWrite(LED_PIN, LOW);  delay(80);
    digitalWrite(LED_PIN, HIGH); delay(80);
  }
}

void blinkLed(int times, int onMs, int offMs) {
  for (int i = 0; i < times; i++) {
    digitalWrite(LED_PIN, HIGH); delay(onMs);
    digitalWrite(LED_PIN, LOW);  if (i < times - 1) delay(offMs);
  }
}

const char* resetReasonName() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON:   return "POWERON";
    case ESP_RST_BROWNOUT:  return "BROWNOUT";
    case ESP_RST_SW:        return "SW";
    case ESP_RST_PANIC:     return "PANIC";
    case ESP_RST_INT_WDT:   return "INT_WDT";
    case ESP_RST_TASK_WDT:  return "TASK_WDT";
    case ESP_RST_WDT:       return "WDT";
    case ESP_RST_EXT:       return "EXT";
    case ESP_RST_DEEPSLEEP: return "DEEPSLEEP";
    default:                return "OTHER";
  }
}

int soilAvg() {
  long s = 0;
  for (int i = 0; i < 16; i++) { s += analogRead(SOILPIN); delay(2); }
  return s / 16;
}

long batteryMv() {
  if (!BATT_DIVIDER_FITTED) return -1;
  uint32_t s = 0;
  for (int i = 0; i < 16; i++) { s += analogReadMilliVolts(BATT_PIN); delay(1); }   // calibrated mV at the pin
  return lround((s / 16.0) * (BATT_R_TOP + BATT_R_BOTTOM) / BATT_R_BOTTOM);
}

int soilPercent(int raw) { return constrain(map(raw, SOIL_RAW_DRY, SOIL_RAW_WET, 0, 100), 0, 100); }

String getField(const String& msg, const String& key) {   // "a=1,key=v,c=3" -> "v"
  String probe = "," + msg, needle = "," + key + "=";
  int s = probe.indexOf(needle);
  if (s < 0) return "";
  s += needle.length();
  int e = probe.indexOf(',', s);
  return probe.substring(s, e < 0 ? probe.length() : e);
}

bool startLora() {
  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (!LoRa.begin(LORA_FREQ)) return false;
  LoRa.setSpreadingFactor(7);
  LoRa.setSignalBandwidth(125E3);
  LoRa.setCodingRate4(5);
  LoRa.setPreambleLength(8);
  LoRa.setSyncWord(0x12);
  LoRa.enableCrc();
  LoRa.setTxPower(LORA_TX_DBM);
  return true;
}

// Direct SX1278 register access (same SPI bus the library uses).
uint8_t loraReg(uint8_t reg) {
  SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  digitalWrite(LORA_SS, LOW);
  SPI.transfer(reg & 0x7F);
  uint8_t v = SPI.transfer(0x00);
  digitalWrite(LORA_SS, HIGH);
  SPI.endTransaction();
  return v;
}
void loraRegWrite(uint8_t reg, uint8_t v) {
  SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  digitalWrite(LORA_SS, LOW);
  SPI.transfer(reg | 0x80);
  SPI.transfer(v);
  digitalWrite(LORA_SS, HIGH);
  SPI.endTransaction();
}

// The library's blocking endPacket() waits FOREVER for "TX done". When the valve
// coil's switch-off spike scrambles the radio, that flag never comes and the node
// froze until the watchdog rebooted it (2026-12-07, 3/3 valve tests). This version
// gives up after LORA_TX_TIMEOUT_MS, resets only the radio and carries on.
const unsigned long LORA_TX_TIMEOUT_MS = 1000;   // a normal packet takes ~60-100 ms at SF7
uint32_t txTimeouts = 0;                          // since boot, sent to the Pi as txto=

void loraSend(const String& msg) {
  if (!loraOk) return;
  if (!LoRa.beginPacket()) {                      // radio stuck in TX from before
    txTimeouts++; loraOk = startLora();
    if (!loraOk || !LoRa.beginPacket()) return;
  }
  LoRa.print(msg);
  LoRa.endPacket(true);                           // async: start sending, don't wait
  unsigned long t0 = millis();
  bool done = false;
  while (millis() - t0 < LORA_TX_TIMEOUT_MS) {
    if (loraReg(0x12) & 0x08) { loraRegWrite(0x12, 0x08); done = true; break; }   // RegIrqFlags TxDone
    delay(2);
  }
  if (!done || loraReg(0x42) != 0x12) {           // timed out, or the chip no longer answers right
    txTimeouts++;
    Serial.printf("LoRa TX failed (timeout #%lu) - resetting the radio\n", (unsigned long)txTimeouts);
    loraOk = startLora();                         // if it fails, loop() retries every 5 s (LED slow-flashes)
    return;
  }
  Serial.println(">> TO PI   : " + msg);
}

void setRelay(bool on, unsigned long seconds) {
  digitalWrite(RELAY_PIN, on ? HIGH : LOW);
  relayOn = on;
  delay(100);                                     // let the contacts settle and the valve's spike pass
                                                  // before anything is sent over the radio
  if (on) {
    if (seconds == 0) seconds = DEFAULT_OPEN_S;
    if (seconds > MAX_OPEN_S) seconds = MAX_OPEN_S;
    relayOnAt = millis();
    relayOnForMs = seconds * 1000UL;
    Serial.printf("RELAY ON (auto-OFF in %lu s)\n", seconds);
  } else {
    Serial.println("RELAY OFF");
  }
}

void sendReading() {
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  int raw = soilAvg();
  seq++;
  String pkt = "node_id=" + String(NODE_ID) + ",zone=" + String(ZONE) +
               ",moisture=" + String(raw) + ",moist_pct=" + String(soilPercent(raw)) +
               ",temp=" + (isnan(t) ? String("-999") : String(t, 2)) +
               ",humidity=" + (isnan(h) ? String("-999") : String(h, 2)) +
               ",battery_mv=" + String(batteryMv()) +
               ",valve=" + String(relayOn ? 1 : 0) +
               ",seq=" + String(seq) +
               ",boots=" + String(boots) +
               ",rst=" + String(rstReason) +
               ",up=" + String(millis() / 1000) +
               ",bo=" + String(brownouts) + ",wdt=" + String(freezes) +
               ",txto=" + String(txTimeouts);
  loraSend(pkt);
  lastSend = millis();
}

void handlePacket(const String& msg, int rssi) {
  Serial.printf("<< FROM PI (RSSI %d): %s\n", rssi, msg.c_str());
  String cmd = getField(msg, "cmd");
  if (cmd == "") return;
  if (getField(msg, "node_id").toInt() != NODE_ID) return;   // for another node
  if (!selfReset) dipLed(3);
  String cid = getField(msg, "cid");
  delay(50);                                                  // let the Pi switch back to receive

  if (cmd == "ping") {
    loraSend("pong=" + cid + ",node_id=" + String(NODE_ID) + ",rssi=" + String(rssi) + ",mode=3");
  } else if (cmd == "read") {
    sendReading();
  } else if (cmd == "mode") {
    // This sketch has only one mode (Pi controls the relay). Answer so the Pi doesn't retry.
    loraSend("ack=" + cid + ",node_id=" + String(NODE_ID) + ",mode=3");
  } else if (cmd == "valve") {
    String s = getField(msg, "state");
    if (s != "0" && s != "1") return;
    setRelay(s == "1", getField(msg, "dur").toInt());
    loraSend("ack=" + cid + ",node_id=" + String(NODE_ID) + ",valve=" + String(relayOn ? 1 : 0));
    delay(300);                                               // gap so the Pi reads the ack first
    sendReading();                                            // Pi sees the new relay state at once
  }
}

// =====================================================================
void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);          // valve CLOSED before anything else
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);

  Serial.begin(115200);
  delay(300);

  rstReason = resetReasonName();
  prefs.begin("nileguard", false);
  boots = prefs.getUInt("boots", 0) + 1;
  prefs.putUInt("boots", boots);
  esp_reset_reason_t why = esp_reset_reason();
  bool wasBrownout = (why == ESP_RST_BROWNOUT);
  bool wasFreeze = (why == ESP_RST_TASK_WDT || why == ESP_RST_INT_WDT || why == ESP_RST_WDT || why == ESP_RST_PANIC);
  brownouts = prefs.getUInt("bo", 0) + (wasBrownout ? 1 : 0);
  freezes   = prefs.getUInt("wdt", 0) + (wasFreeze ? 1 : 0);
  if (wasBrownout) prefs.putUInt("bo", brownouts);
  if (wasFreeze)   prefs.putUInt("wdt", freezes);
  selfReset = wasBrownout || wasFreeze;  // LED fast-flashes for the rest of this power-up
  Serial.printf("\n=== NileGuard battery Pi test - node %d, boot #%lu, reason %s ===\n",
                NODE_ID, (unsigned long)boots, rstReason);

  // Watchdog: if the sketch ever freezes (e.g. the radio browns out while sending and
  // never reports "done"), the ESP32 restarts by itself and tells the Pi rst=TASK_WDT.
  esp_task_wdt_config_t wdt = { .timeout_ms = WDT_TIMEOUT_MS, .idle_core_mask = 0, .trigger_panic = true };
  if (esp_task_wdt_reconfigure(&wdt) != ESP_OK) esp_task_wdt_init(&wdt);
  esp_task_wdt_add(NULL);

  analogReadResolution(12);
  dht.begin();

  loraOk = startLora();
  lastLoraTry = millis();
  if (loraOk) Serial.println("LoRa OK");
  else        Serial.println("LoRa FAILED - check wiring / 3.3V. Retrying every 5 s.");

  for (int i = 0; i < 20; i++) { updateLed(); delay(100); }   // DHT22 needs ~2 s after power-up
  sendReading();                         // first packet right away (tells the Pi we (re)booted)
}

void loop() {
  esp_task_wdt_reset();                  // "still alive"
  updateLed();

  // 1) radio dead? keep retrying (LED slow-flashes meanwhile)
  if (!loraOk && millis() - lastLoraTry >= LORA_RETRY_MS) {
    lastLoraTry = millis();
    loraOk = startLora();
    if (loraOk) { Serial.println("LoRa OK (after retry)"); sendReading(); }
  }

  // 2) periodic reading
  if (millis() - lastSend >= SEND_INTERVAL_MS) sendReading();

  // 3) anything from the Pi?
  if (loraOk) {
    int size = LoRa.parsePacket();
    if (size > 0) {
      String msg;
      while (LoRa.available()) msg += (char)LoRa.read();
      handlePacket(msg, LoRa.packetRssi());
    }
  }

  // 4) safety auto-OFF
  if (relayOn && millis() - relayOnAt >= relayOnForMs) {
    Serial.println("Auto-OFF timer reached");
    setRelay(false, 0);
    sendReading();                       // tell the Pi the relay went OFF by itself
  }
}
