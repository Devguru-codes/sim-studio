"""Water, power and the things that run out. The grid fails a few days in and the taps run dry soon after
(only farm wells with power keep pumping). Generators keep a building's lights, fridge and well going
while their fuel lasts, and roar the whole time, so the dead come to them. Every building holds water
(bottles, a water-heater tank); people drink 3 L a day, ration when it runs low, and die of thirst in
about 3.5 days without it. When it's gone they carry jugs to the river; river water makes people sick
unless someone boils it, on a fire that lights the window at night. Fridge food spoils when the power
goes. On days 1-3 people who heard the rumour clear the shelves. Hunger, thirst and sickness make
people slower and weaker. Mixed into engine.Sim; init_world() runs inside World so checkpoints carry it.
"""
import numpy as np

SC = None                                   # set by engine (scenario knobs)
A = None                                    # action ids, set by engine
HUMAN, INFECTED, ZOMBIE, DEAD, ABSENT = 0, 1, 2, 3, 4
DT = 2.0
TPH = int(3600 / DT)                        # ticks per hour
SHOPS = ("store", "gas", "pharmacy", "bakery", "diner")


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
    w.thirst = np.zeros(w.n, np.float32)        # days without enough water
    w.sick = np.zeros(w.n, np.float32)          # hours of illness left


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

    def fetch_water_check(self, hi):
        """Every sim minute: water carriers who reached the river fill their jugs and head home."""
        w, S = self.w, SC["supplies"]
        fw = hi[w.action[hi] == A["fetch_water"]]
        for i in fw:
            x, y = w.cell(w.pos[i:i + 1])[0]
            if w.water[max(0, x - 2):x + 3, max(0, y - 2):y + 3].any():          # w.water: the river/pond cells
                w.water_l[w.home[i]] += S["carry_l"]
                w.water_raw[w.home[i]] += S["carry_l"]
                w.action[i] = A["shelter"]; w.target[i] = w.home[i]
                if i in w.names:
                    self.log("fetched_water", i, litres=S["carry_l"])
                else:
                    self.once("first_river_water", "fetched_water", who=i, litres=S["carry_l"],
                              note="the taps are dry; the river is the only water left")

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
        # Panic buying, days 1-3: households that heard the rumour clear the shelves.
        if t < 72 * TPH:
            shops = np.flatnonzero(np.isin(w.kind, SHOPS) & ~w.breached & (w.food > 20))
            aware_hh = np.unique(w.household[hi[(w.aware[hi] > 0) & (w.state[hi] == HUMAN)]])
            for hh in aware_hh[r.random(len(aware_hh)) < S["panic_buy_per_hour"]]:
                if not len(shops):
                    break
                mem = w.members[int(hh)]
                home, n = int(w.home[mem[0]]), len(mem)
                if w.breached[home] or w.food[home] > 10 * n:
                    continue
                s = int(r.choice(shops))
                f = min(w.food[s] - 1, 4 * n); wl = min(w.water_l[s], 12 * n)
                w.food[s] -= f; w.food[home] += f; w.water_l[s] -= wl; w.water_l[home] += wl
                self.once("panic_buying", "panic_buying", bid=s, building=w.plan["buildings"][s]["name"] or w.kind[s],
                          note="people who heard the rumour clear the shelves: water, cans, batteries")
                if w.food[s] <= 20:
                    self.once(f"empty{s}", "shelves_empty", bid=s, building=w.plan["buildings"][s]["name"] or w.kind[s])
        # Drinking. Taps (and wells with power) are free; otherwise the building's stock, rationed when low.
        boiling = w.boiling
        boiling[:] = False
        for b in np.unique(hb):
            ppl = hi[hb == b]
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
