"""Canvas: the drawing surface every scene renders into.

* Typography is rasterised by Pillow into cached alpha masks (quarter-pixel
  positioned, so slow drifts stay smooth) and composited with real opacity.
* Rectangles, circles, arcs and lines are drawn from signed-distance fields
  in NumPy, which gives exact anti-aliasing at sub-pixel positions.
* Long polylines / wireframes use OpenCV's anti-aliased rasteriser.
* Every primitive can also contribute to a glow layer that is blurred and
  added when the canvas is flattened.
"""

import math
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import fonts
from .config import BG, HEIGHT, WIDTH

# --------------------------------------------------------------------------
# Layout audit: when enabled, every text element / panel records its box so
# tools can prove nothing is drawn outside the frame.
# --------------------------------------------------------------------------
AUDIT = {"enabled": False, "items": []}


def _audit(kind, label, box):
    if AUDIT["enabled"]:
        AUDIT["items"].append((kind, label, tuple(float(v) for v in box)))


# --------------------------------------------------------------------------
# Alpha helpers
# --------------------------------------------------------------------------
_LUTS = {}


def _a255(alpha):
    return int(round(min(1.0, max(0.0, alpha)) * 255))


def _scale_mask(mask, a255):
    if a255 >= 255:
        return mask
    lut = _LUTS.get(a255)
    if lut is None:
        lut = [(i * a255 + 127) // 255 for i in range(256)]
        _LUTS[a255] = lut
    return mask.point(lut)


def _to_mask(coverage):
    """float coverage array (0..1) -> Pillow L image."""
    return Image.fromarray(np.clip(coverage * 255.0 + 0.5, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------
# Typography
# --------------------------------------------------------------------------
@lru_cache(maxsize=8192)
def measure(text, size, role="sans", tracking=0.0):
    """Advance width of `text` in pixels (including letter-spacing)."""
    font = fonts.get(role, size)
    if not tracking:
        return font.getlength(text)
    return sum(font.getlength(c) for c in text) + tracking * max(0, len(text) - 1)


@lru_cache(maxsize=512)
def metrics(size, role="sans"):
    """(ascent, descent, cap_height) in pixels."""
    font = fonts.get(role, size)
    ascent, descent = font.getmetrics()
    bbox = font.getbbox("H", anchor="ls")
    return ascent, descent, -bbox[1]


@lru_cache(maxsize=6144)
def _text_mask(text, size, role, tracking, qx, qy):
    font = fonts.get(role, size)
    ascent, descent = font.getmetrics()
    pad = max(4, int(size) // 4)
    width = measure(text, size, role, tracking)
    mask = Image.new("L", (int(math.ceil(width)) + 2 * pad + 2, ascent + descent + 2 * pad), 0)
    draw = ImageDraw.Draw(mask)
    x, y = pad + qx / 4.0, pad + qy / 4.0
    if not tracking:
        draw.text((x, y), text, font=font, fill=255, anchor="la")
    else:
        for ch in text:
            draw.text((x, y), ch, font=font, fill=255, anchor="la")
            x += font.getlength(ch) + tracking
    return mask, pad


def _grid(x0, y0, x1, y1):
    xs = np.arange(x0, x1, dtype=np.float32) + 0.5
    ys = (np.arange(y0, y1, dtype=np.float32) + 0.5)[:, None]
    return xs, ys


pixel_grid = _grid


def sdf_box(xs, ys, cx, cy, hw, hh):
    """Signed distance to an axis-aligned box (negative inside)."""
    qx = np.abs(xs - cx) - hw
    qy = np.abs(ys - cy) - hh
    return (np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2)
            + np.minimum(np.maximum(qx, qy), 0.0))


def arc_coverage(xs, ys, cx, cy, r, width, start, sweep):
    """Coverage of an annular arc (degrees, 0 = 12 o'clock, clockwise)."""
    dx, dy = xs - cx, ys - cy
    dist = np.sqrt(dx * dx + dy * dy)
    cov = np.clip(width / 2.0 + 0.5 - np.abs(dist - r), 0.0, 1.0)
    if sweep >= 360.0:
        return cov
    if sweep <= 0.0:
        return cov * 0.0
    ang = np.degrees(np.arctan2(dx, -dy)) % 360.0
    rel = (ang - start) % 360.0
    inside = rel <= sweep
    d_in = np.minimum(rel, sweep - rel)
    d_out = np.minimum(rel - sweep, 360.0 - rel)
    edge = np.where(inside, 0.5 + np.radians(d_in) * dist, 0.5 - np.radians(d_out) * dist)
    return cov * np.clip(edge, 0.0, 1.0)


class Canvas:
    """A 1920x1080 RGB drawing surface plus an optional glow layer."""

    def __init__(self, background=None, width=WIDTH, height=HEIGHT):
        self.w, self.h = width, height
        if background is None:
            self.img = Image.new("RGB", (width, height), BG)
        elif isinstance(background, Image.Image):
            self.img = background.copy()
        else:
            self.img = Image.new("RGB", (width, height), background)
        self.draw = ImageDraw.Draw(self.img, "RGBA")
        self.glow = None

    # ------------------------------------------------------------------ core
    def _glow_img(self):
        if self.glow is None:
            self.glow = Image.new("RGB", (self.w, self.h), (0, 0, 0))
        return self.glow

    def paste_mask(self, mask, x, y, color, alpha=1.0, glow=0.0, glow_color=None):
        """Composite a solid colour through an L mask at integer (x, y)."""
        a = _a255(alpha)
        if a == 0:
            return
        w, h = mask.size
        if x >= self.w or y >= self.h or x + w <= 0 or y + h <= 0:
            return
        # Pillow clips the destination box itself; keep the box exact.
        self.img.paste(tuple(color), (x, y, x + w, y + h), _scale_mask(mask, a))
        if glow > 0:
            g = _a255(alpha * min(1.0, glow))
            if g:
                self._glow_img().paste(tuple(glow_color or color), (x, y, x + w, y + h),
                                       _scale_mask(mask, g))

    def paste_coverage(self, cov, x, y, color, alpha=1.0, glow=0.0, glow_color=None):
        self.paste_mask(_to_mask(cov), x, y, color, alpha, glow, glow_color)

    def _region(self, x0, y0, x1, y1, pad=2):
        ix0 = max(0, int(math.floor(x0)) - pad)
        iy0 = max(0, int(math.floor(y0)) - pad)
        ix1 = min(self.w, int(math.ceil(x1)) + pad)
        iy1 = min(self.h, int(math.ceil(y1)) + pad)
        if ix1 <= ix0 or iy1 <= iy0:
            return None
        return ix0, iy0, ix1, iy1

    # ------------------------------------------------------------------ text
    def text(self, x, y, s, size, role="sans", color=(232, 235, 236), alpha=1.0,
             tracking=0.0, align="left", valign="baseline", glow=0.0, glow_color=None):
        """Draw a single line of text; returns its advance width.

        valign: "baseline" (y is the baseline), "cap" (y is the vertical centre
        of capital letters) or "top" (y is the top of capital letters).
        """
        if not s:
            return 0.0
        size = int(round(size))
        width = measure(s, size, role, tracking)
        if align == "center":
            x -= width / 2.0
        elif align == "right":
            x -= width
        ascent, descent, cap = metrics(size, role)
        if valign == "cap":
            baseline = y + cap / 2.0
        elif valign == "top":
            baseline = y + cap
        else:
            baseline = y
        if alpha <= 0.002:
            return width
        _audit("text", s, (x, baseline - cap, x + width, baseline + descent * 0.6))
        top = baseline - ascent
        ix, iy = math.floor(x), math.floor(top)
        qx, qy = int(round((x - ix) * 4)), int(round((top - iy) * 4))
        if qx == 4:
            ix, qx = ix + 1, 0
        if qy == 4:
            iy, qy = iy + 1, 0
        mask, pad = _text_mask(s, size, role, float(tracking), qx, qy)
        self.paste_mask(mask, ix - pad, iy - pad, color, alpha, glow, glow_color)
        return width

    # ---------------------------------------------------------------- shapes
    def rrect(self, box, radius=0.0, fill=None, fill_alpha=1.0, stroke=None,
              stroke_alpha=1.0, stroke_width=1.0, glow=0.0, audit=None):
        """Anti-aliased (rounded) rectangle; the stroke sits inside the box."""
        x0, y0, x1, y1 = box
        if x1 - x0 < 0.5 or y1 - y0 < 0.5:
            return
        if audit:
            _audit("panel", audit, box)
        reg = self._region(x0, y0, x1, y1)
        if reg is None:
            return
        ix0, iy0, ix1, iy1 = reg
        xs, ys = _grid(ix0, iy0, ix1, iy1)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        hw, hh = (x1 - x0) / 2.0, (y1 - y0) / 2.0
        r = max(0.0, min(radius, hw, hh))
        qx = np.abs(xs - cx) - (hw - r)
        qy = np.abs(ys - cy) - (hh - r)
        d = (np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2)
             + np.minimum(np.maximum(qx, qy), 0.0) - r)
        inside = np.clip(0.5 - d, 0.0, 1.0)
        if fill is not None and fill_alpha > 0:
            self.paste_coverage(inside, ix0, iy0, fill, fill_alpha,
                                glow if stroke is None else 0.0)
        if stroke is not None and stroke_alpha > 0:
            cov = inside * np.clip(d + stroke_width + 0.5, 0.0, 1.0)
            self.paste_coverage(cov, ix0, iy0, stroke, stroke_alpha, glow)

    def rect(self, box, color, alpha=1.0, glow=0.0):
        self.rrect(box, 0.0, fill=color, fill_alpha=alpha, glow=glow)

    def circle(self, cx, cy, r, fill=None, fill_alpha=1.0, stroke=None,
               stroke_alpha=1.0, stroke_width=1.0, glow=0.0):
        reg = self._region(cx - r, cy - r, cx + r, cy + r)
        if reg is None or r <= 0:
            return
        ix0, iy0, ix1, iy1 = reg
        xs, ys = _grid(ix0, iy0, ix1, iy1)
        d = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2) - r
        inside = np.clip(0.5 - d, 0.0, 1.0)
        if fill is not None and fill_alpha > 0:
            self.paste_coverage(inside, ix0, iy0, fill, fill_alpha,
                                glow if stroke is None else 0.0)
        if stroke is not None and stroke_alpha > 0:
            cov = inside * np.clip(d + stroke_width + 0.5, 0.0, 1.0)
            self.paste_coverage(cov, ix0, iy0, stroke, stroke_alpha, glow)

    def arc(self, cx, cy, r, width, start, sweep, color, alpha=1.0, glow=0.0):
        """Annular arc centred on radius r. Angles in degrees, 0 = 12 o'clock,
        increasing clockwise. Butt ends."""
        if sweep <= 0 or r <= 0:
            return
        outer = r + width / 2.0 + 1.0
        reg = self._region(cx - outer, cy - outer, cx + outer, cy + outer)
        if reg is None:
            return
        ix0, iy0, ix1, iy1 = reg
        xs, ys = _grid(ix0, iy0, ix1, iy1)
        cov = arc_coverage(xs, ys, cx, cy, r, width, start, sweep)
        self.paste_coverage(cov, ix0, iy0, color, alpha, glow)

    def line(self, x0, y0, x1, y1, color, alpha=1.0, width=1.0, glow=0.0):
        """Anti-aliased straight line with butt caps (exact sub-pixel SDF)."""
        length = math.hypot(x1 - x0, y1 - y0)
        if length < 1e-3:
            return
        pad = width / 2.0 + 1.0
        reg = self._region(min(x0, x1) - pad, min(y0, y1) - pad,
                           max(x0, x1) + pad, max(y0, y1) + pad)
        if reg is None:
            return
        ix0, iy0, ix1, iy1 = reg
        xs, ys = _grid(ix0, iy0, ix1, iy1)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        px, py = xs - x0, ys - y0
        along = px * ux + py * uy
        across = np.abs(px * -uy + py * ux)
        d = np.maximum(across - width / 2.0, np.maximum(-along, along - length))
        self.paste_coverage(np.clip(0.5 - d, 0.0, 1.0), ix0, iy0, color, alpha, glow)

    def hline(self, x0, x1, y, color, alpha=1.0, width=1.0, glow=0.0):
        self.rrect((min(x0, x1), y - width / 2.0, max(x0, x1), y + width / 2.0),
                   fill=color, fill_alpha=alpha, glow=glow)

    def vline(self, x, y0, y1, color, alpha=1.0, width=1.0, glow=0.0):
        self.rrect((x - width / 2.0, min(y0, y1), x + width / 2.0, max(y0, y1)),
                   fill=color, fill_alpha=alpha, glow=glow)

    # ------------------------------------------------------- OpenCV polylines
    def polylines(self, polys, color, alpha=1.0, width=1, closed=False, glow=0.0):
        """Anti-aliased polylines (list of Nx2 point arrays) via OpenCV."""
        polys = [np.asarray(p, dtype=np.float32).reshape(-1, 2) for p in polys if len(p) >= 2]
        if not polys:
            return
        allp = np.concatenate(polys)
        pad = width + 3
        reg = self._region(allp[:, 0].min() - pad, allp[:, 1].min() - pad,
                           allp[:, 0].max() + pad, allp[:, 1].max() + pad, pad=0)
        if reg is None:
            return
        ix0, iy0, ix1, iy1 = reg
        mask = np.zeros((iy1 - iy0, ix1 - ix0), np.uint8)
        fixed = [np.round((p - (ix0, iy0)) * 16.0).astype(np.int32) for p in polys]
        cv2.polylines(mask, fixed, closed, 255, thickness=max(1, int(round(width))),
                      lineType=cv2.LINE_AA, shift=4)
        self.paste_mask(Image.fromarray(mask), ix0, iy0, color, alpha, glow)

    def polyline(self, pts, color, alpha=1.0, width=1, closed=False, glow=0.0):
        self.polylines([pts], color, alpha, width, closed, glow)

    def fill_polygon(self, pts, color, alpha=1.0, glow=0.0):
        pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
        reg = self._region(pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())
        if reg is None:
            return
        ix0, iy0, ix1, iy1 = reg
        mask = np.zeros((iy1 - iy0, ix1 - ix0), np.uint8)
        cv2.fillPoly(mask, [np.round((pts - (ix0, iy0)) * 16.0).astype(np.int32)], 255,
                     lineType=cv2.LINE_AA, shift=4)
        self.paste_mask(Image.fromarray(mask), ix0, iy0, color, alpha, glow)

    # --------------------------------------------------------------- output
    def flatten(self, glow_gain=1.0):
        """Return a float32 HxWx3 array with the blurred glow layer added."""
        arr = np.asarray(self.img, dtype=np.float32)
        if self.glow is not None and glow_gain > 0:
            arr = arr + soft_glow(np.asarray(self.glow, dtype=np.float32)) * glow_gain
        return arr


def soft_glow(src, scale=4, sigmas=(2.0, 7.0), weights=(1.25, 1.35)):
    """Two-radius bloom computed at reduced resolution (cheap and smooth)."""
    h, w = src.shape[:2]
    small = cv2.resize(src, (w // scale, h // scale), interpolation=cv2.INTER_AREA)
    acc = None
    for s, k in zip(sigmas, weights):
        b = cv2.GaussianBlur(small, (0, 0), s) * k
        acc = b if acc is None else acc + b
    return cv2.resize(acc, (w, h), interpolation=cv2.INTER_LINEAR)


# --------------------------------------------------------------------------
# Shared backgrounds (built once per process)
# --------------------------------------------------------------------------
@lru_cache(maxsize=8)
def background(kind="radial"):
    h, w = HEIGHT, WIDTH
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = np.array(BG, np.float32)
    if kind == "flat":
        arr = np.broadcast_to(base, (h, w, 3)).copy()
    else:
        nx, ny = (xx - w * 0.5) / (w * 0.5), (yy - h * 0.46) / (h * 0.5)
        r = np.sqrt(nx * nx * 0.8 + ny * ny)
        lift = np.clip(1.0 - r, 0.0, 1.0) ** 1.6
        tint = np.array([7.0, 8.5, 9.0], np.float32)
        arr = base + lift[..., None] * tint
    # static ordered dither keeps dark gradients from banding
    rng = np.random.default_rng(7)
    arr += rng.uniform(-0.5, 0.5, size=(h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8))


@lru_cache(maxsize=8)
def grid_mask(cell=48, major=4, x_off=0, y_off=0):
    """Full-frame L mask of a faint engineering grid with + marks."""
    m = np.zeros((HEIGHT, WIDTH), np.uint8)
    for x in range(x_off % cell, WIDTH, cell):
        m[:, x] = 20
    for y in range(y_off % cell, HEIGHT, cell):
        m[y, :] = 20
    for xi, x in enumerate(range(x_off % cell, WIDTH, cell)):
        for yi, y in enumerate(range(y_off % cell, HEIGHT, cell)):
            if xi % major == 0 and yi % major == 0:
                m[max(0, y - 4):y + 5, x] = 90
                m[y, max(0, x - 4):x + 5] = 90
    return Image.fromarray(m)
