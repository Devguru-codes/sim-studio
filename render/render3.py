"""Render a shot from a recorded simulation window, with the detailed town.

blender -b -P render3.py -- --run ../runs/v3 --window ../runs/v3/shots/er --out ../renders/er
        --center 300 120 --size 40 [--cut 12 13] [--seconds 6] [--speed 1] [--res 1920 1080]
        [--samples 48] [--still] [--angle 58 -40] [--follow "Dana Reyes"] [--push 0.85]

--speed: simulated seconds per video second (1 = real time; 30 = time-lapse).
--follow: camera tracks a named character (smoothed). --push: ortho zoom at the end relative to start.
"""
import argparse, json, math, os, sys
import bpy, bmesh, mathutils
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assets  # noqa: E402
import campath  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--window", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--center", type=float, nargs=2, required=True)
ap.add_argument("--size", type=float, default=40)
ap.add_argument("--cut", type=int, nargs="*", default=[])
ap.add_argument("--seconds", type=float, default=6)
ap.add_argument("--speed", type=float, default=1.0)
ap.add_argument("--fps", type=int, default=30)
ap.add_argument("--res", type=int, nargs=2, default=[1920, 1080])
ap.add_argument("--samples", type=int, default=48)
ap.add_argument("--still", action="store_true")
ap.add_argument("--angle", type=float, nargs=2, default=[58, -40], help="tilt from vertical, azimuth (deg)")
ap.add_argument("--follow", default="")
ap.add_argument("--push", type=float, default=1.0)
ap.add_argument("--radius", type=float, default=0, help="full-detail radius (default from --size)")
ap.add_argument("--night-fill", action="store_true", help="a close shot at night: more moonlight, so faces read")
a = ap.parse_args(argv)
a.run, a.window, a.out = map(os.path.abspath, (a.run, a.window, a.out))
os.makedirs(a.out, exist_ok=True)

