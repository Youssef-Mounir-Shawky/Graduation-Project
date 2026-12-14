// =====================================================================
// NileGuard - FIELD NODE, STANDALONE full test (no Raspberry Pi needed)
// =====================================================================
// Everything on the node runs together, the way it will in the field:
//   - every SEND_INTERVAL_MS: read DHT22 + soil, send a LoRa packet
//       node_id=1,zone=A,moisture=..,moist_pct=..,temp=..,humidity=..,valve=0,seq=N
//   - the relay cycles BY ITSELF (ON for RELAY_ON_S, OFF for RELAY_OFF_S)
//   - every relay switch is checked for power problems:
//       * soil reading right before vs. right after the switch
//         (the soil sensor runs off 3.3V, so a jump = the 3.3V rail sagged)
//       * LoRa chip still answering (register 0x42 == 0x12)
//       * DHT22 still reading
//       * at boot: was the last reset a BROWNOUT (supply dipped)?
//   - a PASS/FAIL summary every SUMMARY_EVERY switches
//
// Serial Monitor (115200, "Newline"):  on | off | auto | send | stats
//   on/off = manual relay (stops auto-cycling), auto = resume cycling
//
// Pi-driven version (relay controlled by the gateway): NileGuard_Node_Pi
//
// Pins (pin map v2): DHT22 D4 | Soil AO D34 | Relay D22 -> 1k -> NPN (HIGH = ON)
//   LoRa SX1278: SCK 18, MISO 19, MOSI 23, NSS 5, RST 21, DIO0 17 | VCC 3.3V ONLY
// Radio: 433 MHz, SF7, BW125, CR4/5, sync 0x12, CRC on (same as the Pi gateway)
// =====================================================================
#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>
#include "esp_system.h"

#define DHTPIN     4
#define SOILPIN    34
#define RELAY_PIN  22
#define LORA_SS    5
#define LORA_RST   21
#define LORA_DIO0  17

// ---------------- settings ----------------
const int   NODE_ID = 1;
const char* ZONE    = "A";
const unsigned long SEND_INTERVAL_MS = 10000;  // sensor packet every 10 s
const unsigned long RELAY_ON_S  = 5;           // auto-cycle: ON this long
const unsigned long RELAY_OFF_S = 5;           // auto-cycle: OFF this long
const int SUMMARY_EVERY  = 20;                 // print PASS/FAIL every 20 switches
const int SOIL_JUMP_LIMIT = 150;               // raw counts across one switch

// Soil calibration (your resistive sensor: dry = low raw, wet = high raw)
int SOIL_RAW_DRY = 0;
int SOIL_RAW_WET = 4095;

// ---------------- state ----------------
DHT dht(DHTPIN, DHT22);
RTC_NOINIT_ATTR uint32_t bootCount;
bool loraOk = false;
bool autoCycle = true;
bool relayOn = false;
unsigned long relayChangedAt = 0;
unsigned long lastSend = 0;
unsigned long seq = 0;

struct Stats { int switches = 0, dhtFail = 0, loraFail = 0, soilJumps = 0, maxJump = 0; } st;

// ---------------------------------------------------------------------
int soilAvg() {
  long s = 0;
  for (int i = 0; i < 16; i++) { s += analogRead(SOILPIN); delay(2); }
  return s / 16;
}

int soilPercent(int raw) {
  return constrain(map(raw, SOIL_RAW_DRY, SOIL_RAW_WET, 0, 100), 0, 100);
}

uint8_t loraVersion() {
  digitalWrite(LORA_SS, LOW);
  SPI.transfer(0x42);
  uint8_t v = SPI.transfer(0x00);
  digitalWrite(LORA_SS, HIGH);
  return v;
}

void printStats() {
  bool pass = st.dhtFail == 0 && st.loraFail == 0 && st.soilJumps == 0;
  Serial.println("\n=========== POWER CHECK SUMMARY ===========");
  Serial.printf("relay switches      : %d (no reboot during them)\n", st.switches);
  Serial.printf("DHT22 failed reads  : %d\n", st.dhtFail);
  Serial.printf("LoRa chip dropouts  : %d\n", st.loraFail);
  Serial.printf("soil jumps > %d    : %d (biggest jump %d)\n", SOIL_JUMP_LIMIT, st.soilJumps, st.maxJump);
  Serial.println(pass ? "POWER DISTRIBUTION: PASS" : "POWER DISTRIBUTION: FAIL - see lines marked !!");
  Serial.println("===========================================\n");
}

