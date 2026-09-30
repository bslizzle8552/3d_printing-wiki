"""The procedural LC mark.

An "L" made of two bars, and a "C" that is really the ring of a rotary
encoder: it opens to the right and a green indicator LED sits in the gap,
a nod to the device's single control knob. Everything is evaluated as
signed-distance coverage, so the mark is crisp at any size and can be
"drawn on" progressively.
"""

import math

import numpy as np

from . import gfx
from .config import GREEN, WHITE
from .easing import clamp01, out_back

ASPECT = 1.64        # width / height of the mark
STROKE = 0.13        # stroke width relative to height
GAP_HALF = 50.0      # half-angle of the C opening, centred on 3 o'clock
_UPPER = 90.0 - GAP_HALF
_SWEEP = 360.0 - 2.0 * GAP_HALF


def _geometry(cx, cy, h):
    s = STROKE * h
    x0, y0 = cx - ASPECT * h / 2.0, cy - h / 2.0
    r = 0.5 * h - s / 2.0
    ccx = x0 + ASPECT * h - 0.5 * h
    return s, x0, y0, r, ccx, cy


def dot_position(cx, cy, h):
    s, x0, y0, r, ccx, ccy = _geometry(cx, cy, h)
    return ccx + r, ccy


def draw(cv, cx, cy, h, alpha=1.0, reveal=1.0, dot=1.0, color=WHITE, glow=0.25,
         dot_glow=1.0, spark=True):
    """Draw the mark centred on (cx, cy) with total height h (pixels).

    reveal: 0..1 stroke-draw progress.  dot: 0..1 pop-in of the green LED.
    """
    if alpha <= 0.003 or h < 2:
        return
    s, x0, y0, r, ccx, ccy = _geometry(cx, cy, h)
    reg = cv._region(x0 - 2, y0 - 2, x0 + ASPECT * h + 2, y0 + h + 2)
    if reg is None:
        return
    ix0, iy0, ix1, iy1 = reg
    xs, ys = gfx.pixel_grid(ix0, iy0, ix1, iy1)

    pv = clamp01(reveal / 0.34)                 # L: vertical bar
    pf = clamp01((reveal - 0.34) / 0.16)        # L: foot
    pa = clamp01((reveal - 0.18) / 0.82)        # C: ring, drawn counter-clockwise
    foot = 0.50 * h

    cov = np.zeros((iy1 - iy0, ix1 - ix0), np.float32)
    if pv > 0:
        d = gfx.sdf_box(xs, ys, x0 + s / 2.0, y0 + h * pv / 2.0, s / 2.0, h * pv / 2.0)
        if pf > 0:
            length = s + (foot - s) * pf
            d = np.minimum(d, gfx.sdf_box(xs, ys, x0 + length / 2.0, y0 + h - s / 2.0,
                                          length / 2.0, s / 2.0))
        cov = np.clip(0.5 - d, 0.0, 1.0)
    if pa > 0:
        sweep = _SWEEP * pa
        cov = np.maximum(cov, gfx.arc_coverage(xs, ys, ccx, ccy, r, s,
                                               (_UPPER - sweep) % 360.0, sweep))
    cv.paste_coverage(cov, ix0, iy0, color, alpha, glow)

    if spark and 0.0 < reveal < 1.0:
        heads = []
        if 0 < pv < 1:
            heads.append((x0 + s / 2.0, y0 + h * pv))
        elif 0 < pf < 1:
            heads.append((x0 + s + (foot - s) * pf, y0 + h - s / 2.0))
        if 0 < pa < 1:
            a = math.radians(_UPPER - _SWEEP * pa)
            heads.append((ccx + r * math.sin(a), ccy - r * math.cos(a)))
        for hx, hy in heads:
            cv.circle(hx, hy, s * 0.30, fill=WHITE, fill_alpha=alpha * 0.9, glow=0.5)

    if dot > 0:
        k = out_back(dot, 2.2)
        dx, dy = ccx + r, ccy
        cv.circle(dx, dy, max(0.5, 0.078 * h * k), fill=GREEN, fill_alpha=alpha * clamp01(dot * 3),
                  glow=dot_glow)
