"""Final image treatment applied to every composited frame.

Display bloom, a gentle vignette, sub-1% brightness flicker and fine
luminance grain (which also dithers dark gradients so H.264 does not band).
"""

import math
from functools import lru_cache

import cv2
import numpy as np

from .config import HEIGHT, WIDTH
from .easing import fbm


@lru_cache(maxsize=1)
def _vignette():
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    nx = (xx - WIDTH / 2.0) / (WIDTH / 2.0)
    ny = (yy - HEIGHT / 2.0) / (HEIGHT / 2.0)
    r = np.sqrt(nx * nx * 0.85 + ny * ny)
    t = np.clip((r - 0.45) / 0.95, 0.0, 1.0)
    return (1.0 - 0.24 * t * t * (3.0 - 2.0 * t)).astype(np.float32)


@lru_cache(maxsize=1)
def _grain_texture():
    rng = np.random.default_rng(1234)
    return rng.standard_normal((HEIGHT + 96, WIDTH + 96)).astype(np.float32)


def grain(frame_index):
    rng = np.random.default_rng(frame_index * 7919 + 17)
    ox, oy = (int(v) for v in rng.integers(0, 96, 2))
    sign = 1.0 if rng.random() < 0.5 else -1.0
    return _grain_texture()[oy:oy + HEIGHT, ox:ox + WIDTH] * sign


def flicker(t):
    """Very small brightness wobble, like a backlit panel."""
    return 1.0 + 0.009 * fbm(t * 6.0, 3.1) + 0.004 * math.sin(t * 2.0 * math.pi * 1.3)


def bloom(arr, threshold=165.0, gain=0.32):
    bright = np.maximum(arr - threshold, 0.0)
    small = cv2.resize(bright, (WIDTH // 4, HEIGHT // 4), interpolation=cv2.INTER_AREA)
    b = cv2.GaussianBlur(small, (0, 0), 1.6) * 1.1 + cv2.GaussianBlur(small, (0, 0), 6.0) * 1.6
    return cv2.resize(b, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR) * gain


def chroma_shift(arr, px):
    """Horizontal red/blue channel split (used only during glitch cuts)."""
    px = int(round(px))
    if px == 0:
        return arr
    out = arr.copy()
    out[:, px:, 0] = arr[:, :-px, 0]
    out[:, :-px, 2] = arr[:, px:, 2]
    return out


def finalize(arr, t, frame_index, master=1.0, grain_amount=1.2):
    """float32 HxWx3 (0..255) -> uint8 frame ready for the encoder.

    Grain refreshes every second frame: it still reads as a live screen but
    costs H.264 far fewer bits than fully independent per-frame noise.
    """
    if master <= 0.0:
        return np.zeros((HEIGHT, WIDTH, 3), np.uint8)
    arr = arr + bloom(arr)
    arr *= (_vignette() * flicker(t))[..., None]
    arr += (grain(frame_index // 2) * grain_amount)[..., None]
    if master < 1.0:
        arr *= master
    np.clip(arr, 0.0, 255.0, out=arr)
    return arr.astype(np.uint8)
