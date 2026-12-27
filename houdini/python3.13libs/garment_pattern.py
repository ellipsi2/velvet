"""Garment Pattern: panels drawn and edited in the viewport (run time of the asset; its tool is the viewer state
houdini/viewer_states/garment_pattern_edit.py).

Why a node of its own (plan 5.1): a seam stored as "panel + position in the panel's bounding box" moves to another
edge when ONE outline point is moved (zt_seam_identity.out: 4 of 5 moves).  Here every outline point has an id that
is never reused, an edge is named by the id of the corner it starts at (prim attribute edgeid), and Garment Sew
stores that id.

Data: the node's hidden Data parameter `pattern` is a geometry with one closed polygon per panel (prim string
panel), point ints kind (0 corner, 1 curve point) and id, point float2 hin / hout (Bezier handles, offsets from the
point; (0, 0) is no handle), detail int nextid.  In Python a point is [x, y, kind, id] or, with a handle,
[x, y, kind, id, hin, hout] (each handle an (dx, dy) or None).
Output: one polyline per edge (corner to corner, through the curve points in between), prim attributes panel,
edge (index within the panel) and edgeid.  Between two control points the line is a cubic Bezier when either has a
handle on that side (MD's AI Bezier curve), otherwise a Catmull-Rom curve through the curve points (MD's free curve
points), straight between two corners."""
import math
import time

import hou

CORNER, CURVE = 0, 1
IN, OUT = 4, 5                                        # index of the incoming / outgoing handle in a point
STATE = "garment_pattern_edit"


def handle(p, side):
    """The handle (dx, dy) of point p on side IN or OUT, or None."""
    h = p[side] if len(p) > side else None
    return (h[0], h[1]) if h is not None and (abs(h[0]) > 1e-12 or abs(h[1]) > 1e-12) else None


def set_handle(p, side, h):
    """Give point p (a list) the handle h (dx, dy) on side IN or OUT; None takes it away."""
    h = (float(h[0]), float(h[1])) if h is not None and (abs(h[0]) > 1e-12 or abs(h[1]) > 1e-12) else None
    if len(p) < 6:
        if h is None:
            return
        p.extend([None] * (6 - len(p)))
    p[side] = h
    if p[IN] is None and p[OUT] is None:
        del p[4:]


def load(node):
    """-> (panels, nextid); a panel is {"name": str, "pts": [[x, y, kind, id(, hin, hout)], ...]} in outline order."""
    geo = node.parm("pattern").evalAsGeometry()
    if geo is None:
        return [], 1
    has_h = geo.findPointAttrib("hin") is not None and geo.findPointAttrib("hout") is not None
    panels = []
    for prim in geo.prims():
        pts = []
        for v in prim.vertices():
            pt = v.point()
            pos = pt.position()
            p = [pos[0], pos[1], pt.attribValue("kind"), pt.attribValue("id")]
            if has_h:
                set_handle(p, IN, pt.attribValue("hin"))
                set_handle(p, OUT, pt.attribValue("hout"))
            pts.append(p)
        panels.append({"name": prim.attribValue("panel"), "pts": pts})
    return panels, geo.attribValue("nextid")


def store(node, panels, nextid):
    geo = hou.Geometry()
    geo.addAttrib(hou.attribType.Point, "kind", 0)
    geo.addAttrib(hou.attribType.Point, "id", 0)
    geo.addAttrib(hou.attribType.Point, "hin", (0.0, 0.0))
    geo.addAttrib(hou.attribType.Point, "hout", (0.0, 0.0))
    geo.addAttrib(hou.attribType.Prim, "panel", "")
    geo.addAttrib(hou.attribType.Global, "nextid", 1)
    for panel in panels:
        poly = geo.createPolygon()
        for p, pt in zip(panel["pts"], geo.createPoints([(p[0], p[1], 0.0) for p in panel["pts"]])):
            pt.setAttribValue("kind", p[2])
            pt.setAttribValue("id", p[3])
            pt.setAttribValue("hin", handle(p, IN) or (0.0, 0.0))
            pt.setAttribValue("hout", handle(p, OUT) or (0.0, 0.0))
            poly.addVertex(pt)
        poly.setAttribValue("panel", panel["name"])
    geo.setGlobalAttribValue("nextid", nextid)
    node.parm("pattern").set(geo)


def snap_grid(pos, size):
    """Snap to Grid: pos (x, y) on the nearest grid crossing of spacing `size` (m); size 0 leaves it."""
    if size <= 0:
        return tuple(pos)
    return tuple(round(c / size) * size for c in pos[:2])


