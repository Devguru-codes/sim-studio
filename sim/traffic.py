"""Cars and traffic. Every household car sits where the renderer draws it (driveway, kerb, apartment lot).
People who decide to leave walk to their car, load up whoever is with them and drive for a road out of
town. Cars follow the roads (their own navigation fields), keep their distance, honk when stuck, hit
the dead (and, in a panic, the living), get swarmed when they stop, and are abandoned in jams. Through
traffic runs on the highway until the county knows. Refugees from the county arrive by car.
Mixed into engine.Sim; make_vehicles() runs inside World so checkpoints carry everything.
"""
import hashlib, json, math, os
import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

SC = None
A = nav_fields = FieldView = None          # set by engine (avoids a circular import)
HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT = 0, 1, 2, 3, 4
PARKED, DRIVING, ABANDONED, CRASHED, GONE = 0, 1, 2, 3, 4
KINDS = ["sedan", "suv", "pickup", "minivan", "hatch", "wagon", "coupe", "van", "semi", "taxi"]
HOME_KINDS = [0, 1, 2, 3, 4, 5, 6]
SUB = 8                         # positions recorded inside each 2 s tick, so the render can follow corners
DT = 2.0
NB8 = np.array([(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)])
ROAD_SPEED = {"highway": 22.0, "county": 15.0, "boulevard": 11.0, "main": 9.0, "street": 8.0, "alley": 5.0, "dirt": 6.0}


def exits_of(plan):
    """Where the roads leave the map; the names match county.DISTRICTS entries."""
    W, hy = plan["w"], plan.get("highway_y", 386)
    return {"west_hwy": (2, hy), "east_hwy": (W - 2, hy), "north_w": (2, 470), "north_e": (W - 2, 470),
            "east_main": (W - 2, plan["main_y"]), "east_82": (W - 2, 82)}


