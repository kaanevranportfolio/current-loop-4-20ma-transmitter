# PINMAP · Pin Mapping Table (`docs/PINMAP.md`)

## Pin eşleme

| Part | Doc (D<nn>) | Page | Pkg pin no | Datasheet pin name | Model file | .SUBCKT node position | SPICE node name | Label | Note |
|---|---|---|---|---|---|---|---|---|---|
| XTR115 | D01 | 4 | 1 | VREF | XTR115_behav.lib | 1 | VREF | [R] | 2.500 V ref |
| XTR115 | D01 | 4 | 2 | IIN | XTR115_behav.lib | 2 | IIN | [R] | Current input |
| XTR115 | D01 | 4 | 3 | IRET | XTR115_behav.lib | 3 | IRET | [R] | grp=gnd-r |
| XTR115 | D01 | 4 | 4 | IO | XTR115_behav.lib | 4 | IO | [R] | grp=gnd |
| XTR115 | D01 | 4 | 5 | E | XTR115_behav.lib | 5 | E | [R] | Q1 emitter |
| XTR115 | D01 | 4 | 6 | B | XTR115_behav.lib | 6 | B | [R] | Q1 base |
| XTR115 | D01 | 4 | 7 | V+ | XTR115_behav.lib | 7 | VP | [R] | Loop supply |
| XTR115 | D01 | 4 | 8 | VREG | XTR115_behav.lib | 8 | VREG | [R] | 5 V reg |
| BCP56-16T1G | D02 | 1 | 1 | Base | BCP56_16.lib | 1 | B | [R] | SOT-223 pin 1 |
| BCP56-16T1G | D02 | 1 | 2 | Collector | BCP56_16.lib | 2 | C | [R] | SOT-223 pin 2/4 tab |
| BCP56-16T1G | D02 | 1 | 3 | Emitter | BCP56_16.lib | 3 | E | [R] | SOT-223 pin 3 |
| SI2309CDS-T1-GE3 | D03 | 1 | 1 | G | SI2309CDS.lib | 2 | G | [R] | SOT-23 pin 1 Gate |
| SI2309CDS-T1-GE3 | D03 | 1 | 2 | S | SI2309CDS.lib | 3 | S | [R] | SOT-23 pin 2 Source |
| SI2309CDS-T1-GE3 | D03 | 1 | 3 | D | SI2309CDS.lib | 1 | D | [R] | SOT-23 pin 3 Drain |
| SMBJ36A-13-F | D04 | 1 | 1 | Cathode | SMBJ36A.lib | 1 | K | [R] | Banded cathode |
| SMBJ36A-13-F | D04 | 1 | 2 | Anode | SMBJ36A.lib | 2 | A | [R] | grp=gnd |
| OPA333 | D05 | 3 | 3 | +IN | OPA333_behav.lib | 1 | INP | [A] | SOT-23-5 non-inverting |
| OPA333 | D05 | 3 | 4 | -IN | OPA333_behav.lib | 2 | INN | [A] | SOT-23-5 inverting |
| OPA333 | D05 | 3 | 5 | V+ | OPA333_behav.lib | 3 | VP | [A] | SOT-23-5 supply |
| OPA333 | D05 | 3 | 2 | V- | OPA333_behav.lib | 4 | VN | [A] | grp=gnd-r |
| OPA333 | D05 | 3 | 1 | OUT | OPA333_behav.lib | 5 | OUT | [A] | SOT-23-5 output |
| BAV99 | D06 | 1 | 1 | A1 | BAV99.lib | 1 | A1 | [A] | SOT-23 pin 1 |
| BAV99 | D06 | 1 | 2 | K2 | BAV99.lib | 2 | K2 | [A] | SOT-23 pin 2 |
| BAV99 | D06 | 1 | 3 | K1/A2 | BAV99.lib | 3 | MID | [A] | SOT-23 pin 3 common |
| XTR115 | D01 | 4 | 1 | VREF | XTR115_behav_v2.lib | 1 | VREF | [R] | 2.500 V ref |
| XTR115 | D01 | 4 | 2 | IIN | XTR115_behav_v2.lib | 2 | IIN | [R] | Current input |
| XTR115 | D01 | 4 | 3 | IRET | XTR115_behav_v2.lib | 3 | IRET | [R] | grp=gnd-r |
| XTR115 | D01 | 4 | 4 | IO | XTR115_behav_v2.lib | 4 | IO | [R] | grp=gnd |
| XTR115 | D01 | 4 | 5 | E | XTR115_behav_v2.lib | 5 | E | [R] | Q1 emitter |
| XTR115 | D01 | 4 | 6 | B | XTR115_behav_v2.lib | 6 | B | [R] | Q1 base |
| XTR115 | D01 | 4 | 7 | V+ | XTR115_behav_v2.lib | 7 | VP | [R] | Loop supply |
| XTR115 | D01 | 4 | 8 | VREG | XTR115_behav_v2.lib | 8 | VREG | [R] | 5 V reg |
