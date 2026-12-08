"""Replays must reproduce the canonical run exactly -- every shot depends on it.
python -I test_replay.py              quiet hour: hour 1 of a fresh run (about 2 minutes)
python -I test_replay.py ../runs/v21  busy hour: replay 20 minutes from the middle of a finished run and
                                      compare its stats rows (traffic, doors, fighting, county) to the run's own
"""
import os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402

H = engine.TICKS_PER_MIN * 60


def quiet_hour():
    out = tempfile.mkdtemp()
    engine.use_scenario(None)
    sim = engine.build(7, out)
    truth = {}
    while sim.t < H + 600:
        if sim.t % H == 0:
            sim.checkpoint()
        if sim.t >= H:
            truth[sim.t] = sim.w.pos.copy()
        sim.step()
    w2 = engine.World(7)
    sim2 = engine.Sim(w2, tempfile.mkdtemp(), None)
    sim2.restore(os.path.join(out, "checkpoints", f"t{H:08d}.pkl"))
    for t in range(H, H + 600):
        assert sim2.t == t
        assert np.array_equal(w2.pos, truth[t]), f"replay diverged at tick {t}"
        sim2.step()
    print("quiet hour: replay matches the canonical run for 600 ticks")


def busy_hour(run):
    rows = {int(l.split(",")[0]): l for l in open(os.path.join(run, "stats.csv")) if l[0].isdigit()}
    cps = sorted(os.listdir(os.path.join(run, "checkpoints")))
    cp = cps[len(cps) // 2]                                   # the middle of the run, when everything is happening
    t0 = int(cp[1:9])
    engine.use_scenario(os.path.join(run, "scenario.json"))
    out = tempfile.mkdtemp()
    sim = engine.Sim(engine.World(7), out, None)
    sim.restore(os.path.join(run, "checkpoints", cp))
    while sim.t < t0 + 600:
        sim.step()
    sim.stats.flush()
    n = 0
    for l in open(os.path.join(out, "stats.csv")):
        if l[0].isdigit():
            t = int(l.split(",")[0])
            assert rows.get(t) == l, f"replay diverged at tick {t}:\n run    {rows.get(t)}\n replay {l}"
            n += 1
    assert n >= 19, "replay wrote no stats"
    print(f"busy hour ({cp}): {n} stats rows match the run")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        busy_hour(sys.argv[1])
    else:
        quiet_hour()
