"""End card: the TARGET brackets glide to centre and frame the LC logo."""

import math

from .. import gfx, logo, ui
from .. import timeline as T
from ..config import GREEN, LINE, TEXT, TEXT_SOFT
from ..easing import (in_out_cubic, in_out_sine, lerp, lerp_rect, out_cubic, progress, span)
from . import vision

LOGO = (960.0, 452.0, 128.0)
FRAME = (960.0 - 250.0, 452.0 - 150.0, 960.0 + 250.0, 452.0 + 150.0)


def render(t, background=None):
    cv = gfx.Canvas(background if background is not None else gfx.background())

    # brackets: from the locked target box to a frame around the logo
    m = span(t, T.OUTRO_START, T.OUTRO_MORPH_END, in_out_cubic)
    box = lerp_rect(vision.target_box(T.OUTRO_START), FRAME, m)
    fade = 1.0 - span(t, T.OUTRO_TAGLINE_IN + 0.2, T.OUTRO_TAGLINE_IN + 0.9, in_out_sine)
    grow = 26.0 * span(t, T.OUTRO_TAGLINE_IN + 0.2, T.OUTRO_TAGLINE_IN + 0.9, in_out_sine)
    box = (box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow)
    if fade > 0:
        ui.corner_brackets(cv, box, lerp(max(18.0, (box[2] - box[0]) * 0.18), 34.0, m), GREEN,
                           fade, lerp(3.0, 2.0, m), glow=0.35 * fade)

    # the logo draws itself again, quicker than at the start
    reveal = span(t, T.OUTRO_LOGO_IN, T.OUTRO_LOGO_IN + 0.65, in_out_cubic)
    if reveal > 0:
        logo.draw(cv, *LOGO, alpha=progress(t, T.OUTRO_LOGO_IN, 0.15), reveal=reveal,
                  dot=progress(t, T.OUTRO_LOGO_IN + 0.62, 0.45), glow=0.14, dot_glow=0.9)
        # the indicator LED "breathes" while the end card holds
        idle = t - (T.OUTRO_LOGO_IN + 1.1)
        if idle > 0:
            pulse = (0.5 - 0.5 * math.cos(2.0 * math.pi * idle / 1.7)) * min(1.0, idle / 0.8)
            dx, dy = logo.dot_position(*LOGO)
            cv.circle(dx, dy, LOGO[2] * 0.16, fill=GREEN, fill_alpha=0.10 * pulse,
                      glow=0.9 * pulse)

    a = progress(t, T.OUTRO_TITLE_IN, 0.7, out_cubic)
    if a > 0:
        rise = 10.0 * (1.0 - progress(t, T.OUTRO_TITLE_IN, 0.9, out_cubic))
        track = lerp(26.0, 18.0, progress(t, T.OUTRO_TITLE_IN, 1.2, out_cubic))
        cv.text(960, 640 + rise, "LAZY CYBERDECK", 46, "sans", TEXT, a, tracking=track,
                align="center", glow=0.10)
        hl = progress(t, T.OUTRO_TITLE_IN + 0.2, 0.7, in_out_cubic)
        cv.hline(960 - 170 * hl, 960 + 170 * hl, 670, LINE, 0.9 * a)

    b = progress(t, T.OUTRO_TAGLINE_IN, 0.8, out_cubic)
    if b > 0:
        rise = 8.0 * (1.0 - b)
        body = "BUILD FROM THE COUCH"
        track = 7.0
        full = gfx.measure(body + ".", 26, "sans", track)
        x = 960.0 - full / 2.0
        w = cv.text(x, 724 + rise, body, 26, "sans", TEXT_SOFT, b, tracking=track)
        cv.text(x + w + track, 724 + rise, ".", 26, "sans_bold", GREEN, b, glow=0.6)
    return cv
