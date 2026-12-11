<h1 align="center">sim-studio</h1>

<p align="center">
  <b>Simulate a zombie outbreak in a town of 5,093 people, person by person, and turn it into a narrated YouTube episode.</b><br>
  Agent simulation, Blender renders, HUD, voice, sound, music, thumbnail and Shorts. Free and open-source tools only.
</p>

<p align="center">
  <img src="docs/media/demo.gif" alt="Demo: the helicopter, patient zero, a broadcast, a crash, the radio map, the gun shop" width="720"><br>
  <sub>Shots from a 10-day episode. <a href="docs/media/demo_opening.mp4">Watch the first 40 seconds with sound</a>.</sub>
</p>

<p align="center">
  <a href="https://github.com/Devguru-codes/sim-studio/actions/workflows/tests.yml"><img src="https://github.com/Devguru-codes/sim-studio/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.11-blue" alt="Python 3.11">
  <img src="https://img.shields.io/badge/blender-5.3-orange" alt="Blender 5.3">
</p>

> **Status:** finished and no longer maintained (December 2026). Everything below still works: a fresh clone sets
> up and passes its tests, and [HANDOVER.md](HANDOVER.md) walks a new person through it.

## What it makes

| | |
|---|---|
| ![Greywater at midnight](docs/media/town_night.jpg) | ![Patient zero in the hospital](docs/media/patient_zero.jpg) |
| **Day 1, midnight.** The whole town is built procedurally in Blender from the simulation's own map. | **Patient zero.** Every person has a name, a job, a family and a nerve score. The HUD tracks the outbreak live. |
| ![A broadcast reaches a crowded block of flats](docs/media/broadcast.jpg) | ![A crash draws the dead](docs/media/crash.jpg) |
| **The broadcast.** Radio messages change what people do. | **Sound matters.** The dead follow noise; only sounds inside the frame are played and drawn. |
| ![The county map with a radio pulse](docs/media/map_broadcast.jpg) | ![The power goes out](docs/media/blackout.jpg) |
| **Day maps** show where everyone is, the named characters and the broadcasts. | **Day 5, 22:00.** The power fails across town; only generators stay lit. |
| ![Vince in his gun shop](docs/media/shop_aisles.jpg) | ![The airlift helicopter](docs/media/helicopter.jpg) |
| **Characters you follow,** with a card for their nerve, fitness and skill. | **Day 7.** One helicopter, twelve seats. |

It also writes the YouTube title, description and chapters, a thumbnail, and vertical Shorts that follow one
character each:

<p align="center">
  <img src="docs/media/thumbnail.jpg" alt="Thumbnail: TOLD NO ONE" width="420">
  <img src="docs/media/shorts_vince.jpg" alt="A Short following Vince from day 1 to day 9" width="420">
</p>

## How it works

```mermaid
flowchart LR
  A[sim/engine.py<br>5,093 agents + 40,000-person county] -->|events, hourly checkpoints| B[sim/director.py<br>best moments + narration]
  B -->|shots.json| C[sim/replay.py<br>exact 2-second positions]
  C --> D[render/render3.py<br>Blender scene + camera]
  D --> E[render/compose.py<br>HUD, labels, sound rings]
  E --> F[make_episode.py<br>voice, sound, music, cut]
  F --> G[episode.mp4, thumbnail,<br>Shorts, youtube.txt]
```

- **Simulation** (`sim/`): an agent simulation of the town of Greywater. About 5,100 people, each with a personality, a job, a family, a car and pets, plus a cheaper 40,000-person county model around the town. Uses numpy and scipy. A given seed always gives the same run. It saves an hourly checkpoint, so any minute of the run can be replayed exactly.
- **Director** (`sim/director.py`): reads the run's event log and writes a shot list, with a caption and a narration line for each beat.
- **Renderer** (`render/`): Blender 5.x (Eevee) builds the town procedurally and animates the replayed window. Pillow draws the HUD, Kokoro TTS reads the narration, sound effects are synthesized, and ffmpeg cuts the episode together.

## Quick start

```
python setup_env.py                         # venv, packages, voice models (checksummed)
venv\Scripts\activate                       # macOS/Linux: source venv/bin/activate
python -I tools/check.py --replay           # "all passed"
python -I tools/smoke.py                    # a tiny episode end to end: "smoke ok"
```

