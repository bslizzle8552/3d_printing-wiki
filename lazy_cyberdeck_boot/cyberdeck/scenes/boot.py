"""Black open -> LC logo -> title card -> boot diagnostics with telemetry."""

import math

import numpy as np

from .. import gfx, logo, ui
from .. import timeline as T
from ..config import (GREEN, LINE, LINE_DIM, LINE_FAINT, TEXT, TEXT_DIM, TEXT_FAINT,
                      TEXT_SOFT)
from ..easing import (clamp01, fbm, in_cubic, in_out_cubic, in_out_sine, lerp, out_cubic,
                      progress, span)

LOGO_BIG = (960.0, 468.0, 132.0)                       # cx, cy, height
LOGO_HEADER = (ui.MX + logo.ASPECT * 16.0, 88.0, 32.0)

DIAG_X = 132.0
DIAG_Y0 = 296.0
DIAG_DY = 58.0
DIAG_SIZE = 30
STATUS_COL = 17
COL_R = 1040.0

KERNEL_LOG = [
    "vc4-drm gpu: DSI-1 panel 7.0in 60Hz attached",
    "goodix-ts 1-005d: GT911 ready, 10 touch points",
    "snd-soc: i2s card registered, 48000 Hz s16le",
    "rotary0: T-Encoder Pro online, 24 detents",
    "brcmfmac: wlan0 associated, 5 GHz, -48 dBm",
    "lc-agentd: secure agent link established",
]


def _appear(t, t0, dur=0.45):
    return progress(t, t0, dur, out_cubic)


def _resolve_time(i):
    return T.DIAG_TIMES[i] + T.DIAG_RESOLVE


def boot_progress(t):
    v = 0.04 * span(t, T.HEADER_MOVE_END - 0.1, T.DIAG_START + 0.1)
    for t0 in T.DIAG_TIMES:
        v += 0.16 * span(t, t0 + 0.05, t0 + T.DIAG_RESOLVE + 0.12, in_out_sine)
    return clamp01(v)


# ---------------------------------------------------------------- title card
def _logo_state(t):
    m = span(t, T.HEADER_MOVE_START, T.HEADER_MOVE_END, in_out_cubic)
    (x0, y0, h0), (x1, y1, h1) = LOGO_BIG, LOGO_HEADER
    h = math.exp(lerp(math.log(h0), math.log(h1), m))
    return lerp(x0, x1, m), lerp(y0, y1, m), h, m


def _logo(cv, t):
    reveal = span(t, T.LOGO_DRAW_START, T.LOGO_DRAW_END, in_out_cubic)
    if reveal <= 0:
        return
    x, y, h, m = _logo_state(t)
    dot = progress(t, T.LOGO_DOT, 0.45)
    logo.draw(cv, x, y, h, progress(t, T.LOGO_DRAW_START, 0.2), reveal, dot,
              glow=lerp(0.16, 0.08, m), dot_glow=lerp(0.9, 0.5, m))
    k = progress(t, T.LOGO_DOT, 1.2, out_cubic)
    if 0 < k < 1 and m < 1:
        ccx = x + (logo.ASPECT / 2.0 - 0.5) * h
        for delay, gain in ((0.0, 0.34), (0.16, 0.18)):
            kk = progress(t, T.LOGO_DOT + delay, 1.2, out_cubic)
            if 0 < kk < 1:
                cv.circle(ccx, y, 0.5 * h + 170.0 * kk, stroke=GREEN,
                          stroke_alpha=gain * (1.0 - kk) ** 1.6 * (1.0 - m), stroke_width=1.5)


