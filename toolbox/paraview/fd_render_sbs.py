"""fd_render_sbs.py -- T-023 Karar 18:30: TEK yan yana video karesi (sol 'once', sag 'sonra'), perspektifli 3B, ParaView (pvbatch, GUI yok).
Her panel: kart x = x_yz'de (cit via'lari arasi) kesilmis gibi; ust duzlem (z = bakirin hemen ustu) x <= x_yz yarisi ve y-z kesit yuzu
(z <= ZCUT). Renk: E'nin z bileseni Ez [V/m], ayrisan 'Blue Orange (divergent)', SIMETRIK ve iki panelde AYNI sabit skala (+-lim).
Kamera iki panelde ayni (konum/odak ayni, mm). Panel basligi + log'dan okunan Zdiff/Sdd11/Sdd21 @2 GHz (elle yazilmaz). Zaman etiketi.
Kenar yumusatma: kare 2x cozunurlukte (3840x2160) render edilir, 2x2 kutu ortalamasiyla 1920x1080'e indirilir (supersample).
Zaman: ortak izgara t_k = k * dt_sag (sag modelin dokum araligi); sol model icin en yakin dokum karesi (fark <= yarim aralik).
Kullanim:
  pvbatch --force-offscreen-rendering toolbox/paraview/fd_render_sbs.py --cfg <json> --out <klasor> --name <ad> [--tmax 2.2] [--only 0.66] [--mesh] [--cover]
cfg: {"lim": 0.25, "models": [{"sim":..,"geom":..,"log":..,"dt":..,"title":..}, {...}]} (0 = sol/once, 1 = sag/sonra)
Cikti: <out>/frames_<ad>/f_NNNN.png (1920x1080) ya da --only ile tek PNG <out>/<ad>_t<ns>[_mesh|_kapak].png"""

SKILL_VERSION = "3.0.0"
import sys, os, re, glob, json, argparse
import numpy as np
from paraview.simple import *
from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
from vtkmodules.vtkIOImage import vtkPNGWriter
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk

ap = argparse.ArgumentParser()
ap.add_argument('--cfg', required=True); ap.add_argument('--out', required=True); ap.add_argument('--name', required=True)
ap.add_argument('--tmax', type=float, default=2.2); ap.add_argument('--only', type=float, default=None)
ap.add_argument('--mesh', action='store_true'); ap.add_argument('--cover', action='store_true')
A = ap.parse_args(); C = json.load(open(A.cfg)); LIM = float(C['lim'])
S = 2; PW, PH = 960 * S, 1080 * S          # panel boyu (2x)
ZCUT = 3.0                                 # kesit yuzu z ust siniri [mm]

def series(sim, nm):
    st = lambda f: int(re.findall(r'_(\d+)\.vtr$', f)[0])
    fs = sorted(glob.glob(os.path.join(sim, nm + '_*.vtr')), key=st); return fs, np.array([st(f) for f in fs])
M = []
for m in C['models']:
    fxy, sxy = series(m['sim'], 'Et_xy'); fyz, syz = series(m['sim'], 'Et_yz'); assert (sxy == syz).all()
    m.update(fxy=fxy, fyz=fyz, t=sxy * m['dt'] * 1e9, G=json.load(open(m['geom'])))
    L = open(m['log'], encoding='utf-8', errors='replace').read()
    m2 = re.search(r'f = 2 GHz: Sdd11 (-?[\d.]+) dB, Sdd21 (-?[\d.]+) dB', L); mz = re.search(r'Zsym \(port dahil\) 0\.5-3 GHz ort ([\d.]+) ohm', L)
    m['nums'] = dict(Sdd11=float(m2.group(1)), Sdd21=float(m2.group(2)), Zsym=float(mz.group(1))); M.append(m)
tg = M[1]['t'][M[1]['t'] <= A.tmax + 1e-9]                                   # ortak izgara (sag modelin dokumleri)
if A.only is not None: tg = np.array([tg[np.argmin(np.abs(tg - A.only))]])
sel = [[int(np.argmin(np.abs(m['t'] - t))) for t in tg] for m in M]
dtmis = max(abs(M[0]['t'][sel[0][k]] - tg[k]) for k in range(len(tg))) * 1e3
print(f'{len(tg)} kare, t {tg[0]:.3f}..{tg[-1]:.3f} ns; sol model zaman farki maks {dtmis:.2f} ps', flush=True)

