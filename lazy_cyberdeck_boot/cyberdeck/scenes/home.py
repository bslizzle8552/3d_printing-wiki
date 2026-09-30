"""Home interface: four large tiles, selection glides from CHATGPT to CODEX."""

import math

from .. import gfx, ui
from .. import timeline as T
from ..config import (BG, BG_HOVER, BG_RAISED, GREEN, GREEN_SOFT, LINE, LINE_DIM, LINE_FAINT,
                      TEXT, TEXT_DIM, TEXT_FAINT, TEXT_SOFT, WHITE)
from ..easing import (clamp01, in_out_cubic, in_out_sine, lerp, lerp_color, lerp_rect,
                      out_cubic, progress, span)

TILE_W, TILE_H, GAP = 384.0, 440.0, 32.0
TILES_X0 = (1920.0 - (4 * TILE_W + 3 * GAP)) / 2.0
TILES_Y0 = 330.0
APPS = [
    ("CHATGPT", "ASK  PLAN  WRITE"),
    ("CODEX", "GENERATE  BUILD  SHIP"),
    ("CAD", "DESIGN  MODEL  PRINT"),
    ("DESKTOP", "FULL LINUX SESSION"),
]
CODEX = 1


def selection_index(t):
    """Continuous selection position (0 = CHATGPT, 1 = CODEX)."""
    return span(t, T.SELECT_MOVE_START, T.SELECT_MOVE_END, in_out_cubic)


def _highlight(i, t):
    return clamp01(1.0 - abs(selection_index(t) - i)) ** 1.5


def _enter(i, t):
    return progress(t, T.HOME_IN_START + 0.20 + 0.07 * i, 0.55, out_cubic)


def _press(t):
    """0 -> 1 -> 0 dip around the press moment."""
    k = progress(t, T.PRESS, 0.30)
    return math.sin(math.pi * k) if 0 < k < 1 else 0.0


def zoom_rect(t):
    """The CODEX tile growing to fill the screen as the app opens."""
    k = span(t, T.CODEX_ZOOM_START, T.CODEX_ZOOM_END, in_out_cubic)
    return lerp_rect(tile_rect(CODEX, T.CODEX_ZOOM_START), (0.0, 0.0, 1920.0, 1080.0), k), k


