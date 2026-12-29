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
import json
import math
import time

import hou

CORNER, CURVE = 0, 1
IN, OUT = 4, 5                                        # index of the incoming / outgoing handle in a point
STATE = "garment_pattern_edit"
SYM, SYM_SEW, INSTANCE = 1, 2, 3                      # Linked Editing: symmetric, symmetric with sewing, instance
LINK_KINDS = {SYM: "Symmetric Pattern", SYM_SEW: "Symmetric Pattern (with Sewing)", INSTANCE: "Instance Pattern"}
PANEL_PROPS = ("pdist", "cthick")                     # a panel's own Particle Distance and collision thickness (m)
PDIST_RANGE = (0.0008, 0.7)                           # MD's Particle Distance: 0.8 - 700 mm
DEFAULT_FABRIC = "Default_Fabric"                     # a panel's fabric (MD: Fabric List) when it names none
# a panel's reinforcement and texture (garment_fabric): "strengthen": True (Strengthen, Ctrl+H), "flipnormal": True
# (Flip Normal), "grain": degrees the grainline (warp) turns from pattern y, "tex": {"offset": [x, y], "scale": [w, h],
# "rot": degrees} (Edit Texture), "bond": {"preset", "stretch", "bend", "density"} (Bond of the whole pattern),
# "tapes": [{"tid", "edge" (outline edge id) or "sid" (internal line), "range": [t0, t1], "stretch", "bending" (preset
# names), "width" (m), "ext": "none" | "to_outline" | "to_tape"}, ...] (Seam Taping); "buttons", "holes", "stitches":
# its buttons, buttonholes and topstitches (garment_trim); "pleats": the pleats made on it, "elastic": its elastics
# (garment_pleats); "layer", "frozen", "deactivate", "solidify", "shrink": its Layer, Freeze, Deactivate, Solidify
# strength and Shrinkage Weft / Warp (garment_layer); "fabric_back", "fabric_side", "rthick": the fabric of its back and
# side and its Rendering Thickness (garment_material, Garment Finish); "skive": percent the whole pattern is skived
# (thinned), "pressure": its Air Pressure (Pa), "velcro": {"kind": "hook" | "loop", "active": bool} (Hook & Loop of the
# whole pattern), "archived": True (Pattern Archive: kept in 2D only), "order": its place in the drawing order
# (garment_craft); "pipings", "bindings" (garment_piping), "puckers" (garment_pucker), "graphics" (garment_graphic),
# "flatmap": the flattening map of a panel Flattened from avatar lines (garment_pen)
PANEL_EXTRA = ("strengthen", "flipnormal", "grain", "tex", "bond", "tapes", "buttons", "holes", "stitches", "pleats", "elastic",
               "layer", "frozen", "deactivate", "solidify", "shrink", "fabric_back", "fabric_side", "rthick",
               "skive", "pressure", "velcro", "archived", "order", "pipings", "bindings", "puckers", "graphics", "flatmap")
# an internal shape's: "fold": {"angle": degrees (180 flat), "strength": 0 - 20, "rendering": "smooth" | "sharp", and
# for a Variable fold "mode": "variable", "angle_start", "angle_end" (degrees at its first and last point), "reverse"}
# (Fold Pattern), "bond": as a panel's (a closed shape: the cloth inside it), "skive": percent (a closed shape: the
# cloth inside it skived), "velcro": as a panel's (a closed shape), "group": the id of its group of internal lines and
# shapes (garment_craft: Group, Ctrl+G)
SHAPE_EXTRA = ("fold", "bond", "skive", "velcro", "group")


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


LOCKS = ("patterns", "internals")                    # MD's Lock All Patterns / Lock All Internal Lines (node-wide)


def _read_point(pt, has_h):
    pos = pt.position()
    p = [pos[0], pos[1], pt.attribValue("kind"), pt.attribValue("id")]
    if has_h:
        set_handle(p, IN, pt.attribValue("hin"))
        set_handle(p, OUT, pt.attribValue("hout"))
    return p


def load(node):
    """-> (panels, nextid); a panel is {"name": str, "pts": [[x, y, kind, id(, hin, hout)], ...]} in outline order,
    and, when it is linked (MD's Linked Editing), "link": {"to": partner panel, "kind": SYM | SYM_SEW | INSTANCE,
    "pairs": {point id: partner's point id}}; with its own simulation properties (MD: Property Editor > Simulation
    Properties of a pattern) "pdist": Particle Distance and "cthick": collision thickness a side, metres (not there:
    Garment Mesh's Edge Length and its fabric's thickness); "fabric": the name of its fabric in Garment Sim's Fabric List
    (not there: Default_Fabric; stored as the prim string `fabric`).
    MD's internal lines and shapes: "internals": [internal, ...] (only when the panel has some), each
    {"sid": shape id, "pts": [[x, y, kind, id(, hin, hout)], ...], "closed": bool, "hole": bool (a hole cut out of the
    cloth), "baseline": bool (a reference line: drawn, not meshed), "kind": what made it ("line", "polygon", "rect",
    "ellipse", "dart", ...), "meas": {"outline": "LRUD", "center": "LRUD"} (2D Measurements shown), "pmeas": {point id:
    "LRUD"}}; point ids and shape ids come from the same counter as the outline's, so an internal edge is named by the
    id of its first corner like an outline edge.  "locked": True (MD's Lock Pattern), "darts": [segment dart, ...]
    (garment_internal.add_dart)."""
    geo = node.parm("pattern").evalAsGeometry()
    if geo is None:
        return [], 1
    has_h = geo.findPointAttrib("hin") is not None and geo.findPointAttrib("hout") is not None
    has_link = geo.findPointAttrib("link") is not None and geo.findPrimAttrib("linkto") is not None
    has_props = geo.findPrimAttrib("pdist") is not None and geo.findPrimAttrib("cthick") is not None
    has_fabric = geo.findPrimAttrib("fabric") is not None
    has_int = geo.findPrimAttrib("itype") is not None
    panels, inner = [], []
    for prim in geo.prims():
        if has_int and prim.attribValue("itype") == 1:
            inner.append(prim)
            continue
        pts, pairs = [], {}
        for v in prim.vertices():
            pt = v.point()
            p = _read_point(pt, has_h)
            if has_link and pt.attribValue("link") >= 0:
                pairs[p[3]] = pt.attribValue("link")
            pts.append(p)
        panel = {"name": prim.attribValue("panel"), "pts": pts}
        if has_link and prim.attribValue("linkto") and prim.attribValue("linkkind") in LINK_KINDS:
            panel["link"] = {"to": prim.attribValue("linkto"), "kind": prim.attribValue("linkkind"), "pairs": pairs}
        for key in PANEL_PROPS if has_props else ():
            if prim.attribValue(key) > 0.0:
                panel[key] = prim.attribValue(key)
        if has_fabric and prim.attribValue("fabric") not in ("", DEFAULT_FABRIC):
            panel["fabric"] = prim.attribValue("fabric")
        if has_int and prim.attribValue("locked"):
            panel["locked"] = True
        if has_int and prim.attribValue("info"):
            info = json.loads(prim.attribValue("info"))
            if info.get("darts"):
                panel["darts"] = info["darts"]
            if info.get("unfold"):                        # Unfold Symmetric Editing: the mirror point of each point
                u = info["unfold"]
                panel["unfold"] = {"pairs": {int(k): int(v) for k, v in u.get("pairs", {}).items()}, "sew": bool(u.get("sew", True))}
            for key in PANEL_EXTRA:                       # garment_fabric: Strengthen, Flip Normal, grainline, texture, Bond, Seam Taping
                if info.get(key) not in (None, False, [], {}):
                    panel[key] = info[key]
        panels.append(panel)
    named = {p["name"]: p for p in panels}
    for prim in inner:
        owner = named.get(prim.attribValue("panel"))
        if owner is None:
            continue
        info = json.loads(prim.attribValue("info") or "{}")
        shape = {"sid": prim.attribValue("sid"), "pts": [_read_point(v.point(), has_h) for v in prim.vertices()],
                 "closed": bool(prim.isClosed()), "hole": bool(prim.attribValue("hole")), "baseline": bool(prim.attribValue("baseline")),
                 "kind": info.get("kind", "line")}
        if info.get("meas"):
            shape["meas"] = info["meas"]
        if info.get("pmeas"):
            shape["pmeas"] = {int(k): v for k, v in info["pmeas"].items()}
        for key in SHAPE_EXTRA:                           # garment_fabric: an internal line's fold, a closed shape's Bond
            if info.get(key):
                shape[key] = info[key]
        owner.setdefault("internals", []).append(shape)
    return panels, geo.attribValue("nextid")


def load_locks(node):
    """MD's Lock All Patterns / Lock All Internal Lines of the node: {"patterns": bool, "internals": bool}."""
    geo = node.parm("pattern").evalAsGeometry()
    return {k: bool(geo is not None and geo.findGlobalAttrib("lock" + k) is not None and geo.attribValue("lock" + k)) for k in LOCKS}


