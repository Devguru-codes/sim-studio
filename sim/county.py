"""The county around Greywater: six more towns and farm districts (to ~40,000 people in total), each
with its own outbreak, simulated as linked populations (cheap, hourly). Where it touches Greywater it
becomes individual agents: hordes of the dead walk in along the roads at the map edge, refugees
arrive on foot, and Greywater's own dead can wander out. Mixed into engine.Sim.
"""
import numpy as np

SC = None
HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT = 0, 1, 2, 3, 4
TPH = 1800                     # ticks per hour (DT = 2 s)

# name, share of the county, road entry into the Greywater map (x, y), neighbours
DISTRICTS = [
    ("Millbrook", 9000, "west_hwy", ["Ashby", "Route 9"]),
    ("Cedar Falls", 7000, "east_hwy", ["Fairview", "Pine Hollow"]),
    ("Ashby", 5500, "north_w", ["Millbrook", "Pine Hollow"]),
    ("Fairview", 5000, "east_main", ["Cedar Falls", "Route 9"]),
    ("Pine Hollow", 3000, "north_e", ["Ashby", "Cedar Falls"]),
    ("Route 9", 4000, "east_82", ["Millbrook", "Fairview"]),
]


class CountyMixin:
    def county_init(self, total=40000):
        w, r = self.w, self.w.rng
        W, H = w.plan["w"], w.plan["h"]
        hy = w.plan.get("highway_y", 386)
        from traffic import exits_of
        entries = exits_of(w.plan)
        town_pop = int((w.state != ABSENT).sum())
        scale = (total - town_pop) / sum(d[1] for d in DISTRICTS)
        self.county = {}
        for name, pop, entry, nbrs in DISTRICTS:
            p = int(pop * scale)
            self.county[name] = {"S": float(p), "I": 0.0, "Z": 0.0, "D": 0.0, "shelter": 0.0, "aware": False, "fallen": False,
                                 "entry": entries[entry], "nbrs": nbrs, "pop": p,
                                 "first_case_h": float(r.uniform(10, 72))}   # a traveller brings it in
        self.county_total = total

    def county_hour(self, hi):
        """One simulated hour for the county: infection, fighting, sheltering, hordes, refugees."""
        w, t, r = self.w, self.t, self.w.rng
        if not hasattr(self, "county"):
            self.county_init(SC["county_total"])
        hour = t / TPH
        broadcast = "broadcast" in self.flags
        for name, d in self.county.items():
            if not d["I"] and not d["Z"] and not d["D"] and hour >= d["first_case_h"]:
                d["I"] += 1
                self.log("county_first_case", district=name, note=f"a traveller brings it to {name}")
            alive = d["S"] + d["I"]
            if alive <= 0:
                continue
            if (d["Z"] >= 3 or broadcast) and not d["aware"]:
                d["aware"] = True
                self.log("district_aware", district=name, zombies=int(d["Z"]))
            # People shelter once they know; sheltered people are mostly out of reach.
            if d["aware"]:
                d["shelter"] = min(0.85, d["shelter"] + 0.05)
            exposed = d["S"] * (1 - d["shelter"])
            beta = 0.35 if d["aware"] else 0.8                       # bites per zombie-hour among exposed people
            bites = min(exposed, beta * d["Z"] * exposed / max(alive, 1) * 3 + r.poisson(0.02 * d["Z"]))
            kills = min(d["Z"], 0.08 * d["Z"] * (d["S"] / max(alive, 1)) * (2 if d["aware"] else 0.3))
            turn = d["I"] / 10.0                                      # ~10 h average incubation
            d["S"] -= bites; d["I"] += bites - turn; d["Z"] += turn - kills; d["D"] += kills
            # Hordes drift down the roads to the neighbours, and to Greywater.
            drift = d["Z"] * 0.01
            if drift > 0:
                for nb in d["nbrs"]:
                    self.county[nb]["Z"] += drift / (len(d["nbrs"]) + 1)
                d["Z"] -= drift
                to_town = drift / (len(d["nbrs"]) + 1) + d["carry"] if "carry" in d else drift / (len(d["nbrs"]) + 1)
                k = int(to_town)
                d["carry"] = to_town - k
                if k:
                    n_in = self.spawn(ZOMBIE, k, d["entry"])
                    d["Z"] += k - n_in                                    # no free slot: they stay in the district
                    if n_in >= 3:
                        self.log("horde_arrives", district=name, size=n_in, x=d["entry"][0], y=d["entry"][1],
                                 note=f"{n_in} of the dead walk in from {name}")
            # Refugees: aware, not yet fallen -> some walk to Greywater.
            if d["aware"] and not d["fallen"] and d["S"] > 50:
                k = int(r.poisson(d["S"] * 0.0015))
                if k:
                    k = self.spawn(HUMAN, k, d["entry"])
                    d["S"] -= k
                    if k >= 2:
                        self.log("refugees_arrive", district=name, people=k, x=d["entry"][0], y=d["entry"][1])
            if not d["fallen"] and d["S"] + d["I"] < 0.05 * d["pop"]:
                d["fallen"] = True
                self.log("district_fallen", district=name, note=f"{name} goes dark", dead=int(d["D"]), walking=int(d["Z"]))
        # Greywater's own dead wander out along the roads.
        zi = np.flatnonzero(w.state == ZOMBIE)
        for name, d in self.county.items():
            ex, ey = d["entry"]
            near = zi[np.hypot(w.pos[zi, 0] - ex, w.pos[zi, 1] - ey) < 8]
            leave = near[r.random(len(near)) < 0.3]
            w.state[leave] = ABSENT
            w.pos[leave] = (-500, -500)
            d["Z"] += len(leave)

    def spawn(self, kind, k, entry):
        """Bring k people (or dead) in from off-map at a road entry, using reserve slots."""
        w, t, r = self.w, self.t, self.w.rng
        free = np.flatnonzero(w.state == ABSENT)
        free = free[w.reserve[free]][:k]
        if not len(free):
            return 0
        w.pos[free] = np.asarray(entry, np.float32) + r.normal(0, 2.5, (len(free), 2)).astype(np.float32)
        w.pos[free, 0] = np.clip(w.pos[free, 0], 0.5, w.Wd - 0.5)
        w.state[free] = kind
        if kind == ZOMBIE:
            w.turned_tick[free] = t - int(r.uniform(0, 3) * 43200)           # some have been walking for days
            c = (w.Wd * 0.4, w.Hd * 0.45)
            w.zgoal[free] = c                                                 # drawn on toward the town
            w.zgoal_until[free] = t + 3 * TPH
        else:
            # About half come by car, up to four to a car, and drive for the middle of town.
            for g in range(0, len(free), 4):
                grp = free[g:g + 4]
                if len(grp) >= 2 and r.random() < SC["refugee_car_share"]:
                    self.refugee_car(grp, np.asarray(entry, np.float32))
            w.aware[free] = 2; w.understands[free] = self.believing()
            w.action[free] = 2; w.target[free] = w.home[free]                 # shelter at the refugee centre
            w.fear[free] = 0.6
        w.reserve[free] = False
        return len(free)

    def county_totals(self):
        if not hasattr(self, "county"):
            return 0, 0, 0
        c = self.county.values()
        return int(sum(d["S"] + d["I"] for d in c)), int(sum(d["Z"] for d in c)), int(sum(d["D"] for d in c))
