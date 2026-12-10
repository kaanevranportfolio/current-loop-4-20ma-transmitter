# M1 Summary · Part selection, datasheet intake and SPICE model qualification

## Decisions
- Selected Option A (`T-001`): `XTR115UA/2K5` (SOIC-8), `BCP56-16T1G` (SOT-223 NPN pass transistor), `SI2309CDS-T1-GE3` (SOT-23 P-MOSFET reverse-polarity protection), and `SMBJ36A-13-F` (SMB unidirectional TVS).
- Approved pin map (`docs/check/pinmap_M1.pdf`, 0 missing crops; `docs/sim/models/*.check.md` all matched) and standalone LTspice qualification (`sim/qual_xtr115/summary.md`, converged in 0.73 s).
- Adopted datasheet-derived behavioral/compact SPICE models (`docs/sim/models/MODELS.md`) because TI does not publish an official XTR115 SPICE model.

## Locked Values
- `docs/VALUES.md` baseline parameters `V01`–`V12` (XTR115 100 A/A current gain, 40 uA / 200 uA / 160 uA scaling, `V_ref = 2.500 V`, `R_off = 62.5 kOhm`, thermal/compliance budgets).

## Open Risks
- `XTR115_behav.lib` (`R_IIN = 10 Ohm`, gain `1e4`) shows +15 uA at 0 V and -75 uA at 10 V in `qual_xtr115.cir`; needs refinement in M2 to meet `+-16 uA` (`K1`–`K2`).
- `V05` (`R_in_direct = 62.5 kOhm`) is below the `SPEC.md` `>= 100 kOhm` input impedance target; input divider/buffer architecture to be evaluated in M2 (`T-003`).
