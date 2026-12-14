// Combined test: DHT22 + soil moisture sensor + LoRa transmit.
// Prints all three to Serial every ~3 seconds and sends a reading
// packet over LoRa in the node<->gateway format.
//
// Pins: DHT22 DATA -> GPIO4 | Soil AO -> GPIO34
//       LoRa SCK->18 MISO->19 MOSI->23 NSS->5 RST->21 DIO0->17 (TX2)
#include <DHT.h>
#include <SPI.h>
#include <LoRa.h>

#define DHTPIN  4
#define DHTTYPE DHT22
#define SOILPIN 34
#define LORA_SS   5
#define LORA_RST  21
#define LORA_DIO0 17

DHT dht(DHTPIN, DHTTYPE);

const int NODE_ID = 1;
const char* ZONE = "A";
unsigned long seq = 0;

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("hi");
  Serial.println();
  Serial.println("=== NileGuard combined sensor + LoRa test ===");

  dht.begin();

  LoRa.setPins(LORA_SS, LORA_RST, LORA_DIO0);
  if (!LoRa.begin(433E6)) {
    Serial.println("LoRa init FAILED — check wiring (SCK/MISO/MOSI/NSS/RST/DIO0, VCC on 3.3V).");
    while (true) delay(1000);
  }
  Serial.println("LoRa init OK");
}

void loop() {
  float humidity = dht.readHumidity();
  float tempC = dht.readTemperature();
  int soilRaw = analogRead(SOILPIN);

  Serial.println();
  Serial.print("Soil raw: ");
  Serial.print(soilRaw);

  if (isnan(humidity) || isnan(tempC)) {
    Serial.println("   DHT22: FAILED TO READ");
  } else {
    Serial.print("   Temp: ");
    Serial.print(tempC);
    Serial.print(" C   Humidity: ");
    Serial.print(humidity);
    Serial.println(" %");
  }

  // Build and send the packet (node<->gateway reading-packet format)
  seq++;
  String packet = "node_id=" + String(NODE_ID) +
                   ",zone=" + String(ZONE) +
                   ",moisture=" + String(soilRaw) +
                   ",temp=" + String(isnan(tempC) ? -999 : tempC) +
                   ",humidity=" + String(isnan(humidity) ? -999 : humidity) +
                   ",seq=" + String(seq);

  LoRa.beginPacket();
  LoRa.print(packet);
  LoRa.endPacket();

  Serial.print("LoRa sent: ");
  Serial.println(packet);

  delay(3000);
}
