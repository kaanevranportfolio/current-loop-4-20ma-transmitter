# M1 Standalone LTspice Qualification Summary (`sim/qual_xtr115/summary.md`)

- **Testbench:** `sim/qual_xtr115.cir`
- **Simulator:** LTspice (`C:\Program Files\ADI\LTspice\LTspice.exe`), run via `toolbox/ltspice-sim/run_ltspice.py`
- **Status:** Finished cleanly (`0.73 s`, `1036` points, `0` warnings, `0` singular matrix / timestep errors) `[M]`
- **Raw data:** `qual_xtr115_lt.summary.md`, `qual_xtr115_lt.csv`

| Step | `VIN_VAL` | `I_out` (`i_out_avg`) | `V_drop` P-MOSFET (`v_drop_pmos`) | `V_REF` (`vref_avg`) |
|---|---|---|---|---|
| 1 | `0 V` | `4.015 mA` | `2.11 mV` | `2.5000 V` |
| 2 | `10 V` | `19.925 mA` | `10.45 mV` | `2.5000 V` |

**Note for M2 (`T-003`):** Behavioral `XTR115_behav.lib` shows ~`+15 µA` / `-75 µA` finite-gain offset due to `R_IIN = 10 Ω` and op-amp gain `1e4`; M2 will refine `XTR115_behav.lib` / input scaling to meet `±16 µA` (`K1`–`K2`) across all corners.
