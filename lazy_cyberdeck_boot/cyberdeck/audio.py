"""Procedural soundtrack and UI sound design (NumPy only).

A slow four-chord pad (Dsus2 -> Bbmaj7 -> Gm7 -> Dadd9), soft kicks locked to
the boot-diagnostic cadence, and UI effects scheduled from timeline.py so
every blip, click and whoosh lands on its matching animation. Output is a
48 kHz stereo 16-bit WAV exactly as long as the video.
"""

import math
import wave

import numpy as np

from . import timeline as T

SR = 48000
TAU = 2.0 * math.pi


def _n(sec):
    return int(round(sec * SR))


def _t(dur):
    return np.arange(_n(dur), dtype=np.float64) / SR


def _norm(x):
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    return x / peak if peak > 1e-9 else x


class Mix:
    def __init__(self, duration):
        self.n = _n(duration)
        self.dry = np.zeros((self.n, 2), np.float64)
        self.send = np.zeros((self.n, 2), np.float64)

    def add(self, sig, t0, gain=1.0, pan=0.0, send=0.0):
        sig = np.asarray(sig, np.float64)
        if sig.ndim == 1:
            ang = (pan + 1.0) * math.pi / 4.0
            sig = np.stack([sig * math.cos(ang), sig * math.sin(ang)], 1) * math.sqrt(2.0)
        i0 = _n(t0)
        if i0 < 0:
            sig, i0 = sig[-i0:], 0
        m = min(len(sig), self.n - i0)
        if m <= 0:
            return
        self.dry[i0:i0 + m] += sig[:m] * gain
        if send > 0:
            self.send[i0:i0 + m] += sig[:m] * gain * send


# ------------------------------------------------------------ sound sources
def _noise(dur, seed):
    return np.random.default_rng(seed).standard_normal(_n(dur))


def band_noise(dur, lo, hi, seed):
    x = _noise(dur, seed)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    mask = np.clip((f - lo * 0.8) / (lo * 0.4), 0, 1) * np.clip((hi * 1.25 - f) / (hi * 0.5), 0, 1)
    return _norm(np.fft.irfft(spec * mask, len(x)))


def svf_sweep(x, f0, f1, q=1.0):
    """Band-pass (Chamberlin state-variable filter) with a log cutoff sweep."""
    n = len(x)
    freqs = f0 * (f1 / f0) ** (np.arange(n) / max(1, n - 1))
    coef = (2.0 * np.sin(np.pi * np.minimum(freqs, 7000.0) / SR)).tolist()
    xs = x.tolist()
    out = [0.0] * n
    low = band = 0.0
    damp = 1.0 / q
    for i in range(n):
        high = xs[i] - low - damp * band
        band += coef[i] * high
        low += coef[i] * band
        out[i] = band
    return np.array(out)


def tone(f, dur, decay=None, attack=0.003, partials=(1.0,)):
    t = _t(dur)
    s = np.zeros_like(t)
    for k, a in enumerate(partials):
        s += a * np.sin(TAU * f * (k + 1) * t)
    env = np.minimum(1.0, t / attack) if attack > 0 else np.ones_like(t)
    if decay:
        env = env * np.exp(-t / decay)
    return s * env


def bell(f, dur=2.0, ratio=1.4, index=2.0, decay=0.6):
    t = _t(dur)
    idx = index * np.exp(-t / (decay * 0.45))
    s = np.sin(TAU * f * t + idx * np.sin(TAU * f * ratio * t))
    s += 0.35 * np.sin(TAU * f * 2.001 * t) * np.exp(-t / (decay * 0.4))
    return s * np.minimum(1.0, t / 0.002) * np.exp(-t / decay)


def blip(f, dur=0.06, decay=0.014):
    return tone(f, dur, decay=decay, attack=0.001, partials=(1.0, 0.12))


def click(seed, f=3300.0, dur=0.035):
    t = _t(dur)
    n = band_noise(dur, 1800, 7000, seed) * np.exp(-t / 0.0022)
    p = np.sin(TAU * f * t) * np.exp(-t / 0.005)
    return 0.8 * n + 0.45 * p


def key(seed, space=False):
    """A keystroke; the space bar is a deeper, longer thock."""
    dur = 0.09 if space else 0.07
    t = _t(dur)
    rng = np.random.default_rng(seed)
    f = rng.uniform(105, 125) if space else rng.uniform(170, 240)
    body = np.sin(TAU * f * t) * np.exp(-t / (0.022 if space else 0.012))
    snap = band_noise(dur, 1500 if space else 2200, 5000 if space else 6500, seed)
    snap *= np.exp(-t / 0.004)
    return 0.7 * body + 0.45 * snap if space else 0.55 * body + 0.6 * snap


