"""Craft of the 2D pattern (wave 11A; docs/md_comparison.md rows 222, 246, 249, 255, 374, 399, 400, 409, 418, 419,
433, 437, 441, 443, 444, 459, 460, 464, 465, 480, 509): the panel properties the solver reads, and MD's precise
pattern tools.  The pattern tool (houdini/viewer_states/garment_pattern_edit.py, its Craft2D mixin in
garment_craft_state.py) calls these; each node edit is one undo step.

Stored on the panels (garment_pattern.PANEL_EXTRA / SHAPE_EXTRA):
  "skive"     percent (0 - 100) of a panel, or of a closed internal shape (the cloth inside it), thinned as by
              skiving leather: stretch x (1 - a), bending x (1 - a)^3 (garment_fabric.reinforce, region 4, teal).
  "pressure"  a panel's Air Pressure (Pa): garment_shape._gather turns it into tri_pressure, signed so it pushes out of
              the closed group of pressurised panels the panel is sewn into (solver_arrays), the solver's
              pressure_force.
  "velcro"    {"kind": "hook" | "loop", "active"} of a panel or a closed internal shape (Hook & Loop): the points inside
              are the solver's velcro_points; a hook takes hold of a loop of another pattern it comes near.
  "archived"  Pattern Archive: the panel stays in 2D (a dashed outline) and is left out of Garment Pattern's output, so
              it is not meshed, sewn or simulated (its seams are skipped without a warning).
  "fold"      of an internal line: "mode": "variable" with "angle_start" / "angle_end" (Internal Line Variable Fold
              Angle; "reverse" swaps the ends), the hinge's angle interpolated along the line.
  "group"     of an internal shape: its group id (Group Internal Lines and Shapes, Ctrl+G / Ctrl+Delete).
Garment Pattern's own parameters: `guides` (json: [{"id", "axis": "x" | "y", "pos", "locked"}]) and the Ruler and
Background Image folder (bg*)."""
import copy
import json
import math

import numpy as np
import hou

import garment_pattern as gp

CORNER, CURVE, IN, OUT = gp.CORNER, gp.CURVE, gp.IN, gp.OUT
KAPPA = 0.5522847498                                # a quarter circle as a cubic Bezier
OVERLAP = 0.0005                                    # m: points closer than this are overlapping (Delete All Overlapping Points)
GUIDE_SNAP = 0.004                                  # m: a point this near a guide lands on it
VELCRO_KINDS = ("hook", "loop")


# ==== edits of the node
def _edit(node, label, fn):
    panels, nextid = gp.load(node)
    out = fn(panels, nextid)
    if isinstance(out, tuple) and len(out) == 2 and isinstance(out[1], int) and out[1] >= nextid:
        out, nextid = out
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(node, panels, nextid)
    return out


def _panel(panels, name):
    p = next((x for x in panels if x["name"] == name), None)
    if p is None:
        raise ValueError("no panel %s" % name)
    return p


def _shape(panel, sid):
    s = next((x for x in panel.get("internals") or () if x["sid"] == sid), None)
    if s is None:
        raise ValueError("%s has no internal shape %s" % (panel["name"], sid))
    return s


# ==== Skive, Air Pressure, Hook & Loop, Pattern Archive, Variable Fold Angle
def set_skive(node, panel, amount, sid=None):
    """Skive the panel (or its closed internal shape sid) by `amount` percent (0: off).  -> the amount set."""
    a = float(min(max(amount, 0.0), 100.0))

    def fn(panels, nextid):
        p = _panel(panels, panel)
        t = p if sid is None else _shape(p, sid)
        if sid is not None and not t.get("closed"):
            raise ValueError("Not a closed shape|Skive takes a panel or a closed internal shape")
        if a > 0:
            t["skive"] = a
        else:
            t.pop("skive", None)
        return a
    return _edit(node, "Skive", fn)


def set_pressure(node, panels_, pressure):
    """Air Pressure (Pa) of the panels (0: off).  -> their names."""
    names = [panels_] if isinstance(panels_, str) else list(panels_)

    def fn(panels, nextid):
        for n in names:
            p = _panel(panels, n)
            if abs(float(pressure)) > 0:
                p["pressure"] = float(pressure)
            else:
                p.pop("pressure", None)
        return names
    return _edit(node, "Air Pressure", fn)


def set_velcro(node, panel, kind, sid=None, active=True):
    """Hook & Loop: the panel (or its closed internal shape sid) is `kind` ("hook" / "loop"; None: none)."""
    if kind is not None and kind not in VELCRO_KINDS:
        raise ValueError("kind is hook or loop")

    def fn(panels, nextid):
        p = _panel(panels, panel)
        t = p if sid is None else _shape(p, sid)
        if kind is None:
            t.pop("velcro", None)
        else:
            t["velcro"] = {"kind": kind, "active": bool(active)}
        return kind
    return _edit(node, "Hook & Loop", fn)


def set_velcro_active(node, panel, sid=None, active=True):
    """Hook & Loop on / off (released: the simulation lets go and does not take hold again)."""
    def fn(panels, nextid):
        p = _panel(panels, panel)
        t = p if sid is None else _shape(p, sid)
        if not t.get("velcro"):
            raise ValueError("No Hook & Loop|%s has none" % panel)
        t["velcro"]["active"] = bool(active)
        return bool(active)
    return _edit(node, "Hook & Loop Active" if active else "Release Hook & Loop", fn)


def tape_points(a, b, width, shift=False):
    """A Hook & Loop tape: the rectangle of `width` along a -> b (Shift: a -> b held to 45 degree steps)."""
    a, b = np.asarray(a, dtype=float)[:2], np.asarray(b, dtype=float)[:2]
    d = b - a
    if shift:
        ang = round(math.atan2(d[1], d[0]) / (math.pi / 4)) * (math.pi / 4)
        L = float(np.linalg.norm(d))
        d = L * np.array([math.cos(ang), math.sin(ang)])
        b = a + d
    L = float(np.linalg.norm(d))
    if L < 1e-6:
        raise ValueError("Too short|drag the tape's length")
    n = np.array([-d[1], d[0]]) / L * (float(width) / 2)
    return [tuple(a - n), tuple(b - n), tuple(b + n), tuple(a + n)]


