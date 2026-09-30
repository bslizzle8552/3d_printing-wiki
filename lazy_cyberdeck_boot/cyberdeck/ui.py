"""Reusable HUD components shared by the scenes."""

import math

from . import logo
from .config import (BG_PANEL, GREEN, LINE, LINE_DIM, LINE_FAINT, TEXT, TEXT_DIM, TEXT_FAINT,
                     TEXT_SOFT, WIDTH)
from .easing import clamp01

MX = 96                  # standard left / right margin
RX = WIDTH - MX


def section_label(cv, x, y, index, title, alpha=1.0, width=None, line_progress=1.0):
    """'01  SYSTEM DIAGNOSTICS' with a hairline underneath."""
    if alpha <= 0:
        return
    w = cv.text(x, y, index, 14, "mono", GREEN, alpha, valign="cap")
    cv.text(x + w + 14, y, title, 14, "sans", TEXT_DIM, alpha, tracking=4.0, valign="cap")
    if width:
        cv.hline(x, x + width * clamp01(line_progress), y + 22, LINE_FAINT, alpha)


def panel(cv, box, alpha=1.0, title=None, meta=None, radius=10.0, fill_alpha=0.78):
    """Charcoal panel with hairline border, corner ticks and header labels."""
    if alpha <= 0:
        return
    x0, y0, x1, y1 = box
    cv.rrect(box, radius, fill=BG_PANEL, fill_alpha=fill_alpha * alpha,
             stroke=LINE_FAINT, stroke_alpha=alpha, stroke_width=1.0, audit="panel")
    tick = 10
    for cx, sx in ((x0, 1), (x1, -1)):
        for cy, sy in ((y0, 1), (y1, -1)):
            cv.hline(cx + sx * 0.5, cx + sx * tick, cy + sy * 0.5, LINE, alpha * 0.9)
            cv.vline(cx + sx * 0.5, cy + sy * 0.5, cy + sy * tick, LINE, alpha * 0.9)
    if title:
        cv.text(x0 + 20, y0 + 26, title, 13, "mono", TEXT_DIM, alpha, tracking=1.5, valign="cap")
    if meta:
        cv.text(x1 - 20, y0 + 26, meta, 13, "mono", TEXT_FAINT, alpha, tracking=1.0,
                align="right", valign="cap")


