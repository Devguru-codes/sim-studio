"""Architecture (mixin for assets.Town): six house styles, detailed doors and garage doors,
apartment blocks, hospital, fire station, gas station, motel, restrooms.

All builders work in a building's local frame (assets.Frame): lx along the front, ly from the
front wall inward, so south- and north-facing lots share code.
"""
import math
import assets as A

STYLE_PAL = {
    "ranch": {"wall": ["#d9c7a3", "#c9b8a0", "#b9c4c9", "#d4cbb8", "#a9b59a"], "roof": ["#4b4f55", "#5a4a3e", "#3e4a52"], "trim": ["#f3efe6", "#e8e0cc"]},
    "colonial": {"wall": ["#f1ede3", "#d6dde2", "#e9dcc2", "#c9d3c0", "#b5523b"], "roof": ["#2f3236", "#3e4a52", "#4b3d33"], "trim": ["#ffffff"]},
    "craftsman": {"wall": ["#6d8fa8", "#7a8f6a", "#8c6f52", "#5f6f5a", "#a88a5c", "#7a6a8a"], "roof": ["#3b3b3b", "#4a3b30", "#2f3b2f"], "trim": ["#efe6d0", "#d9c9a3", "#2b2b2b"]},
    "cape": {"wall": ["#e6d7c3", "#c9d6df", "#f0e6c8", "#d7c4c4", "#bfcab8"], "roof": ["#3e4a52", "#4b4f55", "#5a3b2e"], "trim": ["#ffffff"]},
    "modern": {"wall": ["#efefec", "#d9d9d6", "#3a3d40", "#c7c2b8"], "roof": ["#2b2b2b"], "trim": ["#1c1c1c"]},
    "duplex": {"wall": ["#c9b3a0", "#b9c4c9", "#d6cfa8", "#a7b59a"], "roof": ["#4b4f55", "#5a4a3e"], "trim": ["#f3efe6"]},
    "farm": {"wall": ["#f4f1ea"], "roof": ["#7d8186"], "trim": ["#ffffff"]},
}
DOOR_COLS = ["#8b2e2a", "#22364f", "#2f5a3c", "#5a3a22", "#1f1f1f", "#7a6a3c", "#b5651d", "#3c6e71", "#efe9dc"]


