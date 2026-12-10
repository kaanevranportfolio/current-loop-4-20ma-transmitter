"""Headless FasterCap runner & capacitance matrix parser (`toolbox/pdn/run_fastercap.py`).

Runs `FasterCap.exe <input.lst> -a<tol> -b`, parses the final capacitance matrix,
verifies symmetry and positive-definiteness, and writes JSON + CSV + log outputs.
"""

from __future__ import annotations

SKILL_VERSION = "3.0.0"

import argparse
import csv
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np


DEFAULT_FASTERCAP_EXE = Path(r"C:\Program Files (x86)\FastFieldSolvers\FasterCap\FasterCap.exe")


def parse_fastercap_stdout(stdout_text: str) -> tuple[list[str], np.ndarray]:
    """Parse the final capacitance matrix block from FasterCap -b stdout."""
    pattern = re.compile(
        r"Capacitance matrix is:\s*\r?\nDimension\s+(\d+)\s+x\s+(\d+)\s*\r?\n((?:.+\r?\n)+?)(?:\r?\n|$)"
    )
    matches = list(pattern.finditer(stdout_text))
    if not matches:
        raise ValueError("No capacitance matrix found in FasterCap stdout.")

    last = matches[-1]
    nrows, ncols = int(last.group(1)), int(last.group(2))
    if nrows != ncols:
        raise ValueError(f"Non-square capacitance matrix: {nrows} x {ncols}")

    names: list[str] = []
    rows: list[list[float]] = []
    for line in last.group(3).strip().splitlines():
        parts = line.strip().split()
        if len(parts) < ncols + 1:
            continue
        names.append(parts[0])
        rows.append([float(x) for x in parts[1 : ncols + 1]])
        if len(rows) == nrows:
            break

    if len(rows) != nrows:
        raise ValueError(f"Expected {nrows} rows in capacitance matrix, got {len(rows)}")

    return names, np.asarray(rows, dtype=float)


def analyze_matrix(names: list[str], mat: np.ndarray) -> dict[str, Any]:
    """Check symmetry, positive-definiteness, and mutual capacitances."""
    sym_mat = 0.5 * (mat + mat.T)
    max_asym = float(np.max(np.abs(mat - mat.T)))
    max_diag = float(np.max(np.abs(np.diag(mat))))
    rel_asym = max_asym / max_diag if max_diag > 0 else 0.0
    eigvals = np.linalg.eigvalsh(sym_mat)
    pos_def = bool(np.all(eigvals > 0.0))

    mutual_pf: dict[str, float] = {}
    n = len(names)
    for i in range(n):
        for j in range(i + 1, n):
            c_ij = -0.5 * (mat[i, j] + mat[j, i])
            mutual_pf[f"{names[i]}__{names[j]}"] = float(c_ij * 1e12)

    return {
        "conductors": names,
        "dimension": n,
        "matrix_F": mat.tolist(),
        "matrix_pF": (mat * 1e12).tolist(),
        "mutual_pF": mutual_pf,
        "max_asymmetry_F": max_asym,
        "relative_asymmetry": rel_asym,
        "eigenvalues_F": eigvals.tolist(),
        "positive_definite": pos_def,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FasterCap -b and parse capacitance matrix")
    parser.add_argument("input_lst", type=Path, help="Path to FasterCap .lst file")
    parser.add_argument("--tol", type=float, default=0.01, help="Relative error tolerance -a (default 0.01)")
    parser.add_argument("--exe", type=Path, default=DEFAULT_FASTERCAP_EXE, help="Path to FasterCap.exe")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory (default: input_lst parent)")
    parser.add_argument("--prefix", type=str, default="fastercap", help="Output filename prefix (default: fastercap)")
    args = parser.parse_args()

    if not args.exe.exists():
        raise FileNotFoundError(f"FasterCap executable not found: {args.exe}")
    if not args.input_lst.exists():
        raise FileNotFoundError(f"Input .lst file not found: {args.input_lst}")

    out_dir = args.out_dir if args.out_dir is not None else args.input_lst.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    cmd = [str(args.exe), str(args.input_lst.resolve()), f"-a{args.tol}", "-b"]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)

    log_path = out_dir / f"{args.prefix}.log"
    log_path.write_text(proc.stdout + ("\n--- STDERR ---\n" + proc.stderr if proc.stderr else ""), encoding="utf-8")

    if "Capacitance matrix is:" not in proc.stdout:
        raise RuntimeError(f"FasterCap failed (rc={proc.returncode}); see {log_path}")

    names, mat = parse_fastercap_stdout(proc.stdout)
    summary = analyze_matrix(names, mat)
    summary["input_lst"] = str(args.input_lst)
    summary["tol"] = args.tol
    summary["log"] = str(log_path)

    json_path = out_dir / f"{args.prefix}_summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    csv_path = out_dir / f"{args.prefix}_matrix.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["conductor"] + names)
        for name, row in zip(names, mat):
            writer.writerow([name] + [f"{val:.8e}" for val in row])

    print(
        f"FasterCap OK: dim={summary['dimension']} | rel_asym={summary['relative_asymmetry']:.4e} | "
        f"pos_def={summary['positive_definite']} | mutual_pF={summary['mutual_pF']}"
    )


if __name__ == "__main__":
    main()