def kick(dur=0.5, f0=120.0, f1=44.0):
    t = _t(dur)
    f = f1 + (f0 - f1) * np.exp(-t / 0.03)
    s = np.sin(TAU * np.cumsum(f) / SR) * np.exp(-t / 0.17)
    s += 0.12 * band_noise(dur, 1500, 5000, 99) * np.exp(-t / 0.003)
    return s * np.minimum(1.0, t / 0.001)


def hat(seed):
    t = _t(0.08)
    return band_noise(0.08, 7000, 14000, seed) * np.exp(-t / 0.011)


def pluck(f, dur=0.45):
    t = _t(dur)
    s = np.zeros_like(t)
    for k in range(1, 7):
        s += (0.7 ** k) * np.sin(TAU * f * k * t) * np.exp(-t * (6.0 + 5.0 * k))
    return s * np.minimum(1.0, t / 0.002)


def whoosh(dur, f0, f1, seed, q=1.4):
    t = _t(dur)
    y = _norm(svf_sweep(_noise(dur, seed), f0, f1, q))
    return y * np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.6


def boom(dur=2.6):
    t = _t(dur)
    f = 36.0 + 34.0 * np.exp(-t / 0.18)
    s = np.sin(TAU * np.cumsum(f) / SR) * np.exp(-t / 0.9)
    return s * np.minimum(1.0, t / 0.004)


def glitch(dur, seed):
    rng = np.random.default_rng(seed)
    x = _noise(dur, seed)
    hold = rng.integers(3, 24)
    x = np.repeat(x[::hold], hold)[: _n(dur)]            # sample-and-hold crunch
    gate = np.repeat(rng.random(int(dur * 60) + 1) > 0.45, _n(1 / 60.0) + 1)[: _n(dur)]
    t = _t(dur)
    chirp = np.sin(TAU * np.cumsum(900 + 2600 * (t / dur) ** 2) / SR)
    return (0.6 * np.sign(x) * np.abs(x) ** 0.5 * gate + 0.35 * chirp) * np.sin(np.pi * t / dur)


# ----------------------------------------------------------------- the score
CHORDS = [
    # start, end, notes (Hz)
    (0.45, 8.30, [73.42, 110.00, 146.83, 164.81]),     # D sus2
    (7.55, 17.50, [58.27, 87.31, 146.83, 220.00]),     # Bb maj7
    (17.10, 25.60, [49.00, 73.42, 116.54, 174.61]),    # G m7
    (25.20, T.END, [73.42, 110.00, 185.00, 329.63]),   # D add9
]


def _pad(mix):
    rng = np.random.default_rng(5)
    for ci, (t0, t1, notes) in enumerate(CHORDS):
        i0, i1 = _n(t0), min(mix.n, _n(t1))
        t = np.arange(i1 - i0, dtype=np.float64) / SR
        dur = t1 - t0
        att = 2.2 if ci == 0 else 1.3
        env = np.clip(t / att, 0, 1) ** 1.6 * np.clip((dur - t) / 1.5, 0, 1) ** 1.4
        if ci == 3:
            env *= 0.55 + 0.45 * np.clip((t - (T.OUTRO_TITLE_IN - t0)) / 0.6, 0, 1)
        for j, f in enumerate(notes):
            lfo = 1.0 + 0.18 * np.sin(TAU * (0.07 + 0.025 * j) * t + j)
            for side, cents in ((0, -6.0), (1, 6.0)):
                ff = f * 2 ** (cents / 1200.0)
                s = np.zeros_like(t)
                for k in range(1, 6):
                    s += np.sin(TAU * ff * k * t + rng.uniform(0, TAU)) / k ** 1.8
                gain = 0.055 if f < 100 else 0.042
                mix.dry[i0:i1, side] += s * env * lfo * gain
                mix.send[i0:i1, side] += s * env * lfo * gain * 0.25


def _code_chunk_times():
    """Times at which Codex streams each token chunk (mirrors the visuals)."""
    from .scenes import codex

    bounds = codex._chunk_bounds()
    ts = np.arange(T.CODE_START, T.CODE_END + 0.01, 0.002)
    counts = np.array([int(codex.code_progress(x) * len(bounds)) for x in ts])
    return ts[np.nonzero(np.diff(counts) > 0)[0] + 1]


