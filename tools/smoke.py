"""The whole pipeline, tiny, end to end: proves a machine (or a change) can make an episode before you spend hours on
one. From sim-studio, with nothing else heavy running (about 15-25 minutes, most of it the first run's caches):

    python -I tools/smoke.py

1. simulates the first 3.6 hours of day 1 into runs/_smoke (seed 7),
2. checks a stretch of it replays exactly,
3. writes a 2-minute shot list,
4. renders its first 3 shots small (320x180, 4 samples) with narration, sound and HUD, plus 1 Short,
5. reviews the result (tools/review.py).
Ends with "smoke ok" or the first step that failed. Delete runs/_smoke afterwards if you like.
"""
import os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join("runs", "_smoke")
PY = [sys.executable, "-I"]
STEPS = [
    ("simulate", PY + ["sim/engine.py", "--days", "0.15", "--out", RUN]),
    ("replay check", PY + ["sim/test_replay.py", RUN]),
    ("shot list", PY + ["sim/director.py", "--run", RUN, "--minutes", "2"]),
    ("render 3 shots", PY + ["make_episode.py", "--run", RUN, "--only", "0", "1", "2", "--res", "320", "180",
                             "--samples", "4", "--shorts", "1"]),
    ("review", PY + ["tools/review.py", os.path.join(RUN, "episode")]),
]

if os.path.exists(os.path.join(ROOT, RUN)):
    shutil.rmtree(os.path.join(ROOT, RUN))      # a fresh run every time: the point is that it works from nothing
for name, cmd in STEPS:
    print(f"-- {name}: {' '.join(cmd[1:])}", flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    # review exits 1 for warnings (a quiet Short, shots outside --only); anything else failing is fatal
    if r.returncode != 0 and name != "review":
        sys.exit(f"smoke FAILED at: {name}")
print("smoke ok: the pipeline works on this machine. Look at runs/_smoke/episode/review/ and episode.mp4")
