# M2 Summary · Loop simulation, K1-K10 verification and worst-case analysis

## Decisions
- Refined `XTR115_behav_v2.lib` to the physical TI `SBOS124C` `2.475 kOhm` (`IIN`-`IO`) / `25 Ohm` (`IRET`-`IO`) current-divider topology with a `VP`-powered error amplifier.
- Added `VREG`-powered `OPA333` input buffer (`V18`) and `BAV99` clamp (`V19`) with `105 kOhm + 100 kOhm` divider (`V13`-`V15`, `R_in = 204.90 kOhm >= 100 kOhm`) and `R_SPAN = 30.47 kOhm` (`V16`).
- Routed P-MOSFET gate return `R_GATE = 470 kOhm` (`V17`) to `IRET` instead of `IO` to eliminate supply-dependent bypass leakage.
- Verified all `K1-K10` criteria in LTspice 26.0.1 (`docs/design/verification.md`, `RESULT: PASS`) and cross-checked in QSPICE (`canary_rc.cir` PASS; `tx_transfer_tran`, `tx_compliance`, `tx_supply_sens`, `tx_protection`, `tx_transient` match LTspice to 5-6 significant digits).

## Locked Values
- `docs/VALUES.md` M2 parameters `V13`-`V20` (`R_DIV1 = 105 kOhm`, `R_DIV2 = 100 kOhm`, `R_in_eff = 204.90 kOhm`, `R_SPAN = 30.47 kOhm`, `R_GATE = 470 kOhm`, `OPA333`, `BAV99`, `t_settle = 2.272 ms`).

## Open Risks
- `OPA333` (`SOT-23-5`) and `BAV99` (`SOT-23`) added in M2 must be included in M3 KiCad schematic, BOM, `pinmap_M3.pdf`, and 2-layer PCB layout (`T-004`).
- `XTR115_behav_v2.lib`, `OPA333_behav.lib`, and `BAV99.lib` are datasheet-derived behavioral/compact models; bench validation on fabricated PCB recommended post-M3.
