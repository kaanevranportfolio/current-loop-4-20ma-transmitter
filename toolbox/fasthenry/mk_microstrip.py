"""FastHenry girdi uretici: T-003 mikroseridi (w 2.9, h 1.51 mm, bakir 35 um) duzlem ustunde,
iz uzak ucta duzleme kisa devre, port yakin ucta (iz -> duzlem). Koordinator, 2026-12-01.
Kullanim: python mk_microstrip.py L seg1 seg2 nwinc [fmin fmax ndec]  -> ms_<L>.inp
Linux'ta (FastHenry2 kaynak, -fcommon ile derlendi) 100 MHz'te dogrulandi:
  L20 6.136 nH, L40 12.190 nH -> L' = 302.6 nH/m (seg2 40/80/120: 302.7/302.8/302.5)
  Referans: xs2d 306.0 nH/m (sifir kalinlik), openEMS T-003 Z0*sqrt(eps_eff)/c 305.8 nH/m.
"""

SKILL_VERSION = "3.0.0"
import sys
L = float(sys.argv[1]); seg1 = int(sys.argv[2]); seg2 = int(sys.argv[3]); nw = int(sys.argv[4])
fmin, fmax, ndec = (sys.argv[5:8] if len(sys.argv) >= 8 else ('1e8', '1e8', '1'))
h, t, w, W = 1.51, 0.035, 2.9, 20.0
s = f"""* microstrip over plane L={L}
.units mm
.default sigma=5.8e4
g1 x1=0 y1={-W/2} z1=0 x2={L} y2={-W/2} z2=0 x3={L} y3={W/2} z3=0
+ thick={t} seg1={seg1} seg2={seg2}
+ nin (0,0,0)
+ nout ({L},0,0)
N1 x=0 y=0 z={h+t/2}
N2 x={L} y=0 z={h+t/2}
E1 N1 N2 w={w} h={t} nwinc={nw} nhinc=1
.equiv N2 nout
.external N1 nin
.freq fmin={fmin} fmax={fmax} ndec={ndec}
.end
"""
open(f'ms_{int(L)}.inp', 'w').write(s)
