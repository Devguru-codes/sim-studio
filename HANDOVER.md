# Handover: start here

This guide takes you from nothing to a working setup, then explains how we work, so you can build a new concept
(an island, a boat) without breaking anything. Follow it in order. Each step says what success looks like.

## What this is

sim-studio makes faceless "I Simulated 100 Days of X" videos with free tools only:

```
sim/engine.py      simulates a town, person by person, and logs every event      -> runs/<name>/
sim/director.py    picks the best moments and writes narration                     -> runs/<name>/episode/shots.json
make_episode.py    replays each moment, renders it in Blender, adds HUD, voice,    -> runs/<name>/episode/episode.mp4
                   sound and music, cuts the episode, thumbnail, Shorts and          + thumbnail.jpg, youtube.txt, shorts/
                   the YouTube text
```

The simulation is deterministic: the same code and seed always give the same run. Every shot depends on that.

## 1. Get the code

The repo is private. Ask the owner to add your GitHub account as a collaborator, then:

```
git clone https://github.com/Devguru-codes/sim-studio.git
cd sim-studio
```

## 2. Install the tools (once)

| Tool | Version | Windows |
|---|---|---|
| Python | 3.11 | `winget install Python.Python.3.11` |
| Blender | 5.3 (any 5.x works; 5.3 matches the owner's renders) | https://www.blender.org/download/ |
| ffmpeg | any recent (8.x used) | `winget install Gyan.FFmpeg` |
| Git | any | `winget install Git.Git` |

Your machine needs 16 GB of RAM (8 GB works if you never run two heavy jobs at once) and about 10 GB of free disk.
It was built on Windows 11. macOS and Linux should work for the Python side, but nothing there has been tested.

## 3. Set up and prove it works

```
python setup_env.py                       # venv, packages, voice models (~350 MB, checksummed). Ends with "setup done."
venv\Scripts\activate                     # macOS/Linux: source venv/bin/activate
python -I tools/check.py --replay         # ends with "all passed" (about 2 minutes)
python -I tools/smoke.py                  # a tiny episode end to end. Ends with "smoke ok" (15-25 minutes)
```

If `setup_env.py` prints a `setx BLENDER ...` line, run it and open a new terminal. If any step fails, see
[Troubleshooting](#troubleshooting). Then open `runs/_smoke/episode/review/` and `runs/_smoke/episode/episode.mp4`:
that is what the pipeline makes, at a tiny size.

## 4. How we work

These rules exist because breaking them cost us hours. Please keep them.

1. **Work on a branch, open a pull request.** Never push to `main`. GitHub runs the tests on every pull request
   (`.github/workflows/tests.yml`); a red check means do not merge.
2. **Test as you go.** After every change: `python -I tools/check.py`. After any change in `sim/`:
   `python -I tools/check.py --replay`. Before a long run: `--all`. Fix a bug, add a test that would have caught it.
3. **A run only replays under the code that made it.** `scenario.json` in each run records a fingerprint of the
   simulation code (`engine`, `town`, `population`, `traffic`, `sound`, `county`, `supplies`). Change one of those
   files and every older run stops replaying, so it can't be rendered. Finish rendering a run before you change
   simulation code, or render it from the commit that made it. Comments and formatting don't count.
4. **Keep seed 7.** Replays assume it.
5. **One heavy job at a time.** A simulation and a Blender render each take several GB of RAM. If you must run both,
   run the RAM guard too (`bash tools/ram_guard.sh runs/<name>`): it pauses the simulation when memory runs low.
6. **Start long jobs detached**, or they die when your terminal or Claude session closes:
   `python tools/detach.py runs/ep1/render.log venv/Scripts/python -I make_episode.py --run runs/ep1`.
   Both the simulation and the render resume where they stopped, so a killed job loses minutes, not hours.
7. **Never commit generated files:** `runs/`, `renders/`, `venv/`, `models/`, `sim/*.npy`, `render/sfx/`.
   `.gitignore` covers them.
8. **Review before anyone sees it:** `python -I tools/review.py runs/<name>/episode`, then look at every sheet.

## 5. Make an episode

The full walk-through, with every option, is in [README.md](README.md). In short:

```
python tools/detach.py runs/ep1/engine.log venv/Scripts/python -I sim/engine.py --days 100 --out runs/ep1   # hours
python -I sim/director.py --run runs/ep1 [--days 10]          # shot list; read its narration before rendering
python -I make_episode.py --run runs/ep1 --only 1 --res 640 360 --samples 4   # one cheap test shot first
python tools/detach.py runs/ep1/render.log venv/Scripts/python -I make_episode.py --run runs/ep1             # ~15 min a shot
python -I tools/review.py runs/ep1/episode
```

If you use Claude Code, the project has two skills that walk through this: `sim-episode` (make, review and fix an
episode) and `sim-concept` (build a new concept). Claude also reads `AGENTS.md` for the rules above.

## 6. Your first concept: an island or a boat

[IDEAS.md](IDEAS.md) has both: #8 (cruise ship, plane or train with one infected passenger) and #11 (an island).
The README's "Make a new concept" section lists the files, cheapest first. A plan for a zombie island:

1. **Scenario only** (`--scenario island.json`): fewer people, no county, slower help. Try this first: it needs no
   code, and it may be enough for a first version.
2. **The map** (`sim/town.py`): water on every side, a harbour, the buildings you want. The renderer reads the same
   `plan.json`; new building kinds need a builder in `render/buildings.py` or `render/assets.py`.
3. **Boats** as the way out: a new action in `sim/engine.py` (`ACTIONS`, `Sim.decide()`), modelled on `evacuate`
   (people heading east for the river), with a hull in `render/vehicles.py`. `RULES.md` must describe the new rule.
4. **Words:** `BEATS` and the title card in `sim/director.py`, `STATE` labels in `render/compose.py`.
5. Test each step with `--days 2` and one rendered shot before anything long.

Steps 2 and 3 change the simulation fingerprint, so do them on your branch and in your own run folders.

## Troubleshooting

| What you see | Why | Fix |
|---|---|---|
| `replay` or `--resume` refuses: code fingerprint mismatch | simulation code changed since the run was made | check out the commit that made the run (`git log`), or make a new run |
| a render or run stopped overnight | its terminal or session closed | start it with `tools/detach.py`; re-run the same command to resume |
| `blender` not found | not on PATH | `setx BLENDER "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"`, new terminal |
| the PC freezes, fans roar | two heavy jobs at once | stop one: `python -I sim/engine.py --save --out runs/X` pauses a run safely |
| `--only 3` rendered a different shot than expected | shots count from 0 | the first shot is `--only 0` |
| a HUD or sound change doesn't show | finished shots are skipped | bump `POST` in `make_episode.py` (maps: `MAP_POST`): every shot is recomposed from its frames |
| one shot must be re-rendered from scratch | its frames still match its spec | delete `runs/X/episode/sNN/` and re-run `make_episode.py` |
| the GitHub check is red | a test failed | run `python -I tools/check.py --replay` locally; it prints the failing test's output |
| text looks plain on macOS/Linux | the HUD font (Bahnschrift) is Windows-only | expected; Pillow's built-in font is used |

## Words we use

- **tick**: 2 simulated seconds. 43,200 ticks make a day.
- **run**: one simulation, in `runs/<name>/`, with its checkpoints, so any minute can be replayed exactly.
- **beat**: one moment the director picked (a bite, a broadcast, someone's choice), with a caption and narration.
- **shot**: one beat rendered: `runs/<name>/episode/sNN/`, frames, HUD, sound and `final.mp4`.
- **fingerprint**: the hash of the simulation code stored in every run; replays need the same one.
- **POST / MAP_POST**: version tags in `make_episode.py`; bump one to recompose shots without re-rendering them.
