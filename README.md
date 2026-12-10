# 2-Wire Loop-Powered 4–20 mA Current Transmitter (0–10 V Input)

An industrial 2-wire, loop-powered **4–20 mA current transmitter** that converts a single-ended **0–10 V** sensor voltage into a precision **4–20 mA** loop current (`I_out = 4 mA + 1.6 mA/V × V_in`) across a **12–36 V DC** loop supply.

Designed around the Texas Instruments **XTR115U** (`100:1` current-gain transmitter) with an external **BCP56-16T1G** NPN pass transistor, an **OPA333AIDBVT** rail-to-rail input buffer, and **SI2309CDS** / **SMBJ36A** loop protection, the circuit passes all **10/10** acceptance criteria (**K1–K10**) in both **LTspice 26.0.1** (primary) and **QSPICE** (cross-check) and is implemented on a **47.0 × 26.5 mm** 2-layer FR-4 SMD PCB in KiCad with zero ERC/DRC errors.

---

## 3D PCB Renders

| Isometric View | Top View | Bottom View |
|---|---|---|
| ![Isometric 3D PCB Render](hardware/production/render_iso.png) | ![Top 3D PCB Render](hardware/production/render_top.png) | ![Bottom 3D PCB Render](hardware/production/render_bottom.png) |

---

## Key Specifications & Architecture

| Parameter | Target ([`docs/SPEC.md`](docs/SPEC.md)) | Verified Performance ([`docs/design/verification.md`](docs/design/verification.md)) |
|---|---|---|
| Input Signal | `0–10 V` single-ended, `R_in ≥ 100 kΩ` | `204.90 kΩ` (`48.804 µA` @ `10 V`) |
| Output Range & Transfer | `4–20 mA` (`I_out = 4 mA + 1.6 mA/V × V_in`) | `4.0001 mA` @ `0 V`, `20.0006 mA` @ `10 V` |
| Accuracy (25 °C) | `±0.1%` of span (`±16 µA`) | `+0.07 µA` (`0 V`), `+0.55 µA` (`10 V`) |
| Linearity (0–10 V) | `±0.05%` of span (`±8 µA`) | `0.33 µA` max endpoint deviation |
| Worst-Case Accuracy (−25…+70 °C) | `±0.25%` of span (`±40 µA`) | `−32.63 µA` to `+33.75 µA` (`0.1%`, `15 ppm/°C` resistors) |
| Loop Supply & Compliance | `12–36 V DC`, `V_min ≥ 7.5 V` | `7.582 V` min at `12 V / 220 Ω` corner |
| Step Response (`C_cable = 0…10 nF`) | Settling `≤ 20 ms`, overshoot `≤ 2%` | `2.262–2.272 ms`, `0.000%` overshoot (`PM ≥ 76°`) |
| Protection | `−36 V` reverse, `+36 V` continuous, surge | `I_rev ≈ 0 mA`, `32.874 V` @ `+36 V`, `40.204 V` surge |
| PCB Form Factor | 2-layer FR-4 SMD, `≤ 50 × 30 mm` | `47.0 × 26.5 mm`, 0 ERC, 0 DRC, 8/8 layout audit PASS |

### Signal & Protection Path
- **High-Impedance Input Stage:** `J2` (`0–10 V`) feeds a `105 kΩ / 100 kΩ` (`0.1%`, `15 ppm/°C`) precision divider (`R1`, `R2`), presenting `204.90 kΩ` to the sensor while scaling `0–10 V` to `0–4.878 V` within `OPA333` (`U2`) headroom.
- **Input Clamp & Buffer:** A `BAV99` (`D3`, `I_R < 5 nA` @ 25 °C) clamps out-of-range inputs (`−1 V` to `+12 V`) to `IRET`/`VREG`. `U2` (`OPA333`, `I_Q = 17 µA`, powered from `XTR115` `VREG`) buffers the divided voltage into `R4` (`30.47 kΩ`, `0.1%`, `15 ppm/°C`), while `R3` (`62.5 kΩ`) sets the `40 µA` zero-scale offset from `VREF = 2.500 V`.
- **Current Loop & Pass Element:** `XTR115U` (`U1`, `100:1` gain) drives external NPN pass transistor `Q1` (`BCP56-16T1G`, `SOT-223` with 4 thermal vias) to regulate loop current without overheating the transmitter IC (`0.62 W` nominal / `0.72 W` shorted-load @ `36 V`).
- **Loop Protection:** `J1` (`LOOP_TERM`) enters through `SI2309CDS` (`M1` P-MOSFET reverse-polarity protection with `R5 = 470 kΩ` gate return routed to `IRET` to eliminate `IO` bypass leakage), followed by `SMBJ36A` (`D1`) and `MMSZ5245B` (`D2`).

