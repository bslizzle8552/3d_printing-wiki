"""CAD / robotics visualisation: a 4-DOF arm with live joint telemetry."""

import math
from functools import lru_cache

import numpy as np
from PIL import Image

from .. import gfx, mesh3d, ui
from .. import timeline as T
from ..config import (BG_PANEL, GREEN, GREEN_DIM, HEIGHT, LINE, LINE_DIM, LINE_FAINT, TEXT,
                      TEXT_DIM, TEXT_FAINT, TEXT_SOFT, WIDTH)
from ..easing import clamp01, in_out_cubic, out_cubic, progress, span
from ..mesh3d import box, cylinder, rot_y, rot_z, translate

FULL = (0.0, 0.0, float(WIDTH), float(HEIGHT))
L1, L2 = 190.0, 150.0
SHOULDER_Y = 100.0
TARGET = (0.0, 112.0, 0.0)
PITCH = 18.0
DIST = 1290.0
FOV = 30.0
REACH = 330.0


def joints(t):
    j1 = 30.0 + 25.0 * math.sin(0.55 * t)
    j2 = 26.0 + 9.0 * math.sin(0.80 * t + 0.6)
    j3 = 60.0 + 12.0 * math.sin(1.05 * t + 1.9)
    j4 = 48.0 + 12.0 * math.sin(1.30 * t + 0.3)
    grip = 14.0 + 8.0 * math.sin(2.1 * t)
    return j1, j2, j3, j4, grip


def camera_yaw(t):
    return -46.0 + 9.0 * t


@lru_cache(maxsize=1)
def _meshes():
    return {
        "plate": cylinder(78, 10, 40, "y", (0, 5, 0), "plate"),
        "turntable": cylinder(58, 16, 36, "y", (0, 18, 0), "turntable"),
        "yoke_l": box(40, 92, 8, (0, 72, 43), "yoke"),
        "yoke_r": box(40, 92, 8, (0, 72, -43), "yoke"),
        "shoulder": cylinder(26, 76, 28, "z", (0, 0, 0), "shoulder", accent=True),
        "upper": box(30, L1 - 48, 32, (0, 26 + (L1 - 48) / 2.0, 0), "upper"),
        "elbow": cylinder(22, 60, 24, "z", (0, 0, 0), "elbow", accent=True),
        "fore": box(24, L2 - 37, 26, (0, 22 + (L2 - 37) / 2.0, 0), "fore"),
        "wrist": cylinder(15, 44, 20, "z", (0, 0, 0), "wrist", accent=True),
        "palm": box(22, 16, 58, (0, 23, 0), "palm"),
        "finger": box(10, 40, 8, (0, 0, 0), "finger"),
    }


def _frames(t):
    j1, j2, j3, j4, g = joints(t)
    yaw = rot_y(j1)
    sh = yaw @ translate(0, SHOULDER_Y, 0) @ rot_z(-j2)
    el = sh @ translate(0, L1, 0) @ rot_z(-j3)
    wr = el @ translate(0, L2, 0) @ rot_z(-j4)
    return yaw, sh, el, wr, g


def parts(t):
    m = _meshes()
    yaw, sh, el, wr, g = _frames(t)
    return [
        (m["plate"], np.eye(4)), (m["turntable"], yaw), (m["yoke_l"], yaw), (m["yoke_r"], yaw),
        (m["shoulder"], sh), (m["upper"], sh), (m["elbow"], el), (m["fore"], el),
        (m["wrist"], wr), (m["palm"], wr),
        (m["finger"], wr @ translate(0, 51, g / 2 + 4)),
        (m["finger"], wr @ translate(0, 51, -(g / 2 + 4))),
    ]


def tip(t):
    wr = _frames(t)[3]
    return mesh3d.apply(wr, [(0.0, 71.0, 0.0)])[0]


def joint_points(t):
    yaw, sh, el, wr, g = _frames(t)
    return [mesh3d.apply(m, [(0.0, 0.0, 0.0)])[0] for m in (yaw, sh, el, wr)]


def camera(t, rect):
    x0, y0, x1, y1 = rect
    # small viewports (the Codex preview) frame the arm tighter
    k = clamp01(((y1 - y0) - 272.0) / (HEIGHT - 272.0))
    dist = DIST * (0.70 + 0.30 * k)
    return mesh3d.Camera.orbit(TARGET, camera_yaw(t), PITCH, dist, FOV,
                               (0.0, 0.0, x1 - x0, y1 - y0))


def _grid_segments(cam, extent=450.0, step=50.0, pieces=10):
    p0, p1, k = [], [], []
    ticks = np.arange(-extent, extent + 0.1, step)
    for c in ticks:
        for axis in (0, 1):
            s = np.linspace(-extent, extent, pieces + 1)
            for a, b in zip(s[:-1], s[1:]):
                if axis == 0:
                    pa, pb = (a, 0.0, c), (b, 0.0, c)
                else:
                    pa, pb = (c, 0.0, a), (c, 0.0, b)
                mid = math.hypot((pa[0] + pb[0]) / 2, (pa[2] + pb[2]) / 2)
                fade = clamp01(1.0 - mid / extent) ** 1.3
                if fade > 0.02:
                    p0.append(pa)
                    p1.append(pb)
                    k.append(fade * (1.6 if abs(c) < 1e-6 else 1.0))
    return cam.project(p0), cam.project(p1), np.array(k)


