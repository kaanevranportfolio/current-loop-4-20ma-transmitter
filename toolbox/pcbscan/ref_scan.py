"""ref_scan.py -- iz referans taramasi (koordinator, 2026-12-01).
kicad2csx JSON'undaki her iz segmenti icin, iz boyunca 0.05 mm aralikla:
  - iz kenarindan iki yana dik dogrultuda ayni katmandaki GND bakirina bosluk (MAXG'ye kadar),
  - izin altinda/ustunde (karsi katman) GND var mi.
Siniflama: iki yanda GND <= esik -> CPWG, tek yanda -> HIBRIT, hic -> MSL; ayrica karsi katmanda GND var/yok.
Kullanim (uv):
  uv run --no-project --with shapely python toolbox/pcbscan/ref_scan.py KART.json [--nets +3V3,VBUS] [--esik 0.6] [--csv cikti.csv]
Not: yalniz GND'ye bakar; diferansiyel ciftte "bos" tarafta esi olabilir (USB D+/D-). Esik kullanici secimi (sensor_node'da h 1.53 mm icin 0.6).
Segment kaynagi kicad2csx 'src' alanindan okunur (KiCad koordinati, Y = -y)."""

SKILL_VERSION = "3.0.0"
import json, re, math, sys, argparse, collections, csv
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument('json'); ap.add_argument('--nets', default='')
ap.add_argument('--esik', type=float, default=0.6); ap.add_argument('--maxg', type=float, default=2.0)
ap.add_argument('--gnd', default='GND'); ap.add_argument('--csv', default='')
a = ap.parse_args()
d = json.load(open(a.json, encoding='utf-8'))
P = d['polygons']
layers = sorted({p['layer'] for p in P})
def poly(p):
    g = Polygon(p['pts']); return g if g.is_valid else g.buffer(0)
gnd = {L: unary_union([poly(p) for p in P if p['net'] == a.gnd and p['layer'] == L]) for L in layers}
other = {}
if len(layers) == 2: other = {layers[0]: layers[1], layers[1]: layers[0]}
nets = [n for n in a.nets.split(',') if n] or sorted({p['net'] for p in P if p['kind'] == 'segment' and p['net'] != a.gnd})
R = re.compile(r'segment \(([-\d.]+), ([-\d.]+)\)->\(([-\d.]+), ([-\d.]+)\) w([\d.]+)')
def gap(L, x, y, nx, ny, w):
    g = gnd[L]
    for i in range(int(a.maxg / 0.01) + 1):
        t = w / 2 + i * 0.01
        if g.contains(Point(x + nx * t, y + ny * t)): return i * 0.01
    return None
near = lambda v: v is not None and v <= a.esik
tot = collections.defaultdict(collections.Counter); rows = []
for p in P:
    if p['kind'] != 'segment' or p['net'] not in nets: continue
    m = R.match(p['src'])
    if not m: continue
    x1, y1, x2, y2, w = map(float, m.groups()); y1, y2 = -y1, -y2
    L = p['layer']; ln = math.hypot(x2 - x1, y2 - y1)
    if ln < 1e-6: continue
    ux, uy = (x2 - x1) / ln, (y2 - y1) / ln; nx, ny = -uy, ux
    n = max(2, int(ln / 0.05)); segc = collections.Counter()
    for k in range(n):
        s = (k + 0.5) / n; x = x1 + (x2 - x1) * s; y = y1 + (y2 - y1) * s
        gl = gap(L, x, y, nx, ny, w); gr = gap(L, x, y, -nx, -ny, w)
        under = other and gnd[other[L]].contains(Point(x, y))
        c = {2: 'CPWG', 1: 'HIBRIT', 0: 'MSL'}[near(gl) + near(gr)] + ('/altGND' if under else '/altGND_YOK')
        segc[c] += ln / n; tot[p['net']][c] += ln / n
    rows.append(dict(net=p['net'], layer=L, w=w, len=round(ln, 3), src=p['src'], **{k: round(v, 3) for k, v in segc.items()}))
for L in layers:
    print(f"{L} {a.gnd} alani: {gnd[L].area:.1f} mm2")
for k in nets:
    t = tot[k]; s = sum(t.values())
    if s: print(f"{k:14s} toplam {s:6.1f} mm: " + ", ".join(f"{c} {v:.1f}" for c, v in t.most_common()))
if a.csv:
    keys = sorted({k for r in rows for k in r})
    with open(a.csv, 'w', newline='', encoding='utf-8') as f:
        wr = csv.DictWriter(f, fieldnames=keys); wr.writeheader(); wr.writerows(rows)
