"""two_length_post.py -- Iki uzunluk (L1, L2) ile hat gamma'si ve port etkisi ayiklanmis Z0 (T-014 / T-017).

Girdi olarak iki `result.mat` dosyasi (veya icinde `result.mat` bulunan iki klasor) ya da
`--L1`/`--L2` [mm] ile iki Touchstone `.s2p` dosyasi alir.

Kullanim:
  uv run --no-project --with scipy --with numpy python toolbox/openems-post/two_length_post.py <yol_L1> <yol_L2> [secenekler]
  uv run --no-project --with scipy --with numpy python toolbox/openems-post/two_length_post.py --self-test
"""

SKILL_VERSION = "3.0.0"
import argparse
import os
import sys
import numpy as np
from scipy.io import loadmat

C0 = 299792458.0


def load_touchstone_s2p(path, length_mm):
    """Parse a 2-port Touchstone v1 (.s2p) file into (f_Hz, s11, s21, Zref, L_m)."""
    unit_scale = 1e9
    fmt = "MA"
    zref = 50.0
    rows = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.split("!", 1)[0].strip()
            if not line:
                continue
            if line.startswith("#"):
                toks = line[1:].upper().split()
                unit_map = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}
                i = 0
                while i < len(toks):
                    tk = toks[i]
                    if tk in unit_map:
                        unit_scale = unit_map[tk]
                    elif tk in ("RI", "MA", "DB"):
                        fmt = tk
                    elif tk == "R" and i + 1 < len(toks):
                        zref = float(toks[i + 1])
                        i += 1
                    i += 1
                continue
            vals = [float(x) for x in line.split()]
            rows.extend(vals)
    arr = np.asarray(rows, dtype=float).reshape(-1, 9)
    f = arr[:, 0] * unit_scale

    def to_cplx(a, b):
        if fmt == "RI":
            return a + 1j * b
        if fmt == "MA":
            return a * np.exp(1j * np.deg2rad(b))
        return (10.0 ** (a / 20.0)) * np.exp(1j * np.deg2rad(b))

    s11 = to_cplx(arr[:, 1], arr[:, 2])
    s21 = to_cplx(arr[:, 3], arr[:, 4])
    return f, s11, s21, zref, float(length_mm) * 1e-3


def load_input(spec, length_mm=None):
    """Load (f, s11, s21, Zref, L_m) from a result.mat file, sim directory, or .s2p file."""
    path = spec
    if os.path.isdir(path):
        path = os.path.join(path, "result.mat")
    if path.lower().endswith(".s2p"):
        if length_mm is None:
            raise ValueError(f"Touchstone .s2p icin uzunluk (--L1/--L2 [mm]) gerekli: {path}")
        return load_touchstone_s2p(path, length_mm)
    mat = loadmat(path, squeeze_me=True)
    L_m = float(length_mm) * 1e-3 if length_mm is not None else float(mat["L"]) * 1e-3
    zr = np.asarray(mat["Zref"])
    if zr.ndim == 0:
        zref = complex(zr) if np.iscomplexobj(zr) else float(zr)
    elif np.allclose(zr, zr.flat[0]):
        v = zr.flat[0]
        zref = complex(v) if np.iscomplexobj(v) and abs(np.imag(v)) > 1e-12 else float(np.real(v))
    else:
        zref = zr.astype(complex)
    return (
        np.atleast_1d(mat["f"]).astype(float),
        np.asarray(mat["s11"], dtype=complex),
        np.asarray(mat["s21"], dtype=complex),
        zref,
        L_m,
    )


def s_to_abcd(s11, s21, zref):
    """Convert symmetric reciprocal 2-port S-parameters to ABCD elements (D = A)."""
    A = ((1.0 + s11) * (1.0 - s11) + s21**2) / (2.0 * s21)
    B = zref * ((1.0 + s11) ** 2 - s21**2) / (2.0 * s21)
    C = ((1.0 - s11) ** 2 - s21**2) / (2.0 * s21 * zref)
    return A, B, C


def abcd_to_s(A, B, C, zref):
    """Convert symmetric ABCD (D = A) back to S11, S21 for verification/self-test."""
    denom = 2.0 * A + B / zref + C * zref
    s11 = (B / zref - C * zref) / denom
    s21 = 2.0 / denom
    return s11, s21


