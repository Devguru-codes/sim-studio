"""Outbreak simulation engine v3. Deterministic for a given seed.

One tick = 2 s of simulated time. People decide every 10 s (staggered), move every tick.

Physics: metres and m/s; walking 1.3 m/s, sprinting 2.8-5 m/s on a stamina budget; bodies push
apart (radius 0.3 m); walls and closed doors block. Paths come from precomputed navigation
fields (Dijkstra over the town grid), so people use doorways, streets and bridges like people do.

The dead: no doorknobs (closed doors stop them until bashed down), poor sight (8 m day, 4 m
night), good hearing (gunshots 150 m, screams 45 m; walls muffle), drawn to lit windows at night,
follow each other into hordes, can't swim, and rot (slower every week).

The living score their options every 10 s (utility AI) from personality (nerve, fitness, skill,
empathy, leadership, honesty), fear, what they know, where their family is, food, and threats.

Usage:
  python engine.py --days 30 --seed 7 --out ../runs/v3
Writes: plan.json, stats.csv (each sim minute), events.jsonl, people.json, checkpoints/ (every hour).
Replay any window with full 2 s positions:  python replay.py --run ../runs/v3 --day 3 --hour 14 --minutes 5
"""
import argparse, json, math, os, pickle
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import town  # noqa: E402
import population  # noqa: E402
import traffic  # noqa: E402
import sound  # noqa: E402
import county  # noqa: E402
import supplies  # noqa: E402
from sound import SOUND, SOUND_ARR  # noqa: E402

# ---------------------------------------------------------------- scenario knobs (one place)
# Everything that sets the pace and feel of an episode. Override any of it with --scenario file.json.
SCENARIO = {
    "zombie_speed": {"wander": 0.3, "hunt": 0.8, "chase": 1.15, "lunge": 1.6},   # m/s; lunge inside 3 m
    "zombie_sight": {"day": 10.0, "night": 6.0},
    "human_sight": {"day": 35.0, "night": 12.0},
    "rot_days": 50, "rot_floor": 0.35,                   # the dead lose speed to rot, down to 35%
    "escape": {"base": 0.30, "fitness": 0.025, "stamina": 0.06, "per_extra_holder": 0.12, "per_helper": 0.15},
    "bite_after_ticks": 3,                               # held this many 2 s ticks before a bite lands
    "maul_holders": 3, "maul_chance": 0.15,
    "feed_seconds": [40, 120], "rumour_certainty": 0.45, "hear_alarm_chance": 0.35, "flee_dead_inside": 0.9, "dead_inside_m": 15, "forager_min": 0.65, "trained_fear": 0.5, "screening_mult": 6,
    "car_pool": 60, "walk_to_car_m": 60, "wait_for_family_ticks": 20, "car_mob": 6, "abandon_after_s": 900,
    "car_alarm_chance": 0.01, "through_traffic_every_s": 15, "refugee_car_share": 0.5, "medic_busy_min": 20, "amputation_death": 0.35, "amputation_base": 0.25,
    "door_hit": 0.04, "barricade_max_x": 6.0,            # door damage per body per tick: a house door (90 hp) takes 6 bodies ~12 min, a full crowd ~6 min
    "turn_hours": {"neck": [0.1, 0.6], "shoulder": [2, 8], "forearm": [4, 20], "hand": [6, 30], "leg": [5, 24]},
    "door_hp": {"house": 90, "hospital": 60, "school": 60, "bunker": 2500, "compound": 900, "armory": 1500, "default": 150},
    "food": {"house": [4, 15], "store": [1500, 3000], "diner": [150, 300], "bakery": [60, 120], "bar": [30, 60],
             "pharmacy": [20, 40], "farmhouse": [60, 120], "barn": [100, 200], "school": [80, 150], "hospital": [100, 200],
             "church": [10, 30], "police": [20, 40], "gas": [40, 80], "fire": [20, 40], "motel": [10, 20], "restroom": [0, 1],
             "bunker": [900, 1400], "barracks": [400, 700], "hq": [300, 500], "armory": [0, 1], "motorpool": [0, 1],
             "compound": [6000, 9000], "coop": [5, 10], "default": [5, 15]},
    "soldiers": 40,
    "max_sirens": 2,                                     # 911 calls answered with lights and sirens
    "ambient_day": 45.0, "ambient_night": 30.0, "wall_db": 15.0, "earth_db": 25.0, "max_sounds": 600,
    # Emergency broadcasts: day, hour, what it teaches, what it says. TV and radio reach 75% of people indoors
    # while there's power; after the grid fails only battery radios (25%) and buildings on a generator hear it.
    "broadcasts": [[2, 8, "stay", "Stay indoors. Lock your doors. Avoid the injured."],
                   [3, 12, "head", "The infected do not stop for wounds. Destroy the brain. Anyone bitten will turn."],
                   [4, 8, "base", "The National Guard is holding Camp Greywater. Survivors, make your way there by daylight."],
                   [14, 8, "last", "This is a recorded message. Stay indoors. Help is coming."]],
    "base_holds_min": 8,                                 # soldiers still human for the base to call itself a rescue point
    "base_bonus": 6.0,                                   # how strongly people who heard it prefer the base as shelter
    "airlift": [7, 12, 12],                              # day, hour, seats: one helicopter lifts civilians off the base
    "county_total": 40000, "reserve_slots": 1500,        # Greywater + county; slots for people who arrive later
    "glass_hp": 12.0, "glass_hit": 0.0067, "glass_mob": 10, "door_mob": 6, "door_lone_factor": 0.1,   # plate glass: 10 bodies ~6 min, full crowd ~5 min
    "mob_cap": 12, "car_hit": 0.00075, "barricade_under_attack": 0.3,   # most bodies that can push at once; car glass: 6 bodies ~7 min, 12 ~4 min
    "fatigue_hours": 16.0, "sleep_recovery_hours": 6.0,  # awake this long -> exhausted; this much sleep -> rested
    "injury_per_escape": 0.25, "injury_heal_per_hour": 0.02, "injury_heal_medic_per_hour": 0.06,
    "trust_start": 5.0, "trust_family_bonus": 2.0, "trust_per_hour_together": 0.15, "trust_saved_by_leader": 1.5,
    "supplies": {                                        # water, power and what runs out (sim/supplies.py)
        "power_out_hours": [96, 192], "taps_dry_hours": [120, 216],   # the grid goes on day 5-9, the taps on day 6-10
        "drink_l": 3.0, "thirst_days": 3.5, "ration_days": 3, "carry_l": 20,
        "water_l": {"store": [3000, 6000], "gas": [500, 1000], "pharmacy": [100, 300], "diner": [150, 300], "bar": [100, 200],
                    "bakery": [50, 100], "hospital": [2000, 4000], "school": [300, 800], "police": [150, 300], "fire": [300, 600],
                    "motel": [300, 600], "church": [50, 120], "bunker": [2000, 4000], "barracks": [4000, 8000], "hq": [1000, 2000],
                    "compound": [6000, 12000], "barn": [400, 900], "default": [20, 60]},
        "heater_l": {"house": 150, "farmhouse": 200, "apartment": 60},       # the water-heater tank, per household
        "generators": ["hospital", "police", "fire", "bunker", "compound", "hq", "barracks", "armory"],   # + half the farms
        "fuel_hours": {"hospital": [72, 120], "bunker": [100, 250], "compound": [300, 600], "hq": [300, 600], "barracks": [300, 600],
                       "default": [24, 72]},
        "perishable": {"house": 0.35, "apartment": 0.35, "farmhouse": 0.2, "store": 0.3, "diner": 0.6, "bakery": 0.7, "default": 0.15},
        "ration_from_hour": 48, "stock_up_days": 3, "carry_days": 20, "sick_per_day_raw": 0.5, "sick_hours": [72, 168], "sick_death_per_hour": 0.0005,
    },
    "disbelief_hours": 48, "understand_seen_s": 300,   # nobody grasps what the dead are before this; then 5 min of watching one
    "trust_leave_below": 2.5, "discovery_per_hour": 0.15, "restraint_break_per_hour": 0.03,                 # shop windows: hits to break (per body per 2 s tick)
}


def load_scenario(path=None):
    sc = json.loads(json.dumps(SCENARIO))
    if path:
        def merge(a, b):
            for k, v in b.items():
                if isinstance(v, dict) and isinstance(a.get(k), dict):
                    merge(a[k], v)
                else:
                    a[k] = v
        merge(sc, json.load(open(path)))
    population.SC = sound.SC = county.SC = traffic.SC = supplies.SC = sc
    return sc


SC = load_scenario()

DT = 2.0
TICKS_PER_MIN = int(60 / DT)
TICKS_PER_DAY = 24 * 60 * TICKS_PER_MIN
TPH = 60 * TICKS_PER_MIN
HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT = 0, 1, 2, 3, 4      # ABSENT: off-map reserve (county arrivals)
MILITARY = ("compound", "hq", "barracks", "armory", "motorpool")
ACTIONS = ["routine", "flee", "shelter", "barricade", "fight", "gather", "scavenge", "evacuate", "hide", "help", "frozen",
           "block_bridge", "sleep", "fetch_water", "stock_up"]
A = {n: i for i, n in enumerate(ACTIONS)}
NB = np.array([(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)])
FIRST = ["Dana", "Vince", "Eli", "Tessa", "Cole", "Marcus", "Ruth", "Ingrid", "Owen", "Priya", "Hank", "June",
         "Walt", "Maya", "Luis", "Grace", "Ben", "Nora", "Sam", "Iris", "Theo", "Ada", "Jonah", "Lena"]
LAST = ["Reyes", "Madsen", "Park", "Hollis", "Lund", "Bell", "Okafor", "Nair", "Kowalski", "Brandt", "Ortiz", "Shaw"]


# ---------------------------------------------------------------- navigation
def nav_fields(walls, water, targets, cost=None):
    """Shortest-path distance from every cell to each target cell (8-connected, water costs 6x:
    swimming is possible but slow). Returns float32 (len(targets), W*H)."""
    Wd, Hd = walls.shape
    idx = np.arange(Wd * Hd).reshape(Wd, Hd)
    ok = ~walls
    cost = np.where(water, 6.0, 1.0) if cost is None else cost
    rows, cols, wts = [], [], []
    for dx, dy in NB:
        xa = slice(max(0, -dx), Wd - max(0, dx)); xb = slice(max(0, -dx) + dx, Wd - max(0, dx) + dx)
        ya = slice(max(0, -dy), Hd - max(0, dy)); yb = slice(max(0, -dy) + dy, Hd - max(0, dy) + dy)
        oa = ok[xa, ya] & ok[xb, yb]
        if dx and dy:                                   # no cutting corners through walls
            oa &= ok[xb, ya] & ok[xa, yb]
        w = math.hypot(dx, dy) * (cost[xa, ya] + cost[xb, yb]) / 2
        rows.append(idx[xa, ya][oa]); cols.append(idx[xb, yb][oa]); wts.append(w[oa])
    g = coo_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(Wd * Hd, Wd * Hd)).tocsr()
    src = [int(idx[x, y]) for x, y in targets]
    out = np.empty((len(src), Wd * Hd), np.uint16)
    for k in range(0, len(src), 16):                      # batches keep peak memory low
        d = dijkstra(g, directed=False, indices=src[k:k + 16])
        d[~np.isfinite(d)] = 6553
        out[k:k + 16] = np.minimum(d * 10, 65530).astype(np.uint16)
    return out


class FieldView:
    """Distances in metres from uint16 decimetres, indexable like the old float array."""

    def __init__(self, f16):
        self.f = f16

    def __getitem__(self, idx):
        return self.f[idx].astype(np.float32) * 0.1


