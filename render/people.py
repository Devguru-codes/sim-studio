"""Person generator: a unique low-poly figure per resident, driven by the simulation's attributes
(years, sex, body type, profession). Faces (eyes, brows, nose, mouth, ears, beard, glasses),
8 hair styles, job outfits and headwear, age-specific proportions and posture.

Material slots: 0 top, 1 bottom, 2 skin, 3 hair, 4 shoes, 5 blood, 6 eye-glow, 7 accent, 8 dark detail.
"""
import math, random
import bmesh, bpy, mathutils

SKIN = ["#f6d5b8", "#f1c27d", "#e0ac69", "#c68642", "#a1665e", "#8d5524", "#5c3a21", "#ffdbac", "#d9a77c", "#3f2a1d"]
HAIR = ["#1a1410", "#2b1d14", "#4a2f1b", "#6b4423", "#a0743b", "#c9a15a", "#e2c27a", "#7a2e1a", "#2a2a2a", "#b5542a", "#5a3a28"]
DYED = ["#d64f9a", "#3f6fd6", "#7a3fd6", "#2fb6a6", "#e8e8e8"]
IRIS = ["#4a2f1b", "#2b1d14", "#3a6ea5", "#5a8a4a", "#7a6a3a", "#6f7f8a"]
GREY = ["#9a9a9a", "#bdbdbd", "#d9d9d9", "#efefef", "#7d7d7d"]
CASUAL = ["#2e86ab", "#c0392b", "#27ae60", "#8e44ad", "#f39c12", "#ecf0f1", "#d35400", "#16a085", "#f4d03f",
          "#34495e", "#e84393", "#6c5ce7", "#00b894", "#fab1a0", "#2d3436", "#b2bec3"]
PANTS = ["#2c3e50", "#34495e", "#4a3b2a", "#1f2a36", "#6b6b6b", "#3d4f3a", "#8a7a5a", "#3b5998", "#2f4f6f", "#c8b89a"]


