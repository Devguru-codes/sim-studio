"""Things that move in a shot besides people: sim-driven cars, doors shaking under the dead and falling
in when they give, shop glass shattering, muzzle flashes, people falling when they die and getting back
up when they turn. All driven by the simulation's own data for the shot (window.npz, events, sounds).
"""
import json, math, os
import bmesh
import bpy
import mathutils
import numpy as np

DT = 2.0
KINDS = ["sedan", "suv", "pickup", "minivan", "hatch", "wagon", "coupe", "van", "semi", "taxi"]   # = sim/traffic.py
SUB = 8


def box_obj(name, sx, sy, sz, mat, coll, z0=0.0, parent=None):
    """A box mesh whose origin sits at the middle of its bottom face (+z0)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=mathutils.Matrix.Translation((0, 0, z0 + sz / 2)) @
                          mathutils.Matrix.Diagonal((sx, sy, sz, 1)))
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    coll.objects.link(o)
    if parent is not None:
        o.parent = parent
    return o


def ease_in(x):
    x = min(1.0, max(0.0, x))
    return x * x


def lerp_angle(a, b, k):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return a + d * k


class Cars:
    def __init__(self, town, win, focus_pts, vis_r):
        from vehicles import CAR_COLORS
        self.roads = [(r["x"], r["y"], r["w"], r["h"], r["axis"]) for r in town.plan["roads"]]
        self.sub, self.st, self.head0 = win["v_sub"], win["v_st"], win["v_head"]
        T, M = self.st.shape
        self.center = focus_pts[0]
        self.cars = {}
        for v in range(M):
            live = self.st[:, v] != 4
            if not live.any():
                continue
            pts = self.sub[live, v].reshape(-1, 2)
            if not any(((np.abs(pts[:, 0] - fx) < vis_r + 15) & (np.abs(pts[:, 1] - fy) < vis_r + 15)).any() for fx, fy in focus_pts):
                continue
            kind = KINDS[int(win["v_kind"][v]) % len(KINDS)]
            col = CAR_COLORS[int(win["v_color"][v]) % len(CAR_COLORS)]
            states = {int(x) for x in self.st[live, v]}
            var = {"ok": town.car_object(f"car{v}", kind, col, "ok")}
            if 2 in states:
                var["abandoned"] = town.car_object(f"car{v}a", kind, col, "abandoned")
            if 3 in states:
                var["wreck"] = town.car_object(f"car{v}w", kind, col, "wreck")
            self.cars[v] = var
        self.h = {v: float(self.head0[0, v]) for v in self.cars}
        self.lights = []
        for k in range(8):                                   # headlights for the nearest moving cars at night
            ld = bpy.data.lights.new(f"head{k}", "SPOT")
            ld.spot_size = math.radians(55)
            ld.spot_blend = 0.5
            ld.color = (1.0, 0.95, 0.85)
            ld.energy = 0.0
            lo = bpy.data.objects.new(f"head{k}", ld)
            town.coll.objects.link(lo)
            self.lights.append(lo)

    def lane(self, x, y):
        """Middle of the right-hand half of whatever road this is (driveways, lots: none)."""
        for rx, ry, rw, rh, ax in self.roads:
            if rx <= x < rx + rw and ry <= y < ry + rh:
                return (rh if ax == "x" else rw) / 4
        return 0.0

    def update(self, k0, u, night):
        T = len(self.st)
        kk = min(k0, T - 1)
        moving = []
        for v, var in self.cars.items():
            s_ = int(self.st[min(k0 + 1, T - 1) if u > 0.5 else kk, v])
            path = self.sub[kk, v]
            q = u * (SUB - 1)
            i0 = int(q); fr = q - i0; i1 = min(i0 + 1, SUB - 1)
            pos = path[i0] * (1 - fr) + path[i1] * fr
            d = path[min(i0 + 1, SUB - 1)] - path[max(i0 - 1, 0)]
            if s_ == 0:
                self.h[v] = float(self.head0[kk, v])
            elif math.hypot(*d) > 0.3:
                self.h[v] = lerp_angle(self.h[v], math.atan2(d[1], d[0]), 0.35)
            h = self.h[v]
            x, y = float(pos[0]), float(pos[1])
            if s_ == 1:                                        # keep right: the sim drives the centre line
                lane = self.lane(x, y)
                x += math.sin(h) * lane
                y -= math.cos(h) * lane
                moving.append((math.hypot(x - self.center[0], y - self.center[1]), x, y, h))
            want = "wreck" if s_ == 3 and "wreck" in var else "abandoned" if s_ == 2 and "abandoned" in var else "ok"
            for key, root in var.items():
                vis = key == want and s_ != 4
                for c in root.children:
                    c.hide_render = not vis
                root.location = (x, y, 0.03)
                root.rotation_euler = (0, 0, h)
        moving.sort()
        for k, lo in enumerate(self.lights):
            if night and k < len(moving):
                _, x, y, h = moving[k]
                lo.location = (x + math.cos(h) * 2.3, y + math.sin(h) * 2.3, 0.75)
                lo.rotation_euler = (math.radians(78), 0, h - math.pi / 2)
                lo.data.energy = 900.0
            else:
                lo.data.energy = 0.0


class Doors:
    """Doors with the dead at them shake; doors that give during the shot fall in."""

    def __init__(self, town, plan, xy, st, center, vis_r, breach_in, breached, t0):
        from assets import Frame
        self.t0 = t0
        self.items = []
        mat = town.m("#6b4a32", rough=0.7)
        dark = town.m("#121212")
        cx, cy = center
        samp = range(0, len(xy), max(1, len(xy) // 24))
        for b in plan["buildings"]:
            if b["kind"] in ("compound", "bunker", "barn", "coop") or b["id"] in breached:
                continue
            if abs(b["x"] + b["w"] / 2 - cx) > vis_r + 15 or abs(b["y"] + b["h"] / 2 - cy) > vis_r + 15:
                continue
            bt = breach_in.get(b["id"])
            F = Frame(b)
            z0 = 0.35 if b["kind"] in ("house", "farmhouse") else 0.0
            for d in b["doors"]:
                dp = np.array([d["x"] + 0.5, d["y"] + 0.5], np.float32)
                zmax = max(int(((st[k] == 2) & (np.hypot(*(xy[k] - dp).T) < 1.8)).sum()) for k in samp)
                if zmax < 2 and bt is None:
                    continue
                lx, ly_d = F.local(d["x"] + 0.5, d["y"] + 0.5)
                back = ly_d > F.d / 2
                ly = F.d + 0.1 if back else -0.1
                rz = F.rot + (math.pi if back else 0.0)
                px, py = F.p(lx, ly)
                piv = bpy.data.objects.new(f"doorpiv{b['id']}_{d['x']}_{d['y']}", None)
                town.coll.objects.link(piv)
                piv.location = (px, py, z0)
                piv.rotation_euler = (0, 0, rz)
                box_obj("door", 1.0, 0.08, 2.1, mat, town.coll, parent=piv)
                hole = box_obj("doorhole", 1.0, 0.1, 2.1, dark, town.coll)
                hole.location = (px, py, z0)
                hole.rotation_euler = (0, 0, rz)
                hole.hide_render = True
                self.items.append({"piv": piv, "hole": hole, "dp": dp, "bt": bt, "rz": rz, "ph": len(self.items) * 1.7})

    def update(self, f, tf, p, s, tps):
        tick = self.t0 + tf
        for it in self.items:
            if it["bt"] is not None and tick >= it["bt"] - 0.5:
                prog = (tick - (it["bt"] - 0.5)) / max(1e-6, 0.35 * tps)
                ang = -90.0 * ease_in(prog)
                it["hole"].hide_render = False
            else:
                cnt = int(((s == 2) & (np.hypot(*(p - it["dp"]).T) < 1.8)).sum())
                ang = math.sin(f * 2.9 + it["ph"]) * 2.5 * min(1.0, cnt / 3)
            it["piv"].rotation_euler = (math.radians(ang), 0, it["rz"])


class Glass:
    """Shop panes that break during the shot: the pane goes, jagged strips stay, shards fly out and fall."""

    def __init__(self, town, panes):
        self.items = []
        rng = np.random.default_rng(5)
        pane_m = town.m("#cfe3ea", "pane")
        for k, ap in enumerate(panes):
            rz = ap["rz"]
            pane = box_obj(f"pane{k}", ap["w"], 0.04, 2.25, pane_m, town.coll)
            pane.location = (ap["x"], ap["y"], 0.55); pane.rotation_euler = (0, 0, rz)
            strips = []
            for zz in (0.55, 2.62):
                o = box_obj(f"strip{k}", ap["w"], 0.04, 0.18, pane_m, town.coll)
                o.location = (ap["x"], ap["y"], zz); o.rotation_euler = (0, 0, rz); o.hide_render = True
                strips.append(o)
            along = np.array([math.cos(rz), math.sin(rz)])
            out = np.array(ap["out"], float)
            shards = []
            for j in range(22):
                o = box_obj(f"shard{k}_{j}", rng.uniform(0.06, 0.22), rng.uniform(0.04, 0.16), 0.012, pane_m, town.coll)
                o.hide_render = True
                p0 = np.array([ap["x"], ap["y"]]) + along * rng.uniform(-ap["w"] / 2, ap["w"] / 2)
                vel = out * rng.uniform(0.8, 3.2) + along * rng.uniform(-0.8, 0.8)
                shards.append({"o": o, "p0": p0, "z0": rng.uniform(0.7, 2.6), "v": vel, "vz": rng.uniform(-0.5, 1.5),
                               "spin": rng.uniform(-9, 9, 3)})
            self.items.append({"tick": ap["tick"], "pane": pane, "strips": strips, "shards": shards})

    def update(self, tick_now, speed):
        for it in self.items:
            broken = tick_now >= it["tick"]
            it["pane"].hide_render = broken
            for o in it["strips"]:
                o.hide_render = not broken
            t = max(0.0, (tick_now - it["tick"]) * DT / speed)          # video seconds since it broke
            for sh in it["shards"]:
                o = sh["o"]
                o.hide_render = not broken
                if not broken:
                    continue
                t_land = (sh["vz"] + math.sqrt(sh["vz"] ** 2 + 2 * 9.8 * sh["z0"])) / 9.8
                tt = min(t, t_land)
                xy_ = sh["p0"] + sh["v"] * tt
                z = max(0.01, sh["z0"] + sh["vz"] * tt - 4.9 * tt * tt)
                o.location = (float(xy_[0]), float(xy_[1]), z)
                o.rotation_euler = tuple(float(a) * tt for a in sh["spin"]) if t < t_land else (0, 0, float(sh["spin"][2]))


class Heli:
    """The airlift: the helicopter sits on the pad, rotor turning, lifts off at the logged tick and climbs out of shot."""

    def __init__(self, town, pad, tick):
        self.tick, self.root = tick, None
        if pad is None or tick is None:
            return
        g, dark = town.m("#4b5320", rough=0.5, metal=0.2), town.m("#2b2b2b")
        self.root = bpy.data.objects.new("heli", None)
        town.coll.objects.link(self.root)
        self.x0, self.y0 = pad["x"] + pad["w"] / 2, pad["y"] + pad["h"] / 2
        self.root.location = (self.x0, self.y0, 0)
        for k, (loc, size, mat) in enumerate((((0, 0, 0.6), (5.0, 2.0, 2.0), g), ((2.2, 0, 1.0), (1.4, 1.8, 1.2), town.m("#1b2733", "glass")),
                                              ((-5.0, 0, 1.6), (6.0, 0.5, 0.6), g), ((-7.8, 0, 1.6), (0.8, 0.1, 1.8), g),
                                              ((0, -0.9, 0), (4.0, 0.12, 0.12), dark), ((0, 0.9, 0), (4.0, 0.12, 0.12), dark),
                                              ((0, 0, 2.6), (0.4, 0.4, 0.4), dark))):
            box_obj(f"heli{k}", *size, mat, town.coll, parent=self.root).location = loc
        self.rotor = bpy.data.objects.new("rotor", None)
        town.coll.objects.link(self.rotor)
        self.rotor.parent, self.rotor.location = self.root, (0, 0, 3.0)
        for a in (0.0, math.pi / 2):
            box_obj("blade", 13.0, 0.35, 0.06, town.m("#1e1e1e"), town.coll, parent=self.rotor).rotation_euler = (0, 0, a)

    def update(self, tick_now, speed):
        if self.root is None:
            return
        self.rotor.rotation_euler = (0, 0, tick_now * DT / speed * 11.0)     # ~2 turns a video second: reads as spinning
        t = max(0.0, (tick_now - self.tick) * DT - 2.0)                    # sim seconds since the skids left the pad
        self.root.location = (self.x0 + 0.12 * t * t, self.y0, min(150.0, 0.45 * t * t))
        self.root.rotation_euler = (0, min(0.25, 0.02 * t), 0)               # nose down as it picks up speed


class Flashes:
    """Muzzle flashes at every logged gunshot in the shot."""

    def __init__(self, coll, run, t0, t_end, center, vis_r):
        self.shots = []
        path = os.path.join(run, "sounds.jsonl")
        if os.path.exists(path):
            for line in open(path):
                e = json.loads(line)
                if e["tick"] > t_end:
                    break
                if e["tick"] >= t0 and e["sound"] in ("rifle", "shotgun", "pistol") and \
                        abs(e["x"] - center[0]) < vis_r and abs(e["y"] - center[1]) < vis_r:
                    self.shots.append((e["tick"], e["x"], e["y"]))
        self.lights = []
        for k in range(4):
            ld = bpy.data.lights.new(f"flash{k}", "POINT")
            ld.color = (1.0, 0.78, 0.45)
            ld.shadow_soft_size = 0.05
            ld.energy = 0.0
            lo = bpy.data.objects.new(f"flash{k}", ld)
            coll.objects.link(lo)
            self.lights.append(lo)

    def update(self, tick_now, tpf):
        live = [s for s in self.shots if 0 <= tick_now - s[0] < 2 * tpf]
        for k, lo in enumerate(self.lights):
            if k < len(live):
                _, x, y = live[k]
                lo.location = (x, y, 1.4)
                lo.data.energy = 2500.0
            else:
                lo.data.energy = 0.0


class Falls:
    """When someone dies they fall; when the infected turn they collapse, lie still, then get up."""

    def __init__(self, st, objs, down=None):
        self.t3, self.tr, self.td = {}, {}, {}
        for i in objs:
            col = st[:, i]
            if down is not None and down[:, i].any():                       # mauled: falls, lies there until it rises
                dn = down[:, i]
                self.td[i] = -100 if dn[0] else int(np.flatnonzero(dn[1:] & ~dn[:-1])[0]) + 1
            ch = np.flatnonzero((col[1:] == 3) & (col[:-1] != 3))
            if len(ch):
                self.t3[i] = int(ch[0]) + 1
            ch = np.flatnonzero((col[1:] == 2) & (col[:-1] == 1))
            if len(ch):
                self.tr[i] = int(ch[0]) + 1

    def angle(self, i, tf, tps):
        """Pitch in degrees (negative = toward lying on the back), or None for the normal pose."""
        if i in self.t3:
            x = (tf - (self.t3[i] - 0.5)) / max(1e-6, 0.45 * tps)
            if 0 <= x < 1:
                return -90.0 * ease_in(x)
        if i in self.td and tf >= self.td[i] - 0.5 and (i not in self.tr or tf < self.tr[i] - 0.5):
            x = (tf - (self.td[i] - 0.5)) / max(1e-6, 0.45 * tps)
            return -90.0 * ease_in(x)
        if i in self.tr:
            x = (tf - (self.tr[i] - 0.5)) / max(1e-6, tps)             # in video seconds
            if i in self.td and x < 1.0:
                return -90.0                                           # already down: no second collapse
            if 0 <= x < 0.35:
                return -90.0 * ease_in(x / 0.35)
            if 0.35 <= x < 1.0:
                return -90.0
            if 1.0 <= x < 1.6:
                k = (x - 1.0) / 0.6
                return -90.0 + 112.0 * (1 - (1 - k) ** 2)                 # up, ending hunched at 22 degrees
        return None


def lunging(p, s, ids):
    """The dead within arm's reach of someone lean in."""
    out = np.zeros(len(s), bool)
    ids = np.asarray(ids, int)
    if not len(ids):
        return out
    zz, hh = ids[s[ids] == 2], ids[s[ids] <= 1]
    if len(zz) and len(hh):
        d = np.hypot(p[zz, None, 0] - p[None, hh, 0], p[zz, None, 1] - p[None, hh, 1]).min(1)
        out[zz] = d < 1.2
    return out
