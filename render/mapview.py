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
for r in plan["roads"] + plan["bridges"]:
    d.rectangle(R(r), fill=(48, 56, 66))
for b in plan["buildings"]:
    k = b["kind"]
    if k == "compound":
        d.rectangle(R(b), outline=(96, 128, 72), width=2)
        continue
    col = (205, 212, 218) if k == "hospital" else (90, 110, 70) if k in ("barracks", "hq", "armory", "motorpool") else \
        (64, 74, 88) if k in ("house", "farmhouse", "apartment", "motel") else (78, 86, 98)
    d.rectangle(R(b), fill=col)
    if k == "hospital":                                                 # the red cross, so the eye finds it
        cx, cy = P(b["x"] + b["w"] / 2, b["y"] + b["h"] / 2)
        s_ = min(b["w"], b["h"]) * sc * 0.25
        d.rectangle([cx - s_, cy - s_ / 3, cx + s_, cy + s_ / 3], fill=(208, 2, 27))
        d.rectangle([cx - s_ / 3, cy - s_, cx + s_ / 3, cy + s_], fill=(208, 2, 27))
try:
    lab = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 15)
except OSError:
    lab = ImageFont.load_default(15)
for b in plan["buildings"]:                                             # a few landmarks, labelled
    if b["kind"] in ("hospital", "compound") and b.get("name"):
        x_, y_ = P(b["x"] + b["w"] / 2, b["y"] + b["h"])
        short = "HOSPITAL" if b["kind"] == "hospital" else b["name"].split(" (")[0].upper()
        d.text((x_, y_ + 4), short, font=lab, fill=(150, 160, 170), anchor="ma")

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
