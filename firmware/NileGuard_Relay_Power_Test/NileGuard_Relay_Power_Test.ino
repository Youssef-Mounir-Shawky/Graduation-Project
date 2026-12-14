// =====================================================================
// NileGuard - RELAY POWER-DISTRIBUTION TEST (no Raspberry Pi needed)
// =====================================================================
// Cycles the relay ON/OFF while the rest of the node keeps working, to
// prove the power wiring can take the relay coil switching without
// disturbing anything else. Worst case is deliberately stacked: every
// time the relay switches, a LoRa packet is transmitted right after
// (LoRa TX ~100 mA + relay coil ~70 mA + ESP32 ~80-240 mA).
//
// What counts as a FAIL (each one is printed in CAPITALS):
//   - ESP32 rebooted because of a BROWNOUT (supply dipped too low)
//   - DHT22 stops reading while the relay is ON
//   - LoRa chip stops answering (version register != 0x12)
//   - Soil reading jumps when the relay switches (3.3V rail is sagging:
//     the soil sensor is ratiometric to 3.3V, so it doubles as a rail monitor)
//
// Wiring = pin map v2: relay D22 -> 1k -> NPN base (HIGH = ON),
// relay VCC on VIN (5V), DHT22 D4, soil D34, LoRa 18/19/23/5/21/17.
// Serial Monitor 115200.
// =====================================================================
#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>
#include "esp_system.h"

#define DHTPIN    4
#define SOILPIN   34
#define RELAY_PIN 22
#define LORA_SS   5
#define LORA_RST  21
#define LORA_DIO0 17

const int  CYCLES  = 20;       // how many ON/OFF cycles in one test run
const int  HOLD_MS = 2000;     // time in each state
const int  SOIL_JUMP_LIMIT = 150;  // raw counts; bigger change on switching = rail sag

DHT dht(DHTPIN, DHT22);
RTC_NOINIT_ATTR uint32_t bootCount;   // survives resets (not power-off)
bool loraOk = false;

const char* resetName(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:  return "power-on (normal)";
    case ESP_RST_BROWNOUT: return "BROWNOUT - SUPPLY VOLTAGE DIPPED, POWER WIRING FAIL";
    case ESP_RST_PANIC:    return "software crash";
    case ESP_RST_SW:       return "software restart";
    case ESP_RST_EXT:      return "EN/reset button";
    case ESP_RST_WDT: case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: return "watchdog";
    default:               return "other";
  }
}

uint8_t loraVersion() {
  digitalWrite(LORA_SS, LOW);
  SPI.transfer(0x42 & 0x7F);
  uint8_t v = SPI.transfer(0x00);
  digitalWrite(LORA_SS, HIGH);
  return v;
}

int soilAvg() {
  long s = 0;
  for (int i = 0; i < 16; i++) { s += analogRead(SOILPIN); delay(2); }
  return s / 16;
}

struct Stats { int dhtFail = 0, loraFail = 0, soilJumps = 0, maxJump = 0; } st;

void measure(const char* phase, int cycle, int baseSoil) {
  float t = dht.readTemperature();
  int soil = soilAvg();
  uint8_t v = loraVersion();
  int jump = abs(soil - baseSoil);
  if (jump > st.maxJump) st.maxJump = jump;

  bool dhtBad = isnan(t), loraBad = (v != 0x12), soilBad = (jump > SOIL_JUMP_LIMIT);
  if (dhtBad) st.dhtFail++;
  if (loraBad) st.loraFail++;
  if (soilBad) st.soilJumps++;

  Serial.printf("cycle %2d  relay %-3s | DHT %s | LoRa chip %s | soil %4d (change %3d)%s\n",
                cycle, phase,
                dhtBad ? "FAIL  " : (String(t, 1) + "C").c_str(),
                loraBad ? "NOT ANSWERING" : "ok",
                soil, jump, soilBad ? "  <-- RAIL SAG?" : "");

  if (loraOk) {                      // stack the LoRa TX current on top of the relay
    LoRa.beginPacket();
    LoRa.printf("relaytest,cycle=%d,relay=%s", cycle, phase);
    LoRa.endPacket();
  }
}

void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);
  Serial.begin(115200);
  delay(1500);

  esp_reset_reason_t why = esp_reset_reason();
  if (why == ESP_RST_POWERON) bootCount = 0;
  bootCount++;
  Serial.println("\n=== NileGuard RELAY POWER TEST ===");
  Serial.printf("Reset reason: %s   (boots since power-on: %lu)\n", resetName(why), (unsigned long)bootCount);
  if (why == ESP_RST_BROWNOUT)
    Serial.println("!!! THE LAST RUN BROWNED OUT. The supply could not hold up while the relay switched. !!!");

  dht.begin();
  analogReadResolution(12);
  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  loraOk = LoRa.begin(433E6);
  if (loraOk) LoRa.enableCrc();
  Serial.printf("LoRa: %s\n", loraOk ? "ok (will transmit on every switch)" : "INIT FAILED (test continues without TX)");
  delay(2500);   // DHT22 needs 2 s between reads
}

void loop() {
  st = Stats();
  Serial.printf("\n--- %d cycles, %d ms per state. Listen for a click each line. ---\n", CYCLES, HOLD_MS);
  int base = soilAvg();
  Serial.printf("baseline (relay OFF): soil %d\n", base);

  for (int c = 1; c <= CYCLES; c++) {
    digitalWrite(RELAY_PIN, HIGH);
    delay(150);                       // let the coil inrush happen, then measure during it
    measure("ON", c, base);
    delay(HOLD_MS);
    digitalWrite(RELAY_PIN, LOW);
    delay(150);
    measure("OFF", c, base);
    delay(HOLD_MS);
  }

  Serial.println("\n================ RESULT ================");
  Serial.printf("cycles done        : %d (no reboot happened during them)\n", CYCLES);
  Serial.printf("DHT22 failed reads : %d\n", st.dhtFail);
  Serial.printf("LoRa chip dropouts : %d\n", st.loraFail);
  Serial.printf("soil jumps > %d   : %d (biggest change %d)\n", SOIL_JUMP_LIMIT, st.soilJumps, st.maxJump);
  bool pass = st.dhtFail == 0 && st.loraFail == 0 && st.soilJumps == 0;
  Serial.println(pass ? "POWER DISTRIBUTION: PASS" : "POWER DISTRIBUTION: FAIL - see the lines marked above");
  Serial.println("Next run starts in 10 s (press EN to restart).");
  delay(10000);
}
