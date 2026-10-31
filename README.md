# Automatic Plant Watering System

An Arduino Uno based irrigation controller that reads soil moisture, switches a 9 V water pump through a relay, and shows live status on a 16x2 LCD. The repo includes the firmware, the wiring guide for the breadboard prototype, and a custom 2-layer KiCad PCB.

## Features

- **Automatic irrigation**: pump turns on when soil is dry and off when it is wet enough.
- **Hysteresis control**: two thresholds (30% on, 75% off) stop the pump from chattering around a single set point.
- **Interrupt-driven polling**: Timer1 fires an ISR every 2 s that sets a flag; the main loop does the work, so the ISR stays short.
- **LCD feedback**: moisture percentage and pump state on a 16x2 display.
- **Custom PCB**: 90 x 65 mm shield-style board with screw terminals for battery, pump and relay.

## Repository structure

```
automatic-watering-system/
├── firmware/
│   └── watering_system/
│       └── watering_system.ino      Arduino sketch
├── docs/
│   └── Wiring_Guide.pdf             Breadboard wiring guide
├── hardware/
│   ├── DESIGN_NOTES.md              Nets, track widths, design assumptions
│   ├── kicad/                       KiCad 7+ project (schematic, PCB, symbols, 3D model)
│   └── tools/
│       └── make_pcb.py              Script that generated the initial board
├── .gitignore
├── LICENSE
└── README.md
```

## Hardware

| Part | Notes |
|---|---|
| Arduino Uno (ATmega328P) | Main controller |
| Soil moisture sensor (analog) | Capacitive recommended; resistive corrodes |
| 5 V relay module | Switches the pump |
| DC water pump | Design assumes max 1 A (see PCB notes) |
| 16x2 LCD (HD44780) | 4-bit mode |
| 10k potentiometer | LCD contrast |
| 9 V battery | Pump supply |
| Extras on PCB | 220 R (backlight), 100 uF/10 V cap, 1N4007 flyback diode |

## Pinout

| Component | Arduino pin |
|---|---|
| Moisture sensor (AO) | A0 |
| Relay IN | D7 |
| LCD RS | D12 |
| LCD E | D11 |
| LCD D4 / D5 / D6 / D7 | D5 / D4 / D3 / D2 |

Full connection steps are in [`docs/Wiring_Guide.pdf`](docs/Wiring_Guide.pdf).

## How it works

**Moisture mapping.** The raw ADC value is clamped between `WET_VAL` (300) and `DRY_VAL` (800) and mapped to 0-100%. Higher raw value means drier soil, so the mapping is inverted.

**Hysteresis.**
- Pump ON when moisture < `MOISTURE_LOW_THRESHOLD` (30%)
- Pump OFF when moisture > `MOISTURE_HIGH_THRESHOLD` (75%)
- Between the two, the pump keeps its current state.

**Timer ISR.** Timer1 runs in CTC mode with a 1024 prescaler and `OCR1A = 31249`, giving an interrupt every 2 seconds. The ISR only sets `readSensorFlag`; reading, relay control and display updates happen in `loop()`.

## Getting started

1. Clone the repo:
   ```bash
   git clone https://github.com/<your-username>/automatic-watering-system.git
   ```
2. Open `firmware/watering_system/watering_system.ino` in the Arduino IDE (uses the built-in `LiquidCrystal` library).
3. **Calibrate** the sensor: note the readings in air and in water, then update `DRY_VAL` and `WET_VAL`.
4. Wire the circuit using the wiring guide, select *Arduino Uno*, and upload.

If your relay module is active LOW, swap `HIGH` and `LOW` in `updateActuators()` and in the initial `digitalWrite` in `setup()`.

## PCB

The board is a 90 x 65 mm, 2-layer, 1.6 mm FR4, 1 oz copper design with 4 x M3 mounting holes. Open `hardware/kicad/watering_system.kicad_pro` in KiCad 7 or newer.

Track widths follow IPC-2221 (10 C rise):

| Net class | Nets | Width |
|---|---|---|
| Default | signals | 0.25 mm |
| Power_5V | +5V | 0.50 mm |
| Power_9V | +9V, PUMP_SW | 1.00 mm |
| Ground | GND | 0.50 mm |

The pump current is assumed to be 1 A. If your pump draws more, widen the `Power_9V` and `Ground` classes. See [`hardware/DESIGN_NOTES.md`](hardware/DESIGN_NOTES.md) for the full net list.

> Run **Inspect > Design Rules Checker** in KiCad before ordering boards.

## Possible improvements

- Low-power sleep between readings
- Minimum pump run time and maximum run time safety cut-off
- Water-level sensor for the reservoir
- Data logging or Wi-Fi reporting (ESP32 port)

## License

MIT. See [LICENSE](LICENSE) (add your name in the copyright line).
