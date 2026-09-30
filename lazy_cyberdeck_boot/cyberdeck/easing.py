"""Easing curves and small timing helpers used by every scene."""

import math


def clamp01(x):
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_rect(r0, r1, t):
    return tuple(lerp(a, b, t) for a, b in zip(r0, r1))


def lerp_color(c0, c1, t):
    return tuple(int(round(lerp(a, b, t))) for a, b in zip(c0, c1))


def linear(t):
    return clamp01(t)


def in_cubic(t):
    t = clamp01(t)
    return t * t * t


def out_cubic(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def in_out_cubic(t):
    t = clamp01(t)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def out_quint(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 5


def in_out_quint(t):
    t = clamp01(t)
    return 16 * t ** 5 if t < 0.5 else 1 - (-2 * t + 2) ** 5 / 2


def out_expo(t):
    t = clamp01(t)
    return 1.0 if t >= 1.0 else 1.0 - 2.0 ** (-10.0 * t)


def in_out_expo(t):
    t = clamp01(t)
    if t <= 0.0 or t >= 1.0:
        return t
    if t < 0.5:
        return 2.0 ** (20.0 * t - 10.0) / 2.0
    return (2.0 - 2.0 ** (-20.0 * t + 10.0)) / 2.0


def in_out_sine(t):
    t = clamp01(t)
    return -(math.cos(math.pi * t) - 1.0) / 2.0


def out_back(t, s=1.5):
    t = clamp01(t)
    t -= 1.0
    return t * t * ((s + 1.0) * t + s) + 1.0


def progress(t, start, duration, ease=linear):
    """Eased 0..1 progress of an animation that starts at `start`."""
    if duration <= 0:
        return 1.0 if t >= start else 0.0
    return ease((t - start) / duration)


def span(t, start, end, ease=linear):
    """Eased 0..1 progress between two absolute times."""
    return progress(t, start, end - start, ease)


def envelope(t, t_in, t_out, fade_in=0.3, fade_out=0.3, ease=in_out_sine):
    """1 inside [t_in, t_out] with eased ramps; 0 outside."""
    if t < t_in or t > t_out + fade_out:
        return 0.0
    a = progress(t, t_in, fade_in, ease)
    if t > t_out:
        a *= 1.0 - progress(t, t_out, fade_out, ease)
    return a


def smooth_noise(x, seed=0.0):
    """Cheap deterministic 1D value-noise in [-1, 1] (smooth in x)."""
    i = math.floor(x)
    f = x - i

    def h(n):
        v = math.sin(n * 127.1 + seed * 311.7) * 43758.5453
        return (v - math.floor(v)) * 2.0 - 1.0

    u = f * f * (3.0 - 2.0 * f)
    return h(i) * (1.0 - u) + h(i + 1) * u


def fbm(x, seed=0.0, octaves=3):
    """Fractal sum of smooth_noise, roughly in [-1, 1]."""
    total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for o in range(octaves):
        total += amp * smooth_noise(x * freq, seed + o * 17.0)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm
