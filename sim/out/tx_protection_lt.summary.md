# tx_protection - LTspice run summary

- testbench: tx_protection.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 1.85 s; points 15062; t_reached 0.005; t_stop 0.005; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_protection_lt.csv: 15062 points, 14986 rows written, 3 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 2 |
| Direct Newton iteration succeeded | 1 |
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

## Measurements (stepped; joined by step index)

| Name | Step | .step line | Value as printed | Number | Form |
|---|---|---|---|---|---|
| i_load_max | 1 | pcase=1 | -1.17696241642e-10 | -1.17696241642e-10 | plain |
| i_load_max | 2 | pcase=2 | 0.0120001137257 | 0.0120001137257 | plain |
| i_load_max | 3 | pcase=3 | 0.126795217395 | 0.126795217395 | plain |
| i_load_min | 1 | pcase=1 | -1.17725010296e-10 | -1.17725010296e-10 | plain |
| i_load_min | 2 | pcase=2 | 0.0120001127943 | 0.0120001127943 | plain |
| i_load_min | 3 | pcase=3 | -0.019343951717 | -0.019343951717 | plain |
| v_prot_max | 1 | pcase=1 | -0.104343384875 | -0.104343384875 | plain |
| v_prot_max | 2 | pcase=2 | 32.8736748695 | 32.8736748695 | plain |
| v_prot_max | 3 | pcase=3 | 40.2036075592 | 40.2036075592 | plain |
| v_prot_min | 1 | pcase=1 | -0.104343384883 | -0.104343384883 | plain |
| v_prot_min | 2 | pcase=2 | 32.8736746311 | 32.8736746311 | plain |
| v_prot_min | 3 | pcase=3 | 20.8736691475 | 20.8736691475 | plain |

- raw cleanup: deleted tx_protection.raw (362342 bytes), tx_protection.op.raw (826 bytes) after the CSV and summary were written
