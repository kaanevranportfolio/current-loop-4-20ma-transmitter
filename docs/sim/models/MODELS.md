# SPICE Models (`docs/sim/models/MODELS.md`)

All SPICE models are stored in `docs/sim/models/` and mirrored identically in `sim/models/` for LTspice `.include models/<file>` resolution.

| Model File | Part / Subcircuit | Type | SHA-256 | Source / Basis |
|---|---|---|---|---|
| `XTR115_behav.lib` | `XTR115` (`VREF IIN IRET IO E B VP VREG`) | Behavioral macromodel (TI publishes no official PSpice model) | `0D88828229F10B6F164BCEC704F38C556FE6105234462A74EDCE9251E4418E98` | Derived from `D01_XTR115.pdf` (`SBOS124C`, rev. Jan 2026) |
| `BCP56_16.lib` | `BCP56_16` (`B C E`) | Datasheet-derived `.SUBCKT` / `.MODEL` | `E87940EA4D1D6F9269E696534B08F03E16E3DEF1BD08C2D753E730C710995929` | Derived from `D02_BCP56-16T1G.pdf` (onsemi `BCP56T1/D` Rev. 16) |
| `SI2309CDS.lib` | `SI2309CDS` (`D G S`) | Datasheet-derived `.SUBCKT` / `.MODEL` | `B8D71D12D78FA6BCFEF038D24CE70D396012A1660FCCE861719292AF3E87816D` | Derived from `D03_SI2309CDS-T1-GE3.pdf` (Vishay `68980` Rev. A) |
| `SMBJ36A.lib` | `SMBJ36A` (`K A`) | Datasheet-derived `.SUBCKT` / `.MODEL` | `AB8EFAAD504ACB591FB591258DB6B578229A9354219AE992008D14D6654C90FC` | Derived from `D04_SMBJ36A-13-F.pdf` (Diodes Inc. `DS19002` Rev. 20-2) |
