"""fd_compose.py -- T-023: video karelerinden yazi icin (1) yan yana 'once | sonra' karesi, (2) kapak karesi (PNG).
Sayilar log'lardan okunur (elle yazilmaz). GUI yok; pvpython (VTK + numpy).
Kullanim:
  "C:/Program Files/ParaView 6.0.1/bin/pvpython.exe" toolbox/paraview/fd_compose.py --before <once.png> --after <sonra.png> ^
      --logb <once_log> --loga <sonra_log> --cmp <cikis_yan_yana.png> --cover <cikis_kapak.png>
Yan yana kare 3840x1080 (sol: once, sag: sonra, ust bant etiketli); kapak 1920x1080 (sonra karesi + baslik bandi)."""

SKILL_VERSION = "3.0.0"
import argparse, re, os
import numpy as np
from vtkmodules.vtkIOImage import vtkPNGReader, vtkPNGWriter
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
from vtkmodules.vtkRenderingCore import vtkRenderer, vtkRenderWindow, vtkImageActor, vtkTextActor, vtkWindowToImageFilter
import vtkmodules.vtkRenderingOpenGL2, vtkmodules.vtkRenderingFreeType  # noqa: F401 (fabrikalar)

ap = argparse.ArgumentParser()
for k in ('before', 'after', 'logb', 'loga', 'cmp', 'cover'): ap.add_argument('--' + k, required=True)
A = ap.parse_args()

def nums(fn):
    L = open(fn, encoding='utf-8', errors='replace').read()
    m2 = re.search(r'f = 2 GHz: Sdd11 (-?[\d.]+) dB, Sdd21 (-?[\d.]+) dB', L); mz = re.search(r'Zsym \(port dahil\) 0\.5-3 GHz ort ([\d.]+) ohm', L)
    return dict(Sdd11=float(m2.group(1)), Sdd21=float(m2.group(2)), Zsym=float(mz.group(1)))
nb, na = nums(A.logb), nums(A.loga)
print('once:', nb, '| sonra:', na)

def read(fn):
    r = vtkPNGReader(); r.SetFileName(fn); r.Update(); im = r.GetOutput(); nx, ny, _ = im.GetDimensions()
    return vtk_to_numpy(im.GetPointData().GetScalars()).reshape(ny, nx, -1)[:, :, :3].copy()

def to_vtk(arr):
    img = vtkImageData(); img.SetDimensions(arr.shape[1], arr.shape[0], 1)
    sc = numpy_to_vtk(np.ascontiguousarray(arr).reshape(-1, 3), deep=1); sc.SetNumberOfComponents(3); img.GetPointData().SetScalars(sc); return img

def overlay(arr, texts, out):
    """arr: (ny, nx, 3), satir 0 = alt. texts: (metin, x, y piksel, boy, renk, kalin)."""
    ny, nx, _ = arr.shape
    ren = vtkRenderer(); rw = vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(nx, ny); rw.AddRenderer(ren)
    ia = vtkImageActor(); ia.GetMapper().SetInputData(to_vtk(arr)); ren.AddActor(ia)
    for t, x, y, fs, col, bold in texts:
        ta = vtkTextActor(); ta.SetInput(t); ta.SetDisplayPosition(int(x), int(y)); p = ta.GetTextProperty()
        p.SetFontSize(fs); p.SetColor(*col); p.SetBold(bold); p.SetFontFamilyToArial(); ren.AddViewProp(ta)
    cam = ren.GetActiveCamera(); cam.ParallelProjectionOn(); cam.SetFocalPoint((nx - 1) / 2, (ny - 1) / 2, 0)
    cam.SetPosition((nx - 1) / 2, (ny - 1) / 2, 1000); cam.SetViewUp(0, 1, 0); cam.SetParallelScale(ny / 2); ren.ResetCameraClippingRange()
    rw.Render(); w2i = vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.ReadFrontBufferOff(); w2i.Update()
    w = vtkPNGWriter(); w.SetInputConnection(w2i.GetOutputPort()); w.SetFileName(out); w.Write(); print(out)

b, a = read(A.before), read(A.after)
band = 70
cmp = np.vstack([np.full((band, b.shape[1] + a.shape[1], 3), 30, np.uint8)[:0], np.hstack([b, a])])
top = np.full((band, cmp.shape[1], 3), 25, np.uint8)
cmp = np.vstack([cmp, top])                               # satir 0 = alt: bant ustte
sep = cmp.copy(); sep[:, b.shape[1] - 2:b.shape[1] + 2] = 230
fmt = lambda n: f"Zdiff {n['Zsym']:.1f} ohm, Sdd11 {n['Sdd11']:.1f} dB, Sdd21 {n['Sdd21']:.3f} dB @ 2 GHz"
H = sep.shape[0]
overlay(sep, [(f"ONCE: gercek G1 kesiti   ({fmt(nb)})", 30, H - band + 18, 34, (1, 0.75, 0.6), 1),
              (f"SONRA: revize hat   ({fmt(na)})", b.shape[1] + 30, H - band + 18, 34, (0.6, 1, 0.75), 1)], A.cmp)
cv = a.copy(); cv[-170:] = (cv[-170:] * 0.25).astype(np.uint8)  # ust bant karartma
overlay(cv, [('USB D+/D- hatti: elektrik alani buyuklugu, openEMS FDTD', 40, 1080 - 70, 44, (1, 1, 1), 1),
             (f"gercek kart kesiti {nb['Zsym']:.0f} ohm  ->  revize hat {na['Zsym']:.1f} ohm (hedef 90 ohm);   "
              f"Sdd11 @ 2 GHz: {nb['Sdd11']:.1f} dB -> {na['Sdd11']:.1f} dB", 40, 1080 - 135, 28, (1, 0.9, 0.6), 0)], A.cover)
