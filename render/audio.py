"""Audio, all free: procedurally synthesized sound effects for every simulated sound type, a mixer
that places each logged sound by its time and its distance from the camera, an ambient bed, and
narration with Kokoro TTS (Apache-2.0, runs locally).
"""
import bisect, json, math, os
import numpy as np
import soundfile as sf

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
_rng = np.random.default_rng(11)


def _env(n, a=0.002, d=0.2):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)


def _lp(x, k):
    """Cheap low-pass: moving average of k samples."""
    if k <= 1:
        return x
    return np.convolve(x, np.ones(k) / k, mode="same")


def _noise(sec):
    return _rng.standard_normal(int(sec * SR))


def _tone(f, sec, amp=1.0):
    t = np.arange(int(sec * SR)) / SR
    return amp * np.sin(2 * np.pi * np.cumsum(np.broadcast_to(f, t.shape)) / SR) if np.ndim(f) else amp * np.sin(2 * np.pi * f * t)


def synth(kind):
    n = lambda s: int(s * SR)
    if kind in ("rifle", "shotgun", "pistol"):
        dur = {"rifle": 1.6, "shotgun": 1.8, "pistol": 1.0}[kind]
        crack = _noise(dur) * _env(n(dur), 0.0005, 0.015)
        boom = _lp(_noise(dur), 40 if kind != "pistol" else 18) * _env(n(dur), 0.001, 0.25 if kind != "pistol" else 0.12) * 6
        tail = _lp(_noise(dur), 120) * _env(n(dur), 0.05, 0.6) * 3                 # echo off buildings
        return crack * 0.6 + boom + tail
    if kind == "scream":
        t = np.arange(n(1.4)) / SR
        f = 750 + 380 * np.sin(2 * np.pi * 5.5 * t) * (1 - t / 1.4) + 200 * (1 - t)
        v = sum(np.sin(2 * np.pi * np.cumsum(f * h) / SR) / h for h in (1, 2, 3, 4))
        return v * np.minimum(1, t / 0.05) * np.minimum(1, (1.4 - t) / 0.4) * 0.5 + _noise(1.4) * 0.05
    if kind == "door_bash":
        return _lp(_noise(0.5), 30) * _env(n(0.5), 0.001, 0.08) * 6 + _tone(70, 0.5) * _env(n(0.5), 0.001, 0.1)
    if kind == "glass_break":
        x = np.zeros(n(1.2))
        for _ in range(40):
            s = int(_rng.uniform(0, 0.8) * SR)
            f = _rng.uniform(2500, 7000)
            seg = _tone(f, 0.15) * _env(n(0.15), 0.0005, 0.03)
            x[s:s + len(seg)] += seg[:len(x) - s] * _rng.uniform(0.2, 0.6)
        return x + _noise(1.2) * _env(n(1.2), 0.001, 0.1) * 0.6
    if kind == "dog_bark":
        x = np.zeros(n(1.6))
        for k in range(3):
            t = np.arange(n(0.18)) / SR
            f = 520 - 900 * t
            b = (np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.4 * _lp(_noise(0.18), 3)) * _env(len(t), 0.005, 0.06)
            s = int(k * 0.42 * SR)
            x[s:s + len(b)] += b
        return x
    if kind == "car_alarm":
        t = np.arange(n(4)) / SR
        f = np.where((t * 2) % 1 < 0.5, 700, 950)
        return _lp(np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)), 14) * 0.3          # rounded: a distant chirp
    if kind in ("siren",):
        t = np.arange(n(4)) / SR
        f = 620 + 230 * np.sin(2 * np.pi * 0.35 * t - np.pi / 2)           # a slow, low wail from across town
        v = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.3 * np.sin(4 * np.pi * np.cumsum(f) / SR)
        return _lp(v, 6) * np.minimum(1, t / 0.6) * 0.5
    if kind == "fire_alarm":
        t = np.arange(n(3)) / SR
        ring = np.sign(np.sin(2 * np.pi * 18 * t)) * 0.5 + 0.5
        return (np.sin(2 * np.pi * 900 * t) + 0.3 * np.sin(2 * np.pi * 1800 * t)) * _lp(ring, 200) * 0.3
    if kind == "church_bell":
        t = np.arange(n(6)) / SR
        x = np.zeros_like(t)
        for k in range(3):
            tt = np.clip(t - k * 2.0, 0, None)
            on = t >= k * 2.0
            x += on * sum(a * np.sin(2 * np.pi * f * tt) * np.exp(-tt / d) for f, a, d in
                          ((220, 1, 3), (440, 0.6, 2.2), (523, 0.5, 1.6), (660, 0.3, 1.2), (880, 0.2, 0.8)))
        return x * 0.35
    if kind == "helicopter":
        t = np.arange(n(4)) / SR
        chop = (np.sin(2 * np.pi * 18 * t) > 0.6).astype(float)
        return _lp(_noise(4), 12) * (0.3 + chop) * 1.2
    if kind == "rooster":
        t = np.arange(n(1.8)) / SR
        f = np.interp(t, [0, 0.3, 0.6, 1.2, 1.8], [500, 900, 1100, 950, 600])
        v = sum(np.sin(2 * np.pi * np.cumsum(f * h) / SR) / h for h in (1, 2, 3))
        return v * np.minimum(1, t / 0.05) * np.minimum(1, (1.8 - t) / 0.3) * 0.4
    if kind == "cow":
        t = np.arange(n(1.8)) / SR
        f = np.interp(t, [0, 0.4, 1.4, 1.8], [110, 160, 150, 100])
        v = sum(np.sin(2 * np.pi * np.cumsum(f * h) / SR) / h ** 0.7 for h in range(1, 8))
        return v * np.minimum(1, t / 0.2) * np.minimum(1, (1.8 - t) / 0.4) * 0.15
    if kind == "generator":
        t = np.arange(n(4)) / SR
        return (np.sign(np.sin(2 * np.pi * 60 * t)) * 0.2 + _lp(_noise(4), 8) * 0.3)
    if kind == "music":
        t = np.arange(n(4)) / SR
        kick = sum(np.sin(2 * np.pi * 55 * (t - b)) * np.exp(-(t - b) / 0.08) * (t >= b) for b in np.arange(0, 4, 0.5))
        bass = np.sin(2 * np.pi * 82 * t) * 0.3
        return _lp(kick + bass, 20) * 0.6                     # muffled through walls
    if kind == "running":
        x = np.zeros(n(1.0))
        for k in range(4):
            s = int(k * 0.25 * SR)
            st = _lp(_noise(0.06), 6) * _env(n(0.06), 0.001, 0.02)
            x[s:s + len(st)] += st
        return x
    if kind == "horn":
        t = np.arange(n(1.2)) / SR
        v = sum(np.sign(np.sin(2 * np.pi * f * t)) * 0.3 for f in (415, 523))       # two-tone car horn
        return _lp(v, 12) * np.minimum(1, t / 0.02) * np.minimum(1, (1.2 - t) / 0.05)
    if kind == "engine":
        t = np.arange(n(2.0)) / SR
        f = 38 + 6 * np.sin(2 * np.pi * 0.7 * t)
        v = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.5 * np.sign(np.sin(2 * np.pi * np.cumsum(f * 2) / SR))
        return _lp(v + _noise(2.0) * 0.3, 30) * 0.5
    if kind == "crash":
        x = _lp(_noise(2.0), 6) * _env(n(2.0), 0.001, 0.12) * 4                  # impact
        x += np.pad(synth("glass_break"), (0, n(2.0) - n(1.2))) * 0.5
        x += _lp(_noise(2.0), 60) * _env(n(2.0), 0.01, 0.6)                     # metal settling
        return x
    return np.zeros(n(0.5))


