# Automatic Plant Watering PCB - Design Notes

Board: 90 x 65 mm, 2 layers, 1.6 mm FR4, 1 oz copper. 4x M3 mounting holes.

## Net connections

| Net | Connects |
|---|---|
| +5V | J2.5V, J1.VDD, RV1.CW, R1.1, J3.VCC, J4.VCC, C1+ |
| GND | J2.GND, J1.VSS/RW/LED-, RV1.CCW, J3.GND, J4.GND, J5.BAT-, J7.PUMP-, D1.A, C1- |
| +9V | J5.BAT+ -> J6.COM |
| PUMP_SW | J6.NO -> J7.PUMP+, D1.K |
| SENSOR_A0 | J2.A0 - J3.AO |
| RELAY_IN | J2.D7 - J4.IN |
| LCD_RS / E / D4-D7 | J2.D12 / D11 / D5 / D4 / D3 / D2 -> J1 pins 4 / 6 / 11 / 12 / 13 / 14 |
| LCD_VO | RV1 wiper - J1.VO |
| LCD_LED_A | R1.2 - J1.A (via 220R from 5V) |

## Track widths (IPC-2221, external layer, 1 oz, 10 C rise)

| Class | Nets | Design current | Min width needed | Width used | Safe current at that width |
|---|---|---|---|---|---|
| Default | all other signals | 0.02 A | 0.00 mm | **0.25 mm** | 0.9 A |
| Power_5V | +5V | 0.30 A | 0.06 mm | **0.50 mm** | 1.4 A |
| Power_9V | +9V, PUMP_SW | 1.00 A | 0.30 mm | **1.00 mm** | 2.4 A |
| Ground | GND | 1.00 A | 0.30 mm | **0.50 mm** | 1.4 A |

Pump current is assumed to be 1.0 A. Check the pump's label; if it draws more, raise Power_9V and Ground widths in Board Setup > Net Classes.
