"""kicad2csx.py -- .kicad_pcb (KiCad 9/10) dosyasini dogrudan okuyup openEMS/CSXCAD icin JSON geometri yazar (T-009).

Kullanim (yalniz uv; bagimlilik yok):
    uv run --no-project python toolbox/kicad2csx/kicad2csx.py KART.kicad_pcb CIKTI.json
        [--nets GND,SIG] [--clip xmin,xmax,ymin,ymax] [--arcseg 32]
        [--thickness 1.51] [--er 4.5] [--tand 0.02] [--cu 0.035] [--summary]

Koordinat kurali (tum araclarda ayni): mm; X = x_kicad, Y = -y_kicad (KiCad y asagi -> CSXCAD y yukari,
.hyp ve Elmer kicad2gmsh ile ayni). z yukari; z = 0 en alt bakir katmani. Bakir kalinligi z yiginina
KATILMAZ (bakir sifir kalinlikli tabaka; dielektrikler ust uste). Kalinlik JSON'da 't' olarak durur.
--clip sinirlari da bu (X, Y) koordinatlarindadir.

JSON ozeti: stackup (katmanlar, z), copper_layers, outline (Edge.Cuts kapali donguleri), polygons
(layer, net, kind, src, pts), vias (silindir: x, y, r_drill, r_pad, z0, z1), unsupported, warnings, counts.

Kaynak notu: geometri kurallari (iz = dikdortgen + iki yarim daire uc, pad donusumu, Y ters cevirme) Elmer
hattindaki ElmerFEM_simulations/Claude_Integration/toolbox/elmer-mesh/kicad2gmsh.py ve kicad_net_dump.py'den
alindi; o araclar KiCad'in pcbnew modulune bagli, bu arac .kicad_pcb S-ifadesini kendisi okur (uv ile calisir).
"""

SKILL_VERSION = "3.0.0"
import argparse, json, math, sys

# ------------------------------------------------------------------ S-ifadesi
def sexp_parse(text):
    i, n = 0, len(text)
    stack, cur = [], []
    while i < n:
        c = text[i]
        if c == '(':
            stack.append(cur); cur = []; i += 1
        elif c == ')':
            done = cur; cur = stack.pop(); cur.append(done); i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j = i + 1; buf = []
            while text[j] != '"':
                if text[j] == '\\':
                    j += 1; buf.append({'n': '\n', 't': '\t'}.get(text[j], text[j]))
                else:
                    buf.append(text[j])
                j += 1
            cur.append(Str(''.join(buf))); i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '()':
                j += 1
            cur.append(text[i:j]); i = j
    return cur[0]


class Str(str):
    """Tirnakli dize (atomdan ayirt etmek icin)."""


def head(e):
    return e[0] if isinstance(e, list) and e else None


def kids(e, name):
    return [k for k in e[1:] if isinstance(k, list) and head(k) == name]


def kid(e, name):
    k = kids(e, name)
    return k[0] if k else None


def val(e, name, default=None, idx=1):
    k = kid(e, name)
    return k[idx] if k is not None and len(k) > idx else default


def num(x):
    return float(x)


def xy(e):
    return (num(e[1]), num(e[2]))

# ------------------------------------------------------------------ geometri
def rot(px, py, a_deg):
    """KiCad donusu (y asagi, ekranda saat yonu tersi pozitif)."""
    a = math.radians(a_deg); c, s = math.cos(a), math.sin(a)
    return (px * c + py * s, -px * s + py * c)


def circle3(p1, p2, p3):
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return None
    ux = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + (x3**2 + y3**2) * (y1 - y2)) / d
    uy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + (x3**2 + y3**2) * (x2 - x1)) / d
    return (ux, uy, math.hypot(x1 - ux, y1 - uy))


