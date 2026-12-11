"""Procedural architecture + props library for Blender (4.2+/5.x). Units are metres.

Geometry is batched per material into a few big meshes (fast to build and render). Every box gets a
small bevel so edges catch light. Materials carry procedural detail (lap siding, shingles, brick,
planks, tile, asphalt, grass...) in object space, so scale is consistent everywhere.

Detail is spent near the shot: build_town(plan, focus=(x, y), radius=...) builds full detail inside
`radius`, simple massing out to `far`, nothing beyond.
"""
import math, random
import bpy, bmesh, mathutils
import campath  # noqa: E402  (plain numpy: where people walk)

V = mathutils.Vector


# ================================================================= materials
def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


def shade(h, k):
    """Darken/lighten a hex colour by factor k (in sRGB)."""
    h = h.lstrip("#")
    c = [min(255, max(0, int(int(h[i:i + 2], 16) * k))) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(c)


class Mats:
    def __init__(self):
        self.cache = {}

    def get(self, base, pattern="plain", rough=0.8, scale=1.0, emit=0.0, alt=None, metal=0.0, mortar=None):
        key = (base, pattern, rough, scale, emit, alt, metal, mortar)
        if key in self.cache:
            return self.cache[key]
        m = bpy.data.materials.new(f"{pattern}_{base}")
        m.use_nodes = True
        nt = m.node_tree
        N, L = nt.nodes, nt.links
        bsdf = N["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        alt = alt if alt and alt.startswith("#") else shade(base, 0.82)
        tc = N.new("ShaderNodeTexCoord")
        obj = tc.outputs["Object"]

        def ramp(fac, c0, c1, p0=0.0, p1=1.0):
            r = N.new("ShaderNodeValToRGB")
            r.color_ramp.elements[0].color = srgb(c0)
            r.color_ramp.elements[1].color = srgb(c1)
            r.color_ramp.elements[0].position = p0
            r.color_ramp.elements[1].position = p1
            L.new(fac, r.inputs["Fac"])
            return r.outputs["Color"]

        def bump(height, strength=0.3, dist=0.02):
            b = N.new("ShaderNodeBump")
            b.inputs["Strength"].default_value = strength
            b.inputs["Distance"].default_value = dist
            L.new(height, b.inputs["Height"])
            L.new(b.outputs["Normal"], bsdf.inputs["Normal"])

        def wallcoord():
            """(x + y, z): one mapping that runs along any axis-aligned wall."""
            sep = N.new("ShaderNodeSeparateXYZ")
            L.new(obj, sep.inputs[0])
            add = N.new("ShaderNodeMath"); add.operation = "ADD"
            L.new(sep.outputs["X"], add.inputs[0]); L.new(sep.outputs["Y"], add.inputs[1])
            comb = N.new("ShaderNodeCombineXYZ")
            L.new(add.outputs[0], comb.inputs["X"]); L.new(sep.outputs["Z"], comb.inputs["Y"])
            return comb.outputs[0]

        def noise(vec, sc, detail=4.0):
            n = N.new("ShaderNodeTexNoise")
            n.inputs["Scale"].default_value = sc
            n.inputs["Detail"].default_value = detail
            L.new(vec, n.inputs["Vector"])
            return n.outputs["Fac"]

        col = None
        if pattern == "plain":
            col = ramp(noise(obj, 0.8 * scale), shade(base, 0.94), shade(base, 1.04), 0.3, 0.7)
        elif pattern == "siding":                              # horizontal lap boards, ~0.2 m
            wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Z"; wv.wave_profile = "SAW"
            wv.inputs["Scale"].default_value = 3.2 * scale
            L.new(obj, wv.inputs["Vector"])
            col = ramp(wv.outputs["Fac"], shade(base, 0.86), base, 0.0, 0.25)
            bump(wv.outputs["Fac"], 0.35, 0.02)
        elif pattern == "vboards":                             # vertical barn boards
            wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "X"; wv.wave_profile = "SAW"
            wv.inputs["Scale"].default_value = 2.0 * scale
            L.new(wallcoord(), wv.inputs["Vector"])
            col = ramp(wv.outputs["Fac"], shade(base, 0.8), base, 0.0, 0.15)
            bump(wv.outputs["Fac"], 0.3)
        elif pattern in ("shingle", "brick", "planks", "tile", "stone"):
            br = N.new("ShaderNodeTexBrick")
            spec = {"shingle": (0.5, 0.22, 0.012, 4.0), "brick": (0.25, 0.075, 0.012, 4.0), "planks": (1.4, 0.16, 0.006, 1.0),
                    "tile": (0.4, 0.4, 0.01, 1.0), "stone": (0.6, 0.3, 0.02, 1.0)}[pattern]
            br.inputs["Brick Width"].default_value = spec[0]
            br.inputs["Row Height"].default_value = spec[1]
            br.inputs["Mortar Size"].default_value = spec[2]
            br.inputs["Scale"].default_value = spec[3] / 4.0 * scale if pattern != "brick" else 1.0 * scale
            br.inputs["Color1"].default_value = srgb(base)
            br.inputs["Color2"].default_value = srgb(alt)
            br.inputs["Mortar"].default_value = srgb(mortar or shade(base, 0.55 if pattern != "tile" else 1.25))
            br.offset = 0.5 if pattern != "tile" else 0.0
            L.new(wallcoord() if pattern in ("brick", "stone") else obj, br.inputs["Vector"])
            col = br.outputs["Color"]
            bump(br.outputs["Fac"], 0.25 if pattern != "planks" else 0.1, 0.015)
        elif pattern == "asphalt":
            col = ramp(noise(obj, 3.0 * scale, 8.0), shade(base, 0.85), shade(base, 1.12), 0.35, 0.65)
            bump(noise(obj, 40.0, 2.0), 0.08)
        elif pattern == "concrete":
            col = ramp(noise(obj, 1.5 * scale, 6.0), shade(base, 0.9), shade(base, 1.06), 0.3, 0.7)
        elif pattern == "grass":
            # Two scales of variation plus dry patches, so lawns never read as flat paint.
            big = ramp(noise(obj, 0.08 * scale, 2.0), shade(base, 0.85), shade(base, 1.1), 0.3, 0.7)
            dry = ramp(noise(obj, 0.05 * scale, 3.0), "#000000", "#ffffff", 0.62, 0.72)
            mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
            L.new(dry, mix.inputs[0])
            L.new(big, mix.inputs[6])
            mix.inputs[7].default_value = srgb("#8f8a4e")
            fine = ramp(noise(obj, 2.5 * scale, 4.0), "#d0d0d0", "#ffffff", 0.3, 0.7)
            mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            L.new(mix.outputs[2], mul.inputs[6]); L.new(fine, mul.inputs[7])
            col = mul.outputs[2]
            bump(noise(obj, 30.0, 2.0), 0.15)
        elif pattern == "water":
            col = ramp(noise(obj, 0.3, 2.0), shade(base, 0.9), shade(base, 1.1))
            bsdf.inputs["Roughness"].default_value = 0.06
            bump(noise(obj, 3.0, 3.0), 0.12, 0.05)
        elif pattern == "pane":                                  # real see-through shop glass
            col = None
            bsdf.inputs["Base Color"].default_value = srgb(base)
            bsdf.inputs["Roughness"].default_value = 0.03
            bsdf.inputs["Alpha"].default_value = 0.18
            try:
                m.surface_render_method = "DITHERED"
            except AttributeError:
                m.blend_method = "HASHED"
        elif pattern == "glass":
            col = ramp(noise(obj, 0.5), shade(base, 0.9), shade(base, 1.15))
            bsdf.inputs["Roughness"].default_value = 0.05
            bsdf.inputs["Specular IOR Level"].default_value = 0.9
        elif pattern == "stripes":                              # awnings
            wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "X"; wv.wave_profile = "SAW"
            wv.inputs["Scale"].default_value = 1.6
            L.new(wallcoord(), wv.inputs["Vector"])
            col = ramp(wv.outputs["Fac"], base, alt, 0.499, 0.501)
        elif pattern == "rows":                                 # crop rows seen from above
            wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Y"
            wv.inputs["Scale"].default_value = 0.9 * scale
            L.new(obj, wv.inputs["Vector"])
            col = ramp(wv.outputs["Fac"], shade(base, 0.7), base, 0.3, 0.6)
            bump(wv.outputs["Fac"], 0.4, 0.1)
        if col is not None:
            L.new(col, bsdf.inputs["Base Color"])
        else:
            bsdf.inputs["Base Color"].default_value = srgb(base)
        if emit:
            bsdf.inputs["Emission Color"].default_value = srgb(base)
            bsdf.inputs["Emission Strength"].default_value = emit
        self.cache[key] = m
        return m


# ================================================================= geometry batching
class Batch:
    """Accumulates geometry per material; flush() makes one object per material."""

    def __init__(self, coll, name="batch"):
        self.coll = coll
        self.name = name
        self.bms = {}
        self.skip = None               # (x, y, sx, sy) -> True: leave this box out (furniture where someone walks)

    def _bm(self, mat):
        if mat.name not in self.bms:
            self.bms[mat.name] = (bmesh.new(), mat)
        return self.bms[mat.name][0]

    def box(self, x, y, z, sx, sy, sz, mat, rz=0.0, bevel=0.03):
        """Box centred on (x, y), bottom at z."""
        if sx <= 0 or sy <= 0 or sz <= 0 or (self.skip and self.skip(x, y, sx, sy)):
            return
        bm = self._bm(mat)
        M = mathutils.Matrix.Translation((x, y, z + sz / 2)) @ mathutils.Matrix.Rotation(rz, 4, "Z") @ \
            mathutils.Matrix.Diagonal((sx, sy, sz, 1))
        r = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
        if bevel > 0:
            b = min(bevel, sx * 0.3, sy * 0.3, sz * 0.3)
            if b > 0.004:
                edges = list({e for v in r["verts"] for e in v.link_edges})
                bmesh.ops.bevel(bm, geom=edges, offset=b, segments=1, affect="EDGES", profile=0.5, clamp_overlap=True)

    def poly(self, pts, mat):
        """Flat polygon from 3D points."""
        bm = self._bm(mat)
        vs = [bm.verts.new(p) for p in pts]
        bm.faces.new(vs)

    def prism(self, pts, faces, mat):
        bm = self._bm(mat)
        vs = [bm.verts.new(p) for p in pts]
        for f in faces:
            try:
                bm.faces.new([vs[i] for i in f])
            except ValueError:
                pass

    def cyl(self, x, y, z, r, h, mat, seg=10, r2=None):
        bm = self._bm(mat)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h,
                              matrix=mathutils.Matrix.Translation((x, y, z + h / 2)))

    def ico(self, x, y, z, r, mat, sub=1, sx=1.0, sz=1.0, jitter=0.1, rng=None):
        bm = self._bm(mat)
        res = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r,
                                         matrix=mathutils.Matrix.Translation((x, y, z)) @ mathutils.Matrix.Diagonal((sx, sx, sz, 1)))
        if rng is not None:
            for v in res["verts"]:
                v.co += V((rng.uniform(-jitter, jitter), rng.uniform(-jitter, jitter), rng.uniform(-jitter, jitter))) * r

    def flush(self):
        objs = []
        for name, (bm, mat) in self.bms.items():
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            me = bpy.data.meshes.new(f"{self.name}_{name}")
            bm.to_mesh(me)
            bm.free()
            me.materials.append(mat)
            smooth_by_angle(me)
            o = bpy.data.objects.new(me.name, me)
            self.coll.objects.link(o)
            objs.append(o)
        self.bms = {}
        return objs


def smooth_by_angle(me, deg=32):
    """Smooth-shade curved surfaces (foliage, rocks, wheels, heads) but keep hard edges sharp."""
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    if hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=math.radians(deg))


class Frame:
    """Local frame of a building: lx along the front (left->right seen from the street), ly from the
    front wall inward, so builders are written once and work for south- and north-facing lots."""

    def __init__(self, b):
        self.b = b
        self.rot = 0.0 if b["face"] == "S" else math.pi
        self.w, self.d = b["w"], b["h"]

    def p(self, lx, ly):
        b = self.b
        return (b["x"] + lx, b["y"] + ly) if b["face"] == "S" else (b["x"] + b["w"] - lx, b["y"] + b["h"] - ly)

    def local(self, X, Y):
        b = self.b
        return (X - b["x"], Y - b["y"]) if b["face"] == "S" else (b["x"] + b["w"] - X, b["y"] + b["h"] - Y)


