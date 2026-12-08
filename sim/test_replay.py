"""Replays must reproduce the canonical run exactly -- every shot depends on it.
python -I test_replay.py              quiet hour: hour 1 of a fresh run (about 2 minutes)
python -I test_replay.py ../runs/v21  busy hour: replay 20 minutes from the middle of a finished run and
                                      compare its stats rows (traffic, doors, fighting, county) to the run's own
python -I test_replay.py --resume     a run killed after its last save and resumed must write the same logs as
                                      one that never stopped (about 8 minutes)
python -I test_replay.py --supplies   the outages, spoiling and rationing happen when they should, with the power
                                      and taps failing in hour 1-3 (about 6 minutes)
"""
import json, os, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402

H = engine.TICKS_PER_MIN * 60


def in_walls(w):
    """Bodies standing in a wall cell (walls must stop everyone: a step that lands in one has crossed it)."""
    c = w.cell(w.pos[w.state <= engine.ZOMBIE])
    return int(w.walls[c[:, 0], c[:, 1]].sum())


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
        assert in_walls(w2) == 0, f"{in_walls(w2)} bodies inside walls at tick {t}"
        sim2.step()
    print("quiet hour: replay matches the canonical run for 600 ticks")


def busy_hour(run):
    rows = {int(l.split(",")[0]): l for l in open(os.path.join(run, "stats.csv")) if l[0].isdigit()}
    cps = sorted(os.listdir(os.path.join(run, "checkpoints")))
    cp = cps[len(cps) // 2]                                   # the middle of the run, when everything is happening
    t0 = int(cp[1:9])
    engine.check_code(run)
    engine.use_scenario(os.path.join(run, "scenario.json"))
    out = tempfile.mkdtemp()
    sim = engine.Sim(engine.World(7), out, None)
    sim.restore(os.path.join(run, "checkpoints", cp))
    while sim.t < t0 + 600:
        sim.step()
        assert in_walls(sim.w) == 0, f"{in_walls(sim.w)} bodies inside walls at tick {sim.t}"
    sim.stats.flush()
    n = 0
    for l in open(os.path.join(out, "stats.csv")):
        if l[0].isdigit():
            t = int(l.split(",")[0])
            assert rows.get(t) == l, f"replay diverged at tick {t}:\n run    {rows.get(t)}\n replay {l}"
            n += 1
    assert n >= 19, "replay wrote no stats"
    print(f"busy hour ({cp}): {n} stats rows match the run")


def resume():
    eng = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine.py")
    run = lambda out, days, *x: subprocess.run([sys.executable, "-I", eng, "--days", str(days), "--out", out, *x], check=True, capture_output=True)
    a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
    run(a, 0.06)
    run(b, 0.05)                                              # saves at 01:00 (tick 1800) and at its end (tick 2160)
    os.remove(os.path.join(b, "checkpoints", "t00002160.pkl"))   # as if killed: logs run past the last save
    run(b, 0.06, "--resume")
    for f in ("stats.csv", "events.jsonl", "sounds.jsonl"):
        assert open(os.path.join(a, f), "rb").read() == open(os.path.join(b, f), "rb").read(), f"{f} differs after resume"
    print("resume: a killed and resumed run writes the same logs as an unbroken one")


def supplies():
    out = tempfile.mkdtemp()
    sc = os.path.join(out, "early.json")
    json.dump({"supplies": {"power_out_hours": [1, 2], "taps_dry_hours": [2, 3], "ration_from_hour": 0, "drink_l": 30,
                            "heater_l": {"house": 0, "farmhouse": 0, "apartment": 0}}}, open(sc, "w"))
    eng = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine.py")
    subprocess.run([sys.executable, "-I", eng, "--days", "0.3", "--out", out, "--scenario", sc], check=True, capture_output=True)
    kinds = {json.loads(l)["kind"] for l in open(os.path.join(out, "events.jsonl"))}
    missing = {"power_out", "taps_dry", "food_spoiled", "rationing"} - kinds
    assert not missing, f"never happened: {missing}"
    last = open(os.path.join(out, "stats.csv")).read().strip().splitlines()[-1].split(",")
    assert last[-2:] == ["0", "0"], f"power and taps should be off at the end, stats say {last[-2:]}"
    print("supplies: power out, taps dry, food spoiled and rationing all happen on time")


if __name__ == "__main__":
    if sys.argv[1:] == ["--resume"]:
        resume()
    elif sys.argv[1:] == ["--supplies"]:
        supplies()
    elif len(sys.argv) > 1:
        busy_hour(sys.argv[1])
    else:
        quiet_hour()
