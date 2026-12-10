# MILESTONES · <project name>
Topic: <e.g. buck converter>
Rev: 1 · <date>
Simulator: ltspice required · qspice informative

<!-- FORMAT (read by toolbox\ms\ms.py; written through the ms skill only)
Header: "Key: value" lines.
Milestone: starts with "## Mn · Title". Fields, all required, in this order:
  Depends: Mx, My | -
  Goal: one line
  Criteria: followed by "- Kn.m | type:value | text" lines
     type = file:<path or glob>     at least one match exists
          | tickets:-               at least one ticket carries "Milestone: Mn" and all of them are DONE
          | approval:-              milestones\APPROVALS.md has a Kn.m line written after the last reopen
          | report:<path or glob>   every match contains a final "RESULT: PASS" line
  Decision: none | one line (a choice only the engineer makes)
  Freeze: comma-separated paths/globs (freeze records their SHA-256)
Closing: every milestone closes with /ms freeze Mn, after its dependencies are frozen.
Reopening Mn reopens everything that depends on it and voids those approvals.
Limits: 4-12 milestones, at most 10 lines each. Put a freeze where a later change gets expensive, not after every step.
-->

## M1 · Requirements
Depends: -
Goal: Input range, outputs, load, ripple, efficiency, temperature, size, cost; every value tagged.
Criteria:
- K1.1 | file:docs\SPEC.md | requirements table
- K1.2 | approval:- | engineer approved the requirements
Decision: none
Freeze: docs\SPEC.md

## M2 · Topology and pre-sizing
Depends: M1
Goal: Topology and first-order sizing, independent of any IC.
Criteria:
- K2.1 | file:docs\design\presizing.md | calculations tagged [C]
- K2.2 | approval:- | engineer approved the topology
Decision: topology
Freeze: docs\design\presizing.md

## M3 · IC selection and model qualification
Depends: M2
Goal: Shortlist with datasheet, model, stock and derating facts; the chosen IC's model runs standalone.
Criteria:
- K3.1 | file:prep\shortlist.md | one row per candidate, chosen part marked
- K3.2 | tickets:- | download, fact and qualification tickets done
- K3.3 | file:docs\sim\models\*.check.md | check-spice report
- K3.4 | file:docs\check\pinmap_*.pdf | pin map check PDF
- K3.5 | file:sim\qual_*\summary.md | LTspice qualification run [M]
- K3.6 | approval:- | engineer chose the IC and approved pin map and qualification
Decision: IC selection
Freeze: prep\shortlist.md, docs\sim\models\*, docs\check\pinmap_*.pdf, sim\qual_*\*

## M4 · Design: values, simulation, worst case
Depends: M3
Goal: Final component values, verified in simulation and across tolerance and temperature. One loop, one freeze.
Criteria:
- K4.1 | file:docs\VALUES.md | every design value with tag and source
- K4.2 | tickets:- | design, simulation and worst-case tickets done
- K4.3 | report:docs\design\verification.md | every requirement in SPEC.md checked against results
- K4.4 | approval:- | engineer approved values and results
Decision: none
Freeze: docs\VALUES.md, docs\design\*, sim\*\summary.md

## M5 · Schematic and ERC
Depends: M4
Goal: KiCad schematic that matches VALUES.md and the pin map; ERC clean.
Criteria:
- K5.1 | file:kicad\*.kicad_sch | schematic
- K5.2 | report:docs\check\erc.md | ERC report
- K5.3 | approval:- | engineer reviewed the schematic
Decision: none
Freeze: kicad\*.kicad_sch, docs\check\erc.md

## M6 · Layout and DRC
Depends: M5
Goal: Placement and routing that meet the layout constraints; DRC clean.
Criteria:
- K6.1 | file:docs\design\layout_constraints.md | constraints with sources
- K6.2 | file:kicad\*.kicad_pcb | board
- K6.3 | report:docs\check\drc.md | DRC report
- K6.4 | approval:- | engineer reviewed the layout
Decision: none
Freeze: kicad\*.kicad_pcb, docs\design\layout_constraints.md, docs\check\drc.md

## M7 · Production outputs and bring-up plan
Depends: M6
Goal: Gerbers, drill, BOM, position files and a bring-up and measurement plan.
Criteria:
- K7.1 | file:production\gerber\* | fabrication files
- K7.2 | file:production\bom.csv | BOM with MPNs
- K7.3 | file:docs\bringup.md | bring-up and measurement plan
- K7.4 | approval:- | engineer released the package
Decision: none
Freeze: production\*, docs\bringup.md

## Sources
<!-- | URL | accessed | used for | [R] | -->