# ================================================================= palettes
PAL = {
    "siding": ["#e8e1cf", "#c7d3db", "#d9c3a3", "#a7b59a", "#e6cba6", "#b4c2cc", "#efe4c4", "#c9a98c", "#9fb0bf", "#d6d0c4"],
    "trim": "#f3efe6",
    "roof": ["#5a3b2e", "#43474e", "#5d5148", "#36495a", "#6e4630", "#4b4f45"],
    "door": ["#8b2e2a", "#22364f", "#2f5a3c", "#5a3a22", "#1f1f1f", "#7a6a3c"],
    "shutter": ["#2d3e50", "#3d5a3b", "#5b2a26", "#2b2b2b"],
    "brick": ["#9c4f3a", "#a45d45", "#8a4636", "#b06b4e"],
    "stucco": ["#e6dccb", "#d4c2a2", "#c8b8a0", "#e9e2d5"],
    "storefront": ["#2f5a52", "#6a2d2d", "#2c3e50", "#5b4a2e", "#3d3d3d", "#7a5c2e"],
    "awning": [("#b03a2e", "#f2ede2"), ("#1f6f8b", "#f2ede2"), ("#2e7d4f", "#f2ede2"), ("#c4762b", "#3a2a1a"), ("#3b3b6d", "#e8e2d0")],
    "car": ["#a93226", "#1f618d", "#e5e8e8", "#2c3e50", "#d4ac0d", "#7b7d7d", "#117a65", "#5d6d7e", "#f0f3f4", "#6e2c00"],
    "leaf": ["#4b7a39", "#5b8c3e", "#3e6b33", "#6a9a45", "#7a8f3a"],
    "autumn": ["#c47a2c", "#b5532a", "#d09a3a"],
    "flower": ["#d14d6a", "#f0c419", "#ffffff", "#8e5bd1", "#f08a24"],
    "furn": ["#7d5a40", "#5d7b8c", "#9c4a3c", "#d8cfc0", "#4f5d4a", "#3b4a63", "#8c7b6a"],
    "wallpaint": ["#e9e4da", "#dfe7e2", "#ece1cf", "#d9e0ea", "#efe8dc", "#e5dccd"],
    "cloth": ["#2e86ab", "#c0392b", "#27ae60", "#8e44ad", "#f39c12", "#34495e", "#ecf0f1", "#d35400", "#16a085", "#7f8c8d"],
}


