"""Result plot for tx_transient (K10)."""

SKILL_VERSION = "3.0.0"
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(pathlib.Path.cwd() / "toolbox" / "common" / "figkit"))
import plotkit  # noqa: E402

CONFIG = dict(
    title="4-20 mA Transmitter: Step Response (0->10 V & 10->0 V), C_cable = 1 pF, 1 nF, 10 nF",
    source="SPEC K10 (settling <= 20 ms, overshoot <= 2%); 24 V / 250 Ohm",
    simulator="ltspice 26.0.1",
    xkind="time",
    steps=[1, 2, 3],
    panels=[
        dict(
            ylabel="Input Voltage V(v_in_src) (V)",
            traces=[dict(name="V(v_in_src)")],
            measures=[],
            limits=[],
        ),
        dict(
            ylabel="Loop Current I(R_LOAD) (A)",
            traces=[dict(name="I(R_LOAD)")],
            measures=[
                dict(kind="steady", signal="I(R_LOAD)", window=(0.020, 0.0249), label="I_high"),
                dict(kind="steady", signal="I(R_LOAD)", window=(0.045, 0.050), label="I_low"),
                dict(kind="overshoot", signal="I(R_LOAD)", window=(0.001, 0.0249), ref_window=(0.020, 0.0249), label="overshoot_rise"),
            ],
            limits=[
                dict(kind="max", signal="I(R_LOAD)", value=0.02032, unit="A", spec="K10"),
                dict(kind="min", signal="I(R_LOAD)", value=0.00368, unit="A", spec="K10"),
            ],
        ),
    ],
    not_plotted={},
)

if __name__ == "__main__":
    sys.exit(plotkit.run(CONFIG))
