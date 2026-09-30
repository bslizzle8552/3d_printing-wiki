"""Codex workspace: TASK: BUILD SOMETHING, then streamed code generation."""

import math
import re
from functools import lru_cache

import numpy as np

from .. import gfx, ui
from .. import timeline as T
from ..config import (BG_HOVER, GREEN, GREEN_DIM, GREEN_SOFT, LINE, LINE_DIM, LINE_FAINT, TEXT,
                      TEXT_DIM, TEXT_FAINT, TEXT_SOFT, WHITE)
from ..easing import (clamp01, fbm, in_out_cubic, in_out_sine, lerp, out_cubic, progress,
                      span)
from . import cad

CODE = '''from cyberdeck import agent, cad, vision

@agent.task("build something")
def build(ctx):
    # parametric 4-DOF desk arm, printable in PETG
    arm = cad.Assembly("couch_arm")
    base = arm.add(cad.turntable(r=58, h=16))
    upper = arm.add(cad.link(length=190, width=30))
    fore = arm.add(cad.link(length=150, width=24))
    grip = arm.add(cad.gripper(span=40))
    arm.chain(base, upper, fore, grip, joints="rrrr")
    arm.solve(reach=330, payload_kg=0.4)

    cam = vision.Camera(fov=68, fps=30)
    cam.track("target", min_conf=0.90)
    return arm.export("couch_arm.step")'''

EDITOR = (96.0, 240.0, 1176.0, 968.0)
PLAN = (1204.0, 240.0, 1824.0, 452.0)
PREVIEW = (1204.0, 472.0, 1824.0, 800.0)
PREVIEW_INNER = (1218.0, 514.0, 1810.0, 786.0)
GEN = (1204.0, 820.0, 1824.0, 968.0)
CODE_SIZE = 23
LINE_H = 36.0
CODE_X = EDITOR[0] + 88.0
CODE_Y0 = 338.0

KEYWORDS = {"from", "import", "def", "return", "as", "for", "in", "if", "else", "with",
            "class", "True", "False", "None"}
_TOKEN = re.compile(r'(?P<com>#.*)|(?P<str>"[^"]*")|(?P<num>\b\d+(?:\.\d+)?\b)'
                    r'|(?P<dec>@[\w.]+)|(?P<word>[A-Za-z_]\w*)|(?P<sp>\s+)|(?P<op>.)')
C_NUM = (172, 222, 194)
C_CALL = (214, 219, 221)

PLAN_STEPS = [
    ("PARSE TASK + CONTEXT", "0.2 S"),
    ("SELECT PARTS FROM LIBRARY", "0.3 S"),
    ("GENERATE ASSEMBLY CODE", "2.9 S"),
    ("SOLVE + EXPORT STEP", "0.2 S"),
]


def _plan_done_times():
    return [T.PROMPT_DOCK_END + 0.10, T.PROMPT_DOCK_END + 0.35, T.CODE_END, T.BUILD_DONE]


@lru_cache(maxsize=1)
def _lines():
    """Tokenised lines: list of (line_text, [(col, text, color, role), ...])."""
    out = []
    for line in CODE.split("\n"):
        toks = [(m.start(), m.lastgroup, m.group()) for m in _TOKEN.finditer(line)]
        spans = []
        for k, (col, kind, text) in enumerate(toks):
            role, color = "mono", TEXT_SOFT
            if kind == "com":
                color = TEXT_FAINT
            elif kind == "str":
                color = GREEN
            elif kind == "num":
                color = C_NUM
            elif kind == "dec":
                color = GREEN_SOFT
            elif kind == "word":
                if text in KEYWORDS:
                    color, role = WHITE, "mono_bold"
                elif k + 1 < len(toks) and toks[k + 1][2] == "(":
                    color = C_CALL
            elif kind == "op":
                color = TEXT_DIM
            elif kind == "sp":
                continue
            spans.append((col, text, color, role))
        out.append((line, spans))
    return out


