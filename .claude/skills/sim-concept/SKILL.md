---
name: sim-concept
description: Build a new simulation concept in sim-studio (an island, a boat, a mall, a new disaster) without breaking existing runs - scenario first, then map, behaviour, renderer and narration, each step tested. Use for "make an island version", "a cruise ship outbreak", "new concept", "change the rules", or any change to sim/ that alters what the simulation does.
---

# sim-concept

Read `AGENTS.md`, `README.md` ("Make a new concept"), `IDEAS.md` (the concept's entry, if any) and `RULES.md` first.

## Before you change anything

- Work on a branch, never on `main`; the user (or the repo owner) merges a pull request after its GitHub check passes.
- Ask which runs are still being rendered. Changing `engine`, `town`, `population`, `traffic`, `sound`, `county` or
  `supplies` changes the code fingerprint: those runs stop replaying. Wait for them, or work in a separate clone.
- Plan the cheapest layer that works, and stop at the first one that gives the concept:
  1. scenario JSON (`--scenario`, keys from `SCENARIO` in `sim/engine.py`): no code, no fingerprint change;
  2. words: `BEATS` and the title card (`sim/director.py`), `STATE` labels (`render/compose.py`);
  3. map: `sim/town.py`, plus builders for new building kinds in `render/buildings.py` / `render/assets.py`;
  4. behaviour: `ACTIONS` and `Sim.decide()` in `sim/engine.py`, `sim/population.py`, `sim/sound.py`;
  5. looks: `render/people.py`, `render/vehicles.py`, `render/anim.py`, `render/animals.py`.

## Each step

1. Make the change. A new rule also goes into `RULES.md` (and why, in `RESEARCH.md`).
2. Tests: `python -I tools/check.py` always; `--replay` after any change in `sim/`; `python -I sim/test_rules.py`
   after a rule change. A new rule gets its own assert in `sim/test_rules.py`.
3. Try it small: `sim/engine.py --days 2 --out runs/<concept>_test` (detached if it takes minutes), then
   `sim/director.py --run runs/<concept>_test` and read the narration, then one shot:
   `make_episode.py --run runs/<concept>_test --only N --res 640 360 --samples 4`. Look at the frames.
4. Watch it live if the map or movement changed: `--live`, serve the folder (`python -m http.server 8765 --bind
   127.0.0.1`) and open `map.html?run=runs/<concept>_test`.

## Done means

`tools/check.py --all` passes, a `--days 2` run renders one good shot, the docs (`README.md`, `RULES.md`,
`IDEAS.md`) describe the concept, and the pull request says what changed and which old runs no longer replay.
Then the `sim-episode` skill makes the full video.