# ================================================================= builder
class TownBase:
    def __init__(self, plan, coll, seed=7, cut=(), focus=None, radius=90.0, far=260.0, damage=None, walked=None):
        self.plan = plan
        self.walked = walked or set()  # campath.walked() cells: furniture there is left out
        self.damage = damage or {"day": 1, "breached": set(), "barricaded": set(), "blood": []}
        self.M = Mats()
        self.B = Batch(coll, "town")
        self.coll = coll
        self.R = random.Random(seed)
        self.cut = set(cut)
        self.focus = focus or (plan["w"] / 2, plan["h"] / 2)
        self.radius, self.far = radius, far
        self.window_mats = []          # emissive window materials (lit at night)
        self.anim_panes = []           # shop panes the renderer breaks on cue
        self.lamp_mats = []
        self.lamp_points = []          # streetlight head positions (for night point lights near camera)
        self.texts = []

    # ---------- helpers
    def dist(self, x, y):
        return math.hypot(x - self.focus[0], y - self.focus[1])

    def lod(self, x, y, w=0, h=0):
        d = self.dist(x + w / 2, y + h / 2) - max(w, h) / 2
        return 2 if d < self.radius else (1 if d < self.far else 0)

    def m(self, *a, **k):
        return self.M.get(*a, **k)

    def text(self, s, x, y, z, size, color, rz=0.0, emit=0.0, rx=90):
        cu = bpy.data.curves.new("t", "FONT")
        cu.body = s
        cu.size = size
        cu.align_x = "CENTER"
        cu.extrude = 0.015
        try:
            cu.font = bpy.data.fonts.load("C:/Windows/Fonts/bahnschrift.ttf", check_existing=True)
        except Exception:
            pass
        o = bpy.data.objects.new("text", cu)
        o.location = (x, y, z)
        o.rotation_euler = (math.radians(rx), 0, rz)
        o.data.materials.append(self.m(color, emit=emit, rough=0.5))
        self.coll.objects.link(o)
        self.texts.append(o)
        return o

    # ---------- nature
    def _crown(self, x, y, z, r, cols, n, spread, flat=1.0):
        """A canopy: overlapping, jittered, smooth blobs in 2-3 close greens -- reads as foliage, not a ball."""
        R, B = self.R, self.B
        for k in range(n):
            a_ = R.uniform(0, 6.283)
            d_ = R.uniform(0, spread) * r
            B.ico(x + math.cos(a_) * d_, y + math.sin(a_) * d_, z + R.uniform(-0.35, 0.45) * r, r * R.uniform(0.55, 0.85),
                  self.m(R.choice(cols), rough=0.95), 2, sz=flat * R.uniform(0.75, 0.95), jitter=0.16, rng=R)

    def _branch(self, x, y, z, length, ang, tilt, r, mat):
        bm = self.B._bm(mat)
        M = mathutils.Matrix.Translation((x, y, z)) @ mathutils.Matrix.Rotation(ang, 4, "Z") @ mathutils.Matrix.Rotation(tilt, 4, "Y") @ \
            mathutils.Matrix.Translation((0, 0, length / 2))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r, radius2=r * 0.5, depth=length, matrix=M)

    def tree(self, x, y, s=1.0, kind=None):
        """Seven species: oak, maple, birch, poplar, pine, spruce, willow. Tapered trunks with branches,
        multi-blob crowns, natural colour variation; autumn tints on some deciduous trees."""
        R, B = self.R, self.B
        species = {"round": R.choice(["oak", "oak", "maple", "birch"]), "tall": "poplar",
                   "pine": R.choice(["pine", "spruce"])}.get(kind, kind) or R.choice(["oak", "oak", "maple", "birch", "pine", "spruce", "poplar"])
        bark = self.m(R.choice(["#5d4330", "#4e3a2a", "#6b4e36"]), "plain", 0.95)
        greens = [["#4b7a39", "#557f3c", "#3f6b33"], ["#5b8c3e", "#4f7f37", "#66963f"], ["#3e6b33", "#477639", "#355e2e"]]
        cols = R.choice(greens)
        if species in ("oak", "maple") and R.random() < 0.15:
            cols = ["#c47a2c", "#b5532a", "#d09a3a"] if species == "maple" else ["#a8892f", "#8f7a2a", "#b9963a"]
        if species in ("pine", "spruce"):
            h = (6.5 if species == "spruce" else 5.5) * s
            B.cyl(x, y, 0, 0.16 * s, h * 0.35, bark, 8, r2=0.1 * s)
            dark = R.choice([["#2f5a35", "#355f3a", "#2a4f33"], ["#2b5034", "#31583a", "#264830"]])
            tiers = 5 if species == "spruce" else 4
            for k in range(tiers):
                f = k / tiers
                rr = (1.7 if species == "pine" else 1.45) * s * (1 - f * 0.75) * R.uniform(0.9, 1.1)
                B.cyl(x + R.uniform(-0.08, 0.08), y + R.uniform(-0.08, 0.08), h * (0.18 + f * 0.62), rr, h * 0.3,
                      self.m(R.choice(dark), rough=0.95), 10, r2=rr * 0.15)
            return
        if species == "birch":
            B.cyl(x, y, 0, 0.1 * s, 4.2 * s, self.m("#e9e6dc", rough=0.7), 8, r2=0.06 * s)
            for k in range(4):
                B.cyl(x, y, 0.6 * s + k * 0.8 * s, 0.105 * s, 0.07 * s, self.m("#2b2b2b"), 8)        # bark marks
            self._crown(x, y, 3.8 * s, 1.0 * s, ["#7da04a", "#8cad55", "#6f9441"], 6, 0.7, 1.2)
            return
        if species == "poplar":
            B.cyl(x, y, 0, 0.14 * s, 2.0 * s, bark, 8, r2=0.1 * s)
            for k in range(5):
                B.ico(x + R.uniform(-0.2, 0.2) * s, y + R.uniform(-0.2, 0.2) * s, (2.2 + k * 1.0) * s, (1.1 - k * 0.12) * s,
                      self.m(R.choice(cols), rough=0.95), 2, sz=1.5, jitter=0.12, rng=R)
            return
        if species == "willow":
            B.cyl(x, y, 0, 0.25 * s, 2.4 * s, bark, 8, r2=0.18 * s)
            self._crown(x, y, 3.2 * s, 1.9 * s, ["#8aa64a", "#7c9a43", "#96b052"], 6, 0.6, 0.7)
            for k in range(14):                                                    # hanging curtains
                a_ = k / 14 * 6.283
                B.cyl(x + math.cos(a_) * 2.2 * s, y + math.sin(a_) * 2.2 * s, 0.9 * s, 0.35 * s, 2.4 * s,
                      self.m(R.choice(["#8aa64a", "#7c9a43"]), rough=0.95), 6, r2=0.6 * s)
            return
        # oak / maple: thick tapered trunk, 3 limbs, broad crown
        th = (1.6 if species == "oak" else 1.9) * s
        B.cyl(x, y, 0, 0.22 * s, th, bark, 8, r2=0.15 * s)
        for k in range(3):
            self._branch(x, y, th * 0.85, 1.4 * s, k * 2.09 + R.uniform(-0.3, 0.3), 0.75, 0.09 * s, bark)
        r_ = (2.0 if species == "oak" else 1.6) * s
        self._crown(x, y, th + r_ * 0.9, r_, cols, R.randint(6, 9), 0.75 if species == "oak" else 0.55, 0.85)

    def grass_tufts(self, n=1500):
        """Tufts of taller grass on open lawns near the camera: breaks up the flat ground."""
        R, B = self.R, self.B
        cols = [self.m(c, rough=0.95) for c in ("#4f7f35", "#5d8c3c", "#6a9442", "#7d9a48")]
        fx, fy = self.focus
        for _ in range(n):
            x, y = fx + R.uniform(-self.radius, self.radius), fy + R.uniform(-self.radius, self.radius)
            if self.blocked(x, y):
                continue
            c = R.choice(cols)
            for k in range(3):
                B.cyl(x + R.uniform(-0.12, 0.12), y + R.uniform(-0.12, 0.12), 0.0, 0.05, R.uniform(0.15, 0.35), c, 4, r2=0.0)

    def blocked(self, x, y):
        """True on roads, paving, buildings, water -- where grass doesn't grow."""
        if not hasattr(self, "_occ"):
            import numpy as _np
            W, H = int(self.plan["w"]), int(self.plan["h"])
            occ = _np.zeros((W + 1, H + 1), bool)
            for r in self.plan["roads"] + self.plan["paved"] + self.plan["buildings"] + self.plan.get("ponds", []) + \
                    [f for f in self.plan.get("features", []) if f["kind"] not in ("forest", "pasture")]:
                occ[max(0, r["x"] - 1):r["x"] + r["w"] + 1, max(0, r["y"] - 1):r["y"] + r["h"] + 1] = True
            occ[int(self.plan["river"][0]) - 3:int(self.plan["river"][1]) + 3, :] = True
            self._occ = occ
        xi, yi = int(x), int(y)
        if xi < 0 or yi < 0 or xi >= self._occ.shape[0] or yi >= self._occ.shape[1]:
            return False
        return bool(self._occ[xi, yi])

    def rock(self, x, y, s=1.0):
        R = self.R
        self.B.ico(x, y, 0.1 * s, 0.5 * s, self.m(R.choice(["#8a857c", "#7a756c", "#9a958a"]), rough=0.9), 2,
                   sz=0.55, jitter=0.3, rng=R)

    def bush(self, x, y, s=0.5, flowers=False):
        R = self.R
        c = R.choice(PAL["leaf"])
        for k in range(3):                                                    # 3 smooth lobes, not a single rock
            self.B.ico(x + R.uniform(-0.35, 0.35) * s, y + R.uniform(-0.35, 0.35) * s, s * 0.55, s * R.uniform(0.6, 0.85),
                       self.m(shade(c, R.uniform(0.9, 1.1)), rough=0.95), 2, sz=0.8, jitter=0.15, rng=R)
        if flowers:
            fm = self.m(R.choice(PAL["flower"]), rough=0.6)
            for _ in range(4):
                self.B.ico(x + R.uniform(-s, s) * 0.7, y + R.uniform(-s, s) * 0.7, s * 1.0, 0.09, fm, 0)

    # ---------- vehicles
    # ---------- ground, roads, street furniture
    def ground(self):
        p, B = self.plan, self.B
        W, H = p["w"], p["h"]
        rx0, rx1 = p["river"]
        grass = self.m("#4c7330", "grass")
        west, east = rx0 + 200, (W + 200) - rx1            # ground on both sides; the river cuts a channel
        B.box(rx0 - west / 2, H / 2, -0.4, west, H + 400, 0.4, grass, bevel=0)
        B.box(rx1 + east / 2, H / 2, -0.4, east, H + 400, 0.4, grass, bevel=0)
        # River, banks, bridges.
        B.box((rx0 + rx1) / 2, H / 2, -2.2, rx1 - rx0 + 1, H + 400, 1.0, self.m("#5d4e3a", "plain"), bevel=0)
        dirt = self.m("#6d5a40", "stone", alt="#5f4f3a")
        for x_a, x_b in ((rx0, rx0 + 2.5), (rx1, rx1 - 2.5)):            # sloped banks
            self.B.prism([(x_a, -200, 0.0), (x_a, H + 200, 0.0), (x_b, H + 200, -1.3), (x_b, -200, -1.3)], [(0, 1, 2, 3)], dirt)
        B.box((rx0 + rx1) / 2, H / 2, -0.75, rx1 - rx0, H + 400, 0.3, self.m("#245a6b", "water"), bevel=0)
        for side in (rx0 - 1.2, rx1 + 1.2):
            for k in range(0, int(H) + 120, 3):
                yy = k - 60
                if self.lod(side, yy) and self.R.random() < 0.6:
                    self.B.ico(side + self.R.uniform(-0.8, 0.8), yy, -0.5, self.R.uniform(0.4, 0.9), self.m("#7c7a72"), 0, sz=0.6, jitter=0.2, rng=self.R)
        for br in p["bridges"]:
            x, y, w, h = br["x"], br["y"], br["w"], br["h"]
            B.box(x + w / 2, y + h / 2, -0.25, w + 2, h, 0.3, self.m("#8a8a86", "concrete"), bevel=0.05)
            B.box(x + w / 2, y + h / 2, 0.05, w + 2, h - 2, 0.02, self.m("#3a3d42", "asphalt"), bevel=0)
            for side in (y + 0.3, y + h - 0.3):
                B.box(x + w / 2, side, 0.0, w + 2, 0.4, 1.0, self.m("#9a9a96", "concrete"), bevel=0.04)
            for k in range(3):
                B.box(x + 2 + k * (w - 4) / 2, y + h / 2, -3.0, 1.2, h - 1, 2.8, self.m("#7f7f7a", "concrete"))
        for r in p["roads"]:
            if r["axis"] == "x" and r["x"] < rx0 < r["x"] + r["w"]:      # split roads at the river: bridges carry them
                self.road({**r, "w": rx0 - 2 - r["x"]})
                self.road({**r, "x": rx1 + 2, "w": r["x"] + r["w"] - rx1 - 2})
            else:
                self.road(r)
        self.intersections()
        for pv in p["paved"]:
            self.parking(pv)
        for pk in p["parks"]:
            self.park(pk)
        for f in p["fields"]:
            self.field(f)
        for t in p.get("trees", []):
            if self.lod(*t):
                self.tree(t[0], t[1], self.R.uniform(0.9, 1.4))

    def near_avenue(self, xx):
        return any(abs(xx - (r["x"] + r["w"] / 2)) < r["w"] / 2 + 1 for r in self.plan["roads"] if r["axis"] == "y")

    def near_street(self, yy):
        return any(abs(yy - (r["y"] + r["h"] / 2)) < r["h"] / 2 + 1 for r in self.plan["roads"] if r["axis"] == "x")

    def streetlight(self, x, y, toward):
        B = self.B
        pole = self.m("#5a5f66", metal=0.6, rough=0.4)
        B.cyl(x, y, 0, 0.09, 6.5, pole, 8)
        ax, ay = toward
        B.box(x + ax * 0.9, y + ay * 0.9, 6.4, 0.1 + abs(ax) * 1.7, 0.1 + abs(ay) * 1.7, 0.1, pole)
        lm = self.m("#ffe2a8", emit=0.0, rough=0.3)
        self.lamp_mats.append(lm)
        B.box(x + ax * 1.8, y + ay * 1.8, 6.25, 0.6, 0.6, 0.16, lm)
        self.lamp_points.append((x + ax * 1.8, y + ay * 1.8, 6.1))

    def power_pole(self, x, y):
        if any(abs(x - (b["x"] + b["w"] / 2)) < 22 and abs(y - (b["y"] + b["h"] / 2)) < 22
               for b in self.plan["buildings"] if b["id"] in self.cut):
            return None                                           # keep wires out of cutaway shots
        wood = self.m("#6b5440", rough=0.9)
        self.B.cyl(x, y, 0, 0.13, 8.5, wood, 8)
        self.B.box(x, y, 7.8, 0.12, 1.8, 0.12, wood)
        return (x, y, 7.9)

    def wire(self, a, b, mat):
        if a is None or b is None:
            return
        (x0, y0, z0), (x1, y1, z1) = a, b
        L_ = math.hypot(x1 - x0, y1 - y0)
        rz = math.atan2(y1 - y0, x1 - x0)
        for k in range(4):                        # four segments with sag
            t0, t1 = k / 4, (k + 1) / 4
            sag = lambda t: -0.6 * 4 * t * (1 - t)
            mx, my = x0 + (x1 - x0) * (t0 + t1) / 2, y0 + (y1 - y0) * (t0 + t1) / 2
            self.B.box(mx, my, z0 + (sag(t0) + sag(t1)) / 2, L_ / 4 + 0.05, 0.025, 0.025, mat, rz, bevel=0)

    def parking(self, pv):
        B = self.B
        x, y, w, h = pv["x"], pv["y"], pv["w"], pv["h"]
        if not self.lod(x, y, w, h):
            return
        if pv.get("kind") == "apron":                                         # base parade ground / vehicle apron
            B.box(x + w / 2, y + h / 2, 0.0, w, h, 0.04, self.m("#8e8b84", "concrete", scale=2.0), bevel=0)
            return
        B.box(x + w / 2, y + h / 2, -0.01, w, h, 0.03, self.m("#34373b", "asphalt"), bevel=0)
        if self.lod(x, y, w, h) < 2:
            return
        white = self.m("#e8e8e4", rough=0.6)
        for row_y in (y + 3.0, y + h - 3.0):
            for k in range(int(w / 2.8)):
                xx = x + 1.4 + k * 2.8
                B.box(xx, row_y, 0.02, 0.12, 5.0, 0.008, white, bevel=0)
                if self.R.random() < 0.55 and not self.damage.get("sim_cars"):        # sim cars park here instead
                    self.car(xx + 1.4, row_y, math.pi / 2 if row_y < y + h / 2 else -math.pi / 2)
        for k in range(int(w / 25) + 1):
            self.streetlight(x + 5 + k * 25, y + h / 2, (1, 0))
        B.box(x + w - 3, y + h - 1.5, 0, 2.0, 1.4, 1.4, self.m("#2f5a3a", rough=0.6))       # dumpster

    def park(self, pk):
        B = self.B
        x, y, w, h = pk["x"], pk["y"], pk["w"], pk["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.03, w, h, 0.05, self.m("#5f9444", "grass"), bevel=0)
        path = self.m("#c9b896", "concrete")
        B.box(x + w / 2, y + h / 2, 0.0, w, 2.2, 0.04, path, bevel=0)
        B.box(x + w / 2, y + h / 2, 0.0, 2.2, h, 0.04, path, bevel=0)
        cx, cy = x + w / 2, y + h / 2
        B.cyl(cx, cy, 0, 4.5, 0.4, self.m("#a9a49a", "stone"), 16)          # fountain
        B.cyl(cx, cy, 0.3, 4.0, 0.12, self.m("#3e7c8a", "water"), 16)
        B.cyl(cx, cy, 0, 0.5, 1.8, self.m("#a9a49a", "stone"), 10)
        wood = self.m("#7a5a3a", "planks")
        for k in range(6):                                                     # benches
            bx = x + 6 + k * (w - 12) / 5
            B.box(bx, cy + 2.2, 0.4, 1.8, 0.5, 0.08, wood)
            B.box(bx, cy + 2.5, 0.45, 1.8, 0.08, 0.5, wood)
        px, py = x + w - 14, y + 8                                             # playground
        B.box(px, py, -0.01, 10, 8, 0.03, self.m("#c8a06a", "plain"), bevel=0)
        B.box(px - 2, py, 0, 0.12, 0.12, 2.4, self.m("#c0392b", metal=0.4))
        B.box(px + 2, py, 0, 0.12, 0.12, 2.4, self.m("#c0392b", metal=0.4))
        B.box(px, py, 2.35, 4.2, 0.12, 0.12, self.m("#c0392b", metal=0.4))
        B.box(px + 3, py + 2.5, 0, 2.0, 2.0, 1.6, self.m("#2e86ab", rough=0.4))
        B.box(px + 3, py + 0.5, 0, 0.8, 3.0, 0.1, self.m("#f1c40f", rough=0.4), rz=0.0)

    def field(self, f):
        B = self.B
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        k = f["kind"]
        col = {"corn": "#6f9a3a", "wheat": "#cfae5a", "soy": "#7fa64a", "pasture": "#83a85a", "sports": "#5e9a45"}[k]
        if k == "sports":
            B.box(x + w / 2, y + h / 2, -0.02, w, h, 0.04, self.m("#a5493c", "plain"), bevel=0)        # track
            B.box(x + w / 2, y + h / 2, 0.0, w - 6, h - 6, 0.04, self.m(col, "grass"), bevel=0)
            white = self.m("#f0f0f0", rough=0.6)
            B.box(x + w / 2, y + h / 2, 0.03, 0.15, h - 8, 0.01, white, bevel=0)
            for gx in (x + 4, x + w - 4):
                B.box(gx, y + h / 2, 0, 0.12, 7.3, 0.12, white)
                for gy in (y + h / 2 - 3.6, y + h / 2 + 3.6):
                    B.box(gx, gy, 0, 0.12, 0.12, 2.4, white)
                B.box(gx, y + h / 2, 2.4, 0.12, 7.3, 0.12, white)
            return
        if k in ("corn", "soy", "wheat"):
            B.box(x + w / 2, y + h / 2, -0.03, w, h, 0.04, self.m("#6a5238", "rows", scale=1.0), bevel=0)
            if self.lod(x, y, w, h) == 2 and k == "corn":
                cm = self.m("#6f9a3a", rough=0.8)
                for ry in range(int(y) + 1, int(y + h) - 1, 1):
                    B.box(x + w / 2, ry + 0.5, 0, w - 1, 0.45, 1.9, cm, bevel=0.05)
            elif self.lod(x, y, w, h) == 2:
                cm = self.m(col, rough=0.85)
                hgt = 0.8 if k == "wheat" else 0.45
                for ry in range(int(y) + 1, int(y + h) - 1, 1):
                    B.box(x + w / 2, ry + 0.5, 0, w - 1, 0.55 if k == "wheat" else 0.4, hgt, cm, bevel=0.04)
            else:
                B.box(x + w / 2, y + h / 2, 0.0, w - 1, h - 1, 0.35 if k == "wheat" else 0.25, self.m(col, "rows", scale=2.0), bevel=0)
        else:
            B.box(x + w / 2, y + h / 2, -0.02, w, h, 0.04, self.m(col, "grass"), bevel=0)
            if self.lod(x, y, w, h) == 2:
                R = self.R
                for _ in range(int(w * h / 180)):                          # round hay bales + grazing cows
                    B.cyl(R.uniform(x + 2, x + w - 2), R.uniform(y + 2, y + h - 2), 0, 0.8, 1.2, self.m("#d1ad55", "rows", scale=4), 14)
                for _ in range(int(w * h / 120)):
                    cx_, cy_, rz = R.uniform(x + 2, x + w - 2), R.uniform(y + 2, y + h - 2), R.uniform(0, 6.28)
                    hide = self.m(R.choice(["#2b2b2b", "#f2f2f2", "#7a4a2a"]))
                    B.box(cx_, cy_, 0.75, 1.9, 0.75, 0.75, hide, rz, 0.15)
                    c, s_ = math.cos(rz), math.sin(rz)
                    B.box(cx_ + c * 1.1, cy_ + s_ * 1.1, 1.05, 0.5, 0.42, 0.45, hide, rz, 0.1)
                    for lx in (-0.7, 0.7):
                        for ly in (-0.25, 0.25):
                            B.box(cx_ + c * lx - s_ * ly, cy_ + s_ * lx + c * ly, 0, 0.16, 0.16, 0.78, hide, rz, 0.04)
        # Post-and-rail fence around fields near the camera.
        if self.lod(x, y, w, h) == 2:
            wood = self.m("#7a6048", "plain")
            for (ax, ay, bx, by) in ((x, y, x + w, y), (x, y + h, x + w, y + h)):
                n = int(abs(bx - ax) / 3)
                for i in range(n + 1):
                    self.B.box(ax + (bx - ax) * i / max(1, n), ay, 0, 0.14, 0.14, 1.2, wood)
                self.B.box((ax + bx) / 2, ay, 0.9, abs(bx - ax), 0.08, 0.1, wood)
                self.B.box((ax + bx) / 2, ay, 0.5, abs(bx - ax), 0.08, 0.1, wood)

    # ---------- building shells
    def walls(self, F, height, ext, intr, cut_h=None, doors=(), t=0.25, front=True):
        """Four walls in local frame with door gaps (doors as local lx on the front/back)."""
        B = self.B
        w, d = F.w, F.d
        h = cut_h or height
        segs = []                                              # (lx0, ly0, lx1, ly1)
        front_doors = sorted(dl for dl, side in doors if side == "front")
        back_doors = sorted(dl for dl, side in doors if side == "back")

        def run(y_, gaps):
            xs = [0.0]
            for g in gaps:
                xs += [g - 0.55, g + 0.55]
            xs.append(w)
            for i in range(0, len(xs), 2):
                if xs[i + 1] - xs[i] > 0.05:
                    segs.append((xs[i], y_, xs[i + 1], y_))

        if front:
            run(t / 2, front_doors)
        run(d - t / 2, back_doors)
        segs += [(t / 2, 0, t / 2, d), (w - t / 2, 0, w - t / 2, d)]
        for (a, b_, c, e) in segs:
            cx, cy = F.p((a + c) / 2, (b_ + e) / 2)
            horiz = abs(e - b_) < 1e-6
            L_ = abs(c - a) if horiz else abs(e - b_)
            sx, sy = (L_, t) if horiz else (t, L_)
            if F.rot:
                sx, sy = sx, sy
            B.box(cx, cy, 0, sx, sy, h, ext, bevel=0.02)
            if cut_h:                                          # painted inner skin, visible in cutaway
                ix, iy = F.p((a + c) / 2 + (0 if horiz else (0.14 if a < w / 2 else -0.14)),
                             (b_ + e) / 2 + ((0.14 if b_ < d / 2 else -0.14) if horiz else 0))
                B.box(ix, iy, 0.02, sx if horiz else 0.03, 0.03 if horiz else sy, h - 0.02, intr, bevel=0)
                B.box(cx, cy, h, sx + 0.02, sy + 0.02, 0.06, self.m("#6b5a48"), bevel=0)   # cut cap
        return segs

    def window(self, F, lx, ly_wall, z, ww, wh, out=-1, shutters=None, lit_mat=None):
        """Framed window on the front (ly≈0, out=-1) or back wall (out=+1) in local frame."""
        B = self.B
        trim = self.m(PAL["trim"], rough=0.5)
        glass = lit_mat or self.m("#2b4258", "glass")
        y0 = ly_wall + out * 0.13
        cx, cy = F.p(lx, y0)
        B.box(cx, cy, z - 0.08, ww + 0.22, 0.1, wh + 0.16, trim, bevel=0.02)
        gx, gy = F.p(lx, y0 + out * 0.03)
        B.box(gx, gy, z, ww, 0.06, wh, glass, bevel=0)
        mx, my = F.p(lx, y0 + out * 0.07)
        B.box(mx, my, z, 0.05, 0.03, wh, trim, bevel=0)
        B.box(mx, my, z + wh / 2, ww, 0.03, 0.05, trim, bevel=0)
        sx, sy = F.p(lx, y0 + out * 0.1)
        B.box(sx, sy, z - 0.12, ww + 0.32, 0.18, 0.06, trim, bevel=0.01)       # sill
        if shutters:
            for side in (-1, 1):
                hx, hy = F.p(lx + side * (ww / 2 + 0.26), y0)
                B.box(hx, hy, z - 0.02, 0.34, 0.06, wh + 0.04, shutters, bevel=0.01)

    def side_window(self, F, lx_wall, ly, z, ww, wh, out, lit_mat=None):
        """Window on a side wall (lx≈0 out=-1, or lx≈w out=+1)."""
        B = self.B
        trim = self.m(PAL["trim"], rough=0.5)
        glass = lit_mat or self.m("#2b4258", "glass")
        x0 = lx_wall + out * 0.13
        cx, cy = F.p(x0, ly)
        horiz_world = F.rot != 0
        B.box(cx, cy, z - 0.08, 0.1, ww + 0.22, wh + 0.16, trim, bevel=0.02)
        gx, gy = F.p(x0 + out * 0.03, ly)
        B.box(gx, gy, z, 0.06, ww, wh, glass, bevel=0)
        sx, sy = F.p(x0 + out * 0.1, ly)
        B.box(sx, sy, z - 0.12, 0.18, ww + 0.3, 0.06, trim, bevel=0.01)

    def gable_roof(self, F, z, rise, over, mat, lx0=0, lx1=None, ly0=0, ly1=None, along="x", wall=None):
        """Pitched roof over a local rectangle; ridge parallel to lx ('x') or ly ('y'). Adds fascia + gutter."""
        lx1 = F.w if lx1 is None else lx1
        ly1 = F.d if ly1 is None else ly1
        a0, a1, b0, b1 = lx0 - over, lx1 + over, ly0 - over, ly1 + over
        if along == "x":
            mid = (b0 + b1) / 2
            loc = [(a0, b0, z), (a1, b0, z), (a1, b1, z), (a0, b1, z), (a0, mid, z + rise), (a1, mid, z + rise)]
            faces = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]
        else:
            mid = (a0 + a1) / 2
            loc = [(a0, b0, z), (a1, b0, z), (a1, b1, z), (a0, b1, z), (mid, b0, z + rise), (mid, b1, z + rise)]
            faces = [(0, 4, 5, 3), (1, 2, 5, 4), (0, 1, 4), (3, 5, 2), (0, 3, 2, 1)]
        pts = [(*F.p(lx, ly), zz) for lx, ly, zz in loc]
        slopes = [f for f in faces if len(f) == 4][:2]
        ends = [f for f in faces if len(f) == 3]
        self.B.prism(pts, slopes, mat)
        # Gable ends: wall material, set in from the overhang so they sit on the wall line.
        if along == "x":
            eloc = [(lx0, ly0, z), (lx0, ly1, z), (lx0, (ly0 + ly1) / 2, z + rise * (1 - over / ((ly1 - ly0) / 2 + over))),
                    (lx1, ly0, z), (lx1, ly1, z), (lx1, (ly0 + ly1) / 2, z + rise * (1 - over / ((ly1 - ly0) / 2 + over)))]
        else:
            eloc = [(lx0, ly0, z), (lx1, ly0, z), ((lx0 + lx1) / 2, ly0, z + rise * (1 - over / ((lx1 - lx0) / 2 + over))),
                    (lx0, ly1, z), (lx1, ly1, z), ((lx0 + lx1) / 2, ly1, z + rise * (1 - over / ((lx1 - lx0) / 2 + over)))]
        self.B.prism([(*F.p(lx, ly), zz) for lx, ly, zz in eloc], [(0, 1, 2), (3, 4, 5)], wall or self.m(PAL["trim"]))
        trim = self.m(PAL["trim"], rough=0.5)
        gut = self.m("#d9d6cf", rough=0.4, metal=0.3)
        if along == "x":
            for yy in (b0, b1):
                cx, cy = F.p((a0 + a1) / 2, yy)
                self.B.box(cx, cy, z - 0.22, a1 - a0 if F.rot == 0 or True else a1 - a0, 0.08, 0.24, trim, bevel=0.01) if True else None
                self.B.box(cx, cy, z - 0.3, a1 - a0, 0.14, 0.12, gut, bevel=0.02)
            cx, cy = F.p((a0 + a1) / 2, mid)
            self.B.box(cx, cy, z + rise - 0.02, a1 - a0, 0.3, 0.08, self.m(shade_hex(mat), rough=0.8), bevel=0.02)
        else:
            for xx in (a0, a1):
                cx, cy = F.p(xx, (b0 + b1) / 2)
                self.B.box(cx, cy, z - 0.22, 0.08, b1 - b0, 0.24, trim, bevel=0.01)
                self.B.box(cx, cy, z - 0.3, 0.14, b1 - b0, 0.12, gut, bevel=0.02)

    def flat_roof(self, x, y, w, h, z, parapet=0.5, mat=None):
        B, R = self.B, self.R
        mat = mat or self.m(R.choice(["#45484c", "#4f5256", "#56504a", "#5e6164"]), "asphalt", scale=6.0)
        cap = self.m(R.choice(["#d6d2c8", "#bdb5a6", "#8f8a80"]), "concrete")
        B.box(x + w / 2, y + h / 2, z, w, h, 0.25, mat, bevel=0)
        # Roof membrane seams, a hatch, vents and a skylight or water tank so roofs read from above.
        seam = self.m("#3e4145")
        for k in range(1, int(w / 3)):
            B.box(x + k * 3, y + h / 2, z + 0.25, 0.06, h - 0.6, 0.02, seam, bevel=0)
        B.box(x + w * 0.3, y + h * 0.4, z + 0.25, 0.9, 0.9, 0.35, self.m("#8a8f94", metal=0.5, rough=0.4))
        for k in range(R.randint(2, 5)):
            B.cyl(x + R.uniform(1, w - 1), y + R.uniform(1, h - 1), z + 0.25, 0.12, 0.5, self.m("#9aa0a4", metal=0.6, rough=0.3), 8)
        if R.random() < 0.5:
            B.box(x + w * 0.65, y + h * 0.6, z + 0.25, 1.6, 1.0, 0.3, self.m("#a9c4d4", "glass"))
        if R.random() < 0.15 and w > 8:
            tx, ty = x + w * 0.75, y + h * 0.3
            for sx, sy in ((-0.8, -0.8), (0.8, -0.8), (-0.8, 0.8), (0.8, 0.8)):
                B.box(tx + sx, ty + sy, z + 0.25, 0.12, 0.12, 2.2, self.m("#5a4a3a"))
            B.cyl(tx, ty, z + 2.45, 1.3, 2.0, self.m("#7a5a3e", "vboards"), 14)
            B.cyl(tx, ty, z + 4.45, 1.35, 0.6, self.m("#4a4d52"), 14, r2=0.1)
        for (cx, cy, sx, sy) in ((x + w / 2, y + 0.15, w, 0.3), (x + w / 2, y + h - 0.15, w, 0.3), (x + 0.15, y + h / 2, 0.3, h), (x + w - 0.15, y + h / 2, 0.3, h)):
            B.box(cx, cy, z, sx, sy, parapet + 0.25, cap, bevel=0.03)
        for k in range(max(1, int(w * h / 250))):                         # rooftop units
            ux, uy = x + self.R.uniform(2, w - 2), y + self.R.uniform(2, h - 2)
            B.box(ux, uy, z + 0.25, 1.6, 1.2, 0.9, self.m("#b5b8bb", rough=0.35, metal=0.4))
            B.cyl(ux, uy, z + 1.15, 0.45, 0.1, self.m("#3a3d40"), 12)

    # ---------- interiors
    def floor(self, x, y, w, h, kind):
        mat = {"living": self.m("#a77a52", "planks", alt="#956b46"), "bedroom": self.m("#b0865c", "planks", alt="#9c7650"),
               "kitchen": self.m("#d9d6cf", "tile", alt="#cfccc4"), "bath": self.m("#e4e8ea", "tile", alt="#d6dbde", scale=2.0),
               "corridor": self.m("#cfd5d8", "tile", alt="#c6ccd0", scale=0.5), "ward": self.m("#dfe5e7", "tile", alt="#d4dadd", scale=0.5),
               "office": self.m("#8d939a", "plain"), "classroom": self.m("#c9b48e", "planks", alt="#bba57e"),
               "shopfloor": self.m("#d8d3c8", "tile", alt="#cec8bc", scale=0.5), "storeroom": self.m("#9a9a96", "concrete"),
               "dining": self.m("#2f2f2f", "tile", alt="#e8e2d6", scale=0.5), "hall": self.m("#9b7350", "planks")}.get(kind, self.m("#b5ab9a", "plain"))
        self.B.box(x + w / 2, y + h / 2, 0.0, w, h, 0.06, mat, bevel=0)

    def furnish(self, room, kind, rot):
        self.B.skip = (lambda x, y, sx, sy: campath.blocked(self.walked, x, y, sx, sy)) if self.walked else None
        try:
            self._furnish(room, kind, rot)
        finally:
            self.B.skip = None

    def _furnish(self, room, kind, rot):
        if kind == "unit":                                    # a flat: living room in one half, bedroom in the other
            a, b = dict(room), dict(room)
            k, n = ("x", "w") if room["w"] >= room["h"] else ("y", "h")
            a[n] = b[n] = room[n] / 2
            b[k] = room[k] + room[n] / 2
            self._furnish(a, "living", rot)
            self._furnish(b, "bedroom", rot)
            return
        kind = {"motelroom": "bedroom", "bunks": "ward"}.get(kind, kind)
        B, R, m = self.B, self.R, self.m
        x, y, w, h = room["x"] + 0.4, room["y"] + 0.4, room["w"] - 0.8, room["h"] - 0.8
        if w < 1.2 or h < 1.2:
            return
        cx, cy = x + w / 2, y + h / 2
        fab = m(R.choice(PAL["furn"]), rough=0.9)
        wood = m("#7a573a", "planks", alt="#6c4c32")
        if kind == "living":
            B.box(x + w * 0.35, y + h - 0.5, 0.06, 2.2, 0.9, 0.45, fab)          # sofa seat
            B.box(x + w * 0.35, y + h - 0.12, 0.06, 2.2, 0.25, 0.85, fab)        # back
            for sx in (-1.05, 1.05):
                B.box(x + w * 0.35 + sx, y + h - 0.5, 0.06, 0.2, 0.9, 0.62, fab)
            for k in (-0.55, 0.55):
                B.box(x + w * 0.35 + k, y + h - 0.55, 0.5, 0.95, 0.7, 0.12, m(shade(R.choice(PAL["furn"]), 1.1), rough=0.9))
            B.box(x + w * 0.35, y + h - 1.6, 0.06, 1.2, 0.6, 0.42, wood)          # coffee table
            B.box(x + w * 0.35, y + 0.35, 0.06, 1.6, 0.45, 0.5, m("#3b3b3b"))      # TV stand
            B.box(x + w * 0.35, y + 0.35, 0.56, 1.3, 0.08, 0.75, m("#111111", rough=0.2))
            B.box(x + w * 0.35, y + h / 2, 0.065, 2.6, 1.8, 0.012, m(R.choice(["#7d3c3c", "#3c5a7d", "#6b6b3c", "#5a4a6b"]), "plain"), bevel=0)
            B.box(x + w - 0.3, y + 0.5, 0.06, 0.45, 0.9, 1.9, wood)              # bookshelf
            for k in range(4):
                B.box(x + w - 0.3, y + 0.5, 0.35 + k * 0.42, 0.38, 0.82, 0.25, m(R.choice(PAL["cloth"]), rough=0.7), bevel=0.005)
            B.cyl(x + 0.4, y + h - 0.4, 0.06, 0.2, 0.5, m("#8b6b4a"), 8)          # plant
            B.ico(x + 0.4, y + h - 0.4, 0.85, 0.42, m("#4b7a39"), 1, jitter=0.2, rng=R)
        elif kind == "bedroom":
            bx, by = cx, y + h - 1.1
            B.box(bx, by, 0.06, 1.7, 2.1, 0.35, wood)                             # frame
            B.box(bx, by, 0.41, 1.6, 2.0, 0.2, m("#efece6", rough=0.9))           # mattress
            self.beds = getattr(self, "beds", []) + [(bx - 0.4, by, 0.68), (bx + 0.4, by, 0.68)]   # two sides of a double
            B.box(bx, by - 0.3, 0.6, 1.62, 1.4, 0.07, m(R.choice(PAL["cloth"]), rough=0.95))   # blanket
            B.box(bx - 0.4, by + 0.75, 0.6, 0.6, 0.35, 0.14, m("#ffffff", rough=0.95))
            B.box(bx + 0.4, by + 0.75, 0.6, 0.6, 0.35, 0.14, m("#ffffff", rough=0.95))
            B.box(bx, y + h - 0.05, 0.06, 1.8, 0.1, 1.1, wood)                    # headboard
            for sx in (-1.25, 1.25):
                B.box(bx + sx, y + h - 0.35, 0.06, 0.5, 0.45, 0.55, wood)
                B.cyl(bx + sx, y + h - 0.35, 0.61, 0.1, 0.35, m("#e8d7a8", emit=0.3), 8)
            B.box(x + 0.35, y + 0.8, 0.06, 0.6, 1.4, 2.0, m("#d8d1c2", rough=0.7))  # wardrobe
        elif kind == "kitchen":
            ct = m("#e9e5dc", "stone", alt="#ddd8cd")
            cab = m(R.choice(["#ffffff", "#3c5a6b", "#7a6a55", "#5e6b52"]), rough=0.6)
            B.box(x + 0.3, cy, 0.06, 0.6, h, 0.86, cab)                             # run along a wall
            B.box(x + 0.3, cy, 0.92, 0.66, h, 0.05, ct)
            B.box(x + 0.32, cy - h * 0.25, 0.97, 0.45, 0.6, 0.02, m("#9aa3a8", metal=0.8, rough=0.2))   # sink
            B.box(x + 0.3, cy + h * 0.25, 0.97, 0.55, 0.6, 0.02, m("#1b1b1b", rough=0.3))               # cooktop
            B.box(x + 0.4, y + h - 0.4, 0.06, 0.75, 0.75, 1.85, m("#e9ecee", rough=0.3, metal=0.2))   # fridge
            if w > 2.4:
                B.box(cx + 0.5, cy, 0.06, 1.2, 0.8, 0.75, wood)                     # table + chairs
                for sx, sy in ((-0.8, 0), (0.8, 0), (0, -0.65), (0, 0.65)):
                    B.box(cx + 0.5 + sx, cy + sy, 0.06, 0.42, 0.42, 0.45, wood)
        elif kind == "bath":
            B.box(cx, y + h - 0.45, 0.06, w - 0.1, 0.8, 0.55, m("#f4f4f2", rough=0.2))   # tub
            B.box(x + 0.3, y + 0.35, 0.06, 0.4, 0.55, 0.42, m("#f4f4f2", rough=0.2))     # toilet
            B.box(x + w - 0.3, y + 0.4, 0.06, 0.5, 0.45, 0.85, m("#f4f4f2", rough=0.2))  # sink
        elif kind in ("shopfloor", "storeroom"):
            shelf = m("#d9d4c9", rough=0.6)
            for k, yy in enumerate([y + 1.2 + i * 2.0 for i in range(int((h - 1.6) / 2.0) + 1)]):
                nx = int((w - 2.6) / 0.42)
                for i in range(0, nx, 3):                                         # in 3-item bays: a gap where someone walks
                    n3 = min(3, nx - i)
                    bx = x + 1.3 + (i + (n3 - 1) / 2) * 0.42
                    gone = B.skip and B.skip(bx, yy, n3 * 0.42, 0.7)              # the bay's goods go with it
                    B.box(bx, yy, 0.06, n3 * 0.42, 0.7, 1.55, shelf)
                    for j in range(i, i + n3):
                        for lvl in (0.35, 0.85, 1.35):
                            hh = R.uniform(0.15, 0.3)                             # drawn either way: same goods in every shot
                            mat = m(R.choice(PAL["cloth"] + ["#e8e1cf", "#c94f3d"]), rough=0.6)
                            if not gone:
                                B.box(x + 1.3 + j * 0.42, yy, lvl, 0.3, 0.55, hh, mat, bevel=0.005)
            B.box(x + 1.2, y + 0.9, 0.06, 1.8, 0.7, 1.0, m("#7a5a3a", "planks"))     # counter
            B.box(x + 1.2, y + 0.9, 1.06, 0.4, 0.35, 0.25, m("#222222"))
        elif kind == "dining":
            for k in range(int(w / 2.6)):
                tx = x + 1.3 + k * 2.6
                B.box(tx, cy, 0.06, 1.1, 0.8, 0.75, m("#c94f3d", rough=0.4))
                for sy in (-0.75, 0.75):
                    B.box(tx, cy + sy, 0.06, 1.1, 0.45, 1.0, m("#7a2a2a", rough=0.5))
            B.box(cx, y + h - 0.5, 0.06, w - 1, 0.6, 1.05, m("#7a5a3a", "planks"))
        elif kind == "ward":
            for k in range(int(w / 2.2)):
                bx = x + 1.0 + k * 2.2
                B.box(bx, y + h - 1.2, 0.06, 0.95, 2.0, 0.6, m("#f6f6f6", rough=0.6))
                B.box(bx, y + h - 1.2, 0.66, 0.9, 1.4, 0.06, m("#9cc3d5", rough=0.9))
                B.box(bx, y + h - 0.2, 0.06, 0.95, 0.06, 1.0, m("#a9b3b8", metal=0.6))
                self.beds = getattr(self, "beds", []) + [(bx, y + h - 1.2, 0.72)]      # where sleepers lie
                B.cyl(bx + 0.6, y + h - 0.3, 0.06, 0.03, 1.8, m("#b8bec2", metal=0.7), 6)
            B.box(cx, y + 0.5, 0.06, 1.5, 0.6, 0.9, m("#7fb3c8", rough=0.5))
        elif kind == "classroom":
            for i in range(max(1, int((w - 1) / 1.4))):
                for j in range(max(1, int((h - 2) / 1.4))):
                    B.box(x + 0.9 + i * 1.4, y + 1.6 + j * 1.4, 0.06, 0.7, 0.5, 0.72, m("#c9a66b", "planks"))
                    B.box(x + 0.9 + i * 1.4, y + 1.6 + j * 1.4 - 0.45, 0.06, 0.4, 0.4, 0.45, m("#2e6b9a", rough=0.5))
            B.box(cx, y + 0.1, 0.9, w * 0.6, 0.06, 1.1, m("#2c4a3a", rough=0.8))
        elif kind == "office":
            B.box(cx, cy, 0.06, 1.6, 0.8, 0.75, wood)
            B.box(cx, cy + 0.2, 0.81, 0.55, 0.06, 0.4, m("#151515", rough=0.2))
            B.box(cx, cy - 0.7, 0.06, 0.5, 0.5, 0.5, m("#2b2b2b"))
            B.box(x + 0.3, y + h - 0.6, 0.06, 0.5, 1.0, 1.3, m("#8a8f94", metal=0.4))
        elif kind == "hall":
            for k in range(int((h - 4) / 1.3)):
                for side in (-1, 1):
                    B.box(cx + side * w * 0.22, y + 2 + k * 1.3, 0.06, w * 0.35, 0.45, 0.45, wood)
                    B.box(cx + side * w * 0.22, y + 2 + k * 1.3 + 0.22, 0.06, w * 0.35, 0.08, 0.9, wood)
            B.box(cx, y + h - 1.2, 0.06, 2.2, 1.0, 1.0, m("#e8e1cf", rough=0.5))

    def red_cross(self, x, y, z, size, rz=0.0, flat=False):
        """The red cross: on a wall (upright) or painted on a floor/roof (flat)."""
        red, arm = self.m("#d0021b", rough=0.4, emit=0.6), size / 3
        if flat:
            self.B.box(x, y, z, size, arm, 0.03, red, rz=rz, bevel=0)
            self.B.box(x, y, z, arm, size, 0.03, red, rz=rz, bevel=0)
        else:
            dx, dy = math.cos(rz), math.sin(rz)
            self.B.box(x, y, z + arm, size * abs(dx) + 0.12 * abs(dy), size * abs(dy) + 0.12 * abs(dx), arm, red, bevel=0.01)
            self.B.box(x, y, z, arm * abs(dx) + 0.12 * abs(dy), arm * abs(dy) + 0.12 * abs(dx), size, red, bevel=0.01)

    def building_core(self, b):
        """What a cutaway of a bigger building needs to read as one: stairs and lifts at the corridor's far end,
        and the kind's own fittings (a hospital reception and waiting area, mailboxes, lockers, a map table)."""
        B, m, R = self.B, self.m, self.R
        cor = next((r for r in b["rooms"] if r["type"] == "corridor"), None)
        if cor is None:
            return
        horiz = cor["w"] >= cor["h"]
        fd = b["doors"][0] if b["doors"] else {"x": cor["x"], "y": cor["y"]}
        # Far end from the front door: stairs + lift shafts there; fittings near the door.
        along = (lambda t: (cor["x"] + t, cor["y"] + cor["h"] / 2)) if horiz else (lambda t: (cor["x"] + cor["w"] / 2, cor["y"] + t))
        L = cor["w"] if horiz else cor["h"]
        near_start = abs((fd["x"] if horiz else fd["y"]) - (cor["x"] if horiz else cor["y"])) < L / 2
        end = (lambda d: L - d) if near_start else (lambda d: d)
        width = cor["h"] if horiz else cor["w"]
        steel, dark = m("#9aa3a8", metal=0.8, rough=0.25), m("#1d2124", rough=0.5)
        if int(b.get("floors", 1)) > 1 and L > 10:
            # Stairs: a flight of steps climbing along the corridor, with a rail.
            for k in range(9):
                sx, sy = along(end(1.2 + k * 0.28))
                B.box(sx, sy, 0.0, (0.3 if horiz else width * 0.45), (width * 0.45 if horiz else 0.3), 0.18 * (k + 1),
                      m("#b9b4aa", "concrete"), bevel=0.01)
            rx_, ry_ = along(end(2.3))
            off = width * 0.25
            B.box(rx_ + (0 if horiz else off), ry_ + (off if horiz else 0), 0.9, (2.6 if horiz else 0.05), (0.05 if horiz else 2.6), 0.05, steel, bevel=0)
            # Lifts: two steel doors in a frame, call button, floor display.
            for j in range(2 if L > 16 else 1):
                lx, ly = along(end(4.6 + j * 1.6))
                wall_off = width / 2 - 0.12
                px, py = (lx, ly - wall_off) if horiz else (lx - wall_off, ly)
                B.box(px, py, 0.0, (1.4 if horiz else 0.2), (0.2 if horiz else 1.4), 2.3, m("#c8ccd0", "concrete"), bevel=0.01)
                B.box(px, py, 0.0, (1.0 if horiz else 0.22), (0.22 if horiz else 1.0), 2.1, steel, bevel=0)
                B.box(px, py, 0.0, (0.03 if horiz else 0.24), (0.24 if horiz else 0.03), 2.1, dark, bevel=0)      # the gap
                B.box(px + (0.85 if horiz else 0), py + (0 if horiz else 0.85), 1.1, 0.12, 0.12, 0.18, m("#f2c14e", emit=1.0), bevel=0.01)
            tx, ty = along(end(4.6))
            self.text("LIFT", tx, ty - (width / 2 - 0.3) if horiz else ty, 2.45, 0.3, "#2b2f33", rz=0 if horiz else math.pi / 2)
        kind = b["kind"]
        dx_, dy_ = along(L - 3.0 if not near_start else 3.0)
        if kind == "hospital":
            # Reception by the entrance: a long desk with screens, a waiting area, and the cross on the floor.
            desk, top = m("#2f7f8a", rough=0.4), m("#f4f4f2", rough=0.3)
            B.box(dx_, dy_, 0.0, (3.2 if horiz else 0.7), (0.7 if horiz else 3.2), 1.05, desk, bevel=0.03)
            B.box(dx_, dy_, 1.05, (3.4 if horiz else 0.85), (0.85 if horiz else 3.4), 0.06, top, bevel=0.01)
            for k in (-0.9, 0.9):
                B.box(dx_ + (k if horiz else 0), dy_ + (0 if horiz else k), 1.11, 0.45, 0.06, 0.32, m("#151515", rough=0.2), bevel=0)
            self.text("RECEPTION", dx_, dy_ + (0.4 if horiz else 0), 1.35, 0.28, "#ffffff", rz=0 if horiz else math.pi / 2, emit=0.6)
            for k in range(6):                                              # waiting chairs
                wx, wy = along(L - 6.0 - k * 0.6 if not near_start else 6.0 + k * 0.6)
                o = width / 2 - 0.5
                B.box(wx, wy + (o if horiz else 0), 0.0, 0.5, 0.5, 0.45, m("#3d6f8a", rough=0.6), bevel=0.02)
                B.box(wx, wy + (o + 0.22 if horiz else 0), 0.0, 0.5, 0.06, 0.9, m("#3d6f8a", rough=0.6), bevel=0.01)
            cx_, cy_ = along(L / 2)
            self.red_cross(cx_, cy_, 0.07, min(2.0, width * 0.6), flat=True)
        elif kind == "apartment":
            for k in range(8):                                              # the residents' mailboxes
                B.box(dx_ + (k * 0.32 - 1.1 if horiz else 0), dy_ + (width / 2 - 0.15 if horiz else 0), 1.0,
                      0.3, 0.2, 0.4, m("#8a8f94", metal=0.6, rough=0.35), bevel=0.01)
        elif kind == "barracks":
            for k in range(int(L / 1.2)):                                   # lockers down the aisle
                lx, ly = along(1.0 + k * 1.2)
                B.box(lx, ly + (width / 2 - 0.3 if horiz else 0), 0.0, 0.55, 0.5, 1.9, m("#5a6b3a", metal=0.4, rough=0.5), bevel=0.01)
        elif kind == "hq":
            mx, my = along(L / 2)                                           # ops table with the county map
            B.box(mx, my, 0.0, 2.4, 1.4, 0.85, m("#5a4632", "planks"), bevel=0.02)
            B.box(mx, my, 0.85, 2.3, 1.3, 0.02, m("#c9c09a", rough=0.8), bevel=0)
            B.cyl(mx + 1.6, my, 0.0, 0.03, 2.4, m("#c0c4c8", metal=0.8), 6)
            B.box(mx + 1.9, my, 1.8, 0.6, 0.02, 0.4, m("#2a3d7a", rough=0.8), bevel=0)

    def interior(self, b, F):
        wall_paint = self.m(self.R.choice(PAL["wallpaint"]), rough=0.9)
        self.B.box(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, -0.01, b["w"], b["h"], 0.06, self.m("#b9b4aa", "concrete"), bevel=0)
        for room in b["rooms"]:
            self.floor(room["x"], room["y"], room["w"], room["h"], room["type"])
            self.furnish(room, room["type"], F.rot)
        for p in b["partitions"]:
            horiz = p["y0"] == p["y1"]
            a, c = (p["x0"], p["x1"]) if horiz else (p["y0"], p["y1"])
            cuts = [a]
            for g in sorted(p["gaps"]):
                cuts += [g - 0.1, g + 1.1]
            cuts.append(c + 1)
            for i in range(0, len(cuts) - 1, 2):
                s0, s1 = cuts[i], cuts[i + 1]
                if s1 - s0 < 0.05:
                    continue
                if horiz:
                    self.B.box((s0 + s1) / 2, p["y0"] + 0.5, 0.0, s1 - s0, 0.14, 1.15, wall_paint, bevel=0.01)
                else:
                    self.B.box(p["x0"] + 0.5, (s0 + s1) / 2, 0.0, 0.14, s1 - s0, 1.15, wall_paint, bevel=0.01)
        self.building_core(b)

    # ---------- houses
    def walls_z(self, F, z0, height, ext, intr, cut_h=None, doors=()):
        """walls() raised onto a foundation."""
        B = self.B
        saved = B.box

        def raised(x, y, z, *a, **k):
            return saved(x, y, z + z0, *a, **k)
        B.box = raised
        try:
            self.walls(F, height, ext, intr, cut_h, doors)
        finally:
            B.box = saved

    def interior_z(self, b, F, z0):
        B = self.B
        saved = B.box

        def raised(x, y, z, *a, **k):
            return saved(x, y, z + z0, *a, **k)
        sc, si = B.cyl, B.ico
        B.box = raised
        B.cyl = lambda x, y, z, *a, **k: sc(x, y, z + z0, *a, **k)
        B.ico = lambda x, y, z, *a, **k: si(x, y, z + z0, *a, **k)
        try:
            self.interior(b, F)
        finally:
            B.box, B.cyl, B.ico = saved, sc, si

    def yard(self, b, lot, F):
        R, B, m = self.R, self.B, self.m
        if lot is None:
            return
        conc = m("#bdb8ad", "concrete")
        # Driveway + garage.
        if lot.get("garage"):
            g = lot["garage"]
            gF = Frame({**g, "face": lot["face"]})
            gside = m(R.choice(PAL["siding"]), "siding")
            gx, gy = g["x"] + g["w"] / 2, g["y"] + g["h"] / 2
            B.box(gx, gy, 0, g["w"], g["h"], 2.7, gside, bevel=0.03)
            self.garage_door(gF, g["w"], 0.05, R.choice(["#f1efe9", "#e6e0d2", "#5a4a3e", "#2f3236"]))
            self.gable_roof(gF, 2.7, 1.0, 0.3, m(R.choice(PAL["roof"]), "shingle"), along="y", wall=gside)
            if self.R.random() < 0.6 and not self.damage.get("sim_cars"):
                cx_, cy_ = gF.p(g["w"] / 2, -3.5)
                self.vehicle(cx_, cy_, math.pi / 2 if lot["face"] == "S" else -math.pi / 2, R.choice(["suv", "sedan", "pickup", "minivan", "hatch", "wagon", "coupe"]))
            if g["w"] >= 7 and R.random() < 0.5 and not self.damage.get("sim_cars"):
                cx_, cy_ = gF.p(g["w"] * 0.75, -3.5)
                self.vehicle(cx_, cy_, math.pi / 2 if lot["face"] == "S" else -math.pi / 2)
            if R.random() < 0.3:                                       # basketball hoop over the garage
                hx_, hy_ = gF.p(g["w"] / 2, -0.15)
                B.box(hx_, hy_, 2.9, 1.1, 0.05, 0.75, m("#f4f4f2", rough=0.4), bevel=0.01)
                B.cyl(hx_, hy_ - (0.3 if lot["face"] == "S" else -0.3), 2.95, 0.23, 0.03, m("#e25822", metal=0.5), 12)
            for k in range(2):                                     # bins
                bx_, by_ = gF.p(-0.6 if k else g["w"] + 0.6, 0.8)
                B.box(bx_, by_, 0, 0.6, 0.7, 1.05, m(["#2f5a3a", "#3a4a6a"][k], rough=0.5), bevel=0.04)
        if lot.get("driveway"):
            d = lot["driveway"]
            B.box(d["x"] + d["w"] / 2, d["y"] + d["h"] / 2, -0.01, d["w"], d["h"], 0.05, conc, bevel=0)
        # Front walks: paver path from each front door to the sidewalk.
        paths = lot.get("paths") or ([lot["path"]] if lot.get("path") else [])
        for p in paths:
            B.box(p["x"] + 0.5, p["y"] + p["h"] / 2, -0.01, 1.2, p["h"], 0.06, m("#b9ab94", "tile", alt="#ad9f88", scale=1.5), bevel=0.01)
        p = paths[0] if paths else {"x": lot["x"] + 2, "y": lot["y"], "h": 1}
        # Flower beds along the front wall, bushes at the corners.
        mulch = m("#4a3526", "plain")
        bx_, by_ = F.p(F.w / 2, -0.7)
        if F.rot == 0:
            B.box(bx_ - F.w * 0.3, by_, -0.01, F.w * 0.3, 0.9, 0.06, mulch, bevel=0)
            B.box(bx_ + F.w * 0.3, by_, -0.01, F.w * 0.3, 0.9, 0.06, mulch, bevel=0)
        for k in range(R.randint(3, 6)):
            lx = R.choice([R.uniform(0.4, F.w * 0.35), R.uniform(F.w * 0.65, F.w - 0.4)])
            x_, y_ = F.p(lx, -0.7)
            self.bush(x_, y_, R.uniform(0.35, 0.6), flowers=R.random() < 0.6)
        # Mailbox at the curb.
        mx_, my_ = (p["x"] + 1.3, lot["y"] + 0.4) if lot["face"] == "S" else (p["x"] + 1.3, lot["y"] + lot["h"] - 0.4)
        B.box(mx_, my_, 0, 0.1, 0.1, 1.1, m("#6b5440"))
        B.box(mx_, my_, 1.1, 0.25, 0.5, 0.25, m(R.choice(["#2b2b2b", "#c0c0c0", "#8b2e2a"]), metal=0.5, rough=0.4), bevel=0.05)
        # Backyard: privacy fence + a few props.
        ly0, ly1 = (lot["y"], lot["y"] + lot["h"])
        back_y = ly1 - 0.2 if lot["face"] == "S" else ly0 + 0.2
        mid_y = b["y"] + b["h"] + 0.6 if lot["face"] == "S" else b["y"] - 0.6
        fence = m(R.choice(["#b89b78", "#c9b394", "#a88a68", "#efebe2"]), "vboards", scale=3.0)
        fh = 1.35
        B.box(lot["x"] + lot["w"] / 2, back_y, 0, lot["w"], 0.06, fh, fence, bevel=0.01)
        for fx in (lot["x"] + 0.1, lot["x"] + lot["w"] - 0.1):
            B.box(fx, (back_y + mid_y) / 2, 0, 0.06, abs(back_y - mid_y), fh, fence, bevel=0.01)
            n_ = int(abs(back_y - mid_y) / 2.4)
            for k in range(n_ + 1):                                    # posts
                B.box(fx, min(back_y, mid_y) + k * abs(back_y - mid_y) / max(1, n_), 0, 0.12, 0.12, fh + 0.1, fence, bevel=0.01)
        yard_c = (lot["x"] + lot["w"] / 2, (back_y + mid_y) / 2)
        props = R.sample(["shed", "swing", "patio", "tramp", "bbq", "garden", "tree", "tree", "pool", "line"], 3)
        for k, pr in enumerate(props):
            x_ = lot["x"] + (k + 0.5) * lot["w"] / 3 + R.uniform(-1, 1)
            if lot.get("bunker") is not None:
                bk = self.plan["buildings"][lot["bunker"]]
                if bk["x"] - 2 <= x_ <= bk["x"] + bk["w"] + 2:
                    continue                                                     # the hatch needs clear ground
            y_ = yard_c[1] + R.uniform(-2, 2)
            if pr == "shed":
                B.box(x_, y_, 0, 2.4, 2.0, 2.1, m(R.choice(PAL["siding"]), "vboards"))
                self.gable_roof(Frame({"x": x_ - 1.2, "y": y_ - 1.0, "w": 2.4, "h": 2.0, "face": "S"}), 2.1, 0.7, 0.15,
                                m(R.choice(PAL["roof"]), "shingle"))
            elif pr == "swing":
                metal = m("#c0392b", metal=0.4, rough=0.4)
                for sx in (-1.4, 1.4):
                    B.box(x_ + sx, y_, 0, 0.08, 0.9, 2.2, metal)
                B.box(x_, y_, 2.2, 2.9, 0.08, 0.08, metal)
                for sx in (-0.6, 0.6):
                    B.box(x_ + sx, y_, 0.45, 0.45, 0.18, 0.05, m("#222222"))
            elif pr == "patio":
                B.box(x_, y_, -0.01, 3.4, 3.4, 0.08, m("#b8a890", "stone"), bevel=0)
                B.cyl(x_, y_, 0.08, 0.55, 0.72, m("#f2f2f2", rough=0.4), 12)
                B.cyl(x_, y_, 0.08, 0.03, 2.2, m("#888888", metal=0.6), 6)
                B.cyl(x_, y_, 2.1, 1.3, 0.25, m(R.choice(["#c0392b", "#2e86ab", "#f39c12", "#27ae60"]), rough=0.8), 8, r2=0.05)
            elif pr == "tramp":
                B.cyl(x_, y_, 0, 1.8, 0.75, m("#2a2a2a", rough=0.6), 16)
                B.cyl(x_, y_, 0.75, 1.75, 0.02, m("#1b6fae", rough=0.6), 16)
            elif pr == "bbq":
                B.cyl(x_, y_, 0.0, 0.05, 0.75, m("#333333"), 6)
                B.ico(x_, y_, 0.9, 0.32, m("#1d1d1d", rough=0.4, metal=0.4), 1)
            elif pr == "garden":
                for r_ in range(3):
                    B.box(x_, y_ - 1 + r_ * 1.0, 0, 2.8, 0.7, 0.3, m("#6a4a2e", "planks"))
                    for c_ in range(5):
                        self.B.ico(x_ - 1.1 + c_ * 0.55, y_ - 1 + r_ * 1.0, 0.45, 0.2, m(R.choice(["#4f8a3a", "#6aa84f", "#d35400"])), 0)
            elif pr == "pool":
                B.cyl(x_, y_, 0, 1.6, 0.6, m("#e0e6ea", rough=0.3), 16)
                B.cyl(x_, y_, 0.55, 1.5, 0.03, m("#4fb3d9", "water"), 16)
            elif pr == "line":
                for sx in (-2.0, 2.0):
                    B.box(x_ + sx, y_, 0, 0.06, 0.06, 1.9, m("#888888", metal=0.6))
                B.box(x_, y_, 1.85, 4.0, 0.02, 0.02, m("#dddddd"))
                for k2 in range(4):
                    B.box(x_ - 1.4 + k2 * 0.9, y_, 1.3, 0.6, 0.02, 0.55, m(R.choice(PAL["cloth"]), rough=0.95), bevel=0)
            else:
                self.tree(x_, y_, R.uniform(0.9, 1.3))

    # ---------- commercial / civic
    def storefront(self, b):
        R, B, m = self.R, self.B, self.m
        F = Frame(b)
        lod = self.lod(b["x"], b["y"], b["w"], b["h"])
        if lod == 0:
            return
        floors = R.choice([2, 2, 2, 3])
        H1 = 3.6
        height = H1 * floors
        facade_kind = R.choice(["brick", "brick", "stucco", "paint"])
        facade = m(R.choice(PAL["brick"]), "brick") if facade_kind == "brick" else \
            m(R.choice(PAL["stucco"]), "plain") if facade_kind == "stucco" else m(R.choice(PAL["storefront"]), "siding", scale=0.8)
        cut = b["id"] in self.cut
        if lod == 1:
            B.box(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, 0, b["w"], b["h"], height, facade)
            return
        door_l = [(F.local(d["x"] + 1.0, d["y"])[0], d["role"]) for d in b["doors"]]
        ipaint = m(R.choice(PAL["wallpaint"]), rough=0.9)
        if cut:
            self.walls(F, height, facade, ipaint, cut_h=1.3, doors=door_l)
            self.interior(b, F)
            return
        self.walls(F, height, facade, ipaint, doors=door_l, front=False)
        fx_, fy_ = F.p(F.w / 2, 0.12)                                    # front wall only above the shop windows
        B.box(fx_, fy_, 3.0, F.w, 0.25, height - 3.0, facade, bevel=0.02)
        for e in (0.2, F.w - 0.2):
            px_, py_ = F.p(e, 0.12)
            B.box(px_, py_, 0, 0.4, 0.25, 3.0, facade, bevel=0.02)
        self.interior(b, F)                                               # you can see in through the glass
        ax_, ay_ = F.p(F.w / 2, -1.2)                                 # sidewalk apron up to the shopfront
        B.box(ax_, ay_, -0.01, F.w, 2.6, 0.16, m("#b7b1a5", "tile", alt="#aca698", scale=2.0), bevel=0)
        self.flat_roof(b["x"], b["y"], b["w"], b["h"], height, R.choice([0.5, 0.9, 1.4]))
        trim = m(R.choice(["#e9e4d8", "#d9cfb8", "#c8c2b4"]), "concrete")
        frame = m(R.choice(PAL["storefront"]), rough=0.4)
        glass = m("#29414f", "glass")
        lit = m("#29414f", "glass", alt="lit")
        self.window_mats.append(lit)
        fd = [dl for dl, r_ in door_l if r_ == "front"][0]
        # Ground floor: framed display windows either side of a glass door, kick plate below.
        for (a, c) in ((0.4, fd - 1.0), (fd + 1.0, F.w - 0.4)):
            if c - a < 0.8:
                continue
            gx, gy = F.p((a + c) / 2, -0.12)
            B.box(gx, gy, 0.0, c - a, 0.2, 0.55, frame, bevel=0.02)
            npan = max(1, int((c - a) / 1.6))
            pane = m("#cfe3ea", "pane")
            broken = self.damage.get("broken_panes", set())
            anim = self.damage.get("anim_panes", {})                       # panes that break during this shot
            for k in range(npan):
                p0, p1 = a + k * (c - a) / npan, a + (k + 1) * (c - a) / npan
                X0, _ = F.p(p0, 0); X1, _ = F.p(p1, 0)
                wy = b["y"] if b["face"] == "S" else b["y"] + b["h"] - 1
                hit = any(min(X0, X1) - 0.5 <= bx <= max(X0, X1) + 0.5 and by == wy for bx, by in broken)
                px_, py_ = F.p((p0 + p1) / 2, -0.12)
                later = [tk for (bx, by), tk in anim.items() if min(X0, X1) - 0.5 <= bx <= max(X0, X1) + 0.5 and by == wy]
                if later and not hit:
                    out = F.p(0, -1); base = F.p(0, 0)
                    self.anim_panes.append({"tick": min(later), "x": px_, "y": py_, "w": p1 - p0, "rz": F.rot,
                                            "out": (out[0] - base[0], out[1] - base[1])})
                elif not hit:
                    B.box(px_, py_, 0.55, p1 - p0, 0.04, 2.25, pane, bevel=0)
                else:                                                     # shattered: jagged edges + shards outside
                    for zz in (0.55, 2.6):
                        B.box(px_, py_, zz, p1 - p0, 0.04, 0.18, pane, bevel=0)
                    for _ in range(10):
                        qx, qy = F.p(R.uniform(p0, p1), -R.uniform(0.3, 2.5))
                        B.box(qx, qy, 0.0, R.uniform(0.08, 0.3), R.uniform(0.05, 0.2), 0.01, pane, rz=R.uniform(0, 3), bevel=0)
            for k in range(int((c - a) / 1.6) + 1):
                mx_, my_ = F.p(a + k * (c - a) / max(1, int((c - a) / 1.6)), -0.16)
                B.box(mx_, my_, 0.55, 0.1, 0.12, 2.25, frame, bevel=0.01)
            tx, ty = F.p((a + c) / 2, -0.17)
            B.box(tx, ty, 2.8, c - a + 0.1, 0.16, 0.12, frame, bevel=0.01)
        dx_, dy_ = F.p(fd, -0.12)
        B.box(dx_, dy_, 0, 1.7, 0.12, 2.7, frame, bevel=0.02)
        B.box(dx_, dy_ - (0.03 if F.rot == 0 else -0.03), 0.05, 1.4, 0.1, 2.5, glass, bevel=0)
        # Awning (striped), sign board with the shop's name.
        aw = R.choice(PAL["awning"])
        ax_, ay_ = F.p(F.w / 2, -1.0)
        awm = m(aw[0], "stripes", alt=aw[1], rough=0.8)
        B.prism([(*F.p(0.2, -0.05), 3.4), (*F.p(F.w - 0.2, -0.05), 3.4), (*F.p(F.w - 0.2, -1.8), 2.7), (*F.p(0.2, -1.8), 2.7),
                 (*F.p(0.2, -1.8), 2.45), (*F.p(F.w - 0.2, -1.8), 2.45)], [(0, 1, 2, 3), (3, 2, 5, 4)], awm)
        sx_, sy_ = F.p(F.w / 2, -0.12)
        B.box(sx_, sy_, 3.55, F.w - 0.8, 0.14, 0.85, m("#1f1f1f" if R.random() < 0.5 else "#efe6d0", rough=0.5), bevel=0.02)
        tx, ty = F.p(F.w / 2, -0.26)
        name = (b.get("name") or b["kind"]).upper()
        self.text(name, tx, ty, 3.72, min(0.55, (F.w - 1.4) / max(4, len(name)) * 1.7),
                  "#f2c14e" if R.random() < 0.5 else "#ffffff", rz=F.rot, emit=0.6)
        # Upper floor: three tall windows with lintels; cornice.
        n = max(2, int(F.w / 3.2))
        for k in range(n):
            lx = (k + 0.5) * F.w / n
            self.window(F, lx, 0.0, H1 + 0.9, 1.1, 1.7, -1, None, lit if R.random() < 0.4 else None)
            lx_, ly_ = F.p(lx, -0.18)
            B.box(lx_, ly_, H1 + 2.75, 1.5, 0.22, 0.22, trim, bevel=0.02)
        cx_, cy_ = F.p(F.w / 2, -0.2)
        B.box(cx_, cy_, height - 0.1, F.w, 0.45, 0.4, trim, bevel=0.04)
        B.box(cx_, cy_, H1 - 0.15, F.w, 0.3, 0.25, trim, bevel=0.03)
        # Back: windows on every floor, a lit service door, meters, a downpipe, often a fire escape.
        for fl in range(floors):
            nb = max(1, int(F.w / 3.4))
            for k in range(nb):
                lx = (k + 0.5) * F.w / nb
                bd = [dl for dl, r_ in door_l if r_ == "back"]
                if fl == 0 and bd and abs(lx - bd[0]) < 1.6:
                    continue
                self.window(F, lx, F.d, fl * H1 + 1.0, 0.9, 1.2 if fl else 0.9, 1, None, lit if R.random() < 0.35 else None)
        for dl, role in door_l:
            if role != "back":
                continue
            dx2, dy2 = F.p(dl, F.d + 0.1)
            B.box(dx2, dy2, 0, 1.2, 0.12, 2.3, m("#e9e4d8", "concrete"), bevel=0.02)
            B.box(dx2, dy2 + (0.04 if F.rot == 0 else -0.04), 0, 0.95, 0.1, 2.15, m("#5a5f66", metal=0.5, rough=0.5), bevel=0.02)
            lx2, ly2 = F.p(dl + 0.9, F.d + 0.2)
            pl = m("#ffe0a0")
            self.lamp_mats.append(pl)
            B.box(lx2, ly2, 2.5, 0.2, 0.14, 0.2, pl, bevel=0.01)
        mx2, my2 = F.p(0.8, F.d + 0.15)
        B.box(mx2, my2, 1.0, 0.45, 0.15, 0.6, m("#9aa0a4", metal=0.5, rough=0.4))
        px2, py2 = F.p(F.w - 0.3, F.d + 0.12)
        B.cyl(px2, py2, 0, 0.07, height, m("#7d8288", metal=0.6, rough=0.4), 8)
        if floors > 1 and R.random() < 0.6:
            iron = m("#2b2d30", metal=0.6, rough=0.5)
            fx0 = F.w * R.uniform(0.25, 0.45)
            for fl in range(1, floors):
                z = fl * H1
                cx2, cy2 = F.p(fx0, F.d + 0.75)
                B.box(cx2, cy2, z - 0.1, 3.2, 1.3, 0.08, iron, bevel=0)
                rx2, ry2 = F.p(fx0, F.d + 1.38)
                B.box(rx2, ry2, z, 3.2, 0.05, 1.0, iron, bevel=0)
                for sx in (-1.6, 1.6):
                    ex, ey = F.p(fx0 + sx, F.d + 0.75)
                    B.box(ex, ey, z, 0.05, 1.3, 1.0, iron, bevel=0)
                # Diagonal stair down to the platform below (or to a drop ladder).
                L_ = math.hypot(2.4, H1)
                sx2, sy2 = F.p(fx0 + 0.2, F.d + 0.9)
                o_rz = F.rot
                self.B.box(sx2, sy2, z - H1 / 2 - 0.1, L_, 0.7, 0.08, iron, rz=o_rz, bevel=0) if False else None
                for st_ in range(8):
                    tx2, ty2 = F.p(fx0 - 1.1 + st_ * 0.3, F.d + 0.95)
                    B.box(tx2, ty2, z - (st_ + 1) * H1 / 9, 0.3, 0.7, 0.05, iron, bevel=0)
        bx_, by_ = F.p(F.w * 0.7, F.d + 1.4)
        B.box(bx_, by_, 0, 1.9, 1.3, 1.35, m("#2f5a3a", rough=0.6))

    def big_building(self, b, wall_mat, floors, H1=3.6, band_glass=True, roof="flat"):
        R, B, m = self.R, self.B, self.m
        F = Frame(b)
        lod = self.lod(b["x"], b["y"], b["w"], b["h"])
        if lod == 0:
            return F, 0
        height = floors * H1
        cut = b["id"] in self.cut
        door_l = [(F.local(d["x"] + 1.0, d["y"])[0], d["role"]) for d in b["doors"]]
        if lod == 1:
            B.box(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, 0, b["w"], b["h"], height, wall_mat)
            return F, 1
        ipaint = m("#e6e8e6", rough=0.9)
        if cut:
            self.walls(F, height, wall_mat, ipaint, cut_h=1.3, doors=door_l)
            self.interior(b, F)
            return F, 3
        self.walls(F, height, wall_mat, ipaint, doors=door_l)
        lit = m("#2a3f52", "glass", alt="lit")
        self.window_mats.append(lit)
        glass = m("#2a3f52", "glass")
        trim = m("#d9d6cf", "concrete")
        for fl in range(floors):
            z = fl * H1 + 1.0
            for (ly, out) in ((0.0, -1), (F.d, 1)):
                if band_glass:
                    gx, gy = F.p(F.w / 2, ly + out * 0.13)
                    B.box(gx, gy, z, F.w - 1.2, 0.1, 1.5, lit if R.random() < 0.5 else glass, bevel=0)
                    for k in range(int(F.w / 2.2)):
                        mx_, my_ = F.p(0.6 + k * 2.2, ly + out * 0.18)
                        B.box(mx_, my_, z, 0.12, 0.08, 1.5, trim, bevel=0)
                else:
                    for k in range(int(F.w / 3)):
                        self.window(F, 1.5 + k * 3, ly, z, 1.2, 1.5, out, None, lit if R.random() < 0.4 else None)
            for (lxw, out) in ((0.0, -1), (F.w, 1)):
                for k in range(int(F.d / 3.5)):
                    self.side_window(F, lxw, 1.75 + k * 3.5, z, 1.2, 1.5, out, lit if R.random() < 0.4 else None)
            if fl:
                cx_, cy_ = F.p(F.w / 2, -0.15)
                B.box(cx_, cy_, fl * H1 - 0.15, F.w, 0.25, 0.3, trim, bevel=0.03)
        if roof == "flat":
            self.flat_roof(b["x"], b["y"], b["w"], b["h"], height, 0.8)
        return F, 2

    def school(self, b):
        R, B, m = self.R, self.B, self.m
        F, lod = self.big_building(b, m("#a8573f", "brick"), b.get("floors", 2), 3.8, band_glass=False)
        if lod < 2:
            return
        fd = F.local(b["doors"][0]["x"] + 1, b["doors"][0]["y"])[0]
        if lod == 2:
            for sx in (-2.5, -0.8, 0.8, 2.5):                                   # entrance columns
                px_, py_ = F.p(fd + sx, -2.2)
                B.cyl(px_, py_, 0, 0.3, 4.2, m("#efebe2", "concrete"), 12)
            cx_, cy_ = F.p(fd, -1.2)
            B.box(cx_, cy_, 4.2, 6.6, 2.8, 0.45, m("#efebe2", "concrete"))
            self.text((b.get("name") or "SCHOOL").upper(), cx_, cy_ - (1.45 if F.rot == 0 else -1.45), 4.25, 0.5, "#1f2f4a", rz=F.rot)
            fx_, fy_ = F.p(fd + 7, -6)
            B.cyl(fx_, fy_, 0, 0.07, 9.0, m("#cfd3d6", metal=0.8, rough=0.3), 8)
            B.box(fx_ + 0.8, fy_, 7.6, 1.6, 0.03, 1.0, m("#b22234", rough=0.8), bevel=0)
            for k in range(3):                                                  # buses
                bx_, by_ = F.p(F.w + 8, 6 + k * 3.4)
                self.car(bx_, by_, 0.0 if F.rot == 0 else math.pi, kind="bus")

    def police(self, b):
        R, B, m = self.R, self.B, self.m
        F, lod = self.big_building(b, m("#cdbfa6", "brick", alt="#c2b39a", mortar="#a89a85"), b.get("floors", 2), 3.6, band_glass=False)
        if lod != 2:
            return
        sx_, sy_ = F.p(F.w / 2, -0.25)
        self.text("POLICE", sx_, sy_, 5.4, 0.9, "#1d3d7a", rz=F.rot, emit=0.3)
        for k in range(4):
            cx_, cy_ = F.p(3 + k * 3.0, -5.5)
            self.car(cx_, cy_, math.pi / 2, "#f2f2f2" if k % 2 else "#1b1b1b", "police")

    def church(self, b):
        R, B, m = self.R, self.B, self.m
        F = Frame(b)
        lod = self.lod(b["x"], b["y"], b["w"], b["h"])
        if lod == 0:
            return
        wall = m("#f1efe8", "siding")
        if b["id"] in self.cut:
            self.walls(F, 6.0, wall, m("#efe7d6"), cut_h=1.3, doors=[(F.local(b["doors"][0]["x"] + 1, 0)[0], "front")])
            self.interior(b, F)
            return
        self.walls(F, 6.0, wall, m("#efe7d6"), doors=[(F.local(b["doors"][0]["x"] + 1, 0)[0], "front")])
        self.gable_roof(F, 6.0, F.w * 0.55, 0.5, m("#3d3f44", "shingle"), along="y", wall=wall)
        stained = [m(c, "glass", emit=0.4) for c in ("#c0392b", "#2e86ab", "#f1c40f", "#27ae60")]
        for k in range(int(F.d / 3.5)):
            for (lxw, out) in ((0.0, -1), (F.w, 1)):
                self.side_window(F, lxw, 2.5 + k * 3.5, 1.6, 1.0, 2.8, out, R.choice(stained))
        tx_, ty_ = F.p(F.w / 2, -1.6)                                       # steeple
        B.box(tx_, ty_, 0, 3.4, 3.4, 11.0, wall)
        B.box(tx_, ty_, 11.0, 3.8, 3.8, 0.3, m(PAL["trim"]))
        B.cyl(tx_, ty_, 11.3, 2.2, 7.5, m("#3d3f44", "shingle"), 4, r2=0.05)
        B.box(tx_, ty_, 18.6, 0.12, 0.12, 1.6, m("#d4af37", metal=0.9, rough=0.3))
        B.box(tx_, ty_, 19.3, 0.9, 0.12, 0.12, m("#d4af37", metal=0.9, rough=0.3))
        dx_, dy_ = F.p(F.w / 2, -3.35)
        B.box(dx_, dy_, 0, 1.6, 0.12, 2.6, m("#5a2f1f", "planks"))

    def big_store(self, b):
        R, B, m = self.R, self.B, self.m
        F, lod = self.big_building(b, m("#d9cdb5", "concrete"), 1, 5.5)
        if lod != 2:
            return
        sx_, sy_ = F.p(F.w / 2, -0.3)
        B.box(sx_, sy_, 3.6, F.w * 0.6, 0.2, 1.5, m("#b22d24", rough=0.5))
        self.text((b.get("name") or "STORE").upper(), sx_, sy_ - (0.12 if F.rot == 0 else -0.12), 3.9, 0.9, "#ffffff", rz=F.rot, emit=1.0)
        fd = F.local(b["doors"][0]["x"] + 1, b["doors"][0]["y"])[0]
        gx, gy = F.p(fd, -0.15)
        B.box(gx, gy, 0, 6.0, 0.15, 3.0, m("#2b4258", "glass"), bevel=0)
        for k in range(5):                                                   # carts
            cx_, cy_ = F.p(fd + 4 + k * 0.5, -1.2)
            B.box(cx_, cy_, 0.2, 0.5, 0.9, 0.6, m("#b8bec2", metal=0.7, rough=0.3))

    def farmhouse(self, b):
        self.house(b, None)
        if self.lod(b["x"], b["y"], b["w"], b["h"]) == 2 and b["id"] not in self.cut:
            R = self.R
            for k in range(6):
                self.tree(b["x"] - 4 + R.uniform(-2, 2), b["y"] + k * 3, R.uniform(1.0, 1.5))

    def barn(self, b):
        R, B, m = self.R, self.B, self.m
        F = Frame(b)
        if not self.lod(b["x"], b["y"], b["w"], b["h"]):
            return
        red = m("#9e2b25", "vboards")
        trim = m("#f3efe6", rough=0.5)
        if b["id"] in self.cut:
            self.walls(F, 5.0, red, m("#7a5a3a", "vboards"), cut_h=1.4, doors=[(F.w / 2, "front")])
            for k in range(14):                                               # hay bales
                hx, hy = b["x"] + 2 + (k % 5) * 2.2, b["y"] + 3 + (k // 5) * 1.6
                B.box(hx, hy, 0, 2.0, 1.2, 0.9, m("#d8b45a", "rows", scale=4))
            return
        self.walls(F, 5.0, red, m("#7a5a3a"), doors=[(F.w / 2, "front")])
        # Gambrel roof: two pitches per side.
        x0, x1 = -0.4, F.w + 0.4
        loc = [(x0, 0 - 0.3, 5.0), (x0, F.d + 0.3, 5.0), (x0 + 1.6, -0.3, 7.6), (x0 + 1.6, F.d + 0.3, 7.6),
               (F.w / 2, -0.3, 8.8), (F.w / 2, F.d + 0.3, 8.8), (x1 - 1.6, -0.3, 7.6), (x1 - 1.6, F.d + 0.3, 7.6),
               (x1, -0.3, 5.0), (x1, F.d + 0.3, 5.0)]
        pts = [(*F.p(a, b_), z) for a, b_, z in loc]
        roofm = m("#4a4d52", "shingle")
        self.B.prism(pts, [(0, 2, 3, 1), (2, 4, 5, 3), (4, 6, 7, 5), (6, 8, 9, 7), (0, 2, 4, 6, 8), (1, 3, 5, 7, 9)], roofm)
        dx_, dy_ = F.p(F.w / 2, -0.15)
        B.box(dx_, dy_, 0, 4.2, 0.12, 3.6, m("#8c241f", "vboards"), bevel=0.02)
        for s in (-1, 1):                                                     # white X braces
            B.box(dx_, dy_ - 0.02, 1.8, 0.16, 0.06, 4.8, trim, rz=F.rot + s * 0.72, bevel=0)
        B.box(dx_, dy_ - 0.02, 0, 4.3, 0.08, 0.16, trim, bevel=0)
        B.box(dx_, dy_ - 0.02, 3.5, 4.3, 0.08, 0.16, trim, bevel=0)
        sx_, sy_ = F.p(F.w + 3.5, F.d * 0.3)                                  # silo
        B.cyl(sx_, sy_, 0, 2.2, 11.0, m("#b8bcbf", "siding", scale=0.5, metal=0.5, rough=0.4), 16)
        B.ico(sx_, sy_, 11.0, 2.25, m("#9aa0a4", metal=0.6, rough=0.3), 2, sz=0.6)
        for k in range(6):                                                    # hay bales stacked behind the barn
            hx_, hy_ = F.p(1.5 + k * 2.2, F.d + 3.0)
            B.cyl(hx_, hy_, 0, 0.75, 1.2, m("#d8b45a", "rows", scale=4), 14)

    # ---------- everything
    def build(self):
        p = self.plan
        self.ground()
        lots = {l["building"]: l for l in p["lots"]}
        self.features()
        for b in p["buildings"]:
            k = b["kind"]
            if k in ("apartment", "fire", "gas", "motel", "restroom", "coop", "compound", "hq", "barracks", "armory", "motorpool", "bunker"):
                getattr(self, k)(b)
                continue
            if k == "house":
                self.house(b, lots.get(b["id"]))
            elif k == "farmhouse":
                self.farmhouse(b)
            elif k == "barn":
                self.barn(b)
            elif k == "hospital":
                self.hospital(b)
            elif k == "school":
                self.school(b)
            elif k == "police":
                self.police(b)
            elif k == "church":
                self.church(b)
            elif k == "store" and b["w"] > 20:
                self.big_store(b)
            else:
                self.storefront(b)
        # Scatter trees in open ground around the town edge and along the river.
        R = self.R
        for _ in range(900):
            x, y = R.uniform(-80, p["w"] + 80), R.uniform(-80, p["h"] + 80)
            if not (x < 4 or x > p["w"] - 4 or y < 4 or y > p["h"] - 4 or (p["river"][0] - 14 < x < p["river"][0] - 3)):
                continue
            if self.lod(x, y):
                self.tree(x, y, R.uniform(1.0, 1.7), R.choice(["round", "pine", "pine", "tall"]))
        self.grass_tufts()
        for _ in range(60):                                                  # rocks along the river banks
            rx_ = R.choice(p["river"]) + R.uniform(-3, 3)
            ry_ = self.focus[1] + R.uniform(-self.radius, self.radius)
            if self.lod(rx_, ry_) == 2:
                self.rock(rx_, ry_, R.uniform(0.6, 1.6))
        for _ in range(20):
            wx_, wy_ = p["river"][0] - R.uniform(4, 9), self.focus[1] + R.uniform(-self.radius, self.radius)
            if self.lod(wx_, wy_) == 2 and not self.blocked(wx_, wy_):
                self.tree(wx_, wy_, R.uniform(0.9, 1.2), "willow")
        self.apply_damage()
        return self.B.flush()

    def apply_damage(self):
        """What the outbreak leaves behind, from the event log: breached doors, boarded windows, blood."""
        D, B, m, R = self.damage, self.B, self.m, self.R
        board = m("#9c7f5c", "planks", alt="#8a6f4e")
        for b in self.plan["buildings"]:
            if b["kind"] in ("compound", "bunker") or not self.lod(b["x"], b["y"], b["w"], b["h"]) == 2:
                continue
            F = Frame(b)
            if b["id"] in D["barricaded"]:
                for d in b["doors"]:
                    lx, _ = F.local(d["x"] + 0.5, d["y"])
                    ly = -0.25 if d["role"] == "front" else F.d + 0.25
                    for k, rz in enumerate((0.25, -0.2, 0.05)):
                        px, py = F.p(lx, ly)
                        B.box(px, py, 0.6 + k * 0.55, 1.6, 0.06, 0.22, board, rz=F.rot, bevel=0.01)
                n = max(1, int(F.w / 2.6))
                for k in range(n):                                            # boards across the windows
                    px, py = F.p((k + 0.5) * F.w / n, -0.3)
                    for zz in (1.35, 1.8):
                        B.box(px, py, zz, 1.3, 0.05, 0.18, board, rz=F.rot, bevel=0.01)
            if b["id"] in D["breached"]:
                for d in b["doors"]:
                    lx, _ = F.local(d["x"] + 0.5, d["y"])
                    px, py = F.p(lx, -0.35)
                    B.box(px, py, 0.0, 1.0, 0.12, 2.1, m("#121212"), rz=F.rot, bevel=0)       # door torn off: dark hole
                    for _ in range(6):
                        qx, qy = F.p(lx + R.uniform(-1.5, 1.5), -R.uniform(0.6, 2.5))
                        B.box(qx, qy, 0.0, R.uniform(0.2, 0.8), R.uniform(0.1, 0.4), 0.05, board, rz=R.uniform(0, 3), bevel=0)
                    B.box(*F.p(lx, -1.2), 0.005, 2.2, 1.6, 0.01, m("#4a1010", rough=0.5), bevel=0)  # blood on the step
        for (x, y) in D["blood"]:
            if self.lod(x, y) == 2:
                B.cyl(x + R.uniform(-0.3, 0.3), y + R.uniform(-0.3, 0.3), 0.04, R.uniform(0.5, 1.1), 0.01,
                      m(R.choice(["#4a1010", "#5a1414", "#3a0c0c"]), rough=0.4), 10)


def shade_hex(mat):
    """Ridge-cap colour from a shingle material name ('shingle_#xxxxxx')."""
    try:
        return shade(mat.name.split("_")[1][:7], 0.75)
    except Exception:
        return "#333333"


# Final class: detailed vehicles, architecture and streets layered over the base builder.
from vehicles import VehiclesMixin  # noqa: E402
from buildings import BuildingsMixin  # noqa: E402
from streets import StreetsMixin  # noqa: E402
from rural import RuralMixin  # noqa: E402


class Town(VehiclesMixin, BuildingsMixin, StreetsMixin, RuralMixin, TownBase):
    pass