For complete design equations and tagged parameters, see [`docs/VALUES.md`](docs/VALUES.md) and [`docs/PINMAP.md`](docs/PINMAP.md).

---

## Verification Summary (K1–K10)

All criteria were simulated in **LTspice 26.0.1** (primary) and cross-checked in **QSPICE** using `XTR115_behav_v2.lib` (TI `SBOS124C` `2.475 kΩ / 25 Ω` physical current-divider topology), `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib`, `OPA333_behav.lib`, and `BAV99.lib`.

| # | Criterion ([`docs/SPEC.md`](docs/SPEC.md)) | Testbench | LTspice (`[S]`) | QSPICE Cross-Check (`[S]`) | Limit | Status |
|---|---|---|---|---|---|---|
| **K1** | `V_in = 0 V`, `24 V / 250 Ω`, `25 °C` | `sim/tx_transfer_tran.cir` | `4.0001 mA` (`+0.07 µA`) | `4.00007 mA` (`Δ < 0.1 µA`) | `4.000 mA ± 16 µA` | **PASS** |
| **K2** | `V_in = 10 V`, `24 V / 250 Ω`, `25 °C` | `sim/tx_transfer_tran.cir` | `20.0006 mA` (`+0.55 µA`) | `20.0006 mA` (`Δ < 0.1 µA`) | `20.000 mA ± 16 µA` | **PASS** |
| **K3** | Linearity `0–10 V` | `sim/tx_transfer_tran.cir` | `0.33 µA` max endpoint dev. | `0.33 µA` max endpoint dev. | `≤ ±8 µA` | **PASS** |
| **K4** | Compliance matrix (`V_in = 10 V`) | `sim/tx_compliance.cir` | `20.0006 mA` all 4 pts (`7.582 V` min) | `20.0006 mA` all 4 pts (`7.582 V` min) | `20 mA`, `≥ 7.5 V` | **PASS** |
| **K5** | Supply sensitivity `12–36 V` (`220 Ω`) | `sim/tx_supply_sens.cir` | `0.0001–0.0002 µA/V` | `4.00007 mA` / `20.0006 mA` flat | `≤ 1 µA/V` | **PASS** |
| **K6** | `−25 / +25 / +70 °C`, `±0.1%`, `15 ppm/°C` | `sim/tx_worstcase.cir` | Max err `33.75 µA` (`−32.63..+33.75 µA`) | `3.9946..4.0143 mA` / `19.9674..20.0313 mA` | `≤ ±40 µA` | **PASS** |
| **K7** | Out-of-range `V_in = −1 V` and `+12 V` | `sim/tx_transfer_tran.cir` | `3.9996 mA` / `20.2836 mA` | `3.99965 mA` / `20.2836 mA` | `3.8–20.5 mA` | **PASS** |
| **K8** | Reverse polarity `−36 V` | `sim/tx_protection.cir` | `I_load ≈ −0.000 mA`, `V_prot_ic = −0.104 V` | `−3.57e-10 A`, `−0.133 V` | `\|I_rev\| ≤ 1 mA` | **PASS** |
| **K9** | Overvoltage `+36 V` & `+60 V` surge | `sim/tx_protection.cir` | `+36 V`: `32.874 V`; surge: `40.204 V` | `+36 V`: `32.874 V`; surge: `40.2035 V` | `< 60 V` / `80 V` abs-max | **PASS** |
| **K10** | Step `0→10 V` & `10→0 V`, `C_cable = 0..10 nF` | `sim/tx_transient.cir` | Settling `2.262–2.272 ms`, OS `0.000%` (`PM ≥ 76°`) | `20.0006 mA` / `4.00007 mA`, no overshoot | `≤ 20 ms`, `≤ 2%`, `PM ≥ 45°` | **PASS** |

### Annotated Simulation Plots

| Transfer & Linearity (`K1, K2, K3, K7`) |
|---|
| ![Transfer and Linearity](docs/figures/m2-transfer-linearity.png) |

| Step Response (`K10`) | Temperature & Tolerance Corners (`K6`) |
|---|---|
| ![Step Response](docs/figures/m2-step-response.png) | ![Temperature and Tolerance Corners](docs/figures/m2-corners-worstcase.png) |

---

