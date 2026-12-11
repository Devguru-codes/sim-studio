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
# A camera following someone east (it reaches x = 140 six seconds in): the sounds by the start are out of frame
# by the time they happen, and a scream where the camera now is comes in.
sounds.append({"tick": 1006, "sound": "scream", "x": 141, "y": 100, "db": 96})
with open(os.path.join(run, "sounds.jsonl"), "w") as f:                               # the sim logs in time order
    f.writelines(json.dumps(e) + "\n" for e in sorted(sounds, key=lambda e: e["tick"]))
audio._log.clear()
moving = audio.pick(run, 1000, 9.0, 2.0, (100, 100), 24, cam_at=lambda lead: (100 + lead * 40 / 6, 100.0))
assert [(p["sound"], p["x"]) for p in moving] == [("scream", 141)], moving

# The action numbers the sim writes and the render reads: compose's tag words and render3's sleepers use copies
# of engine.ACTIONS (importing it would change the run's code fingerprint), so they must stay equal.
import ast  # noqa: E402
here = os.path.dirname(os.path.abspath(__file__))
def literal(path, name):
    for node in ast.parse(open(path, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
engine_actions = literal(os.path.join(here, "..", "sim", "engine.py"), "ACTIONS")
assert literal(os.path.join(here, "compose.py"), "ACTIONS") == engine_actions, "compose.ACTIONS differs from engine.ACTIONS"
assert literal(os.path.join(here, "render3.py"), "SLEEP") == engine_actions.index("sleep"), "render3.SLEEP is not sleep"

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
# Walked cells: a person crossing a shelf between two ticks marks the cells in between; a sleeper and a far walker don't.
xy = np.array([[[0.0, 0.0], [1.0, 1.0], [500.0, 500.0]], [[4.0, 0.0], [1.0, 1.0], [504.0, 500.0]]], np.float32)
keep = np.array([[True, False, True], [True, False, True]])
cells = campath.walked(xy, keep, (0.0, 0.0), 50.0)
assert campath.blocked(cells, 2.0, 0.0, 0.4, 0.7) and not campath.blocked(cells, 1.0, 1.0, 0.3, 0.3), "shelf on the path / bed"
assert not campath.blocked(cells, 2.0, 2.0, 0.4, 0.7) and not any(i > 100 for i, _ in cells), "off the path / far away"
# Shorts: one story per character, named in the narration or followed; trimmed to the limit keeping first and last;
# a story inside a bigger one (Nadia only appears where Carol does) is skipped.
sys.path.insert(0, os.path.dirname(here))
import make_episode  # noqa: E402
beats = [(f"p{i}", {"narration": t, "base": b, "focus": f}) for i, (t, b, f) in enumerate([
    ("Carol hides a bite from Nadia.", 9, ""), ("Vince locks up.", 5, ""), ("Carol and Nadia argue.", 7, ""),
    ("He waits.", 3, "Vince Madsen"), ("Vince's shop burns.", 8, ""), ("Vince runs east.", 6, "")])]
cast = {"1": {"name": "Carol Whitaker"}, "2": {"name": "Vince Madsen"}, "3": {"name": "Nadia Whitaker"}, "4": {"name": "Eli Park"}}
got = make_episode.storylines(beats, cast, 3, lambda p: 10.0, most=30.0)
assert [(c["name"], [p for p, _ in m]) for c, m in got] == [("Vince Madsen", ["p1", "p4", "p5"]), ("Carol Whitaker", ["p0", "p2"])], got
print("render: pick keeps on-screen sounds, one of a kind, with a moving camera; projection, camera path, action lists, Shorts stories, walked cells ok")
