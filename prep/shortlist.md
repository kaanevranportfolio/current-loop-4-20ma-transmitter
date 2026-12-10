# Candidate Shortlist · 4–20 mA Loop-Powered Current Transmitter (M1)

> **Tagging:** Provider stock/price/lifecycle data is `[A]` (queried 2026-12-10 via `find_part.py` on DigiKey + JLCPCB; Nexar hit 10-part plan limit). Datasheet specs are `[R]` from primary PDFs.

## 1. Core 2-Wire Transmitter IC (`XTR115` vs `XTR116`)

Both devices share datasheet `SBOS124C` (rev. Jan 2026, `prep/XTR115/XTR115.pdf`), 8-pin SOIC, `V+` 7.5–36 V (`40 V` abs-max `[R: p.5]`), `I_gain = 100 A/A`, `I_Q ≈ 200 µA`, 5 V `VREG`.

| MPN | Manufacturer | `V_REF` | Stock (DK / JLC) | Unit Price (DK / JLC) | Lifecycle | SPICE Model | Notes |
|---|---|---|---|---|---|---|---|
| **`XTR115UA/2K5`** *(Recommended)* | Texas Instruments | 2.500 V | 10,759 / 40,609 `[A]` | $3.640 / $1.187 `[A]` | Active | Behavioral macro (no official TI PSpice `[R]`) | `R_off = 62.5 kΩ`; ~4× lower JLC cost & 580× higher JLC stock |
| `XTR115U/2K5` | Texas Instruments | 2.500 V | 4,212 / - `[A]` | $4.280 / - `[A]` | Active | Behavioral macro | Higher-grade offset/drift variant |
| `XTR116U/2K5` | Texas Instruments | 4.096 V | 3,271 / 70 `[A]` | $5.820 / $4.176 `[A]` | Active | Behavioral macro | `R_off = 102.4 kΩ`; low JLC stock (70 pcs) |

**Input impedance note (`SPEC §2`):** Direct `0–10 V` into `I_IN` requires `R_in = 62.5 kΩ` (`V05`), which is below the `≥ 100 kΩ [A]` target. In M2, we can either use a `V_REG`-powered micropower op-amp buffer/attenuator or confirm if `62.5 kΩ` direct is acceptable.

---

## 2. External NPN Pass Transistor (`Q1`)

Requirement (`SPEC §4`, `VALUES V10–V11`, `SBOS124C §8.1.1 p.12`): `V_CEO ≥ 60 V`, `P_tot ≥ 0.72 W` worst-case (`36 V × 20 mA` shorted load), SMD package with good thermal dissipation away from `XTR11x`.

| MPN | Manufacturer | Package | `V_CEO` / `I_C` | Stock (DK / JLC) | Unit Price (DK / JLC) | Lifecycle | SPICE Model |
|---|---|---|---|---|---|---|---|
| **`BCP56-16T1G`** *(Recommended)* | onsemi | SOT-223 | 80 V / 1 A | 186,493 (`SBCP56-16T1G`) / 85,291 (`BCP56-16T3G`) `[A]` | $0.680–$0.740 / - `[A]` | Active | Official `.SUBCKT` (onsemi/Nexperia) |
| `BCX56-16` | Diotec | SOT-89 | 80 V / 1 A | 38,637 / - `[A]` | $0.280 / - `[A]` | Active | Standard `.MODEL` |

**Recommendation:** `BCP56-16T1G` (SOT-223 tab gives superior PCB copper heatsinking for `0.72 W` worst-case dissipation).

---

## 3. Low-Drop P-MOSFET Reverse-Polarity Protection (`M1`)

Requirement (`SPEC §4–5`): Blocks `-36 V` continuous (`I_rev ≤ 1 mA`), minimal voltage drop at `20 mA` (`12 V / 220 Ω` corner leaves only `7.60 V`, i.e., `0.10 V` above `7.5 V` IC minimum). Note: Gate requires Zener clamp (`≤ 18 V`) for `36 V` operation.

| MPN | Manufacturer | Package | `V_DS` / `R_DS(on)` | Drop @ 20 mA | Stock (DK / JLC) | Unit Price (DK / JLC) | Lifecycle |
|---|---|---|---|---|---|---|---|
| **`SI2309CDS-T1-GE3`** *(Recommended)* | Vishay Siliconix | SOT-23 | −60 V / ~380 mΩ | ~7.6 mV `[C]` | 154,949 / 48,956 `[A]` | $0.870 / $0.176 `[A]` | Active |
| `DMP6110SVT-7` | Diodes Inc. | TSOT26 | −60 V / ~110 mΩ | ~2.2 mV `[C]` | 26,967 / 623 `[A]` | $1.070 / $0.434 `[A]` | Active |

**Recommendation:** `SI2309CDS-T1-GE3` (48,956 in JLC stock @ $0.176, SOT-23, Vishay SPICE model available, only 7.6 mV drop).

---

## 4. TVS Overvoltage / Surge Protection (`D1`)

Requirement (`SPEC §5`, `SBOS124C §7.3.2 p.10`): Unidirectional TVS after reverse-polarity P-MOSFET; `V_RWM ≥ 36 V` for `+36 V` continuous operation.

| MPN | Manufacturer | Package | `V_RWM` / `P_PPM` | Stock (DK / JLC) | Unit Price (DK / JLC) | Lifecycle |
|---|---|---|---|---|---|---|
| **`SMBJ36A-13-F`** *(Recommended)* | Diodes Inc. | SMB (DO-214AA) | 36 V / 600 W | 119,402 / - `[A]` | $0.620 / - `[A]` | Active |
| `SMAJ36A-13-F` | Diodes Inc. | SMA (DO-214AC) | 36 V / 400 W | 247,788 / - `[A]` | $0.530 / - `[A]` | Active |

**Recommendation:** `SMBJ36A-13-F` (600 W SMB provides higher surge energy margin).