def grid_lines(box, size, limit=1500):
    """Fix Grid Display: the lines of a grid of spacing `size` (m) that cross box (xmin, ymin, xmax, ymax), at the
    multiples of `size` whatever the zoom.  -> (minor lines, major lines (every tenth)), each [((x0, y0), (x1, y1))];
    ([], []) when more than `limit` lines a side would be drawn."""
    if size <= 0:
        return [], []
    x0, y0, x1, y1 = box
    i0, i1, j0, j1 = int(math.floor(x0 / size)), int(math.ceil(x1 / size)), int(math.floor(y0 / size)), int(math.ceil(y1 / size))
    if i1 - i0 > limit or j1 - j0 > limit:
        return [], []
    minor, major = [], []
    for i in range(i0, i1 + 1):
        (major if i % 10 == 0 else minor).append(((i * size, j0 * size), (i * size, j1 * size)))
    for j in range(j0, j1 + 1):
        (major if j % 10 == 0 else minor).append(((i0 * size, j * size), (i1 * size, j * size)))
    return minor, major


def _seg_near(p, a, b):
    """(distance, closest point) from p to the segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0.0 if L < 1e-18 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    q = (a[0] + t * dx, a[1] + t * dy)
    return math.hypot(p[0] - q[0], p[1] - q[1]), q


def along(line, f):
    """The point at fraction f of the length of a polyline [(x, y, ...)]."""
    steps = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:])]
    goal, run = f * sum(steps), 0.0
    for (a, b), step in zip(zip(line, line[1:]), steps):
        if run + step >= goal and step > 0:
            t = (goal - run) / step
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        run += step
    return (line[-1][0], line[-1][1])


def snap_to_pattern(pos, panels, r, exclude=()):
    """MD's Snap to Pattern: the place near pos (within r m) on the other points and lines of the panels.  Points
    (corners, curve points, the middle of each segment) win over the nearest place on a line.  Points whose id is in
    `exclude` (the points being moved) and the segments that end or bend at them do not count.
    -> ((x, y), "point" | "middle" | "line") or None."""
    exclude = set(exclude)
    best_pt, best_line = None, None
    for panel in panels:
        pts = panel["pts"]
        for p in pts:
            if p[3] not in exclude:
                d = math.hypot(p[0] - pos[0], p[1] - pos[1])
                if d <= r and (best_pt is None or d < best_pt[0]):
                    best_pt = (d, (p[0], p[1]), "point")
        if len(pts) < 3:
            continue
        for k, run, eid, line in outline(panel):
            if any(pts[i][3] in exclude for i in run):
                continue
            m = along(line, 0.5)
            d = math.hypot(m[0] - pos[0], m[1] - pos[1])
            if d <= r and (best_pt is None or d < best_pt[0]):
                best_pt = (d, m, "middle")
            for a, b in zip(line, line[1:]):
                d, q = _seg_near(pos, a, b)
                if d <= r and (best_line is None or d < best_line[0]):
                    best_line = (d, q, "line")
    best = best_pt or best_line
    return None if best is None else (best[1], best[2])


def guide_refs(panels, exclude=()):
    """What Smart Guide lines up with: every point not in `exclude`, and the centre of every panel none of whose
    points is in it.  -> [(x, y)]."""
    exclude, refs = set(exclude), []
    for panel in panels:
        pts = panel["pts"]
        refs += [(p[0], p[1]) for p in pts if p[3] not in exclude]
        if pts and not any(p[3] in exclude for p in pts):
            refs.append(centre(pts))
    return refs


def centre(pts):
    """Centre of the bounding box of points (x, y, ...)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def smart_guide(moving, refs, tol):
    """MD's Smart Guide: of the points `moving` (where the dragged points would land), the one whose X (and the one
    whose Y) is within `tol` of the X (Y) of a point of `refs` is lined up with it.
    -> (dx, dy, guides): the shift to add to every moving point, and the guide lines to draw, [((x0, y0), (x1, y1))]
    vertical for X, horizontal for Y, from the reference point to the moved point."""
    bx = by = None
    for m in moving:
        for r in refs:
            ex, ey = r[0] - m[0], r[1] - m[1]
            if abs(ex) <= tol and (bx is None or abs(ex) < abs(bx[0]) - 1e-12):
                bx = (ex, m, r)
            if abs(ey) <= tol and (by is None or abs(ey) < abs(by[0]) - 1e-12):
                by = (ey, m, r)
    dx, dy = bx[0] if bx else 0.0, by[0] if by else 0.0
    guides = []
    if bx:
        m, r = bx[1], bx[2]
        guides.append(((r[0], r[1]), (r[0], m[1] + dy)))
    if by:
        m, r = by[1], by[2]
        guides.append(((r[0], r[1]), (m[0] + dx, r[1])))
    return dx, dy, guides