def store(node, panels, nextid, locks=None):
    """Write the panels (and their internal lines and shapes) to the node.  locks: {"patterns", "internals"}; None
    keeps the node's."""
    if locks is None:
        locks = load_locks(node)
    old = node.parm("pattern").evalAsGeometry()           # the node-wide button / buttonhole / topstitch styles stay (garment_trim)
    styles = old.attribValue("trimstyles") if old is not None and old.findGlobalAttrib("trimstyles") is not None else ""
    geo = hou.Geometry()
    geo.addAttrib(hou.attribType.Point, "kind", 0)
    geo.addAttrib(hou.attribType.Point, "id", 0)
    geo.addAttrib(hou.attribType.Point, "hin", (0.0, 0.0))
    geo.addAttrib(hou.attribType.Point, "hout", (0.0, 0.0))
    geo.addAttrib(hou.attribType.Point, "link", -1)
    geo.addAttrib(hou.attribType.Prim, "panel", "")
    geo.addAttrib(hou.attribType.Prim, "linkto", "")
    geo.addAttrib(hou.attribType.Prim, "linkkind", 0)
    for key in PANEL_PROPS:
        geo.addAttrib(hou.attribType.Prim, key, 0.0)
    geo.addAttrib(hou.attribType.Prim, "fabric", DEFAULT_FABRIC)
    for name in ("itype", "sid", "hole", "baseline", "locked"):  # itype 1: an internal line or shape of panel `panel`
        geo.addAttrib(hou.attribType.Prim, name, 0)
    geo.addAttrib(hou.attribType.Prim, "info", "")              # json: a shape's kind and 2D Measurements, a panel's darts
    geo.addAttrib(hou.attribType.Global, "nextid", 1)
    for k in LOCKS:
        geo.addAttrib(hou.attribType.Global, "lock" + k, 0)

    def points(poly, pts, pairs):
        for p, pt in zip(pts, geo.createPoints([(p[0], p[1], 0.0) for p in pts])):
            pt.setAttribValue("kind", p[2])
            pt.setAttribValue("id", p[3])
            pt.setAttribValue("hin", handle(p, IN) or (0.0, 0.0))
            pt.setAttribValue("hout", handle(p, OUT) or (0.0, 0.0))
            pt.setAttribValue("link", pairs.get(p[3], -1))
            poly.addVertex(pt)
    for panel in panels:
        poly = geo.createPolygon()
        link = panel.get("link") or {}
        points(poly, panel["pts"], link.get("pairs", {}))
        poly.setAttribValue("panel", panel["name"])
        if link:
            poly.setAttribValue("linkto", link["to"])
            poly.setAttribValue("linkkind", link["kind"])
        for key in PANEL_PROPS:
            poly.setAttribValue(key, float(panel.get(key) or 0.0))
        poly.setAttribValue("fabric", panel.get("fabric") or DEFAULT_FABRIC)
        poly.setAttribValue("locked", int(bool(panel.get("locked"))))
        info = {}
        if panel.get("darts"):
            info["darts"] = panel["darts"]
        if panel.get("unfold"):
            info["unfold"] = {"pairs": {str(k): v for k, v in panel["unfold"]["pairs"].items()}, "sew": bool(panel["unfold"].get("sew", True))}
        for key in PANEL_EXTRA:
            if panel.get(key) not in (None, False, [], {}):
                info[key] = panel[key]
        if info:
            poly.setAttribValue("info", json.dumps(info))
    for panel in panels:
        for s in panel.get("internals") or ():
            poly = geo.createPolygon(is_closed=bool(s["closed"]))
            points(poly, s["pts"], {})
            poly.setAttribValue("panel", panel["name"])
            poly.setAttribValue("itype", 1)
            poly.setAttribValue("sid", s["sid"])
            poly.setAttribValue("hole", int(bool(s.get("hole"))))
            poly.setAttribValue("baseline", int(bool(s.get("baseline"))))
            info = {"kind": s.get("kind", "line")}
            if s.get("meas"):
                info["meas"] = s["meas"]
            if s.get("pmeas"):
                info["pmeas"] = {str(k): v for k, v in s["pmeas"].items()}
            for key in SHAPE_EXTRA:
                if s.get(key):
                    info[key] = s[key]
            poly.setAttribValue("info", json.dumps(info))
    geo.setGlobalAttribValue("nextid", nextid)
    for k in LOCKS:
        geo.setGlobalAttribValue("lock" + k, int(bool(locks.get(k))))
    if styles:
        geo.addAttrib(hou.attribType.Global, "trimstyles", "")
        geo.setGlobalAttribValue("trimstyles", styles)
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
        for p in all_points(panel):
            if p[3] in ids:
                p[0] += dx; p[1] += dy; n += 1
    return n


def all_points(panel):
    """The outline's points, then those of the panel's internal lines and shapes."""
    return list(panel["pts"]) + [p for s in panel.get("internals") or () for p in s["pts"]]


def iedges(shape):
    """[(indices of the control points from corner to corner, edge id)] of an internal line or shape, in its order:
    a closed shape as a panel's outline (edges()), an open line from its first point to its last (its ends are
    always the ends of an edge)."""
    if shape.get("closed"):
        return edges(shape)
    pts = shape["pts"]
    n = len(pts)
    if n < 2:
        return []
    corners = [i for i in range(n) if pts[i][2] == CORNER or i in (0, n - 1)]
    return [(list(range(i, j + 1)), pts[i][3]) for i, j in zip(corners, corners[1:])]


def ioutline(shape):
    """[(edge index, control indices, edge id, polyline)] of an internal line or shape."""
    return [(k, run, eid, curve([shape["pts"][i] for i in run])) for k, (run, eid) in enumerate(iedges(shape))]


def ishape(panels, sid):
    """(panel, shape) of the internal shape with this id, or (None, None)."""
    for panel in panels:
        for s in panel.get("internals") or ():
            if s["sid"] == sid:
                return panel, s
    return None, None


def owner(panels, pid):
    """(panel, shape or None, index) of the point with this id (shape None: an outline point), or None."""
    for panel in panels:
        for i, p in enumerate(panel["pts"]):
            if p[3] == pid:
                return panel, None, i
        for s in panel.get("internals") or ():
            for i, p in enumerate(s["pts"]):
                if p[3] == pid:
                    return panel, s, i
    return None


def edge_owner(panels, eid):
    """(panel, shape or None, control indices) of the edge with this id (outline or internal), or None."""
    for panel in panels:
        run = run_of(panel, eid)
        if run is not None:
            return panel, None, run
        for s in panel.get("internals") or ():
            run = next((r for r, e in iedges(s) if e == eid), None)
            if run is not None:
                return panel, s, run
    return None


# ---- MD's Lock: Lock All Patterns, Lock Pattern (selected), Lock All Internal Lines
def is_locked(panels, locks, pid=None, eid=None, sid=None, panel=None):
    """The point `pid`, edge `eid`, internal shape `sid` or panel (a dict) can not be selected or edited: its panel is
    locked (Lock Pattern: outline and internal lines), or it is an outline thing under Lock All Patterns, or an
    internal one under Lock All Internal Lines."""
    locks = locks or {}
    if panel is not None:
        return bool(panel.get("locked") or locks.get("patterns"))
    if sid is not None:
        pn, s = ishape(panels, sid)
        return pn is not None and bool(pn.get("locked") or locks.get("internals"))
    if pid is not None:
        o = owner(panels, pid)
    else:
        o = edge_owner(panels, eid)
    if o is None:
        return False
    pn, s = o[0], o[1]
    return bool(pn.get("locked") or (locks.get("internals") if s is not None else locks.get("patterns")))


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


def set_length(panel, run, length, fixed="start", keep_curve=False):
    """MD's Change Length: the edge through control indices `run` gets `length` (m).  Its points, and the Bezier
    handles that shape it, are scaled about the end that stays (fixed "start" or "end"; "middle": both ends move), so
    a curve keeps its shape; the moved end corner takes the neighbouring edge with it.  keep_curve (MD10's Lock Curve
    Points): the curve points and handles stay where they are and only the end corner(s) move, along the line from
    the fixed place, until the edge has the length (the curve changes shape).  -> the old length."""
    old = edge_length(panel, run)
    if old < 1e-9 or length <= 0:
        return old
    pts = panel["pts"]
    a, b = pts[run[0]], pts[run[-1]]
    o = {"start": a, "end": b}.get(fixed) or ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    o = (o[0], o[1])
    if keep_curve and len(run) > 2 and run[0] != run[-1]:
        ends = [p for p, moves in ((a, fixed != "start"), (b, fixed != "end")) if moves]
        base = [(p[0], p[1]) for p in ends]

        def at(k):
            for p, (x, y) in zip(ends, base):
                p[0], p[1] = o[0] + (x - o[0]) * k, o[1] + (y - o[1]) * k
            return edge_length(panel, run)
        if at(0.0) > length:                               # shorter than the curve points allow: left as it was
            at(1.0)
            return old
        lo, hi = 0.0, 1.0
        while at(hi) < length and hi < 1e6:
            lo, hi = hi, hi * 2
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if at(mid) < length else (lo, mid)
        at((lo + hi) / 2)
        return old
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
    node = py.parent()
    panels, _ = load(node)
    import garment_fabric                                 # reinforcement and texture of the panels, for Garment Mesh and the solver
    extra = garment_fabric.extra_of(panels, *(not node.parm(k) or bool(node.evalParm(k)) for k in ("unifiedmap", "texrepeat")))
    geo.addAttrib(hou.attribType.Global, "garment_extra", "")
    geo.setGlobalAttribValue("garment_extra", json.dumps(extra) if extra else "")
    import garment_trim                                   # buttons, buttonholes, topstitches for Garment Sim (solver and 3D)
    trim = garment_trim.trim_of(panels, garment_trim.load_styles(node), garment_trim.raw_styles(node)) \
        if any(p.get(k) for p in panels for k in garment_trim.TRIM_KEYS) else {}
    if trim:
        geo.addAttrib(hou.attribType.Global, "garment_trim", "")
        geo.setGlobalAttribValue("garment_trim", json.dumps(trim))
    geo.addAttrib(hou.attribType.Prim, "panel", "")
    geo.addAttrib(hou.attribType.Prim, "edge", 0)
    geo.addAttrib(hou.attribType.Prim, "edgeid", -1)
    for key in PANEL_PROPS:                               # 0: not set (Garment Mesh / Garment Sim give it)
        geo.addAttrib(hou.attribType.Prim, key, 0.0)
    geo.addAttrib(hou.attribType.Prim, "fabric", DEFAULT_FABRIC)   # the panel's fabric, to Garment Mesh's points
    if any(p.get("internals") for p in panels):
        # internal lines and shapes: internal 1, shape = their shape id; hole 1: cut out of the cloth by Garment Mesh;
        # baseline 1: a reference line, not meshed.  They follow the outline's edges (edge numbers go on), baselines last
        for name in ("internal", "hole", "baseline"):
            geo.addAttrib(hou.attribType.Prim, name, 0)
        geo.addAttrib(hou.attribType.Prim, "shape", -1)
    # Pattern Archive (garment_craft): an archived pattern is left out of the output (not meshed, sewn or simulated);
    # its edge ids are listed so Garment Sew leaves its seams out without a warning
    archived = [eid for panel in panels if panel.get("archived") for k, run, eid, line in outline(panel)]
    archived += [eid for panel in panels if panel.get("archived") for s in panel.get("internals") or () if len(s["pts"]) >= 2 for k, run, eid, line in ioutline(s)]
    geo.addArrayAttrib(hou.attribType.Global, "archivededges", hou.attribData.Int)
    geo.setGlobalAttribValue("archivededges", [int(x) for x in archived])
    for panel in panels:
        if len(panel["pts"]) < 3 or panel.get("archived"):
            continue
        lines = [(eid, line, None) for k, run, eid, line in outline(panel)]
        inner = sorted(panel.get("internals") or (), key=lambda s: bool(s.get("baseline")))
        lines += [(eid, line, s) for s in inner if len(s["pts"]) >= 2 for k, run, eid, line in ioutline(s)]
        for k, (eid, line, s) in enumerate(lines):
            poly = geo.createPolygon(is_closed=False)
            for pt in geo.createPoints([(x, y, 0.0) for x, y, _ in line]):
                poly.addVertex(pt)
            poly.setAttribValue("panel", panel["name"])
            poly.setAttribValue("edge", k)
            poly.setAttribValue("edgeid", eid)
            for key in PANEL_PROPS:
                poly.setAttribValue(key, float(panel.get(key) or 0.0))
            poly.setAttribValue("fabric", panel.get("fabric") or DEFAULT_FABRIC)
            if s is not None:
                poly.setAttribValue("internal", 1)
                poly.setAttribValue("shape", s["sid"])
                poly.setAttribValue("hole", int(bool(s.get("hole")) and bool(s.get("closed"))))
                poly.setAttribValue("baseline", int(bool(s.get("baseline"))))