lut = GetColorTransferFunction('Ez')   # ayrisan mavi - acik gri - turuncu (uclar parlak; 'Blue Orange (divergent)' on ayari uclarda koyulasiyor)
lut.ColorSpace = 'Lab'; lut.AutomaticRescaleRangeMode = 'Never'
lut.RGBPoints = [-LIM, 0.10, 0.35, 0.85, -LIM / 2, 0.45, 0.65, 0.95, 0.0, 0.92, 0.92, 0.92, LIM / 2, 0.98, 0.70, 0.40, LIM, 0.90, 0.40, 0.05]

def mm(src):
    tr = Transform(Input=src); tr.Transform = 'Transform'; tr.Transform.Scale = [1000.0] * 3; return tr
def clip(src, origin, normal):
    c = Clip(Input=src); c.ClipType = 'Plane'; c.ClipType.Origin = origin; c.ClipType.Normal = normal; c.Invert = 1
    try: c.Crinkleclip = 0
    except Exception: pass
    return c
def box(v, x0, x1, y0, y1, z0, z1, color, rep='Surface', op=1.0, lw=2.0):
    b = Box(XLength=max(x1 - x0, 1e-4), YLength=max(y1 - y0, 1e-4), ZLength=max(z1 - z0, 1e-4), Center=[(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    d = Show(b, v); d.SetRepresentationType(rep); d.AmbientColor = color; d.DiffuseColor = color; d.Opacity = op; d.LineWidth = lw * S; return d

V = []; TT = []
for i, m in enumerate(M):
    G = m['G']; h = G['h']; xq = G['dump']['x_yz']; zq = G['dump']['z_xy']; bx = G['dump']['box']
    v = CreateView('RenderView'); v.ViewSize = [PW, PH]; v.OrientationAxesVisibility = 0
    try: v.UseColorPaletteForBackground = 0
    except Exception: pass
    v.Background = [0.13, 0.13, 0.15]
    rxy = XMLRectilinearGridReader(FileName=[m['fxy'][j] for j in sel[i]]); rxy.PointArrayStatus = ['E-Field']
    ryz = XMLRectilinearGridReader(FileName=[m['fyz'][j] for j in sel[i]]); ryz.PointArrayStatus = ['E-Field']
    for src, cl in ((rxy, ([xq, 0, 0], [1, 0, 0])), (ryz, ([0, 0, ZCUT], [0, 0, 1]))):
        cz = Calculator(Input=clip(mm(src), *cl)); cz.ResultArrayName = 'Ez'; cz.Function = '"E-Field_Z"'
        d = Show(cz, v); ColorBy(d, ('POINTS', 'Ez')); d.LookupTable = lut
        if A.mesh: d.SetRepresentationType('Surface With Edges'); d.EdgeColor = [0.15, 0.15, 0.15]; d.LineWidth = 1.0
    x0 = bx[0]; t0 = 0.012
    box(v, x0, xq, bx[2], bx[3], -0.04, 0.0, [0.30, 0.30, 0.33])                                    # alt GND (z = 0, PEC)
    box(v, x0, xq, bx[2], bx[3], 0.0, h, [0.45, 0.8, 0.45], rep='Outline', lw=1.5)                  # FR4 kenarlari
    for t in G['traces']: box(v, max(t[0], x0), min(t[1], xq), t[2], t[3], zq + 0.005, zq + 0.005 + t0, [0.22, 0.22, 0.25])
    for g in G['gnd']: box(v, x0, xq, max(g[2], bx[2]), min(g[3], bx[3]), zq + 0.005, zq + 0.005, [0.85, 0.85, 0.88], rep='Outline', lw=2.0)
    for vv in G['vias']:
        if x0 <= vv[0] <= xq: box(v, vv[0] - vv[2] / 2, vv[0] + vv[2] / 2, vv[1] - vv[2] / 2, vv[1] + vv[2] / 2, 0, h, [0.6, 0.6, 0.65])
    n = m['nums']
    tt = Text(Text=m['title']); d = Show(tt, v); d.WindowLocation = 'Upper Center'; d.FontSize = 30 * S; d.Bold = 1
    d.Color = [1, 0.78, 0.55] if i == 0 else [0.6, 0.85, 1.0]
    ti = Text(Text=f"\n\nZdiff {n['Zsym']:.1f} ohm   Sdd11 {n['Sdd11']:.1f} dB   Sdd21 {n['Sdd21']:.3f} dB  (2 GHz, 90 ohm ref.)")
    d = Show(ti, v); d.WindowLocation = 'Upper Center'; d.FontSize = 17 * S; d.Color = [0.95, 0.95, 0.95]
    tl = Text(Text='t = 0.000 ns'); d = Show(tl, v); d.WindowLocation = 'Lower Left Corner'; d.FontSize = 22 * S; d.Color = [1, 1, 1]; TT.append(tl)
    tk = Text(Text=f"kaynak: {os.path.basename(m['log'])}"); d = Show(tk, v); d.WindowLocation = 'Lower Right Corner'; d.FontSize = 11 * S; d.Color = [0.7, 0.7, 0.7]
    if i == 1:
        sb = GetScalarBar(lut, v); sb.Title = 'Ez [V/m]'; sb.ComponentTitle = ''; sb.Visibility = 1; sb.WindowLocation = 'Any Location'
        sb.Orientation = 'Horizontal'; sb.Position = [0.2, 0.08]; sb.ScalarBarLength = 0.6; sb.TitleFontSize = 16 * S; sb.LabelFontSize = 13 * S
        sb.ScalarBarThickness = 14 * S; sb.AddRangeLabels = 0; sb.UseCustomLabels = 1; sb.CustomLabels = [-LIM, -LIM / 2, 0.0, LIM / 2, LIM]
        sb.AutomaticLabelFormat = 0; sb.LabelFormat = '%-#.2f'; sb.TitleColor = [1, 1, 1]; sb.LabelColor = [1, 1, 1]
    if A.mesh and i == 0:
        tm = Text(Text='ince cizgiler: openEMS mesh hucre kenarlari (dokum izgarasi = simulasyon mesh cizgileri)'); d = Show(tm, v)
        d.WindowLocation = 'Any Location'; d.Position = [0.03, 0.12]; d.FontSize = 13 * S; d.Color = [0.9, 0.9, 0.9]
    if A.cover and i == 0:
        cv = Text(Text='USB D+/D- hatti: onceki ve sonraki tasarim'); d = Show(cv, v); d.WindowLocation = 'Any Location'; d.Position = [0.04, 0.80]; d.FontSize = 26 * S; d.Color = [1, 1, 1]; d.Bold = 1
    Render(v)
    v.CameraParallelProjection = 0; v.CameraViewAngle = 30
    v.CameraFocalPoint = [-3.0, 0.8, 0.6]; v.CameraPosition = [21.0, -15.5, 12.5]; v.CameraViewUp = [0, 0, 1]
    lut.RescaleTransferFunction(-LIM, LIM); V.append(v)

def grab(v):
    Render(v); w = vtkWindowToImageFilter(); w.SetInput(v.GetRenderWindow()); w.ReadFrontBufferOff(); w.Update()
    im = w.GetOutput(); nx, ny, _ = im.GetDimensions(); return vtk_to_numpy(im.GetPointData().GetScalars()).reshape(ny, nx, -1)[:, :, :3]
def save(arr, fn):
    img = vtkImageData(); img.SetDimensions(arr.shape[1], arr.shape[0], 1)
    sc = numpy_to_vtk(np.ascontiguousarray(arr).reshape(-1, 3), deep=1); sc.SetNumberOfComponents(3); img.GetPointData().SetScalars(sc)
    w = vtkPNGWriter(); w.SetInputData(img); w.SetFileName(fn); w.Write()
def down(a):                                     # 2x2 kutu ortalamasi (supersample)
    a = a.astype(np.float32); return ((a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4 + 0.5).astype(np.uint8)

fdir = os.path.join(A.out, 'frames_' + A.name)
if A.only is None: os.makedirs(fdir, exist_ok=True)
for k, t in enumerate(tg):
    for v in V: v.ViewTime = float(k)
    for tl in TT: tl.Text = f't = {t:.3f} ns'
    sep = np.full((PH, 4 * S, 3), 200, np.uint8)
    fr = np.hstack([grab(V[0]), sep[:, :0], grab(V[1])]); fr[:, PW - 2 * S:PW + 2 * S] = 200
    fr = down(fr)
    if A.only is None: save(fr, os.path.join(fdir, f'f_{k:04d}.png'))
    else:
        sfx = '_mesh' if A.mesh else ('_kapak' if A.cover else ''); fn = os.path.join(A.out, f'{A.name}_t{t:.2f}ns{sfx}.png'); save(fr, fn); print(fn)
    if k % 50 == 0: print(f'kare {k}/{len(tg)} t = {t:.3f} ns', flush=True)
print('bitti')
