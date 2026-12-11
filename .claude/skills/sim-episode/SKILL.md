---
name: sim-episode
description: Make, review and fix a sim-studio episode end to end - simulate a run, write the shot list, render, review, package for YouTube. Use for "make an episode", "render the 10-day / 100-day video", "review the episode", "the Shorts look wrong", "re-render shot N", or any request to produce or check a video from a run in runs/.
---

# sim-episode

Read `AGENTS.md` first: its rules (seed 7, the code fingerprint, one heavy job, tests) apply to every step here.
Commands run from `sim-studio` with the venv's Python (`venv/Scripts/python` on Windows). Never upload anything:
the user publishes. Never commit `runs/` or `renders/`.

## 1. Check the machine and the code

`python -I tools/check.py` must end with `all passed`. On a new machine, or after changes to `make_episode.py` or
`render/`, also run `python -I tools/smoke.py` once (15-25 minutes, renders 3 tiny shots).

## 2. The run

- New run: `python tools/detach.py runs/X/engine.log venv/Scripts/python -I sim/engine.py --days 100 --out runs/X`.
  Detach every long job, or it dies when the session closes. A run takes hours; report progress from the last
  lines of `runs/X/engine.log` (`day N: alive ...`), don't wait on it.
- Pause: `sim/engine.py --save --out runs/X`. Continue: the same detach command with `--resume`.
- Before rendering an older run, check it still replays: `python -I sim/test_replay.py runs/X`. A fingerprint
  mismatch means the simulation code changed since; say so and stop (render from the commit that made it).

## 3. The shot list

`python -I sim/director.py --run runs/X [--days 10] [--minutes 9] [--name episode]`, then read every narration line in
`runs/X/episode/shots.json` in order, as a viewer would. Look for:
- a line that contradicts the one before for the same person (a plan, then the opposite, with no cause given),
- names that read wrong ("Sgt." as a first name), numbers that read wrong ("1 people"),
- a day with no shot, a character set up ("Remember that") and never paid off.
Fix the cause in `sim/director.py` (`BEATS`, `fmt`, the selection loop), add an assert to `sim/test_director.py`,
and re-run the director. Compare the new shots.json with the old one: a change that shifts which shots are picked
re-renders every shot after it, so prefer fixes that only change the words.

## 4. Render

1. One cheap test shot first: `make_episode.py --run runs/X --only N --res 640 360 --samples 4` (shots count from 0).
2. Look at its frames (`runs/X/episode/sNN/frames/`, `final.mp4`) before the full render.
3. Full render, detached: `python tools/detach.py runs/X/render.log venv/Scripts/python -I make_episode.py --run runs/X`.
   About 15 minutes per Blender shot; maps take seconds. It resumes: re-run the same command after any stop.
4. If a simulation must run at the same time, also run `bash tools/ram_guard.sh runs/<sim run>` detached.

What re-renders what: frames are redone only when a key in `FRAME_KEYS` (make_episode.py) changes. HUD or sound
changes need `POST` bumped (recomposes every shot from its frames, minutes); map board changes need `MAP_POST`.
Renderer changes (`render3.py`, `assets.py`, ...) re-render nothing by themselves: delete `runs/X/episode/sNN/` for
the shots that must show the change (ask first; it's the user's work).

## 5. Review

`python -I tools/review.py runs/X/episode`, then open every `review/sheet_NN.jpg` and `review/short_NN.jpg`. Check:
- the subject is in frame and visible in every shot (not behind or inside furniture, not off screen),
- no empty shot (a room with nobody in it while the narration describes people),
- labels don't cover the HUD counters, captions match what is on screen,
- every line marked `FIX` (loudness, peak, Shorts over 60 s, shots missing or out of date).
Read `youtube.txt` (title under 60 characters, chapters in order) and `shorts/shorts.txt`.

## 6. Hand over

Send the user `episode.mp4`, `thumbnail.jpg`, `youtube.txt` and `shorts/` (with `shorts.txt`), and list in plain
words what you checked, what you fixed, and what is still wrong. Don't call it done if review printed `FIX`.
