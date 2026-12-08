"""Vehicle line-up for look-dev: every model side by side on asphalt.
blender -b -P lineup.py -- <out.png>"""
import math, os, sys
import bpy, mathutils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assets  # noqa: E402

out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
plan = {"w": 80, "h": 40, "seed": 1, "river": [999, 1000], "main_y": 0, "roads": [], "bridges": [], "buildings": [], "lots": [],
        "paved": [], "parks": [], "fields": [], "trees": [], "features": [], "ponds": []}
T = assets.Town(plan, sc.collection, focus=(40, 20), radius=200)
T.B.box(40, 20, -0.05, 120, 60, 0.05, T.m("#2c2f33", "asphalt"), bevel=0)
kinds = ["sedan", "hatch", "wagon", "coupe", "suv", "pickup", "minivan", "taxi", "police", "van", "ambulance", "tractor",
         "firetruck", "schoolbus", "garbage", "semi"]
x = 0.0
for i, k in enumerate(kinds[:12]):
    T.vehicle(4 + i * 6.2, 26, 0.35, k)
for i, k in enumerate(kinds[12:]):
    T.vehicle(10 + i * 16, 14, 0.35, k)
T.vehicle(60, 6, 0.6, "sedan", state="wreck")
T.vehicle(68, 6, -0.3, "suv", state="burnt")
T.B.flush()
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.render.resolution_x, sc.render.resolution_y = 1600, 900
sc.view_settings.view_transform = "AgX"
sc.eevee.taa_render_samples = 32
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.5, 0.6, 0.75, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
sd = bpy.data.lights.new("s", "SUN"); sd.energy = 3.5; sd.angle = 0.03
so = bpy.data.objects.new("s", sd); so.rotation_euler = (math.radians(50), 0, math.radians(30)); sc.collection.objects.link(so)
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = 62
co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
co.rotation_euler = (math.radians(55), 0, math.radians(-30))
v = co.rotation_euler.to_matrix() @ mathutils.Vector((0, 0, -1))
co.location = mathutils.Vector((40, 18, 0)) - v * 200
cd.clip_end = 1000
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