def make_vehicles(w):
    """Road grid + road navigation fields + every car in town. Uses its own RNG: adding cars does not
    change any other random draw in the run."""
    plan = w.plan
    W, H = w.Wd, w.Hd
    road = np.zeros((W, H), bool)
    vmax = np.full((W, H), 3.0, np.float32)                       # driveways, lots: walking pace
    for r in plan["roads"]:
        road[r["x"]:r["x"] + r["w"], r["y"]:r["y"] + r["h"]] = True
        sl = vmax[r["x"]:r["x"] + r["w"], r["y"]:r["y"] + r["h"]]
        np.maximum(sl, ROAD_SPEED.get(r["kind"], 8.0), out=sl)
    for b in plan["bridges"]:
        road[b["x"]:b["x"] + b["w"], b["y"]:b["y"] + b["h"]] = True
        vmax[b["x"]:b["x"] + b["w"], b["y"]:b["y"] + b["h"]] = 9.0
    for lot in plan["lots"]:
        d = lot.get("driveway")
        if d:
            road[d["x"]:d["x"] + d["w"], d["y"]:d["y"] + d["h"]] = True
    for p in plan["paved"]:
        if p.get("kind") in ("parking", "forecourt"):
            road[p["x"]:p["x"] + p["w"], p["y"]:p["y"] + p["h"]] = True
    road &= ~w.walls
    # Driveways and lots are often cut off from the street by a strip of pavement: join every
    # stranded patch to the network with a short lane, so every parked car has a way out.
    from scipy.ndimage import label
    lab, nl = label(road, structure=np.ones((3, 3)))
    ex0 = exits_of(plan)["west_hwy"]
    cells0 = np.argwhere(road)
    main = lab[tuple(cells0[cKDTree(cells0).query(ex0)[1]])]
    mcells = np.argwhere(lab == main)
    mt = cKDTree(mcells)
    for comp in range(1, nl + 1):
        if comp == main:
            continue
        pts = np.argwhere(lab == comp)
        d, k = mt.query(pts)
        j = int(np.argmin(d))
        if d[j] > 25:
            continue
        a_, b_ = pts[j], mcells[k[j]]
        for t_ in np.linspace(0, 1, int(d[j] * 2) + 2):
            q = np.rint(a_ + (b_ - a_) * t_).astype(int)
            sl = (slice(max(0, q[0] - 1), q[0] + 2), slice(max(0, q[1] - 1), q[1] + 2))
            road[sl] |= ~w.walls[sl]
    w.road, w.road_vmax = road, vmax
    # Targets: the exits, then the middle of Main Street (where refugee cars head).
    cells = np.argwhere(road)
    tree = cKDTree(cells)
    ex = exits_of(plan)
    w.exit_names = list(ex)
    pts = list(ex.values()) + [(int(W * 0.3), plan["main_y"])]
    snap = [tuple(int(v) for v in cells[tree.query(p)[1]]) for p in pts]
    w.T_TOWN = len(snap) - 1
    # Keep to the middle of the road: cells near the kerb cost more, so routes don't hug corners.
    edge = distance_transform_edt(road)
    cost = 1.0 + 3.0 * np.clip(3.0 - edge, 0, 3) / 3
    key = hashlib.md5((json.dumps(plan, sort_keys=True) + "roads3").encode()).hexdigest()[:10]
    cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"roadcache_{plan['seed']}_{key}.npy")
    if os.path.exists(cache):
        f16 = np.load(cache)
    else:
        import glob
        f16 = nav_fields(~road, np.zeros_like(road), snap, cost=cost)
        for old in glob.glob(os.path.join(os.path.dirname(cache), f"roadcache_{plan['seed']}_*.npy")):
            os.remove(old)
        np.save(cache, f16)
    w.road_field = FieldView(f16)

    # Cars: driveways (one per garage, two for wide ones), kerbside for lots without a garage, apartment lots.
    r = np.random.default_rng(plan["seed"] * 31 + 5)
    pos, head, home, kind = [], [], [], []

    def add(x, y, h, b, k=None):
        xi, yi = int(x), int(y)
        if 0 <= xi < W and 0 <= yi < H and road[xi, yi]:
            pos.append((x, y)); head.append(h); home.append(b)
            kind.append(int(r.choice(HOME_KINDS)) if k is None else k)

    for lot in plan["lots"]:
        b, face = lot["building"], lot["face"]
        g = lot.get("garage")
        if g:
            sy = g["y"] - 3.5 if face == "S" else g["y"] + g["h"] + 3.5
            hd = math.pi / 2 if face == "S" else -math.pi / 2
            if r.random() < 0.85:
                add(g["x"] + g["w"] / 2, sy, hd, b)
            if g["w"] >= 7 and r.random() < 0.5:
                add(g["x"] + g["w"] * 0.75, sy, hd, b)
        elif r.random() < 0.6:
            ky = lot["y"] - 2.8 if face == "S" else lot["y"] + lot["h"] + 2.8
            add(lot["x"] + lot["w"] / 2, ky, 0.0 if face == "S" else math.pi, b)
    apts = [b for b in plan["buildings"] if b["kind"] == "apartment"]
    for p in plan["paved"]:
        if p.get("kind") != "parking":
            continue
        cx, cy = p["x"] + p["w"] / 2, p["y"] + p["h"] / 2
        near = min(apts, key=lambda b: math.hypot(b["x"] + b["w"] / 2 - cx, b["y"] + b["h"] / 2 - cy), default=None)
        owner = near["id"] if near and math.hypot(near["x"] + near["w"] / 2 - cx, near["y"] + near["h"] / 2 - cy) < 90 else -1
        for row_y in (p["y"] + 3.0, p["y"] + p["h"] - 3.0):
            for k in range(int(p["w"] / 2.8)):
                if r.random() < 0.55:
                    add(p["x"] + 2.8 + k * 2.8, row_y, math.pi / 2 if row_y < cy else -math.pi / 2, owner)
    n_own = len(pos)
    pool = SC.get("car_pool", 60)                       # through traffic and refugee cars
    M = n_own + pool
    w.v_pos = np.zeros((M, 2), np.float32); w.v_pos[:n_own] = pos; w.v_pos[n_own:] = (-500, -500)
    w.v_head = np.zeros(M, np.float32); w.v_head[:n_own] = head
    w.v_state = np.full(M, GONE, np.int8); w.v_state[:n_own] = PARKED
    w.v_home = np.full(M, -1, np.int64); w.v_home[:n_own] = home
    w.v_kind = np.zeros(M, np.int8); w.v_kind[:n_own] = kind
    w.v_color = r.integers(0, 12, M).astype(np.int8)
    w.v_speed = np.zeros(M, np.float32)
    w.v_goal = np.full(M, -1, np.int16)
    w.v_stuck = np.zeros(M, np.int32)
    w.v_wait = np.zeros(M, np.int32)
    w.v_damage = np.zeros(M, np.float32)
    w.v_breakin = np.zeros(M, np.float32)        # 1.0 = the dead are through the glass
    w.v_alarm = np.zeros(M, bool)
    w.v_driver = np.full(M, -1, np.int64)
    w.v_pool = np.zeros(M, bool); w.v_pool[n_own:] = True
    w.v_sub = np.repeat(w.v_pos[:, None, :], SUB, 1)
    w.in_car = np.full(w.n, -1, np.int32)
    w.car_goal = np.full(w.n, -1, np.int32)


