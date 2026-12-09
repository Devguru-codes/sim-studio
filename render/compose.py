"""HUD overlay + encode for render3 shots. Every number comes from the run.

python compose.py --run ../runs/v3 --window ../runs/v3/shots/er --frames ../renders/er --place "Greywater County Hospital"
                  --focus "Dana Reyes" --caption "..." --out er.mp4

Top-left: DAY / clock / place. Top-right: ALIVE / INFECTED / PUT DOWN (live, from stats.csv), and the outbreak's
stage (director.outbreak_stage). Three or more bites in 6 s near --center shake the frame and flash it red.
Name tags over every named character in frame, with what they are doing right now.
Character card (role, state, NERVE / FITNESS / SKILL) for --focus. Captions sit in the phone-safe zone.
"""
import argparse, bisect, csv, glob, json, math, os, subprocess, sys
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
ap.add_argument("--center", type=float, nargs=2, help="shot centre (m): only bites near it shake the frame")
ap.add_argument("--size", type=float, default=18)
ap.add_argument("--title", default="", help="a day title drawn over the scene for the first seconds (e.g. DAY 3)")
ap.add_argument("--subtitle", default="")
ap.add_argument("--panel-head", default="", help="a small HUD panel, bottom left: RULE, BE HONEST, YOUR CALL ...")
ap.add_argument("--panel-text", default="")
ap.add_argument("--title-hold", action="store_true", help="keep the title up for the whole shot (the ending)")
ap.add_argument("--follow", default="", help="render3's --follow: compose replays its camera to place sounds")
ap.add_argument("--push", type=float, default=1.0, help="render3's --push")
ap.add_argument("--pulse", nargs=3, default=None, metavar=("X", "Y", "LABEL"), help="a radio broadcast from X, Y (m)")
a = ap.parse_args()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sim"))
from director import outbreak_stage, fix_name  # noqa: E402

ACTIONS = ["routine", "flee", "shelter", "barricade", "fight", "gather", "scavenge", "evacuate", "hide", "help", "frozen",
           "block_bridge", "sleep", "fetch_water", "stock_up"]
VERB = {"routine": "", "flee": "RUNNING", "shelter": "SEEKING SHELTER", "barricade": "BARRICADING", "fight": "FIGHTING",
        "gather": "FINDING FAMILY", "scavenge": "SCAVENGING", "evacuate": "HEADING EAST", "hide": "HIDING", "help": "HELPING",
        "frozen": "FROZEN", "block_bridge": "HOLDING THE BRIDGE", "sleep": "ASLEEP", "fetch_water": "FETCHING WATER", "stock_up": "STOCKING UP"}
meta = json.load(open(os.path.join(a.frames, "tags.json")))
tags, t0, dt, speed, fps = meta["tags"], meta["t0"], meta["dt"], meta["speed"], meta["fps"]
upstairs = meta.get("upstairs", {})
rows = list(csv.DictReader(l for l in open(os.path.join(a.run, "stats.csv")) if l.endswith("\n")))   # a running sim may be mid-line
ticks = [int(r["tick"]) for r in rows]
people = json.load(open(os.path.join(a.run, "people.json")))
sexes = [p["sex"] for p in json.load(open(os.path.join(a.run, "people_all.json")))]
by_name = {fix_name(v["name"], sexes[int(k)]): (int(k), v["role"]) for k, v in people.items()}
win = np.load(os.path.join(a.window, "window.npz"))
pop = int(rows[0]["human"]) + int(rows[0]["infected"])
# Mass bites on screen: bites in the last 3 ticks (6 s) near the shot centre drive a shake and a red flash.
st_w = win["st"]
near = np.linalg.norm(win["xy"] - np.asarray(a.center, np.float32), axis=2) < a.size if a.center else np.ones(st_w.shape, bool)
newbite = np.zeros(len(st_w))
nxt = np.vstack([st_w[2:], st_w[-1:]])                        # dying of thirst/hunger turns next tick: not a bite
newbite[1:] = ((st_w[:-1] == 0) & (st_w[1:] == 1) & (nxt != 2) & near[1:]).sum(1)
burst = np.convolve(newbite, np.ones(3))[:len(newbite)]
bites = {}                                              # id -> tick it turns (for the character card's countdown)
for line in (l for l in open(os.path.join(a.run, "events.jsonl")) if l.endswith("\n")):
    e = json.loads(line)
    if e["kind"] == "bitten" and "id" in e and e["tick"] <= t0:
        bites[e["id"]] = e["tick"] + e.get("turns_in_h", 0) * 1800

