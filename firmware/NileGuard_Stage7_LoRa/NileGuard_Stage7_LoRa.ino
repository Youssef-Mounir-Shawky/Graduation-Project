// Stage 7 — SX1278 LoRa radio (433MHz), transmit test.
// SCK->GPIO18  MISO->GPIO19  MOSI->GPIO23  NSS->GPIO5  RST->GPIO21  DIO0->GPIO17 (TX2)
// VCC -> 3.3V rail ONLY (never 5V). GND -> GND rail.
// Needs library (already installed): "LoRa" by sandeepmistry
#include <SPI.h>
#include <LoRa.h>

#define SS   5
#define RST  21
#define DIO0 17

void setup() {
  Serial.begin(115200);
  LoRa.setPins(SS, RST, DIO0);
  if (!LoRa.begin(433E6)) {
    Serial.println("LoRa init failed. Check wiring.");
    while (true) delay(1000);
  }
  Serial.println("LoRa init OK");
}

void loop() {
  LoRa.beginPacket();
  LoRa.print("node_id=1,moisture=42,seq=");
  LoRa.print(millis());
  LoRa.endPacket();
  Serial.println("Packet sent");
  delay(2000);
}
