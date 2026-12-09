"""Checks for the plain-Python parts of the renderer (no Blender needed, a few seconds):

python -I render/test_render.py

- audio.pick: a shot uses only sounds made inside its frame, one of each kind (the loudest), none on a map.
- campath: the camera path and projection compose.py uses to draw sounds where they happened.
"""
import json, math, os, sys, tempfile
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio, campath  # noqa: E402

# audio.pick on a made-up sound log: shot centred on (100, 100), 24 m wide, starting at tick 1000, 2x speed, 9 s.
run = tempfile.mkdtemp()
sounds = [
    {"tick": 990, "sound": "dog_bark", "x": 100, "y": 104, "db": 90},                 # a short bark before the shot: over
    {"tick": 1003, "sound": "scream", "x": 102, "y": 100, "db": 90},                  # on screen
    {"tick": 1004, "sound": "scream", "x": 101, "y": 100, "db": 96},                  # on screen and louder: this one
    {"tick": 1005, "sound": "siren", "x": 300, "y": 300, "db": 130},                  # loud, but far out of frame
    {"tick": 1006, "sound": "running", "x": 100, "y": 100, "db": 80},                 # footsteps: never a moment
    {"tick": 1007, "sound": "glass_break", "x": 97, "y": 98, "db": 92},               # on screen
    {"tick": 1100, "sound": "rifle", "x": 100, "y": 100, "db": 120},                  # after the shot ends
]
with open(os.path.join(run, "sounds.jsonl"), "w") as f:
    f.writelines(json.dumps(e) + "\n" for e in sounds)
got = audio.pick(run, 1000, 9.0, 2.0, (100, 100), 24)
assert sorted(p["sound"] for p in got) == ["glass_break", "scream"], got
scream = next(p for p in got if p["sound"] == "scream")
assert (scream["x"], scream["lead"]) == (101, 4.0), scream                            # the loudest scream, 4 ticks * 2 s / 2x
assert audio.pick(run, 1000, 9.0, 2.0, (100, 100), 1000) == [], "a map shot plays no sounds"

# campath: the centre of the shot lands mid-frame; one metre along the camera's right edge moves 1/scale of the width.
cam = (250.0, 120.0, 24.0)
u, v = campath.project(250.0, 120.0, 0.0, cam, (1280, 720))
assert abs(u - 0.5) < 1e-9 and abs(v - 0.5) < 1e-9, (u, v)
right = campath.rotation() @ np.array([1.0, 0.0, 0.0])
u2, v2 = campath.project(250.0 + right[0], 120.0 + right[1], right[2], cam, (1280, 720))
assert abs(u2 - (0.5 + 1 / 24.0)) < 1e-9 and abs(v2 - 0.5) < 1e-9, (u2, v2)
# A followed person standing still: the camera sits on them from the first frame, and the push-in ends at --push.
xy = np.tile(np.array([[[10.0, 20.0], [50.0, 60.0]]], np.float32), (40, 1, 1))
path = campath.path((0.0, 0.0), 30.0, 0.88, 24, xy, 0.5, follow=1)
assert path[0][:2] == (50.0, 60.0) and abs(path[-1][0] - 50.0) < 1e-6 and math.isclose(path[-1][2], 30.0 * 0.88), path[-1]
print("render: pick keeps on-screen sounds, one of a kind; projection and camera path ok")