def _title_card(cv, t):
    fade = 1.0 - span(t, T.HEADER_MOVE_START, T.HEADER_MOVE_START + 0.40, in_out_sine)
    if fade <= 0 or t < T.TITLE_IN:
        return
    drift = -18.0 * span(t, T.HEADER_MOVE_START, T.HEADER_MOVE_START + 0.5, in_cubic)
    a = progress(t, T.TITLE_IN, 0.7, out_cubic) * fade
    rise = 10.0 * (1.0 - progress(t, T.TITLE_IN, 0.9, out_cubic))
    track = lerp(26.0, 18.0, progress(t, T.TITLE_IN, 1.2, out_cubic))
    cv.text(960, 640 + rise + drift, "LAZY CYBERDECK", 46, "sans", TEXT, a, tracking=track,
            align="center", glow=0.10)
    hl = progress(t, T.TITLE_IN + 0.25, 0.7, in_out_cubic)
    if hl > 0:
        cv.hline(960 - 170 * hl, 960 + 170 * hl, 670 + drift, LINE, 0.9 * fade)

    sub = "PORTABLE AGENT TERMINAL"
    x = 960 - gfx.measure(sub, 18, "mono", 7.0) / 2.0
    shown = ui.typed(sub, t, T.SUBTITLE_IN, 42.0)
    y = 708 + drift
    if shown:
        cv.text(x, y, shown, 18, "mono", TEXT_DIM, fade, tracking=7.0)
    if T.SUBTITLE_IN <= t < T.HEADER_MOVE_START + 0.2:
        cx = x + (gfx.measure(shown, 18, "mono", 7.0) + 8.0 if shown else 0.0)
        cap = gfx.metrics(18, "mono")[2]
        cv.rect((cx, y - cap - 1, cx + 10, y + 2), GREEN, ui.blink(t - T.SUBTITLE_IN) * fade,
                glow=0.5)


# -------------------------------------------------------------- boot screen
def _header(cv, t):
    a = span(t, T.HEADER_MOVE_END - 0.30, T.HEADER_MOVE_END + 0.20, in_out_sine)
    lx = ui.MX + logo.ASPECT * 32.0 + 20.0
    cv.text(lx, 78, "LAZY CYBERDECK", 18, "sans", TEXT, a, tracking=6.0, valign="cap")
    cv.text(lx, 101, "PORTABLE AGENT TERMINAL", 12, "mono", TEXT_DIM, a, tracking=2.5,
            valign="cap")
    secs = max(0.0, t)
    cv.text(ui.RX, 78, f"T+00:{secs:05.2f}", 18, "mono", TEXT_SOFT, a, align="right",
            valign="cap")
    cv.text(ui.RX, 101, "BOOT SEQUENCE   FW 2.4.1", 12, "mono", TEXT_DIM, a, tracking=1.5,
            align="right", valign="cap")
    d = span(t, T.HEADER_MOVE_END - 0.15, T.HEADER_MOVE_END + 0.55, in_out_cubic)
    if d > 0:
        cv.hline(ui.MX, ui.MX + (ui.RX - ui.MX) * d, 136, LINE_DIM, 1.0)


def _diagnostics(cv, t):
    a = _appear(t, T.HEADER_MOVE_END - 0.10)
    ui.section_label(cv, ui.MX, 206 + 8 * (1 - a), "01", "SYSTEM DIAGNOSTICS", a, width=820,
                     line_progress=_appear(t, T.HEADER_MOVE_END, 0.8))
    char_w = gfx.measure("0", DIAG_SIZE, "mono")
    cap = gfx.metrics(DIAG_SIZE, "mono")[2]
    status_x = DIAG_X + STATUS_COL * char_w
    for i, (label, status, detail) in enumerate(T.DIAGNOSTICS):
        t0 = T.DIAG_TIMES[i]
        if t < t0:
            continue
        y = DIAG_Y0 + i * DIAG_DY
        cy = y - cap / 2.0
        ap = progress(t, t0, 0.18, out_cubic)
        xs = -10.0 * (1.0 - ap)
        shown = ui.typed(label, t, t0, 90.0)
        lw = cv.text(DIAG_X + xs, y, shown, DIAG_SIZE, "mono", TEXT, ap)
        if len(shown) == len(label):
            # dot leader fills the gap up to the status column ("DISPLAY ........ ONLINE")
            gap = status_x - char_w - (DIAG_X + lw + char_w)
            n_dots = max(1, int(gap / gfx.measure(".", DIAG_SIZE, "mono") + 0.25))
            k = clamp01((t - t0 - len(label) / 90.0) / 0.12)
            dots = "." * int(round(k * n_dots))
            cv.text(DIAG_X + xs + lw + char_w, y, dots, DIAG_SIZE, "mono", TEXT_FAINT, ap)
        tr = _resolve_time(i)
        on = progress(t, tr, 0.25, out_cubic)
        ui.status_led(cv, 106.0, cy, on, ap)
        if on <= 0:
            ui.spinner(cv, status_x + 11.0, cy, 9.0, t - t0, TEXT_DIM, ap)
            continue
        flash = 1.0 - progress(t, tr, 0.7, out_cubic)
        if flash > 0:
            cv.rrect((88.0, cy - 25.0, 88.0 + 800.0 * out_cubic(on), cy + 25.0), 4.0,
                     fill=GREEN, fill_alpha=0.07 * flash)
        cv.text(status_x + 6.0 * (1.0 - on), y, status, DIAG_SIZE, "mono", GREEN, on,
                glow=0.12 + 0.5 * flash)
        det = ui.typed(detail, t, tr + 0.05, 110.0)
        if det:
            cv.text(640.0, cy, det, 15, "mono", TEXT_DIM, on, tracking=0.5, valign="cap")


