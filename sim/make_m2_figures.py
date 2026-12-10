"""Generate annotated M2 portfolio figures (SVG + 150 DPI PNG) in docs/figures/ from LTspice CSVs."""

import csv
from pathlib import Path
import matplotlib
matplotlib.use("SVG")
import matplotlib.pyplot as plt
import numpy as np
import pymupdf

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sim" / "out"
FIGS = ROOT / "docs" / "figures"
FIGS.mkdir(parents=True, exist_ok=True)


def load_csv(name):
    with open(OUT / name, "r", encoding="utf-8") as f:
        f.readline()
        return list(csv.DictReader(f))


def render_png(svg_path):
    doc = pymupdf.open(str(svg_path))
    doc[0].get_pixmap(dpi=150).save(str(svg_path.with_suffix(".png")))


def make_transfer_fig():
    rows = load_csv("tx_transfer_tran_lt.csv")
    pts = [
        (0.0, 0.0015, 0.0028), (2.0, 0.0045, 0.0058), (4.0, 0.0075, 0.0088),
        (5.0, 0.0105, 0.0118), (6.0, 0.0135, 0.0148), (8.0, 0.0165, 0.0178),
        (10.0, 0.0195, 0.0208), (12.0, 0.0225, 0.0238), (-1.0, 0.0275, 0.0288),
    ]
    pts.sort(key=lambda x: x[0])
    vins = np.array([p[0] for p in pts])
    iouts = np.array([np.mean([float(r["I(R_LOAD)"]) for r in rows if p[1] <= float(r["time"]) <= p[2]]) * 1e3 for p in pts])

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.5, 6.2), gridspec_kw={"height_ratios": [1.4, 1]})
    v_lin = np.linspace(0, 10, 100)
    ax1.plot(v_lin, 4.0 + 1.6 * v_lin, "--", color="#666666", lw=1.2, label="Ideal: 4 + 1.6 * V_in")
    ax1.plot(vins, iouts, "o-", color="#0072B2", lw=2, ms=6, label="LTspice [S] (R_in = 204.9 kOhm)")
    ax1.axhline(20.5, color="#C62828", ls=":", lw=1.2, label="K7 Clamp Limits (3.8 - 20.5 mA)")
    ax1.axhline(3.8, color="#C62828", ls=":", lw=1.2)
    ax1.annotate(f"-1 V clamp: {iouts[0]:.3f} mA", xy=(-1, iouts[0]), xytext=(0.2, 5.2),
                 arrowprops=dict(arrowstyle="->", color="#333333"), fontsize=8.5)
    ax1.annotate(f"+12 V clamp: {iouts[-1]:.3f} mA", xy=(12, iouts[-1]), xytext=(8.2, 18.0),
                 arrowprops=dict(arrowstyle="->", color="#333333"), fontsize=8.5)
    ax1.set_ylabel("Loop Current I_out (mA)")
    ax1.set_title("M2 Transfer Curve & Linearity (24 V / 250 Ohm, 25 C, LTspice 26.0.1)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="upper left", fontsize=8)

    in_range = (vins >= 0) & (vins <= 10)
    vr = vins[in_range]
    ir = iouts[in_range]
    err_ua = (ir - (4.0 + 1.6 * vr)) * 1e3
    ax2.bar(vr, err_ua, width=0.6, color="#009E73", alpha=0.85, label="Total Error (uA)")
    ax2.axhline(16, color="#C62828", ls="--", lw=1.1, label="K1/K2 Limit (+-16 uA)")
    ax2.axhline(-16, color="#C62828", ls="--", lw=1.1)
    ax2.axhline(8, color="#A66F00", ls=":", lw=1.1, label="K3 Linearity (+-8 uA)")
    ax2.axhline(-8, color="#A66F00", ls=":", lw=1.1)
    ax2.set_xlabel("Input Voltage V_in (V)")
    ax2.set_ylabel("Error vs Ideal (uA)")
    ax2.set_ylim(-20, 20)
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="upper left", fontsize=8, ncol=2)

    fig.text(0.01, 0.005, "Source: sim/tx_transfer_tran.cir -> sim/out/tx_transfer_tran_lt.csv | 2026-12-10 | [S]", fontsize=7.5, color="#555555")
    plt.tight_layout(rect=[0, 0.02, 1, 1])
    svg = FIGS / "m2-transfer-linearity.svg"
    fig.savefig(svg)
    plt.close(fig)
    render_png(svg)


