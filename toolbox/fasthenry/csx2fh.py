"""csx2fh.py -- kicad2csx JSON (T-009) -> FastHenry .inp (T-016).

Kullanim (proje kokunden; bagimlilik yok):
  uv run --no-project python toolbox/fasthenry/csx2fh.py KART.json CIKTI.inp
      --port A B [--short A B]... [--nets +3V3,GND] [--pitch 1.0]
      [--nwinc 7 --rw 3 --nhinc 3 --rh 4] [--plane-nhinc 3 --plane-rh 4]
      [--levels 3 --refine-net +3V3 --refine-refs C2,C3,C6,U3 --refine-box x1,x2,y1,y2 --refine-r0 0.3 --refine-slope 0.5]
      [--freq 1e2 1e8 5] [--clip x1,x2,y1,y2] [--cut L:x1,y1,x2,y2]... [--heal i,j] [--model m.json]
  Dugum belirteci A/B: 'REF.PAD' (pad merkezi, F.Cu oncelikli) | 'REF.PAD@B.Cu' | 'L:X,Y' (katmandaki en yakin
  dugum) | 'L:x1,y1,x2,y2' (dikdortgendeki tum zone hucreleri tek dugume .equiv: rijit uc).
  X, Y kicad2csx koordinatlari: X = x_kicad, Y = -y_kicad. .inp'ye yazilirken kart merkezine kaydirilir (--origin).

Model (ayrinti README.md):
- Iz: E elemani (merkez cizgisi JSON 'src'), w, h = t, nwinc x nhinc, rw/rh (FastHenry Kullanim Kilavuzu 1.3.2, 2.4.2).
  Uclar 1 um icinde birlesir; baska izin ortasina degen uc o izi boler.
- Zone dolgusu (filled_polygon, kirik/delikli): dortlu agac. Taban hucre 'pitch'; --levels K > 0 ise refine
  ozelliklerine (refine-net bakiri + refine-refs pad'leri, refine-box icinde) uzaklikla hedef boy
  s(d) = fine + slope * max(0, d - r0), fine = pitch / 2^K; komsu yapraklar arasi en fazla 2:1 (dengeleme).
  Yaprak merkezi dolgu cokgeninde ise dugum; ortak kenari olan yapraklar arasi E elemani (w = ortak kenar,
  h = t, nwinc 1, plane-nhinc). Baglanmayan bilesenler atilir.
- Pad: merkez dugumu; pad icine dusen iz ucu -> merkez E. Zone hucreleri pad'e .equiv (--tie area: alan; nearest).
- Via/PTH: katman dugumleri arasi dikey E, kare kenar sqrt(pi)*r_drill.
- Windows FastHenry2 korumalari (T-016): .equiv zinciriyle kisa devre edilmis eleman atilir; .equiv'ler yildiz
  bicimine indirilir; --min-len'den kisa iz/pad elemani .equiv'e cevrilir; koordinatlar kart merkezine kaydirilir
  (joelself.c 'filament not expected length': EPS 1e-13 goreli; buyuk mutlak koordinat + kisa filaman).
"""

SKILL_VERSION = "3.0.0"
import argparse, json, math, re, sys
from collections import defaultdict

TOL = 1e-3  # mm
SEGRE = r'(segment|arc) \(([-\d.e]+), ([-\d.e]+)\)->\(([-\d.e]+), ([-\d.e]+)\) w([-\d.e]+)'


def pip(x, y, poly):
    """Cift-tek kurali (kirik cokgendeki sifir genislikli yarik sorun olmaz)."""
    ins = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x: ins = not ins
    return ins


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - u * dx, py - ay - u * dy), u


def poly_dist(px, py, poly):
    return min(seg_dist(px, py, *poly[i], *poly[(i + 1) % len(poly)])[0] for i in range(len(poly)))


def bbox(P):
    return (min(q[0] for q in P), max(q[0] for q in P), min(q[1] for q in P), max(q[1] for q in P))


