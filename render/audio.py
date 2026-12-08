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
        f = np.where((t * 2) % 1 < 0.5, 900, 1350)
        return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.35
    if kind in ("siren",):
        t = np.arange(n(4)) / SR
        f = 900 + 500 * np.sin(2 * np.pi * 0.5 * t)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.6
    if kind == "fire_alarm":
        t = np.arange(n(3)) / SR
        ring = np.sign(np.sin(2 * np.pi * 18 * t)) * 0.5 + 0.5
        return (np.sin(2 * np.pi * 1100 * t) + 0.5 * np.sin(2 * np.pi * 2300 * t)) * ring * 0.4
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
        return _lp(v, 4) * np.minimum(1, t / 0.02) * np.minimum(1, (1.2 - t) / 0.05)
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


def mix_shot(run, t0_tick, seconds, speed, center, out_wav, dt=2.0):
    """Every logged sound in the shot's time window, placed by distance from the camera centre."""
    from sound_table import SOUND
    sfx = bank()
    n = int(seconds * SR)
    track = np.zeros(n)
    t1 = t0_tick + seconds * speed / dt
    hour = (t0_tick * dt / 3600) % 24
    track += ambient(seconds, hour < 6 or hour >= 20)
    ticks, rows = sound_log(run)
    # Look back an hour: an alarm or generator that started before the shot is still sounding in it.
    for e in rows[bisect.bisect_left(ticks, t0_tick - 3600 / dt):bisect.bisect_right(ticks, t1)]:
        if e["tick"] + e.get("dur_s", 4) / dt < t0_tick - 2:
            continue                                                # over before the shot starts
        d = max(5.0, math.hypot(e["x"] - center[0], e["y"] - center[1]))
        level = e["db"] - 20 * math.log10(d)                       # what the camera would hear
        gain = 10 ** ((level - 70) / 20)
        if gain < 0.01:
            continue
        clip = sfx.get(e["sound"])
        lead = (e["tick"] - t0_tick) * dt / speed                  # seconds into the shot it starts (< 0: already going)
        start = int(max(0.0, lead) * SR)
        if clip is None or start >= n:
            continue
        long_ = e.get("dur_s", 4) > 10
        if lead < 0 and not long_:
            continue                                                # a short bang that started earlier is over
        loops = int(min(e.get("dur_s", 4), seconds * speed - min(0.0, lead)) / (len(clip) / SR)) + 2 if long_ else 1
        seg = np.tile(clip, loops)
        skip = int(-min(0.0, lead) * SR) % len(clip) if long_ else 0         # join a looping sound mid-cycle
        left = (e["tick"] + e.get("dur_s", 4) / dt - t0_tick) * dt / speed if long_ else seconds   # long ones stop on time
        seg = seg[skip:skip + min(n - start, int(max(0.0, left) * SR) - start)] * min(gain, 1.5)
        track[start:start + len(seg)] += _lp(seg, int(1 + min(30, d / 15)))   # distance muffles highs
    peak = np.abs(track).max()
    if peak > 0.95:
        track *= 0.95 / peak
    sf.write(out_wav, np.stack([track, track], 1).astype(np.float32), SR)


_tts = None


def narrate(text, out_wav, voice="am_michael", speed=0.95):
    """Kokoro TTS (local, free). Returns seconds of speech."""
    global _tts
    if _tts is None:
        from kokoro_onnx import Kokoro
        m = os.path.join(HERE, "..", "models")
        _tts = Kokoro(os.path.join(m, "kokoro-v1.0.onnx"), os.path.join(m, "voices-v1.0.bin"))
    samples, sr = _tts.create(text, voice=voice, speed=speed, lang="en-us")
    sf.write(out_wav, samples, sr)
    return len(samples) / sr