def build_soundtrack(duration):
    mix = Mix(duration)
    _pad(mix)

    # --- black open, logo, title card
    mix.add(whoosh(1.2, 300, 2400, 1, q=2.0), T.LOGO_DRAW_START - 0.1, 0.10, send=0.4)
    mix.add(tone(220, 1.1, attack=0.9) * np.linspace(1, 0, _n(1.1)) ** 0.5,
            T.LOGO_DRAW_START, 0.03)
    mix.add(bell(1318.5, 2.4, decay=0.7), T.LOGO_DOT, 0.14, pan=0.25, send=0.7)
    mix.add(bell(659.3, 2.4, ratio=2.0, index=1.2, decay=0.8), T.LOGO_DOT + 0.02, 0.08,
            pan=-0.2, send=0.6)
    mix.add(boom(1.8), T.TITLE_IN - 0.05, 0.16)
    for i in range(len("PORTABLE AGENT TERMINAL")):
        mix.add(click(200 + i, 4200.0, 0.02), T.SUBTITLE_IN + (i + 1) / 42.0, 0.035,
                pan=-0.3 + 0.6 * (i / 23.0))

    # --- boot diagnostics
    mix.add(whoosh(0.9, 3000, 400, 2), T.HEADER_MOVE_START, 0.09, send=0.3)
    beat = T.DIAG_STEP
    kt = T.DIAG_START
    while kt < T.BOOT_COMPLETE + 0.01:
        mix.add(kick(), kt, 0.30)
        mix.add(hat(int(kt * 1000)), kt + beat / 2, 0.035, pan=0.3)
        kt += beat
    for i, t0 in enumerate(T.DIAG_TIMES):
        mix.add(blip(1180.0, 0.05), t0, 0.07, pan=-0.35)
        tr = t0 + T.DIAG_RESOLVE
        mix.add(blip(1568.0, 0.07, 0.02), tr, 0.09, pan=0.2, send=0.3)
        mix.add(blip(2093.0, 0.09, 0.03), tr + 0.045, 0.08, pan=0.25, send=0.3)
    for k, f in enumerate((587.3, 880.0, 1318.5)):
        mix.add(bell(f, 2.2, decay=0.8), T.BOOT_COMPLETE + 0.03 * k, 0.09, pan=-0.3 + 0.3 * k,
                send=0.7)

    # --- home: tiles in, rotary detents, press
    mix.add(whoosh(1.0, 500, 3500, 3), T.HOME_IN_START - 0.05, 0.10, send=0.4)
    mix.add(boom(1.4), T.HOME_IN_START + 0.1, 0.07)
    # one click per encoder detent: the knob passes them at 50% and 100% of the glide
    move = T.SELECT_MOVE_END - T.SELECT_MOVE_START
    for k in range(2):
        mix.add(click(40 + k, 3000.0 + 250 * k), T.SELECT_MOVE_START + move * (0.5 + 0.47 * k),
                0.16, pan=0.1)
    mix.add(tone(130.0, 0.25, decay=0.06, partials=(1.0, 0.3)), T.PRESS, 0.22)
    mix.add(click(77, 2400.0, 0.04), T.PRESS, 0.18)
    mix.add(bell(880.0, 1.5, decay=0.45), T.PRESS + 0.03, 0.08, send=0.6)
    mix.add(whoosh(0.9, 400, 4200, 4), T.CODEX_ZOOM_START, 0.11, send=0.4)

    # --- codex: typing, enter, generation chatter, success
    for i, ch in enumerate(T.TASK_TEXT):
        mix.add(key(300 + i, space=ch == " "), T.TYPE_START + (i + 1) / T.TYPE_CPS, 0.13,
                pan=-0.25 + 0.5 * i / len(T.TASK_TEXT))
    mix.add(key(999), T.PROMPT_DOCK_START - 0.12, 0.2)
    mix.add(blip(1760.0, 0.08, 0.02), T.PROMPT_DOCK_START - 0.1, 0.08, send=0.4)
    mix.add(whoosh(0.6, 2500, 700, 5), T.PROMPT_DOCK_START, 0.06)
    rng = np.random.default_rng(8)
    for ct in _code_chunk_times():
        mix.add(blip(rng.uniform(2600, 5200), 0.02, 0.004), ct, 0.03,
                pan=rng.uniform(-0.6, 0.6))
    arp = [466.16, 587.33, 698.46, 880.0, 698.46, 587.33]
    kt, k = T.CODE_START, 0
    while kt < T.CODE_END:
        mix.add(pluck(arp[k % len(arp)]), kt, 0.05, pan=-0.3 if k % 2 else 0.3, send=0.5)
        if k % 4 == 0:
            mix.add(kick(), kt, 0.22)
        if k % 4 == 2:
            mix.add(hat(900 + k), kt, 0.03, pan=0.2)
        kt += T.DIAG_STEP / 2
        k += 1
    mix.add(bell(880.0, 2.0, decay=0.6), T.BUILD_DONE, 0.10, pan=-0.2, send=0.7)
    mix.add(bell(1318.5, 2.0, decay=0.6), T.BUILD_DONE + 0.09, 0.09, pan=0.2, send=0.7)

    # --- CAD
    mix.add(whoosh(1.1, 300, 3000, 6), T.CAD_EXPAND_START, 0.12, send=0.4)
    mix.add(boom(1.8), T.CAD_EXPAND_END - 0.05, 0.12)
    arp2 = [392.0, 466.16, 587.33, 698.46]
    kt, k = T.CAD_EXPAND_END, 0
    while kt < T.CAM_SWITCH_START - 0.1:
        mix.add(pluck(arp2[k % 4] * (2 if k % 8 >= 4 else 1), 0.6), kt, 0.035,
                pan=-0.4 if k % 2 else 0.4, send=0.6)
        if k % 4 == 0:
            mix.add(kick(), kt, 0.18)
        kt += T.DIAG_STEP
        k += 1

    # --- camera switch, search, lock
    mix.add(glitch(0.5, 9), T.CAM_SWITCH_START, 0.10)
    mix.add(whoosh(0.5, 5000, 800, 10, q=2.5), T.CAM_SWITCH_START + 0.15, 0.08)
    mix.add(band_noise(3.2, 300, 3000, 12) * 0.5, T.CAM_SWITCH_END, 0.012)
    for k in range(3):
        mix.add(tone(1100.0, 0.9, decay=0.25), T.CAM_SWITCH_END + 0.1 + 0.3 * k, 0.05,
                pan=-0.4 + 0.4 * k, send=0.8)
    for k in range(2):
        mix.add(blip(2350.0, 0.09, 0.03), T.SEARCH_END + 0.1 * k, 0.12, send=0.3)
    mix.add(bell(1568.0, 1.6, decay=0.5), T.SEARCH_END + 0.22, 0.09, send=0.6)

    # --- end card
    mix.add(whoosh(1.0, 3500, 350, 13), T.OUTRO_START, 0.10, send=0.5)
    mix.add(whoosh(0.9, 300, 2200, 14, q=2.0), T.OUTRO_LOGO_IN - 0.05, 0.07, send=0.5)
    mix.add(boom(3.0), T.OUTRO_TITLE_IN - 0.02, 0.34)
    dot_t = T.OUTRO_LOGO_IN + 0.62
    mix.add(bell(1318.5, 2.6, decay=0.8), dot_t, 0.13, pan=0.25, send=0.8)
    mix.add(bell(659.3, 2.6, ratio=2.0, index=1.2, decay=0.9), dot_t + 0.02, 0.08, pan=-0.2,
            send=0.7)
    return mix


