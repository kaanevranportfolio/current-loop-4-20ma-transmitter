"""spice_macromodel.py -- Touchstone (.s2p / .s4p) dosyalarindan QSPICE/LTspice uyumlu .subckt makromodeli uretir.

Kullanim (uv):
  uv run --no-project --offline --with numpy python toolbox/openems-post/spice_macromodel.py --self-test
  uv run --no-project --offline --with numpy python toolbox/openems-post/spice_macromodel.py kicad_rev/full/palace/rev_full_palace.s4p --diff --out kicad_rev/full/palace/rev_full_diff.sub
"""

SKILL_VERSION = "3.0.0"
import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mixed_mode import single_to_mixed_mode
from touchstone_io import read_touchstone, write_touchstone


def s_to_y_2port(S2: np.ndarray, z0: float) -> np.ndarray:
    """2x2 S-matrisi dizisinden [Nf, 2, 2] Y-matrisi hesaplar."""
    Y = np.zeros_like(S2, dtype=complex)
    I2 = np.eye(2, dtype=complex)
    y0 = 1.0 / z0
    for k in range(S2.shape[0]):
        s = S2[k]
        Y[k] = y0 * np.linalg.solve(I2 + s, I2 - s)
    return Y


def extract_rlgc_pi(freqs_hz: np.ndarray, S2: np.ndarray, z0: float, length_m: float = 1.0) -> dict[str, float]:
    """2-port S-matrisinden bant ortalamali pasif RLGC pi-ag elemanlari cikarir."""
    # Y/ABCD uzerinden Zc ve gamma*L
    idx_mid = len(freqs_hz) // 2
    f = float(freqs_hz[idx_mid])
    w = 2.0 * math.pi * f
    s = S2[idx_mid]
    s11, s21 = s[0, 0], s[1, 0]
    s12, s22 = s[0, 1], s[1, 1]
    denom = 2.0 * s21
    if abs(denom) < 1e-12:
        raise ValueError("S21 cok kucuk; RLGC cikarilamadi.")

    A = ((1.0 + s11) * (1.0 - s22) + s12 * s21) / denom
    B = z0 * ((1.0 + s11) * (1.0 + s22) - s12 * s21) / denom
    C = (1.0 / z0) * ((1.0 - s11) * (1.0 - s22) - s12 * s21) / denom
    D = ((1.0 - s11) * (1.0 + s22) + s12 * s21) / denom

    cos_gl = 0.5 * (A + D)
    gl = np.arccosh(cos_gl)
    if gl.real < 0:
        gl = -gl
    zc = np.sqrt(B / C)
    if zc.real < 0:
        zc = -zc

    z_ser = gl * zc
    y_shunt = gl / zc
    R_tot = max(float(z_ser.real), 1e-6)
    L_tot = max(float(z_ser.imag / w), 1e-12)
    G_tot = max(float(y_shunt.real), 1e-9)
    C_tot = max(float(y_shunt.imag / w), 1e-15)

    return {
        "f_ref_Hz": f,
        "R_ohm": R_tot / length_m,
        "L_H": L_tot / length_m,
        "G_S": G_tot / length_m,
        "C_F": C_tot / length_m,
        "Zc_ohm": float(zc.real),
    }


def _freq_table_lines(freqs_hz: np.ndarray, vals: np.ndarray) -> str:
    entries = []
    for f, v in zip(freqs_hz, vals):
        mag_db = 20.0 * math.log10(max(abs(v), 1e-15))
        deg = math.degrees(math.atan2(v.imag, v.real))
        entries.append(f"({f:.6e},{mag_db:.6f},{deg:.4f})")
    return " ".join(entries)


