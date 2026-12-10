# 3-Phase Generator Scope

A 3-channel digital oscilloscope for a small hand-cranked 3-phase generator (up to about 12 V AC),
built from an Arduino Uno and a few resistors. The Uno samples three analog inputs and streams
them over USB. A PC app shows the live waveforms, measures them, and records and plays back runs.

![Wiring diagram](scope/wiring_diagram.png)

## Features

- Live 3-trace display, 2000 samples/s per channel
- Trigger (Auto / Normal, source A/B/C, rising/falling, draggable level line)
- Per-phase readouts: instantaneous voltage, peak-to-peak, RMS, frequency
- Phase angle of B and C relative to A, and phase sequence (ABC or ACB)
- Record to CSV, open a recording and play it back with a scrub slider
- Themes: CRT Green, CRT Amber, Dark, Light
- Built-in "Demo (simulated)" source so you can try it without hardware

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

- Schematic: [scope/wiring_diagram.png](scope/wiring_diagram.png)
- Half-size breadboard layout: [scope/breadboard_diagram.png](scope/breadboard_diagram.png)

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

## License

MIT. See [LICENSE](LICENSE).