def make_step_fig():
    rows = load_csv("tx_transient_lt.csv")
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    labels = {"1": "C_cable = 1 pF", "2": "C_cable = 1 nF", "3": "C_cable = 10 nF"}
    colors = {"1": "#0072B2", "2": "#A66F00", "3": "#009E73"}
    styles = {"1": "-", "2": "--", "3": ":"}
    for s in ["1", "2", "3"]:
        sub = [r for r in rows if r["step"] == s]
        t = np.array([float(r["time"]) * 1e3 for r in sub])
        il = np.array([float(r["I(R_LOAD)"]) * 1e3 for r in sub])
        ax.plot(t, il, color=colors[s], ls=styles[s], lw=1.8, label=labels[s])
    ax.axvline(1.0 + 2.27, color="#6A3D9A", ls="--", lw=1.1, label="Settling <= 2.27 ms (K10 limit: 20 ms)")
    ax.axhline(20.32, color="#C62828", ls=":", lw=1.1, label="K10 Overshoot Limit (+-2% = +-320 uA)")
    ax.axhline(3.68, color="#C62828", ls=":", lw=1.1)
    ax.set_xlabel("Time (ms)")
    ax.set_ylabel("Loop Current I_out (mA)")
    ax.set_title("M2 Step Response (0->10 V & 10->0 V, C_cable = 1 pF..10 nF, LTspice 26.0.1)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper right", fontsize=8)
    fig.text(0.01, 0.005, "Source: sim/tx_transient.cir -> sim/out/tx_transient_lt.csv | 2026-12-10 | [S]", fontsize=7.5, color="#555555")
    plt.tight_layout(rect=[0, 0.02, 1, 1])
    svg = FIGS / "m2-step-response.svg"
    fig.savefig(svg)
    plt.close(fig)
    render_png(svg)


def make_corners_fig():
    rows = load_csv("tx_worstcase_lt.csv")
    corners = [
        "-25 C, WC-", "25 C, WC-", "70 C, WC-",
        "-25 C, WC+", "25 C, WC+", "70 C, WC+",
    ]
    e0_list, e10_list = [], []
    for s in ["1", "2", "3", "4", "5", "6"]:
        i0 = np.mean([float(r["I(R_LOAD)"]) for r in rows if r["step"] == s and 0.002 <= float(r["time"]) <= 0.0039])
        i10 = np.mean([float(r["I(R_LOAD)"]) for r in rows if r["step"] == s and 0.009 <= float(r["time"]) <= 0.012])
        e0_list.append((i0 - 0.004) * 1e6)
        e10_list.append((i10 - 0.020) * 1e6)

    x = np.arange(len(corners))
    w = 0.35
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.bar(x - w / 2, e0_list, w, color="#0072B2", label="Zero-Scale Error @ 0 V (uA)")
    ax.bar(x + w / 2, e10_list, w, color="#009E73", label="Full-Scale Error @ 10 V (uA)")
    ax.axhline(40, color="#C62828", ls="--", lw=1.3, label="K6 Worst-Case Limit (+-40 uA)")
    ax.axhline(-40, color="#C62828", ls="--", lw=1.3)
    ax.set_xticks(x)
    ax.set_xticklabels(corners)
    ax.set_ylabel("Total Error (uA)")
    ax.set_ylim(-50, 50)
    ax.set_title("M2 Temperature (-25/+25/+70 C) & Tolerance (+-0.1%, 15 ppm/C) Corners (K6)")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend(loc="upper left", fontsize=8)
    fig.text(0.01, 0.005, "Source: sim/tx_worstcase.cir -> sim/out/tx_worstcase_lt.csv | 2026-12-10 | [S]", fontsize=7.5, color="#555555")
    plt.tight_layout(rect=[0, 0.02, 1, 1])
    svg = FIGS / "m2-corners-worstcase.svg"
    fig.savefig(svg)
    plt.close(fig)
    render_png(svg)


if __name__ == "__main__":
    make_transfer_fig()
    make_step_fig()
    make_corners_fig()
    print("Generated M2 portfolio figures in docs/figures/")
