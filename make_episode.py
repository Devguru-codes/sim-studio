"""Build a finished video from a run: for each shot in <run>/episode/shots.json -> replay the window,
render it in Blender, overlay the HUD, mix the sound and narration -> cut everything together.

python make_episode.py --run runs/v8 [--res 1280 720] [--fps 24] [--samples 16] [--only 0 3]
Resumable: finished shots are skipped, and an interrupted shot continues from its last rendered frame.
Output: <run>/episode/episode.mp4
"""
import argparse, glob, json, math, os, shutil, subprocess, sys
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BLENDER = os.environ.get("BLENDER") or shutil.which("blender") or r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
sys.path.insert(0, os.path.join(ROOT, "render"))
sys.path.insert(0, os.path.join(ROOT, "sim"))
from director import first_name  # noqa: E402


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r.stdout


POST = " post5"           # HUD/sound version: bump it and every shot is recomposed and remixed; its frames are kept
MAP_POST = " map2"        # the map board's version (mapview.py): bump it and only the map shots are redrawn
# What a shot's frames depend on. Anything else (caption, character card, panel, priority) only redoes the HUD and the mix.
FRAME_KEYS = ("type", "tick", "speed", "center", "size", "cut", "follow", "night_fill", "narration", "seconds",
              "res", "fps", "samples", "code")


LOUD = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"                      # YouTube plays at -14 LUFS and never turns quiet videos up


