#!/usr/bin/env python3
"""
mesh_budget.py - openEMS/CSXCAD XML kuru kosu mesh butcesi ve duzlem kilidi denetcisi.

Kullanim:
    uv run --offline --no-project python toolbox\\openems-mesh\\mesh_budget.py <csx.xml> \
        [--fmax 2e9] [--epsr 4.4] [--steps 50000] [--log <oems.log>] [--json-out <out.json>]
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

C0 = 299792458.0
RAM_BYTES_PER_CELL = 100.0  # FDTD E/H + operator katsayi kaba tahmini (~100 B/hucre)


def _parse_lines(text: str | None) -> list[float]:
    if not text:
        return []
    vals: list[float] = []
    for tok in re.split(r"[\s,]+", text.strip()):
        if tok:
            vals.append(float(tok))
    return vals


def _axis_stats(lines: list[float]) -> dict[str, Any]:
    if len(lines) < 2:
        return {
            "n_lines": len(lines),
            "n_cells": 0,
            "min_d": 0.0,
            "max_d": 0.0,
            "max_ratio": 1.0,
            "span": 0.0,
        }
    diffs = [lines[i + 1] - lines[i] for i in range(len(lines) - 1)]
    if any(d <= 0.0 for d in diffs):
        raise ValueError("Mesh cizgileri kesin artan sirada degil (d <= 0 var).")
    ratios = [
        max(diffs[i + 1] / diffs[i], diffs[i] / diffs[i + 1])
        for i in range(len(diffs) - 1)
    ]
    return {
        "n_lines": len(lines),
        "n_cells": len(diffs),
        "min_d": min(diffs),
        "max_d": max(diffs),
        "max_ratio": max(ratios) if ratios else 1.0,
        "span": lines[-1] - lines[0],
    }


def _parse_log_dt(log_path: Path) -> dict[str, Any]:
    text = log_path.read_text(encoding="utf-8", errors="replace")
    info: dict[str, Any] = {"log_path": str(log_path)}

    m_dt = re.search(r"FDTD timestep is:\s*([0-9.eE+-]+)\s*s", text)
    if not m_dt:
        m_dt = re.search(r"(?:Timestep|dt)\s*[:=]\s*([0-9.eE+-]+)\s*s?", text, re.IGNORECASE)
    if m_dt:
        val = float(m_dt.group(1))
        # "Timestep: 74" gibi adim sayaci satirini dt ile karistirmamak icin < 1e-6 s sarti
        if val < 1e-6:
            info["dt_oems_s"] = val

    m_nyq = re.search(r"Nyquist rate:\s*(\d+)\s*timesteps", text)
    if m_nyq:
        info["nyquist_timesteps"] = int(m_nyq.group(1))

    m_exc = re.search(r"Excitation signal length is:\s*(\d+)\s*timesteps", text)
    if m_exc:
        info["excitation_timesteps"] = int(m_exc.group(1))

    m_spd = re.findall(r"Speed:\s*([0-9.]+)\s*MC/s", text)
    if m_spd:
        info["speed_mcs_last"] = float(m_spd[-1])

    return info


def analyze_csx_xml(
    xml_path: Path,
    fmax: float = 2e9,
    epsr: float = 4.4,
    steps: int = 50000,
    log_path: Path | None = None,
) -> dict[str, Any]:
    tree = ET.parse(xml_path)
    root = tree.getroot()

    csx = root if root.tag == "ContinuousStructure" else root.find("ContinuousStructure")
    if csx is None:
        raise ValueError("XML icinde ContinuousStructure dugumu bulunamadi.")

    grid = csx.find("RectilinearGrid")
    if grid is None:
        raise ValueError("XML icinde RectilinearGrid dugumu bulunamadi.")

    unit = float(grid.attrib.get("DeltaUnit", "1.0"))
    lines_map = {
        "X": _parse_lines(grid.findtext("XLines")),
        "Y": _parse_lines(grid.findtext("YLines")),
        "Z": _parse_lines(grid.findtext("ZLines")),
    }
    ax_stats = {ax: _axis_stats(vals) for ax, vals in lines_map.items()}

    nx = ax_stats["X"]["n_cells"]
    ny = ax_stats["Y"]["n_cells"]
    nz = ax_stats["Z"]["n_cells"]
    n_total = nx * ny * nz

    min_d_axes = [s["min_d"] for s in ax_stats.values() if s["min_d"] > 0]
    max_d_axes = [s["max_d"] for s in ax_stats.values() if s["max_d"] > 0]
    min_cell_u = min(min_d_axes) if min_d_axes else 0.0
    max_cell_u = max(max_d_axes) if max_d_axes else 0.0

    inv_sq = sum(1.0 / ((s["min_d"] * unit) ** 2) for s in ax_stats.values() if s["min_d"] > 0)
    dt_cfl_s = (1.0 / (C0 * math.sqrt(inv_sq))) if inv_sq > 0 else 0.0
    t_sim_s = steps * dt_cfl_s
    ram_mb = (n_total * RAM_BYTES_PER_CELL) / (1024.0 * 1024.0)

    checks: list[dict[str, Any]] = []

    # 1. grid_budget
    budget_detail: dict[str, Any] = {
        "Nx": nx,
        "Ny": ny,
        "Nz": nz,
        "N_total": n_total,
        "DeltaUnit_m": unit,
        "min_cell_u": min_cell_u,
        "max_cell_u": max_cell_u,
        "dt_cfl_s": dt_cfl_s,
        "steps": steps,
        "T_sim_ns": t_sim_s * 1e9,
        "ram_est_mb": round(ram_mb, 2),
        "axes": ax_stats,
    }
    if log_path is not None and log_path.exists():
        log_info = _parse_log_dt(log_path)
        budget_detail["log"] = log_info
        if "dt_oems_s" in log_info and dt_cfl_s > 0:
            budget_detail["dt_ratio_oems_to_cfl"] = log_info["dt_oems_s"] / dt_cfl_s

    grid_status = "PASS" if n_total > 0 else "FAIL"
    checks.append(
        {
            "name": "grid_budget",
            "status": grid_status,
            "summary": (
                f"{nx}x{ny}x{nz} = {n_total:,} hucre ({n_total / 1e6:.3f}M) | "
                f"min={min_cell_u:.4g}, max={max_cell_u:.4g} (unit={unit:g} m) | "
                f"dt_CFL={dt_cfl_s:.4e} s | RAM~{ram_mb:.1f} MB"
            ),
            "detail": budget_detail,
        }
    )

    # 2. grading_ratio
    max_rat_all = max(s["max_ratio"] for s in ax_stats.values())
    if max_rat_all > 2.0:
        rat_status = "FAIL"
    elif max_rat_all > 1.5:
        rat_status = "WARN"
    else:
        rat_status = "PASS"
    checks.append(
        {
            "name": "grading_ratio",
            "status": rat_status,
            "summary": (
                f"max komsu oran={max_rat_all:.4f} "
                f"(X={ax_stats['X']['max_ratio']:.3f}, "
                f"Y={ax_stats['Y']['max_ratio']:.3f}, "
                f"Z={ax_stats['Z']['max_ratio']:.3f})"
            ),
            "detail": {
                "max_ratio": max_rat_all,
                "X": ax_stats["X"]["max_ratio"],
                "Y": ax_stats["Y"]["max_ratio"],
                "Z": ax_stats["Z"]["max_ratio"],
            },
        }
    )

    # 3. dispersion_ppw
    lambda_min_m = C0 / (fmax * math.sqrt(epsr))
    lambda_min_u = lambda_min_m / unit
    ppw = (lambda_min_u / max_cell_u) if max_cell_u > 0 else 0.0
    if ppw < 10.0:
        ppw_status = "FAIL"
    elif ppw < 15.0:
        ppw_status = "WARN"
    else:
        ppw_status = "PASS"
    checks.append(
        {
            "name": "dispersion_ppw",
            "status": ppw_status,
            "summary": (
                f"ppw={ppw:.2f} (lambda_min={lambda_min_u:.3f} u @ fmax={fmax/1e9:.3g} GHz, "
                f"epsr={epsr:.2f}, max_cell={max_cell_u:.4g} u)"
            ),
            "detail": {
                "fmax_hz": fmax,
                "epsr": epsr,
                "lambda_min_u": lambda_min_u,
                "max_cell_u": max_cell_u,
                "ppw": ppw,
            },
        }
    )

    # 4. zero_thickness_locks
    off_grid: list[dict[str, Any]] = []
    checked_planes = 0
    props = csx.find("Properties")
    if props is not None:
        for prop in list(props):
            prop_tag = prop.tag
            prop_name = prop.attrib.get("Name", "(isimsiz)")
            # ProbeBox Type="1" openEMS akim probudur (H-alani yari-hucre dual izgarada oturur)
            # DumpBox ise cikti alan enterpolasyon kutusudur; devre elemani / PEC degildir
            if (prop_tag == "ProbeBox" and prop.attrib.get("Type") == "1") or prop_tag == "DumpBox":
                continue
            prims = prop.find("Primitives")
            if prims is None:
                continue
            for box in prims.findall("Box"):
                p1 = box.find("P1")
                p2 = box.find("P2")
                if p1 is None or p2 is None:
                    continue
                for ax in ("X", "Y", "Z"):
                    if ax not in p1.attrib or ax not in p2.attrib:
                        continue
                    v1 = float(p1.attrib[ax])
                    v2 = float(p2.attrib[ax])
                    if abs(v1 - v2) <= 1e-12:
                        checked_planes += 1
                        ax_lines = lines_map[ax]
                        if not ax_lines:
                            off_grid.append(
                                {
                                    "property_type": prop_tag,
                                    "property_name": prop_name,
                                    "axis": ax,
                                    "coord": v1,
                                    "nearest_line": None,
                                    "delta": None,
                                }
                            )
                            continue
                        nearest = min(ax_lines, key=lambda g: abs(g - v1))
                        delta = abs(nearest - v1)
                        if delta > 1e-9:
                            off_grid.append(
                                {
                                    "property_type": prop_tag,
                                    "property_name": prop_name,
                                    "axis": ax,
                                    "coord": v1,
                                    "nearest_line": nearest,
                                    "delta": delta,
                                }
                            )

    lock_status = "FAIL" if off_grid else "PASS"
    lock_summary = (
        f"{checked_planes} sifir-kalinlikli duzlem kontrol edildi, "
        f"{len(off_grid)} kilit disi (off-grid)"
    )
    checks.append(
        {
            "name": "zero_thickness_locks",
            "status": lock_status,
            "summary": lock_summary,
            "detail": {
                "checked_planes": checked_planes,
                "off_grid_count": len(off_grid),
                "off_grid": off_grid,
            },
        }
    )

    counts = {
        "FAIL": sum(1 for c in checks if c["status"] == "FAIL"),
        "WARN": sum(1 for c in checks if c["status"] == "WARN"),
        "PASS": sum(1 for c in checks if c["status"] == "PASS"),
    }

    return {
        "xml_path": str(xml_path),
        "counts": counts,
        "checks": checks,
    }


def _print_report(report: dict[str, Any]) -> None:
    print(f"=== mesh_budget: {report['xml_path']} ===")
    for chk in report["checks"]:
        print(f"[{chk['status']:4s}] {chk['name']}: {chk['summary']}")
        if chk["name"] == "zero_thickness_locks" and chk["detail"]["off_grid"]:
            for og in chk["detail"]["off_grid"][:10]:
                print(
                    f"       -> {og['property_type']} '{og['property_name']}' "
                    f"{og['axis']}={og['coord']} (en yakin={og['nearest_line']}, fark={og['delta']})"
                )
        if chk["name"] == "grid_budget" and "log" in chk["detail"]:
            lg = chk["detail"]["log"]
            if "dt_oems_s" in lg:
                rat = chk["detail"].get("dt_ratio_oems_to_cfl", 0.0)
                print(f"       -> log dt={lg['dt_oems_s']:.4e} s (dt_oems/dt_CFL={rat:.3f})")
    c = report["counts"]
    print(f"OZET: FAIL={c['FAIL']} | WARN={c['WARN']} | PASS={c['PASS']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CSXCAD XML mesh butcesi ve duzlem kilidi denetcisi")
    ap.add_argument("csx_xml", type=Path, help="openEMS/CSXCAD XML dosya yolu")
    ap.add_argument("--fmax", type=float, default=2e9, help="En yuksek frekans [Hz] (varsayilan 2e9)")
    ap.add_argument("--epsr", type=float, default=4.4, help="En yuksek bagil dielektrik sabiti (varsayilan 4.4)")
    ap.add_argument("--steps", type=int, default=50000, help="Butce hesabi icin adim sayisi (varsayilan 50000)")
    ap.add_argument("--log", type=Path, default=None, help="Opsiyonel openEMS log dosyasi")
    ap.add_argument("--json-out", type=Path, default=None, help="Opsiyonel JSON cikti dosyasi")
    args = ap.parse_args(argv)

    if not args.csx_xml.exists():
        print(f"HATA: XML dosyasi bulunamadi: {args.csx_xml}", file=sys.stderr)
        return 2

    report = analyze_csx_xml(
        args.csx_xml,
        fmax=args.fmax,
        epsr=args.epsr,
        steps=args.steps,
        log_path=args.log,
    )
    _print_report(report)

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return 1 if report["counts"]["FAIL"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
