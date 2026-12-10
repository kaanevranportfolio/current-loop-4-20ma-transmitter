# Simulation Index (`docs/sim/INDEX.md`)

| Testbench | Circuit | Result | Simulator | Key Models | Ticket |
|---|---|---|---|---|---|
| `sim/qual_xtr115.cir` | — | `sim/qual_xtr115/summary.md` | ltspice 26.0.1 | `XTR115_behav.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-002 |
| `sim/tx_transfer_tran.cir` | `docs/sim/tx_transfer_tran/circuit.png` | `docs/sim/tx_transfer_tran/result.png` | ltspice 26.0.1 | `XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-003 |
| `sim/tx_compliance.cir` | — (same topology as `tx_transfer_tran`) | `sim/out/tx_compliance_lt.summary.md` | ltspice 26.0.1 | `XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-003 |
| `sim/tx_supply_sens.cir` | — (same topology as `tx_transfer_tran`) | `sim/out/tx_supply_sens_lt.summary.md` | ltspice 26.0.1 | `XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-003 |
| `sim/tx_worstcase.cir` | `docs/sim/tx_worstcase/circuit.png` | `docs/sim/tx_worstcase/result.png` | ltspice 26.0.1 | `XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-003 |
| `sim/tx_protection.cir` | — (same topology as `tx_transfer_tran`) | `sim/out/tx_protection_lt.summary.md` | ltspice 26.0.1 | `XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-003 |
| `sim/tx_transient.cir` | `docs/sim/tx_transient/circuit.png` | `docs/sim/tx_transient/result.png` | ltspice 26.0.1 | `XTR115_behav_v2.lib`, `OPA333_behav.lib`, `BAV99.lib`, `BCP56_16.lib`, `SI2309CDS.lib`, `SMBJ36A.lib` | T-003 |