# ---------------------------------------------------------------- world
class World(population.PopulationMixin):
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.plan = town.Plan(seed).generate().to_dict()
        self.walls, self.water, self.inside, self.doorgrid = town.rasterize(self.plan)
        wg = self.plan.pop("_window_grid")
        # Glass panes: each cell is a wall until enough blows break it.
        self.win_xy = np.argwhere(wg >= 0)
        self.win_bld = wg[wg >= 0]
        self.win_id = np.full(wg.shape, -1, np.int32)
        self.win_id[self.win_xy[:, 0], self.win_xy[:, 1]] = np.arange(len(self.win_xy))
        self.win_hp = np.full(len(self.win_xy), float(SC["glass_hp"]), np.float32)
        self.glassy = np.array([bool(b.get("windows")) for b in self.plan["buildings"]])
        self.Wd, self.Hd = self.walls.shape
        B = self.plan["buildings"]
        self.nB = len(B)
        self.kind = [b["kind"] for b in B]
        # Anchors: where "being in" a building means standing (largest room centre).
        self.anchor, rects = [], []
        for b in B:
            room = max(b["rooms"], key=lambda r: r["w"] * r["h"])
            self.anchor.append((room["x"] + room["w"] // 2, room["y"] + room["h"] // 2))
            rects.append((room["x"] + 0.6, room["y"] + 0.6, room["w"] - 1.2, room["h"] - 1.2))
        self.room_rect = np.array(rects, np.float32)             # the main room (often the corridor)
        # The rooms people actually stay in (units, wards, bunks, offices; not corridors), each with the gap in
        # its wall they walk through: a household sleeps in its own flat, a soldier on his bunk.
        rr, rd, self.room_off, self.room_n = [], [], np.zeros(self.nB, np.int64), np.zeros(self.nB, np.int64)
        for b in B:
            rooms = [r for r in b["rooms"] if r["type"] not in ("corridor", "bath")] or b["rooms"]
            self.room_off[b["id"]], self.room_n[b["id"]] = len(rr), len(rooms)
            for r in rooms:
                rr.append((r["x"] + 0.6, r["y"] + 0.6, max(0.2, r["w"] - 1.2), max(0.2, r["h"] - 1.2)))
                ring = [(x, y) for x in range(r["x"] - 1, r["x"] + r["w"] + 1) for y in (r["y"] - 1, r["y"] + r["h"])] +                        [(x, y) for y in range(r["y"], r["y"] + r["h"]) for x in (r["x"] - 1, r["x"] + r["w"])]
                gaps = [(x, y) for x, y in ring if 0 <= x < self.Wd and 0 <= y < self.Hd and not self.walls[x, y]
                        and self.inside[x, y] == b["id"]]
                rd.append((gaps[0][0] + 0.5, gaps[0][1] + 0.5) if gaps else (r["x"] + r["w"] / 2, r["y"] + r["h"] / 2))
        self.spot_rect, self.spot_door = np.array(rr, np.float32), np.array(rd, np.float32)
        self.is_house = np.array([k in ("house", "farmhouse") for k in self.kind])
        # Extra nav targets: the two bridges' east ends (evacuation) and centres (blockades).
        br = self.plan["bridges"]
        self.bridge_mid = [(b["x"] + b["w"] // 2, b["y"] + b["h"] // 2) for b in br]
        # ...and spots on both river banks, for people carrying water home.
        rx0, rx1 = self.plan["river"]
        self.river_pts = [(x, next(yy for yy in range(y, self.Hd) if not self.walls[x, yy] and not self.water[x, yy]))
                          for x in (rx0 - 2, rx1 + 2) for y in (40, 200, 300, 470)]
        targets = self.anchor + [(b["x"] + b["w"] + 3, b["y"] + b["h"] // 2) for b in br] + self.bridge_mid + self.river_pts
        self.T_EVAC = self.nB
        self.T_BRIDGE = self.nB + len(br)
        self.T_RIVER = self.nB + 2 * len(br)
        import hashlib
        key = hashlib.md5((json.dumps(self.plan, sort_keys=True) + json.dumps(targets)).encode()).hexdigest()[:10]
        cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"navcache_{seed}_{key}.npy")
        if os.path.exists(cache):
            self.field = FieldView(np.load(cache))
        else:
            f16 = nav_fields(self.walls, self.water, targets)
            import glob
            for old in glob.glob(os.path.join(os.path.dirname(cache), f"navcache_{seed}_*.npy")):
                os.remove(old)                              # one cache per seed; old layouts are stale
            np.save(cache, f16)
            self.field = FieldView(f16)

        # Doors (building doors + a gate across each bridge). hp>0 and closed -> blocks the dead.
        self.door_cells, self.door_bld, self.door_hp, self.door_max, self.door_open = [], [], [], [], []
        self.door_id = np.full((self.Wd, self.Hd), -1, np.int32)
        for b in B:
            for d in b["doors"]:
                cells = [(d["x"], d["y"])] + ([(d["x"] + 1, d["y"])] if b["kind"] != "house" else [])
                k = len(self.door_cells)
                for c in cells:
                    self.door_id[c] = k
                self.door_cells.append(cells)
                self.door_bld.append(b["id"])
                hp = SC["door_hp"].get(b["kind"], SC["door_hp"]["default"])
                self.door_hp.append(hp); self.door_max.append(hp); self.door_open.append(0)
        self.gate_ids = []
        for b in br:                                     # bridge gate: a line of cells across the bridge
            k = len(self.door_cells)
            cx = b["x"] + b["w"] // 2
            cells = [(cx, y) for y in range(b["y"], b["y"] + b["h"])]
            for c in cells:
                self.door_id[c] = k
            self.door_cells.append(cells); self.door_bld.append(-1)
            self.door_hp.append(0); self.door_max.append(0); self.door_open.append(0)
            self.gate_ids.append(k)
        # Doors only certain people may pass: a prepper's bunker opens for their household alone.
        self.door_owner = np.array([B[bb].get("owner", -1) if bb >= 0 else -1 for bb in self.door_bld])
        self.door_hp = np.array(self.door_hp, np.float32)
        self.door_max = np.array(self.door_max, np.float32)
        self.door_open = np.array(self.door_open, np.int64)     # open until tick
        self.door_xy = np.array([np.mean(c, axis=0) for c in self.door_cells], np.float32)

        # Food (person-days) per building.
        self.food = np.array([self.rng.uniform(*SC["food"].get(k, SC["food"]["default"])) for k in self.kind], np.float32)
        self.lit = np.zeros(self.nB, bool)
        self.breached = np.zeros(self.nB, bool)
        self.make_people()
        n = self.n
        self.trust = np.full(n, SC["trust_start"], np.float32)    # trust in the group leader (0-10)
        self.morale = np.full(n, 0.6, np.float32)                  # how the person's group feels (0-1)
        self.fatigue = np.zeros(n, np.float32)                     # 0 rested .. 1 exhausted
        self.injury = np.zeros(n, np.float32)                      # 0 fine .. 1 badly hurt
        self.restrained = np.zeros(n, bool)                        # tied up after a discovered bite
        self.discovered = np.zeros(n, bool)
        self.close_calls = np.zeros(n, np.int32)            # outcomes, for casting characters after the run
        self.bitten_tick = np.full(n, -1, np.int64)
        self.died_tick = np.full(n, -1, np.int64)
        order = np.argsort(self.household, kind="stable")  # household -> members, built once
        cuts = np.flatnonzero(np.diff(self.household[order])) + 1
        self.members = {int(self.household[g[0]]): g for g in np.split(order, cuts)}
        for b in range(self.nB):                         # a household keeps 5-14 days of food per person
            if self.kind[b] in ("house", "farmhouse", "apartment"):
                self.food[b] = max(1, (self.home == b).sum()) * self.rng.uniform(5, 14)
        supplies.init_world(self)
        traffic.make_vehicles(self)

    # ------------------------------------------------------------ helpers
    def cell(self, p):
        c = p.astype(np.int64)
        np.minimum(np.maximum(c[:, 0], 0, out=c[:, 0]), self.Wd - 1, out=c[:, 0])
        np.minimum(np.maximum(c[:, 1], 0, out=c[:, 1]), self.Hd - 1, out=c[:, 1])
        return c

    def where(self, idx):
        c = self.cell(self.pos[idx])
        return self.inside[c[:, 0], c[:, 1]]


# ---------------------------------------------------------------- simulation
traffic.nav_fields, traffic.FieldView, traffic.A = nav_fields, FieldView, A
supplies.A = A


class Sim(sound.SoundMixin, county.CountyMixin, traffic.TrafficMixin, supplies.SuppliesMixin):
    def __init__(self, world, out, characters):
        self.w = world
        self.out = out
        self.t = 0
        self.noise = np.zeros((0, 7), np.float32)       # x, y, dB@1m, born tick, duration ticks, type, building
        self.sounds = open(os.path.join(out, "sounds.jsonl"), "a")      # every sound, for the video's audio track
        self.events = open(os.path.join(out, "events.jsonl"), "a")
        self.stats = open(os.path.join(out, "stats.csv"), "a")
        if os.path.getsize(os.path.join(out, "stats.csv")) == 0:
            self.stats.write("tick,day,hour,human,infected,zombie,dead,aware,in_buildings,east_side,barricaded,county_alive,county_zombie,county_dead,thirsty,sick,power,taps\n")
        self.flags = set()
        self.sirens = 0
        self.hq = world.kind.index("hq")                     # where the Guard takes survivors in
        self.last_logged = {}
        self.pick_characters(characters)

    # ---- story bookkeeping
    def clock(self, t=None):
        t = self.t if t is None else t
        s = int(t * DT)
        return t // TICKS_PER_DAY + 1, f"{s // 3600 % 24:02d}:{s // 60 % 60:02d}"

    def log(self, kind, who=None, **kw):
        day, tm = self.clock()
        rec = {"tick": self.t, "day": day, "time": tm, "kind": kind}
        if who is not None:
            rec["who"] = self.w.names.get(int(who), f"#{int(who)}")
            rec["id"] = int(who)
            rec["x"], rec["y"] = round(float(self.w.pos[who][0]), 1), round(float(self.w.pos[who][1]), 1)
        if "bid" in kw:                                   # building events: where, and which building (for cutaways)
            ax, ay = self.w.anchor[kw["bid"]]
            rec["x"], rec["y"] = float(ax), float(ay)
        rec.update(kw)
        self.events.write(json.dumps(rec) + "\n")

    def believing(self):
        """Past the first hours of disbelief (it's rabies, drugs, a psychotic break): people can now grasp that the
        dead are dead and only a ruined brain stops them. Before this nobody fights to kill or shoots a bitten friend."""
        return self.t >= SC["disbelief_hours"] * 3600 / DT

    def once(self, key, kind, **kw):
        if key not in self.flags:
            self.flags.add(key)
            self.log(kind, **kw)

    def living(self):
        """The living and the bitten, less mauled bodies lying where they fell until they rise."""
        w = self.w
        alive = w.state <= INFECTED
        inf = np.flatnonzero(w.state == INFECTED)                  # few: string checks only for them
        alive[inf[w.bite_site[inf] == "mauled"]] = False
        return alive

    def nudge(self, i, to):
        """Put body i at `to` unless the way there crosses a wall (shoves, knock-asides, stepping out of a car)."""
        w = self.w
        to = np.asarray(to, np.float32)
        k = max(1, int(np.ceil(np.abs(to - w.pos[i]).max() / 0.45)))
        c = w.cell(w.pos[i] + (to - w.pos[i]) * (np.arange(1, k + 1) / k)[:, None])
        if not w.walls[c[:, 0], c[:, 1]].any():
            w.pos[i] = to

    def base_holds(self):
        w = self.w
        return int(((w.prof == "soldier") & (w.state == HUMAN)).sum()) >= SC["base_holds_min"]

    def broadcasts(self, hi, hb):
        """Scheduled emergency broadcasts (each teaches its listeners something), the base as a rescue point,
        and the one airlift off it."""
        w, t, r = self.w, self.t, self.w.rng
        for k, (bd, bh, what, text) in enumerate(SC["broadcasts"]):
            key = "broadcast" if k == 0 else f"broadcast{k}"          # county.py reads "broadcast"
            if t < ((bd - 1) * 24 + bh) * TPH or key in self.flags:
                continue
            self.flags.add(key)
            if what == "base" and not self.base_holds():
                self.flags.add("base_silent")
                self.log("base_silent", bid=self.hq, note="Camp Greywater stops answering the radio")
                continue
            ins = hb >= 0
            indoors = hi[ins]
            if t < w.t_power:
                heard = indoors[r.random(len(indoors)) < 0.75]
            else:                                                     # battery radios, and generator-lit rooms
                gen = self.powered(np.bincount(hb[ins], minlength=w.nB) > 0)[hb[ins]]
                heard = indoors[gen | (r.random(len(indoors)) < 0.25)]
            w.aware[heard] = np.maximum(w.aware[heard], 1)
            if what == "stay":
                if self.believing():                                  # "avoid the injured" isn't "aim for the head"
                    w.understands[heard[r.random(len(heard)) < 0.5]] = True
                w.knows_bites[heard] = True                           # "avoid anyone who has been bitten"
            elif what == "head":
                w.understands[heard] = self.believing()
                w.knows_bites[heard] = True
            elif what == "base":
                w.knows_base[heard[r.random(len(heard)) < 0.5]] = True       # half trust the Guard enough to make the trip
            hb_h = w.where(heard) if len(heard) else np.zeros(1, int)      # film it where the most people listened
            self.log("emergency_broadcast" if what == "stay" else f"broadcast_{what}", bid=int(np.bincount(hb_h).argmax()),
                     heard=int(len(heard)), note=text,
                     radio_only=bool(t >= w.t_power))
        if "broadcast2" in self.flags and "base_fell" not in self.flags and not self.base_holds() and "base_silent" not in self.flags:
            self.flags.add("base_fell")
            self.log("base_fell", bid=self.hq, note="the last soldiers at Camp Greywater are gone; the radio still tells people to come")
        if t % 30 == 0 and len(hi):
            bx, by, bw, bh_ = town.BASE
            on = hi[(w.pos[hi, 0] > bx) & (w.pos[hi, 0] < bx + bw) & (w.pos[hi, 1] > by) & (w.pos[hi, 1] < by + bh_)]
            arrived = on[w.knows_base[on] & (w.home[on] != self.hq) & (w.prof[on] != "soldier")]
            if len(arrived):
                w.home[arrived] = self.hq                             # the Guard takes them in
                for i in arrived[:3]:
                    if i in w.names:
                        self.once(f"base{i}", "reached_base", who=i)
            ad, ah, seats = SC["airlift"]
            if t >= ((ad - 1) * 24 + ah) * TPH and "airlift" not in self.flags:
                self.flags.add("airlift")
                civ = on[(w.prof[on] != "soldier") & (w.state[on] == HUMAN)]
                if self.base_holds() and len(civ):
                    order = np.lexsort((r.random(len(civ)), -w.injury[civ], w.years[civ] >= 14))   # children, then the hurt
                    go = civ[order[:seats]]
                    w.state[go] = ABSENT
                    w.reserve[go] = False
                    self.emit("helicopter", bx + bw / 2, by + bh_ / 2, bld=-1)
                    self.log("airlift", bid=self.hq, people=int(len(go)), left_behind=int(len(civ) - len(go)),
                             named=[w.names[int(i)] for i in go if int(i) in w.names],
                             note="one helicopter, a few seats: children first, then the hurt")

    def pick_characters(self, roles):
        """Cast named characters by role, from people who fit it (deterministic)."""
        w = self.w
        used = set()

        def take(cands, name, role):
            cands = [int(c) for c in cands if int(c) not in used and not w.reserve[int(c)]]
            if not cands:
                return
            i = cands[0]
            used.add(i)
            w.names[i] = name
            self.roles[i] = role

        self.roles = {}
        hosp, pol = w.kind.index("hospital"), w.kind.index("police")
        staff = np.flatnonzero((w.home == hosp) & (w.prof == "nurse"))
        order = lambda c: sorted(c, key=lambda i: -w.empathy[i])
        r = w.rng
        take([i for i in order(staff) if w.sex[i] == 0] or order(staff), "Dana Reyes", "ER nurse, night shift")
        take([i for i in np.flatnonzero(w.home == pol) if w.sex[i] == 1] or list(np.flatnonzero(w.home == pol)), "Cole Brandt", "Sheriff's deputy")
        gun_homes = [i for i in np.flatnonzero(w.gun & (w.home >= 0))]
        take(sorted([i for i in gun_homes if w.sex[i] == 1 and 25 <= w.years[i] <= 60], key=lambda i: -w.skill[i]), "Vince Madsen", "Gun shop owner")
        eli = [i for i in np.flatnonzero((w.years >= 15) & (w.years <= 17))]
        take(eli, "Eli Park", f"{int(w.years[eli[0]]) if eli else 16}, high school student")
        farm = [i for i in range(w.n) if w.kind[w.home[i]] == "farmhouse" and w.age[i] == 2]
        farm = [i for i in farm if w.sex[i] == 0] or farm
        take(farm, "Ruth Lund", f"{int(w.years[farm[0]]) if farm else 71}, farmer")
        take(sorted(np.flatnonzero(w.prof == "trucker"), key=lambda i: -w.lead[i]), "Marcus Bell", "Truck driver")
        take(sorted(np.flatnonzero(w.prof == "bartender"), key=lambda i: w.honesty[i]), "Owen Shaw", "Bartender")
        moms = [i for i in np.flatnonzero((w.sex == 0) & (w.years >= 30) & (w.years <= 48))
                if ((w.household == w.household[i]) & (w.years < 16)).sum() >= 2]
        take(sorted(moms, key=lambda i: -(w.empathy[i] + w.lead[i])), "Tessa Okafor", "Mother of two")
        preps = sorted([i for i in np.flatnonzero(w.prepper & (w.years >= 30))], key=lambda i: -w.years[i])
        take(preps, "Hank Pruitt", f"{int(w.years[preps[0]]) if preps else 58}, prepper, bunker in the backyard")
        take(sorted(np.flatnonzero(w.prof == "soldier"), key=lambda i: -w.lead[i]), "Sgt. Maya Ortiz", "National Guard squad leader")
        # ---- How it got here. One sick stray dog, four people, one night.
        # 18:30 (day 0): Dale Prentice, a long-haul trucker, hits a stray on Route 9 near Millbrook. It is still
        #   moving; he lifts it into his cab to take it to a vet. It bites his hand.
        # 19:10: Carol Whitaker, a vet tech at the Millbrook animal clinic, takes the dog from him. It is dead on
        #   the table, then it isn't. It takes a piece of her forearm. Dale drives on to Greywater.
        # 21:00: Dale stops at a downtown bar, sweating and grey. He has a fit at the bar; when the bartender,
        #   Luke Gannon, holds him down, Dale bites his hand. Luke laughs it off and finishes his shift.
        #   Dale checks into the Starlite Motel, pays cash, and tells nobody anything.
        # 21:20: Carol's fever spikes. Her daughter Nadia drives her to Greywater County Hospital; in the car
        #   Carol seizes and bites Nadia's hand. Nadia says nothing to the nurses: she doesn't want to be sent away.
        # 21:40: Carol is admitted ("animal bite, possible rabies"). Nadia goes home to her flat at the apartments.
        # The fits come with the fever: the bitten bite before they die. Nobody in Greywater knows any of this.
        self.stories = {}
        pzs = [int(i) for i in np.flatnonzero((w.home == hosp) & (w.prof == "patient")) if int(i) not in used]
        pz = next((i for i in pzs if w.sex[i] == 0), pzs[0])
        used.add(pz)
        carol = "Carol Whitaker" if w.sex[pz] == 0 else "Carl Whitaker"
        w.names[pz] = carol
        self.roles[pz] = f"{int(w.years[pz])}, vet tech, patient zero"
        her = "her" if w.sex[pz] == 0 else "his"
        self.stories[pz] = (f"Vet tech at the Millbrook animal clinic. Last night a 'dead' stray woke up on {her} table and bit "
                            f"{her} forearm. Admitted to Greywater County Hospital at 21:40: animal bite, possible rabies.")
        w.state[pz] = INFECTED
        w.turn_at[pz] = 15 * TICKS_PER_MIN
        w.bite_site[pz] = "forearm"
        # Three more, bitten before day 1, each hiding it for their own reason. Staggered so it starts in several places.
        bars = [b for b in range(w.nB) if w.kind[b] == "bar"]
        cases = (("motel", 2.2, 1, (30, 60), "Dale Prentice", "trucker, Starlite Motel guest",
                  "Long-haul trucker. Hit the stray on Route 9 and tried to save it; it bit his hand. Had a fit in a bar, "
                  "bit the bartender, checked into the Starlite under cash. Tells nobody: he has a warrant in two states."),
                 ("apartment", 6.7, 0, (18, 30), "Nadia Whitaker", "Carol's daughter",
                  "Carol's daughter. Drove her mother to the ER; in the car Carol had a fit and bit her hand. She hid it so "
                  "the nurses wouldn't keep her away from her mother, then went home to her flat to sleep."),
                 ("bar", 11.3, 1, (21, 45), "Luke Gannon", "bartender",
                  "Bartender. Held down a stranger having a fit at the bar last night and got bitten for it. Cleaned it with "
                  "vodka, laughed it off, finished his shift. Has a lunch shift today."))
        for kind_, hours, sex_, (y0, y1), name, role, story in cases:
            if kind_ == "bar":
                pool = [int(i) for i in np.flatnonzero(np.isin(w.work, bars))]
            else:
                pool = [int(i) for i in np.flatnonzero(np.isin(w.home, [b for b in range(w.nB) if w.kind[b] == kind_]))]
            pool = [i for i in pool if i not in used and w.age[i] == 1 and not w.reserve[i]]
            best = [i for i in pool if w.sex[i] == sex_ and y0 <= w.years[i] <= y1] or [i for i in pool if w.sex[i] == sex_]
            if not best:                                        # nobody fits the story: leave that case out
                continue
            i = best[int(r.integers(len(best)))]
            used.add(i)
            w.state[i] = INFECTED
            w.turn_at[i] = int(hours * 3600 / DT)
            w.bite_site[i] = "hand"
            w.hidden_bite[i] = True
            w.names[i] = name
            self.roles[i] = f"{int(w.years[i])}, {role}"
            place = w.plan["buildings"][int(w.home[i] if kind_ != 'bar' else w.work[i])]["name"]
            self.stories[i] = story + (f" ({place})" if place else "")
        # Give the gun shop owner his shop: home moves into the gun shop's back room.
        vince = [i for i, n in w.names.items() if n.startswith("Vince")]
        gs = [b for b in range(w.nB) if w.kind[b] == "gunshop"]
        if vince and gs:
            w.home[vince[0]] = gs[0]
            w.pos[vince[0]] = w.anchor[gs[0]]
            w.ammo[vince[0]] = 6000
            w.food[gs[0]] = 365
        json.dump([{"years": int(w.years[i]), "sex": int(w.sex[i]), "body": int(w.body[i]), "prof": str(w.prof[i]),
                    "nerve": int(w.nerve[i]), "fitness": int(w.fitness[i]), "skill": int(w.skill[i]), "medic": int(w.medic[i]),
                    "build": int(w.build[i]), "gun": bool(w.gun[i]), "prepper": bool(w.prepper[i])} for i in range(w.n)],
                  open(os.path.join(self.out, "people_all.json"), "w"))
        self.write_people()

    def write_people(self):
        json.dump({str(i): {"name": n, "role": self.roles.get(i, ""), **({"story": self.stories[i]} if i in self.stories else {})}
                   for i, n in self.w.names.items()},
                  open(os.path.join(self.out, "people.json"), "w"), indent=1)

    # ---- main step
    def step(self):
        w, t, r = self.w, self.t, self.w.rng
        day_f = t / TICKS_PER_DAY
        hour = (t * DT / 3600) % 24
        night = hour < 6 or hour >= 20
        H_ = self.living()    # a mauled body lies where it fell until it rises
        Z_ = (w.state == ZOMBIE) & ~w.restrained              # a restrained corpse is tied up in a back room
        hi, zi = np.flatnonzero(H_), np.flatnonzero(Z_)

        # 1) Turning.
        turning = np.flatnonzero((w.state == INFECTED) & (w.turn_at <= t))
        # Quarantine at the base: when someone held there turns, the Guard puts them down.
        tied = turning[w.restrained[turning]]
        if len(tied):
            tb = w.where(tied)
            on_base = lambda b: (b >= 0) & np.array([w.kind[x] in MILITARY for x in b], bool)
            guard = on_base(w.where(np.flatnonzero((w.prof == "soldier") & (w.state == HUMAN)))).any()   # anyone left on the base
            held = tied[on_base(tb)] if guard else tied[:0]
            if len(held):
                w.state[held] = DEAD; w.died_tick[held] = t; w.restrained[held] = False
                for i in held:
                    self.emit("rifle", *w.pos[i])
                    self.log("quarantine_put_down", i, note="the Guard was waiting for it")
                turning = np.setdiff1d(turning, held)
        for i in turning:
            b = w.where(np.array([i]))[0]
            others = int(((w.where(hi) == b) & (hi != i)).sum()) if b >= 0 else 0
            self.log("turned", i, inside=w.plan["buildings"][b]["name"] or w.kind[b] if b >= 0 else "outside",
                     people_with_them=others, hid_bite=bool(w.hidden_bite[i])) if (i in w.names or others >= 5) else None
            self.once("first_turn", "first_turn", who=i)
            self.emit("scream", *w.pos[i])
            if others >= 5 and self.sirens < SC["max_sirens"] and day_f < 1.0:
                self.sirens += 1
                self.emit("siren", *w.pos[i], bld=-1)              # someone called 911; the cruisers come lit up
                self.log("sirens", note=f"police respond to {w.plan['buildings'][b]['name'] or w.kind[b]} with sirens") if b >= 0 else None
        for i in turning:
            same = hi[self._bld[hi] == self._bld[i]] if hasattr(self, "_bld") and self._bld[i] >= 0 else hi[:0]
            w.morale[same] = np.maximum(0, w.morale[same] - 0.15)
            # Watching a bitten person die and get up is how anyone learns what a bite means.
            near = hi[(np.linalg.norm(w.pos[hi] - w.pos[i], axis=1) < 12) & (w.floor[hi] == w.floor[i])]
            new = near[~w.knows_bites[near]] if self.believing() else near[:0]     # in disbelief it looks like a fit, not death
            if len(new):
                w.knows_bites[new] = True
                self.once("learned_bites", "learned_bites", who=int(new[0]), witnesses=int(len(new)),
                          note="they watched a bitten person die and get up: the bite is what spreads it")
        w.state[turning] = ZOMBIE
        w.turned_tick[turning] = t
        w.died_tick[turning] = t
        if len(turning):
            H_ = self.living(); Z_ = (w.state == ZOMBIE) & ~w.restrained
            hi, zi = np.flatnonzero(H_), np.flatnonzero(Z_)

        # 2) Perception.
        self._bld = w.where(np.arange(w.n))               # everyone's building, once per tick
        self.update_floors(hi, zi)
        hb, zb = self._bld[hi], self._bld[zi]
        sight_h = SC["human_sight"]["night" if night else "day"]
        sight_z = SC["zombie_sight"]["night" if night else "day"]
        # One nearest-neighbour tree per side per tick, shared by every stage below.
        zt = cKDTree(w.pos[zi]) if len(zi) else None
        ht = cKDTree(w.pos[hi]) if len(hi) else None
        self._trees = (hi, ht, zi, zt)
        if zt is not None and len(hi):
            zd, zk = zt.query(w.pos[hi], k=1)
            # Line of sight approximation: same space (both outside, or same building), or within 6 m (windows).
            same = (hb == zb[zk])
            vis = (zd < sight_h) & (same | (zd < 6)) & (w.floor[hi] == w.floor[zi[zk]])
        else:
            zd = np.full(len(hi), np.inf); zk = np.zeros(len(hi), int); vis = np.zeros(len(hi), bool)
        newly = hi[vis & (w.aware[hi] < 2)]
        for i in newly:
            if i in w.names:
                self.log("saw_the_dead", i, distance_m=round(float(zd[np.searchsorted(hi, i)]), 1))
        w.aware[hi[vis]] = 2
        w.seen_ticks[hi[vis]] += 1
        if self.believing():
            w.understands[hi[w.seen_ticks[hi] > SC["understand_seen_s"] / DT]] = True

        # 3) Noise: hearing spreads awareness; the dead pick a goal.
        self.ambient_sounds(hour, int(day_f) + 1, hi)
        if len(hi) and t % 2 == 0:
            S, ex = self.hearing(w.pos[hi], hb, night)
            if S is not None:
                alarm = SOUND_ARR[S[:, 5].astype(int), 3]
                felt = np.where(ex > 0, alarm[None, :] * np.minimum(1.0, ex / 20.0), 0.0).max(1)
                # Each sound gets about one chance to alarm someone (spread over its length): a siren that runs
                # for five minutes is one siren, not seventy-five. Most people dismiss one bang.
                per_check = alarm * 4.0 / np.maximum(4.0, SOUND_ARR[S[:, 5].astype(int), 1]) * SC["hear_alarm_chance"]
                rate = np.where(ex > 0, per_check[None, :] * np.minimum(1.0, ex / 20.0), 0.0).max(1)
                rate = np.where(w.action[hi] == A["sleep"], rate * 0.3, rate)
                up = hi[(rate > 0) & (w.aware[hi] == 0) & (r.random(len(hi)) < rate)]
                w.aware[up] = 1
                w.fear[hi] = np.clip(w.fear[hi] + felt * 0.03 * (w.aware[hi] > 0), 0, 1)
                nm = np.zeros(w.n, bool); nm[list(w.names)] = True
                named_mask = nm[hi]
                for j in np.flatnonzero((felt > 0.25) & named_mask):
                    i = hi[j]
                    k = int(np.argmax(np.where(ex[j] > 0, alarm * ex[j], -1)))
                    kind = list(SOUND)[int(S[k, 5])]
                    dist = float(np.linalg.norm(w.pos[i] - S[k, :2]))
                    self.once(f"heard{i}{kind}", "heard", who=i, sound=kind, distance_m=round(dist))
        if len(zi):
            self.zombie_goals(zi, zb, night, hi, ht)

        # 4) Information: households phone each other, people talk, the broadcast on day 2.
        if t % (TICKS_PER_MIN * 5) == 0 and len(hi):
            awake = w.action[hi] != A["sleep"]
            aware_hh = np.unique(w.household[hi[(w.aware[hi] > 0) & awake]])        # someone awake makes the call
            told = hi[np.isin(w.household[hi], aware_hh) & (w.aware[hi] == 0) & (r.random(len(hi)) < 0.5)]
            w.aware[told] = 1
            if ht is not None:
                pr = ht.query_pairs(3.0, output_type="ndarray")
                if len(pr):
                    ia, ib = hi[pr[:, 0]], hi[pr[:, 1]]
                    up_ = (w.action[ia] != A["sleep"]) & (w.action[ib] != A["sleep"])                 # sleepers don't chat
                    talk = (w.aware[ia] != w.aware[ib]) & up_ & (r.random(len(pr)) < 0.6)
                    lo = np.where(w.aware[ia] < w.aware[ib], ia, ib)[talk]
                    w.aware[lo] = np.maximum(w.aware[lo], 1)
                    share = (w.knows_east[ia] != w.knows_east[ib]) & (r.random(len(pr)) < 0.5)
                    w.knows_east[ia[share]] = True; w.knows_east[ib[share]] = True
                    tell = (w.knows_bites[ia] != w.knows_bites[ib]) & up_ & (r.random(len(pr)) < 0.5)
                    w.knows_bites[ia[tell]] = True; w.knows_bites[ib[tell]] = True
        self.broadcasts(hi, hb)

        # 5) Fear.
        if len(hi):
            threat = np.where(vis, np.clip(1 - zd / sight_h, 0, 1), 0)
            # Company within 6 m, counted to 6 (all fear uses): the 7 nearest, not every body in a packed block.
            nearby_h = np.isfinite(ht.query(w.pos[hi], k=7, distance_upper_bound=6.0)[0]).sum(1) - 1 if ht is not None else 0
            safe = (hb >= 0) & ~w.breached[np.maximum(hb, 0)]
            calm = np.where(w.understands[hi], 0.25, 0.1)          # a violent sick man scares less than the dead
            w.fear[hi] += threat * calm + (w.aware[hi] > 0) * 0.002 - 0.01 - safe * 0.01 - np.minimum(nearby_h, 6) * 0.003
            w.fear[hi] = np.clip(w.fear[hi], 0, 1)

        # 6) Decisions (staggered: each person every 5 ticks).
        due = hi[((hi + t) % 5 == 0) & ((w.aware[hi] > 0) | ((hi + t) % 60 == 0) | (t % 1800 < 5))]
        if len(due):
            self.decide(due, hi, hb, zd, zk, zi, vis, night, hour, day_f)

        # 7) Combat and bites.
        if len(zi) and len(hi):
            self.combat(hi, zi, zd, zk, vis, night)
            H_ = self.living(); Z_ = (w.state == ZOMBIE) & ~w.restrained
            hi2, zi2 = np.flatnonzero(H_), np.flatnonzero(Z_)
            if len(hi2) != len(hi) or len(zi2) != len(zi):      # someone died or was tied up: the lookup must match the lists again
                self._trees = (hi2, cKDTree(w.pos[hi2]) if len(hi2) else None, zi2, cKDTree(w.pos[zi2]) if len(zi2) else None)
            hi, zi = hi2, zi2

        # 8) Movement. (Sprinting people make noise the dead can hear.)
        if t % 15 == 0 and len(hi):
            loud = hi[np.isin(w.action[hi], [A["flee"], A["evacuate"]])][:30]
            if len(loud):
                for i in loud:
                    self.emit("running", *w.pos[i], log=False)
        self.move(hi, zi, night)
        self.traffic(hi, zi)

        # 9) Doors: bashing, barricading, closing.
        self.doors(hi, zi)

        # 9b) Animals (every 5 ticks).
        if t % 5 == 0 and len(w.an_kind):
            self.animals(hi, zi)

        # 10) Food, hunger, stamina.
        if t % (TICKS_PER_MIN * 60) == 0:
            self.eat(hi)
            self.supplies_hour(hi)
            self.social(hi)
            self.county_hour(hi)

        # 11) Bookkeeping.
        if t % TICKS_PER_MIN == 0:
            self.fetch_water_check(hi)
            self.shop_check(hi)
            self.deliver(hi)
            c = np.bincount(w.state, minlength=4)
            hb2 = w.where(hi) if len(hi) else np.zeros(0)
            east = int((w.pos[hi, 0] > w.plan["river"][1]).sum())
            d, tm = self.clock()
            barr = int((w.door_hp > w.door_max * 1.5).sum())
            self.stats.write(f"{t},{d},{hour:.3f},{c[0]},{c[1]},{c[2]},{c[3]},{int((w.aware > 0).sum())},"
                             f"{int((hb2 >= 0).sum())},{east},{barr},{','.join(map(str, self.county_totals()))},"
                             f"{int((w.thirst[hi] >= 1).sum())},{int((w.sick[hi] > 0).sum())},{int(t < w.t_power)},{int(self.taps_on())}\n")
            if c[0] + c[1] == 0:
                self.once("end", "end", note="no one left alive")
        if t % TICKS_PER_DAY == TICKS_PER_DAY - 1:
            c = np.bincount(w.state, minlength=4)
            self.log("day_end", alive=int(c[0] + c[1]), zombie=int(c[2]), dead=int(c[3]),
                     east_side=int((w.pos[H_.nonzero()[0], 0] > w.plan["river"][1]).sum()))
        self.t += 1

    # ---- animals
    def animals(self, hi, zi):
        w, t, r = self.w, self.t, self.w.rng
        al = np.flatnonzero(w.an_alive)
        for a in al:
            k = w.an_kind[a]
            if k == 0:
                o = w.an_owner[a]
                if o >= 0 and w.state[o] <= INFECTED:
                    tgt = w.pos[o] + r.normal(0, 1.2, 2)
                    d = tgt - w.an_pos[a]
                    w.an_pos[a] += d * min(1.0, 2.5 * 5 * DT / (np.linalg.norm(d) + 1e-6)) * 0.5
                else:
                    w.an_pos[a] += r.normal(0, 1.0, 2)
            else:
                x, y, pw, ph = w.an_pen[a]
                w.an_pos[a] += r.normal(0, 0.15 if k == 1 else 0.3, 2)
                w.an_pos[a] = np.clip(w.an_pos[a], [x, y], [x + pw, y + ph])
        dogs = al[w.an_kind[al] == 0]
        if len(dogs) and len(zi):
            zt = self._trees[3]
            d, k = zt.query(w.an_pos[dogs], k=1)
            for j, a in enumerate(dogs):
                if d[j] < 18:
                    # The dog barks: the family wakes up -- and so does every corpse within earshot.
                    self.emit("dog_bark", *w.an_pos[a])
                    o = w.an_owner[a]
                    if o >= 0 and w.state[o] == HUMAN:
                        if w.aware[o] < 2:
                            w.aware[o] = max(w.aware[o], 1)
                            if o in w.names:
                                self.log("dog_barked", o, note="the dog smelled it first")
                if d[j] < 1.0:
                    z = zi[k[j]]
                    if r.random() < 0.25:
                        w.busy_until[z] = self.t + int(r.uniform(20, 60) / DT)     # a dog can't ruin a brain: it holds one off
                        self.log("dog_fought", o if (o := w.an_owner[a]) >= 0 else None, result="held one off")
                    else:
                        w.an_alive[a] = False
                        self.log("dog_died", o if (o := w.an_owner[a]) >= 0 else None)

    # ---- the dead
    def zombie_goals(self, zi, zb, night, hi, ht):
        w, t, r = self.w, self.t, self.w.rng
        expired = w.zgoal_until[zi] < t
        # Hearing: loudest recent sound in range (muffled by walls if the source is indoors).
        S, ex = self.hearing(w.pos[zi], zb, night) if t % 2 == 0 else (None, None)
        if S is not None:
            interest = SOUND_ARR[S[:, 5].astype(int), 2]
            score = np.where(ex > 0, ex * interest[None, :] + S[None, :, 3] * 1e-5, -1)    # loudest-that-matters wins
            best = score.argmax(1)
            hears = score[np.arange(len(zi)), best] > 0
            # A louder new sound pulls them off an old goal; otherwise they finish what they started.
            sel = hears & (expired | (score[np.arange(len(zi)), best] > 12) | (r.random(len(zi)) < 0.1))
            w.zgoal[zi[sel]] = S[best[sel], :2]
            w.zgoal_until[zi[sel]] = t + np.minimum(S[best[sel], 4] + 5 * TICKS_PER_MIN, 30 * TICKS_PER_MIN).astype(np.int64)
        # Bodies in the street bump parked cars now and then: car alarms.
        out_z = zi[(zb < 0)]
        if len(out_z) and r.random() < len(out_z) * 4e-6:
            q = out_z[int(r.integers(len(out_z)))]
            self.emit("car_alarm", *w.pos[q], bld=-1)
        # Lit windows at night pull from 50 m.
        if night and w.lit.any():
            lx = np.asarray(w.anchor, np.float32)[np.flatnonzero(w.lit)]
            look = np.flatnonzero((w.zgoal_until[zi] < t) & (r.random(len(zi)) < 0.05))     # only the idle few who look up
            if len(look):
                d, k = cKDTree(lx).query(w.pos[zi[look]], k=1)
                sel = zi[look[d < 50]]
                w.zgoal[sel] = lx[k[d < 50]]
                w.zgoal_until[sel] = t + 20 * TICKS_PER_MIN
        # Herding: idle dead follow a neighbour that is going somewhere.
        idle = np.flatnonzero(w.zgoal_until[zi] < t)
        if len(idle) and len(zi) > 1:
            zt = self._trees[3]
            js = idle[r.random(len(idle)) < 0.1]
            for j, nb in zip(js, zt.query_ball_point(w.pos[zi[js]], 15.0, return_sorted=True) if len(js) else ()):
                nb = np.asarray(nb, np.int64)
                busy = nb[w.zgoal_until[zi[nb]] >= t]
                if len(busy):
                    k = busy[int(r.integers(len(busy)))]
                    w.zgoal[zi[j]] = w.zgoal[zi[k]]
                    w.zgoal_until[zi[j]] = w.zgoal_until[zi[k]]

    # ---- the living: utility scoring
    def decide(self, due, hi, hb, zd, zk, zi, vis, night, hour, day_f):
        w, t, r = self.w, self.t, self.w.rng
        pos_in_hi = np.searchsorted(hi, due)
        b_now = hb[pos_in_hi]
        d_z = zd[pos_in_hi]
        seen = vis[pos_in_hi]
        weak = self.weak(due)                                                  # hungry, thirsty, sick
        nerve = np.clip(w.nerve[due] - w.fatigue[due] * 3 + (w.morale[due] - 0.5) * 2 - (1 - weak) * 4, 1, 10) / 10   # tired, low-morale, weak people crack
        fit, skill = w.fitness[due] * (1 - w.injury[due] * 0.5) * weak / 10, w.skill[due] / 10
        emp, lead = w.empathy[due] / 10, w.lead[due] / 10
        # Training: soldiers, police, veterans and hunters feel it, but it doesn't run them.
        trained = np.isin(w.prof[due], ["soldier", "police", "veteran", "hunter"])
        fear = w.fear[due] * np.where(trained, SC["trained_fear"], 1.0)
        aware = w.aware[due]
        n_zclose = np.zeros(len(due))
        if len(zi):
            zt = self._trees[3]
            n_zclose = zt.query_ball_point(w.pos[due], 10.0, return_length=True)
        gunpower = w.gun[due] & (w.ammo[due] > 0)
        in_bld = b_now >= 0
        home_here = b_now == w.home[due]
        # The dead are in here with us (same building, same floor, in sight): staying put is no longer shelter.
        # (Close by: one corpse at the far end of a fenced base is not "in the room".)
        dead_inside = seen & in_bld & (self._bld[zi[zk[pos_in_hi]]] == b_now) & (d_z < SC["dead_inside_m"]) if len(zi) else np.zeros(len(due), bool)
        # Family elsewhere?
        hh = w.household[due]
        # Family elsewhere? A household is split if its living members are in different places.
        alive = np.flatnonzero(w.state <= INFECTED)
        nh = int(w.household.max()) + 1
        mn = np.full(nh, 10 ** 9); mx = np.full(nh, -10 ** 9)
        np.minimum.at(mn, w.household[alive], self._bld[alive])
        np.maximum.at(mx, w.household[alive], self._bld[alive])
        fam_missing = (aware > 0) & (mn[hh] != mx[hh])
        fam_target = np.where(fam_missing, w.home[due], -1)                # meet at home
        food_here = np.where(in_bld, w.food[np.maximum(b_now, 0)], 0)
        occ_now = np.bincount(self._bld[hi][self._bld[hi] >= 0], minlength=w.nB)         # people outside are in no building
        dry = ~self.taps_on() & ~(w.well & self.powered(occ_now > 0))[np.maximum(b_now, 0)]       # no tap or working well here
        water_here = np.where(in_bld, w.water_l[np.maximum(b_now, 0)] / np.maximum(1, occ_now[np.maximum(b_now, 0)]), 0)
        thirsty = dry & (w.thirst[due] > 0.3) & (water_here < 1)
        hungry = w.hunger[due]
        east = w.pos[due, 0] > w.plan["river"][1]
        panic_th = 0.35 + nerve * 0.5

        U = np.full((len(due), len(ACTIONS)), -1.0)
        sleepy = (hour >= 23) | (hour < 6.5)
        und = w.understands[due]
        # Rumour-only people are skeptical: most carry on with their day.
        U[:, A["routine"]] = np.where(aware == 0, 1.0, np.where((aware == 1) & ~und, 0.3, 0.1))
        U[:, A["sleep"]] = np.where(sleepy & (aware == 0), 1.5, np.where(sleepy & in_bld & ~seen, 0.4 + (1 - fear) * 0.3, -1))
        U[:, A["flee"]] = np.where(seen & (und | (fear > 0.5) | (dead_inside & und)),
                                   fear * 1.4 + (n_zclose > 2) * 0.4 - gunpower * 0.4 + (dead_inside & und) * SC["flee_dead_inside"], -1)
        armed = gunpower | w.weapon[due] | (w.skill[due] >= 6)
        fight_ok = seen & armed & (d_z < 25) & ((d_z < 8) | gunpower) & (n_zclose <= 1 + gunpower * 6 + skill * 3 + w.weapon[due] * 1)
        U[:, A["fight"]] = np.where(fight_ok & und, nerve * 0.6 + skill * 0.6 + gunpower * 0.6 - fear * 0.6, -1)
        # Before anyone understands, a staggering bleeding person gets help, not a bullet.
        U[:, A["help"]] = np.where(seen & ~und & (d_z < 20), 0.4 + emp * 0.8 - fear * 0.5, -1)
        # Anyone who has heard something stays in (or gets in): shelter at home is the default once warned.
        U[:, A["shelter"]] = np.where(aware > 0, 0.35 + fear * 1.0 + und * 0.4 - dead_inside * 1.5, -1)
        U[:, A["barricade"]] = np.where((und | (aware == 2)) & in_bld & (w.door_hp[self.bld_door(b_now)] < w.door_max[self.bld_door(b_now)] * 3),
                                         0.45 + nerve * 0.4 - seen * 0.3, -1)
        # A rumour makes people phone their family, not cross town; seeing it (or understanding it) sends them out.
        cert = np.where((aware == 2) | und, 1.0, SC["rumour_certainty"])
        U[:, A["gather"]] = np.where(fam_missing & (aware > 0), (0.5 + emp * 0.7 - fear * 0.4) * cert, -1)
        # Supply runs: in a group, only the capable few go out; everyone else rations and waits.
        forager = ((nerve + fit) / 2 >= SC["forager_min"]) | ~in_bld | (occ_now[np.maximum(b_now, 0)] <= 4)
        U[:, A["scavenge"]] = np.where((aware > 0) & (((food_here < 1) & (hungry > 0.5)) | thirsty) & forager,
                                       0.3 + hungry * 0.25 + thirsty * w.thirst[due] * 0.3 + nerve * 0.3 + night * skill * 0.3, -1)
        # Panic buying, days 1-3: on the rumour, each household's errand-runner goes to an open shop and queues.
        # Not with the dead in sight, and not once home holds 10 days per person.
        need = w.food[w.home[due]] < 10 * w.hh_size[w.household[due]]
        if day_f < SC["supplies"]["stock_up_days"] and self.open_shops().any():
            U[:, A["stock_up"]] = np.where((aware > 0) & w.runner[due] & need & ~seen & (w.state[due] == HUMAN),
                                           0.7 + (aware == 2) * 0.2 - fear * 0.6, -1)
        # No water in any building nearby: carry jugs to the river (night favours the skilled, like any run).
        U[:, A["fetch_water"]] = np.where((aware > 0) & thirsty & forager, 0.25 + w.thirst[due] * 0.4 + nerve * 0.2 + night * skill * 0.2, -1)
        U[:, A["evacuate"]] = np.where(w.knows_east[due] & ~east & (aware > 0), (0.5 + lead * 0.4 + fear * 0.3 - fam_missing * 0.4) * cert, -1)
        U[:, A["hide"]] = np.where(in_bld & (aware > 0) & (n_zclose > 0), (1 - nerve) * 0.8 + fear * 0.4, -1)
        U[:, A["frozen"]] = np.where(seen & (fear > panic_th), (fear - panic_th) * 3 * (1 - nerve), -1)
        cop = np.isin(due, np.flatnonzero((w.home == w.kind.index("police"))))
        U[:, A["block_bridge"]] = np.where(cop & (aware > 0) & (w.state[due] == HUMAN) & (day_f > 0.4), 0.9 + nerve * 0.3, -1)
        # Preppers have waited years for this: at the first rumour they go below and seal the door.
        prep = w.prepper[due] & (aware > 0)
        U[:, A["shelter"]] = np.where(prep, 2.5, U[:, A["shelter"]])
        # Soldiers: hold the base; from day 2 a detachment deploys to the bridges.
        sold = w.prof[due] == "soldier"
        U[:, A["block_bridge"]] = np.where(sold & (aware > 0) & (day_f > 1.2) & (due % 3 == 0), 1.4, U[:, A["block_bridge"]])
        U[:, A["fight"]] = np.where(sold & seen, U[:, A["fight"]] + 0.6, U[:, A["fight"]])
        carrying = (w.carry_food[due] + w.carry_water[due]) > 0       # loaded up: take it home first
        U[:, A["shelter"]] = np.where(carrying, np.maximum(U[:, A["shelter"]], 2.0), U[:, A["shelter"]])
        U += r.normal(0, 0.05, U.shape)                     # people aren't perfectly rational
        # Commitment: once decided, people stick with it ~90 s; only panic (flee/frozen) interrupts.
        committed = w.commit_until[due] > t
        best = U.argmax(1)
        keep = committed & ~np.isin(best, [A["flee"], A["frozen"]])
        U[keep] = -5
        U[keep, w.action[due][keep]] = 5
        # Followers mostly do what their group leader does.
        choice = U.argmax(1)
        led = w.leader[due] >= 0
        alive_now = self.living()
        for j in np.flatnonzero(led):
            L = w.leader[due[j]]
            own_best = U[j].max()
            if alive_now[L] and choice[j] not in (A["flee"], A["fight"], A["frozen"], A["block_bridge"])                     and own_best < 0.9 and w.action[L] != A["block_bridge"] and r.random() < w.trust[due[j]] / 10:
                choice[j] = w.action[L]
                w.target[due[j]] = w.target[L]
        changed = choice != w.action[due]
        for j in np.flatnonzero(changed):
            i = due[j]
            key = (int(i), int(choice[j]))
            if i in w.names and choice[j] not in (A["routine"], A["sleep"]) and t - self.last_logged.get(key, -10 ** 9) > 20 * TICKS_PER_MIN:
                self.last_logged[key] = t
                self.log("decision", i, action=ACTIONS[choice[j]], why=self.why(i, choice[j], fear[j], d_z[j], n_zclose[j], food_here[j], fam_missing[j]))
        w.commit_until[due[changed]] = t + 45
        w.action[due] = choice
        # Targets.
        sh = due[(choice == A["shelter"]) & (w.bunker_of[due] < 0) & ~carrying]
        shelter_of = dict(zip(sh.tolist(), self.best_shelter(sh).tolist())) if len(sh) else {}
        for j, i in enumerate(due):
            a = choice[j]
            if a in (A["routine"], A["sleep"]):
                if a == A["routine"] and 8 <= hour < 16 and w.work[i] >= 0:
                    w.target[i] = w.work[i]
                else:
                    w.target[i] = w.home[i]
            elif a == A["shelter"]:
                w.target[i] = w.home[i] if carrying[j] else w.bunker_of[i] if w.bunker_of[i] >= 0 else shelter_of[int(i)]
                if w.prepper[i] and i in w.names:
                    self.once(f"prep{i}", "prepper_went_below", who=i)
            elif a == A["gather"]:
                w.target[i] = fam_target[j] if fam_target[j] >= 0 else w.home[i]
            elif a == A["scavenge"]:
                w.target[i] = self.nearest_food(i)
            elif a == A["fetch_water"]:
                w.target[i] = self.nearest_river(i)
            elif a == A["stock_up"]:
                w.target[i] = self.nearest_shop(i)
            elif a == A["evacuate"]:
                w.target[i] = w.T_EVAC + int(np.argmin([abs(w.pos[i, 1] - y) for _, y in w.bridge_mid]))
            elif a == A["block_bridge"]:
                w.target[i] = w.T_BRIDGE + int(t // TICKS_PER_DAY) % len(w.bridge_mid) if i % 2 else w.T_BRIDGE
            elif a in (A["barricade"], A["hide"]) and b_now[j] >= 0:
                w.target[i] = b_now[j]
        # Leaders recruit nearby aware people without a group.
        leaders = due[(w.lead[due] >= 7) & (aware > 0) & (w.state[due] == HUMAN)]
        if len(leaders):
            ht = self._trees[1]
            for L in leaders:
                for k in ht.query_ball_point(w.pos[L], 8.0):
                    p = hi[k]
                    if p != L and w.leader[p] < 0 and w.lead[p] < w.lead[L] and w.aware[p] > 0 and self._bld[p] == self._bld[L] and r.random() < 0.3:
                        w.leader[p] = L
                        w.trust[p] = SC["trust_start"] + SC["trust_family_bonus"] * (w.household[p] == w.household[L]) + (w.lead[L] - 5) * 0.3
                        if p in w.names:
                            self.log("joined_group", p, leader=w.names.get(int(L), f"#{int(L)}"))
        # Lights: unaware people light their homes at night; the careful ones go dark.
        b_lit = b_now[(b_now >= 0)]
        careful = (aware > 0) & (skill + nerve > 1.0) & (day_f > 1.5)
        w.lit[b_now[(b_now >= 0) & ~careful]] = night
        if self.t >= w.t_power:                                  # no grid: only generators and cooking fires give light
            w.lit &= (w.gen & (w.fuel > 0)) | w.boiling
        w.lit[b_now[(b_now >= 0) & careful]] = False

    def why(self, i, a, fear, dz, nz, food, fam):
        w = self.w
        n = ACTIONS[a]
        if n == "flee":
            return f"{int(nz)} of the dead within 10 m, fear {fear:.2f}, nerve {int(w.nerve[i])}"
        if n == "fight":
            return f"nearest {dz:.0f} m away, {'armed (' + str(int(w.ammo[i])) + ' rounds)' if w.gun[i] else 'unarmed'}, skill {int(w.skill[i])}, nerve {int(w.nerve[i])}"
        if n == "gather":
            return "family is somewhere else"
        if n == "scavenge":
            return f"{food:.1f} days of food left here, {w.hunger[i]:.1f} days hungry"
        if n == "barricade":
            return "the door won't hold as it is"
        if n == "frozen":
            return f"fear {fear:.2f} past what nerve {int(w.nerve[i])} can carry"
        if n == "evacuate":
            return "heard the dead can't cross the river"
        if n == "shelter":
            return f"outside and afraid (fear {fear:.2f})"
        if n == "hide":
            return "the dead are close; staying quiet"
        if n == "block_bridge":
            return "orders: hold the bridge"
        return ""

    def bld_door(self, b):
        """Front door index of each building in b (-1 safe -> door 0)."""
        if not hasattr(self, "_front"):
            self._front = np.zeros(self.w.nB, np.int64)
            for k, bb in enumerate(self.w.door_bld):
                if bb >= 0 and self._front[bb] == 0:
                    self._front[bb] = k
        return self._front[np.maximum(b, 0)]

    def best_shelter(self, idx):
        """Where each person in idx should shelter: near, a strong door, not broken into, home preferred.
        All at once (one call per tick, not one per person: this was the hottest code in a busy hour)."""
        w = self.w
        c = w.cell(w.pos[idx])
        dist = w.field[:w.nB, c[:, 0] * w.Hd + c[:, 1]]                        # buildings x people
        hp = w.door_hp[self.bld_door(np.arange(w.nB))]
        home = np.arange(w.nB)[:, None] == w.home[idx][None, :]
        score = -dist / 60 + (np.minimum(hp, 400) / 200)[:, None] - (w.breached * 3)[:, None] + home * 1.0
        if not hasattr(self, "_secret"):                       # bunkers are secret; the base is miles off and fenced
            self._secret = np.array([k in ("bunker", "compound", "armory", "barracks", "hq", "motorpool") for k in w.kind])
        score[self._secret[:, None] & ~home] = -1e9
        day = 7 <= (self.t % TICKS_PER_DAY) / TPH < 19                  # nobody crosses the county in the dark
        kb = w.knows_base[idx] & (day | (w.target[idx] == self.hq))     # already on the way: keep going
        if kb.any():
            score[self.hq, kb] = SC["base_bonus"] - dist[self.hq, kb] / 400       # 1 km away still beats a weak house
        return score.argmax(0)

    def nearest_food(self, i):
        w = self.w
        here = w.cell(w.pos[i:i + 1])[0]
        dist = w.field[:w.nB, here[0] * w.Hd + here[1]]
        thirsty = not self.taps_on() and w.thirst[i] > 0.3
        has = (w.food > 5) | (thirsty & (w.water_l > 30))                     # what this person is short of
        score = np.where(has, -dist / 100 + np.log1p(w.food + thirsty * w.water_l) / 5 - w.breached * 2, -1e9)
        score[w.home[i]] = -1e9                                                # not home: that's where it ran out
        return int(np.argmax(score))

    def update_floors(self, hi, zi):
        """Storeys in a 2D world: outside or in a one-storey building everyone is on the ground; residents at
        home are on their own floor; visitors stay in the lobby. The dead keep their floor and climb the
        stairs toward the living in the same building, about a floor every three minutes."""
        w, t, r, bl = self.w, self.t, self.w.rng, self._bld
        multi = (bl >= 0) & (w.nfl[np.maximum(bl, 0)] > 1)
        w.floor[~multi] = 0
        hum = np.zeros(w.n, bool); hum[hi] = True
        at_home = hum & multi & (bl == w.home)
        w.floor[at_home] = w.home_floor[at_home]
        w.floor[hum & multi & ~at_home] = 0
        if t % 45 or not len(zi) or not len(hi):
            return
        zm = zi[multi[zi]]
        for b in np.unique(bl[zm]):
            fl_h = w.floor[hi[bl[hi] == b]]
            if not len(fl_h):
                continue
            for z in zm[bl[zm] == b]:
                if (fl_h == w.floor[z]).any() or r.random() < 0.5:
                    continue
                goal = fl_h[np.argmin(np.abs(fl_h.astype(int) - int(w.floor[z])))]
                w.floor[z] += np.sign(int(goal) - int(w.floor[z]))

    # ---- fighting
    def combat(self, hi, zi, zd, zk, vis, night):
        w, t, r = self.w, self.t, self.w.rng
        # Guns: shooters fire at the nearest visible dead within range.
        rng_m = 12 if night else 28
        quiet = w.weapon[hi] & w.understands[hi] & (zd < 2.5) & (w.skill[hi] >= 5)      # learned: guns bring more of them
        shooters = np.flatnonzero((w.action[hi] == A["fight"]) & w.understands[hi] & w.gun[hi] & (w.ammo[hi] > 0) & vis & (zd < rng_m) & ~quiet)
        for j in shooters:
            i, z = hi[j], zi[zk[j]]
            if w.state[z] != ZOMBIE:
                continue
            w.ammo[i] -= 1
            pr_ = w.prof[i]
            self.emit("rifle" if pr_ in ("soldier", "hunter", "veteran") or w.prepper[i] else "shotgun" if pr_ == "farmer" else "pistol", *w.pos[i])
            self.once("first_shot", "first_gunshot", who=i)
            if r.random() < 0.2 + w.skill[i] * 0.06 - night * 0.1:
                w.state[z] = DEAD
                w.kills[i] += 1
                if i in w.names:
                    self.log("killed_zombie", i, weapon="gun", kills=int(w.kills[i]), ammo_left=int(w.ammo[i]))
        # Grapples: the dead within 0.8 m hold on.
        # A zombie busy feeding on someone grabs nobody else (that is what gives a room time to run).
        close = ((zd < 0.8) & (w.busy_until[zi[zk]] < t) & (w.floor[hi] == w.floor[zi[zk]]) & (w.in_car[hi] < 0)
                 & (w.state[zi[zk]] == ZOMBIE)) if len(zi) else zd < 0.8         # not one that was just shot
        fed = set()
        for j in np.flatnonzero(close):
            i = hi[j]
            if w.state[zi[zk[j]]] != ZOMBIE:                 # put down earlier in this loop
                continue
            held_by = int(self._trees[3].query_ball_point(w.pos[i], 1.0, return_length=True))
            # Only people who understand what this is try to kill it; the rest try to hold it off.
            near_h = hi[self._trees[1].query_ball_point(w.pos[i], 2.0)]
            helpers = int((np.isin(w.action[near_h], [A["fight"], A["help"]]) & w.understands[near_h] & (near_h != i)).sum())
            # Melee: fighters (and helpers) can put it down.
            if (w.action[i] == A["fight"] and w.understands[i]) or helpers > 0:
                if r.random() < 0.06 + w.skill[i] * 0.03 + w.weapon[i] * 0.15 + w.fitness[i] * 0.01 + helpers * 0.12:
                    z = zi[zk[j]]
                    if w.state[z] == ZOMBIE:
                        w.state[z] = DEAD
                        w.kills[i] += 1
                        if i in w.names:
                            self.log("killed_zombie", i, weapon="hands/tools", kills=int(w.kills[i]), helpers=helpers)
                        continue
            E = SC["escape"]
            escape = E["base"] + w.fitness[i] * self.weak(np.array([i]))[0] * E["fitness"] + w.stamina[i] * E["stamina"] - (held_by - 1) * E["per_extra_holder"] + helpers * E["per_helper"]
            if r.random() < escape:
                w.grappled[i] = 0
                w.close_calls[i] += 1
                w.injury[i] = min(1.0, w.injury[i] + SC["injury_per_escape"] * r.random())
                L = w.leader[i]
                if L >= 0 and helpers and np.linalg.norm(w.pos[L] - w.pos[i]) < 2.5:
                    w.trust[i] = min(10, w.trust[i] + SC["trust_saved_by_leader"])
                self.nudge(i, w.pos[i] + (w.pos[i] - w.pos[zi[zk[j]]]) * 0.4)        # shove free
                w.fear[i] = min(1, w.fear[i] + 0.2)
                continue
            z = int(zi[zk[j]])
            if z in fed:                                   # it already bit someone this tick
                continue
            w.grappled[i] += 1
            if w.grappled[i] < SC["bite_after_ticks"]:
                continue
            w.grappled[i] = 0
            fed.add(z)
            w.busy_until[z] = t + int(r.uniform(*SC["feed_seconds"]) / DT)
            if held_by >= SC["maul_holders"] and r.random() < SC["maul_chance"] and w.bite_site[i] != "mauled":
                w.state[i] = INFECTED                                  # mauled; the body will get up
                w.turn_at[i] = t + int(r.uniform(10, 60) * TICKS_PER_MIN)
                w.bite_site[i] = "mauled"
                if i in w.names:
                    self.log("mauled", i, by=held_by)
                self.emit("scream", *w.pos[i])
                continue
            if w.state[i] == INFECTED:
                continue
            site = r.choice(["neck", "shoulder", "forearm", "hand", "leg"], p=[0.15, 0.2, 0.3, 0.2, 0.15])
            # A medic who understands, close by, can take a bitten hand/arm/leg before it spreads.
            if site in ("hand", "forearm", "leg"):
                med = np.flatnonzero((np.linalg.norm(w.pos - w.pos[i], axis=1) < 4) & (w.medic >= 7) & w.knows_bites & self.believing()
                                     & (w.state == HUMAN) & (np.arange(w.n) != i) & (w.busy_until < t))
                if len(med) and r.random() < SC["amputation_base"] + w.medic[med].max() * 0.03:
                    m = int(med[np.argmax(w.medic[med])])
                    w.busy_until[m] = t + int(SC["medic_busy_min"] * TICKS_PER_MIN)     # one patient at a time
                    w.fear[i] = 1.0
                    self.emit("scream", *w.pos[i])
                    lived = r.random() >= SC["amputation_death"] * (1.3 - w.medic[m] / 10)   # blood loss, shock
                    if lived:
                        w.fitness[i] = max(1, w.fitness[i] - 3)
                        w.injury[i] = 1.0
                    else:                                  # died of shock: the body gets up next tick (only the head keeps them down)
                        self.dies(i)
                    self.log("amputation", i, site=str(site), by=w.names.get(m, f"#{m}"), medic_skill=int(w.medic[m]),
                             survived=bool(lived))
                    continue
            hours = SC["turn_hours"][site]
            w.state[i] = INFECTED
            w.bitten_tick[i] = t
            w.bite_site[i] = site
            w.turn_at[i] = t + int(r.uniform(*hours) * 3600 / DT)
            w.hidden_bite[i] = bool(w.knows_bites[i]) and w.honesty[i] < 5 and r.random() < 0.7
            if not w.hidden_bite[i] and w.empathy[i] >= 7 and w.knows_bites[i] and site != "neck" and r.random() < 0.5:
                w.action[i] = A["evacuate"]; w.commit_until[i] = t + 10 ** 9; w.leader[i] = -1
                w.target[i] = w.T_EVAC
                self.log("walked_away", i, note="bitten; leaves so the others won't have to decide")
            self.emit("scream", *w.pos[i])     # a scream
            near = np.flatnonzero(np.linalg.norm(w.pos - w.pos[i], axis=1) < 15)
            if self.believing():
                w.understands[near] = True
            w.aware[near] = 2
            self.once("first_bite", "first_witnessed_bite", who=i, witnesses=int(len(near) - 1))
            hb_ = w.where(np.array([i]))[0]
            if hb_ >= 0 and w.kind[hb_] == "hospital" and "hosp_alarm" not in self.flags:
                self.flags.add("hosp_alarm")
                self.emit("fire_alarm", *w.door_xy[self.bld_door(np.array([hb_]))[0]], bld=-1)
                self.log("alarm", note="someone pulled the hospital fire alarm; the bells ring out across the street")
            if i in w.names:
                self.log("bitten", i, site=str(site), turns_in_h=round((w.turn_at[i] - t) * DT / 3600, 1),
                         hides_it=bool(w.hidden_bite[i]))

    # ---- movement
    def move(self, hi, zi, night):
        w, t, r = self.w, self.t, self.w.rng
        n = w.n
        desired = np.zeros((n, 2), np.float32)
        speed = np.zeros(n, np.float32)
        # The living: follow the navigation field to their target, or run directly away.
        if len(hi):
            a = w.action[hi]
            c = w.cell(w.pos[hi])
            nb_cells = c[:, None, :] + NB[None]
            nb_cells[..., 0] = np.clip(nb_cells[..., 0], 0, w.Wd - 1)
            nb_cells[..., 1] = np.clip(nb_cells[..., 1], 0, w.Hd - 1)
            flat = nb_cells[..., 0] * w.Hd + nb_cells[..., 1]
            tgt = w.target[hi]
            f_here = w.field[tgt, c[:, 0] * w.Hd + c[:, 1]]
            f_nb = w.field[tgt[:, None], flat]
            best = f_nb.argmin(1)
            go = nb_cells[np.arange(len(hi)), best] + 0.5 - w.pos[hi]
            arrived = f_here < 2.5
            stay = arrived | np.isin(a, [A["frozen"], A["hide"], A["barricade"], A["sleep"]])
            # Inside: drift gently around the room instead of standing in one spot.
            go = np.where(stay[:, None], r.normal(0, 0.3, go.shape), go)
            fleeing = a == A["flee"]
            fight = a == A["fight"]
            if len(zi):
                zt = self._trees[3]
                zd, zk = zt.query(w.pos[hi], k=1)
                away = w.pos[hi] - w.pos[zi[zk]]
                tow = -away
                # Flee toward shelter along the field, but never toward the nearest dead.
                dot = (go * away).sum(1)
                go = np.where((fleeing & (dot < 0))[:, None], away, go)
                helping = (a == A["help"]) & ~w.understands[hi]
                go = np.where(((fight & ~w.gun[hi]) | helping)[:, None] & (zd < 20)[:, None], tow, go)
            cg = w.car_goal[hi] >= 0                                                 # walking to the family car
            if cg.any():
                go[cg] = w.v_pos[w.car_goal[hi[cg]]] - w.pos[hi[cg]]
                stay = stay & ~cg
            # Settled inside: each person keeps their own spot in the main room, so a building's people spread out
            # instead of piling onto its centre point.
            settle = stay & (tgt < w.nB) & (self._bld[hi] == tgt)
            to_spot = np.zeros(len(hi), bool)
            if settle.any():
                k_ = np.flatnonzero(settle)
                ii, tb = hi[k_], tgt[k_]
                key = np.where((tb == w.home[ii]) & ~w.is_house[tb], w.household[ii], ii)          # a household shares its flat; in a house they spread
                rid = w.room_off[tb] + key % np.maximum(1, w.room_n[tb])
                rr = w.spot_rect[rid]
                spot = rr[:, :2] + rr[:, 2:] * np.stack([(ii * 0.6180339) % 1, (ii * 0.4142136 + 0.5) % 1], 1)
                inroom = np.all((w.pos[ii] >= rr[:, :2] - 0.6) & (w.pos[ii] <= rr[:, :2] + rr[:, 2:] + 0.6), axis=1)
                via = np.linalg.norm(w.spot_door[rid] - w.pos[ii], axis=1) < 0.7          # in the doorway: go on in
                to = np.where((inroom | via)[:, None], spot, w.spot_door[rid]) - w.pos[ii]
                far = np.linalg.norm(to, axis=1) > 1.0
                go[k_[far]] = to[far]
                to_spot[k_[far]] = True
            calm = stay & ~to_spot & ((zd > 25) if len(zi) else np.ones(len(hi), bool)) & (w.state[hi] == HUMAN) & (w.in_car[hi] < 0)
            norm = np.linalg.norm(go, axis=1, keepdims=True) + 1e-6
            go = go / norm
            base = np.clip(1.45 - np.maximum(0, w.years[hi] - 50) * 0.012 - (w.years[hi] < 8) * 0.4, 0.55, 1.45)
            sprint = (fleeing | fight | (a == A["evacuate"]) | (a == A["gather"])) & (w.stamina[hi] > 0.15)
            spd = np.where(sprint, 2.4 + w.fitness[hi] * 0.26 * self.weak(hi), base)
            spd = np.where(stay, np.where(to_spot, 0.9, 0.25), spd)
            spd = np.where(w.state[hi] == INFECTED, spd * 0.8, spd)                  # fever
            spd = spd * (1 - 0.5 * w.injury[hi]) * (1 - 0.25 * w.fatigue[hi])
            spd = np.where(w.restrained[hi], 0.0, spd)
            sleeping = a == A["sleep"]
            w.fatigue[hi] = np.clip(w.fatigue[hi] + np.where(sleeping, -DT / (SC["sleep_recovery_hours"] * 3600),
                                                             DT / (SC["fatigue_hours"] * 3600) * (1 + sprint)), 0, 1)
            spd = np.where(w.hunger[hi] > 3, spd * 0.7, spd)
            on_water = w.water[c[:, 0], c[:, 1]]
            spd = np.where(on_water, 0.5 + w.fitness[hi] * 0.05, spd)              # swimming
            w.stamina[hi] = np.clip(w.stamina[hi] - sprint * 0.012 * (1.6 - w.fitness[hi] / 10) - on_water * 0.006 + (~sprint) * 0.004, 0, 1)
            desired[hi] = go
            speed[hi] = spd
            # Someone who swims across with the dead behind them learns the dead won't follow.
            learn = hi[on_water & w.understands[hi] & ~w.knows_east[hi]]
            for i in learn:
                w.knows_east[i] = True
                if i in w.names:
                    self.log("learned_river", i, note="the dead stopped at the water")
        # The dead: toward their goal (or lunge at a visible person), else wander.
        if len(zi):
            g = w.zgoal[zi]
            has = ~np.isnan(g[:, 0]) & (w.zgoal_until[zi] >= t)
            go = np.where(has[:, None], g - w.pos[zi], r.normal(0, 1, (len(zi), 2)))
            spd = np.where(has, SC["zombie_speed"]["hunt"], SC["zombie_speed"]["wander"])
            if len(hi):
                ht = self._trees[1]
                hd, hk = ht.query(w.pos[zi], k=1)
                sight = SC["zombie_sight"]["night" if night else "day"]
                zb_ = self._bld[zi]; hb_ = self._bld[hi[hk]]
                los = (zb_ == hb_) | (hd < 3) | ((zb_ < 0) & (hb_ >= 0) & w.glassy[np.maximum(hb_, 0)] & (hd < sight))
                see = (hd < sight) & los & (w.floor[zi] == w.floor[hi[hk]])
                go = np.where(see[:, None], w.pos[hi[hk]] - w.pos[zi], go)
                spd = np.where(see, np.where(hd < 3, SC["zombie_speed"]["lunge"], SC["zombie_speed"]["chase"]), spd)
            spd = np.where(w.busy_until[zi] >= t, 0.0, spd)                           # feeding
            # A crowd can't walk into itself: with 5+ bodies within 0.6 m the dead shuffle and queue (real
            # crowds top out near 6-8 a square metre; without this a horde at a door packed to 60+).
            packed = np.isfinite(self._trees[3].query(w.pos[zi], k=6, distance_upper_bound=0.6)[0]).sum(1) - 1 >= 5
            spd = np.where(packed, spd * 0.2, spd)
            age_days = (t - w.turned_tick[zi]) * DT / 86400
            spd = spd * np.maximum(SC["rot_floor"], 1 - age_days / SC["rot_days"])     # they rot
            go = go / (np.linalg.norm(go, axis=1, keepdims=True) + 1e-6)
            desired[zi] = go
            speed[zi] = spd
        # Level of detail: settled, unthreatened people skip physics; idle dead (no goal, nobody in sight)
        # shuffle every 4th tick with 4x the step. Same rules, a fraction of the cost.
        hi_m = hi[~calm] if len(hi) else hi
        if len(zi):
            idle_z = ~has & ~(see if len(hi) else np.zeros(len(zi), bool))
            zi_m = zi[~idle_z | ((zi + t) % 4 == 0)]
            speed[zi[idle_z]] *= 4
        else:
            zi_m = zi
        w.vel[hi[calm] if len(hi) else hi] = 0
        moving = np.concatenate([hi_m, zi_m])
        w.vel[moving] = w.vel[moving] * 0.4 + desired[moving] * speed[moving, None] * 0.6
        new = w.pos[moving] + w.vel[moving] * DT
        # Bodies push apart -- against everyone, including the idle dead who skip this tick (else the
        # walking dead step into them and a horde packs to dozens a square metre). Only movers move.
        body = np.zeros(w.n, bool); body[hi] = True; body[zi] = True; body[moving] = False
        still = np.flatnonzero(body & (w.in_car < 0))
        allp = np.concatenate([new, w.pos[still]])
        pairs = cKDTree(allp).query_pairs(0.6, output_type="ndarray")
        if len(pairs):                              # a horde packs ~100k touching pairs: keep this lean
            a_, b_ = pairs[:, 0], pairs[:, 1]
            xs, ys = allp[:, 0], allp[:, 1]
            dx, dy = xs[a_] - xs[b_], ys[a_] - ys[b_]
            dist = np.sqrt(dx * dx + dy * dy) + np.float32(1e-6)
            f_ = (np.float32(0.6) - dist) * np.float32(0.5) / dist
            dx *= f_; dy *= f_
            ab = np.concatenate([a_, b_])                   # bincount: ~4x faster than np.add.at
            new[:, 0] += np.bincount(ab, np.concatenate([dx, -dx]), len(allp))[:len(new)].astype(np.float32)
            new[:, 1] += np.bincount(ab, np.concatenate([dy, -dy]), len(allp))[:len(new)].astype(np.float32)
        new = np.clip(new, 0.01, [w.Wd - 0.01, w.Hd - 0.01])
        sep = w.pos[moving] + (new - w.pos[moving] - w.vel[moving] * DT)        # the push alone, for bodies pressed to a wall
        # Walls, water (dead only), closed doors (dead only) and bunker doors (outsiders).
        # Every cell along the step is checked, not just the landing cell: a lunge (3 m) or sprint (10 m)
        # per 2 s tick would otherwise step clean over a 1 m wall or a shut door.
        is_z = w.state[moving] == ZOMBIE
        old = w.pos[moving]
        n_doors = len(w.door_cells) - len(w.gate_ids)
        res = old.copy()
        done = np.zeros(len(moving), bool)
        opened = np.full(len(moving), -1)          # last ordinary door each living person walked through
        hit = np.full(len(moving), -1)             # flat cell where each body's full move first hit a barrier
        walls_f, water_f, door_f = w.walls.ravel(), w.water.ravel(), w.door_id.ravel()
        for ci, cand in enumerate((new, np.c_[new[:, 0], old[:, 1]], np.c_[old[:, 0], new[:, 1]], sep)):   # full move, slide, else just make room
            todo = np.flatnonzero(~done)
            if not len(todo):
                break
            # Sample points under 1 m apart on each axis: no 1 m wall band can fall between two of them.
            k_all = np.maximum(1, np.ceil(np.abs(cand[todo] - old[todo]).max(1) / 0.9)).astype(np.int64)
            # Short steps and long ones (the few sprinting) apart: one sprinter mustn't pad every row to 12 samples.
            for idx, k in ((todo[k_all <= 3], k_all[k_all <= 3]), (todo[k_all > 3], k_all[k_all > 3])):
                if not len(idx):
                    continue
                o, step = old[idx], cand[idx] - old[idx]
                K = int(k.max())
                f = np.minimum(np.arange(1, K + 1)[None, :] / k[:, None], 1.0)          # past its own k, a row repeats the end
                pts = o[:, None, :] + step[:, None, :] * f[:, :, None]
                cf = (np.clip(pts[..., 0].astype(np.int64), 0, w.Wd - 1) * w.Hd
                      + np.clip(pts[..., 1].astype(np.int64), 0, w.Hd - 1))
                d2 = door_f[cf]
                dz = np.maximum(d2, 0)
                zz = is_z[idx][:, None]
                hp = w.door_hp[dz] > 0
                cl = (d2 >= 0) & (w.door_open[dz] < t) & hp
                lo = ~zz & (d2 >= 0) & (w.door_owner[dz] >= 0) & (w.home[moving[idx]][:, None] != w.door_owner[dz]) & hp
                bad = walls_f[cf] | (zz & (cl | water_f[cf])) | lo
                anyb = bad.any(1)
                first = bad.argmax(1)
                rows = np.arange(len(idx))
                if ci == 0:
                    hit[idx[anyb]] = cf[anyb, first[anyb]]
                if t % 30 == 0:
                    for jj in np.flatnonzero(anyb & lo[rows, first])[:3]:
                        i = moving[idx[jj]]
                        b_ = w.door_bld[d2[jj, first[jj]]]
                        self.once(f"refused{i}_{b_}", "refused_entry", who=i, at="a prepper's bunker", note="they banged on the door; it stayed shut")
                ok = ~anyb
                thru = ~zz & (d2 >= 0) & (d2 < n_doors)
                door = np.where(thru.any(1), d2[rows, K - 1 - thru[:, ::-1].argmax(1)], -1)
                res[idx[ok]] = cand[idx[ok]]
                opened[idx[ok]] = door[ok]
                done[idx[ok]] = True
        w.pos[moving] = res.astype(np.float32)
        # Living people open doors as they pass; panicking ones leave them open.
        th = opened >= 0
        if th.any():
            pan = np.isin(w.action[moving[th]], [A["flee"], A["frozen"]])
            w.door_open[opened[th]] = np.maximum(w.door_open[opened[th]], t + np.where(pan, 30, 3))
        hz = is_z & (hit >= 0)
        hx, hy = hit[hz] // w.Hd, hit[hz] % w.Hd
        # Dead pressing on glass: remember the pane.
        wid = w.win_id[hx, hy]
        self.z_at_win = wid[wid >= 0]
        # Dead pressing on a closed door: remember which door they're at.
        did = w.door_id[hx, hy]
        self.z_at_door = did[(did >= 0) & (w.door_hp[np.maximum(did, 0)] > 0)]

    @staticmethod
    def push(n, mob, lone=None):
        """Force of n bodies on a barrier: a mob pushes with all of them, up to as many as fit (mob_cap);
        fewer than a mob only rattle it."""
        n = np.asarray(n, np.float32)
        return np.where(n >= mob, np.minimum(n, SC["mob_cap"]), n * (SC["door_lone_factor"] if lone is None else lone))

    def doors(self, hi, zi):
        w, t, r = self.w, self.t, self.w.rng
        # Glass: blow after blow; when a pane goes, the opening is open to everyone.
        if getattr(self, "z_at_win", np.zeros(0)).size:
            hits = np.zeros(len(w.win_hp), np.float32)
            zt = self._trees[3]
            for k in np.unique(self.z_at_win):
                # Plate glass holds against one or two; it takes a crowd leaning on it.
                crowd = zt.query_ball_point(w.win_xy[k] + 0.5, 3.0, return_length=True) if zt is not None else 0
                hits[k] = self.push(crowd, SC["glass_mob"], lone=0.0)
            before = w.win_hp > 0
            w.win_hp = np.maximum(0, w.win_hp - hits * SC["glass_hit"])
            for k in np.flatnonzero(before & (w.win_hp == 0)):
                x_, y_ = w.win_xy[k]
                w.walls[x_, y_] = False
                b = int(w.win_bld[k])
                self.emit("glass_break", x_ + 0.5, y_ + 0.5, bld=-1)
                occ = int((self._bld[hi] == b).sum()) if len(hi) else 0
                self.log("window_broken", bid=b, building=w.plan["buildings"][b]["name"] or w.kind[b], pane=[int(x_), int(y_)],
                         bodies=int(hits[k]), people_inside=occ)
        # Bashing: each body at the door does damage; more bodies, more force.
        if hasattr(self, "z_at_door") and len(self.z_at_door):
            hits = np.bincount(self.z_at_door, minlength=len(w.door_hp)).astype(np.float32)
            force = self.push(hits, SC["door_mob"])
            w.door_hp = np.maximum(0, w.door_hp - force * SC["door_hit"])
            for k in np.flatnonzero(hits):
                if t % 10 == 0:
                    self.emit("door_bash", *w.door_xy[k], bld=-1, log=t % 150 == 0)
                if w.door_hp[k] == 0:
                    b = w.door_bld[k]
                    if b >= 0 and not w.breached[b]:
                        w.breached[b] = True
                        self.emit("glass_break" if w.kind[b] in ("house", "store", "diner", "bar", "pharmacy", "bakery", "barber") else "door_bash", *w.door_xy[k], bld=-1)
                        occ = int((w.where(hi) == b).sum()) if len(hi) else 0
                        self.log("breach", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b], building_kind=w.kind[b],
                                 bodies_at_door=int(hits[k]), people_inside=occ)
                    elif b < 0 and f"gate{k}" in self.flags:      # only a gate that was ever up can be broken
                        self.flags.discard(f"gate{k}")
                        self.log("bridge_gate_broken", bodies=int(hits[k]))
        # Barricading: people inside with the barricade action add hp (furniture, boards).
        if len(hi):
            bar = hi[w.action[hi] == A["barricade"]]
            if len(bar):
                bb = w.where(bar)
                for b in np.unique(bb[bb >= 0]):
                    k = self.bld_door(np.array([b]))[0]
                    workers = int((bb == b).sum())
                    skill_mult = float(np.mean(0.5 + w.build[bar[bb == b]] / 10))      # builders do it faster and stronger
                    before = w.door_hp[k]
                    pushed = getattr(self, "z_at_door", np.zeros(0)).size and (self.z_at_door == k).sum() >= SC["door_mob"]
                    gain = workers * 0.25 * skill_mult * (SC["barricade_under_attack"] if pushed else 1.0)   # hard to nail boards to a door being shoved
                    w.door_hp[k] = min(w.door_max[k] * (SC["barricade_max_x"] * skill_mult / 1.0), w.door_hp[k] + gain)
                    if w.breached[b] and w.door_hp[k] >= w.door_max[k] and (w.door_hp[np.asarray(w.door_bld) == b] > 0).all()                             and (w.win_hp[np.asarray(w.win_bld) == b] > 0).all():                # broken glass can't be fixed
                        w.breached[b] = False                        # retaken: every door shut and the front boarded
                        self.log("retaken", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b], workers=workers)
                    if before < w.door_max[k] * 2 <= w.door_hp[k] and (w.kind[b] != "house" or any(int(i) in w.names for i in bar[bb == b])):
                        who = [int(i) for i in bar[bb == b] if i in w.names]
                        self.log("barricaded", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b],
                                 workers=workers, named=[w.names[i] for i in who])
            # Bridge blockade: officers at the bridge build a gate.
            for g, (gx, gy) in zip(w.gate_ids, w.bridge_mid):
                here = hi[(w.action[hi] == A["block_bridge"]) & (np.linalg.norm(w.pos[hi] - (gx, gy), axis=1) < 6)]
                if len(here):
                    w.door_max[g] = 300
                    before = w.door_hp[g]
                    w.door_hp[g] = min(300, w.door_hp[g] + len(here) * 0.3)
                    if before < 150 <= w.door_hp[g]:
                        self.flags.add(f"gate{g}")
                        self.log("bridge_blocked", bridge=int(gy), by=len(here))

    def social(self, hi):
        """Hourly: trust grows among people who survive together; hidden bites get noticed; groups decide."""
        w, t, r = self.w, self.t, self.w.rng
        if not len(hi):
            return
        L = w.leader[hi]
        led = hi[L >= 0]
        if len(led):
            together = self._bld[led] == self._bld[w.leader[led]]
            w.trust[led[together]] = np.minimum(10, w.trust[led[together]] + SC["trust_per_hour_together"])
            gone = led[~self.living()[w.leader[led]] | (w.trust[led] < SC["trust_leave_below"])]
            for p in gone:
                if p in w.names:
                    why = "the leader is gone" if not self.living()[w.leader[p]] else f"trust fell to {w.trust[p]:.1f}"
                    self.log("left_group", p, why=why)
                w.leader[p] = -1
        # Injuries heal, faster with a medic in the same building.
        b = self._bld[hi]
        med_b = set(b[(w.medic[hi] >= 7) & (b >= 0)].tolist())
        heal = np.where(np.isin(b, list(med_b)) & (b >= 0), SC["injury_heal_medic_per_hour"], SC["injury_heal_per_hour"])
        w.injury[hi] = np.maximum(0, w.injury[hi] - heal)
        # Hidden bites: the fever shows after ~40% of the incubation; people indoors together notice.
        hid = hi[(w.state[hi] == INFECTED) & w.hidden_bite[hi] & ~w.discovered[hi] & (self._bld[hi] >= 0)]
        for i in hid:
            frac = (t - w.bitten_tick[i]) / max(1, w.turn_at[i] - w.bitten_tick[i])
            occ = hi[(self._bld[hi] == self._bld[i]) & (hi != i) & (w.state[hi] == HUMAN)]
            if not len(occ):
                continue
            # The Guard checks everyone inside the wire for bites once they know what to look for.
            sold = occ[w.prof[occ] == "soldier"]
            screened = w.kind[self._bld[i]] in MILITARY and len(sold) and w.knows_bites[sold].any()
            if frac < 0.4 and not screened:
                continue
            rate = SC["discovery_per_hour"] * (0.5 + w.medic[occ].max() / 10) * (SC["screening_mult"] if screened else 1)
            if r.random() < rate:
                w.discovered[i] = True
                boss = occ[np.argmax(w.lead[occ])]
                fam = occ[w.household[occ] == w.household[i]]
                if screened:
                    w.restrained[i] = True; decision = "found at a Guard checkpoint; held in quarantine"
                elif not w.knows_bites[occ].any():
                    decision = "bandaged and put to bed; nobody here knows what a bite means yet"
                elif w.empathy[boss] >= 6:
                    w.restrained[i] = True; decision = "restrained in a back room"
                elif w.gun[boss] and w.nerve[boss] >= 8 and w.empathy[boss] < 4 and self.believing():
                    w.state[i] = DEAD; w.died_tick[i] = t; decision = "shot"
                    w.trust[fam] = np.maximum(0, w.trust[fam] - 5); w.morale[occ] = np.maximum(0, w.morale[occ] - 0.2)
                    self.emit("pistol", *w.pos[i])
                else:
                    w.action[i] = A["evacuate"]; w.target[i] = w.T_EVAC; w.commit_until[i] = t + 10 ** 9; w.leader[i] = -1
                    decision = "sent out"
                    w.trust[fam] = np.maximum(0, w.trust[fam] - 3)
                self.log("bite_discovered", i, by=w.names.get(int(boss), f"#{int(boss)}"), decision=decision,
                         family_present=int(len(fam)), witnesses=int(len(occ)))
        # Restrained dead can work loose.
        rz = np.flatnonzero(w.restrained & (w.state == ZOMBIE))
        for z in rz[r.random(len(rz)) < SC["restraint_break_per_hour"]]:          # ropes hold about a day and a half
            w.restrained[z] = False
            self.log("broke_free", z, note="the ropes give")

    def eat(self, hi):
        w = self.w
        hb = w.where(hi)
        for b in np.unique(hb):
            ppl = hi[hb == b]
            if b >= 0 and w.food[b] > 0:
                ration = (self.t >= SC["supplies"]["ration_from_hour"] * 1800                  # once deliveries have stopped:
                          and w.food[b] < len(ppl) * SC["supplies"]["ration_days"])            # half portions, twice as long
                need = len(ppl) / 24 * (0.5 if ration else 1)
                w.food[b] = max(0, w.food[b] - need)
                w.hunger[ppl] = np.maximum(0, w.hunger[ppl] + (0.5 if ration else -1) / 24)
                if ration:
                    self.once(f"ration_f{b}", "rationing", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b],
                              people=len(ppl), what="food")
                if w.food[b] == 0:
                    self.log("food_ran_out", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b], people=len(ppl))
            else:
                w.hunger[ppl] += 1 / 24
        starving = hi[w.hunger[hi] > 21]
        self.dies(starving, "starved")                                # the dead get up, whatever killed them
        # Scavengers carry food home.
        sc = hi[(w.action[hi] == A["scavenge"])]
        if len(sc):
            sb = w.where(sc)
            for i, b in zip(sc, sb):
                water = min(SC["supplies"]["carry_l"], w.water_l[b] - 10) if b >= 0 and not self.taps_on() else 0
                if b >= 0 and b != w.home[i] and (w.food[b] > 5 or water > 0):
                    food = 5 if w.food[b] > 5 else 0
                    w.food[b] -= food; w.carry_food[i] += food
                    if water > 0:                                # bottles, or a dead neighbour's water heater
                        share = w.water_raw[b] / max(w.water_l[b], 1e-6)
                        w.water_l[b] -= water; w.carry_water[i] += water
                        w.water_raw[b] -= water * share; w.carry_raw[i] += water * share
                    w.action[i] = A["shelter"]
                    w.target[i] = w.home[i]
                    if i in w.names:
                        self.log("scavenged", i, building=w.plan["buildings"][b]["name"] or w.kind[b], carried_days=food, water_l=round(float(water)))

    # ---- checkpoints
    def checkpoint(self):
        self.events.flush(); self.stats.flush(); self.sounds.flush()      # logs end where the checkpoints do, if the run stops
        d = os.path.join(self.out, "checkpoints")
        os.makedirs(d, exist_ok=True)
        w = self.w
        st = {k: getattr(w, k) for k in ("pos", "vel", "state", "turn_at", "bite_site", "hidden_bite", "turned_tick", "aware",
                                          "knows_east", "understands", "commit_until", "weapon", "fitness", "close_calls", "bitten_tick", "died_tick",
                                          "trust", "morale", "fatigue", "injury", "restrained", "discovered", "reserve", "an_pos", "an_alive", "an_owner", "seen_ticks", "fear", "stamina", "hunger", "action", "target", "leader", "grappled", "busy_until", "floor", "knows_bites", *traffic.VEHICLE_FIELDS,
                                          "kills", "zgoal", "zgoal_until", "ammo", "home", "food", "lit", "breached", "door_hp",
                                          "door_max", "door_open", "names", "win_hp",
                                          "water_l", "water_raw", "fuel", "thirst", "sick", "boiling", "shop_t", "knows_base",
                                          "carry_food", "carry_water", "carry_raw")}
        st.update(t=self.t, noise=self.noise, flags=self.flags, sirens=self.sirens, last_logged=self.last_logged, county=getattr(self, "county", None), rng=w.rng.bit_generator.state, roles=self.roles,
                  z_at_door=getattr(self, "z_at_door", np.zeros(0, int)), z_at_win=getattr(self, "z_at_win", np.zeros(0, int)))
        with open(os.path.join(d, f"t{self.t:08d}.pkl"), "wb") as f:
            pickle.dump(st, f)

    def restore(self, path):
        st = pickle.load(open(path, "rb"))
        w = self.w
        for k, v in st.items():
            if k == "t":
                self.t = v
            elif k == "noise":
                self.noise = v
            elif k == "flags":
                self.flags = v
            elif k == "sirens":
                self.sirens = v
            elif k == "last_logged":                 # when each named person's decisions were last logged
                self.last_logged = v
            elif k == "county":
                if v is not None:
                    self.county = v
            elif k == "rng":
                w.rng.bit_generator.state = v
            elif k == "roles":
                self.roles = v
            elif k == "z_at_door":
                self.z_at_door = v
            elif k == "z_at_win":
                self.z_at_win = v
            else:
                setattr(w, k, v)
        broken = np.flatnonzero(w.win_hp <= 0)
        w.walls[w.win_xy[broken, 0], w.win_xy[broken, 1]] = False      # broken panes stay open



def use_scenario(path=None):
    """Load scenario knobs (defaults + optional JSON overrides) for this process."""
    global SC
    SC = load_scenario(path)
    return SC


def code_version():
    """Fingerprint of the simulation code (comments and layout don't count): a run only replays or resumes
    under the code that made it."""
    import ast, hashlib
    h = hashlib.md5()
    for m in ("engine", "town", "population", "traffic", "sound", "county", "supplies"):
        h.update(ast.dump(ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), m + ".py"), encoding="utf-8").read())).encode())
    return h.hexdigest()[:12]


