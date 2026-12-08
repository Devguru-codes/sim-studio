"""Sound model: every source has a loudness in dB at 1 m. Level at distance d is dB - 20*log10(d);
walls cost SC["wall_db"] per building boundary, earth over a bunker SC["earth_db"] more. A sound is
heard where it beats the ambient floor (SC["ambient_day"] / SC["ambient_night"] dB), so the same
gunshot carries ~5x farther at night. Mixed into engine.Sim."""
import json
import numpy as np

DT = 2.0
TICKS_PER_MIN = 30
SC = None   # set by engine

# (dB at 1 m, duration seconds, how much the dead care, how alarming to the living)
# Level at distance d is dB - 20*log10(d); walls cost 15 dB per building boundary, earth over a
# bunker 25 dB more. A sound is heard where it beats the ambient floor (45 dB by day, 30 at night),
# so the same gunshot carries ~5x farther at night.
SOUND = {
    "rifle": (112, 4, 1.0, 0.6), "shotgun": (110, 4, 1.0, 0.6), "pistol": (102, 4, 1.0, 0.5),
    "scream": (88, 6, 1.2, 0.4), "door_bash": (80, 4, 0.9, 0.3), "glass_break": (90, 4, 1.0, 0.3),
    "dog_bark": (86, 6, 0.8, 0.2), "car_alarm": (98, 600, 0.9, 0.2), "siren": (110, 300, 0.9, 0.5),
    "fire_alarm": (100, 2400, 0.9, 0.4), "church_bell": (108, 60, 0.9, 0.0), "helicopter": (112, 180, 0.7, 0.3),
    "rooster": (88, 90, 0.6, 0.0), "cow": (78, 4, 0.5, 0.0), "generator": (82, 3600, 0.7, 0.0),
    "music": (92, 3600, 0.8, 0.0), "running": (58, 2, 1.0, 0.0),
    "horn": (110, 2, 0.9, 0.2), "engine": (78, 2, 0.5, 0.0), "crash": (118, 3, 1.0, 0.5),
}
SOUND_ID = {k: i for i, k in enumerate(SOUND)}
SOUND_ARR = np.array([v for v in SOUND.values()], np.float32)



class SoundMixin:
    # ---- sound
    def emit(self, kind, x, y, bld=None, log=True):
        w = self.w
        L0, dur = SOUND[kind][0], SOUND[kind][1]
        if bld is None:
            bld = w.inside[int(min(max(x, 0), w.Wd - 1)), int(min(max(y, 0), w.Hd - 1))]
        row = np.array([[x, y, L0, self.t, dur / DT, SOUND_ID[kind], bld]], np.float32)
        self.noise = np.vstack([self.noise, row])
        if len(self.noise) > SC["max_sounds"]:
            # Over the cap: drop what ends soonest, never a long alarm just because it started earlier.
            end = self.noise[:, 3] + self.noise[:, 4]
            self.noise = self.noise[np.argsort(end)[-SC["max_sounds"]:]]
        if log and kind != "running":
            d, tm = self.clock()
            self.sounds.write(json.dumps({"tick": self.t, "day": d, "time": tm, "sound": kind, "x": round(float(x), 1),
                                          "y": round(float(y), 1), "db": L0, "dur_s": dur}) + "\n")

    def hearing(self, P, Pb, night):
        """Excess loudness (dB over ambient) of every live sound at each listener. Returns (sources, excess)."""
        w, t = self.w, self.t
        if not len(self.noise):
            return None, None
        self.noise = self.noise[(t - self.noise[:, 3]) < self.noise[:, 4]]          # drop finished sounds
        S = self.noise
        if not len(S):
            return None, None
        # Skip sounds that can't reach any listener: max range = 10^((dB - floor - 3) / 20).
        floor = SC["ambient_night"] if night else SC["ambient_day"]
        reach = 10 ** ((S[:, 2] - floor - 3) / 20)
        lo, hi_ = P.min(0) - reach[:, None], P.max(0) + reach[:, None]
        S = S[(S[:, 0] >= lo[:, 0]) & (S[:, 0] <= hi_[:, 0]) & (S[:, 1] >= lo[:, 1]) & (S[:, 1] <= hi_[:, 1])]
        if not len(S):
            return None, None
        d = np.maximum(1.0, np.linalg.norm(P[:, None, :] - S[None, :, :2], axis=2))
        L = S[None, :, 2] - 20 * np.log10(d)
        sb = S[:, 6].astype(int)
        diff = sb[None, :] != Pb[:, None]
        loss = np.where(diff, SC["wall_db"] * ((sb[None, :] >= 0).astype(np.float32) + (Pb[:, None] >= 0)), 0.0)
        if not hasattr(self, "_bunker_mask"):
            self._bunker_mask = np.array([k == "bunker" for k in w.kind] + [False])
        under = self._bunker_mask[np.where(sb >= 0, sb, -1)]
        below = self._bunker_mask[np.where(Pb >= 0, Pb, -1).astype(int)]           # listeners down there too
        loss = loss + np.where(diff & (under[None, :] | below[:, None]), SC["earth_db"], 0.0)
        ambient = floor
        return S, L - loss - ambient - 3.0

    def ambient_sounds(self, hour, day_i, hi):
        """Sounds the world makes on its own: roosters at dawn, the church bell at noon, bar music,
        the preppers' generator, cattle, car alarms set off by bodies in the street."""
        w, t, r = self.w, self.t, self.w.rng
        minute = int(t * DT // 60) % 1440
        if t % TICKS_PER_MIN:
            return
        if minute == 6 * 60:
            for b in range(w.nB):
                if w.kind[b] == "coop":
                    self.emit("rooster", *w.anchor[b], bld=-1)
        if minute == 12 * 60 and day_i <= 2 and "church" in w.kind and not w.breached[w.kind.index("church")]:
            self.emit("church_bell", *w.anchor[w.kind.index("church")], bld=-1)
            self.log("church_bell", note="the noon bell rang, as it always does")
        if minute in (20 * 60, 21 * 60, 22 * 60) and day_i == 1:
            for b in range(w.nB):
                if w.kind[b] == "bar" and len(hi) and (w.where(hi) == b).sum() >= 3:
                    self.emit("music", *w.anchor[b], bld=b, log=minute == 20 * 60)
        if minute in (20 * 60, 23 * 60):
            for b in range(w.nB):
                if w.kind[b] == "bunker" and len(hi) and (w.where(hi) == b).any():
                    self.emit("generator", *w.anchor[b], bld=b)
        if minute % 7 == 0:
            for a in np.flatnonzero(w.an_alive & (w.an_kind == 1))[:3]:
                if r.random() < 0.3:
                    self.emit("cow", *w.an_pos[a], bld=-1, log=False)
        if minute == 9 * 60 and day_i == 2 and "compound" in w.kind:
            self.emit("helicopter", *w.anchor[w.kind.index("compound")], bld=-1)
            self.log("helicopter", note="a Guard helicopter lifted off from Camp Greywater")

