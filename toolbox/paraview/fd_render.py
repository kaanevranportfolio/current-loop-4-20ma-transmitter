"""fd_render.py -- T-023: openEMS E(t) dokumunden (fd_add_dumps.m) ParaView ile video karesi (1920x1080), GUI yok.
Kare duzeni: ust panel x-y duzlemi (bakirin hemen ustu) |E|, alt panel y-z kesiti |E| + seyrek E yon oklari (yalniz y-z bileseni)
ve sag ustte baslik + log'dan okunan sayilar (Zsym, Sdd11, Sdd21 @2 GHz). Renk olcegi SABIT ve log (lo..hi, komut satirindan).
PEC kenarlari: izler beyaz, yan GND acik gri, alt GND ve FR4 tasi (y-z) cizgi; via'lar kucuk kare. Zaman etiketi ns.
Kullanim:
  "C:/Program Files/ParaView 6.0.1/bin/pvbatch.exe" --force-offscreen-rendering toolbox/paraview/fd_render.py ^
     --sim <sim_dir> --geom <fdgeom.json> --log <sonuc_logu> --dt <zaman adimi s> --lo <V/m> --hi <V/m> --out <klasor> --name <ad> ^
     [--title "..."] [--mp4 <dosya>] [--every 1] [--stills 0.5,1.0,1.5] [--tmax 2.2]
Cikti: <out>/frames_<ad>/f_NNNN.png (her kare), <mp4> (vtkMP4Writer, H.264, 30 kare/s), <out>/<ad>_t<ns>.png (duragan kareler).
"""

SKILL_VERSION = "3.0.0"
import sys, os, re, glob, json, argparse, math
import numpy as np
from paraview.simple import *
from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
from vtkmodules.vtkIOImage import vtkPNGWriter
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
from vtkmodules.vtkIOMovie import vtkMP4Writer

ap = argparse.ArgumentParser()
for k in ('sim', 'geom', 'log', 'out', 'name'): ap.add_argument('--' + k, required=True)
ap.add_argument('--dt', type=float, required=True); ap.add_argument('--lo', type=float, required=True); ap.add_argument('--hi', type=float, required=True)
ap.add_argument('--title', default=None); ap.add_argument('--mp4', default=None); ap.add_argument('--every', type=int, default=1)
ap.add_argument('--stills', default=''); ap.add_argument('--tmax', type=float, default=1e9); ap.add_argument('--fps', type=int, default=30)
A = ap.parse_args()
W, H1, H2 = 1920, 600, 480

def series(nm):
    fs = glob.glob(os.path.join(A.sim, nm + '_*.vtr'))
    st = lambda f: int(re.findall(r'_(\d+)\.vtr$', f)[0])
    fs = sorted(fs, key=st); return fs, [st(f) for f in fs]
fxy, sxy = series('Et_xy'); fyz, syz = series('Et_yz')
assert sxy == syz and len(sxy) > 2, 'Et_xy / Et_yz kareleri esit degil'
times = [s * A.dt * 1e9 for s in sxy]                      # ns
idx = [i for i in range(0, len(times), A.every) if times[i] <= A.tmax]
G = json.load(open(A.geom)); h = G['h']; xq = G['dump']['x_yz']; zq = G['dump']['z_xy']; bx = G['dump']['box']

# --- log'dan sayilar (elle yazilmaz)
L = open(A.log, encoding='utf-8', errors='replace').read()
m2 = re.search(r'f = 2 GHz: Sdd11 (-?[\d.]+) dB, Sdd21 (-?[\d.]+) dB', L); mz = re.search(r'Zsym \(port dahil\) 0\.5-3 GHz ort ([\d.]+) ohm', L)
mp = re.search(r'pasiflik (?:maks )?([\d.]+)(?:\.\.([\d.]+))?', L.split('SONU')[-1])
if not (m2 and mz): sys.exit('log: SONUC satirlari bulunamadi: ' + A.log)
nums = dict(Sdd11=float(m2.group(1)), Sdd21=float(m2.group(2)), Zsym=float(mz.group(1)))
title = A.title or G['title']
info = (f"Zdiff (port dahil Zsym, 0.5-3 GHz): {nums['Zsym']:.1f} ohm\n"
        f"Sdd11 @ 2 GHz: {nums['Sdd11']:.1f} dB   Sdd21 @ 2 GHz: {nums['Sdd21']:.3f} dB\n"
        f"(90 ohm referans; kaynak: {os.path.basename(A.log)})")
