"""Internal lines and shapes of Garment Pattern panels: Marvelous Designer's Internal Shape tool group (Internal
Polygon/Line, Internal Rectangle, Internal Ellipse, Dart) and the right mouse button edits of internal lines (Cut, Cut &
Sew, Convert to Hole / Internal Shape, Clone as Pattern / Internal Shape, Trace, Add Point to Intersection, Add
Perpendicular Internal Line, Offset as Internal Line (along Curved), Divide, Extend/Trim & Add Point, Replace as Pattern Outline,
Merge Points), Segment Darts and 2D Measurements.  The pattern tool (houdini/viewer_states/garment_pattern_edit.py)
calls these; the data model is garment_pattern.py's (a panel's "internals").

Every function works on the panels as garment_pattern.load gives them and on the id counter `nextid`: new points and
shapes take ids from it and it is returned.  Seams are returned as rows (edge a, edge b, reverse, panel a, panel b) for
garment_pattern.add_seams; Reverse follows Garment Sew: edge B is emitted the other way, so a row pairs the first
point of edge A with the last of edge B.  Lengths are metres."""
import copy
import math

import garment_pattern as gp
from garment_pattern import CORNER, CURVE, IN, OUT

TOL = 1e-4                                   # points this close (0.1 mm) are one place
DIRS = {"L": (-1.0, 0.0), "R": (1.0, 0.0), "U": (0.0, 1.0), "D": (0.0, -1.0)}
KAPPA = 0.5522847498                         # Bezier handle of a quarter ellipse


# ---- small geometry
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _len(v):
    return math.hypot(v[0], v[1])


def _unit(v):
    d = _len(v)
    return (v[0] / d, v[1] / d) if d > 1e-15 else (1.0, 0.0)


def _rot(v, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (c * v[0] - s * v[1], s * v[0] + c * v[1])


def _cross2(a, b):
    return a[0] * b[1] - a[1] * b[0]


def seg_cross(a, b, c, d):
    """Where the segments a-b and c-d cross: (t on a-b, u on c-d, point) or None (parallel or apart)."""
    r, s = _sub(b, a), _sub(d, c)
    den = _cross2(r, s)
    if abs(den) < 1e-18:
        return None
    ca = _sub(c, a)
    t, u = _cross2(ca, s) / den, _cross2(ca, r) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return t, u, (a[0] + t * r[0], a[1] + t * r[1])
    return None


def line_cross(a, da, b, db):
    """Where the line through a along da meets the line through b along db: (ta, tb, point) or None."""
    den = _cross2(da, db)
    if abs(den) < 1e-15:
        return None
    ab = _sub(b, a)
    ta, tb = _cross2(ab, db) / den, _cross2(ab, da) / den
    return ta, tb, (a[0] + ta * da[0], a[1] + ta * da[1])


def length(line):
    return sum(_len(_sub(b, a)) for a, b in zip(line, line[1:]))


def at_length(line, s):
    """(point, unit tangent) at distance s along a polyline."""
    run = 0.0
    for a, b in zip(line, line[1:]):
        step = _len(_sub(b, a))
        if step > 0 and run + step >= s - 1e-12:
            t = max(0.0, min(1.0, (s - run) / step))
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), _unit(_sub(b, a))
        run += step
    a, b = line[-2], line[-1]
    return (b[0], b[1]), _unit(_sub(b, a))


def arc_pos(line, q):
    """Distance along a polyline of its place nearest to q."""
    best, run = None, 0.0
    for a, b in zip(line, line[1:]):
        d, p = gp._seg_near(q, a, b)
        if best is None or d < best[0]:
            best = (d, run + _len(_sub(p, a)))
        run += _len(_sub(b, a))
    return best[1] if best else 0.0