def add_velcro_tape(node, panel, a, b, width, kind, shift=False):
    """Hook & Loop tape (MD 2026.2: a drag in 2D): a closed internal rectangle along a -> b, `width` wide, of `kind`.
    -> its shape id."""
    import garment_internal as gi
    pts = tape_points(a, b, width, shift)

    def fn(panels, nextid):
        p = _panel(panels, panel)
        s, nid = gi.new_shape(p, pts, nextid, True, kind="velcro")
        s["velcro"] = {"kind": kind, "active": True}
        return s["sid"], nid
    return _edit(node, "Hook & Loop Tape", fn)


def set_archived(node, panels_, on=True):
    """Pattern Archive (on) / Restore (off) of the panels.  -> their names."""
    names = [panels_] if isinstance(panels_, str) else list(panels_)

    def fn(panels, nextid):
        for n in names:
            p = _panel(panels, n)
            if on:
                p["archived"] = True
            else:
                p.pop("archived", None)
        return names
    return _edit(node, "Archive Pattern" if on else "Restore Pattern", fn)


def set_fold(node, panel, sid, mode="uniform", angle=None, start=None, end=None, reverse=False, strength=None, rendering=None):
    """Fold of an internal line: Uniform (one angle) or Variable (angle_start at its first point to angle_end at its
    last, `reverse` the other way round).  -> the fold."""
    def fn(panels, nextid):
        s = _shape(_panel(panels, panel), sid)
        if s.get("closed"):
            raise ValueError("Not a line|the fold angle is an internal line's")
        f = dict(s.get("fold") or {"angle": 180.0, "strength": 10.0, "rendering": "smooth"})
        if strength is not None:
            f["strength"] = float(strength)
        if rendering is not None:
            f["rendering"] = rendering
        if mode == "variable":
            f.update(mode="variable", angle_start=float(start if start is not None else f.get("angle", 180.0)),
                     angle_end=float(end if end is not None else f.get("angle", 180.0)), reverse=bool(reverse))
            f["angle"] = (f["angle_start"] + f["angle_end"]) / 2
        else:
            for k in ("mode", "angle_start", "angle_end", "reverse"):
                f.pop(k, None)
            if angle is not None:
                f["angle"] = float(angle)
        s["fold"] = f
        return dict(f)
    return _edit(node, "Fold Angle", fn)


# ==== Ellipse, Spiral, multiples
def ellipse_size(mode, value, ratio=1.0):
    """(rx, ry) of the Ellipse window: Diameter / Radius / Circumference `value` (m) of the width, height = width x
    ratio (a circle: 1)."""
    import garment_internal as gi
    ratio = float(ratio) if ratio else 1.0
    if mode == "diameter":
        rx = float(value) / 2
    elif mode == "radius":
        rx = float(value)
    elif mode == "circumference":
        lo, hi = 1e-6, float(value)
        for _ in range(80):                               # the width whose ellipse has this circumference
            mid = (lo + hi) / 2
            if gi.ellipse_circumference(mid, mid * ratio) < float(value):
                lo = mid
            else:
                hi = mid
        rx = (lo + hi) / 2
    else:
        raise ValueError("mode is diameter, radius or circumference")
    return rx, rx * ratio


def ellipse_drag(a, b, shift=False, ctrl=False):
    """(centre, rx, ry) of an Ellipse dragged from a to b: Shift a circle, Ctrl from the centre."""
    a, b = np.asarray(a, dtype=float)[:2], np.asarray(b, dtype=float)[:2]
    d = b - a
    if shift:
        m = max(abs(d[0]), abs(d[1]))
        d = np.array([math.copysign(m, d[0] or 1.0), math.copysign(m, d[1] or 1.0)])
    if ctrl:
        return tuple(a), abs(d[0]), abs(d[1])
    return tuple(a + d / 2), abs(d[0]) / 2, abs(d[1]) / 2


def add_ellipse(panels, nextid, c, rx, ry, name="ellipse"):
    """An ellipse panel: four corners with Bezier handles (MD's Ellipse).  -> nextid."""
    import garment_internal as gi
    if rx <= 1e-6 or ry <= 1e-6:
        raise ValueError("Too small|the ellipse needs a width and a height")
    return gp.add_panel(panels, nextid, gi.ellipse_points(c, rx, ry), name)


