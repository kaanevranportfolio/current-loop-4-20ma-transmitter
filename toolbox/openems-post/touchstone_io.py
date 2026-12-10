"""touchstone_io.py -- Genel N-port Touchstone (.sNp) okuyucu/yazici, Palace CSV donusturucu ve pasiflik denetcisi.

Kullanim (uv):
  uv run --no-project --offline --with numpy python toolbox/openems-post/touchstone_io.py --self-test
  uv run --no-project --offline --with numpy python toolbox/openems-post/touchstone_io.py --from-palace kicad_rev/full/palace/postpro/rev_full/port-S.csv --ports 1,2,3,4 --z0 45 --out kicad_rev/full/palace/rev_full_palace.s4p
"""

SKILL_VERSION = "3.0.0"
import argparse
import csv
import math
import re
import tempfile
from pathlib import Path

import numpy as np

FREQ_SCALE = {
    "HZ": 1.0,
    "KHZ": 1e3,
    "MHZ": 1e6,
    "GHZ": 1e9,
}


def _pair_to_complex(a: float, b: float, fmt: str) -> complex:
    fmt = fmt.upper()
    if fmt == "RI":
        return complex(a, b)
    if fmt == "MA":
        rad = math.radians(b)
        return a * complex(math.cos(rad), math.sin(rad))
    if fmt == "DB":
        mag = 10.0 ** (a / 20.0)
        rad = math.radians(b)
        return mag * complex(math.cos(rad), math.sin(rad))
    raise ValueError(f"Desteklenmeyen Touchstone formati: {fmt}")


def _complex_to_pair(z: complex, fmt: str) -> tuple[float, float]:
    fmt = fmt.upper()
    if fmt == "RI":
        return float(z.real), float(z.imag)
    if fmt == "MA":
        return float(abs(z)), float(math.degrees(math.atan2(z.imag, z.real)))
    if fmt == "DB":
        mag = max(abs(z), 1e-15)
        return float(20.0 * math.log10(mag)), float(math.degrees(math.atan2(z.imag, z.real)))
    raise ValueError(f"Desteklenmeyen Touchstone formati: {fmt}")


def read_touchstone(path: str | Path) -> tuple[np.ndarray, np.ndarray, float]:
    """Touchstone .sNp dosyasini okur: (freqs_hz, S[Nf, N, N], z0)."""
    p = Path(path)
    m = re.search(r"\.s(\d+)p$", p.name, re.IGNORECASE)
    n_ports = int(m.group(1)) if m else 2

    freq_mult = 1e9
    fmt = "MA"
    z0 = 50.0
    tokens: list[float] = []

    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.split("!", 1)[0].strip()
        if not line:
            continue
        if line.startswith("#"):
            opts = line[1:].upper().split()
            i = 0
            while i < len(opts):
                tok = opts[i]
                if tok in FREQ_SCALE:
                    freq_mult = FREQ_SCALE[tok]
                elif tok in ("RI", "MA", "DB"):
                    fmt = tok
                elif tok == "R" and i + 1 < len(opts):
                    z0 = float(opts[i + 1])
                    i += 1
                i += 1
            continue
        tokens.extend(float(x) for x in line.split())

    vals_per_freq = 1 + 2 * n_ports * n_ports
    if len(tokens) % vals_per_freq != 0:
        raise ValueError(
            f"Touchstone veri uzunlugu ({len(tokens)}) {n_ports}-port blok boyutuna ({vals_per_freq}) bolunmuyor."
        )
    n_freq = len(tokens) // vals_per_freq
    freqs = np.zeros(n_freq, dtype=float)
    S = np.zeros((n_freq, n_ports, n_ports), dtype=complex)

    for fi in range(n_freq):
        base = fi * vals_per_freq
        freqs[fi] = tokens[base] * freq_mult
        idx = base + 1
        if n_ports == 2:
            # Touchstone 2-port standardi: S11 S21 S12 S22
            s11 = _pair_to_complex(tokens[idx], tokens[idx + 1], fmt)
            s21 = _pair_to_complex(tokens[idx + 2], tokens[idx + 3], fmt)
            s12 = _pair_to_complex(tokens[idx + 4], tokens[idx + 5], fmt)
            s22 = _pair_to_complex(tokens[idx + 6], tokens[idx + 7], fmt)
            S[fi, 0, 0] = s11
            S[fi, 1, 0] = s21
            S[fi, 0, 1] = s12
            S[fi, 1, 1] = s22
        else:
            # Touchstone N>=3: satir bazli (S11 S12 ... S1N; S21 ...)
            for r in range(n_ports):
                for c in range(n_ports):
                    S[fi, r, c] = _pair_to_complex(tokens[idx], tokens[idx + 1], fmt)
                    idx += 2

    return freqs, S, z0