def clip_seg(a, b, box):
    """Liang-Barsky; kutu disindaysa None."""
    x1, x2, y1, y2 = box
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - x1), (dx, x2 - a[0]), (-dy, a[1] - y1), (dy, y2 - a[1])):
        if p == 0:
            if q < 0: return None
        else:
            t = q / p
            if p < 0: t0 = max(t0, t)
            else: t1 = min(t1, t)
    if t0 > t1: return None
    return (a[0] + t0 * dx, a[1] + t0 * dy), (a[0] + t1 * dx, a[1] + t1 * dy)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('json'); ap.add_argument('out')
    ap.add_argument('--nets', default='+3V3,GND')
    ap.add_argument('--pitch', type=float, default=1.0, help='taban hucre boyu (mm)')
    ap.add_argument('--nwinc', type=int, default=7); ap.add_argument('--rw', type=float, default=3)
    ap.add_argument('--nhinc', type=int, default=3); ap.add_argument('--rh', type=float, default=4)
    ap.add_argument('--plane-nhinc', type=int, default=3); ap.add_argument('--plane-rh', type=float, default=4)
    ap.add_argument('--levels', type=int, default=0, help='yerel inceltme duzeyi K: en ince hucre pitch/2^K')
    ap.add_argument('--layer-levels', default='', help="katman basina K, or. 'F.Cu:3,B.Cu:2' (verilmeyen katman --levels)")
    ap.add_argument('--refine-net', default='+3V3')
    ap.add_argument('--refine-refs', default='', help='pad\'leri (tum netler) inceltme ozelligi olan bilesenler, or. C2,C3,C6,U3')
    ap.add_argument('--refine-box', default='', help='x1,x2,y1,y2: ozellikler yalniz bu kutuda')
    ap.add_argument('--refine-r0', type=float, default=0.3, help='ozellige bu uzakliga kadar en ince boy (mm)')
    ap.add_argument('--refine-slope', type=float, default=0.5, help='r0 otesinde hedef boy artisi (mm/mm)')
    ap.add_argument('--freq', nargs=3, default=['1e2', '1e8', '5'])
    ap.add_argument('--port', nargs=2, action='append', required=True, help='tekrarlanabilir: cok portlu Z matrisi')
    ap.add_argument('--via-req', type=float, default=0.0, help='via namlusu esdeger dolu silindir yaricapi (mm); 0: r_drill')
    ap.add_argument('--short', nargs=2, action='append', default=[])
    ap.add_argument('--clip', default='', help='x1,x2,y1,y2: yalniz bu kutudaki bakir')
    ap.add_argument('--cut', action='append', default=[])
    ap.add_argument('--heal', default='')
    ap.add_argument('--heal-net', default='GND')
    ap.add_argument('--heal-clear', type=float, default=0.2)
    ap.add_argument('--rigid-pads', default='', help="REF.PAD listesi: bu pad'lere giren iz uclari merkeze .equiv (pad es potansiyel, or. Elmer Dirichlet)")
    ap.add_argument('--tie', choices=['area', 'nearest'], default='area')
    ap.add_argument('--keep-floating', action='store_true')
    ap.add_argument('--min-len', type=float, default=0.02, help='bundan kisa iz/pad elemani .equiv olur (mm)')
    ap.add_argument('--origin', default='center', help="'center' (kart bbox merkezi) | 'none' | 'x,y'")
    ap.add_argument('--sigma', type=float, default=5.8e4, help='1/(mm ohm); 5.8e4 = 5.8e7 S/m')
    ap.add_argument('--model', help='cizim/denetim icin model JSON')
    a = ap.parse_args()
    d = json.load(open(a.json, encoding='utf-8'))
    nets = set(a.nets.split(','))
    nid = {n: i for i, n in enumerate(sorted(nets))}
    cu = d['copper_layers']
    zc = {L: (c['z'] + c['t'] / 2 if c['side'] == 'top' else (c['z'] - c['t'] / 2 if c['side'] == 'bottom' else c['z'])) for L, c in cu.items()}
    tL = {L: c['t'] for L, c in cu.items()}
    lname = {L: re.sub(r'[^A-Za-z0-9]', '', L) for L in cu}
    box = tuple(map(float, a.clip.split(','))) if a.clip else None
    def inbox(x, y): return box is None or (box[0] <= x <= box[1] and box[2] <= y <= box[3])
    warn = []
    nodes, elems, equivs = {}, [], []   # elems: (n1, n2, w, h, nw, nh, tur, rw, rh)
    def node(name, x, y, L):
        if name not in nodes: nodes[name] = (x, y, zc[L], L)
        return name
    polys = d['polygons']
    heal_idx = {int(s) for s in a.heal.split(',') if s.strip()}

    # ---------------- izler
    segs = []
    for k, p in enumerate(polys):
        if p['kind'] not in ('segment', 'arc') or p['net'] not in nets or k in heal_idx: continue
        m = re.match(SEGRE, p['src'])
        if not m: warn.append(f'iz src cozulemedi: {p["src"]}'); continue
        if m.group(1) == 'arc': warn.append(f'yay iz kiris (duz) olarak alindi: {p["src"]}')
        x1, y1, x2, y2, w = (float(m.group(i)) for i in range(2, 7))
        A, B = (x1, -y1), (x2, -y2)
        if box:
            c = clip_seg(A, B, box)
            if not c: continue
            A, B = c
        segs.append({'L': p['layer'], 'net': p['net'], 'a': A, 'b': B, 'w': w, 'idx': k})
    # T baglantisi: bir izin ucu baska izin seridi icindeyse (merkez cizgisine <= w/2; KiCad baglantisi bakir
    # ortusmesiyle) o izi izdusum noktasinda bol; uc merkez cizgisinde degilse uctan izdusume kisa bag izi ekle.
    changed = True
    while changed:
        changed = False
        for s in segs:
            if s.get('bag'): continue          # bag izleri kaynak olmaz (sonsuz bolme olmasin)
            for e in (s['a'], s['b']):
                if e in s.setdefault('done', []): continue
                for o in segs:
                    if o is s or o['L'] != s['L'] or o['net'] != s['net'] or o.get('idx') == s.get('idx'): continue
                    dd, u = seg_dist(*e, *o['a'], *o['b'])
                    Lo = math.dist(o['a'], o['b'])
                    if dd <= o['w'] / 2 + TOL and TOL < u * Lo < Lo - TOL:
                        q = (o['a'][0] + u * (o['b'][0] - o['a'][0]), o['a'][1] + u * (o['b'][1] - o['a'][1])) if dd > TOL else e
                        if math.dist(q, o['a']) < TOL or math.dist(q, o['b']) < TOL: continue
                        segs.append(dict(o, a=q, done=[])); o['b'] = q
                        if dd > TOL: segs.append(dict(s, a=e, b=q, bag=True, done=[]))
                        s['done'].append(e)
                        changed = True; break
                if changed: break
            if changed: break
    pts = defaultdict(list)
    def pt_node(L, net, x, y):
        for (px, py, nm) in pts[(L, net)]:
            if math.hypot(px - x, py - y) < TOL: return nm
        nm = f'Nt{lname[L]}_{len(pts[(L, net)])}_{nid[net]}'
        pts[(L, net)].append((x, y, nm)); node(nm, x, y, L); return nm
    for s in segs:
        s['na'] = pt_node(s['L'], s['net'], *s['a']); s['nb'] = pt_node(s['L'], s['net'], *s['b'])
        if math.dist(s['a'], s['b']) > TOL:
            elems.append((s['na'], s['nb'], s['w'], tL[s['L']], a.nwinc, a.nhinc, 'iz', a.rw, a.rh))

    # ---------------- inceltme ozellikleri
    rbox = tuple(map(float, a.refine_box.split(','))) if a.refine_box else None
    def in_rbox(x, y): return rbox is None or (rbox[0] <= x <= rbox[1] and rbox[2] <= y <= rbox[3])
    refs = set(r for r in a.refine_refs.split(',') if r)
    feats = []  # (bbox, dist fonk)
    llev = {kv.split(':')[0]: int(kv.split(':')[1]) for kv in a.layer_levels.split(',') if kv}
    if max([a.levels] + list(llev.values())) > 0:
        for k, p in enumerate(polys):
            ok_net = p['net'] == a.refine_net and p['kind'] in ('segment', 'arc', 'pad', 'via_pad')
            ok_ref = p['kind'] == 'pad' and p['src'].split('.')[0] in refs
            if not (ok_net or ok_ref): continue
            P = p['pts']; bb = bbox(P)
            if rbox and (bb[1] < rbox[0] or bb[0] > rbox[1] or bb[3] < rbox[2] or bb[2] > rbox[3]): continue
            feats.append((bb, (lambda P: (lambda x, y: 0.0 if pip(x, y, P) else poly_dist(x, y, P)))(P)))
    def feat_dist(x, y, cap):
        best = cap
        for bb, f in feats:
            dx = max(bb[0] - x, 0, x - bb[1]); dy = max(bb[2] - y, 0, y - bb[3])
            if math.hypot(dx, dy) >= best: continue
            best = min(best, f(x, y))
        return best

    # ---------------- zone dortlu agaclari
    cuts = []
    for c in a.cut:
        L, r = c.split(':'); x1, y1, x2, y2 = map(float, r.split(','))
        cuts.append((L, min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)))
    heal_strips = []
    for k in heal_idx:
        p = polys[k]; m = re.match(SEGRE, p['src'])
        x1, y1, x2, y2, w = (float(m.group(i)) for i in range(2, 7))
        heal_strips.append((p['layer'], (x1, -y1), (x2, -y2), w / 2 + a.heal_clear, p['net'], p['src']))
    other_cu = defaultdict(list)
    for k, p in enumerate(polys):
        if k in heal_idx or p['net'] == a.heal_net: continue
        other_cu[p['layer']].append((bbox(p['pts']), p['pts']))

    grids = {}
    groups = defaultdict(list)
    for p in polys:
        if p['kind'] == 'zone' and p['net'] in nets: groups[(p['layer'], p['net'])].append(p['pts'])
    for (L, net), pl in groups.items():
        X0, X1, Y0, Y1 = bbox([q for P in pl for q in P])
        if net == a.heal_net:
            for hs in heal_strips:
                if hs[0] == L:
                    X0 = min(X0, hs[1][0] - hs[3], hs[2][0] - hs[3]); X1 = max(X1, hs[1][0] + hs[3], hs[2][0] + hs[3])
                    Y0 = min(Y0, hs[1][1] - hs[3], hs[2][1] - hs[3]); Y1 = max(Y1, hs[1][1] + hs[3], hs[2][1] + hs[3])
        if box: X0, X1, Y0, Y1 = max(X0, box[0]), min(X1, box[1]), max(Y0, box[2]), min(Y1, box[3])
        if X1 <= X0 or Y1 <= Y0: continue
        K = max(0, llev.get(L, a.levels)); NF = 2 ** K
        nx = max(1, round((X1 - X0) / a.pitch)); ny = max(1, round((Y1 - Y0) / a.pitch))
        dx, dy = (X1 - X0) / nx, (Y1 - Y0) / ny
        ux, uy = dx / NF, dy / NF
        fine = max(dx, dy) / NF
        def target(x, y, half):
            if K == 0: return 1e9
            dd = feat_dist(x, y, max(dx, dy) * 4) - half
            return fine + a.refine_slope * max(0.0, dd - a.refine_r0)
        # yapraklar: (i, j, n) i,j en ince birimde sol-alt, n = boy (birim)
        leaves = set()
        stack = [(bi * NF, bj * NF, NF) for bi in range(nx) for bj in range(ny)]
        while stack:
            i, j, n = stack.pop()
            cx, cy = X0 + (i + n / 2) * ux, Y0 + (j + n / 2) * uy
            sz = max(n * ux, n * uy)
            if n > 1 and sz > target(cx, cy, 0.71 * sz) * 1.0001:
                h = n // 2
                stack += [(i, j, h), (i + h, j, h), (i, j + h, h), (i + h, j + h, h)]
            else:
                leaves.add((i, j, n))
        # 2:1 dengeleme
        def owner_map(lv):
            m = {}
            for (i, j, n) in lv:
                for t in range(n):
                    for u in range(n): m[(i + t, j + u)] = (i, j, n)
            return m
        while K > 0:
            om = owner_map(leaves); split = set()
            for (i, j, n) in leaves:
                for (p, q) in [(i - 1, j + t) for t in range(n)] + [(i + n, j + t) for t in range(n)] + \
                              [(i + t, j - 1) for t in range(n)] + [(i + t, j + n) for t in range(n)]:
                    o = om.get((p, q))
                    if o and o[2] > 2 * n: split.add(o)
            if not split: break
            for (i, j, n) in split:
                leaves.discard((i, j, n)); h = n // 2
                leaves |= {(i, j, h), (i + h, j, h), (i, j + h, h), (i + h, j + h, h)}
        bbs = [(bbox(P), P) for P in pl]
        cells, healed = {}, 0
        for (i, j, n) in leaves:
            x, y = X0 + (i + n / 2) * ux, Y0 + (j + n / 2) * uy
            inside = inbox(x, y) and any(b[0] <= x <= b[1] and b[2] <= y <= b[3] and pip(x, y, P) for b, P in bbs)
            if not inside and net == a.heal_net and inbox(x, y):
                for hs in heal_strips:
                    if hs[0] == L and seg_dist(x, y, *hs[1], *hs[2])[0] <= hs[3]:
                        if not any(b[0] - 1 < x < b[1] + 1 and b[2] - 1 < y < b[3] + 1 and (pip(x, y, P) or poly_dist(x, y, P) < a.heal_clear)
                                   for b, P in other_cu[L]):
                            inside = True; healed += 1
                        break
            if inside and any(c[0] == L and c[1] <= x <= c[2] and c[3] <= y <= c[4] for c in cuts): inside = False
            if inside: cells[(i, j, n)] = (x, y, n * ux, n * uy)
        grids[(L, net)] = dict(cells=cells, X0=X0, Y0=Y0, dx=dx, dy=dy, nx=nx, ny=ny, ux=ux, uy=uy, healed=healed,
                               om=owner_map(cells.keys()), nleaf=len(leaves))

    def cname(L, net, c): return f'Nz{lname[L]}{nid[net]}_{c[0]}_{c[1]}_{c[2]}'
    def cells_near_poly(L, net, poly, cx, cy, rin):
        g = grids.get((L, net))
        if not g: return []
        r = max(abs(q[0] - cx) for q in poly) + max(abs(q[1] - cy) for q in poly) + 2 * max(g['dx'], g['dy'])
        hit, best = [], None
        for c, (x, y, sx, sy) in g['cells'].items():
            if abs(x - cx) > r or abs(y - cy) > r: continue
            if pip(x, y, poly) or poly_dist(x, y, poly) < 0.75 * max(sx, sy): hit.append(c)
            dd = math.hypot(x - cx, y - cy)
            if best is None or dd < best[0]: best = (dd, c)
        if not hit and best and best[0] < rin + 1.5 * max(g['cells'][best[1]][2:]): hit = [best[1]]
        if a.tie == 'nearest' and hit:
            hit = [min(hit, key=lambda c: math.hypot(g['cells'][c][0] - cx, g['cells'][c][1] - cy))]
        return hit
    conn = defaultdict(set)
    def tie_cells(nm, L, net, poly, cx, cy, rin):
        for c in cells_near_poly(L, net, poly, cx, cy, rin):
            x, y = grids[(L, net)]['cells'][c][:2]
            node(cname(L, net, c), x, y, L); equivs.append((nm, cname(L, net, c))); conn[(L, net)].add(c)

    # ---------------- pad'ler
    pads = {}
    rigid_pads = set(x for x in a.rigid_pads.split(',') if x)
    for p in polys:
        if p['kind'] != 'pad' or p['net'] not in nets: continue
        P = p['pts']; cx = sum(q[0] for q in P) / len(P); cy = sum(q[1] for q in P) / len(P)
        if not inbox(cx, cy): continue
        rin = poly_dist(cx, cy, P)
        k = sum(1 for key in pads if key[0] == p['src'] and key[1] == p['layer'])
        nm = node(f'Np{re.sub(r"[^A-Za-z0-9]", "_", p["src"])}_{lname[p["layer"]]}_{k}', cx, cy, p['layer'])
        pads[(p['src'], p['layer'], k)] = dict(src=p['src'], nm=nm, P=P, cx=cx, cy=cy, rin=rin, net=p['net'], L=p['layer'])
        tie_cells(nm, p['layer'], p['net'], P, cx, cy, rin)
    for s in segs:
        for e, ne in ((s['a'], s['na']), (s['b'], s['nb'])):
            for pd in pads.values():
                if pd['L'] == s['L'] and pd['net'] == s['net'] and (pip(*e, pd['P']) or poly_dist(*e, pd['P']) <= s['w'] / 2):
                    if math.hypot(e[0] - pd['cx'], e[1] - pd['cy']) < TOL or pd['src'] in rigid_pads: equivs.append((ne, pd['nm']))
                    else: elems.append((ne, pd['nm'], max(s['w'], 2 * pd['rin']), tL[s['L']], a.nwinc, a.nhinc, 'pad', a.rw, a.rh))
                    break
    for s in segs:
        for e, ne in ((s['a'], s['na']), (s['b'], s['nb'])):
            if (s['L'], s['net']) in grids:
                circ = [(e[0] + s['w'] / 2 * math.cos(2 * math.pi * k / 12), e[1] + s['w'] / 2 * math.sin(2 * math.pi * k / 12)) for k in range(12)]
                tie_cells(ne, s['L'], s['net'], circ, e[0], e[1], s['w'] / 2)

    # ---------------- via / PTH
    nv = 0
    for v in d['vias']:
        if v['net'] not in nets or not inbox(v['x'], v['y']): continue
        ls = [L for L in v['layers'] if L in cu]
        vn = {}
        for L in ls:
            nm = node(f'Nv{nv}_{lname[L]}', v['x'], v['y'], L); vn[L] = nm
            for pd in pads.values():
                if pd['L'] == L and pd['net'] == v['net'] and pip(v['x'], v['y'], pd['P']):
                    equivs.append((nm, pd['nm'])); break
            for (px, py, pn) in pts[(L, v['net'])]:
                if math.hypot(px - v['x'], py - v['y']) <= v['r_pad'] + TOL: equivs.append((nm, pn))
            for sg in segs:  # uc via pad'ine iz genisligi kadar ortusuyorsa
                if sg['L'] == L and sg['net'] == v['net']:
                    for e, ne in ((sg['a'], sg.get('na')), (sg['b'], sg.get('nb'))):
                        if ne and v['r_pad'] + TOL < math.hypot(e[0] - v['x'], e[1] - v['y']) <= v['r_pad'] + sg['w'] / 2: equivs.append((nm, ne))
            circ = [(v['x'] + v['r_pad'] * math.cos(2 * math.pi * k / 16), v['y'] + v['r_pad'] * math.sin(2 * math.pi * k / 16)) for k in range(16)]
            tie_cells(nm, L, v['net'], circ, v['x'], v['y'], v['r_pad'])
        a_ = math.sqrt(math.pi) * (a.via_req if a.via_req > 0 else v['r_drill'])
        for L1, L2 in zip(ls, ls[1:]):
            elems.append((vn[L1], vn[L2], a_, a_, 1, 1, 'via', 1, 1))
        nv += 1

    # ---------------- port belirtecleri (zone hucreleri)
    rigid = {}
    for spec in [x for pt in a.port for x in pt] + [x for sh in a.short for x in sh]:
        if ':' not in spec: continue
        L, r = spec.split(':'); v = list(map(float, r.split(',')))
        if len(v) == 4:
            x1, x2, y1, y2 = min(v[0], v[2]), max(v[0], v[2]), min(v[1], v[3]), max(v[1], v[3])
            nm = node(f'Nr{len(rigid)}_{lname[L]}', (x1 + x2) / 2, (y1 + y2) / 2, L); rigid[spec] = nm
            for (LL, net), g in grids.items():
                if LL != L: continue
                for c, (cx, cy, _, _) in g['cells'].items():
                    if x1 <= cx <= x2 and y1 <= cy <= y2:
                        node(cname(L, net, c), cx, cy, L); equivs.append((nm, cname(L, net, c))); conn[(L, net)].add(c)
            continue
        x, y = v; best = None
        for (LL, net), g in grids.items():
            if LL != L: continue
            for c, (cx, cy, _, _) in g['cells'].items():
                dd = math.hypot(cx - x, cy - y)
                if best is None or dd < best[0]: best = (dd, (LL, net), c)
        if best: conn[best[1]].add(best[2])

    # ---------------- zone elemanlari, yuzer bilesenler
    nfloat = 0
    for (L, net), g in grids.items():
        cells, om = g['cells'], g['om']
        nbr = defaultdict(set)
        for (i, j, n) in cells:
            for (p, q) in [(i + n, j + t) for t in range(n)] + [(i + t, j + n) for t in range(n)]:
                o = om.get((p, q))
                if o: nbr[(i, j, n)].add(o); nbr[o].add((i, j, n))
        comp = {}
        for c in cells:
            if c in comp: continue
            st = [c]; comp[c] = c
            while st:
                q = st.pop()
                for o in nbr[q]:
                    if o not in comp: comp[o] = c; st.append(o)
        live = {comp[c] for c in conn[(L, net)]}
        keep = set(cells) if a.keep_floating else {c for c in cells if comp[c] in live}
        nfloat += len({comp[c] for c in cells} - live)
        g['keep'] = keep
        for c in keep:
            x, y, sx, sy = cells[c]; node(cname(L, net, c), x, y, L)
            i, j, n = c
            for o in nbr[c]:
                if o not in keep or o < c: continue
                oi, oj, on = o
                if oi >= i + n or oi + on <= i:   # x yonunde komsu: ortak kenar y boyunca
                    w = min(n, on) * g['uy']
                else:
                    w = min(n, on) * g['ux']
                elems.append((cname(L, net, c), cname(L, net, o), w, tL[L], 1, a.plane_nhinc, 'zone', 1, a.plane_rh))

    # ---------------- port / kisa devre
    def resolve(spec):
        if spec in rigid: return rigid[spec]
        if ':' in spec:
            L, r = spec.split(':'); x, y = map(float, r.split(','))
            cand = [(math.hypot(n[0] - x, n[1] - y), nm) for nm, n in nodes.items() if n[3] == L]
            return min(cand)[1]
        src, _, L = spec.partition('@')
        for LL in ([L] if L else ['F.Cu', 'B.Cu'] + list(cu)):
            if (src, LL, 0) in pads: return pads[(src, LL, 0)]['nm']
        sys.exit(f'dugum bulunamadi: {spec}')
    ports = [(resolve(x), resolve(y)) for x, y in a.port]
    p1, p2 = ports[0]
    for s1, s2 in a.short: equivs.append((resolve(s1), resolve(s2)))

    # ayni dugum cifti + tur icin tek eleman (ortak uclu birden cok iz ayni pad elemanini tekrar ekliyordu; T-016)
    seen_e, uniq, ndup = set(), [], 0
    for e in elems:
        k = (min(e[0], e[1]), max(e[0], e[1]), e[6])
        if e[6] in ('pad', 'iz') and k in seen_e: ndup += 1; continue
        seen_e.add(k); uniq.append(e)
    elems = uniq
    # kisa elemanlar -> .equiv
    nshort = 0
    def elen(e): return math.dist(nodes[e[0]][:3], nodes[e[1]][:3])
    keep_e = []
    for e in elems:
        if e[6] in ('iz', 'pad') and elen(e) < a.min_len: equivs.append((e[0], e[1])); nshort += 1
        else: keep_e.append(e)
    elems = keep_e

    zone_names = {cname(L, net, c) for (L, net), g in grids.items() for c in g['keep']}
    eqs = [(x, y) for x, y in equivs if x in nodes and y in nodes and x != y
           and (not x.startswith('Nz') or x in zone_names) and (not y.startswith('Nz') or y in zone_names)]
    par = {}
    def fnd(x):
        par.setdefault(x, x)
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for x, y in eqs: par[fnd(x)] = fnd(y)
    nself = sum(1 for e in elems if fnd(e[0]) == fnd(e[1]))
    elems = [e for e in elems if fnd(e[0]) != fnd(e[1])]
    for q1, q2 in ports:
        if fnd(q1) == fnd(q2): sys.exit(f'port iki ucu .equiv ile kisa devre: {q1} {q2}')
    cls = defaultdict(list)
    for x in list(par): cls[fnd(x)].append(x)
    eqs = []
    for mem in cls.values():
        mem = sorted(set(mem), key=lambda n: (n.startswith('Nz'), n))
        eqs += [(mem[0], m) for m in mem[1:]]
    used = set()
    for e in elems: used.add(e[0]); used.add(e[1])
    for x, y in eqs: used.add(x); used.add(y)
    used |= {q for pt in ports for q in pt}

    if a.origin == 'center':
        bb = d['bbox']; ox, oy = (bb[0] + bb[1]) / 2, (bb[2] + bb[3]) / 2
    elif a.origin == 'none': ox = oy = 0.0
    else: ox, oy = map(float, a.origin.split(','))
    with open(a.out, 'w') as f:
        f.write(f'* csx2fh: {d.get("source")} nets={sorted(nets)} pitch={a.pitch} levels={a.levels} iz {a.nwinc}x{a.nhinc} rw{a.rw} rh{a.rh} duzlem nhinc{a.plane_nhinc} rh{a.plane_rh}\n')
        f.write(f'* port {a.port}; short {a.short}; clip {a.clip}; cut {a.cut}; heal {sorted(heal_idx)}; origin ({ox:.4f},{oy:.4f}) cikarildi\n')
        f.write('.units mm\n'); f.write(f'.default sigma={a.sigma}\n')
        for nm in sorted(used):
            x, y, z, L = nodes[nm]; f.write(f'{nm} x={x - ox:.6f} y={y - oy:.6f} z={z:.6f}\n')
        for k, (n1, n2, w, h, nw, nh, _, rw, rh) in enumerate(elems):
            f.write(f'E{k} {n1} {n2} w={w:.6f} h={h:.6f} nwinc={nw} nhinc={nh} rw={rw:g} rh={rh:g}\n')
        for x, y in eqs: f.write(f'.equiv {x} {y}\n')
        for q1, q2 in ports: f.write(f'.external {q1} {q2}\n')
        f.write(f'.freq fmin={a.freq[0]} fmax={a.freq[1]} ndec={a.freq[2]}\n.end\n')
    nfil = sum(e[4] * e[5] for e in elems)
    kinds = defaultdict(int)
    for e in elems: kinds[e[6]] += 1
    print(f'{a.out}: dugum {len(used)}, eleman {len(elems)} ({dict(kinds)}), filaman {nfil}, equiv {len(eqs)}')
    for (L, net), g in grids.items():
        sizes = defaultdict(int)
        for c in g['keep']: sizes[round(max(g['cells'][c][2:]), 4)] += 1
        print(f'  zone {L} {net}: taban {g["nx"]}x{g["ny"]} ({g["dx"]:.4f}x{g["dy"]:.4f} mm), yaprak {g["nleaf"]}, dolu {len(g["cells"])}, '
              f'tutulan {len(g["keep"])} (boy mm: {dict(sorted(sizes.items()))}), heal {g["healed"]}')
    print(f'  yuzer bilesen (atilan): {nfloat}; kisa devre edilmis eleman: {nself}; kisa eleman -> equiv: {nshort}; kopya eleman (atilan): {ndup}; port {ports}')
    for w_ in warn: print('UYARI: ' + w_)
    if a.model:
        json.dump({'nodes': {k: nodes[k] for k in used}, 'elems': [list(e) for e in elems], 'equivs': eqs, 'port': [p1, p2], 'ports': ports,
                   'shorts': [[resolve(s1), resolve(s2)] for s1, s2 in a.short], 'heal': [hs[5] for hs in heal_strips],
                   'grids': {f'{L}|{net}': [[x - sx / 2, y - sy / 2, sx, sy] for c, (x, y, sx, sy) in g['cells'].items() if c in g['keep']]
                             for (L, net), g in grids.items()}},
                  open(a.model, 'w'))


if __name__ == '__main__':
    main()
