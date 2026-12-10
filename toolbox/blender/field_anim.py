"""Basiz Blender: openEMS tek duzlem |E|(t) dokumunden (h5_to_npz.py ciktisi) alan animasyonu + duragan kareler.
Calistir (proje kokunden):
  blender -b --factory-startup -P toolbox/blender/field_anim.py -- NPZ OUTDIR [--frames 300] [--fps 30]
        [--engine BLENDER_EEVEE|BLENDER_WORKBENCH|CYCLES] [--stills 0.6,0.9,1.3] [--only-stills] [--res 1280x720]
        [--db 40] [--zscale 2.0] [--title "..."] [--labels "J1:127.6:-95.6;U3:142.0:-95.6"]
Olcek: s = clip((20 log10(|E|/maks) + db) / db, 0, 1)  (tum dokumun maksimumuna gore, log, alt sinir -db dB).
  Yukseklik = zscale * s mm (bakirin 0.05 mm ustunde), renk tek tonlu ardisik (acik -> koyu mavi), saydamlik s ile.
Kareler: video karesi k -> dokum zamani dogrusal (t0..tN), iki dokum karesi arasi dogrusal enterpolasyon (|E| dB uzayinda degil, s uzayinda).
Birim: 1 Blender birimi = 1 mm. Koordinatlar dokum kutusunun merkezine kaydirilir."""

SKILL_VERSION = "3.0.0"
import bpy, sys, os, time, math
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def opt(name, default):
    return argv[argv.index(name) + 1] if name in argv else default
NPZ, OUT = argv[0], argv[1]
NF = int(opt('--frames', 300)); FPS = int(opt('--fps', 30)); ENGINE = opt('--engine', 'BLENDER_EEVEE')
STILLS = [float(v) for v in opt('--stills', '0.6,0.9,1.3').split(',') if v]
ONLY_STILLS = '--only-stills' in argv
RX, RY = [int(v) for v in opt('--res', '1280x720').split('x')]
DB = float(opt('--db', 40)); ZS = float(opt('--zscale', 2.0))
TITLE = opt('--title', 'sensor_node USB D±: |E|, taş içinde F.Cu altı (openEMS)')
LABELS = [(a, float(b), float(c)) for a, b, c in (s.split(':') for s in opt('--labels', '').split(';') if s)]
OUT = os.path.abspath(OUT)   # Blender goreli yolu surucu kokunden cozer
os.makedirs(OUT, exist_ok=True)
T0 = time.time()

D = np.load(NPZ)
t = D['t_s']; X = D['x_mm']; Y = D['y_mm']; A = D['Emag'].astype(np.float64)
N, ny, nx = A.shape
amax = A.max()
S = np.clip((20 * np.log10(np.maximum(A, 1e-30) / amax) + DB) / DB, 0, 1).astype(np.float32)   # (N, ny, nx)
cx, cy = 0.5 * (X[0] + X[-1]), 0.5 * (Y[0] + Y[-1])
H = float(D['h_mm']) if 'h_mm' in D else 1.53
print(f'veri: {N} kare, {t[0]*1e9:.3f}-{t[-1]*1e9:.3f} ns, izgara {nx}x{ny}, |E| maks {amax:.4g} V/m, olcek -{DB:.0f} dB')

def srgb2lin(h):
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
RAMP = np.array([srgb2lin(c) for c in ('#e3eefc', '#9cc2f0', '#4a86d6', '#1f59b0', '#0b3373')])   # tek ton, acik -> koyu

def ramp(s):
    p = s * (len(RAMP) - 1); i = np.minimum(p.astype(int), len(RAMP) - 2); f = (p - i)[..., None]
    return RAMP[i] * (1 - f) + RAMP[i + 1] * f

# ---------------- sahne -----------------
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
sc.unit_settings.system = 'NONE'

def mat(name, hexcol, rough=0.6, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']; c = (*srgb2lin(hexcol), 1)
    b.inputs['Base Color'].default_value = c; b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if emit:
        b.inputs['Emission Color'].default_value = c; b.inputs['Emission Strength'].default_value = emit
    return m

def add_mesh(name, verts, faces, material):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob); ob.data.materials.append(material)
    return ob

