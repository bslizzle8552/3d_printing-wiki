"""Computer-vision camera: a procedural workbench feed with a TARGET lock-on."""

import math
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .. import fonts, gfx, ui
from .. import timeline as T
from ..config import BG, GREEN, HEIGHT, REC_RED, TEXT, TEXT_DIM, TEXT_SOFT, WHITE, WIDTH
from ..easing import fbm, in_out_sine, lerp, out_cubic, out_expo, progress, span

SCENE_W, SCENE_H = 2400, 1500
GEAR = (1300.0, 760.0)
GEAR_R = 150.0
CANDIDATES = [
    # (label, confidence, scene-space outline points)
    ("OBJ", 0.41, [(1780, 950), (2260, 950), (2260, 1330), (1780, 1330)]),   # PCB
    ("OBJ", 0.36, [(330, 1020), (880, 1020), (880, 1300), (330, 1300)]),     # screwdriver
    ("OBJ", 0.22, [(1566, 516), (1614, 516), (1614, 564), (1566, 564)]),     # screw
]


def _rot(pts, deg, c):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    p = np.asarray(pts, np.float64) - c
    return np.stack([p[:, 0] * ca - p[:, 1] * sa, p[:, 0] * sa + p[:, 1] * ca], 1) + c


def _fx(p):
    return np.round(np.asarray(p, np.float64) * 16).astype(np.int32)


def _poly(img, pts, col):
    cv2.fillPoly(img, [_fx(pts)], col, cv2.LINE_AA, 4)


def _circle(img, c, r, col, thick=-1):
    cv2.circle(img, tuple(int(v) for v in _fx(c)), int(round(r * 16)), col, thick,
               cv2.LINE_AA, 4)


def _gear_outline(cx, cy, r_out, r_root, teeth, rot=0.0):
    pts = []
    for i in range(teeth):
        a0 = rot + 2 * math.pi * i / teeth
        for frac, r in ((0.0, r_root), (0.16, r_root), (0.29, r_out), (0.61, r_out),
                        (0.74, r_root)):
            a = a0 + frac * 2 * math.pi / teeth
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return np.array(pts)


def _rrect_pts(cx, cy, w, h, r, deg, n=6):
    pts = []
    for (qx, qy, a0) in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0),
                         (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90.0 * k / n)
            pts.append((cx + qx + r * math.cos(a), cy + qy + r * math.sin(a)))
    return _rot(pts, deg, (cx, cy))


