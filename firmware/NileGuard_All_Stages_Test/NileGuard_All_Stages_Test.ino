// NileGuard - ALL STAGES TEST (one sketch tests every connection at the same time)
//
// Covers: Stage 1 (ESP32 alive), Stage 3 (DHT22), Stage 4 (soil sensor),
//         Stage 5 (relay through NPN transistor), Stage 7 (LoRa transmit).
// A part that fails does NOT stop the others - each one gets its own OK / FAIL
// line, so you can see at a glance which wire to check.
//
// Pins (pin map v2):
//   DHT22 DATA -> D4            Soil AO -> D34
//   Relay: D22 -> 1k -> NPN base (HIGH = relay ON)
//   LoRa: SCK 18, MISO 19, MOSI 23, NSS 5, RST 21, DIO0 17 (TX2)   VCC on 3.3V ONLY
//
// Serial Monitor at 115200. Type r + Enter in the Serial Monitor to stop/start the relay clicking.
//
// Needs libraries (already installed): DHT sensor library, Adafruit Unified Sensor, LoRa (sandeepmistry)

#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>

// ---- set to 0 to leave a part out of the test (e.g. while it is unwired) ----
#define TEST_DHT    1
#define TEST_SOIL   1
#define TEST_RELAY  1
#define TEST_LORA   1

#define DHTPIN     4
#define DHTTYPE    DHT22
#define SOILPIN    34
#define RELAY_PIN  22
#define LORA_SS    5
#define LORA_RST   21
#define LORA_DIO0  17

const unsigned long CYCLE_MS = 3000;   // one full test round every 3 s
const int NODE_ID = 1;
const char* ZONE = "A";

DHT dht(DHTPIN, DHTTYPE);

bool loraOk = false;
bool relayOn = false;
bool relayToggling = TEST_RELAY;
unsigned long seq = 0;

// running tallies, so a loose wire that only fails sometimes still shows up
unsigned long rounds = 0, dhtFails = 0, loraFails = 0;

const char* okFail(bool ok) { return ok ? "OK  " : "FAIL"; }

bool startLoRa() {
  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  return LoRa.begin(433E6);   // fails if SPI wiring / RST / power is wrong
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println();
  Serial.println("==============================================");
  Serial.println(" NileGuard - ALL STAGES TEST");
  Serial.println("==============================================");
  Serial.println("[Stage 1] ESP32 alive ............ OK");

#if TEST_DHT
  dht.begin();
  Serial.println("[Stage 3] DHT22 started on D4 (first reading in ~2 s)");
#endif
#if TEST_SOIL
  analogReadResolution(12);
  Serial.println("[Stage 4] Soil sensor on D34");
#endif
#if TEST_RELAY
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);           // start OFF
  Serial.println("[Stage 5] Relay on D22 (via NPN) - will click every cycle");
#endif
#if TEST_LORA
  loraOk = startLoRa();
  Serial.print("[Stage 7] LoRa init ............. ");
  Serial.println(loraOk ? "OK" : "FAIL - check SCK/MISO/MOSI/NSS/RST wires, VCC on 3.3V, antenna on");
#endif
  Serial.println();
  Serial.println("Type r + Enter = relay toggling on/off");
  Serial.println("----------------------------------------------");
  delay(2000);   // DHT22 needs ~2 s after power-up
}

void handleKeys() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == 'r' || c == 'R') {
      relayToggling = !relayToggling;
      if (!relayToggling) { relayOn = false; digitalWrite(RELAY_PIN, LOW); }
      Serial.println(relayToggling ? ">> relay toggling ON" : ">> relay toggling OFF (relay held OFF)");
    }
  }
}

void loop() {
  handleKeys();
  rounds++;
  Serial.print("Round "); Serial.println(rounds);

  // ---- Stage 3: DHT22 ----
  float t = NAN, h = NAN;
#if TEST_DHT
  t = dht.readTemperature();
  h = dht.readHumidity();
  bool dhtOk = !(isnan(t) || isnan(h));
  if (!dhtOk) dhtFails++;
  Serial.print("  [3] DHT22  "); Serial.print(okFail(dhtOk));
  if (dhtOk) { Serial.print("  "); Serial.print(t, 1); Serial.print(" C  "); Serial.print(h, 1); Serial.print(" %"); }
  else       { Serial.print("  no reading - check DATA->D4, VCC on 3.3V, GND"); }
  Serial.print("   (fails so far: "); Serial.print(dhtFails); Serial.println(")");
#endif

  // ---- Stage 4: soil sensor ----
  int soil = -1;
#if TEST_SOIL
  soil = analogRead(SOILPIN);
  Serial.print("  [4] Soil   raw "); Serial.print(soil);
  if (soil == 0)         Serial.println("   (0 = dry air OR AO wire loose - dip the probe in water, it must rise)");
  else if (soil >= 4095) Serial.println("   (4095 = in water OR AO touching 3.3V)");
  else                   Serial.println("   reading changes = OK");
#endif

  // ---- Stage 5: relay ----
#if TEST_RELAY
  if (relayToggling) {
    relayOn = !relayOn;
    digitalWrite(RELAY_PIN, relayOn ? HIGH : LOW);
  }
  Serial.print("  [5] Relay  "); Serial.print(relayOn ? "ON " : "OFF");
  Serial.println(relayOn ? "  -> listen for click, green LED ON, COM-NO beeps"
                         : "  -> green LED OFF, COM-NO silent");
#endif

  // ---- Stage 7: LoRa ----
#if TEST_LORA
  if (!loraOk) {
    loraOk = startLoRa();   // keep retrying, so re-seating a wire is picked up without a reset
    if (loraOk) Serial.println("  [7] LoRa   init OK now (wire fixed)");
  }
  if (loraOk) {
    seq++;
    String packet = "node_id=" + String(NODE_ID) + ",zone=" + String(ZONE) +
                    ",moisture=" + String(soil) +
                    ",temp=" + String(isnan(t) ? -999 : t) +
                    ",humidity=" + String(isnan(h) ? -999 : h) +
                    ",relay=" + String(relayOn ? 1 : 0) +
                    ",seq=" + String(seq);
    unsigned long t0 = millis();
    LoRa.beginPacket();
    LoRa.print(packet);
    bool sent = LoRa.endPacket();          // returns 1 when the radio reports TX done
    unsigned long txMs = millis() - t0;
    if (!sent) loraFails++;
    Serial.print("  [7] LoRa   "); Serial.print(okFail(sent));
    Serial.print("  sent in "); Serial.print(txMs); Serial.print(" ms: "); Serial.println(packet);
  } else {
    loraFails++;
    Serial.println("  [7] LoRa   FAIL  not initialised - check wiring");
  }
#endif

  // ---- one-line summary ----
  Serial.print("  SUMMARY  rounds="); Serial.print(rounds);
#if TEST_DHT
  Serial.print("  DHT fails="); Serial.print(dhtFails);
#endif
#if TEST_LORA
  Serial.print("  LoRa fails="); Serial.print(loraFails);
#endif
  Serial.println();
  Serial.println("----------------------------------------------");

  delay(CYCLE_MS);
}