def _kernel_log(cv, t):
    a = _appear(t, T.HEADER_MOVE_END + 0.15)
    ui.section_label(cv, ui.MX, 672 + 8 * (1 - a), "03", "KERNEL LOG", a, width=820,
                     line_progress=_appear(t, T.HEADER_MOVE_END + 0.2, 0.8))
    lines = [(i, _resolve_time(i)) for i in range(len(KERNEL_LOG)) if t >= _resolve_time(i)]
    for row, (i, tr) in enumerate(lines):
        text = f"[{tr + 0.0021 + 0.0137 * i:>12.6f}] {KERNEL_LOG[i]}"
        shown = ui.typed(text, t, tr, 260.0)
        newest = row == len(lines) - 1
        col = TEXT_DIM if newest else TEXT_FAINT
        cv.text(ui.MX, 712 + row * 22, shown, 14, "mono", col, a * progress(t, tr, 0.15))


def _signal(x, t, variant=0):
    ph = t * (2.4 if variant == 0 else 1.7) + variant * 3.1
    s = (0.52 * np.sin(2 * np.pi * (3.0 * x + ph * 0.60))
         + 0.26 * np.sin(2 * np.pi * (7.1 * x - ph * 1.30) + 1.2)
         + 0.12 * np.sin(2 * np.pi * (17.3 * x + ph * 2.10))
         + 0.06 * np.sin(2 * np.pi * (41.0 * x - ph * 3.70)))
    env = 0.55 + 0.45 * np.sin(2 * np.pi * (0.9 * x - ph * 0.35))
    window = np.clip(np.minimum(x, 1.0 - x) * 14.0, 0.0, 1.0)
    return s * env * window * (0.85 + 0.15 * math.sin(t * 5.3))


def _waveform_panel(cv, t, a, dy):
    box = (COL_R, 238 + dy, ui.RX, 432 + dy)
    ui.panel(cv, box, a, "AUDIO BUS  I2S", "48 KHZ   CH 1/2")
    x0, y0, x1, y1 = box[0] + 22, box[1] + 52, box[2] - 22, box[3] - 20
    mid = (y0 + y1) / 2.0
    for i in range(1, 12):
        cv.vline(x0 + (x1 - x0) * i / 12.0, y0, y1, LINE_FAINT, a * 0.7)
    cv.hline(x0, x1, mid, LINE_DIM, a * 0.8)
    live = progress(t, _resolve_time(2), 0.6, in_out_sine)
    xs = np.linspace(0.0, 1.0, 420)
    amp = (y1 - y0) * 0.44
    s2 = _signal(xs, t * 0.8, 1) * (0.02 + 0.55 * live)
    cv.polyline(np.stack([x0 + xs * (x1 - x0), mid - s2 * amp], 1), TEXT_DIM, a * 0.5, 1)
    s1 = _signal(xs, t, 0) * (0.03 + 0.97 * live)
    cv.polyline(np.stack([x0 + xs * (x1 - x0), mid - s1 * amp], 1), GREEN, a, 2, glow=0.25)
    label = "SELF-TEST  -12 DBFS" if live > 0.5 else "IDLE"
    cv.text(x1, y1 - 12, label, 12, "mono", TEXT_FAINT, a, align="right", valign="cap")


