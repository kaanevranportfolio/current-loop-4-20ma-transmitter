"""mixed_mode.py -- 4-port tek uclu S-matrisinden Bockelman-Eisenstadt karma mod (Sdd, Sdc, Scd, Scc) donusumu.

Kullanim (uv):
  uv run --no-project --offline --with numpy python toolbox/openems-post/mixed_mode.py --self-test
  uv run --no-project --offline --with numpy python toolbox/openems-post/mixed_mode.py kicad_rev/full/palace/rev_full_palace.s4p --freqs 0.1,0.5,1.0,2.0,3.0
"""

SKILL_VERSION = "3.0.0"
import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from touchstone_io import from_palace_csv, read_touchstone


def single_to_mixed_mode(S: np.ndarray, order: tuple[int, int, int, int] = (0, 1, 2, 3)) -> np.ndarray:
    """4-port S[Nf, 4, 4] matrisini [d1, d2, c1, c2] sirali karma mod Smm[Nf, 4, 4] matrisine cevirir.

    order = (p1_pos, p1_neg, p2_pos, p2_neg) 0-tabanli port indeksleridir.
    """
    S = np.asarray(S, dtype=complex)
    if S.ndim != 3 or S.shape[1:] != (4, 4):
        raise ValueError(f"4-port S matrisi bekleniyor, gelen: {S.shape}")

    idx = list(order)
    S_ord = S[:, idx, :][:, :, idx]

    s2 = 1.0 / math.sqrt(2.0)
    M = s2 * np.array(
        [
            [1.0, -1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, -1.0],
            [1.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 1.0],
        ],
        dtype=float,
    )
    # S_mm = M @ S_ord @ M^T
    return np.einsum("ij,fjk,lk->fil", M, S_ord, M)


def mixed_mode_metrics(Smm: np.ndarray) -> dict[str, np.ndarray]:
    """[d1, d2, c1, c2] karma mod matrisinden Sdd/Scd/Scc dB, faz ve pasiflik cikarir."""
    Sdd11 = Smm[:, 0, 0]
    Sdd21 = Smm[:, 1, 0]
    Scd11 = Smm[:, 2, 0]
    Scd21 = Smm[:, 3, 0]
    Scc11 = Smm[:, 2, 2]
    Scc21 = Smm[:, 3, 2]
    pas_diff = np.abs(Sdd11) ** 2 + np.abs(Scd11) ** 2 + np.abs(Sdd21) ** 2 + np.abs(Scd21) ** 2

    def db20(z):
        return 20.0 * np.log10(np.maximum(np.abs(z), 1e-12))

    return {
        "Sdd11_dB": db20(Sdd11),
        "Sdd11_deg": np.rad2deg(np.angle(Sdd11)),
        "Sdd21_dB": db20(Sdd21),
        "Sdd21_deg": np.rad2deg(np.angle(Sdd21)),
        "Scd21_dB": db20(Scd21),
        "Scd11_dB": db20(Scd11),
        "Scc11_dB": db20(Scc11),
        "Scc21_dB": db20(Scc21),
        "pasiflik_diff": pas_diff,
    }


def _self_test():
    # Simetrik kuplajli hat modeli: cift ve tek mod ozdegerlerinden 4x4 S insasi
    # S_dd21 = s_odd, S_cc21 = s_even, S_cd21 = 0
    s_odd = 0.9 * np.exp(-1j * 0.5)
    s_even = 0.7 * np.exp(-1j * 0.4)
    r_odd = 0.1
    r_even = 0.25

    S = np.zeros((1, 4, 4), dtype=complex)
    S[0, 0, 0] = S[0, 1, 1] = 0.5 * (r_even + r_odd)
    S[0, 0, 1] = S[0, 1, 0] = 0.5 * (r_even - r_odd)
    S[0, 2, 2] = S[0, 3, 3] = S[0, 0, 0]
    S[0, 2, 3] = S[0, 3, 2] = S[0, 0, 1]
    S[0, 0, 2] = S[0, 2, 0] = S[0, 1, 3] = S[0, 3, 1] = 0.5 * (s_even + s_odd)
    S[0, 0, 3] = S[0, 3, 0] = S[0, 1, 2] = S[0, 2, 1] = 0.5 * (s_even - s_odd)

    Smm = single_to_mixed_mode(S)
    assert np.isclose(Smm[0, 0, 0], r_odd, atol=1e-12)
    assert np.isclose(Smm[0, 1, 0], s_odd, atol=1e-12)
    assert np.isclose(Smm[0, 2, 2], r_even, atol=1e-12)
    assert np.isclose(Smm[0, 3, 2], s_even, atol=1e-12)
    assert np.max(np.abs(Smm[0, :2, 2:])) < 1e-12
    assert np.max(np.abs(Smm[0, 2:, :2])) < 1e-12
    print("mixed_mode.py --self-test BASARILI (Bockelman-Eisenstadt M ortogonal donusumu dogrulandi).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", help="Girdi .s4p Touchstone veya Palace port-S.csv")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--ports", default="1,2,3,4", help="1-tabanli (p1+,p1-,p2+,p2-) sirasi")
    ap.add_argument("--freqs", default="0.1,0.5,1.0,2.0,3.0", help="Ozet yazdirilacak GHz frekanslari")
    ap.add_argument("--csv-out", help="Karma mod cikis CSV dosyasi")
    args = ap.parse_args()

    if args.self_test:
        _self_test()
        return
    if not args.input:
        ap.error("Girdi dosyasi veya --self-test gerekli.")

    p = Path(args.input)
    ports_1b = [int(x.strip()) for x in args.ports.split(",") if x.strip()]
    if p.suffix.lower() == ".csv":
        freqs_hz, S = from_palace_csv(p, ports=ports_1b, fill_reciprocity=True)
        order = (0, 1, 2, 3)
    else:
        freqs_hz, S, _ = read_touchstone(p)
        order = tuple(x - 1 for x in ports_1b)

    Smm = single_to_mixed_mode(S, order=order)
    met = mixed_mode_metrics(Smm)
    f_ghz = freqs_hz / 1e9

    if args.freqs:
        for fq in [float(x) for x in args.freqs.split(",") if x.strip()]:
            i = int(np.argmin(np.abs(f_ghz - fq)))
            print(
                f"f={f_ghz[i]:5.2f} GHz | Sdd11={met['Sdd11_dB'][i]:6.2f} dB | "
                f"Sdd21={met['Sdd21_dB'][i]:6.3f} dB ({met['Sdd21_deg'][i]:6.1f} deg) | "
                f"Scd21={met['Scd21_dB'][i]:6.2f} dB | pas={met['pasiflik_diff'][i]:.4f}"
            )

    if args.csv_out:
        out_p = Path(args.csv_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        cols = ["f_GHz", "Sdd11_dB", "Sdd11_deg", "Sdd21_dB", "Sdd21_deg", "Scd21_dB", "Scd11_dB", "pasiflik_diff"]
        with open(out_p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for i in range(len(f_ghz)):
                w.writerow([
                    f"{f_ghz[i]:.6g}",
                    *[f"{met[c][i]:.6g}" for c in cols[1:]],
                ])
        print(f"Karma mod CSV yazildi: {out_p}")


if __name__ == "__main__":
    main()