def draw_model(cv, rect, t, solid=1.0, reveal=1.0, trail=1.0, envelope=1.0, alpha=1.0):
    """Render the arm (grid, envelope, trail, meshes) inside `rect` on the canvas."""
    x0, y0, x1, y1 = (int(round(v)) for v in rect)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(cv.w, x1), min(cv.h, y1)
    if x1 - x0 < 8 or y1 - y0 < 8 or alpha <= 0:
        return None
    before = np.array(cv.img.crop((x0, y0, x1, y1)))
    buf = before.copy()
    cam = camera(t, (x0, y0, x1, y1))
    scale = (y1 - y0) / HEIGHT
    thick = 2 if scale > 0.72 else 1

    g0, g1, gk = _grid_segments(cam)
    base = np.array(LINE, np.float64) * 0.9
    mesh3d.draw_segments(buf, g0, g1, base[None, :] * gk[:, None] * reveal ** 0.5, 1)

    if envelope > 0:
        ang = np.linspace(0, 2 * np.pi, 121)
        ring = np.stack([np.cos(ang) * REACH, np.zeros_like(ang), np.sin(ang) * REACH], 1)
        rp = cam.project(ring)
        col = np.array(GREEN, np.float64) * 0.55 * envelope
        mesh3d.draw_segments(buf, rp[:-1:2], rp[1::2], [col] * len(rp[1::2]), 1)

    if trail > 0:
        ts = t - np.linspace(0.0, 1.6, 40)
        pts = cam.project(np.array([tip(tt) for tt in ts]))
        k = np.linspace(1.0, 0.0, len(pts) - 1) ** 1.5 * trail
        cols = np.array(GREEN, np.float64)[None, :] * k[:, None]
        mesh3d.draw_segments(buf, pts[:-1], pts[1:], cols, thick)

    p = parts(t)
    if solid < 1.0:
        wire = buf.copy()
        mesh3d.render_parts(wire, p, cam, solid=False, reveal=reveal, thickness=1)
    if solid > 0.0:
        mesh3d.render_parts(buf, p, cam, solid=True, reveal=reveal, thickness=thick)
        if solid < 1.0:
            buf = (wire.astype(np.float32) * (1 - solid) + buf.astype(np.float32) * solid)
            buf = buf.astype(np.uint8)
    else:
        buf = wire
    if alpha < 1.0:
        buf = (before.astype(np.float32) * (1 - alpha) + buf.astype(np.float32) * alpha)
        buf = buf.astype(np.uint8)
    cv.img.paste(Image.fromarray(buf), (x0, y0))
    return cam, (x0, y0)


# ------------------------------------------------------------------- overlay
def _view_cube(cv, t, cx, cy, a):
    cam = mesh3d.Camera.orbit((0, 0, 0), camera_yaw(t), PITCH, 6.0, 30.0, (-1, -1, 1, 1))
    pts = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
    pc = cam.to_cam(pts)
    sp = np.stack([pc[:, 0] / pc[:, 2], pc[:, 1] / pc[:, 2]], 1) * 150.0
    edges = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5),
             (2, 6), (3, 7)]
    for i, j in edges:
        top = pts[i][1] > 0 and pts[j][1] > 0
        cv.line(cx + sp[i, 0], cy - sp[i, 1], cx + sp[j, 0], cy - sp[j, 1],
                GREEN if top else TEXT_DIM, a * (1.0 if top else 0.8), 1.5)


def _axis_triad(cv, t, cx, cy, a):
    cam = mesh3d.Camera.orbit((0, 0, 0), camera_yaw(t), PITCH, 10.0, 30.0, (-1, -1, 1, 1))
    for vec, label, col in (((1, 0, 0), "X", TEXT_SOFT), ((0, 1, 0), "Y", GREEN),
                            ((0, 0, 1), "Z", TEXT_DIM)):
        d = np.asarray(vec, float) @ cam.rot.T
        ex, ey = cx + d[0] * 46.0, cy - d[1] * 46.0
        cv.line(cx, cy, ex, ey, col, a, 2.0)
        cv.text(cx + d[0] * 62.0, cy - d[1] * 62.0, label, 13, "mono", col, a, align="center",
                valign="cap")
    cv.circle(cx, cy, 3.0, fill=TEXT, fill_alpha=a)