def sub_line(line, rng):
    """The part of the polyline [(x, y, ...)] between fractions rng = (t0, t1) of its length (a sewn stretch)."""
    t0, t1 = rng
    if t0 <= 1e-9 and t1 >= 1 - 1e-9:
        return line
    cum = [0.0]
    for a, b in zip(line, line[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    L = cum[-1]

    def at(f):
        t = f * L
        k = 0
        while k < len(line) - 2 and cum[k + 1] < t:
            k += 1
        seg = cum[k + 1] - cum[k]
        u = (t - cum[k]) / seg if seg > 0 else 0.0
        return (line[k][0] + (line[k + 1][0] - line[k][0]) * u, line[k][1] + (line[k + 1][1] - line[k][1]) * u)
    inner = [(q[0], q[1]) for q, c in zip(line, cum) if t0 * L < c < t1 * L]
    return [at(t0)] + inner + [at(t1)]


def ring(panel):
    """The panel's outline as one closed polyline [(x, y)] (first point repeated last)."""
    out = []
    for k, run, eid, line in gp.outline(panel):
        out.extend((q[0], q[1]) for q in (line if not out else line[1:]))
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out


def inside(p, poly):
    """p is inside the closed polyline (even-odd)."""
    hit = False
    for a, b in zip(poly, poly[1:]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            hit = not hit
    return hit


def ray_hit(origin, d, polys, tmin=TOL):
    """Nearest place (t > tmin) where the ray origin + t d meets one of the polylines: (t, point, index of the
    polyline) or None."""
    far = (origin[0] + d[0] * 1e3, origin[1] + d[1] * 1e3)
    best = None
    for k, line in enumerate(polys):
        for a, b in zip(line, line[1:]):
            c = seg_cross(origin, far, a, b)
            if c is not None and c[0] * 1e3 > tmin and (best is None or c[0] < best[0] / 1e3):
                best = (c[0] * 1e3, c[2], k)
    return best


def shape_lines(shape):
    return [line for k, run, eid, line in gp.ioutline(shape)]


def shape_samples(shape):
    out = []
    for line in shape_lines(shape):
        out.extend((q[0], q[1]) for q in (line if not out else line[1:]))
    return out


def temp_shape(pts, closed=True):
    """A shape of the points (as new_shape takes them) that is on no panel: to draw or measure what a tool would make."""
    return {"sid": -1, "pts": [_pt(p[0], p[1], p[2] if len(p) > 2 else CORNER, 0, gp.handle(p, IN), gp.handle(p, OUT)) for p in pts],
            "closed": closed}


def _pt(x, y, kind=CORNER, pid=0, hin=None, hout=None):
    p = [float(x), float(y), kind, pid]
    gp.set_handle(p, IN, hin)
    gp.set_handle(p, OUT, hout)
    return p


def _reverse(pts):
    """The points the other way round: each point's handles swap."""
    out = []
    for p in reversed(pts):
        q = list(p[:4])
        gp.set_handle(q, IN, gp.handle(p, OUT))
        gp.set_handle(q, OUT, gp.handle(p, IN))
        out.append(q)
    return out


def _fresh(pts, nextid):
    """Copies of the points with new ids.  -> (points, nextid)."""
    out = []
    for p in pts:
        q = copy.deepcopy(p)
        q[3] = nextid
        nextid += 1
        out.append(q)
    return out, nextid


def _shift(pts, dx, dy):
    for p in pts:
        p[0] += dx; p[1] += dy


# ---- creating internal lines and shapes (MD's Internal Shape tool group)
def new_shape(panel, pts, nextid, closed, kind=None, hole=False, baseline=False):
    """Add an internal line (closed False) or shape to the panel: pts [(x, y) or (x, y, kind) or (x, y, kind, any,
    hin, hout)].  A closed shape is stored counter-clockwise (like an outline), so its edges and a hole's run the same
    way as a panel's.  kind: what made it (None: "polygon" or "line").  -> (shape, nextid)."""
    kind = kind or ("polygon" if closed else "line")
    pts = [_pt(p[0], p[1], p[2] if len(p) > 2 else CORNER, 0, gp.handle(p, IN), gp.handle(p, OUT)) for p in pts]
    if closed and gp.area(pts) < 0:
        pts = _reverse(pts)
        pts = pts[-1:] + pts[:-1]                          # the first point stays first
    shape = {"sid": nextid, "pts": [], "closed": bool(closed), "hole": bool(hole) and bool(closed), "baseline": bool(baseline), "kind": kind}
    nextid += 1
    for p in pts:
        p[3] = nextid
        nextid += 1
        shape["pts"].append(p)
    panel.setdefault("internals", []).append(shape)
    return shape, nextid


def remove_shape(panel, shape):
    panel["internals"] = [s for s in panel.get("internals") or () if s is not shape]
    if not panel["internals"]:
        panel.pop("internals")


def drag_box(a, b, shift, ctrl):
    """The box of a drag from a to b: Shift a square, Ctrl from the centre (MD 5.1).  -> (x0, y0, x1, y1)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if shift:
        side = max(abs(dx), abs(dy))
        dx, dy = math.copysign(side, dx), math.copysign(side, dy)
    x0, y0 = (a[0] - dx, a[1] - dy) if ctrl else a
    x1, y1 = a[0] + dx, a[1] + dy
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def rect_points(box):
    x0, y0, x1, y1 = box
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def ellipse_points(c, rx, ry):
    """An ellipse as four corners with Bezier handles (right, top, left, bottom: counter-clockwise)."""
    kx, ky = KAPPA * rx, KAPPA * ry
    cx, cy = c
    return [(cx + rx, cy, CORNER, None, (0.0, -ky), (0.0, ky)), (cx, cy + ry, CORNER, None, (kx, 0.0), (-kx, 0.0)),
            (cx - rx, cy, CORNER, None, (0.0, ky), (0.0, -ky)), (cx, cy - ry, CORNER, None, (-kx, 0.0), (kx, 0.0))]


def ellipse_circumference(rx, ry):
    """Ramanujan's second approximation."""
    h = ((rx - ry) / (rx + ry)) ** 2 if rx + ry > 0 else 0.0
    return math.pi * (rx + ry) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


def dart_points(c, wl, wr, up, down):
    """MD's Dart (internal): a diamond about c, Width (Left), Width (Right), Height (Up), Height (Down) from its centre:
    right, top, left, bottom."""
    cx, cy = c
    return [(cx + wr, cy), (cx, cy + up), (cx - wl, cy), (cx, cy - down)]


def dart_seams(panel, shape):
    """The seams that close an internal dart: at its top and its bottom tip the leg coming in is sewn to the leg going
    out, the other way round (the two widest points meet, each tip is sewn to itself).  -> rows."""
    pts = shape["pts"]
    ids = [p[3] for p in pts]
    eds = gp.iedges(shape)
    rows = []
    for tip in (max(range(len(pts)), key=lambda i: pts[i][1]), min(range(len(pts)), key=lambda i: pts[i][1])):
        into = next((e for run, e in eds if run[-1] == tip), None)
        out = next((e for run, e in eds if run[0] == tip), None)
        if into is not None and out is not None and into != out:
            rows.append((into, out, 1, panel["name"], panel["name"]))
    return rows if len(ids) >= 3 else []


def add_dart_shape(panel, c, wl, wr, up, down, nextid):
    """MD's Dart tool: a diamond hole about c whose legs are sewn (dart_seams).  -> (shape, rows, nextid)."""
    s, nextid = new_shape(panel, dart_points(c, wl, wr, up, down), nextid, True, "dart", hole=True)
    return s, dart_seams(panel, s), nextid


# ---- 2D Measurements (MD: Show / Create 2D Measurements)
def _extreme(samples, d):
    """The sample farthest in direction d (MD's To Outline: from the shape's left, right, top or bottom)."""
    return max(samples, key=lambda q: q[0] * d[0] + q[1] * d[1])


def distances(panel, samples, mode):
    """Distances from a shape, line or point (its samples) to the panel's outline, straight left, right, up and down:
    "center" from the centre of its box, "outline" from its own extreme point that way.  -> {"L" | "R" | "U" | "D":
    (distance, from, to)} (a direction with no outline there is left out)."""
    outline = [ring(panel)]
    xs, ys = [q[0] for q in samples], [q[1] for q in samples]
    c = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    out = {}
    for key, d in DIRS.items():
        o = c if mode == "center" else _extreme(samples, d)
        h = ray_hit(o, d, outline, tmin=1e-9)
        if h is not None:
            out[key] = (h[0], (o[0], o[1]), h[1])
    return out


def measurements(panel, shape):
    """The 2D Measurements a shape shows (its "meas" and "pmeas"): [(mode, direction, distance, from, to)]."""
    out = []
    for mode in ("outline", "center"):
        want = (shape.get("meas") or {}).get(mode) or ""
        if want:
            got = distances(panel, shape_samples(shape), mode)
            out += [(mode, k, got[k][0], got[k][1], got[k][2]) for k in "LRUD" if k in want and k in got]
    for pid, want in (shape.get("pmeas") or {}).items():
        p = next((q for q in shape["pts"] if q[3] == pid), None)
        if p is not None and want:
            got = distances(panel, [(p[0], p[1])], "center")
            out += [("point", k, got[k][0], got[k][1], got[k][2]) for k in "LRUD" if k in want and k in got]
    return out


def reposition(panel, samples, mode, shown, typed):
    """MD's Position fields (Left, Right, Top, Bottom; Outline or Center) of a shape's window: the shift (dx, dy) that
    gives it the distance typed (mm) in the field changed (Left before Right, Bottom before Top)."""
    def mm(t):
        return gp.number(t)
    dx = dy = 0.0
    if gp.changed(shown[0], typed[0]) and mm(typed[0]) is not None and mm(shown[0]) is not None:
        dx = (mm(typed[0]) - mm(shown[0])) / 1000
    elif gp.changed(shown[1], typed[1]) and mm(typed[1]) is not None and mm(shown[1]) is not None:
        dx = (mm(shown[1]) - mm(typed[1])) / 1000
    if gp.changed(shown[3], typed[3]) and mm(typed[3]) is not None and mm(shown[3]) is not None:
        dy = (mm(typed[3]) - mm(shown[3])) / 1000
    elif gp.changed(shown[2], typed[2]) and mm(typed[2]) is not None and mm(shown[2]) is not None:
        dy = (mm(shown[2]) - mm(typed[2])) / 1000
    return dx, dy


def position_fields(panel, samples, mode):
    """The Left, Right, Top, Bottom fields (mm text) of a shape's window."""
    d = distances(panel, samples, mode)
    return tuple("%.1f" % (d[k][0] * 1000) if k in d else "" for k in "LRUD")


def panel_at(panels, pos):
    """Index of the panel whose outline holds pos (the last drawn first), or None."""
    for pi in reversed(range(len(panels))):
        if len(panels[pi]["pts"]) >= 3 and inside(pos, ring(panels[pi])):
            return pi
    return None


# ---- Convert to Hole / Internal Shape
def set_hole(shape, on):
    """A closed internal shape becomes a hole (on) or an internal shape again.  -> False for an open line."""
    if not shape.get("closed"):
        return False
    shape["hole"] = bool(on)
    if shape.get("baseline"):
        shape["baseline"] = False
    return True


# ---- Clone as Pattern / Clone as Pattern (With Sewing) / Clone as Internal Shape
def clone_as_pattern(panels, panel, shape, at, nextid, sew=False):
    """A new panel of the closed internal shape's shape, its centre at `at`.  With sewing: each edge of the shape is
    sewn to the same edge of the new panel (both run the same way: not reversed), except edges of no length.
    -> (new panel, rows, nextid)."""
    if not shape.get("closed") or len(shape["pts"]) < 3:
        raise ValueError("Clone as Pattern needs a closed internal shape")
    c = gp.centre(shape_samples(shape))
    pts = copy.deepcopy(shape["pts"])
    _shift(pts, at[0] - c[0], at[1] - c[1])
    first = nextid
    nextid = gp.add_panel(panels, nextid, [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in pts], panel["name"] + "_clone")
    new = panels[-1]
    for key in gp.PANEL_PROPS + ("fabric",):
        if panel.get(key):
            new[key] = panel[key]
    rows = []
    if sew:
        newid = {p[3]: first + i for i, p in enumerate(shape["pts"])}
        for run, eid in gp.iedges(shape):
            ln = length(gp.curve([shape["pts"][i] for i in run]))
            if ln > TOL and gp.run_of(new, newid[eid]) is not None:
                rows.append((eid, newid[eid], 0, panel["name"], new["name"]))
    return new, rows, nextid


def clone_as_internal(panels, src, target, at, nextid):
    """The outline of panel `src` as a closed internal shape of panel `target`, its centre at `at`.  -> (shape, nextid)."""
    pts = copy.deepcopy(src["pts"])
    c = gp.centre(ring(src))
    _shift(pts, at[0] - c[0], at[1] - c[1])
    return new_shape(target, [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in pts], nextid, True, "clone")


# ---- inserting points on internal lines
def insert_on_line(shape, eid, q, kind, pid):
    """A new point (kind, id pid) on the internal edge `eid` at its place nearest to q (a Bezier span keeps its shape).
    -> the new point, or None when the shape has no such edge."""
    run = next((r for r, e in gp.iedges(shape) if e == eid), None)
    if run is None:
        return None
    line = gp.curve([shape["pts"][i] for i in run], 48)
    j = min(range(len(line) - 1), key=lambda j: gp._seg_near(q, line[j], line[j + 1])[0])
    new = gp.split(shape, run, line[j][2], gp._seg_near(q, line[j], line[j + 1])[1], kind, pid)
    if not shape.get("closed") and new is shape["pts"][-1]:   # split() inserts after the span: never past the line's end
        shape["pts"].insert(len(shape["pts"]) - 1, shape["pts"].pop())
    return new


def _existing(pts, q):
    return next((p for p in pts if _len(_sub(p, q)) <= TOL), None)


def point_on_edge(panels, eid, q, nextid):
    """A corner on edge `eid` (outline or internal) at q, or the point already there.  -> (point id, nextid)."""
    o = gp.edge_owner(panels, eid)
    if o is None:
        return None, nextid
    panel, shape, run = o
    host = shape if shape is not None else panel
    near = _existing([host["pts"][i] for i in run], q)
    if near is not None:
        near[2] = CORNER
        return near[3], nextid
    if shape is None:
        gp.insert_at(panel, eid, q, CORNER, nextid)
    else:
        insert_on_line(shape, eid, q, CORNER, nextid)
    return nextid, nextid + 1


def all_lines(panel, baselines=True):
    """Every edge of the panel as (edge id, shape or None, polyline): the outline's, then the internal lines'."""
    out = [(eid, None, line) for k, run, eid, line in gp.outline(panel)]
    for s in panel.get("internals") or ():
        if baselines or not s.get("baseline"):
            out += [(eid, s, line) for k, run, eid, line in gp.ioutline(s)]
    return out


# ---- Add Point to Intersection
def intersections(panels, eids, selected_only=False):
    """Where the edges `eids` cross the other lines of their panel (selected_only: only each other), not at their own
    ends.  -> [(edge id, (x, y))]."""
    eids = set(eids)
    found = []
    for panel in panels:
        lines = all_lines(panel)
        mine = [l for l in lines if l[0] in eids]
        for eid, s, line in mine:
            ends = (line[0], line[-1])
            for oid, os_, other in lines:
                if oid == eid or (selected_only and oid not in eids):
                    continue
                for a, b in zip(line, line[1:]):
                    for c, d in zip(other, other[1:]):
                        x = seg_cross(a, b, c, d)
                        if x is None or any(_len(_sub(x[2], e)) <= TOL for e in ends):
                            continue
                        if not any(f[0] == eid and _len(_sub(f[1], x[2])) <= TOL for f in found):
                            found.append((eid, x[2]))
    return found


def add_points_at_intersections(panels, eids, nextid, selected_only=False):
    """MD's Add Point > to Intersection (selected_only: to Intersection (Selected)): a corner on each of the edges
    `eids` where it crosses another line.  -> (new point ids, nextid)."""
    new = []
    family = {e: {e} for e in eids}                       # an edge split goes on as the edges of its new points
    for eid, q in intersections(panels, eids, selected_only):
        best = None
        for e in family[eid]:
            o = gp.edge_owner(panels, e)
            if o is None:
                continue
            host = o[1] if o[1] is not None else o[0]
            line = gp.curve([host["pts"][i] for i in o[2]], 48)
            d = min(gp._seg_near(q, a, b)[0] for a, b in zip(line, line[1:]))
            if best is None or d < best[0]:
                best = (d, e)
        if best is None:
            continue
        pid, nextid = point_on_edge(panels, best[1], q, nextid)
        if pid is not None and pid not in new:
            new.append(pid)
            family[eid].add(pid)
    return new, nextid


# ---- Add Perpendicular Internal Line
def _direction_at(host, i, closed, incoming=False):
    """Direction of the line leaving point i of an outline or a line (incoming: of the line arriving at it), from its
    drawn curve."""
    for k, run, eid, line in (gp.outline(host) if closed and "name" in host else gp.ioutline(host)):
        if not incoming and run[0] == i and len(line) > 1:
            return _unit(_sub(line[1], line[0]))
        if incoming and run[-1] == i and len(line) > 1:
            return _unit(_sub(line[-1], line[-2]))
    for k, run, eid, line in (gp.outline(host) if "name" in host else gp.ioutline(host)):   # a point inside an edge (curve point)
        if i in run[1:-1]:
            s = arc_pos(line, host["pts"][i])
            return at_length(line, s)[1]
    return None


def perpendicular(panel, base, base_dir, angle, size, extend, reverse, nextid):
    """An internal line from `base` at `angle` degrees (counter-clockwise) from base_dir, `size` long, or (extend) to
    the outline.  -> (shape, nextid)."""
    d = _rot(base_dir, math.radians(angle))
    if reverse:
        d = (-d[0], -d[1])
    if extend:
        h = ray_hit(base, d, [ring(panel)])
        if h is not None:
            size = h[0]
    if size <= TOL:
        raise ValueError("the line has no length")
    return new_shape(panel, [(base[0], base[1]), (base[0] + d[0] * size, base[1] + d[1] * size)], nextid, False, "perpendicular")


def perp_from_point(panels, pid, axis, angle, size, extend, opposite, reverse, nextid):
    """MD's Add Perpendicular Internal Line from a point of an outline or an internal line: the angle from the
    2D window's X or Y axis, or (local) from the segment leaving the point (opposite: the one arriving at it), 90
    degrees: perpendicular, toward the inside of an outline.  -> (shape, nextid)."""
    o = gp.owner(panels, pid)
    if o is None:
        raise ValueError("no point %d" % pid)
    panel, shape, i = o
    host = shape if shape is not None else panel
    p = host["pts"][i]
    if axis == "x":
        base_dir = (1.0, 0.0)
    elif axis == "y":
        base_dir = (0.0, 1.0)
    else:
        base_dir = _direction_at(host, i, shape is None, incoming=opposite)
        if base_dir is None:                                # the end of a line has one segment only
            base_dir = _direction_at(host, i, shape is None, incoming=not opposite)
        if base_dir is None:
            raise ValueError("the point has no segment")
    return perpendicular(panel, (p[0], p[1]), base_dir, angle, size, extend, reverse, nextid)


def perp_from_segment(panels, eid, angle, size, dist, extend, reverse, nextid):
    """MD's Add Perpendicular Internal Line from a segment: from the place `dist` along it (None: its middle), at
    `angle` from its direction there.  -> (shape, nextid)."""
    o = gp.edge_owner(panels, eid)
    if o is None:
        raise ValueError("no segment %d" % eid)
    panel, shape, run = o
    host = shape if shape is not None else panel
    line = gp.curve([host["pts"][i] for i in run], 48)
    L = length(line)
    base, tan = at_length(line, L / 2 if dist is None else max(0.0, min(L, dist)))
    return perpendicular(panel, base, tan, angle, size, extend, reverse, nextid)


# ---- Offset as Internal Line
def _chain(panel, eids):
    """The edges `eids` of a panel (outline or one internal line) in order as [(control points)], and whether they
    are the whole closed outline or shape."""
    outline_ids = [e for run, e in gp.edges(panel)]
    if all(e in outline_ids for e in eids):
        chains = gp.chains(panel, set(eids))
        ch = max(chains, key=len)
        whole = len(ch) == len(outline_ids)
        return [[panel["pts"][i] for i in gp.run_of(panel, e)] for e in ch], whole, None
    for s in panel.get("internals") or ():
        eds = gp.iedges(s)
        ids = [e for run, e in eds]
        if all(e in ids for e in eids):
            runs = [[s["pts"][i] for i in run] for run, e in eds if e in eids]
            return runs, bool(s.get("closed")) and len(runs) == len(eds), s
    raise ValueError("the segments are not on one line")


def _offset_runs(runs, dist, closed=False):
    """The control points of the line `dist` to the left of the chain of edges `runs` (each the control points of an
    edge, the last point of one the first of the next): every control point moved along the normal there (at a
    corner the miter of its two edges), a Bezier span with a curve point in its middle (its handles are not moved).
    closed: the chain goes all round (its last point is its first, given once)."""
    lines = [gp.curve(ctrl) for ctrl in runs]
    nr = len(runs)
    out = []
    for r, ctrl in enumerate(runs):
        line, L = lines[r], length(lines[r])
        part = []
        for m, p in enumerate(ctrl):
            if m == len(ctrl) - 1 and (r + 1 < nr or closed):
                continue                                   # a corner shared with the next edge: with that edge
            if 0 < m < len(ctrl) - 1:
                s = arc_pos(line, p)
                ta = at_length(line, max(0.0, s - 1e-6))[1]
                tb = at_length(line, min(L, s + 1e-6))[1]
            elif m == 0:
                tb = at_length(line, 0.0)[1]
                prev = r - 1 if r > 0 else (nr - 1 if closed else None)
                ta = at_length(lines[prev], length(lines[prev]))[1] if prev is not None else tb
            else:                                          # the open chain's last point
                ta = tb = at_length(line, L)[1]
            n1, n2 = (-ta[1], ta[0]), (-tb[1], tb[0])
            n = _unit((n1[0] + n2[0], n1[1] + n2[1]))
            k = dist / max(n[0] * n1[0] + n[1] * n1[1], 0.3)  # the miter, not past 3.3 times the distance
            part.append([p[0] + n[0] * k, p[1] + n[1] * k, p[2] if 0 < m < len(ctrl) - 1 else CORNER, 0])
        for s_ in reversed(range(len(ctrl) - 1)):          # a Bezier span: a curve point in its middle
            if gp.handle(ctrl[s_], OUT) or gp.handle(ctrl[s_ + 1], IN):
                B = gp.bezier(ctrl, s_)
                mid = gp.bezier_at(B, 0.5)
                tan = _unit(_sub(gp.bezier_at(B, 0.51), gp.bezier_at(B, 0.49)))
                part.insert(s_ + 1, [mid[0] - tan[1] * dist, mid[1] + tan[0] * dist, CURVE, 0])
        out += part
    return out


def extend_ends(pts, targets, start=True, end=True):
    """The ends of an open line go along their last segment to the nearest of the polylines `targets` ahead (or back
    to where the line crosses one)."""
    for at_end in (False, True):
        if (at_end and not end) or (not at_end and not start) or len(pts) < 2:
            continue
        p, q = (pts[-2], pts[-1]) if at_end else (pts[1], pts[0])
        d = _unit(_sub(q, p))
        h = ray_hit((p[0], p[1]), d, targets, tmin=TOL)
        if h is not None:
            q[0], q[1] = h[1]
    return pts


def offset_lines(panels, eids, count, dists, nextid, reverse=False, both=False, extend=None, offset_from="previous"):
    """MD's Offset as Internal Line: `count` internal lines at the distances `dists` (one value: every line that much
    further; several (Individual): each line's own, from the previous line or (offset_from "selected") from the
    selected one) to the inside of the selected outline segments (to the left of an internal line), Reverse Direction
    to the other side, Both Sides to both.  extend: "outline" or "internal": the ends go to the pattern outline or the
    nearest internal line.  The whole outline (or closed shape) gives closed shapes.  -> (shapes, nextid)."""
    panel = next(p for p in panels if any(gp.edge_owner([p], e) for e in eids))
    runs, whole, src = _chain(panel, eids)
    if len(dists) == 1:
        offs = [dists[0] * (k + 1) for k in range(count)]
    else:
        offs = list(dists[:count]) if offset_from == "selected" else [sum(dists[:k + 1]) for k in range(min(count, len(dists)))]
    signs = [-1.0, 1.0] if both else [-1.0 if reverse else 1.0]
    made = []
    for sign in signs:
        for d in offs:
            pts = _offset_runs(runs, d * sign, closed=whole)
            if extend and not whole:
                targets = [ring(panel)] if extend == "outline" else [l for e, s, l in all_lines(panel) if s is not None and s is not src]
                extend_ends(pts, targets)
            s, nextid = new_shape(panel, [tuple(p[:3]) for p in pts], nextid, whole, "offset")
            made.append(s)
    return made, nextid


def _side_lines(panels, eids):
    """The selected segments of one panel grouped into lines: neighbouring outline edges are one line (in outline
    order), neighbouring edges of one internal line are one line; the lines in the order of their first edge in
    `eids`.  -> (panel, [(on outline, [(x, y)])])."""
    o = gp.edge_owner(panels, eids[0])
    if o is None:
        raise ValueError("no segment %d" % eids[0])
    panel = o[0]
    if any(gp.edge_owner([panel], e) is None for e in eids):
        raise ValueError("the segments have to be on one panel")

    def joined(runs, host):
        line = []
        for run in runs:
            seg = [(q[0], q[1]) for q in gp.curve([host["pts"][i] for i in run], 48)]
            line += seg if not line else seg[1:]
        return line
    sides = []
    on = [e for e in eids if gp.run_of(panel, e) is not None]
    for ch in (gp.chains(panel, set(on)) if on else []):
        sides.append((ch, True, joined([gp.run_of(panel, e) for e in ch], panel)))
    for shape in panel.get("internals") or ():
        eds = gp.iedges(shape)
        cur, ids = [], []
        for run, e in eds + [(None, None)]:
            if e is not None and e in eids:
                cur.append(run)
                ids.append(e)
            elif cur:
                sides.append((ids, False, joined(cur, shape)))
                cur, ids = [], []
    sides.sort(key=lambda side: min(eids.index(e) for e in side[0]))
    return panel, [side[1:] for side in sides]


def _ring_arc(R, s0, s1):
    """The stretch of the closed polyline R (first point repeated last) from arc length s0 forward to s1 (wrapping)."""
    T = length(R)
    s1 = s1 if s1 > s0 else s1 + T
    out = [at_length(R, s0)[0]]
    for lap in (0.0, T):
        run = 0.0
        for a, b in zip(R, R[1:]):
            run += _len(_sub(b, a))
            if s0 + TOL < run + lap < s1 - TOL:
                out.append((b[0], b[1]))
    out.append(at_length(R, s1 - T if s1 > T else s1)[0])
    return out


def _frac(line, f):
    return at_length(line, max(0.0, min(1.0, f)) * length(line))


def offset_along(panels, eids, count, offset, edge_dist, nextid, reverse=False, opposite=False, straight=False, perpendicular=False):
    """MD's Offset as Internal Line along Curved: `count` internal lines across the panel between two selected lines
    (outline segments, Shift for several, or internal lines) A and B, `offset` apart, the first `edge_dist` from the
    start of A (Reverse Direction: from its end; Opposite Segment: measured along B).  A line runs from A to the place
    at the same fraction of B; it bends like the outline on either side between A and B (a Coons blend of the four
    sides; the sides are straight for internal lines), or is straight (Straight Line), or leaves A at a right angle up
    to B (Perpendicular Direction).  -> (shapes, nextid)."""
    panel, sides = _side_lines(panels, list(eids))
    if len(sides) != 2:
        raise ValueError("select the two lines (outline segments or internal lines) the lines go between, not %d" % len(sides))
    (a_out, A), (b_out, B) = sides
    if a_out and b_out:                                    # both on the outline: B runs back along the ring, its sides are the outline between
        Bp = B[::-1]
        R = ring(panel)
        T = length(R)
        L = _ring_arc(R, arc_pos(R, B[-1]), arc_pos(R, A[0]))[::-1]   # from A's start to B's end
        Rt = _ring_arc(R, arc_pos(R, A[-1]), arc_pos(R, B[0]))         # from A's end to B's start
        if length(L) > T - TOL or length(Rt) > T - TOL:
            raise ValueError("the two segments touch")
    else:
        Bp = B if _len(_sub(A[0], B[0])) + _len(_sub(A[-1], B[-1])) <= _len(_sub(A[0], B[-1])) + _len(_sub(A[-1], B[0])) else B[::-1]
        L, Rt = [A[0], Bp[0]], [A[-1], Bp[-1]]
    ref = Bp if opposite else A
    span = length(ref)
    a0, a1, b0, b1 = A[0], A[-1], Bp[0], Bp[-1]
    made = []
    for k in range(int(count)):
        sk = edge_dist + k * offset
        if not (TOL < sk < span - TOL):
            continue
        t = 1.0 - sk / span if reverse else sk / span
        pa, tan = _frac(A, t)
        pb = _frac(Bp, t)[0]
        if perpendicular:
            n = (-tan[1], tan[0])
            if n[0] * (pb[0] - pa[0]) + n[1] * (pb[1] - pa[1]) < 0:
                n = (-n[0], -n[1])
            h = ray_hit(pa, n, [Bp], tmin=TOL)
            if h is None:
                continue
            pts = [(pa[0], pa[1], CORNER), (h[1][0], h[1][1], CORNER)]
        elif straight:
            pts = [(pa[0], pa[1], CORNER), (pb[0], pb[1], CORNER)]
        else:
            pts = []
            for u in (0.0, 0.25, 0.5, 0.75, 1.0):
                lu, ru = _frac(L, u)[0], _frac(Rt, u)[0]
                q = [(1 - u) * pa[c] + u * pb[c] + (1 - t) * lu[c] + t * ru[c]
                     - ((1 - t) * (1 - u) * a0[c] + t * (1 - u) * a1[c] + (1 - t) * u * b0[c] + t * u * b1[c]) for c in (0, 1)]
                pts.append((q[0], q[1], CURVE))
            pts[0], pts[-1] = (pa[0], pa[1], CORNER), (pb[0], pb[1], CORNER)
            if all(abs(_cross2(_sub(q[:2], pa), _sub(pb, pa))) < 1e-10 for q in pts[1:-1]):
                pts = [pts[0], pts[-1]]
        shape, nextid = new_shape(panel, pts, nextid, False, "line")
        made.append(shape)
    if not made:
        raise ValueError("no line fits: Distance to Segment Edge and Offset go past the segment")
    return made, nextid


# ---- Divide Internal Lines
def divide_point(panels, pid, nextid):
    """MD's Divide Internal Point: the internal line or shape is cut open at the point (a shape becomes a line that
    starts and ends there; a line becomes two).  -> (True when divided, nextid)."""
    o = gp.owner(panels, pid)
    if o is None or o[1] is None:
        return False, nextid
    panel, shape, i = o
    pts = shape["pts"]
    if shape.get("closed"):
        end = copy.deepcopy(pts[i])
        end[3] = nextid
        nextid += 1
        shape["pts"] = pts[i:] + pts[:i] + [end]
        shape["pts"][0][2] = end[2] = CORNER
        shape["closed"] = False
        shape["hole"] = False
        return True, nextid
    if i in (0, len(pts) - 1):
        return False, nextid
    after = [copy.deepcopy(pts[i])] + pts[i + 1:]
    after[0][3] = nextid
    nextid += 1
    shape["pts"] = pts[:i + 1]
    shape["pts"][-1][2] = after[0][2] = CORNER
    s, nextid = new_shape(panel, [], nextid, False, shape.get("kind", "line"), baseline=shape.get("baseline"))
    s["pts"] = after
    return True, nextid


def divide_line(panels, eid, nextid):
    """MD's Divide Internal Line: the internal segment `eid` is taken off its line or shape as a line of its own (a
    shape is left as a line round the rest of it, a line as the parts before and after the segment).  The places the
    segment shared get a point on each side.  -> (True when divided, nextid)."""
    o = gp.edge_owner(panels, eid)
    if o is None or o[1] is None:
        return False, nextid
    panel, shape, run = o
    if len(gp.iedges(shape)) < 2:
        return False, nextid
    pts = shape["pts"]
    seg = [pts[i] for i in run]
    head, nextid = _fresh(seg[:1], nextid)
    last, nextid = _fresh(seg[-1:], nextid)
    alone = head + seg[1:-1] + last
    if shape.get("closed"):
        n = len(pts)
        i, j = run[0], run[-1]
        shape["pts"] = [pts[(j + t) % n] for t in range(((i - j) % n) + 1)]   # from the segment's end round to its start
        shape["closed"], shape["hole"] = False, False
    else:
        before, after = pts[:run[0] + 1], pts[run[-1]:]
        shape["pts"] = before if len(before) >= 2 else after
        if len(before) >= 2 and len(after) >= 2:
            rest, nextid = new_shape(panel, [], nextid, False, shape.get("kind", "line"), baseline=shape.get("baseline"))
            rest["pts"] = after
    for p in (alone[0], alone[-1]):
        p[2] = CORNER
    s, nextid = new_shape(panel, [], nextid, False, shape.get("kind", "line"), baseline=shape.get("baseline"))
    s["pts"] = alone
    return True, nextid


# ---- Extend/Trim & Add Point to Pattern Outline or Internal Line
def extend_trim(panels, pid, target, nextid):
    """MD's Extend/Trim & Add Point: the end `pid` of an open internal line goes along its last segment to the first
    place where it meets the pattern outline (target "outline") or another internal line ("internal") - further out
    (extend) or back (trim) - and a point is added to that line there.  -> (id of the point added, nextid)."""
    o = gp.owner(panels, pid)
    if o is None or o[1] is None or o[1].get("closed"):
        raise ValueError("pick an end of an internal line")
    panel, shape, i = o
    pts = shape["pts"]
    if i not in (0, len(pts) - 1):
        raise ValueError("pick an end of an internal line")
    samples = shape_samples(shape)
    p0, q = (samples[-2], samples[-1]) if i == len(pts) - 1 else (samples[1], samples[0])
    d = _unit(_sub(q, p0))
    if target == "outline":
        cands = [(eid, line) for k, run, eid, line in gp.outline(panel)]
    else:
        cands = [(eid, line) for eid, s, line in all_lines(panel, baselines=False) if s is not None and s is not shape]
    h = ray_hit((p0[0], p0[1]), d, [l for e, l in cands], tmin=TOL)
    if h is None:
        raise ValueError("nothing to meet that way")
    pts[i][0], pts[i][1] = h[1]
    return point_on_edge(panels, cands[h[2]][0], h[1], nextid)


# ---- Replace as Pattern Outline
def replace_outline(panels, panel, shape, eid, nextid):
    """MD's Replace as Pattern Outline: the open internal line (its ends on the outline) takes the place of the part of
    the outline between its ends that holds the selected outline segment `eid`; that part stays as a reference line
    (baseline).  -> nextid."""
    if shape.get("closed") or len(shape["pts"]) < 2:
        raise ValueError("Replace as Pattern Outline needs an open internal line")
    run = gp.run_of(panel, eid)
    if run is None:
        raise ValueError("pick a segment of the outline")
    mark = gp.along(gp.curve([panel["pts"][i] for i in run], 48), 0.5)   # the selected segment's middle: its side
    ends = []
    for p in (shape["pts"][0], shape["pts"][-1]):
        hit = None
        for k, run, e, line in gp.outline(panel):
            d = min(gp._seg_near(p, a, b)[0] for a, b in zip(line, line[1:]))
            if d <= 2 * TOL and (hit is None or d < hit[0]):
                hit = (d, e)
        if hit is None:
            raise ValueError("the ends of the internal line have to lie on the outline")
        pid, nextid = point_on_edge(panels, hit[1], (p[0], p[1]), nextid)
        ends.append(pid)
    ids = [p[3] for p in panel["pts"]]
    ia, ib = ids.index(ends[0]), ids.index(ends[1])
    n = len(ids)
    arc1 = [(ia + t) % n for t in range(((ib - ia) % n) + 1)]   # a forward to b
    arc2 = [(ib + t) % n for t in range(((ia - ib) % n) + 1)]   # b forward to a
    run = gp.run_of(panel, _edge_at(panel, mark))
    gone = arc1 if all(i in arc1 for i in run) else arc2
    pts = panel["pts"]
    old = copy.deepcopy([pts[i] for i in gone])
    inner = copy.deepcopy(shape["pts"][1:-1])
    if gone is arc1:                                      # keep b .. a, then the line from a to b
        keep = [pts[i] for i in arc2]
        new = keep + inner
        a_pt, b_pt = keep[-1], keep[0]
        gp.set_handle(a_pt, OUT, gp.handle(shape["pts"][0], OUT))
        gp.set_handle(b_pt, IN, gp.handle(shape["pts"][-1], IN))
    else:                                                 # keep a .. b, then the line back from b to a
        keep = [pts[i] for i in arc1]
        rev = _reverse(shape["pts"])
        inner = copy.deepcopy(rev[1:-1])
        new = keep + inner
        b_pt, a_pt = keep[-1], keep[0]
        gp.set_handle(b_pt, OUT, gp.handle(rev[0], OUT))
        gp.set_handle(a_pt, IN, gp.handle(rev[-1], IN))
    panel["pts"] = new
    if gp.area(new) < 0:
        panel["pts"] = _reverse(new)
    remove_shape(panel, shape)
    base, nextid = _fresh(old[:1], nextid)
    last, nextid = _fresh(old[-1:], nextid)
    s, nextid = new_shape(panel, [], nextid, False, "outline", baseline=True)
    s["pts"] = base + old[1:-1] + last
    return nextid


# ---- Merge Points on Internal Lines
def _ends(panels, pid):
    o = gp.owner(panels, pid)
    if o is None or o[1] is None or o[1].get("closed") or o[2] not in (0, len(o[1]["pts"]) - 1):
        raise ValueError("pick open ends of internal lines")
    return o


def join_ends(panels, a, b):
    """The open ends a and b (one place) become one point (a's): their lines become one, or a line its own two ends
    joins into a closed shape."""
    pa, sa, ia = _ends(panels, a)
    pb, sb, ib = _ends(panels, b)
    if pa is not pb:
        raise ValueError("the points are on different panels")
    if sa is sb:
        pts = sa["pts"]
        if len(pts) < 3:
            raise ValueError("a line of two points can not be closed")
        keep = pts[ia]
        sa["pts"] = [p for p in pts if p[3] != b]
        sa["closed"] = True
        if gp.area(sa["pts"]) < 0:
            sa["pts"] = _reverse(sa["pts"])
        return
    first = sa["pts"] if ia == len(sa["pts"]) - 1 else _reverse(sa["pts"])
    second = sb["pts"] if ib == 0 else _reverse(sb["pts"])
    gp.set_handle(first[-1], OUT, gp.handle(second[0], OUT))
    sa["pts"] = first + second[1:]
    remove_shape(pb, sb)


def merge_points(panels, a, b, how):
    """MD's Merge Points on Internal Lines for the open ends a and b: "overlap" Join Overlapping Points (they lie on
    one place), "point" Merge to Point (b goes to a), "average" Merge to Average, "intersect" Intersect & Merge (both
    lines go on or back along their last segments to where they meet)."""
    pa, sa, ia = _ends(panels, a)
    pb, sb, ib = _ends(panels, b)
    A, B = sa["pts"][ia], sb["pts"][ib]
    if how == "overlap":
        if _len(_sub(A, B)) > 10 * TOL:
            raise ValueError("the points do not overlap")
        B[0], B[1] = A[0], A[1]
    elif how == "point":
        B[0], B[1] = A[0], A[1]
    elif how == "average":
        m = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
        A[0], A[1] = m
        B[0], B[1] = m
    elif how == "intersect":
        def end_dir(s, i):
            sm = shape_samples(s)
            return (sm[-2], sm[-1]) if i == len(s["pts"]) - 1 else (sm[1], sm[0])
        p0, p1 = end_dir(sa, ia)
        q0, q1 = end_dir(sb, ib)
        x = line_cross(p0, _sub(p1, p0), q0, _sub(q1, q0))
        if x is None:
            raise ValueError("the lines are parallel")
        A[0], A[1] = x[2]
        B[0], B[1] = x[2]
    else:
        raise ValueError(how)
    join_ends(panels, a, b)


# ---- Trace (MD: Trace as a Pattern / an Internal Shape / Internal Lines/Shapes)
def insert_nearest(shape, q, kind, pid):
    """A point (kind, id pid) on the internal edge of `shape` nearest q.  -> the point."""
    eid = min(gp.ioutline(shape), key=lambda o: min(gp._seg_near(q, a, b)[0] for a, b in zip(o[3], o[3][1:])))[2]
    return insert_on_line(shape, eid, q, kind, pid)


def _pieces(shapes):
    """The lines of the shapes cut where they cross or meet each other: [control points of a piece] (a closed shape
    that meets nothing is one piece that ends where it starts)."""
    work = [copy.deepcopy(s) for s in shapes]
    tmp = 10 ** 9                                          # ids of the points put in (never stored)
    cross = []
    for i, si in enumerate(work):
        for sj in work[i + 1:]:
            smi, smj = shape_samples(si), shape_samples(sj)
            for a, b in zip(smi, smi[1:]):
                for c, d in zip(smj, smj[1:]):
                    x = seg_cross(a, b, c, d)
                    if x is not None and not any(_len(_sub(x[2], q)) <= TOL for q in cross):
                        cross.append(x[2])
    for q in cross:
        for s in work:
            sm = shape_samples(s)
            if _existing(s["pts"], q) is None and min(gp._seg_near(q, a, b)[0] for a, b in zip(sm, sm[1:])) <= TOL:
                insert_nearest(s, q, CORNER, tmp)
                tmp += 1
    junction = list(cross)
    for s in work:                                         # points that lie on another line's point
        for p in s["pts"]:
            if any(t is not s and _existing(t["pts"], p) is not None for t in work):
                junction.append((p[0], p[1]))

    def at_junction(p):
        return any(_len(_sub(p, j)) <= TOL for j in junction)
    pieces = []
    for s in work:
        pts = s["pts"]
        if s.get("closed"):
            k = next((i for i, p in enumerate(pts) if at_junction(p)), 0)
            pts = pts[k:] + pts[:k]
            pts = pts + [copy.deepcopy(pts[0])]
        cur = [pts[0]]
        for p in pts[1:]:
            cur.append(p)
            if at_junction(p) and p is not pts[-1]:
                pieces.append(cur)
                cur = [p]
        if len(cur) > 1:
            pieces.append(cur)
    return pieces


def trace_loop(shapes):
    """The closed outline the selected lines make: one closed shape as it is; lines that cross or meet are cut where
    they do and what hangs off is dropped; lines that do not close are joined end to end.  -> control points."""
    if len(shapes) == 1 and shapes[0].get("closed"):
        return copy.deepcopy(shapes[0]["pts"])
    pieces = _pieces(shapes)

    def key(p):
        return (round(p[0] / (5 * TOL)), round(p[1] / (5 * TOL)))
    while True:                                            # drop what hangs off (a node with one piece)
        deg = {}
        for pc in pieces:
            for k in (key(pc[0]), key(pc[-1])):
                deg[k] = deg.get(k, 0) + 1
        keep = [pc for pc in pieces if deg[key(pc[0])] > 1 and deg[key(pc[-1])] > 1]
        if len(keep) == len(pieces):
            break
        pieces = keep
    if pieces:
        loop, used = list(pieces[0]), {0}
        while key(loop[-1]) != key(loop[0]):
            nxt = next(((k, pc) for k, pc in enumerate(pieces) if k not in used and key(pc[0]) == key(loop[-1])), None)
            if nxt is None:
                nxt = next(((k, _reverse(pc)) for k, pc in enumerate(pieces) if k not in used and key(pc[-1]) == key(loop[-1])), None)
            if nxt is None:
                break
            used.add(nxt[0])
            loop += nxt[1][1:]
        if len(loop) > 3 and key(loop[-1]) == key(loop[0]):
            return [copy.deepcopy(p) for p in loop[:-1]]
    # open lines: end to end, nearest end next
    rest = [copy.deepcopy(s["pts"]) for s in shapes]
    loop = rest.pop(0)
    while rest:
        k, rev = min(((k, r) for k in range(len(rest)) for r in (False, True)),
                     key=lambda kr: _len(_sub(rest[kr[0]][-1 if kr[1] else 0], loop[-1])))
        nxt = rest.pop(k)
        nxt = _reverse(nxt) if rev else nxt
        loop += nxt[1:] if _len(_sub(nxt[0], loop[-1])) <= 5 * TOL else nxt
    if _len(_sub(loop[0], loop[-1])) <= 5 * TOL:
        loop = loop[:-1]
    return loop


def trace(panels, panel, shapes, mode, nextid):
    """MD's Trace of the selected baselines / internal lines: "pattern" Trace as a Pattern (a new panel in place, with
    the internal lines and baselines that lie inside it), "shape" Trace as an Internal Shape, "lines" Trace as Internal
    Lines/Shapes (each as it is, a baseline becomes an internal line).  -> (what was made, nextid)."""
    if mode == "lines":
        made = []
        for s in shapes:
            new, nextid = new_shape(panel, [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in s["pts"]], nextid,
                                    s.get("closed"), "trace")
            made.append(new)
        return made, nextid
    loop = trace_loop(shapes)
    if len(loop) < 3:
        raise ValueError("the lines do not make an outline")
    flat = [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in loop]
    if mode == "shape":
        return new_shape(panel, flat, nextid, True, "trace")
    nextid = gp.add_panel(panels, nextid, flat, panel["name"] + "_trace")
    new = panels[-1]
    poly = ring(new)
    sel = {id(s) for s in shapes}
    for s in panel.get("internals") or ():
        if id(s) in sel or not all(inside((p[0], p[1]), poly) for p in s["pts"]):
            continue
        c, nextid = new_shape(new, [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in s["pts"]], nextid,
                              s.get("closed"), s.get("kind", "line"), s.get("hole"), s.get("baseline"))
    return new, nextid


# ---- Cut / Cut & Sew
def _crossings(panel, shape):
    """Where an internal line crosses its panel's outline: [(distance along the line, (x, y), outline edge id, line
    edge id)] in order along the line."""
    out, run_s = [], 0.0
    olines = gp.outline(panel)
    for k, r, leid, line in gp.ioutline(shape):
        for a, b in zip(line, line[1:]):
            for ok, orun, oeid, oline in olines:
                for c, d in zip(oline, oline[1:]):
                    x = seg_cross(a, b, c, d)
                    if x is not None:
                        s = run_s + x[0] * _len(_sub(b, a))
                        if not any(abs(s - o[0]) < TOL for o in out):
                            out.append((s, x[2], oeid, leid))
            run_s += _len(_sub(b, a))
    return sorted(out, key=lambda o: o[0])


def _extended(shape, by=2 * TOL):
    """A copy of an open line with its ends pushed out by `by` along its end segments (an end on the outline then
    crosses it)."""
    s = copy.deepcopy(shape)
    pts, sm = s["pts"], shape_samples(shape)
    for i, (p, q) in ((0, (sm[1], sm[0])), (len(pts) - 1, (sm[-2], sm[-1]))):
        d = _unit(_sub(q, p))
        pts[i][0] += d[0] * by; pts[i][1] += d[1] * by
    return s


def _split_panel(panels, panel, path, nextid):
    """Cut `panel` along `path` (control points from a place on the outline to another, the ends' ids those of
    corners on the outline).  The panel keeps the part after the first end (outline from a to b, then back along
    the path); a new panel takes the rest (its outline points keep their ids, the two ends and the path's points get
    new ones).  -> (new panel, rows of Cut & Sew, nextid)."""
    pts = panel["pts"]
    ids = [p[3] for p in pts]
    a, b = path[0][3], path[-1][3]
    ia, ib = ids.index(a), ids.index(b)
    n = len(pts)
    arc1 = [pts[(ia + t) % n] for t in range(((ib - ia) % n) + 1)]   # a .. b
    arc2 = [pts[(ib + t) % n] for t in range(((ia - ib) % n) + 1)]   # b .. a
    inner = path[1:-1]
    # piece 1 (keeps the panel and its ids): a .. b, then the path back from b to a
    back = _reverse(path)
    p1 = [copy.deepcopy(p) for p in arc1]
    gp.set_handle(p1[-1], OUT, gp.handle(back[0], OUT))
    gp.set_handle(p1[0], IN, gp.handle(back[-1], IN))
    p1 += copy.deepcopy(back[1:-1])
    # piece 2 (new ids): b .. a, then the path from a to b
    p2 = [copy.deepcopy(p) for p in arc2]
    gp.set_handle(p2[-1], OUT, gp.handle(path[0], OUT))
    gp.set_handle(p2[0], IN, gp.handle(path[-1], IN))
    p2 += copy.deepcopy(inner)
    nextid2 = nextid                                      # the outline points it takes keep their ids (and seams);
    for k, p in enumerate(p2):                            # the two ends (piece 1 keeps them) and the path get new ones
        if k == 0 or k >= len(arc2) - 1:
            p[3] = nextid2
            nextid2 += 1
    # the path's own points in piece 1: new ids too (the internal line they came from is gone or stays)
    for p in p1[len(arc1):]:
        p[3] = nextid2
        nextid2 += 1
    nextid = nextid2
    panel["pts"] = p1
    new = {"name": gp._unique_name(panels, panel["name"]), "pts": p2}
    for key in gp.PANEL_PROPS + ("fabric",):
        if panel.get(key):
            new[key] = panel[key]
    panel.pop("link", None)
    panels.append(new)
    # the cut is the edges of the path: in piece 2 they run a -> b, in piece 1 b -> a; each pair is sewn reversed
    corners = [k for k, p in enumerate(path) if p[2] == CORNER or k in (0, len(path) - 1)]
    id2 = {p[3]: q[3] for p, q in zip(arc2 + inner, p2)}  # original id -> piece 2's
    id1 = {p[3]: q[3] for p, q in zip(back[1:-1], p1[len(arc1):])}
    id1[a], id1[b] = a, b
    rows = []
    for k0, k1 in zip(corners, corners[1:]):
        e2 = id2[path[k0][3]]                             # piece 2: from path[k0] to path[k1]
        e1 = id1[path[k1][3]]                             # piece 1: from path[k1] back to path[k0]
        rows.append((e1, e2, 1, panel["name"], new["name"]))
    # internal lines and shapes go with the piece that holds them
    poly2 = ring(new)
    for s in list(panel.get("internals") or ()):
        c = gp.centre(shape_samples(s))
        if inside(c, poly2):
            remove_shape(panel, s)
            new.setdefault("internals", []).append(s)
    for d in list(panel.get("darts") or ()):
        if any(p[3] == d["t"] for p in p2):
            panel["darts"].remove(d)
            new.setdefault("darts", []).append(d)
    if "darts" in panel and not panel["darts"]:
        panel.pop("darts")
    return new, rows, nextid


def cut(panels, panel, shape, nextid, gap=0.0):
    """MD's Cut / Cut & Sew with an internal line or shape of `panel`.  An open line that crosses the outline cuts the
    panel into pieces (each stretch of it inside the panel cuts one piece off); the panel keeps its name, the pieces
    get new ones; a piece is moved `gap` away across the line.  A closed shape cuts its inside out as a new panel and
    stays as a hole of the panel.  The line or shape is used up.  -> (new panels, rows that sew the cut edges together
    (Cut & Sew), nextid)."""
    made, rows = [], []
    if shape.get("closed"):
        new, nr, nextid = clone_as_pattern(panels, panel, shape, gp.centre(shape_samples(shape)), nextid, sew=True)
        new["name"] = gp._unique_name([p for p in panels if p is not new], panel["name"])
        rows = [(r[0], r[1], r[2], panel["name"], new["name"]) for r in nr]
        shape["hole"], shape["kind"] = True, "cut"
        # the internal lines inside the shape go to the new panel
        poly = shape_samples(shape) + shape_samples(shape)[:1]
        for s in list(panel.get("internals") or ()):
            if s is not shape and all(inside((p[0], p[1]), poly) for p in s["pts"]):
                remove_shape(panel, s)
                new.setdefault("internals", []).append(s)
        if gap > 0:
            box = gp.bbox(ring(panel))
            nb = gp.bbox(ring(new))
            _shift(all_pts(new), box[2] + gap - nb[0], 0.0)
            new["_gap"] = (box[2] + gap - nb[0], 0.0)
        return [new], rows, nextid
    line = _extended(shape)
    cr = _crossings(panel, line)
    pairs = [(cr[k], cr[k + 1]) for k in range(len(cr) - 1)
             if inside(at_length(shape_samples(line), (cr[k][0] + cr[k + 1][0]) / 2)[0], ring(panel))]
    pairs = [pr for k, pr in enumerate(pairs) if k == 0 or pr[0] is not pairs[k - 1][1]]
    if not pairs:
        raise ValueError("the internal line has to cross the outline of its panel twice")
    remove_shape(panel, shape)
    for c0, c1 in pairs:
        host = next((p for p in [panel] + made if inside(at_length(shape_samples(line), (c0[0] + c1[0]) / 2)[0], ring(p))), None)
        if host is None:
            continue
        sub = _sub_line(line, c0[0], c1[0])
        piece = {"sid": -1, "pts": sub, "closed": False}
        a_id, nextid = point_on_edge([host], _edge_at(host, c0[1]), c0[1], nextid)
        b_id, nextid = point_on_edge([host], _edge_at(host, c1[1]), c1[1], nextid)
        A = next(p for p in host["pts"] if p[3] == a_id)
        B = next(p for p in host["pts"] if p[3] == b_id)
        path = [list(A[:4])] + [copy.deepcopy(p) for p in sub[1:-1]] + [list(B[:4])]
        gp.set_handle(path[0], OUT, gp.handle(sub[0], OUT))
        gp.set_handle(path[-1], IN, gp.handle(sub[-1], IN))
        new, r, nextid = _split_panel(panels, host, path, nextid)
        if gap > 0:
            chord = _unit(_sub(path[-1], path[0]))
            nrm = (-chord[1], chord[0])
            c1_, c2_ = gp.centre(ring(host)), gp.centre(ring(new))
            side = 1.0 if (c2_[0] - c1_[0]) * nrm[0] + (c2_[1] - c1_[1]) * nrm[1] >= 0 else -1.0
            _shift(all_pts(new), nrm[0] * gap * side, nrm[1] * gap * side)
            new["_gap"] = (nrm[0] * gap * side, nrm[1] * gap * side)
        made.append(new)
        rows += r
    return made, rows, nextid


def all_pts(panel):
    return gp.all_points(panel)


def _edge_at(panel, q):
    """Id of the outline edge nearest q."""
    return min(gp.outline(panel), key=lambda o: min(gp._seg_near(q, a, b)[0] for a, b in zip(o[3], o[3][1:])))[2]


def _sub_line(shape, s0, s1):
    """Control points of the stretch of an open line from distance s0 to s1 along it: corners at both ends, the
    control points in between as they are."""
    sm = shape_samples(shape)
    a, b = at_length(sm, s0)[0], at_length(sm, s1)[0]
    mid = []
    for p in shape["pts"][1:-1]:
        s = arc_pos(sm, p)
        if s0 + TOL < s < s1 - TOL:
            mid.append(copy.deepcopy(p))
    return [[a[0], a[1], CORNER, 0]] + mid + [[b[0], b[1], CORNER, 0]]


# ---- Segment Darts (MD: Edit Pattern, right mouse button on a segment: Add Dart / Edit Dart / Convert Dart to Outline)
DART_DEFAULTS = {"total": 0.03, "arm": 0.015, "depth": 0.1, "flip": False, "fold": "end", "blend": False, "cap": False, "keep": "off"}


def dart_angle(total, arm, depth):
    """The tip angle (degrees) of a dart: the angle between its legs."""
    return math.degrees(math.atan2(arm, depth) + math.atan2(total - arm, depth))


def dart_leg(arm, depth):
    return math.hypot(arm, depth)


def dart_fields(o):
    """The Dart window's fields (text) for the options o: Total Width, Dart Arm Width, Dart Angle, Length, Leg Length
    (mm, degrees), Flip Side, Fold Direction, Dart Blending, Apply Dart Cap, Keep Line Length."""
    return ("%.1f" % (o["total"] * 1000), "%.1f" % (o["arm"] * 1000), "%.2f" % dart_angle(o["total"], o["arm"], o["depth"]),
            "%.1f" % (o["depth"] * 1000), "%.1f" % (dart_leg(o["arm"], o["depth"]) * 1000), "on" if o["flip"] else "off",
            o["fold"], "on" if o["blend"] else "off", "on" if o["cap"] else "off", o["keep"])


def dart_request(shown, typed, old):
    """The dart options the Dart window asks: the size field changed decides the dart's depth (Length, else Leg
    Length, else Dart Angle); Total Width without Dart Arm Width keeps the halves equal."""
    o = dict(old)
    v = [gp.number(t) for t in typed[:5]]
    if v[0] is not None and gp.changed(shown[0], typed[0]):
        o["total"] = v[0] / 1000
        if not gp.changed(shown[1], typed[1]):
            o["arm"] = o["total"] / 2
    if v[1] is not None and gp.changed(shown[1], typed[1]):
        o["arm"] = v[1] / 1000
    o["arm"] = min(max(o["arm"], 0.0), o["total"])
    if v[3] is not None and gp.changed(shown[3], typed[3]):
        o["depth"] = v[3] / 1000
    elif v[4] is not None and gp.changed(shown[4], typed[4]):
        o["depth"] = math.sqrt(max((v[4] / 1000) ** 2 - o["arm"] ** 2, 1e-12))
    elif v[2] is not None and gp.changed(shown[2], typed[2]):
        lo, hi = 1e-5, 10.0                                # the angle falls as the dart gets deeper
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if dart_angle(o["total"], o["arm"], mid) > v[2] else (lo, mid)
        o["depth"] = (lo + hi) / 2
    o["flip"] = gp.is_on(typed[5])
    o["fold"] = "start" if str(typed[6]).strip().lower() in ("start", "a", "left", "s") else "end"
    o["blend"] = gp.is_on(typed[7])
    o["cap"] = gp.is_on(typed[8])
    k = str(typed[9]).strip().lower()
    o["keep"] = k if k in ("start", "end") else "off"
    if o["total"] <= 0 or o["depth"] <= 0:
        raise ValueError("a dart needs a width and a length")
    return o


def _cap_point(A, T, B, foot, prev_dir, next_dir, fold):
    """MD's dart cap: the point C on the dart's centre line such that, folded toward B ("end") or A ("start"), the cap
    lies along the outline next to that side: C is where the centre line meets the mirror image (about that leg) of the
    outline leaving that side."""
    if fold == "end":
        P, leg, d = B, _unit(_sub(B, T)), next_dir
    else:
        P, leg, d = A, _unit(_sub(A, T)), prev_dir
    # mirror the direction d about the leg's line
    k = 2 * (d[0] * leg[0] + d[1] * leg[1])
    m = (k * leg[0] - d[0], k * leg[1] - d[1])
    x = line_cross(T, _sub(foot, T), P, m)
    return x[2] if x is not None else foot


def add_dart(panel, eid, q, opts, nextid, ids=None):
    """MD's Add Dart on the outline segment `eid` at the place nearest q: a V cut into the outline (legs from A and B to
    the tip T, Total Width apart along the segment, A Dart Arm Width before the place), its legs sewn to each other
    (the row returned).  opts (DART_DEFAULTS): depth = Length (from the segment to the tip, square to it), flip: the
    tip outside the panel, fold ("start" / "end"): the side the dart is folded to (its cap), blend: a curve point in the
    middle of the segment's parts beside the dart, cap: the dart cap as a reference line A-C-B, keep ("start" / "end"):
    Keep Line Length, the segment's far end (keep start) or start (keep end) moves out by Total Width.  ids: (a, t, b)
    to use (Edit Dart).  -> (dart, rows, nextid)."""
    o = dict(DART_DEFAULTS, **opts)
    run = gp.run_of(panel, eid)
    if run is None:
        raise ValueError("no segment %d" % eid)
    pts = panel["pts"]
    S, E = pts[run[0]], pts[run[-1]]
    orig = copy.deepcopy([pts[i] for i in run])
    line = gp.curve(orig, 48)
    L = length(line)
    s0 = arc_pos(line, q)
    sA, sB = s0 - o["arm"], s0 + o["total"] - o["arm"]
    if sA <= TOL or sB >= L - TOL:
        raise ValueError("the dart does not fit on the segment (%.1f mm long)" % (L * 1000))
    foot, tan = at_length(line, s0)
    nrm = (-tan[1], tan[0])                                # the inside of a counter-clockwise outline
    if o["flip"]:
        nrm = (-nrm[0], -nrm[1])
    T = (foot[0] + nrm[0] * o["depth"], foot[1] + nrm[1] * o["depth"])
    made, nextid = gp.split_chain(panel, [eid], [sA, sB], CORNER, nextid)
    idB, idA = made                                         # split_chain puts the farther point first
    pts = panel["pts"]
    ids_now = [p[3] for p in pts]
    iA, iB = ids_now.index(idA), ids_now.index(idB)
    between = [pts[(iA + t) % len(pts)][3] for t in range(1, (iB - iA) % len(pts))]
    panel["pts"] = [p for p in pts if p[3] not in between]
    pts = panel["pts"]
    A = next(p for p in pts if p[3] == idA)
    B = next(p for p in pts if p[3] == idB)
    gp.set_handle(A, OUT, None)
    gp.set_handle(B, IN, None)
    if ids is not None:
        A[3], B[3] = ids[0], ids[2]
        idA, idT, idB = ids
    else:
        idT, nextid = nextid, nextid + 1
    pts.insert(pts.index(B), [T[0], T[1], CORNER, idT])
    dart = {"a": idA, "t": idT, "b": idB, "s": S[3], "e": E[3], "edge": eid, "q": [foot[0], foot[1]], "orig": orig, "opts": o,
            "blend": [], "cap": None, "moved": None}
    if o["blend"]:
        for e, at in ((eid, 0.5), (idB, 0.5)):
            r = gp.run_of(panel, e)
            if r is not None and len(r) == 2:
                ln = gp.curve([pts[i] for i in r])
                gp.insert_at(panel, e, gp.along(ln, at), CURVE, nextid)
                dart["blend"].append(nextid)
                nextid += 1
    if o["keep"] in ("start", "end"):
        mover, toward = (E, B) if o["keep"] == "start" else (S, A)
        d = _unit(_sub(mover, toward))
        mover[0] += d[0] * o["total"]; mover[1] += d[1] * o["total"]
        dart["moved"] = [mover[3], d[0] * o["total"], d[1] * o["total"]]
    if o["cap"]:
        dart["cap"], nextid = _make_cap(panel, dart, nextid)
    panel.setdefault("darts", []).append(dart)
    return dart, [(idA, idT, 1, panel["name"], panel["name"])], nextid


def _neighbour_dirs(panel, A, B):
    pts = panel["pts"]
    ids = [p[3] for p in pts]
    pa, pb = pts[ids.index(A[3]) - 1], pts[(ids.index(B[3]) + 1) % len(pts)]
    return _unit(_sub(pa, A)), _unit(_sub(pb, B))


def _make_cap(panel, dart, nextid):
    pts = {p[3]: p for p in panel["pts"]}
    A, T, B = pts[dart["a"]], pts[dart["t"]], pts[dart["b"]]
    prev_dir, next_dir = _neighbour_dirs(panel, A, B)
    foot = tuple(dart["q"])
    C = _cap_point(A, T, B, foot, prev_dir, next_dir, dart["opts"]["fold"])
    s, nextid = new_shape(panel, [(A[0], A[1]), (C[0], C[1]), (B[0], B[1])], nextid, False, "dartcap", baseline=True)
    return s["sid"], nextid


def dart_of(panel, pid):
    """The segment dart of the panel one of whose points (a, t, b) is `pid`, or None."""
    return next((d for d in panel.get("darts") or () if pid in (d["a"], d["t"], d["b"])), None)


def remove_dart(panel, dart):
    """The segment goes back to what it was before the dart (its points between its two corners, a moved end too);
    the dart's cap goes."""
    pts = panel["pts"]
    ids = [p[3] for p in pts]
    if dart["s"] not in ids or dart["e"] not in ids:
        raise ValueError("the dart's segment is gone")
    i = ids.index(dart["s"])
    rot = pts[i:] + pts[:i]                                # the segment's start first
    j = [p[3] for p in rot].index(dart["e"])
    panel["pts"] = copy.deepcopy(dart["orig"]) + rot[j + 1:]
    if dart.get("cap") is not None:
        pn, s = gp.ishape([panel], dart["cap"])
        if s is not None:
            remove_shape(panel, s)
    panel["darts"] = [d for d in panel.get("darts") or () if d is not dart]
    if not panel["darts"]:
        panel.pop("darts")


def edit_dart(panel, dart, opts, nextid):
    """MD's Edit Dart: the dart made again with these options in its place, keeping the ids of its points (its seam
    stays).  -> (dart, nextid)."""
    q, eid, ids = dart["q"], dart["edge"], (dart["a"], dart["t"], dart["b"])
    remove_dart(panel, dart)
    new, rows, nextid = add_dart(panel, eid, q, opts, nextid, ids=ids)
    return new, nextid


def move_dart_tip(panel, dart, pos, snap=0.0, radius=None):
    """Drag of a dart's tip: it goes to pos; within `snap` of the arc of radius `radius` (the dart's length when the
    drag began; None: its length now) about the foot of the dart (MD's green dashed arc) it lands on that arc.  The
    dart's Length and cap follow.  -> True when it snapped."""
    pts = {p[3]: p for p in panel["pts"]}
    A, T, B = pts[dart["a"]], pts[dart["t"]], pts[dart["b"]]
    foot = tuple(dart["q"])
    r0 = dart["opts"]["depth"] if radius is None else radius
    d = _len(_sub(pos, foot))
    snapped = snap > 0 and abs(d - r0) <= snap and d > 1e-9
    if snapped:
        u = _unit(_sub(pos, foot))
        pos = (foot[0] + u[0] * r0, foot[1] + u[1] * r0)
    T[0], T[1] = pos
    dart["opts"]["depth"] = _len(_sub(pos, foot))
    if dart.get("cap") is not None:
        pn, s = gp.ishape([panel], dart["cap"])
        prev_dir, next_dir = _neighbour_dirs(panel, A, B)
        C = _cap_point(A, T, B, foot, prev_dir, next_dir, dart["opts"]["fold"])
        if s is not None:
            s["pts"][1][0], s["pts"][1][1] = C
    return snapped


def dart_to_outline(panel, dart):
    """MD's Convert Dart to Outline: the dart's points become plain outline points (its legs can be edited apart); its
    seam stays."""
    panel["darts"] = [d for d in panel.get("darts") or () if d is not dart]
    if not panel["darts"]:
        panel.pop("darts")


# ---- the Garment Arrange rows of the pieces of a Cut
def arrange_moved(arrange, name, before, after):
    """The panel `name`, whose box centre in the 2D window went from `before` to `after` (a Cut took part of it), stays
    where it was on the avatar: its row's shift follows.  -> the row index, or None when it has no row."""
    import garment_arrange as ga
    i = ga.row_of(arrange, name)
    if i is None:
        return None
    sh = arrange.parmTuple("shift%d" % i).eval()
    arrange.parmTuple("shift%d" % i).set((sh[0] + after[0] - before[0], sh[1] + after[1] - before[1]))
    return i


def arrange_piece(arrange, src, new, src_centre):
    """The piece `new` (a panel dict) cut off `src` (its name) keeps its place on the avatar: a row on the source's
    arrangement point, shifted by how far its centre is from the source's centre before the cut (garment_arrange.place
    puts the centre of the box on the point).  Called before the source's own row is moved (arrange_moved).
    -> the row index, or None when the source has no row."""
    import garment_arrange as ga
    i = ga.row_of(arrange, src)
    if i is None:
        return None
    j = ga._new_row(arrange, new["name"])
    for name in ("point", "flip", "flat", "fliph", "flipv", "direct"):
        arrange.parm("%s%d" % (name, j)).set(arrange.parm("%s%d" % (name, i)).eval())
    for name in ("dpos", "dnormal", "dup"):
        arrange.parmTuple("%s%d" % (name, j)).set(arrange.parmTuple("%s%d" % (name, i)).eval())
    c = gp.centre(ring(new))
    g = new.pop("_gap", None) or (0.0, 0.0)              # a piece moved apart by Cut's gap keeps its place on the avatar
    c = (c[0] - g[0], c[1] - g[1])
    sh = arrange.parmTuple("shift%d" % i).eval()
    arrange.parmTuple("shift%d" % j).set((sh[0] + c[0] - src_centre[0], sh[1] + c[1] - src_centre[1]))
    return j


# ---- the same edits of internal lines from the 3D window (MD: 3D Edit Line > Trace as / Convert to Internal Shape)
def shapes_of(panels, sids):
    """[(panel, shape)] of the internal shapes with these ids."""
    out = []
    for sid in sids:
        panel, s = gp.ishape(panels, sid)
        if s is not None:
            out.append((panel, s))
    return out


def trace_node(node, sids, mode):
    """Trace (MD: Trace as a Pattern / an Internal Shape / Internal Lines) of the internal lines `sids` of the Garment
    Pattern node, as the pattern tool does it; one undo step.  -> what was made."""
    panels, nextid = gp.load(node)
    todo = shapes_of(panels, sids)
    if not todo:
        raise ValueError("no internal line picked")
    panel = todo[0][0]
    made, nextid = trace(panels, panel, [s for pn, s in todo if pn is panel], mode, nextid)
    with __import__("hou").undos.group("Garment Pattern: trace"):
        gp.store(node, panels, nextid)
    return made


def convert_node(node, sids, hole):
    """Convert to Hole (hole) / to Internal Shape of the closed internal shapes `sids`; one undo step.  -> how many."""
    panels, nextid = gp.load(node)
    n = sum(1 for panel, s in shapes_of(panels, sids) if set_hole(s, hole))
    if n:
        with __import__("hou").undos.group("Garment Pattern: convert to %s" % ("hole" if hole else "internal shape")):
            gp.store(node, panels, nextid)
    return n
