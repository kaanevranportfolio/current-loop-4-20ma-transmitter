# MILESTONES · current-loop-4-20ma-transmitter
Topic: 2-wire loop-powered 4-20 mA current transmitter (0-10 V input)
Rev: 1 · 2026-12-10
Simulator: ltspice required · qspice informative

## M1 · Part selection, datasheet intake and SPICE model qualification
Depends: -
Goal: Collect official TI docs/refs via pcb-recon, select XTR115/XTR116, NPN pass transistor, P-MOSFET and TVS, and qualify SPICE models in LTspice.
Criteria:
- K1.1 | file:prep\shortlist.md | candidate comparison for XTR115/XTR116, NPN, P-MOSFET and TVS
- K1.2 | tickets:- | M1 pcb-recon, datasheet intake and SPICE qualification tickets done
- K1.3 | file:docs\sim\models\*.check.md | check-spice reports and MODELS.md SHA-256 records
- K1.4 | file:docs\check\pinmap_*.pdf | pin map check PDF [V]
- K1.5 | file:sim\qual_*\summary.md | standalone LTspice qualification run [M]
- K1.6 | approval:- | engineer chose parts and approved pin map and qualification
Decision: XTR115 vs XTR116, external NPN, P-MOSFET, TVS selection and pin map approval
Freeze: prep\shortlist.md, docs\sim\models\*, docs\check\pinmap_*.pdf, sim\qual_*\*

## M2 · Loop simulation, K1-K10 verification and worst-case analysis
Depends: M1
Goal: Capture full transmitter in LTspice (primary) and QSPICE (cross-check), pass all K1-K10 criteria, and finalize VALUES.md.
Criteria:
- K2.1 | file:docs\VALUES.md | all design values tagged [C]/[S]/[K]
- K2.2 | tickets:- | M2 simulation and worst-case tickets done
- K2.3 | report:docs\design\verification.md | K1-K10 acceptance criteria report
- K2.4 | file:docs\figures\*.png | annotated transfer, step and corner plots
- K2.5 | approval:- | engineer approved design values and K1-K10 simulation results
Decision: none
Freeze: docs\VALUES.md, docs\design\*, sim\*\summary.md

## M3 · KiCad 2-layer PCB, layout audit and manufacturing outputs
Depends: M2
Goal: KiCad schematic and 2-layer SMD PCB (<= 50 x 30 mm), ERC/DRC clean, kicad_layout_audit zero FAIL, BOM and Gerbers.
Criteria:
- K3.1 | file:hardware\*.kicad_pcb | KiCad schematic and 2-layer SMD PCB (<= 50 x 30 mm)
- K3.2 | tickets:- | M3 schematic, layout, audit and manufacturing tickets done
- K3.3 | report:docs\review\layout_audit.md | ERC/DRC clean and kicad_layout_audit zero FAIL report
- K3.4 | file:hardware\production\* | Gerbers, drill, BOM and position files
- K3.5 | approval:- | engineer approved schematic, layout and production package
Decision: none
Freeze: hardware\*.kicad_sch, hardware\*.kicad_pcb, docs\layout_constraints.*, docs\check\*, docs\review\layout_audit.md, hardware\production\*

## M4 · English portfolio README and GitHub release
Depends: M3
Goal: Complete English portfolio README with verification summary and visual gallery, and publish to GitHub.
Criteria:
- K4.1 | file:README.md | English portfolio README with architecture, K1-K10 results and gallery
- K4.2 | tickets:- | M4 documentation and GitHub release tickets done
- K4.3 | approval:- | engineer approved portfolio package and GitHub release
Decision: none
Freeze: README.md

## Sources
<!-- | URL | accessed | used for | [R] | -->
