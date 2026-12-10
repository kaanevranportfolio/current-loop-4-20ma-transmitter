# Pin Map Check Table · M1 (`docs/check/pinmap_M1.md`)

> Verify each component's datasheet pinout against the SPICE `.SUBCKT` node order before simulation.

| Part | Doc (D<nn>) | Page | Pkg Pin | Datasheet Pin | Model File | .SUBCKT Pos | SPICE Node | Crop | Status |
|---|---|---|---|---|---|---|---|---|---|
| XTR115 | D01 | 4 | 1 | VREF | XTR115_behav.lib | 1 | VREF | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 2 | IIN | XTR115_behav.lib | 2 | IIN | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 3 | IRET | XTR115_behav.lib | 3 | IRET | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 4 | IO | XTR115_behav.lib | 4 | IO | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 5 | E | XTR115_behav.lib | 5 | E | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 6 | B | XTR115_behav.lib | 6 | B | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 7 | V+ | XTR115_behav.lib | 7 | VP | D01_p4_pinout.png | `[R]` |
| XTR115 | D01 | 4 | 8 | VREG | XTR115_behav.lib | 8 | VREG | D01_p4_pinout.png | `[R]` |
| BCP56-16T1G | D02 | 1 | 1 | Base | BCP56_16.lib | 1 | B | D02_p1_pinout.png | `[R]` |
| BCP56-16T1G | D02 | 1 | 2 | Collector | BCP56_16.lib | 2 | C | D02_p1_pinout.png | `[R]` |
| BCP56-16T1G | D02 | 1 | 3 | Emitter | BCP56_16.lib | 3 | E | D02_p1_pinout.png | `[R]` |
| SI2309CDS-T1-GE3 | D03 | 1 | 1 | G | SI2309CDS.lib | 2 | G | D03_p1_pinout.png | `[R]` |
| SI2309CDS-T1-GE3 | D03 | 1 | 2 | S | SI2309CDS.lib | 3 | S | D03_p1_pinout.png | `[R]` |
| SI2309CDS-T1-GE3 | D03 | 1 | 3 | D | SI2309CDS.lib | 1 | D | D03_p1_pinout.png | `[R]` |
| SMBJ36A-13-F | D04 | 1 | 1 | Cathode | SMBJ36A.lib | 1 | K | D04_p1_pinout.png | `[R]` |
| SMBJ36A-13-F | D04 | 1 | 2 | Anode | SMBJ36A.lib | 2 | A | D04_p1_pinout.png | `[R]` |