def spiral_outline(c, radius, inner, outer=None, end_width=0.03, spacing=0.01, direction=1, step=math.radians(10)):
    """A spiral strip (MD's Spiral): its inner edge an Archimedean spiral from `radius` out, `inner` m long; the
    strip `end_width` wide at its outer end and its outer edge `outer` m long (None: the width the same all along, so
    the outer length follows); successive turns `spacing` apart; direction 1 counter-clockwise, -1 clockwise.
    -> (outline points [(x, y, kind)], {"turns", "inner", "outer", "start_width", "end_width"})."""
    c = np.asarray(c, dtype=float)[:2]
    we = float(end_width)
    if radius <= 0 or inner <= 0 or we <= 0 or spacing < 0:
        raise ValueError("Radius, Inner Length and End Width have to be more than 0")

    def build(w0):
        pitch = max(w0, we) + float(spacing)              # the next turn clears this strip and the gap
        th, L, ins = 0.0, 0.0, []
        r = lambda t: radius + pitch * t / (2 * math.pi)
        prev = None
        while True:
            p = c + r(th) * np.array([math.cos(direction * th), math.sin(direction * th)])
            if prev is not None:
                L += float(np.linalg.norm(p - prev))
            ins.append((th, p))
            prev = p
            if L >= inner:
                break
            th += step
        T = th or 1.0
        out = []
        for t_, p in ins:
            w = w0 + (we - w0) * (t_ / T)
            out.append(c + (r(t_) + w) * np.array([math.cos(direction * t_), math.sin(direction * t_)]))
        Lo = float(np.linalg.norm(np.diff(np.array(out), axis=0), axis=1).sum())
        return ins, out, Lo, T
    w0 = we
    ins, out, Lo, T = build(w0)
    if outer is not None and outer > 0:
        lo, hi = 1e-4, max(we * 20, 0.5)                  # the start width whose outer edge is `outer` long
        for _ in range(60):
            mid = (lo + hi) / 2
            if build(mid)[2] < outer:
                lo = mid
            else:
                hi = mid
        w0 = (lo + hi) / 2
        ins, out, Lo, T = build(w0)
    inner_pts = [p for _, p in ins]
    pts = [(inner_pts[0][0], inner_pts[0][1], CORNER)]
    pts += [(p[0], p[1], CURVE) for p in inner_pts[1:-1]]
    pts += [(inner_pts[-1][0], inner_pts[-1][1], CORNER), (out[-1][0], out[-1][1], CORNER)]
    pts += [(p[0], p[1], CURVE) for p in out[-2:0:-1]]
    pts += [(out[0][0], out[0][1], CORNER)]
    Li = float(np.linalg.norm(np.diff(np.array(inner_pts), axis=0), axis=1).sum())
    return pts, {"turns": T / (2 * math.pi), "inner": Li, "outer": Lo, "start_width": w0, "end_width": we}


def add_spiral(panels, nextid, c, radius, inner, outer=None, end_width=0.03, spacing=0.01, direction=1, name="spiral"):
    """A Spiral panel.  -> (nextid, info of spiral_outline)."""
    pts, info = spiral_outline(c, radius, inner, outer, end_width, spacing, direction)
    return gp.add_panel(panels, nextid, pts, name), info


