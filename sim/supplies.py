"""Water, power and the things that run out. The grid fails a few days in and the taps run dry soon after
(only farm wells with power keep pumping). Generators keep a building's lights, fridge and well going
while their fuel lasts, and roar the whole time, so the dead come to them. Every building holds water
(bottles, a water-heater tank); people drink 3 L a day, ration when it runs low, and die of thirst in
about 3.5 days without it. When it's gone they carry jugs to the river; river water makes people sick
unless someone boils it, on a fire that lights the window at night. Fridge food spoils when the power
goes. On days 1-3 one adult from each household that heard the rumour walks to an open shop, queues,
and carries food and water home, so the shops crowd and empty. Hunger, thirst and sickness make
people slower and weaker. Mixed into engine.Sim; init_world() runs inside World so checkpoints carry it.
"""
import numpy as np

SC = None                                   # set by engine (scenario knobs)
A = None                                    # action ids, set by engine
HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT = 0, 1, 2, 3, 4
DT = 2.0
TPH = int(3600 / DT)                        # ticks per hour
SHOPS = ("store", "gas", "pharmacy", "bakery", "diner")
OPEN_24H = ("gas",)                         # the rest open 07:00-22:00


def init_world(w):
    """Stocks, generators and the outage timetable. Called once in World.__init__, after the people."""
    r, S = w.rng, SC["supplies"]
    w.t_power = int(r.uniform(*S["power_out_hours"])) * TPH      # whole hours: supplies_hour() runs on the hour
    w.t_taps = int(r.uniform(*S["taps_dry_hours"])) * TPH
    w.water_l = np.array([r.uniform(*S["water_l"].get(k, S["water_l"]["default"])) for k in w.kind], np.float32)
    for b in range(w.nB):                       # homes: bottles and jugs per person, plus the water-heater tank
        if w.kind[b] in S["heater_l"]:
            res = w.home == b
            w.water_l[b] = res.sum() * r.uniform(4, 12) + len(np.unique(w.household[res])) * S["heater_l"][w.kind[b]]
    w.water_raw = np.zeros(w.nB, np.float32)    # how much of a building's water (w.water_l) came out of the river
    w.boiling = np.zeros(w.nB, bool)            # a fire going to boil river water (lights the window)
    w.gen = np.array([k in S["generators"] or (k == "farmhouse" and r.random() < 0.5) for k in w.kind])
    w.fuel = np.where(w.gen, [r.uniform(*S["fuel_hours"].get(k, S["fuel_hours"]["default"])) for k in w.kind], 0).astype(np.float32)
    w.well = np.array([k == "farmhouse" for k in w.kind])
    w.runner = np.zeros(w.n, bool)              # the household's errand-runner: its first adult (18-70) in town
    for mem in w.members.values():
        ad = [i for i in mem if 18 <= w.years[i] <= 70 and not w.reserve[i]]
        if ad:
            w.runner[ad[0]] = True
    w.hh_size = np.array([len(w.members.get(h, ())) for h in range(int(w.household.max()) + 1)])
    w.shop_t = np.full(w.n, -1, np.int64)       # when this shopper is through the queue (-1: not queuing)
    w.thirst = np.zeros(w.n, np.float32)        # days without enough water
    w.sick = np.zeros(w.n, np.float32)          # hours of illness left
    w.carry_food = np.zeros(w.n, np.float32)    # what someone is carrying home (person-days, litres, of which river)
    w.carry_water = np.zeros(w.n, np.float32)
    w.carry_raw = np.zeros(w.n, np.float32)


