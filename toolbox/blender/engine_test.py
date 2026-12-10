"""T-018 adim 0: basiz motor sinamasi. Calistir: blender -b --factory-startup -P toolbox/blender/engine_test.py -- OUTDIR
Kucuk sahne (duzlem + kup + isik + kamera), 1280x720, her motorla 1 kare; sure ve hata yazar."""

SKILL_VERSION = "3.0.0"
import bpy, sys, time, os, traceback
out = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else '.'
os.makedirs(out, exist_ok=True)
try:
    import gpu
    print('GPU backend:', gpu.platform.backend_type_get(), '| vendor:', gpu.platform.vendor_get(),
          '| renderer:', gpu.platform.renderer_get(), '| version:', gpu.platform.version_get())
except Exception as e:
    print('GPU bilgisi alinamadi:', repr(e))
sc = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.mesh.primitive_plane_add(size=6)
bpy.ops.mesh.primitive_cube_add(size=1.5, location=(0, 0, 0.75))
m = bpy.data.materials.new('m'); m.use_nodes = True
m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.2, 0.4, 0.8, 1)
bpy.context.active_object.data.materials.append(m)
bpy.ops.object.light_add(type='SUN', location=(3, -3, 6))
bpy.ops.object.camera_add(location=(6, -6, 4.5), rotation=(1.1, 0, 0.785)); sc.camera = bpy.context.active_object
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1280, 720, 100
items = [e.identifier for e in type(sc.render).bl_rna.properties['engine'].enum_items]
print('Motorlar:', items)
def gpuinfo():
    try:
        import gpu
        print('GPU backend:', gpu.platform.backend_type_get(), '| vendor:', gpu.platform.vendor_get(),
              '| renderer:', gpu.platform.renderer_get(), '| version:', gpu.platform.version_get())
    except Exception as e:
        print('GPU bilgisi alinamadi:', repr(e))
for eng in ('BLENDER_WORKBENCH', 'BLENDER_EEVEE', 'CYCLES'):
    try:
        sc.render.engine = eng
        if eng == 'CYCLES':
            sc.cycles.device = 'CPU'; sc.cycles.samples = 64
        if eng.startswith('BLENDER_EEVEE'):
            try: sc.eevee.taa_render_samples = 64
            except Exception: pass
        sc.render.filepath = os.path.join(out, f'test_{eng}.png')
        t = time.time(); bpy.ops.render.render(write_still=True)
        print(f'SONUC {eng}: TAMAM {time.time() - t:.2f} s'); gpuinfo()
    except Exception:
        print(f'SONUC {eng}: HATA'); traceback.print_exc()
