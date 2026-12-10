# tx_ac_loop - LTspice run summary

- testbench: tx_ac_loop.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 2.84 s; points 843; t_reached 10000000.0; t_stop None; percent None; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_ac_loop_lt.csv: 843 points, 843 rows written, 3 step(s)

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

## .meas declared in the netlist but not found in the log

- f_0db
- pm_deg

- raw cleanup: deleted tx_ac_loop.raw (41230 bytes), tx_ac_loop.op.raw (710 bytes) after the CSV and summary were written
