# Guide for AI coding agents

This repo makes faceless "I Simulated 100 Days of X" videos. The parts: an agent simulation (`sim/`), a shot director, a Blender renderer (`render/`), Kokoro TTS narration and ffmpeg assembly. All tools are free and open source. [README.md](README.md) has the full commands, and [IDEAS.md](IDEAS.md) has the new-concept ideas with the files each one touches. Read both before doing anything else. A person new to the project starts with [HANDOVER.md](HANDOVER.md). [RULES.md](RULES.md) lists every simulation rule, and [RESEARCH.md](RESEARCH.md) explains why each rule is what it is. Keep RULES.md in step with any change to the rules.

## Setup (once)

1. You need Python 3.11, Blender 5.x and ffmpeg/ffprobe on PATH. If any is missing, tell the user what to install. Don't install system software without asking.
2. Run `python setup_env.py` from this folder. It creates `venv/`, installs `requirements.txt` and downloads ~350 MB of TTS models into `models/`. It's safe to re-run, and it ends with `setup done.` or with a `MISSING:` line naming what's absent.
3. Use `venv` Python for everything (`venv\Scripts\python.exe` on Windows, `venv/bin/python` elsewhere).
4. Check it worked with `python -I tools/check.py --replay` (~2 min, must end with `all passed`). Once, with Blender: `python -I tools/smoke.py` (15-25 min, a tiny episode end to end, must end with `smoke ok`).

## Pipeline (run from this folder, in order)

```
python sim/engine.py --days 100 --out runs/ep1          # hours for 100 days; test with --days 2 first
python sim/engine.py --save --out runs/ep1                # pause a running sim; --resume --days 100 --out runs/ep1 continues it
python sim/cast.py --run runs/ep1                        # optional, then re-run engine with --cast runs/ep1/cast.json
python sim/director.py --run runs/ep1                    # -> runs/ep1/episode/shots.json
python make_episode.py --run runs/ep1                    # -> runs/ep1/episode/episode.mp4 (resumable)
python tools/review.py runs/ep1/episode                   # contact sheets + loudness; fix every FIX line
```

Two project skills walk through this: `.claude/skills/sim-episode` (make, review and fix an episode) and `.claude/skills/sim-concept` (build a new concept).

## Rules

- **Keep `--seed 7`.** `make_episode.py` calls `replay.py` without a seed, and replays must reproduce the run exactly.
- **Test every change.** `python -I tools/check.py` runs the fast suites (seconds); `--replay` adds the replay test, `--all` everything (~20 min). Every bug you fix gets an assert that would have caught it.
- **After any change in `sim/`**, run `python -I sim/test_replay.py`. If a finished run exists, also run `python -I sim/test_replay.py runs/<run>`. After touching `--resume`, `--save` or the logs, run `python -I sim/test_replay.py --resume`. After touching `sim/supplies.py`, run `--supplies`. After touching `sim/director.py`, run `python -I sim/test_director.py`. After changing a rule (broadcasts, the base, quarantine, supplies, the county, workplaces), run `python -I sim/test_rules.py` (about a minute). After touching `render/audio.py`, `render/campath.py` or the camera in `render/render3.py`, run `python -I render/test_render.py`.
- **A run only replays under the code that made it.** `scenario.json` records a fingerprint of the simulation code (`engine`, `town`, `population`, `traffic`, `sound`, `county`, `supplies` in `sim/`; not the director, cast or replay), and `replay.py`/`--resume` refuse a mismatch. Changing simulation code while a long run is in progress means that run can't be rendered; finish or restart it first. Comments and formatting don't count. A failing replay breaks every shot.
- **One heavy job at a time.** The simulation and a Blender render each use several GB of RAM. On a 16 GB machine, never run two at once (or run `tools/ram_guard.sh`, which pauses the simulation when memory runs low).
- **Start long jobs with `tools/detach.py`** (`python tools/detach.py LOG CMD...`), then check their log instead of waiting. A job started any other way dies when the terminal or agent session closes. Both the simulation (`--resume`) and `make_episode.py` continue where they stopped.
- **Don't delete `runs/` or `renders/`** without asking. They are the user's work, and a 100-day run takes hours to redo.
- `venv/`, `models/`, `runs/`, `renders/`, `render/sfx/` and `sim/*.npy` are generated, so never commit them (see `.gitignore`).
- Set the Blender path with `--blender PATH` or the `BLENDER` env var if `blender` isn't on PATH.
- `render/render3.py`, the line-ups and the scene modules they import (`assets`, `anim`, `buildings`, `rural`, `streets`, `vehicles`, `people`, `animals`) run inside Blender's own Python, so `bpy` is only importable there. `compose.py`, `audio.py`, `campath.py`, `mapview.py`, `test_render.py` and everything in `tools/` (except `ram_guard.sh`, bash) are plain Python (use the venv).

## Making a new concept

Start with the cheapest layer that works:
1. Scenario JSON (`--scenario`) overriding `SCENARIO` in `sim/engine.py`.
2. Rewrite the narration: `BEATS` and the title card in `sim/director.py`, and the `STATE` labels in `render/compose.py`.
3. Map changes in `sim/town.py`. New building kinds also need builders in `render/buildings.py`/`render/assets.py`.
4. New states, actions or behaviour in `sim/engine.py` (`ACTIONS`, `Sim.decide()`), `sim/population.py` and `sim/sound.py`.

Before rendering a full episode, test a short run (`--days 2`) and render one shot with `make_episode.py --run runs/X --only 1`.