def bank():
    """Synthesize once, cache as WAVs in render/sfx/."""
    from sound_table import SOUND
    d = os.path.join(HERE, "sfx")
    os.makedirs(d, exist_ok=True)
    out = {}
    for k in SOUND:
        p = os.path.join(d, f"{k}.wav")
        if not os.path.exists(p):
            x = synth(k)
            sf.write(p, (x / (np.abs(x).max() + 1e-9) * 0.9).astype(np.float32), SR)
        out[k] = sf.read(p)[0]
    return out


def ambient(sec, night):
    """Wind (and crickets at night)."""
    n = int(sec * SR)
    wind = _lp(_rng.standard_normal(n), 400) * 0.08
    wind *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * np.arange(n) / SR)
    if night:
        t = np.arange(n) / SR
        crick = np.sin(2 * np.pi * 4300 * t) * ((np.sin(2 * np.pi * 14 * t) > 0.7) & (np.sin(2 * np.pi * 0.6 * t) > 0)) * 0.015
        wind = wind + crick
    return wind


_log = {}


def sound_log(run):
    """sounds.jsonl, read once per process (a 100-day run logs ~700,000 sounds), with its ticks for bisect."""
    if run not in _log:
        rows = [json.loads(l) for l in open(os.path.join(run, "sounds.jsonl")) if l.endswith("\n")]   # the sim may still be writing
        _log[run] = ([e["tick"] for e in rows], rows)
    return _log[run]