@lru_cache(maxsize=1)
def _chunk_bounds():
    rng = np.random.default_rng(42)
    total, pos, bounds = len(CODE), 0, []
    while pos < total:
        pos = min(total, pos + int(rng.integers(2, 8)))
        bounds.append(pos)
    return bounds


def code_progress(t):
    u = span(t, T.CODE_START, T.CODE_END)
    # small speed wobble so tokens arrive in bursts; zero at both ends
    return clamp01(u + 0.018 * math.sin(12.0 * math.pi * u))


def _revealed(t):
    bounds = _chunk_bounds()
    n = int(code_progress(t) * len(bounds))
    return bounds[n - 1] if n > 0 else 0


# --------------------------------------------------------------- the prompt
def _dock(t):
    return span(t, T.PROMPT_DOCK_START, T.PROMPT_DOCK_END, in_out_cubic)


def _prompt(cv, t, a):
    m = _dock(t)
    size = int(round(lerp(56, 30, m)))
    label = T.TASK_LABEL + " "
    full_w_big = gfx.measure(label + T.TASK_TEXT, 56, "mono")
    x = lerp(960.0 - full_w_big / 2.0, ui.MX, m)
    y = lerp(548.0, 176.0, m)
    typed = ui.typed(T.TASK_TEXT, t, T.TYPE_START, T.TYPE_CPS)
    lw = cv.text(x, y, label, size, "mono", GREEN, a, valign="cap", glow=0.15)
    tw = cv.text(x + lw, y, typed, size, "mono", WHITE, a, valign="cap")
    cap = gfx.metrics(size, "mono")[2]
    char_w = gfx.measure("0", size, "mono")
    enter = T.PROMPT_DOCK_START - 0.12
    if t < enter:
        on = 1.0 if t < T.TYPE_END else ui.blink(t - T.TYPE_END, 2.2)
        cx = x + lw + tw + 4.0
        cv.rect((cx, y - cap / 2 - 4, cx + char_w * 0.62, y + cap / 2 + 4), GREEN, a * on,
                glow=0.35)

    extra = a * (1.0 - span(t, T.PROMPT_DOCK_START, T.PROMPT_DOCK_START + 0.25))
    if extra > 0:
        cv.text(960, 452, "NEW TASK", 14, "sans", TEXT_DIM, extra, tracking=5.0,
                align="center", valign="cap")
        flash = progress(t, enter, 0.35)
        flash = math.sin(math.pi * flash) if 0 < flash < 1 else 0.0
        line_col = GREEN if flash > 0 else LINE
        cv.hline(960 - 440, 960 + 440, 612, line_col, extra * (0.8 + 0.2 * flash),
                 1.0 + flash, glow=0.6 * flash)
        cv.text(960 - 440, 640, "AGENT  CODEX", 12, "mono", TEXT_FAINT, extra, tracking=2.0,
                valign="cap")
        cv.text(960 + 440, 640, "ENTER TO RUN", 12, "mono",
                GREEN if flash > 0 else TEXT_FAINT, extra, tracking=2.0, align="right",
                valign="cap")

    # status chip on the docked row
    chip_a = a * progress(t, T.PROMPT_DOCK_END - 0.1, 0.4, out_cubic)
    if chip_a > 0:
        done = progress(t, T.BUILD_DONE, 0.3, out_cubic)
        label = "COMPLETE" if done > 0.5 else "RUNNING"
        w = gfx.measure(label, 13, "mono", 2.0) + 44.0
        box = (ui.RX - w, 176 - 17, ui.RX, 176 + 17)
        col = GREEN if done > 0.5 else TEXT_SOFT
        cv.rrect(box, 17, stroke=GREEN_DIM if done <= 0.5 else GREEN, stroke_alpha=chip_a,
                 stroke_width=1.2)
        if done > 0.5:
            cv.circle(box[0] + 17, 176, 4.0, fill=GREEN, fill_alpha=chip_a, glow=0.5)
        else:
            ui.spinner(cv, box[0] + 17, 176, 5.5, t, GREEN, chip_a, 1.6)
        cv.text(box[0] + 30, 176, label, 13, "mono", col, chip_a, tracking=2.0, valign="cap")
        cv.hline(ui.MX, ui.RX, 214, LINE_FAINT, chip_a)