# tas (karti dokum kutusuyla sinirla degil, model bbox)
bx = D['bbox'] if 'bbox' in D else np.array([X[0], X[-1], Y[0], Y[-1]])
x0, x1, y0, y1 = bx[0] - cx, bx[1] - cx, bx[2] - cy, bx[3] - cy
V = [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0), (x0, y0, H), (x1, y0, H), (x1, y1, H), (x0, y1, H)]
F = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
add_mesh('tas', V, F, mat('fr4', '#d9d6cc', rough=0.9))

# F.Cu bakir (dokum: mat, iz/pad: parlak); B.Cu tasin altinda, cizilmez
if 'poly_off' in D:
    m_gnd, m_sig = mat('gnd', '#c9b48f', rough=0.55, metal=0.3), mat('sig', '#c8702e', rough=0.35, metal=0.6)
    P, off = D['poly_xy'], D['poly_off']
    for k in range(len(off) - 1):
        if D['poly_layer'][k] != 0: continue
        pts = P[off[k]:off[k + 1]]
        if len(pts) > 2 and np.allclose(pts[0], pts[-1]): pts = pts[:-1]
        z = H + (0.012 if D['poly_net'][k] else 0.006)
        ob = add_mesh(f'cu{k}', [(p[0] - cx, p[1] - cy, z) for p in pts], [list(range(len(pts)))], m_sig if D['poly_net'][k] else m_gnd)
    m_via = mat('via', '#5a5a5a', rough=0.5, metal=0.5)
    for (vx, vy, vr) in D['via_xyr']:
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=vr, depth=0.03, location=(vx - cx, vy - cy, H + 0.02))
        bpy.context.active_object.data.materials.append(m_via)

# alan yuzeyi (izgara)
gx, gy = np.meshgrid(X - cx, Y - cy)
verts = np.stack([gx.ravel(), gy.ravel(), np.full(gx.size, H + 0.05)], 1)
idx = np.arange(nx * ny).reshape(ny, nx)
faces = np.stack([idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()], 1).tolist()
mf = bpy.data.materials.new('alan'); mf.use_nodes = True
nt = mf.node_tree; b = nt.nodes['Principled BSDF']
ac = nt.nodes.new('ShaderNodeAttribute'); ac.attribute_name = 'col'
aa = nt.nodes.new('ShaderNodeAttribute'); aa.attribute_name = 'a'
nt.links.new(ac.outputs['Color'], b.inputs['Base Color']); nt.links.new(ac.outputs['Color'], b.inputs['Emission Color'])
b.inputs['Emission Strength'].default_value = 0.35; b.inputs['Roughness'].default_value = 0.7
nt.links.new(aa.outputs['Fac'], b.inputs['Alpha'])
try: mf.surface_render_method = 'BLENDED'
except Exception: pass
field = add_mesh('alan', verts, faces, mf)
for p in field.data.polygons: p.use_smooth = True
field.data.attributes.new('col', 'FLOAT_COLOR', 'POINT'); field.data.attributes.new('a', 'FLOAT', 'POINT')
Z0 = H + 0.05

def s_at(frame):
    """video karesi -> (s alani, zaman)"""
    u = (frame - 1) / max(NF - 1, 1) * (N - 1); i = min(int(u), N - 2); f = u - i
    return S[i] * (1 - f) + S[i + 1] * f, t[i] * (1 - f) + t[i + 1] * f

txt_t = None
def update(frame):
    s, tt = s_at(frame)
    co = verts.copy(); co[:, 2] = Z0 + ZS * s.ravel()
    me = field.data
    me.vertices.foreach_set('co', co.ravel().astype(np.float32))
    col = np.concatenate([ramp(s.ravel()), np.ones((s.size, 1))], 1).astype(np.float32)
    me.attributes['col'].data.foreach_set('color', col.ravel())
    me.attributes['a'].data.foreach_set('value', np.clip(0.15 + 0.85 * s.ravel() ** 0.8, 0, 1).astype(np.float32) * (s.ravel() > 0.02))
    me.update()
    if txt_t is not None: txt_t.data.body = f't = {tt*1e9:.3f} ns'

