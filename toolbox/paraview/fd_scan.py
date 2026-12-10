"""fd_scan.py -- T-023: openEMS VTK E(t) dokumlerinden (Et_xy_*.vtr, Et_yz_*.vtr) |E| istatistigi; ortak renk olcegi icin.
Kullanim (pvpython, GUI yok):
  "C:/Program Files/ParaView 6.0.1/bin/pvpython.exe" toolbox/paraview/fd_scan.py <cikis.json> <sim_dir1> [<sim_dir2> ...]
Cikti: her dizin ve duzlem icin kare sayisi, zaman adimi numaralari, kare basina maks |E|, tum karelerde maks ve
%99.9 / %99 dilimi (PML disi dokum kutusu); hepsi icin ortak maks ve %99.9 dilimi."""

SKILL_VERSION = "3.0.0"
import sys, os, re, glob, json
import numpy as np
from vtkmodules.vtkIOXML import vtkXMLRectilinearGridReader
from vtkmodules.util.numpy_support import vtk_to_numpy

def frames(d, nm):
    fs = glob.glob(os.path.join(d, nm + '_*.vtr'))
    key = lambda f: int(re.findall(r'_(\d+)\.vtr$', f)[0])
    return sorted(fs, key=key), [key(f) for f in sorted(fs, key=key)]

def emag(f):
    r = vtkXMLRectilinearGridReader(); r.SetFileName(f); r.Update(); o = r.GetOutput()
    pd = o.GetPointData(); a = pd.GetArray(0)
    E = vtk_to_numpy(a).reshape(-1, 3)
    return np.sqrt((E**2).sum(1)), pd.GetArrayName(0)

out, dirs = sys.argv[1], sys.argv[2:]
res = {'dirs': {}}; allv = []
for d in dirs:
    res['dirs'][d] = {}
    for nm in ('Et_xy', 'Et_yz'):
        fs, steps = frames(d, nm)
        if not fs: res['dirs'][d][nm] = {'n': 0}; continue
        mx = []; samp = []
        for i, f in enumerate(fs):
            m, an = emag(f); mx.append(float(m.max()))
            if i % 4 == 0: samp.append(m)
        s = np.concatenate(samp); allv.append(s)
        res['dirs'][d][nm] = {'n': len(fs), 'array': an, 'step0': steps[0], 'step1': steps[-1],
                              'dstep': int(np.median(np.diff(steps))) if len(steps) > 1 else 0,
                              'max': max(mx), 'p999': float(np.percentile(s, 99.9)), 'p99': float(np.percentile(s, 99)),
                              'frame_max': mx, 'bytes': int(sum(os.path.getsize(f) for f in fs))}
        print(f"{d} {nm}: {len(fs)} kare, adim {steps[0]}..{steps[-1]} (aralik {res['dirs'][d][nm]['dstep']}), dizi '{an}', "
              f"maks {max(mx):.4g}, %99.9 {res['dirs'][d][nm]['p999']:.4g}, %99 {res['dirs'][d][nm]['p99']:.4g} V/m, "
              f"{res['dirs'][d][nm]['bytes']/1e6:.1f} MB", flush=True)
a = np.concatenate(allv)
res['all'] = {'max': float(a.max()), 'p999': float(np.percentile(a, 99.9)), 'p99': float(np.percentile(a, 99))}
print(f"ortak: maks {res['all']['max']:.4g}, %99.9 {res['all']['p999']:.4g}, %99 {res['all']['p99']:.4g} V/m")
json.dump(res, open(out, 'w'), indent=1)
