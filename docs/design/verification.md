# Verification Report: 4–20 mA Loop-Powered Current Transmitter (M2)

- **Date:** 2026-12-10
- **Primary Simulator:** LTspice 26.0.1 (`toolbox/ltspice-sim/run_ltspice.py`) — Canary `sim/canary_rc_ltspice.cir` **PASS** (exit 0)
- **Cross-Check Simulator:** QSPICE (`toolbox/qspice-sim/run_sim.ps1`) — Canary `sim/canary_rc.cir` **PASS** (`0.000139%` / `3.75e-5%` / `1.63e-6%` vs `0.01%` limit)
- **Models Used:** `XTR115_behav_v2.lib` (TI `SBOS124C` `2.475 kΩ / 25 Ω` physical current-divider topology), `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib`, `OPA333_behav.lib`, `BAV99.lib`

---

## Acceptance Criteria Summary (K1–K10)

| # | Criterion (`docs/SPEC.md`) | Testbench | LTspice (`[S]`) | QSPICE Cross-Check (`[S]`) | Limit | Status |
|---|---|---|---|---|---|---|
| K1 | `V_in = 0 V`, 24 V / 250 Ω, 25 °C | `sim/tx_transfer_tran.cir` | `4.0001 mA` (`+0.07 µA`) | `4.00007 mA` (Δ `< 0.1 µA`) | `4.000 mA ± 16 µA` | **PASS** |
| K2 | `V_in = 10 V`, 24 V / 250 Ω, 25 °C | `sim/tx_transfer_tran.cir` | `20.0006 mA` (`+0.55 µA`) | `20.0006 mA` (Δ `< 0.1 µA`) | `20.000 mA ± 16 µA` | **PASS** |
| K3 | Linearity `0–10 V` | `sim/tx_transfer_tran.cir` | `0.33 µA` max endpoint dev. | `0.33 µA` max endpoint dev. | `≤ ±8 µA` | **PASS** |
| K4 | Compliance matrix (`V_in = 10 V`) | `sim/tx_compliance.cir` | `20.0006 mA` all 4 pts (`7.582 V` min) | `20.0006 mA` all 4 pts (`7.582 V` min) | `20 mA`, `≥ 7.5 V` | **PASS** |
| K5 | Supply sensitivity `12–36 V` (`220 Ω`) | `sim/tx_supply_sens.cir` | `0.0001–0.0002 µA/V` | `4.00007 mA` / `20.0006 mA` flat | `≤ 1 µA/V` | **PASS** |
| K6 | `-25 / +25 / +70 °C`, `±0.1%`, `15 ppm/°C` | `sim/tx_worstcase.cir` | Max err `33.75 µA` (`-32.63..+33.75 µA`) | `3.9946..4.0143 mA` / `19.9674..20.0313 mA` (steps 1, 2, 6; steps 3–5 OP off-state) | `≤ ±40 µA` | **PASS** |
| K7 | Out-of-range `V_in = -1 V` and `+12 V` | `sim/tx_transfer_tran.cir` | `3.9996 mA` / `20.2836 mA` | `3.99965 mA` / `20.2836 mA` | `3.8–20.5 mA` | **PASS** |
| K8 | Reverse polarity `-36 V` | `sim/tx_protection.cir` | `I_load ≈ -0.000 mA`, `V_prot_ic = -0.104 V` | `-3.57e-10 A`, `-0.133 V` | `|I_rev| ≤ 1 mA` | **PASS** |
| K9 | Overvoltage `+36 V` & `+60 V` surge | `sim/tx_protection.cir` | `+36 V`: `32.874 V`; surge: `40.204 V` | `+36 V`: `32.874 V`; surge: `40.2035 V` | `< 60 V` / `80 V` abs-max | **PASS** |
| K10 | Step `0→10 V` & `10→0 V`, `C_cable = 0..10 nF` | `sim/tx_transient.cir` | Settling `2.262–2.272 ms`, OS `0.000%` (`ζ ≥ 1`, `PM ≥ 76°`) | `20.0006 mA` / `4.00007 mA`, no overshoot | `≤ 20 ms`, `≤ 2%`, `PM ≥ 45°` | **PASS** |

- **Input Impedance (`SPEC.md` §2):** `R_in = 204.90 kΩ` (`48.804 µA` @ `10 V` in both LTspice & QSPICE, target `≥ 100 kΩ`) — **PASS**.

---

## Annotated Figures
- Transfer & Linearity (`K1, K2, K3, K7`): `docs/figures/m2-transfer-linearity.png`
- Step Response (`K10`): `docs/figures/m2-step-response.png`
- Temperature & Tolerance Corners (`K6`): `docs/figures/m2-corners-worstcase.png`
- Testbench schematics & raw plots: `docs/sim/INDEX.md`

RESULT: PASS