def music_bed(seconds, out_wav, marks=()):
    """A slow, low drone pad -- tension without a melody (synthesized, no licensing). marks: (start, end, level 0-1,
    hit) per shot: the pad swells with the story, a heartbeat comes in when it is tense, and a low hit lands on
    each big moment, so the episode has peaks instead of one flat mood."""
    import soundfile as sf
    SR = 44100
    t = np.arange(int(seconds * SR)) / SR
    chords = [(55, 82.4, 110, 130.8), (49, 73.4, 98, 116.5), (52, 77.8, 103.8, 123.5)]
    x = np.zeros_like(t)
    for k, ch in enumerate(chords * int(seconds / 24 + 1)):
        a, b = k * 8.0, k * 8.0 + 10.0
        env = np.clip((t - a) / 3, 0, 1) * np.clip((b - t) / 3, 0, 1)
        x += env * sum(np.sin(2 * np.pi * f * t + i) * 0.08 / (1 + i * 0.4) for i, f in enumerate(ch))
    x *= 0.5 + 0.15 * np.sin(2 * np.pi * 0.05 * t)
    if marks:
        level = np.full(len(t), 0.4)
        for a_, b_, lv, _ in marks:
            level[int(a_ * SR):int(b_ * SR)] = lv
        k = int(1.5 * SR)                                            # swell over ~1.5 s, never jump
        c = np.concatenate([[0.0], np.cumsum(level)])                # moving average by running sums (a convolve is minutes)
        lo, hi = np.clip(np.arange(len(t)) - k // 2, 0, len(t)), np.clip(np.arange(len(t)) + k // 2, 0, len(t))
        level = (c[hi] - c[lo]) / np.maximum(1, hi - lo)
        x *= 0.45 + 0.9 * level
        beat = np.zeros(len(t))                                      # heartbeat: two low thumps, ~70 bpm, when tense
        for start in np.arange(0, seconds, 60 / 70):
            for off, g in ((0.0, 1.0), (0.28, 0.6)):
                i = int((start + off) * SR)
                n_ = min(int(0.25 * SR), len(t) - i)
                if n_ > 0:
                    tt = np.arange(n_) / SR
                    beat[i:i + n_] += g * np.sin(2 * np.pi * 48 * tt) * np.exp(-tt * 18)
        x += beat * np.clip((level - 0.55) / 0.45, 0, 1) ** 2 * 0.5
        for a_, _, _, hit in marks:                                  # the hit: a deep boom and a short rush of noise
            if hit:
                i = int(a_ * SR)
                n_ = min(int(2.5 * SR), len(t) - i)
                if n_ > 0:
                    tt = np.arange(n_) / SR
                    rng = np.random.default_rng(int(a_ * 10))
                    x[i:i + n_] += (np.sin(2 * np.pi * 38 * tt) * np.exp(-tt * 2.2) * 0.9
                                    + rng.standard_normal(n_) * np.exp(-tt * 9) * 0.05)
    x /= max(1.0, np.abs(x).max() / 0.9)
    sf.write(out_wav, np.stack([x, x], 1).astype(np.float32), SR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--res", type=int, nargs=2, default=[1280, 720])
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--only", type=int, nargs="*", default=None)
    ap.add_argument("--blender", default=None, help="path to blender (default: $BLENDER, then PATH)")
    ap.add_argument("--name", default="episode", help="episode folder inside the run (as given to director.py --name)")
    ap.add_argument("--shorts", type=int, default=3, help="also cut the N strongest beats as vertical Shorts (0: none)")
    a = ap.parse_args()
    global BLENDER
    BLENDER = a.blender or BLENDER
    run = os.path.abspath(a.run)
    ep = os.path.join(run, a.name)
    shots = json.load(open(os.path.join(ep, "shots.json")))["shots"]
    code = json.load(open(os.path.join(run, "scenario.json"))).get("code_version")    # a re-run on new code re-renders
    import audio
    parts = []
    for k, s in enumerate(shots):
        d = os.path.join(ep, f"s{k:02d}")
        os.makedirs(d, exist_ok=True)
        final, spec_path = os.path.join(d, "final.mp4"), os.path.join(d, "shot.json")
        spec = json.dumps({**s, "res": a.res, "fps": a.fps, "samples": a.samples, "code": code}, sort_keys=True)
        post = POST + (MAP_POST if s["type"] == "map" else "")
        done = lambda final=final, spec_path=spec_path, spec=spec, post=post: (os.path.exists(final) and os.path.exists(spec_path)
                                                                                and open(spec_path).read() == spec + post)
        parts.append((final, done))
        if a.only is not None and k not in a.only or done():          # resumable, but only for the very same shot
            continue
        if os.path.exists(final):
            os.remove(final)                                          # this number now holds a different shot
        started = os.path.join(d, "started.json")                     # frames on disk belong to this shot?
        fspec = {key: json.loads(spec).get(key) for key in FRAME_KEYS}
        try:
            old = json.load(open(started))                            # older runs saved the whole spec: same keys inside
        except (OSError, ValueError):
            old = None
        if old is None or any(old.get(key) != fspec[key] for key in FRAME_KEYS):
            shutil.rmtree(os.path.join(d, "frames"), ignore_errors=True)
            open(started, "w").write(json.dumps(fspec, sort_keys=True))
        print(f"[{k + 1}/{len(shots)}] {s['type']} {s.get('caption', '')}", flush=True)
        # Narration first: the shot lasts as long as the line needs.
        nar = os.path.join(d, "narration.wav")
        secs = s["seconds"]
        if s.get("narration"):
            secs = max(secs, audio.narrate(s["narration"], nar) + 0.8)
        speed = s.get("speed", 2.0)
        minutes = secs * speed / 60 + 0.6
        tick = int(s["tick"])
        day, rem = tick // (30 * 60 * 24) + 1, tick % (30 * 60 * 24)
        hh, mm, ss = rem // (30 * 60), rem // 30 % 60, rem % 30 * 2      # to the tick: a whole minute early can miss the moment
        win = os.path.join(d, "window")
        frames = os.path.join(d, "frames")
        wnp = os.path.join(win, "window.npz")
        if os.path.exists(wnp):
            with np.load(wnp) as z:                                   # closed at once: replay may rewrite it (Windows locks)
                stale = int(z["t0"]) != tick                          # made before shots started on their exact tick
            if stale:
                shutil.rmtree(frames, ignore_errors=True)
        # Frames already complete for this very shot (started.json matched): only the HUD and the mix are redone.
        have = (s["type"] != "map" and os.path.exists(os.path.join(frames, "tags.json")) and os.path.exists(wnp)
                and len(glob.glob(os.path.join(frames, "f_*.png"))) >= int(float(f"{secs:.2f}") * a.fps))   # render3's own count
        if not have:
            sh([PY, "-I", os.path.join(ROOT, "sim", "replay.py"), "--run", run, "--day", str(day), "--time", f"{hh:02d}:{mm:02d}:{ss:02d}",
                "--minutes", f"{minutes:.2f}", "--out", win])
        if s["type"] == "map":                                        # the town from above: Pillow, seconds not minutes
            sh([PY, "-I", os.path.join(ROOT, "render", "mapview.py"), "--run", run, "--window", win, "--out", frames,
                "--seconds", f"{secs:.2f}", "--speed", str(speed), "--fps", str(a.fps), "--res", str(a.res[0]), str(a.res[1])])
        cmd = [BLENDER, "-b", "-P", os.path.join(ROOT, "render", "render3.py"), "--", "--run", run, "--window", win, "--out", frames,
               "--center", str(s["center"][0]), str(s["center"][1]), "--size", str(s["size"]), "--seconds", f"{secs:.2f}",
               "--speed", str(speed), "--fps", str(a.fps), "--res", str(a.res[0]), str(a.res[1]), "--samples", str(a.samples),
               "--push", "0.88"]
        if s.get("cut"):
            cmd += ["--cut"] + [str(c) for c in s["cut"]]
        if s.get("follow"):
            cmd += ["--follow", s["follow"]]
        if s.get("night_fill"):
            cmd += ["--night-fill"]
        if s["type"] == "wide":
            cmd += ["--radius", "140"]
        if s["type"] != "map" and not have:
            sh(cmd)
        video = os.path.join(d, "video.mp4")
        sh([PY, "-I", os.path.join(ROOT, "render", "compose.py"), "--run", run, "--window", win, "--frames", frames,
            "--place", s.get("place", ""), "--focus", s.get("focus", ""), "--caption", s.get("caption", ""), "--out", video,
            "--center", str(s["center"][0]), str(s["center"][1]), "--size", str(s["size"]),
            "--title", s.get("day_title", ""), "--subtitle", s.get("day_sub", ""),
            "--panel-head", s.get("panel_head", ""), "--panel-text", s.get("panel_text", ""), "--follow", s.get("follow", ""),
            "--push", "0.88" if s["type"] != "map" else "1.0", "--seconds", f"{secs:.2f}"] + (["--title-hold"] if s.get("title_hold") else [])
           + (["--pulse", *map(str, s["pulse"])] if s.get("pulse") else []))
        sfx = os.path.join(d, "sfx.wav")
        audio.mix_shot(run, tick, secs, speed, s["center"], s["size"], sfx,
                       picks=json.load(open(os.path.join(d, "sounds.json"))))     # what compose drew, nothing else
        ins = ["-i", video, "-i", sfx] + (["-i", nar] if os.path.exists(nar) else [])
        filt = "[1:a]volume=0.8[s];" + ("[2:a]adelay=400|400,volume=1.6[n];[s][n]amix=inputs=2:duration=first:normalize=0[a]"
                                        if os.path.exists(nar) else "[s]anull[a]")
        sh(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", filt, "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", final])
        open(spec_path, "w").write(spec + post)
    # Cut together (every shot has its own soundtrack), then lay the music bed under everything.
    norm, used = [], []
    for (p, done), s in zip(parts, shots):
        if not done():
            continue
        used.append(s)
        q = p.replace("final.mp4", "norm.mp4")
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-vf", f"scale={a.res[0]}:{a.res[1]},fps={a.fps}", "-c:v", "libx264",
            "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", q])
        norm.append(q)
    lst = os.path.join(ep, "list.txt")
    quote = lambda p: "'" + p.replace("'", "'\\''") + "'"              # ffmpeg concat quoting (an apostrophe in a path)
    open(lst, "w").write("".join(f"file {quote(p)}\n" for p in norm))
    cut = os.path.join(ep, "cut.mp4")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", cut])
    dur = float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cut]).strip())
    bed = os.path.join(ep, "music.wav")
    lens = [float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", q]).strip()) for q in norm]
    t_, marks = 0.0, []
    for L, s in zip(lens, used):                                    # how tense each stretch of the cut is
        pri = s.get("pri", 0)
        level = 0.45 if s["type"] == "wide" else min(1.0, max(0.3, (pri - 4) / 10))
        if s.get("cold_open"):
            level = 1.0
        marks.append((t_, t_ + L, level, s["type"] == "beat" and (pri >= 13 or s.get("cold_open"))))
        t_ += L
    music_bed(dur, bed, marks)
    out = os.path.join(ep, "episode.mp4")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", cut, "-i", bed, "-filter_complex",
        "[1:a]volume=0.35[m];[0:a][m]amix=inputs=2:duration=first:normalize=0," + LOUD + "[a]", "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", out])
    print("wrote", out, f"({dur:.0f} s)")
    youtube_kit(run, ep, norm, used, a.res, json.load(open(os.path.join(ep, "shots.json"))).get("meta", {}))
    if a.shorts:
        shorts(ep, [(p, s) for (p, done), s in zip(parts, shots) if done() and s["type"] == "beat" and not s.get("cold_open")], a.shorts,
               json.load(open(os.path.join(run, "people.json"))))