def write_touchstone(
    path: str | Path,
    freqs_hz: np.ndarray,
    S: np.ndarray,
    z0: float = 50.0,
    fmt: str = "RI",
    freq_unit: str = "GHz",
    comments: list[str] | None = None,
) -> Path:
    """N-port S-matrisini Touchstone .sNp dosyasina yazar."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    freqs_hz = np.asarray(freqs_hz, dtype=float)
    S = np.asarray(S, dtype=complex)
    n_freq, n_ports, n_ports_c = S.shape
    if n_ports != n_ports_c or len(freqs_hz) != n_freq:
        raise ValueError(f"Gecersiz S sekli: {S.shape}, freqs={freqs_hz.shape}")

    fu = freq_unit.upper()
    if fu not in FREQ_SCALE:
        raise ValueError(f"Gecersiz frekans birimi: {freq_unit}")
    f_scaled = freqs_hz / FREQ_SCALE[fu]
    fmt_u = fmt.upper()

    lines = []
    if comments:
        for c in comments:
            lines.append(f"! {c}")
    lines.append(f"# {freq_unit} S {fmt_u} R {z0:g}")

    for fi in range(n_freq):
        if n_ports == 2:
            pairs = [
                _complex_to_pair(S[fi, 0, 0], fmt_u),
                _complex_to_pair(S[fi, 1, 0], fmt_u),
                _complex_to_pair(S[fi, 0, 1], fmt_u),
                _complex_to_pair(S[fi, 1, 1], fmt_u),
            ]
            row_str = " ".join(f"{a:.8e} {b:.8e}" for a, b in pairs)
            lines.append(f"{f_scaled[fi]:.8e} {row_str}")
        else:
            for r in range(n_ports):
                row_vals = []
                for c in range(n_ports):
                    a, b = _complex_to_pair(S[fi, r, c], fmt_u)
                    row_vals.append(f"{a:.8e} {b:.8e}")
                prefix = f"{f_scaled[fi]:.8e} " if r == 0 else " " * 15
                lines.append(prefix + " ".join(row_vals))

    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def from_palace_csv(
    csv_path: str | Path,
    ports: tuple[int, ...] | list[int] = (1, 2, 3, 4),
    fill_reciprocity: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """AWS Palace port-S.csv dosyasini (freqs_hz, S[Nf, N, N]) bicimine cevirir."""
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = [h.strip() for h in next(reader)]
        rows = [[float(x) for x in r] for r in reader if r]

    arr = np.array(rows, dtype=float)
    freqs_hz = arr[:, 0] * 1e9

    mag_idx: dict[tuple[int, int], int] = {}
    arg_idx: dict[tuple[int, int], int] = {}
    for ci, col in enumerate(header):
        m = re.search(r"\|S\[(\d+)\]\[(\d+)\]\|\s*\(dB\)", col)
        if m:
            mag_idx[(int(m.group(1)), int(m.group(2)))] = ci
        a = re.search(r"arg\(S\[(\d+)\]\[(\d+)\]\)\s*\(deg", col)
        if a:
            arg_idx[(int(a.group(1)), int(a.group(2)))] = ci

    n = len(ports)
    S = np.zeros((len(freqs_hz), n, n), dtype=complex)
    present = np.zeros((n, n), dtype=bool)

    for ri, pi in enumerate(ports):
        for ci, pj in enumerate(ports):
            if (pi, pj) in mag_idx and (pi, pj) in arg_idx:
                db = arr[:, mag_idx[(pi, pj)]]
                deg = arr[:, arg_idx[(pi, pj)]]
                S[:, ri, ci] = (10.0 ** (db / 20.0)) * np.exp(1j * np.deg2rad(deg))
                present[ri, ci] = True

    if fill_reciprocity:
        for ri in range(n):
            for ci in range(n):
                if not present[ri, ci] and present[ci, ri]:
                    S[:, ri, ci] = S[:, ci, ri]
                    present[ri, ci] = True

    return freqs_hz, S


def check_passivity_reciprocity(S: np.ndarray, tol: float = 1e-3) -> dict:
    """Pasiflik (max_f sigma_max(S) <= 1 + tol) ve karsiliklilik (max|S - S^T|) denetler."""
    S = np.asarray(S, dtype=complex)
    max_sigma = 0.0
    max_rec_err = 0.0
    for fi in range(S.shape[0]):
        s_mat = S[fi]
        sigmas = np.linalg.svd(s_mat, compute_uv=False)
        max_sigma = max(max_sigma, float(np.max(sigmas)))
        max_rec_err = max(max_rec_err, float(np.max(np.abs(s_mat - s_mat.T))))
    return {
        "max_sigma": max_sigma,
        "passive": max_sigma <= 1.0 + tol,
        "reciprocity_err": max_rec_err,
        "reciprocal": max_rec_err <= tol,
    }


def _self_test():
    freqs = np.array([1.0e9, 2.0e9, 3.0e9])
    # 2-port testi (RI, MA, DB)
    S2 = np.zeros((3, 2, 2), dtype=complex)
    for k in range(3):
        S2[k] = np.array([[0.1 - 0.05j, 0.85 * np.exp(-1j * 0.4 * (k + 1))],
                          [0.85 * np.exp(-1j * 0.4 * (k + 1)), 0.12 - 0.04j]])
    with tempfile.TemporaryDirectory() as tmp:
        for fmt in ("RI", "MA", "DB"):
            p2 = Path(tmp) / f"test_{fmt}.s2p"
            write_touchstone(p2, freqs, S2, z0=50.0, fmt=fmt, freq_unit="GHz")
            fr, Sr, z0 = read_touchstone(p2)
            assert np.allclose(fr, freqs, rtol=1e-7)
            assert abs(z0 - 50.0) < 1e-9
            assert np.allclose(Sr, S2, atol=1e-6), f"2-port {fmt} uyusmadi"

        # 4-port testi
        S4 = np.zeros((3, 4, 4), dtype=complex)
        for k in range(3):
            M = np.eye(4, dtype=complex) * 0.05
            M[0, 2] = M[2, 0] = 0.8 * np.exp(-1j * 0.3 * (k + 1))
            M[1, 3] = M[3, 1] = 0.78 * np.exp(-1j * 0.32 * (k + 1))
            M[0, 1] = M[1, 0] = 0.04 + 0.02j
            S4[k] = M
        p4 = Path(tmp) / "test4.s4p"
        write_touchstone(p4, freqs, S4, z0=45.0, fmt="RI", freq_unit="GHz")
        fr4, Sr4, z04 = read_touchstone(p4)
        assert np.allclose(fr4, freqs, rtol=1e-7)
        assert abs(z04 - 45.0) < 1e-9
        assert np.allclose(Sr4, S4, atol=1e-6)
        chk = check_passivity_reciprocity(Sr4)
        assert chk["passive"] and chk["reciprocal"], f"Denetim basarisiz: {chk}"
    print("touchstone_io.py --self-test BASARILI (2-port RI/MA/DB + 4-port + pasiflik/karsiliklilik).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--from-palace", help="AWS Palace port-S.csv yolu")
    ap.add_argument("--ports", default="1,2,3,4", help="Touchstone'a aktarilacak Palace port numaralari")
    ap.add_argument("--z0", type=float, default=50.0)
    ap.add_argument("--fmt", default="RI", choices=["RI", "MA", "DB"])
    ap.add_argument("--out", help="Cikis .sNp dosyasi")
    args = ap.parse_args()

    if args.self_test:
        _self_test()
        return

    if args.from_palace:
        ports = [int(x.strip()) for x in args.ports.split(",") if x.strip()]
        freqs_hz, S = from_palace_csv(args.from_palace, ports=ports, fill_reciprocity=True)
        chk = check_passivity_reciprocity(S)
        out_path = args.out or str(Path(args.from_palace).with_suffix(f".s{len(ports)}p"))
        write_touchstone(
            out_path,
            freqs_hz,
            S,
            z0=args.z0,
            fmt=args.fmt,
            freq_unit="GHz",
            comments=[f"Exported from Palace CSV: {args.from_palace}"],
        )
        print(
            f"Touchstone yazildi: {out_path} ({len(freqs_hz)} frekans, {len(ports)} port, Z0={args.z0} ohm) | "
            f"max_sigma={chk['max_sigma']:.4f} (passive={chk['passive']}), rec_err={chk['reciprocity_err']:.2e}"
        )


if __name__ == "__main__":
    main()
