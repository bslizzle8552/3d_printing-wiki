"""A tiny 3D engine for technical renders: meshes, a perspective camera and
a CAD-style renderer (flat-shaded faces + crease/silhouette edges, or an
x-ray wireframe) drawn with OpenCV's anti-aliased rasteriser.
"""

import math

import cv2
import numpy as np

SHIFT = 4
ONE = 1 << SHIFT


# --------------------------------------------------------------- transforms
def translate(x, y, z):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def rot_x(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1.0]])


def rot_y(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.0]])


def rot_z(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])


def apply(m, pts):
    pts = np.asarray(pts, dtype=np.float64)
    return pts @ m[:3, :3].T + m[:3, 3]


# ------------------------------------------------------------------- meshes
class Mesh:
    """Polygon mesh with outward-wound faces and precomputed crease edges."""

    def __init__(self, verts, faces, name="", accent=False):
        self.verts = np.asarray(verts, dtype=np.float64)
        self.faces = [tuple(f) for f in faces]
        self.name = name
        self.accent = accent
        edge_faces = {}
        for fi, f in enumerate(self.faces):
            for k in range(len(f)):
                a, b = f[k], f[(k + 1) % len(f)]
                edge_faces.setdefault((min(a, b), max(a, b)), []).append(fi)
        self.edges = np.array(list(edge_faces.keys()), dtype=np.int64)
        self.edge_faces = list(edge_faces.values())
        normals = self._normals(self.verts)
        crease = []
        for fl in self.edge_faces:
            crease.append(len(fl) < 2 or float(np.dot(normals[fl[0]], normals[fl[1]])) < 0.87)
        self.crease = np.array(crease, dtype=bool)
        self.face_edges = [[] for _ in self.faces]
        for ei, fl in enumerate(self.edge_faces):
            for fi in fl:
                self.face_edges[fi].append(ei)

    def _normals(self, verts):
        out = []
        for f in self.faces:
            p = verts[list(f)]
            n = np.cross(p[1] - p[0], p[2] - p[0])
            ln = np.linalg.norm(n)
            out.append(n / ln if ln > 1e-12 else n)
        return np.array(out)


def box(sx, sy, sz, center=(0.0, 0.0, 0.0), name="", accent=False):
    cx, cy, cz = center
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    v = [(cx + x * hx, cy + y * hy, cz + z * hz)
         for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    # vertex index = 4*(x>0) + 2*(y>0) + (z>0)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return Mesh(v, faces, name, accent)


def cylinder(r, length, n=32, axis="y", center=(0.0, 0.0, 0.0), name="", accent=False):
    """Closed cylinder along an axis, centred on `center`."""
    ang = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    ring = np.stack([np.cos(ang) * r, np.sin(ang) * r], 1)
    h = length / 2.0
    verts = []
    for s in (-h, h):
        for a, b in ring:
            if axis == "y":
                verts.append((a, s, b))
            elif axis == "z":
                verts.append((a, b, s))
            else:
                verts.append((s, a, b))
    verts = np.array(verts) + np.asarray(center)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    faces.append(tuple(range(n - 1, -1, -1)))
    faces.append(tuple(range(n, 2 * n)))
    mesh = Mesh(verts, faces, name, accent)
    # make every face wind outward (winding depends on the axis handedness)
    c = np.asarray(center, dtype=np.float64)
    normals = mesh._normals(mesh.verts)
    fixed = []
    for f, nrm in zip(mesh.faces, normals):
        mid = mesh.verts[list(f)].mean(0)
        fixed.append(f if np.dot(nrm, mid - c) >= 0 else tuple(reversed(f)))
    return Mesh(verts, fixed, name, accent)


# ------------------------------------------------------------------- camera
class Camera:
    def __init__(self, eye, target, fov_deg, viewport):
        self.eye = np.asarray(eye, dtype=np.float64)
        fwd = np.asarray(target, dtype=np.float64) - self.eye
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, (0.0, 1.0, 0.0))
        right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        self.rot = np.stack([right, up, fwd])
        x0, y0, x1, y1 = viewport
        self.cx, self.cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        self.f = ((y1 - y0) / 2.0) / math.tan(math.radians(fov_deg) / 2.0)

    @classmethod
    def orbit(cls, target, yaw, pitch, dist, fov_deg, viewport):
        y, p = math.radians(yaw), math.radians(pitch)
        eye = (target[0] + dist * math.cos(p) * math.sin(y),
               target[1] + dist * math.sin(p),
               target[2] + dist * math.cos(p) * math.cos(y))
        return cls(eye, target, fov_deg, viewport)

    def to_cam(self, pts):
        return (np.asarray(pts, dtype=np.float64) - self.eye) @ self.rot.T

    def project_cam(self, pc):
        z = np.maximum(pc[:, 2], 1e-3)
        return np.stack([self.cx + self.f * pc[:, 0] / z, self.cy - self.f * pc[:, 1] / z], 1)

    def project(self, pts):
        return self.project_cam(self.to_cam(pts))


