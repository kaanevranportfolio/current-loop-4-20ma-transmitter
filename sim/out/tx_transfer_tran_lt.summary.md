# tx_transfer_tran - LTspice run summary

- testbench: tx_transfer_tran.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 4.95 s; points 3103; t_reached 0.029; t_stop 0.029; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_transfer_tran_lt.csv: 3103 points, 3103 rows written, 1 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 1 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 1 |
| Gmin stepping succeeded | 0 |
| Source stepping failed | 0 |
| Source stepping succeeded | 1 |
| level 2 stage | 0 |
| Simulation tolerance relaxed | 0 |
| Singular matrix | 0 |
| Timestep too small | 0 |
| Simulation stopped by user | 0 |
| other WARNING lines (distinct) | 0 |

## Measurements (un-stepped)

| Name | Expression | Value as printed | Number | Form |
|---|---|---|---|---|
| i_0v | AVG(I(R_LOAD) ) | 0.00400006724522 | 0.00400006724522 | plain |
| i_2v | AVG(I(R_LOAD) ) | 0.00719983177259 | 0.00719983177259 | plain |
| i_4v | AVG(I(R_LOAD) ) | 0.0104000177234 | 0.0104000177234 | plain |
| i_5v | AVG(I(R_LOAD) ) | 0.012000111863 | 0.012000111863 | plain |
| i_6v | AVG(I(R_LOAD) ) | 0.0136002050713 | 0.0136002050713 | plain |
| i_8v | AVG(I(R_LOAD) ) | 0.0168003942817 | 0.0168003942817 | plain |
| i_10v | AVG(I(R_LOAD) ) | 0.0200005527586 | 0.0200005527586 | plain |
| i_12v | AVG(I(R_LOAD) ) | 0.020283613354 | 0.020283613354 | plain |
| i_m1v | AVG(I(R_LOAD) ) | 0.00399964652024 | 0.00399964652024 | plain |
| i_in_10v | AVG(I(V_IN) ) | -4.8804358812e-05 | -4.8804358812e-05 | plain |

- raw cleanup: deleted tx_transfer_tran.raw (137590 bytes), tx_transfer_tran.op.raw (1048 bytes) after the CSV and summary were written
