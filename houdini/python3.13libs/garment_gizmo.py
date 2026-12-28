"""The gizmo of the 3D tool with the simulation off (MD: Move/Rotate Pattern with Gizmo, Unified / Divided Gizmo, Gizmo
Axis Setting, Modify Gizmo Scale).  Geometry, hit tests and drags; no Houdini viewer calls except a viewport's
mapToScreen, so the viewer state and the tests share it.

The gizmo sits at a pivot with three axes (rows of a 3x3, right-handed):
  - arrows   "a0" "a1" "a2"   move along one axis (red X, green Y, blue Z)
  - squares  "p01" "p12" "p02" move in the plane of two axes (yellow, MD's square between two arrows)
  - rings    "r0" "r1" "r2"   turn about one axis
  - scale    "s0" "s1" "s2" "sc"  (OBJ trims only: MD's Transform OBJ Trims) scale along one axis, or all three by the
             square at the middle (scale_drag)
Unified shows all of them; Divided shows the arrows and squares for its Move tool (W), the rings for Rotate (E) and
nothing for Select (Q).  The axes are the selected panel's own (Local: its pattern x, y and outer side), the world's
(World) or the view's (Screen: right, up, toward the viewer).  Its size is SIZE pixels times the Gizmo Scale, at any
zoom, and the pointer has to be within PICK pixels times the scale of a part."""
import math

import numpy as np

SIZE, PICK = 100.0, 8.0                  # pixels: arrow length and how near the pointer has to be, at scale 1
RING, SQUARE = 0.8, (0.25, 0.45)         # ring radius and the square's corners, as fractions of the arrow length
SCALE_AT, SCALE_BOX = 0.65, 0.06         # scale squares (OBJ trims): where on each axis, half their size
MODES, TOOLS, AXES = ("unified", "divided"), ("select", "move", "rotate"), ("local", "world", "screen")
STEP = 1.25                              # + and - multiply / divide Gizmo Scale by this
COLORS = {"0": (1.0, 0.25, 0.25), "1": (0.3, 1.0, 0.3), "2": (0.35, 0.55, 1.0), "p": (1.0, 0.9, 0.2), "active": (1.0, 1.0, 1.0)}


def parts_shown(mode, tool):
    """The kinds of parts the gizmo shows: subset of ("a", "p", "r")."""
    if mode == "unified":
        return ("a", "p", "r")
    return {"select": (), "move": ("a", "p"), "rotate": ("r",)}[tool]


def screen_axes(project, pivot, view):
    """Rows right, up, toward the viewer of the view at `pivot`, from a viewport's projection `project` (world ->
    screen pixels) and the direction the view looks in at the pivot (the pointer's ray)."""
    pivot = np.asarray(pivot, dtype=float)
    z = -np.asarray(view, dtype=float)
    z /= np.linalg.norm(z)
    u0 = np.cross(z, (1.0, 0.0, 0.0) if abs(z[0]) < 0.9 else (0.0, 1.0, 0.0))
    u0 /= np.linalg.norm(u0)
    u1 = np.cross(z, u0)
    s = np.array(project(pivot))[:2]
    d0, d1 = (np.array(project(pivot + 0.01 * u))[:2] - s for u in (u0, u1))
    # the world directions (across the view) that move the projection 1 pixel right and 1 pixel up
    M = np.array([d0, d1]).T                               # screen = M @ (a, b) for world a u0 + b u1
    inv = np.linalg.inv(M)
    right = inv[0, 0] * u0 + inv[1, 0] * u1
    up = inv[0, 1] * u0 + inv[1, 1] * u1
    right /= np.linalg.norm(right)
    up = up - right * (up @ right)
    up /= np.linalg.norm(up)
    if np.cross(right, up) @ z < 0:                        # screen y downwards
        up = -up
    return np.array([right, up, np.cross(right, up)])


def pixels_per_metre(project, pivot, view):
    """How many pixels one metre across the view covers at the pivot."""
    pivot = np.asarray(pivot, dtype=float)
    z = -np.asarray(view, dtype=float)
    z /= np.linalg.norm(z)
    u = np.cross(z, (1.0, 0.0, 0.0) if abs(z[0]) < 0.9 else (0.0, 1.0, 0.0))
    u /= np.linalg.norm(u)
    return float(np.linalg.norm(np.array(project(pivot + 0.01 * u))[:2] - np.array(project(pivot))[:2]) / 0.01)


def length(scale, ppm):
    """Arrow length (m) of a gizmo of `scale` where one metre is ppm pixels."""
    return SIZE * scale / max(ppm, 1e-9)


def _ring(pivot, a, b, r, n=48):
    ang = np.linspace(0.0, 2 * math.pi, n + 1)
    return pivot + r * (np.cos(ang)[:, None] * a + np.sin(ang)[:, None] * b)


def parts(pivot, axes, L, kinds):
    """{name: polyline (K,3)} of the gizmo (see the module text)."""
    pivot, axes = np.asarray(pivot, dtype=float), np.asarray(axes, dtype=float)
    out = {}
    for k in range(3):
        e, a, b = axes[k], axes[(k + 1) % 3], axes[(k + 2) % 3]
        if "a" in kinds:
            tip = pivot + L * e
            h = 0.12 * L
            out["a%d" % k] = np.array([pivot + 0.15 * L * e, tip, tip - h * e + 0.5 * h * a, tip, tip - h * e - 0.5 * h * a,
                                       tip, tip - h * e + 0.5 * h * b, tip, tip - h * e - 0.5 * h * b])
        if "r" in kinds:
            out["r%d" % k] = _ring(pivot, a, b, RING * L)
    if "p" in kinds:
        lo, hi = SQUARE
        for i, j in ((0, 1), (1, 2), (0, 2)):
            u, v = axes[i] * L, axes[j] * L
            out["p%d%d" % (i, j)] = np.array([pivot + lo * u + lo * v, pivot + hi * u + lo * v, pivot + hi * u + hi * v,
                                              pivot + lo * u + hi * v, pivot + lo * u + lo * v])
    if "s" in kinds:                                       # scale (OBJ trims): a small square on each axis, one at the middle
        h = SCALE_BOX * L
        for k in range(3):
            c, a, b = pivot + SCALE_AT * L * axes[k], axes[(k + 1) % 3] * h, axes[(k + 2) % 3] * h
            out["s%d" % k] = np.array([c - a - b, c + a - b, c + a + b, c - a + b, c - a - b])
        a, b = axes[0] * h * 1.4, axes[1] * h * 1.4
        out["sc"] = np.array([pivot - a - b, pivot + a - b, pivot + a + b, pivot - a + b, pivot - a - b])
    return out


