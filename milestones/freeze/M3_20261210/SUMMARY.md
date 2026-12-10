# M3 Summary · KiCad 2-layer PCB, layout audit and manufacturing outputs

## Decisions
- Designed KiCad 10 schematic (`hardware/current-loop-4-20ma-transmitter.kicad_sch`) and 2-layer FR-4 SMD PCB (`47.0 × 26.5 mm`, `1.53 mm` core `er = 4.5`, `35 µm` Cu) matching `docs/VALUES.md` (`V01`–`V20`), including M2 additions `OPA333` (`U2`, `SOT-23-5`) and `BAV99` (`D3`, `SOT-23`), plus `MMSZ5245B` (`D2`, `D_SOD-123`) and outward-facing 3.5 mm loop/sensor terminal blocks (`J1`, `J2`).
- Implemented solid `B.Cu` `GND` reference plane, `F.Cu` `GND` pour with stitching vias, `J1` → `M1` → `D1` flow-through protection (`LC-03A/B`), `C1` decoupling next to `U1` (`3.03 mm`, `LC-01`), and thermally isolated `Q1` (`BCP56-16T1G`) collector pour with 4 thermal vias (`LC-02`).
- Verified 0 ERC violations (`kicad-cli sch erc`), 0 DRC violations (`kicad-cli pcb drc`), and **8 PASS / 0 FAIL** (`RESULT: PASS`) in `docs/review/layout_audit.md`.
- Generated production package under `hardware/production/` (`gerbers.zip`, Excellon `.drl`, `positions.csv`, `bom.csv`, `schematic.pdf`, and 3D renders).

## Locked Values
- Board outline `47.0 × 26.5 mm` (≤ `50 × 30 mm`), 2-layer FR-4 stackup, and all M1/M2 component values (`docs/VALUES.md` `V01`–`V20`).
- Machine-readable layout constraints in `docs/layout_constraints.json` (`STACKUP-01`, `LC-01`, `LC-02`, `LC-03A/B/C`, `POUR-01`).

## Open Risks
- Behavioral SPICE models (`XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`) and `MMSZ5245B` / Phoenix `1935161` footprints should be verified on first-article prototype bring-up (`TP1`–`TP4`).
- `V_PROT` `1.2 mm` single-sided asymmetric CPW segment noted in `docs/review/layout_audit.md` (DC/low-frequency loop path; optional `xs2d` check if high-frequency surge impedance modeling is desired).