def _fixed(p, ox, oy):
    return np.round((np.asarray(p) - (ox, oy)) * ONE).astype(np.int32)


def draw_segments(buf, p0, p1, colors, thickness=1, ox=0.0, oy=0.0):
    """Anti-aliased line segments (p0/p1: Nx2 screen points; colors: Nx3)."""
    a, b = _fixed(p0, ox, oy), _fixed(p1, ox, oy)
    for (x0, y0), (x1, y1), c in zip(a, b, colors):
        cv2.line(buf, (int(x0), int(y0)), (int(x1), int(y1)), tuple(int(v) for v in c),
                 thickness, cv2.LINE_AA, SHIFT)


def render_parts(buf, parts, cam, ox=0.0, oy=0.0, solid=True, reveal=1.0,
                 edge_color=(236, 240, 241), accent_color=(94, 226, 142),
                 face_dark=(19, 22, 25), face_light=(60, 66, 72), light=(-0.45, 0.8, 0.55),
                 thickness=1, fade=(0.45, 1.0)):
    """Render meshes into `buf` (RGB uint8, screen origin at (ox, oy)).

    parts: list of (Mesh, 4x4 world matrix).  solid=False draws an x-ray
    wireframe.  reveal (0..1) progressively builds the model part by part.
    """
    light = np.asarray(light, dtype=np.float64)
    light /= np.linalg.norm(light)
    n_parts = len(parts)
    shown = reveal * n_parts
    items, all_z = [], []
    for pi, (mesh, m) in enumerate(parts):
        vis = min(1.0, max(0.0, shown - pi))
        if vis <= 0:
            continue
        wv = apply(m, mesh.verts)
        cvp = cam.to_cam(wv)
        if np.any(cvp[:, 2] < 5.0):
            continue
        sp = cam.project_cam(cvp)
        wn = mesh._normals(wv)
        centers = np.array([cvp[list(f)].mean(0) for f in mesh.faces])
        cn = wn @ cam.rot.T
        front = np.einsum("ij,ij->i", cn, centers) < 0
        items.append((mesh, wv, cvp, sp, wn, front, vis, centers))
        all_z.append(cvp[:, 2])
    if not items:
        return
    z = np.concatenate(all_z)
    z_near, z_far = float(z.min()), float(z.max())

    def depth_k(zv):
        k = (z_far - zv) / max(1e-6, z_far - z_near)
        return fade[0] + (fade[1] - fade[0]) * k

    if not solid:
        for mesh, wv, cvp, sp, wn, front, vis, centers in items:
            keep = []
            for ei, fl in enumerate(mesh.edge_faces):
                sil = len(fl) == 2 and front[fl[0]] != front[fl[1]]
                if mesh.crease[ei] or sil:
                    keep.append(ei)
            e = mesh.edges[keep]
            if len(e) == 0:
                continue
            zz = (cvp[e[:, 0], 2] + cvp[e[:, 1], 2]) / 2.0
            k = depth_k(zz) * vis
            base = np.array(accent_color if mesh.accent else edge_color, dtype=np.float64)
            back = np.array([not any(front[f] for f in mesh.edge_faces[ei]) for ei in keep])
            k = np.where(back, k * 0.45, k)
            draw_segments(buf, sp[e[:, 0]], sp[e[:, 1]], base[None, :] * k[:, None],
                          thickness, ox, oy)
        return

    faces = []
    for ii, (mesh, wv, cvp, sp, wn, front, vis, centers) in enumerate(items):
        for fi in np.nonzero(front)[0]:
            faces.append((centers[fi, 2], ii, fi))
    faces.sort(key=lambda f: -f[0])
    dark, lite = np.array(face_dark, np.float64), np.array(face_light, np.float64)
    for depth, ii, fi in faces:
        mesh, wv, cvp, sp, wn, front, vis, centers = items[ii]
        f = mesh.faces[fi]
        shade = max(0.0, float(np.dot(wn[fi], light)))
        col = (dark + (lite - dark) * shade) * (0.55 + 0.45 * vis)
        cv2.fillPoly(buf, [_fixed(sp[list(f)], ox, oy)], tuple(int(v) for v in col),
                     cv2.LINE_8, SHIFT)
        ecol = np.array(accent_color if mesh.accent else edge_color, dtype=np.float64)
        segs0, segs1, cols = [], [], []
        for ei in mesh.face_edges[fi]:
            fl = mesh.edge_faces[ei]
            sil = len(fl) == 2 and front[fl[0]] != front[fl[1]]
            if not (mesh.crease[ei] or sil):
                continue
            a, b = mesh.edges[ei]
            segs0.append(sp[a])
            segs1.append(sp[b])
            cols.append(ecol * depth_k((cvp[a, 2] + cvp[b, 2]) / 2.0) * vis)
        if segs0:
            draw_segments(buf, np.array(segs0), np.array(segs1), cols, thickness, ox, oy)