print('log sayilari:', nums, flush=True)

def lut_setup():
    lut = GetColorTransferFunction('EField'); lut.ApplyPreset('Inferno (matplotlib)', True)
    lut.VectorMode = 'Magnitude'; lut.AutomaticRescaleRangeMode = 'Never'; lut.UseLogScale = 1
    lut.RescaleTransferFunction(A.lo, A.hi); return lut

def outline(v, x0, x1, y0, y1, z0, z1, color, lw=2.0):
    b = Box(XLength=max(x1 - x0, 1e-6), YLength=max(y1 - y0, 1e-6), ZLength=max(z1 - z0, 1e-6), Center=[(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    d = Show(b, v); d.SetRepresentationType('Outline'); d.AmbientColor = color; d.DiffuseColor = color; d.LineWidth = lw
    return d

def line(v, p0, p1, color, lw=4.0):
    l = Line(Point1=p0, Point2=p1); d = Show(l, v); d.AmbientColor = color; d.DiffuseColor = color; d.LineWidth = lw; return d

def mm(src):                                               # openEMS VTK dokumu metre cinsinden -> mm
    tr = Transform(Input=src); tr.Transform = 'Transform'; tr.Transform.Scale = [1000.0, 1000.0, 1000.0]; return tr

lut = lut_setup()
BG = [0.2, 0.2, 0.23]                                     # Inferno'nun siyahindan ayrilsin
PPM1 = 42.0                                                # ust panel olcegi [piksel/mm], iki videoda ayni (y +-6.1 sigar)
PPM2 = 96.0                                                # alt panel olcegi [piksel/mm], iki videoda ayni
def fixlut():
    lut.AutomaticRescaleRangeMode = 'Never'; lut.UseLogScale = 1; lut.RescaleTransferFunction(A.lo, A.hi)
# --- panel 1: x-y
v1 = CreateView('RenderView'); v1.ViewSize = [W, H1]; v1.OrientationAxesVisibility = 0
try: v1.UseColorPaletteForBackground = 0
except Exception: pass
v1.Background = BG
rxy = XMLRectilinearGridReader(FileName=[fxy[i] for i in idx]); rxy.PointArrayStatus = ['E-Field']
mxy = mm(rxy)
dxy = Show(mxy, v1); ColorBy(dxy, ('POINTS', 'E-Field', 'Magnitude')); dxy.LookupTable = lut; fixlut()
zl = zq + 0.01
for t in G['traces']: outline(v1, t[0], t[1], t[2], t[3], zl, zl, [1, 1, 1], 2.5)
for g in G['gnd']: outline(v1, max(g[0], bx[0]), min(g[1], bx[1]), max(g[2], bx[2]), min(g[3], bx[3]), zl, zl, [0.75, 0.75, 0.75], 1.5)
for vv in G['vias']:
    if bx[0] <= vv[0] <= bx[1]: outline(v1, vv[0] - vv[2] / 2, vv[0] + vv[2] / 2, vv[1] - vv[2] / 2, vv[1] + vv[2] / 2, zl, zl, [0.6, 0.85, 1.0], 1.5)
outline(v1, bx[0], bx[1], bx[2], bx[3], zl, zl, [0.45, 0.45, 0.5], 1.0)
sb = GetScalarBar(lut, v1); sb.Title = 'E buyuklugu [V/m] (log)'; sb.ComponentTitle = ''; sb.Visibility = 1; sb.WindowLocation = 'Any Location'
sb.Orientation = 'Vertical'; sb.Position = [0.945, 0.1]; sb.ScalarBarLength = 0.8; sb.TitleFontSize = 14; sb.LabelFontSize = 12; sb.RangeLabelFormat = '%-#.1e'
t_time = Text(Text='t = 0.000 ns'); dtt = Show(t_time, v1); dtt.WindowLocation = 'Upper Left Corner'; dtt.FontSize = 26; dtt.Color = [1, 1, 1]
t_lab1 = Text(Text=f'x-y duzlemi, z = {zq:.2f} mm (bakirin {zq - h:.2f} mm ustu); beyaz: D+ / D- izleri, gri: yan GND, mavi: cit via; port duzlemleri iz uclarinda'); d = Show(t_lab1, v1)
d.WindowLocation = 'Lower Left Corner'; d.FontSize = 15; d.Color = [0.9, 0.9, 0.9]
Render(v1)                                                 # ilk render kamerayi sifirlar; kamerayi sonra kur
v1.CameraParallelProjection = 1; cx, cy = (bx[0] + bx[1]) / 2, (bx[2] + bx[3]) / 2
fx1 = cx + 60 / PPM1
v1.CameraPosition = [fx1, cy, 100]; v1.CameraFocalPoint = [fx1, cy, 0]; v1.CameraViewUp = [0, 1, 0]; v1.CameraParallelScale = H1 / 2 / PPM1

# --- panel 2: y-z kesiti + oklar + yazi
v2 = CreateView('RenderView'); v2.ViewSize = [W, H2]; v2.OrientationAxesVisibility = 0
try: v2.UseColorPaletteForBackground = 0
except Exception: pass
v2.Background = BG
ryz = XMLRectilinearGridReader(FileName=[fyz[i] for i in idx]); ryz.PointArrayStatus = ['E-Field']
myz = mm(ryz)
dyz = Show(myz, v2); ColorBy(dyz, ('POINTS', 'E-Field', 'Magnitude')); dyz.LookupTable = lut; fixlut()
calc = Calculator(Input=myz); calc.ResultArrayName = 'Eyz'; calc.Function = '"E-Field_Y"*jHat+"E-Field_Z"*kHat'
zmax = 3.0; ny_, nz_ = 30, 10
pl = Plane(Origin=[xq, bx[2] + 0.1, 0.15], Point1=[xq, bx[3] - 0.1, 0.15], Point2=[xq, bx[2] + 0.1, zmax]); pl.XResolution = ny_ - 1; pl.YResolution = nz_ - 1
rs = ResampleWithDataset(SourceDataArrays=calc, DestinationMesh=pl)
th = Threshold(Input=rs); th.Scalars = ['POINTS', 'Eyz']
try: th.ComponentMode = 'Selected'; th.SelectedComponent = 3
except Exception: pass
try: th.LowerThreshold = A.lo * 3; th.UpperThreshold = 1e30
except Exception: th.ThresholdRange = [A.lo * 3, 1e30]
gl = Glyph(Input=th, GlyphType='Arrow'); gl.OrientationArray = ['POINTS', 'Eyz']; gl.ScaleArray = ['POINTS', 'No scale array']
gl.ScaleFactor = 0.28; gl.GlyphMode = 'All Points'
dg = Show(gl, v2); dg.ColorArrayName = [None, '']; dg.AmbientColor = [0.2, 1.0, 1.0]; dg.DiffuseColor = [0.2, 1.0, 1.0]
xl = xq + 0.05
line(v2, [xl, bx[2], 0.0], [xl, bx[3], 0.0], [0.85, 0.65, 0.2], 6)                      # alt GND (z- PEC)
outline(v2, xl, xl, bx[2], bx[3], 0.0, h, [0.4, 0.75, 0.4], 1.5)                         # FR4 tasi (kesit kutusu ici)
for t in G['traces']: line(v2, [xl, t[2], h], [xl, t[3], h], [1, 1, 1], 7)
for g in G['gnd']: line(v2, [xl, max(g[2], bx[2]), h], [xl, min(g[3], bx[3]), h], [0.75, 0.75, 0.75], 7)
t_lab2 = Text(Text=f"y-z kesiti, x = {xq:.2f} mm (cit via'lari arasinda), z 0..{zmax:.0f} mm; camgobegi oklar: E yonu (y-z bileseni, sabit boy, E buyuklugu > {A.lo*3:.0e} V/m)\n"
                   f"turuncu: alt GND (z = 0, PEC); yesil cerceve: FR4 h = {h:.2f} mm; beyaz: izler; gri: yan GND")
d = Show(t_lab2, v2); d.WindowLocation = 'Lower Right Corner'; d.FontSize = 14; d.Color = [0.9, 0.9, 0.9]
t_tit = Text(Text=title); d = Show(t_tit, v2); d.WindowLocation = 'Upper Right Corner'; d.FontSize = 30; d.Color = [1, 1, 1]; d.Bold = 1
t_inf = Text(Text=info); d = Show(t_inf, v2); d.WindowLocation = 'Any Location'; d.Position = [0.665, 0.5]; d.FontSize = 18; d.Color = [1, 0.9, 0.6]; d.Justification = 'Left'
Render(v2)
v2.CameraParallelProjection = 1; v2.CameraParallelScale = H2 / 2 / PPM2
fy2 = bx[2] + (W / 2 - 40) / PPM2; fz2 = -0.45 + H2 / 2 / PPM2                           # kesit sol kenari 40 px'te, z = -0.45 alt kenarda
v2.CameraPosition = [xq + 100, fy2, fz2]; v2.CameraFocalPoint = [xq, fy2, fz2]; v2.CameraViewUp = [0, 0, 1]
fixlut()

def grab(v):
    Render(v); w2i = vtkWindowToImageFilter(); w2i.SetInput(v.GetRenderWindow()); w2i.ReadFrontBufferOff(); w2i.Update()
    im = w2i.GetOutput(); nx, ny, _ = im.GetDimensions()
    return vtk_to_numpy(im.GetPointData().GetScalars()).reshape(ny, nx, -1)[:, :, :3]

def to_vtk(arr):                                  # arr: (ny, nx, 3) uint8, satir 0 = alt
    img = vtkImageData(); img.SetDimensions(arr.shape[1], arr.shape[0], 1)
    sc = numpy_to_vtk(arr.reshape(-1, 3).copy(), deep=1); sc.SetNumberOfComponents(3); img.GetPointData().SetScalars(sc); return img

def save_png(arr, fn):
    w = vtkPNGWriter(); w.SetInputData(to_vtk(arr)); w.SetFileName(fn); w.Write()

fdir = os.path.join(A.out, 'frames_' + A.name); os.makedirs(fdir, exist_ok=True)
stills = [float(s) for s in A.stills.split(',') if s]
mw = None
if A.mp4:
    mw = vtkMP4Writer(); mw.SetFileName(A.mp4); mw.SetRate(A.fps)
tsteps = rxy.TimestepValues if hasattr(rxy, 'TimestepValues') and rxy.TimestepValues else list(range(len(idx)))
scene = GetAnimationScene(); scene.UpdateAnimationUsingDataTimeSteps()
done_still = set()
for k, i in enumerate(idx):
    tv = tsteps[k] if k < len(tsteps) else k
    v1.ViewTime = tv; v2.ViewTime = tv
    t_time.Text = f't = {times[i]:.3f} ns'
    a1 = grab(v1); a2 = grab(v2)
    fr = np.vstack([a2, a1])                       # alt satirlar once: alt panel (v2), sonra ust (v1)
    save_png(fr, os.path.join(fdir, f'f_{k:04d}.png'))
    if mw is not None:
        if k == 0: mw.SetInputData(to_vtk(fr)); mw.Start()
        else: mw.SetInputData(to_vtk(fr))
        mw.Write()
    for s in stills:
        if s not in done_still and times[i] >= s:
            save_png(fr, os.path.join(A.out, f'{A.name}_t{times[i]:.2f}ns.png')); done_still.add(s)
    if k % 50 == 0: print(f'kare {k}/{len(idx)} t = {times[i]:.3f} ns', flush=True)
if mw is not None: mw.End(); print('mp4:', A.mp4, 'hata', mw.GetError())
print(f'{len(idx)} kare, {times[idx[0]]:.3f}..{times[idx[-1]]:.3f} ns, aralik {times[idx[1]] - times[idx[0]]:.4f} ns, {len(idx) / A.fps:.1f} s @ {A.fps} kare/s')