def extract_two_length(f, a11, a21, L1, b11, b21, L2, zref1, zref2=None):
    """Extract propagation constant, eps_eff, and de-embedded Z0 from two line lengths."""
    if zref2 is None:
        zref2 = zref1
    om = 2.0 * np.pi * f
    dL = L2 - L1
    A1, B1, C1 = s_to_abcd(a11, a21, zref1)
    A2, B2, C2 = s_to_abcd(b11, b21, zref2)

    dph = np.unwrap(np.angle(b21)) - np.unwrap(np.angle(a21))
    ee_pd = (C0 * (-dph) / (om * dL)) ** 2

    same_ref = np.ndim(zref1) == 0 and np.ndim(zref2) == 0 and abs(zref1 - zref2) < 1e-6
    lam = np.zeros_like(f, dtype=complex)
    for n in range(len(f)):
        if same_ref:
            M1 = np.array([[A1[n], B1[n]], [C1[n], A1[n]]])
            M2 = np.array([[A2[n], B2[n]], [C2[n], A2[n]]])
            ev = np.linalg.eigvals(M2 @ np.linalg.inv(M1))
        else:
            T1 = np.array([[(a21[n] ** 2 - a11[n] ** 2) / a21[n], a11[n] / a21[n]], [-a11[n] / a21[n], 1.0 / a21[n]]])
            T2 = np.array([[(b21[n] ** 2 - b11[n] ** 2) / b21[n], b11[n] / b21[n]], [-b11[n] / b21[n], 1.0 / b21[n]]])
            ev = np.linalg.eigvals(T2 @ np.linalg.inv(T1))
        ref = np.exp(-1j * np.sqrt(max(ee_pd[n], 1.0)) * om[n] / C0 * dL)
        lam[n] = ev[np.argmin(np.abs(ev - ref))]

    beta = -np.unwrap(np.angle(lam)) / dL
    alpha = -np.log(np.abs(lam)) / dL
    gam = alpha + 1j * beta
    ee_eig = (beta * C0 / om) ** 2

    def z0_set(B, C, L):
        sh = np.sinh(gam * L)
        return B / sh, sh / C, np.sqrt(B / C), np.abs(np.sin(beta * L))

    ZB1, ZC1, ZS1, g1 = z0_set(B1, C1, L1)
    ZB2, ZC2, ZS2, g2 = z0_set(B2, C2, L2)
    return {
        "f": f,
        "dL": dL,
        "gam": gam,
        "alpha": alpha,
        "beta": beta,
        "ee_pd": ee_pd,
        "ee_eig": ee_eig,
        "ZB1": ZB1,
        "ZB2": ZB2,
        "ZC1": ZC1,
        "ZC2": ZC2,
        "ZS1": ZS1,
        "ZS2": ZS2,
        "g1": g1,
        "g2": g2,
        "A1": A1,
        "A2": A2,
    }


def run_self_test():
    """Verify two-length extraction on a synthetic line with shunt port parasitics."""
    f = np.linspace(0.5e9, 6.0e9, 221)
    om = 2.0 * np.pi * f
    ee_true = 2.85
    z0_true = 105.0
    alpha_true = 0.05
    cp_true = 45e-15
    zref = 90.0
    L1, L2 = 0.020, 0.040
    gam_true = alpha_true + 1j * (om / C0) * np.sqrt(ee_true)

    def synth_s(L):
        ch = np.cosh(gam_true * L)
        sh = np.sinh(gam_true * L)
        Y = 1j * om * cp_true
        A = ch + z0_true * sh * Y
        B = z0_true * sh
        C = (sh / z0_true) + 2.0 * Y * ch + z0_true * sh * (Y**2)
        return abcd_to_s(A, B, C, zref)

    a11, a21 = synth_s(L1)
    b11, b21 = synth_s(L2)
    res = extract_two_length(f, a11, a21, L1, b11, b21, L2, zref)
    band = (f >= 0.5e9) & (f <= 3.0e9)
    ee_pd_m = float(np.mean(res["ee_pd"][band]))
    ee_eg_m = float(np.mean(res["ee_eig"][band]))
    zb1_m = float(np.mean(np.real(res["ZB1"][band & (res["g1"] > 0.3)])))
    zb2_m = float(np.mean(np.real(res["ZB2"][band & (res["g2"] > 0.3)])))
    zb = 0.5 * (zb1_m + zb2_m)
    Y1 = (res["A1"] - np.cosh(res["gam"] * L1)) / (zb * np.sinh(res["gam"] * L1))
    cp_est = float(np.mean((np.imag(Y1) / om)[band & (res["g1"] > 0.3)]))

    assert abs(ee_eg_m - ee_true) < 1e-4, f"ee_eig {ee_eg_m} != {ee_true}"
    assert abs(zb1_m - z0_true) < 1e-2 and abs(zb2_m - z0_true) < 1e-2, f"ZB {zb1_m}/{zb2_m} != {z0_true}"
    assert abs(cp_est - cp_true) < 0.5e-15, f"Cp {cp_est*1e15} != {cp_true*1e15}"
    print(
        f"SELF-TEST PASS: ee_eig={ee_eg_m:.6f} (hedef {ee_true}), "
        f"ee_pd={ee_pd_m:.6f}, Z0_B={zb1_m:.4f}/{zb2_m:.4f} (hedef {z0_true}), "
        f"Cp={cp_est*1e15:.3f} fF (hedef {cp_true*1e15:.1f})"
    )