@lru_cache(maxsize=1)
def _scene():
    """The workbench as seen from above (built once per process)."""
    rng = np.random.default_rng(3)
    img = np.zeros((SCENE_H, SCENE_W, 3), np.uint8)
    img[:] = (38, 44, 42)
    for x in range(0, SCENE_W, 40):
        img[:, x] = (50, 58, 55) if x % 200 else (66, 76, 72)
        if x % 200 == 0:
            img[:, x + 1] = (58, 67, 63)
    for y in range(0, SCENE_H, 40):
        img[y, :] = (50, 58, 55) if y % 200 else (66, 76, 72)
        if y % 200 == 0:
            img[y + 1, :] = (58, 67, 63)
    cv2.line(img, (200, 1500), (1700, 0), (46, 54, 51), 2, cv2.LINE_AA)
    cv2.line(img, (900, 1500), (2400, 0), (46, 54, 51), 2, cv2.LINE_AA)
    pil = Image.fromarray(img)
    d = ImageDraw.Draw(pil)
    f = fonts.get("sans", 22)
    for i, x in enumerate(range(200, SCENE_W, 200)):
        d.text((x + 6, 150), str(i + 1), font=f, fill=(76, 88, 82))
    for i, y in enumerate(range(200, SCENE_H, 200)):
        d.text((150, y + 6), str(i + 1), font=f, fill=(76, 88, 82))
    img = np.array(pil)

    shadow = np.zeros((SCENE_H, SCENE_W), np.uint8)
    objs = []   # (draw function) executed after shadows

    # filament spool (top-left, partly outside the view)
    sc = np.array((400.0, 380.0))
    _circle(shadow, sc + (22, 30), 330, 255)
    def spool(im):
        _circle(im, sc, 330, (24, 26, 28))
        for r in range(300, 150, -5):
            c = 58 + (r % 15) * 1.6
            _circle(im, sc, r, (int(c * 0.72), int(c * 1.05), int(c * 0.95)), 3)
        _circle(im, sc, 118, (30, 33, 36))
        _circle(im, sc, 118, (70, 76, 80), 3)
        for k in range(3):
            a = math.radians(90 + k * 120)
            _circle(im, sc + (70 * math.cos(a), 70 * math.sin(a)), 24, (18, 20, 22))
        _circle(im, sc, 36, (14, 15, 16))
    objs.append(spool)

    # Raspberry Pi style board (bottom-right)
    pc, ang = np.array((2020.0, 1140.0)), 14.0
    board = _rrect_pts(*pc, 520, 340, 16, ang)
    _poly(shadow, board + (20, 28), 255)
    def pcb(im):
        _poly(im, board, (34, 70, 52))
        for (ox, oy, w, h, col) in ((-60, -10, 96, 96, (26, 28, 30)), (80, -40, 70, 44, (30, 32, 34)),
                                    (200, -100, 110, 64, (150, 154, 156)),
                                    (200, 0, 110, 64, (150, 154, 156)),
                                    (200, 100, 110, 70, (160, 164, 166)),
                                    (-150, 110, 60, 40, (26, 28, 30))):
            c = _rot([(pc[0] + ox, pc[1] + oy)], ang, pc)[0]   # follow the board's rotation
            _poly(im, _rrect_pts(c[0], c[1], w, h, 4, ang, 2), col)
        for k in range(20):
            for j in range(2):
                p = _rot([(pc[0] - 190 + k * 18, pc[1] - 150 + j * 18)], ang, pc)[0]
                _poly(im, _rrect_pts(p[0], p[1], 11, 11, 1, ang, 1), (20, 22, 22))
                _circle(im, p, 2.4, (176, 150, 92))
    objs.append(pcb)

    # screwdriver (bottom-left)
    sd_c, sd_a = np.array((600.0, 1160.0)), -18.0
    handle = _rrect_pts(sd_c[0] - 110, sd_c[1], 290, 64, 28, 0)
    shaft = _rrect_pts(sd_c[0] + 150, sd_c[1], 250, 14, 6, 0)
    handle, shaft = _rot(handle, sd_a, sd_c), _rot(shaft, sd_a, sd_c)
    _poly(shadow, handle + (18, 26), 255)
    _poly(shadow, shaft + (14, 20), 255)
    def driver(im):
        _poly(im, shaft, (168, 172, 174))
        _poly(im, handle, (30, 32, 35))
        ring = _rot(_rrect_pts(sd_c[0] + 22, sd_c[1], 18, 66, 4, 0), sd_a, sd_c)
        _poly(im, ring, (60, 150, 100))
        hl = _rot(_rrect_pts(sd_c[0] - 110, sd_c[1] - 16, 250, 8, 4, 0), sd_a, sd_c)
        _poly(im, hl, (58, 62, 66))
    objs.append(driver)

    # cable
    tt = np.linspace(0, 1, 80)[:, None]
    p0, p1, p2, p3 = map(np.array, ((0, 860), (420, 980), (640, 700), (1060, 1500)))
    cable = ((1 - tt) ** 3) * p0 + 3 * ((1 - tt) ** 2) * tt * p1 + 3 * (1 - tt) * tt ** 2 * p2 \
        + tt ** 3 * p3
    cv2.polylines(shadow, [_fx(cable + (16, 22))], False, 255, 22, cv2.LINE_AA, 4)
    def cable_draw(im):
        cv2.polylines(im, [_fx(cable)], False, (22, 23, 25), 20, cv2.LINE_AA, 4)
        cv2.polylines(im, [_fx(cable + (-3, -4))], False, (64, 68, 72), 3, cv2.LINE_AA, 4)
    objs.append(cable_draw)

    # the target: a freshly printed gear
    g = np.array(GEAR)
    outline = _gear_outline(g[0], g[1], GEAR_R, GEAR_R - 22, 16, 0.12)
    _poly(shadow, outline + (26, 34), 255)
    def gear(im):
        _poly(im, outline + (7, 10), (118, 122, 120))
        _poly(im, outline, (204, 208, 204))
        _circle(im, g, GEAR_R - 36, (190, 195, 191), 2)
        for k in range(5):
            a = math.radians(-90 + k * 72)
            hc = g + (84 * math.cos(a), 84 * math.sin(a))
            _circle(im, hc, 25, (96, 100, 98))
            _circle(im, hc + (4, 6), 22, (40, 46, 44))
        _circle(im, g, 40, (96, 100, 98))
        _circle(im, g + (4, 6), 36, (40, 46, 44))
        key = _rrect_pts(g[0], g[1] - 40, 16, 14, 2, 0, 1)
        _poly(im, key, (96, 100, 98))
    objs.append(gear)

    # a few screws around the gear
    screws = [(1590, 540), (1040, 1030), (1650, 960), (980, 470)]
    for s in screws:
        _circle(shadow, np.array(s) + (8, 11), 14, 255)
    def screw_draw(im):
        for s in screws:
            s = np.array(s, float)
            _circle(im, s, 14, (150, 154, 156))
            _circle(im, s, 14, (96, 100, 102), 2)
            cv2.line(im, tuple(_fx(s + (-8, 0))), tuple(_fx(s + (8, 0))), (70, 74, 76), 3,
                     cv2.LINE_AA, 4)
            cv2.line(im, tuple(_fx(s + (0, -8))), tuple(_fx(s + (0, 8))), (70, 74, 76), 3,
                     cv2.LINE_AA, 4)
    objs.append(screw_draw)

    sh = cv2.GaussianBlur(shadow, (0, 0), 14).astype(np.float32) / 255.0
    img = (img.astype(np.float32) * (1.0 - 0.55 * sh[..., None])).astype(np.uint8)
    for draw in objs:
        draw(img)

    # desk-lamp lighting from the upper left
    yy, xx = np.mgrid[0:SCENE_H, 0:SCENE_W].astype(np.float32)
    lamp = np.exp(-(((xx - 900) / 1300.0) ** 2 + ((yy - 380) / 1000.0) ** 2))
    light = 0.62 + 0.62 * lamp
    img = img.astype(np.float32) * light[..., None]
    img += rng.normal(0, 1.6, (SCENE_H, SCENE_W, 1)).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ camera