def _turn(pts, centre, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for p in pts:
        q = list(p)
        x, y = p[0] - centre[0], p[1] - centre[1]
        q[0], q[1] = centre[0] + ca * x - sa * y, centre[1] + sa * x + ca * y
        for side in (IN, OUT):
            h = gp.handle(p, side)
            if h is not None:
                gp.set_handle(q, side, (ca * h[0] - sa * h[1], sa * h[0] + ca * h[1]))
        out.append(q)
    return out


def multiple_shapes(kind, at, size, count, interval, angle=0.0):
    """Create Multiple Patterns / Internal Shapes: `count` rectangles or ellipses (kind "rect" / "ellipse") of size
    (w, h), the first with its lower left corner at `at`, the next ones `interval` m apart along the direction
    `angle` (degrees), each turned by that angle.  -> [[(x, y, kind, None, hin, hout)], ...]."""
    import garment_internal as gi
    w, h = float(size[0]), float(size[1])
    if count < 1 or w <= 0 or h <= 0:
        raise ValueError("Number, width and height have to be more than 0")
    a = math.radians(float(angle))
    d = np.array([math.cos(a), math.sin(a)])
    out = []
    for k in range(int(count)):
        o = np.asarray(at, dtype=float)[:2] + d * k * (w + float(interval))
        if kind == "rect":
            pts = [(o[0], o[1], CORNER), (o[0] + w, o[1], CORNER), (o[0] + w, o[1] + h, CORNER), (o[0], o[1] + h, CORNER)]
        else:
            pts = gi.ellipse_points((o[0] + w / 2, o[1] + h / 2), w / 2, h / 2)
        out.append([tuple(q) for q in _turn([list(p) + [None] * (6 - len(p)) if len(p) < 6 else list(p) for p in pts], o, a)])
    return out


def add_multiple(node, kind, at, size, count, interval, angle=0.0, panel=None, name=None):
    """kind "rect" / "ellipse": that many panels; with `panel`: internal shapes of it.  -> names or shape ids."""
    import garment_internal as gi
    shapes = multiple_shapes(kind, at, size, count, interval, angle)

    def fn(panels, nextid):
        made = []
        if panel is None:
            for pts in shapes:
                nextid = gp.add_panel(panels, nextid, [_pt6(p) for p in pts], name or kind)
                made.append(panels[-1]["name"])
        else:
            p = _panel(panels, panel)
            for pts in shapes:
                s, nextid = gi.new_shape(p, [_pt6(q) for q in pts], nextid, True, kind="i" + kind)
                made.append(s["sid"])
        return made, nextid
    return _edit(node, "Create Multiple", fn)


def _pt6(p):
    """(x, y, kind, None, hin, hout) for add_panel / new_shape from a turned point."""
    return (p[0], p[1], p[2], None, gp.handle(list(p), IN), gp.handle(list(p), OUT))


def array_panel(panels, nextid, name, count, dx, dy, angle=0.0):
    """Copies of a panel: copy k moved k x (dx, dy) and turned k x angle (degrees) about its centre.  -> (names,
    nextid)."""
    src = _panel(panels, name)
    c = np.mean([(p[0], p[1]) for p in src["pts"]], axis=0)
    made = []
    for k in range(1, int(count) + 1):
        pts = _turn([list(p) for p in src["pts"]], c, math.radians(angle * k))
        pts = [(p[0] + dx * k, p[1] + dy * k, p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in pts]
        nextid = gp.add_panel(panels, nextid, pts, name)
        made.append(panels[-1]["name"])
    return made, nextid


def array_shape(panel, sid, count, dx, dy, angle, nextid):
    """Copies of an internal shape inside its panel, as array_panel.  -> (shape ids, nextid)."""
    import garment_internal as gi
    s = _shape(panel, sid)
    c = np.mean([(p[0], p[1]) for p in s["pts"]], axis=0)
    made = []
    for k in range(1, int(count) + 1):
        pts = _turn([list(p) for p in s["pts"]], c, math.radians(angle * k))
        pts = [(p[0] + dx * k, p[1] + dy * k, p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in pts]
        n, nextid = gi.new_shape(panel, pts, nextid, s["closed"], kind=s.get("kind"), hole=s.get("hole", False), baseline=s.get("baseline", False))
        for key in gp.SHAPE_EXTRA:
            if s.get(key) and key != "group":
                n[key] = copy.deepcopy(s[key])
        made.append(n["sid"])
    return made, nextid


# ==== Group Internal Lines and Shapes
def _partner_shapes(panels, panel, sids):
    """The partner panel and its shapes matching sids (a symmetric link pairs their point ids)."""
    link = panel.get("link") or {}
    other = next((p for p in panels if p["name"] == link.get("to")), None)
    if other is None:
        return None, []
    pairs = {int(k): int(v) for k, v in (link.get("pairs") or {}).items()}
    found = []
    for s in panel.get("internals") or ():
        if s["sid"] not in sids:
            continue
        mates = {pairs.get(p[3]) for p in s["pts"]} - {None}
        m = next((o for o in other.get("internals") or () if mates & {q[3] for q in o["pts"]}), None)
        if m is not None:
            found.append(m["sid"])
    return other, found


def group(panels, panel, sids, nextid):
    """Group the internal shapes sids of the panel (and their partners on a symmetric pattern).  -> (group id, nextid)."""
    p = _panel(panels, panel)
    sids = set(sids)
    if len(sids) < 2:
        raise ValueError("Select two or more|Group takes two or more internal lines or shapes of one pattern")
    gid = nextid
    for s in p.get("internals") or ():
        if s["sid"] in sids:
            s["group"] = gid
    other, mates = _partner_shapes(panels, p, sids)
    if other is not None and len(mates) >= 2:
        for s in other.get("internals") or ():
            if s["sid"] in mates:
                s["group"] = gid + 1
        return gid, nextid + 2
    return gid, nextid + 1


def ungroup(panels, panel, sids):
    """The groups of the shapes sids broken up (and their partners').  -> how many shapes left their group."""
    p = _panel(panels, panel)
    gids = {s.get("group") for s in p.get("internals") or () if s["sid"] in set(sids)} - {None}
    n = 0
    for s in p.get("internals") or ():
        if s.get("group") in gids:
            s.pop("group")
            n += 1
    other, mates = _partner_shapes(panels, p, set(sids))
    if other is not None:
        og = {s.get("group") for s in other.get("internals") or () if s["sid"] in mates} - {None}
        for s in other.get("internals") or ():
            if s.get("group") in og:
                s.pop("group")
    return n


def group_members(panel, sid):
    """The shape ids of sid's group (sid alone when it has none)."""
    s = next((x for x in panel.get("internals") or () if x["sid"] == sid), None)
    if s is None or s.get("group") is None:
        return [sid]
    return [x["sid"] for x in panel.get("internals") or () if x.get("group") == s["group"]]


# ==== Optimize Curve Points
def _curve_error(pts, closed, k):
    """How far the outline moves where curve point k is taken out (its distance to the line its neighbours make)."""
    n = len(pts)
    a = pts[(k - 1) % n] if closed or k > 0 else None
    b = pts[(k + 1) % n] if closed or k < n - 1 else None
    if a is None or b is None:
        return np.inf
    p, a, b = (np.asarray(q[:2], dtype=float) for q in (pts[k], a, b))
    ab = b - a
    L2 = float(ab @ ab)
    t = 0.0 if L2 < 1e-20 else min(max(float((p - a) @ ab) / L2, 0.0), 1.0)
    return float(np.linalg.norm(p - (a + t * ab)))


def optimize_points(pts, closed, percent, ids=None):
    """MD's Optimize Curve Points: take `percent` of the curve points (without handles; of `ids` only, when given)
    out, each time the one whose removal moves the line least.  -> (points, how many were taken out)."""
    pts = [list(p) for p in pts]
    cand = [i for i, p in enumerate(pts) if p[2] == CURVE and gp.handle(p, IN) is None and gp.handle(p, OUT) is None and (ids is None or p[3] in ids)]
    k = int(round(len(cand) * min(max(float(percent), 0.0), 100.0) / 100.0))
    removed = 0
    for _ in range(k):
        live = [i for i, p in enumerate(pts) if p[2] == CURVE and gp.handle(p, IN) is None and gp.handle(p, OUT) is None and (ids is None or p[3] in ids)]
        if not live or len(pts) <= 3:
            break
        best = min(live, key=lambda i: _curve_error(pts, closed, i))
        del pts[best]
        removed += 1
    return pts, removed


def optimize_curve_points(panels, names, percent, ids=None):
    """Optimize Curve Points of the panels (outline and internal lines).  -> points taken out."""
    n = 0
    for p in panels:
        if p["name"] not in names:
            continue
        p["pts"], k = optimize_points(p["pts"], True, percent, ids)
        n += k
        for s in p.get("internals") or ():
            s["pts"], k = optimize_points(s["pts"], s.get("closed", False), percent, ids)
            n += k
    return n


# ==== Order, Align, Distribute
def order(panels, names, how):
    """Order: the panels' place in the drawing order (the list's order), "forward" / "front" / "backward" / "back".
    -> the new order of names."""
    names = set(names)
    idx = [i for i, p in enumerate(panels) if p["name"] in names]
    rest = [p for p in panels if p["name"] not in names]
    sel = [panels[i] for i in idx]
    if how == "front":
        new = rest + sel
    elif how == "back":
        new = sel + rest
    elif how in ("forward", "backward"):
        new = list(panels)
        rng = range(len(new) - 2, -1, -1) if how == "forward" else range(1, len(new))
        for i in rng:
            j = i + 1 if how == "forward" else i - 1
            if new[i]["name"] in names and new[j]["name"] not in names:
                new[i], new[j] = new[j], new[i]
    else:
        raise ValueError("how is forward, front, backward or back")
    panels[:] = new
    return [p["name"] for p in panels]


def _box(pts):
    a = np.asarray([q[:2] for q in pts], dtype=float)
    return a.min(axis=0), a.max(axis=0)


def _all_pts(p):
    return list(p["pts"]) + [q for s in p.get("internals") or () for q in s["pts"]]


def _move(pts, dx, dy):
    for q in pts:
        q[0] += dx
        q[1] += dy


def align(items, how):
    """Align: items [point lists] (each moved as one) lined up on the box of them all: left / center / right / top /
    middle / bottom.  -> the moves (dx, dy)."""
    boxes = [_box(pts) for pts in items]
    lo = np.min([b[0] for b in boxes], axis=0)
    hi = np.max([b[1] for b in boxes], axis=0)
    moves = []
    for pts, (a, b) in zip(items, boxes):
        dx = dy = 0.0
        if how == "left":
            dx = lo[0] - a[0]
        elif how == "right":
            dx = hi[0] - b[0]
        elif how == "center":
            dx = (lo[0] + hi[0]) / 2 - (a[0] + b[0]) / 2
        elif how == "bottom":
            dy = lo[1] - a[1]
        elif how == "top":
            dy = hi[1] - b[1]
        elif how == "middle":
            dy = (lo[1] + hi[1]) / 2 - (a[1] + b[1]) / 2
        else:
            raise ValueError("how is left, center, right, top, middle or bottom")
        moves.append((dx, dy))
    return moves


def align_panels(panels, names, how):
    sel = [p for p in panels if p["name"] in set(names)]
    if len(sel) < 2:
        raise ValueError("Select two or more|Align lines up two or more patterns")
    for p, (dx, dy) in zip(sel, align([_all_pts(p) for p in sel], how)):
        _move(_all_pts(p), dx, dy)
    return len(sel)


def align_shapes(panel, sids, how):
    sel = [s for s in panel.get("internals") or () if s["sid"] in set(sids)]
    if len(sel) < 2:
        raise ValueError("Select two or more|Align lines up two or more internal shapes")
    for s, (dx, dy) in zip(sel, align([s["pts"] for s in sel], how)):
        _move(s["pts"], dx, dy)
    return len(sel)


def distribute(items, axis):
    """Distribute: the items spread so the gaps between their boxes along x ("horizontal") or y ("vertical") are
    equal; the first and the last stay.  -> the moves."""
    k = 0 if axis == "horizontal" else 1
    boxes = [_box(pts) for pts in items]
    order_ = sorted(range(len(items)), key=lambda i: (boxes[i][0][k] + boxes[i][1][k]) / 2)
    widths = [boxes[i][1][k] - boxes[i][0][k] for i in order_]
    start, end = boxes[order_[0]][0][k], boxes[order_[-1]][1][k]
    gap = (end - start - sum(widths)) / max(len(items) - 1, 1)
    moves = [(0.0, 0.0)] * len(items)
    at = start
    for i, w in zip(order_, widths):
        d = at - boxes[i][0][k]
        moves[i] = (d, 0.0) if k == 0 else (0.0, d)
        at += w + gap
    return moves


def distribute_panels(panels, names, axis):
    sel = [p for p in panels if p["name"] in set(names)]
    if len(sel) < 3:
        raise ValueError("Select three or more|Distribute spaces three or more patterns evenly")
    for p, (dx, dy) in zip(sel, distribute([_all_pts(p) for p in sel], axis)):
        _move(_all_pts(p), dx, dy)
    return len(sel)


def distribute_shapes(panel, sids, axis):
    sel = [s for s in panel.get("internals") or () if s["sid"] in set(sids)]
    if len(sel) < 3:
        raise ValueError("Select three or more|Distribute spaces three or more internal lines evenly")
    for s, (dx, dy) in zip(sel, distribute([s["pts"] for s in sel], axis)):
        _move(s["pts"], dx, dy)
    return len(sel)


# ==== points: Delete All Overlapping Points, Align Points, Convert, AI Bezier
def drop_overlapping(pts, closed, tol=OVERLAP):
    """The points without those that lie within tol of the point before them (a corner is kept before a curve
    point).  -> (points, how many went)."""
    out = [list(p) for p in pts]
    gone = 0
    i = 0
    while len(out) > (3 if closed else 2) and i < len(out):
        j = (i + 1) % len(out) if closed else i + 1
        if j >= len(out) or j == i:
            break
        a, b = out[i], out[j]
        if math.hypot(a[0] - b[0], a[1] - b[1]) < tol:
            drop = j if not (b[2] == CORNER and a[2] == CURVE) else i
            if drop == i and gp.handle(b, IN) is None and gp.handle(a, IN) is not None:
                gp.set_handle(b, IN, gp.handle(a, IN))
            if drop == j and gp.handle(a, OUT) is None and gp.handle(b, OUT) is not None:
                gp.set_handle(a, OUT, gp.handle(b, OUT))
            del out[drop]
            gone += 1
            continue
        i += 1
    return out, gone


def delete_overlapping_points(panels, tol=OVERLAP):
    """MD's Delete All Overlapping Points on every outline and internal line.  -> how many points went."""
    n = 0
    for p in panels:
        p["pts"], k = drop_overlapping(p["pts"], True, tol)
        n += k
        for s in p.get("internals") or ():
            s["pts"], k = drop_overlapping(s["pts"], s.get("closed", False), tol)
            n += k
    return n


def _points_by_id(panels, ids):
    ids = set(ids)
    return [q for p in panels for q in _all_pts(p) if q[3] in ids]


def align_points(panels, ids, how, value=None):
    """MD's Align Points: the points with these ids lined up: left / center / right (x), top / middle / bottom (y),
    or "x" / "y" set to `value`.  -> how many points."""
    pts = _points_by_id(panels, ids)
    if len(pts) < (1 if how in ("x", "y") else 2):
        raise ValueError("Select two or more points")
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    target = {"left": ("x", min(xs)), "right": ("x", max(xs)), "center": ("x", (min(xs) + max(xs)) / 2),
              "bottom": ("y", min(ys)), "top": ("y", max(ys)), "middle": ("y", (min(ys) + max(ys)) / 2),
              "x": ("x", value), "y": ("y", value)}.get(how)
    if target is None or target[1] is None:
        raise ValueError("how is left, center, right, top, middle, bottom, x or y (with a value)")
    k = 0 if target[0] == "x" else 1
    for q in pts:
        q[k] = float(target[1])
    return len(pts)


def convert_points(panels, ids, to, keep=False):
    """Convert: the points with these ids become curve points (to "curve") or segment points (to "corner").  keep
    (curve -> corner): the line keeps its shape, the new corner gets Bezier handles along it.  -> how many."""
    n = 0
    ids = set(ids)
    for p in panels:
        for pts, closed in [(p["pts"], True)] + [(s["pts"], s.get("closed", False)) for s in p.get("internals") or ()]:
            for i, q in enumerate(pts):
                if q[3] not in ids:
                    continue
                if to == "curve" and q[2] == CORNER:
                    q[2] = CURVE
                    del q[4:]
                    n += 1
                elif to == "corner" and q[2] == CURVE:
                    if keep:
                        a = pts[(i - 1) % len(pts)] if closed or i > 0 else q
                        b = pts[(i + 1) % len(pts)] if closed or i < len(pts) - 1 else q
                        t = np.array([b[0] - a[0], b[1] - a[1]], dtype=float)
                        if np.linalg.norm(t) > 1e-12:
                            t /= np.linalg.norm(t)
                            la = math.hypot(q[0] - a[0], q[1] - a[1]) / 3
                            lb = math.hypot(b[0] - q[0], b[1] - q[1]) / 3
                            gp.set_handle(q, IN, (-t[0] * la, -t[1] * la))
                            gp.set_handle(q, OUT, (t[0] * lb, t[1] * lb))
                    q[2] = CORNER
                    n += 1
    return n


def _cubic(a, h1, h2, b, t):
    a, h1, h2, b = (np.asarray(v, dtype=float) for v in (a, h1, h2, b))
    return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * h1 + 3 * (1 - t) * t ** 2 * h2 + t ** 3 * b


def bezier_to_curve(pts, closed, ids, samples=3):
    """Convert to Curve Point (AI Bezier): the Bezier spans at the points with these ids become free curve points
    sampled on them (`samples` a span), the handles go.  -> (points, curve points added)."""
    n_ = len(pts)
    out, added = [], 0
    spans = set()
    for i, q in enumerate(pts):
        if q[3] in ids and (gp.handle(q, IN) or gp.handle(q, OUT)):
            if closed or i > 0:
                spans.add((i - 1) % n_)
            if closed or i < n_ - 1:
                spans.add(i)
    for i, q in enumerate(pts):
        q2 = list(q[:4])
        keep_in = gp.handle(q, IN) if ((i - 1) % n_) not in spans else None
        keep_out = gp.handle(q, OUT) if i not in spans else None
        gp.set_handle(q2, IN, keep_in)
        gp.set_handle(q2, OUT, keep_out)
        out.append(q2)
        if i in spans and (closed or i < n_ - 1):
            b = pts[(i + 1) % n_]
            ho, hi = gp.handle(q, OUT) or (0.0, 0.0), gp.handle(b, IN) or (0.0, 0.0)
            for t in np.linspace(0, 1, samples + 2)[1:-1]:
                x = _cubic(q[:2], (q[0] + ho[0], q[1] + ho[1]), (b[0] + hi[0], b[1] + hi[1]), b[:2], t)
                out.append([float(x[0]), float(x[1]), CURVE, None])
                added += 1
    return out, added


def bezier_to_curve_points(panels, ids, nextid, samples=3):
    """bezier_to_curve on every outline and internal line that has those points.  -> (added, nextid)."""
    total = 0
    ids = set(ids)
    for p in panels:
        holders = [(p, "pts", True)] + [(s, "pts", s.get("closed", False)) for s in p.get("internals") or ()]
        for h, key, closed in holders:
            if not any(q[3] in ids for q in h[key]):
                continue
            new, added = bezier_to_curve(h[key], closed, ids, samples)
            for q in new:
                if q[3] is None:
                    q[3] = nextid
                    nextid += 1
            h[key] = new
            total += added
    return total, nextid


def handle_drag(q, side, tip, mode="both"):
    """Edit AI Bezier Curve: the handle `side` of point q (a list) dragged to `tip` (pattern position of its end):
    "both" the other handle turns with it (opposite, its own length kept), "one" (Alt) only this one, "angle" (Ctrl)
    only its length changes (its direction kept)."""
    v = (tip[0] - q[0], tip[1] - q[1])
    old = gp.handle(q, side)
    if mode == "angle" and old is not None:
        L0 = math.hypot(*old)
        u = (old[0] / L0, old[1] / L0)
        L = max(v[0] * u[0] + v[1] * u[1], 1e-6)
        v = (u[0] * L, u[1] * L)
    gp.set_handle(q, side, v)
    if mode == "both":
        other = OUT if side == IN else IN
        h = gp.handle(q, other)
        L = math.hypot(*h) if h is not None else math.hypot(*v)
        Lv = math.hypot(*v)
        if Lv > 1e-12:
            gp.set_handle(q, other, (-v[0] / Lv * L, -v[1] / Lv * L))
    return q


def point_to_bezier(q, drag):
    """Alt + drag on a point (Edit AI Bezier Curve): it gets two opposite handles along the drag."""
    gp.set_handle(q, OUT, (float(drag[0]), float(drag[1])))
    gp.set_handle(q, IN, (-float(drag[0]), -float(drag[1])))
    q[2] = CORNER
    return q


def delete_handle(q, side=None):
    """A point's handle `side` (None: both) taken away."""
    for s in ((IN, OUT) if side is None else (side,)):
        gp.set_handle(q, s, None)
    return q


# ==== guides and the ruler
def load_guides(node):
    parm = node.parm("guides") if node is not None else None
    try:
        return json.loads(parm.eval()) if parm is not None and parm.eval() else []
    except ValueError:
        return []


def store_guides(node, guides, label="Guides"):
    with hou.undos.group("Garment Pattern: " + label):
        node.parm("guides").set(json.dumps(guides, separators=(",", ":")))


def add_guide(node, axis, pos):
    """A guide line: axis "x" (vertical, at x = pos) or "y" (horizontal).  -> its id."""
    g = load_guides(node)
    gid = max([x["id"] for x in g] or [0]) + 1
    g.append({"id": gid, "axis": axis, "pos": float(pos), "locked": False})
    store_guides(node, g, "Add Guide")
    return gid


def move_guide(node, gid, pos):
    g = load_guides(node)
    x = next((x for x in g if x["id"] == gid), None)
    if x is None or x.get("locked"):
        return False
    x["pos"] = float(pos)
    store_guides(node, g, "Move Guide")
    return True


def delete_guide(node, gid=None):
    """One guide (None: every one that is not locked)."""
    g = load_guides(node)
    keep = [x for x in g if (gid is not None and x["id"] != gid) or (gid is None and x.get("locked"))]
    store_guides(node, keep, "Delete Guide")
    return len(g) - len(keep)


def lock_guide(node, gid, on=True):
    g = load_guides(node)
    for x in g:
        if gid is None or x["id"] == gid:
            x["locked"] = bool(on)
    store_guides(node, g, "Lock Guide" if on else "Unlock Guide")


def duplicate_guide(node, gid, count, interval):
    """Copies of a guide `interval` m apart (MD: the guide's Duplicate with Interval).  -> their ids."""
    g = load_guides(node)
    src = next((x for x in g if x["id"] == gid), None)
    if src is None:
        raise ValueError("no guide %s" % gid)
    nid = max(x["id"] for x in g) + 1
    made = []
    for k in range(1, int(count) + 1):
        g.append({"id": nid, "axis": src["axis"], "pos": src["pos"] + k * float(interval), "locked": False})
        made.append(nid)
        nid += 1
    store_guides(node, g, "Duplicate Guide")
    return made


def snap_guides(guides, pos, tol=GUIDE_SNAP):
    """pos moved onto the nearest guides within tol (x and y each).  -> (pos, snapped guides)."""
    x, y = float(pos[0]), float(pos[1])
    hit = []
    bx = min((g for g in guides if g["axis"] == "x"), key=lambda g: abs(g["pos"] - x), default=None)
    by = min((g for g in guides if g["axis"] == "y"), key=lambda g: abs(g["pos"] - y), default=None)
    if bx is not None and abs(bx["pos"] - x) <= tol:
        x = bx["pos"]
        hit.append(bx["id"])
    if by is not None and abs(by["pos"] - y) <= tol:
        y = by["pos"]
        hit.append(by["id"])
    return (x, y), hit


UNITS = {"mm": 0.001, "cm": 0.01, "in": 0.0254}


def ruler_ticks(lo, hi, origin=0.0, unit="mm", pixels_per_m=1000.0):
    """Ticks of a ruler between lo and hi (m): [(position, major, label)], spaced so they stay 8 px or more apart."""
    u = UNITS.get(unit, 0.001)
    step = u
    for f in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000):
        step = u * f
        if step * pixels_per_m >= 8:
            break
    major = step * 5 if unit != "in" else step * 4
    k0, k1 = math.floor((lo - origin) / step), math.ceil((hi - origin) / step)
    out = []
    for k in range(int(k0), int(k1) + 1):
        x = origin + k * step
        m = abs(((x - origin) / major) - round((x - origin) / major)) < 1e-6
        out.append((x, m, ("%g" % round((x - origin) / u, 6)) if m else ""))
    return out


def ruler_length(a, b, unit="mm"):
    """The 2D ruler's read-out between two points: (length in the unit, angle degrees)."""
    d = (b[0] - a[0], b[1] - a[1])
    return math.hypot(*d) / UNITS.get(unit, 0.001), math.degrees(math.atan2(d[1], d[0]))


# ==== background image
def background_quad(node):
    """The four corners (pattern space) of the Background Image: Size about Center, turned by Rotation."""
    w, h = node.parmTuple("bgsize").eval()
    cx, cy = node.parmTuple("bgcenter").eval()
    a = math.radians(node.evalParm("bgrotate"))
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for u, v in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
        x, y = u * w, v * h
        out.append((cx + ca * x - sa * y, cy + sa * x + ca * y))
    return out


_BG = {}


def _image(path):
    """(pixels (H, W, 3) float, rows from the bottom, (W, H)) of an image file, or (None, (0, 0))."""
    try:
        w, h = hou.imageResolution(path)
        data = hou.loadImageDataFromFile(path, hou.imageDepth.Float32)   # RGBA
    except hou.Error:
        return None, (0, 0)
    a = np.frombuffer(data, dtype=np.float32)
    ch = a.size // max(w * h, 1)
    if ch < 3:
        return None, (0, 0)
    return a.reshape(h, w, ch), (w, h)


def background_geo(node):
    """The Background Image as a grid of coloured cells (point Cd sampled from the image at its uv, Alpha the
    Opacity), for the pattern tool's face drawable; an empty geometry when it is off or has no image."""
    g = hou.Geometry()
    path = node.evalParm("bgimage") if node.parm("bgimage") is not None else ""
    if not node.evalParm("bgshow") or not path:
        return g
    key = (path, tuple(node.parmTuple("bgsize").eval()), tuple(node.parmTuple("bgcenter").eval()), node.evalParm("bgrotate"),
           node.evalParm("bgopacity"), node.evalParm("bgres"))
    if key in _BG:
        return _BG[key]
    w, h = node.parmTuple("bgsize").eval()
    res = int(node.evalParm("bgres"))
    nx, ny = (res, max(2, int(round(res * h / w)))) if w >= h else (max(2, int(round(res * w / h))), res)
    grid = hou.sopNodeTypeCategory().nodeVerb("grid")
    grid.setParms({"type": 1, "orient": 0, "size": hou.Vector2(w, h), "rows": ny + 1, "cols": nx + 1})
    raw = hou.Geometry()
    grid.execute(raw, [])
    P = np.frombuffer(raw.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    uv = np.c_[P[:, 0] / w + 0.5, P[:, 1] / h + 0.5, np.zeros(len(P))]
    img, (iw, ih) = _image(path)                        # rows from the bottom (Houdini's image order)
    if img is None:
        return g
    px = np.clip((uv[:, 0] * iw).astype(int), 0, iw - 1)
    py = np.clip((uv[:, 1] * ih).astype(int), 0, ih - 1)
    col = hou.Geometry()
    col.merge(raw)
    col.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
    col.setPointFloatAttribValuesFromString("Cd", np.ascontiguousarray(img[py, px, :3], dtype=np.float32).tobytes())
    a = math.radians(node.evalParm("bgrotate"))
    ca, sa = math.cos(a), math.sin(a)
    cx, cy = node.parmTuple("bgcenter").eval()
    Q = np.c_[cx + ca * P[:, 0] - sa * P[:, 1], cy + sa * P[:, 0] + ca * P[:, 1], np.full(len(P), -0.001)]
    col.setPointFloatAttribValuesFromString("P", Q.astype(np.float32).tobytes())
    if col.findPointAttrib("Alpha") is None:
        col.addAttrib(hou.attribType.Point, "Alpha", 1.0)
    col.setPointFloatAttribValuesFromString("Alpha", np.full(len(P), float(node.evalParm("bgopacity")), dtype=np.float32).tobytes())
    if len(_BG) > 8:
        _BG.clear()
    _BG[key] = col
    return col


# ==== the solver's arrays (garment_shape._gather)
def pressure_signs(patch, uv, tris, P, pairs, pressured):
    """+1 / -1 per pressurised panel: its front normal (counter-clockwise in pattern space) points out of the group of
    pressurised panels it is sewn into (from that group's centre); +1 when that cannot be told (one flat panel)."""
    patch = np.asarray(patch)
    names = sorted(pressured)
    root = {n: n for n in names}

    def find(n):
        while root[n] != n:
            n = root[n]
        return n
    for a, b in np.asarray(pairs, dtype=np.int64).reshape(-1, 2):
        pa_, pb_ = str(patch[a]), str(patch[b])
        if pa_ in root and pb_ in root and pa_ != pb_:
            ra, rb = find(pa_), find(pb_)
            if ra != rb:
                root[max(ra, rb)] = min(ra, rb)
    tri_panel = patch[tris[:, 0]] if len(tris) else np.zeros(0)
    t = uv[tris]
    ar = (t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])
    nrm = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]]) * np.where(ar < 0, -1.0, 1.0)[:, None]
    cen = P[tris].mean(axis=1)
    out = {}
    for n in names:
        grp = [m for m in names if find(m) == find(n)]
        pts = np.isin(patch, grp)
        C = P[pts].mean(axis=0)
        sel = tri_panel == n
        s = float((nrm[sel] * (cen[sel] - C)).sum())
        scale = float(np.linalg.norm(nrm[sel], axis=1).sum() * max(np.ptp(P[pts], axis=0).max(), 1e-9))
        out[n] = -1.0 if s < -1e-6 * scale else 1.0
    return out


