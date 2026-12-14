// =====================================================================
// NileGuard - BATTERY STEP TEST (headless, no Serial Monitor needed)
// =====================================================================
// Battery -> BMS -> buck (5V) -> ONE breadboard row (not the rails).
// From that row: one jumper to ESP32 VIN, one jumper to relay VCC.
// Same for GND: one breadboard row, jumpers to ESP32 GND + relay GND
// (+ buck OUT-). LoRa stays on the ESP32 3V3 pin as before.
//
// STEP 1: TEST_LORA = false  -> ESP32 + relay only
// STEP 2: TEST_LORA = true   -> same, plus a LoRa packet on every switch
//
// BLUE LED (D2) - what it means:
//   SOLID ON              = everything is working. Relay clicks every 5 s.
//   FAST flashing forever = the ESP32 RESET by itself (brownout / watchdog /
//                           crash). Power is NOT good enough. Relay is OFF.
//   SLOW flashing forever = (step 2 only) LoRa chip stopped answering.
//                           Relay is OFF.
//   flicker / goes dark and comes back again and again = boot loop
//                           (power collapses before the sketch even starts).
// To clear a flashing state: unplug the battery and plug it back in.
//
// Pins (pin map v2): relay IN D22 -> 1k -> NPN base, LED D2,
// LoRa SCK 18, MISO 19, MOSI 23, NSS 5, RST 21, DIO0 17 (3.3V ONLY).
// Radio: 433 MHz SF7 BW125 CR4/5 sync 0x12 CRC on = same as the Pi gateway.
// Serial 115200 still prints everything if you do have USB connected.
// =====================================================================
#include <SPI.h>
#include <LoRa.h>
#include "esp_system.h"
#include "esp_task_wdt.h"

// ---------------- CHANGE THIS FOR STEP 2 ----------------
const bool TEST_LORA = false;
// ---------------------------------------------------------

#define RELAY_PIN  22
#define LED_PIN    2
#define LORA_SS    5
#define LORA_RST   21
#define LORA_DIO0  17

const unsigned long SWITCH_MS = 5000;    // relay ON 5 s, OFF 5 s
const long LORA_FREQ   = 433E6;
const int  LORA_TX_DBM = 10;             // low power for the bench
const int  WDT_TIMEOUT_MS = 8000;        // frozen > 8 s -> reset -> FAST flash

bool relayOn = false;
unsigned long lastSwitch = 0;
unsigned long switches = 0;

// ---------------------------------------------------------------------
const char* resetReasonName(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:  return "POWERON";
    case ESP_RST_BROWNOUT: return "BROWNOUT";
    case ESP_RST_SW:       return "SW";
    case ESP_RST_PANIC:    return "PANIC";
    case ESP_RST_INT_WDT:  return "INT_WDT";
    case ESP_RST_TASK_WDT: return "TASK_WDT";
    case ESP_RST_WDT:      return "WDT";
    case ESP_RST_EXT:      return "EXT (EN button)";
    default:               return "OTHER";
  }
}

// Stops everything, relay OFF, flashes the LED forever. Never returns.
void failForever(const char* why, int onMs, int offMs) {
  digitalWrite(RELAY_PIN, LOW);
  esp_task_wdt_delete(NULL);             // don't let the watchdog reset us out of this
  if (TEST_LORA) LoRa.sleep();
  while (true) {
    Serial.printf("FAIL: %s  (unplug battery to retry)\n", why);
    for (int i = 0; i < 5; i++) {
      digitalWrite(LED_PIN, HIGH); delay(onMs);
      digitalWrite(LED_PIN, LOW);  delay(offMs);
    }
  }
}

uint8_t loraVersion() {                  // SX1278 register 0x42 must read 0x12
  digitalWrite(LORA_SS, LOW);
  SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  SPI.transfer(0x42 & 0x7F);
  uint8_t v = SPI.transfer(0x00);
  SPI.endTransaction();
  digitalWrite(LORA_SS, HIGH);
  return v;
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

// ---------------------------------------------------------------------
void setup() {
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  Serial.begin(115200);
  delay(300);

  esp_reset_reason_t r = esp_reset_reason();
  Serial.printf("\nNileGuard battery step test - STEP %d (%s)\n",
                TEST_LORA ? 2 : 1, TEST_LORA ? "relay + LoRa" : "relay only");
  Serial.printf("Reset reason: %s\n", resetReasonName(r));

  esp_task_wdt_config_t wdt = { .timeout_ms = WDT_TIMEOUT_MS, .idle_core_mask = 0, .trigger_panic = true };
  if (esp_task_wdt_reconfigure(&wdt) != ESP_OK) esp_task_wdt_init(&wdt);
  esp_task_wdt_add(NULL);

  // The ESP32 restarted on its own -> power problem. Latch it on the LED.
  if (r == ESP_RST_BROWNOUT || r == ESP_RST_PANIC || r == ESP_RST_INT_WDT ||
      r == ESP_RST_TASK_WDT || r == ESP_RST_WDT) {
    failForever(resetReasonName(r), 80, 80);          // FAST flash
  }

  if (TEST_LORA) {
    if (!startLora()) failForever("LoRa did not start", 600, 600);   // SLOW flash
    Serial.println("LoRa OK");
  }

  digitalWrite(LED_PIN, HIGH);           // SOLID = alive and healthy
  Serial.println("Running. LED solid = OK. Relay switches every 5 s.");
  lastSwitch = millis();
}

void loop() {
  esp_task_wdt_reset();

  if (millis() - lastSwitch >= SWITCH_MS) {
    lastSwitch = millis();
    relayOn = !relayOn;
    digitalWrite(RELAY_PIN, relayOn ? HIGH : LOW);
    switches++;
    Serial.printf("[%lu s] relay %s  (switch #%lu)\n",
                  millis() / 1000, relayOn ? "ON " : "OFF", switches);

    if (TEST_LORA) {
      delay(50);                         // let the coil current settle first
      uint8_t v = loraVersion();
      if (v != 0x12) {
        Serial.printf("LoRa version reg = 0x%02X (want 0x12)\n", v);
        failForever("LoRa stopped answering", 600, 600);  // SLOW flash
      }
      String msg = "test=batt,node_id=1,sw=" + String(switches) +
                   ",relay=" + String(relayOn ? 1 : 0) +
                   ",up=" + String(millis() / 1000);
      LoRa.beginPacket(); LoRa.print(msg); LoRa.endPacket();
      Serial.println("  LoRa sent: " + msg);
    }
  }
}
