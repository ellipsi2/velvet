"""Garment Pattern: panels drawn and edited in the viewport (run time of the asset; its tool is the viewer state
houdini/viewer_states/garment_pattern_edit.py).

Why a node of its own (plan 5.1): a seam stored as "panel + position in the panel's bounding box" moves to another
edge when ONE outline point is moved (zt_seam_identity.out: 4 of 5 moves).  Here every outline point has an id that
is never reused, an edge is named by the id of the corner it starts at (prim attribute edgeid), and Garment Sew
stores that id.

Data: the node's hidden Data parameter `pattern` is a geometry with one closed polygon per panel (prim string
panel), point ints kind (0 corner, 1 curve point) and id, detail int nextid.
Output: one polyline per edge (corner to corner, through the curve points in between), prim attributes panel,
edge (index within the panel) and edgeid."""
import time

import hou

CORNER, CURVE = 0, 1
STATE = "garment_pattern_edit"


def load(node):
    """-> (panels, nextid); a panel is {"name": str, "pts": [[x, y, kind, id], ...]} in outline order."""
    geo = node.parm("pattern").evalAsGeometry()
    if geo is None:
        return [], 1
    panels = []
    for prim in geo.prims():
        pts = []
        for v in prim.vertices():
            pt = v.point()
            pos = pt.position()
            pts.append([pos[0], pos[1], pt.attribValue("kind"), pt.attribValue("id")])
        panels.append({"name": prim.attribValue("panel"), "pts": pts})
    return panels, geo.attribValue("nextid")


def store(node, panels, nextid):
    geo = hou.Geometry()
    geo.addAttrib(hou.attribType.Point, "kind", 0)
    geo.addAttrib(hou.attribType.Point, "id", 0)
    geo.addAttrib(hou.attribType.Prim, "panel", "")
    geo.addAttrib(hou.attribType.Global, "nextid", 1)
    for panel in panels:
        poly = geo.createPolygon()
        for (x, y, kind, pid), pt in zip(panel["pts"], geo.createPoints([(p[0], p[1], 0.0) for p in panel["pts"]])):
            pt.setAttribValue("kind", kind)
            pt.setAttribValue("id", pid)
            poly.addVertex(pt)
        poly.setAttribValue("panel", panel["name"])
    geo.setGlobalAttribValue("nextid", nextid)
    node.parm("pattern").set(geo)


def snap_grid(pos, size):
    """Snap to Grid: pos (x, y) on the nearest grid crossing of spacing `size` (m); size 0 leaves it."""
    if size <= 0:
        return tuple(pos)
    return tuple(round(c / size) * size for c in pos[:2])


def move_points(panels, ids, dx, dy):
    """Move the points of these ids by (dx, dy) (MD: Move with Arrow Keys).  -> how many moved."""
    n = 0
    for panel in panels:
        for p in panel["pts"]:
            if p[3] in ids:
                p[0] += dx; p[1] += dy; n += 1
    return n


def drop_curve_points(panels, ids):
    """MD's Delete All Curve Points: the curve points of every segment whose two ends are among `ids`, and the curve
    points that are themselves among them, go; the segment becomes straight.  -> how many went."""
    n = 0
    for panel in panels:
        pts = panel["pts"]
        gone = {pts[i][3] for run, eid in edges(panel) if pts[run[0]][3] in ids and pts[run[-1]][3] in ids for i in run[1:-1]}
        gone |= {p[3] for p in pts if p[2] == CURVE and p[3] in ids}
        keep = [p for p in pts if p[3] not in gone]
        if len(keep) >= 3:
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


def curve(ctrl, steps=12):
    """Polyline through the control points (Catmull-Rom, the end tangents point at the neighbour):
    [(x, y, span)] where span is the index of the control segment the sample lies in."""
    if len(ctrl) == 2:
        return [(ctrl[0][0], ctrl[0][1], 0), (ctrl[1][0], ctrl[1][1], 0)]
    p = [ctrl[0]] + list(ctrl) + [ctrl[-1]]
    out = []
    for s in range(len(ctrl) - 1):
        p0, p1, p2, p3 = p[s], p[s + 1], p[s + 2], p[s + 3]
        for k in range(steps):
            t = k / steps
            out.append(tuple(0.5 * (2 * p1[c] + (p2[c] - p0[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t * t
                                    + (3 * p1[c] - p0[c] - 3 * p2[c] + p3[c]) * t * t * t) for c in (0, 1)) + (s,))
    out.append((ctrl[-1][0], ctrl[-1][1], len(ctrl) - 2))
    return out


def edge_length(panel, run):
    """Length (m) of the edge through these control indices, as it is drawn."""
    line = curve([panel["pts"][i] for i in run])
    return sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(line, line[1:]))


def set_length(panel, run, length, fixed="start"):
    """MD's Change Length: the edge through control indices `run` gets `length` (m).  Its points are scaled about the
    end that stays (fixed "start" or "end"; "middle": both ends move), so a curve keeps its shape; the moved end
    corner takes the neighbouring edge with it.  -> the old length."""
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
    """Append a panel made of [(x, y) or (x, y, kind), ...]; -> nextid.  The outline is stored counter-clockwise, so
    every panel's cloth faces the same way."""
    pts = [(p[0], p[1], p[2] if len(p) > 2 else CORNER) for p in pts]
    if area(pts) < 0:
        pts = [pts[0]] + pts[:0:-1]
    used = {p["name"] for p in panels}
    if not name or name in used:
        base, k = name or "panel", 1
        for k in range(1, len(used) + 2):
            if "%s%d" % (base, k) not in used:
                break
        name = "%s%d" % (base, k)
    panels.append({"name": name, "pts": [[x, y, kind, nextid + i] for i, (x, y, kind) in enumerate(pts)]})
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
