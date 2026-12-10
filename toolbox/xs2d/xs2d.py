"""xs2d.py -- 2B quasi-statik hat kesiti cozucusu (scikit-fem, P1 ucgen). Koordinator, 2026-12-01.

Kullanim (yalniz uv):
    uv run --no-project --with scikit-fem --with scipy python toolbox/xs2d/kalibrasyon.py
Iletkenler sifir kalinlikli serit (z sabit, y0..y1); dielektrik dilim 0<z<h; dis sinir Neumann.
Cikti: Maxwell kapasite matrisi (C, C0) -> referansa indirgenmis C -> mod eps_eff, Zc matrisi,
mod gerilim/akim vektorleri.

SINIRLAR: yalniz boyunca degismeyen duz hat kesiti (2B); quasi-statik (dispersiyon yok);
kayip yok; bakir sifir kalinlik; port, uc, via, donus, pad gibi 3B sureksizlik YOK (onlar openEMS).
Mod guc paylari icin port = ideal akim enjeksiyonu varsayimi [A].
Kalibrasyon (hmin 0.002 mm): CPWG bagli 87.7 ohm / 2.760 (Qucs 88.21 / 2.7596), mikroserit 145.0
(D02 144.5), CPWG yuzer CPW-tanimi 88.2 / 2.754 (openEMS T-010 88.1 / 2.742). Mesh incelince Z0
teoriye yaklasir (hmin 0.004/0.002/0.001: 87.26/87.68/87.83).
"""

SKILL_VERSION = "3.0.0"
import numpy as np, scipy.sparse.linalg as spla
from scipy.linalg import sqrtm, eig
from skfem import MeshTri, Basis, ElementTriP1, BilinearForm
from skfem.helpers import dot, grad

EPS0 = 8.854187817e-12
C0L = 299792458.0

def graded(keys, lo, hi, hmin, hmax, g=1.12):
    """1B izgara: anahtar noktalarda hmin, uzaklastikca g oraninda buyur, en fazla hmax."""
    keys = np.array(sorted(set([lo, hi] + list(keys))))
    xs = [lo]; x = lo
    while x < hi:
        d = np.min(np.abs(keys - x))
        # yerel hucre: hmin*g^n ~ hmin + (g-1)*d
        h = min(hmax, hmin + (g - 1.0) * d)
        # anahtar noktayi atlama
        nxt = keys[keys > x + 1e-12]
        if len(nxt) and x + h > nxt[0] - 0.3 * h:
            x = nxt[0]
        else:
            x = x + h
        xs.append(min(x, hi))
    return np.unique(np.round(np.array(xs), 9))

def solve(conductors, h=1.6, er=4.5, slab=(-4.8, 4.8), box=(-40, 40, -30, 40),
          hmin=0.004, hmax=1.5, g=1.12, extra_keys=()):
    """conductors: list of (name, z, y0, y1). Ilk iletken listedeki sirayla.
    Doner: C (dielektrikli), C0 (hava), names. Maxwell kapasite matrisi (dis sinir Neumann)."""
    ykeys = list(extra_keys) + [slab[0], slab[1]]
    zkeys = [0.0, h]
    for _, z, y0, y1 in conductors:
        ykeys += [y0, y1]; zkeys.append(z)
    y = graded(ykeys, box[0], box[1], hmin, hmax, g)
    z = graded(zkeys, box[2], box[3], hmin, hmax, g)
    m = MeshTri.init_tensor(y, z)
    basis = Basis(m, ElementTriP1())
    # eleman eps
    cy, cz = m.p[:, m.t].mean(axis=1)
    diel = (cz > 0) & (cz < h) & (cy > slab[0]) & (cy < slab[1])
    out = {}
    for tag, epsr in (('C', er), ('C0', 1.0)):
        ev = np.where(diel, epsr, 1.0)
        @BilinearForm
        def a(u, v, w):
            return w['ep'] * dot(grad(u), grad(v))
        from skfem import ElementTriP0
        b0 = Basis(m, ElementTriP0())
        epf = b0.interpolate(ev)
        K = a.assemble(basis, ep=epf)
        # iletken dugumleri
        P = m.p
        cnod = []
        for _, zc, y0, y1 in conductors:
            sel = np.where((np.abs(P[1] - zc) < 1e-9) & (P[0] >= y0 - 1e-9) & (P[0] <= y1 + 1e-9))[0]
            cnod.append(sel)
        alld = np.concatenate(cnod)
        free = np.setdiff1d(np.arange(P.shape[1]), alld)
        Kff = K[free][:, free].tocsc()
        lu = spla.splu(Kff)
        n = len(conductors)
        Cm = np.zeros((n, n))
        for j in range(n):
            u = np.zeros(P.shape[1]); u[cnod[j]] = 1.0
            rhs = -K[free][:, alld] @ u[alld]
            u[free] = lu.solve(rhs)
            r = K @ u
            for i in range(n):
                Cm[i, j] = EPS0 * r[cnod[i]].sum()
        out[tag] = Cm
    out['nodes'] = P.shape[1]
    return out

def reduce_ref(Cm, ref, merge=()):
    """Maxwell C (n x n) -> referans iletkene gore (n-1)x(n-1). merge: ayni potansiyele baglanacak grup listeleri (indeks)."""
    n = Cm.shape[0]
    # birlestirme: grup -> tek iletken (satir/sutun topla)
    groups = [[i] for i in range(n)]
    for grp in merge:
        keep = grp[0]
        for k in grp[1:]:
            groups[keep] += groups[k]; groups[k] = []
    groups = [gp for gp in groups if gp]
    T = np.zeros((n, len(groups)))
    for j, gp in enumerate(groups):
        T[gp, j] = 1
    Cg = T.T @ Cm @ T
    # referans grubu
    rj = [j for j, gp in enumerate(groups) if ref in gp][0]
    idx = [j for j in range(len(groups)) if j != rj]
    return Cg[np.ix_(idx, idx)], [groups[j] for j in idx]

def modes(C, C0):
    L = np.linalg.inv(C0) / C0L**2
    LC = L @ C
    w, V = eig(LC)
    w = np.real(w); V = np.real(V)
    o = np.argsort(w); w = w[o]; V = V[:, o]
    eeff = w * C0L**2
    Zc = np.real(sqrtm(LC)) @ np.linalg.inv(C)
    # mod empedansi: mod gerilim vektoru V_k, akim I_k = Zc^-1 V_k ; Z_k(guc) = |V|^2/(V.I) icin iz iletkeni (0) tanimi: V_k[0]/I_k[0]
    Zk = []
    for k in range(len(w)):
        v = V[:, k] / V[np.argmax(np.abs(V[:, k])), k]
        I = np.linalg.solve(Zc, v)
        Zk.append((v, I, v @ v / (v @ I)))
    return eeff, Zc, Zk
