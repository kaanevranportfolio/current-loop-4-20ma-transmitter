#!/usr/bin/env python3
"""
mesh_convergence.py - Coklu-mesh S-parametre yakinsama kiyaslayici.

Kullanim:
    uv run --offline --no-project python toolbox\\openems-mesh\\mesh_convergence.py \
        --cases coarse:a.csv,med:b.csv,fine:c.csv \
        [--fmin 0.1e9] [--fmax 2e9] [--rms-limit 0.20] [--max-limit 0.50] [--json-out out.json]
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import bisect
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any


def _find_col(headers: list[str], candidates: list[str]) -> str | None:
    lower_map = {h.strip().lower(): h for h in headers}
    for c in candidates:
        if c.lower() in lower_map:
            return lower_map[c.lower()]
    return None


def _to_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip()
    if not s or s.lower() in {"nan", "inf", "-inf"}:
        return None
    try:
        x = float(s)
        return x if math.isfinite(x) else None
    except ValueError:
        return None


def _mag_to_db(re_v: float, im_v: float) -> float:
    mag = max(math.hypot(re_v, im_v), 1e-15)
    return 20.0 * math.log10(mag)


def load_sparam_csv(path: Path) -> dict[str, list[float]]:
    if not path.exists():
        raise FileNotFoundError(f"CSV bulunamadi: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"CSV baslik satiri yok: {path}")
        headers = list(reader.fieldnames)

        f_col = _find_col(headers, ["f_Hz", "freq_Hz", "frequency_Hz", "freq", "frequency", "f_GHz", "f_MHz"])
        if f_col is None:
            raise ValueError(f"Frekans sutunu bulunamadi ({path}): {headers}")

        f_scale = 1.0
        fl = f_col.strip().lower()
        if "ghz" in fl:
            f_scale = 1e9
        elif "mhz" in fl:
            f_scale = 1e6

        s11_db_col = _find_col(headers, ["S11_dB", "Sdd11_dB"])
        s21_db_col = _find_col(headers, ["S21_dB", "Sdd21_dB"])
        s11_re_col = _find_col(headers, ["S11_re", "Sdd11_re"])
        s11_im_col = _find_col(headers, ["S11_im", "Sdd11_im"])
        s21_re_col = _find_col(headers, ["S21_re", "Sdd21_re"])
        s21_im_col = _find_col(headers, ["S21_im", "Sdd21_im"])

        rows: list[tuple[float, float | None, float | None]] = []
        for row in reader:
            fv = _to_float(row.get(f_col))
            if fv is None:
                continue
            f_hz = fv * f_scale

            s11_val: float | None = None
            if s11_db_col is not None:
                s11_val = _to_float(row.get(s11_db_col))
            elif s11_re_col is not None and s11_im_col is not None:
                r = _to_float(row.get(s11_re_col))
                im = _to_float(row.get(s11_im_col))
                if r is not None and im is not None:
                    s11_val = _mag_to_db(r, im)

            s21_val: float | None = None
            if s21_db_col is not None:
                s21_val = _to_float(row.get(s21_db_col))
            elif s21_re_col is not None and s21_im_col is not None:
                r = _to_float(row.get(s21_re_col))
                im = _to_float(row.get(s21_im_col))
                if r is not None and im is not None:
                    s21_val = _mag_to_db(r, im)

            rows.append((f_hz, s11_val, s21_val))

    if not rows:
        raise ValueError(f"CSV icinde gecerli veri satiri yok: {path}")

    rows.sort(key=lambda r: r[0])
    return {
        "f": [r[0] for r in rows],
        "s11": [r[1] if r[1] is not None else math.nan for r in rows],
        "s21": [r[2] if r[2] is not None else math.nan for r in rows],
    }


def _extract_valid(f_list: list[float], y_list: list[float], fmin: float | None, fmax: float | None) -> tuple[list[float], list[float]]:
    out_f: list[float] = []
    out_y: list[float] = []
    for f, y in zip(f_list, y_list):
        if not math.isfinite(y):
            continue
        if fmin is not None and f < fmin - 1e-6:
            continue
        if fmax is not None and f > fmax + 1e-6:
            continue
        out_f.append(f)
        out_y.append(y)
    return out_f, out_y


def _interp1(xs: list[float], ys: list[float], xq: float) -> float:
    if xq <= xs[0]:
        return ys[0]
    if xq >= xs[-1]:
        return ys[-1]
    idx = bisect.bisect_left(xs, xq)
    if xs[idx] == xq:
        return ys[idx]
    x0, x1 = xs[idx - 1], xs[idx]
    y0, y1 = ys[idx - 1], ys[idx]
    t = (xq - x0) / (x1 - x0)
    return y0 + t * (y1 - y0)


def _compare_curve(
    fa: list[float],
    ya: list[float],
    fb: list[float],
    yb: list[float],
) -> tuple[float | None, float | None, int]:
    if len(fa) < 1 or len(fb) < 1:
        return None, None, 0
    lo = max(fa[0], fb[0])
    hi = min(fa[-1], fb[-1])
    if hi < lo:
        return None, None, 0

    grid = sorted({f for f in fa + fb if lo - 1e-6 <= f <= hi + 1e-6})
    if not grid:
        return None, None, 0

    diffs = [abs(_interp1(fa, ya, f) - _interp1(fb, yb, f)) for f in grid]
    rms = math.sqrt(sum(d * d for d in diffs) / len(diffs))
    mx = max(diffs)
    return rms, mx, len(diffs)


def evaluate_convergence(
    cases: list[tuple[str, Path]],
    fmin: float | None = None,
    fmax: float | None = None,
    rms_limit: float = 0.20,
    max_limit: float = 0.50,
) -> dict[str, Any]:
    if len(cases) < 2:
        raise ValueError("En az 2 mesh durumu (--cases) verilmelidir.")

    loaded: list[tuple[str, Path, dict[str, list[float]]]] = [
        (name, p, load_sparam_csv(p)) for name, p in cases
    ]

    pairs: list[dict[str, Any]] = []
    for i in range(len(loaded) - 1):
        na, _, da = loaded[i]
        nb, _, db = loaded[i + 1]

        fa21, sa21 = _extract_valid(da["f"], da["s21"], fmin, fmax)
        fb21, sb21 = _extract_valid(db["f"], db["s21"], fmin, fmax)
        rms21, max21, n21 = _compare_curve(fa21, sa21, fb21, sb21)

        fa11, sa11 = _extract_valid(da["f"], da["s11"], fmin, fmax)
        fb11, sb11 = _extract_valid(db["f"], db["s11"], fmin, fmax)
        rms11, max11, n11 = _compare_curve(fa11, sa11, fb11, sb11)

        if n21 == 0 and n11 == 0:
            raise ValueError(f"{na} -> {nb} arasinda ortak gecerli frekans noktasi yok.")

        ok21 = True if rms21 is None else (rms21 <= rms_limit and max21 <= max_limit)
        ok11 = True if rms11 is None else (rms11 <= rms_limit and max11 <= max_limit)

        pairs.append(
            {
                "pair": f"{na} -> {nb}",
                "from": na,
                "to": nb,
                "n_points_s21": n21,
                "n_points_s11": n11,
                "rms_ds21_db": rms21,
                "max_ds21_db": max21,
                "rms_ds11_db": rms11,
                "max_ds11_db": max11,
                "pass_s21": ok21,
                "pass_s11": ok11,
                "pair_converged": bool(ok21 and ok11),
            }
        )

    last_pair = pairs[-1]
    converged = bool(last_pair["pair_converged"])

    return {
        "status": "CONVERGED" if converged else "NOT_CONVERGED",
        "converged": converged,
        "thresholds": {
            "fmin_hz": fmin,
            "fmax_hz": fmax,
            "rms_limit_db": rms_limit,
            "max_limit_db": max_limit,
        },
        "cases": [{"name": n, "path": str(p)} for n, p, _ in loaded],
        "pairs": pairs,
    }


def _fmt(v: float | None) -> str:
    return "N/A" if v is None else f"{v:.4f}"


def _print_markdown(res: dict[str, Any]) -> None:
    th = res["thresholds"]
    print(
        f"### Mesh Yakinsama Raporu (RMS <= {th['rms_limit_db']:.3f} dB, "
        f"Max <= {th['max_limit_db']:.3f} dB)"
    )
    print("")
    print("| Cift | Nokta | RMS dS21 (dB) | Max |dS21| (dB) | RMS dS11 (dB) | Max |dS11| (dB) | Durum |")
    print("|---|---:|---:|---:|---:|---:|---|")
    for p in res["pairs"]:
        n_pts = max(p["n_points_s21"], p["n_points_s11"])
        st = "PASS" if p["pair_converged"] else "FAIL"
        print(
            f"| {p['pair']} | {n_pts} | {_fmt(p['rms_ds21_db'])} | {_fmt(p['max_ds21_db'])} | "
            f"{_fmt(p['rms_ds11_db'])} | {_fmt(p['max_ds11_db'])} | {st} |"
        )
    print("")
    print(f"SONUC: {res['status']} (son cift: {res['pairs'][-1]['pair']})")


def _parse_cases(raw: str) -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" not in item:
            raise argparse.ArgumentTypeError(f"Gecersiz --cases ogesi (beklenen ad:yol): '{item}'")
        name, p_str = item.split(":", 1)
        out.append((name.strip(), Path(p_str.strip())))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Coklu-mesh S-parametre yakinsama kiyaslayici")
    ap.add_argument("--cases", required=True, help="Virgulle ayrilmis ad:csv listesi (orn. coarse:a.csv,med:b.csv,fine:c.csv)")
    ap.add_argument("--fmin", type=float, default=None, help="Alt frekans siniri [Hz]")
    ap.add_argument("--fmax", type=float, default=None, help="Ust frekans siniri [Hz]")
    ap.add_argument("--rms-limit", type=float, default=0.20, help="RMS dB siniri (varsayilan 0.20)")
    ap.add_argument("--max-limit", type=float, default=0.50, help="Max |dB| siniri (varsayilan 0.50)")
    ap.add_argument("--json-out", type=Path, default=None, help="Opsiyonel JSON cikti dosyasi")
    args = ap.parse_args(argv)

    cases = _parse_cases(args.cases)
    res = evaluate_convergence(
        cases,
        fmin=args.fmin,
        fmax=args.fmax,
        rms_limit=args.rms_limit,
        max_limit=args.max_limit,
    )
    _print_markdown(res)

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(res, indent=2), encoding="utf-8")

    return 0 if res["converged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