// Switch the relay and check that nothing else suffered from it.
void setRelay(bool on, const char* why) {
  int before = soilAvg();
  digitalWrite(RELAY_PIN, on ? HIGH : LOW);
  relayOn = (digitalRead(RELAY_PIN) == HIGH);
  relayChangedAt = millis();
  delay(150);                                  // measure during the coil's switching transient
  int after = soilAvg();
  int jump = abs(after - before);
  bool loraBad = loraOk && loraVersion() != 0x12;

  st.switches++;
  if (jump > st.maxJump) st.maxJump = jump;
  if (jump > SOIL_JUMP_LIMIT) st.soilJumps++;
  if (loraBad) st.loraFail++;

  Serial.printf(">> RELAY %-3s (%s) | soil %d -> %d (jump %d)%s | LoRa chip %s\n",
                relayOn ? "ON" : "OFF", why, before, after, jump,
                jump > SOIL_JUMP_LIMIT ? " !! 3.3V RAIL SAG" : "",
                !loraOk ? "not initialised" : (loraBad ? "!! NOT ANSWERING" : "ok"));

  if (st.switches % SUMMARY_EVERY == 0) printStats();
}

void sendReading() {
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  int raw = soilAvg();
  if (isnan(t) || isnan(h)) st.dhtFail++;
  seq++;

  String packet = "node_id=" + String(NODE_ID) + ",zone=" + String(ZONE) +
                  ",moisture=" + String(raw) + ",moist_pct=" + String(soilPercent(raw)) +
                  ",temp=" + (isnan(t) ? String("-999") : String(t, 2)) +
                  ",humidity=" + (isnan(h) ? String("-999") : String(h, 2)) +
                  ",valve=" + String(relayOn ? 1 : 0) + ",seq=" + String(seq);

  if (loraOk) { LoRa.beginPacket(); LoRa.print(packet); LoRa.endPacket(); }

  Serial.printf("\nSoil %d (%d%%) | ", raw, soilPercent(raw));
  if (isnan(t) || isnan(h)) Serial.print("!! DHT22 FAILED TO READ | ");
  else Serial.printf("%.1f C, %.1f %%RH | ", t, h);
  Serial.printf("relay %s\n", relayOn ? "ON" : "OFF");
  Serial.print(loraOk ? "LoRa SENT: " : "LoRa off, packet would be: ");
  Serial.println(packet);
}

void handleSerial() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim(); line.toLowerCase();
  if (line == "on")         { autoCycle = false; setRelay(true, "manual"); }
  else if (line == "off")   { autoCycle = false; setRelay(false, "manual"); }
  else if (line == "auto")  { autoCycle = true;  Serial.println("auto-cycling resumed"); }
  else if (line == "send")  sendReading();
  else if (line == "stats") printStats();
  else if (line.length())   Serial.println("Commands: on | off | auto | send | stats");
}

// ---------------------------------------------------------------------
void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);                // valve CLOSED before anything else
  Serial.begin(115200);
  Serial.setTimeout(50);
  delay(1000);

  esp_reset_reason_t why = esp_reset_reason();
  if (why == ESP_RST_POWERON) bootCount = 0;
  bootCount++;
  Serial.println("\n=== NileGuard field node - STANDALONE full test ===");
  Serial.printf("Boot #%lu since power-on. ", (unsigned long)bootCount);
  if (why == ESP_RST_BROWNOUT)
    Serial.println("!! LAST RESET WAS A BROWNOUT: the supply dipped too low. Power wiring FAIL. !!");
  else
    Serial.println(why == ESP_RST_POWERON ? "Reset: normal power-on." : "Reset: not a brownout.");

  analogReadResolution(12);
  dht.begin();

  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (LoRa.begin(433E6)) {
    LoRa.setSpreadingFactor(7);
    LoRa.setSignalBandwidth(125E3);
    LoRa.setCodingRate4(5);
    LoRa.setPreambleLength(8);
    LoRa.setSyncWord(0x12);
    LoRa.enableCrc();
    loraOk = true;
    Serial.println("LoRa init OK (433 MHz, SF7, BW125, CR4/5, sync 0x12, CRC on)");
  } else {
    Serial.println("!! LoRa init FAILED - check SCK/MISO/MOSI/NSS/RST/DIO0, VCC on 3.3V. Continuing without it.");
  }

  Serial.printf("Relay auto-cycles %lu s ON / %lu s OFF. Sensor packet every %lu s.\n",
                RELAY_ON_S, RELAY_OFF_S, SEND_INTERVAL_MS / 1000);
  Serial.println("Commands: on | off | auto | send | stats");
  delay(2500);                                 // let DHT22 + soil sensor settle after power-up
  relayChangedAt = millis();
  lastSend = millis() - SEND_INTERVAL_MS;      // first packet right away
}

void loop() {
  unsigned long now = millis();

  if (now - lastSend >= SEND_INTERVAL_MS) {
    lastSend = now;
    sendReading();
  }

  if (autoCycle) {
    unsigned long hold = (relayOn ? RELAY_ON_S : RELAY_OFF_S) * 1000UL;
    if (millis() - relayChangedAt >= hold) setRelay(!relayOn, "auto");
  }

  handleSerial();
}