## PCB Layout & Manufacturing Package

- **Board:** `47.0 × 26.5 mm`, 2-layer FR-4 (`1.53 mm` core, `ε_r = 4.5`, `35 µm` Cu)
- **Grounding & Thermal:** Solid `B.Cu` `GND` reference plane, stitched `F.Cu` `GND` pour, `J1 → M1 → D1` flow-through protection (`LC-03A/B`), `C1` decoupling `3.03 mm` from `U1` (`LC-01`), and thermally isolated `Q1` (`BCP56-16T1G`) collector pour with 4 thermal vias (`LC-02`).
- **Checks:** **0 ERC** violations, **0 DRC** violations, and **8 PASS / 0 FAIL** in [`docs/review/layout_audit.md`](docs/review/layout_audit.md).

### Production Deliverables
- KiCad Schematic & PCB: [`hardware/current-loop-4-20ma-transmitter.kicad_sch`](hardware/current-loop-4-20ma-transmitter.kicad_sch), [`hardware/current-loop-4-20ma-transmitter.kicad_pcb`](hardware/current-loop-4-20ma-transmitter.kicad_pcb)
- Schematic PDF: [`hardware/production/schematic.pdf`](hardware/production/schematic.pdf)
- Fabrication & Assembly: [`hardware/production/gerbers.zip`](hardware/production/gerbers.zip), [`hardware/production/positions.csv`](hardware/production/positions.csv), [`hardware/production/bom.csv`](hardware/production/bom.csv)

---

## Bill of Materials (BOM) Summary

| Ref | Value / Part | Footprint | MPN |
|---|---|---|---|
| `U1` | `XTR115` | `SOIC-8_3.9x4.9mm_P1.27mm` | `XTR115U` |
| `U2` | `OPA333` | `SOT-23-5` | `OPA333AIDBVT` |
| `Q1` | `BCP56-16T1G` | `SOT-223-3_TabPin2` | `BCP56-16T1G` |
| `M1` | `SI2309CDS-T1-GE3` | `SOT-23` | `SI2309CDS-T1-GE3` |
| `D1` | `SMBJ36A-13-F` | `D_SMB` | `SMBJ36A-13-F` |
| `D2` | `MMSZ5245B` | `D_SOD-123` | `MMSZ5245B` |
| `D3` | `BAV99` | `SOT-23` | `BAV99` |
| `C1` | `0.1 µF` | `C_0805_2012Metric` | `C0805C104K1RACTU` |
| `R1` | `105 kΩ` (`0.1%`, `15 ppm/°C`) | `R_0805_2012Metric` | `ERA-6AEB1053V` |
| `R2` | `100 kΩ` (`0.1%`, `15 ppm/°C`) | `R_0805_2012Metric` | `ERA-6AEB1003V` |
| `R3` | `62.5 kΩ` (`0.1%`, `15 ppm/°C`) | `R_0805_2012Metric` | `ERA-6AEB6252V` |
| `R4` | `30.47 kΩ` (`0.1%`, `15 ppm/°C`) | `R_0805_2012Metric` | `ERA-6AEB3042V` |
| `R5` | `470 kΩ` | `R_0805_2012Metric` | `RC0805FR-07470KL` |
| `J1`, `J2` | `LOOP_TERM`, `VIN_TERM` (`3.5 mm`) | `TerminalBlock_Phoenix_PT-1,5-2-3.5-H` | `1935161` |
| `TP1`–`TP4` | `VREF`, `VREG`, `IIN`, `IRET` | `TestPoint_Pad_D1.5mm` | `TP_1.5MM` |

---

## Repository Structure

```text
├── docs/
│   ├── SPEC.md                 # System requirements & K1-K10 acceptance criteria
│   ├── VALUES.md               # Locked design values (V01-V20)
│   ├── PINMAP.md               # Verified IC & connector pin mapping
│   ├── design/verification.md  # Full LTspice & QSPICE K1-K10 test report
│   ├── figures/                # Annotated simulation plots (PNG & SVG)
│   └── review/layout_audit.md  # KiCad ERC/DRC & layout audit report (PASS)
├── hardware/
│   ├── current-loop-4-20ma-transmitter.kicad_sch
│   ├── current-loop-4-20ma-transmitter.kicad_pcb
│   └── production/             # Gerbers, drill, BOM, PnP, PDF schematic, 3D renders
├── sim/                        # LTspice & QSPICE testbenches, SPICE models, figure scripts
└── milestones/                 # Milestone tracking and frozen M1-M3 snapshots
```
