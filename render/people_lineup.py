"""Close-up line-up of real residents for look-dev (faces, ages, bodies, outfits) + two zombies.
blender -b -P people_lineup.py -- <run_dir> <out.png>"""
import json, math, os, random, sys
import bpy, mathutils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assets  # noqa: E402
import people as PG  # noqa: E402

run, out = sys.argv[sys.argv.index("--") + 1:][:2]
attrs = json.load(open(os.path.join(run, "people_all.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
M = assets.Mats()
# Pick a spread: every profession, every age band.
want, seen = [], set()
for i, a in enumerate(attrs):
    key = (a["prof"], a["years"] // 20, a["sex"])
    if key not in seen:
        seen.add(key)
        want.append(i)
want = want[:26] + [i for i, a in enumerate(attrs) if a["prof"] == "soldier"][:1] + [i for i, a in enumerate(attrs) if a.get("prepper")][:1]
pl = bpy.data.objects.new("ground", bpy.data.meshes.new("g"))
import bmesh  # noqa: E402
bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=40); bm.to_mesh(pl.data); bm.free()
pl.data.materials.append(M.get("#b9b4aa", "concrete"))
sc.collection.objects.link(pl)
for k, i in enumerate(want + [want[0], want[5]]):
    z = k >= len(want)
    L = PG.look_for(i, attrs[i], random.Random(1000 + i))
    me = PG.build_mesh(f"p{k}", attrs[i], L, random.Random(i), zombie=z)
    for mt in PG.materials_for(M, L, zombie=z):
        me.materials.append(mt)
    o = bpy.data.objects.new(f"p{k}", me)
    o.location = ((k % 10) * 1.6 - 7.2, -(k // 10) * 2.2 + 2.2, 0)
    o.rotation_euler = (math.radians(14 if z else (8 if attrs[i]["years"] >= 75 else 0)), 0, math.radians(155))
    sc.collection.objects.link(o)
    print(k, attrs[i]["years"], "F" if attrs[i]["sex"] == 0 else "M", attrs[i]["prof"], "ZOMBIE" if z else "")
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.render.resolution_x, sc.render.resolution_y = 1800, 1000
sc.view_settings.view_transform = "AgX"
sc.eevee.taa_render_samples = 32
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.62, 0.72, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.7
sd = bpy.data.lights.new("s", "SUN"); sd.energy = 3.2; sd.angle = 0.05
so = bpy.data.objects.new("s", sd); so.rotation_euler = (math.radians(45), 0, math.radians(-30)); sc.collection.objects.link(so)
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = 17
co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
co.rotation_euler = (math.radians(68), 0, math.radians(-12))
v = co.rotation_euler.to_matrix() @ mathutils.Vector((0, 0, -1))
co.location = mathutils.Vector((0, 0, 1.0)) - v * 60
cd.clip_end = 500
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
