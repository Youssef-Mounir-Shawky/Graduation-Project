// Stage 5 - relay click test through a BC547 transistor (N2 / N5 drive).
// Wiring: relay VCC -> VIN row (~5V), relay GND -> GND rail,
//         relay IN -> transistor C, transistor E -> GND rail,
//         D22 -> 1k resistor -> transistor B.
// Transistor inverts the logic: HIGH = relay ON, LOW = relay OFF.
// Expect a click every 1 s. Serial Monitor at 115200 shows the state.
#define RELAY_PIN 22

void setup() {
  Serial.begin(115200);
  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);   // start OFF
}

void loop() {
  digitalWrite(RELAY_PIN, HIGH);
  Serial.println("Relay ON  (click, green LED on, COM-NO beeps)");
  delay(1000);
  digitalWrite(RELAY_PIN, LOW);
  Serial.println("Relay OFF (click, green LED off, COM-NO silent)");
  delay(1000);
}