F_ = "C:/Windows/Fonts/"
BOLD = F_ + "bahnschrift.ttf" if os.path.exists(F_ + "bahnschrift.ttf") else F_ + "arialbd.ttf"
MONO = F_ + "consola.ttf"
GREEN, AMBER, RED, INK, PANEL = (76, 211, 123), (245, 166, 35), (229, 72, 77), (236, 240, 244), (12, 16, 22, 210)
STATE = {0: ("ALIVE", GREEN), 1: ("BITTEN", AMBER), 2: ("TURNED", RED), 3: ("DEAD", (150, 150, 150))}
STAGE_COLOUR = {"SPREADING": AMBER, "CRITICAL": RED, "COLLAPSED": RED, "HOLDING OUT": AMBER, "CONTAINED": GREEN, "WIPED OUT": (150, 150, 150)}


def font(path, px):
    try:
        return ImageFont.truetype(path, max(8, int(px)))
    except OSError:                                       # Windows fonts missing (macOS/Linux): Pillow's built-in font
        return ImageFont.load_default(max(8, int(px)))


frames = sorted(glob.glob(os.path.join(a.frames, "f_*.png")))

# Sounds: each one the shot plays (audio.pick: one of a kind, soft) is drawn once where it happens, rings spreading
# over the ground and a label, so the picture carries the sound instead of the noise.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio, campath  # noqa: E402
SOUND_LABEL = {"siren": "SIREN", "car_alarm": "CAR ALARM", "fire_alarm": "FIRE ALARM", "scream": "SCREAM", "rifle": "GUNSHOT",
               "shotgun": "GUNSHOT", "pistol": "GUNSHOT", "dog_bark": "DOG BARKING", "door_bash": "BANGING ON A DOOR",
               "glass_break": "GLASS BREAKING", "church_bell": "CHURCH BELL", "helicopter": "HELICOPTER", "horn": "CAR HORN",
               "crash": "CRASH", "generator": "GENERATOR", "music": "MUSIC", "rooster": "ROOSTER", "cow": "COW"}
SOUND_COL = {"rifle": (255, 170, 60), "shotgun": (255, 170, 60), "pistol": (255, 170, 60), "crash": (255, 170, 60),
             "scream": (255, 120, 120), "car_alarm": (245, 166, 35), "fire_alarm": (245, 166, 35), "horn": (245, 166, 35),
             "radio": (120, 220, 160)}
LIFE = 2.6                                                     # seconds a sound stays drawn
ground = meta.get("ground")                                    # mapview: an affine top-down board
if ground is None and a.center:
    ids = {v["name"]: int(k) for k, v in people.items()}
    cams = campath.path(a.center, a.size, a.push, len(frames), win["xy"], speed / fps / dt, ids.get(a.follow))
sounds = audio.pick(a.run, t0, len(frames) / fps, speed, a.center, dt) if a.center else []
if a.pulse:
    sounds.append({"sound": "radio", "x": float(a.pulse[0]), "y": float(a.pulse[1]), "lead": 0.5, "label": a.pulse[2]})


def to_screen(x, y, k, W, H):
    if ground is not None:
        return (ground[0] + ground[1] * x + ground[2] * y) * W, (ground[3] + ground[4] * x + ground[5] * y) * H
    u, v = campath.project(x, y, 0.0, cams[min(k, len(cams) - 1)], (W, H))
    return u * W, v * H