def solver_arrays(node, extra, patch, uv, tris, P, pairs):
    """Air Pressure (tri_pressure, Pa), Hook & Loop (velcro_points [point, 1 hook / 2 loop]) of Garment Pattern's
    panels, Steam (point_steam) and Lacing (lace_points / lace_ranges / lace_params) of Garment Sim (garment_sculpt)."""
    import garment_fabric as gf
    out = {}
    panels = (extra or {}).get("panels", {})
    patch = np.asarray(patch)
    uv = np.asarray(uv, dtype=float)[:, :2]
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    P = np.asarray(P, dtype=float)
    press = {n: float(e["pressure"]) for n, e in panels.items() if float(e.get("pressure") or 0) != 0 and (patch == n).any()}
    if press and len(tris):
        sign = pressure_signs(patch, uv, tris, P, pairs, press)
        tri_panel = patch[tris[:, 0]]
        tp = np.zeros(len(tris), dtype=np.float32)
        for n, pa in press.items():
            tp[tri_panel == n] = pa * sign[n]
        out["tri_pressure"] = tp
    rows = []
    for n, e in panels.items():
        sel = np.flatnonzero(patch == n)
        for v in e.get("velcro") or ():
            got = sel if v.get("poly") is None else sel[gf.inside_polygon(uv[sel], v["poly"])]
            rows += [(int(i), 1 if v["kind"] == "hook" else 2) for i in got]
    if rows:
        r = np.array(rows, dtype=np.int64)
        _, first = np.unique(r[:, 0], return_index=True)
        out["velcro_points"] = r[np.sort(first)].astype(np.int32)
    if node is not None and node.parm("craft") is not None:
        import garment_sculpt as gsc
        out.update(gsc.solver_arrays(node, patch, uv, tris, P))
    return out