# ---------------------------------------------------------------- the editor
def _col_x(line, col):
    """x of a column; measuring the prefix also works if only a proportional font exists."""
    return CODE_X + gfx.measure(line[:col], CODE_SIZE, "mono")


def _editor(cv, t, a, dy):
    x0, y0, x1, y1 = EDITOR
    box = (x0, y0 + dy, x1, y1 + dy)
    ui.panel(cv, box, a)
    tabs = [("couch_arm.py", True), ("vision.py", False), ("config.yaml", False)]
    tx = x0 + 24.0
    for name, active in tabs:
        w = cv.text(tx, y0 + 28 + dy, name, 14, "mono", TEXT if active else TEXT_FAINT, a,
                    valign="cap")
        if active:
            cv.hline(tx - 4, tx + w + 4, y0 + 50 + dy, GREEN, a, 2.0)
        tx += w + 40.0
    cv.hline(x0 + 1, x1 - 1, y0 + 51 + dy, LINE_FAINT, a)

    n = _revealed(t)
    char_w = gfx.measure("0", CODE_SIZE, "mono")
    cap = gfx.metrics(CODE_SIZE, "mono")[2]
    offset = 0
    cursor = None
    generating = T.CODE_START <= t < T.CODE_END
    for li, (line, spans) in enumerate(_lines()):
        visible = min(len(line), max(0, n - offset))
        started = n > offset or (li == 0 and t >= T.CODE_START)
        y = CODE_Y0 + li * LINE_H + dy
        if started:
            if cursor is None or visible > 0 or line == "":
                cursor = (li, visible, y)
        offset += len(line) + 1
        if not started:
            continue
        cv.text(CODE_X - 26.0, y, f"{li + 1}", 15, "mono", TEXT_FAINT, a, align="right")
        for col, text, color, role in spans:
            if col >= visible:
                break
            cv.text(_col_x(line, col), y, text[: visible - col], CODE_SIZE, role, color, a)
    if cursor is not None and t >= T.CODE_START:
        li, col, y = cursor
        cv.rect((x0 + 1, y - cap - 11, x1 - 1, y + 13), BG_HOVER, a * 0.55)
        # redraw the active line on top of the highlight
        line, spans = _lines()[li]
        cv.text(CODE_X - 26.0, y, f"{li + 1}", 15, "mono", TEXT_SOFT, a, align="right")
        for c0, text, color, role in spans:
            if c0 >= col:
                break
            cv.text(_col_x(line, c0), y, text[: col - c0], CODE_SIZE, role, color, a)
        on = 1.0 if generating else ui.blink(t - T.CODE_END, 2.0)
        cx = _col_x(line, col) + 2.0
        cv.rect((cx, y - cap - 3, cx + char_w * 0.6, y + 5), GREEN, a * on, glow=0.3)
        cv.text(x1 - 24, y1 - 24 + dy, f"LN {li + 1}, COL {col + 1}", 12, "mono", TEXT_DIM, a,
                tracking=1.0, align="right", valign="cap")
    cv.text(x0 + 24, y1 - 24 + dy, "PYTHON 3.11   UTF-8   LF", 12, "mono", TEXT_FAINT, a,
            tracking=1.0, valign="cap")


# ---------------------------------------------------------- right-hand column
def _check(cv, cx, cy, a):
    cv.line(cx - 6, cy, cx - 2, cy + 4.5, GREEN, a, 2.2)
    cv.line(cx - 2.6, cy + 4.6, cx + 6.5, cy - 5, GREEN, a, 2.2)