def look_for(i, a, R):
    """Pick outfit, hair, headwear and face details for person i from attributes a."""
    y, sex, prof = a["years"], a["sex"], a["prof"]
    L = {"skin": R.choice(SKIN), "top": R.choice(CASUAL), "bottom": R.choice(PANTS), "shoes": R.choice(["#1c1c1c", "#f2f2f2", "#5a3a22", "#2e4a7d"]),
         "accent": None, "outfit": "casual", "hat": None, "skirt": sex == 0 and y >= 6 and R.random() < 0.22, "short_sleeves": R.random() < 0.5}
    if y >= 70:
        L["hair_col"] = R.choice(GREY)
    elif y >= 50:
        L["hair_col"] = R.choice(GREY + HAIR) if R.random() < 0.5 else R.choice(HAIR)
    else:
        L["hair_col"] = R.choice(DYED) if (14 <= y <= 30 and R.random() < 0.06) else R.choice(HAIR)
    L["iris"] = R.choice(IRIS)
    L["lips"] = R.choice(["#b5483f", "#9c2f3a", "#c0566a"]) if (sex == 0 and 16 <= y <= 70 and R.random() < 0.35) else None
    L["nose"] = R.uniform(0.85, 1.25) * (1.15 if sex == 1 else 1.0) * (1.1 if y >= 60 else 1.0) * (0.75 if y < 13 else 1.0)
    L["head"] = (R.uniform(0.94, 1.06), R.uniform(0.95, 1.08))              # width, height
    L["earrings"] = sex == 0 and y >= 12 and R.random() < 0.35
    L["headphones"] = 13 <= y <= 25 and R.random() < 0.12
    L["rifle"] = False
    if sex == 0:
        L["hair"] = R.choice(["long", "long", "ponytail", "bun", "short", "curly"] if y < 65 else ["short", "bun", "curly", "short"])
    else:
        L["hair"] = R.choice(["short", "short", "buzz", "curly", "long"] if y < 50 else ["short", "bald", "bald", "buzz"])
        if 13 <= y <= 20 and R.random() < 0.08:
            L["hair"] = "mohawk"
    L["beard"] = sex == 1 and y >= 20 and R.random() < 0.38
    L["mustache"] = sex == 1 and y >= 30 and not L["beard"] and R.random() < 0.18
    L["glasses"] = (y >= 45 and R.random() < 0.45) or (12 <= y < 45 and R.random() < 0.15)
    L["cane"] = y >= 78 and R.random() < 0.5
    L["backpack"] = 6 <= y <= 22 and prof == "student" and R.random() < 0.75
    # Job outfits.
    if prof == "nurse":
        c = R.choice(["#6fa8a0", "#5b8fc9", "#8e7cc3", "#3d8b7a"])
        L.update(top=c, bottom=c, outfit="scrubs", skirt=False, short_sleeves=True)
    elif prof == "doctor":
        L.update(top="#5b8fc9", bottom="#5b8fc9", accent="#f7f7f7", outfit="coat", skirt=False)
    elif prof == "police":
        L.update(top="#26344f", bottom="#1d2638", accent="#c9a227", outfit="police", hat="police", skirt=False)
    elif prof == "firefighter":
        L.update(top="#6b4f2a", bottom="#3a3324", accent="#c8a24a", outfit="turnout", skirt=False)
    elif prof == "construction":
        L.update(bottom="#3b5998", accent="#ff7a00", outfit="vest", hat="hardhat", skirt=False)
    elif prof == "chef":
        L.update(top="#f7f7f7", bottom="#2b2b2b", accent="#f7f7f7", outfit="apron", hat="chef", skirt=False)
    elif prof == "mechanic":
        c = R.choice(["#2f3e5a", "#4a4a4a", "#2f4a3a"])
        L.update(top=c, bottom=c, outfit="coveralls", skirt=False)
    elif prof == "farmer":
        L.update(top=R.choice(["#b03a2e", "#3a6ea5", "#d9c9a3"]), bottom="#3b5998", accent="#3b5998", outfit="overalls",
                 hat="straw" if R.random() < 0.6 else "cap", skirt=False)
    elif prof == "patient":
        L.update(top="#cfe3ef", bottom="#cfe3ef", outfit="gown", skirt=True, short_sleeves=True, shoes="#e6e6e6")
    elif prof == "student" and y >= 11:
        L.update(accent=R.choice(CASUAL), outfit="hoodie", hat="beanie" if R.random() < 0.15 else None)
    elif prof in ("office", "teacher"):
        L.update(top=R.choice(["#ffffff", "#cfe0f2", "#f2e6d0", "#d9d9e8"]), accent=R.choice(["#7a1f2b", "#1f3a7a", "#2b2b2b", "#3d5a40"]),
                 outfit="tie" if sex == 1 else "blouse", bottom=R.choice(["#2b2b2b", "#3a3f4a", "#5a4a3a"]))
    elif prof == "clerk":
        L.update(top=R.choice(["#c0392b", "#2e86ab", "#27ae60"]), outfit="polo", accent="#ffffff")
    elif prof == "bartender":
        L.update(top="#1c1c1c", bottom="#1c1c1c", accent="#3a2a1a", outfit="apron", skirt=False)
    elif prof == "hunter":
        L.update(top="#4a5d23", accent="#ff6a00", outfit="vest", hat="cap", skirt=False)
    elif prof == "trucker":
        L.update(top=R.choice(["#b03a2e", "#2e4a7d", "#4a5d23"]), hat="cap", outfit="casual", skirt=False)
    elif prof == "veteran":
        L.update(accent="#4b5320", outfit="jacket")
    elif prof == "retiree":
        L.update(accent=R.choice(["#8a7a5a", "#5a4a6b", "#7a5a4a", "#a0a0a0"]), outfit="cardigan", bottom=R.choice(["#8a7a5a", "#5a5a5a", "#c8b89a"]))
    elif prof == "soldier":
        L.update(top="#6b6a4a", bottom="#5f5d42", accent="#3b4026", outfit="soldier", hat="helmet", skirt=False, short_sleeves=False,
                 shoes="#3a2f22", rifle=True)
    if a.get("prepper") and y >= 18:
        L.update(accent="#4a4a3a", outfit="vest", hat=L["hat"] or "cap", rifle=True, top=R.choice(["#5a5f3a", "#3a3d40", "#6b4a2e"]))
    if a.get("gun") and prof in ("police", "hunter", "farmer", "veteran"):
        L["rifle"] = prof != "police"
    if L["hat"] is None and sex == 1 and 15 <= y < 60 and R.random() < 0.1:
        L["hat"] = "cap"
    if L["outfit"] in ("scrubs", "coat", "police", "turnout", "vest", "coveralls", "overalls", "apron", "gown", "tie", "polo"):
        L["skirt"] = L["skirt"] and L["outfit"] == "gown"
    return L


