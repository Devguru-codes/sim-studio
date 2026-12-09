"""The town from above: a top-down map of a replay window, drawn with Pillow (no Blender), for the day interludes.
Writes frames and an empty tags.json in render3's format, so compose.py lays the HUD over it like any shot.

python mapview.py --run ../runs/ep3 --window <win> --out <frames> --seconds 6 --speed 60 [--fps 24 --res 1280 720]
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--window", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--seconds", type=float, default=6)
ap.add_argument("--speed", type=float, default=60)
ap.add_argument("--fps", type=int, default=24)
ap.add_argument("--res", type=int, nargs=2, default=[1280, 720])
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
plan = json.load(open(os.path.join(a.run, "plan.json")))
people = json.load(open(os.path.join(a.run, "people.json")))
win = np.load(os.path.join(a.window, "window.npz"))
xy, st, dt, t0 = win["xy"], win["st"], float(win["dt"]), int(win["t0"])
W, H = a.res
sc = min((W - 80) / plan["w"], (H - 150) / plan["h"])                # leave room for the HUD above and below
ox, oy = (W - plan["w"] * sc) / 2, (H - plan["h"] * sc) / 2 + 30
P = lambda x, y: (ox + x * sc, oy + y * sc)
R = lambda r: [*P(r["x"], r["y"]), *P(r["x"] + r["w"], r["y"] + r["h"])]

# The board: ground, fields and parks, the river, roads, buildings (hospital marked, the base fenced).
base = Image.new("RGB", (W, H), (11, 16, 22))
d = ImageDraw.Draw(base)
d.rectangle([*P(0, 0), *P(plan["w"], plan["h"])], fill=(24, 34, 30))
for f in plan["fields"]:
    d.rectangle(R(f), fill=(30, 44, 34))
for f in plan["parks"]:
    d.rectangle(R(f), fill=(30, 48, 36))
d.rectangle([*P(plan["river"][0], 0), *P(plan["river"][1], plan["h"])], fill=(22, 58, 84))
for p in plan.get("ponds", []):
    d.rectangle(R(p), fill=(22, 58, 84))
for f in plan.get("features", []):                                     # woods, pasture, sports fields
    fill = {"forest": (26, 52, 34), "pasture": (34, 52, 36), "diamond": (40, 60, 42), "courts": (44, 58, 70),
            "tennis": (44, 58, 70)}.get(f["kind"])
    if fill:
        d.rectangle(R(f), fill=fill)
for r in plan["roads"] + plan["bridges"]:
    d.rectangle(R(r), fill=(58, 64, 72) if r.get("kind") in ("main", "highway", "boulevard") else (48, 56, 66))
# Building colour by what it is, so the town reads at a glance (the legend below names the groups).
GROUP = {"house": "home", "farmhouse": "home", "apartment": "flats", "motel": "flats",
         **{k: "shop" for k in ("bar", "diner", "bakery", "hardware", "gunshop", "pharmacy", "barber", "store", "gas")},
         "police": "police", "fire": "fire", "school": "school", "church": "church", "hospital": "hospital",
         "barn": "farm", "coop": "farm", **{k: "base" for k in ("barracks", "hq", "armory", "motorpool")}, "bunker": "bunker"}
FILL = {"home": (64, 74, 88), "flats": (78, 90, 112), "shop": (122, 98, 72), "police": (52, 96, 176), "fire": (184, 70, 46),
        "school": (176, 150, 62), "church": (124, 94, 156), "hospital": (205, 212, 218), "farm": (118, 66, 52),
        "base": (90, 110, 70), "bunker": (30, 30, 30)}
for b in plan["buildings"]:
    k = b["kind"]
    if k == "compound":
        d.rectangle(R(b), outline=(96, 128, 72), width=2)
        continue
    g = GROUP.get(k, "shop")
    d.rectangle(R(b), fill=FILL[g], outline=(240, 200, 60) if g == "bunker" else None, width=2 if g == "bunker" else 0)
    if k == "hospital":                                                 # the red cross, so the eye finds it
        cx, cy = P(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2)
        s_ = min(b["w"], b["h"]) * sc * 0.25
        d.rectangle([cx - s_, cy - s_ / 3, cx + s_, cy + s_ / 3], fill=(208, 2, 27))
        d.rectangle([cx - s_ / 3, cy - s_, cx + s_ / 3, cy + s_], fill=(208, 2, 27))


def font(px):
    try:
        return ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", px)
    except OSError:                                                     # not on Windows: Pillow's built-in font
        return ImageFont.load_default(px)


lab, small = font(15), font(12)
taken = []                                                              # label boxes so far: never two on top of each other


def put(text, x, y, f, fill, tries=((0, 4, "ma"), (0, -4, "md"), (6, 0, "lm"), (-6, 0, "rm"))):
    """Write a label by (x, y): below, else above, else beside; skip it when every spot is taken."""
    for dx, dy, anc in tries:
        box = d.textbbox((x + dx, y + dy), text, font=f, anchor=anc, stroke_width=2)
        if box[0] < ox or box[2] > W - ox or any(box[0] < q[2] and q[0] < box[2] and box[1] < q[3] and q[1] < box[3] for q in taken):
            continue
        d.text((x + dx, y + dy), text, font=f, fill=fill, anchor=anc, stroke_width=2, stroke_fill=(11, 16, 22))
        taken.append(box)
        return


# Landmarks first (they win a crowded corner), then every named block of flats and farm, then the bunkers.
LANDMARK = {"hospital": "HOSPITAL", "compound": "CAMP GREYWATER", "police": "POLICE", "fire": "FIRE STATION",
            "school": None, "church": None, "gas": None, "motel": None}
for b in sorted(plan["buildings"], key=lambda b: list(LANDMARK).index(b["kind"]) if b["kind"] in LANDMARK else 99):
    if b["kind"] in LANDMARK:
        x_, y_ = P(b["x"] + b["w"] / 2, b["y"] + b["h"])
        put(LANDMARK[b["kind"]] or b["name"].upper(), x_, y_, lab if b["kind"] in ("hospital", "compound") else small, (200, 208, 216))
food = next((b for b in plan["buildings"] if b.get("name") == "Greywater Food Depot"), None)
if food:
    put("FOOD DEPOT", *P(food["x"] + food["w"] / 2, food["y"] + food["h"]), small, (200, 208, 216))
groups = {}
for b in plan["buildings"]:
    if b["kind"] in ("apartment", "farmhouse") and b.get("name"):
        groups.setdefault(b["name"], []).append(b)
for name, bs in groups.items():                                         # a name shared by several blocks: label one
    mx = sum(b["x"] + b["w"] / 2 for b in bs) / len(bs)
    my = sum(b["y"] + b["h"] / 2 for b in bs) / len(bs)
    b = min(bs, key=lambda b: (b["x"] + b["w"] / 2 - mx) ** 2 + (b["y"] + b["h"] / 2 - my) ** 2)
    put(name.upper(), *P(b["x"] + b["w"] / 2, b["y"] + b["h"]), small, (150, 160, 172))
for b in plan["buildings"]:
    if b["kind"] == "bunker":
        put("BUNKER", *P(b["x"] + b["w"] / 2, b["y"] + b["h"]), small, (240, 200, 60))
for r in plan["roads"]:                                                 # the roads people talk about
    if r.get("kind") == "main":
        put("MAIN ST", *P(r["x"] + 40, r["y"] + r["h"] / 2), small, (170, 178, 188), tries=((0, 0, "lm"),))
    if r.get("kind") == "highway":
        put("HIGHWAY", *P(r["x"] + 40, r["y"] + r["h"] / 2), small, (170, 178, 188), tries=((0, 0, "lm"),))
put("RIVER", *P(sum(plan["river"]) / 2, plan["h"] - 30), small, (120, 170, 210), tries=((0, 0, "mm"),))
# The legend, under the board: what the dots and colours mean.
lx, ly = ox, oy + plan["h"] * sc + 18
for txt, col, dot in (("ALIVE", (60, 207, 110), True), ("BITTEN", (242, 166, 0), True), ("TURNED", (236, 70, 71), True),
                      ("DEAD", (110, 110, 110), True), ("HOMES", FILL["home"], False), ("FLATS", FILL["flats"], False),
                      ("SHOPS", FILL["shop"], False), ("POLICE", FILL["police"], False), ("SCHOOL", FILL["school"], False),
                      ("FARMS", FILL["farm"], False), ("ARMY", FILL["base"], False)):
    if dot:
        d.ellipse([lx, ly - 5, lx + 10, ly + 5], fill=col)
    else:
        d.rectangle([lx, ly - 5, lx + 12, ly + 5], fill=col)
    d.text((lx + 16, ly), txt, font=small, fill=(170, 178, 188), anchor="lm")
    lx += 16 + d.textlength(txt, font=small) + 18

COL = {0: (60, 207, 110), 1: (242, 166, 0), 2: (236, 70, 71), 3: (110, 110, 110)}
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
from director import fix_name  # noqa: E402
sexes = [q["sex"] for q in json.load(open(os.path.join(a.run, "people_all.json")))]
names = {int(k): fix_name(v["name"], sexes[int(k)]) for k, v in people.items()}
frames = int(a.seconds * a.fps)
tpf = a.speed / a.fps / dt
board = np.asarray(base).copy()
for f in range(frames):
    tf = min(f * tpf, len(xy) - 1.001)
    k0 = int(tf); u = tf - k0
    p = xy[k0] * (1 - u) + xy[k0 + 1] * u
    s = st[k0 + 1] if u > 0.5 else st[k0]
    img = board.copy()
    for state in (3, 0, 1, 2):                                          # the dead on top, where the eye goes
        m = (s == state)
        px = (ox + p[m, 0] * sc).astype(int); py = (oy + p[m, 1] * sc).astype(int)
        ok = (px >= 1) & (px < W - 2) & (py >= 1) & (py < H - 2)
        px, py = px[ok], py[ok]
        r_ = 3 if state == 2 else 1 if state == 3 else 2                # the dead read as the threat; bodies stay small
        for dx in range(r_):
            for dy in range(r_):
                img[py + dy, px + dx] = COL[state]
    im = Image.fromarray(img)
    dd = ImageDraw.Draw(im)
    placed = []
    for i, nm in sorted(names.items()):                                 # the named, ringed and labelled while alive
        if i < len(s) and s[i] <= 1:
            x_, y_ = ox + p[i, 0] * sc, oy + p[i, 1] * sc
            dd.ellipse([x_ - 6, y_ - 6, x_ + 6, y_ + 6], outline=(255, 210, 63), width=2)
            if all(abs(x_ - qx) > 70 or abs(y_ - qy) > 18 for qx, qy in placed):     # no label on top of another
                parts = nm.split()
                dd.text((x_ + 9, y_ - 9), (parts[-1] if parts[0].endswith(".") else parts[0]).upper(), font=lab, fill=(255, 230, 150))
                placed.append((x_, y_))
    im.save(os.path.join(a.out, f"f_{f:05d}.png"))
ground = [ox / W, sc / W, 0.0, oy / H, 0.0, sc / H]                      # world (m) -> screen (0..1), for compose's sound rings
json.dump({"tags": {}, "upstairs": {}, "t0": t0, "dt": dt, "speed": a.speed, "fps": a.fps, "ground": ground},
          open(os.path.join(a.out, "tags.json"), "w"))
print(f"drew {frames} map frames to {a.out}")
