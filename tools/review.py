"""Review a finished episode before it goes anywhere. From sim-studio:

    python -I tools/review.py runs/ep1/episode [--every 5]

Writes <episode>/review/sheet_NN.jpg (4x4 frames, one every --every seconds; sheet NN covers the stretch printed next
to it) and short_NN.jpg (one strip per Short), then prints the length, loudness and peak of the episode and each Short
against YouTube's targets. Look at every sheet: a subject off screen, an empty room, a label on the HUD, someone
inside furniture. Then read youtube.txt and shorts/shorts.txt aloud once.
"""
import glob, json, os, re, subprocess, sys

TARGET_LUFS, MAX_PEAK = -14.0, -1.0           # YouTube plays at -14 LUFS and never turns a quiet video up


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stderr


def length(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                         capture_output=True, text=True).stdout
    return float(out.strip())


def loudness(p):
    s = run(["ffmpeg", "-nostats", "-i", p, "-af", "ebur128=peak=true", "-f", "null", "-"]).split("Summary:")[-1]
    return float(re.search(r"I:\s+(-?[\d.]+) LUFS", s)[1]), float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", s)[1])


def current(d, shot):
    """Is this shot's final.mp4 made from this very shot? make_episode.py writes shot.json as the spec + a POST tag."""
    try:
        txt = open(os.path.join(d, "shot.json")).read()
        spec = json.loads(txt[:txt.rindex("}") + 1])
    except (OSError, ValueError):
        return False
    return os.path.exists(os.path.join(d, "final.mp4")) and all(spec.get(k) == v for k, v in shot.items())


def report(name, p, short=False):
    secs, (i, pk) = length(p), loudness(p)
    issues = [f"loudness {i:.1f} (want {TARGET_LUFS:.0f} +/- 1.5)"] if abs(i - TARGET_LUFS) > 1.5 else []
    issues += [f"peak {pk:.1f} dBFS (want under {MAX_PEAK:.0f})"] if pk > MAX_PEAK else []
    issues += ["over 60 s"] if short and secs > 60 else []
    print(f"{'ok  ' if not issues else 'FIX '} {name:16s} {secs:6.1f} s  {i:6.1f} LUFS  peak {pk:5.1f}  {'; '.join(issues)}")
    return not issues


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ep = sys.argv[1]
    every = float(sys.argv[sys.argv.index("--every") + 1]) if "--every" in sys.argv else 5.0
    out = os.path.join(ep, "review")
    os.makedirs(out, exist_ok=True)
    video = os.path.join(ep, "episode.mp4")
    for old in glob.glob(os.path.join(out, "*.jpg")):
        os.remove(old)
    run(["ffmpeg", "-y", "-i", video, "-vf", f"fps=1/{every},scale=480:-1,tile=4x4", os.path.join(out, "sheet_%02d.jpg")])
    span = 16 * every
    for k, p in enumerate(sorted(glob.glob(os.path.join(out, "sheet_*.jpg")))):
        a = k * span
        print(f"{os.path.basename(p)}: {int(a // 60)}:{int(a % 60):02d} - {int((a + span) // 60)}:{int((a + span) % 60):02d}")
    ok = report("episode", video)
    for p in sorted(glob.glob(os.path.join(ep, "shorts", "short_*.mp4"))):
        n = os.path.splitext(os.path.basename(p))[0]
        cols = max(1, min(10, int(length(p) // 4)))
        run(["ffmpeg", "-y", "-i", p, "-vf", f"fps=1/4,scale=270:-1,tile={cols}x1", "-frames:v", "1", os.path.join(out, n + ".jpg")])
        ok &= report(n, p, short=True)
    shots = json.load(open(os.path.join(ep, "shots.json")))["shots"]
    missing = [k for k, s in enumerate(shots) if not current(os.path.join(ep, f"s{k:02d}"), s)]
    if missing:
        ok = False
        print(f"FIX  shots missing or out of date (re-run make_episode.py; the cut skips them): {missing}")
    print(f"sheets in {out}" + ("" if ok else "  -- fix the lines marked FIX"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
