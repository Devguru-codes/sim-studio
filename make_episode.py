"""Build a finished video from a run: for each shot in <run>/episode/shots.json -> replay the window,
render it in Blender, overlay the HUD, mix the sound and narration -> cut everything together.

python make_episode.py --run runs/v8 [--res 1280 720] [--fps 24] [--samples 16] [--only 0 3]
Resumable: finished shots are skipped. Output: <run>/episode/episode.mp4
"""
import argparse, json, math, os, shutil, subprocess, sys
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BLENDER = os.environ.get("BLENDER") or shutil.which("blender") or r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
sys.path.insert(0, os.path.join(ROOT, "render"))


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r.stdout


def card(title, sub, seconds, res, out_mp4):
    from PIL import Image, ImageDraw, ImageFont
    W, H = res
    img = Image.new("RGB", (W, H), (10, 12, 16))
    d = ImageDraw.Draw(img)
    def font(px):
        try:
            return ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", px)
        except OSError:                                   # not on Windows: Pillow's built-in font
            return ImageFont.load_default(px)
    f1, f2 = font(int(H * 0.085)), font(int(H * 0.04))
    d.text((W / 2, H * 0.44), title.upper(), font=f1, fill=(236, 240, 244), anchor="mm")
    d.text((W / 2, H * 0.58), sub, font=f2, fill=(245, 166, 35), anchor="mm")
    png = out_mp4.replace(".mp4", ".png")
    img.save(png)
    sh(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-t", f"{seconds:.2f}", "-r", "24",
        "-vf", "fade=in:0:12,fade=out:st=%.2f:d=0.5" % max(0, seconds - 0.5), "-pix_fmt", "yuv420p", out_mp4])


def music_bed(seconds, out_wav):
    """A slow, low drone pad -- tension without a melody (synthesized, no licensing)."""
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
    sf.write(out_wav, np.stack([x, x], 1).astype(np.float32), SR)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--res", type=int, nargs=2, default=[1280, 720])
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--only", type=int, nargs="*", default=None)
    ap.add_argument("--blender", default=None, help="path to blender (default: $BLENDER, then PATH)")
    a = ap.parse_args()
    global BLENDER
    BLENDER = a.blender or BLENDER
    run = os.path.abspath(a.run)
    ep = os.path.join(run, "episode")
    shots = json.load(open(os.path.join(ep, "shots.json")))["shots"]
    import audio
    parts = []
    for k, s in enumerate(shots):
        d = os.path.join(ep, f"s{k:02d}")
        os.makedirs(d, exist_ok=True)
        final = os.path.join(d, "final.mp4")
        parts.append(final)
        if a.only is not None and k not in a.only or os.path.exists(final):
            continue
        print(f"[{k + 1}/{len(shots)}] {s['type']} {s.get('caption', s.get('title', ''))}", flush=True)
        if s["type"] == "card":
            card(s["title"], s.get("sub", ""), s["seconds"], a.res, final)
            continue
        # Narration first: the shot lasts as long as the line needs.
        nar = os.path.join(d, "narration.wav")
        secs = s["seconds"]
        if s.get("narration"):
            secs = max(secs, audio.narrate(s["narration"], nar) + 0.8)
        speed = s.get("speed", 2.0)
        minutes = secs * speed / 60 + 0.6
        tick = int(s["tick"])
        day, rem = tick // (30 * 60 * 24) + 1, tick % (30 * 60 * 24)
        hh, mm = rem // (30 * 60), rem // 30 % 60
        win = os.path.join(d, "window")
        sh([PY, "-I", os.path.join(ROOT, "sim", "replay.py"), "--run", run, "--day", str(day), "--time", f"{hh:02d}:{mm:02d}",
            "--minutes", f"{minutes:.2f}", "--out", win])
        frames = os.path.join(d, "frames")
        cmd = [BLENDER, "-b", "-P", os.path.join(ROOT, "render", "render3.py"), "--", "--run", run, "--window", win, "--out", frames,
               "--center", str(s["center"][0]), str(s["center"][1]), "--size", str(s["size"]), "--seconds", f"{secs:.2f}",
               "--speed", str(speed), "--fps", str(a.fps), "--res", str(a.res[0]), str(a.res[1]), "--samples", str(a.samples),
               "--push", "0.88"]
        if s.get("cut"):
            cmd += ["--cut"] + [str(c) for c in s["cut"]]
        if s.get("follow"):
            cmd += ["--follow", s["follow"]]
        if s["type"] == "wide":
            cmd += ["--radius", "140"]
        sh(cmd)
        video = os.path.join(d, "video.mp4")
        sh([PY, "-I", os.path.join(ROOT, "render", "compose.py"), "--run", run, "--window", win, "--frames", frames,
            "--place", s.get("place", ""), "--focus", s.get("focus", ""), "--caption", s.get("caption", ""), "--out", video])
        sfx = os.path.join(d, "sfx.wav")
        audio.mix_shot(run, tick, secs, speed, s["center"], sfx)
        ins = ["-i", video, "-i", sfx] + (["-i", nar] if os.path.exists(nar) else [])
        filt = "[1:a]volume=0.8[s];" + ("[2:a]adelay=400|400,volume=1.6[n];[s][n]amix=inputs=2:duration=first:normalize=0[a]"
                                        if os.path.exists(nar) else "[s]anull[a]")
        sh(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", filt, "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", final])
    # Cut together (cards get silent audio), then lay the music bed under everything.
    norm = []
    for p in parts:
        if not os.path.exists(p):
            continue
        q = p.replace("final.mp4", "norm.mp4")
        has_a = "audio" in sh(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", p])
        args = ["ffmpeg", "-y", "-loglevel", "error", "-i", p] + ([] if has_a else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]) + \
               ["-vf", f"scale={a.res[0]}:{a.res[1]},fps={a.fps}", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-ac", "2"] + ([] if has_a else ["-shortest"]) + [q]
        sh(args)
        norm.append(q)
    lst = os.path.join(ep, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in norm))
    cut = os.path.join(ep, "cut.mp4")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", cut])
    dur = float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cut]).strip())
    bed = os.path.join(ep, "music.wav")
    music_bed(dur, bed)
    out = os.path.join(ep, "episode.mp4")
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", cut, "-i", bed, "-filter_complex",
        "[1:a]volume=0.35[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", out])
    print("wrote", out, f"({dur:.0f} s)")


if __name__ == "__main__":
    main()