QUIET = {"running", "engine"}                 # constant texture under everything, not moments: never mixed or drawn
LEVEL = {"siren": 0.3, "car_alarm": 0.25, "fire_alarm": 0.25, "horn": 0.3, "generator": 0.25, "music": 0.3,
         "rifle": 0.55, "shotgun": 0.55, "pistol": 0.5, "scream": 0.4}       # the rest: 0.45 (narration sits on top at 1.6)
ONCE_S = 2.6                                   # a long sound is a short cue: the picture shows the rest


def pick(run, t0_tick, seconds, speed, center, size, dt=2.0, most=3):
    """The sounds a shot uses: only ones made inside the frame (a scream from off screen is noise, not story), one of
    each kind (its loudest), at most `most`. compose.py draws the same ones. Maps (size >= 500) use none.
    -> [{sound, x, y, lead (video s into the shot), gain}]"""
    if size >= 500:
        return []
    ticks, rows = sound_log(run)
    t1 = t0_tick + seconds * speed / dt
    best = {}
    # Look back an hour: an alarm or generator that started before the shot is still sounding in it.
    for e in rows[bisect.bisect_left(ticks, t0_tick - 3600 / dt):bisect.bisect_right(ticks, t1)]:
        dur = e.get("dur_s", 4)
        if e["sound"] in QUIET or e["tick"] + dur / dt < t0_tick - 2:
            continue                                                # over before the shot starts
        if e["tick"] < t0_tick and dur <= 10:
            continue                                                # a short bang that started earlier is over
        d = max(5.0, math.hypot(e["x"] - center[0], e["y"] - center[1]))
        gain = 10 ** ((e["db"] - 20 * math.log10(d) - 70) / 20)    # what the camera would hear
        lead = max(0.0, (e["tick"] - t0_tick) * dt / speed)
        if gain < 0.03 or lead > seconds - 1.0 or d > 0.45 * size:   # quiet, too late, or out of frame
            continue
        if gain > best.get(e["sound"], {}).get("gain", 0):
            best[e["sound"]] = {"sound": e["sound"], "x": e["x"], "y": e["y"], "lead": lead, "gain": gain, "d": d}
    return sorted(best.values(), key=lambda s: -s["gain"])[:most]


def mix_shot(run, t0_tick, seconds, speed, center, size, out_wav, dt=2.0):
    """The shot's ambient bed plus each picked sound once, soft, placed by its distance from the camera centre."""
    sfx = bank()
    n = int(seconds * SR)
    hour = (t0_tick * dt / 3600) % 24
    track = ambient(seconds, hour < 6 or hour >= 20)
    for s in pick(run, t0_tick, seconds, speed, center, size, dt):
        clip = sfx.get(s["sound"])
        if clip is None:
            continue
        seg = clip[:int(ONCE_S * SR)].copy()
        fade = min(len(seg), int(0.6 * SR))
        seg[-fade:] *= np.linspace(1, 0, fade)                      # trimmed sounds end softly, never cut
        seg[:int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))[:len(seg)]
        start = int(s["lead"] * SR)
        seg = _lp(seg[:n - start], int(1 + min(30, s["d"] / 15))) * min(s["gain"], 1.0) * LEVEL.get(s["sound"], 0.45)   # distance muffles highs
        track[start:start + len(seg)] += seg
    peak = np.abs(track).max()
    if peak > 0.95:
        track *= 0.95 / peak
    sf.write(out_wav, np.stack([track, track], 1).astype(np.float32), SR)


_tts = None


def narrate(text, out_wav, voice="am_michael", speed=1.05):          # ~155 words a minute, the format's pace
    """Kokoro TTS (local, free). Returns seconds of speech."""
    global _tts
    if _tts is None:
        from kokoro_onnx import Kokoro
        m = os.path.join(HERE, "..", "models")
        _tts = Kokoro(os.path.join(m, "kokoro-v1.0.onnx"), os.path.join(m, "voices-v1.0.bin"))
    samples, sr = _tts.create(text, voice=voice, speed=speed, lang="en-us")
    sf.write(out_wav, samples, sr)
    return len(samples) / sr
