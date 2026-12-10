"""fd_encode.py -- T-023: PNG kare dizisinden mp4 (vtkMP4Writer, Windows Media Foundation H.264; ffmpeg gerekmez).
Kullanim: "C:/Program Files/ParaView 6.0.1/bin/pvpython.exe" toolbox/paraview/fd_encode.py <kare_klasoru> <cikis.mp4> [kare/s] [bit/s]
Varsayilan 30 kare/s, 8e6 bit/s (vtkMP4Writer'in varsayilan bit hizi 1080p icin dusuk: ~0.8 Mbit/s cikti)."""

SKILL_VERSION = "3.0.0"
import sys, glob, os
from vtkmodules.vtkIOImage import vtkPNGReader
from vtkmodules.vtkIOMovie import vtkMP4Writer
d, out = sys.argv[1], sys.argv[2]
fps = int(sys.argv[3]) if len(sys.argv) > 3 else 30; br = int(float(sys.argv[4])) if len(sys.argv) > 4 else 8000000
fs = sorted(glob.glob(os.path.join(d, 'f_*.png')))
r = vtkPNGReader(); w = vtkMP4Writer(); w.SetFileName(out); w.SetRate(fps); w.SetBitRate(br)
for i, f in enumerate(fs):
    r.SetFileName(f); r.Update()
    if i == 0: w.SetInputConnection(r.GetOutputPort()); w.Start()
    w.Write()
w.End()
print(f'{out}: {len(fs)} kare, {fps} kare/s, {len(fs)/fps:.1f} s, bit hizi {br/1e6:.1f} Mbit/s, {os.path.getsize(out)/1e6:.2f} MB, hata {w.GetError()}')