def arc_pts(p1, pm, p2, nseg_full):
    """start-mid-end yayini ornekle (uclar dahil)."""
    c = circle3(p1, pm, p2)
    if c is None:
        return [p1, p2]
    cx, cy, r = c
    a1 = math.atan2(p1[1] - cy, p1[0] - cx); am = math.atan2(pm[1] - cy, pm[0] - cx); a2 = math.atan2(p2[1] - cy, p2[0] - cx)
    def norm(a): return a % (2 * math.pi)
    sweep = norm(a2 - a1); through = norm(am - a1)
    if through > sweep:  # mid diger yonde
        sweep = sweep - 2 * math.pi
    n = max(2, int(math.ceil(abs(sweep) / (2 * math.pi) * nseg_full)))
    return [(cx + r * math.cos(a1 + sweep * k / n), cy + r * math.sin(a1 + sweep * k / n)) for k in range(n + 1)]


def stroke_poly(path, w, nseg_full):
    """Yol (nokta listesi) + genislik -> yuvarlak uclu, birlesimsiz kapali cokgen (tek segment ya da yay)."""
    r = w / 2.0; half = max(2, nseg_full // 2)
    if len(path) == 2 and math.hypot(path[1][0] - path[0][0], path[1][1] - path[0][1]) < 1e-9:
        cx, cy = path[0]
        return [(cx + r * math.cos(2 * math.pi * k / nseg_full), cy + r * math.sin(2 * math.pi * k / nseg_full)) for k in range(nseg_full)]
    def normal(i):
        if i == 0: a, b = path[0], path[1]
        elif i == len(path) - 1: a, b = path[-2], path[-1]
        else: a, b = path[i - 1], path[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
        return (-dy / L, dx / L)
    left = [(p[0] + r * normal(i)[0], p[1] + r * normal(i)[1]) for i, p in enumerate(path)]
    right = [(p[0] - r * normal(i)[0], p[1] - r * normal(i)[1]) for i, p in enumerate(path)]
    def cap(p, n_from):  # n_from: baslangic normali; 180 derece doner
        a0 = math.atan2(n_from[1], n_from[0])
        return [(p[0] + r * math.cos(a0 - math.pi * k / half), p[1] + r * math.sin(a0 - math.pi * k / half)) for k in range(1, half)]
    ne = normal(len(path) - 1); ns = normal(0)
    return left + cap(path[-1], ne) + right[::-1] + cap(path[0], (-ns[0], -ns[1]))


def rect_poly(sx, sy):
    return [(-sx / 2, -sy / 2), (sx / 2, -sy / 2), (sx / 2, sy / 2), (-sx / 2, sy / 2)]


def roundrect_poly(sx, sy, r, nseg_full):
    r = min(r, sx / 2, sy / 2)
    if r <= 1e-9:
        return rect_poly(sx, sy)
    q = max(1, nseg_full // 4); pts = []
    for (cx, cy, a0) in [(sx / 2 - r, -sy / 2 + r, -90), (sx / 2 - r, sy / 2 - r, 0), (-sx / 2 + r, sy / 2 - r, 90), (-sx / 2 + r, -sy / 2 + r, 180)]:
        for k in range(q + 1):
            a = math.radians(a0 + 90 * k / q); pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def area(p):
    return 0.5 * sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))


def clip_box(poly, box):
    """Sutherland-Hodgman, eksene hizali kutu (xmin,xmax,ymin,ymax)."""
    xmin, xmax, ymin, ymax = box
    def clip(pts, inside, inter):
        out = []
        for i in range(len(pts)):
            a, b = pts[i - 1], pts[i]
            ia, ib = inside(a), inside(b)
            if ib:
                if not ia: out.append(inter(a, b))
                out.append(b)
            elif ia:
                out.append(inter(a, b))
        return out
    def ix(xc):
        return lambda a, b: (xc, a[1] + (b[1] - a[1]) * (xc - a[0]) / (b[0] - a[0]))
    def iy(yc):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (yc - a[1]) / (b[1] - a[1]), yc)
    p = poly
    for ins, it in [(lambda q: q[0] >= xmin, ix(xmin)), (lambda q: q[0] <= xmax, ix(xmax)),
                    (lambda q: q[1] >= ymin, iy(ymin)), (lambda q: q[1] <= ymax, iy(ymax))]:
        if not p: break
        p = clip(p, ins, it)
    return p