def corner_brackets(cv, box, length=18.0, color=TEXT, alpha=1.0, width=2.0, glow=0.0):
    x0, y0, x1, y1 = box
    length = min(length, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    hw = width / 2.0
    for cx, sx in ((x0, 1), (x1, -1)):
        for cy, sy in ((y0, 1), (y1, -1)):
            cv.hline(cx, cx + sx * length, cy + sy * hw, color, alpha, width, glow)
            cv.vline(cx + sx * hw, cy + sy * width, cy + sy * length, color, alpha, width, glow)


def segmented_bar(cv, x0, x1, y, value, alpha=1.0, height=6.0, segments=48, gap=4.0,
                  color=GREEN, glow=0.3):
    """Hardware-style segmented progress bar; `value` in 0..1."""
    if alpha <= 0:
        return
    seg_w = (x1 - x0 - gap * (segments - 1)) / segments
    filled = value * segments
    for i in range(segments):
        sx = x0 + i * (seg_w + gap)
        k = clamp01(filled - i)
        cv.rect((sx, y, sx + seg_w, y + height), LINE_FAINT, alpha)
        if k > 0:
            cv.rect((sx, y, sx + seg_w, y + height), color, alpha * k, glow=glow)


def spinner(cv, cx, cy, r, t, color=TEXT_DIM, alpha=1.0, width=2.0):
    cv.arc(cx, cy, r, width, 0, 360, LINE_DIM, alpha * 0.6)
    cv.arc(cx, cy, r, width, (t * 540.0) % 360.0, 100.0, color, alpha)


def status_led(cv, cx, cy, on, alpha=1.0, r=5.0):
    """Grey ring while pending; fills green as `on` goes 0 -> 1."""
    cv.circle(cx, cy, r, stroke=LINE, stroke_alpha=alpha * (1.0 - on), stroke_width=1.5)
    if on > 0:
        cv.circle(cx, cy, r, fill=GREEN, fill_alpha=alpha * on, glow=0.5 * on)


def wifi_icon(cv, cx, cy, alpha=1.0, color=TEXT_SOFT):
    for i, r in enumerate((6.0, 12.0, 18.0)):
        cv.arc(cx, cy, r, 2.4, 315.0, 90.0, color, alpha * (1.0 if i < 2 else 0.9))
    cv.circle(cx, cy - 0.5, 2.2, fill=color, fill_alpha=alpha)


def battery_icon(cv, x, cy, level, alpha=1.0, color=TEXT_SOFT):
    w, h = 34.0, 16.0
    cv.rrect((x, cy - h / 2, x + w, cy + h / 2), 3.5, stroke=color, stroke_alpha=alpha,
             stroke_width=1.6)
    cv.rrect((x + w + 1.5, cy - 3.5, x + w + 4.0, cy + 3.5), 1.0, fill=color, fill_alpha=alpha)
    inner = (w - 6.0) * clamp01(level)
    cv.rrect((x + 3.0, cy - h / 2 + 3.0, x + 3.0 + inner, cy + h / 2 - 3.0), 1.5,
             fill=GREEN if level > 0.2 else TEXT, fill_alpha=alpha)
    return w + 4.0


def signal_bars(cv, x, base_y, level, alpha=1.0, color=TEXT_SOFT):
    for i in range(4):
        h = 5.0 + i * 4.0
        on = level > i / 4.0
        cv.rect((x + i * 6.0, base_y - h, x + i * 6.0 + 3.5, base_y),
                color if on else LINE_DIM, alpha)
    return 4 * 6.0


def status_bar(cv, title, clock="10:24", alpha=1.0, y=66.0, show_logo=True, sub=None):
    """Top status bar used by the device UI screens."""
    if alpha <= 0:
        return
    x = MX
    if show_logo:
        logo.draw(cv, MX + logo.ASPECT * 13.0, y, 26.0, alpha, glow=0.15, dot_glow=0.6)
        x = MX + logo.ASPECT * 26.0 + 20.0
    w = cv.text(x, y, title, 16, "sans", TEXT, alpha, tracking=5.0, valign="cap")
    if sub:
        cv.text(x + w + 18, y, sub, 13, "mono", TEXT_FAINT, alpha, tracking=1.5, valign="cap")
    # right cluster: agent link . wifi . battery . clock
    right = WIDTH - MX
    cw = cv.text(right, y, clock, 18, "mono", TEXT, alpha, align="right", valign="cap")
    bx = right - cw - 26.0 - 38.0
    battery_icon(cv, bx, y, 0.87, alpha)
    cv.text(bx - 10.0, y, "87%", 13, "mono", TEXT_DIM, alpha, align="right", valign="cap")
    wx = bx - 76.0
    wifi_icon(cv, wx, y + 7.0, alpha)
    lx = wx - 36.0
    lw = cv.text(lx, y, "AGENT LINK", 12, "sans", TEXT_DIM, alpha, tracking=3.0,
                 align="right", valign="cap")
    cv.circle(lx - lw - 14.0, y, 4.0, fill=GREEN, fill_alpha=alpha, glow=0.8)
    cv.hline(MX, WIDTH - MX, y + 38.0, LINE_FAINT, alpha)


def value_block(cv, x, y, label, value, unit="", alpha=1.0, value_color=TEXT):
    cv.text(x, y, label, 12, "mono", TEXT_FAINT, alpha, tracking=1.5, valign="cap")
    w = cv.text(x, y + 32, value, 24, "mono", value_color, alpha, valign="cap")
    if unit:
        cv.text(x + w + 6, y + 36, unit, 13, "mono", TEXT_DIM, alpha, valign="cap")


def typed(text, t, start, cps):
    """Prefix of `text` visible at time t when typing at `cps` chars/second."""
    if t <= start:
        return ""
    return text[: min(len(text), int((t - start) * cps))]


def blink(t, rate=1.9):
    return 1.0 if math.fmod(t * rate, 1.0) < 0.55 else 0.0
