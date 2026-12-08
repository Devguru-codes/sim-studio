"""Animal meshes: dogs (6 breeds), cattle (Holstein / Angus / Hereford), hens. Face +y.
Slots: 0 coat, 1 second coat/pattern, 2 dark (eyes, nose, hooves), 3 accent (comb, collar, horns)."""
import bmesh, bpy, mathutils

DOGS = [  # (coat, second, scale, leg, ear_up)
    ("#c8913f", "#f2e2c4", 1.0, 1.0, False),     # golden retriever
    ("#1c1c1c", "#c8913f", 1.0, 1.05, True),     # shepherd
    ("#f2f2ee", "#1c1c1c", 0.8, 0.9, False),     # dalmatian-ish
    ("#6b4a2e", "#e8d8bf", 0.65, 0.7, False),    # beagle
    ("#2b2b2b", "#2b2b2b", 1.1, 1.1, False),     # lab
    ("#d9c9a8", "#ffffff", 0.55, 0.65, True),    # terrier
]
COWS = [("#f4f4f2", "#1a1a1a"), ("#1a1a1a", "#1a1a1a"), ("#7a3b1f", "#f4f4f2")]
HENS = ["#f4f1ea", "#9a5a2e", "#3a2a1a"]


def _mk(name, build):
    bm = bmesh.new()

    def part(sx, sy, sz, x, y, z, slot, bev=0.02):
        r = bmesh.ops.create_cube(bm, size=1, matrix=mathutils.Matrix.Translation((x, y, z + sz / 2)) @ mathutils.Matrix.Diagonal((sx, sy, sz, 1)))
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = slot
        b = min(bev, sx * 0.3, sy * 0.3, sz * 0.3)
        if b > 0.003:
            bmesh.ops.bevel(bm, geom=list({e for v in r["verts"] for e in v.link_edges}), offset=b, segments=1, affect="EDGES",
                            clamp_overlap=True, material=slot)

    build(part)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def dog(name, breed):
    coat, second, s, leg, ear_up = DOGS[breed % len(DOGS)]

    def b(part):
        L = 0.28 * leg * s
        for (x, y) in ((-0.1, 0.2), (0.1, 0.2), (-0.1, -0.2), (0.1, -0.2)):
            part(0.07 * s, 0.07 * s, L, x * s, y * s, 0, 0)
        part(0.24 * s, 0.6 * s, 0.24 * s, 0, 0, L, 0)                       # body
        part(0.2 * s, 0.3 * s, 0.12 * s, 0, 0.05 * s, L - 0.02 * s, 1)       # chest/belly
        part(0.2 * s, 0.22 * s, 0.2 * s, 0, 0.36 * s, L + 0.12 * s, 0)       # head
        part(0.11 * s, 0.14 * s, 0.1 * s, 0, 0.52 * s, L + 0.12 * s, 1)      # muzzle
        part(0.05 * s, 0.03 * s, 0.04 * s, 0, 0.6 * s, L + 0.18 * s, 2)      # nose
        for sx in (-1, 1):
            part(0.03 * s, 0.02 * s, 0.03 * s, sx * 0.06 * s, 0.47 * s, L + 0.25 * s, 2)       # eyes
            if ear_up:
                part(0.05 * s, 0.03 * s, 0.1 * s, sx * 0.07 * s, 0.33 * s, L + 0.32 * s, 0)
            else:
                part(0.04 * s, 0.08 * s, 0.14 * s, sx * 0.11 * s, 0.34 * s, L + 0.12 * s, 1)
        part(0.04 * s, 0.22 * s, 0.04 * s, 0, -0.38 * s, L + 0.2 * s, 0)    # tail
        part(0.21 * s, 0.05 * s, 0.04 * s, 0, 0.27 * s, L + 0.14 * s, 3)    # collar
    return _mk(name, b)


def cow(name, kind):
    def b(part):
        for (x, y) in ((-0.25, 0.65), (0.25, 0.65), (-0.25, -0.65), (0.25, -0.65)):
            part(0.15, 0.15, 0.75, x, y, 0, 0)
            part(0.16, 0.16, 0.08, x, y, 0, 2)                              # hooves
        part(0.75, 1.75, 0.75, 0, 0, 0.75, 0, bev=0.12)                      # body
        if kind == 0:                                                       # Holstein patches
            for (x, y, z, sx, sy) in ((0.38, 0.3, 1.0, 0.02, 0.5), (-0.38, -0.4, 0.95, 0.02, 0.6), (0.0, -0.1, 1.5, 0.5, 0.6)):
                part(sx if sx > 0.05 else 0.02, sy, 0.35, x, y, z - 0.2, 1, bev=0.0)
        if kind == 2:                                                       # Hereford white face/belly
            part(0.6, 1.4, 0.15, 0, 0, 0.72, 1, bev=0.0)
        part(0.42, 0.5, 0.45, 0, 1.05, 1.15, 0 if kind != 2 else 1, bev=0.08)   # head
        part(0.34, 0.2, 0.25, 0, 1.33, 1.1, 1 if kind == 0 else 2, bev=0.05)    # muzzle
        for sx in (-1, 1):
            part(0.14, 0.08, 0.08, sx * 0.28, 1.0, 1.45, 0)                  # ears
            part(0.04, 0.03, 0.04, sx * 0.15, 1.28, 1.38, 2)                 # eyes
            if kind == 2:
                part(0.05, 0.05, 0.16, sx * 0.17, 1.0, 1.55, 3)              # horns
        part(0.06, 0.06, 0.6, 0, -0.9, 0.85, 0)                             # tail
        part(0.3, 0.3, 0.12, 0, 0.3, 0.68, 3 if kind == 0 else 0)          # udder (pink on dairy cows)
    return _mk(name, b)


def hen(name, kind):
    def b(part):
        for x in (-0.04, 0.04):
            part(0.02, 0.02, 0.12, x, 0, 0, 3)
        part(0.18, 0.26, 0.17, 0, 0, 0.12, 0, bev=0.05)
        part(0.1, 0.1, 0.12, 0, 0.13, 0.27, 0, bev=0.03)
        part(0.04, 0.06, 0.03, 0, 0.2, 0.31, 3)                             # beak
        part(0.03, 0.08, 0.05, 0, 0.12, 0.39, 1)                            # comb
        part(0.12, 0.06, 0.12, 0, -0.14, 0.25, 0, bev=0.02)                 # tail
    return _mk(name, b)


def materials(M, kind, breed):
    if kind == 0:
        c, s2 = DOGS[breed % len(DOGS)][:2]
        return [M.get(c, rough=0.9), M.get(s2, rough=0.9), M.get("#141414", rough=0.3), M.get("#c0392b", rough=0.5)]
    if kind == 1:
        c, s2 = COWS[breed % len(COWS)]
        return [M.get(c, rough=0.9), M.get(s2, rough=0.9), M.get("#2a2420", rough=0.6), M.get("#e8b4b4" if breed % 3 == 0 else "#d9cfb8", rough=0.7)]
    return [M.get(HENS[breed % len(HENS)], rough=0.9), M.get("#d62828", rough=0.6), M.get("#141414"), M.get("#e8a33a", rough=0.6)]