def _cpu_panel(cv, t, a, dy):
    box = (COL_R, 454 + dy, 1422.0, 702 + dy)
    ui.panel(cv, box, a, "CPU  BCM2711", "4x A72  1.80 GHZ")
    busy = 0.35 + 0.4 * span(t, T.HEADER_MOVE_END, T.DIAG_START + 0.5) - 0.3 * span(
        t, T.BOOT_COMPLETE, T.BOOT_COMPLETE + 1.0)
    bx0, bx1 = box[0] + 66.0, box[2] - 86.0
    loads = []
    for i in range(4):
        y = box[1] + 78 + i * 38
        load = clamp01(busy + 0.30 * fbm(t * 1.6 + i * 7.7, i) + 0.05 * math.sin(t * 9 + i))
        load = max(0.04, min(0.97, load))
        loads.append(load)
        cv.text(box[0] + 22, y, f"C{i}", 13, "mono", TEXT_DIM, a, valign="cap")
        cv.rect((bx0, y - 3, bx1, y + 3), LINE_FAINT, a)
        cv.rect((bx0, y - 3, bx0 + (bx1 - bx0) * load, y + 3), TEXT_SOFT if load < 0.8 else GREEN,
                a * 0.9)
        cv.text(box[2] - 22, y, f"{int(load * 100):3d}%", 13, "mono", TEXT_SOFT, a,
                align="right", valign="cap")
    la = sum(loads) / 4.0 * 3.2
    cv.text(box[0] + 22, box[3] - 24, f"LOAD {la:4.2f} {la * 0.62:4.2f} {la * 0.31:4.2f}", 12,
            "mono", TEXT_FAINT, a, tracking=1.0, valign="cap")


def _dial_panel(cv, t, a, dy):
    box = (1442.0, 454 + dy, ui.RX, 702 + dy)
    ui.panel(cv, box, a, "BOOT", "RUNLEVEL 5")
    cx, cy = (box[0] + box[2]) / 2.0, box[1] + 130.0
    v = boot_progress(t)
    done = progress(t, T.BOOT_COMPLETE, 0.4, out_cubic)
    for i in range(24):
        ang = math.radians(i * 15.0)
        lit = v * 24.0 > i + 0.5
        r0, r1 = 74.0, 80.0 if i % 6 else 84.0
        cv.line(cx + r0 * math.sin(ang), cy - r0 * math.cos(ang),
                cx + r1 * math.sin(ang), cy - r1 * math.cos(ang),
                GREEN if lit else LINE_DIM, a, 2.0, glow=0.2 if lit else 0.0)
    cv.arc(cx, cy, 64.0, 4.0, 0.0, 360.0, LINE_FAINT, a)
    cv.arc(cx, cy, 64.0, 4.0, 0.0, 360.0 * v, GREEN, a, glow=0.25 + 0.3 * done)
    cv.arc(cx, cy, 52.0, 1.0, 0.0, 360.0, LINE_FAINT, a)
    if done < 1.0:
        w = cv.text(cx - 6, cy + 2, f"{int(v * 100)}", 34, "sans", TEXT, a * (1.0 - done),
                    align="center", valign="cap")
        cv.text(cx - 6 + w / 2.0 + 4, cy + 8, "%", 16, "sans", TEXT_DIM, a * (1.0 - done),
                valign="cap")
    if done > 0:
        cv.text(cx, cy + 1, "READY", 15, "sans", GREEN, a * done, tracking=4.0, align="center",
                valign="cap", glow=0.3)
    cv.text(cx, box[3] - 20, "ENCODER CALIBRATED" if t > _resolve_time(3) else "CALIBRATING",
            11, "mono", TEXT_FAINT, a, tracking=1.5, align="center", valign="cap")


