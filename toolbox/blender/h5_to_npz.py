"""openEMS HDF5 alan dokumu (tek duzlem, E(t)) + kicad2csx model JSON -> .npz (Blender yalniz bunu okur).
Kullanim: uv run --no-project --with h5py --with numpy python toolbox/blender/h5_to_npz.py DUMP.h5 OUT.npz [MODEL.json]
npz: t_s (N), x_mm (nx), y_mm (ny), z_mm, Emag (N, ny, nx) float32 V/m, Ez (N, ny, nx) float32,
     varsa geometri: poly_xy (M,2) mm, poly_off (K+1), poly_layer (K: 0 F.Cu, 1 B.Cu), poly_net (K: 0 GND, 1 sinyal), poly_kind (K: 0 zone, 1 iz/pad),
     via_xyr (V,3) mm, via_net (V), bbox (4), h_mm."""

SKILL_VERSION = "3.0.0"
import sys, json, numpy as np, h5py
h5, out = sys.argv[1], sys.argv[2]
f = h5py.File(h5, 'r')
m = f['Mesh']; x, y, z = [np.array(m[k]) * 1e3 for k in ('x', 'y', 'z')]   # openEMS dokumu m -> mm
td = f['FieldData/TD']; keys = sorted(td.keys(), key=lambda k: td[k].attrs['time'][0])
t = np.array([td[k].attrs['time'][0] for k in keys])
E = np.stack([np.array(td[k])[:, 0] for k in keys]).astype(np.float32)   # (N, 3, ny, nx)
D = dict(t_s=t, x_mm=x, y_mm=y, z_mm=z, Emag=np.sqrt((E ** 2).sum(1)), Ez=E[:, 2])
if len(sys.argv) > 3:
    M = json.load(open(sys.argv[3]))
    xy, off, lay, net, kind = [], [0], [], [], []
    for o in M['polygons']:
        if o['layer'] not in ('F.Cu', 'B.Cu'): continue
        xy += o['pts']; off.append(len(xy)); lay.append(0 if o['layer'] == 'F.Cu' else 1)
        net.append(0 if o['net'] == 'GND' else 1); kind.append(0 if o['kind'] == 'zone' else 1)
    D.update(poly_xy=np.array(xy, float), poly_off=np.array(off), poly_layer=np.array(lay), poly_net=np.array(net),
             poly_kind=np.array(kind), via_xyr=np.array([[v['x'], v['y'], v['r_pad']] for v in M['vias']], float),
             via_net=np.array([0 if v['net'] == 'GND' else 1 for v in M['vias']]), bbox=np.array(M['bbox'], float),
             h_mm=float(max(s.get('z1', 0) for s in M['stackup'])))
np.savez_compressed(out, **D)
A = D['Emag']
print(f'kare {len(t)}, t {t[0]*1e9:.3f}-{t[-1]*1e9:.3f} ns, dt {np.diff(t).mean()*1e12:.1f} ps; izgara {len(x)} x {len(y)} (x {x[0]:.2f}-{x[-1]:.2f}, y {y[0]:.2f}-{y[-1]:.2f} mm, z {z[0]:.3f} mm); '
      f'|E| maks {A.max():.4g} V/m (kare {int(A.reshape(len(t), -1).max(1).argmax())}), %99.9 {np.percentile(A, 99.9):.4g}, %50 {np.median(A):.3g}; '
      + (f"poligon {len(D['poly_off'])-1}, via {len(D['via_xyr'])}" if 'poly_off' in D else 'geometri yok'))