def _seg_dist(p, a, b):
    d = b - a
    t = np.clip(((p - a) @ d) / max(d @ d, 1e-12), 0.0, 1.0)
    return float(np.linalg.norm(a + t * d - p))


def _inside(p, poly):
    x, y, inside = p[0], p[1], False
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, axis=0)):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def hit(shown, project, mouse, tol):
    """The part under the pointer (screen position `mouse`), or None.  A square takes the pointer inside it first,
    then the nearest arrow or ring within `tol` pixels (an arrow before a ring at the same distance)."""
    mouse = np.asarray(mouse, dtype=float)[:2]
    scr = {name: np.array([np.array(project(q))[:2] for q in line]) for name, line in shown.items()}
    for name in sorted(scr, key=lambda n: (n[0] != "s", n)):   # a scale square before a move square
        if name[0] in "ps" and _inside(mouse, scr[name][:-1]):
            return name
    best = None
    for name, s in scr.items():
        if name[0] in "ps":
            continue
        span = s[:2] if name[0] == "a" else s            # an arrow is hit along its shaft
        d = min(_seg_dist(mouse, a, b) for a, b in zip(span[:-1], span[1:]))
        key = (round(d, 3), name[0] != "a")
        if d <= tol and (best is None or key < best[0]):
            best = (key, name)
    return None if best is None else best[1]


def rotation(axis, angle):
    """3x3 rotation by `angle` (radians) about unit `axis` (right-handed)."""
    k = np.asarray(axis, dtype=float)
    k = k / np.linalg.norm(k)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * (K @ K)


def _on_line(p, e, o, d):
    """Parameter s of the point p + s e nearest to the ray o + u d, or None when they are parallel."""
    w = p - o
    a, b, c = e @ e, e @ d, d @ d
    den = a * c - b * b
    if abs(den) < 1e-12 * a * c:
        return None
    return (b * (d @ w) - c * (e @ w)) / den


def _on_plane(p, n, o, d):
    den = d @ n
    if abs(den) < 1e-9:
        return None
    return o + d * (((p - o) @ n) / den)


def drag(part, pivot, axes, ray0, ray1):
    """(R, t) of a drag of `part` from the ray ray0 (origin, direction) to ray1; None when the rays miss what the
    part moves along (an arrow seen end on, a ring seen edge on)."""
    pivot, axes = np.asarray(pivot, dtype=float), np.asarray(axes, dtype=float)
    (o0, d0), (o1, d1) = [(np.asarray(o, dtype=float), np.asarray(d, dtype=float)) for o, d in (ray0, ray1)]
    if part[0] == "a":
        e = axes[int(part[1])]
        s0, s1 = _on_line(pivot, e, o0, d0), _on_line(pivot, e, o1, d1)
        return None if s0 is None or s1 is None else (np.eye(3), (s1 - s0) * e)
    if part[0] == "p":
        n = np.cross(axes[int(part[1])], axes[int(part[2])])
        h0, h1 = _on_plane(pivot, n, o0, d0), _on_plane(pivot, n, o1, d1)
        return None if h0 is None or h1 is None else (np.eye(3), h1 - h0)
    e = axes[int(part[1])]
    h0, h1 = _on_plane(pivot, e, o0, d0), _on_plane(pivot, e, o1, d1)
    if h0 is None or h1 is None:
        return None
    v0, v1 = h0 - pivot, h1 - pivot
    if np.linalg.norm(v0) < 1e-9 or np.linalg.norm(v1) < 1e-9:
        return None
    return rotation(e, math.atan2(e @ np.cross(v0, v1), v0 @ v1)), np.zeros(3)


def scale_drag(part, pivot, axes, ray0, ray1):
    """Factors (3,) along the axes of a drag of a scale part ("s0" - "s2": that axis alone, "sc": all three, by how
    much farther from the pivot the pointer is across the view) from ray0 to ray1; None when the rays miss."""
    pivot, axes = np.asarray(pivot, dtype=float), np.asarray(axes, dtype=float)
    (o0, d0), (o1, d1) = [(np.asarray(o, dtype=float), np.asarray(d, dtype=float)) for o, d in (ray0, ray1)]
    if part == "sc":
        h0, h1 = _on_plane(pivot, d0, o0, d0), _on_plane(pivot, d0, o1, d1)
        if h0 is None or h1 is None or np.linalg.norm(h0 - pivot) < 1e-9:
            return None
        return np.full(3, max(float(np.linalg.norm(h1 - pivot) / np.linalg.norm(h0 - pivot)), 0.01))
    k = int(part[1])
    s0, s1 = _on_line(pivot, axes[k], o0, d0), _on_line(pivot, axes[k], o1, d1)
    if s0 is None or s1 is None or abs(s0) < 1e-9:
        return None
    f = np.ones(3)
    f[k] = max(s1 / s0, 0.01)
    return f