def build_mesh(name, a, L, R, zombie=False, scale=1.25):
    """One person's mesh. a: attributes (years, sex, body); L: look from look_for()."""
    y, sex, body = a["years"], a["sex"], a["body"]
    if y < 13:
        H = 0.78 + y * 0.065
    else:
        H = (1.63 if sex == 0 else 1.77) * (0.95 if y < 16 else 1.0) * (0.96 if y >= 70 else 1.0)
    H *= R.uniform(0.96, 1.04)
    k = H / 1.76                                                             # vertical scale
    wb = {0: 0.86, 1: 1.0, 2: 1.32}[body] * (0.85 if y < 13 else 1.0)       # width
    shoulder = wb * (0.9 if sex == 0 else 1.0)
    hips = wb * (1.06 if sex == 0 else 1.0)
    child = y < 13
    head_r = 0.155 * (1.12 if child else 1.0)
    bm = bmesh.new()
    S = scale

    def part(sx, sy, sz, x, yy, z, slot, rx=0.0, bev=0.022):
        M_ = mathutils.Matrix.Translation((x * S, yy * S, (z + sz / 2) * S)) @ mathutils.Matrix.Rotation(rx, 4, "X") @ \
            mathutils.Matrix.Diagonal((sx * S, sy * S, sz * S, 1))
        r = bmesh.ops.create_cube(bm, size=1, matrix=M_)
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = slot
        b = min(bev * S, sx * S * 0.3, sy * S * 0.3, sz * S * 0.3)
        if b > 0.003:
            bmesh.ops.bevel(bm, geom=list({e for v in r["verts"] for e in v.link_edges}), offset=b, segments=1, affect="EDGES",
                            clamp_overlap=True, material=slot)          # bevel faces keep the part's material

    def ball(r, x, yy, z, slot, sub=1, sx=1.0, sy=1.0, sz=1.0):
        res = bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r * S,
                                         matrix=mathutils.Matrix.Translation((x * S, yy * S, z * S)) @ mathutils.Matrix.Diagonal((sx, sy, sz, 1)))
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = slot

    def cone(r1, r2, h, x, yy, z, slot, seg=10):
        res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1 * S, radius2=r2 * S, depth=h * S,
                                    matrix=mathutils.Matrix.Translation((x * S, yy * S, (z + h / 2) * S)))
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = slot

    leg_h = 0.8 * k
    torso_h = 0.6 * k
    waist = leg_h
    neck_z = waist + torso_h
    head_z = neck_z + 0.06 * k + head_r
    # Shoes and legs (or a skirt / gown). Vertex ranges are recorded so the renderer can swing them.
    rig = {"legs": [], "arms": [], "hip_z": leg_h * S, "shoulder_z": (waist + torso_h - 0.06) * S}
    for sx in (-0.1, 0.1):
        v0 = len(bm.verts)
        part(0.13 * hips, 0.25, 0.08, sx * hips, 0.03, 0.0, 4)
        if L["skirt"]:
            part(0.1, 0.11, leg_h * 0.55, sx * 0.8 * hips, 0, 0.06, 2)
        else:
            part(0.15 * hips, 0.17, leg_h - 0.06, sx * hips, 0, 0.06, 1)
        rig["legs"].append([v0, len(bm.verts), 1 if sx > 0 else -1])
    if L["skirt"]:
        cone(0.27 * hips, 0.2 * hips, leg_h * 0.5, 0, 0, leg_h * 0.48, 0 if L["outfit"] == "gown" else 1)
    # Torso (heavier builds get a belly), neck.
    part(0.42 * shoulder, 0.24 * wb, torso_h, 0, 0, waist, 0)
    if body == 2:
        part(0.36 * wb, 0.12, torso_h * 0.55, 0, 0.12 * wb, waist + 0.05, 0)
    part(0.1, 0.1, 0.08 * k, 0, 0, neck_z - 0.02, 2)
    # Arms: sleeves + hands (zombies reach forward).
    for sx in (-1, 1):
        ax = sx * (0.21 * shoulder + 0.065)
        v0 = len(bm.verts)
        if zombie:
            part(0.11, 0.5, 0.11, ax, 0.25, neck_z - 0.16, 0)
            part(0.1, 0.12, 0.1, ax, 0.55, neck_z - 0.16, 2)
        else:
            sleeve = torso_h * (0.45 if L["short_sleeves"] else 0.92)
            part(0.11, 0.12, sleeve, ax, 0, neck_z - 0.04 - sleeve, 0)
            if L["short_sleeves"]:
                part(0.095, 0.105, torso_h * 0.5, ax, 0, neck_z - 0.04 - torso_h * 0.95, 2)
            part(0.1, 0.1, 0.11, ax, 0, neck_z - 0.04 - torso_h - 0.1, 2)
        rig["arms"].append([v0, len(bm.verts), sx])
    # Outfit layers (slot 7 = accent).
    o = L["outfit"]
    if o == "coat":
        part(0.46 * shoulder, 0.27 * wb, torso_h + leg_h * 0.55, 0, 0, waist - leg_h * 0.55, 7)
    elif o in ("vest", "turnout"):
        part(0.44 * shoulder, 0.26 * wb, torso_h * 0.85, 0, 0, waist + 0.05, 7)
        if o == "turnout":
            part(0.45 * shoulder, 0.27 * wb, 0.06, 0, 0, waist + torso_h * 0.3, 8)
            part(0.45 * shoulder, 0.27 * wb, 0.04, 0, 0, waist + torso_h * 0.3 + 0.01, 7)
        else:
            part(0.45 * shoulder, 0.265 * wb, 0.05, 0, 0, waist + torso_h * 0.45, 8)          # reflective band
    elif o == "apron":
        part(0.34 * hips, 0.04, leg_h * 0.6 + torso_h * 0.7, 0, 0.13 * wb, waist - leg_h * 0.6 + 0.05, 7)
    elif o == "overalls":
        part(0.3 * shoulder, 0.03, torso_h * 0.55, 0, 0.125 * wb, waist, 7)
        for sx in (-0.1, 0.1):
            part(0.05, 0.25 * wb, 0.04, sx, 0, neck_z - 0.06, 7)
    elif o == "hoodie":
        part(0.44 * shoulder, 0.26 * wb, torso_h * 0.95, 0, 0, waist, 7)
        part(0.26, 0.1, 0.16, 0, -0.17 * wb, neck_z - 0.1, 7)                    # hood
        part(0.2, 0.03, 0.12, 0, 0.13 * wb, waist + 0.1, 7)                       # pouch
    elif o in ("cardigan", "jacket"):
        for sx in (-1, 1):
            part(0.19 * shoulder, 0.26 * wb, torso_h * 0.98, sx * 0.12 * shoulder, 0, waist, 7)
    elif o == "tie":
        part(0.06, 0.02, torso_h * 0.7, 0, 0.125 * wb, waist + torso_h * 0.25, 7)
    elif o == "polo":
        part(0.08, 0.02, 0.05, 0.1 * shoulder, 0.125 * wb, waist + torso_h * 0.7, 7)   # name tag
    elif o == "soldier":
        part(0.45 * shoulder, 0.29 * wb, torso_h * 0.7, 0, 0, waist + torso_h * 0.2, 7)        # plate carrier
        for sx in (-0.1, 0.0, 0.1):
            part(0.07, 0.05, 0.1, sx, 0.16 * wb, waist + torso_h * 0.3, 7, bev=0.01)          # mag pouches
        part(0.44 * shoulder, 0.26 * wb, 0.06, 0, 0, waist, 8)
    elif o == "police":
        part(0.44 * shoulder, 0.26 * wb, 0.07, 0, 0, waist, 8)                     # duty belt
        part(0.05, 0.02, 0.06, -0.1 * shoulder, 0.125 * wb, waist + torso_h * 0.7, 7)  # badge
    if L["backpack"]:
        part(0.3, 0.14, 0.38 * k, 0, -0.18 * wb, waist + 0.12, 7 if L["accent"] else 1)
    # Head + face (face points +y).
    hw_, hh_ = L.get("head", (1.0, 1.0))
    ball(head_r, 0, 0.0, head_z, 2, sub=2, sx=hw_, sy=1.0, sz=hh_)
    for sx in (-1, 1):
        part(0.035, 0.05, 0.07, sx * head_r * 0.98, -0.01, head_z - 0.035, 2, bev=0.008)   # ears
        part(0.045, 0.02, 0.034, sx * 0.055, head_r * 0.9, head_z + 0.01, 9, bev=0.004)    # eye whites
        part(0.022, 0.012, 0.026, sx * 0.055, head_r * 0.94, head_z + 0.008, 10, bev=0.0)  # iris
        part(0.01, 0.008, 0.012, sx * 0.055, head_r * 0.955, head_z + 0.008, 8, bev=0.0)   # pupil
        part(0.055, 0.02, 0.014, sx * 0.055, head_r * 0.88, head_z + 0.05, 3, bev=0.0)     # brows
        if zombie:
            part(0.03, 0.02, 0.03, sx * 0.055, head_r * 0.92, head_z + 0.01, 6, bev=0.0)
    nz = L.get("nose", 1.0)
    part(0.03 * nz, 0.05 * nz, 0.055 * nz, 0, head_r * 0.98, head_z - 0.03, 2, bev=0.008)    # nose
    if zombie:
        part(0.08, 0.02, 0.04, 0, head_r * 0.88, head_z - 0.08, 8, bev=0.0)                 # open jaw
    else:
        part(0.075, 0.02, 0.022, 0, head_r * 0.88, head_z - 0.078, 11, bev=0.004)          # lips
        part(0.06, 0.021, 0.006, 0, head_r * 0.89, head_z - 0.078, 8, bev=0.0)             # mouth line
    if y >= 62 and not zombie:                                                              # forehead lines
        for dz in (0.085, 0.105):
            part(0.09, 0.015, 0.005, 0, head_r * 0.86, head_z + dz, 8, bev=0.0)
    if y < 10 and not zombie:                                                               # rosy cheeks
        for sx in (-1, 1):
            part(0.035, 0.012, 0.025, sx * 0.08, head_r * 0.86, head_z - 0.035, 11, bev=0.0)
    if L.get("earrings"):
        for sx in (-1, 1):
            ball(0.012, sx * head_r * 1.02, 0.0, head_z - 0.075, 12, sub=0)
    if L.get("headphones"):
        for sx in (-1, 1):
            part(0.04, 0.07, 0.08, sx * head_r * 1.05, -0.01, head_z - 0.04, 7, bev=0.01)
        part(head_r * 2.2, 0.03, 0.03, 0, -0.01, head_z + head_r * 1.0, 7, bev=0.0)
    if L["beard"]:
        part(head_r * 1.55, 0.12, 0.1, 0, head_r * 0.45, head_z - head_r * 0.85, 3, bev=0.02)
    if L["mustache"]:
        part(0.09, 0.03, 0.025, 0, head_r * 0.93, head_z - 0.05, 3, bev=0.0)
    if L["glasses"]:
        for sx in (-1, 1):
            part(0.06, 0.012, 0.045, sx * 0.058, head_r * 0.97, head_z + 0.012, 8, bev=0.0)
        part(0.04, 0.01, 0.01, 0, head_r * 0.97, head_z + 0.02, 8, bev=0.0)
    # Hair.
    hs = L["hair"]
    if hs != "bald" and L["hat"] not in ("hardhat", "police", "chef"):
        cap_z = head_z + head_r * (0.18 if hs != "buzz" else 0.24)
        ball(head_r * (1.1 if hs != "buzz" else 1.03), 0, -0.035, cap_z, 3, sub=2, sz=0.82)
        if hs not in ("buzz",):                                    # fringe so the hairline reads from the front
            part(head_r * 1.7, 0.06, 0.07, 0, head_r * 0.72, head_z + head_r * 0.55, 3, bev=0.015)
    elif hs == "bald":
        for sx in (-1, 1):
            part(0.04, head_r * 1.2, 0.07, sx * head_r * 0.95, -0.03, head_z - 0.01, 3, bev=0.01)
    if hs == "long":
        part(head_r * 2.0, 0.08, 0.32 * k, 0, -head_r * 0.75, head_z - 0.28 * k, 3)
    elif hs == "ponytail":
        part(0.08, 0.08, 0.24 * k, 0, -head_r * 1.15, head_z - 0.16 * k, 3)
    elif hs == "bun":
        ball(0.07, 0, -head_r * 0.7, head_z + head_r * 0.65, 3)
    elif hs == "curly":
        for (dx, dy, dz) in ((-0.09, 0, 0.1), (0.09, 0, 0.1), (0, -0.08, 0.12), (0, 0.04, 0.14), (-0.07, -0.07, 0.03), (0.07, -0.07, 0.03)):
            ball(0.075, dx, dy, head_z + dz, 3)
    elif hs == "mohawk":
        part(0.05, head_r * 1.6, 0.1, 0, -0.02, head_z + head_r * 0.85, 3)
    # Headwear.
    hat = L["hat"]
    top = head_z + head_r * 0.75
    if hat == "police":
        cone(head_r * 1.05, head_r * 1.15, 0.09, 0, 0, top - 0.02, 1)
        part(0.18, 0.1, 0.02, 0, head_r * 0.95, top - 0.02, 8, bev=0.0)
    elif hat == "hardhat":
        ball(head_r * 1.12, 0, 0, top - 0.04, 7, sz=0.65)
        cone(head_r * 1.35, head_r * 1.35, 0.02, 0, 0, top - 0.06, 7, 14)
    elif hat == "chef":
        cone(head_r * 0.95, head_r * 1.15, 0.24, 0, 0, top - 0.04, 7)
    elif hat == "straw":
        cone(head_r * 2.2, head_r * 2.2, 0.025, 0, 0, top - 0.05, 4, 16)
        cone(head_r * 1.0, head_r * 0.9, 0.12, 0, 0, top - 0.04, 4, 12)
    elif hat == "cap":
        ball(head_r * 1.08, 0, -0.01, top - 0.06, 1 if not L["accent"] else 7, sz=0.6)
        part(0.16, 0.14, 0.02, 0, head_r * 1.0, top - 0.05, 1 if not L["accent"] else 7, bev=0.0)
    elif hat == "helmet":
        ball(head_r * 1.18, 0, -0.01, top - 0.05, 7, sz=0.72)
        part(head_r * 2.0, head_r * 2.3, 0.03, 0, -0.01, top - 0.09, 7, bev=0.0)
    elif hat == "beanie":
        ball(head_r * 1.1, 0, -0.01, top - 0.04, 7, sz=0.8)
    if L.get("rifle") and not zombie:                                               # long gun held across the body
        M_ = mathutils.Matrix.Translation((0.05 * S, 0.2 * S, (waist + torso_h * 0.45) * S)) @ mathutils.Matrix.Rotation(0.9, 4, "Y")
        for (sx, sy, sz, ox) in ((0.85, 0.05, 0.07, 0.0), (0.2, 0.06, 0.16, -0.32), (0.06, 0.05, 0.14, 0.05)):
            r_ = bmesh.ops.create_cube(bm, size=1, matrix=M_ @ mathutils.Matrix.Translation((ox * S, 0, 0)) @ mathutils.Matrix.Diagonal((sx * S, sy * S, sz * S, 1)))
            for f in {f for v in r_["verts"] for f in v.link_faces}:
                f.material_index = 8
    if L["cane"] and not zombie:
        cone(0.02, 0.02, waist + 0.05, 0.32 * shoulder, 0.12, 0.0, 8, 6)
    if zombie:                                                                    # blood down the front
        part(0.28 * shoulder, 0.02, torso_h * 0.6, 0.03, 0.125 * wb + (0.1 if body == 2 else 0), waist + torso_h * 0.3, 5, bev=0.0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    from assets import smooth_by_angle
    smooth_by_angle(me, 40)                       # rounded, clay-like figures instead of hard boxes
    add_stride(me, rig, zombie)
    return me


def add_stride(me, rig, zombie):
    """Shape key 'stride' (-1..1): legs swing about the hips, arms counter-swing about the shoulders.
    The renderer drives it from each person's walking phase, so nobody slides."""
    import math as _m
    import bpy
    tmp = bpy.data.objects.new("_sk", me)          # shape keys are added through an object; they live on the mesh
    tmp.shape_key_add(name="Basis", from_mix=False)
    k = tmp.shape_key_add(name="stride", from_mix=False)
    bpy.data.objects.remove(tmp)
    k.slider_min = -1.0
    co = [v.co.copy() for v in me.vertices]

    def swing(rng, pivot_z, ang):
        c, s_ = _m.cos(ang), _m.sin(ang)
        for vi in range(rng[0], rng[1]):
            x, y, z = co[vi]
            dz = z - pivot_z
            k.data[vi].co = (x, y * c - dz * s_, pivot_z + y * s_ + dz * c)

    for a0, a1, side in rig["legs"]:
        swing((a0, a1), rig["hip_z"], 0.42 * side)
    if not zombie:
        for a0, a1, side in rig["arms"]:
            swing((a0, a1), rig["shoulder_z"], -0.35 * side)


def materials_for(M, L, zombie=False):
    """Slot materials for a look. Zombies keep their clothes, washed toward one sickly olive-grey, so you can tell
    who they were and, at a glance and from far away, that they are dead."""
    from assets import shade

    def rot(h, k=0.6):                                  # mix with the zombie olive (#6b7350), then darken a little
        c = [int(h.lstrip("#")[j:j + 2], 16) * (1 - k) + int("6b7350"[j:j + 2], 16) * k for j in (0, 2, 4)]
        return shade("#%02x%02x%02x" % tuple(int(v) for v in c), 0.8)
    dk = rot if zombie else (lambda h: h)
    return [M.get(dk(L["top"]), rough=0.9), M.get(dk(L["bottom"]), rough=0.9),
            M.get("#6f8f5a" if zombie else L["skin"], rough=0.75), M.get(dk(L["hair_col"]), rough=0.8),
            M.get(L["shoes"], rough=0.6), M.get("#5a1414", rough=0.5), M.get("#ff3b30", emit=0.0, rough=0.3),
            M.get(dk(L["accent"] or L["top"]), rough=0.85), M.get("#141414", rough=0.4),
            M.get("#f4f1ea" if not zombie else "#c9c27a", rough=0.3), M.get(L.get("iris", "#4a2f1b") if not zombie else "#ff3b30", rough=0.3),
            M.get(L.get("lips") or shade(L["skin"], 0.82), rough=0.5), M.get("#d4af37", metal=0.9, rough=0.25)]