def draw_sounds(d, k, W, H, s, M):
    placed = []
    for snd in sounds:
        t = k / fps - snd["lead"]
        if not 0 <= t < LIFE:
            continue
        kind = snd["sound"]
        col = SOUND_COL.get(kind, (120, 200, 255))
        if kind == "siren":
            col = (229, 72, 77) if int(t * 4) % 2 == 0 else (70, 130, 255)        # red and blue, like the lights
        px, py = to_screen(snd["x"], snd["y"], k, W, H)
        on = 0.03 * W < px < 0.97 * W and 0.06 * H < py < 0.94 * H
        if on:                                                  # rings on the ground, out from the source
            ex, ey = to_screen(snd["x"] + 1, snd["y"], k, W, H)
            fx, fy = to_screen(snd["x"], snd["y"] + 1, k, W, H)
            R = min(140.0, max(5.0, a.size * 0.45))
            for j in range(3):
                tj = t - j * 0.35
                if not 0 <= tj < 1.6:
                    continue
                r = R * (tj / 1.6) ** 0.7
                th = np.linspace(0, 2 * np.pi, 48)
                pts = [(px + r * (math.cos(q) * (ex - px) + math.sin(q) * (fx - px)),
                        py + r * (math.cos(q) * (ey - py) + math.sin(q) * (fy - py))) for q in th]
                fade = 1 - tj / 1.6
                d.line(pts, fill=(0, 0, 0, int(120 * fade)), width=max(3, int(10 * s)))     # a dark edge: rings read on any floor
                d.line(pts, fill=col + (int(240 * fade),), width=max(2, int(5 * s)))
        al = int(255 * min(1.0, t / 0.25, (LIFE - t) / 0.5))
        txt = snd.get("label") or SOUND_LABEL.get(kind, kind.replace("_", " ").upper())
        f_ = font(BOLD, 24 * s)
        tw = d.textlength(txt, font=f_)
        w_, h_ = tw + 70 * s, 40 * s
        bx = min(max(px - w_ / 2, M), W - M - w_)
        by = min(max(py - h_ - 46 * s, M + 205 * s), H * 0.70)  # clear of the HUD above and the caption below
        while any(bx < q[2] and q[0] < bx + w_ and by < q[3] and q[1] < by + h_ for q in placed):
            by += h_ + 6 * s                                    # two sounds from one place: stack the labels
        placed.append((bx, by, bx + w_, by + h_))
        d.rounded_rectangle([bx, by, bx + w_, by + h_], int(8 * s), fill=PANEL[:3] + (int(al * 0.82),), outline=col + (al,),
                            width=max(1, int(2 * s)))
        ix, iy = bx + 22 * s, by + h_ / 2                       # a speaker with two waves
        d.polygon([(ix - 9 * s, iy - 5 * s), (ix - 3 * s, iy - 5 * s), (ix + 4 * s, iy - 11 * s), (ix + 4 * s, iy + 11 * s),
                   (ix - 3 * s, iy + 5 * s), (ix - 9 * s, iy + 5 * s)], fill=col + (al,))
        for rr in (9, 15):
            d.arc([ix + 4 * s - rr * s, iy - rr * s, ix + 4 * s + rr * s, iy + rr * s], -45, 45, fill=col + (al,),
                  width=max(1, int(2 * s)))
        d.text((bx + 50 * s, iy), txt, font=f_, fill=INK + (al,), anchor="lm")
        if not on:                                              # off screen: an arrow on the pill toward the source
            ang = math.atan2(py - (by + h_ / 2), px - (bx + w_ / 2))
            cxa, cya = bx + w_ / 2 + math.cos(ang) * (w_ / 2 + 14 * s), by + h_ / 2 + math.sin(ang) * (h_ / 2 + 14 * s)
            tip = [(cxa + math.cos(ang) * 12 * s, cya + math.sin(ang) * 12 * s),
                   (cxa + math.cos(ang + 2.4) * 10 * s, cya + math.sin(ang + 2.4) * 10 * s),
                   (cxa + math.cos(ang - 2.4) * 10 * s, cya + math.sin(ang - 2.4) * 10 * s)]
            d.polygon(tip, fill=col + (al,))

