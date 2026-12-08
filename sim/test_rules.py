"""Fast checks of the rules that carry the story (about a minute): broadcasts, the base as a rescue
point, the airlift, quarantine, carrying supplies home, county numbers, nobody working in a bunker.
python -I test_rules.py
"""
import os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine, town  # noqa: E402
from engine import HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT, TPH  # noqa: E402

engine.use_scenario(None)


def fresh():
    out = tempfile.mkdtemp()
    for f in ("events.jsonl", "stats.csv"):
        open(os.path.join(out, f), "w").close()
    w = engine.World(7)
    return w, engine.Sim(w, out, None)


def at(sim, hour):
    w = sim.w
    sim.t = int(hour * TPH)
    sim._bld = w.where(np.arange(w.n))
    hi = np.flatnonzero(w.state == HUMAN)
    sim.broadcasts(hi, sim._bld[hi])


def events(sim):
    import json
    sim.events.flush()
    return [json.loads(l) for l in open(os.path.join(sim.out, "events.jsonl"))]


w, sim = fresh()
# Every room people settle in has a way in: an open cell of its own building, right at the room.
for k, ((rx, ry, rw, rh), (dx, dy)) in enumerate(zip(w.spot_rect, w.spot_door)):
    cx, cy = int(dx), int(dy)
    assert not w.walls[cx, cy] and w.inside[cx, cy] >= 0, f"room {k}: its door is in a wall or outside"
    gap = max(rx - 0.6 - dx, dx - (rx + rw + 0.6), ry - 0.6 - dy, dy - (ry + rh + 0.6), 0)
    assert gap <= 1.5, f"room {k}: its door is {gap:.1f} m from the room"
live = ~w.reserve
jobs = [w.kind[b] for b in w.work[live & (w.work >= 0) & (w.prof != "soldier")]]
assert not set(jobs) & {"bunker", "coop", *engine.MILITARY}, "civilians work in a bunker, a hen house or on the base"

# Broadcasts: who hears them and what they learn; the base message only while the Guard holds.
w.aware[:] = 1
for h in (32, 60, 80):                      # day 2 08:00, day 3 12:00, day 4 08:00
    at(sim, h)
assert w.understands[w.state == HUMAN].mean() > 0.5, "'destroy the brain' taught nobody"
assert 0.2 < w.knows_base[w.state == HUMAN].mean() < 0.6, "about half of listeners should trust the base message"
i = np.flatnonzero(w.knows_base & (w.home != sim.hq))[:50]
sim.t = int((4 * 24 + 10) * TPH)
assert (sim.best_shelter(i) == sim.hq).mean() > 0.5, "the base never wins as a shelter"
sim.t = int((4 * 24 + 22) * TPH)
assert (sim.best_shelter(i) == sim.hq).mean() < 0.1, "people set out for the base in the dark"
w.target[i] = sim.hq
assert (sim.best_shelter(i) == sim.hq).all(), "people already on the way turn back at dusk"

# Arrival and the airlift: children first, a fixed number of seats.
bx, by, bw, bh = town.BASE
civ = np.flatnonzero(w.knows_base & (w.prof != "soldier") & (w.state == HUMAN))[:20]
w.pos[civ] = (bx + bw / 2, by + bh / 2)
at(sim, 6 * 24 + 12)
assert (w.home[civ] == sim.hq).all(), "arrivals not taken in"
gone = civ[w.state[civ] == ABSENT]
assert len(gone) == engine.SC["airlift"][2], f"airlift took {len(gone)}"
assert w.years[gone].min() <= w.years[civ[w.state[civ] == HUMAN]].min(), "the airlift left a child behind for an adult"

# Quarantine: a held bite turning on the base is put down while a soldier is there.
j = civ[w.state[civ] == HUMAN][0]
w.state[j], w.turn_at[j], w.restrained[j] = INFECTED, 0, True
sim.step()
assert w.state[j] == DEAD, "a quarantined bite on the base turned loose"

# Carrying: goods reach the house with the carrier, never before; carriers drink from their jugs.
w, sim = fresh()
i = int(np.flatnonzero((w.state == HUMAN) & ~w.reserve)[0]); h = int(w.home[i])
f0 = float(w.food[h]); w.carry_food[i] = 5; w.carry_water[i] = 20
w.pos[i] = (5, 5); sim._bld = w.where(np.arange(w.n)); sim.deliver(np.array([i]))
assert w.food[h] == f0, "food arrived home before the carrier"
w.pos[i] = w.anchor[h]; sim._bld = w.where(np.arange(w.n)); sim.deliver(np.array([i]))
assert abs(w.food[h] - f0 - 5) < 1e-4 and w.carry_food[i] == 0, "food not delivered at home"
w.carry_water[i] = 20; w.pos[i] = (5, 5); w.thirst[i] = 1.0; sim.t = w.t_taps + TPH
sim.supplies_hour(np.array([i]))
assert w.carry_water[i] < 20 and w.thirst[i] < 1.0, "a thirsty carrier didn't drink what they carry"

# County: when the refugee reserve is used up, the dead headed for Greywater stay in the numbers.
w.reserve[:] = False
sim.county_init(40000)
for d in sim.county.values():
    d["Z"] = 1000.0
z0 = sum(d["Z"] for d in sim.county.values())
sim.t = 100 * TPH
sim.county_hour(np.flatnonzero(w.state == HUMAN))
z1 = sum(d["Z"] + d["D"] + d.get("carry", 0) for d in sim.county.values())
assert abs(z1 - z0) < 2, f"county dead lost: {z0} -> {z1}"
print("rules: broadcasts, base, airlift, quarantine, carrying, county and workplaces all hold")
