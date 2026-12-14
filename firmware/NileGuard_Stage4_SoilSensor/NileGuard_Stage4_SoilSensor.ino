// Stage 4 - soil moisture sensor (4-pin resistive module: dry ~0 raw, wet ~4095 raw).
// AOUT -> GPIO34. VCC -> 3.3V rail, GND -> GND rail.
void setup() {
  Serial.begin(115200);
}

void loop() {
  int raw = analogRead(34);
  Serial.println(raw);
  delay(1000);
}
