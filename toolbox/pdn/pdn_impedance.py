"""PDN impedance & decoupling network analyzer (`toolbox/pdn/pdn_impedance.py`).

Combines FastHenry2 frequency-dependent loop R(f), L(f) CSV with decoupling
capacitor RLC branches and optional plane capacitance (C_plane) to compute
Z_PDN(f), detect anti-resonance peaks, check Z_target compliance, and export
Touchstone .s1p, JSON summary, and log-log |Z_PDN(f)| plot.
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


DEFAULT_SENSOR_NODE_CAPS: list[dict[str, Any]] = [
    {
        "name": "C2_C3_bulk_22uF",
        "C_F": 22e-6,
        "ESR_ohm": 0.015,
        "ESL_H": 0.8e-9,
        "L_mount_H": 0.4e-9,
        "qty": 2,
        "note": "[A] 0805/1206 MLCC 22uF tipik ESR/ESL + montaj enduktansi",
    },
    {
        "name": "C6_decouple_100nF",
        "C_F": 100e-9,
        "ESR_ohm": 0.030,
        "ESL_H": 0.45e-9,
        "L_mount_H": 0.35e-9,
        "qty": 1,
        "note": "[A] 0402/0603 MLCC 100nF tipik ESR/ESL + montaj enduktansi",
    },
]


def load_rl_csv(csv_path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load frequency, R, L columns from a FastHenry sweep CSV."""
    freqs: list[float] = []
    rs: list[float] = []
    ls: list[float] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"Empty CSV header in {csv_path}")
        cols = {c.strip().lower(): c for c in reader.fieldnames}
        f_col = cols.get("f_hz") or cols.get("freq_hz") or cols.get("f")
        r_col = cols.get("r_ohm") or cols.get("r")
        l_col = cols.get("l_h") or cols.get("l")
        if not (f_col and r_col and l_col):
            raise ValueError(
                f"Missing required columns (f_Hz, R_ohm, L_H) in {csv_path}; found {reader.fieldnames}"
            )
        for row in reader:
            freqs.append(float(row[f_col]))
            rs.append(float(row[r_col]))
            ls.append(float(row[l_col]))
    order = np.argsort(freqs)
    return np.asarray(freqs)[order], np.asarray(rs)[order], np.asarray(ls)[order]


