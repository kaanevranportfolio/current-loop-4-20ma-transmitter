# tx_supply_sens - LTspice run summary

- testbench: tx_supply_sens.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 0.74 s; points 3941; t_reached 0.012; t_stop 0.012; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_supply_sens_lt.csv: 3941 points, 3941 rows written, 3 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 3 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 0 |
| Gmin stepping succeeded | 3 |
| Source stepping failed | 0 |
| Source stepping succeeded | 0 |
| level 2 stage | 0 |
| Simulation tolerance relaxed | 0 |
| Singular matrix | 0 |
| Timestep too small | 0 |
| Simulation stopped by user | 0 |
| other WARNING lines (distinct) | 0 |

## Measurements (stepped; joined by step index)

| Name | Step | .step line | Value as printed | Number | Form |
|---|---|---|---|---|---|
| i_0v | 1 | vsup=12 | 0.00400006538257 | 0.00400006538257 | plain |
| i_0v | 2 | vsup=24 | 0.00400006724522 | 0.00400006724522 | plain |
| i_0v | 3 | vsup=36 | 0.0040000686422 | 0.0040000686422 | plain |
| i_10v | 1 | vsup=12 | 0.0200005508959 | 0.0200005508959 | plain |
| i_10v | 2 | vsup=24 | 0.0200005527586 | 0.0200005527586 | plain |
| i_10v | 3 | vsup=36 | 0.0200005546212 | 0.0200005546212 | plain |

- raw cleanup: deleted tx_supply_sens.raw (95440 bytes), tx_supply_sens.op.raw (828 bytes) after the CSV and summary were written
