"""Result plot for tx_transfer_tran (K1, K2, K3, K7)."""

SKILL_VERSION = "3.0.0"
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(pathlib.Path.cwd() / "toolbox" / "common" / "figkit"))
import plotkit  # noqa: E402

CONFIG = dict(
    title="4-20 mA Transmitter: Transfer Staircase (-1 V to +12 V), 24 V / 250 Ohm, 25 C",
    source="SPEC K1, K2, K3, K7; D01 (XTR115), D02 (BCP56-16), D05 (OPA333)",
    simulator="ltspice 26.0.1",
    xkind="time",
    steps=[1],
    panels=[
        dict(
            ylabel="Input / Buffer Voltage (V)",
            traces=[
                dict(name="V(v_in_src)"),
                dict(name="V(v_div)"),
                dict(name="V(v_buf)"),
                dict(name="V(vref)"),
                dict(name="V(vreg)"),
            ],
            measures=[],
            limits=[],
        ),
        dict(
            ylabel="Loop Current (A)",
            traces=[dict(name="I(R_LOAD)")],
            measures=[
                dict(kind="steady", signal="I(R_LOAD)", window=(0.0015, 0.0028), label="I_out(0V)"),
                dict(kind="steady", signal="I(R_LOAD)", window=(0.0195, 0.0208), label="I_out(10V)"),
            ],
            limits=[
                dict(kind="min", signal="I(R_LOAD)", value=0.0038, unit="A", spec="K07"),
                dict(kind="max", signal="I(R_LOAD)", value=0.0205, unit="A", spec="K07"),
            ],
        ),
    ],
    not_plotted={
        "V(v_prot)": "Protected supply node (24 V) verified in compliance testbench",
        "V(v_load)": "Receiver shunt voltage = 250 Ohm * I(R_LOAD)",
        "I(V_IN)": "Input source current (-48.8 uA @ 10 V -> R_in = 204.9 kOhm)",
    },
)

if __name__ == "__main__":
    sys.exit(plotkit.run(CONFIG))
