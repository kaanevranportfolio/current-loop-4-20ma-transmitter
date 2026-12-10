"""Result plot for tx_worstcase (K6)."""

SKILL_VERSION = "3.0.0"
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(pathlib.Path.cwd() / "toolbox" / "common" / "figkit"))
import plotkit  # noqa: E402

CONFIG = dict(
    title="4-20 mA Transmitter: Worst-Case Corners (-25 / +25 / +70 C, +-0.1% + 15 ppm/C)",
    source="SPEC K6 (total error <= +-40 uA); 24 V / 250 Ohm",
    simulator="ltspice 26.0.1",
    xkind="time",
    steps=[1, 2, 3, 4, 5, 6],
    panels=[
        dict(
            ylabel="Loop Current I(R_LOAD) (A)",
            traces=[dict(name="I(R_LOAD)")],
            measures=[
                dict(kind="steady", signal="I(R_LOAD)", window=(0.002, 0.0039), label="I_0V_c1"),
                dict(kind="steady", signal="I(R_LOAD)", window=(0.009, 0.012), label="I_10V_c1"),
            ],
            limits=[
                dict(kind="min", signal="I(R_LOAD)", value=0.00396, unit="A", spec="K06", window=(0.002, 0.0039)),
                dict(kind="max", signal="I(R_LOAD)", value=0.00404, unit="A", spec="K06", window=(0.002, 0.0039)),
                dict(kind="min", signal="I(R_LOAD)", value=0.01996, unit="A", spec="K06", window=(0.009, 0.012)),
                dict(kind="max", signal="I(R_LOAD)", value=0.02004, unit="A", spec="K06", window=(0.009, 0.012)),
            ],
        ),
    ],
    not_plotted={
        "V(v_in_src)": "0 V (0..4 ms) then 10 V (4.1..12 ms) stimulus",
        "V(vref)": "2.500 V reference node",
        "V(v_buf)": "OPA333 buffered input voltage",
    },
)

if __name__ == "__main__":
    sys.exit(plotkit.run(CONFIG))
