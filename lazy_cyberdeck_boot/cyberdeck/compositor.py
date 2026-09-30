"""Frame compositor: picks the active scene(s) for time t and blends the
transitions between them, then applies the global post-processing."""

import math

import cv2
import numpy as np
from PIL import Image

from . import gfx, post
from . import timeline as T
from .config import FPS, GREEN, GREEN_SOFT, HEIGHT, WIDTH
from .easing import in_out_cubic, in_out_sine, lerp, lerp_rect, span
from .scenes import boot, cad, codex, home, outro, vision

FULL = (0.0, 0.0, float(WIDTH), float(HEIGHT))


def total_frames():
    return int(round(T.END * FPS))


def master_fade(t):
    """Pure black at the very start and end of the film."""
    return span(t, 0.30, 0.90, in_out_sine) * (1.0 - span(t, T.FADE_OUT_START, T.FADE_OUT_END,
                                                          in_out_sine))


def _zoom(arr, scale):
    if abs(scale - 1.0) < 1e-4:
        return arr
    m = np.array([[scale, 0, (1 - scale) * WIDTH / 2], [0, scale, (1 - scale) * HEIGHT / 2]],
                 np.float32)
    return cv2.warpAffine(arr, m, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)


def _rect_sdf(rect, radius):
    x0, y0, x1, y1 = rect
    xs = np.arange(WIDTH, dtype=np.float32) + 0.5
    ys = (np.arange(HEIGHT, dtype=np.float32) + 0.5)[:, None]
    cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    r = max(0.0, min(radius, hw, hh))
    qx = np.abs(xs - cx) - (hw - r)
    qy = np.abs(ys - cy) - (hh - r)
    return (np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2)
            + np.minimum(np.maximum(qx, qy), 0) - r)


def _blend_in_rect(base, top, rect, radius, alpha=1.0, edge=None, edge_alpha=0.0):
    """Show `top` inside a rounded rect over `base`, optionally with a hairline edge."""
    d = _rect_sdf(rect, radius)
    cov = np.clip(0.5 - d, 0.0, 1.0)
    out = base + (top - base) * (cov * alpha)[..., None]
    if edge is not None and edge_alpha > 0:
        band = cov * np.clip(d + 2.0, 0.0, 1.0) * edge_alpha
        out += (np.array(edge, np.float32) - out) * band[..., None]
    return out


def _camera_switch(t, i):
    """CAD -> camera feed: glitchy hold, then a scan-line wipe."""
    k = span(t, T.CAM_SWITCH_START, T.CAM_SWITCH_END, in_out_cubic)
    g = math.sin(math.pi * k)
    a = cad.render(t).flatten()
    rng = np.random.default_rng(i * 31 + 7)
    for _ in range(7):
        y0 = int(rng.integers(0, HEIGHT - 40))
        h = int(rng.integers(6, 46))
        shift = int(rng.normal(0, 26.0) * g)
        if shift:
            a[y0:y0 + h] = np.roll(a[y0:y0 + h], shift, axis=1)
    a = post.chroma_shift(a, 7.0 * g)
    a *= 1.0 - 0.25 * g
    b = vision.render(t).flatten()
    line = k * (HEIGHT + 60) - 30
    rows = np.arange(HEIGHT, dtype=np.float32)
    mask = np.clip((line - rows) / 3.0 + 0.5, 0.0, 1.0)[:, None, None]
    out = a * (1 - mask) + b * mask
    glow = np.exp(-((rows - line) / 6.0) ** 2) * 0.9 + np.exp(-((rows - line) / 40.0) ** 2) * 0.25
    out += glow[:, None, None] * np.array(GREEN, np.float32) * g
    return out


def compose(t, i):
    if t < T.HOME_IN_START:
        return boot.render(t).flatten()

    if t < T.HOME_IN_END:
        # boot screen lifts away quickly; the home tiles then rise in on a clean frame
        k = span(t, T.HOME_IN_START, T.HOME_IN_START + 0.42, in_out_sine)
        z = span(t, T.HOME_IN_START, T.HOME_IN_END, in_out_cubic)
        b = _zoom(home.render(t).flatten(), 0.985 + 0.015 * z)
        if k >= 1.0:
            return b
        a = _zoom(boot.render(t).flatten(), 1.0 + 0.03 * k)
        return a * (1.0 - k) + b * k

    if t < T.CODEX_ZOOM_START:
        return home.render(t).flatten()

    if t < T.CODEX_ZOOM_END:
        base = home.render(t).flatten()
        rect, k = home.zoom_rect(t)
        a = span(t, T.CODEX_ZOOM_START + 0.25, T.CODEX_ZOOM_END, in_out_sine)
        if a <= 0:
            return base
        return _blend_in_rect(base, codex.render(t).flatten(), rect, lerp(18.0, 0.0, k), a)

    if t < T.CAD_EXPAND_START:
        return codex.render(t).flatten()

    if t < T.CAD_EXPAND_END:
        k = span(t, T.CAD_EXPAND_START, T.CAD_EXPAND_END, in_out_cubic)
        rect = lerp_rect(codex.PREVIEW_INNER, FULL, k)
        base = codex.render(t).flatten()
        top = cad.render(t, viewport=rect).flatten()
        return _blend_in_rect(base, top, rect, lerp(8.0, 0.0, k), edge=GREEN_SOFT,
                              edge_alpha=0.9 * (1.0 - k) ** 0.7)

    if t < T.CAM_SWITCH_START:
        return cad.render(t).flatten()

    if t < T.CAM_SWITCH_END:
        return _camera_switch(t, i)

    if t < T.OUTRO_START:
        return vision.render(t).flatten()

    if t < T.OUTRO_MORPH_END:
        # camera feed dims away underneath while the brackets glide to centre
        k = span(t, T.OUTRO_START, T.OUTRO_MORPH_END, in_out_sine)
        feed = vision.render(t, target_alpha=1.0 - span(t, T.OUTRO_START, T.OUTRO_START + 0.3),
                             brackets=False).flatten()
        bg = np.asarray(gfx.background(), np.float32)
        mixed = feed * (1.0 - k) + bg * k
        img = Image.fromarray(np.clip(mixed, 0, 255).astype(np.uint8))
        return _outro_push(outro.render(t, background=img).flatten(), t)

    return _outro_push(outro.render(t).flatten(), t)


def _outro_push(arr, t):
    """Slow push-in on the end card so the final hold never feels frozen."""
    return _zoom(arr, 1.0 + 0.022 * span(t, T.OUTRO_LOGO_IN, T.END, in_out_sine))


def render_frame(i):
    """Frame index -> uint8 HxWx3 RGB array."""
    t = i / FPS
    m = master_fade(t)
    if m <= 0.0:
        return np.zeros((HEIGHT, WIDTH, 3), np.uint8)
    return post.finalize(compose(t, i), t, i, master=m)