def _unique_name(panels, name):
    """`name`, or with a number after it when a panel has it already (panel1, panel2, ...)."""
    used = {p["name"] for p in panels}
    if name and name not in used:
        return name
    base = name or "panel"
    return next("%s%d" % (base, k) for k in range(1, len(used) + 2) if "%s%d" % (base, k) not in used)


def area(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))


def add_panel(panels, nextid, pts, name=None):
    """Append a panel made of [(x, y) or (x, y, kind) or (x, y, kind, any, hin, hout), ...]; -> nextid.  The outline
    is stored counter-clockwise, so every panel's cloth faces the same way (a reversed outline swaps the handles)."""
    pts = [(p[0], p[1], p[2] if len(p) > 2 else CORNER, handle(p, IN), handle(p, OUT)) for p in pts]
    if area(pts) < 0:
        pts = [(x, y, kind, hout, hin) for x, y, kind, hin, hout in [pts[0]] + pts[:0:-1]]
    name = _unique_name(panels, name)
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


# ---- numbers typed in the dialogs of the pattern tool (mm in the dialogs, m in the data)
def number(text, default=None):
    """A number typed in a dialog, or `default` when the field is empty or not a number."""
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return default


def is_on(text):
    """An on/off field of a dialog: on, yes, y, 1, true."""
    return str(text).strip().lower() in ("on", "yes", "y", "1", "true")


def changed(initial, typed):
    """The field was changed from what the dialog showed (as numbers when both are numbers)."""
    a, b = number(initial), number(typed)
    return (a is None) != (b is None) or (a is not None and abs(a - b) > 1e-9) or (a is None and str(initial).strip() != str(typed).strip())


def point_at_length(last, toward, length):
    """MD's Polygon length input: the point `length` (m) from `last` in the direction of `toward` (+x when toward is
    on last)."""
    dx, dy = toward[0] - last[0], toward[1] - last[1]
    d = math.hypot(dx, dy)
    dx, dy = (dx / d, dy / d) if d > 1e-12 else (1.0, 0.0)
    return (last[0] + dx * length, last[1] + dy * length)


def rect_size(shown, typed, lock):
    """Create Rectangle with Width and Height linked (MD: Lock Ratio): the field changed from `shown` (w, h) drives
    the other at the shown ratio; both changed: width drives.  Unlinked: as typed.  -> (w, h)."""
    w, h = typed
    if lock and shown[0] > 0 and shown[1] > 0:
        if changed(shown[0], w) or not changed(shown[1], h):
            h = w * shown[1] / shown[0]
        else:
            w = h * shown[0] / shown[1]
    return w, h


def typed_offset(shown, typed, direction):
    """MD's Distance Moved / X-Axis / Y-Axis dialog.  `shown` and `typed`: (distance, x, y) as shown and as typed (mm);
    a changed distance moves that far along `direction` (the drag, else +x), else X and Y are the move.  -> (dx, dy)
    in m, or None when a field is not a number."""
    vals = [number(t) for t in typed]
    if any(v is None for v in vals):
        return None
    if changed(shown[0], typed[0]):
        d = math.hypot(direction[0], direction[1])
        ux, uy = (direction[0] / d, direction[1] / d) if d > 1e-12 else (1.0, 0.0)
        return (ux * vals[0] / 1000, uy * vals[0] / 1000)
    return (vals[1] / 1000, vals[2] / 1000)


# ---- 2D affine maps (a, b, c, d, tx, ty): x' = a x + b y + tx, y' = c x + d y + ty
def apply(T, p):
    return (T[0] * p[0] + T[1] * p[1] + T[4], T[2] * p[0] + T[3] * p[1] + T[5])


def apply_vec(T, h):
    return None if h is None else (T[0] * h[0] + T[1] * h[1], T[2] * h[0] + T[3] * h[1])


def scale_T(anchor, sx, sy):
    return (sx, 0.0, 0.0, sy, anchor[0] * (1 - sx), anchor[1] * (1 - sy))


def rotate_T(c, ang):
    co, si = math.cos(ang), math.sin(ang)
    return (co, -si, si, co, c[0] - co * c[0] + si * c[1], c[1] - si * c[0] - co * c[1])


def place(p, orig, T):
    """Point p (a list) becomes point `orig` mapped by T: its position, and its handles by T's linear part."""
    p[0], p[1] = apply(T, orig)
    for side in (IN, OUT):
        set_handle(p, side, apply_vec(T, handle(orig, side)))


def fit(src, dst, reflect=False):
    """The rigid map (with a mirror when `reflect`) that takes the points src onto dst best (least squares).  -> T."""
    n = len(src)
    cs = (sum(p[0] for p in src) / n, sum(p[1] for p in src) / n)
    cd = (sum(p[0] for p in dst) / n, sum(p[1] for p in dst) / n)
    sxx = sxy = 0.0
    for p, q in zip(src, dst):
        ux, uy = p[0] - cs[0], (p[1] - cs[1]) * (-1 if reflect else 1)
        vx, vy = q[0] - cd[0], q[1] - cd[1]
        sxx += ux * vx + uy * vy
        sxy += ux * vy - uy * vx
    t = math.atan2(sxy, sxx)
    co, si = math.cos(t), math.sin(t)
    a, b, c, d = (co, si, si, -co) if reflect else (co, -si, si, co)
    return (a, b, c, d, cd[0] - a * cs[0] - b * cs[1], cd[1] - c * cs[0] - d * cs[1])


def bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def in_box(p, box):
    return box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]


def line_hits_box(line, box):
    """A polyline [(x, y, ...)] has a point in the box or a segment that crosses it (Liang-Barsky)."""
    for a, b in zip(line, line[1:]):
        t0, t1 = 0.0, 1.0
        dx, dy = b[0] - a[0], b[1] - a[1]
        for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
            if abs(p) < 1e-15:
                if q < 0:
                    t0, t1 = 1.0, 0.0
                    break
            else:
                r = q / p
                t0, t1 = (max(t0, r), t1) if p < 0 else (t0, min(t1, r))
        if t0 <= t1:
            return True
    return len(line) == 1 and in_box(line[0], box)


# ---- Polygon: Mirror Creation (MD ver5.1.0)
MIRROR = ("off", "local", "x", "y")


def mirror_axis(draft, mode):
    """The axis of Mirror Creation: through the first point; "x" horizontal, "y" vertical, "local" through the first
    and the last point.  -> (origin, unit direction) or None."""
    if mode not in ("local", "x", "y") or not draft:
        return None
    o = (draft[0][0], draft[0][1])
    if mode == "x":
        return o, (1.0, 0.0)
    if mode == "y":
        return o, (0.0, 1.0)
    dx, dy = draft[-1][0] - o[0], draft[-1][1] - o[1]
    d = math.hypot(dx, dy)
    return (o, (dx / d, dy / d)) if d > 1e-9 else None


def reflect(p, axis):
    (ox, oy), (ux, uy) = axis
    vx, vy = p[0] - ox, p[1] - oy
    k = 2 * (vx * ux + vy * uy)
    return (ox + k * ux - vx, oy + k * uy - vy)


def mirror_creation(draft, mode):
    """The outline Mirror Creation makes of the points drawn: they, then their mirror images in reverse order (the
    points on the axis once), handles mirrored.  -> [(x, y, kind, None, hin, hout)] (the draft as it is when off)."""
    axis = mirror_axis(draft, mode)
    out = [(p[0], p[1], p[2], None, handle(p, IN), handle(p, OUT)) for p in draft]
    if axis is None:
        return out
    (ox, oy), (ux, uy) = axis
    mir = lambda h: None if h is None else (lambda k: (k * ux - h[0], k * uy - h[1]))(2 * (h[0] * ux + h[1] * uy))
    for p in reversed(draft):
        off = abs((p[0] - ox) * uy - (p[1] - oy) * ux)
        if off > 1e-6:
            q = reflect(p, axis)
            out.append((q[0], q[1], p[2], None, mir(handle(p, OUT)), mir(handle(p, IN))))
    return out


# ---- Split Line (MD: Add Point/Split Line, Edit Curve Point)
def split_request(shown, typed, button):
    """What the Split Line dialog asks.  Fields (Line 1 mm, Line 2 mm, Ratio of Line 1 %, Segment Length mm, Number of
    Segments, Direction start / end / center) as shown and as typed; button 0 Split into Two Lines, 1 Split by Length,
    2 Uniform Split.  -> {"mode", "line1" | "line2" | "ratio" | "seglen", "count", "reverse"(, "center")} or None."""
    v = [number(t) for t in typed[:5]]
    way = str(typed[5]).strip().lower()
    req = {"reverse": is_on(way) or way in ("end", "e", "reverse")}
    if way in ("center", "centre", "c", "middle"):
        req["center"] = True
    if button == 0:
        req["mode"] = "two"
        if changed(shown[1], typed[1]) and not changed(shown[0], typed[0]) and v[1] is not None:
            req["line2"] = v[1] / 1000
        elif changed(shown[2], typed[2]) and not changed(shown[0], typed[0]) and v[2] is not None:
            req["ratio"] = v[2] / 100
        elif v[0] is not None:
            req["line1"] = v[0] / 1000
        else:
            return None
    elif button == 1:
        if v[3] is None or v[3] <= 0:
            return None
        req.update(mode="length", seglen=v[3] / 1000, count=int(v[4]) if v[4] and v[4] >= 1 else 0)
    elif button == 2:
        if v[4] is None or v[4] < 2:
            return None
        req.update(mode="uniform", count=int(v[4]))
    else:
        return None
    return req


def split_distances(L, req):
    """Distances (m) from the start of a line of length L where Split Line puts points.  "two": one point, Line 1 from
    the start (Line 2 from the end, or a ratio); "length": a point every Segment Length, Number of Segments of them
    (0: as many as fit); "uniform": Number of Segments equal pieces.  Reverse Direction measures from the end; center
    (Split by Length) lays the Segment Length pieces about the middle, so what is left over is shared by both ends."""
    mode = req["mode"]
    if mode == "two":
        d = [req["line1"] if "line1" in req else L - req["line2"] if "line2" in req else L * req["ratio"]]
    elif mode == "length" and req.get("center"):
        n = int(L / req["seglen"] + 1e-9)
        n = min(n, req["count"]) if req["count"] else n
        d = [(L - n * req["seglen"]) / 2 + req["seglen"] * k for k in range(n + 1)]
    elif mode == "length":
        n = int(L / req["seglen"] + 1e-9)
        d = [req["seglen"] * k for k in range(1, (min(n, req["count"]) if req["count"] else n) + 1)]
    else:
        d = [L * k / req["count"] for k in range(1, req["count"])]
    if req.get("reverse"):
        d = [L - x for x in d]
    return sorted(x for x in d if 1e-6 < x < L - 1e-6)


def as_bezier(panel, run):
    """The free curve (Catmull-Rom) spans of the edge through `run` get the Bezier handles of the same curve, so
    points can be put in without changing its shape.  A straight edge is left as it is."""
    pts = panel["pts"]
    ctrl = [pts[i] for i in run]
    if len(ctrl) < 3:
        return
    Bs = [(s, bezier(ctrl, s)) for s in range(len(ctrl) - 1) if not (handle(ctrl[s], OUT) or handle(ctrl[s + 1], IN))]
    for s, B in Bs:
        set_handle(ctrl[s], OUT, (B[1][0] - B[0][0], B[1][1] - B[0][1]))
        set_handle(ctrl[s + 1], IN, (B[2][0] - B[3][0], B[2][1] - B[3][1]))


def run_of(panel, eid):
    """Control indices of the edge with this id, or None."""
    return next((run for run, e in edges(panel) if e == eid), None)


def insert_at(panel, eid, q, kind, pid):
    """A new point (kind, id pid) on the edge `eid` at the place of its line nearest to q (see split)."""
    run = run_of(panel, eid)
    line = curve([panel["pts"][i] for i in run], 48)
    j = min(range(len(line) - 1), key=lambda j: _seg_near(q, line[j], line[j + 1])[0])
    return split(panel, run, line[j][2], _seg_near(q, line[j], line[j + 1])[1], kind, pid)


def chain_length(panel, eids):
    return sum(edge_length(panel, run_of(panel, e)) for e in eids)


def split_chain(panel, eids, distances, kind, nextid):
    """Split Line of the edges `eids` (in outline order), taken as one line (MD: several selected segments are one
    line): a point of `kind` at each distance (m) from the start of the first edge.  Curved edges keep their shape.
    -> (new point ids, nextid)."""
    lines = []
    for e in eids:
        run = run_of(panel, e)
        line = curve([panel["pts"][i] for i in run], 48)
        lines.append((e, line, sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:]))))
    todo, start = [], 0.0
    for e, line, L in lines:
        for d in distances:
            if start + 1e-6 < d < start + L - 1e-6:
                todo.append((e, d - start, along(line, (d - start) / L)))
        start += L
    for e in dict.fromkeys(t[0] for t in todo):
        as_bezier(panel, run_of(panel, e))
    ids = []
    for e, local, q in sorted(todo, key=lambda t: -t[1]):  # the farthest first: the edge keeps its start
        insert_at(panel, e, q, kind, nextid)
        ids.append(nextid)
        nextid += 1
    return ids, nextid


def chains(panel, eids):
    """The selected edges of a panel grouped into runs of neighbours in outline order.  -> [[edge id, ...]]."""
    order = [e for run, e in edges(panel)]
    on = [e in eids for e in order]
    if all(on):
        return [order]
    k0 = on.index(False)                                   # start after an unselected edge, so a run is not cut at 0
    out, cur = [], []
    for k in range(k0 + 1, k0 + 1 + len(order)):
        e = order[k % len(order)]
        if e in eids:
            cur.append(e)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


# ---- Delete a segment
def delete_segments(panel, eids):
    """MD's Delete of a selected segment: its curve points go and its two end corners become one corner at its
    middle (with the id of the end corner, so the next edge and its seams stay), keeping the panel a closed outline.
    A panel that would have fewer than 3 points keeps the segment.  -> (deleted, kept)."""
    done = kept = 0
    for eid in eids:
        pts = panel["pts"]
        run = run_of(panel, eid)
        if run is None:
            continue
        if run[0] == run[-1] or len(pts) - (len(run) - 1) < 3:
            kept += 1
            continue
        a, b = pts[run[0]], pts[run[-1]]
        m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, CORNER, b[3]]
        set_handle(m, IN, handle(a, IN))
        set_handle(m, OUT, handle(b, OUT))
        gone = {pts[i][3] for i in run[:-1]}
        panel["pts"] = [m if p is b else p for p in pts if p[3] not in gone]
        done += 1
    return done, kept


# ---- Linked Editing (MD: Clone Pattern with Linked Editing, Apply / Remove Linked Editing)
def _xy(pts):
    return [(p[0], p[1]) for p in pts]


def shape_changed(before, now):
    """The outline `now` is not `before` moved and turned as a whole (points, kinds and handles)."""
    if [(p[2], p[3]) for p in before] != [(p[2], p[3]) for p in now]:
        return True
    if not now:
        return False
    T = fit(_xy(before), _xy(now))
    if max(math.hypot(*(lambda q: (q[0] - p[0], q[1] - p[1]))(apply(T, o))) for o, p in zip(before, now)) > 1e-6:
        return True
    for o, p in zip(before, now):
        for side in (IN, OUT):
            h, g = apply_vec(T, handle(o, side)), handle(p, side)
            if (h is None) != (g is None) or (h and math.hypot(h[0] - g[0], h[1] - g[1]) > 1e-6):
                return True
    return False


def follow(lead, lead_before, fol, nextid):
    """The linked panel `fol` takes the shape of `lead`: the map from lead as it was to fol (a mirror for a symmetric
    link) is fitted on the linked points, and fol becomes lead mapped by it, point for point (new points of lead get
    new partners, partners of deleted points go).  -> nextid."""
    link = lead["link"]
    mirror = link["kind"] in (SYM, SYM_SEW)
    was = {p[3]: p for p in lead_before["pts"]}
    has = {p[3]: p for p in fol["pts"]}
    pairs = [(was[a], has[b]) for a, b in link["pairs"].items() if a in was and b in has]
    if not pairs:
        return nextid
    T = fit(_xy([a for a, b in pairs]), _xy([b for a, b in pairs]), mirror)
    new, ids = [], {}
    for p in lead["pts"]:
        fid = link["pairs"].get(p[3])
        if fid is None or fid not in has:
            fid, nextid = nextid, nextid + 1
        x, y = apply(T, p)
        q = [x, y, p[2], fid]
        hin, hout = apply_vec(T, handle(p, IN)), apply_vec(T, handle(p, OUT))
        set_handle(q, IN, hout if mirror else hin)
        set_handle(q, OUT, hin if mirror else hout)
        new.append(q)
        ids[p[3]] = fid
    if mirror:
        new.reverse()
    first = fol["pts"][0][3] if fol["pts"] else None   # the follower keeps its first point first
    k = next((i for i, q in enumerate(new) if q[3] == first), 0)
    fol["pts"] = new[k:] + new[:k]
    link["pairs"] = ids
    fol["link"] = {"to": lead["name"], "kind": link["kind"], "pairs": {b: a for a, b in ids.items()}}
    return nextid


def sync_links(panels, before, nextid):
    """After an edit: the partner of every linked panel whose shape changed (not only moved or turned) follows it
    (MD: Linked Editing edits both).  A panel whose partner is gone loses its link; when both partners changed,
    neither follows.  `before`: the panels before the edit.  An unfolded panel (Unfold Symmetric Editing) mirrors an
    edit of one half on the other.  -> nextid."""
    import garment_edit
    garment_edit.sync_unfold(panels, before)
    named = {p["name"]: p for p in panels}
    old = {p["name"]: p for p in before}
    done = set()
    for A in panels:
        link = A.get("link")
        if not link:
            continue
        B = named.get(link["to"])
        if B is None or B is A or (B.get("link") or {}).get("to") != A["name"]:
            A.pop("link")
            continue
        if A["name"] in done:
            continue
        done |= {A["name"], B["name"]}
        ca = A["name"] in old and shape_changed(old[A["name"]]["pts"], A["pts"])
        cb = B["name"] in old and shape_changed(old[B["name"]]["pts"], B["pts"])
        if ca != cb:
            lead, fol = (A, B) if ca else (B, A)
            nextid = follow(lead, old[lead["name"]], fol, nextid)
    return nextid


