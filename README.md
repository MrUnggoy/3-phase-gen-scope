# 3-Phase Generator Scope

A 3-channel digital oscilloscope for a small hand-cranked 3-phase generator (up to about 12 V AC),
built from an Arduino Uno and a few resistors. The Uno samples three analog inputs and streams
them over USB. A PC app shows the live waveforms, measures them, and records and plays back runs.

![Wiring diagram](scope/wiring_diagram.png)

## Features

- Live 3-trace display, 2000 samples/s per channel
- Static triggered display like a bench scope (Auto / Normal, source A/B/C, rising/falling, draggable level line), plus a scrolling Roll mode
- Auto timebase that keeps about 4 waves on screen at any generator speed
- Per-phase readouts: instantaneous voltage, peak-to-peak, RMS, frequency
- Phase angle of B and C relative to A, and phase sequence (ABC or ACB)
- Record to CSV, open a recording and play it back with a scrub slider
- Themes: CRT Green, CRT Amber, Dark, Light
- Built-in "Demo (simulated)" source so you can try it without hardware

## Parts list

| Part | Qty | Where to buy |
|---|---|---|
| Arduino Uno R3 (with USB-B cable) | 1 | See [Arduino Uno options](#arduino-uno-options) below |
| CrocSee micro 3-phase AC hand generator | 1 | [Amazon](https://www.amazon.com/dp/B0722Z4PX5) |
| 33k ohm resistor (see spec below) | 3 | See [Resistors](#resistors) below |
| 10k ohm resistor (see spec below) | 6 | See [Resistors](#resistors) below |
| Half-size breadboard, 400 tie points, with power rails | 1 | See [Breadboard and jumper wires](#breadboard-and-jumper-wires) below |
| Male-to-male jumper wires | ~11 | See [Breadboard and jumper wires](#breadboard-and-jumper-wires) below |

A multimeter is handy for measuring the Uno's 5V pin to calibrate the "V ref" setting.

### Resistors

**Easiest: a variety pack.** A 1/4 W, 1% metal film assortment kit costs about $10 to $15 and
covers this project plus many future ones. Check that the kit lists both 10k and 33k, because many
popular kits (including the ELEGOO 17-value kit) skip 33k. These two include both:

- [LuminologyPro 1000-piece kit, 25 values](https://www.amazon.com/dp/B0F4P352BB)
- [Avelis 1050-piece kit, 30 values](https://www.amazon.com/dp/B0FNRD8B3X)

**Single values:**

| Value | Amazon (100 pack) | DigiKey | Mouser |
|---|---|---|---|
| 10k | [Chanzon 10k](https://www.amazon.com/dp/B08QRJZ82J) | [Yageo MFR-25FBF52-10K](https://www.digikey.com/en/products/detail/yageo/MFR-25FBF52-10K/13219) | [Yageo MFR-25FBF52-10K](https://www.mouser.com/ProductDetail/YAGEO/MFR-25FBF52-10K) |
| 33k | [Chanzon 33k](https://www.amazon.com/dp/B08QRKQLLH) | [Yageo MFR-25FBF52-33K](https://www.digikey.com/en/products/detail/yageo/MFR-25FBF52-33K/9138137) | [Yageo MFR-25FBF52-33K](https://www.mouser.com/ProductDetail/YAGEO/MFR-25FBF52-33K) |

DigiKey and Mouser sell these one at a time (a few cents each, but shipping is extra).
The Yageo MFR-25 parts are a standard, well-documented 1/4 W 1% metal film resistor.

**Spec:**

| Value | Color bands (5-band, 1%) | Qty | Type |
|---|---|---|---|
| 33k ohm (33,000 ohm) | orange, orange, black, red, brown | 3 | 1/4 W, ±1%, metal film, axial through-hole |
| 10k ohm (10,000 ohm) | brown, black, black, red, brown | 6 | 1/4 W, ±1%, metal film, axial through-hole |

- **±1% metal film** is recommended. The three channels only read the same when their resistors
  match, and 1% parts keep the error to a few percent. Common 5% carbon film parts work, but the
  voltage readings can be off by up to about 10%.
- **1/4 W is plenty.** At 12 V AC, each resistor dissipates well under 0.01 W.
- If you only have a nearby value for the 33k (30k to 39k), it works too. Set `RS` at the top of
  `scope/scope_gui.py` to the value you used.

### Breadboard and jumper wires

You need a half-size (400 tie point) breadboard with power rails on both sides, plus some
male-to-male jumper wires. Pick one of these:

- **All-in-one kit:** [Adafruit half-size breadboard + jumper wire kit](https://www.adafruit.com/product/3314).
  It includes Adafruit's premium breadboard and an assortment of pre-cut, pre-bent jumper wires.
  You still need about 5 longer flexible wires to reach from the Uno to the breadboard
  (A0, A1, A2, 5V and GND). Any male-to-male jumpers, such as the ELEGOO set below, work.
- **Separate parts on Amazon:**
  - [BusBoard BB400 half-size breadboard](https://www.amazon.com/dp/B0040Z1ERO), a well-built
    breadboard with firm contacts and 4 power rails.
  - [ELEGOO 120-piece jumper wire set](https://www.amazon.com/dp/B01EV70C78), which has 40
    male-to-male wires plus male-to-female and female-to-female.

Cheap no-name breadboards often have loose contacts, which make the traces noisy or drop out.
If you see random spikes, reseat the wires or try another board.

### Arduino Uno options

Any board that runs as an "Arduino Uno" in the Arduino IDE works with this project.

**Genuine Arduino Uno R3**

- [Arduino Store (official)](https://store.arduino.cc/products/arduino-uno-rev3)
- [Amazon (sold by Arduino)](https://www.amazon.com/dp/B008GRTSV6)
- [SparkFun](https://www.sparkfun.com/arduino-uno-r3.html)

**Budget clones and compatibles**

- [ELEGOO UNO R3 on Amazon](https://www.amazon.com/dp/B01EWOE0UU): same chips as the
  genuine board (ATmega328P + ATmega16U2), so it behaves the same.
- [Adafruit Metro 328](https://www.adafruit.com/product/50): Arduino-compatible, select
  "Arduino UNO" in the IDE.
- [Generic Uno R3 CH340 clones on Amazon](https://www.amazon.com/s?k=uno+r3+ch340): the cheapest option.

Notes for clones:

- Boards with a CH340 USB chip show up as `/dev/ttyUSB0` on Linux instead of `/dev/ttyACM0`.
  The scope's port list includes both. Windows and older macOS may need the CH340 driver.
- The Adafruit Metro 328 uses a CP2104 USB chip. Windows and macOS may need the SiLabs CP210x driver.
- Clones' 5V rails vary more than the genuine board's. Measure the 5V pin and enter it in
  the "V ref" box for accurate voltage readings.

## Hardware

Per channel (three channels): one 33k and two 10k resistors.

```
5V ──[10k]──┬── A0 (A1, A2)
GND ─[10k]──┤
phase ─[33k]┘
```

The two 10k resistors bias each input to 2.5 V so the AC swing stays inside the Uno's 0-5 V range.
The 33k scales ±17 V peak down to about ±2.2 V at the pin. The generator wires go only to the three
33k resistors. Do not connect them to Uno GND.

### Breadboard layout

![Breadboard wiring diagram](scope/breadboard_diagram.png)

Channel A uses breadboard columns 2 and 6, channel B 11 and 15, channel C 20 and 24.
The yellow jumpers bridge the centre gap. Full-size images:
[schematic](scope/wiring_diagram.png), [breadboard](scope/breadboard_diagram.png).

If you use different resistor values, update `RS` and `RBIAS_PAR` at the top of `scope/scope_gui.py`.

## Setup

Flash the firmware (Arduino CLI shown; the Arduino IDE works too, open `scope/scope.ino`):

```
arduino-cli core install arduino:avr
mkdir -p /tmp/scope && cp scope/scope.ino /tmp/scope/scope.ino
arduino-cli compile --fqbn arduino:avr:uno /tmp/scope
arduino-cli upload -p /dev/ttyACM0 --fqbn arduino:avr:uno /tmp/scope
```

Install and run the PC app:

```
python3 -m venv scope/.venv
scope/.venv/bin/pip install -r requirements.txt
scope/.venv/bin/python scope/scope_gui.py
```

On Linux your user must be in the `dialout` group to open the serial port
(`sudo usermod -aG dialout $USER`, then log out and back in).

`SAMPLE_RATE` and `BAUD` in `scope_gui.py` must match `SAMPLE_US` and `BAUD` in `scope.ino`.

## Using Kiro to program the Arduino

This project was built with [Kiro](https://kiro.dev), an AI agent that can run commands on your
computer. Instead of typing the setup commands above, you can ask Kiro to do them.

1. Install Kiro from [kiro.dev](https://kiro.dev). Kiro IDE is a desktop app, and Kiro CLI runs in
   a terminal.
2. Clone this repo and open its folder in Kiro:
   ```
   git clone https://github.com/MrUnggoy/3-phase-gen-scope.git
   ```
3. Plug the Uno in with USB.
4. Ask Kiro in the chat, in plain language. For example:
   - "Check if my Arduino Uno is connected and which port it's on."
   - "Install arduino-cli and the AVR core, then compile and upload scope/scope.ino to my Uno."
   - "Set up the Python virtual environment from requirements.txt and start the scope GUI."
   - "Read 5 seconds of data from the Uno and tell me if all three channels read about 0 V."
   - "Change the sample rate to 1000 samples per second in both the firmware and the GUI, then re-upload."

You can see each command Kiro runs in the chat. Some steps still need you:

- **Installing system packages** (`sudo apt install ...`) needs your password, so Kiro will give
  you the command to run.
- **Serial port access on Linux:** run `sudo usermod -aG dialout $USER`, then log out and back in.
- **Close the scope GUI before uploading.** The GUI holds the serial port, and the upload fails
  while it's open.

If you change the resistor values, the sample rate or the wiring, tell Kiro what you changed.
It can update both `scope.ino` and `scope_gui.py` so they still match.

## Usage

1. Pick the serial port and click Connect. The Uno resets for about 2 seconds.
2. Optional: measure the Uno 5V pin with a multimeter and enter it in the "V ref" box before connecting.
3. Spin the generator. Use Record / Stop to save a run to `scope/recordings/`.
4. Open recording... plays a saved run back. Back to live returns to the live view.

## Serial protocol

500000 baud, one 9-byte frame per sample:

```
0xA5 | seq | A0 lo | A0 hi | A1 lo | A1 hi | A2 lo | A2 hi | xor(bytes 1..7)
```

Values are raw 10-bit ADC counts. The PC detects dropped frames from `seq` and drops bytes that fail
the checksum.

## Regenerating the diagrams

```
scope/.venv/bin/pip install matplotlib
cd scope && .venv/bin/python make_diagram.py && .venv/bin/python make_breadboard.py
```

## Credits

Built with [Kiro](https://kiro.dev), an agentic AI development environment, which wrote the
firmware, GUI and wiring diagrams.

## License

MIT. See [LICENSE](LICENSE).