def move_points(panels, ids, dx, dy):
    """Move the points of these ids by (dx, dy) (MD: Move with Arrow Keys).  -> how many moved.  Handles are offsets
    and go with their point."""
    n = 0
    for panel in panels:
        for p in panel["pts"]:
            if p[3] in ids:
                p[0] += dx; p[1] += dy; n += 1
    return n


def drop_curve_points(panels, ids):
    """MD's Delete All Curve Points: the curve points of every segment whose two ends are among `ids`, and the curve
    points that are themselves among them, go, and so do the Bezier handles of the segment's ends on its side; the
    segment becomes straight.  -> how many curve points and handles went."""
    n = 0
    for panel in panels:
        pts = panel["pts"]
        sel = [run for run, eid in edges(panel) if pts[run[0]][3] in ids and pts[run[-1]][3] in ids]
        gone = {pts[i][3] for run in sel for i in run[1:-1]}
        gone |= {p[3] for p in pts if p[2] == CURVE and p[3] in ids}
        keep = [p for p in pts if p[3] not in gone]
        if len(keep) < 3:
            continue
        for run in sel:
            for p, side in ((pts[run[0]], OUT), (pts[run[-1]], IN)):
                if handle(p, side):
                    set_handle(p, side, None)
                    n += 1
        n += len(pts) - len(keep)
        panel["pts"] = keep
    return n


def edges(panel):
    """[(indices of the control points from corner to corner, edge id)] in outline order.  A panel without a corner
    is one closed edge that starts at its first point."""
    pts = panel["pts"]
    n = len(pts)
    corners = [i for i in range(n) if pts[i][2] == CORNER] or [0]
    out = []
    for k, i in enumerate(corners):
        j = corners[(k + 1) % len(corners)]
        count = (j - i) % n or n
        out.append(([(i + t) % n for t in range(count + 1)], pts[i][3]))
    return out


def bezier(ctrl, s):
    """The cubic Bezier (P0, C1, C2, P3) of span s of the control points `ctrl`, as curve() draws it: the handles
    where there are, else the Catmull-Rom curve through the neighbours written as a Bezier (a straight line between
    two corners: the handles at a third)."""
    a, b = ctrl[s], ctrl[s + 1]
    ho, hi = handle(a, OUT), handle(b, IN)
    P0, P3 = (a[0], a[1]), (b[0], b[1])
    if ho or hi:
        return P0, (a[0] + ho[0], a[1] + ho[1]) if ho else P0, (b[0] + hi[0], b[1] + hi[1]) if hi else P3, P3
    if len(ctrl) == 2:
        return P0, (a[0] + (b[0] - a[0]) / 3, a[1] + (b[1] - a[1]) / 3), (b[0] - (b[0] - a[0]) / 3, b[1] - (b[1] - a[1]) / 3), P3
    p0, p3 = ctrl[max(s - 1, 0)], ctrl[min(s + 2, len(ctrl) - 1)]
    return P0, (a[0] + (b[0] - p0[0]) / 6, a[1] + (b[1] - p0[1]) / 6), (b[0] - (p3[0] - a[0]) / 6, b[1] - (p3[1] - a[1]) / 6), P3


def bezier_at(B, t):
    u = 1 - t
    return tuple(u * u * u * B[0][c] + 3 * u * u * t * B[1][c] + 3 * u * t * t * B[2][c] + t * t * t * B[3][c] for c in (0, 1))


def nearest_t(B, q, n=200):
    """Parameter of the point of Bezier B nearest to q."""
    best = min(range(n + 1), key=lambda k: sum((bezier_at(B, k / n)[c] - q[c]) ** 2 for c in (0, 1)))
    lo, hi = max(0.0, (best - 1) / n), min(1.0, (best + 1) / n)
    for _ in range(30):                                     # golden-section refinement inside the best bracket
        m1, m2 = lo + (hi - lo) * 0.382, lo + (hi - lo) * 0.618
        d1 = sum((bezier_at(B, m1)[c] - q[c]) ** 2 for c in (0, 1))
        d2 = sum((bezier_at(B, m2)[c] - q[c]) ** 2 for c in (0, 1))
        lo, hi = (lo, m2) if d1 < d2 else (m1, hi)
    return (lo + hi) / 2