def interpolate_rl(
    f_grid: np.ndarray, f_src: np.ndarray, r_src: np.ndarray, l_src: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Interpolate R(f) and L(f) on log10(f) grid with high-f skin-effect R extrapolation."""
    log_grid = np.log10(f_grid)
    log_src = np.log10(f_src)
    r_interp = np.interp(log_grid, log_src, r_src)
    l_interp = np.interp(log_grid, log_src, l_src)

    # Above max measured frequency, scale R with sqrt(f) (skin effect) while keeping L clamped
    high_mask = f_grid > f_src[-1]
    if np.any(high_mask):
        r_interp[high_mask] = r_src[-1] * np.sqrt(f_grid[high_mask] / f_src[-1])
    return r_interp, l_interp


def compute_pdn_impedance(
    f_grid: np.ndarray,
    r_loop: np.ndarray,
    l_loop: np.ndarray,
    caps: list[dict[str, Any]],
    c_plane_f: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, list[tuple[str, np.ndarray]]]:
    """Compute bare loop impedance Z_loop(f) and decoupled Z_PDN(f)."""
    w = 2.0 * np.pi * f_grid
    z_loop = r_loop + 1j * w * l_loop
    y_total = 1.0 / z_loop

    cap_curves: list[tuple[str, np.ndarray]] = []
    for cap in caps:
        qty = int(cap.get("qty", 1))
        c_val = float(cap["C_F"])
        esr = float(cap["ESR_ohm"])
        esl = float(cap["ESL_H"]) + float(cap.get("L_mount_H", 0.0))
        z_single = esr + 1j * w * esl + 1.0 / (1j * w * c_val)
        y_total = y_total + qty / z_single
        cap_curves.append((f"{cap['name']} (x{qty})", np.abs(z_single / qty)))

    if c_plane_f > 0.0:
        y_total = y_total + 1j * w * c_plane_f

    z_pdn = 1.0 / y_total
    return z_loop, z_pdn, cap_curves


def find_antiresonances(f_grid: np.ndarray, z_mag: np.ndarray) -> list[dict[str, float]]:
    """Find local maxima (anti-resonance peaks) in |Z_PDN(f)|."""
    peaks: list[dict[str, float]] = []
    for i in range(1, len(z_mag) - 1):
        if z_mag[i] > z_mag[i - 1] and z_mag[i] > z_mag[i + 1]:
            peaks.append({"f_Hz": float(f_grid[i]), "Z_mag_ohm": float(z_mag[i])})
    return peaks


def find_target_violations(
    f_grid: np.ndarray, z_mag: np.ndarray, z_target: float
) -> list[dict[str, float]]:
    """Return contiguous frequency bands where |Z_PDN(f)| > Z_target."""
    above = z_mag > z_target
    bands: list[dict[str, float]] = []
    start_idx: int | None = None
    for i, flag in enumerate(above):
        if flag and start_idx is None:
            start_idx = i
        elif not flag and start_idx is not None:
            seg = z_mag[start_idx:i]
            bands.append(
                {
                    "f_start_Hz": float(f_grid[start_idx]),
                    "f_end_Hz": float(f_grid[i - 1]),
                    "Z_peak_ohm": float(np.max(seg)),
                }
            )
            start_idx = None
    if start_idx is not None:
        seg = z_mag[start_idx:]
        bands.append(
            {
                "f_start_Hz": float(f_grid[start_idx]),
                "f_end_Hz": float(f_grid[-1]),
                "Z_peak_ohm": float(np.max(seg)),
            }
        )
    return bands


def write_s1p(out_path: Path, f_grid: np.ndarray, z_pdn: np.ndarray, z0: float = 50.0) -> float:
    """Write 1-port Touchstone .s1p (RI format, Hz) and return max |S11|."""
    s11 = (z_pdn - z0) / (z_pdn + z0)
    max_s11 = float(np.max(np.abs(s11)))
    with out_path.open("w", encoding="utf-8") as fh:
        fh.write("! Generated by toolbox/pdn/pdn_impedance.py\n")
        fh.write(f"# HZ S RI R {z0:.1f}\n")
        for f_val, s_val in zip(f_grid, s11):
            fh.write(f"{f_val:.6e} {s_val.real:.8e} {s_val.imag:.8e}\n")
    return max_s11


def plot_pdn(
    out_path: Path,
    f_grid: np.ndarray,
    z_loop: np.ndarray,
    z_pdn: np.ndarray,
    cap_curves: list[tuple[str, np.ndarray]],
    peaks: list[dict[str, float]],
    z_target: float,
    title: str,
) -> None:
    """Generate log-log |Z_PDN(f)| plot with bare loop, caps, Z_target, and anti-resonances."""
    fig, ax = plt.subplots(figsize=(9.5, 5.8), dpi=160)
    ax.loglog(f_grid, np.abs(z_loop), "--", color="#7f8c8d", lw=1.4, label="Bare Loop |Z_loop(f)|")
    for label, curve in cap_curves:
        ax.loglog(f_grid, curve, ":", lw=1.1, alpha=0.85, label=label)
    ax.loglog(f_grid, np.abs(z_pdn), "-", color="#1f77b4", lw=2.3, label="Decoupled |Z_PDN(f)|")
    ax.axhline(z_target, color="#d62728", ls="-.", lw=1.5, label=f"Z_target = {z_target:.3g} Ohm")

    for p in peaks:
        ax.plot(p["f_Hz"], p["Z_mag_ohm"], "o", color="#ff7f0e", ms=6)
        ax.annotate(
            f"{p['f_Hz']/1e6:.2f} MHz\n{p['Z_mag_ohm']:.3f} Ohm",
            xy=(p["f_Hz"], p["Z_mag_ohm"]),
            xytext=(8, 8),
            textcoords="offset points",
            fontsize=8,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#ff7f0e", alpha=0.85),
        )

    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Impedance |Z| (Ohm)")
    ax.set_title(title)
    ax.grid(True, which="both", ls=":", alpha=0.55)
    ax.legend(loc="best", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute PDN Z_PDN(f) from FastHenry R(f)/L(f) CSV + decoupling RLC")
    parser.add_argument("--rl-csv", type=Path, required=True, help="FastHenry sweep CSV (f_Hz, R_ohm, L_H)")
    parser.add_argument("--caps-json", type=Path, default=None, help="JSON list of capacitor dicts")
    parser.add_argument("--c-plane", type=float, default=0.0, help="Plane capacitance C_plane in Farads (default 0)")
    parser.add_argument("--z-target", type=float, default=0.2, help="Target impedance in Ohms (default 0.2)")
    parser.add_argument("--f-min", type=float, default=100.0, help="Minimum frequency in Hz (default 100)")
    parser.add_argument("--f-max", type=float, default=1e9, help="Maximum frequency in Hz (default 1e9)")
    parser.add_argument("--n-points", type=int, default=500, help="Log-spaced frequency points (default 500)")
    parser.add_argument("--title", type=str, default="PDN Impedance Profile |Z_PDN(f)|", help="Plot title")
    parser.add_argument("--out-dir", type=Path, required=True, help="Output directory")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.caps_json is not None:
        caps = json.loads(args.caps_json.read_text(encoding="utf-8"))
    else:
        caps = DEFAULT_SENSOR_NODE_CAPS

    f_src, r_src, l_src = load_rl_csv(args.rl_csv)
    f_grid = np.logspace(np.log10(args.f_min), np.log10(args.f_max), args.n_points)
    r_loop, l_loop = interpolate_rl(f_grid, f_src, r_src, l_src)
    z_loop, z_pdn, cap_curves = compute_pdn_impedance(f_grid, r_loop, l_loop, caps, c_plane_f=args.c_plane)

    z_mag = np.abs(z_pdn)
    peaks = find_antiresonances(f_grid, z_mag)
    violations = find_target_violations(f_grid, z_mag, args.z_target)

    s1p_path = args.out_dir / "pdn_z_profile.s1p"
    png_path = args.out_dir / "pdn_z_profile.png"
    json_path = args.out_dir / "pdn_z_summary.json"

    max_s11 = write_s1p(s1p_path, f_grid, z_pdn, z0=50.0)
    plot_pdn(png_path, f_grid, z_loop, z_pdn, cap_curves, peaks, args.z_target, args.title)

    z_max_idx = int(np.argmax(z_mag))
    summary = {
        "rl_csv": str(args.rl_csv),
        "f_src_range_Hz": [float(f_src[0]), float(f_src[-1])],
        "f_grid_range_Hz": [float(args.f_min), float(args.f_max)],
        "n_points": args.n_points,
        "c_plane_F": args.c_plane,
        "z_target_ohm": args.z_target,
        "z_max_ohm": float(z_mag[z_max_idx]),
        "z_max_freq_Hz": float(f_grid[z_max_idx]),
        "z_target_pass": len(violations) == 0,
        "target_violation_bands": violations,
        "antiresonance_peaks": peaks,
        "max_abs_s11": max_s11,
        "passive_s11": max_s11 <= 1.0 + 1e-12,
        "capacitors": caps,
        "outputs": {
            "png": str(png_path),
            "s1p": str(s1p_path),
            "json": str(json_path),
        },
    }
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"PDN analysis complete: Z_max={summary['z_max_ohm']:.4f} Ohm @ {summary['z_max_freq_Hz']:.3e} Hz | "
        f"peaks={len(peaks)} | Z_target({args.z_target} Ohm) pass={summary['z_target_pass']} | max|S11|={max_s11:.6f}"
    )


if __name__ == "__main__":
    main()
