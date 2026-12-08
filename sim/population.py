"""Who lives in the town: households with real ages, jobs and skills, soldiers, preppers, pets
and livestock. Mixed into engine.World."""
import numpy as np

SC = None   # set by engine (scenario knobs)
HUMAN = 0
ACTION_ROUTINE = 0


class PopulationMixin:
    def make_people(self):
        r = self.rng
        B = self.plan["buildings"]
        # Households with real ages: families (parents + kids/teens), young singles and couples,
        # retirees, students. Ages drive fitness, nerve and what job someone has.
        homes, years, house_of, profs = [], [], [], []
        households = 0

        def person(b, y, prof=None):
            homes.append(b); years.append(int(y)); house_of.append(households); profs.append(prof)

        for b in B:
            if b["kind"] not in ("house", "farmhouse", "apartment", "motel"):
                continue
            units = sum(1 for rm in b["rooms"] if rm["type"] in ("unit", "motelroom"))
            n_hh = 1 if not units else (int(units * 0.95 * b.get("floors", 1)) if b["kind"] == "apartment" else max(1, units // 2))
            for _ in range(n_hh):
                kind = r.choice(["family", "family", "couple", "single", "retirees"] if b["kind"] != "apartment"
                                else ["single", "couple", "couple", "family", "family", "student"])
                farm = b["kind"] == "farmhouse"
                if kind == "family" or farm:
                    pa = r.uniform(28, 52)
                    person(b["id"], pa, "farmer" if farm else None)
                    if r.random() < 0.85:
                        person(b["id"], pa + r.uniform(-4, 4), "farmer" if farm else None)
                    for _ in range(int(r.integers(1, 4))):
                        person(b["id"], max(1, pa - r.uniform(22, 34)))
                    if farm or r.random() < 0.15:
                        person(b["id"], r.uniform(68, 88), "farmer" if farm else None)        # grandparent
                elif kind == "couple":
                    a0 = r.uniform(22, 64)
                    person(b["id"], a0); person(b["id"], a0 + r.uniform(-5, 5))
                elif kind == "single":
                    person(b["id"], r.uniform(19, 75))
                elif kind == "student":
                    person(b["id"], r.uniform(18, 24), "student"); person(b["id"], r.uniform(18, 24), "student")
                else:
                    a0 = r.uniform(66, 90)
                    person(b["id"], a0)
                    if r.random() < 0.6:
                        person(b["id"], a0 + r.uniform(-4, 4))
                households += 1
        # Flats above the downtown shops: one or two small households per upper floor.
        for b in B:
            if b["kind"] in ("store", "pharmacy", "gunshop", "diner", "hardware", "bar", "barber", "bakery") and b.get("floors", 1) >= 2:
                for _ in range((b["floors"] - 1) * int(r.integers(1, 3))):
                    a0 = r.uniform(20, 75)
                    person(b["id"], a0)
                    if r.random() < 0.5:
                        person(b["id"], a0 + r.uniform(-6, 6))
                    households += 1
        # The hospital at midnight: night-shift staff and patients (patients skew old). Officers on duty.
        hosp = self.kind.index("hospital")
        pol = self.kind.index("police")
        for k in range(int(r.integers(60, 90))):
            staff = k < 18
            person(hosp, r.uniform(24, 60) if staff else min(95, max(4, r.normal(62, 20))),
                   ("doctor" if k < 4 else "nurse") if staff else "patient")
            households += 1
        for _ in range(3):
            person(pol, r.uniform(24, 55), "police"); households += 1
        # Camp Greywater: a National Guard detachment, armed, sleeping in the barracks.
        bar_ids = [b["id"] for b in B if b["kind"] == "barracks"]
        for k in range(SC["soldiers"]):
            person(bar_ids[k % len(bar_ids)], r.uniform(19, 45), "soldier"); households += 1
        # Reserve: people who are not in Greywater yet (refugees, the arriving dead). Real attributes, off-map.
        n_live = len(homes)
        shelter = [b["id"] for b in B if b["kind"] in ("school", "church")]
        for k in range(SC["reserve_slots"]):
            person(shelter[k % len(shelter)], r.uniform(4, 85)); households += 1
        n = len(homes)
        self.n = n
        self.reserve = np.zeros(n, bool)
        self.reserve[n_live:] = True
        self.home = np.array(homes)
        self.household = np.array(house_of)
        self.years = np.clip(np.array(years), 1, 98)
        Y = self.years
        self.age = np.where(Y < 13, 0, np.where(Y >= 65, 2, 1))               # 0 child, 1 teen/adult, 2 elder
        self.sex = r.integers(0, 2, n)                                       # 0 female, 1 male
        self.body = r.choice([0, 1, 1, 2], n)                                # slim, average, heavy
        jobs = ["teacher", "mechanic", "construction", "chef", "clerk", "office", "nurse", "firefighter", "hunter",
                "trucker", "bartender", "unemployed", "veteran", "office", "clerk"]
        for i in range(n):
            if profs[i] is None:
                if Y[i] < 18:
                    profs[i] = "student" if Y[i] >= 5 else "child"
                elif Y[i] >= 67:
                    profs[i] = "veteran" if r.random() < 0.15 else "retiree"
                else:
                    profs[i] = str(r.choice(jobs))
        self.prof = np.array(profs, dtype=object)
        P = self.prof
        clip = lambda v: np.clip(np.round(v), 1, 10)
        # Fitness peaks in the twenties and falls after 40; small kids are slow; heavy builds tire faster.
        fit = r.normal(6.5, 1.5, n) - np.maximum(0, Y - 40) * 0.07 - (Y < 12) * 2.5 - (Y < 6) * 2 - (self.body == 2) * 1.2
        self.fitness = clip(fit + np.isin(P, ["firefighter", "construction", "farmer"]) * 1.5)
        self.nerve = clip(r.normal(4.2 + np.minimum(Y, 55) / 22, 1.7, n)
                          + np.isin(P, ["police", "veteran", "firefighter", "nurse", "doctor", "hunter"]) * 2 - (Y < 12) * 2)
        sk = r.normal(2.8, 1.6, n) - (Y < 14) * 2 + (P == "police") * 5 + (P == "veteran") * 4.5 + (P == "hunter") * 4 \
            + np.isin(P, ["construction", "firefighter", "farmer"]) * 1.5 - (Y >= 75) * 1.5
        self.skill = clip(sk)                                                # fighting
        self.medic = clip(r.normal(1.5, 1, n) + (P == "nurse") * 7 + (P == "doctor") * 8 + (P == "firefighter") * 4 + (P == "veteran") * 2)
        self.build = clip(r.normal(3, 1.5, n) + np.isin(P, ["construction", "mechanic"]) * 5 + np.isin(P, ["farmer", "firefighter"]) * 3)
        self.empathy = clip(r.normal(6, 2, n) + np.isin(P, ["nurse", "doctor", "teacher"]) * 2)
        self.lead = clip(r.normal(4, 2, n) - (Y < 16) * 3 + np.isin(P, ["police", "teacher", "veteran", "firefighter"]) * 2.5)
        self.honesty = clip(r.normal(7, 2, n))
        self.gun = ((r.random(n) < 0.1) & (Y >= 21)) | np.isin(P, ["police", "hunter"]) \
            | ((P == "farmer") & (r.random(n) < 0.6) & (Y >= 18)) | ((P == "veteran") & (r.random(n) < 0.5))
        self.weapon = ((r.random(n) < 0.2) & (Y >= 16)) | np.isin(P, ["construction", "mechanic", "firefighter", "chef", "farmer"])
        self.commit_until = np.zeros(n, np.int64)
        self.ammo = np.where(self.gun, r.integers(6, 40, n), 0).astype(np.int32)
        self.ammo[P == "police"] = 60
        self.gun[self.home == hosp] = False
        self.ammo[self.home == hosp] = 0
        # Work/school: school-age kids to school, workers to their workplace, retirees and toddlers stay home.
        civic = [i for i, k in enumerate(self.kind) if k not in ("house", "farmhouse", "barn", "apartment", "restroom", "motel",
                                                                  "bunker", "coop", "compound", "hq", "barracks", "armory", "motorpool")]   # private, animals, the base
        school = self.kind.index("school")
        place = {"teacher": school, "nurse": hosp, "doctor": hosp, "police": pol}
        for k_, nm in (("fire", "firefighter"), ("bar", "bartender"), ("diner", "chef"), ("store", "clerk"), ("hardware", "mechanic")):
            if k_ in self.kind:
                place[nm] = self.kind.index(k_)
        self.work = np.array([place.get(P[i], int(r.choice(civic))) for i in range(n)])
        self.work[(Y >= 5) & (Y < 18)] = school
        self.work[(Y < 5) | (Y >= 67) | np.isin(P, ["unemployed", "patient", "retiree"])] = -1
        self.work[P == "farmer"] = self.home[P == "farmer"]
        sold = P == "soldier"
        self.gun[sold] = True; self.ammo[sold] = 300
        self.skill[sold] = np.clip(r.normal(8, 1, sold.sum()).round(), 6, 10)
        self.nerve[sold] = np.clip(r.normal(7.5, 1, sold.sum()).round(), 5, 10)
        self.fitness[sold] = np.clip(r.normal(8, 1, sold.sum()).round(), 6, 10)
        self.lead[sold] = np.clip(self.lead[sold] + 1, 1, 10)
        self.work[sold] = [i for i, b in enumerate(B) if b["kind"] == "hq"][0]
        # Preppers: the household of each bunker owner. Ready for something, just not this:
        # guns, food, a steel door -- but they don't know how it spreads.
        self.prepper = np.zeros(n, bool)
        self.bunker_of = np.full(n, -1)
        for b in B:
            if b["kind"] == "bunker":
                hh = np.flatnonzero(self.home == b["owner"])
                self.prepper[hh] = True
                self.bunker_of[hh] = b["id"]
                adults = hh[Y[hh] >= 18]
                self.gun[adults] = True
                self.ammo[adults] = r.integers(200, 900, len(adults))
                self.nerve[hh] = np.clip(self.nerve[hh] + 1, 1, 10)
                self.lead[hh] = np.clip(self.lead[hh] - 1, 1, 10)            # they trust no one
        self.make_animals()
        self.pos = np.zeros((n, 2), np.float32)
        for i, b in enumerate(self.home):
            ax, ay = self.anchor[b]
            self.pos[i] = (ax + r.uniform(-1.5, 1.5), ay + r.uniform(-1.0, 1.0))
        self.pos[self.reserve] = (-500, -500)                     # reserve waits off-map
        self.vel = np.zeros((n, 2), np.float32)
        self.state = np.full(n, HUMAN, np.int8)
        self.state[n_live:] = 4                                   # ABSENT until they walk in
        self.turn_at = np.full(n, -1, np.int64)
        self.bite_site = np.full(n, "", object)
        self.hidden_bite = np.zeros(n, bool)
        self.turned_tick = np.full(n, -1, np.int64)
        self.aware = np.zeros(n, np.int8)               # 0 none, 1 heard, 2 saw
        self.knows_east = np.zeros(n, bool)             # knows the river stops them
        self.knows_base = np.zeros(n, bool)             # heard the broadcast: the Guard is taking people in at the base
        self.knows_bites = np.zeros(n, bool)            # has learned that a bite turns you (nobody knows at first)
        self.understands = np.zeros(n, bool)            # knows these aren't sick people: kill, don't help
        self.seen_ticks = np.zeros(n, np.int32)
        self.fear = np.zeros(n, np.float32)
        self.stamina = np.ones(n, np.float32)
        self.hunger = np.zeros(n, np.float32)           # days without food
        self.action = np.full(n, ACTION_ROUTINE, np.int8)
        self.target = self.home.copy()                  # nav target index (building or special)
        self.leader = np.full(n, -1, np.int64)
        self.grappled = np.zeros(n, np.int8)            # ticks held by the dead
        self.busy_until = np.zeros(n, np.int64)         # a zombie feeding on a victim / a medic treating one
        # Floors: households in an apartment block (or the flats over a shop) are spread over its storeys,
        # so a zombie in the lobby is not next to everyone on every floor. Ground floor = 0.
        nfl = np.array([max(1, int(b.get("floors", 1))) if b["kind"] not in ("house", "farmhouse") else 1 for b in B])
        self.nfl = nfl
        self.home_floor = np.zeros(n, np.int8)
        for bid in np.unique(self.home[:n_live]):
            if nfl[bid] > 1:
                m = np.flatnonzero((self.home == bid) & ~self.reserve)
                hh = np.unique(self.household[m], return_inverse=True)[1]
                lo = 1 if B[bid]["kind"] != "apartment" else 0              # shop flats start upstairs
                self.home_floor[m] = lo + hh % (nfl[bid] - lo)
        self.floor = self.home_floor.copy()
        self.kills = np.zeros(n, np.int32)
        self.zgoal = np.full((n, 2), np.nan, np.float32)   # where a zombie is heading
        self.zgoal_until = np.zeros(n, np.int64)
        self.names = {}

    def make_animals(self):
        """Dogs live with ~30% of households and follow their owner; cattle graze pastures; hens peck in runs."""
        r = self.rng
        kinds, pos, owner, pen = [], [], [], []
        seen_hh = set()
        for i in range(self.n):
            hh = self.household[i]
            if hh in seen_hh or self.years[i] < 18 or self.kind[self.home[i]] not in ("house", "farmhouse"):
                continue
            seen_hh.add(hh)
            if r.random() < 0.3 or self.kind[self.home[i]] == "farmhouse":
                kinds.append(0); owner.append(i); pen.append(None)
                pos.append(self.anchor[self.home[i]])
        for f in self.plan.get("features", []):
            if f["kind"] in ("pasture", "chickenrun"):
                k_ = 1 if f["kind"] == "pasture" else 2
                for _ in range(int(r.integers(6, 12) if k_ == 1 else r.integers(8, 16))):
                    kinds.append(k_); owner.append(-1); pen.append((f["x"] + 1, f["y"] + 1, f["w"] - 2, f["h"] - 2))
                    pos.append((f["x"] + r.uniform(1, f["w"] - 1), f["y"] + r.uniform(1, f["h"] - 1)))
        self.an_kind = np.array(kinds, np.int8)                 # 0 dog, 1 cow, 2 hen
        self.an_pos = np.array(pos, np.float32).reshape(-1, 2)
        self.an_owner = np.array(owner)
        self.an_pen = pen
        self.an_alive = np.ones(len(kinds), bool)
        self.an_breed = r.integers(0, 6, len(kinds))

