# tx_compliance - LTspice run summary

- testbench: tx_compliance.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 1.6 s; points 2285; t_reached 0.005; t_stop 0.005; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_compliance_lt.csv: 2285 points, 2285 rows written, 4 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 4 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 3 |
| Gmin stepping succeeded | 1 |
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
| i_out_avg | 1 | case=1 | 0.0200005508959 | 0.0200005508959 | plain |
| i_out_avg | 2 | case=2 | 0.0200005527586 | 0.0200005527586 | plain |
| i_out_avg | 3 | case=3 | 0.0200005508959 | 0.0200005508959 | plain |
| i_out_avg | 4 | case=4 | 0.0200005546212 | 0.0200005546212 | plain |
| v_comp_ic | 1 | case=1 | 7.58220720292 | 7.58220720292 | plain |
| v_comp_ic | 2 | case=2 | 17.9893245697 | 17.9893245697 | plain |
| v_comp_ic | 3 | case=3 | 11.9875230789 | 11.9875230789 | plain |
| v_comp_ic | 4 | case=4 | 30.9893670082 | 30.9893670082 | plain |
| v_ce_q1 | 1 | case=1 | 7.08699560166 | 7.08699560166 | plain |
| v_ce_q1 | 2 | case=2 | 17.4941134453 | 17.4941134453 | plain |
| v_ce_q1 | 3 | case=3 | 11.4923114777 | 11.4923114777 | plain |
| v_ce_q1 | 4 | case=4 | 30.4941558838 | 30.4941558838 | plain |

- raw cleanup: deleted tx_compliance.raw (64876 bytes), tx_compliance.op.raw (872 bytes) after the CSV and summary were written