def _view(t):
    """Perspective transform scene -> screen for the drifting wrist camera."""
    lt = t - T.CAM_SWITCH_START
    push = 1.0 - 0.13 * span(t, T.SEARCH_END, T.OUTRO_START, in_out_sine)
    cx = 1250.0 + 70.0 * math.sin(0.42 * lt + 0.3) + 4.0 * fbm(t * 3.1, 11)
    cy = 760.0 + 34.0 * math.sin(0.57 * lt + 1.1) + 3.0 * fbm(t * 2.7, 12)
    roll = 1.4 * math.sin(0.38 * lt + 0.5)
    hw_far, hw_near, hh = 1160.0 * push, 930.0 * push, 610.0 * push
    quad = np.array([(-hw_far, -hh), (hw_far, -hh), (hw_near, hh), (-hw_near, hh)])
    quad = _rot(quad, roll, (0.0, 0.0)) + (cx, cy)
    screen = np.array([(0, 0), (WIDTH, 0), (WIDTH, HEIGHT), (0, HEIGHT)], np.float32)
    return cv2.getPerspectiveTransform(quad.astype(np.float32), screen)


def _to_screen(m, pts):
    p = np.asarray(pts, np.float32).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(p, m).reshape(-1, 2)


def _bbox(pts, pad=10.0):
    return (pts[:, 0].min() - pad, pts[:, 1].min() - pad,
            pts[:, 0].max() + pad, pts[:, 1].max() + pad)


def target_box(t):
    """Screen-space TARGET box at time t (also used by the end card)."""
    ang = np.linspace(0, 2 * np.pi, 36, endpoint=False)
    ring = np.stack([GEAR[0] + (GEAR_R + 6) * np.cos(ang),
                     GEAR[1] + (GEAR_R + 6) * np.sin(ang)], 1)
    tight = _bbox(_to_screen(_view(t), ring), 12.0)
    lock = span(t, T.SEARCH_END, T.LOCK_END, out_expo)
    cx, cy = (tight[0] + tight[2]) / 2.0, (tight[1] + tight[3]) / 2.0
    s = lerp(1.38, 1.0, lock)
    return (cx + (tight[0] - cx) * s, cy + (tight[1] - cy) * s,
            cx + (tight[2] - cx) * s, cy + (tight[3] - cy) * s)


@lru_cache(maxsize=1)
def _lens():
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
    r = np.sqrt(((xx - WIDTH / 2) / (WIDTH / 2)) ** 2 * 0.8 + ((yy - HEIGHT / 2) / (HEIGHT / 2)) ** 2)
    return (1.0 - 0.42 * np.clip(r - 0.35, 0, 1.2) ** 1.6).astype(np.float32)