# ------------------------------------------------------------------ ana okuma
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pcb'); ap.add_argument('out', nargs='?')
    ap.add_argument('--nets', default='', help='virgulle net adlari (bos: hepsi)')
    ap.add_argument('--clip', default='', help='xmin,xmax,ymin,ymax (mm, X/Y = CSX koordinati)')
    ap.add_argument('--arcseg', type=int, default=32, help='tam daire basina kenar sayisi')
    ap.add_argument('--thickness', type=float, default=None, help='stackup yoksa dielektrik kalinligi [mm]')
    ap.add_argument('--er', type=float, default=None, help='stackup yoksa / er verilmemisse epsilon_r')
    ap.add_argument('--tand', type=float, default=None, help='stackup yoksa loss tangent')
    ap.add_argument('--cu', type=float, default=0.035, help='stackup yoksa bakir kalinligi [mm]')
    ap.add_argument('--summary', action='store_true', help='kuru ozet: sayilari yaz')
    a = ap.parse_args()

    root = sexp_parse(open(a.pcb, encoding='utf-8').read())
    if head(root) != 'kicad_pcb':
        sys.exit('kicad_pcb degil')
    warnings, unsupported = [], {}
    def unsup(key, where=''):
        unsupported.setdefault(key, {'count': 0, 'example': where}); unsupported[key]['count'] += 1
    NS = a.arcseg
    F = lambda p: (p[0], -p[1])                     # KiCad -> CSX (Y ters)
    nets_keep = set(n for n in a.nets.split(',') if n) if a.nets else None
    box = tuple(float(v) for v in a.clip.split(',')) if a.clip else None

    # --- katmanlar ve net tablosu
    layer_defs = kid(root, 'layers')
    cu_layers = [str(l[1]) for l in layer_defs[1:] if len(l) > 2 and str(l[1]).endswith('.Cu')]
    net_table = {str(n[1]): str(n[2]) for n in kids(root, 'net') if len(n) > 2}
    def net_of(e):
        nn = kid(e, 'net_name')
        if nn is not None: return str(nn[1])
        n = kid(e, 'net')
        if n is None or len(n) < 2: return ''
        if len(n) > 2: return str(n[2])
        return str(n[1]) if isinstance(n[1], Str) else net_table.get(str(n[1]), '')

    # --- stackup
    setup = kid(root, 'setup'); st = kid(setup, 'stackup') if setup else None
    stack = []
    if st is not None:
        for l in kids(st, 'layer'):
            name = str(l[1]); typ = str(val(l, 'type', ''))
            t = val(l, 'thickness'); t = num(t) if t is not None else 0.0
            if kid(l, 'addsublayer') is not None:
                warnings.append(f'stackup {name}: addsublayer var; yalniz ilk alt katman okundu')
            if typ == 'copper' or name.endswith('.Cu'):
                stack.append({'name': name, 'kind': 'copper', 't': t})
            elif 'Mask' in typ:
                stack.append({'name': name, 'kind': 'mask', 't': t, 'er': num(val(l, 'epsilon_r', 3.3)), 'tand': num(val(l, 'loss_tangent', 0))})
            elif typ in ('core', 'prepreg') or name.startswith('dielectric'):
                er = val(l, 'epsilon_r'); td = val(l, 'loss_tangent')
                if er is None: warnings.append(f'stackup {name}: epsilon_r yok -> --er ya da 4.5')
                stack.append({'name': name, 'kind': 'dielectric', 't': t, 'material': str(val(l, 'material', '')),
                              'er': a.er if er is None and a.er else num(er) if er is not None else 4.5,
                              'tand': num(td) if td is not None else (a.tand or 0.0)})
            # silk, paste: gecilir (kalinlik/malzeme yok)
    if not stack:
        th = a.thickness
        gt = val(kid(root, 'general'), 'thickness')
        if th is None:
            th = (num(gt) if gt is not None else 1.6) - 2 * a.cu
        if len(cu_layers) != 2:
            warnings.append(f'STACKUP YOK ve {len(cu_layers)} bakir katman: dielektrikler esit bolundu (dogrulanmadi)')
        warnings.append(f'STACKUP YOK: kullanici/varsayilan degerler: dielektrik {th:.4f} mm toplam, er {a.er or 4.5}, tand {a.tand or 0}, bakir {a.cu} mm '
                        f'(general thickness {gt})')
        ndiel = max(1, len(cu_layers) - 1)
        for i, c in enumerate(cu_layers):
            stack.append({'name': c, 'kind': 'copper', 't': a.cu})
            if i < len(cu_layers) - 1:
                stack.append({'name': f'dielectric {i+1}', 'kind': 'dielectric', 't': th / ndiel, 'material': '?', 'er': a.er or 4.5, 'tand': a.tand or 0.0})
    # z: alttan yukari, bakir kalinligi yigina katilmaz
    z = 0.0; cu = {}
    order = list(reversed(stack))                      # KiCad stackup ustten alta yazar
    first_cu = next(i for i, s in enumerate(order) if s['kind'] == 'copper')
    last_cu = max(i for i, s in enumerate(order) if s['kind'] == 'copper')
    # alttaki maske: z < 0
    zb = 0.0
    for s in reversed(order[:first_cu]):
        if s['kind'] == 'mask':
            s['z0'], s['z1'] = zb - s['t'], zb; zb -= s['t']
    for i in range(first_cu, len(order)):
        s = order[i]
        if s['kind'] == 'copper':
            s['z'] = z
            side = 'bottom' if i == first_cu else ('top' if i == last_cu else 'inner')
            s['side'] = side; cu[s['name']] = {'z': z, 't': s['t'], 'side': side}
        else:
            s['z0'], s['z1'] = z, z + s['t']; z += s['t']
    stack = list(reversed(order))
    for c in cu_layers:
        if c not in cu:
            warnings.append(f'katman {c} stackup icinde yok');
    cu_set = [c for c in cu_layers if c in cu]

    def expand_layers(ls):
        out = []
        for l in ls:
            l = str(l)
            if l in ('*.Cu',): out += cu_set
            elif l == 'F&B.Cu': out += [c for c in cu_set if cu[c]['side'] in ('top', 'bottom')]
            elif l in cu: out.append(l)
        return list(dict.fromkeys(out))

    polygons, vias = [], []
    counts = {}
    def cnt(k): counts[k] = counts.get(k, 0) + 1

    def add_poly(layer, net, kind, src, pts_kicad):
        if nets_keep is not None and net not in nets_keep: return
        pts = [F(p) for p in pts_kicad]
        if area(pts) < 0: pts = pts[::-1]          # saat yonu tersi
        if box:
            pts = clip_box(pts, box)
            if len(pts) < 3 or abs(area(pts)) < 1e-12: return
        polygons.append({'layer': layer, 'net': net, 'kind': kind, 'src': src, 'pts': [[round(x, 6), round(y, 6)] for x, y in pts]})
        cnt('poly_' + kind)

    # --- izler
    for s in kids(root, 'segment'):
        L = str(val(s, 'layer')); cnt('segment')
        if L not in cu: unsup('segment katmani stackup disi', L); continue
        p1, p2 = xy(kid(s, 'start')), xy(kid(s, 'end')); w = num(val(s, 'width'))
        add_poly(L, net_of(s), 'segment', f'segment {p1}->{p2} w{w}', stroke_poly([p1, p2], w, NS))
    for s in kids(root, 'arc'):
        L = str(val(s, 'layer')); cnt('arc')
        if L not in cu: unsup('arc katmani stackup disi', L); continue
        p1, pm, p2 = xy(kid(s, 'start')), xy(kid(s, 'mid')), xy(kid(s, 'end')); w = num(val(s, 'width'))
        add_poly(L, net_of(s), 'arc', f'arc {p1}->{p2} w{w}', stroke_poly(arc_pts(p1, pm, p2, NS), w, NS))

    # --- via
    for v in kids(root, 'via'):
        cnt('via')
        if v[1:2] and v[1] in ('blind', 'micro', 'buried'): warnings.append(f'via tipi {v[1]}: katman araligi kadar silindir')
        x, y = xy(kid(v, 'at')); dia = num(val(v, 'size')); drill = num(val(v, 'drill'))
        ls = expand_layers(kid(v, 'layers')[1:]); net = net_of(v)
        if nets_keep is not None and net not in nets_keep: continue
        X, Y = F((x, y))
        if box and not (box[0] <= X <= box[1] and box[2] <= Y <= box[3]): continue
        zs = [cu[l]['z'] for l in ls]
        vias.append({'x': X, 'y': Y, 'r_drill': drill / 2, 'r_pad': dia / 2, 'z0': min(zs), 'z1': max(zs), 'layers': ls, 'net': net, 'kind': 'via', 'src': f'via {x},{y}'})
        for l in ls:
            add_poly(l, net, 'via_pad', f'via {x},{y}', [(x + dia / 2 * math.cos(2 * math.pi * k / NS), y + dia / 2 * math.sin(2 * math.pi * k / NS)) for k in range(NS)])

    # --- zone dolgulari (dosyadaki filled_polygon; yeniden doldurma yok)
    for zn in kids(root, 'zone'):
        cnt('zone'); net = net_of(zn)
        fps = kids(zn, 'filled_polygon')
        if kid(zn, 'keepout') is not None or kid(zn, 'rule_area') is not None:
            cnt('zone_keepout'); continue
        if not fps:
            unsup('zone dolgusu yok (doldurulmamis ya da filled_polygon yok)', net); continue
        for fp in fps:
            L = str(val(fp, 'layer'))
            if L not in cu: continue
            pts = pts_list(kid(fp, 'pts'), NS, unsup)
            add_poly(L, net, 'zone', f'zone {net} {L}', pts)

    # --- bakir grafikler (kart duzeyi)
    def graphic(e, tf, src_prefix, net=''):
        L = val(e, 'layer'); L = str(L) if L is not None else ''
        if L not in cu: return False
        nm = head(e)[3:] if head(e).startswith(('gr_', 'fp_')) else head(e)
        stroke = kid(e, 'stroke'); w = num(val(stroke, 'width', 0)) if stroke is not None else num(val(e, 'width', 0))
        fill = val(e, 'fill'); filled = str(fill) in ('yes', 'solid')
        if nm == 'poly':
            pts = [tf(p) for p in pts_list(kid(e, 'pts'), NS, unsup)]
            add_poly(L, net, 'graphic', f'{src_prefix}{nm}', pts)
            if w > 0: unsup('bakir poly kenar cizgisi (stroke) yok sayildi', src_prefix)
        elif nm == 'rect':
            (x1, y1), (x2, y2) = xy(kid(e, 'start')), xy(kid(e, 'end'))
            c = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
            if filled: add_poly(L, net, 'graphic', f'{src_prefix}rect', [tf(p) for p in c])
            elif w > 0:
                for i in range(4): add_poly(L, net, 'graphic', f'{src_prefix}rect-kenar', stroke_poly([tf(c[i]), tf(c[(i + 1) % 4])], w, NS))
        elif nm == 'line':
            add_poly(L, net, 'graphic', f'{src_prefix}line', stroke_poly([tf(xy(kid(e, 'start'))), tf(xy(kid(e, 'end')))], w, NS))
        elif nm == 'arc':
            add_poly(L, net, 'graphic', f'{src_prefix}arc', stroke_poly([tf(p) for p in arc_pts(xy(kid(e, 'start')), xy(kid(e, 'mid')), xy(kid(e, 'end')), NS)], w, NS))
        elif nm == 'circle':
            c = tf(xy(kid(e, 'center'))); e2 = tf(xy(kid(e, 'end'))); r = math.hypot(e2[0] - c[0], e2[1] - c[1])
            if filled: add_poly(L, net, 'graphic', f'{src_prefix}circle', [(c[0] + r * math.cos(2 * math.pi * k / NS), c[1] + r * math.sin(2 * math.pi * k / NS)) for k in range(NS)])
            else: unsup('bakir halka (doldurulmamis circle)', src_prefix)
        else:
            unsup(f'bakir grafik {nm}', src_prefix)
        cnt('copper_graphic'); return True

    ident = lambda p: p
    for e in root[1:]:
        if isinstance(e, list) and head(e) in ('gr_poly', 'gr_rect', 'gr_line', 'gr_arc', 'gr_circle', 'gr_curve'):
            graphic(e, ident, '', net_of(e) if kid(e, 'net') is not None else '')
        elif isinstance(e, list) and head(e) in ('gr_text', 'gr_text_box') and str(val(e, 'layer', '')) in cu:
            unsup('bakir metin (gr_text)', '')

    # --- footprint'ler
    edge_prims = []
    for fp in kids(root, 'footprint'):
        cnt('footprint')
        at = kid(fp, 'at'); fx, fy = num(at[1]), num(at[2]); fa = num(at[3]) if len(at) > 3 else 0.0
        ref = next((str(p[2]) for p in kids(fp, 'property') if str(p[1]) == 'Reference'), '?')
        tf = lambda p, fx=fx, fy=fy, fa=fa: (fx + rot(p[0], p[1], fa)[0], fy + rot(p[0], p[1], fa)[1])
        for e in fp[1:]:
            if not isinstance(e, list): continue
            h = head(e)
            if h in ('fp_poly', 'fp_rect', 'fp_line', 'fp_arc', 'fp_circle'):
                L = str(val(e, 'layer', ''))
                if L == 'Edge.Cuts': edge_prims.append((e, tf))
                elif L in cu: graphic(e, tf, f'{ref} ')
            elif h == 'fp_text' and str(val(e, 'layer', '')) in cu:
                unsup('bakir metin (fp_text)', ref)
            elif h == 'zone':
                unsup('footprint icinde zone', ref)
        for p in kids(fp, 'pad'):
            cnt('pad')
            num_ = str(p[1]); typ = str(p[2]); shape = str(p[3])
            pat = kid(p, 'at'); px, py = num(pat[1]), num(pat[2]); pa = num(pat[3]) if len(pat) > 3 else fa
            sx, sy = xy(kid(p, 'size')); net = net_of(p)
            ls = expand_layers(kid(p, 'layers')[1:] if kid(p, 'layers') else [])
            if kid(p, 'padstack') is not None: unsup('padstack (katman basina farkli sekil): on katman sekli kullanildi', f'{ref}.{num_}')
            if typ == 'np_thru_hole':
                cnt('pad_npth'); continue
            if shape == 'rect': loc = rect_poly(sx, sy)
            elif shape == 'roundrect':
                loc = roundrect_poly(sx, sy, num(val(p, 'roundrect_rratio', 0.25)) * min(sx, sy), NS)
                if kid(p, 'chamfer_ratio') is not None and kid(p, 'chamfer') is not None: unsup('roundrect pah (chamfer) yok sayildi', f'{ref}.{num_}')
            elif shape == 'circle':
                loc = [(sx / 2 * math.cos(2 * math.pi * k / NS), sx / 2 * math.sin(2 * math.pi * k / NS)) for k in range(NS)]
            elif shape == 'oval':
                if abs(sx - sy) < 1e-9: loc = [(sx / 2 * math.cos(2 * math.pi * k / NS), sx / 2 * math.sin(2 * math.pi * k / NS)) for k in range(NS)]
                elif sx > sy: loc = stroke_poly([(-(sx - sy) / 2, 0), ((sx - sy) / 2, 0)], sy, NS)
                else: loc = stroke_poly([(0, -(sy - sx) / 2), (0, (sy - sx) / 2)], sx, NS)
            else:
                unsup(f'pad sekli {shape}: dikdortgen yaklasimi', f'{ref}.{num_}'); loc = rect_poly(sx, sy)
            dr = kid(p, 'drill')
            off = (0.0, 0.0)
            if dr is not None and kid(dr, 'offset') is not None:
                off = xy(kid(dr, 'offset')); unsup('pad drill offset: bakir merkezi kaydirildi, delik pad merkezinde', f'{ref}.{num_}')
            cx, cy = tf((px, py))
            pts = [(cx + rot(u + off[0], v + off[1], pa)[0], cy + rot(u + off[0], v + off[1], pa)[1]) for (u, v) in loc]
            for L in ls:
                add_poly(L, net, 'pad', f'{ref}.{num_}', pts)
            if typ == 'thru_hole' and dr is not None:
                d = [t for t in dr[1:] if not isinstance(t, list)]
                if d and str(d[0]) == 'oval': unsup('oval delik: silindir (kucuk cap) yaklasimi', f'{ref}.{num_}'); d = d[1:]
                r = min(num(t) for t in d) / 2 if d else 0
                X, Y = F((cx, cy))
                if (nets_keep is None or net in nets_keep) and (not box or (box[0] <= X <= box[1] and box[2] <= Y <= box[3])) and ls:
                    zs = [cu[l]['z'] for l in ls]
                    vias.append({'x': X, 'y': Y, 'r_drill': r, 'r_pad': min(sx, sy) / 2, 'z0': min(zs), 'z1': max(zs), 'layers': ls, 'net': net, 'kind': 'pth', 'src': f'{ref}.{num_}'})

    # --- Edge.Cuts -> kapali donguler
    for e in root[1:]:
        if isinstance(e, list) and head(e) in ('gr_line', 'gr_arc', 'gr_rect', 'gr_circle', 'gr_poly', 'gr_curve') and str(val(e, 'layer', '')) == 'Edge.Cuts':
            edge_prims.append((e, ident))
    loops, open_segs = [], []
    for e, tf in edge_prims:
        nm = head(e)[3:]
        if nm == 'line': open_segs.append([tf(xy(kid(e, 'start'))), tf(xy(kid(e, 'end')))])
        elif nm == 'arc': open_segs.append([tf(p) for p in arc_pts(xy(kid(e, 'start')), xy(kid(e, 'mid')), xy(kid(e, 'end')), NS)])
        elif nm == 'rect':
            (x1, y1), (x2, y2) = xy(kid(e, 'start')), xy(kid(e, 'end')); loops.append([tf(p) for p in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]])
        elif nm == 'circle':
            c = tf(xy(kid(e, 'center'))); e2 = tf(xy(kid(e, 'end'))); r = math.hypot(e2[0] - c[0], e2[1] - c[1])
            loops.append([(c[0] + r * math.cos(2 * math.pi * k / NS), c[1] + r * math.sin(2 * math.pi * k / NS)) for k in range(NS)])
        elif nm == 'poly': loops.append([tf(p) for p in pts_list(kid(e, 'pts'), NS, unsup)])
        else: unsup(f'Edge.Cuts {nm}', '')
    tol = 1e-3
    while open_segs:
        chain = open_segs.pop(0)
        grown = True
        while grown and math.hypot(chain[0][0] - chain[-1][0], chain[0][1] - chain[-1][1]) > tol:
            grown = False
            for i, sgm in enumerate(open_segs):
                if math.hypot(sgm[0][0] - chain[-1][0], sgm[0][1] - chain[-1][1]) <= tol: chain += sgm[1:]
                elif math.hypot(sgm[-1][0] - chain[-1][0], sgm[-1][1] - chain[-1][1]) <= tol: chain += sgm[::-1][1:]
                else: continue
                open_segs.pop(i); grown = True; break
        if math.hypot(chain[0][0] - chain[-1][0], chain[0][1] - chain[-1][1]) <= tol:
            loops.append(chain[:-1])
        else:
            warnings.append(f'Edge.Cuts acik zincir ({len(chain)} nokta), kapanmadi')
    outline = []
    for lp in loops:
        p = [F(q) for q in lp]
        if area(p) < 0: p = p[::-1]
        outline.append([[round(x, 6), round(y, 6)] for x, y in p])
    outline.sort(key=lambda p: -abs(area(p)))
    allp = [q for lp in outline for q in lp] or [q for pg in polygons for q in pg['pts']]
    bbox = [min(q[0] for q in allp), max(q[0] for q in allp), min(q[1] for q in allp), max(q[1] for q in allp)] if allp else None
    if not outline: warnings.append('Edge.Cuts kapali dongu yok: bbox bakirdan')

    out = {'source': a.pcb, 'kicad_version': str(val(root, 'version', '')), 'generator_version': str(val(root, 'generator_version', '')),
           'units': 'mm', 'coord': 'X = x_kicad, Y = -y_kicad, z yukari; z = 0 en alt bakir; bakir kalinligi z yiginina katilmaz',
           'arcseg': NS, 'nets_filter': sorted(nets_keep) if nets_keep else None, 'clip': list(box) if box else None,
           'stackup': stack, 'copper_layers': cu, 'outline': outline, 'bbox': bbox,
           'polygons': polygons, 'vias': vias, 'unsupported': unsupported, 'warnings': warnings, 'counts': counts}
    if a.out:
        json.dump(out, open(a.out, 'w', encoding='utf-8'), indent=1)
    nets_all = sorted(set(net_table.values()) | {p['net'] for p in polygons} | {v['net'] for v in vias})
    print(f'kart: {a.pcb} (format {out["kicad_version"]}, KiCad {out["generator_version"]})')
    print('stackup (ustten alta):')
    for s in stack:
        zz = f'z={s["z"]:.4f}' if 'z' in s else (f'z={s["z0"]:.4f}..{s["z1"]:.4f}' if 'z0' in s else 'z yok')
        extra = f' er={s["er"]} tand={s["tand"]}' if 'er' in s else ''
        print(f'  {s["kind"]:10s} {s["name"]:14s} t={s["t"]:.4f} {zz}{extra}')
    print(f'bakir katmanlar: {cu_set}')
    print(f'outline donguleri: {len(outline)} | bbox (X,Y mm): {bbox}')
    print(f'ogeler: ' + ', '.join(f'{k}={v}' for k, v in sorted(counts.items())))
    print(f'cikan cokgen: {len(polygons)} | via/pth silindir: {len(vias)} | net sayisi: {len([n for n in nets_all if n])}')
    if a.summary:
        per = {}
        for p in polygons: per.setdefault((p['layer'], p['kind']), 0); per[(p['layer'], p['kind'])] += 1
        for k in sorted(per): print(f'  {k[0]:8s} {k[1]:10s} {per[k]}')
    print('okunamayan/desteklenmeyen: ' + ('yok' if not unsupported else ''))
    for k, v in unsupported.items(): print(f'  {k}: {v["count"]} (ornek: {v["example"]})')
    for w_ in warnings: print('UYARI: ' + w_)


def pts_list(pts, NS, unsup):
    """(pts (xy ..) (arc (start)(mid)(end)) ...) -> KiCad koordinatli nokta listesi."""
    out = []
    for e in pts[1:]:
        if head(e) == 'xy': out.append(xy(e))
        elif head(e) == 'arc':
            ap_ = arc_pts(xy(kid(e, 'start')), xy(kid(e, 'mid')), xy(kid(e, 'end')), NS)
            out += ap_ if not out else (ap_[1:] if math.hypot(ap_[0][0] - out[-1][0], ap_[0][1] - out[-1][1]) < 1e-9 else ap_)
        else: unsup(f'pts ogesi {head(e)}', '')
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < 1e-9: out = out[:-1]
    return out


if __name__ == '__main__':
    main()
