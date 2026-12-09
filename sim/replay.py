"""Re-run a window of a finished simulation from its nearest hourly checkpoint and record every
2 s tick (positions, states, actions). Deterministic: the replay is the same run, just recorded.

python replay.py --run ../runs/v3 --day 1 --time 00:10 --minutes 6 --out ../runs/v3/shots/er
Writes <out>/window.npz (xy, st, act, t0) used by the renderer.
"""
import argparse, glob, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", required=True)
ap.add_argument("--day", type=int, required=True)
ap.add_argument("--time", default="00:00", help="HH:MM or HH:MM:SS")
ap.add_argument("--minutes", type=float, default=5)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--out", required=True)
a = ap.parse_args()

hh, mm, ss = (list(map(int, a.time.split(":"))) + [0])[:3]
t_start = (a.day - 1) * engine.TICKS_PER_DAY + (hh * 60 + mm) * engine.TICKS_PER_MIN + ss * engine.TICKS_PER_MIN // 60
t_end = t_start + int(a.minutes * engine.TICKS_PER_MIN)
cps = sorted(glob.glob(os.path.join(a.run, "checkpoints", "t*.pkl")))
cp = max((c for c in cps if int(os.path.basename(c)[1:9]) <= t_start), default=None)
if cp is None:
    sys.exit("no checkpoint before that time; run the simulation first")
os.makedirs(a.out, exist_ok=True)
for f in ("events.jsonl", "stats.csv"):
    open(os.path.join(a.out, f), "w").close()
engine.check_code(a.run)
engine.use_scenario(os.path.join(a.run, "scenario.json"))
w = engine.World(a.seed)
sim = engine.Sim(w, a.out, None)
sim.restore(cp)
while sim.t < t_start:
    sim.step()
T = t_end - t_start
xy = np.zeros((T + 1, w.n, 2), np.float32)
st = np.zeros((T + 1, w.n), np.int8)
act = np.zeros((T + 1, w.n), np.int8)
fl = np.zeros((T + 1, w.n), np.int8)
an_xy = np.zeros((T + 1, len(w.an_kind), 2), np.float32)
an_alive = np.zeros((T + 1, len(w.an_kind)), bool)
M = len(w.v_state)
v_sub = np.zeros((T + 1, M, engine.traffic.SUB, 2), np.float32)       # each tick's path, k -> k+1
v_st = np.zeros((T + 1, M), np.int8)
v_head = np.zeros((T + 1, M), np.float32)
v_alarm = np.zeros((T + 1, M), bool)
lit = np.zeros((T + 1, w.nB), bool)                 # lit windows and the grid, so the render's nights match the sim
power = np.zeros(T + 1, bool)
down = np.zeros((T + 1, w.n), bool)                 # mauled: on the ground until they rise
for k in range(T + 1):
    xy[k], st[k], act[k], fl[k] = w.pos, w.state, w.action, w.floor
    an_xy[k], an_alive[k] = w.an_pos, w.an_alive
    v_st[k], v_head[k], v_alarm[k] = w.v_state, w.v_head, w.v_alarm
    lit[k], power[k] = w.lit, sim.t < w.t_power
    down[k] = (w.state == engine.INFECTED) & (w.bite_site == "mauled")
    sim.step()
    v_sub[k] = w.v_sub
np.savez_compressed(os.path.join(a.out, "window.npz"), xy=xy, st=st, act=act, fl=fl, t0=t_start,
                    dt=engine.DT, an_xy=an_xy, an_alive=an_alive, an_kind=w.an_kind, an_breed=w.an_breed,
                    v_sub=v_sub, v_st=v_st, v_head=v_head, v_alarm=v_alarm, v_kind=w.v_kind, v_color=w.v_color, nerve=w.nerve, fitness=w.fitness, skill=w.skill, age=w.age, lit=lit, power=power, down=down)
print(f"recorded {T + 1} ticks ({a.minutes} min) from checkpoint {os.path.basename(cp)} -> {a.out}")