def check_code(run):
    """Stop if `run` was made by different simulation code: its replays would not match what happened."""
    p = os.path.join(run, "scenario.json")
    made = json.load(open(p)).get("code_version") if os.path.exists(p) else None
    if made != code_version():
        sys.exit(f"{run} was made by {'different' if made else 'older'} simulation code, so replaying or resuming it would not "
                 "match the run. Re-run it, or check out the commit that made it.")


def build(seed, out, roles=None, cast=None):
    os.makedirs(out, exist_ok=True)
    w = World(seed)
    open(os.path.join(out, "stats.csv"), "a").close()
    s = Sim(w, out, roles)
    if cast:
        # Post-run casting: names only. Nothing about the simulation changes, so the same seed
        # replays the same story -- now with full decision logs for the people we chose.
        for k, v in json.load(open(cast)).items():
            w.names[int(k)] = v["name"]
            s.roles[int(k)] = v["role"]
        s.write_people()
    json.dump(w.plan, open(os.path.join(out, "plan.json"), "w"))
    json.dump({**SC, "code_version": code_version()}, open(os.path.join(out, "scenario.json"), "w"), indent=1)
    return s


def save_outcomes(sim):
    """Per-person outcome summary, used to cast characters after the run."""
    w = sim.w
    json.dump({"t_end": sim.t, "state": w.state.tolist(), "bitten_tick": w.bitten_tick.tolist(), "died_tick": w.died_tick.tolist(),
               "kills": w.kills.tolist(), "close_calls": w.close_calls.tolist(), "east": (w.pos[:, 0] > w.plan["river"][1]).tolist()},
              open(os.path.join(sim.out, "outcomes.json"), "w"))