def _reverb(send, seconds=2.4, decay=2.0, seed=11):
    n_ir = _n(seconds)
    t = np.arange(n_ir) / SR
    rng = np.random.default_rng(seed)
    ir = rng.standard_normal((n_ir, 2)) * np.exp(-6.9 * t / decay)[:, None]
    ir[: _n(0.015)] = 0.0
    size = 1 << int(math.ceil(math.log2(len(send) + n_ir)))
    f = np.fft.rfftfreq(size, 1.0 / SR)
    dark = 1.0 / (1.0 + (f / 3500.0) ** 2)
    out = np.zeros_like(send)
    for c in range(2):
        spec = np.fft.rfft(send[:, c], size) * np.fft.rfft(ir[:, c], size) * dark
        out[:, c] = np.fft.irfft(spec, size)[: len(send)]
    return out / (np.sqrt(np.sum(ir ** 2) / 2.0) * 6.0)


def render(duration):
    """Return the finished stereo mix as float32 in [-1, 1]."""
    mix = build_soundtrack(duration)
    out = mix.dry + _reverb(mix.send) * 0.9
    # remove DC / sub-rumble below ~25 Hz
    spec = np.fft.rfft(out, axis=0)
    f = np.fft.rfftfreq(len(out), 1.0 / SR)
    spec *= np.clip((f - 12.0) / 13.0, 0.0, 1.0)[:, None]
    out = np.fft.irfft(spec, len(out), axis=0)
    out = np.tanh(out * 1.6 / max(1e-9, np.max(np.abs(out)))) / math.tanh(1.6)
    t = np.arange(len(out)) / SR
    fade = np.clip((t - 0.30) / 0.6, 0, 1) * np.clip((T.END - 0.12 - t) / 0.9, 0, 1)
    out *= fade[:, None] * 0.89
    return out.astype(np.float32)


def write_wav(path, data):
    pcm = (np.clip(data, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