class BuildingsMixin:
    # ---------------- shared detail parts ----------------
    def door_detail(self, F, lx, ly, z0, out=-1, color=None, kind="panel", trim=None, number=None):
        """Front door on a wall at ly (0 front / d back). out=-1 faces the street."""
        B, m, R = self.B, self.m, self.R
        trim = trim or m(A.PAL["trim"], rough=0.5)
        dcol = m(color or R.choice(DOOR_COLS), rough=0.4)
        glass = m("#33495c", "glass")
        y0 = ly + out * 0.13
        fx, fy = F.p(lx, y0)
        side = kind in ("sidelights", "colonial")
        fw = 1.25 + (0.9 if side else 0)
        B.box(fx, fy, z0, fw, 0.1, 2.35, trim, bevel=0.02)                              # casing
        if kind in ("transom", "colonial"):
            tx, ty = F.p(lx, y0 + out * 0.02)
            B.box(tx, ty, z0 + 2.15, fw - 0.2, 0.06, 0.35, glass, bevel=0)
            B.box(fx, fy, z0 + 2.5, fw + 0.2, 0.14, 0.12, trim, bevel=0.02)
        dx, dy = F.p(lx, y0 + out * 0.04)
        B.box(dx, dy, z0 + 0.02, 0.92, 0.07, 2.08, dcol, bevel=0.02)                    # slab
        px, py = F.p(lx, y0 + out * 0.08)
        if kind == "modern":
            B.box(px, py, z0 + 0.3, 0.12, 0.02, 1.4, glass, bevel=0)                    # glass slot
            B.box(px + 0.0, py, z0 + 0.9, 0.03, 0.06, 0.6, m("#b8bcc0", metal=0.9, rough=0.2), bevel=0)
        else:
            for (ox, oz, w_, h_) in ((-0.2, 0.25, 0.3, 0.7), (0.2, 0.25, 0.3, 0.7)):    # raised lower panels
                qx, qy = F.p(lx + ox, y0 + out * 0.08)
                B.box(qx, qy, z0 + oz, w_, 0.02, h_, m(A.shade(color or "#5a3a22", 0.85), rough=0.4), bevel=0.01)
            if kind in ("glass", "craftsman"):
                B.box(px, py, z0 + 1.25, 0.65, 0.02, 0.6, glass, bevel=0)                # upper lite
                for k in range(3 if kind == "craftsman" else 1):
                    gx, gy = F.p(lx - 0.22 + k * 0.22, y0 + out * 0.09)
                    B.box(gx, gy, z0 + 1.25, 0.03, 0.02, 0.6, trim, bevel=0)
            else:
                for (ox, oz) in ((-0.2, 1.15), (0.2, 1.15)):
                    qx, qy = F.p(lx + ox, y0 + out * 0.08)
                    B.box(qx, qy, z0 + oz, 0.3, 0.02, 0.75, m(A.shade(color or "#5a3a22", 0.85), rough=0.4), bevel=0.01)
        kx, ky = F.p(lx + 0.33, y0 + out * 0.12)
        B.box(kx, ky, z0 + 1.0, 0.06, 0.06, 0.06, m("#c9a64a", metal=0.9, rough=0.25), bevel=0)
        if side:
            for s in (-1, 1):
                sx, sy = F.p(lx + s * 0.75, y0 + out * 0.02)
                B.box(sx, sy, z0 + 0.3, 0.3, 0.05, 1.75, glass, bevel=0)
        lamp = m("#ffe0a0")
        self.lamp_mats.append(lamp)
        for s in ((-1, 1) if side else (1,)):
            lx_, ly_ = F.p(lx + s * (fw / 2 + 0.3), y0 + out * 0.05)
            B.box(lx_, ly_, z0 + 1.65, 0.18, 0.14, 0.3, lamp, bevel=0.02)
            B.box(lx_, ly_, z0 + 1.95, 0.24, 0.18, 0.05, m("#1f1f1f"), bevel=0)
        if number:
            nx, ny = F.p(lx - fw / 2 - 0.4, y0 + out * 0.04)
            B.box(nx, ny, z0 + 1.6, 0.35, 0.03, 0.2, m("#1f1f1f"), bevel=0)
        mx, my = F.p(lx, y0 + out * 0.45)
        B.box(mx, my, z0 - 0.01, 1.0, 0.6, 0.02, m("#6b4e33", rough=0.95), bevel=0)        # mat

    def garage_door(self, gF, gw, z0=0.0, color="#f1efe9"):
        B, m = self.B, self.m
        dw = gw - 1.0 if gw < 6 else gw - 1.2
        n = 1 if gw < 6 else 2
        for k in range(n):
            cx_l = gw / 2 if n == 1 else gw * (0.27 + 0.46 * k)
            w_ = dw if n == 1 else gw * 0.4
            x, y = gF.p(cx_l, -0.06)
            B.box(x, y, z0, w_ + 0.2, 0.08, 2.35, m("#f3efe6", rough=0.5), bevel=0.02)
            x, y = gF.p(cx_l, -0.1)
            B.box(x, y, z0 + 0.02, w_, 0.06, 2.2, m(color, "siding", scale=0.9, rough=0.5), bevel=0.01)
            for p in range(4):                                                          # window row
                px, py = gF.p(cx_l - w_ / 2 + (p + 0.5) * w_ / 4, -0.14)
                B.box(px, py, z0 + 1.7, w_ / 4 - 0.2, 0.02, 0.3, m("#2b4258", "glass"), bevel=0)

    def bay_window(self, F, lx, z, lit):
        B, m = self.B, self.m
        trim = m(A.PAL["trim"], rough=0.5)
        x, y = F.p(lx, -0.45)
        B.box(x, y, z - 0.45, 2.2, 0.7, 0.45, trim, bevel=0.03)
        B.box(x, y, z, 2.0, 0.6, 1.4, lit, bevel=0.02)
        for k in (-0.7, 0, 0.7):
            px, py = F.p(lx + k, -0.78)
            B.box(px, py, z, 0.08, 0.06, 1.4, trim, bevel=0)
        B.box(x, y, z + 1.4, 2.3, 0.8, 0.12, trim, bevel=0.03)

    def hip_roof(self, F, z, rise, over, mat):
        a0, a1, b0, b1 = -over, F.w + over, -over, F.d + over
        if F.w >= F.d:
            inset = (b1 - b0) / 2
            loc = [(a0, b0, z), (a1, b0, z), (a1, b1, z), (a0, b1, z), (a0 + inset, (b0 + b1) / 2, z + rise), (a1 - inset, (b0 + b1) / 2, z + rise)]
            faces = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5)]
        else:
            inset = (a1 - a0) / 2
            loc = [(a0, b0, z), (a1, b0, z), (a1, b1, z), (a0, b1, z), ((a0 + a1) / 2, b0 + inset, z + rise), ((a0 + a1) / 2, b1 - inset, z + rise)]
            faces = [(0, 4, 5, 3), (1, 2, 5, 4), (0, 1, 4), (3, 5, 2)]
        self.B.prism([(*F.p(lx, ly), zz) for lx, ly, zz in loc], faces, mat)
        trim = self.m(A.PAL["trim"], rough=0.5)
        gut = self.m("#d9d6cf", rough=0.4, metal=0.3)
        for (ax, ay, bx, by) in ((a0, b0, a1, b0), (a0, b1, a1, b1)):
            cx, cy = F.p((ax + bx) / 2, ay)
            self.B.box(cx, cy, z - 0.25, a1 - a0, 0.08, 0.25, trim, bevel=0.01)
            self.B.box(cx, cy, z - 0.32, a1 - a0, 0.14, 0.12, gut, bevel=0.02)
        for xx in (a0, a1):
            cx, cy = F.p(xx, (b0 + b1) / 2)
            self.B.box(cx, cy, z - 0.25, 0.08, b1 - b0, 0.25, trim, bevel=0.01)

    def dormer(self, F, lx, z_eave, rise, d_half, over, wall, roofm, lit):
        """Gable dormer on the front slope of a side-gabled roof."""
        B = self.B
        ly = d_half * 0.45
        zb = z_eave + rise * (ly + over) / (d_half + over) - 0.15
        x, y = F.p(lx, ly)
        B.box(x, y, zb, 1.6, 1.6, 1.4, wall, bevel=0.02)
        gx, gy = F.p(lx, ly - 0.82)
        B.box(gx, gy, zb + 0.25, 0.9, 0.08, 0.95, lit, bevel=0)
        B.box(gx, gy, zb + 0.18, 1.1, 0.1, 0.08, self.m(A.PAL["trim"]), bevel=0)
        sub = A.Frame({"x": 0, "y": 0, "w": 1.6, "h": 1.6, "face": "S"})
        pts = [(lx - 0.95, ly - 0.95, zb + 1.4), (lx + 0.95, ly - 0.95, zb + 1.4), (lx + 0.95, ly + 0.8, zb + 1.4),
               (lx - 0.95, ly + 0.8, zb + 1.4), (lx, ly - 0.95, zb + 2.15), (lx, ly + 0.8, zb + 2.15)]
        self.B.prism([(*F.p(px, py), pz) for px, py, pz in pts], [(0, 4, 5, 3), (1, 2, 5, 4), (0, 1, 4)], roofm)

    def win_row(self, F, ly, out, z, n, ww, wh, skip=(), shut=None, lit=None, grid=False):
        R = self.R
        for k in range(n):
            lx = (k + 0.5) * F.w / n
            if any(abs(lx - s) < ww / 2 + 0.8 for s in skip):
                continue
            self.window(F, lx, ly, z, ww, wh, out, shut, lit if R.random() < 0.5 else None)
            if grid:
                gx, gy = F.p(lx, ly + out * 0.21)
                for q in (-1, 1):
                    qx, qy = F.p(lx + q * ww / 6, ly + out * 0.21)
                    self.B.box(qx, qy, z, 0.03, 0.02, wh, self.m("#ffffff"), bevel=0)
                self.B.box(gx, gy, z + wh * 0.25, ww, 0.02, 0.03, self.m("#ffffff"), bevel=0)
                self.B.box(gx, gy, z + wh * 0.75, ww, 0.02, 0.03, self.m("#ffffff"), bevel=0)

    # ---------------- houses ----------------
    def house(self, b, lot):
        R, B, m = self.R, self.B, self.m
        F = A.Frame(b)
        lod = self.lod(b["x"], b["y"], b["w"], b["h"])
        if lod == 0:
            return
        style = b.get("style") or "ranch"
        P = STYLE_PAL.get(style, STYLE_PAL["ranch"])
        wall_hex = R.choice(P["wall"])
        pat = {"modern": "plain", "colonial": "siding", "farm": "siding"}.get(style, "siding")
        if style == "colonial" and wall_hex == "#b5523b":
            pat = "brick"
        wall = m(wall_hex, pat)
        roofm = m(R.choice(P["roof"]), "shingle") if style not in ("modern", "farm") else \
            (m("#2b2b2b", "concrete") if style == "modern" else m("#7d8186", "vboards", metal=0.5, rough=0.35))
        trim_hex = R.choice(P["trim"])
        trim = m(trim_hex, rough=0.5)
        lit = m("#2b4258", "glass", alt="lit")
        self.window_mats.append(lit)
        floors = b.get("floors", 1)
        H1 = {"ranch": 2.7, "cape": 2.6, "modern": 3.0}.get(style, 2.8)
        height = H1 * floors
        base_z = 0.35 if style != "modern" else 0.15
        cut = b["id"] in self.cut
        cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
        if lod == 1:
            B.box(cx, cy, 0, b["w"], b["h"], height + base_z, wall, bevel=0.03)
            if style == "modern":
                B.box(cx, cy, height + base_z, b["w"] + 0.3, b["h"] + 0.3, 0.25, roofm)
            else:
                self.gable_roof(F, height + base_z, min(b["w"], b["h"]) * 0.33, 0.4, roofm, wall=wall)
            return
        doors = [(F.local(d["x"] + 0.5, d["y"])[0], d["role"]) for d in b["doors"]]
        fronts = [dl for dl, r_ in doors if r_ == "front"]
        B.box(cx, cy, -0.1, b["w"] + 0.25, b["h"] + 0.25, base_z + 0.1, m("#9b968c", "concrete"), bevel=0.03)
        ipaint = m(R.choice(A.PAL["wallpaint"]), rough=0.9)
        if cut:
            self.walls_z(F, base_z, height, wall, ipaint, cut_h=1.25, doors=doors)
            self.interior_z(b, F, base_z)
            for dl in fronts:
                px_, py_ = F.p(dl, -1.0)
                B.box(px_, py_, -0.05, 3.2, 2.0, base_z + 0.05, m("#9c8a74", "planks", alt="#8f7d68"), bevel=0.02)
            self.yard(b, lot, F)
            return
        self.walls_z(F, base_z, height, wall, ipaint, doors=doors)
        shut = m(R.choice(A.PAL["shutter"]), rough=0.6) if style in ("colonial", "cape") or (style == "ranch" and R.random() < 0.4) else None
        dcol = R.choice(DOOR_COLS)
        door_kind = {"colonial": "colonial", "craftsman": "craftsman", "modern": "modern", "cape": "transom"}.get(style, R.choice(["panel", "glass"]))
        for dl, role in doors:
            self.door_detail(F, dl, 0.0 if role == "front" else F.d, base_z, -1 if role == "front" else 1,
                             dcol if role == "front" else "#efe9dc", door_kind if role == "front" else "panel", trim, number=role == "front")

        z1 = base_z + 0.95
        if style == "ranch":
            wx, wy = F.p(F.w / 2, -0.02)                                        # brick wainscot
            B.box(wx, wy, base_z, F.w, 0.08, 0.9, m(R.choice(A.PAL["brick"]), "brick"), bevel=0.01)
            pic = R.uniform(1.6, F.w * 0.3)
            self.window(F, pic, 0.0, z1, 2.4, 1.3, -1, None, lit)              # picture window
            for k in range(max(1, int((F.w - pic - 3) / 2.8))):
                lx = pic + 3.0 + k * 2.8
                if all(abs(lx - f) > 1.6 for f in fronts) and lx < F.w - 0.8:
                    self.window(F, lx, 0.0, z1 + 0.2, 1.0, 1.0, -1, shut, lit if R.random() < 0.5 else None)
            self.win_row(F, F.d, 1, z1, max(2, int(F.w / 3)), 1.0, 1.1, lit=lit)
            self.hip_roof(F, base_z + height, F.d * R.uniform(0.2, 0.26), 0.6, roofm)
            for dl in fronts:                                                   # stoop with a small roof
                sx, sy = F.p(dl, -0.8)
                B.box(sx, sy, -0.05, 2.2, 1.4, base_z, m("#b5b0a5", "concrete"), bevel=0.02)
                rx_, ry_ = F.p(dl, -0.75)
                B.box(rx_, ry_, base_z + 2.45, 2.4, 1.5, 0.12, roofm, bevel=0.02)
                for s in (-1, 1):
                    qx, qy = F.p(dl + s * 1.05, -1.35)
                    B.box(qx, qy, base_z, 0.12, 0.12, 2.45, trim, bevel=0.02)
        elif style == "colonial":
            n = 5 if F.w > 11 else 3
            for fl in range(floors):
                self.win_row(F, 0.0, -1, z1 + fl * H1, n, 1.0, 1.4, skip=fronts if fl == 0 else (), shut=shut, lit=lit, grid=True)
                self.win_row(F, F.d, 1, z1 + fl * H1, n - 1, 1.0, 1.4, lit=lit)
            for lxw, out in ((0.0, -1), (F.w, 1)):
                for fl in range(floors):
                    self.side_window(F, lxw, F.d * 0.5, z1 + fl * H1, 0.9, 1.3, out, lit if R.random() < 0.4 else None)
            bx_, by_ = F.p(F.w / 2, -0.04)
            B.box(bx_, by_, base_z + H1 - 0.1, F.w + 0.1, 0.12, 0.2, trim, bevel=0.01)
            self.gable_roof(F, base_z + height, F.d * 0.32, 0.35, roofm, along="x", wall=wall)
            for dl in fronts:                                                   # portico: columns + pediment
                for s in (-1, 1):
                    qx, qy = F.p(dl + s * 1.1, -1.4)
                    B.cyl(qx, qy, base_z, 0.13, 2.7, trim, 12)
                sx, sy = F.p(dl, -0.75)
                B.box(sx, sy, -0.05, 2.9, 1.6, base_z, m("#c9c3b5", "concrete"), bevel=0.02)
                pts = [(dl - 1.45, -1.6, base_z + 2.7), (dl + 1.45, -1.6, base_z + 2.7), (dl, -1.6, base_z + 3.4),
                       (dl - 1.45, 0, base_z + 2.7), (dl + 1.45, 0, base_z + 2.7), (dl, 0, base_z + 3.4)]
                self.B.prism([(*F.p(a, b_), c) for a, b_, c in pts], [(0, 1, 2), (0, 2, 5, 3), (1, 4, 5, 2)], trim)
            ch_lx = R.choice([0.6, F.w - 0.6])
            chx, chy = F.p(ch_lx, F.d / 2)
            B.box(chx, chy, 0, 1.0, 1.4, base_z + height + F.d * 0.32 + 0.8, m(R.choice(A.PAL["brick"]), "brick"))
        elif style == "craftsman":
            pairs = max(1, int((F.w - 3) / 3.4))
            for k in range(pairs):
                lx = 1.2 + k * (F.w - 2.4) / max(1, pairs - 1) if pairs > 1 else F.w * 0.25
                if all(abs(lx - f) > 1.8 for f in fronts):
                    self.window(F, lx - 0.48, 0.0, z1, 0.85, 1.35, -1, None, lit)
                    self.window(F, lx + 0.48, 0.0, z1, 0.85, 1.35, -1, None, lit)
            self.win_row(F, F.d, 1, z1, max(2, int(F.w / 3)), 1.0, 1.2, lit=lit)
            for lxw, out in ((0.0, -1), (F.w, 1)):
                self.side_window(F, lxw, F.d * 0.35, z1, 0.9, 1.2, out, lit)
            rise = F.w * 0.3
            gable_wall = m(A.shade(wall_hex, 0.85), "shingle", alt=A.shade(wall_hex, 0.78))
            self.gable_roof(F, base_z + height, rise, 0.8, roofm, along="y", wall=gable_wall)
            for k in range(int((F.d + 1.6) / 0.7)):                             # rafter tails
                for xx in (-0.7, F.w + 0.7):
                    rx_, ry_ = F.p(xx, -0.8 + k * 0.7)
                    B.box(rx_, ry_, base_z + height - 0.15, 0.6, 0.08, 0.12, trim, bevel=0)
            pd = 2.4                                                             # full-width porch
            px_, py_ = F.p(F.w / 2, -pd / 2)
            B.box(px_, py_, -0.05, F.w - 0.4, pd, base_z + 0.05, m("#8f7a62", "planks", alt="#86715a"), bevel=0.02)
            stone = m("#8a857c", "stone", alt="#7a756c")
            for s in (0.3, F.w - 0.3) + ((F.w / 2,) if F.w > 11 and not any(abs(F.w / 2 - f) < 1.5 for f in fronts) else ()):
                qx, qy = F.p(s, -pd + 0.3)
                B.box(qx, qy, base_z, 0.6, 0.6, 1.0, stone, bevel=0.03)
                B.cyl(qx, qy, base_z + 1.0, 0.26, 1.5, trim, 4, r2=0.17)
            pts = [(-0.3, -pd - 0.2, base_z + 2.5), (F.w + 0.3, -pd - 0.2, base_z + 2.5), (F.w / 2, -pd - 0.2, base_z + 3.4),
                   (-0.3, 0, base_z + 2.5), (F.w + 0.3, 0, base_z + 2.5), (F.w / 2, 0, base_z + 3.4)]
            self.B.prism([(*F.p(a, b_), c) for a, b_, c in pts], [(0, 2, 5, 3), (1, 4, 5, 2)], roofm)
            self.B.prism([(*F.p(a, b_), c) for a, b_, c in pts], [(0, 1, 2)], gable_wall)
            if R.random() < 0.5:                                                 # porch swing
                sx, sy = F.p(F.w * 0.8, -1.0)
                B.box(sx, sy, base_z + 0.45, 1.4, 0.5, 0.1, m("#6b4a2e", "planks"))
                B.box(sx, sy, base_z + 0.55, 1.4, 0.08, 0.5, m("#6b4a2e", "planks"))
        elif style == "cape":
            self.win_row(F, 0.0, -1, z1, 4, 1.0, 1.3, skip=fronts, shut=shut, lit=lit, grid=True)
            self.win_row(F, F.d, 1, z1, 3, 1.0, 1.2, lit=lit)
            rise = F.d * 0.6
            self.gable_roof(F, base_z + height, rise, 0.3, roofm, along="x", wall=wall)
            for k in (0.28, 0.72):
                self.dormer(F, F.w * k, base_z + height, rise, F.d / 2, 0.3, wall, roofm, lit)
            chx, chy = F.p(F.w / 2 + R.choice([-1, 1]) * F.w * 0.3, F.d / 2)
            B.box(chx, chy, base_z + height + rise - 1.0, 0.8, 0.8, 1.8, m(R.choice(A.PAL["brick"]), "brick"))
            for dl in fronts:
                sx, sy = F.p(dl, -0.7)
                B.box(sx, sy, -0.05, 1.8, 1.2, base_z, m("#b5b0a5", "concrete"), bevel=0.02)
        elif style == "modern":
            wood = m("#9a6b45", "vboards", scale=2.5)
            dark = m("#1d1f22", rough=0.4)
            glass = m("#2a3a48", "glass", alt="lit")
            self.window_mats.append(glass)
            wx, wy = F.p(F.w * 0.25, -0.03)                                     # wood-clad volume
            B.box(wx, wy, base_z, F.w * 0.5, 0.08, H1, wood, bevel=0)
            for k in range(3):                                                  # floor-to-ceiling glazing
                gx, gy = F.p(F.w * (0.58 + k * 0.13), -0.14)
                B.box(gx, gy, base_z + 0.1, F.w * 0.12, 0.08, H1 - 0.3, glass, bevel=0)
                fx2, fy2 = F.p(F.w * (0.515 + k * 0.13), -0.17)
                B.box(fx2, fy2, base_z, 0.08, 0.1, H1, dark, bevel=0)
            # Upper volume, shifted back and cantilevered to one side.
            ox, ow = F.w * 0.35, F.w * 0.7
            ux, uy = F.p(ox + ow / 2 - 0.5, F.d * 0.45)
            B.box(ux, uy, base_z + H1, ow, F.d * 0.8, H1, wall, bevel=0.02)
            hx, hy = F.p(ox + ow / 2 - 0.5, F.d * 0.05 - 0.04)
            B.box(hx, hy, base_z + H1 + 0.9, ow * 0.8, 0.1, 1.0, glass, bevel=0)
            B.box(hx, hy, base_z + H1 + 0.85, ow * 0.84, 0.14, 0.08, dark, bevel=0)
            B.box(ux, uy, base_z + 2 * H1, ow + 0.3, F.d * 0.8 + 0.3, 0.25, dark, bevel=0.02)
            rx_, ry_ = F.p(F.w / 2, F.d / 2)
            B.box(rx_, ry_, base_z + H1, F.w + 0.3, F.d + 0.3, 0.22, dark, bevel=0.02)
            for dl in fronts:                                                    # cantilevered canopy
                cx2, cy2 = F.p(dl, -0.8)
                B.box(cx2, cy2, base_z + 2.55, 2.6, 1.8, 0.14, dark, bevel=0.02)
                sx, sy = F.p(dl, -0.9)
                B.box(sx, sy, -0.05, 2.2, 1.5, base_z, m("#c4c0b8", "concrete"), bevel=0.02)
        elif style in ("duplex", "farm"):
            n = 6 if F.w > 12 else 4
            for fl in range(floors):
                self.win_row(F, 0.0, -1, z1 + fl * H1, n, 0.95, 1.35, skip=fronts if fl == 0 else (), shut=shut, lit=lit)
                self.win_row(F, F.d, 1, z1 + fl * H1, n - 2, 0.95, 1.3, lit=lit)
            for lxw, out in ((0.0, -1), (F.w, 1)):
                self.side_window(F, lxw, F.d * 0.5, z1, 0.9, 1.3, out, lit)
                if floors > 1:
                    self.side_window(F, lxw, F.d * 0.5, z1 + H1, 0.9, 1.3, out, lit)
            self.gable_roof(F, base_z + height, F.d * 0.33, 0.4, roofm, along="x", wall=wall)
            if style == "farm":                                                  # wraparound porch
                pd = 2.6
                px_, py_ = F.p(F.w / 2, -pd / 2)
                B.box(px_, py_, -0.05, F.w + pd, pd, base_z + 0.05, m("#a9a29a", "planks"), bevel=0.02)
                sx_, sy_ = F.p(F.w + pd / 2, F.d / 2 - pd / 2)
                B.box(sx_, sy_, -0.05, pd, F.d + pd, base_z + 0.05, m("#a9a29a", "planks"), bevel=0.02)
                for k in range(int(F.w / 2.2) + 2):
                    qx, qy = F.p(-0.2 + k * 2.2, -pd + 0.15)
                    B.cyl(qx, qy, base_z, 0.1, 2.5, trim, 8)
                B.box(px_, py_, base_z + 2.5, F.w + pd + 0.3, pd + 0.3, 0.12, roofm, bevel=0.02)
                B.box(sx_, sy_, base_z + 2.5, pd + 0.3, F.d + pd + 0.3, 0.12, roofm, bevel=0.02)
            else:
                for dl in fronts:                                                # twin stoops with hoods
                    sx, sy = F.p(dl, -0.8)
                    B.box(sx, sy, -0.05, 1.9, 1.4, base_z, m("#b5b0a5", "concrete"), bevel=0.02)
                    hx, hy = F.p(dl, -0.6)
                    B.box(hx, hy, base_z + 2.4, 2.0, 1.2, 0.1, roofm, bevel=0.02)
        if style not in ("modern", "colonial", "cape") and R.random() < 0.55:
            chx, chy = F.p(F.w * R.choice([0.2, 0.8]), F.d * 0.6)
            B.box(chx, chy, base_z + height - 0.3, 0.75, 0.75, F.d * 0.35 + 1.3, m(R.choice(A.PAL["brick"]), "brick"))
            B.box(chx, chy, base_z + height + F.d * 0.35 + 1.0, 0.9, 0.9, 0.12, m("#5a5a5a"))
        if style in ("ranch", "craftsman") and R.random() < 0.35:
            self.bay_window(F, F.w * 0.25, z1, lit) if not any(abs(F.w * 0.25 - f) < 2 for f in fronts) else None
        # Flower boxes under some front windows; a flag or wreath now and then.
        if R.random() < 0.3:
            fx_, fy_ = F.p(F.w * 0.25, -0.3)
            B.box(fx_, fy_, z1 - 0.3, 1.2, 0.3, 0.25, m("#6b4a2e", "planks"))
            for k in range(5):
                qx, qy = F.p(F.w * 0.25 - 0.5 + k * 0.25, -0.3)
                B.ico(qx, qy, z1 - 0.02, 0.12, m(R.choice(A.PAL["flower"])), 0)
        if fronts and R.random() < 0.25:
            gx_, gy_ = F.p(fronts[0], -0.2)
            B.cyl(gx_, gy_, base_z + 1.9, 0.25, 0.08, m("#3f6b33"), 12)
        self.yard(b, lot, F)

    # ---------------- apartments ----------------
    def apartment(self, b):
        R, B, m = self.R, self.B, self.m
        F = A.Frame(b)
        lod = self.lod(b["x"], b["y"], b["w"], b["h"])
        if lod == 0:
            return
        floors = b.get("floors", 4)
        H1 = 3.0
        height = floors * H1
        base = m(R.choice(A.PAL["brick"]), "brick")
        upper_hex = R.choice(["#e8e1d3", "#d6dde2", "#c9b79a", "#b8c4b0", "#e3cfc0", "#9aa7b4"])
        upper = m(upper_hex, "plain")
        accent = m(R.choice(["#2f4858", "#7a3e2e", "#3d5a40", "#c88a2e", "#5a4a6b"]), "plain")
        cut = b["id"] in self.cut
        cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
        if lod == 1:
            B.box(cx, cy, 0, b["w"], b["h"], height, upper, bevel=0.03)
            return
        doors = [(F.local(d["x"] + 1.0, d["y"])[0], d["role"]) for d in b["doors"]]
        ipaint = m("#ece6da", rough=0.9)
        if cut:
            self.walls(F, H1, base, ipaint, cut_h=1.3, doors=doors)
            self.interior(b, F)
            return
        self.walls(F, H1, base, ipaint, doors=doors)                               # brick ground floor
        B.box(cx, cy, H1, b["w"], b["h"], height - H1, upper, bevel=0.03)          # upper floors
        trim = m("#e9e4d8", "concrete")
        lit = m("#2a3f52", "glass", alt="lit")
        self.window_mats.append(lit)
        glass = m("#2a3f52", "glass")
        rail = m("#2b2d30", metal=0.6, rough=0.4)
        rglass = m("#a9c4d4", "glass")
        bay = 3.6
        nb = int(F.w / bay)
        fd = [dl for dl, r_ in doors if r_ == "front"][0]
        for (ly, out) in ((0.0, -1), (F.d, 1)):
            for k in range(nb):
                lx = (k + 0.5) * F.w / nb
                if abs(lx - fd) < bay * 0.6 and out == -1:
                    continue
                for fl in range(floors):
                    z = fl * H1 + 0.95
                    self.window(F, lx - 0.7, ly, z, 0.9, 1.35, out, None, lit if R.random() < 0.4 else None)
                    if fl == 0:
                        self.window(F, lx + 0.7, ly, z, 0.9, 1.35, out, None, None)
                        continue
                    # Balcony door + balcony on alternating bays.
                    dx_, dy_ = F.p(lx + 0.7, ly + out * 0.12)
                    B.box(dx_, dy_, fl * H1, 1.0, 0.08, 2.2, lit if R.random() < 0.3 else glass, bevel=0)
                    if (k + fl) % 2 == 0:
                        bx_, by_ = F.p(lx, ly + out * 0.8)
                        B.box(bx_, by_, fl * H1 - 0.12, 2.8, 1.5, 0.14, trim, bevel=0.02)
                        fx_, fy_ = F.p(lx, ly + out * 1.52)
                        B.box(fx_, fy_, fl * H1 + 0.02, 2.8, 0.04, 1.0, rglass, bevel=0)
                        B.box(fx_, fy_, fl * H1 + 1.0, 2.84, 0.07, 0.06, rail, bevel=0)
                        for s in (-1, 1):
                            sx_, sy_ = F.p(lx + s * 1.4, ly + out * 0.8)
                            B.box(sx_, sy_, fl * H1 + 0.02, 0.05, 1.5, 1.0, rglass, bevel=0)
                        if R.random() < 0.4:
                            px_, py_ = F.p(lx - 0.8, ly + out * 0.9)
                            B.cyl(px_, py_, fl * H1 + 0.02, 0.18, 0.35, m("#9a6a4a"), 8)
                            B.ico(px_, py_, fl * H1 + 0.6, 0.3, m(R.choice(A.PAL["leaf"])), 1)
                        if R.random() < 0.3:
                            px_, py_ = F.p(lx + 0.6, ly + out * 0.9)
                            B.box(px_, py_, fl * H1 + 0.02, 0.45, 0.45, 0.45, m(R.choice(["#2e86ab", "#f2f2f2", "#c0392b"])), bevel=0.03)
            # Floor bands.
            for fl in range(1, floors):
                bx_, by_ = F.p(F.w / 2, ly + out * 0.08)
                B.box(bx_, by_, fl * H1 - 0.15, F.w + 0.1, 0.1, 0.18, trim, bevel=0.01)
        # Stair core: glazed vertical strip over the entrance, canopy, name, doors.
        sx_, sy_ = F.p(fd, -0.2)
        B.box(sx_, sy_, 0, 3.0, 0.5, height + 0.6, accent, bevel=0.03)
        B.box(sx_, sy_ - (0.27 if F.rot == 0 else -0.27), 0.3, 1.6, 0.05, height - 0.3, lit, bevel=0)
        cx2, cy2 = F.p(fd, -1.6)
        B.box(cx2, cy2, 2.8, 4.2, 2.8, 0.18, m("#2b2d30", metal=0.4), bevel=0.02)
        for s in (-1, 1):
            qx, qy = F.p(fd + s * 1.9, -2.8)
            B.box(qx, qy, 0, 0.12, 0.12, 2.8, m("#2b2d30", metal=0.6), bevel=0)
        dx2, dy2 = F.p(fd, -0.5)
        B.box(dx2, dy2, 0, 1.8, 0.08, 2.3, glass, bevel=0)
        tx_, ty_ = F.p(fd, -2.92)
        self.text((b.get("name") or "APARTMENTS").upper(), tx_, ty_, 2.98, 0.32, "#ffffff", rz=F.rot, emit=0.4)
        for s in (0.25, 0.75):                                                     # corner accent panels
            ax_, ay_ = F.p(0.4 if s < 0.5 else F.w - 0.4, -0.05)
            B.box(ax_, ay_, H1, 0.8, 0.1, height - H1, accent, bevel=0.01)
        self.flat_roof(b["x"], b["y"], b["w"], b["h"], height, 0.6)
        for k in range(2):                                                         # bike rack + bins
            bx2, by2 = F.p(fd + 4 + k * 0.8, -1.5)
            B.box(bx2, by2, 0, 0.06, 0.6, 0.8, m("#888888", metal=0.7), bevel=0)
        bx2, by2 = F.p(F.w - 2, F.d + 1.6)
        B.box(bx2, by2, 0, 2.2, 1.4, 1.4, m("#2f5a3a", rough=0.6))

    # ---------------- hospital ----------------
    def hospital(self, b):
        R, B, m = self.R, self.B, self.m
        F = A.Frame(b)
        lod = self.lod(b["x"], b["y"], b["w"], b["h"])
        if lod == 0:
            return
        floors = b.get("floors", 4)
        H1 = 3.8
        height = floors * H1
        white = m("#eceff1", "concrete")
        teal = m("#2f7f8a", rough=0.4)
        cut = b["id"] in self.cut
        tw, td = F.w * 0.36, F.d * 0.62                                            # tower footprint (visual)
        tlx = F.w * 0.62
        if lod == 1:
            B.box(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, 0, b["w"], b["h"], height, white)
            tx, ty = F.p(tlx, F.d * 0.55)
            B.box(tx, ty, height, tw, td, 4 * H1, white)
            return
        doors = [(F.local(d["x"] + 1.0, d["y"])[0], d["role"]) for d in b["doors"]]
        if cut:
            self.walls(F, height, white, m("#eef1f2", rough=0.9), cut_h=1.3, doors=doors)
            self.interior(b, F)
            self._hospital_site(b, F, height, cut=True)
            return
        self.walls(F, height, white, m("#eef1f2"), doors=doors)
        ribbon = m("#2c4a5e", "glass", alt="lit")
        self.window_mats.append(ribbon)
        mull = m("#b9c2c8", metal=0.6, rough=0.3)
        for fl in range(floors):
            z = fl * H1 + 1.0
            for (ly, out) in ((0.0, -1), (F.d, 1)):
                gx, gy = F.p(F.w / 2, ly + out * 0.13)
                B.box(gx, gy, z, F.w - 1.0, 0.1, 1.6, ribbon, bevel=0)
                for k in range(int(F.w / 1.6)):
                    mx_, my_ = F.p(0.5 + k * 1.6, ly + out * 0.18)
                    B.box(mx_, my_, z, 0.08, 0.06, 1.6, mull, bevel=0)
            for (lxw, out) in ((0.0, -1), (F.w, 1)):
                gx, gy = F.p(lxw + out * 0.13, F.d / 2)
                B.box(gx, gy, z, 0.1, F.d - 1.0, 1.6, ribbon, bevel=0)
            bx_, by_ = F.p(F.w / 2, -0.12)
            B.box(bx_, by_, fl * H1 + 2.75, F.w + 0.2, 0.25, 0.25, teal if fl == 0 else white, bevel=0.02)
        self.flat_roof(b["x"], b["y"], b["w"], b["h"], height, 0.9, m("#6b6f73", "asphalt", scale=0.5))
        # Tower (visual only: the simulation uses the ground floor plan).
        tf = 4
        tx, ty = F.p(tlx, F.d * 0.55)
        T = A.Frame({"x": 0, "y": 0, "w": tw, "h": td, "face": "S"})
        B.box(tx, ty, height, tw, td, tf * H1, white, bevel=0.04)
        for fl in range(tf):
            z = height + fl * H1 + 0.9
            for oy in (-td / 2, td / 2):
                gx, gy = F.p(tlx, F.d * 0.55 + oy + (-0.13 if oy < 0 else 0.13))
                B.box(gx, gy, z, tw - 0.8, 0.1, 1.9, ribbon, bevel=0)
            for ox in (-tw / 2, tw / 2):
                gx, gy = F.p(tlx + ox + (-0.13 if ox < 0 else 0.13), F.d * 0.55)
                B.box(gx, gy, z, 0.1, td - 0.8, 1.9, ribbon, bevel=0)
        sx_, sy_ = F.p(tlx, F.d * 0.55 - td / 2 - 0.2)
        B.box(sx_, sy_, height + tf * H1 - 1.6, tw * 0.8, 0.2, 1.2, teal, bevel=0.02)
        self.text((b.get("name") or "HOSPITAL").upper(), sx_, sy_ - (0.12 if F.rot == 0 else -0.12), height + tf * H1 - 1.4, 0.75, "#ffffff", rz=F.rot, emit=1.5)
        cxx, cxy = F.p(tlx - tw * 0.5 + 2.2, F.d * 0.55 - td / 2 - 0.25)                # the red cross on the tower
        B.box(cxx, cxy, height + tf * H1 - 3.6, 3.0, 0.2, 3.0, m("#ffffff", rough=0.4, emit=0.4), bevel=0.05)
        self.red_cross(cxx, cxy - (0.12 if F.rot == 0 else -0.12), height + tf * H1 - 3.4, 2.4, rz=F.rot)
        rz_ = height + tf * H1
        hx, hy = F.p(tlx, F.d * 0.55)
        B.box(hx, hy, rz_, tw + 0.3, td + 0.3, 0.3, m("#55595e", "concrete"), bevel=0.02)
        B.cyl(hx, hy, rz_ + 0.3, min(tw, td) * 0.42, 0.08, m("#3c4146", "concrete"), 24)
        B.cyl(hx, hy, rz_ + 0.36, min(tw, td) * 0.38, 0.03, m("#f2c14e", rough=0.5), 24)
        B.cyl(hx, hy, rz_ + 0.37, min(tw, td) * 0.35, 0.03, m("#3c4146", "concrete"), 24)
        for (sx, sy, w_, h_) in ((-1.2, 0, 0.6, 4.2), (1.2, 0, 0.6, 4.2), (0, 0, 2.4, 0.6)):
            B.box(hx + sx, hy + sy, rz_ + 0.4, w_, h_, 0.02, m("#ffffff", rough=0.5), bevel=0)
        bxr, byr = F.p(F.w * 0.2, F.d * 0.5)                                          # a cross on the low roof, seen from above
        self.red_cross(bxr, byr, height + 0.27, 6.0, flat=True)
        for k in range(6):                                                         # helipad edge lights
            a = k / 6 * 6.283
            B.box(hx + math.cos(a) * min(tw, td) * 0.42, hy + math.sin(a) * min(tw, td) * 0.42, rz_ + 0.38, 0.2, 0.2, 0.1,
                  m("#9fe870", emit=2.0), bevel=0)
        self._hospital_site(b, F, height, cut=False)

    def _hospital_site(self, b, F, height, cut):
        R, B, m = self.R, self.B, self.m
        fd = F.local(b["doors"][0]["x"] + 1, b["doors"][0]["y"])[0]
        glass = m("#2c4a5e", "glass")
        if not cut:                                                                  # two-storey glass lobby
            lx_, ly_ = F.p(fd, -2.5)
            B.box(lx_, ly_, 0, 10.0, 5.0, 7.0, glass, bevel=0.02)
            B.box(lx_, ly_, 7.0, 10.6, 5.6, 0.4, m("#eceff1", "concrete"), bevel=0.03)
            for k in range(6):
                mx_, my_ = F.p(fd - 5 + k * 2.0, -5.05)
                B.box(mx_, my_, 0, 0.12, 0.12, 7.0, m("#b9c2c8", metal=0.6), bevel=0)
            self.text("MAIN ENTRANCE", *F.p(fd, -5.2), 7.05, 0.42, "#2f7f8a", rz=F.rot, emit=0.3)
        # Emergency entrance at the side: canopy, red sign, ambulance bay.
        ex = F.w * 0.15
        cx_, cy_ = F.p(ex, -4.0)
        B.box(cx_, cy_, 4.2, 12.0, 8.0, 0.4, m("#eceff1", "concrete"), bevel=0.05)
        for sx in (-5.6, 5.6):
            for sy in (-7.6,):
                px_, py_ = F.p(ex + sx, sy)
                B.box(px_, py_, 0, 0.45, 0.45, 4.2, m("#b9bec2", "concrete"), bevel=0.03)
        rx_, ry_ = F.p(ex, -8.05)
        B.box(rx_, ry_, 4.25, 8.0, 0.2, 0.75, m("#c8201e", rough=0.4), bevel=0.02)
        self.text("EMERGENCY", rx_, ry_ - (0.12 if F.rot == 0 else -0.12), 4.38, 0.55, "#ffffff", rz=F.rot, emit=3.0)
        cr_x, cr_y = F.p(ex - 4.9, -8.2)                                             # red cross beside the sign
        B.box(cr_x, cr_y, 4.15, 1.0, 0.15, 1.0, m("#ffffff", rough=0.4, emit=0.5), bevel=0.02)
        self.red_cross(cr_x, cr_y - (0.1 if F.rot == 0 else -0.1), 4.25, 0.8, rz=F.rot)
        # Basement parking: a ramp down beside the building, a barrier arm and the P sign.
        px0 = F.w * 0.85
        for k in range(6):
            rx2, ry2 = F.p(px0, -3.0 - k * 1.0)
            B.box(rx2, ry2, -0.02 - k * 0.05, 5.0, 1.02, 0.05, m("#3f4245", "asphalt"), bevel=0)
        hx2, hy2 = F.p(px0, -2.2)
        B.box(hx2, hy2, 0.0, 5.6, 0.5, 2.6, m("#b9bec2", "concrete"), bevel=0.02)            # the portal over the way down
        B.box(hx2, hy2 - (0.26 if F.rot == 0 else -0.26), 0.0, 4.6, 0.04, 2.2, m("#0b0c0d", rough=0.9), bevel=0)
        self.text("PARKING", hx2, hy2 - (0.3 if F.rot == 0 else -0.3), 2.0, 0.34, "#ffffff", rz=F.rot, emit=0.4)
        bx3, by3 = F.p(px0 + 2.0, -7.0)
        B.box(bx3, by3, 0.0, 0.3, 0.3, 1.0, m("#c8201e", rough=0.4), bevel=0.02)
        B.box(bx3 - 1.4 if F.rot == 0 else bx3 + 1.4, by3, 0.95, 2.8, 0.08, 0.08, m("#f2f2f2", rough=0.4), bevel=0)   # barrier arm
        ps_x, ps_y = F.p(px0 - 3.4, -7.5)
        B.cyl(ps_x, ps_y, 0.0, 0.05, 2.6, m("#9aa3a8", metal=0.7), 6)
        B.box(ps_x, ps_y, 2.6, 0.9, 0.08, 0.9, m("#1f5fbf", rough=0.4, emit=0.3), bevel=0.02)
        self.text("P", ps_x, ps_y - (0.06 if F.rot == 0 else -0.06), 2.72, 0.7, "#ffffff", rz=F.rot, emit=0.6)
        for k in range(3):
            ax_, ay_ = F.p(ex - 3.5 + k * 3.5, -4.5)
            self.vehicle(ax_, ay_, math.pi / 2 if F.rot == 0 else -math.pi / 2, "ambulance")
        for k in range(4):                                                         # bay markings
            mx_, my_ = F.p(ex - 5.2 + k * 3.5, -4.5)
            B.box(mx_, my_, 0.01, 0.12, 8.0, 0.008, m("#f2c14e"), bevel=0)
        sx_, sy_ = F.p(fd + 14, -12)                                                # monument sign
        B.box(sx_, sy_, 0, 6.0, 0.8, 1.6, m("#8a857c", "stone"), bevel=0.04)
        self.text("GREYWATER COUNTY HOSPITAL", sx_, sy_ - (0.42 if F.rot == 0 else -0.42), 0.6, 0.38, "#ffffff", rz=F.rot, emit=0.3)
        for k in range(3):                                                         # flagpoles
            fx_, fy_ = F.p(fd - 9 + k * 1.6, -9)
            B.cyl(fx_, fy_, 0, 0.06, 9.5, m("#d8dde0", metal=0.9, rough=0.2), 8)
            B.box(fx_ + 0.75, fy_, 8.3, 1.5, 0.03, 1.0, m(["#b22234", "#2a5d8a", "#2f7f8a"][k], rough=0.8), bevel=0)

    # ---------------- fire station, gas, motel, restroom ----------------
    def fire(self, b):
        R, B, m = self.R, self.B, self.m
        F, lod = self.big_building(b, m("#a5493a", "brick"), 2, 4.2, band_glass=False)
        if lod != 2:                                   # far away, or a cutaway: no signs hanging over cut walls
            return
        red = m("#b3131a", rough=0.4)
        glass = m("#33495c", "glass")
        nb = 3
        for k in range(nb):                                                        # apparatus bay doors
            lx = 2.5 + k * 4.6
            dx_, dy_ = F.p(lx + 1.9, -0.12)
            B.box(dx_, dy_, 0, 4.2, 0.12, 4.0, red, bevel=0.02)
            for r_ in range(5):
                for c_ in range(4):
                    gx, gy = F.p(lx + 0.35 + c_ * 0.95, -0.2)
                    B.box(gx, gy, 0.3 + r_ * 0.72, 0.8, 0.04, 0.6, glass, bevel=0)
            ax_, ay_ = F.p(lx + 1.9, -6)
            B.box(ax_, ay_, -0.01, 4.4, 10.0, 0.04, m("#b9b4aa", "concrete"), bevel=0)
        self.vehicle(*F.p(2.5 + 1.9, -6.5), math.pi / 2 if F.rot == 0 else -math.pi / 2, "firetruck")
        self.vehicle(*F.p(2.5 + 4.6 + 1.9, -5.0), math.pi / 2 if F.rot == 0 else -math.pi / 2, "ambulance")
        tx, ty = F.p(F.w - 2.5, F.d * 0.5)                                          # hose tower
        B.box(tx, ty, 0, 4.0, 4.0, 15.0, m("#a5493a", "brick"))
        B.box(tx, ty, 15.0, 4.4, 4.4, 0.4, m("#e9e4d8", "concrete"))
        sx_, sy_ = F.p(F.w * 0.4, -0.2)
        B.box(sx_, sy_, 4.5, F.w * 0.6, 0.15, 0.8, m("#f2efe6", "concrete"), bevel=0.02)
        self.text((b.get("name") or "FIRE STATION").upper(), sx_, sy_ - (0.1 if F.rot == 0 else -0.1), 4.65, 0.42, "#b3131a", rz=F.rot)

    def gas(self, b):
        R, B, m = self.R, self.B, self.m
        F, lod = self.big_building(b, m("#e9e4d8", "plain"), 1, 4.0)
        if lod != 2:                                   # far away, or a cutaway: no signs hanging over cut walls
            return
        sx_, sy_ = F.p(F.w / 2, -0.2)
        B.box(sx_, sy_, 3.0, F.w - 1, 0.2, 0.9, m("#d62828", rough=0.4), bevel=0.02)
        self.text((b.get("name") or "GAS").upper(), sx_, sy_ - (0.12 if F.rot == 0 else -0.12), 3.15, 0.5, "#ffffff", rz=F.rot, emit=1.5)
        gx, gy = F.p(F.w / 2, -0.15)
        B.box(gx, gy, 0.4, F.w - 3, 0.1, 2.3, m("#ffe7b8", "glass", emit=0.4), bevel=0)
        ix, iy = F.p(1.0, -1.0)
        B.box(ix, iy, 0, 1.4, 0.8, 1.2, m("#f4f4f4"), bevel=0.04)                      # ice chest
        self.text("ICE", ix, iy - (0.42 if F.rot == 0 else -0.42), 0.6, 0.3, "#1f6fae", rz=F.rot)

    def fuel_canopy(self, f):
        B, m = self.B, self.m
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        if not self.lod(x, y, w, h):
            return
        cx, cy = x + w / 2, y + h / 2
        B.box(cx, cy, 5.0, w, h, 0.9, m("#f4f4f4", rough=0.4), bevel=0.05)
        B.box(cx, cy, 5.2, w + 0.05, h + 0.05, 0.5, m("#d62828", rough=0.4), bevel=0.02)
        light = m("#ffffff", emit=0.0)
        self.lamp_mats.append(light)
        B.box(cx, cy, 4.98, w - 1, h - 1, 0.02, light, bevel=0)
        for k in range(3):
            px = x + 4 + k * (w - 8) / 2
            for py in (cy,):
                B.box(px, py, 0, 1.6, 4.0, 0.25, m("#c9c5bb", "concrete"), bevel=0.04)     # island
                B.box(px, py, 0.25, 0.3, 0.3, 4.75, m("#d9d9d6", metal=0.4), bevel=0.02)
                for s in (-1, 1):
                    B.box(px, py + s * 1.2, 0.25, 0.7, 0.5, 1.7, m("#f2f2f2", rough=0.4), bevel=0.05)  # pumps
                    B.box(px, py + s * 1.2, 1.35, 0.72, 0.52, 0.25, m("#d62828", rough=0.4), bevel=0.02)
                    B.box(px + 0.36, py + s * 1.2, 1.0, 0.02, 0.3, 0.3, m("#2b3a48", emit=0.5), bevel=0)
            if self.R.random() < 0.6:
                self.vehicle(px + 2.6, cy + self.R.choice([-2.5, 2.5]), self.R.choice([0, math.pi]))

    def pylon(self, f):
        B, m = self.B, self.m
        x, y = f["x"], f["y"]
        if not self.lod(x, y):
            return
        B.box(x, y, 0, 0.5, 0.5, 6.0, m("#55595e", metal=0.5), bevel=0.03)
        B.box(x, y, 6.0, 0.6, 3.6, 2.2, m("#1f2f4a" if "MOTEL" in f["text"] else "#d62828", rough=0.4), bevel=0.05)
        self.text(f["text"], x - 0.32, y, 6.8, 0.55, "#ffd36b" if "MOTEL" in f["text"] else "#ffffff", rz=-math.pi / 2, emit=3.0)

    def motel(self, b):
        R, B, m = self.R, self.B, self.m
        F, lod = self.big_building(b, m("#e9d8b6", "plain"), 1, 3.2)
        if lod != 2:                                   # far away, or a cutaway: no signs hanging over cut walls
            return
        n = int(F.w / 4)
        for k in range(n):
            lx = 1.6 + k * 4.0
            self.door_detail(F, lx, 0.0, 0.0, -1, R.choice(["#2f7f8a", "#c8641e", "#b3131a", "#2a5d8a"]), "panel")
            self.window(F, lx + 1.7, 0.0, 1.0, 1.1, 1.0, -1, None, None)
            ax_, ay_ = F.p(lx + 1.7, -0.45)
            B.box(ax_, ay_, 0.45, 0.8, 0.5, 0.45, m("#c9cdd0", metal=0.4), bevel=0.03)      # AC unit
        cx_, cy_ = F.p(F.w / 2, -1.2)
        B.box(cx_, cy_, 2.8, F.w + 0.4, 2.4, 0.15, m("#2f7f8a", rough=0.5), bevel=0.02)   # walkway canopy
        for k in range(int(F.w / 4) + 1):
            px_, py_ = F.p(k * 4.0, -2.3)
            B.box(px_, py_, 0, 0.15, 0.15, 2.8, m("#e9e4d8"), bevel=0.02)
        wx, wy = F.p(F.w / 2, -1.2)
        B.box(wx, wy, -0.01, F.w, 2.4, 0.06, m("#c4bfb4", "concrete"), bevel=0)
        vx, vy = F.p(F.w - 1.0, -0.6)
        B.box(vx, vy, 0, 1.0, 0.8, 1.9, m("#d62828", emit=0.3), bevel=0.04)                # vending machine

    def restroom(self, b):
        R, B, m = self.R, self.B, self.m
        F = A.Frame(b)
        if not self.lod(b["x"], b["y"], b["w"], b["h"]):
            return
        wall = m("#a5573f", "brick")
        self.walls(F, 3.0, wall, m("#e6e2d8"), doors=[(F.w / 2, "front")])
        self.gable_roof(F, 3.0, 1.4, 0.4, m("#3e4a52", "shingle"), along="x", wall=wall)
        self.door_detail(F, F.w / 2, 0.0, 0.0, -1, "#2a5d8a", "panel")
