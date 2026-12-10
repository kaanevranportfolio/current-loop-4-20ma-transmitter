# qual_xtr115_zabb - LTspice run summary

- testbench: qual_xtr115_zabb.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 0.94 s; points 1036; t_reached 0.005; t_stop 0.005; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: qual_xtr115_zabb_lt.csv: 1036 points, 1036 rows written, 2 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 2 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 2 |
| Gmin stepping succeeded | 0 |
| Source stepping failed | 0 |
| Source stepping succeeded | 2 |
| level 2 stage | 0 |
| Simulation tolerance relaxed | 0 |
| Singular matrix | 0 |
| Timestep too small | 0 |
| Simulation stopped by user | 0 |
| other WARNING lines (distinct) | 0 |

## .meas declared in the netlist but not found in the log

- i_out_avg
- vref_avg
- vreg_avg
- v_e_iret

- raw cleanup: deleted qual_xtr115_zabb.raw (38270 bytes), qual_xtr115_zabb.op.raw (958 bytes) after the CSV and summary were written