def _stats_panel(cv, t, a, dy):
    box = (COL_R, 724 + dy, ui.RX, 820 + dy)
    ui.panel(cv, box, a)
    temp = 41.0 + 6.2 * span(t, T.HEADER_MOVE_END, 8.0, out_cubic) + 0.15 * fbm(t * 2.0, 4)
    volt = 5.08 + 0.02 * fbm(t * 3.1, 5)
    mem = 0.42 + 0.78 * span(t, T.DIAG_START, T.BOOT_COMPLETE, in_out_sine)
    net = t >= _resolve_time(4)
    rtt = f"{int(38 + 3 * fbm(t * 2.3, 6))}" if net else "--"
    cells = [("SOC TEMP", f"{temp:4.1f}", "°C"), ("SUPPLY", f"{volt:4.2f}", "V"),
             ("MEMORY", f"{mem:3.1f}/4.0", "GB"), ("LINK RTT", rtt, "MS")]
    cw = (box[2] - box[0]) / 4.0
    for i, (label, value, unit) in enumerate(cells):
        x = box[0] + i * cw
        if i:
            cv.vline(x, box[1] + 16, box[3] - 16, LINE_FAINT, a)
        ui.value_block(cv, x + 22, box[1] + 28, label, value, unit, a,
                       GREEN if (i == 3 and net) else TEXT)


def _progress(cv, t):
    a = _appear(t, T.HEADER_MOVE_END + 0.05)
    v = boot_progress(t)
    done = progress(t, T.BOOT_COMPLETE, 0.35, out_cubic)
    y = 938.0
    if done < 1:
        cv.text(ui.MX, y - 30, "INITIALIZING AGENT RUNTIME", 14, "sans", TEXT_DIM,
                a * (1 - done), tracking=4.0, valign="cap")
    if done > 0:
        cv.text(ui.MX, y - 30, "ALL SYSTEMS NOMINAL", 14, "sans", GREEN, a * done, tracking=4.0,
                valign="cap", glow=0.2)
    cv.text(ui.RX, y - 30, f"{int(round(v * 100)):3d}%", 16, "mono", TEXT_SOFT, a,
            align="right", valign="cap")
    flash = done * (1.0 - progress(t, T.BOOT_COMPLETE + 0.1, 0.8))
    ui.segmented_bar(cv, ui.MX, ui.RX, y, v, a, height=6.0, segments=64, gap=4.0,
                     glow=0.15 + 0.45 * flash)


def _footer(cv, t):
    a = _appear(t, T.HEADER_MOVE_END + 0.25)
    cv.text(ui.MX, 1012, "LC-01   SN 7F3A-2609   RASPBERRY PI 4 MODEL B   4 GB", 12, "mono",
            TEXT_FAINT, a, tracking=1.5, valign="cap")
    cv.text(ui.RX, 1012, "BUILT FOR A MORE INTERESTING OFFLINE LIFE", 12, "mono", TEXT_FAINT,
            a, tracking=1.5, align="right", valign="cap")


def _telemetry(cv, t):
    a = _appear(t, T.HEADER_MOVE_END)
    ui.section_label(cv, COL_R, 206 + 8 * (1 - a), "02", "TELEMETRY", a, width=ui.RX - COL_R,
                     line_progress=_appear(t, T.HEADER_MOVE_END + 0.1, 0.8))
    for fn, t0 in ((_waveform_panel, 0.05), (_cpu_panel, 0.15), (_dial_panel, 0.25),
                   (_stats_panel, 0.35)):
        k = _appear(t, T.HEADER_MOVE_END + t0, 0.55)
        if k > 0:
            fn(cv, t, k, 14.0 * (1.0 - k))


def render(t):
    cv = gfx.Canvas(gfx.background())
    grid_a = span(t, T.HEADER_MOVE_START + 0.2, T.HEADER_MOVE_END + 0.5, in_out_sine)
    if grid_a > 0:
        cv.paste_mask(gfx.grid_mask(), 0, 0, LINE, grid_a * 0.85)
    _title_card(cv, t)
    if t >= T.HEADER_MOVE_START:
        _header(cv, t)
        _diagnostics(cv, t)
        _kernel_log(cv, t)
        _telemetry(cv, t)
        _progress(cv, t)
        _footer(cv, t)
    _logo(cv, t)
    return cv