def storylines(beats, cast, n, length, most=58.0):
    """Up to n characters' stories: the beats whose narration names them (or that follow them), in order, at most
    `most` seconds each (dropping their weakest middle beats). Strongest story first; one already inside another is skipped."""
    stories = []
    for c in cast.values():
        first = first_name(c["name"])
        mine = [b for b in beats if not b[1].get("panel_head") and (b[1].get("focus") == c["name"]
                or first in b[1].get("narration", "").replace(",", " ").replace(".", " ").replace("'s", " ").split())]
        if len(mine) < 2:
            continue
        while sum(length(b[0]) for b in mine) > most and len(mine) > 2:
            mine.remove(min(mine[1:-1], key=lambda b: b[1].get("base", 0)))
        stories.append((sum(b[1].get("base", 0) for b in mine), c, mine))
    picked = []
    for score, c, mine in sorted(stories, key=lambda t: -t[0]):
        if all(not {b[0] for b in mine} <= {b[0] for b in m} for _, m in picked):
            picked.append((c, mine))
    return picked[:n]


def shorts(ep, beats, n, cast):
    """Vertical 9:16 Shorts, one per character: their beats cut together under a band with their name, role and the
    day. The shot is cropped to the column between the HUD's corner panels, so no counter is cut in half."""
    from PIL import Image, ImageDraw, ImageFont
    out = os.path.join(ep, "shorts")
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, "short_*")):
        os.remove(old)
    def font(size):
        try:
            return ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", size)
        except OSError:
            return ImageFont.load_default(size)
    length = lambda p: float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).strip())
    lines = []
    for k, (c, mine) in enumerate(storylines(beats, cast, n, length), 1):
        clips = []
        for m, (p, s) in enumerate(mine):
            top = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
            d = ImageDraw.Draw(top)
            d.rectangle([0, 0, 1080, 330], fill=(8, 10, 14, 255))
            d.text((540, 110), c["name"].upper(), font=font(96), fill=(255, 255, 255), anchor="mm")
            d.text((540, 190), c.get("role", "").upper(), font=font(44), fill=(170, 176, 186), anchor="mm")
            d.text((540, 270), f"DAY {s.get('day', '')}  \u00b7  {s.get('time', '')}", font=font(60), fill=(255, 196, 0), anchor="mm")
            png = os.path.join(out, f"band_{k:02d}_{m:02d}.png")
            top.save(png)
            clip = os.path.join(out, f"clip_{k:02d}_{m:02d}.mp4")
            # shortcut: at 1280x720 compose.py's panels end at x=333 (left) and start at x=837 (right); revisit if they move
            sh(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-i", png, "-filter_complex",
                "[0:v]scale=1280:720,split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2[bg];"
                "[b]crop=486:640:342:40,scale=1080:1422[fg];[bg][fg]overlay=0:330[v];[v][1:v]overlay=0:0[o]",
                "-map", "[o]", "-map", "0:a", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-r", "24",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "160k", clip])
            clips.append(clip)
        lst = os.path.join(out, f"list_{k:02d}.txt")
        open(lst, "w").write("".join(f"file '{os.path.basename(q)}'\n" for q in clips))
        dst = os.path.join(out, f"short_{k:02d}.mp4")
        sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c:v", "copy", "-af", LOUD,
            "-c:a", "aac", "-b:a", "160k", dst])
        for q in clips + [lst] + glob.glob(os.path.join(out, f"band_{k:02d}_*.png")):
            os.remove(q)
        days = sorted({s.get("day") for _, s in mine})
        lines.append(f"{os.path.basename(dst)}: {c['name']}, {c.get('role', '')} - Day {days[0]}" + (f" to Day {days[-1]}" if days[-1] != days[0] else "") + " #shorts")
    open(os.path.join(out, "shorts.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("wrote", len(lines), "shorts to", out)


def thumbnail(fdir, subject, words, length, video, ep, size=18.0):
    """1280x720: zoom on the subject, cold shadows and a red glow, vignette, a red ring and arrow on them, big words."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    raw = sorted(glob.glob(os.path.join(fdir, "f_*.png")))
    tags = json.load(open(os.path.join(fdir, "tags.json")))["tags"] if os.path.exists(os.path.join(fdir, "tags.json")) else {}
    if raw:
        k = int(len(raw) * 0.6)
        img = Image.open(raw[k]).convert("RGB")
        fr = tags.get(str(k), {})
        who = subject if subject in fr else next(iter(fr), None)
    else:
        png = os.path.join(ep, "thumbnail.png")
        sh(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{length * 0.6:.2f}", "-i", video, "-frames:v", "1", png])
        img, fr, who = Image.open(png).convert("RGB"), {}, None
    W, H = img.size
    u, v = (fr[who][0], fr[who][1]) if who else (0.5, 0.5)
    v = min(1.0, v + 1.2 * 0.85 * (W / size) / H)                       # tags float 2.1 m up: drop ~1.2 m to the body
    z = 1.45                                                            # zoom in, keeping the subject right of centre
    cw, ch = W / z, H / z
    x0 = min(max(u * W - cw * 0.62, 0), W - cw); y0 = min(max(v * H - ch * 0.5, 0), H - ch)
    img = img.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((1280, 720), Image.LANCZOS)
    sx, sy = (u * W - x0) / cw * 1280, (v * H - y0) / ch * 720       # the subject in thumbnail pixels
    img = ImageEnhance.Contrast(img).enhance(1.35)
    img = ImageEnhance.Color(img).enhance(1.25)
    img = ImageEnhance.Sharpness(img).enhance(1.4)
    a = np.asarray(img).astype(np.float32) / 255
    lum = a.mean(2, keepdims=True)
    a = a * (1 - 0.35 * (1 - lum)) + np.array([0.02, 0.05, 0.12]) * (1 - lum)          # cold shadows
    yy, xx = np.mgrid[0:720, 0:1280]
    d = np.sqrt(((xx - sx) / 520) ** 2 + ((yy - sy) / 360) ** 2)
    a[..., 0] += 0.22 * np.clip(1 - np.abs(d - 0.55) / 0.35, 0, 1) * (1 - lum[..., 0])  # a red glow round the subject
    vig = np.clip(((xx - 640) / 640) ** 2 + ((yy - 360) / 360) ** 2 - 0.35, 0, 1)
    a *= (1 - 0.65 * vig)[..., None]
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    d_ = ImageDraw.Draw(img, "RGBA")
    r = 70
    if who:
        for w_, col in ((22, (255, 40, 40, 70)), (10, (255, 45, 45, 255))):           # the ring, with a soft glow
            d_.ellipse([sx - r, sy - r, sx + r, sy + r], outline=col, width=w_)
        ax, ay = 455, 455                                                             # an arrow from the words to them
        ang = np.arctan2(sy - ay, sx - ax); ex, ey = sx - np.cos(ang) * (r + 14), sy - np.sin(ang) * (r + 14)
        d_.line([ax, ay, ex, ey], fill=(255, 45, 45, 255), width=14)
        hx, hy = np.cos(ang), np.sin(ang)
        d_.polygon([(ex, ey), (ex - 42 * hx + 24 * hy, ey - 42 * hy - 24 * hx), (ex - 42 * hx - 24 * hy, ey - 42 * hy + 24 * hx)],
                   fill=(255, 45, 45, 255))
    try:
        big = ImageFont.truetype("C:/Windows/Fonts/impact.ttf", 170)
    except OSError:
        try:
            big = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 170)
        except OSError:
            big = ImageFont.load_default(170)
    for k_, (word, col) in enumerate(zip(words, ((255, 255, 255), (255, 46, 46)))):
        x_, y_ = 46, 40 + k_ * 175
        d_.text((x_ + 8, y_ + 10), word, font=big, fill=(0, 0, 0, 170))           # drop shadow
        d_.text((x_, y_), word, font=big, fill=col, stroke_width=9, stroke_fill=(0, 0, 0))
    return img


def youtube_kit(run, ep, norm, shots, res, meta=None):
    """What the upload needs: chapters (from the day titles), a description and a thumbnail."""
    from PIL import Image, ImageDraw, ImageFont
    lens = [float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", q]).strip()) for q in norm]
    starts = np.concatenate([[0], np.cumsum(lens)[:-1]])
    marks = [(0.0, "Cold open")] + [(t, s["day_title"].title() + (f": {s['stage'].capitalize()}" if s.get("stage") and s["day_title"].startswith("DAY") else ""))
                                    for t, s in zip(starts, shots) if s.get("day_title") and t > 0]        # chapters from the day titles
    if len(marks) > 1 and shots and shots[0].get("cold_open") is None:
        marks = marks[1:]
    chapters = [m for k, m in enumerate(marks) if k + 1 == len(marks) or marks[k + 1][0] - m[0] >= 10]   # YouTube: 10 s minimum
    chapters = [(0.0, chapters[0][1])] + chapters[1:] if chapters else []
    stamp = lambda t: f"{int(t // 60)}:{int(t % 60):02d}"
    if meta:                                                         # the cut's own span (the run may go on past it)
        start_pop, end_alive, days = meta["pop"], meta["alive_end"], meta["days"]
    else:
        stats = [l.strip().split(",") for l in open(os.path.join(run, "stats.csv")) if l.endswith("\n")][1:]
        start_pop, end_alive, days = int(stats[0][3]) + int(stats[0][4]), int(stats[-1][3]), int(stats[-1][1])
    span = f"{days} day{'s' if days != 1 else ''}"
    # Packaging scored with yt-package's title.py: 98/100, "zombie" inside the 40 characters a phone shows, and the
    # thumbnail says what the title doesn't ("TOLD NO ONE" vs "hidden bites").
    title = f"Zombie Outbreak Sim: 4 Hidden Bites, {start_pop:,} People, {span.title()}"
    hook = shots[0].get("narration", "") if shots and shots[0].get("cold_open") else ""
    desc = ([hook, ""] if hook else []) + [f"{start_pop:,} people. {span}. {end_alive:,} still alive at the end.", "",
            "Every person in this town is simulated: a job, a family, nerve, fitness, what they know and what they fear.",
            "Nobody is scripted. The story is whatever the simulation did.", ""]
    if len(chapters) >= 3:
        desc += ["Chapters"] + [f"{stamp(t)} {name}" for t, name in chapters] + [""]
    desc += ["Made with a custom Python agent simulation, rendered in Blender, narrated with Kokoro TTS. Music is synthesized."]
    open(os.path.join(ep, "youtube.txt"), "w", encoding="utf-8").write(f"TITLE\n{title}\n\nDESCRIPTION\n" + "\n".join(desc) + "\n")
    # Thumbnail: the cold open's most dramatic frame, zoomed on its character and graded, with a ring and an arrow on
    # the person, and three words (a fourth is a grey smear at feed size).
    pick = next((k for k, s in enumerate(shots) if "never told anyone" in s.get("narration", "")), None)   # a hidden bite
    words = ("TOLD", "NO ONE")
    if pick is None:
        pick = next((k for k, s in enumerate(shots) if s.get("kind") == "first_turn"), 0)
        words = ("PATIENT", "ZERO") if shots and shots[pick].get("kind") == "first_turn" else words
    s0 = shots[pick] if shots else {}
    fdir = os.path.join(os.path.dirname(norm[pick]), "frames")
    img = thumbnail(fdir, s0.get("focus") or s0.get("follow") or "", words, lens[pick], norm[pick], ep, s0.get("size", 18))
    img.save(os.path.join(ep, "thumbnail.jpg"), quality=92)
    print("wrote", os.path.join(ep, "youtube.txt"), "and thumbnail.jpg")


if __name__ == "__main__":
    main()
