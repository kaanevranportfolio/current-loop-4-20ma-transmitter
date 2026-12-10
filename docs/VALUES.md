# VALUES · current design values
The single place for decided values. Tickets, testbenches, the BOM and the schematic refer to an ID here.
A change to a row after its milestone is frozen needs `/ms reopen` first.

| ID | Quantity | Value | Unit | Tag | Source (ticket, document D-number and page, or run) | Milestone |
|----|----------|-------|------|-----|------------------------------------------------------|-----------|
| V01 | `I_gain` (`XTR115`/`XTR116` current gain) | 100 | A/A | [A] | `XTR115`/`XTR116` architecture baseline (pending D01 datasheet) | M1 |
| V02 | `I_in_zero` (input current at `I_out = 4 mA`) | 40 | µA | [C] | `4 mA / 100` from V01 | M1 |
| V03 | `I_in_fs` (input current at `I_out = 20 mA`) | 200 | µA | [C] | `20 mA / 100` from V01 | M1 |
| V04 | `I_in_span` (`V_in = 0..10 V`) | 160 | µA | [C] | `V03 - V02 = 16 mA / 100` | M1 |
| V05 | `R_in_direct` (direct input resistor for 0–10 V → 160 µA) | 62.5 | kΩ | [C] | `10 V / 160 µA` (note: < 100 kΩ spec; check divider/buffer in M1) | M1 |
| V06 | `V_ref_xtr115` (`XTR115` reference voltage) | 2.500 | V | [A] | `XTR115` nominal VREF (pending D01 datasheet) | M1 |
| V07 | `R_off_xtr115` (offset resistor for 40 µA @ 2.500 V) | 62.5 | kΩ | [C] | `2.500 V / 40 µA` | M1 |
| V08 | `V_ref_xtr116` (`XTR116` reference voltage) | 4.096 | V | [A] | `XTR116` nominal VREF (pending D01 datasheet) | M1 |
| V09 | `R_off_xtr116` (offset resistor for 40 µA @ 4.096 V) | 102.4 | kΩ | [C] | `4.096 V / 40 µA` | M1 |
| V10 | `P_pass_nom_36V` (pass transistor power @ 36 V, 250 Ω, 20 mA) | 0.62 | W | [C] | `(36 V - 5 V - 0.2 V) × 20 mA` | M1 |
| V11 | `P_pass_short_36V` (pass transistor power @ 36 V, shorted load, 20 mA) | 0.72 | W | [C] | `36 V × 20 mA` (worst-case thermal sizing) | M1 |
| V12 | `V_comp_12V` (available loop voltage @ 12 V, 220 Ω, 20 mA) | 7.60 | V | [C] | `12 V - (220 Ω × 20 mA)` | M1 |
| V13 | `R_DIV1` (input divider top resistor, 0.1%, 15 ppm/°C) | 105 | kΩ | [C] | T-003 (`R_in = R_DIV1 + R_DIV2 = 205 kΩ ≥ 100 kΩ`) | M2 |
| V14 | `R_DIV2` (input divider bottom resistor, 0.1%, 15 ppm/°C) | 100 | kΩ | [C] | T-003 (`V_div = 4.87805 V` @ `V_in = 10 V`) | M2 |
| V15 | `R_in_eff` (effective input impedance @ `V_in = 10 V`) | 204.90 | kΩ | [S] | `sim/out/tx_transfer_tran_lt.summary.md` (`I_in = 48.804 µA`) | M2 |
| V16 | `R_SPAN` (buffered span resistor, E96 0.1%, 15 ppm/°C) | 30.47 | kΩ | [S] | T-003 (`I_out = 20.0006 mA` @ `V_in = 10 V`) | M2 |
| V17 | `R_GATE` (P-MOSFET gate return resistor to `IRET`) | 470 | kΩ | [C] | T-003 (routed to `IRET` to eliminate `IO` bypass leak) | M2 |
| V18 | `U2` (input buffer op-amp powered from `XTR115` `VREG`) | OPA333 | — | [A] | T-003 (`I_Q = 17 µA`, rail-to-rail clamp for `K7`) | M2 |
| V19 | `D_CLAMP` (input overvoltage clamp diode pair to `IRET`/`VREG`) | BAV99 | — | [A] | T-003 (`I_R < 5 nA` @ 25 °C for `K3` linearity) | M2 |
| V20 | `t_settle` (0→10 V / 10→0 V settling to ±16 µA, `C_cable = 10 nF`) | 2.272 | ms | [S] | `sim/out/tx_transient_lt.csv` (`OS = 0.000%`) | M2 |