def write_live(sim, path):
    """Where everyone is right now (index = agent id; state 4 = not in town), for map.html and live3d.html.
    Skipped if the file is busy."""
    w = sim.w
    v = np.flatnonzero(w.v_state != traffic.GONE)
    d = {"tick": sim.t, "x": np.round(w.pos[:, 0], 1).tolist(), "y": np.round(w.pos[:, 1], 1).tolist(),
         "s": w.state.tolist(), "f": w.floor.tolist(), "names": {str(i): n for i, n in w.names.items()},
         "cars": np.round(w.v_pos[v], 1).tolist(), "car_h": np.round(w.v_head[v], 2).tolist(), "car_s": w.v_state[v].tolist(),
         "breached": np.flatnonzero(w.breached).tolist(), "lit": np.flatnonzero(w.lit).tolist()}
    try:
        with open(path + ".tmp", "w") as f:
            json.dump(d, f, separators=(",", ":"))
        os.replace(path + ".tmp", path)
    except OSError:
        pass


def trim_log(path, t_cut):
    """Cut a log back to the ticks before t_cut (logs are in tick order; the header line stays)."""
    if not os.path.exists(path):
        return
    import re
    pat = re.compile(rb'^(\d+),' if path.endswith(".csv") else rb'^\{"tick": (\d+)')
    with open(path, "r+b") as f:
        pos = 0
        for n, line in enumerate(iter(f.readline, b"")):
            m = pat.match(line)
            if (m is None and n > 0) or (m and int(m.group(1)) >= t_cut) or not line.endswith(b"\n"):
                break
            pos = f.tell()
        f.seek(pos)
        f.truncate()


