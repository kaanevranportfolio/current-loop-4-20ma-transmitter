# FACTS (test fixture for the IC block, T049; not a real module file)
Real parts: pin names/numbers copied read-only from 01_secim\FACTS.md (side empty = automatic). LT6656: pins as printed in
FACTS (D03 p.10 Pin Functions), position = package pin, no SPICE model. FIX7 / FIX8: synthetic test parts with an explicit side.

## Pin eşleme

| Part | Doc (D<nn>) | Page | Pkg pin no | Datasheet pin name | Model file | .SUBCKT node position | SPICE node name | Label | Note | side |
|---|---|---|---|---|---|---|---|---|---|---|
| TLV333IDBVR | D01 | 3 | 1 | OUT | - | 5 | OUT | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| TLV333IDBVR | D01 | 3 | 2 | V– | - | 4 | VEE | [A] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| TLV333IDBVR | D01 | 3 | 3 | +IN | - | 1 | IN+ | [A] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| TLV333IDBVR | D01 | 3 | 4 | –IN | - | 2 | IN- | [A] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| TLV333IDBVR | D01 | 3 | 5 | V+ | - | 3 | VCC | [A] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| MAX6070AAUT12+T | D02 | 19 | 1 | FILTER | - | 3 | FLTR | [A] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| MAX6070AAUT12+T | D02 | 19 | 2 | GND | - | 1 | GND | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| MAX6070AAUT12+T | D02 | 19 | 3 | EN | - | 2 | EN | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| MAX6070AAUT12+T | D02 | 19 | 4 | IN | - | 6 | IN | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| MAX6070AAUT12+T | D02 | 19 | 5 | OUTS | - | 5 | OUTS | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| MAX6070AAUT12+T | D02 | 19 | 6 | OUTF | - | 4 | OUTF | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| OPA187IDBVR | ? | ? | ? | ? | - | 1 | IN+ | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| OPA187IDBVR | ? | ? | ? | ? | - | 2 | IN- | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| OPA187IDBVR | ? | ? | ? | ? | - | 3 | VCC | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| OPA187IDBVR | ? | ? | ? | ? | - | 4 | VEE | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| OPA187IDBVR | ? | ? | ? | ? | - | 5 | OUT | [R] | copy of 01_secim FACTS pin names/numbers (test fixture) |  |
| LT6656AIS6-1.25#TRMPBF | D03 | 10 | 1 | GND* | - | 1 | ? | [A] | synthetic test part, not a real part |  |
| LT6656AIS6-1.25#TRMPBF | D03 | 10 | 2 | GND | - | 2 | ? | [A] | synthetic test part, not a real part |  |
| LT6656AIS6-1.25#TRMPBF | D03 | 10 | 3 | NC | - | 3 | ? | [A] | synthetic test part, not a real part |  |
| LT6656AIS6-1.25#TRMPBF | D03 | 10 | 4 | VIN | - | 4 | ? | [A] | synthetic test part, not a real part |  |
| LT6656AIS6-1.25#TRMPBF | D03 | 10 | 5 | NC | - | 5 | ? | [A] | synthetic test part, not a real part |  |
| LT6656AIS6-1.25#TRMPBF | D03 | 10 | 6 | VOUT | - | 6 | ? | [A] | synthetic test part, not a real part |  |
| FIX7 | ? | ? | 1 | A1 | - | 1 | A1 | [A] | synthetic test part, not a real part | left |
| FIX7 | ? | ? | 2 | A2 | - | 2 | A2 | [A] | synthetic test part, not a real part | left |
| FIX7 | ? | ? | 3 | B1 | - | 3 | B1 | [A] | synthetic test part, not a real part | right |
| FIX7 | ? | ? | 4 | T1 | - | 4 | T1 | [A] | synthetic test part, not a real part | top |
| FIX7 | ? | ? | 5 | T2 | - | 5 | T2 | [A] | synthetic test part, not a real part | top |
| FIX7 | ? | ? | 6 | U1 | - | 6 | U1 | [A] | synthetic test part, not a real part | bottom |
| FIX7 | ? | ? | 7 | X1 | - | 7 | X1 | [A] | synthetic test part, not a real part |  |
| FIX8 | ? | ? | 1 | L1 | - | 1 | L1 | [A] | synthetic test part, not a real part | left |
| FIX8 | ? | ? | 2 | L2 | - | 2 | L2 | [A] | synthetic test part, not a real part | left |
| FIX8 | ? | ? | 3 | L3 | - | 3 | L3 | [A] | synthetic test part, not a real part | left |
| FIX8 | ? | ? | 4 | R1 | - | 4 | R1 | [A] | synthetic test part, not a real part | right |
| FIX8 | ? | ? | 5 | R2 | - | 5 | R2 | [A] | synthetic test part, not a real part | right |
| FIX8 | ? | ? | 6 | T1 | - | 6 | T1 | [A] | synthetic test part, not a real part | top |
| FIX8 | ? | ? | 7 | B1 | - | 7 | B1 | [A] | synthetic test part, not a real part | bottom |
| FIX8 | ? | ? | 8 | B2 | - | 8 | B2 | [A] | synthetic test part, not a real part | bottom |
