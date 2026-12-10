"""Kalibrasyon ve T-011/T-013 hibrit kesit ornegi. Calistir: uv run --no-project --with scikit-fem --with scipy python toolbox/xs2d/kalibrasyon.py"""

SKILL_VERSION = "3.0.0"
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xs2d import solve, reduce_ref, modes, C0L
np.set_printoptions(precision=4, suppress=True)
w, s, h, gw = 0.2, 0.2, 1.6, 4.0; a = w/2; b = a + s; hm = 0.002
tr = ('iz', h, -a, a); gL = ('solY', h, -b-gw, -b); gR = ('sagY', h, b, b+gw); bot = ('alt', 0.0, -b-gw-0.5, b+gw+0.5)
def z0e(C, C0): return 1/(C0L*np.sqrt(C*C0)), C/C0
r = solve([tr, bot], hmin=hm); C,_ = reduce_ref(r['C'],1); C0,_ = reduce_ref(r['C0'],1)
print("Mikroserit      Z0 %.2f eps %.4f  (ref D02 144.51 / 2.982)" % z0e(C[0,0], C0[0,0]))
r = solve([tr, gL, gR, bot], hmin=hm)
C,_ = reduce_ref(r['C'],3,merge=[(1,2,3)]); C0,_ = reduce_ref(r['C0'],3,merge=[(1,2,3)])
print("CPWG bagli      Z0 %.2f eps %.4f  (ref Qucs 88.21 / 2.7596)" % z0e(C[0,0], C0[0,0]))
C,_ = reduce_ref(r['C'],3); C0,_ = reduce_ref(r['C0'],3); ee, Zc, Zk = modes(C, C0)
v, I, _ = Zk[0]
print("CPWG yuzer      mod eps", ee, " CPW-tanimi Z %.2f (ref openEMS 88.1)" % ((v[0]-(v[1]+v[2])/2)/I[0]))
rh = solve([tr, gR, bot], hmin=hm, extra_keys=[-b, -b-gw])
C,_ = reduce_ref(rh['C'],2); C0,_ = reduce_ref(rh['C0'],2); ee, Zc, Zk = modes(C, C0)
v, I, _ = Zk[0]
print("Hibrit yuzer    mod eps", ee, " ana mod Z(iz->yan) %.2f  Z(iz->alt) %.2f" % ((v[0]-v[1])/I[0], v[0]/I[0]))
C,_ = reduce_ref(rh['C'],2,merge=[(1,2)]); C0,_ = reduce_ref(rh['C0'],2,merge=[(1,2)])
print("Hibrit bagli    Z0 %.2f eps %.4f" % z0e(C[0,0], C0[0,0]))