def _feed(t, frame_seed):
    m = _view(t)
    warped = cv2.warpPerspective(_scene(), m, (WIDTH, HEIGHT), flags=cv2.INTER_LINEAR,
                                 borderMode=cv2.BORDER_REFLECT)
    f = warped.astype(np.float32)
    gray = f @ np.array([0.299, 0.587, 0.114], np.float32)
    f = f * 0.5 + gray[..., None] * 0.5
    f *= np.array([0.95, 1.03, 1.0], np.float32) * (1.0 + 0.035 * fbm(t * 2.3, 21))
    band_y = (t * 420.0) % (HEIGHT + 400) - 200
    rows = np.arange(HEIGHT, dtype=np.float32)
    band = np.exp(-((rows - band_y) / 70.0) ** 2) * 5.0
    f += band[:, None, None]
    rng = np.random.default_rng(frame_seed)
    noise = rng.standard_normal((HEIGHT // 2, WIDTH // 2)).astype(np.float32)
    noise = cv2.resize(noise, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR) * 2.4
    f += noise[..., None]
    f *= _lens()[..., None]
    return Image.fromarray(np.clip(f, 0, 255).astype(np.uint8))


# --------------------------------------------------------------------- HUD
def _dashed_rect(cv, box, color, alpha, dash=10.0, gap=8.0, width=1.5):
    x0, y0, x1, y1 = box
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        length = math.hypot(bx - ax, by - ay)
        n = int(length // (dash + gap)) + 1
        for i in range(n):
            s0 = i * (dash + gap)
            s1 = min(length, s0 + dash)
            if s1 <= s0:
                continue
            ux, uy = (bx - ax) / length, (by - ay) / length
            cv.line(ax + ux * s0, ay + uy * s0, ax + ux * s1, ay + uy * s1, color, alpha, width)


def _label_tab(cv, x, y, text, conf, alpha, widen=1.0):
    tw = gfx.measure(text, 15, "sans_bold", 3.0)
    w = (tw + 24.0) * widen
    cv.rect((x, y - 30, x + w, y - 2), GREEN, alpha, glow=0.25)
    if widen > 0.95:
        cv.text(x + 12, y - 16, text, 15, "sans_bold", BG, alpha, tracking=3.0, valign="cap")
        cv.text(x + w + 12, y - 16, f"{conf:.2f}", 15, "mono", GREEN, alpha, valign="cap")


def _hud(cv, t, a, lock_a):
    ui.corner_brackets(cv, (56, 56, WIDTH - 56, HEIGHT - 56), 44.0, TEXT, a * 0.75, 2.0)
    cx, cy = WIDTH / 2.0, HEIGHT / 2.0
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        cv.line(cx + dx * 10, cy + dy * 10, cx + dx * 26, cy + dy * 26, TEXT, a * 0.7, 1.5)
    cv.text(96, 104, "CAM 01", 16, "sans", TEXT, a, tracking=4.0, valign="cap")
    cv.text(96 + gfx.measure("CAM 01", 16, "sans", 4.0) + 18, 104, "WRIST MOUNT", 12, "mono",
            TEXT_DIM, a, tracking=2.0, valign="cap")
    cv.text(96, 130, "1920x1080   30 FPS   EXP 1/120   ISO 800", 12, "mono", TEXT_DIM, a,
            tracking=1.0, valign="cap")
    on = 1.0 if math.fmod(t, 1.0) < 0.6 else 0.25
    frames = int(round((t - T.CAM_SWITCH_START) * 30)) + 412
    tc = f"00:00:{(frames // 30) % 60:02d}:{frames % 30:02d}"
    tw = cv.text(WIDTH - 96, 104, tc, 16, "mono", TEXT, a, align="right", valign="cap")
    rw = cv.text(WIDTH - 96 - tw - 22, 104, "REC", 13, "sans", TEXT_SOFT, a, tracking=3.0,
                 align="right", valign="cap")
    cv.circle(WIDTH - 96 - tw - 22 - rw - 14, 104, 5.5, fill=REC_RED, fill_alpha=a * on)
    cv.text(WIDTH - 96, 130, "AUTO EXPOSURE   AF LOCK", 12, "mono", TEXT_DIM, a, tracking=1.0,
            align="right", valign="cap")
    cv.text(96, HEIGHT - 100, "MODEL  LC-DETECT-S   INT8   11.8 MS", 12, "mono", TEXT_DIM, a,
            tracking=1.0, valign="cap")
    status = "TARGET LOCKED" if lock_a > 0.5 else "SEARCHING"
    col = GREEN if lock_a > 0.5 else TEXT_SOFT
    sw = gfx.measure(status, 13, "sans", 4.0)
    cv.rrect((cx - sw / 2 - 30, 88, cx + sw / 2 + 30, 120), 16, stroke=col,
             stroke_alpha=a * 0.8, stroke_width=1.2)
    cv.text(cx, 104, status, 13, "sans", col, a, tracking=4.0, align="center", valign="cap",
            glow=0.3 if lock_a > 0.5 else 0.0)
    if lock_a <= 0.5:
        k = (t * 1.6) % 1.0
        cv.arc(cx, cy, 44.0, 1.5, k * 360.0, 70.0, TEXT_SOFT, a * 0.6)
        cv.arc(cx, cy, 44.0, 1.5, k * 360.0 + 180.0, 70.0, TEXT_SOFT, a * 0.6)


def render(t, target_alpha=1.0, brackets=True):
    feed = _feed(t, (int(round(t * 30)) // 2) * 13 + 5)   # sensor noise at 15 Hz
    cv = gfx.Canvas(feed)
    a = progress(t, T.CAM_SWITCH_START + 0.15, 0.45, out_cubic)
    lock = span(t, T.SEARCH_END, T.LOCK_END, out_cubic)
    _hud(cv, t, a, lock)
    m = _view(t)

    # candidate detections while searching
    for i, (label, conf, outline) in enumerate(CANDIDATES):
        t_on = T.CAM_SWITCH_END + 0.05 + i * 0.16
        ca = progress(t, t_on, 0.2) * (1.0 - span(t, T.SEARCH_END - 0.1, T.SEARCH_END + 0.25))
        if ca <= 0:
            continue
        flick = 0.65 + 0.35 * math.sin(t * 40.0 + i * 2.0)
        box = _bbox(_to_screen(m, outline), 0.0)
        box = (max(70.0, box[0]), max(150.0, box[1]), min(WIDTH - 70.0, box[2]),
               min(HEIGHT - 150.0, box[3]))
        ui.corner_brackets(cv, box, 16.0, TEXT_SOFT, ca * a * flick, 1.5)
        cv.text(box[0] + 4, box[1] - 12, f"{label} {conf:.2f}", 12, "mono", TEXT_SOFT,
                ca * a * flick, valign="cap")

    if target_alpha <= 0:
        return cv
    ta = target_alpha
    box = target_box(t)
    if t < T.SEARCH_END:
        sa = a * progress(t, T.CAM_SWITCH_END, 0.2)
        jit = 3.0 * fbm(t * 9.0, 31)
        box = (box[0] + jit, box[1] - jit, box[2] - jit, box[3] + jit)
        _dashed_rect(cv, box, WHITE, sa * 0.8)
        cv.text(box[0], box[1] - 14, "ANALYZING", 12, "mono", TEXT_SOFT, sa, tracking=2.0,
                valign="cap")
        return cv

    flash = 1.0 - progress(t, T.SEARCH_END, 0.6, out_cubic)
    col = GREEN
    cv.rrect(box, 2.0, stroke=col, stroke_alpha=(0.35 + 0.4 * flash) * ta, stroke_width=1.0)
    if brackets:
        ui.corner_brackets(cv, box, max(18.0, (box[2] - box[0]) * 0.18), col, 1.0, 3.0,
                           glow=0.35 + 0.6 * flash)
    conf = lerp(0.62, 0.97, progress(t, T.SEARCH_END, 0.5, out_cubic))
    _label_tab(cv, box[0], box[1] - 6, "TARGET", conf, ta,
               widen=progress(t, T.SEARCH_END + 0.05, 0.3, out_cubic))
    bx, by = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
    cv.circle(bx, by, 4.0, fill=GREEN, fill_alpha=ta, glow=0.5)
    track = progress(t, T.LOCK_END - 0.1, 0.4, out_cubic) * ta
    if track > 0:
        cx, cy = WIDTH / 2.0, HEIGHT / 2.0
        d = math.hypot(bx - cx, by - cy)
        if d > 40:
            ux, uy = (bx - cx) / d, (by - cy) / d
            n = int((d - 50) // 14)
            for i in range(n):
                s = 30 + i * 14
                cv.line(cx + ux * s, cy + uy * s, cx + ux * (s + 7), cy + uy * (s + 7), GREEN,
                        track * 0.6, 1.2)
        dist = 0.42 + 0.02 * math.sin(t * 1.3)
        cv.text(box[0], box[3] + 22, f"ID 07   DIST {dist:.2f} M   {(box[2] - box[0]):.0f}x"
                f"{(box[3] - box[1]):.0f} PX", 12, "mono", GREEN, track, tracking=1.0,
                valign="cap")
        nx, ny = (bx - WIDTH / 2) / (WIDTH / 2), (by - HEIGHT / 2) / (HEIGHT / 2)
        cv.text(WIDTH - 96, HEIGHT - 100, f"TARGET  X {nx:+.3f}  Y {ny:+.3f}   TRACK 07",
                12, "mono", GREEN, track, tracking=1.0, align="right", valign="cap")
    return cv
