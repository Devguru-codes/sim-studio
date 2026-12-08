"""HUD overlay + encode for render3 shots. Every number comes from the run.

python compose.py --run ../runs/v3 --window ../runs/v3/shots/er --frames ../renders/er --place "Greywater County Hospital"
                  --focus "Dana Reyes" --caption "..." --out er.mp4

Top-left: DAY / clock / place. Top-right: ALIVE / INFECTED / PUT DOWN (live, from stats.csv).
Name tags over every named character in frame, with what they are doing right now.
Character card (role, state, NERVE / FITNESS / SKILL) for --focus. Captions sit in the phone-safe zone.
"""
import argparse, bisect, csv, glob, json, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--window", required=True)
ap.add_argument("--frames", required=True)
ap.add_argument("--place", default="")
ap.add_argument("--focus", default="")
ap.add_argument("--caption", default="")
ap.add_argument("--out", required=True)
a = ap.parse_args()

ACTIONS = ["routine", "flee", "shelter", "barricade", "fight", "gather", "scavenge", "evacuate", "hide", "help", "frozen",
           "block_bridge", "sleep", "fetch_water"]
VERB = {"routine": "", "flee": "RUNNING", "shelter": "SEEKING SHELTER", "barricade": "BARRICADING", "fight": "FIGHTING",
        "gather": "FINDING FAMILY", "scavenge": "SCAVENGING", "evacuate": "HEADING EAST", "hide": "HIDING", "help": "HELPING",
        "frozen": "FROZEN", "block_bridge": "HOLDING THE BRIDGE", "sleep": "ASLEEP", "fetch_water": "FETCHING WATER"}
meta = json.load(open(os.path.join(a.frames, "tags.json")))
tags, t0, dt, speed, fps = meta["tags"], meta["t0"], meta["dt"], meta["speed"], meta["fps"]
upstairs = meta.get("upstairs", {})
rows = list(csv.DictReader(open(os.path.join(a.run, "stats.csv"))))
ticks = [int(r["tick"]) for r in rows]
people = json.load(open(os.path.join(a.run, "people.json")))
by_name = {v["name"]: (int(k), v["role"]) for k, v in people.items()}
win = np.load(os.path.join(a.window, "window.npz"))

F_ = "C:/Windows/Fonts/"
BOLD = F_ + "bahnschrift.ttf" if os.path.exists(F_ + "bahnschrift.ttf") else F_ + "arialbd.ttf"
MONO = F_ + "consola.ttf"
GREEN, AMBER, RED, INK, PANEL = (76, 211, 123), (245, 166, 35), (229, 72, 77), (236, 240, 244), (12, 16, 22, 210)
STATE = {0: ("ALIVE", GREEN), 1: ("BITTEN", AMBER), 2: ("TURNED", RED), 3: ("DEAD", (150, 150, 150))}


def font(path, px):
    try:
        return ImageFont.truetype(path, max(8, int(px)))
    except OSError:                                       # Windows fonts missing (macOS/Linux): Pillow's built-in font
        return ImageFont.load_default(max(8, int(px)))


