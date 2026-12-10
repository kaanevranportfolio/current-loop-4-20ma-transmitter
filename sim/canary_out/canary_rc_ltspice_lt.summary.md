# canary_rc_ltspice - LTspice run summary

- testbench: canary_rc_ltspice.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.3, Python 3.13.18)
- status: finished; elapsed 1.53 s; points 100018; t_reached 9.999999999999999e-06; t_stop 9.999999999999999e-06; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: canary_rc_ltspice_lt.csv: 100018 points, 4998 rows written, 1 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 0 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 0 |
| Gmin stepping succeeded | 0 |
| Source stepping failed | 0 |
| Source stepping succeeded | 0 |
| level 2 stage | 0 |
| Simulation tolerance relaxed | 0 |
| Singular matrix | 0 |
| Timestep too small | 0 |
| Simulation stopped by user | 0 |
| other WARNING lines (distinct) | 0 |

## Measurements (un-stepped)

| Name | Expression | Value as printed | Number | Form |
|---|---|---|---|---|
| v_1tau | V(V_RC) | 0.63193655014 | 0.63193655014 | plain |
| v_2tau | V(V_RC) | 0.864597022533 | 0.864597022533 | plain |
| v_5tau | V(V_RC) | 0.993258655071 | 0.993258655071 | plain |
| canary_err_pct_1tau | abs(v_1tau/(1-(tau/tr)*(exp(-(1u-tr)/tau)-exp(-1u/tau)))-1)*100 | 1.20882692745e-06 | 1.20882692745e-06 | plain |
| canary_err_pct_2tau | abs(v_2tau/(1-(tau/tr)*(exp(-(2u-tr)/tau)-exp(-2u/tau)))-1)*100 | 4.65745664258e-07 | 4.65745664258e-07 | plain |
| canary_err_pct_5tau | abs(v_5tau/(1-(tau/tr)*(exp(-(5u-tr)/tau)-exp(-5u/tau)))-1)*100 | 2.80217836712e-06 | 2.80217836712e-06 | plain |

- raw cleanup: deleted canary_rc_ltspice.raw (1200964 bytes), canary_rc_ltspice.op.raw (708 bytes) after the CSV and summary were written