def bend(B, t, delta):
    """MD's Edit Curvature: the inner handles (C1, C2) of Bezier B such that its point at t moves by delta (the
    weighting of Inkscape's curve drag: near an end only that end's handle moves).  -> (C1, C2)."""
    t = min(0.9, max(0.1, t))
    if t <= 1.0 / 6:
        w = 0.0
    elif t <= 0.5:
        w = ((6 * t - 1) / 2) ** 3 / 2
    elif t <= 5.0 / 6:
        w = (1 - ((6 * (1 - t) - 1) / 2) ** 3) / 2 + 0.5
    else:
        w = 1.0
    k0, k1 = (1 - w) / (3 * t * (1 - t) * (1 - t)), w / (3 * t * t * (1 - t))
    return ((B[1][0] + k0 * delta[0], B[1][1] + k0 * delta[1]), (B[2][0] + k1 * delta[0], B[2][1] + k1 * delta[1]))


def curve(ctrl, steps=12):
    """Polyline through the control points: [(x, y, span)] where span is the index of the control segment the sample
    lies in.  A span with a handle at either end is a cubic Bezier (2 * steps samples); the others go through the
    curve points (Catmull-Rom, the end tangents point at the neighbour), straight between two corners."""
    n = len(ctrl)
    bez = [bool(handle(ctrl[s], OUT) or handle(ctrl[s + 1], IN)) for s in range(n - 1)]
    if n == 2 and not bez[0]:
        return [(ctrl[0][0], ctrl[0][1], 0), (ctrl[1][0], ctrl[1][1], 0)]
    p = [ctrl[0]] + list(ctrl) + [ctrl[-1]]
    out = []
    for s in range(n - 1):
        if bez[s]:
            B = bezier(ctrl, s)
            out += [bezier_at(B, k / (2.0 * steps)) + (s,) for k in range(2 * steps)]
        elif n == 2:
            out.append((ctrl[0][0], ctrl[0][1], 0))
        else:
            p0, p1, p2, p3 = p[s], p[s + 1], p[s + 2], p[s + 3]
            for k in range(steps):
                t = k / steps
                out.append(tuple(0.5 * (2 * p1[c] + (p2[c] - p0[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t * t
                                        + (3 * p1[c] - p0[c] - 3 * p2[c] + p3[c]) * t * t * t) for c in (0, 1)) + (s,))
    out.append((ctrl[-1][0], ctrl[-1][1], n - 2))
    return out


def split(panel, run, s, q, kind, pid):
    """A new point (kind, id pid) on span s of the edge through control indices `run`, at the place of the line
    nearest to q.  A Bezier span is split where it is (de Casteljau), so the line keeps its shape; the new point
    gets the handles of both halves.  -> the new point."""
    pts = panel["pts"]
    ctrl = [pts[i] for i in run]
    a, b = ctrl[s], ctrl[s + 1]
    new = [q[0], q[1], kind, pid]
    if handle(a, OUT) or handle(b, IN):
        B = bezier(ctrl, s)
        t = nearest_t(B, q)
        lerp = lambda u, v: (u[0] + t * (v[0] - u[0]), u[1] + t * (v[1] - u[1]))
        p01, p12, p23 = lerp(B[0], B[1]), lerp(B[1], B[2]), lerp(B[2], B[3])
        p012, p123 = lerp(p01, p12), lerp(p12, p23)
        m = lerp(p012, p123)
        new[0], new[1] = m
        set_handle(new, IN, (p012[0] - m[0], p012[1] - m[1]))
        set_handle(new, OUT, (p123[0] - m[0], p123[1] - m[1]))
        set_handle(a, OUT, (p01[0] - a[0], p01[1] - a[1]))
        set_handle(b, IN, (p23[0] - b[0], p23[1] - b[1]))
    pts.insert(run[s] + 1, new)
    return new


def edge_length(panel, run):
    """Length (m) of the edge through these control indices, as it is drawn."""
    line = curve([panel["pts"][i] for i in run])
    return sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(line, line[1:]))


def set_length(panel, run, length, fixed="start"):
    """MD's Change Length: the edge through control indices `run` gets `length` (m).  Its points, and the Bezier
    handles that shape it, are scaled about the end that stays (fixed "start" or "end"; "middle": both ends move), so
    a curve keeps its shape; the moved end corner takes the neighbouring edge with it.  -> the old length."""
    old = edge_length(panel, run)
    if old < 1e-9 or length <= 0:
        return old
    pts = panel["pts"]
    a, b = pts[run[0]], pts[run[-1]]
    o = {"start": a, "end": b}.get(fixed) or ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    o = (o[0], o[1])
    k = length / old
    for i in dict.fromkeys(run):                            # a closed single edge lists its first point twice
        p = pts[i]
        p[0], p[1] = o[0] + (p[0] - o[0]) * k, o[1] + (p[1] - o[1]) * k
    for m, i in enumerate(run):                             # the handles on this edge's side of each point
        for side, on in ((OUT, m < len(run) - 1), (IN, m > 0)):
            h = handle(pts[i], side)
            if on and h:
                set_handle(pts[i], side, (h[0] * k, h[1] * k))
    return old


def outline(panel):
    """[(edge index, control indices, edge id, polyline)] of a panel."""
    return [(k, run, eid, curve([panel["pts"][i] for i in run])) for k, (run, eid) in enumerate(edges(panel))]


def cook(py):
    """Python SOP inside the asset."""
    geo = py.geometry()
    panels, _ = load(py.parent())
    geo.addAttrib(hou.attribType.Prim, "panel", "")
    geo.addAttrib(hou.attribType.Prim, "edge", 0)
    geo.addAttrib(hou.attribType.Prim, "edgeid", -1)
    for panel in panels:
        if len(panel["pts"]) < 3:
            continue
        for k, run, eid, line in outline(panel):
            poly = geo.createPolygon(is_closed=False)
            for pt in geo.createPoints([(x, y, 0.0) for x, y, _ in line]):
                poly.addVertex(pt)
            poly.setAttribValue("panel", panel["name"])
            poly.setAttribValue("edge", k)
            poly.setAttribValue("edgeid", eid)


def area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))