frames = sorted(glob.glob(os.path.join(a.frames, "f_*.png")))
out_dir = os.path.join(a.frames, "hud")
os.makedirs(out_dir, exist_ok=True)
for k, fp in enumerate(frames):
    tick = t0 + k * speed / fps / dt
    r = rows[max(0, bisect.bisect_right(ticks, tick) - 1)]
    secs = tick * dt
    day, hh, mm = int(secs // 86400) + 1, int(secs // 3600 % 24), int(secs // 60 % 60)
    img = Image.open(fp).convert("RGBA")
    W, H = img.size
    s = H / 1080
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    M = int(40 * s)
    pw = max(340 * s, d.textlength(a.place.upper(), font=font(BOLD, 26 * s)) + 44 * s)
    d.rounded_rectangle([M, M, M + pw, M + (120 if a.place else 84) * s], int(8 * s), fill=PANEL)
    d.text((M + 22 * s, M + 12 * s), f"DAY {day}", font=font(BOLD, 46 * s), fill=INK)
    d.text((M + 196 * s, M + 26 * s), f"{hh:02d}:{mm:02d}", font=font(MONO, 32 * s), fill=(170, 180, 190))
    if a.place:
        d.text((M + 22 * s, M + 76 * s), a.place.upper(), font=font(BOLD, 26 * s), fill=AMBER)
    out = [w for w, k in (("POWER OUT", "power"), ("TAPS DRY", "taps")) if r.get(k) == "0"]   # the outages, once they happen
    if out:
        txt = "   ".join(out)
        y0 = M + (130 if a.place else 94) * s
        d.rounded_rectangle([M, y0, M + d.textlength(txt, font=font(BOLD, 22 * s)) + 36 * s, y0 + 40 * s], int(8 * s), fill=PANEL)
        d.text((M + 18 * s, y0 + 8 * s), txt, font=font(BOLD, 22 * s), fill=AMBER)
    cw = int(200 * s)
    vals = (("ALIVE", int(r["human"]), GREEN), ("INFECTED", int(r["infected"]) + int(r["zombie"]), RED), ("PUT DOWN", int(r["dead"]), (170, 170, 170)))
    if "county_alive" in r:                                     # the whole county, under the town numbers
        cl = f"COUNTY  {int(r['human']) + int(r['infected']) + int(r['county_alive']):,} alive  /  40,000"
        d.text((W - M - d.textlength(cl, font=font(BOLD, 22 * s)), M + 112 * s), cl, font=font(BOLD, 22 * s), fill=(200, 205, 210))
    for j, (lab, val, colr) in enumerate(vals):
        x = W - M - (3 - j) * (cw + int(10 * s))
        d.rounded_rectangle([x, M, x + cw, M + 104 * s], int(8 * s), fill=PANEL)
        d.text((x + 18 * s, M + 12 * s), lab, font=font(BOLD, 22 * s), fill=colr)
        d.text((x + 18 * s, M + 40 * s), f"{val:,}", font=font(BOLD, 50 * s), fill=INK)
    for u, v, alive, dead, shown in upstairs.get(str(k), []):      # which floor the cutaway shows, and who is on the others
        others = "  ".join(t for t in (f"{alive} ALIVE" if alive else "", f"{dead} TURNED" if dead else "") if t)
        if v * H < M + 150 * s:                                  # would sit on the clock or the counters
            continue
        txt = "  ·  ".join(t for t in ((f"FLOOR {shown + 1}" if shown else ""), (("OTHER FLOORS  " if shown else "UPSTAIRS  ") + others if others else "")) if t)
        fu = font(BOLD, 20 * s)
        tw = d.textlength(txt, font=fu)
        bx, by = u * W - tw / 2 - 10 * s, v * H - 16 * s
        d.rounded_rectangle([bx, by, bx + tw + 20 * s, by + 32 * s], int(6 * s), fill=PANEL, outline=(RED if dead else (150, 160, 170)) + (255,), width=max(1, int(2 * s)))
        d.text((bx + 10 * s, by + 4 * s), txt, font=fu, fill=RED if dead else INK)
    for name, (u, v, st, act) in tags.get(str(k), {}).items():
        px, py = u * W, v * H
        lab, colr = STATE[st]
        verb = VERB.get(ACTIONS[act], "") if st < 2 else ""
        line1 = name.split()[0].upper()
        f1, f2 = font(BOLD, 28 * s), font(BOLD, 19 * s)
        tw = max(d.textlength(line1, font=f1), d.textlength(verb, font=f2) if verb else 0)
        bh = (64 if verb else 40) * s
        bx, by = px - tw / 2 - 12 * s, py - bh - 34 * s
        d.line([px, py - 6 * s, px, by + bh], fill=colr + (255,), width=max(1, int(3 * s)))
        d.rounded_rectangle([bx, by, bx + tw + 24 * s, by + bh], int(6 * s), fill=PANEL, outline=colr + (255,), width=max(1, int(2 * s)))
        d.text((bx + 12 * s, by + 5 * s), line1, font=f1, fill=INK)
        if verb:
            d.text((bx + 12 * s, by + 38 * s), verb, font=f2, fill=colr)
    if a.focus in by_name:
        i, role = by_name[a.focus]
        kk = min(int((tick - t0)), len(win["st"]) - 1)
        st = int(win["st"][kk, i])
        lab, colr = STATE[st]
        x, y, w, h = M, int(M + 140 * s), int(460 * s), int(230 * s)      # under the clock, clear of captions
        d.rounded_rectangle([x, y, x + w, y + h], int(8 * s), fill=PANEL)
        d.rectangle([x, y, x + int(8 * s), y + h], fill=colr)
        d.text((x + 28 * s, y + 16 * s), a.focus.upper(), font=font(BOLD, 38 * s), fill=INK)
        d.text((x + 28 * s, y + 60 * s), role.upper(), font=font(BOLD, 21 * s), fill=(160, 170, 180))
        lf = font(BOLD, 24 * s)
        d.text((x + w - 24 * s - d.textlength(lab, font=lf), y + 22 * s), lab, font=lf, fill=colr)
        for j, (stat, val) in enumerate((("NERVE", win["nerve"][i]), ("FITNESS", win["fitness"][i]), ("SKILL", win["skill"][i]))):
            yy = y + (102 + j * 38) * s
            d.text((x + 28 * s, yy), stat, font=font(BOLD, 21 * s), fill=(200, 205, 210))
            bx0, bw = x + 160 * s, 220 * s
            d.rounded_rectangle([bx0, yy + 6 * s, bx0 + bw, yy + 20 * s], int(4 * s), fill=(42, 47, 56))
            d.rounded_rectangle([bx0, yy + 6 * s, bx0 + bw * float(val) / 10, yy + 20 * s], int(4 * s), fill=AMBER)
            d.text((bx0 + bw + 12 * s, yy - 2 * s), f"{int(val)}", font=font(BOLD, 24 * s), fill=INK)
    if a.caption:
        fnt = font(BOLD, 40 * s)
        tw = d.textlength(a.caption, font=fnt)
        x, y = (W - tw) / 2, H * 0.78
        d.rounded_rectangle([x - 22 * s, y - 12 * s, x + tw + 22 * s, y + 56 * s], int(8 * s), fill=PANEL)
        d.text((x, y), a.caption, font=fnt, fill=INK)
    if k == 0:                                              # vignette: darken corners ~25%
        yy, xx = np.mgrid[0:H, 0:W]
        r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
        vig = Image.fromarray((np.clip(r2 - 0.45, 0, 1) * 110).astype(np.uint8), "L")
        vlay = Image.new("RGBA", img.size, (0, 0, 0, 0)); vlay.putalpha(vig)
    img = Image.alpha_composite(img, vlay)
    Image.alpha_composite(img, lay).convert("RGB").save(os.path.join(out_dir, os.path.basename(fp)))

subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(fps), "-i", os.path.join(out_dir, "f_%05d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", a.out], check=True)
print("wrote", a.out, len(frames), "frames")