def other_name(panels, name, kind):
    """Name of a clone: the other side's name for a symmetric one (sleeve_l -> sleeve_r) when free, else numbered."""
    if kind in (SYM, SYM_SEW):
        from garment_arrange import mirror
        side = mirror(name)
        if side and side not in {p["name"] for p in panels}:
            return side
    return _unique_name(panels, name)


def clone_shapes(panels, names, kind, at):
    """Outlines the clones of the panels `names` would have with the centre of their box at `at`: mirrored about the
    vertical line through that centre for a symmetric clone.  -> {name: [point lists]} in each panel's order."""
    src = [p for p in panels if p["name"] in names]
    c = centre([q for p in src for q in p["pts"]])
    T = (-1.0 if kind in (SYM, SYM_SEW) else 1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    T = T[:4] + (at[0] - T[0] * c[0], at[1] - c[1])
    out = {}
    for p in src:
        pts = []
        for q in p["pts"]:
            r = list(apply(T, q)) + [q[2], q[3]]
            set_handle(r, IN, apply_vec(T, handle(q, IN)))
            set_handle(r, OUT, apply_vec(T, handle(q, OUT)))
            pts.append(r)
        out[p["name"]] = pts
    return out


def clone(panels, names, kind, at, nextid):
    """Clone Pattern with Linked Editing: a linked copy of each panel of `names` (see clone_shapes), outline stored
    counter-clockwise like every panel.  -> (clone names, nextid)."""
    made = []
    for name, pts in clone_shapes(panels, names, kind, at).items():
        mirror = kind in (SYM, SYM_SEW)
        new, pairs = [], {}
        for q in pts:
            r = [q[0], q[1], q[2], nextid]
            hin, hout = handle(q, IN), handle(q, OUT)
            set_handle(r, IN, hout if mirror else hin)
            set_handle(r, OUT, hin if mirror else hout)
            pairs[q[3]] = nextid
            nextid += 1
            new.append(r)
        if mirror:
            new.reverse()
        src = next(p for p in panels if p["name"] == name)
        cname = other_name(panels, name, kind)
        panels.append({"name": cname, "pts": new, "link": {"to": name, "kind": kind, "pairs": {b: a for a, b in pairs.items()}}})
        src["link"] = {"to": cname, "kind": kind, "pairs": pairs}
        made.append(cname)
    return made, nextid


def match(a, b, mirror):
    """Point pairs {id of a: id of b} that make b the image of a (mirrored when `mirror`), or None when b is not
    one: the same number and kinds of points, within 2 % of a's size after the best fit."""
    A, B = a["pts"], b["pts"]
    if len(A) != len(B) or len(A) < 2:
        return None
    order = B[::-1] if mirror else B
    best = None
    for k in range(len(order)):
        cand = order[k:] + order[:k]
        if any(p[2] != q[2] for p, q in zip(A, cand)):
            continue
        T = fit(_xy(A), _xy(cand), mirror)
        r = max(math.hypot(*(lambda u: (u[0] - q[0], u[1] - q[1]))(apply(T, p))) for p, q in zip(A, cand))
        if best is None or r < best[0]:
            best = (r, cand)
    box = bbox(A)
    if best is None or best[0] > 0.02 * math.hypot(box[2] - box[0], box[3] - box[1]):
        return None
    return {p[3]: q[3] for p, q in zip(A, best[1])}


def link(panels, a, b, kind, nextid):
    """Apply Linked Editing to two existing panels (names a, b): b becomes exactly the image of a.  -> (ok, nextid)."""
    A = next(p for p in panels if p["name"] == a)
    B = next(p for p in panels if p["name"] == b)
    pairs = match(A, B, kind in (SYM, SYM_SEW))
    if pairs is None:
        return False, nextid
    for P in (A, B):                                       # links they had before go
        old = P.pop("link", None)
        if old:
            other = next((p for p in panels if p["name"] == old["to"]), None)
            if other is not None:
                other.pop("link", None)
    A["link"] = {"to": b, "kind": kind, "pairs": pairs}
    B["link"] = {"to": a, "kind": kind, "pairs": {v: k for k, v in pairs.items()}}
    return True, follow(A, A, B, nextid)


def unlink(panels, names):
    """Remove Linked Editing from these panels and their partners.  -> the names unlinked."""
    gone = set()
    for p in panels:
        if p["name"] in names and p.get("unfold"):        # Unfold Symmetric Editing is released too
            p.pop("unfold")
            gone.add(p["name"])
        if p["name"] in names and p.get("link"):
            gone |= {p["name"], p["link"]["to"]}
    for p in panels:
        if p["name"] in gone:
            p.pop("link", None)
    return sorted(gone)


# ---- the seams of Garment Sew with a symmetric link with sewing
# Seamline Property of a seam (MD's Property Editor of a sewing line): Garment Sew's multiparm parameters
SEAM_PARMS = ("sname", "turned", "foldangle", "foldstrength", "tensiontype", "tension", "ratio", "sublayer", "hidden", "pressed")
FULL = (0.0, 1.0)


def _range(sew, name, i):
    pt = sew.parmTuple("%s%d" % (name, i))
    if pt is None:
        return FULL
    r = pt.eval()
    return (min(r), max(r))


def seam_rows(sew):
    """The seams of a Garment Sew node: [{"a", "b", "flip", "panela", "panelb", "posa", "posb", "ra", "rb", "hidden"}];
    ra / rb: the stretch (t0, t1) of each edge that is sewn (fractions of its length from its start)."""
    rows = []
    for i in range(1, sew.evalParm("seams") + 1):
        rows.append({"a": sew.evalParm("edgea%d" % i), "b": sew.evalParm("edgeb%d" % i), "flip": sew.evalParm("flip%d" % i),
                     "panela": sew.evalParm("panela%d" % i), "panelb": sew.evalParm("panelb%d" % i),
                     "posa": sew.parmTuple("posa%d" % i).eval(), "posb": sew.parmTuple("posb%d" % i).eval(),
                     "ra": _range(sew, "rangea", i), "rb": _range(sew, "rangeb", i),
                     "hidden": bool(sew.parm("hidden%d" % i) and sew.evalParm("hidden%d" % i))})
    return rows


def overlaps(r, q, tol=1e-4):
    """Two stretches (t0, t1) of one edge share more than a point."""
    return min(r[1], q[1]) - max(r[0], q[0]) > tol


def _taken(sewn, e, r):
    return any(overlaps(r, q) for q in sewn.get(e, ()))


def _sewn(rows):
    """{edge id: [stretch, ...]} of these seams."""
    out = {}
    for r in rows:
        out.setdefault(r["a"], []).append(r.get("ra", FULL))
        out.setdefault(r["b"], []).append(r.get("rb", FULL))
    return out


def copy_seam_props(sew, src, dst):
    """Seam dst (from 1) gets the Seamline Property of seam src (from 1)."""
    for name in SEAM_PARMS:
        a, b = sew.parm("%s%d" % (name, src)), sew.parm("%s%d" % (name, dst))
        if a is not None and b is not None:
            b.set(a.eval())


def mirror_edge(panels, eid):
    """The edge of the symmetric partner (linked with sewing) that is the mirror image of edge `eid`, or None.  The
    mirror runs the other way, so it starts at the partner of this edge's end corner."""
    for p in panels:
        run = run_of(p, eid) if p.get("link") and p["link"]["kind"] == SYM_SEW else None
        if run is not None:
            return p["link"]["pairs"].get(p["pts"][run[-1]][3]), p["link"]["to"]
        run = run_of(p, eid) if p.get("unfold") and p["unfold"].get("sew") else None
        if run is not None:                                # Unfold Symmetric Editing with Sewing: the other half
            return p["unfold"]["pairs"].get(p["pts"][run[-1]][3]), p["name"]
    return None


def mirrored_seam(rows, panels, row):
    """The seam that mirrors `row` through symmetric links with sewing: (edge a, edge b, panel a, panel b) or None
    when one side has no partner or the mirror is the seam itself."""
    ma, mb = mirror_edge(panels, row["a"]), mirror_edge(panels, row["b"])
    if ma is None or mb is None or ma[0] is None or mb[0] is None or {ma[0], mb[0]} == {row["a"], row["b"]}:
        return None
    return ma[0], mb[0], ma[1], mb[1]


def _flip_range(r):
    """The stretch of the mirror edge, which runs the other way."""
    return (round(1.0 - r[1], 6), round(1.0 - r[0], 6))


def mirror_seams(sew, panels):
    """Garment Sew gets the mirror image of every seam on a panel with a symmetric link with sewing whose mirror is
    missing (both of its stretches free).  Mirror images run the other way on both sides, so Reverse stays; the
    stretches are mirrored along their edges and the Seamline Property is copied.  -> seams added."""
    rows = seam_rows(sew)
    sewn = _sewn(rows)
    added = 0
    for i, r in enumerate(list(rows), 1):
        m = mirrored_seam(rows, panels, r)
        if m is None:
            continue
        ra, rb = _flip_range(r["ra"]), _flip_range(r["rb"])
        if _taken(sewn, m[0], ra) or _taken(sewn, m[1], rb):
            continue
        n = sew.evalParm("seams") + 1
        sew.parm("seams").set(n)
        sew.parm("edgea%d" % n).set(m[0]); sew.parm("edgeb%d" % n).set(m[1]); sew.parm("flip%d" % n).set(r["flip"])
        sew.parm("panela%d" % n).set(m[2]); sew.parm("panelb%d" % n).set(m[3])
        sew.parmTuple("posa%d" % n).set((1 - r["posa"][0], r["posa"][1])); sew.parmTuple("posb%d" % n).set((1 - r["posb"][0], r["posb"][1]))
        if sew.parmTuple("rangea%d" % n) is not None:
            sew.parmTuple("rangea%d" % n).set(ra); sew.parmTuple("rangeb%d" % n).set(rb)
        copy_seam_props(sew, i, n)
        sewn.setdefault(m[0], []).append(ra); sewn.setdefault(m[1], []).append(rb)
        rows.append({"a": m[0], "b": m[1], "ra": ra, "rb": rb})
        added += 1
    return added


def add_seams(sew, rows):
    """Garment Sew gets these seams: [(edge a, edge b, reverse, panel a, panel b[, stretch a, stretch b])] by edge id
    (stretch: (t0, t1), the whole edge when not given).  A seam on a stretch that is sewn already is left out.  -> how
    many were added."""
    sewn = _sewn(seam_rows(sew))
    added = 0
    for row in rows:
        ea, eb, flip, pa, pb = row[:5]
        ra, rb = (tuple(row[5]), tuple(row[6])) if len(row) > 6 else (FULL, FULL)
        if (ea == eb and overlaps(ra, rb)) or _taken(sewn, ea, ra) or _taken(sewn, eb, rb):
            continue
        n = sew.evalParm("seams") + 1
        sew.parm("seams").set(n)
        sew.parm("edgea%d" % n).set(int(ea)); sew.parm("edgeb%d" % n).set(int(eb)); sew.parm("flip%d" % n).set(int(bool(flip)))
        sew.parm("panela%d" % n).set(pa); sew.parm("panelb%d" % n).set(pb)
        if sew.parmTuple("rangea%d" % n) is not None:
            sew.parmTuple("rangea%d" % n).set(ra); sew.parmTuple("rangeb%d" % n).set(rb)
        sewn.setdefault(ea, []).append(ra); sewn.setdefault(eb, []).append(rb)
        added += 1
    return added


def drop_seams(sew, eids):
    """The seams of Garment Sew on any of the edges `eids` go.  -> how many."""
    eids = set(eids)
    gone = [i for i, r in enumerate(seam_rows(sew), 1) if r["a"] in eids or r["b"] in eids]
    for i in reversed(gone):
        sew.parm("seams").removeMultiParmInstance(i - 1)
    return len(gone)


def mirror_of_seam(sew, panels, index):
    """Index (0-based) of the seam that mirrors seam `index` through a symmetric link with sewing, or None."""
    rows = seam_rows(sew)
    r = rows[index]
    m = mirrored_seam(rows, panels, r)
    if m is None:
        return None
    want = {(m[0], _flip_range(r["ra"])), (m[1], _flip_range(r["rb"]))}
    same = [i for i, q in enumerate(rows) if i != index and {q["a"], q["b"]} == {m[0], m[1]}]
    exact = [i for i in same if all(any(e == rows[i][k] and abs(w[0] - rr[0]) < 1e-3 and abs(w[1] - rr[1]) < 1e-3 for e, w in want)
                                    for k, rr in (("a", rows[i]["ra"]), ("b", rows[i]["rb"])))]
    return (exact or same or [None])[0]


# ---- seams on stretches of edges (MD: Free Sewing, 1:N Segment / Free Sewing, Edit Sewing Line Length), shared by
# the 2D sewing tool and the 3D window's Segment Sewing.  `geo`: the edges Garment Sew takes in (one polyline per edge)
def arc(prim):
    """(vertex positions (N, 2), cumulative lengths (N,)) of an edge polyline."""
    P = [v.point().position() for v in prim.vertices()]
    P = [(p[0], p[1]) for p in P]
    cum = [0.0]
    for a, b in zip(P, P[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return P, cum


def at_fraction(prim, f):
    """The point (x, y) a fraction f of the edge's length from its start."""
    P, cum = arc(prim)
    L = cum[-1]
    t = min(1.0, max(0.0, f)) * L
    for k in range(len(P) - 1):
        if cum[k + 1] >= t or k == len(P) - 2:
            seg = cum[k + 1] - cum[k]
            u = (t - cum[k]) / seg if seg > 0 else 0.0
            return (P[k][0] + (P[k + 1][0] - P[k][0]) * u, P[k][1] + (P[k + 1][1] - P[k][1]) * u)
    return P[0]


def fraction_of(prim, q):
    """Fraction of the edge's length from its start to its point nearest to q, and the distance to it."""
    P, cum = arc(prim)
    L = cum[-1] or 1.0
    best = (float("inf"), 0.0)
    for k in range(len(P) - 1):
        a, b = P[k], P[k + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        d2 = dx * dx + dy * dy
        u = min(1.0, max(0.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / d2)) if d2 > 0 else 0.0
        d = math.hypot(a[0] + u * dx - q[0], a[1] + u * dy - q[1])
        if d < best[0]:
            best = (d, (cum[k] + u * (cum[k + 1] - cum[k])) / L)
    return best[1], best[0]


def stretch_rel(geo, prim, end):
    """What a seam side stores as its position: the point a quarter of the way along the edge from `end`, relative to
    its panel's bounding box (Garment Sew's direction rule: which half of the edge it lies in)."""
    anchor = prim.positionAtInterior(0.25 if end == 0 else 0.75, 0)
    box = geo.primBoundingBox("@panel=%s" % prim.attribValue("panel"))
    mn, size = box.minvec(), box.sizevec()
    return tuple(round((anchor[i] - mn[i]) / size[i], 4) if size[i] > 1e-9 else 0.0 for i in range(2))


def sewn_stretches(sew):
    """{edge prim number: [(t0, t1, seam index from 0), ...]} of what Garment Sew sews now (its output)."""
    out = {}
    geo = sew.geometry()
    if geo is None or geo.findPrimAttrib("st0") is None:
        return out
    for p in geo.prims():
        for t0, t1, i in zip(p.attribValue("st0"), p.attribValue("st1"), p.attribValue("sidx")):
            out.setdefault(p.number(), []).append((t0, t1, i))
    return out


def split_chains(A, B, groups=None):
    """MD's 1:N Segment / Free Sewing: a chain of stretches A sewn to a chain B.  Both are cut where either has a
    break, in proportion to length, so each piece of one meets the piece of the other at the same place.  A stretch
    is (edge, from t, to t, length) (from > to: walked against the edge's direction).  groups: (sizes of A's
    groups, sizes of B's) of the stretches picked as one (a segment); when one side is a single group and the other
    has N, the single one is cut into N equal parts (MD's 1:N Segment Sewing), each group of the other side taking
    one.  -> [(a edge, a from, a to, b edge, b from, b to)]."""
    def marks(chain, sizes=None):
        if sizes and len(sizes) > 1:                   # group k of N covers k/N .. (k+1)/N, in proportion inside it
            out, i, N = [0.0], 0, len(sizes)
            for k, size in enumerate(sizes):
                part = chain[i:i + size]
                total, s = sum(c[3] for c in part), 0.0
                for c in part:
                    s += c[3]
                    out.append((k + (s / total if total > 0 else 1.0)) / N)
                i += size
            out[-1] = 1.0
            return out
        total = sum(c[3] for c in chain)
        out, s = [0.0], 0.0
        for c in chain:
            s += c[3]
            out.append(s / total if total > 0 else 1.0)
        out[-1] = 1.0
        return out
    ga, gb = groups if groups else (None, None)
    equal_a = bool(ga and gb and len(gb) == 1 and len(ga) > 1)
    equal_b = bool(ga and gb and len(ga) == 1 and len(gb) > 1)
    ma, mb = marks(A, ga if equal_a else None), marks(B, gb if equal_b else None)
    tol = 1e-6                                         # marks of both sides closer than this are one cut (float noise)
    cuts = []
    for x in sorted(ma + mb):
        if not cuts or x - cuts[-1] > tol:
            cuts.append(x)
    cuts[-1] = 1.0

    def local(chain, m, u0, u1):
        j = max(k for k in range(len(chain)) if m[k] <= u0 + tol)
        e, t0, t1, _ = chain[j]
        span = m[j + 1] - m[j]

        def f(u):
            if abs(u - m[j]) <= tol:
                return t0
            if abs(u - m[j + 1]) <= tol:
                return t1
            return t0 + (t1 - t0) * min(max((u - m[j]) / span if span > 0 else 0.0, 0.0), 1.0)
        return e, f(u0), f(u1)
    return [local(A, ma, u0, u1) + local(B, mb, u0, u1) for u0, u1 in zip(cuts, cuts[1:])]


def add_pieces(sew, geo, pieces):
    """Garment Sew gets a seam for each piece (prim a, a from, a to, prim b, b from, b to) (hou.Prim of `geo`; a from
    meets b from).  -> the numbers (from 1) of the seams added.  Raises ValueError when a piece lies on a stretch that
    is sewn already."""
    taken = sewn_stretches(sew)
    mine = {}
    for pa, a0, a1, pb, b0, b1 in pieces:
        for prim, r in ((pa, (min(a0, a1), max(a0, a1))), (pb, (min(b0, b1), max(b0, b1)))):
            if any(overlaps(r, q[:2]) for q in list(taken.get(prim.number(), ())) + mine.get(prim.number(), [])):
                raise ValueError("%s edge %d is sewn there already" % (prim.attribValue("panel"), prim.attribValue("edge")))
            mine.setdefault(prim.number(), []).append(r)
    ids = geo.findPrimAttrib("edgeid") is not None
    made = []
    for pa, a0, a1, pb, b0, b1 in pieces:
        ends = (0 if a0 <= a1 else 1, 0 if b0 <= b1 else 1)
        n = sew.evalParm("seams") + 1
        sew.parm("seams").set(n)
        for side, prim, end, r in (("a", pa, ends[0], (a0, a1)), ("b", pb, ends[1], (b0, b1))):
            sew.parm("panel%s%d" % (side, n)).set(prim.attribValue("panel"))
            sew.parmTuple("pos%s%d" % (side, n)).set(stretch_rel(geo, prim, end))
            sew.parmTuple("range%s%d" % (side, n)).set((round(min(r), 6), round(max(r), 6)))
        if ids:
            eids = [pa.attribValue("edgeid"), pb.attribValue("edgeid")]
            if all(i >= 0 and len(geo.globPrims("@edgeid=%d" % i)) == 1 for i in eids):
                sew.parm("edgea%d" % n).set(eids[0]); sew.parm("edgeb%d" % n).set(eids[1])
                sew.parm("flip%d" % n).set(int(ends[0] != ends[1]))
        made.append(n)
    return made


def contour(geo, prim):
    """The outline edges (prim numbers, in order) of the panel piece `prim` belongs to, or None for an internal line."""
    if geo.findPrimAttrib("internal") is not None and prim.attribValue("internal"):
        return None
    pn = prim.attribValue("panel")
    ring = [p for p in geo.globPrims("@panel=%s" % pn) if geo.findPrimAttrib("internal") is None or not p.attribValue("internal")]
    ring.sort(key=lambda p: p.attribValue("edge"))
    return [p.number() for p in ring]


def walk(geo, start, end):
    """The stretches from (edge prim number, t) `start` to `end` along the outline (the shorter way round; on one
    edge: straight there): [(prim number, from t, to t)], or None when they are not on one outline."""
    (pa, ta), (pb, tb) = start, end
    if pa == pb:
        return [(pa, ta, tb)] if abs(tb - ta) > 1e-6 else []
    ring = contour(geo, geo.prim(pa))
    if ring is None or pb not in ring:
        return None
    n, i, j = len(ring), ring.index(pa), ring.index(pb)
    fwd = [(pa, ta, 1.0)] + [(ring[(i + k) % n], 0.0, 1.0) for k in range(1, (j - i) % n)] + [(pb, 0.0, tb)]
    bwd = [(pa, ta, 0.0)] + [(ring[(i - k) % n], 1.0, 0.0) for k in range(1, (i - j) % n)] + [(pb, 1.0, tb)]
    size = lambda ch: sum(geo.prim(e).intrinsicValue("measuredperimeter") * abs(t1 - t0) for e, t0, t1 in ch)
    best = fwd if size(fwd) <= size(bwd) else bwd
    return [c for c in best if abs(c[2] - c[1]) > 1e-6]


def point_along(geo, start, direction, length):
    """The place `length` (m) from `start` (edge prim number, t) along its outline (direction +1: the way the edges run,
    -1: against it); on an internal line it stops at the line's end.  -> (prim number, t)."""
    e, t = start
    ring = contour(geo, geo.prim(e))
    left = length
    for _ in range(len(ring) + 1 if ring else 1):
        per = max(geo.prim(e).intrinsicValue("measuredperimeter"), 1e-12)
        room = per * ((1.0 - t) if direction > 0 else t)
        if left <= room or ring is None:
            return e, min(1.0, max(0.0, t + direction * left / per))
        left -= room
        e = ring[(ring.index(e) + direction) % len(ring)]
        t = 0.0 if direction > 0 else 1.0
    return e, t


def chain_len(geo, chain):
    return sum(geo.prim(e).intrinsicValue("measuredperimeter") * abs(t1 - t0) for e, t0, t1 in chain)


def sew_chains(sew, geo, A, B, groups=None):
    """Sew the chain of stretches A [(prim number, from, to)] to the chain B, cut in proportion to length (1:N);
    groups (split_chains): one segment to N cut into N equal parts.  -> the numbers of the seams added."""
    measure = lambda ch: [(e, t0, t1, geo.prim(e).intrinsicValue("measuredperimeter") * abs(t1 - t0)) for e, t0, t1 in ch]
    pieces = split_chains(measure(A), measure(B), groups)
    return add_pieces(sew, geo, [(geo.prim(a), a0, a1, geo.prim(b), b0, b1) for a, a0, a1, b, b0, b1 in pieces])


def sewn_panels(sew, panels):
    """MD: Select All Sewn Patterns (Ctrl+Alt+A, a double click): the panels `panels` and every panel joined to them
    through any chain of Garment Sew's seams (zippers' seams too; pipings and buttons are not seams).  -> sorted
    names."""
    pairs = [(r["panela"], r["panelb"]) for r in seam_rows(sew) if r["panela"] and r["panelb"]]
    seen = set(panels)
    todo = list(seen)
    while todo:
        p = todo.pop()
        for a, b in pairs:
            for x, y in ((a, b), (b, a)):
                if x == p and y not in seen:
                    seen.add(y)
                    todo.append(y)
    return sorted(seen)


def _set_range(sew, side, i, r):
    sew.parmTuple("range%s%d" % (side, i)).set((round(min(r), 6), round(max(r), 6)))


def add_points_at_seam(pattern, sew, index, ends=(True, True)):
    """MD: Edit Sewing > Add Point to Pattern on Start / End: a corner point on the outline where seam `index` (from
    1) starts and / or ends on each of its two edges, unless one is there already (the stretch ends at a corner).
    The edge splits in two (the new edge's id is the new point's id); every seam on it is carried over to the part
    it lies on, one over the new point is cut in two (its other side in proportion).  One undo step.
    -> the new point ids."""
    rows = seam_rows(sew)
    if not 1 <= index <= len(rows):
        raise ValueError("no seam %d" % index)
    panels, nextid = load(pattern)
    made = []
    with hou.undos.group("Garment Sew: Add Point to Pattern on Start/End"):
        for side in ("a", "b"):
            row = seam_rows(sew)[index - 1]
            eid, r = row[side], row["r" + side]
            cuts = sorted({t for t, on in zip(r, ends) if on and 1e-4 < t < 1 - 1e-4})
            scale = 1.0                                    # the part of the original edge `eid` is now
            for t in reversed(cuts):                       # the farthest first: the first part keeps the id
                t = t / scale
                own = edge_owner(panels, eid)
                if own is None or own[1] is not None:
                    raise ValueError("edge %d is not on a pattern outline" % eid)
                panel, run = own[0], own[2]
                q = along(curve([panel["pts"][i] for i in run], 48), t)
                total = edge_length(panel, run)
                as_bezier(panel, run)
                insert_at(panel, eid, q, CORNER, nextid)
                new, nextid = nextid, nextid + 1
                f = edge_length(panel, run_of(panel, eid)) / max(total, 1e-12)
                scale *= f
                made.append(new)
                _split_seams(sew, eid, new, f)
        store(pattern, panels, nextid)
    return made


def _split_seams(sew, eid, new, f):
    """Seams on edge `eid`, cut at fraction f into eid (0 .. f) and `new` (f .. 1), moved to the part they lie on."""
    i = 1
    while i <= sew.evalParm("seams"):
        for side, other in (("a", "b"), ("b", "a")):
            if sew.evalParm("edge%s%d" % (side, i)) != eid:
                continue
            r0, r1 = sew.parmTuple("range%s%d" % (side, i)).eval()
            lo, hi = min(r0, r1), max(r0, r1)
            if hi <= f + 1e-6:
                _set_range(sew, side, i, (lo / f, hi / f))
            elif lo >= f - 1e-6:
                sew.parm("edge%s%d" % (side, i)).set(new)
                _set_range(sew, side, i, ((lo - f) / (1 - f), (hi - f) / (1 - f)))
            else:                                          # over the new point: two seams
                o0, o1 = sew.parmTuple("range%s%d" % (other, i)).eval()
                u = (f - lo) / (hi - lo)
                flip = bool(sew.evalParm("flip%d" % i))
                # the other side's stretch runs with this one's (or against it when the seam is reversed)
                om = o0 + (o1 - o0) * (u if not flip else 1 - u)
                first = (min(o0, om), max(o0, om)) if not flip else (min(om, o1), max(om, o1))
                second = (min(om, o1), max(om, o1)) if not flip else (min(o0, om), max(o0, om))
                n = sew.evalParm("seams") + 1
                sew.parm("seams").set(n)
                for t in sew.parmTemplateGroup().find("seams").parmTemplates():
                    nm = t.name().replace("#", "")
                    src, dst = sew.parmTuple("%s%d" % (nm, i)), sew.parmTuple("%s%d" % (nm, n))
                    if src is not None and dst is not None:
                        try:
                            dst.set(src.eval())
                        except hou.OperationFailed:
                            pass
                _set_range(sew, side, i, (lo / f, 1.0))
                _set_range(sew, other, i, first)
                sew.parm("edge%s%d" % (side, n)).set(new)
                _set_range(sew, side, n, (0.0, (hi - f) / (1 - f)))
                _set_range(sew, other, n, second)
            break
        i += 1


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


# ---- a panel's simulation properties (MD: Property Editor > Simulation Properties of a pattern)
def panel_properties(node, name):
    """{"pdist": m or None, "cthick": m or None} of the panel `name` (None: it takes Garment Mesh's Edge Length /
    Garment Sim's thickness)."""
    panels, _ = load(node)
    panel = next((p for p in panels if p["name"] == name), None)
    if panel is None:
        raise ValueError("no panel %r" % name)
    return {k: panel.get(k) for k in PANEL_PROPS}


def set_panel_properties(node, names, **values):
    """Give the panels `names` (a name or a list) their own pdist / cthick (metres; 0 or None: back to the
    inherited value).  Particle Distance is held to MD's 0.8 - 700 mm.  One undo step."""
    names = [names] if isinstance(names, str) else list(names)
    panels, nextid = load(node)
    found = [p for p in panels if p["name"] in names]
    if len(found) != len(set(names)):
        raise ValueError("no panel %s" % sorted(set(names) - {p["name"] for p in found}))
    for p in found:
        for key, v in values.items():
            if key not in PANEL_PROPS:
                raise ValueError("unknown panel property %r" % key)
            if not v or v <= 0.0:
                p.pop(key, None)
            else:
                p[key] = min(max(float(v), PDIST_RANGE[0]), PDIST_RANGE[1]) if key == "pdist" else float(v)
    with hou.undos.group("Panel Simulation Properties"):
        store(node, panels, nextid)
    return found


def menu_panel_names(node):
    """Menu of Garment Pattern's Panel (Simulation Properties): the panels' names."""
    panels, _ = load(node)
    return [x for p in panels for x in (p["name"], p["name"])]


def props_to_parms(node):
    """Panel menu callback: show the chosen panel's values (0: inherited)."""
    name = node.evalParm("proppanel")
    try:
        v = panel_properties(node, name)
    except ValueError:
        return
    node.parm("ppdist").set(v["pdist"] or 0.0)
    node.parm("pcthick").set(v["cthick"] or 0.0)


def props_from_parms(node):
    """Particle Distance / Collision Thickness callback: store them on the chosen panel."""
    name = node.evalParm("proppanel")
    if name:
        set_panel_properties(node, name, pdist=node.evalParm("ppdist"), cthick=node.evalParm("pcthick"))
        props_to_parms(node)                               # shows the value as held to the range


# ---- a panel's fabric (MD: Property Editor > Fabric of a pattern; the fabrics are Garment Sim's Fabric List)
def panel_fabric(node, name):
    """The fabric name of the panel `name` (Default_Fabric when it names none)."""
    panels, _ = load(node)
    panel = next((p for p in panels if p["name"] == name), None)
    if panel is None:
        raise ValueError("no panel %r" % name)
    return panel.get("fabric") or DEFAULT_FABRIC


def set_panel_fabric(node, names, fabric):
    """Give the panels `names` (a name or a list) the fabric `fabric` (a name of Garment Sim's Fabric List; "" or
    Default_Fabric: the default).  One undo step."""
    names = [names] if isinstance(names, str) else list(names)
    panels, nextid = load(node)
    found = [p for p in panels if p["name"] in names]
    if len(found) != len(set(names)):
        raise ValueError("no panel %s" % sorted(set(names) - {p["name"] for p in found}))
    for p in found:
        if not fabric or fabric == DEFAULT_FABRIC:
            p.pop("fabric", None)
        else:
            p["fabric"] = str(fabric)
    with hou.undos.group("Panel Fabric"):
        store(node, panels, nextid)
    return found


def replace_fabric(node, old, new=DEFAULT_FABRIC):
    """Panels of fabric `old` get `new` (a fabric deleted from or renamed in the Fabric List).  -> their names."""
    panels, nextid = load(node)
    hit = [p for p in panels if (p.get("fabric") or DEFAULT_FABRIC) == old]
    if hit:
        for p in hit:
            if not new or new == DEFAULT_FABRIC:
                p.pop("fabric", None)
            else:
                p["fabric"] = new
        with hou.undos.group("Replace Fabric %s" % old):
            store(node, panels, nextid)
    return [p["name"] for p in hit]


def fabric_to_parms(node):
    """Panel menu callback (with props_to_parms): show the chosen panel's fabric."""
    name = node.evalParm("proppanel")
    if node.parm("pfabric") is None:
        return
    try:
        node.parm("pfabric").set(panel_fabric(node, name))
    except ValueError:
        return


def fabric_from_parms(node):
    """Fabric callback: store it on the chosen panel."""
    name = node.evalParm("proppanel")
    if name:
        set_panel_fabric(node, name, node.evalParm("pfabric"))


# ---- Property Editor (MD: the properties of the selected patterns) and Select All with Same Property
SAME_KEYS = ("fabric", "pdist", "cthick")


def panel_value(panel, key):
    """A panel's value of a Property Editor key: its fabric (Default_Fabric when none) or its own pdist / cthick
    (None: inherited)."""
    if key == "fabric":
        return panel.get("fabric") or DEFAULT_FABRIC
    if key in PANEL_PROPS:
        v = panel.get(key)
        return round(float(v), 7) if v else None
    raise ValueError("unknown panel property %r" % key)


def same_property(panels, names, key):
    """Names of all panels whose value of `key` (fabric, pdist, cthick) is one of the values of the panels `names`
    (MD: Select All with Same Property)."""
    names = [names] if isinstance(names, str) else list(names)
    want = {panel_value(p, key) for p in panels if p["name"] in names}
    return [p["name"] for p in panels if panel_value(p, key) in want] if want else []


def panel_sheet(panels, names, arrange=None):
    """Rows of the Property Editor for the panels `names`: name, Particle Distance and Collision Thickness (own value or
    "inherited"), Fabric, Flip and Flat (from the Garment Arrange node when given: the row's own or its point's) and the
    Linked Editing state."""
    import garment_arrange as ga
    rows = []
    points = {}
    if arrange is not None:
        g = arrange.inputGeometry(1)                       # Garment Avatar's arrangement points
        points = ga.read_points(g) if g is not None and g.findPointAttrib("name") is not None else {}
    by = {p["name"]: p for p in panels}
    for name in names:
        p = by.get(name)
        if p is None:
            continue
        row = {"name": name, "pdist": p.get("pdist"), "cthick": p.get("cthick"), "fabric": p.get("fabric") or DEFAULT_FABRIC,
               "linked": "%s with %s" % (LINK_KINDS.get(p["link"]["kind"], "linked"), p["link"]["to"]) if p.get("link") else "not linked",
               "layer": int(p.get("layer") or 0), "shrink": tuple(p.get("shrink") or (100.0, 100.0)), "frozen": bool(p.get("frozen")),
               "deactivate": p.get("deactivate"), "solidify": float(p.get("solidify") or 0.0)}
        if arrange is not None:
            r = ga.panel_row(arrange, name)
            row["flip"], row["flat"] = ga.resolved(r, points.get(r["point"], {}))
            row["point"] = r["point"]
        rows.append(row)
    return rows


def sheet_text(rows):
    """The Property Editor's rows as text (one panel a line)."""
    def mm(v):
        return "inherited" if not v else "%.1f mm" % (v * 1000.0)
    out = []
    for r in rows:
        s = "%s: Fabric %s, Particle Distance %s, Collision Thickness %s, %s" % (r["name"], r["fabric"], mm(r["pdist"]), mm(r["cthick"]), r["linked"])
        if "layer" in r:                                   # Layer and simulation state (garment_layer)
            s += ", Layer %d, Shrinkage %g / %g %%%s%s%s" % (r["layer"], r["shrink"][0], r["shrink"][1], ", Frozen" if r["frozen"] else "",
                                                             ", Deactivated (%s)" % ("Pattern Only" if r["deactivate"] == "pattern" else "Pattern & Sewing") if r["deactivate"] else "",
                                                             ", Solidify %g" % r["solidify"] if r["solidify"] else "")
        if "flip" in r:
            s += ", Flip %s, Flat %s (point %s)" % ("on" if r["flip"] else "off", "on" if r["flat"] else "off", r["point"] or "none")
        out.append(s)
    return "\n".join(out)


def edit_properties(node, names, fabrics=None, arrange=None, ui=None):
    """Property Editor of the panels `names`: one dialog with Fabric, Particle Distance (mm) and Collision Thickness
    (mm) prefilled with the first panel's (blank: mixed, kept); what is typed is set on all of them.  `fabrics`: the
    Fabric List's names (a typed name not in it is refused).  -> the values set ({} when cancelled)."""
    ui = ui or hou.ui
    panels, _ = load(node)
    rows = panel_sheet(panels, names, arrange)
    if not rows:
        return {}

    def common(key):
        vals = {r[key] for r in rows}
        return vals.pop() if len(vals) == 1 else None
    fab, pd, ct = common("fabric"), common("pdist"), common("cthick")
    labels = ("Fabric", "Particle Distance (mm, 0: inherited)", "Collision Thickness (mm, 0: inherited)", "Layer",
              "Shrinkage Weft (%)", "Shrinkage Warp (%)")
    def mm(key, v):                                         # blank when the panels differ
        return "" if len({r[key] for r in rows}) > 1 else "%g" % ((v or 0.0) * 1000.0)

    def same(key, fmt, k=None):
        vals = {r[key] if k is None else r[key][k] for r in rows}
        return fmt % vals.pop() if len(vals) == 1 else ""
    initial = (fab or "", mm("pdist", pd), mm("cthick", ct), same("layer", "%d"), same("shrink", "%g", 0), same("shrink", "%g", 1))
    button, typed = ui.readMultiInput(sheet_text(rows), labels, buttons=("Apply", "Cancel"), default_choice=0, close_choice=1,
                                      title="Pattern Properties", initial_contents=initial)
    if button != 0:
        return {}
    typed = list(typed) + [""] * (len(labels) - len(typed))   # (a dialog that answers fewer fields leaves the rest)
    done = {}
    t_fab = typed[0].strip()
    if t_fab and t_fab != fab:
        if fabrics is not None and t_fab not in fabrics:
            raise ValueError("no fabric %r in the Fabric List (%s)" % (t_fab, ", ".join(fabrics)))
        done["fabric"] = t_fab
    vals = {}
    for key, text, was in (("pdist", typed[1], initial[1]), ("cthick", typed[2], initial[2])):
        if text.strip() and text.strip() != was:
            vals[key] = number(text, 0.0) / 1000.0
    with hou.undos.group("Pattern Properties"):
        if "fabric" in done:
            set_panel_fabric(node, names, done["fabric"])
        if vals:
            set_panel_properties(node, names, **vals)
            done.update(vals)
        import garment_layer                               # Layer and Shrinkage Weft / Warp
        if typed[3].strip() and typed[3].strip() != initial[3]:
            garment_layer.set_layer(node, names, layer=int(round(number(typed[3], 0.0))))
            done["layer"] = int(round(number(typed[3], 0.0)))
        w = typed[4].strip() if typed[4].strip() != initial[4] else ""
        h = typed[5].strip() if typed[5].strip() != initial[5] else ""
        if w or h:
            garment_layer.set_shrink(node, names, number(w) if w else None, number(h) if h else None)
            done["shrink"] = (number(w) if w else None, number(h) if h else None)
    return done