def write_spice_freq_subckt(
    out_path: Path,
    subckt_name: str,
    freqs_hz: np.ndarray,
    S2: np.ndarray,
    z0: float,
    diff: bool = False,
):
    """2-port Y-parametre FREQ tablosu iceren QSPICE/LTspice .subckt yazar."""
    Y = s_to_y_2port(S2, z0)
    lines = [
        f"* {subckt_name} -- Touchstone FREQ makromodeli (Z0={z0:g} ohm, diff={diff})",
        f"* Frekans araligi: {freqs_hz[0]/1e9:.4g} - {freqs_hz[-1]/1e9:.4g} GHz ({len(freqs_hz)} nokta)",
    ]
    if diff:
        lines.append(f".subckt {subckt_name} dp1 dn1 dp2 dn2")
        p1p, p1n, p2p, p2n = "dp1", "dn1", "dp2", "dn2"
    else:
        lines.append(f".subckt {subckt_name} p1 p2 ref")
        p1p, p1n, p2p, p2n = "p1", "ref", "p2", "ref"

    for (r, c), (np_o, nn_o, np_i, nn_i), tag in [
        ((0, 0), (p1p, p1n, p1p, p1n), "G11"),
        ((0, 1), (p1p, p1n, p2p, p2n), "G12"),
        ((1, 0), (p2p, p2n, p1p, p1n), "G21"),
        ((1, 1), (p2p, p2n, p2p, p2n), "G22"),
    ]:
        tbl = _freq_table_lines(freqs_hz, Y[:, r, c])
        lines.append(f"{tag} {np_o} {nn_o} FREQ {{V({np_i},{nn_i})}} = DB {tbl}")

    lines.append(".ends " + subckt_name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_spice_rlgc_subckt(
    out_path: Path,
    subckt_name: str,
    rlgc: dict[str, float],
    diff: bool = False,
):
    """Pasif RLGC pi-ag .subckt yazar."""
    R = rlgc["R_ohm"]
    L = rlgc["L_H"]
    C_half = 0.5 * rlgc["C_F"]
    R_shunt = 2.0 / max(rlgc["G_S"], 1e-9)

    lines = [
        f"* {subckt_name} -- Pasif RLGC pi-ag makromodeli (f_ref={rlgc['f_ref_Hz']/1e9:.3g} GHz, Zc={rlgc['Zc_ohm']:.2f} ohm)",
        f"* R={R:.4g} ohm, L={L*1e9:.4g} nH, C={rlgc['C_F']*1e12:.4g} pF, G={rlgc['G_S']:.4g} S",
    ]
    if diff:
        lines.append(f".subckt {subckt_name} dp1 dn1 dp2 dn2")
        p1p, p1n, p2p, p2n = "dp1", "dn1", "dp2", "dn2"
    else:
        lines.append(f".subckt {subckt_name} p1 p2 ref")
        p1p, p1n, p2p, p2n = "p1", "ref", "p2", "ref"

    lines.extend([
        f"C1 {p1p} {p1n} {C_half:.6e}",
        f"Rg1 {p1p} {p1n} {R_shunt:.6e}",
        f"Rser {p1p} n_mid {R:.6e}",
        f"Lser n_mid {p2p} {L:.6e}",
        f"C2 {p2p} {p2n} {C_half:.6e}",
        f"Rg2 {p2p} {p2n} {R_shunt:.6e}",
    ])
    if diff:
        lines.append(f"Vtie {p1n} {p2n} 0")
    lines.append(".ends " + subckt_name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _self_test():
    # Sentetik kayipsiz/az kayipli iletim hatti: Zc=90 ohm, L_tot=10 nH, C_tot=1.23457 pF, R_tot=0.5 ohm
    R_true, L_true, G_true, C_true = 0.5, 10e-9, 1e-4, 10e-9 / (90.0**2)
    z0 = 90.0
    freqs = np.linspace(0.1e9, 1.0e9, 10)
    S2 = np.zeros((len(freqs), 2, 2), dtype=complex)
    for k, f in enumerate(freqs):
        w = 2.0 * math.pi * f
        Z = R_true + 1j * w * L_true
        Y = G_true + 1j * w * C_true
        gl = np.sqrt(Z * Y)
        zc = np.sqrt(Z / Y)
        A = np.cosh(gl)
        B = zc * np.sinh(gl)
        C = np.sinh(gl) / zc
        D = A
        den = A + B / z0 + C * z0 + D
        S2[k, 0, 0] = (A + B / z0 - C * z0 - D) / den
        S2[k, 1, 0] = 2.0 / den
        S2[k, 0, 1] = 2.0 * (A * D - B * C) / den
        S2[k, 1, 1] = (-A + B / z0 - C * z0 + D) / den

    rlgc = extract_rlgc_pi(freqs, S2, z0=z0)
    assert abs(rlgc["L_H"] - L_true) / L_true < 0.01, f"L hatasi: {rlgc['L_H']} vs {L_true}"
    assert abs(rlgc["C_F"] - C_true) / C_true < 0.01, f"C hatasi: {rlgc['C_F']} vs {C_true}"

    with tempfile.TemporaryDirectory() as tmp:
        s2p = Path(tmp) / "line.s2p"
        sub_f = Path(tmp) / "line_freq.sub"
        sub_r = Path(tmp) / "line_rlgc.sub"
        write_touchstone(s2p, freqs, S2, z0=z0)
        write_spice_freq_subckt(sub_f, "LINE_FREQ", freqs, S2, z0=z0)
        write_spice_rlgc_subckt(sub_r, "LINE_RLGC", rlgc)
        assert ".subckt LINE_FREQ p1 p2 ref" in sub_f.read_text(encoding="utf-8")
        assert ".subckt LINE_RLGC p1 p2 ref" in sub_r.read_text(encoding="utf-8")
    print("spice_macromodel.py --self-test BASARILI (RLGC cikarimi < %1 + FREQ/RLGC .subckt uretimi).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", help="Girdi .s2p veya .s4p Touchstone dosyasi")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--mode", default="freq", choices=["freq", "rlgc"])
    ap.add_argument("--diff", action="store_true", help="4-port .s4p icin Sdd diferansiyel 2-port cikart")
    ap.add_argument("--name", default="EM_BLOCK", help=".subckt adi")
    ap.add_argument("--out", help="Cikis .sub dosyasi")
    args = ap.parse_args()

    if args.self_test:
        _self_test()
        return
    if not args.input:
        ap.error("Girdi .sNp dosyasi veya --self-test gerekli.")

    in_p = Path(args.input)
    freqs_hz, S, z0 = read_touchstone(in_p)

    if args.diff:
        if S.shape[1] != 4:
            raise ValueError("--diff yalniz 4-port .s4p girdisiyle kullanilir.")
        Smm = single_to_mixed_mode(S)
        S2 = Smm[:, :2, :2].copy()
        # Eger Port 3/4 uyarilmadiysa Sdd22=0 kalmis olabilir; simetrik tamamlama
        if np.max(np.abs(S2[:, 1, 1])) < 1e-12:
            S2[:, 1, 1] = S2[:, 0, 0]
            S2[:, 0, 1] = S2[:, 1, 0]
        z0_eff = 2.0 * z0
    else:
        if S.shape[1] != 2:
            raise ValueError("2-port .s2p bekleniyor (4-port icin --diff kullanin).")
        S2 = S
        z0_eff = z0

    out_p = Path(args.out) if args.out else in_p.with_suffix(".sub")
    if args.mode == "freq":
        write_spice_freq_subckt(out_p, args.name, freqs_hz, S2, z0_eff, diff=args.diff)
    else:
        rlgc = extract_rlgc_pi(freqs_hz, S2, z0_eff)
        write_spice_rlgc_subckt(out_p, args.name, rlgc, diff=args.diff)

    print(f"SPICE makromodeli yazildi: {out_p} (mode={args.mode}, diff={args.diff}, Z0={z0_eff:g} ohm)")


if __name__ == "__main__":
    main()
