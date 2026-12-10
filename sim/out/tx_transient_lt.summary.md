# tx_transient - LTspice run summary

- testbench: tx_transient.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 18.24 s; points 150195; t_reached 0.05; t_stop 0.05; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_transient_lt.csv: 150195 points, 14993 rows written, 3 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 3 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 3 |
| Gmin stepping succeeded | 0 |
| Source stepping failed | 0 |
| Source stepping succeeded | 3 |
| level 2 stage | 0 |
| Simulation tolerance relaxed | 0 |
| Singular matrix | 0 |
| Timestep too small | 0 |
| Simulation stopped by user | 0 |
| other WARNING lines (distinct) | 0 |

## Measurements (stepped; joined by step index)

| Name | Step | .step line | Value as printed | Number | Form |
|---|---|---|---|---|---|
| i_max_rise | 1 | ccab=1e-12 | 0.0200005527586 | 0.0200005527586 | plain |
| i_max_rise | 2 | ccab=1e-09 | 0.0200005527586 | 0.0200005527586 | plain |
| i_max_rise | 3 | ccab=1e-08 | 0.0200005527586 | 0.0200005527586 | plain |
| i_min_fall | 1 | ccab=1e-12 | 0.00400006724522 | 0.00400006724522 | plain |
| i_min_fall | 2 | ccab=1e-09 | 0.00400006724522 | 0.00400006724522 | plain |
| i_min_fall | 3 | ccab=1e-08 | 0.00400006724522 | 0.00400006724522 | plain |
| i_steady_high | 1 | ccab=1e-12 | 0.0200005527585 | 0.0200005527585 | plain |
| i_steady_high | 2 | ccab=1e-09 | 0.0200005527585 | 0.0200005527585 | plain |
| i_steady_high | 3 | ccab=1e-08 | 0.0200005527585 | 0.0200005527585 | plain |
| i_steady_low | 1 | ccab=1e-12 | 0.00400006724521 | 0.00400006724521 | plain |
| i_steady_low | 2 | ccab=1e-09 | 0.00400006724521 | 0.00400006724521 | plain |
| i_steady_low | 3 | ccab=1e-08 | 0.00400006724521 | 0.00400006724521 | plain |

- raw cleanup: deleted tx_transient.raw (2403892 bytes), tx_transient.op.raw (736 bytes) after the CSV and summary were written
