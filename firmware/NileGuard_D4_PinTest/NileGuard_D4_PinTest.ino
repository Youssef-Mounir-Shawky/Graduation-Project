// Bare pin test for D4/GPIO4 — proves whether the pin + wire + breadboard
// path works at all, completely separate from the DHT22 sensor.
// Prints 1 normally. Touch the wire to GND and it should print 0.
void setup() {
  Serial.begin(115200);
  pinMode(4, INPUT_PULLUP);
}

void loop() {
  Serial.println(digitalRead(4));
  delay(300);
}
