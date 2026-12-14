// Stage 3 — DHT22 temperature/humidity sensor.
// DATA pin -> GPIO4. VCC -> 3.3V rail, GND -> GND rail.
// Needs libraries (already installed): "DHT sensor library" + "Adafruit Unified Sensor"
#include <DHT.h>

#define DHTPIN 4
#define DHTTYPE DHT22
DHT dht(DHTPIN, DHTTYPE);

void setup() {
  Serial.begin(115200);
  dht.begin();
}

void loop() {
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  if (isnan(h) || isnan(t)) {
    Serial.println("Failed to read DHT22 - check wiring!");
  } else {
    Serial.printf("Temp: %.1f C  Humidity: %.1f %%\n", t, h);
  }
  delay(2000);
}