plan = json.load(open(os.path.join(a.run, "plan.json")))
people = json.load(open(os.path.join(a.run, "people.json")))
win = np.load(os.path.join(a.window, "window.npz"))
xy, st, act = win["xy"], win["st"], win["act"]
DT = float(win["dt"])
t0 = int(win["t0"])
n = xy.shape[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
coll = sc.collection

# ---------------- town
radius = a.radius or max(60.0, a.size * 1.6)
# See inside: in a close shot every building in view is a cutaway (roof off, walls at waist height). Wide shots keep roofs.
if a.size <= 90:
    reach = a.size * 0.9
    a.cut = sorted(set(a.cut) | {b["id"] for b in plan["buildings"] if b["kind"] not in ("bunker", "compound", "restroom")
                                 and abs(b["x"] + b["w"] / 2 - a.center[0]) < reach + b["w"] / 2
                                 and abs(b["y"] + b["h"] / 2 - a.center[1]) < reach + b["h"] / 2})
SLEEP = 12                                          # engine.ACTIONS.index("sleep")
damage = {"day": int(t0 * DT // 86400) + 1, "heli_gone": False, "breached": set(), "barricaded": set(), "blood": [], "broken_panes": set()}
ev_path = os.path.join(a.run, "events.jsonl")
if os.path.exists(ev_path):
    for line in open(ev_path):
        e = json.loads(line)
        if e["tick"] > t0:
            break
        if e["kind"] == "breach" and "bid" in e:
            damage["breached"].add(e["bid"])
        elif e["kind"] == "retaken":
            damage["breached"].discard(e["bid"])
        elif e["kind"] == "window_broken":
            damage["broken_panes"].add(tuple(e["pane"]))
        elif e["kind"] == "barricaded" and "bid" in e:
            damage["barricaded"].add(e["bid"])
        elif e["kind"] in ("helicopter", "airlift"):
            damage["heli_gone"] = True                       # it has flown: the pad stays empty
        elif e["kind"] in ("bitten", "mauled", "killed_zombie", "turned", "amputation") and "x" in e:
            damage["blood"].append((e["x"], e["y"]))
# Things that happen during this shot are animated, not baked in.
t_end = t0 + len(xy) - 1
breach_in, damage["anim_panes"] = {}, {}
if os.path.exists(ev_path):
    for line in open(ev_path):
        e = json.loads(line)
        if e["tick"] <= t0:
            continue
        if e["tick"] > t_end:
            break
        if e["kind"] == "breach" and "bid" in e:
            breach_in.setdefault(e["bid"], e["tick"])
        elif e["kind"] == "airlift":
            damage["heli_gone"], damage["heli_lift"] = True, e["tick"]    # it's back on the pad, and lifts off on camera
        elif e["kind"] == "window_broken":
            damage["anim_panes"].setdefault(tuple(e["pane"]), e["tick"])
damage["sim_cars"] = "v_sub" in win.files
for i in np.flatnonzero(st[0] == 3):                 # every body on the ground leaves a pool
    damage["blood"].append((float(xy[0, i, 0]), float(xy[0, i, 1])))
walked = campath.walked(xy, act != SLEEP, a.center, radius)              # no shelf or sofa where anyone walks
town = assets.Town(plan, coll, seed=plan["seed"], cut=a.cut, focus=tuple(a.center), radius=radius, far=radius * 3, damage=damage,
                   walked=walked)
town_objs = town.build()
beds = np.array(getattr(town, "beds", []), np.float32).reshape(-1, 3)     # (x, y, top) of every bed in the shot
M = town.M
# Cutaway bunkers are underground: punch a hole through the ground so the camera can look in.
for b in plan["buildings"]:
    if b["kind"] == "bunker" and b["id"] in a.cut:
        cut_me = bpy.data.meshes.new("pit")
        import bmesh as _bmesh
        _b = _bmesh.new()
        _bmesh.ops.create_cube(_b, size=1, matrix=mathutils.Matrix.Translation((b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, -0.2)) @
                               mathutils.Matrix.Diagonal((b["w"] - 0.1, b["h"] - 0.1, 1.2, 1)))
        _b.to_mesh(cut_me); _b.free()
        cutter = bpy.data.objects.new("pit", cut_me)
        coll.objects.link(cutter)
        cutter.hide_render = True
        cutter.display_type = "WIRE"
        for o in town_objs:
            if o.type != "MESH":
                continue
            bb = [o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]
            lo_, hi_ = [min(v[k] for v in bb) for k in range(3)], [max(v[k] for v in bb) for k in range(3)]
            over = lo_[0] < b["x"] + b["w"] and hi_[0] > b["x"] and lo_[1] < b["y"] + b["h"] and hi_[1] > b["y"]
            if over and -0.5 < hi_[2] < 0.6 and hi_[2] - lo_[2] < 0.8:      # any thin ground over the pit: lawn, yard, path
                mod = o.modifiers.new("pit", "BOOLEAN")
                mod.operation = "DIFFERENCE"
                mod.solver = "FAST" if "FAST" in [i.identifier for i in mod.bl_rna.properties["solver"].enum_items] else mod.solver
                mod.object = cutter

# ---------------- people: a unique figure per resident (age, sex, body, job, face, hair, outfit)
import people as PG  # noqa: E402
R = town.R
attrs = json.load(open(os.path.join(a.run, "people_all.json")))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
from director import fix_name  # noqa: E402  (plain Python: shown names follow the person's sex)
names = {int(k): fix_name(v["name"], attrs[int(k)]["sex"]) for k, v in people.items()}
roles = {int(k): v["role"] for k, v in people.items()}
prng = __import__("random").Random(3)
looks = [PG.look_for(i, attrs[i], __import__("random").Random(1000 + i)) for i in range(n)]
human_mats = [PG.materials_for(M, looks[i]) for i in range(n)]
zombie_mats = [PG.materials_for(M, looks[i], zombie=True) for i in range(n)]
ZEYE = M.get("#ff3b30", emit=0.0, rough=0.3)
for zm in zombie_mats:
    zm[6] = ZEYE
# Only build meshes for people the shot can see (plus a margin): faster scenes.
seen_any = np.zeros(n, bool)
vis_r = a.size * 1.3
_fid = {v: k for k, v in names.items()}.get(a.follow)
for k_ in range(0, len(xy), max(1, len(xy) // 20)):
    cx_, cy_ = (xy[k_, _fid] if _fid is not None else a.center)            # follow shots: keep people near the subject
    seen_any |= (np.abs(xy[k_, :, 0] - cx_) < vis_r) & (np.abs(xy[k_, :, 1] - cy_) < vis_r)
human_mesh, zombie_mesh = {}, {}
pcoll = bpy.data.collections.new("people")
coll.children.link(pcoll)
objs = {}
lean0 = np.zeros(n)
for i in np.flatnonzero(seen_any):
    i = int(i)
    human_mesh[i] = PG.build_mesh(f"h{i}", attrs[i], looks[i], __import__("random").Random(i))
    o = bpy.data.objects.new(f"p{i}", human_mesh[i])
    for mt in human_mats[i]:
        o.data.materials.append(mt)
    pcoll.objects.link(o)
    objs[i] = o
    lean0[i] = 0.14 if attrs[i]["years"] >= 75 else (0.07 if attrs[i]["years"] >= 65 else 0.0)   # elders stoop


def set_look(i, zombie):
    o = objs[i]
    if zombie and i not in zombie_mesh:
        zombie_mesh[i] = PG.build_mesh(f"z{i}", attrs[i], looks[i], __import__("random").Random(i), zombie=True)
        for mt in zombie_mats[i]:
            zombie_mesh[i].materials.append(mt)
    want = zombie_mesh[i] if zombie else human_mesh[i]
    if o.data is not want:
        o.data = want


# ---------------- animals (dogs follow owners, cattle graze, hens peck) -- from the same simulation
import animals as AN  # noqa: E402
an_objs = {}
if "an_xy" in win.files and len(win["an_kind"]):
    an_xy, an_alive, an_kind, an_breed = win["an_xy"], win["an_alive"], win["an_kind"], win["an_breed"]
    near = (np.abs(an_xy[0, :, 0] - a.center[0]) < vis_r) & (np.abs(an_xy[0, :, 1] - a.center[1]) < vis_r)
    for j in np.flatnonzero(near):
        j = int(j)
        k_, br = int(an_kind[j]), int(an_breed[j])
        me_ = (AN.dog if k_ == 0 else AN.cow if k_ == 1 else AN.hen)(f"an{j}", br)
        for mt in AN.materials(M, k_, br):
            me_.materials.append(mt)
        o = bpy.data.objects.new(f"an{j}", me_)
        o.rotation_euler = (0, 0, float(pr_an := (j * 2.39) % 6.28))
        pcoll_an = coll
        coll.objects.link(o)
        an_objs[j] = o
an_head = {j: o.rotation_euler.z for j, o in an_objs.items()}

ring_mesh = bpy.data.meshes.new("ring")
_bm = bmesh.new()
bmesh.ops.create_circle(_bm, cap_ends=False, segments=24, radius=0.8)
bmesh.ops.create_circle(_bm, cap_ends=False, segments=24, radius=0.62)
bmesh.ops.bridge_loops(_bm, edges=_bm.edges[:])
_bm.to_mesh(ring_mesh); _bm.free()
ring_live, ring_dead = M.get("#ffd23f", emit=2.0), M.get("#e03131", emit=2.0)
ring_mesh.materials.append(ring_live)
rings = {}
for i in objs:
    if i in names and not names[i].startswith("Index"):
        ro = bpy.data.objects.new(f"ring{i}", ring_mesh)
        ro.material_slots[0].link = "OBJECT"
        ro.material_slots[0].material = ring_live
        pcoll.objects.link(ro)
        rings[i] = ro

# ---------------- animation helpers: sim cars, doors, glass, gunfire, falls
import anim as AM  # noqa: E402
ticks_per_frame = a.speed / a.fps / DT
focus_pts = [tuple(a.center)] + ([tuple(xy[k_, _fid]) for k_ in range(0, len(xy), max(1, len(xy) // 10))] if _fid is not None else [])
cars = AM.Cars(town, win, focus_pts, vis_r) if damage["sim_cars"] else None
doors = AM.Doors(town, plan, xy, st, a.center, vis_r, breach_in, damage["breached"], t0)
glass = AM.Glass(town, town.anim_panes)
pad = next((f for f in plan.get("features", []) if f["kind"] == "helipad_ground"), None)
heli = AM.Heli(town, pad, damage.get("heli_lift"))
flashes = AM.Flashes(coll, a.run, t0, t_end, a.center, vis_r)
falls = AM.Falls(st, objs, win["down"] if "down" in win.files else None)

# ---------------- world, light, render settings
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
sc.render.resolution_x, sc.render.resolution_y = a.res
sc.render.image_settings.file_format = "PNG"
ee = sc.eevee
for attr, val in (("taa_render_samples", a.samples), ("use_shadows", True), ("use_raytracing", True),
                  ("shadow_ray_count", 3), ("shadow_step_count", 12), ("use_gtao", True), ("gtao_distance", 0.25),
                  ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("use_fast_gi", True)):
    try:
        setattr(ee, attr, val)
    except (AttributeError, TypeError):
        pass
sc.view_settings.view_transform = "AgX"
for lk in ("AgX - Medium High Contrast", "AgX - Punchy", "Medium High Contrast"):
    try:
        sc.view_settings.look = lk
        break
    except TypeError:
        pass

world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
wn = world.node_tree.nodes
bg = wn["Background"]
sky = wn.new("ShaderNodeTexSky")
try:
    sky.sky_type = "NISHITA"
except TypeError:
    pass
world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.angle = math.radians(1.5)
sun = bpy.data.objects.new("sun", sun_d)
coll.objects.link(sun)
moon_fill = bpy.data.lights.new("fill", "SUN")
moon_fill.angle = math.radians(20)
fill = bpy.data.objects.new("fill", moon_fill)
fill.rotation_euler = (math.radians(30), 0, math.radians(150))
coll.objects.link(fill)

# Night point lights: only streetlights near the shot (Eevee light count matters).
near_lamps = sorted(town.lamp_points, key=lambda p: math.hypot(p[0] - a.center[0], p[1] - a.center[1]))[:24]
lamps = []
for (x, y, z) in near_lamps:
    ld = bpy.data.lights.new("lamp", "SPOT")
    ld.spot_size = math.radians(110)
    ld.spot_blend = 0.6
    ld.color = (1.0, 0.82, 0.55)
    lo = bpy.data.objects.new("lamp", ld)
    lo.location = (x, y, z)
    coll.objects.link(lo)
    lamps.append(ld)


# Warm interior lights in cutaway rooms (on at dusk/night), like lamps seen through a dollhouse.
room_lights = []
rooms = [(b, rm) for b in plan["buildings"] if b["id"] in a.cut for rm in b["rooms"]]
rooms.sort(key=lambda br: math.hypot(br[1]["x"] + br[1]["w"] / 2 - a.center[0], br[1]["y"] + br[1]["h"] / 2 - a.center[1]))
for b, rm in rooms[:48]:                                             # nearest rooms only: Eevee slows down with many lights
    zf = 0.35 if b["kind"] in ("house", "farmhouse") else (-2.8 if b["kind"] == "bunker" else 0.0)
    ld = bpy.data.lights.new("room", "POINT")
    ld.color = (1.0, 0.8, 0.55) if b["kind"] in ("house", "farmhouse", "diner", "bar") else (0.9, 0.95, 1.0)
    ld.shadow_soft_size = 0.6
    lo = bpy.data.objects.new("room", ld)
    lo.location = (rm["x"] + rm["w"] / 2, rm["y"] + rm["h"] / 2, zf + 2.2)
    coll.objects.link(lo)
    room_lights.append((ld, rm["w"] * rm["h"], b["id"]))


def set_time(hour, k=0):
    """Sun path, sky, window glow, streetlights from the simulation clock; after the blackout only the
    buildings the sim lit (generators, fires) glow."""
    grid = bool(win["power"][k]) if "power" in win.files else True
    lit_b = win["lit"][k] if "lit" in win.files else None
    day = max(0.0, math.sin((hour - 6) / 12 * math.pi))
    elev = max(-8.0, 46 * math.sin((hour - 6) / 12 * math.pi))       # low sun: long shadows all day
    az = math.radians(90 + (hour - 6) / 12 * 180)                     # east -> south -> west
    sun.rotation_euler = (math.radians(90 - max(elev, 2)), 0, az + math.pi / 2)
    warm = 1 - min(1, day * 2)
    sun_d.color = (1.0, 0.9 - 0.3 * warm, 0.76 - 0.5 * warm)
    sun_d.energy = 3.2 * min(1.0, day * 1.4) if elev > 0 else 0.0
    try:
        sky.sun_elevation = math.radians(max(elev, -5))
        sky.sun_rotation = az
    except AttributeError:
        pass
    bg.inputs["Strength"].default_value = 0.04 + 0.05 * day           # Nishita sky is physically bright: keep it a fill
    night = day < 0.12
    moon_fill.energy = 0.0 if not night else 1.5 if a.night_fill else 0.55   # a readable blue moonlight: night must not be black
    moon_fill.color = (0.55, 0.65, 1.0)
    sc.view_settings.exposure = 0.0 if day > 0.3 else (1.2 if a.night_fill else 0.7) * (1 - day / 0.3)   # lift the dark hours
    glow = 0.0 if day > 0.3 or not grid else 12.0 * (1 - day / 0.3)
    for mt in town.window_mats:
        b = mt.node_tree.nodes["Principled BSDF"]
        b.inputs["Emission Color"].default_value = (1.0, 0.78, 0.45, 1)
        b.inputs["Emission Strength"].default_value = glow
    for mt in town.lamp_mats:
        mt.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1.0, 0.85, 0.6, 1)
        mt.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 8.0 if night and grid else 0.0
    for ld in lamps:
        ld.energy = 1500 if night and grid else 0.0
    ZEYE.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1.0, 0.15, 0.1, 1)
    ZEYE.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 6.0 if night else 0.0
    for j, (ld, area, bid) in enumerate(room_lights):
        on = bool(lit_b[bid]) if lit_b is not None else (j * 7919) % 10 < 6   # the sim's lit rooms (old windows: ~60%)
        ld.energy = (40 + area * 7) * (1.0 if day < 0.3 else 0.15) * (1.0 if on else 0.05) if (on or grid) else 0.0


# ---------------- camera
cam_d = bpy.data.cameras.new("cam")
cam_d.type = "ORTHO"
cam_d.ortho_scale = a.size
cam_d.clip_start = 1
cam_d.clip_end = 2000
cam = bpy.data.objects.new("cam", cam_d)
coll.objects.link(cam)
sc.camera = cam
cam.rotation_euler = (math.radians(a.angle[0]), 0, math.radians(a.angle[1]))
view = cam.rotation_euler.to_matrix() @ mathutils.Vector((0, 0, -1))
name_to_id = {v: k for k, v in names.items()}
follow = name_to_id.get(a.follow, None)

# ---------------- frames
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402

# Houses sit on a 0.35 m foundation: people inside stand on that floor.
floorz = np.zeros((plan["w"], plan["h"]), np.float32)
for b in plan["buildings"]:
    if b["kind"] in ("house", "farmhouse"):
        floorz[b["x"]:b["x"] + b["w"], b["y"]:b["y"] + b["h"]] = 0.35
    if b["kind"] == "bunker":                                       # underground: only visible in a cutaway
        floorz[b["x"]:b["x"] + b["w"], b["y"]:b["y"] + b["h"]] = -2.8
# A cutaway shows the ground floor. People upstairs are hidden there and counted on a label over the building.
fl = win["fl"] if "fl" in win.files else np.zeros_like(st)
bgrid = np.full((plan["w"], plan["h"]), -1, np.int32)
for b in plan["buildings"]:
    bgrid[b["x"]:b["x"] + b["w"], b["y"]:b["y"] + b["h"]] = b["id"]
B_ = {b["id"]: b for b in plan["buildings"]}
upstairs_b = np.zeros(max(B_) + 1, bool)
for b in plan["buildings"]:                                          # same rule as the sim's floors (houses are one storey)
    upstairs_b[b["id"]] = b["id"] in a.cut and b["kind"] not in ("house", "farmhouse") and int(b.get("floors", 1)) > 1
frames = 1 if a.still else int(a.seconds * a.fps)
# Which storey a cutaway shows: the one a named character is on at the start of the shot, else the ground floor.
view_fl = np.zeros(len(upstairs_b), np.int8)
p0 = np.clip(xy[0].astype(int), 0, [plan["w"] - 1, plan["h"] - 1])
for i in sorted(names, key=lambda i: names[i] != a.follow):        # the followed character wins
    b0 = bgrid[p0[i, 0], p0[i, 1]] if i < n else -1
    if b0 >= 0 and upstairs_b[b0] and st[0, i] < 4 and not view_fl[b0]:
        view_fl[b0] = fl[0, i]
tags, flabels = {}, {}
cams = campath.path(a.center, a.size, a.push, frames, xy, ticks_per_frame, follow)   # compose.py replays the same path
pr = np.random.default_rng(3)
heading = np.pi + pr.uniform(-0.9, 0.9, n)          # people standing still face roughly toward the camera
phase = pr.uniform(0, 6.28, n)
prev_mesh = [None] * n
done_ = sorted(int(os.path.basename(q)[2:7]) for q in __import__("glob").glob(os.path.join(a.out, "f_*.png")))
resume_from = done_[-1] if done_ else 0                 # the newest frame may be half-written: render it again
for f in range(frames):
    tf = min(f * ticks_per_frame, len(xy) - 1.001)
    k0 = int(tf); u = tf - k0
    p = xy[k0] * (1 - u) + xy[k0 + 1] * u
    s = st[k0 + 1] if u > 0.5 else st[k0]
    pc = np.clip(p.astype(int), 0, [plan["w"] - 1, plan["h"] - 1])
    bid_now = bgrid[pc[:, 0], pc[:, 1]]
    upper = (fl[k0] != view_fl[np.maximum(bid_now, 0)]) & (bid_now >= 0) & upstairs_b[np.maximum(bid_now, 0)]   # on another floor
    step = xy[min(k0 + 1, len(xy) - 1)] - xy[k0]
    spd = np.linalg.norm(step, axis=1) / DT
    mv = spd > 0.15
    heading[mv] = np.arctan2(step[mv, 1], step[mv, 0]) - math.pi / 2
    phase += spd * (a.speed / a.fps) * 4.5
    hour = ((t0 + tf) * DT / 3600) % 24
    set_time(hour, k0)
    cx, cy, cam_d.ortho_scale = cams[f]                # fixed / slow drift, or a smoothed follow; optional push-in
    cam.location = mathutils.Vector((cx, cy, 0)) - view * 300
    lunging = AM.lunging(p, s, list(objs))
    # Sleepers lie in the nearest free bed within 4 m (else on the floor where they are).
    in_bed = {}
    if len(beds):
        taken = np.zeros(len(beds), bool)
        for i in sorted(objs):
            if s[i] <= 1 and act[k0, i] == SLEEP and not upper[i]:
                d_ = np.hypot(beds[:, 0] - p[i, 0], beds[:, 1] - p[i, 1]) + taken * 1e9
                j = int(d_.argmin())
                if d_[j] < 4.0:
                    taken[j] = True; in_bed[i] = beds[j]
    night_now = not (6.5 <= hour < 19.5)
    if cars:
        cars.update(k0, u, night_now)
    doors.update(f, k0 + u, p, s, ticks_per_frame * a.fps)
    glass.update(t0 + tf, a.speed)
    heli.update(t0 + tf, a.speed)
    flashes.update(t0 + tf, ticks_per_frame)
    for i, o in objs.items():
        o.hide_render = bool(s[i] == 4 or upper[i])                       # not in Greywater (yet), or upstairs
        if s[i] == 4 or upper[i]:
            continue
        z = s[i] == 2
        set_look(i, z or s[i] == 3)
        walking = mv[i] and s[i] < 3
        bob = abs(math.sin(phase[i])) * (0.03 if spd[i] < 2 else 0.06) if walking else 0.0
        sk = o.data.shape_keys
        if sk:
            amp = min(1.0, spd[i] / 1.3) * (0.6 if z else 1.0) if walking else 0.0
            sk.key_blocks["stride"].value = math.sin(phase[i]) * amp
        cxi, cyi = int(min(max(p[i, 0], 0), plan["w"] - 1)), int(min(max(p[i, 1], 0), plan["h"] - 1))
        o.location = (float(p[i, 0]), float(p[i, 1]), floorz[cxi, cyi] + bob)
        fall = falls.angle(i, tf, ticks_per_frame * a.fps)            # dying / getting back up, in degrees
        if fall is not None:
            o.rotation_euler = (math.radians(fall), 0, heading[i])
            o.location.z = floorz[cxi, cyi] + 0.2 * min(1.0, abs(fall) / 90)
        elif s[i] == 3:
            o.rotation_euler = (math.radians(-90), 0, heading[i])
            o.location.z = floorz[cxi, cyi] + 0.2
        elif z:
            hunch = 40 if lunging[i] else 22                                                   # reaching for someone
            o.rotation_euler = (math.radians(hunch), math.sin(phase[i] * 0.5) * 0.2, heading[i])      # hunched, lurching
        elif act[k0, i] == SLEEP and not walking:                       # asleep: lying in a bed, head to the headboard
            if i in in_bed:
                bx_, by_, bz_ = in_bed[i]
                o.location = (float(bx_), float(by_) - 0.85, floorz[cxi, cyi] + float(bz_))
                o.rotation_euler = (math.radians(-90), 0, 0)
            else:
                o.rotation_euler = (math.radians(-90), 0, heading[i])
                o.location.z = floorz[cxi, cyi] + 0.12
        else:
            lean = min(0.25, spd[i] * 0.05) if walking else 0.0
            o.rotation_euler = (lean + lean0[i], math.sin(phase[i]) * 0.04 if walking else 0.0, heading[i])
    for j, o in an_objs.items():
        q = an_xy[k0, j] * (1 - u) + an_xy[min(k0 + 1, len(an_xy) - 1), j] * u
        d_ = an_xy[min(k0 + 1, len(an_xy) - 1), j] - an_xy[k0, j]
        if np.linalg.norm(d_) > 0.02:
            an_head[j] = math.atan2(d_[1], d_[0]) - math.pi / 2
        cxi, cyi = int(min(max(q[0], 0), plan["w"] - 1)), int(min(max(q[1], 0), plan["h"] - 1))
        o.location = (float(q[0]), float(q[1]), floorz[cxi, cyi] + (abs(math.sin(f * 0.6 + j)) * 0.04 if np.linalg.norm(d_) > 0.02 else 0))
        o.rotation_euler = ((0, math.pi / 2 if not an_alive[k0, j] else 0, an_head[j]))
    for i, ro in rings.items():
        ro.location = (float(p[i, 0]), float(p[i, 1]), objs[i].location.z + 0.04 if s[i] < 3 else objs[i].location.z - 0.15)
        ro.material_slots[0].material = ring_dead if s[i] >= 2 else ring_live
        ro.hide_render = bool(upper[i] or s[i] == 4)
    bpy.context.view_layer.update()
    fr = {}
    for i, nm in names.items():
        if i >= n or upper[i]:
            continue
        v = world_to_camera_view(sc, cam, mathutils.Vector((float(p[i, 0]), float(p[i, 1]), 2.1)))
        if 0 <= v.x <= 1 and 0 <= v.y <= 1:
            fr[nm] = [round(v.x, 4), round(1 - v.y, 4), int(s[i]), int(act[k0, i])]
    tags[f] = fr
    fb = []
    for b_ in sorted(set(np.unique(bid_now[upper]).tolist()) | set(np.flatnonzero(view_fl).tolist())):
        here = upper & (bid_now == b_)
        bb = B_[int(b_)]
        v = world_to_camera_view(sc, cam, mathutils.Vector((bb["x"] + bb["w"] / 2, bb["y"] + bb["h"] / 2, 3.0)))
        if 0 <= v.x <= 1 and 0 <= v.y <= 1:
            fb.append([round(v.x, 4), round(1 - v.y, 4), int((here & (s <= 1)).sum()), int((here & (s == 2)).sum()), int(view_fl[b_])])
    flabels[f] = fb
    sc.render.filepath = os.path.join(a.out, f"f_{f:05d}.png")
    if f < resume_from:
        continue                                     # rendered before an interruption: pick up where it stopped
    bpy.ops.render.render(write_still=True)
json.dump({"tags": tags, "upstairs": flabels, "t0": t0, "dt": DT, "speed": a.speed, "fps": a.fps}, open(os.path.join(a.out, "tags.json"), "w"))
print(f"rendered {frames} frames to {a.out}")
