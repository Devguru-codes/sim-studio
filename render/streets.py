"""Streets, parks and site features (mixin for assets.Town).

Road kinds: highway, main, boulevard, street, alley, county, dirt -- each built differently.
Parks: green (church), courtyard (apartments), sports (diamond, courts, tennis), pond (water, gazebo).
"""
import math
import assets as A


class StreetsMixin:
    def car(self, x, y, rz, color=None, kind="car"):
        k = {"car": None, "bus": "schoolbus", "police": "police", "ambulance": "ambulance", "truck": "pickup"}.get(kind, kind)
        self.vehicle(x, y, rz, k, color)

    # ---------------- roads ----------------
    def road(self, r):
        getattr(self, "_road_" + r["kind"], self._road_street)(r)

    def _span(self, r):
        """(along0, along1, centre, half_width, axis)"""
        if r["axis"] == "x":
            return r["x"], r["x"] + r["w"], r["y"] + r["h"] / 2, r["h"] / 2, "x"
        return r["y"], r["y"] + r["h"], r["x"] + r["w"] / 2, r["w"] / 2, "y"

    def _strip(self, r, off, width, z, h, mat, a0=None, a1=None, bevel=0.0):
        """A strip parallel to the road at lateral offset `off` from its centre line."""
        s0, s1, c, hw, ax = self._span(r)
        z += 0.03                                   # lift all road layers clear of the ground plane (no z-fighting)
        a0 = s0 if a0 is None else a0
        a1 = s1 if a1 is None else a1
        if a1 - a0 <= 0:
            return
        if ax == "x":
            self.B.box((a0 + a1) / 2, c + off, z, a1 - a0, width, h, mat, bevel=bevel)
        else:
            self.B.box(c + off, (a0 + a1) / 2, z, width, a1 - a0, h, mat, bevel=bevel)

    def _dashes(self, r, off, mat, dash=3.0, gap=6.0, width=0.12, solid=False):
        s0, s1, c, hw, ax = self._span(r)
        if solid:
            for a0 in range(int(s0), int(s1), 20):                 # chunk so off-screen parts can be skipped
                a1 = min(s1, a0 + 20)
                pt = (a0, c) if ax == "x" else (c, a0)
                if self.lod(*pt) == 2 and not self._at_cross(r, (a0 + a1) / 2):
                    self._strip(r, off, width, 0.0, 0.006, mat, a0, a1)
            return
        a = s0
        while a < s1:
            pt = (a, c) if ax == "x" else (c, a)
            if self.lod(*pt) == 2 and not self._at_cross(r, a + dash / 2):
                self._strip(r, off, width, 0.0, 0.006, mat, a, min(s1, a + dash))
            a += gap

    def _at_cross(self, r, a):
        """Is position `a` along road r inside a crossing road?"""
        for o in self.plan["roads"]:
            if o is r or o["axis"] == r["axis"]:
                continue
            if r["axis"] == "x":
                if o["x"] - 1 <= a <= o["x"] + o["w"] + 1 and o["y"] <= r["y"] + r["h"] / 2 <= o["y"] + o["h"]:
                    return True
            else:
                if o["y"] - 1 <= a <= o["y"] + o["h"] + 1 and o["x"] <= r["x"] + r["w"] / 2 <= o["x"] + o["w"]:
                    return True
        return False

    def _walks(self, r, walk, paver=False):
        m = self.m
        s0, s1, c, hw, ax = self._span(r)
        mat = m("#b7b1a5", "tile", alt="#aca698", scale=2.0) if paver else m("#a9a49a", "concrete")
        curb = m("#c9c5bb", "concrete")
        for side in (-1, 1):
            self._strip(r, side * (hw - walk / 2), walk, 0.0, 0.15, mat, bevel=0.02)
            self._strip(r, side * (hw - walk), 0.2, 0.0, 0.17, curb, bevel=0.03)

    def _road_street(self, r):
        m = self.m
        s0, s1, c, hw, ax = self._span(r)
        self._strip(r, 0, 2 * hw - 4, -0.02, 0.02, m("#2c2f33", "asphalt"))
        self._walks(r, 2.0)
        if self.R.random() < 0.5:
            self._dashes(r, 0, m("#e2b93b", rough=0.6))
        self._furniture(r, hw, residential=True)

    def _road_main(self, r):
        m = self.m
        s0, s1, c, hw, ax = self._span(r)
        self._strip(r, 0, 2 * hw - 6, -0.02, 0.02, m("#2a2d31", "asphalt"))
        self._walks(r, 3.0, paver=True)
        y_ = m("#e2b93b", rough=0.6)
        w_ = m("#eeeeea", rough=0.6)
        self._dashes(r, -0.14, y_, solid=True)
        self._dashes(r, 0.14, y_, solid=True)
        for side in (-1, 1):
            self._dashes(r, side * 3.0, w_)                                  # lane line
            self._dashes(r, side * (hw - 5.2), w_, 0.12, 6.0, 0.1, solid=True)   # parking lane edge
            a = s0
            while a < s1:                                                     # parking stall ticks
                pt = (a, c) if ax == "x" else (c, a)
                if self.lod(*pt) == 2 and not self._at_cross(r, a):
                    self._strip(r, side * (hw - 4.1), 2.2, 0.0, 0.006, w_, a, a + 0.12)
                    if self.R.random() < 0.45:
                        rz = (0 if side < 0 else math.pi) if ax == "x" else (math.pi / 2 if side > 0 else -math.pi / 2)
                        px, py = ((a + 3, c + side * (hw - 4.1)) if ax == "x" else (c + side * (hw - 4.1), a + 3))
                        self.vehicle(px, py, rz + (math.pi if ax == "x" else 0))
                a += 6.0
        self._furniture(r, hw, residential=False)

    def _road_boulevard(self, r):
        m = self.m
        s0, s1, c, hw, ax = self._span(r)
        self._strip(r, 0, 2 * hw - 4, -0.02, 0.02, m("#2c2f33", "asphalt"))
        self._walks(r, 2.0)
        curb = m("#c9c5bb", "concrete")
        a = s0
        while a < s1:                                                         # planted median, broken at crossings
            a1 = a + 1
            while a1 < s1 and not self._at_cross(r, a1):
                a1 += 1
            if a1 - a > 3:
                pt = (a, c) if ax == "x" else (c, a)
                self._strip(r, 0, 3.0, 0.0, 0.2, curb, a + 1, a1 - 1, bevel=0.03)
                self._strip(r, 0, 2.6, 0.0, 0.24, m("#4f7a32", "grass"), a + 1.2, a1 - 1.2)
                k = a + 4
                while k < a1 - 3:
                    p = (k, c) if ax == "x" else (c, k)
                    if self.lod(*p) == 2:
                        self.tree(*p, self.R.uniform(0.9, 1.2), "round")
                    k += 12
            while a1 < s1 and self._at_cross(r, a1):
                a1 += 1
            a = a1
        w_ = m("#eeeeea", rough=0.6)
        for side in (-1, 1):
            self._dashes(r, side * 4.3, w_)
        self._furniture(r, hw, residential=False)

    def _road_alley(self, r):
        m = self.m
        self._strip(r, 0, r["h"] if r["axis"] == "x" else r["w"], -0.02, 0.04, m("#8e8b84", "concrete"))
        self._strip(r, 0, 0.4, 0.0, 0.02, m("#5d5a55", "concrete"))
        s0, s1, c, hw, ax = self._span(r)
        for a in range(int(s0) + 8, int(s1), 24):
            p = (a, c + hw - 0.5) if ax == "x" else (c + hw - 0.5, a)
            if self.lod(*p) == 2:
                self.power_pole(*p)

    def _road_county(self, r):
        m = self.m
        s0, s1, c, hw, ax = self._span(r)
        self._strip(r, 0, 2 * hw + 2, -0.03, 0.02, m("#8a7e66", "plain"))         # gravel shoulders
        self._strip(r, 0, 2 * hw - 1, -0.02, 0.03, m("#33363a", "asphalt"))
        w_ = m("#eeeeea", rough=0.6)
        for side in (-1, 1):
            self._dashes(r, side * (hw - 0.8), w_, solid=True)
        self._dashes(r, 0, m("#e2b93b", rough=0.6))
        prev = None
        for a in range(int(s0) + 10, int(s1), 35):
            p = (c + hw + 1.5, a) if ax == "y" else (a, c + hw + 1.5)
            if self.lod(*p) == 2:
                top = self.power_pole(*p)
                if prev:
                    self.wire(prev, top, m("#1a1a1a"))
                prev = top

    def _road_dirt(self, r):
        m = self.m
        self._strip(r, 0, (r["h"] if r["axis"] == "x" else r["w"]) + 0.5, -0.02, 0.03, m("#8b6f47", "plain"))
        self._strip(r, 0, 0.6, -0.02, 0.05, m("#5f8a3a", "grass"))

    def _road_highway(self, r):
        m = self.m
        s0, s1, c, hw, ax = self._span(r)
        conc = m("#9c9a93", "concrete", scale=2.0)
        self._strip(r, 0, 2 * hw, -0.03, 0.03, m("#7d7a70", "plain"))              # shoulders
        for side in (-1, 1):
            self._strip(r, side * hw / 2, hw - 1.6, -0.02, 0.03, conc)
            a = s0
            while a < s1:                                                          # slab joints
                p = (a, c) if ax == "x" else (c, a)
                if self.lod(*p) == 2:
                    self._strip(r, side * hw / 2, hw - 1.6, 0.01, 0.003, m("#6f6d66"), a, a + 0.08)
                a += 5
            self._dashes(r, side * hw / 2, m("#f2f2f0", rough=0.6), 3.0, 12.0, 0.15)
            self._dashes(r, side * (hw - 1.0), m("#f2f2f0", rough=0.6), solid=True)
            self._dashes(r, side * 1.0, m("#e2b93b", rough=0.6), solid=True)
        jersey = m("#b5b2aa", "concrete")
        for a0 in range(int(s0), int(s1), 30):
            p = (a0, c) if ax == "x" else (c, a0)
            if self.lod(*p):
                self._strip(r, 0, 0.6, 0.0, 0.85, jersey, a0, min(s1, a0 + 30), bevel=0.1)
                for side in (-1, 1):                                              # guardrails
                    self._strip(r, side * (hw + 0.3), 0.08, 0.5, 0.3, m("#b8bcc0", metal=0.7, rough=0.3), a0, min(s1, a0 + 30))
                    for k in range(0, 30, 4):
                        q = (a0 + k, c + side * (hw + 0.35)) if ax == "x" else (c + side * (hw + 0.35), a0 + k)
                        self.B.box(*q, 0, 0.12, 0.12, 0.8, m("#8a8e92", metal=0.6))
        # Exit sign gantry + traffic.
        gx = self.plan["river"][0] - 60
        if self.lod(gx, c):
            for side in (-1, 1):
                self.B.box(gx, c + side * (hw + 0.8), 0, 0.5, 0.5, 7.2, m("#8a8e92", metal=0.6))
            self.B.box(gx, c, 6.8, 0.4, 2 * hw + 1.6, 0.4, m("#8a8e92", metal=0.6))
            self.B.box(gx - 0.3, c - hw / 2, 5.6, 0.12, 6.0, 2.2, m("#1f6b3a", rough=0.5), bevel=0.04)
            self.text("EXIT 12  GREYWATER", gx - 0.38, c - hw / 2, 6.45, 0.6, "#ffffff", rz=-math.pi / 2, emit=0.2)
        R = self.R
        for _ in range(int((s1 - s0) / 45)):
            a = R.uniform(s0 + 5, s1 - 5)
            side = R.choice([-1, 1])
            lane = side * R.choice([hw * 0.3, hw * 0.7])
            p = (a, c + lane) if ax == "x" else (c + lane, a)
            if self.lod(*p) == 2 and not self.damage.get("sim_cars"):
                self.vehicle(*p, (0 if side < 0 else math.pi), R.choice(["semi", "semi", "sedan", "suv", "pickup", "van"]))

    def _furniture(self, r, hw, residential):
        """Streetlights, trees, poles+wires, benches/bus stops downtown, parked cars on residential streets."""
        m, R = self.m, self.R
        s0, s1, c, _, ax = self._span(r)
        prev = None
        for k, a in enumerate(range(int(s0) + 12, int(s1), 24 if not residential else 30)):
            if self._at_cross(r, a):
                prev = None
                continue
            side = 1 if k % 2 else -1
            lp = (a, c + side * (hw - 0.6)) if ax == "x" else (c + side * (hw - 0.6), a)
            if self.lod(*lp) < 2:
                prev = None
                continue
            toward = (0, -side) if ax == "x" else (-side, 0)
            self.streetlight(*lp, toward)
            if residential:
                pp = (a + 15, c + hw - 0.4) if ax == "x" else (c + hw - 0.4, a + 15)
                top = self.power_pole(*pp)
                if prev:
                    self.wire(prev, top, m("#1a1a1a"))
                prev = top
                for sd in (-1, 1):
                    tp = (a + 7, c + sd * (hw + 1.2)) if ax == "x" else (c + sd * (hw + 1.2), a + 7)
                    if R.random() < 0.6:
                        self.tree(*tp, R.uniform(0.8, 1.1), "round")
                    cp = (a + R.uniform(-8, 8), c + sd * (hw - 3.0)) if ax == "x" else (c + sd * (hw - 3.0), a + R.uniform(-8, 8))
                    if R.random() < 0.3 and not self.damage.get("sim_cars"):
                        rz = (0 if sd < 0 else math.pi) if ax == "x" else (math.pi / 2 if sd > 0 else -math.pi / 2)
                        self.vehicle(*cp, rz)
            else:
                for sd in (-1, 1):                                                # trees in grates, benches, bins
                    tp = (a + 6, c + sd * (hw - 1.4)) if ax == "x" else (c + sd * (hw - 1.4), a + 6)
                    self.B.box(*tp, 0.0, 1.4, 1.4, 0.17, m("#3a3a3a", metal=0.5), bevel=0)
                    self.tree(*tp, 0.85, "round")
                    bp = (a + 12, c + sd * (hw - 1.2)) if ax == "x" else (c + sd * (hw - 1.2), a + 12)
                    rz = 0 if ax == "x" else math.pi / 2
                    self.B.box(*bp, 0.45, 1.8, 0.5, 0.08, m("#2b2d30", metal=0.5), rz)
                    self.B.box(*bp, 0.15, 0.08, 0.08, 0.3, m("#2b2d30", metal=0.5), rz)
                    if k % 3 == 0:
                        cp2 = (a + 18, c + sd * (hw - 1.0)) if ax == "x" else (c + sd * (hw - 1.0), a + 18)
                        self.B.cyl(*cp2, 0.15, 0.3, 0.9, m("#2f5a3a", rough=0.5), 10)
                if k % 4 == 1:                                                     # bus shelter
                    sp = (a + 3, c - (hw - 1.3)) if ax == "x" else (c - (hw - 1.3), a + 3)
                    rz = 0 if ax == "x" else math.pi / 2
                    self.B.box(*sp, 2.4, 3.4, 1.4, 0.1, m("#2b2d30", metal=0.5), rz)
                    self.B.box(*sp, 0.1, 3.2, 0.05, 2.3, m("#a9c4d4", "glass"), rz)
                    self.B.box(*sp, 0.45, 2.4, 0.4, 0.06, m("#7a5a3a", "planks"), rz)

    # ---------------- intersections ----------------
    def intersections(self):
        m, B = self.m, self.B
        white = m("#eeeeea", rough=0.6)
        roads = self.plan["roads"]
        for a in [r for r in roads if r["axis"] == "y"]:
            for b in [r for r in roads if r["axis"] == "x"]:
                cx, cy = a["x"] + a["w"] / 2, b["y"] + b["h"] / 2
                if not (a["y"] <= cy <= a["y"] + a["h"] and b["x"] <= cx <= b["x"] + b["w"]):
                    continue
                if self.lod(cx, cy) < 2 or "dirt" in (a["kind"], b["kind"]):
                    continue
                hwx, hwy = a["w"] / 2, b["h"] / 2
                kind_mat = m("#9c9a93", "concrete", scale=2.0) if "highway" in (a["kind"], b["kind"]) else m("#2c2f33", "asphalt")
                B.box(cx, cy, 0.02, 2 * hwx - 1.0, 2 * hwy - 1.0, 0.025, kind_mat, bevel=0)
                if "alley" in (a["kind"], b["kind"]) or "highway" in (a["kind"], b["kind"]):
                    continue
                for side in (-1, 1):                                               # zebra crossings + stop bars
                    yy = cy + side * (hwy + 1.6)
                    for k in range(-int(hwx) + 2, int(hwx) - 1):
                        B.box(cx + k + 0.25, yy, 0.03, 0.5, 2.6, 0.012, white, bevel=0)
                    xx = cx + side * (hwx + 1.6)
                    for k in range(-int(hwy) + 2, int(hwy) - 1):
                        B.box(xx, cy + k + 0.25, 0.03, 2.6, 0.5, 0.012, white, bevel=0)
                major = {a["kind"], b["kind"]} & {"main", "boulevard"}
                if major:
                    for (sx, sy, dx, dy) in ((1, 1, -1, 0), (-1, -1, 1, 0)):            # mast-arm signals
                        px, py = cx + sx * (hwx - 0.8), cy + sy * (hwy - 0.8)
                        self.signal(px, py, dx, dy, 2 * hwx * 0.6)
                    for (sx, sy, dx, dy) in ((-1, 1, 0, -1), (1, -1, 0, 1)):
                        px, py = cx + sx * (hwx - 0.8), cy + sy * (hwy - 0.8)
                        self.signal(px, py, dx, dy, 2 * hwy * 0.6)
                else:
                    sx_, sy_ = cx + hwx + 0.6, cy - hwy - 0.6                       # stop sign
                    B.cyl(sx_, sy_, 0, 0.04, 2.3, m("#8a8a8a", metal=0.6, rough=0.4), 6)
                    B.cyl(sx_, sy_ - 0.03, 2.3, 0.32, 0.04, m("#b22222", rough=0.5), 8)
                    B.box(sx_, sy_, 2.85, 0.9, 0.04, 0.18, m("#1f6b3a"), bevel=0)       # street name blade
                hx, hy = cx - hwx - 0.6, cy + hwy + 0.6                                # hydrant
                B.cyl(hx, hy, 0, 0.14, 0.6, m("#c0392b", rough=0.4), 8)
                B.ico(hx, hy, 0.62, 0.15, m("#c0392b", rough=0.4), 1)
                B.cyl(cx + 2.5, cy + 2.5, 0.0, 0.35, 0.012, m("#3a3a3a", metal=0.5), 12)   # manhole

    def signal(self, x, y, dx, dy, reach):
        m, B = self.m, self.B
        pole = m("#3a3d42", metal=0.6, rough=0.4)
        B.cyl(x, y, 0, 0.14, 6.2, pole, 10)
        ex, ey = x + dx * reach, y + dy * reach
        B.box((x + ex) / 2, (y + ey) / 2, 6.0, abs(ex - x) + 0.12, abs(ey - y) + 0.12, 0.14, pole, bevel=0)
        for k, f in enumerate((0.55, 1.0)):
            hx, hy = x + dx * reach * f, y + dy * reach * f
            B.box(hx, hy, 4.9, 0.36, 0.36, 1.05, m("#1c1c1c"), bevel=0.03)
            for j, col in enumerate(("#ff3b30", "#ffcc00", "#34c759")):
                lm = m(col, emit=2.5 if j == (k + 2) % 3 else 0.2, rough=0.3)
                B.box(hx + (0.19 if dy else 0), hy + (0.19 if dx else 0), 5.62 - j * 0.32, 0.04 if dy else 0.22, 0.22 if dy else 0.04, 0.22, lm, bevel=0)

    # ---------------- parks and features ----------------
    def park(self, pk):
        kind = pk.get("kind", "green")
        x, y, w, h = pk["x"], pk["y"], pk["w"], pk["h"]
        if not self.lod(x, y, w, h):
            return
        if kind == "green":
            return A.TownBase.park(self, pk)
        m, B, R = self.m, self.B, self.R
        B.box(x + w / 2, y + h / 2, -0.03, w, h, 0.05, m("#55893c", "grass"), bevel=0)
        path = m("#c9b896", "concrete")
        if kind == "courtyard":
            B.box(x + w / 2, y + h / 2, 0.0, w - 4, 1.6, 0.04, path, bevel=0)
            for k in range(int(w / 12)):
                self.tree(x + 6 + k * 12, y + h / 2 + R.choice([-3, 3]), R.uniform(0.9, 1.2))
                B.box(x + 10 + k * 12, y + h / 2 + 1.4, 0.45, 1.8, 0.5, 0.08, m("#7a5a3a", "planks"))
            px, py = x + w - 10, y + h / 2
            B.box(px, py, -0.01, 8, max(2, h - 2), 0.04, m("#3f6fa0", "plain"), bevel=0)           # rubber play surface
            B.box(px, py, 0, 2.0, 2.0, 1.4, m("#f39c12", rough=0.4))
            B.box(px + 1.6, py, 0, 0.8, 2.4, 0.1, m("#2e86ab", rough=0.4))
        elif kind == "pond":
            for p in self.plan.get("ponds", []):
                if x <= p["x"] < x + w and y <= p["y"] < y + h:
                    self.pond(p)
            ring = 5
            B.box(x + w / 2, y + ring, 0.0, w - 8, 2.0, 0.04, path, bevel=0)
            B.box(x + w / 2, y + h - ring, 0.0, w - 8, 2.0, 0.04, path, bevel=0)
            B.box(x + ring, y + h / 2, 0.0, 2.0, h - 8, 0.04, path, bevel=0)
            B.box(x + w - ring, y + h / 2, 0.0, 2.0, h - 8, 0.04, path, bevel=0)
            for k in range(8):
                bx = x + 12 + k * (w - 24) / 7
                B.box(bx, y + ring + 1.6, 0.45, 1.8, 0.5, 0.08, m("#7a5a3a", "planks"))
                B.box(bx, y + ring + 1.85, 0.45, 1.8, 0.08, 0.5, m("#7a5a3a", "planks"))
        elif kind == "sports":
            for pth in ((x + w / 2, y + h - 3, w - 6, 2.0), (x + w - 3, y + h / 2, 2.0, h - 6)):
                B.box(pth[0], pth[1], 0.0, pth[2], pth[3], 0.04, path, bevel=0)

    def pond(self, p):
        m, B, R = self.m, self.B, self.R
        x, y, w, h = p["x"], p["y"], p["w"], p["h"]
        B.box(x + w / 2, y + h / 2, -0.06, w, h, 0.1, m("#2f6f7f", "water"), bevel=0)
        stone = m("#9a958a", "stone")
        for (cx, cy, sx, sy) in ((x + w / 2, y, w + 1, 0.8), (x + w / 2, y + h, w + 1, 0.8), (x, y + h / 2, 0.8, h + 1), (x + w, y + h / 2, 0.8, h + 1)):
            B.box(cx, cy, -0.05, sx, sy, 0.25, stone, bevel=0.05)
        for _ in range(int((w + h) * 1.2)):                                         # reeds along edges
            side = R.randrange(4)
            px = x + R.uniform(0, w) if side < 2 else (x + 0.8 if side == 2 else x + w - 0.8)
            py = (y + 0.8 if side == 0 else y + h - 0.8) if side < 2 else y + R.uniform(0, h)
            B.cyl(px, py, 0, 0.03, R.uniform(0.6, 1.2), m(R.choice(["#6b8a3a", "#8a9a4a"])), 4)
        bx = x + w * 0.65                                                           # footbridge
        B.box(bx, y + h / 2, 0.2, 2.2, h + 3, 0.15, m("#8a6a48", "planks"), bevel=0.02)
        for s in (-1.05, 1.05):
            B.box(bx + s, y + h / 2, 0.35, 0.08, h + 3, 0.9, m("#6b4a2e"), bevel=0.01)
        for _ in range(5):                                                         # ducks
            B.ico(R.uniform(x + 2, x + w - 2), R.uniform(y + 2, y + h - 2), 0.05, 0.18, m("#f4f4f2"), 0, sz=0.6)

    def features(self):
        for f in self.plan.get("features", []):
            k = f["kind"]
            if k == "fuel_canopy":
                self.fuel_canopy(f)
            elif k == "pylon":
                self.pylon(f)
            elif k == "diamond":
                self.diamond(f)
            elif k == "courts":
                self.courts(f)
            elif k == "tennis":
                self.tennis(f)
            elif k == "gazebo":
                self.gazebo(f)
            elif k == "soundwall":
                self.soundwall(f)
            elif k == "dropoff":
                self.dropoff(f)
            elif k in ("silo", "chickenrun", "pasture", "forest", "guardtower", "helipad_ground", "motorpool_vehicles", "flagpole"):
                getattr(self, k)(f)

    def diamond(self, f):
        m, B = self.m, self.B
        x, y, s = f["x"], f["y"], f["w"]
        if not self.lod(x, y, s, s):
            return
        B.box(x + s / 2, y + s / 2, -0.02, s, s, 0.05, m("#5f9444", "rows", scale=0.15), bevel=0)   # mown stripes
        dirt = m("#b9875a", "plain")
        hx, hy = x + 4, y + 4                                                        # home plate corner
        B.prism([(hx - 2, hy - 2, 0.04), (hx + 24, hy - 2, 0.04), (hx + 24, hy + 6, 0.04), (hx + 6, hy + 24, 0.04), (hx - 2, hy + 24, 0.04)],
                [(0, 1, 2, 3, 4)], dirt)
        B.prism([(hx + 3, hy + 3, 0.045), (hx + 17, hy + 3, 0.045), (hx + 17, hy + 17, 0.045), (hx + 3, hy + 17, 0.045)], [(0, 1, 2, 3)],
                m("#5f9444", "grass"))
        white = m("#f4f4f2", rough=0.6)
        for bx, by in ((hx + 19, hy + 1), (hx + 19, hy + 19), (hx + 1, hy + 19)):
            B.box(bx, by, 0.05, 0.4, 0.4, 0.08, white, bevel=0.02)
        B.cyl(hx + 10, hy + 10, 0.0, 1.5, 0.25, dirt, 16)                             # mound
        B.box(hx + s / 2 - 4, hy - 0.5, 0.05, s - 4, 0.1, 0.01, white, bevel=0)        # foul lines
        B.box(hx - 0.5, hy + s / 2 - 4, 0.05, 0.1, s - 4, 0.01, white, bevel=0)
        fence = m("#9aa0a4", metal=0.6, rough=0.4)
        for (cx, cy, sx, sy) in ((hx - 3, hy + 1, 0.06, 8), (hx + 1, hy - 3, 8, 0.06)):   # backstop
            B.box(cx, cy, 0, sx, sy, 4.0, fence, bevel=0)
        for k in range(4):                                                            # bleachers
            B.box(hx + 12, hy - 5 - k * 0.6, k * 0.4, 8, 0.6, 0.4, m("#b8bcc0", metal=0.6), bevel=0.01)

    def courts(self, f):
        m, B = self.m, self.B
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.01, w, h, 0.05, m("#2f6b8a", "plain"), bevel=0)
        for k in range(2):
            cx0 = x + 1 + k * w / 2
            B.box(cx0 + w / 4 - 0.5, y + h / 2, 0.04, w / 2 - 2, h - 2, 0.01, m("#c46a3a", "plain"), bevel=0)
            for side in (-1, 1):
                hx = cx0 + w / 4 - 0.5 + side * (w / 4 - 1.8)
                B.cyl(hx - side * 0.8, y + h / 2, 0, 0.08, 3.4, m("#3a3d42", metal=0.6), 8)
                B.box(hx - side * 0.3, y + h / 2, 3.2, 0.06, 1.8, 1.05, m("#f4f4f2", rough=0.4), bevel=0.01)
                B.cyl(hx, y + h / 2, 3.05, 0.25, 0.03, m("#e25822", metal=0.5), 12)

    def tennis(self, f):
        m, B = self.m, self.B
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.01, w, h, 0.05, m("#3f7d4a", "plain"), bevel=0)
        B.box(x + w / 2, y + h / 2, 0.04, w - 6, h - 6, 0.01, m("#2f5f9a", "plain"), bevel=0)
        white = m("#f4f4f2", rough=0.6)
        for (cx, cy, sx, sy) in ((x + w / 2, y + 3, w - 6, 0.08), (x + w / 2, y + h - 3, w - 6, 0.08), (x + 3, y + h / 2, 0.08, h - 6),
                                 (x + w - 3, y + h / 2, 0.08, h - 6), (x + w / 2, y + h / 2, w - 6, 0.06)):
            B.box(cx, cy, 0.05, sx, sy, 0.01, white, bevel=0)
        B.box(x + w / 2, y + h / 2, 0.05, 0.05, h - 4, 1.0, m("#1c1c1c", rough=0.8), bevel=0)
        fence = m("#2f4a3a", metal=0.4)                            # chain-link: posts + rails, see-through
        for (ax, ay, bx, by) in ((x, y, x + w, y), (x, y + h, x + w, y + h), (x, y, x, y + h), (x + w, y, x + w, y + h)):
            L_ = math.hypot(bx - ax, by - ay)
            for k in range(int(L_ / 3) + 1):
                t = k / max(1, int(L_ / 3))
                B.cyl(ax + (bx - ax) * t, ay + (by - ay) * t, 0, 0.05, 3.0, fence, 6)
            for zz in (1.0, 2.0, 2.95):
                B.box((ax + bx) / 2, (ay + by) / 2, zz, max(0.04, abs(bx - ax)), max(0.04, abs(by - ay)), 0.04, fence, bevel=0)

    def gazebo(self, f):
        m, B = self.m, self.B
        x, y = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
        if not self.lod(x, y):
            return
        white = m("#f4f1ea", rough=0.5)
        B.cyl(x, y, 0, 3.2, 0.5, m("#b9b4aa", "concrete"), 6)
        for k in range(6):
            a = k / 6 * 6.283
            B.cyl(x + math.cos(a) * 2.8, y + math.sin(a) * 2.8, 0.5, 0.12, 2.6, white, 8)
        B.cyl(x, y, 3.1, 3.5, 1.8, m("#5a3b2e", "shingle"), 6, r2=0.15)
        B.cyl(x, y, 3.0, 3.4, 0.15, white, 6)

    def soundwall(self, f):
        m, B = self.m, self.B
        x, y, w = f["x"], f["y"], f["w"]
        for a in range(int(x), int(x + w), 8):
            if self.lod(a, y):
                B.box(a + 4, y, 0, 7.9, 0.35, 3.6, m("#b8b0a0", "stone", alt="#ada494"), bevel=0.03)
                B.box(a, y, 0, 0.5, 0.5, 3.9, m("#9a9288", "concrete"), bevel=0.03)

    def dropoff(self, f):
        m, B = self.m, self.B
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.005, w, h, 0.03, m("#34373b", "asphalt"), bevel=0)
        B.box(x + w / 2, y + h / 2, 0, w - 8, 2.2, 0.25, m("#c9c5bb", "concrete"), bevel=0.04)
        B.box(x + w / 2, y + h / 2, 0.25, w - 8.4, 1.8, 0.1, m("#4c7330", "grass"), bevel=0)
        for k in range(4):
            self.bush(x + 6 + k * (w - 12) / 3, y + h / 2, 0.5, flowers=True)