def _joint_table(cv, t, a):
    j1, j2, j3, j4, g = joints(t)
    rows = [("J1  BASE", j1, "°", -90, 90), ("J2  SHOULDER", j2, "°", -90, 90),
            ("J3  ELBOW", j3, "°", -135, 135), ("J4  WRIST", j4, "°", -120, 120),
            ("GRIP", g, " MM", 0, 40)]
    x0, x1 = ui.MX, 520.0
    for i, (label, v, unit, lo, hi) in enumerate(rows):
        y = 356.0 + i * 58.0
        cv.text(x0, y, label, 13, "mono", TEXT_DIM, a, tracking=1.5, valign="cap")
        cv.text(x1, y, f"{v:+6.1f}{unit}" if unit == "°" else f"{v:5.1f}{unit}", 17, "mono",
                TEXT, a, align="right", valign="cap")
        yy = y + 20.0
        cv.hline(x0, x1, yy, LINE_FAINT, a)
        k = (v - lo) / (hi - lo)
        mx = x0 + (x1 - x0) * k
        cv.hline(x0 + (x1 - x0) * 0.5, mx, yy, GREEN_DIM, a, 2.0)
        cv.rect((mx - 1.5, yy - 5, mx + 1.5, yy + 5), GREEN, a)


def _tcp_marker(cv, t, cam, origin, a):
    """Tool-centre-point marker with a short tag pointing away from the arm."""
    if cam is None or a <= 0:
        return
    ox, oy = origin
    sx, sy = cam.project([tip(t)])[0] + (ox, oy)
    bx, by = cam.project([(0.0, 150.0, 0.0)])[0] + (ox, oy)
    dx, dy = sx - bx, sy - by
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    cv.circle(sx, sy, 8.0, stroke=GREEN, stroke_alpha=a, stroke_width=1.5)
    ex, ey = sx + ux * 44.0, sy + uy * 44.0
    cv.line(sx + ux * 9.0, sy + uy * 9.0, ex, ey, GREEN, a * 0.8, 1.2)
    cv.text(ex + (8.0 if ux >= 0 else -8.0), ey, "TCP", 12, "mono", GREEN, a, tracking=1.5,
            align="left" if ux >= 0 else "right", valign="cap")


def render(t, viewport=None):
    cv = gfx.Canvas(gfx.background())
    k = 1.0 if viewport is None else span(t, T.CAD_EXPAND_START, T.CAD_EXPAND_END, in_out_cubic)
    vp = FULL if viewport is None else viewport
    if k < 1.0:
        cv.rrect(vp, 10.0 * (1 - k), fill=BG_PANEL, fill_alpha=0.78 * (1.0 - k))
    ov = progress(t, T.CAD_EXPAND_END - 0.25, 0.6, out_cubic)   # overlay UI fade-in
    res = draw_model(cv, vp, t, solid=k, reveal=1.0, trail=ov, envelope=0.4 + 0.6 * ov)
    if ov <= 0:
        return cv

    ui.status_bar(cv, "CAD", alpha=ov, sub="COUCH_ARM.STEP")
    cv.text(ui.MX, 196, "ASSEMBLY", 13, "sans", TEXT_DIM, ov, tracking=4.0, valign="cap")
    cv.text(ui.MX, 238, "COUCH_ARM", 36, "sans", TEXT, ov, tracking=4.0, valign="cap")
    cv.text(ui.MX, 280, "12 PARTS   PETG   412 G", 13, "mono", TEXT_DIM, ov, tracking=1.5,
            valign="cap")
    _joint_table(cv, t, ov)

    _view_cube(cv, t, ui.RX - 60.0, 214.0, ov)
    cv.text(ui.RX - 60.0, 292, "PERSPECTIVE", 11, "mono", TEXT_FAINT, ov, tracking=1.5,
            align="center", valign="cap")
    p = tip(t)
    stats = [("REACH", "330 MM"), ("PAYLOAD", "0.4 KG"), ("DOF", "4 + GRIP"),
             ("TCP  MM", f"X{p[0]:+04.0f} Y{p[1]:+04.0f} Z{p[2]:+04.0f}"),
             ("SOLVER", "CONVERGED")]
    for i, (label, value) in enumerate(stats):
        y = 372.0 + i * 50.0
        cv.text(ui.RX, y, label, 12, "mono", TEXT_FAINT, ov, tracking=1.5, align="right",
                valign="cap")
        cv.text(ui.RX, y + 22, value, 16, "mono", GREEN if label == "SOLVER" else TEXT, ov,
                align="right", valign="cap")

    _axis_triad(cv, t, ui.MX + 60.0, 950.0, ov)
    sim = (t - T.CAD_EXPAND_START) % 6.0
    x0, x1, y = 700.0, 1220.0, 992.0
    cv.fill_polygon([(x0, y - 8), (x0, y + 8), (x0 + 13, y)], GREEN, ov)
    cv.text(x0 + 28, y, "SIM", 13, "sans", TEXT_DIM, ov, tracking=3.0, valign="cap")
    bx0 = x0 + 84.0
    cv.hline(bx0, x1 - 120.0, y, LINE_DIM, ov, 2.0)
    cv.hline(bx0, bx0 + (x1 - 120.0 - bx0) * (sim / 6.0), y, GREEN, ov, 2.0)
    cv.text(x1, y, f"00:{sim:05.2f}", 14, "mono", TEXT_SOFT, ov, align="right", valign="cap")
    cv.text(ui.RX, 992, "EDGES 596   FACES 236   60 FPS", 12, "mono", TEXT_FAINT, ov,
            tracking=1.0, align="right", valign="cap")
    if res is not None:
        _tcp_marker(cv, t, res[0], res[1], ov)
    return cv