def handler(scene, *_):
    update(scene.frame_current)

# metinler
m_txt = mat('yazi', '#333333', rough=0.9)
def text(body, loc, size, rot=(0, 0, 0), align='LEFT'):
    cu = bpy.data.curves.new('t', 'FONT'); cu.body = body; cu.size = size; cu.align_x = align
    ob = bpy.data.objects.new('txt', cu); ob.location = loc; ob.rotation_euler = rot; sc.collection.objects.link(ob)
    ob.data.materials.append(m_txt); return ob
for name, lx, ly in LABELS:
    text(name, (lx - cx, ly - cy, H + 0.02), 0.8, align='CENTER')

# kamera ve isik
tgt = bpy.data.objects.new('hedef', None); tgt.location = (0, 0.8, 0.5); sc.collection.objects.link(tgt)
cam = bpy.data.objects.new('kamera', bpy.data.cameras.new('kamera')); sc.collection.objects.link(cam)
cam.location = (0, -27.0, 23.0); cam.data.lens = 40; cam.data.clip_start = 0.1; cam.data.clip_end = 500
c = cam.constraints.new('TRACK_TO'); c.target = tgt; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
sc.camera = cam
# zaman ve baslik kamera onunde (kameraya bagli, sabit ekran konumu)
def hud(body, ox, oy, size):
    ob = text(body, (ox, oy, -6.0), size); ob.parent = cam; return ob
hud(TITLE, -2.6, 1.36, 0.11)
txt_t = hud('t', -2.6, 1.2, 0.11)
hud(f'ölçek: 20·log10(|E|/maks), −{DB:.0f}…0 dB (yükseklik ve renk)', -2.6, -1.42, 0.08)
sun = bpy.data.objects.new('gunes', bpy.data.lights.new('gunes', 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 2.0; sun.rotation_euler = (math.radians(40), math.radians(15), math.radians(30))
w = bpy.data.worlds.new('dunya'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (*srgb2lin('#f7f7f5'), 1)
w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.7

# render ayarlari
sc.render.engine = ENGINE
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = RX, RY, 100
sc.render.fps = FPS; sc.frame_start, sc.frame_end = 1, NF
sc.render.use_lock_interface = True
try: sc.view_settings.view_transform = 'Standard'
except Exception: pass
if ENGINE == 'BLENDER_EEVEE':
    try: sc.eevee.taa_render_samples = 32
    except Exception: pass
if ENGINE == 'CYCLES':
    sc.cycles.device = 'CPU'; sc.cycles.samples = 64
bpy.app.handlers.frame_change_pre.append(handler)
print(f'sahne hazir: {time.time() - T0:.1f} s')

# duragan kareler
for ts in STILLS:
    k = int(round((ts * 1e-9 - t[0]) / (t[-1] - t[0]) * (NF - 1))) + 1
    sc.frame_set(k)
    sc.render.image_settings.file_format = 'PNG'
    sc.render.filepath = os.path.join(OUT, f'kare_{ts:.2f}ns.png')
    t1 = time.time(); bpy.ops.render.render(write_still=True)
    print(f'duragan {ts:.2f} ns (kare {k}): {time.time() - t1:.1f} s')
if ONLY_STILLS:
    sys.exit(0)

# video
ims = sc.render.image_settings
try: ims.media_type = 'VIDEO'
except Exception: pass
ims.file_format = 'FFMPEG'
sc.render.ffmpeg.format = 'MPEG4'; sc.render.ffmpeg.codec = 'H264'
sc.render.ffmpeg.constant_rate_factor = 'HIGH'; sc.render.ffmpeg.ffmpeg_preset = 'GOOD'
sc.render.filepath = os.path.join(OUT, 'alan_')
t1 = time.time(); bpy.ops.render.render(animation=True)
print(f'video: {NF} kare, {time.time() - t1:.1f} s, toplam {time.time() - T0:.1f} s')