New to the project? Read [HANDOVER.md](HANDOVER.md) first. AI coding agents read [AGENTS.md](AGENTS.md); Claude Code
also gets two project skills, `sim-episode` and `sim-concept`.

## Requirements

| What | Version | Notes |
|---|---|---|
| Python | 3.11 | numpy 2.4 needs 3.11 or newer |
| Blender | 5.x (made with 5.3) | https://www.blender.org/download/ |
| ffmpeg + ffprobe | any recent | must be on PATH (Windows: `winget install Gyan.FFmpeg`) |
| Disk | ~2 GB to install | venv ~0.3 GB, TTS models ~0.35 GB, navigation caches ~0.25 GB. Each run takes 10–70 MB, and rendered frames take a few GB per episode |
| RAM | 8 GB minimum, 16 GB recommended | Blender renders and the simulation each want several GB. Don't run two at once on 8 GB |

It was built and tested on Windows 11. The Python side is cross-platform. On macOS/Linux the HUD falls back to Pillow's built-in font when the Windows fonts are missing, and nothing beyond that has been tested there.

## Setup (once)

New here? [HANDOVER.md](HANDOVER.md) takes you from a fresh machine to a working setup, step by step.

```
python setup_env.py
```

The script creates `venv/`, installs `requirements.txt` and downloads `kokoro-v1.0.onnx` and `voices-v1.0.bin` (~350 MB, from the [kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)) into `models/` if they aren't there yet. It also checks that ffmpeg and Blender can be found. `make_episode.py` looks for Blender in this order: `--blender PATH`, then the `BLENDER` environment variable, then `blender` on PATH, then `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe`.

Activate the venv before running anything (`venv\Scripts\activate` on Windows, `source venv/bin/activate` elsewhere). Run all commands from the `sim-studio` folder.

## Make an episode

```
# 1. Simulate (writes plan.json, stats.csv, events.jsonl, people*.json, outcomes.json, checkpoints/)
python sim/engine.py --days 100 --out runs/ep1                 # [--seed 7] [--scenario my_scenario.json]
#    Pause and continue whenever you like (the run is identical to an unbroken one):
python sim/engine.py --save --out runs/ep1                      # from another terminal: the run saves and stops within a sim minute
python sim/engine.py --resume --days 100 --out runs/ep1         # continues from the last save; a raised --days extends a finished run
#    If the run was killed instead (closed window, crash, reboot), --resume still works: it loses at most one sim hour.
#    Watch it live: add --live to the run (or --resume --live), serve this folder, then open
#    http://localhost:8765/live3d.html?run=runs/ep1 (3D, floor by floor), map.html (top-down) or dashboard.html (charts)
python -m http.server 8765 --bind 127.0.0.1
#    (Windows, optional) RAM/CPU/disk charts on the dashboard: powershell -ExecutionPolicy Bypass -File tools\track_resources.ps1 -Run runs\ep1

# 2. (optional) Pick the 8 people with the best stories, then re-run the same seed so they get full decision logs
python sim/cast.py --run runs/ep1                               # -> runs/ep1/cast.json   [--n 8]
python sim/engine.py --days 100 --out runs/ep1 --cast runs/ep1/cast.json

# 3. Shot list with captions and narration
python sim/director.py --run runs/ep1                           # -> runs/ep1/episode/shots.json   [--minutes 9]
#   [--days 10] tells only days 1-10 of a longer run; [--name pilot] writes runs/ep1/pilot/ instead

# 4. Render, voice, mix and cut (resumable: finished shots are skipped)
python make_episode.py --run runs/ep1                           # -> runs/ep1/episode/episode.mp4, youtube.txt,
#   thumbnail.jpg, shorts/ (vertical, one per character: their beats cut together, up to 58 s)
#   [--name pilot] [--shorts 3] [--res 1280 720] [--fps 24] [--samples 16] [--only 0 3] [--blender PATH]
#   Resumable: finished shots are skipped and an interrupted shot continues from its last frame. Day maps are drawn
#   by render/mapview.py (Pillow, seconds); every other shot is a Blender render (~15 min each).
#   --only counts from 0. A shot's frames are redone only when what they show changes (FRAME_KEYS in make_episode.py);
#   a new caption, card or panel only redoes the HUD. After changing the HUD (compose.py) or the sound mix (audio.py), bump POST in
#   make_episode.py: every shot is recomposed and remixed from the frames it already has (minutes, not hours).
#   After changing the map board (mapview.py: colours, labels, legend), bump MAP_POST: only the map shots are redrawn.
#   Sounds: only ones made inside the frame, one of each kind, softly, drawn where they happened (rings and a label).
```