def add_panel(panels, nextid, pts, name=None):
    """Append a panel made of [(x, y) or (x, y, kind) or (x, y, kind, any, hin, hout), ...]; -> nextid.  The outline
    is stored counter-clockwise, so every panel's cloth faces the same way (a reversed outline swaps the handles)."""
    pts = [(p[0], p[1], p[2] if len(p) > 2 else CORNER, handle(p, IN), handle(p, OUT)) for p in pts]
    if area(pts) < 0:
        pts = [(x, y, kind, hout, hin) for x, y, kind, hin, hout in [pts[0]] + pts[:0:-1]]
    used = {p["name"] for p in panels}
    if not name or name in used:
        base, k = name or "panel", 1
        for k in range(1, len(used) + 2):
            if "%s%d" % (base, k) not in used:
                break
        name = "%s%d" % (base, k)
    out = []
    for i, (x, y, kind, hin, hout) in enumerate(pts):
        p = [x, y, kind, nextid + i]
        set_handle(p, IN, hin)
        set_handle(p, OUT, hout)
        out.append(p)
    panels.append({"name": name, "pts": out})
    return nextid + len(pts)


def set_panels(node, named):
    """Replace the pattern by [(name, [(x, y) or (x, y, kind), ...]), ...] (used by the Garment Chain tool)."""
    panels, nextid = [], 1
    for name, pts in named:
        nextid = add_panel(panels, nextid, pts, name)
    store(node, panels, nextid)
    return panels


def asked_tool(name):
    """The tool a button or a key of the other state asked for in the last two seconds (hou.session.<name>), or None."""
    tool, when = getattr(hou.session, name, None) or (None, 0.0)
    return tool if time.monotonic() - when < 2.0 else None


def _main(fn):
    import functools, threading

    @functools.wraps(fn)
    def run(*args, **kwargs):
        if threading.current_thread() is threading.main_thread():
            return fn(*args, **kwargs)
        import hdefereval
        return hdefereval.executeInMainThreadWithResult(fn, *args, **kwargs)
    return run


@_main
def edit(node, tool=None):
    """Button Edit in Viewport, and the pattern keys of the sewing tool: enter the pattern tool for this node."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    if not viewers:
        return None
    viewer = ([p for p in viewers if p.pwd() == node.parent()] or viewers)[0]
    node.setCurrent(True, clear_all_selected=True)
    if viewer.pwd() != node.parent():
        viewer.setPwd(node.parent())
    hou.session._garment_pattern_node = node.path()        # a pinned viewer's current node is the display node
    hou.session._garment_pattern_tool = (tool, time.monotonic())   # Houdini enters the state twice (by name, then for the selected node)
    viewer.setCurrentState(STATE)
    return viewer.currentState()


def upstream(node):
    """The Garment Pattern node that feeds `node`, or None."""
    todo, seen = list(node.inputs()), set()
    for _ in range(64):
        if not todo:
            return None
        n = todo.pop()
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_pattern":
            return n
        todo.extend(n.inputs())
    return None


def downstream(node, type_name="garment_sew"):
    """The first node of that type fed by `node`, or None."""
    todo, seen = list(node.outputs()), set()
    for _ in range(64):
        if not todo:
            return None
        n = todo.pop(0)
        if n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == type_name:
            return n
        todo.extend(n.outputs())
    return None
