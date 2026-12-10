// 3-channel serial scope for Arduino Uno.
// Samples A0, A1, A2 every SAMPLE_US microseconds and sends a 9-byte binary frame:
//   [0xA5] [seq] [A0 lo][A0 hi] [A1 lo][A1 hi] [A2 lo][A2 hi] [xor of bytes 1..7]
// Raw ADC counts (0-1023). The PC app converts them to volts and detects dropped
// frames from the seq counter. SAMPLE_US must match SAMPLE_RATE in scope_gui.py.

const unsigned long SAMPLE_US = 500;   // 2000 samples/s per channel
const long BAUD = 500000;

unsigned long next_us;
uint8_t seq = 0;

void setup() {
  Serial.begin(BAUD);
  // ADC clock 16 MHz / 32 = 500 kHz (default is 125 kHz). ~26 us per conversion.
  ADCSRA = (ADCSRA & 0xF8) | 0x05;
  next_us = micros();
}

void loop() {
  unsigned long now = micros();
  if ((long)(now - next_us) < 0) return;
  next_us += SAMPLE_US;

  uint8_t f[9];
  f[0] = 0xA5;
  f[1] = seq++;
  uint8_t x = f[1];
  for (uint8_t i = 0; i < 3; i++) {
    analogRead(A0 + i);                 // discard: lets the ADC mux settle
    uint16_t v = analogRead(A0 + i);
    f[2 + 2 * i] = v & 0xFF;
    f[3 + 2 * i] = v >> 8;
    x ^= f[2 + 2 * i] ^ f[3 + 2 * i];
  }
  f[8] = x;
  Serial.write(f, 9);
}
