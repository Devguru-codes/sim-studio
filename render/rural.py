"""Countryside + military + bunkers (mixin for assets.Town)."""
import math
import assets as A


class RuralMixin:
    # ---------------- farm features ----------------
    def silo(self, f):
        m, B = self.m, self.B
        x, y = f["x"] + 2, f["y"] + 2
        if not self.lod(x, y):
            return
        B.cyl(x, y, 0, 2.3, 12.0, m("#b8bcbf", "siding", scale=0.5, metal=0.5, rough=0.35), 18)
        B.ico(x, y, 12.0, 2.35, m("#9aa0a4", metal=0.6, rough=0.3), 2, sz=0.55)
        for k in range(6):                                                # hoops
            B.cyl(x, y, 1.5 + k * 1.8, 2.36, 0.08, m("#7d8186", metal=0.6), 18)
        B.box(x + 2.5, y, 0, 0.12, 0.6, 12.5, m("#6b6f73", metal=0.6), bevel=0)   # ladder rail

    def chickenrun(self, f):
        m, B, R = self.m, self.B, self.R
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.01, w, h, 0.05, m("#8b6f47", "plain"), bevel=0)
        wire = m("#8a8e92", metal=0.5)
        for (ax, ay, bx, by) in ((x, y, x + w, y), (x, y + h, x + w, y + h), (x, y, x, y + h), (x + w, y, x + w, y + h)):
            L_ = math.hypot(bx - ax, by - ay)
            for k in range(int(L_ / 2) + 1):
                t = k / max(1, int(L_ / 2))
                B.box(ax + (bx - ax) * t, ay + (by - ay) * t, 0, 0.08, 0.08, 1.3, m("#7a6048"), bevel=0)
            B.box((ax + bx) / 2, (ay + by) / 2, 1.2, max(0.03, abs(bx - ax)), max(0.03, abs(by - ay)), 0.03, wire, bevel=0)
            B.box((ax + bx) / 2, (ay + by) / 2, 0.5, max(0.03, abs(bx - ax)), max(0.03, abs(by - ay)), 0.03, wire, bevel=0)
        B.box(x + 1, y + 1, 0, 0.8, 0.5, 0.25, m("#6b4a2e", "planks"))         # feeder

    def pasture(self, f):
        m, B, R = self.m, self.B, self.R
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.015, w, h, 0.04, m("#7fa352", "grass"), bevel=0)
        wood = m("#8a6f55", "plain")
        for (ax, ay, bx, by) in ((x, y, x + w, y), (x, y + h, x + w, y + h), (x, y, x, y + h), (x + w, y, x + w, y + h)):
            L_ = math.hypot(bx - ax, by - ay)
            n = int(L_ / 3)
            for k in range(n + 1):
                B.box(ax + (bx - ax) * k / max(1, n), ay + (by - ay) * k / max(1, n), 0, 0.15, 0.15, 1.3, wood)
            for zz in (0.55, 1.05):
                B.box((ax + bx) / 2, (ay + by) / 2, zz, max(0.08, abs(bx - ax)), max(0.08, abs(by - ay)), 0.1, wood, bevel=0)
        B.box(x + w - 4, y + 3, 0, 3.0, 0.9, 0.6, m("#8a8e92", metal=0.6, rough=0.3))     # water trough
        B.box(x + w - 4, y + 3, 0.55, 2.8, 0.7, 0.03, m("#3e6f7f", "water"), bevel=0)
        for _ in range(2):
            B.cyl(R.uniform(x + 3, x + w - 3), R.uniform(y + 3, y + h - 3), 0, 0.8, 1.2, m("#d1ad55", "rows", scale=4), 14)

    def forest(self, f):
        m, B, R = self.m, self.B, self.R
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.01, w, h, 0.03, m("#3f5f2c", "grass", scale=0.7), bevel=0)
        for _ in range(int(w * h / 30)):                                          # undergrowth
            px, py = R.uniform(x, x + w), R.uniform(y, y + h)
            if self.lod(px, py) == 2:
                self.bush(px, py, R.uniform(0.4, 0.9))

    def coop(self, b):
        m, B = self.m, self.B
        F = A.Frame(b)
        if not self.lod(b["x"], b["y"], b["w"], b["h"]):
            return
        wall = m("#c9a46a", "vboards")
        self.walls(F, 2.2, wall, m("#a08050"), doors=[(F.w / 2, "front")])
        self.gable_roof(F, 2.2, 1.2, 0.3, m("#7d8186", "vboards", metal=0.5, rough=0.35), along="x", wall=wall)
        rx, ry = F.p(F.w / 2, -0.8)
        B.box(rx, ry, 0, 0.5, 1.6, 0.4, m("#8a6f55", "planks"), rz=0.4 if F.rot == 0 else -0.4)        # ramp

    # ---------------- military ----------------
    def compound(self, b):
        m, B, R = self.m, self.B, self.R
        x, y, w, h = b["x"], b["y"], b["w"], b["h"]
        if not self.lod(x, y, w, h):
            return
        B.box(x + w / 2, y + h / 2, -0.01, w, h, 0.04, m("#8f8a6e", "grass", scale=0.6), bevel=0)     # trampled ground
        post = m("#6b6f73", metal=0.6, rough=0.4)
        mesh = m("#9aa0a4", metal=0.6, rough=0.4)
        wire = m("#3b3d40", metal=0.5)
        gx0, gx1 = min(d["x"] for d in b["doors"]) - 0.5, max(d["x"] for d in b["doors"]) + 1.5
        for (ax, ay, bx, by) in ((x, y, x + w, y), (x, y + h, x + w, y + h), (x, y, x, y + h), (x + w, y, x + w, y + h)):
            L_ = math.hypot(bx - ax, by - ay)
            n = int(L_ / 3)
            for k in range(n + 1):
                px, py = ax + (bx - ax) * k / max(1, n), ay + (by - ay) * k / max(1, n)
                if ay == by == y + h and gx0 <= px <= gx1:
                    continue
                if self.lod(px, py) == 2:
                    B.cyl(px, py, 0, 0.05, 2.8, post, 6)
                    B.box(px, py, 2.75, 0.06 if ax != bx else 0.5, 0.5 if ax != bx else 0.06, 0.06, post, bevel=0)
            segs = [(ax, bx)] if not (ay == by == y + h) else [(ax, gx0), (gx1, bx)]
            for s0, s1 in segs:
                if ax != bx:
                    for zz in (0.4, 1.3, 2.2):
                        B.box((s0 + s1) / 2, ay, zz, s1 - s0, 0.03, 0.03, mesh, bevel=0)
                    B.box((s0 + s1) / 2, ay, 2.9, s1 - s0, 0.25, 0.25, wire, bevel=0)           # razor-wire coil
                else:
                    for zz in (0.4, 1.3, 2.2):
                        B.box(ax, (ay + by) / 2, zz, 0.03, abs(by - ay), 0.03, mesh, bevel=0)
                    B.box(ax, (ay + by) / 2, 2.9, 0.25, abs(by - ay), 0.25, wire, bevel=0)
        # Gate: boom barrier, guard shack, sandbag walls, sign.
        gy = y + h
        B.box((gx0 + gx1) / 2, gy + 0.5, 1.0, gx1 - gx0, 0.15, 0.15, m("#d62828", rough=0.4), bevel=0.02)
        B.box(gx1 + 3, gy - 2, 0, 3.0, 2.5, 2.6, m("#5f6b3a", "plain"), bevel=0.03)
        B.box(gx1 + 3, gy - 2, 2.6, 3.4, 2.9, 0.15, m("#3b3d40"), bevel=0.02)
        bag = m("#a89a72", rough=0.95)
        for side in (gx0 - 3, gx1 + 7):
            for row in range(3):
                for k in range(4):
                    B.box(side + k * 0.62 + (row % 2) * 0.3, gy + 1.5, row * 0.28, 0.6, 0.35, 0.28, bag, bevel=0.08)
        self.text(b.get("name", "BASE").upper(), (gx0 + gx1) / 2, gy + 6.2, 1.2, 0.55, "#ffffff", rz=math.pi, emit=0.3)
        B.box((gx0 + gx1) / 2, gy + 6.0, 0, 7.0, 0.4, 2.0, m("#3d4a2a", "plain"), bevel=0.03)

    def guardtower(self, f):
        m, B = self.m, self.B
        x, y = f["x"] + 2, f["y"] + 2
        if not self.lod(x, y):
            return
        wood = m("#6b5440", "planks")
        for sx in (-1.4, 1.4):
            for sy in (-1.4, 1.4):
                B.box(x + sx, y + sy, 0, 0.2, 0.2, 6.0, wood)
        B.box(x, y, 6.0, 3.4, 3.4, 0.2, wood)
        for (cx, cy, sx, sy) in ((x, y - 1.6, 3.4, 0.1), (x, y + 1.6, 3.4, 0.1), (x - 1.6, y, 0.1, 3.4), (x + 1.6, y, 0.1, 3.4)):
            B.box(cx, cy, 6.2, sx, sy, 1.0, wood)
        B.box(x, y, 8.2, 3.8, 3.8, 0.15, m("#4b5320", rough=0.7))
        for sx in (-1.5, 1.5):
            B.box(x + sx, y, 7.2, 0.1, 0.1, 1.0, wood)
        sp = m("#fff3c8", emit=0.0)
        self.lamp_mats.append(sp)
        B.box(x + 1.5, y + 1.5, 7.4, 0.4, 0.4, 0.3, sp, bevel=0.03)

    def military_building(self, b, wall_hex, floors, H1=3.4, metal_roof=False):
        m, B, R = self.m, self.B, self.R
        F, lod = self.big_building(b, m(wall_hex, "plain" if not metal_roof else "concrete"), floors, H1, band_glass=False, roof="flat" if not metal_roof else "none")
        if lod != 2:
            return F, lod
        height = floors * H1
        if metal_roof and b["id"] not in self.cut:
            self.gable_roof(F, height, F.d * 0.22, 0.5, m("#6f7a5a", "vboards", metal=0.5, rough=0.4), along="x", wall=m(wall_hex, "concrete"))
        sx_, sy_ = F.p(F.w / 2, -0.2)
        B.box(sx_, sy_, height - 1.0, min(8, F.w * 0.5), 0.15, 0.6, m("#2b3320"), bevel=0.02)
        self.text((b.get("name") or "").upper(), sx_, sy_ - (0.1 if F.rot == 0 else -0.1), height - 0.9, 0.36, "#e8e2c0", rz=F.rot)
        return F, lod

    def hq(self, b):
        F, lod = self.military_building(b, "#c8bd9a", b.get("floors", 2))
        if lod == 2 and b["id"] not in self.cut:
            for k in range(3):
                self.B.box(*F.p(F.w - 3, 2 + k * 2.5), b.get("floors", 2) * 3.4 + 0.25, 1.2, 1.2, 0.8, self.m("#b5b8bb", metal=0.4))
            self.B.cyl(*F.p(F.w - 6, F.d / 2), b.get("floors", 2) * 3.4, 0.05, 6.0, self.m("#8a8e92", metal=0.7), 6)   # radio mast

    def barracks(self, b):
        self.military_building(b, "#b7ad8a", b.get("floors", 2), 3.2, metal_roof=True)

    def armory(self, b):
        F, lod = self.military_building(b, "#9a9890", 1, 4.0)
        if lod == 2 and b["id"] not in self.cut:
            dx, dy = F.p(F.w / 2, -0.15)
            self.B.box(dx, dy, 0, 3.2, 0.2, 3.0, self.m("#5a5f66", metal=0.7, rough=0.4), bevel=0.03)          # blast door
            self.B.box(dx, dy - (0.12 if F.rot == 0 else -0.12), 1.3, 0.5, 0.05, 0.5, self.m("#d4ac0d", metal=0.5), bevel=0)

    def motorpool(self, b):
        F, lod = self.military_building(b, "#a39d84", 1, 5.0)
        if lod == 2 and b["id"] not in self.cut:
            for k in range(4):
                dx, dy = F.p(4 + k * 9, -0.15)
                self.B.box(dx, dy, 0, 7.0, 0.15, 4.3, self.m("#6f7a5a", "siding", scale=0.8), bevel=0.02)

    def helipad_ground(self, f):
        m, B = self.m, self.B
        x, y = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
        if not self.lod(x, y):
            return
        B.box(x, y, 0.0, f["w"], f["h"], 0.08, m("#7d7a70", "concrete"), bevel=0.02)
        B.cyl(x, y, 0.08, 7.0, 0.02, m("#f2f2f0", rough=0.5), 28)
        B.cyl(x, y, 0.09, 6.6, 0.02, m("#7d7a70", "concrete"), 28)
        for (sx, sy, w_, h_) in ((-1.4, 0, 0.7, 5.0), (1.4, 0, 0.7, 5.0), (0, 0, 2.8, 0.7)):
            B.box(x + sx, y + sy, 0.1, w_, h_, 0.02, m("#f2f2f0", rough=0.5), bevel=0)
        if not getattr(self, "damage", {}).get("heli_gone"):
            self.helicopter(x, y)

    def helicopter(self, x, y):
        m, B = self.m, self.B
        g = m("#4b5320", rough=0.5, metal=0.2)
        B.box(x, y, 0.6, 5.0, 2.0, 2.0, g, bevel=0.4)
        B.box(x + 2.2, y, 1.0, 1.4, 1.8, 1.2, m("#1b2733", "glass"), bevel=0.3)
        B.box(x - 5.0, y, 1.6, 6.0, 0.5, 0.6, g, bevel=0.15)
        B.box(x - 7.8, y, 1.6, 0.8, 0.1, 1.8, g, bevel=0.05)
        B.cyl(x, y, 2.6, 0.2, 0.4, m("#2b2b2b"), 8)
        for a in (0.3, 0.3 + math.pi / 2):
            B.box(x, y, 3.0, 13.0, 0.35, 0.06, m("#1e1e1e"), rz=a, bevel=0)
        for s in (-0.9, 0.9):
            B.box(x, y + s, 0.0, 4.0, 0.12, 0.12, m("#2b2b2b"), bevel=0)

    def motorpool_vehicles(self, f):
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        for k in range(5):
            self.vehicle(x + 3 + k * 6.5, y + 6, -math.pi / 2, "humvee")
        for k in range(3):
            self.vehicle(x + 4 + k * 10, y + h - 8, -math.pi / 2, "miltruck")

    def flagpole(self, f):
        m, B = self.m, self.B
        x, y = f["x"], f["y"]
        if not self.lod(x, y):
            return
        B.cyl(x, y, 0, 0.08, 11.0, m("#d8dde0", metal=0.9, rough=0.2), 8)
        B.box(x + 1.1, y, 9.4, 2.2, 0.03, 1.4, m("#b22234", rough=0.8), bevel=0)
        B.box(x + 0.5, y, 10.1, 0.9, 0.035, 0.7, m("#2a3d7a", rough=0.8), bevel=0)

    # ---------------- bunker ----------------
    def bunker(self, b):
        m, B, R = self.m, self.B, self.R
        x, y, w, h = b["x"], b["y"], b["w"], b["h"]
        if not self.lod(x, y, w, h):
            return
        cx, cy = x + w / 2, y + h / 2
        if b["id"] in self.cut:
            # Cutaway: the ground opens up and you look down into the shelter.
            depth = 2.8
            B.box(cx, cy, -depth - 0.2, w, h, 0.2, m("#8a8a86", "concrete"), bevel=0)
            for (bx_, by_, sx, sy) in ((cx, y + 0.15, w, 0.3), (cx, y + h - 0.15, w, 0.3), (x + 0.15, cy, 0.3, h), (x + w - 0.15, cy, 0.3, h)):
                B.box(bx_, by_, -depth, sx, sy, depth + 0.05, m("#9a9a96", "concrete"), bevel=0.02)
            shelf = m("#7d8288", metal=0.6, rough=0.4)
            for k in range(3):                                                  # shelves of cans and jars
                sx_ = x + 1.0 + k * 1.6
                B.box(sx_, y + h - 0.6, -depth, 1.4, 0.5, 2.0, shelf, bevel=0.01)
                for lvl in range(4):
                    for c in range(4):
                        B.cyl(sx_ - 0.5 + c * 0.33, y + h - 0.6, -depth + 0.1 + lvl * 0.5, 0.11, 0.25,
                              m(R.choice(["#c0392b", "#d4ac0d", "#2e86ab", "#7f8c8d", "#27ae60"]), metal=0.3, rough=0.4), 8)
            for k in range(4):                                                  # blue water barrels
                B.cyl(x + 0.7 + k * 0.75, y + 0.7, -depth, 0.32, 0.9, m("#1f5fbf", rough=0.4), 12)
            B.box(x + w - 1.0, y + 1.2, -depth, 1.0, 0.7, 0.7, m("#c0392b", metal=0.4, rough=0.4), bevel=0.04)   # generator
            for k in range(2):                                                  # bunks
                B.box(x + 1.4, cy + k * 0.9 - 0.4, -depth, 1.9, 0.8, 0.5, m("#5a6b3a", rough=0.9), bevel=0.03)
            B.box(x + w - 0.8, cy, -depth, 0.6, 0.6, 3.0, m("#5a5f66", metal=0.6), bevel=0)                   # ladder shaft
            self.room_light_points = getattr(self, "room_light_points", []) + [(cx, cy, -0.6)]
            return
        # Above ground: a steel hatch, vent pipes and a camera post in the backyard.
        B.box(cx, cy, -0.02, w - 1, h - 1, 0.12, m("#5f8a3a", "grass"), bevel=0)
        hx, hy = x + w - 1.6, y + 1.6
        B.box(hx, hy, 0, 1.6, 1.6, 0.45, m("#8a8a86", "concrete"), bevel=0.05)
        B.box(hx, hy, 0.45, 1.2, 1.2, 0.1, m("#5a5f66", metal=0.7, rough=0.4), bevel=0.03)
        B.cyl(hx, hy, 0.55, 0.12, 0.06, m("#3b3d40", metal=0.7), 10)
        for (vx, vy) in ((x + 1.0, y + 1.0), (x + 1.0, y + h - 1.0)):
            B.cyl(vx, vy, 0, 0.12, 1.1, m("#8a8e92", metal=0.7, rough=0.3), 8)
            B.cyl(vx, vy, 1.1, 0.22, 0.12, m("#8a8e92", metal=0.7, rough=0.3), 8)
        B.cyl(x + 0.5, y + h - 0.5, 0, 0.05, 3.0, m("#3b3d40", metal=0.6), 6)
        B.box(x + 0.5, y + h - 0.5, 3.0, 0.25, 0.15, 0.15, m("#f2f2f2"), bevel=0.02)                 # camera
