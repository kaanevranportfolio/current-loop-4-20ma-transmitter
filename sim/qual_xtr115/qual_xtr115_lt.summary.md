# qual_xtr115 - LTspice run summary

- testbench: qual_xtr115.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 0.73 s; points 1036; t_reached 0.005; t_stop 0.005; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: qual_xtr115_lt.csv: 1036 points, 1036 rows written, 2 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 2 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 0 |
| Gmin stepping succeeded | 2 |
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
| i_out_avg | 1 | vin_val=0 | 0.00401528552175 | 0.00401528552175 | plain |
| i_out_avg | 2 | vin_val=10 | 0.0199252665043 | 0.0199252665043 | plain |
| v_drop_pmos | 1 | vin_val=0 | 0.00210571289063 | 0.00210571289063 | plain |
| v_drop_pmos | 2 | vin_val=10 | 0.0104522705078 | 0.0104522705078 | plain |
| vref_avg | 1 | vin_val=0 | 2.49996006489 | 2.49996006489 | plain |
| vref_avg | 2 | vin_val=10 | 2.49996042252 | 2.49996042252 | plain |

- raw cleanup: deleted qual_xtr115.raw (38260 bytes), qual_xtr115.op.raw (948 bytes) after the CSV and summary were written
