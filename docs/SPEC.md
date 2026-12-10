# Specification: 4–20 mA Loop-Powered Current Transmitter

| | |
|---|---|
| **Version** | v1.0 |
| **Date** | 2026-12-10 |
| **Status** | Active baseline (migrated from `akim_dongusu_4_20ma` v0.2 to `pipelines_v3`) |
| **Architecture** | Dedicated 2-wire transmitter IC (`XTR115` / `XTR116` + external NPN pass transistor) |

> **Tagging convention:** Values marked `[A]` are assumptions pending datasheet/simulation confirmation; `[C]` are calculated; `[K]` verified in primary source; `[S]` simulated; `[V]` verified by engineer.

---

## 0. Definition of Done

1. **Verified Transfer Curve:** Simulated `I_out = f(V_in)` in LTspice (primary) and QSPICE (cross-check) across 0–10 V input → 4–20 mA loop current, ±0.1% span accuracy (±16 µA) at 25 °C.
2. **Acceptance Report:** All criteria K1–K10 in Section 7 passing with annotated plots.
3. **KiCad Hardware Package:** Complete schematic and 2-layer SMD PCB (≤ 50 × 30 mm), ERC/DRC clean, `kicad_layout_audit.py` zero `FAIL`, BOM with verified MPNs and distributor URLs, Gerbers, and 3D renders.
4. **Portfolio Repository:** English documentation, verification report, and visual gallery published to GitHub.

---

## 1. Purpose & Scope

Transmit an industrial 0–10 V sensor/signal voltage over a 2-wire 4–20 mA current loop to a remote PLC/receiver (modeled as a precision shunt resistor in simulation).

**Out of scope (v1.0):** Receiver circuitry, galvanic isolation, HART modulation, full EMC compliance testing, mass production.

---

## 2. Input Interface

| Parameter | Target |
|---|---|
| Signal type | Single-ended voltage, 0–10 V |
| Input impedance | ≥ 100 kΩ [A] (design note: verify input divider/buffer vs direct `XTR115`/`XTR116` `I_IN` node) |
| Fault tolerance (continuous) | ±30 V without damage [A] |
| Source powering | External, self-powered sensor; loop powers transmitter only |

---

## 3. Output (Loop Current)

| Parameter | Target |
|---|---|
| Output range | 4–20 mA (span = 16 mA) |
| Transfer function | `I_out = 4 mA + 1.6 mA/V × V_in` |
| Accuracy, 25 °C | ±0.1% of span (±16 µA) |
| Accuracy, −25…+70 °C | ±0.25% of span (±40 µA) |
| Linearity | ±0.05% of span (±8 µA) |
| Supply sensitivity | ≤ 1 µA/V |
| Settling time (±0.1% span) | ≤ 20 ms |
| Overshoot | ≤ 2% of span |
| Out-of-range behavior | Clamped within 3.8–20.5 mA (NAMUR NE43 measurement range) [A] |

---

## 4. Loop Supply & Compliance

| Parameter | Target |
|---|---|
| Supply type | 2-wire, loop-powered |
| Supply range | 12–36 V DC (nominal 24 V) |
| Minimum transmitter terminal voltage | ≤ 7.5 V [A] (including reverse-polarity protection drop; `XTR115`/`XTR116` min `V+` is 7.5 V — low-drop P-MOSFET protection recommended) |
| Internal quiescent current | ≤ 3.5 mA (must stay below 4 mA zero-scale floor; `XTR115`/`XTR116` `I_Q` ≈ 200 µA typ) |
| Max load + cable resistance | `R_total,max = (V_supply − V_min) / 20 mA` |
| Receiver model (simulation) | 250 Ω shunt (+ cable resistance); 220 Ω at 12 V corner |
| Cable capacitance (stability) | Up to 10 nF [A] |

**Supply / Load Test Matrix** (must reach 20 mA without saturation):

| Supply | `R_total` | Available Compliance Margin |
|---|---|---|
| 12 V | 220 Ω | `12 V − 4.4 V = 7.6 V` (tight: 0.1 V above 7.5 V IC min) |
| 24 V | 300 Ω | `24 V − 6.0 V = 18.0 V` (250 Ω shunt + 50 Ω cable) |
| 24 V | 600 Ω | `24 V − 12.0 V = 12.0 V` |
| 36 V | 250 Ω | `36 V − 5.0 V = 31.0 V` (max pass-transistor dissipation) |

---

## 5. Protection

| Parameter | Target |
|---|---|
| Reverse polarity | −36 V continuous without damage, reverse current ≤ 1 mA |
| Overvoltage (continuous) | +36 V continuous without damage |
| Surge / transient (TVS) | Clamping voltage below absolute max of IC, pass transistor, and protection FET |
| ESD target | IEC 61000-4-2 ±4 kV contact (design target, outside v1.0 SPICE scope) |
| Isolation | Non-isolated |

---

## 6. Mechanical & PCB

| Parameter | Target |
|---|---|
| Operating temperature | −25…+70 °C |
| PCB | 2-layer FR-4, max 50 × 30 mm |
| Assembly | Single-side SMD preferred |

---

## 7. Acceptance Criteria (LTspice Primary + QSPICE Cross-Check)

| # | Test | Pass Condition |
|---|---|---|
| K1 | `V_in = 0 V`, 24 V / 250 Ω, 25 °C | `I_out = 4 mA ± 16 µA` |
| K2 | `V_in = 10 V`, 24 V / 250 Ω, 25 °C | `I_out = 20 mA ± 16 µA` |
| K3 | `V_in` sweep 0–10 V | Linearity error ≤ ±8 µA |
| K4 | All Section 4 supply/load points, `V_in = 10 V` | Reaches 20 mA, no saturation |
| K5 | Supply sweep 12–36 V, `R_total = 220 Ω` | Current variation ≤ 1 µA/V |
| K6 | −25 / +25 / +70 °C, worst-case tolerances | Total error ≤ ±40 µA |
| K7 | Out-of-range input: `V_in = −1 V` and `+12 V` | `I_out` within 3.8–20.5 mA, no damage |
| K8 | Reverse polarity −36 V | Reverse current ≤ 1 mA, no abs-max violation |
| K9 | Overvoltage +36 V & transient surge | No component exceeds abs-max ratings |
| K10 | Step 0→10 V & 10→0 V, `C_cable = 0…10 nF` | Settling ≤ 20 ms, overshoot ≤ 2%, phase margin ≥ 45° |