if __name__ == "__main__":
    import glob, shutil, time
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=30, help="the day to stop at (also with --resume)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="../runs/run")
    ap.add_argument("--scenario", default=None, help="JSON file overriding SCENARIO knobs")
    ap.add_argument("--cast", default=None, help="cast.json from cast.py (names only; same story)")
    ap.add_argument("--resume", action="store_true", help="continue the run in --out from its last checkpoint")
    ap.add_argument("--live", action="store_true", help="write live.json every 2 sim minutes for live3d.html and map.html")
    ap.add_argument("--save", action="store_true", help="ask the run writing to --out to save and stop (continue it with --resume)")
    a = ap.parse_args()
    stop_file = os.path.join(a.out, "SAVE_AND_STOP")
    if a.save:
        open(stop_file, "w").close()
        sys.exit(f"asked the run in {a.out} to save and stop within a sim minute; continue it with --resume --out {a.out}")
    if os.path.exists(stop_file):
        os.remove(stop_file)
    if a.resume:
        cps = sorted(glob.glob(os.path.join(a.out, "checkpoints", "t*.pkl")))
        if not cps:
            sys.exit(f"nothing to resume: no checkpoints in {a.out}")
        if a.scenario:
            sys.exit("--resume continues with the run's own scenario.json; start a new run to change settings")
        check_code(a.out)
        use_scenario(os.path.join(a.out, "scenario.json"))
        t_cp = int(os.path.basename(cps[-1])[1:9])
        for f in ("events.jsonl", "stats.csv", "sounds.jsonl", "progress.csv"):
            trim_log(os.path.join(a.out, f), t_cp)       # drop what the stopped run wrote after its last checkpoint
        sim = Sim(World(a.seed), a.out, None)
        sim.restore(cps[-1])
        sim.write_people()                                   # building the world rewrote it with the default cast
        print(f"resumed {a.out} at day {sim.clock()[0]} {sim.clock()[1]}")
    else:
        use_scenario(a.scenario)
        for f in ("events.jsonl", "stats.csv", "sounds.jsonl", "progress.csv"):
            p = os.path.join(a.out, f)
            if os.path.exists(p):
                os.remove(p)
        shutil.rmtree(os.path.join(a.out, "checkpoints"), ignore_errors=True)   # stale checkpoints would break replays
        sim = build(a.seed, a.out, cast=a.cast)
        print(f"{sim.w.n} people, {sim.w.nB} buildings, {len(sim.w.an_kind)} animals")
    end = int(a.days * TICKS_PER_DAY)
    t0 = time.time()
    while sim.t < end:
        if sim.t % (TICKS_PER_MIN * 60) == 0:
            sim.checkpoint()
            with open(os.path.join(a.out, "progress.csv"), "a") as f:          # real time per sim hour, for the dashboard's ETA
                f.write(("tick,unix_time\n" if f.tell() == 0 else "") + f"{sim.t},{time.time():.0f}\n")
        if a.live and sim.t % (2 * TICKS_PER_MIN) == 0:
            write_live(sim, os.path.join(a.out, "live.json"))
        if sim.t % TICKS_PER_MIN == 0 and os.path.exists(stop_file):
            os.remove(stop_file)
            break
        sim.step()
        if sim.t % TICKS_PER_DAY == 0:
            c = np.bincount(sim.w.state, minlength=4)
            print(f"day {sim.t // TICKS_PER_DAY}: alive {c[0] + c[1]} zombie {c[2]} dead {c[3]}  ({time.time() - t0:.0f}s)", flush=True)
            save_outcomes(sim)
    sim.checkpoint()                    # the exact end state: --resume continues (or extends --days) from here
    save_outcomes(sim)
    sim.events.close(); sim.stats.close(); sim.sounds.close()
    print(f"saved at day {sim.clock()[0]} {sim.clock()[1]}" + ("" if sim.t >= end else f"; continue with --resume --out {a.out}"))