The first run of a new town computes navigation caches (`sim/navcache_*.npy`, `sim/roadcache_*.npy`) and takes longer. A 100-day run can take hours.

**Keep the default seed (7).** `make_episode.py` calls `replay.py` without `--seed`, and `replay.py` defaults to 7. A run made with another seed won't replay correctly.

### Tools

```
# Replay any window of a finished run with every 2-second position (what the renderer uses)
python sim/replay.py --run runs/ep1 --day 3 --time 14:00 --minutes 5 --out runs/ep1/shots/test

# Check that replays reproduce the run exactly (do this after any change to sim/)
python -I sim/test_replay.py               # quiet hour of a fresh run (~2 min)
python -I sim/test_replay.py runs/ep1      # busy hour from the middle of a finished run
python -I sim/test_replay.py --resume      # a killed and resumed run must match an unbroken one (~8 min)
python -I sim/test_replay.py --supplies    # power cut, dry taps, spoiling and rationing happen on time (~6 min)
python -I sim/test_director.py             # narration: no placeholder names, no "29.0 hours", no line twice (<1 s)
python -I render/test_render.py            # sounds, camera, furniture clearing, Shorts stories (seconds)
python -I tools/check.py [--replay|--all]  # all of the above in one go; exit code 0 only if everything passed

# A tiny episode end to end (3.6 sim-hours, 3 small shots): does this machine/change work? (15-25 min)
python -I tools/smoke.py
# Review a finished episode: contact sheets, loudness and length of the episode and each Short, stale shots
python -I tools/review.py runs/ep1/episode
# Start a long job so it survives the terminal or agent session closing
python tools/detach.py runs/ep1/render.log venv/Scripts/python -I make_episode.py --run runs/ep1

# Render a single shot by hand (see the docstring in render/render3.py for all flags)
blender -b -P render/render3.py -- --run runs/ep1 --window runs/ep1/shots/test --out renders/test --center 300 120 --size 40
```

## Make a new concept

[IDEAS.md](IDEAS.md) lists concepts with evidence from YouTube and a difficulty rating for each. The files you edit, from cheapest to most work:

1. **Scenario knobs only (no code):** copy the keys you want from `SCENARIO` in `sim/engine.py` into a JSON file and pass `--scenario my.json`. Covers zombie speed, sight, turn times, door strength, food, population, broadcast timing and so on. The run saves its merged copy as `runs/X/scenario.json`, and replays use it.
2. **Story and narration:** `BEATS` in `sim/director.py` (caption and narration template for each event kind) and the title card in `main()` ("I simulated {days} days of a zombie outbreak", "Greywater, population…"). Every new concept needs these rewritten, because the current text names Greywater and zombies. The HUD state labels (`STATE` in `render/compose.py`: ALIVE / BITTEN / TURNED / DEAD) also need new words.
3. **The map:** `sim/town.py` (building kinds, roads, river, farms). The renderer reads the same `plan.json`, so new building kinds also need a builder in `render/buildings.py` / `render/assets.py`.
4. **Behaviour:** states (`HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT`) and `ACTIONS` in `sim/engine.py`, the utility scoring in `Sim.decide()`, and the people, jobs and pets in `sim/population.py`. Sounds go in `sim/sound.py` (and a matching synth in `render/audio.py`). Cars are in `sim/traffic.py` and the county model in `sim/county.py`.
5. **Looks:** `render/people.py` (figures and outfits), `render/anim.py` (doors, glass, falls, muzzle flashes), `render/vehicles.py`, `render/animals.py`, and the HUD labels in `render/compose.py`.

After changing anything in `sim/`, run `sim/test_replay.py`. Every shot depends on replays matching the run.

## What not to share

All of these are regenerated or downloaded, so don't put them in a zip or repo (see `.gitignore`):

- `venv/` is created by `setup_env.py`
- `models/` is downloaded by `setup_env.py`
- `runs/` and `renders/` are your simulation output and frames
- `sim/*.npy` are navigation caches, rebuilt on first run
- `render/sfx/` holds sound effects, synthesized again on first render
- `__pycache__/`