def tile_rect(i, t):
    x0 = TILES_X0 + i * (TILE_W + GAP)
    y0 = TILES_Y0 + 40.0 * (1.0 - _enter(i, t)) - 10.0 * _highlight(i, t)
    rect = (x0, y0, x0 + TILE_W, y0 + TILE_H)
    s = 1.0 - 0.025 * _press(t) * (i == CODEX)
    if s != 1.0:
        cx, cy = (rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0
        rect = (cx + (rect[0] - cx) * s, cy + (rect[1] - cy) * s,
                cx + (rect[2] - cx) * s, cy + (rect[3] - cy) * s)
    return rect


# ------------------------------------------------------------------- icons
def _icon_chat(cv, cx, cy, col, acc, a):
    cv.rrect((cx - 56, cy - 40, cx + 56, cy + 30), 16, stroke=col, stroke_alpha=a, stroke_width=4)
    cv.line(cx - 34, cy + 28, cx - 44, cy + 50, col, a, 4)
    cv.line(cx - 45, cy + 49, cx - 14, cy + 28, col, a, 4)
    for k in (-1, 0, 1):
        cv.circle(cx + k * 24, cy - 5, 6, fill=acc, fill_alpha=a)


def _icon_codex(cv, cx, cy, col, acc, a):
    cv.line(cx - 30, cy - 34, cx - 62, cy, col, a, 5)
    cv.line(cx - 62, cy, cx - 30, cy + 34, col, a, 5)
    cv.line(cx + 30, cy - 34, cx + 62, cy, col, a, 5)
    cv.line(cx + 62, cy, cx + 30, cy + 34, col, a, 5)
    cv.line(cx + 12, cy - 44, cx - 12, cy + 44, acc, a, 5)


def _icon_cad(cv, cx, cy, col, acc, a):
    s = 46.0
    c30, s30 = math.cos(math.radians(30)) * s, math.sin(math.radians(30)) * s
    top = (cx, cy - s)
    left, right = (cx - c30, cy - s30), (cx + c30, cy - s30)
    mid = (cx, cy)
    bl, br, bot = (cx - c30, cy + s30), (cx + c30, cy + s30), (cx, cy + s)
    for p, q in ((left, bl), (bl, bot), (bot, br), (br, right), (mid, bot)):
        cv.line(*p, *q, col, a, 4)
    for p, q in ((top, left), (top, right), (left, mid), (right, mid)):
        cv.line(*p, *q, acc, a, 4)


def _icon_desktop(cv, cx, cy, col, acc, a):
    cv.rrect((cx - 62, cy - 44, cx + 62, cy + 30), 8, stroke=col, stroke_alpha=a, stroke_width=4)
    cv.line(cx, cy + 30, cx, cy + 46, col, a, 4)
    cv.line(cx - 28, cy + 48, cx + 28, cy + 48, col, a, 4)
    cv.rrect((cx - 44, cy - 28, cx - 6, cy + 2), 3, stroke=acc, stroke_alpha=a, stroke_width=3)
    cv.rrect((cx + 6, cy - 28, cx + 44, cy - 12), 3, stroke=col, stroke_alpha=a, stroke_width=3)
    cv.rrect((cx + 6, cy - 6, cx + 44, cy + 14), 3, stroke=col, stroke_alpha=a, stroke_width=3)


ICONS = [_icon_chat, _icon_codex, _icon_cad, _icon_desktop]


def _tile(cv, i, t, alpha):
    a = alpha * _enter(i, t)
    if a <= 0.003:
        return
    h = _highlight(i, t)
    x0, y0, x1, y1 = tile_rect(i, t)
    if i == CODEX and t > T.CODEX_ZOOM_START:
        rect, k = zoom_rect(t)
        cv.rrect(rect, lerp(18.0, 0.0, k), fill=lerp_color(BG_HOVER, BG, k),
                 fill_alpha=0.94 + 0.06 * k, stroke=GREEN_SOFT, stroke_alpha=1.0 - k,
                 stroke_width=1.5)
        a *= 1.0 - span(t, T.CODEX_ZOOM_START, T.CODEX_ZOOM_START + 0.22)
        if a <= 0.003:
            return
    else:
        cv.rrect((x0, y0, x1, y1), 18, fill=lerp_color(BG_RAISED, BG_HOVER, h),
                 fill_alpha=a * 0.94, stroke=LINE_FAINT, stroke_width=1.0,
                 audit=f"tile {APPS[i][0]}")
        if h > 0:
            cv.rrect((x0, y0, x1, y1), 18, stroke=GREEN_SOFT, stroke_alpha=a * h,
                     stroke_width=1.5, glow=0.25 * h)
    cv.text(x0 + 28, y0 + 42, f"{i + 1:02d}", 14, "mono", TEXT_FAINT, a, valign="cap")
    rw = cv.text(x1 - 28, y0 + 42, "READY", 12, "mono", TEXT_DIM, a, tracking=1.5,
                 align="right", valign="cap")
    cv.circle(x1 - 28 - rw - 12, y0 + 42, 3.5, fill=GREEN if h > 0.5 else LINE,
              fill_alpha=a)
    col = lerp_color(TEXT_SOFT, WHITE, h)
    acc = lerp_color(TEXT_SOFT, GREEN, h)
    ICONS[i](cv, (x0 + x1) / 2.0, y0 + 178, col, acc, a)
    cv.hline(x0 + 28, x1 - 28, y1 - 132, LINE_FAINT, a)
    name, sub = APPS[i]
    cv.text(x0 + 28, y1 - 90, name, 32, "sans", lerp_color(TEXT_SOFT, WHITE, h), a,
            tracking=5.0, valign="cap")
    cv.text(x0 + 28, y1 - 50, sub, 13, "mono", lerp_color(TEXT_FAINT, TEXT_DIM, h), a,
            tracking=2.0, valign="cap")


def _selection(cv, t, alpha):
    appear = progress(t, T.HOME_IN_END - 0.05, 0.45, out_cubic)
    if appear <= 0 or alpha <= 0:
        return
    lead = span(t, T.SELECT_MOVE_START, T.SELECT_MOVE_END - 0.12, in_out_cubic)
    trail = span(t, T.SELECT_MOVE_START + 0.12, T.SELECT_MOVE_END, in_out_cubic)
    r0, r1 = tile_rect(0, t), tile_rect(1, t)
    left = lerp(r0[0], r1[0], trail)
    right = lerp(r0[2], r1[2], lead)
    top = min(tile_rect(0, t)[1], tile_rect(1, t)[1])
    bottom = top + TILE_H
    off = lerp(34.0, 12.0, appear) + 4.0 * _press(t)
    box = (left - off, top - off, right + off, bottom + off)
    breathe = 0.86 + 0.14 * math.cos(2.0 * math.pi * (t - T.HOME_IN_END) / 1.2)
    ui.corner_brackets(cv, box, 26.0, GREEN, alpha * appear * breathe, 2.5,
                       glow=0.2 + 0.25 * breathe)


def _knob_hint(cv, t, alpha):
    a = alpha * progress(t, T.HOME_IN_START + 0.55, 0.5, out_cubic)
    if a <= 0:
        return
    y = 934.0
    left_label, right_label = "ROTATE TO SELECT", "PRESS TO OPEN"
    lw = gfx.measure(left_label, 13, "sans", 4.0)
    rw = gfx.measure(right_label, 13, "sans", 4.0)
    total = 40.0 + 18.0 + lw + 64.0 + rw
    x = 960.0 - total / 2.0
    cx = x + 20.0
    press = _press(t)
    cv.circle(cx, y, 20.0, stroke=lerp_color(LINE, GREEN, press), stroke_alpha=a,
              stroke_width=1.5)
    if press > 0:
        cv.circle(cx, y, 20.0, fill=GREEN, fill_alpha=a * 0.25 * press, glow=0.5 * press)
    ang = math.radians(-30.0 + 30.0 * selection_index(t))
    cv.line(cx, y, cx + 13.0 * math.sin(ang), y - 13.0 * math.cos(ang), TEXT, a, 2.0)
    for k in range(12):
        ta = math.radians(k * 30.0)
        cv.line(cx + 25 * math.sin(ta), y - 25 * math.cos(ta), cx + 28 * math.sin(ta),
                y - 28 * math.cos(ta), LINE_DIM, a, 1.2)
    tx = x + 58.0
    cv.text(tx, y, left_label, 13, "sans", TEXT_DIM, a, tracking=4.0, valign="cap")
    cv.circle(tx + lw + 32.0, y, 2.5, fill=LINE, fill_alpha=a)
    cv.text(tx + lw + 64.0, y, right_label, 13, "sans", TEXT_DIM, a, tracking=4.0, valign="cap")


def render(t):
    cv = gfx.Canvas(gfx.background())
    zoom_out = span(t, T.CODEX_ZOOM_START, T.CODEX_ZOOM_START + 0.35, in_out_sine)
    others = 1.0 - zoom_out
    cv.paste_mask(gfx.grid_mask(), 0, 0, LINE, 0.55)
    ui.status_bar(cv, "HOME", alpha=progress(t, T.HOME_IN_START + 0.05, 0.5, out_cubic))
    la = progress(t, T.HOME_IN_START + 0.15, 0.5, out_cubic) * others
    cv.text(ui.MX + 48, 262, "SELECT WORKSPACE", 14, "sans", TEXT_DIM, la, tracking=4.5,
            valign="cap")
    sel = 1 if selection_index(t) > 0.5 else 0
    cv.text(1920 - ui.MX - 48, 262, f"{sel + 1:02d} / 04", 14, "mono", TEXT_SOFT, la,
            align="right", valign="cap")
    for i in range(4):
        _tile(cv, i, t, 1.0 if i == CODEX else others)
    k = progress(t, T.PRESS + 0.02, 0.55, out_cubic)
    if 0 < k < 1:
        x0, y0, x1, y1 = tile_rect(CODEX, t)
        cv.circle((x0 + x1) / 2.0, y0 + 178, 20 + 150 * k, stroke=GREEN,
                  stroke_alpha=0.45 * (1.0 - k), stroke_width=2.0)
    _selection(cv, t, others)
    _knob_hint(cv, t, others)
    return cv
