# tx_worstcase - LTspice run summary

- testbench: tx_worstcase.cir; tool: run_ltspice.py v1; label [C] (tool run, not yet read by the engineer)
- exe: C:\Program Files\ADI\LTspice\LTspice.exe
- spicelib not installed; PyLTSpice not installed; .raw reader: built-in minimal reader (numpy 2.5.5, Python 3.13.18)
- status: finished; elapsed 2.8 s; points 7660; t_reached 0.012; t_stop 0.012; percent 100.0; LTspice return code 0 (informational, KH-042)
- 'Total elapsed time' line in log: yes
- process snapshot (T045): LTspice.exe at start 0, at end 0; watched processes at start: none
- CSV: tx_worstcase_lt.csv: 7660 points, 7660 rows written, 6 step(s)

## Log counts

| Item | Count |
|---|---|
| Direct Newton iteration failed | 6 |
| Direct Newton iteration succeeded | 0 |
| Gmin stepping failed | 2 |
| Gmin stepping succeeded | 4 |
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
| i_0v | 1 | temp=-25° wc=-1 | 0.00399460364133 | 0.00399460364133 | plain |
| i_0v | 2 | temp=25° wc=-1 | 0.00399800017476 | 0.00399800017476 | plain |
| i_0v | 3 | temp=70° wc=-1 | 0.00400482490659 | 0.00400482490659 | plain |
| i_0v | 4 | temp=-25° wc=1 | 0.00400460325181 | 0.00400460325181 | plain |
| i_0v | 5 | temp=25° wc=1 | 0.00400200067088 | 0.00400200067088 | plain |
| i_0v | 6 | temp=70° wc=1 | 0.00401426013559 | 0.00401426013559 | plain |
| i_10v | 1 | temp=-25° wc=-1 | 0.0199673678726 | 0.0199673678726 | plain |
| i_10v | 2 | temp=25° wc=-1 | 0.0199823714793 | 0.0199823714793 | plain |
| i_10v | 3 | temp=70° wc=-1 | 0.019967995584 | 0.019967995584 | plain |
| i_10v | 4 | temp=-25° wc=1 | 0.0200337488204 | 0.0200337488204 | plain |
| i_10v | 5 | temp=25° wc=1 | 0.0200187601149 | 0.0200187601149 | plain |
| i_10v | 6 | temp=70° wc=1 | 0.0200312808156 | 0.0200312808156 | plain |

- raw cleanup: deleted tx_worstcase.raw (184690 bytes), tx_worstcase.op.raw (822 bytes) after the CSV and summary were written
