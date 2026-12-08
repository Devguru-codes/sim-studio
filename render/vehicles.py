"""Vehicle library (mixin for assets.Town). Local frame: x forward, y left, z up, origin at the
centre of the footprint on the ground. Every model has its own silhouette: sloped glass
greenhouse, tyres with rims, head/tail lights, grille, bumpers, mirrors, plate, door seams.

Kinds: sedan, hatch, suv, pickup, minivan, coupe, wagon, taxi, police, van, ambulance, firetruck,
schoolbus, semi, garbage, tractor.  state: "ok" | "wreck" (skewed, dark glass, dented) | "burnt".
"""
import math
import mathutils
import bmesh

CAR_COLORS = ["#a93226", "#1f618d", "#e5e8e8", "#2c3e50", "#d4ac0d", "#7b7d7d", "#117a65", "#5d6d7e",
              "#f0f3f4", "#6e2c00", "#1b1b1b", "#8e1b2a", "#2e4a7d", "#b7950b", "#4a5d23", "#c0c4c8"]
TRAFFIC = ["sedan"] * 6 + ["hatch"] * 3 + ["suv"] * 5 + ["pickup"] * 4 + ["minivan"] * 2 + ["coupe", "wagon", "van"]


class VehiclesMixin:
    def car_object(self, name, kind, color, state="ok"):
        """One vehicle as its own objects (built at the origin, nose along +x) under an empty the
        renderer can move: sim-driven cars."""
        import bpy
        from assets import Batch
        keep = self.B
        self.B = Batch(self.coll, name)
        self.vehicle(0.0, 0.0, 0.0, kind, color, state, decay=False)
        objs = self.B.flush()
        self.B = keep
        root = bpy.data.objects.new(name, None)
        self.coll.objects.link(root)
        for o in objs:
            o.parent = root
        return root

    # ---------- low-level parts in vehicle space
    def _vframe(self, x, y, rz, scale=1.0):
        self._VM = mathutils.Matrix.Translation((x, y, 0)) @ mathutils.Matrix.Rotation(rz, 4, "Z") @ \
            mathutils.Matrix.Diagonal((scale, scale, scale, 1))

    def _vbox(self, lx, ly, z, sx, sy, sz, mat, bevel=0.04, rx=0.0):
        bm = self.B._bm(mat)
        M = self._VM @ mathutils.Matrix.Translation((lx, ly, z + sz / 2)) @ mathutils.Matrix.Rotation(rx, 4, "Y") @ \
            mathutils.Matrix.Diagonal((sx, sy, sz, 1))
        r = bmesh.ops.create_cube(bm, size=1.0, matrix=M)
        b = min(bevel, sx * 0.3, sy * 0.3, sz * 0.3)
        if b > 0.004:
            bmesh.ops.bevel(bm, geom=list({e for v in r["verts"] for e in v.link_edges}), offset=b, segments=1,
                            affect="EDGES", clamp_overlap=True)

    def _vprofile(self, pts, y0, y1, mat):
        """Side profile [(x, z), ...] (counter-clockwise) extruded across y0..y1."""
        bm = self.B._bm(mat)
        a = [bm.verts.new(self._VM @ mathutils.Vector((px, y0, pz))) for px, pz in pts]
        b = [bm.verts.new(self._VM @ mathutils.Vector((px, y1, pz))) for px, pz in pts]
        bm.faces.new(a[::-1])
        bm.faces.new(b)
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([a[i], a[j], b[j], b[i]])

    def _vwheel(self, lx, ly, r, w, tire, rim, hub=True):
        bm = self.B._bm(tire)
        M = self._VM @ mathutils.Matrix.Translation((lx, ly, r)) @ mathutils.Matrix.Rotation(math.pi / 2, 4, "X")
        bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=r, radius2=r, depth=w, matrix=M)
        if hub:
            bm2 = self.B._bm(rim)
            side = 1 if ly > 0 else -1
            M2 = self._VM @ mathutils.Matrix.Translation((lx, ly + side * (w / 2 + 0.005), r)) @ mathutils.Matrix.Rotation(math.pi / 2, 4, "X")
            bmesh.ops.create_cone(bm2, cap_ends=True, segments=10, radius1=r * 0.6, radius2=r * 0.55, depth=0.03, matrix=M2)

    def _vlights(self, L, W_, zf, zr, front=True, rear=True, wide=0.32):
        head = self.m("#fbf6e4", emit=0.6, rough=0.2)
        tail = self.m("#c0181a", emit=0.8, rough=0.3)
        for s in (-1, 1):
            if front:
                self._vbox(L / 2 - 0.02, s * (W_ / 2 - 0.28), zf, 0.06, wide, 0.13, head, 0.01)
            if rear:
                self._vbox(-L / 2 + 0.02, s * (W_ / 2 - 0.25), zr, 0.06, wide, 0.12, tail, 0.01)

    def _vcommon(self, L, W_, body_z, body_h, body, glass, wr=0.34, ww=0.24, wheelbase=None, bumpers=True):
        R = self.R
        tire, rim = self.m("#161616", rough=0.8), self.m("#b8bcc0", metal=0.8, rough=0.3)
        wb = wheelbase or L * 0.31
        for lx in (-wb, wb):
            for s in (-1, 1):
                self._vwheel(lx, s * (W_ / 2 - ww / 2 + 0.02), wr, ww, tire, rim)
        dark = self.m("#1e1e1e", rough=0.6)
        if bumpers:
            self._vbox(L / 2 - 0.05, 0, body_z, 0.16, W_ - 0.06, 0.22, dark, 0.05)
            self._vbox(-L / 2 + 0.05, 0, body_z, 0.16, W_ - 0.06, 0.22, dark, 0.05)
        self._vbox(L / 2 - 0.01, 0, body_z + 0.26, 0.05, W_ * 0.42, 0.16, self.m("#111111", rough=0.4), 0.01)   # grille
        plate = self.m("#f2f2ec", rough=0.5)
        self._vbox(L / 2 + 0.03, 0, body_z + 0.05, 0.02, 0.5, 0.12, plate, 0.0)
        self._vbox(-L / 2 - 0.03, 0, body_z + 0.1, 0.02, 0.5, 0.12, plate, 0.0)
        seam = self.m("#2a2a2a")
        for s in (-1, 1):                                                         # door seams + handles
            self._vbox(0.05, s * (W_ / 2 + 0.005), body_z + 0.05, 0.03, 0.01, body_h - 0.1, seam, 0)
            self._vbox(-0.25, s * (W_ / 2 + 0.01), body_z + body_h - 0.18, 0.18, 0.02, 0.04, self.m("#9aa0a4", metal=0.8), 0)

    # ---------- models
    def vehicle(self, x, y, rz, kind=None, color=None, state="ok", decay=True):
        R = self.R
        kind = kind or R.choice(TRAFFIC)
        day = getattr(self, "damage", {}).get("day", 1)
        if decay and state == "ok" and kind in TRAFFIC and day > 1 and R.random() < min(0.45, (day - 1) * 0.08):
            state = "burnt" if R.random() < 0.25 else "wreck"                     # the town decays day by day
        if state not in ("ok", "abandoned") and decay:
            rz += R.uniform(-0.5, 0.5)
        self._vframe(x, y, rz)
        color = color or R.choice(CAR_COLORS)
        if state == "burnt":
            color = "#232120"
        body = self.m(color, rough=0.28 if state == "ok" else 0.75, metal=0.35 if state == "ok" else 0.0)
        glass = self.m("#1b2733", "glass") if state in ("ok", "abandoned") else self.m("#0d0f12", rough=0.6)
        getattr(self, "_v_" + kind)(body, glass, color)
        if state == "abandoned":                                             # left in a hurry: driver's door open
            self._vbox(0.35, 1.3, 0.35, 0.95, 0.07, 0.75, body, 0.03, rx=0.0)
            return
        if state != "ok":                                                     # open door / debris
            self._vbox(0.2, 1.25, 0.35, 1.0, 0.08, 0.8, body, 0.03)
            for _ in range(4):
                self._vbox(R.uniform(-2, 2), R.uniform(-2, 2), 0, R.uniform(0.1, 0.3), R.uniform(0.1, 0.3), 0.03, self.m("#9fb4c0", "glass"), 0)

    def _sedanlike(self, body, glass, L, W_, cabin, roof_h=0.06, wr=0.33, low=0.3, bh=0.62):
        self._vbox(0, 0, low, L, W_, bh, body, 0.16)
        self._vprofile(cabin, -(W_ / 2 - 0.08), W_ / 2 - 0.08, glass)
        xs = [p[0] for p in cabin]
        top = max(p[1] for p in cabin)
        roof = [p for p in cabin if abs(p[1] - top) < 1e-6]
        rx0, rx1 = min(p[0] for p in roof), max(p[0] for p in roof)
        self._vbox((rx0 + rx1) / 2, 0, top - 0.02, rx1 - rx0 + 0.06, W_ - 0.18, roof_h, body, 0.03)
        self._vbox((rx0 + rx1) / 2 - 0.15, 0, low + bh, 0.12, W_ - 0.12, top - low - bh, body, 0.02)   # B-pillar
        for s in (-1, 1):
            self._vbox(max(xs) - 0.2, s * (W_ / 2 + 0.08), low + bh + 0.05, 0.14, 0.14, 0.1, body, 0.03)  # mirrors
        self._vcommon(L, W_, low, bh, body, glass, wr)
        self._vlights(L, W_, low + bh - 0.22, low + bh - 0.2)

    def _v_sedan(self, body, glass, color):
        self._sedanlike(body, glass, 4.7, 1.82, [(-1.55, 0.92), (1.0, 0.92), (0.35, 1.42), (-1.05, 1.42)])

    def _v_wagon(self, body, glass, color):
        self._sedanlike(body, glass, 4.8, 1.82, [(-2.15, 0.92), (1.0, 0.92), (0.35, 1.44), (-2.05, 1.44)])
        for s in (-1, 1):
            self._vbox(-0.6, s * 0.75, 1.47, 2.4, 0.05, 0.05, self.m("#202020"), 0)       # roof rails

    def _v_hatch(self, body, glass, color):
        self._sedanlike(body, glass, 4.05, 1.76, [(-1.9, 0.9), (0.85, 0.9), (0.25, 1.43), (-1.8, 1.43)], wr=0.31)

    def _v_coupe(self, body, glass, color):
        self._sedanlike(body, glass, 4.4, 1.86, [(-1.25, 0.8), (0.75, 0.8), (0.1, 1.2), (-0.75, 1.2)], low=0.24, bh=0.56)
        self._vbox(-2.05, 0, 0.95, 0.3, 1.6, 0.05, body, 0.02)                                # spoiler
        for s in (-1, 1):
            self._vbox(-2.0, s * 0.6, 0.8, 0.08, 0.06, 0.16, body, 0)

    def _v_taxi(self, body, glass, color):
        body = self.m("#f2c12e", rough=0.3, metal=0.2)
        self._v_sedan(body, glass, color)
        self._vbox(-0.4, 0, 1.46, 0.7, 0.3, 0.22, self.m("#fff7d6", emit=1.0), 0.03)
        for s in (-1, 1):
            self._vbox(0.0, s * 0.92, 0.6, 2.6, 0.01, 0.12, self.m("#111111"), 0)               # checker band

    def _v_police(self, body, glass, color):
        black, white = self.m("#121314", rough=0.3, metal=0.3), self.m("#f4f4f2", rough=0.3, metal=0.2)
        self._sedanlike(black, glass, 4.95, 1.88, [(-1.6, 0.95), (1.05, 0.95), (0.4, 1.45), (-1.1, 1.45)])
        for s in (-1, 1):                                                                 # white doors
            self._vbox(-0.15, s * 0.945, 0.38, 1.9, 0.01, 0.55, white, 0)
            self._vbox(-0.2, s * 0.952, 0.62, 0.2, 0.01, 0.2, self.m("#c9a227", metal=0.8, rough=0.3), 0)  # star
        self._vbox(-0.35, 0, 1.47, 0.35, 1.3, 0.12, self.m("#202020"), 0.02)                   # light bar
        self._vbox(-0.35, 0.33, 1.5, 0.28, 0.6, 0.1, self.m("#2050ff", emit=2.5), 0.02)
        self._vbox(-0.35, -0.33, 1.5, 0.28, 0.6, 0.1, self.m("#ff2020", emit=2.5), 0.02)
        self._vbox(2.6, 0, 0.3, 0.12, 1.3, 0.5, self.m("#1a1a1a", metal=0.6), 0.02)             # push bar

    def _v_suv(self, body, glass, color):
        L, W_ = 4.85, 1.95
        self._vbox(0, 0, 0.38, L, W_, 0.72, body, 0.18)
        self._vprofile([(-2.3, 1.1), (1.05, 1.1), (0.6, 1.76), (-2.25, 1.76)], -(W_ / 2 - 0.08), W_ / 2 - 0.08, glass)
        self._vbox(-0.85, 0, 1.73, 2.9, W_ - 0.16, 0.07, body, 0.03)
        for xp in (-0.05, -1.25):
            self._vbox(xp, 0, 1.1, 0.12, W_ - 0.12, 0.64, body, 0.02)
        for s in (-1, 1):
            self._vbox(-0.8, s * 0.78, 1.8, 2.6, 0.05, 0.05, self.m("#1e1e1e"), 0)
            self._vbox(0.9, s * 1.05, 1.15, 0.16, 0.14, 0.12, body, 0.03)
            self._vbox(0, s * (W_ / 2 + 0.01), 0.38, 3.6, 0.02, 0.16, self.m("#2a2a2a"), 0)    # cladding
        self._vcommon(L, W_, 0.38, 0.72, body, glass, 0.4, 0.27)
        self._vlights(L, W_, 0.9, 0.95)

    def _v_pickup(self, body, glass, color):
        L, W_ = 5.5, 1.98
        self._vbox(0.95, 0, 0.42, 3.4 - 1.8, W_, 0.72, body, 0.15)                        # front + hood
        self._vbox(-0.25, 0, 0.42, 1.6, W_, 0.72, body, 0.1)                                 # cab base
        self._vprofile([(-1.0, 1.14), (0.75, 1.14), (0.35, 1.82), (-1.0, 1.82)], -(W_ / 2 - 0.08), W_ / 2 - 0.08, glass)
        self._vbox(-0.3, 0, 1.79, 1.35, W_ - 0.16, 0.07, body, 0.03)
        self._vbox(-0.95, 0, 1.14, 0.12, W_ - 0.12, 0.68, body, 0.02)
        self._vbox(-1.95, 0, 0.42, 2.0, W_, 0.08, self.m("#2a2a2a"), 0.01)                  # bed floor
        for s in (-1, 1):
            self._vbox(-1.95, s * (W_ / 2 - 0.05), 0.42, 2.0, 0.1, 0.62, body, 0.03)
        self._vbox(-2.92, 0, 0.42, 0.1, W_, 0.62, body, 0.03)                                # tailgate
        for s in (-1, 1):
            self._vbox(0.7, s * 1.07, 1.2, 0.16, 0.14, 0.14, body, 0.03)
        self._vcommon(L, W_, 0.42, 0.72, body, glass, 0.42, 0.28, wheelbase=1.75)
        self._vlights(L, W_, 0.95, 0.85)

    def _v_minivan(self, body, glass, color):
        L, W_ = 5.1, 1.96
        self._vbox(0, 0, 0.36, L, W_, 0.66, body, 0.18)
        self._vprofile([(-2.45, 1.02), (1.3, 1.02), (0.35, 1.76), (-2.4, 1.76)], -(W_ / 2 - 0.08), W_ / 2 - 0.08, glass)
        self._vbox(-1.0, 0, 1.73, 2.85, W_ - 0.16, 0.07, body, 0.03)
        for xp in (0.25, -0.75):
            self._vbox(xp, 0, 1.02, 0.14, W_ - 0.12, 0.72, body, 0.02)
        for s in (-1, 1):
            self._vbox(-0.75, s * (W_ / 2 + 0.01), 0.9, 1.6, 0.01, 0.03, self.m("#555555", metal=0.7), 0)   # slider rail
        self._vcommon(L, W_, 0.36, 0.66, body, glass, 0.35, 0.25)
        self._vlights(L, W_, 0.82, 0.9)

    def _v_van(self, body, glass, color):
        L, W_ = 6.4, 2.1
        white = self.m("#f3f3f1", rough=0.4)
        self._vbox(2.4, 0, 0.42, 1.6, W_, 0.75, white, 0.15)                                 # nose
        self._vprofile([(1.55, 1.17), (3.0, 1.17), (2.3, 2.1), (1.55, 2.25)], -(W_ / 2 - 0.08), W_ / 2 - 0.08, glass)
        self._vbox(1.6, 0, 2.05, 0.4, W_, 0.4, white, 0.05)
        self._vbox(-0.9, 0, 0.42, 4.6, W_ + 0.1, 2.3, white, 0.08)                          # box
        for s in (-1, 1):
            self._vbox(-0.9, s * (W_ / 2 + 0.06), 1.2, 4.0, 0.01, 0.5, body, 0)              # company band
        self._vbox(-3.21, 0, 0.6, 0.02, 0.02, 2.0, self.m("#888888"), 0)                    # rear door split
        self._vcommon(L, W_, 0.42, 0.75, white, glass, 0.4, 0.28, wheelbase=2.2)
        self._vlights(L, W_, 0.95, 0.8)

    def _v_ambulance(self, body, glass, color):
        L, W_ = 6.8, 2.3
        white = self.m("#f5f5f3", rough=0.35, metal=0.15)
        red = self.m("#c8201e", rough=0.4)
        self._vbox(2.65, 0, 0.45, 1.5, 2.1, 0.8, white, 0.15)                                # cab nose
        self._vprofile([(1.85, 1.25), (3.2, 1.25), (2.6, 2.15), (1.85, 2.2)], -1.0, 1.0, glass)
        self._vbox(1.85, 0, 2.12, 0.35, 2.1, 0.12, white, 0.03)
        self._vbox(-0.8, 0, 0.45, 4.6, W_, 2.45, white, 0.1)                                # patient module
        for s in (-1, 1):
            self._vbox(-0.8, s * (W_ / 2 + 0.005), 1.15, 4.6, 0.01, 0.28, red, 0)           # red band
            self._vbox(-0.8, s * (W_ / 2 + 0.005), 1.5, 4.6, 0.01, 0.06, self.m("#e08a1e"), 0)
            self._vbox(-1.6, s * (W_ / 2 + 0.01), 1.95, 0.7, 0.01, 0.5, glass, 0)           # side window
            for k, a in enumerate((0, 60, 120)):                                          # star of life
                self._vbox(0.4, s * (W_ / 2 + 0.012), 2.15, 0.12, 0.01, 0.55, self.m("#1f5fbf"), 0, rx=math.radians(a))
        for (lx, ly) in ((1.45, 1.05), (1.45, -1.05), (-3.05, 1.05), (-3.05, -1.05)):         # module corner lights
            self._vbox(lx, ly, 2.75, 0.18, 0.18, 0.18, self.m("#ff2a1a", emit=3.0), 0.02)
        self._vbox(1.9, 0, 2.27, 0.3, 1.4, 0.12, self.m("#ff2a1a", emit=3.0), 0.02)
        self._vbox(-3.11, 0, 0.6, 0.02, 0.02, 2.1, self.m("#888888"), 0)
        self._vcommon(L, W_ - 0.2, 0.45, 0.8, white, glass, 0.42, 0.3, wheelbase=2.4)
        self._vlights(L, W_, 1.0, 1.0)

    def _v_firetruck(self, body, glass, color):
        L, W_ = 10.2, 2.5
        red = self.m("#b3131a", rough=0.3, metal=0.3)
        chrome = self.m("#d8dde0", metal=0.9, rough=0.15)
        self._vbox(3.8, 0, 0.5, 2.6, W_, 2.4, red, 0.12)                                    # cab
        self._vbox(5.07, 0, 1.6, 0.04, W_ - 0.3, 0.9, glass, 0)
        for s in (-1, 1):
            self._vbox(3.8, s * (W_ / 2 + 0.01), 1.7, 1.8, 0.01, 0.7, glass, 0)
        self._vbox(-1.2, 0, 0.5, 7.4, W_, 2.1, red, 0.08)                                   # body
        for k in range(4):                                                                 # roll-up compartments
            for s in (-1, 1):
                self._vbox(-4.2 + k * 1.8, s * (W_ / 2 + 0.01), 0.75, 1.6, 0.01, 1.5, chrome, 0)
        self._vbox(-1.2, 0, 1.35, 7.4, W_ + 0.03, 0.12, self.m("#f2f2f2"), 0)               # white stripe
        for s in (-1, 1):                                                                  # ladder
            self._vbox(-0.8, s * 0.55, 2.75, 8.6, 0.08, 0.14, chrome, 0.01)
        for k in range(18):
            self._vbox(-4.9 + k * 0.48, 0, 2.78, 0.05, 1.1, 0.05, chrome, 0)
        self._vbox(4.4, 0, 2.95, 0.4, 2.0, 0.14, self.m("#ff2020", emit=3.0), 0.02)
        self._vbox(5.15, 0, 0.45, 0.3, W_ + 0.1, 0.4, chrome, 0.05)
        tire, rim = self.m("#161616", rough=0.8), chrome
        for lx in (3.6, -2.6, -3.8):
            for s in (-1, 1):
                self._vwheel(lx, s * (W_ / 2 - 0.15), 0.52, 0.34, tire, rim)
        self._vlights(L, W_, 1.0, 1.0)

    def _v_schoolbus(self, body, glass, color):
        L, W_ = 11.6, 2.5
        yellow = self.m("#f2b705", rough=0.35, metal=0.1)
        black = self.m("#151515")
        self._vbox(5.1, 0, 0.55, 1.5, 2.1, 1.0, yellow, 0.2)                                # hood
        self._vbox(-0.7, 0, 0.55, 10.1, W_, 2.55, yellow, 0.18)                            # body
        for k in range(9):
            for s in (-1, 1):
                self._vbox(3.6 - k * 1.05, s * (W_ / 2 + 0.01), 1.75, 0.85, 0.01, 0.75, glass, 0)
        for s in (-1, 1):
            for zz in (1.0, 1.5, 2.65):
                self._vbox(-0.7, s * (W_ / 2 + 0.012), zz, 10.0, 0.01, 0.07, black, 0)
            self._vbox(3.8, s * (W_ / 2 + 0.12), 1.4, 0.05, 0.4, 0.4, self.m("#c0181a"), 0)  # stop arm
        self._vbox(4.25, 0, 1.75, 0.04, W_ - 0.3, 0.9, glass, 0)
        self._vbox(-0.7, 0, 3.08, 1.0, 1.0, 0.08, self.m("#e0e0e0"), 0.02)
        for (lx, ly) in ((4.2, 1.0), (4.2, -1.0), (-5.7, 1.0), (-5.7, -1.0)):
            self._vbox(lx, ly, 2.95, 0.12, 0.2, 0.15, self.m("#ff8a00", emit=1.5), 0.02)
        tire, rim = self.m("#161616", rough=0.8), self.m("#c0c4c8", metal=0.8)
        for lx in (4.6, -3.2):
            for s in (-1, 1):
                self._vwheel(lx, s * (W_ / 2 - 0.15), 0.5, 0.3, tire, rim)
        self._vlights(L, W_, 1.0, 1.0)

    def _v_semi(self, body, glass, color):
        cab = body
        chrome = self.m("#d8dde0", metal=0.9, rough=0.15)
        self._vbox(7.2, 0, 0.6, 1.8, 2.3, 1.2, cab, 0.2)                                    # hood
        self._vbox(5.3, 0, 0.6, 2.2, 2.45, 2.6, cab, 0.15)                                  # cab + sleeper
        self._vbox(6.42, 0, 2.0, 0.04, 2.1, 0.8, glass, 0)
        for s in (-1, 1):
            self._vbox(5.6, s * 1.25, 0.5, 1.0, 0.45, 0.45, chrome, 0.1)                     # fuel tanks
            self._vbox(4.4, s * 1.1, 2.6, 0.18, 0.18, 1.5, chrome, 0.03)                     # stacks
        self._vbox(8.15, 0, 0.9, 0.06, 1.5, 0.9, chrome, 0.02)                              # grille
        trailer = self.m("#e9e9e6", rough=0.45)
        self._vbox(-3.0, 0, 1.1, 13.4, 2.55, 2.85, trailer, 0.06)
        for s in (-1, 1):
            self._vbox(-3.0, s * 1.285, 2.3, 12.8, 0.01, 0.55, self.m(self.R.choice(["#1f618d", "#a93226", "#117a65"])), 0)
        tire, rim = self.m("#161616", rough=0.8), chrome
        for lx in (7.0, 4.5, 3.4, -7.2, -8.4):
            for s in (-1, 1):
                self._vwheel(lx, s * 1.05, 0.52, 0.3, tire, rim)
        self._vlights(17.0, 2.55, 0.9, 1.2, front=False)
        self._vbox(8.2, 0.85, 1.0, 0.06, 0.3, 0.15, self.m("#fbf6e4", emit=0.6), 0.01)
        self._vbox(8.2, -0.85, 1.0, 0.06, 0.3, 0.15, self.m("#fbf6e4", emit=0.6), 0.01)

    def _v_garbage(self, body, glass, color):
        green = self.m("#2f6b3a", rough=0.4, metal=0.2)
        white = self.m("#ededeb", rough=0.4)
        self._vbox(3.4, 0, 0.5, 2.0, 2.45, 2.3, white, 0.12)
        self._vbox(4.42, 0, 1.6, 0.04, 2.1, 0.8, glass, 0)
        self._vbox(-0.6, 0, 0.6, 6.0, 2.5, 2.7, green, 0.1)
        self._vbox(-4.0, 0, 0.8, 1.2, 2.4, 2.3, green, 0.15)
        tire, rim = self.m("#161616", rough=0.8), self.m("#c0c4c8", metal=0.8)
        for lx in (3.2, -1.8, -2.9):
            for s in (-1, 1):
                self._vwheel(lx, s * 1.08, 0.5, 0.32, tire, rim)
        self._vbox(4.0, 0, 3.0, 0.3, 1.2, 0.12, self.m("#ff9a00", emit=2.0), 0.02)

    def _v_tractor(self, body, glass, color):
        g = self.m(self.R.choice(["#2f7d32", "#b3261e"]), rough=0.4, metal=0.2)
        self._vbox(1.0, 0, 0.75, 2.0, 1.0, 0.9, g, 0.12)
        self._vbox(-0.5, 0, 0.9, 1.4, 1.4, 1.0, g, 0.08)
        for (lx, lz) in ((-0.5, 1.9),):
            for s in (-1, 1):
                for dx in (-0.65, 0.65):
                    self._vbox(lx + dx, s * 0.65, lz, 0.06, 0.06, 1.0, self.m("#222222"), 0)
            self._vbox(lx, 0, lz + 1.0, 1.6, 1.6, 0.08, g, 0.02)
        tire, rim = self.m("#161616", rough=0.9), self.m("#e8c43a", rough=0.4)
        for s in (-1, 1):
            self._vwheel(-0.6, s * 0.95, 0.85, 0.45, tire, rim)
            self._vwheel(1.5, s * 0.75, 0.45, 0.3, tire, rim)
        self._vbox(1.3, 0, 1.6, 0.1, 0.1, 0.8, self.m("#222222"), 0)

    def _v_humvee(self, body, glass, color):
        g = self.m("#5a6234", rough=0.6, metal=0.1)
        L, W_ = 4.6, 2.2
        self._vbox(0, 0, 0.5, L, W_, 0.75, g, 0.12)
        self._vbox(1.55, 0, 1.2, 1.4, W_ - 0.1, 0.15, g, 0.06)                           # flat hood
        self._vprofile([(-1.4, 1.25), (0.85, 1.25), (0.7, 1.85), (-1.4, 1.85)], -(W_ / 2 - 0.12), W_ / 2 - 0.12, glass)
        self._vbox(-0.3, 0, 1.82, 2.3, W_ - 0.15, 0.1, g, 0.04)
        for xp in (-0.3, 0.55):
            self._vbox(xp, 0, 1.25, 0.14, W_ - 0.1, 0.6, g, 0.02)
        self._vbox(-1.9, 0, 1.25, 1.0, W_ - 0.1, 0.25, g, 0.04)                          # rear deck
        self._vbox(-0.3, 0, 1.92, 0.5, 0.5, 0.35, self.m("#3b4026"), 0.04)               # turret ring
        self._vbox(0.2, 0, 2.1, 1.0, 0.08, 0.08, self.m("#1e1e1e"), 0)                  # gun barrel
        tire, rim = self.m("#161616", rough=0.9), self.m("#3b4026")
        for lx in (-1.45, 1.45):
            for s in (-1, 1):
                self._vwheel(lx, s * (W_ / 2 - 0.15), 0.48, 0.38, tire, rim)
        self._vlights(L, W_, 1.0, 1.0)

    def _v_miltruck(self, body, glass, color):
        g = self.m("#5a6234", rough=0.6, metal=0.1)
        canvas = self.m("#6b6a4a", "plain", rough=0.95)
        self._vbox(2.7, 0, 0.7, 2.0, 2.4, 1.3, g, 0.1)
        self._vbox(2.2, 0, 2.0, 1.0, 2.3, 0.9, g, 0.06)
        self._vbox(2.71, 0, 2.15, 0.04, 2.0, 0.6, glass, 0)
        self._vbox(-1.4, 0, 1.0, 5.2, 2.5, 0.5, g, 0.05)                               # cargo bed
        self._vbox(-1.4, 0, 1.5, 5.2, 2.5, 1.8, canvas, 0.35)                          # canvas cover
        tire, rim = self.m("#161616", rough=0.9), self.m("#3b4026")
        for lx in (2.6, -0.8, -2.4):
            for s in (-1, 1):
                self._vwheel(lx, s * 1.08, 0.55, 0.4, tire, rim)
        self._vlights(7.6, 2.5, 1.2, 1.2)