def _plan(cv, t, a, dy):
    x0, y0, x1, y1 = PLAN
    ui.panel(cv, (x0, y0 + dy, x1, y1 + dy), a, "AGENT PLAN", "4 STEPS")
    done_times = _plan_done_times()
    for i, (label, dur) in enumerate(PLAN_STEPS):
        y = y0 + 80 + i * 38 + dy
        done = progress(t, done_times[i], 0.2, out_cubic)
        active = (i == 0 or t >= done_times[i - 1]) and done <= 0
        cx = x0 + 34.0
        if done > 0:
            _check(cv, cx, y, a * done)
        elif active:
            ui.spinner(cv, cx, y, 7.0, t, GREEN, a, 1.8)
        else:
            cv.circle(cx, y, 6.5, stroke=LINE_DIM, stroke_alpha=a, stroke_width=1.4)
        col = TEXT if (active or done > 0) else TEXT_FAINT
        cv.text(x0 + 60, y, label, 14, "sans", col, a, tracking=2.0, valign="cap")
        if done > 0:
            cv.text(x1 - 22, y, dur, 12, "mono", TEXT_FAINT, a * done, align="right",
                    valign="cap")


def _preview(cv, t, a, dy):
    x0, y0, x1, y1 = PREVIEW
    done = progress(t, T.BUILD_DONE, 0.3, out_cubic)
    meta = "COUCH_ARM   READY" if done > 0.5 else "COUCH_ARM   WIRE"
    ui.panel(cv, (x0, y0 + dy, x1, y1 + dy), a, "PREVIEW", meta)
    if done > 0:
        cv.rrect((x0, y0 + dy, x1, y1 + dy), 10, stroke=GREEN_SOFT, stroke_alpha=a * done,
                 stroke_width=1.2)
    reveal = code_progress(t)
    if reveal > 0:
        ix0, iy0, ix1, iy1 = PREVIEW_INNER
        cad.draw_model(cv, (ix0, iy0 + dy, ix1, iy1 + dy), t, solid=0.0, reveal=reveal,
                       trail=0.0, envelope=0.4 * done, alpha=a)


def _generation(cv, t, a, dy):
    x0, y0, x1, y1 = GEN
    ui.panel(cv, (x0, y0 + dy, x1, y1 + dy), a)
    u = code_progress(t)
    live = T.CODE_START <= t < T.CODE_END
    tokens = int(1284 * u)
    rate = int(212 + 26 * fbm(t * 2.2, 9)) if live else 0
    elapsed = max(0.0, min(t, T.CODE_END) - T.CODE_START)
    cells = [("TOKENS", f"{tokens:,}", ""), ("RATE", f"{rate}" if live else "--", "TOK/S"),
             ("ELAPSED", f"{elapsed:3.1f}", "S")]
    cw = (x1 - x0) / 3.0
    for i, (label, value, unit) in enumerate(cells):
        ui.value_block(cv, x0 + 22 + i * cw, y0 + 28 + dy, label, value, unit, a)
    ui.segmented_bar(cv, x0 + 22, x1 - 22, y1 - 30 + dy, u, a, height=5.0, segments=40,
                     gap=3.0, glow=0.2)


def render(t):
    cv = gfx.Canvas(gfx.background())
    a = span(t, T.CODEX_ZOOM_END - 0.35, T.CODEX_ZOOM_END + 0.15, in_out_sine)
    if a <= 0:
        return cv
    ui.status_bar(cv, "CODEX", alpha=a, sub="SESSION 01")
    _prompt(cv, t, a)
    for fn, delay in ((_editor, 0.10), (_plan, 0.18), (_preview, 0.26), (_generation, 0.34)):
        k = progress(t, T.PROMPT_DOCK_START + 0.25 + delay, 0.5, out_cubic)
        if k > 0:
            fn(cv, t, a * k, 18.0 * (1.0 - k))
    return cv
