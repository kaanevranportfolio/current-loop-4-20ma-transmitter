# Layout Constraints (`docs/layout_constraints.md`)

Measurable PCB placement and routing constraints extracted from official vendor sources (`[R]` / `[K]` / `[V]` / `[G]`).
Synchronized with `docs/layout_constraints.json` and audited after routing via `toolbox/pcb-design/kicad_layout_audit.py`.

| Rule ID | Category | Target / Net / Component | Limit / Constraint | Source | Evidence | Status |
|---|---|---|---|---|---|---|
| LC-01 | Decoupling | `C_BYP` (0.1 µF ceramic) on `V+` (pin 7) to `IO` (pin 4) | Low-ESR 0.1 µF placed as close as possible to `XTR11x` pins 7–4 | `SBOS124C §10.1 p.15` | `[R]` | `[R]` |
| LC-02 | Thermal Isolation | External NPN pass transistor `Q1` vs `XTR11x` (`U1`) | Locate `Q1` away from `XTR11x` and sensitive analog input resistors; provide copper pour to conduct heat away from `U1` | `SBOS124C §8.1.1 p.12` | `[R]` | `[R]` |
| LC-03 | Protection Order | Reverse-polarity FET `M1` & TVS `D1` on `V_LOOP+` | Place `M1` in series with `V_LOOP+` before unidirectional TVS `D1` so reverse polarity does not forward-bias `D1` | `SBOS124C §7.3.2 p.10` | `[R]` | `[R]` |
| LC-04 | Board Outline | 2-layer FR-4 SMD PCB | Max dimensions `<= 50 x 30 mm`, single-side SMD preferred | `SPEC.md §6` | `[K]` | `[K]` |
