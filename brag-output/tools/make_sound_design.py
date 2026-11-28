"""Synthesise the film's sound design: soft beds and transition sounds, no music.

Everything is generated from seeded noise and sine waves, so the files are
reproducible and carry no licence questions.

    python tools/make_sound_design.py   (from brag-output/)
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

SR = 44100
OUT = Path(__file__).resolve().parents[1] / "composition" / "assets" / "sfx" / "design"
rng = np.random.default_rng(20261128)


def t_axis(sec: float) -> np.ndarray:
    return np.arange(int(sec * SR)) / SR


def db(x: float) -> float:
    return 10 ** (x / 20)


def one_pole_lp(x: np.ndarray, hz: float | np.ndarray) -> np.ndarray:
    """One-pole low-pass; hz may vary per sample."""
    if np.isscalar(hz):
        a = float(np.exp(-2 * np.pi * hz / SR))
        return lfilter([1 - a], [1, -a], x)
    hz = np.broadcast_to(np.asarray(hz, dtype=float), x.shape)
    a = np.exp(-2 * np.pi * hz / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def lp(x: np.ndarray, hz) -> np.ndarray:
    return one_pole_lp(one_pole_lp(x, hz), hz)


def hp(x: np.ndarray, hz) -> np.ndarray:
    return x - lp(x, hz)


def bp(x: np.ndarray, lo, hi) -> np.ndarray:
    return lp(hp(x, lo), hi)


def pink(n: int) -> np.ndarray:
    white = rng.standard_normal(n)
    spec = np.fft.rfft(white)
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    return np.fft.irfft(spec / np.sqrt(f), n)


def brown(n: int) -> np.ndarray:
    x = np.cumsum(rng.standard_normal(n))
    return hp(x, 20)


def norm_peak(x: np.ndarray, peak_db: float) -> np.ndarray:
    return x / (np.max(np.abs(x)) + 1e-12) * db(peak_db)


def norm_rms(x: np.ndarray, rms_db: float) -> np.ndarray:
    return x / (np.sqrt(np.mean(x ** 2)) + 1e-12) * db(rms_db)


def fade(x: np.ndarray, fin: float, fout: float) -> np.ndarray:
    n = len(x)
    env = np.ones(n)
    a, b = int(fin * SR), int(fout * SR)
    if a:
        env[:a] = np.linspace(0, 1, a) ** 2
    if b:
        env[n - b:] = np.minimum(env[n - b:], np.linspace(1, 0, b) ** 2)
    return x * env


def pan(x: np.ndarray, p) -> np.ndarray:
    """p in [-1, 1] (constant or per sample), equal-power."""
    p = np.broadcast_to(np.asarray(p, dtype=float), x.shape)
    ang = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(ang), x * np.sin(ang)], axis=1)


def write(name: str, st: np.ndarray) -> None:
    if st.ndim == 1:
        st = np.stack([st, st], axis=1)
    st = np.clip(st, -1, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())
    print(f"{name:12} {len(st) / SR:6.2f}s")


def room(sec: float = 50.0) -> None:
    """Hospital room tone: soft air, ventilation hum, a distant monitor."""
    t = t_axis(sec)
    n = len(t)
    left, right = lp(pink(n), 1100), lp(pink(n), 1100)
    hum = 0.25 * np.sin(2 * np.pi * 60 * t) + 0.12 * np.sin(2 * np.pi * 120 * t)
    base = np.stack([norm_rms(left, -44) + hum * db(-52), norm_rms(right, -44) + hum * db(-52)], axis=1)
    beep = np.zeros(n)
    for k in np.arange(0.4, sec, 1.05):
        i0, length = int(k * SR), int(0.09 * SR)
        if i0 + length >= n:
            break
        tt = np.arange(length) / SR
        env = np.minimum(1, tt / 0.006) * np.minimum(1, (0.09 - tt) / 0.03)
        beep[i0:i0 + length] += np.sin(2 * np.pi * 940 * tt) * env
    beep = lp(beep, 3000) * db(-40)
    st = base + pan(beep, 0.45)
    write("room.wav", np.stack([fade(st[:, 0], 1.2, 2.5), fade(st[:, 1], 1.2, 2.5)], axis=1))


def air(sec: float = 150.0) -> None:
    """Clean product bed: warm, wide, slowly breathing air. Not a tone, not music."""
    t = t_axis(sec)
    n = len(t)
    lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.06 * t)
    chans = []
    for _ in range(2):
        low = lp(brown(n), 380)
        sheen = bp(pink(n), 1800, 5200)
        chans.append((norm_rms(low, -43) + norm_rms(sheen, -55)) * lfo)
    sub = np.sin(2 * np.pi * 55 * t) * db(-52)
    st = np.stack([chans[0] + sub, chans[1] + sub], axis=1)
    write("air.wav", np.stack([fade(st[:, 0], 3, 3), fade(st[:, 1], 3, 3)], axis=1))


def whoosh(name: str = "whoosh.wav", sec: float = 0.55, direction: int = -1) -> None:
    """Band-passed air swept through the frame (right to left by default)."""
    t = t_axis(sec)
    x = rng.standard_normal(len(t))
    pos = t / sec
    centre = 300 + 2600 * np.sin(np.pi * pos) ** 2
    y = bp(x, centre * 0.5, centre * 1.6)
    env = np.sin(np.pi * np.clip(pos * 1.1, 0, 1)) ** 2
    write(name, pan(norm_peak(y * env, -12), direction * (1 - 2 * pos) * 0.8))


def riser(sec: float = 1.8) -> None:
    t = t_axis(sec)
    pos = t / sec
    x = hp(rng.standard_normal(len(t)), 400 + 3600 * pos)
    tone = np.sin(2 * np.pi * np.cumsum(180 * 4 ** pos) / SR) * 0.35
    env = pos ** 2.2
    y = (lp(x, 6000) + tone) * env
    y[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    write("riser.wav", norm_peak(y, -14))


def impact(sec: float = 1.6) -> None:
    """Warm sub thump with a soft transient: lands a reveal without a crack."""
    t = t_axis(sec)
    freq = 38 + 22 * np.exp(-t / 0.08)
    body = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t / 0.38)
    knock = lp(rng.standard_normal(len(t)), 900) * np.exp(-t / 0.035) * 0.6
    y = (body + knock) * np.minimum(1, t / 0.003)
    write("impact.wav", norm_peak(y, -6))


def heart(sec: float = 0.8) -> None:
    t = t_axis(sec)
    y = np.zeros(len(t))
    for start, f, amp in ((0.0, 56, 1.0), (0.27, 48, 0.7)):
        tt = np.clip(t - start, 0, None)
        on = t >= start
        y += on * amp * np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.07) * np.minimum(1, tt / 0.004)
    write("heart.wav", norm_peak(lp(y, 400), -8))


def tick(sec: float = 0.04) -> None:
    t = t_axis(sec)
    click = bp(rng.standard_normal(len(t)), 1800, 6000) * np.exp(-t / 0.004)
    tone = np.sin(2 * np.pi * 2300 * t) * np.exp(-t / 0.006) * 0.4
    write("tick.wav", norm_peak(click + tone, -18))


def rewind(sec: float = 0.85) -> None:
    """Tape-style rewind: rising, fluttering air from left to right."""
    t = t_axis(sec)
    pos = t / sec
    centre = 300 * 14 ** pos
    y = bp(rng.standard_normal(len(t)), centre * 0.6, centre * 1.5)
    flutter = 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * np.cumsum(16 + 30 * pos) / SR))
    env = np.sin(np.pi * pos) ** 1.5
    write("rewind.wav", pan(norm_peak(lp(y * flutter, 7000) * env, -14), -0.7 + 1.4 * pos))


def blip(sec: float = 0.4) -> None:
    """A soft glass ping for a card arriving on the lens."""
    t = t_axis(sec)
    y = (np.sin(2 * np.pi * 1318.5 * t) + 0.45 * np.sin(2 * np.pi * 1975.5 * t)) * np.exp(-t / 0.09)
    y *= np.minimum(1, t / 0.003)
    write("blip.wav", norm_peak(y, -20))


def glitch(sec: float = 0.26) -> None:
    t = t_axis(sec)
    n = len(t)
    gate = np.repeat(rng.random(int(np.ceil(n / 700))) > 0.45, 700)[:n]
    crushed = np.round(rng.standard_normal(n) * 3) / 3
    y = bp(crushed * gate, 900, 5000) + 0.3 * np.sign(np.sin(2 * np.pi * 660 * t)) * gate
    write("glitch.wav", norm_peak(fade(y, 0.005, 0.03), -18))


def swell(sec: float = 1.4) -> None:
    """Reverse swell: air gathering before a reveal."""
    t = t_axis(sec)
    pos = t / sec
    chans = [hp(lp(rng.standard_normal(len(t)), 9000), 2500) for _ in range(2)]
    env = pos ** 3
    low = np.sin(2 * np.pi * (70 + 40 * pos) * t) * 0.25 * pos ** 2
    st = np.stack([(chans[0] + low) * env, (chans[1] + low) * env], axis=1)
    st[-int(0.008 * SR):] *= np.linspace(1, 0, int(0.008 * SR))[:, None]
    write("swell.wav", st / np.max(np.abs(st)) * db(-15))


def snap(sec: float = 0.22) -> None:
    """The card snapping onto the lens: a short, clean thock."""
    t = t_axis(sec)
    thock = np.sin(2 * np.pi * 820 * t) * np.exp(-t / 0.025)
    click = hp(rng.standard_normal(len(t)), 3000) * np.exp(-t / 0.003) * 0.5
    write("snap.wav", norm_peak((thock + click) * np.minimum(1, t / 0.001), -14))


if __name__ == "__main__":
    room()
    air()
    whoosh()
    whoosh("whoosh_r.wav", direction=1)
    riser()
    impact()
    heart()
    tick()
    rewind()
    blip()
    glitch()
    swell()
    snap()