out_dir = os.path.join(a.frames, "hud")
os.makedirs(out_dir, exist_ok=True)
for k, fp in enumerate(frames):
    tick = t0 + k * speed / fps / dt
    r = rows[max(0, bisect.bisect_right(ticks, tick) - 1)]
    secs = tick * dt
    day, hh, mm, ss = int(secs // 86400) + 1, int(secs // 3600 % 24), int(secs // 60 % 60), int(secs % 60)
    img = Image.open(fp).convert("RGBA")
    W, H = img.size
    kk = min(int(tick - t0), len(st_w) - 1)
    jolt = float(np.clip((burst[kk] - 2) / 4, 0, 1))                # 3+ bites in 6 s on screen
    if jolt:
        g = np.random.default_rng(k)
        ox, oy = (np.array([W, H]) * 0.01 + g.uniform(-1, 1, 2) * jolt * 12 * H / 1080).astype(int)
        img = img.resize((int(W * 1.02), int(H * 1.02))).crop((ox, oy, ox + W, oy + H))
        img = Image.alpha_composite(img, Image.new("RGBA", img.size, (170, 0, 0, int(70 * jolt))))
    s = H / 1080
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    M = int(40 * s)
    draw_sounds(d, k, W, H, s, M)                                # under the HUD
    pw = max(340 * s, d.textlength(a.place.upper(), font=font(BOLD, 26 * s)) + 44 * s)
    d.rounded_rectangle([M, M, M + pw, M + (120 if a.place else 84) * s], int(8 * s), fill=PANEL)
    d.text((M + 22 * s, M + 12 * s), f"DAY {day}", font=font(BOLD, 46 * s), fill=INK)
    d.text((M + 196 * s, M + 26 * s), f"{hh:02d}:{mm:02d}:{ss:02d}", font=font(MONO, 32 * s), fill=(170, 180, 190))   # running seconds: time visibly moves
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
        cl = f"WHOLE COUNTY:  {int(r['human']) + int(r['infected']) + int(r['county_alive']):,} OF 40,000 ALIVE"
        cx0 = W - M - d.textlength(cl, font=font(BOLD, 22 * s)) - 36 * s
        d.rounded_rectangle([cx0, M + 110 * s, W - M, M + 146 * s], int(8 * s), fill=PANEL)     # light ground eats bare text
        d.text((cx0 + 18 * s, M + 116 * s), cl, font=font(BOLD, 22 * s), fill=(200, 205, 210))
    ago = rows[max(0, bisect.bisect_right(ticks, tick - 43200) - 1)]
    stage = outbreak_stage(int(r["human"]), int(r["infected"]), int(r["zombie"]), int(ago["human"]), pop)
    sl = f"OUTBREAK:  {stage}"
    sf = font(BOLD, 24 * s)
    sx = W - M - d.textlength(sl, font=sf) - 36 * s
    d.rounded_rectangle([sx, M + 154 * s, W - M, M + 194 * s], int(8 * s), fill=PANEL)
    d.text((sx + 18 * s, M + 161 * s), sl, font=sf, fill=STAGE_COLOUR[stage])
    for j, (lab, val, colr) in enumerate(vals):
        x = W - M - (3 - j) * (cw + int(10 * s))
        d.rounded_rectangle([x, M, x + cw, M + 104 * s], int(8 * s), fill=PANEL)
        d.text((x + 18 * s, M + 12 * s), lab, font=font(BOLD, 22 * s), fill=colr)
        d.text((x + 18 * s, M + 40 * s), f"{val:,}", font=font(BOLD, 50 * s), fill=INK)
    boxes = []
    for name, (u, v, st, act) in tags.get(str(k), {}).items():
        px, py = u * W, v * H
        lab, colr = STATE[st]
        verb = VERB.get(ACTIONS[act], "") if st < 2 else ""
        line1 = name.split()[0].upper()
        f1, f2 = font(BOLD, 28 * s), font(BOLD, 19 * s)
        tw = max(d.textlength(line1, font=f1), d.textlength(verb, font=f2) if verb else 0)
        bh = (64 if verb else 40) * s
        bx, by = px - tw / 2 - 12 * s, py - bh - 34 * s
        boxes.append((bx, by, bx + tw + 24 * s, by + bh))
        d.line([px, py - 6 * s, px, by + bh], fill=colr + (255,), width=max(1, int(3 * s)))
        d.rounded_rectangle([bx, by, bx + tw + 24 * s, by + bh], int(6 * s), fill=PANEL, outline=colr + (255,), width=max(1, int(2 * s)))
        d.text((bx + 12 * s, by + 5 * s), line1, font=f1, fill=INK)
        if verb:
            d.text((bx + 12 * s, by + 38 * s), verb, font=f2, fill=colr)
    for u, v, alive, dead, shown in upstairs.get(str(k), []):      # only the threat: the dead on floors the cutaway hides
        if not dead or v * H < M + 150 * s:                      # nothing to warn about, or it would sit on the HUD
            continue
        txt = f"{dead} TURNED ON OTHER FLOORS" if shown else f"{dead} TURNED UPSTAIRS"
        fu = font(BOLD, 20 * s)
        tw = d.textlength(txt, font=fu)
        bx, by = u * W - tw / 2 - 10 * s, v * H - 16 * s
        r_ = (bx, by, bx + tw + 20 * s, by + 32 * s)
        if any(r_[0] < q[2] and q[0] < r_[2] and r_[1] < q[3] and q[1] < r_[3] for q in boxes):
            continue                                             # never on top of a name tag
        d.rounded_rectangle(r_, int(6 * s), fill=PANEL, outline=RED + (255,), width=max(1, int(2 * s)))
        d.text((bx + 10 * s, by + 4 * s), txt, font=fu, fill=RED)
    if a.focus in by_name:
        i, role = by_name[a.focus]
        st = int(st_w[kk, i])
        lab, colr = STATE[st]
        x, y, w, h = M, int(M + 140 * s), int(460 * s), int(230 * s)      # under the clock, clear of captions
        d.rounded_rectangle([x, y, x + w, y + h], int(8 * s), fill=PANEL)
        d.rectangle([x, y, x + int(8 * s), y + h], fill=colr)
        d.text((x + 28 * s, y + 16 * s), a.focus.upper(), font=font(BOLD, 38 * s), fill=INK)
        d.text((x + 28 * s, y + 60 * s), role.upper(), font=font(BOLD, 21 * s), fill=(160, 170, 180))
        if st == 1 and i in bites:                              # the clock the viewer watches run down
            left = max(0, (bites[i] - tick) * dt)
            cd = f"TURNS IN {int(left // 3600)}H {int(left // 60 % 60):02d}M"
            cf = font(BOLD, 24 * s)
            d.text((x + w - 24 * s - d.textlength(cd, font=cf), y + 60 * s), cd, font=cf, fill=AMBER)
        lf = font(BOLD, 24 * s)
        d.text((x + w - 24 * s - d.textlength(lab, font=lf), y + 22 * s), lab, font=lf, fill=colr)
        for j, (stat, val) in enumerate((("NERVE", win["nerve"][i]), ("FITNESS", win["fitness"][i]), ("SKILL", win["skill"][i]))):
            yy = y + (102 + j * 38) * s
            d.text((x + 28 * s, yy), stat, font=font(BOLD, 21 * s), fill=(200, 205, 210))
            bx0, bw = x + 160 * s, 220 * s
            d.rounded_rectangle([bx0, yy + 6 * s, bx0 + bw, yy + 20 * s], int(4 * s), fill=(42, 47, 56))
            d.rounded_rectangle([bx0, yy + 6 * s, bx0 + bw * float(val) / 10, yy + 20 * s], int(4 * s), fill=AMBER)
            d.text((bx0 + bw + 12 * s, yy - 2 * s), f"{int(val)}", font=font(BOLD, 24 * s), fill=INK)
    if a.title and (a.title_hold or k / fps < 2.6):            # the day title, over the scene, then it fades
        al = 255 if a.title_hold else int(255 * min(1.0, (2.6 - k / fps) / 0.6))
        ty = M + 52 * s if ground is not None else H * 0.36     # a map keeps its middle clear: the title goes on top
        tf, sf_ = font(BOLD, 96 * s if ground is None else 68 * s), font(MONO, 30 * s)   # on a map it fits between the HUD panels
        d.text((W / 2 + 3 * s, ty + 4 * s), a.title, font=tf, fill=(0, 0, 0, int(al * 0.6)), anchor="mm")
        d.text((W / 2, ty), a.title, font=tf, fill=INK + (al,), anchor="mm")
        if a.subtitle:
            sw = d.textlength(a.subtitle, font=sf_)
            d.rounded_rectangle([W / 2 - sw / 2 - 16 * s, ty + 58 * s, W / 2 + sw / 2 + 16 * s, ty + 104 * s],
                                int(6 * s), fill=PANEL[:3] + (int(al * 0.82),))
            d.text((W / 2, ty + 81 * s), a.subtitle, font=sf_, fill=AMBER + (al,), anchor="mm")
    if a.panel_head and k / fps > 0.8:                         # a rule or a question, in the HUD's own voice
        hf, pf = font(MONO, 20 * s), font(BOLD, 28 * s)
        pw_ = max(d.textlength(a.panel_head, font=hf), d.textlength(a.panel_text, font=pf)) + 40 * s
        x0, y0 = M, H * 0.64
        d.rounded_rectangle([x0, y0, x0 + pw_, y0 + 86 * s], int(6 * s), fill=PANEL)
        d.rectangle([x0, y0, x0 + 6 * s, y0 + 86 * s], fill=AMBER)
        d.text((x0 + 22 * s, y0 + 12 * s), a.panel_head, font=hf, fill=(170, 180, 190))
        d.text((x0 + 22 * s, y0 + 40 * s), a.panel_text, font=pf, fill=INK)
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