VEHICLE_FIELDS = ("v_pos", "v_head", "v_state", "v_home", "v_kind", "v_color", "v_speed", "v_goal", "v_stuck", "v_wait",
                  "v_damage", "v_breakin", "v_alarm", "v_driver", "v_pool", "v_sub", "in_car", "car_goal")


class TrafficMixin:
    def traffic(self, hi, zi):
        """One tick of traffic: walk to cars, board, drive, block, hit, honk, get swarmed, abandon, leave."""
        w, t, r = self.w, self.t, self.w.rng
        w.v_sub[:] = w.v_pos[:, None, :]
        self._board(hi)
        drv = np.flatnonzero(w.v_state == DRIVING)
        if len(drv):
            self._drive(drv, hi, zi)
        self._swarm(zi)
        self._through_traffic()
        # People in cars ride with them.
        inc = np.flatnonzero(w.in_car >= 0)
        if len(inc):
            w.pos[inc] = w.v_pos[w.in_car[inc]]
            turned = inc[w.state[inc] == ZOMBIE]
            for v in np.unique(w.in_car[turned]):
                self._empty_car(int(v), ABANDONED, "turned_in_car")

    # ---- getting in
    def _board(self, hi):
        w, t, r = self.w, self.t, self.w.rng
        if t % 5 == 0 and len(hi):
            # People leaving town walk to their household's car if it is close and still there.
            want = hi[(w.action[hi] == A["evacuate"]) & (w.in_car[hi] < 0) & (w.car_goal[hi] < 0) & (self._bld[hi] < 0)
                      & ~w.restrained[hi]]
            if len(want):
                parked = np.flatnonzero(w.v_state == PARKED)
                for i in want:
                    mine = parked[w.v_home[parked] == w.home[i]]
                    if len(mine):
                        d = np.linalg.norm(w.v_pos[mine] - w.pos[i], axis=1)
                        if d.min() < SC["walk_to_car_m"]:
                            w.car_goal[i] = int(mine[np.argmin(d)])
        g = np.flatnonzero(w.car_goal >= 0)
        if len(g):
            gone = (w.v_state[w.car_goal[g]] != PARKED) | (w.state[g] >= ZOMBIE)
            w.car_goal[g[gone]] = -1
            g = g[~gone]
            near = np.linalg.norm(w.v_pos[w.car_goal[g]] - w.pos[g], axis=1) < 2.5
            for i in g[near]:
                v = int(w.car_goal[i])
                w.in_car[i] = v; w.car_goal[i] = -1
                if w.v_driver[v] < 0 and w.years[i] >= 16:
                    w.v_driver[v] = i
                    w.v_wait[v] = SC["wait_for_family_ticks"]
        # A car with a driver leaves once the family is in, or when it can't wait any longer.
        ready = np.flatnonzero((w.v_state == PARKED) & (w.v_driver >= 0))
        for v in ready:
            coming = np.flatnonzero(w.car_goal == v)
            w.v_wait[v] -= 1
            if len(coming) and w.v_wait[v] > 0 and not self._dead_close(w.v_pos[v], 12):
                continue
            w.car_goal[coming] = -1
            w.v_state[v] = DRIVING
            w.v_goal[v] = self._pick_exit(w.v_pos[v])
            riders = np.flatnonzero(w.in_car == v)
            d = int(w.v_driver[v])
            self.log("drove_off", d, passengers=int(len(riders) - 1), heading=w.exit_names[w.v_goal[v]] if w.v_goal[v] < len(w.exit_names) else "town",
                     vehicle=int(v)) if (d in w.names or any(int(i) in w.names for i in riders)) else None
            self.once("first_car", "first_car_leaves", who=d, note="the first family loads the car and goes")

    def _dead_close(self, p, rad):
        zt = self._trees[3] if hasattr(self, "_trees") else None
        return zt is not None and zt.query_ball_point(p, rad, return_length=True) > 0

    def _pick_exit(self, p):
        """The nearest way out whose district still looks safe; if none, the nearest at all."""
        w = self.w
        cand = []
        for k, name in enumerate(w.exit_names):
            bad = any(d["entry"] == exits_of(w.plan)[name] and (d["fallen"] or d["Z"] > 20) for d in getattr(self, "county", {}).values())
            cand.append((bad, float(w.road_field[k, int(p[0]) * w.Hd + int(p[1])]), k))
        cand.sort()
        return cand[0][2]

    # ---- driving
    def _drive(self, drv, hi, zi):
        w, t, r = self.w, self.t, self.w.rng
        Hd = w.Hd
        hd = np.stack([np.cos(w.v_head[drv]), np.sin(w.v_head[drv])], 1)
        # What is ahead: other cars (stopped ones in any lane, moving ones in my direction), the dead, the living.
        solid = np.flatnonzero((w.v_state == DRIVING) | (w.v_state == ABANDONED) | (w.v_state == CRASHED))
        vt = cKDTree(w.v_pos[solid])
        gap = np.full(len(drv), 60.0)
        for j, (v, nb) in enumerate(zip(drv, vt.query_ball_point(w.v_pos[drv], 30.0))):     # one batched lookup
            u = solid[np.asarray(nb, np.int64)]
            u = u[u != v]
            if not len(u):
                continue
            rel = w.v_pos[u] - w.v_pos[v]
            along = rel @ hd[j]
            lat = np.abs(rel[:, 0] * hd[j][1] - rel[:, 1] * hd[j][0])
            oncoming = (w.v_state[u] == DRIVING) & (np.cos(w.v_head[u] - w.v_head[v]) < -0.3)   # other lane
            ahead = (along > 0) & (lat <= 2.4) & ~oncoming
            if ahead.any():
                gap[j] = min(gap[j], float(along[ahead].min()))
        zt = self._trees[3]
        ht = self._trees[1]
        budget = np.zeros(len(drv))
        for j, v in enumerate(drv):
            c = w.v_pos[v].astype(int)
            lim = float(w.road_vmax[min(c[0], w.Wd - 1), min(c[1], Hd - 1)])
            w.v_speed[v] = min(lim, w.v_speed[v] + 3.0 * DT)
            budget[j] = max(0.0, min(w.v_speed[v] * DT, gap[j] - 6.0))
            # The dead in the road: a few get run down; a crowd stops the car.
            if zt is not None and budget[j] > 0:
                ahead = [zi[k] for k in zt.query_ball_point(w.v_pos[v] + hd[j] * 3.0, 3.2)]
                if len(ahead) >= SC["car_mob"]:
                    budget[j] = 0.0
                    w.v_speed[v] = 0.0
                elif ahead and w.v_speed[v] > 4:
                    for z in ahead:
                        if w.v_speed[v] > 10 and self.believing() and r.random() < 0.15:            # only a hard hit crushes the skull
                            w.state[z] = DEAD; w.died_tick[z] = t
                        else:                                                  # knocked down: it gets up again
                            self.nudge(z, w.pos[z] + np.array([-hd[j][1], hd[j][0]], np.float32) * r.choice([-1.5, 1.5]))
                            w.busy_until[z] = t + int(r.uniform(5, 20) / DT)
                        w.v_damage[v] += 0.6
                    w.v_speed[v] *= 0.5
                    self.emit("crash", *w.v_pos[v], bld=-1, log=False)
                    if w.v_driver[v] in w.names:
                        self.log("ran_down", int(w.v_driver[v]), dead=len(ahead))
            # The living in the road: drivers brake, unless they are past caring.
            if ht is not None and budget[j] > 0:
                ahead = [hi[k] for k in ht.query_ball_point(w.v_pos[v] + hd[j] * 3.0, 2.2) if w.in_car[hi[k]] < 0]
                if ahead:
                    d = int(w.v_driver[v])
                    if d >= 0 and w.fear[d] > 0.9 and r.random() < 0.3:
                        for i in ahead:
                            w.injury[i] = min(1.0, w.injury[i] + 0.7)
                            if w.v_speed[v] > 7 and r.random() < 0.4:
                                self.dies(i)                                         # killed, not put down: the body gets up
                        self.log("hit_pedestrian", d if d >= 0 else None, victims=len(ahead), x=float(w.v_pos[v][0]), y=float(w.v_pos[v][1]))
                    else:
                        budget[j] = 0.0
                        w.v_speed[v] = 0.0
            # A closed bridge stops cars.
            for g, (gx, gy) in zip(w.gate_ids, w.bridge_mid):
                if w.door_hp[g] >= 150 and np.hypot(w.v_pos[v][0] - gx, w.v_pos[v][1] - gy) < 14 + w.v_speed[v] * DT:
                    budget[j] = min(budget[j], max(0.0, np.hypot(w.v_pos[v][0] - gx, w.v_pos[v][1] - gy) - 8))
        # Move along the road field in 1 m steps, recording the path: every car steps at once.
        F = w.road_field.f
        goal = w.v_goal[drv]
        P = w.v_pos[drv].astype(np.float64)
        P0 = P.copy()
        left = budget.astype(np.float64)
        act = left > 1e-3
        hist, app = [], []
        while act.any():
            a = np.flatnonzero(act)
            c = P[a].astype(int)
            nb = c[:, None, :] + NB8[None]
            ok = (nb[..., 0] >= 0) & (nb[..., 0] < w.Wd) & (nb[..., 1] >= 0) & (nb[..., 1] < Hd)
            flat = np.clip(nb[..., 0], 0, w.Wd - 1) * Hd + np.clip(nb[..., 1], 0, Hd - 1)
            fv = np.where(ok, F[goal[a][:, None], flat].astype(np.int64), 1 << 20)       # off-map neighbours never win
            k = fv.argmin(1)
            here = F[goal[a], c[:, 0] * Hd + c[:, 1]].astype(np.int64)
            go = fv[np.arange(len(a)), k] < here
            act[a[~go]] = False
            a, k, nb = a[go], k[go], nb[go]
            tgt = nb[np.arange(len(a)), k] + 0.5
            d = tgt - P[a]
            dist = np.hypot(d[:, 0], d[:, 1])
            tiny = dist < 1e-6                                  # on the cell centre already: snap, no step
            P[a[tiny]] = tgt[tiny]
            a, d, dist = a[~tiny], d[~tiny], dist[~tiny]
            stepl = np.minimum(np.minimum(left[a], dist), 1.0)
            P[a] += d / dist[:, None] * stepl[:, None]
            left[a] -= stepl
            moved_now = np.zeros(len(drv), bool); moved_now[a] = True
            hist.append(P.copy()); app.append(moved_now)
            act &= left > 1e-3
        hist = np.array(hist).reshape(-1, len(drv), 2); app = np.array(app, bool).reshape(-1, len(drv))
        for j, v in enumerate(drv):
            f = F[goal[j]]
            p = P[j]
            path = np.vstack([P0[j:j + 1], hist[app[:, j], j]])
            moved = float(np.hypot(*(path[-1] - path[0])))
            if len(path) > 1:
                seg = np.hypot(*np.diff(path, axis=0).T)
                s = np.concatenate([[0], np.cumsum(seg)])
                q = np.linspace(0, s[-1], SUB)
                w.v_sub[v, :, 0] = np.interp(q, s, path[:, 0]); w.v_sub[v, :, 1] = np.interp(q, s, path[:, 1])
                back = path[max(0, len(path) - 4)]
                if np.hypot(*(path[-1] - back)) > 0.5:
                    w.v_head[v] = math.atan2(path[-1][1] - back[1], path[-1][0] - back[0])
            w.v_pos[v] = path[-1]
            w.v_stuck[v] = w.v_stuck[v] + 1 if moved < 0.5 else 0
            if t % 8 == v % 8 and moved > 0.5:
                self.emit("engine", *w.v_pos[v], bld=-1, log=False)
            # Arrived?
            if f[int(p[0]) * Hd + int(p[1])] * 0.1 < 4.0:
                if w.v_goal[v] == w.T_TOWN:
                    self._empty_car(v, ABANDONED, "arrived")
                else:
                    self._leave_town(v)
                continue
            if w.v_damage[v] >= 3.0:
                self.emit("crash", *w.v_pos[v], bld=-1)
                self._empty_car(v, CRASHED, "crashed")
                continue
            # Stuck: honk; a panicking driver may try to force a way round and crash; in the end everyone walks.
            st = w.v_stuck[v]
            d = int(w.v_driver[v])
            if 5 < st and r.random() < 0.06:
                self.emit("horn", *w.v_pos[v], bld=-1, log=r.random() < 0.2)
            if st > 15 and d >= 0 and w.fear[d] > 0.85 and r.random() < 0.004:
                self.emit("crash", *w.v_pos[v], bld=-1)
                w.injury[w.in_car == v] = np.minimum(1.0, w.injury[w.in_car == v] + 0.3)
                self._empty_car(v, CRASHED, "crashed")
                continue
            if st > SC["abandon_after_s"] / DT or (st > 45 and self._dead_close(w.v_pos[v], 25)):
                self._empty_car(v, ABANDONED, "abandoned")
        # A jam worth a shot: several stopped cars close together.
        stopped = np.flatnonzero(((w.v_state == DRIVING) & (w.v_stuck > 10)) | (w.v_state == ABANDONED))
        if len(stopped) >= 6 and t % 150 == 0:
            ct = cKDTree(w.v_pos[stopped])
            cnt = ct.query_ball_point(w.v_pos[stopped], 40.0, return_length=True)
            k = int(np.argmax(cnt))
            if cnt[k] >= 6:
                x_, y_ = w.v_pos[stopped[k]]
                self.once(f"jam{int(x_) // 80}_{int(y_) // 80}", "traffic_jam", cars=int(cnt[k]), x=float(x_), y=float(y_))

    def _swarm(self, zi):
        """The dead crowd round a stopped car; enough of them break the glass and pull people out.
        Parked cars get bumped and their alarms go off."""
        w, t, r = self.w, self.t, self.w.rng
        zt = self._trees[3]
        if zt is None or not len(zi):
            return
        occ = np.flatnonzero(((w.v_state == DRIVING) & (w.v_speed < 1.0)) | (w.v_state == PARKED) & (w.v_driver >= 0))
        ns = zt.query_ball_point(w.v_pos[occ], 2.8, return_length=True) if len(occ) else np.zeros(0, int)
        for v, n in zip(occ[ns >= SC["car_mob"]], ns[ns >= SC["car_mob"]]):
            w.v_breakin[v] += float(self.push(n, SC["car_mob"])) * SC["car_hit"]        # fists on glass: minutes, not seconds
            if t % 10 == 0:
                self.emit("door_bash", *w.v_pos[v], bld=-1, log=False)
            if w.v_breakin[v] >= 1.0:
                self.emit("glass_break", *w.v_pos[v], bld=-1)
                riders = np.flatnonzero(w.in_car == v)
                self.log("car_overrun", int(w.v_driver[v]) if w.v_driver[v] >= 0 else None, people=int(len(riders)), dead_around=int(n),
                         x=float(w.v_pos[v][0]), y=float(w.v_pos[v][1]))
                self._empty_car(v, ABANDONED, None)
        if t % 3 == 0:
            idle = np.flatnonzero(((w.v_state == PARKED) | (w.v_state == ABANDONED)) & ~w.v_alarm)
            if len(idle):
                cnt = zt.query_ball_point(w.v_pos[idle], 1.6, return_length=True)
                for v in idle[(cnt > 0) & (r.random(len(idle)) < SC["car_alarm_chance"])]:
                    w.v_alarm[v] = True
                    self.emit("car_alarm", *w.v_pos[v], bld=-1)
                    self.log("car_alarm", x=float(w.v_pos[v][0]), y=float(w.v_pos[v][1]), note="one of them bumps a car; the alarm goes off")

    def _empty_car(self, v, new_state, why):
        """Everyone gets out (on foot now, still trying to leave)."""
        w, t, r = self.w, self.t, self.w.rng
        riders = np.flatnonzero(w.in_car == v)
        w.v_state[v] = new_state
        w.v_speed[v] = 0.0
        hd = np.array([math.cos(w.v_head[v]), math.sin(w.v_head[v])])
        for k, i in enumerate(riders):
            side = 1.6 if k % 2 == 0 else -1.6
            w.pos[i] = w.v_pos[v]
            self.nudge(i, w.v_pos[v] + np.array([-hd[1], hd[0]]) * side + hd * (0.8 - 0.8 * (k // 2)))
            w.in_car[i] = -1
            if w.state[i] <= INFECTED:
                w.action[i] = A["shelter"] if why == "arrived" else A["evacuate"]
                w.commit_until[i] = t + 300
                w.fear[i] = min(1.0, w.fear[i] + (0.0 if why == "arrived" else 0.3))
        if why and why != "arrived" and len(riders):
            named = [w.names[int(i)] for i in riders if int(i) in w.names]
            self.log(why if why != "turned_in_car" else "turned_in_car", int(riders[0]), people=int(len(riders)), named=named,
                     x=float(w.v_pos[v][0]), y=float(w.v_pos[v][1])) if (named or why in ("crashed", "turned_in_car")) else None
        w.v_driver[v] = -1

    def _leave_town(self, v):
        """Through a way out: the riders are gone from Greywater (they become part of that district)."""
        w = self.w
        riders = np.flatnonzero(w.in_car == v)
        name = w.exit_names[w.v_goal[v]]
        if len(riders):
            for d in getattr(self, "county", {}).values():
                if d["entry"] == exits_of(w.plan)[name]:
                    bitten = int((w.state[riders] == INFECTED).sum())
                    d["S"] += len(riders) - bitten; d["I"] += bitten          # a hidden bite drives out with them
            named = [w.names[int(i)] for i in riders if int(i) in w.names]
            self.log("left_town", int(riders[0]), people=int(len(riders)), road=name, named=named)
            w.state[riders] = ABSENT
            w.pos[riders] = (-500, -500)
            w.in_car[riders] = -1
        w.v_state[v] = GONE
        w.v_pos[v] = (-500, -500)
        w.v_driver[v] = -1

    # ---- traffic from outside
    def _free_pool_car(self):
        w = self.w
        free = np.flatnonzero(w.v_pool & (w.v_state == GONE))
        return int(free[0]) if len(free) else -1

    def _through_traffic(self):
        """Ordinary highway traffic until word gets out: it is what makes day one feel normal."""
        w, t, r = self.w, self.t, self.w.rng
        hour = (t * DT / 3600) % 24
        calm = not any(d["aware"] for d in getattr(self, "county", {}).values()) and "broadcast" not in self.flags
        if not calm or not (5 <= hour < 23) or r.random() > DT / SC["through_traffic_every_s"]:
            return
        v = self._free_pool_car()
        if v < 0:
            return
        west = r.random() < 0.5
        src, dst = ("west_hwy", "east_hwy") if west else ("east_hwy", "west_hwy")
        x, y = exits_of(w.plan)[src]
        w.v_pos[v] = (x + (3 if west else -3), y + (2 if west else -2))
        w.v_head[v] = 0.0 if west else math.pi
        w.v_state[v] = DRIVING; w.v_goal[v] = w.exit_names.index(dst); w.v_speed[v] = 15.0
        w.v_kind[v] = int(r.choice([0, 1, 2, 3, 7, 8, 8, 9])); w.v_damage[v] = 0; w.v_breakin[v] = 0; w.v_stuck[v] = 0; w.v_alarm[v] = False
        w.v_driver[v] = -1

    def refugee_car(self, riders, entry):
        """Some refugees arrive by car, heading for the middle of town."""
        w, r = self.w, self.w.rng
        v = self._free_pool_car()
        if v < 0 or not len(riders):
            return False
        w.v_pos[v] = entry
        w.v_head[v] = math.pi if entry[0] > w.Wd / 2 else 0.0
        w.v_state[v] = DRIVING; w.v_goal[v] = w.T_TOWN; w.v_speed[v] = 6.0
        w.v_kind[v] = int(r.choice(HOME_KINDS)); w.v_damage[v] = 0; w.v_breakin[v] = 0; w.v_stuck[v] = 0; w.v_alarm[v] = False
        w.in_car[riders] = v
        w.v_driver[v] = int(riders[0])
        w.pos[riders] = w.v_pos[v]
        return True
