// DHT22 pin scanner (manual-advance version) — waits for you to type
// anything in Serial Monitor and press Enter before testing each pin,
// so you control the pace instead of racing a timer.
// Pin names shown match the "D" labels printed on the ESP32 board itself.
#include <DHT.h>
#define DHTTYPE DHT22

struct PinCandidate {
  int gpio;
  const char* label;
};

// Candidate pins with their printed board labels (standard ESP32 DevKit
// silkscreen). Avoids D26 (relay), D34 (soil sensor), D1/D3 (USB serial).
PinCandidate candidates[] = {
  {4,  "D4"},
  {13, "D13"},
  {14, "D14"},
  {15, "D15"},
  {16, "RX2"},
  {17, "TX2"},
  {18, "D18"},
  {19, "D19"},
  {21, "D21"},
  {22, "D22"},
  {23, "D23"},
  {25, "D25"},
  {27, "D27"},
  {32, "D32"},
  {33, "D33"},
};
int numPins = sizeof(candidates) / sizeof(candidates[0]);

void waitForEnter() {
  while (Serial.available()) Serial.read(); // clear any leftover input
  while (!Serial.available()) {
    delay(50);
  }
  while (Serial.available()) Serial.read(); // consume what you typed
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println();
  Serial.println("=== DHT22 pin scanner (manual advance) ===");
  Serial.println("Keep VCC and GND connected throughout.");
  Serial.println("For each pin: move the DATA wire's ESP32 end onto the");
  Serial.println("named pin, then type anything in the box above and hit Enter.");
}

void loop() {
  for (int i = 0; i < numPins; i++) {
    int pin = candidates[i].gpio;
    const char* label = candidates[i].label;

    Serial.println();
    Serial.print(">>> Move the DATA wire onto pin ");
    Serial.print(label);
    Serial.print(" (GPIO");
    Serial.print(pin);
    Serial.println("). Then type anything + Enter to test it.");

    waitForEnter();
    Serial.println("    Testing...");

    DHT dht(pin, DHTTYPE);
    dht.begin();

    bool success = false;
    for (int attempt = 0; attempt < 3; attempt++) {
      delay(2200); // DHT22 needs ~2s between reads
      float h = dht.readHumidity();
      float t = dht.readTemperature();
      if (!isnan(h) && !isnan(t)) {
        Serial.print("    FOUND IT -> ");
        Serial.print(label);
        Serial.print(" (GPIO");
        Serial.print(pin);
        Serial.print(") : Temp=");
        Serial.print(t);
        Serial.print("C Humidity=");
        Serial.print(h);
        Serial.println("%");
        success = true;
        break;
      }
    }
    if (success) {
      Serial.println("=== That's your DATA pin. Scan stopped. ===");
      while (true) delay(1000); // halt here
    } else {
      Serial.print("    no response on ");
      Serial.println(label);
    }
  }
  Serial.println();
  Serial.println("=== Finished full pass, none responded. ===");
  Serial.println("Type anything + Enter to run the whole list again,");
  Serial.println("or stop here if you want to recheck VCC/GND/wire contact instead.");
  waitForEnter();
}
