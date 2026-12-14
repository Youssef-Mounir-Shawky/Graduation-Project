// Stage 1 — ESP32 alone, powered by USB.
// Board: "ESP32 Dev Module"   Upload, then Tools > Serial Monitor @ 115200.
void setup() {
  Serial.begin(115200);
}

void loop() {
  Serial.println("ESP32 alive");
  delay(1000);
}
