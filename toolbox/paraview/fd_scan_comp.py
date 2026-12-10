"""fd_scan_comp.py -- T-023 (Karar 18:30): isaretli E bileseni (Ex/Ey/Ez) istatistigi; simetrik ayrisan renk olcegi icin.
Kullanim: "C:/Program Files/ParaView 6.0.1/bin/pvpython.exe" toolbox/paraview/fd_scan_comp.py <cikis.json> <tmax_ns> <dt1> <sim1> [<dt2> <sim2> ...]
Her dizin ve duzlem (Et_xy, Et_yz) icin t <= tmax karelerde |Ex|, |Ey|, |Ez| maks ve %99 / %99.5 / %99.9 dilimleri, kare basina maks |Ez|."""

SKILL_VERSION = "3.0.0"
import sys, os, re, glob, json
import numpy as np
from vtkmodules.vtkIOXML import vtkXMLRectilinearGridReader
from vtkmodules.util.numpy_support import vtk_to_numpy

out, tmax = sys.argv[1], float(sys.argv[2]); rest = sys.argv[3:]
res = {}; pool = {'xy': [], 'yz': []}
for dt, d in zip(rest[0::2], rest[1::2]):
    dt = float(dt); res[d] = {}
    for nm in ('Et_xy', 'Et_yz'):
        fs = glob.glob(os.path.join(d, nm + '_*.vtr')); st = lambda f: int(re.findall(r'_(\d+)\.vtr$', f)[0])
        fs = [f for f in sorted(fs, key=st) if st(f) * dt * 1e9 <= tmax]
        acc = []; fmx = []
        for i, f in enumerate(fs):
            r = vtkXMLRectilinearGridReader(); r.SetFileName(f); r.Update()
            E = vtk_to_numpy(r.GetOutput().GetPointData().GetArray('E-Field')).reshape(-1, 3)
            fmx.append(float(np.abs(E[:, 2]).max()))
            if i % 3 == 0: acc.append(np.abs(E))
        A = np.concatenate(acc); key = nm[3:]; pool[key].append(A)
        res[d][nm] = {'n': len(fs), 'frame_max_absEz': fmx,
                      **{c: {'max': float(A[:, k].max()), 'p99': float(np.percentile(A[:, k], 99)), 'p995': float(np.percentile(A[:, k], 99.5)),
                             'p999': float(np.percentile(A[:, k], 99.9))} for k, c in enumerate(('Ex', 'Ey', 'Ez'))}}
        print(d.split('/')[-1][:40], nm, len(fs), 'kare |', ' | '.join(f"{c} maks {res[d][nm][c]['max']:.3g} p99 {res[d][nm][c]['p99']:.3g} p99.9 {res[d][nm][c]['p999']:.3g}" for c in ('Ex', 'Ey', 'Ez')), flush=True)
for key in ('xy', 'yz'):
    A = np.concatenate(pool[key])
    res['ortak_' + key] = {c: {'max': float(A[:, k].max()), 'p99': float(np.percentile(A[:, k], 99)), 'p995': float(np.percentile(A[:, k], 99.5)), 'p999': float(np.percentile(A[:, k], 99.9))} for k, c in enumerate(('Ex', 'Ey', 'Ez'))}
    print('ortak', key, ' | '.join(f"{c} p99 {res['ortak_'+key][c]['p99']:.3g} p99.5 {res['ortak_'+key][c]['p995']:.3g} p99.9 {res['ortak_'+key][c]['p999']:.3g} maks {res['ortak_'+key][c]['max']:.3g}" for c in ('Ex', 'Ey', 'Ez')))
json.dump(res, open(out, 'w'), indent=1)