def main():
    ap = argparse.ArgumentParser(description="Iki uzunluk de-embedding ve hat parametresi cikarimi")
    ap.add_argument("in1", nargs="?", help="Kisa hat: result.mat, sim klasoru, veya .s2p")
    ap.add_argument("in2", nargs="?", help="Uzun hat: result.mat, sim klasoru, veya .s2p")
    ap.add_argument("--L1", type=float, default=None, help="in1 uzunlugu [mm] (.s2p icin zorunlu)")
    ap.add_argument("--L2", type=float, default=None, help="in2 uzunlugu [mm] (.s2p icin zorunlu)")
    ap.add_argument("--fmin", type=float, default=0.5e9, help="Ortalama alt frekansi [Hz]")
    ap.add_argument("--fmax", type=float, default=3.0e9, help="Ortalama ust frekansi [Hz]")
    ap.add_argument("--ref-ee", type=float, default=None, help="Referans eps_eff (yuzde fark icin)")
    ap.add_argument("--ref-z0", type=float, default=None, help="Referans Z0 [ohm] (yuzde fark icin)")
    ap.add_argument("--npz", default="", help="Opsiyonel .npz cikti yolu")
    ap.add_argument("--plot", default="", help="Opsiyonel .png grafik cikti yolu")
    ap.add_argument("--self-test", action="store_true", help="Sentetik hat dogrulamasini calistir")
    args = ap.parse_args()

    if args.self_test:
        run_self_test()
        if not args.in1:
            return

    if not args.in1 or not args.in2:
        ap.error("in1 ve in2 gerekli (ya da --self-test kullanin)")

    f, a11, a21, R1, L1 = load_input(args.in1, args.L1)
    f2, b11, b21, R2, L2 = load_input(args.in2, args.L2)
    assert np.allclose(f, f2), "Frekans izgarasi uyusmuyor"

    res = extract_two_length(f, a11, a21, L1, b11, b21, L2, R1, R2)
    band = (f >= args.fmin) & (f <= args.fmax)
    i1 = int(np.argmin(np.abs(f - 1e9)))
    i3 = int(np.argmin(np.abs(f - 3e9)))
    i6 = int(np.argmin(np.abs(f - 6e9)))

    def avg(v, ok=None):
        m = band if ok is None else (band & ok)
        return float(np.mean(np.real(v[m]))), int(m.sum())

    pct_s = lambda v, ref: "" if ref is None else f" ({100.0*(v/ref-1.0):+.2f} %)"
    ref_str = (
        f"{np.real(R1):g} ohm"
        if np.ndim(R1) == 0 and np.ndim(R2) == 0 and abs(R1 - R2) < 1e-6
        else f"ZL(f) ort {avg(np.atleast_1d(R1))[0]:.2f}/{avg(np.atleast_1d(R2))[0]:.2f} ohm"
    )

    print(
        f"===== iki uzunluk: {args.in1} (L1={L1*1e3:g}) / {args.in2} (L2={L2*1e3:g}), "
        f"dL = {(L2-L1)*1e3:g} mm, ref R = {ref_str} ====="
    )
    if args.ref_ee is not None or args.ref_z0 is not None:
        print(f"referans: eps_eff {args.ref_ee}, Z0 {args.ref_z0} ohm")
    e_pd, _ = avg(res["ee_pd"])
    e_eg, _ = avg(res["ee_eig"])
    print(
        f"eps_eff faz farki : {args.fmin/1e9:g}-{args.fmax/1e9:g} ort {e_pd:.4f}{pct_s(e_pd, args.ref_ee)} | "
        f"@1/3/6 GHz {res['ee_pd'][i1]:.4f} / {res['ee_pd'][i3]:.4f} / {res['ee_pd'][i6]:.4f}"
    )
    print(
        f"eps_eff ozdeger   : {args.fmin/1e9:g}-{args.fmax/1e9:g} ort {e_eg:.4f}{pct_s(e_eg, args.ref_ee)} | "
        f"@1/3/6 GHz {res['ee_eig'][i1]:.4f} / {res['ee_eig'][i3]:.4f} / {res['ee_eig'][i6]:.4f}"
    )
    print(f"alpha (ozdeger)   : {args.fmin/1e9:g}-{args.fmax/1e9:g} ort {avg(res['alpha'])[0]:.3f} Np/m")

    for lab, Z1, Z2, ok1, ok2 in [
        ("Z0_B (sont port modeli)", res["ZB1"], res["ZB2"], res["g1"] > 0.3, res["g2"] > 0.3),
        ("Z0_C (seri port modeli)", res["ZC1"], res["ZC2"], res["g1"] > 0.3, res["g2"] > 0.3),
        ("Z0_sym (port dahil)    ", res["ZS1"], res["ZS2"], None, None),
    ]:
        m1, n1 = avg(Z1, ok1)
        m2, n2 = avg(Z2, ok2)
        print(
            f"{lab}: L1 ort {m1:.2f}{pct_s(m1, args.ref_z0)} ({n1} nokta) @1GHz {np.real(Z1[i1]):.2f} | "
            f"L2 ort {m2:.2f}{pct_s(m2, args.ref_z0)} ({n2} nokta) @1GHz {np.real(Z2[i1]):.2f} | L2-L1 {m2-m1:+.2f}"
        )

    om = 2.0 * np.pi * f
    zb = avg(res["ZB2"], res["g2"] > 0.3)[0]
    Y1 = (res["A1"] - np.cosh(res["gam"] * L1)) / (zb * np.sinh(res["gam"] * L1))
    Y2 = (res["A2"] - np.cosh(res["gam"] * L2)) / (zb * np.sinh(res["gam"] * L2))
    Cp1 = np.imag(Y1) / om
    Cp2 = np.imag(Y2) / om
    print(
        f"sont port elemani (Z0={zb:.2f}): C_p = Im(Y)/omega, ort L1 {avg(Cp1, res['g1']>0.3)[0]*1e15:.1f} fF, "
        f"L2 {avg(Cp2, res['g2']>0.3)[0]*1e15:.1f} fF; Re(Y) ort L1 {avg(np.real(Y1), res['g1']>0.3)[0]*1e3:.3f} mS, "
        f"L2 {avg(np.real(Y2), res['g2']>0.3)[0]*1e3:.3f} mS"
    )

    if args.npz:
        os.makedirs(os.path.dirname(args.npz) or ".", exist_ok=True)
        np.savez(
            args.npz,
            f=f,
            ee_pd=res["ee_pd"],
            ee_eig=res["ee_eig"],
            alpha=res["alpha"],
            ZB1=res["ZB1"],
            ZB2=res["ZB2"],
            ZC1=res["ZC1"],
            ZC2=res["ZC2"],
            ZS1=res["ZS1"],
            ZS2=res["ZS2"],
        )

    if args.plot:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        os.makedirs(os.path.dirname(args.plot) or ".", exist_ok=True)
        fig, ax = plt.subplots(2, 1, figsize=(8, 7), sharex=True)
        ax[0].plot(f / 1e9, res["ee_pd"], label="faz farki L2-L1")
        ax[0].plot(f / 1e9, res["ee_eig"], "--", label="ozdeger")
        if args.ref_ee is not None:
            ax[0].axhline(args.ref_ee, color="k", ls=":", label=f"ref {args.ref_ee}")
        ax[0].set_ylabel("eps_eff")
        ax[0].legend()
        ax[0].grid()
        for Z, s, lab in [
            (res["ZB1"], "-", "Z0_B L1"),
            (res["ZB2"], "-", "Z0_B L2"),
            (res["ZC1"], "--", "Z0_C L1"),
            (res["ZC2"], "--", "Z0_C L2"),
            (res["ZS1"], ":", "Z0_sym L1"),
            (res["ZS2"], ":", "Z0_sym L2"),
        ]:
            ax[1].plot(f / 1e9, np.real(Z), s, label=lab)
        if args.ref_z0 is not None:
            ax[1].axhline(args.ref_z0, color="k", ls=":", label=f"ref {args.ref_z0}")
        ax[1].set_ylabel("Z0 [ohm]")
        ax[1].set_xlabel("GHz")
        ax[1].legend(ncol=2, fontsize=8)
        ax[1].grid()
        fig.suptitle(f"{args.in1} / {args.in2}")
        fig.tight_layout()
        fig.savefig(args.plot, dpi=110)
        print("grafik:", args.plot)


if __name__ == "__main__":
    main()
