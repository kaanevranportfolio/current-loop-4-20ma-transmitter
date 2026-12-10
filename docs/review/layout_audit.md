# Yerleşim Denetim Raporu · `current-loop-4-20ma-transmitter.kicad_pcb`

Özet: **8 PASS**, **0 FAIL** (toplam 8 kontrol).

| Kural ID | Kaynak | Hedef Limit | KiCad Ölçümü | Koordinat | Crop | PASS/FAIL |
|----------|--------|-------------|--------------|-----------|------|-----------|
| STACKUP-01 | SPEC.md §6 | stackup + h + er tanimli | stackup=YES, h=YES, er=YES | board setup | - | PASS |
| LC-01 | SBOS124C §10.1 p.15 | <= 4.00 mm (ayni katman) | 3.03 mm | (125.75,104.50)->(125.86,107.53) | - | PASS |
| LC-02 | SBOS124C §8.1.1 p.12 | >= 4 via | 4 via | (141.00,103.35) | - | PASS |
| LC-03A | SBOS124C §7.3.2 p.10 | <= 8.00 mm (ayni katman) | 6.25 mm | (105.50,107.00)->(111.56,105.50) | - | PASS |
| LC-03B | SBOS124C §7.3.2 p.10; TI SLVA680A s.4 | <= 8.00 mm (ayni katman) | 3.41 mm | (113.44,104.55)->(116.85,104.50) | - | PASS |
| LC-03C | SPEC.md §4 | w>=0.4 | w=0.400..0.500, L=48.10 mm, vias=4 | (114.60,110.50) | - | PASS |
| POUR-01 | gnd-pour-and-return-path.md | ref_kesik <= 0.00 mm | 2-yan=43.8, 1-yan=1.2, yok=3.2, ref_kesik=0.0 mm | - | - | PASS |
| POUR-01-FLOAT | [S: T-019/T-021] | 0 yuzer GND adacigi | 0 yuzer adacik | - | - | PASS |

## xs2d / openEMS Doğrulaması Gerektiren Kesitler
- V_PROT: 1.2 mm tek yanli asimetrik CPW kesiti saptandi (xs2d ile Z0 dogrula)

RESULT: PASS