class SuppliesMixin:
    def weak(self, idx):
        """1 = fit; hunger, thirst and sickness take it down to 0.2."""
        w = self.w
        return np.clip(1 - 0.25 * np.minimum(1, w.hunger[idx] / 14) - 0.5 * np.minimum(1, w.thirst[idx] / 3)
                       - 0.35 * (w.sick[idx] > 0), 0.2, 1)

    def powered(self, occupied):
        """Buildings with electricity: the grid, or a running generator with fuel and someone to start it."""
        w = self.w
        return np.full(w.nB, True) if self.t < w.t_power else w.gen & (w.fuel > 0) & occupied

    def taps_on(self):
        return self.t < self.w.t_taps

    def nearest_river(self, i):
        w = self.w
        here = w.cell(w.pos[i:i + 1])[0]
        return w.T_RIVER + int(np.argmin(w.field[w.T_RIVER:w.T_RIVER + len(w.river_pts), here[0] * w.Hd + here[1]]))

    def open_shops(self):
        w, h = self.w, (self.t // TPH) % 24
        return np.isin(w.kind, SHOPS) & ~w.breached & (w.food > 20) & (np.isin(w.kind, OPEN_24H) | ((h >= 7) & (h < 22)))

    def nearest_shop(self, i):
        w = self.w
        here = w.cell(w.pos[i:i + 1])[0]
        dist = np.where(self.open_shops(), w.field[:w.nB, here[0] * w.Hd + here[1]], np.inf)
        return int(np.argmin(dist)) if np.isfinite(dist.min()) else int(w.home[i])

    def shop_check(self, hi):
        """Every sim minute: shoppers inside their shop queue 5-15 min, then carry food and water home."""
        w, t, r, S = self.w, self.t, self.w.rng, SC["supplies"]
        w.shop_t[hi[(w.shop_t[hi] >= 0) & (w.action[hi] != A["stock_up"])]] = -1     # gave up (fled, hid...)
        sh = hi[(w.action[hi] == A["stock_up"])]
        for i, b in zip(sh, self._bld[sh]):
            if b != w.target[i]:
                continue
            if w.shop_t[i] < 0:
                w.shop_t[i] = t + int(r.uniform(5, 15) * 60 / DT)                   # the queue
                continue
            if t < w.shop_t[i]:
                continue
            n, home = int(w.hh_size[w.household[i]]), int(w.home[i])
            f = max(0.0, min(w.food[b] - 1, 4 * n, S["carry_days"])); wl = max(0.0, min(w.water_l[b], 12 * n, S["carry_l"] * 2))
            w.food[b] -= f; w.carry_food[i] += f; w.water_l[b] -= wl; w.carry_water[i] += wl
            w.shop_t[i] = -1
            w.action[i] = A["shelter"]; w.target[i] = home; w.commit_until[i] = t + 45
            where = w.plan["buildings"][b]["name"] or w.kind[b]
            if i in w.names:
                self.log("panic_buying", int(i), building=where, food_days=round(f), water_l=round(wl))
            else:
                self.once("panic_buying", "panic_buying", who=int(i), building=where,
                          note="everyone heard the same rumour: water, cans, batteries")
            if w.food[b] <= 20:
                self.once(f"empty{b}", "shelves_empty", bid=int(b), building=where)

    def fetch_water_check(self, hi):
        """Every sim minute: water carriers who reached the river fill their jugs and head home."""
        w, S = self.w, SC["supplies"]
        fw = hi[w.action[hi] == A["fetch_water"]]
        for i in fw:
            x, y = w.cell(w.pos[i:i + 1])[0]
            if w.water[max(0, x - 2):x + 3, max(0, y - 2):y + 3].any():          # w.water: the river/pond cells
                w.carry_water[i] += S["carry_l"]
                w.carry_raw[i] += S["carry_l"]
                w.action[i] = A["shelter"]; w.target[i] = w.home[i]
                if i in w.names:
                    self.log("fetched_water", i, litres=S["carry_l"])
                else:
                    self.once("first_river_water", "fetched_water", who=i, litres=S["carry_l"],
                              note="the taps are dry; the river is the only water left")

    def deliver(self, hi):
        """Every sim minute: what people carried reaches the house only when they do (die on the way: it's lost)."""
        w = self.w
        c = hi[((w.carry_food[hi] > 0) | (w.carry_water[hi] > 0)) & (self._bld[hi] == w.home[hi])]
        if len(c):
            np.add.at(w.food, w.home[c], w.carry_food[c])
            np.add.at(w.water_l, w.home[c], w.carry_water[c])
            np.add.at(w.water_raw, w.home[c], w.carry_raw[c])
            w.carry_food[c] = 0; w.carry_water[c] = 0; w.carry_raw[c] = 0

    def supplies_hour(self, hi):
        w, t, r, S = self.w, self.t, self.w.rng, SC["supplies"]
        hb = w.where(hi)
        occupied = np.bincount(np.maximum(hb, 0)[hb >= 0], minlength=w.nB) > 0
        if t == w.t_power:
            hosp = w.kind.index("hospital")
            self.log("power_out", bid=hosp, building=w.plan["buildings"][hosp]["name"] or "the hospital",
                     generators=int(w.gen.sum()), note="the grid goes down; only generators keep the lights on")
        if t == w.t_taps:
            b = int(np.argmax(np.bincount(np.maximum(hb, 0), minlength=w.nB))) if len(hb) else 0
            self.log("taps_dry", bid=b, building=w.plan["buildings"][b]["name"] or w.kind[b],
                     note="the water tower is empty and the pumps have no power; the taps run dry")
        pw = self.powered(occupied)
        # Generators: burn fuel, and roar. Everything dead within earshot comes to look.
        if t >= w.t_power:
            run = np.flatnonzero(w.gen & (w.fuel > 0) & occupied)
            for b in run:
                w.fuel[b] -= 1
                self.emit("generator", *w.anchor[b], bld=b, log=False)
                if w.fuel[b] <= 0:
                    self.log("generator_died", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b],
                             note="the generator coughs and stops; the fuel is gone")
        # The fridge: 4 hours without power and the perishables are gone.
        if t == w.t_power + 4 * TPH:
            spoil = np.array([S["perishable"].get(k, S["perishable"]["default"]) for k in w.kind]) * ~pw
            lost = float((w.food * spoil).sum())
            w.food *= (1 - spoil).astype(np.float32)
            self.log("food_spoiled", bid=int(w.kind.index("store")) if "store" in w.kind else 0, person_days=round(lost),
                     note="no power for four hours: everything in the fridges is going off")
        # Drinking. Taps (and wells with power) are free; otherwise the building's stock, rationed when low.
        boiling = w.boiling
        boiling[:] = False
        # Carriers drink from their own jugs first, wherever they are.
        cw = hi[w.carry_water[hi] > 0]
        carrying = np.zeros(w.n, bool); carrying[cw] = True
        if len(cw):
            sip = np.minimum(w.carry_water[cw], S["drink_l"] / 24)
            w.carry_raw[cw] *= 1 - sip / w.carry_water[cw]
            w.carry_water[cw] -= sip
            w.thirst[cw] = np.maximum(0, w.thirst[cw] + (1 - sip / (S["drink_l"] / 24)) / 24 - sip / (S["drink_l"] / 24) * 2 / 24)
        for b in np.unique(hb):
            ppl = hi[hb == b]
            ppl = ppl[~carrying[ppl]]
            if not len(ppl):
                continue
            if b < 0:
                if not self.taps_on():
                    w.thirst[ppl] += 1 / 24              # out in the open with nothing to drink
                continue
            if self.taps_on() or (w.well[b] and pw[b]):
                w.thirst[ppl] = np.maximum(0, w.thirst[ppl] - 2 / 24)
                continue
            per_day = len(ppl) * S["drink_l"]
            ration = t >= S["ration_from_hour"] * TPH and w.water_l[b] < per_day * S["ration_days"]
            want = per_day / 24 * (0.5 if ration else 1)
            got = min(w.water_l[b], want)
            raw = w.water_raw[b] / max(w.water_l[b], 1e-6) * got
            w.water_l[b] -= got; w.water_raw[b] = max(0, w.water_raw[b] - raw)
            short = 1 - got / max(want, 1e-6)
            w.thirst[ppl] = np.maximum(0, w.thirst[ppl] + (short + 0.3 * ration) / 24 - (1 - short) * (not ration) * 2 / 24)
            if ration:
                self.once(f"ration_w{b}", "rationing", bid=int(b), building=w.plan["buildings"][b]["name"] or w.kind[b],
                          people=len(ppl), what="water")
            if raw > 0:                                  # river water: boiled if anyone here knows how, else it makes people ill
                if ((w.skill[ppl] >= 4) | (w.medic[ppl] >= 5)).any():
                    boiling[b] = True
                else:
                    ill = ppl[(w.sick[ppl] <= 0) & (r.random(len(ppl)) < S["sick_per_day_raw"] / 24 * raw / got)]
                    w.sick[ill] = r.uniform(*S["sick_hours"], len(ill))
                    for i in ill[:1]:
                        self.once("first_sick", "got_sick", who=int(i), note="unboiled river water")
        # A fire for boiling water lights the window at night, like any lamp (Sim.decide keeps dark what has no light).
        night = (t // TPH) % 24 < 6 or (t // TPH) % 24 >= 20
        w.lit |= boiling & night
        # Sickness wears off (faster with a medic in the room); now and then it kills the very young or old.
        med_b = set(hb[(w.medic[hi] >= 7) & (hb >= 0)].tolist())
        sick = hi[w.sick[hi] > 0]
        if len(sick):
            w.sick[sick] -= np.where(np.isin(w.where(sick), list(med_b)), 2, 1)
            frail = sick[((w.years[sick] < 5) | (w.years[sick] > 75)) & (r.random(len(sick)) < S["sick_death_per_hour"])]
            self.dies(frail, "died_of_illness")
        self.dies(hi[w.thirst[hi] > S["thirst_days"]], "died_of_thirst")

    def dies(self, idx, kind=None):
        """Death without a head wound: the body gets up on the next tick. kind: what to log (named people, and the first)."""
        w = self.w
        idx = np.atleast_1d(idx)
        idx = idx[w.state[idx] <= INFECTED]
        w.state[idx] = INFECTED
        w.turn_at[idx] = self.t + 1
        for i in idx if kind else ():
            if i in w.names:
                self.log(kind, int(i))
            else:
                self.once(f"first_{kind}", kind, who=int(i))
