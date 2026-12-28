"""Marvelous Designer's advanced 2D pattern edits on Garment Pattern panels: Create Smooth Curve / Smooth Curve
(corner rounding), Offset Pattern Outline, Merge / Merge Symmetric Patterns, Rotate (by an angle, CW / CCW 45 and 90,
Align to X / Y, Parallel To), Flip Horizontally / Vertically, Match Up (segments to start / centre / end, point to
point, segment length), Unfold and Unfold Symmetric Editing (with Sewing), and the lasso test of Polygon Lasso
Selection.  The pattern tool (houdini/viewer_states/garment_pattern_edit.py) and the sewing tool call these; the data
model is garment_pattern.py's.

Every function works on the panels as garment_pattern.load gives them and on the id counter `nextid` where it makes
points.  Edges are named by the id of their first corner (garment_pattern), so an edit keeps the ids of the edges
that stay; where an edit reverses an outline (Flip) it returns the map from old to new edge ids, and the *_node
helpers carry Garment Sew's seams over.  Lengths are metres, angles radians unless a name says degrees."""
import copy
import math

import garment_pattern as gp
from garment_pattern import CORNER, CURVE, IN, OUT

TOL = 0.0005                                  # ends of two segments this close (0.5 mm) touch


def _panel(panels, name):
    return next((p for p in panels if p["name"] == name), None)


def outline_edge(panels, eid):
    """(panel, control indices) of the outline edge `eid`, or (None, None)."""
    for p in panels:
        run = gp.run_of(p, eid)
        if run is not None:
            return p, run
    return None, None


def edge_points(panels, eid):
    """(points list, control indices) of an outline or internal edge."""
    o = gp.edge_owner(panels, eid)
    if o is None:
        raise ValueError("segment %s not found" % eid)
    panel, shape, run = o
    return (shape["pts"] if shape is not None else panel["pts"]), run


def chord(panels, eid):
    """(start, end) of an edge: its first and last control points."""
    pts, run = edge_points(panels, eid)
    return (pts[run[0]][0], pts[run[0]][1]), (pts[run[-1]][0], pts[run[-1]][1])


def _transform(panel, T):
    """Map every point of the panel (outline and internal lines, with handles) by T."""
    for p in gp.all_points(panel):
        gp.place(p, list(p), T)


# ---- Create Smooth Curve / Smooth Curve (MD)
def smooth_segment(panels, eid, depth):
    """Create Smooth Curve: the straight segment `eid` (outline, internal line or baseline) becomes a smooth Bezier
    whose middle lies `depth` (m) to its left (negative: right), seen from its start.  -> the curve's middle."""
    pts, run = edge_points(panels, eid)
    if len(run) != 2:
        raise ValueError("Create Smooth Curve takes a straight segment (two points)")
    a, b = pts[run[0]], pts[run[1]]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        raise ValueError("the segment has no length")
    nx, ny = -dy / L, dx / L
    h = depth / 0.75                                   # a cubic's middle lies 3/4 of the handles' offset away
    gp.set_handle(a, OUT, (dx / 3 + nx * h, dy / 3 + ny * h))
    gp.set_handle(b, IN, (-dx / 3 + nx * h, -dy / 3 + ny * h))
    return ((a[0] + b[0]) / 2 + nx * depth, (a[1] + b[1]) / 2 + ny * depth)


def round_corner(panels, pid, length, curvature=0.5523, nextid=None):
    """Smooth Curve (round a corner): the corner `pid` of an outline goes; two points `length` (m) along its two
    segments take its place, joined by a Bezier whose handles reach `curvature` (0..1) of the way to the old corner
    (0.5523: a circular arc on a right angle).  The point on the outgoing segment keeps the corner's id, so both
    segments keep their edge ids and their seams.  -> (the new curve's edge id, nextid)."""
    o = gp.owner(panels, pid)
    if o is None or o[1] is not None:
        raise ValueError("Smooth Curve rounds a corner of a pattern outline")
    panel, _, i = o
    pts = panel["pts"]
    P = pts[i]
    if P[2] != CORNER:
        raise ValueError("that is a curve point, not a corner")
    n = len(pts)
    prv, nxt = pts[(i - 1) % n], pts[(i + 1) % n]
    lin, lout = math.hypot(prv[0] - P[0], prv[1] - P[1]), math.hypot(nxt[0] - P[0], nxt[1] - P[1])
    length = min(length, 0.95 * lin, 0.95 * lout)
    if length <= 1e-6:
        raise ValueError("the length has to be more than 0")
    A = [P[0] + (prv[0] - P[0]) / lin * length, P[1] + (prv[1] - P[1]) / lin * length, CORNER, nextid]
    B = [P[0] + (nxt[0] - P[0]) / lout * length, P[1] + (nxt[1] - P[1]) / lout * length, CORNER, pid]
    gp.set_handle(A, OUT, ((P[0] - A[0]) * curvature, (P[1] - A[1]) * curvature))
    gp.set_handle(B, IN, ((P[0] - B[0]) * curvature, (P[1] - B[1]) * curvature))
    if gp.handle(prv, OUT):                            # a Bezier segment into the corner: its end moves to A
        gp.set_handle(A, IN, gp.handle(P, IN))
    gp.set_handle(B, OUT, gp.handle(P, OUT))
    pts[i:i + 1] = [A, B]
    return nextid, nextid + 1


def corner_length(panels, pid, at):
    """The rounding length a drag from corner `pid` to `at` asks for: the pointer's distance from the corner."""
    o = gp.owner(panels, pid)
    P = o[0]["pts"][o[2]] if o else (0.0, 0.0)
    return math.hypot(at[0] - P[0], at[1] - P[1])


def rounded_corner(panels, eid):
    """The corner a rounded corner (the curved outline segment `eid` between two straight ones) was made from: where
    the straight segments' lines meet.  -> (x, y); ValueError when `eid` is not such a curve."""
    panel, run = outline_edge(panels, eid)
    if panel is None or len(run) != 2:
        raise ValueError("Smooth Curve edits a curved segment between two straight ones")
    pts = panel["pts"]
    n = len(pts)
    A, B = pts[run[0]], pts[run[1]]
    if not (gp.handle(A, OUT) or gp.handle(B, IN)):
        raise ValueError("that segment is straight: drag a corner to round it")
    prv, nxt = pts[(run[0] - 1) % n], pts[(run[1] + 1) % n]
    t = _unit(prv, A)
    k = _cross_at(A, t, B, _unit(B, nxt))
    if k is None or k <= 0:
        raise ValueError("the segments beside the curve do not meet ahead of it")
    return A[0] + t[0] * k, A[1] + t[1] * k


def reround(panels, eid, length, curvature=0.5523):
    """Smooth Curve on a curved segment (MD: drag a curved segment): the rounded corner `eid` is made again, `length`
    along each side from the corner it rounds, `curvature` the handles' reach.  Both ends keep their ids, so the
    curve keeps its edge id.  -> the old corner (x, y)."""
    V = rounded_corner(panels, eid)
    panel, run = outline_edge(panels, eid)
    pts = panel["pts"]
    ia, ib = run
    A, B = pts[ia], pts[ib]
    corner = [V[0], V[1], CORNER, B[3]]
    gp.set_handle(corner, IN, gp.handle(A, IN))
    gp.set_handle(corner, OUT, gp.handle(B, OUT))
    if ib > ia:
        pts[ia:ib + 1] = [corner]
    else:                                              # the curve closes the outline: B is the first point
        pts.pop(ia)
        pts[0] = corner
    round_corner(panels, B[3], length, curvature, A[3])
    return V


# ---- Create Smooth Curve (MD 2025.0): a reference line between two points, one side of it made a smooth curve
def holder(panels, pid):
    """(control points list, index of pid, closed) of the outline or internal line point `pid` lies on."""
    o = gp.owner(panels, pid)
    if o is None:
        raise ValueError("point %s not found" % pid)
    panel, shape, i = o
    pts = shape["pts"] if shape is not None else panel["pts"]
    return pts, i, shape is None or bool(shape.get("closed"))


def span(panels, a, b, forward):
    """Control indices, in list order, of the side from point a to point b: forward the way the list runs from a,
    else the other way (on an open line there is one way).  -> (points list, indices, closed)."""
    pts, i, closed = holder(panels, a)
    pts2, j, _ = holder(panels, b)
    if pts2 is not pts:
        raise ValueError("both points have to be on the same outline or line")
    if i == j:
        raise ValueError("the two points are the same")
    if not closed:
        return pts, list(range(min(i, j), max(i, j) + 1)), closed
    first, last = (i, j) if forward else (j, i)
    n, out, k = len(pts), [first], first
    while k != last:
        k = (k + 1) % n
        out.append(k)
    return pts, out, closed


def side_line(panels, a, b, forward):
    """The side from a to b as drawn (a polyline)."""
    pts, idx, _ = span(panels, a, b, forward)
    return gp.curve([pts[k] for k in idx], 16)


def smooth_replace(panels, a, b, forward, depth):
    """Create Smooth Curve: the side from point a to point b becomes one smooth curve over their reference line, its
    middle `depth` (m) to the left of the line (seen from the side's first point in list order).  The points between
    them go.  -> the edge ids that went (corners removed)."""
    pts, idx, closed = span(panels, a, b, forward)
    inner = set(idx[1:-1])
    if closed and len(pts) - len(inner) < 3:
        raise ValueError("nothing would be left on the other side: pick the other side")
    first, last = pts[idx[0]], pts[idx[-1]]
    gone = [pts[k][3] for k in idx[1:-1] if pts[k][2] == CORNER]
    pts[:] = [p for k, p in enumerate(pts) if k not in inner]
    first[2] = last[2] = CORNER
    dx, dy = last[0] - first[0], last[1] - first[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        raise ValueError("the reference line has no length")
    nx, ny = -dy / L, dx / L
    h = depth / 0.75
    gp.set_handle(first, OUT, (dx / 3 + nx * h, dy / 3 + ny * h))
    gp.set_handle(last, IN, (-dx / 3 + nx * h, -dy / 3 + ny * h))
    return gone


def range_move(panels, a, b, forward, at, delta, only=None):
    """Create Smooth Curve within a range (MD 2025.0): the side from a to b is edited by a drag at `at` by `delta`.
    By default the points nearby follow in proportion (all of the drag where it was pressed, nothing at a and b);
    `only`: the ids that move the whole way, the others stay (MD's D key).  -> the ids moved."""
    pts, idx, _ = span(panels, a, b, forward)
    P = [(pts[k][0], pts[k][1]) for k in idx]
    cum = [0.0]
    for p, q in zip(P, P[1:]):
        cum.append(cum[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    total = cum[-1] or 1.0
    best = (float("inf"), 0.0)
    for k in range(len(P) - 1):
        d, q = gp._seg_near(at, P[k], P[k + 1])
        if d < best[0]:
            best = (d, (cum[k] + math.hypot(q[0] - P[k][0], q[1] - P[k][1])) / total)
    s0 = min(max(best[1], 1e-6), 1 - 1e-6)
    moved = []
    for k, c in zip(idx[1:-1], cum[1:-1]):
        sk = c / total
        w = (1.0 if pts[k][3] in only else 0.0) if only is not None else (sk / s0 if sk <= s0 else (1 - sk) / (1 - s0))
        if w > 0:
            pts[k][0] += delta[0] * w
            pts[k][1] += delta[1] * w
            moved.append(pts[k][3])
    return moved


# ---- Offset Pattern Outline (MD)
def _normals(pts):
    """Outward unit normals of the segments from each control point to the next of a counter-clockwise outline."""
    out = []
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        out.append((dy / L, -dx / L))
    return out


SIDES = ("perpendicular", "extend", "mirror")       # MD's Side Segment Type
CORNERS = ("default", "right", "unfilled")           # MD's Default / Right Angled / Unfilled Corner


def _unit(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1.0
    return dx / L, dy / L


def _cross_at(p, t, q, u):
    """s with p + s*t on the line through q along u, or None when they are parallel."""
    den = t[0] * u[1] - t[1] * u[0]
    if abs(den) < 1e-12:
        return None
    return ((q[0] - p[0]) * u[1] - (q[1] - p[1]) * u[0]) / den


def _segment_edges(panel):
    """The edge id of each outline segment (control point i to i + 1)."""
    out = [None] * len(panel["pts"])
    for run, eid in gp.edges(panel):
        for i in run[:-1]:
            out[i] = eid
    return out


def _corner(p, n1, n2, t1, t2, d, corner, nextid):
    """The offset of an outline point between two moved segments: [points], nextid."""
    cross = n1[0] * n2[1] - n1[1] * n2[0]          # > 0: a left turn (a convex corner of a CCW outline)
    dot = n1[0] * n2[0] + n1[1] * n2[1]
    if p[2] == CORNER and cross * d > 1e-9 and corner in ("right", "unfilled") and dot < 0.999:   # a gap opens at the corner
        A = [p[0] + n1[0] * d, p[1] + n1[1] * d, CORNER, nextid]
        B = [p[0] + n2[0] * d, p[1] + n2[1] * d, CORNER, p[3]]   # the outgoing edge keeps its id
        if corner == "right":                      # each side goes on straight as far as the offset, then turns square
            A[0], A[1] = A[0] + t1[0] * abs(d), A[1] + t1[1] * abs(d)
            B[0], B[1] = B[0] - t2[0] * abs(d), B[1] - t2[1] * abs(d)
        gp.set_handle(A, IN, gp.handle(p, IN))
        gp.set_handle(B, OUT, gp.handle(p, OUT))
        if math.hypot(A[0] - B[0], A[1] - B[1]) < 1e-9:
            gp.set_handle(B, IN, gp.handle(p, IN))
            return [B], nextid
        return [A, B], nextid + 1
    m = (n1[0] + n2[0], n1[1] + n2[1])            # Default: where the two offset segments meet
    den = 1.0 + dot
    off = (n2[0] * d, n2[1] * d) if den < 0.05 else (m[0] / den * d, m[1] / den * d)   # a hairpin: straight out
    q = list(p)
    q[0], q[1] = p[0] + off[0], p[1] + off[1]
    return [q], nextid


def _side(p, n, t, u, d, side, start, nextid):
    """An end of the moved stretch at outline point p: the moved segment (normal n, direction t along the outline)
    on one side, the side segment (direction u from p, away from the stretch) that stays on the other.  Extend Side
    Segments: p slides along the side segment's line onto the offset line; Perpendicular: p stays and a segment
    straight out joins it to the moved end; Mirror: that joining segment leans the other way from the side segment
    (its angle mirrored).  The moved segment keeps its id.  -> ([points in outline order], nextid)."""
    o = (p[0] + n[0] * d, p[1] + n[1] * d)
    s = _cross_at(o, t, p, u)
    if side == "extend" and s is not None:
        q = list(p)
        q[0], q[1] = o[0] + t[0] * s, o[1] + t[1] * s
        return [q], nextid
    if side == "mirror" and s is not None:
        o = (o[0] - t[0] * s, o[1] - t[1] * s)
    q = [o[0], o[1], CORNER, None]
    keep = list(p[:4])
    if start:                                      # the stretch starts here: p (a new id) then its moved start (p's id)
        keep[3], q[3] = nextid, p[3]
        gp.set_handle(keep, IN, gp.handle(p, IN))
        gp.set_handle(q, OUT, gp.handle(p, OUT))
        return [keep, q], nextid + 1
    q[3] = nextid                                  # the stretch ends here: its moved end (a new id) then p
    gp.set_handle(q, IN, gp.handle(p, IN))
    gp.set_handle(keep, OUT, gp.handle(p, OUT))
    return [q, keep], nextid + 1


def _offset_once(panel, d, corner, side, chosen, nextid):
    pts = panel["pts"]
    n = len(pts)
    N = _normals(pts)
    seg = _segment_edges(panel)
    moved = [chosen is None or seg[i] in chosen for i in range(n)]
    new = []
    for i, p in enumerate(pts):
        prv, nxt = pts[(i - 1) % n], pts[(i + 1) % n]
        a, b = moved[(i - 1) % n], moved[i]          # the segment into p moves / the one out of it
        if not a and not b:
            new.append(list(p))
            continue
        t1, t2 = _unit(prv, p), _unit(p, nxt)
        if a and b:
            made, nextid = _corner(p, N[(i - 1) % n], N[i], t1, t2, d, corner, nextid)
        elif b:
            made, nextid = _side(p, N[i], t2, (-t1[0], -t1[1]), d, side, True, nextid)
        else:
            made, nextid = _side(p, N[(i - 1) % n], t1, t2, d, side, False, nextid)
        new += made
    panel["pts"] = new
    return nextid


def _chords(panel, eids=None):
    pts = panel["pts"]
    return {e: (pts[run[0]][:2], pts[run[-1]][:2]) for run, e in gp.edges(panel) if eids is None or e in eids}


def _stretches(pts, seg, chosen):
    """The runs of chosen segments of an outline as lists of control points (with their handles), for Create
    Internal Line: one closed ring when every segment is chosen."""
    n = len(pts)
    on = [chosen is None or seg[i] in chosen for i in range(n)]
    if all(on):
        return [[list(p) for p in pts]], True
    starts = [i for i in range(n) if on[i] and not on[(i - 1) % n]]
    out = []
    for i in starts:
        run, j = [list(pts[i])], i
        while on[j]:
            j = (j + 1) % n
            run.append(list(pts[j]))
        gp.set_handle(run[0], IN, None)
        gp.set_handle(run[-1], OUT, None)
        out.append(run)
    return out, False


def offset_outline(panels, name, distance, count=1, extend=True, corner="default", keep_line=False, nextid=1, eids=None, side="extend"):
    """MD's Offset Pattern Outline: the panel's outline (eids None) or its outline segments `eids` move `distance`
    (m) out (Extend) or in (Retract), `count` times (Total Distance = Distance x Number of Offsets).  Where two moved
    segments meet, corner: "default" (they meet), "right" (Right Angled Corner: each goes on straight, then a square
    turn) or "unfilled" (Unfilled Corner: a straight cut across the gap).  Where a moved stretch meets a segment that
    stays, side (Side Segment Type): "extend", "perpendicular" or "mirror" (see _side).  keep_line: Create Internal
    Line where the moved outline was.  As in MD only Distance counts when retracting (one offset, Default Corner,
    Extend Side Segments, no internal line).  Points keep their ids, so the edges and their seams stay.  -> nextid."""
    panel = _panel(panels, name)
    if panel is None:
        raise ValueError("no panel %s" % name)
    if distance <= 0 or count < 1:
        raise ValueError("Distance and Number of Offsets have to be more than 0")
    if corner not in CORNERS or side not in SIDES:
        raise ValueError("Corner is one of %s, Side Segment Type one of %s" % (", ".join(CORNERS), ", ".join(SIDES)))
    chosen = None if eids is None else set(eids) & set(_segment_edges(panel))
    if chosen is not None and not chosen:
        raise ValueError("no outline segment of %s selected" % name)
    if not extend:
        count, corner, side, keep_line = 1, "default", "extend", False
    old = [list(p) for p in panel["pts"]]
    lines, closed = _stretches(old, _segment_edges(panel), chosen)
    before = _chords(panel, chosen)
    d = distance if extend else -distance
    for _ in range(int(count)):
        nextid = _offset_once(panel, d, corner, side, chosen, nextid)
    after = _chords(panel, chosen)
    # a segment that now runs the other way: the offset went past where the outline closes in on itself
    crossed = any((after[e][1][0] - after[e][0][0]) * (b[0] - a[0]) + (after[e][1][1] - after[e][0][1]) * (b[1] - a[1]) < 0
                  for e, (a, b) in before.items() if e in after)
    if gp.area(panel["pts"]) <= 0 or crossed:
        panel["pts"] = old
        raise ValueError("the outline turned inside out: a smaller distance")
    if keep_line:
        import garment_internal as gi
        for line in lines:
            _, nextid = gi.new_shape(panel, [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in line], nextid, closed, "offset")
    return nextid


# ---- Merge / Merge Symmetric Patterns (MD)
def _same(a, b, tol=TOL):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def _join(pa, ra, pb, rb):
    """One ring of two rings joined along A's run ra and B's run rb (B's start on A's end): A from the run's end round
    to its start, then B between its run's end and start.  The joint at A's run start takes the id of B's run end (the
    edge leaving it is B's)."""
    n, m = len(pa), len(pb)
    keep_a = [pa[(ra[-1] + k) % n] for k in range(((ra[0] - ra[-1]) % n) + 1)]
    keep_b = [pb[(rb[-1] + k) % m] for k in range(1, (rb[0] - rb[-1]) % m)]
    b0, b1 = pb[rb[0]], pb[rb[-1]]
    j0, j1 = keep_a[-1], keep_a[0]                     # A's run start (meets B's end), A's run end (meets B's start)
    gp.set_handle(j0, OUT, gp.handle(b1, OUT))
    gp.set_handle(j1, IN, gp.handle(b0, IN))
    j0[3] = b1[3]
    return keep_a + keep_b


def merge(panels, ea, eb, nextid, baseline=True):
    """Merge: the panels of outline edges ea and eb become one along them.  The edges must touch end to end (B's
    start on A's end); when they do not but are as long as each other, B is moved (turned, not mirrored) onto A
    first.  A keeps its name; B's points and internal lines join it; the touching line stays as a baseline (MD) when
    `baseline`.  Links of both go.  -> (merged panel name, removed panel name, nextid)."""
    A, ra = outline_edge(panels, ea)
    B, rb = outline_edge(panels, eb)
    if A is None or B is None:
        raise ValueError("Merge takes two outline segments")
    if A is B:
        raise ValueError("both segments are on %s: pick segments of two patterns" % A["name"])
    pa, pb = A["pts"], B["pts"]
    a0, a1 = pa[ra[0]], pa[ra[-1]]
    b0, b1 = pb[rb[0]], pb[rb[-1]]
    if not (_same(b0, a1) and _same(b1, a0)):
        la, lb = gp.edge_length(A, ra), gp.edge_length(B, rb)
        if abs(la - lb) > 0.002:
            raise ValueError("the segments do not touch and differ in length (%.1f / %.1f mm)" % (la * 1000, lb * 1000))
        T = gp.fit([(b0[0], b0[1]), (b1[0], b1[1])], [(a1[0], a1[1]), (a0[0], a0[1])])
        _transform(B, T)
    line = [list(pa[i]) for i in ra]
    A["pts"] = _join(pa, ra, pb, rb)
    if baseline:
        import garment_internal as gi
        _, nextid = gi.new_shape(A, [(p[0], p[1], p[2], None, gp.handle(p, IN), gp.handle(p, OUT)) for p in line], nextid, False,
                                 "merge", baseline=True)
    for s in B.get("internals") or ():
        A.setdefault("internals", []).append(s)
    gone = {A["name"], B["name"]}
    for p in panels:
        if p.get("link") and (p["name"] in gone or p["link"]["to"] in gone):
            p.pop("link")
    A.pop("unfold", None)
    panels.remove(B)
    if gp.area(A["pts"]) < 0:
        raise ValueError("the merged outline crosses itself")
    return A["name"], B["name"], nextid


def merge_symmetric(panels, eid, nextid):
    """Merge Symmetric Patterns: the panel of outline edge `eid` and its symmetric partner (Linked Editing), joined
    along that edge and its mirror image.  -> merge's result."""
    A, run = outline_edge(panels, eid)
    if A is None or not A.get("link") or A["link"]["kind"] not in (gp.SYM, gp.SYM_SEW):
        raise ValueError("Merge Symmetric: the segment has to be on a pattern with a symmetric partner")
    if len(run) > 2:
        raise ValueError("there is a point on the segment: Merge Symmetric Patterns takes a segment with no point on it")
    mate = A["link"]["pairs"].get(A["pts"][run[-1]][3])
    B = _panel(panels, A["link"]["to"])
    if mate is None or B is None or gp.run_of(B, mate) is None:
        raise ValueError("the partner has no mirror image of that segment")
    return merge(panels, eid, mate, nextid, baseline=True)


# ---- Rotate (MD)
def rotate(panels, names, angle, pivot=None):
    """Turn the panels `names` by `angle` (radians, counter-clockwise) about pivot (default: their box's centre)."""
    todo = [p for p in panels if p["name"] in names]
    if not todo:
        raise ValueError("no pattern selected")
    c = pivot or gp.centre([q for p in todo for q in gp.all_points(p)])
    T = gp.rotate_T(c, angle)
    for p in todo:
        _transform(p, T)
    return c


def rotate_points(panels, pids, angle, pivot=None):
    """Turn the points `pids` (internal shapes / lines, with their handles) by `angle` about pivot (default: their
    box's centre).  -> the pivot."""
    pts = [q for p in panels for q in gp.all_points(p) if q[3] in pids]
    if not pts:
        raise ValueError("nothing selected")
    c = pivot or gp.centre(pts)
    T = gp.rotate_T(c, angle)
    for q in pts:
        gp.place(q, list(q), T)
    return c


def flip_shapes(panels, sids, axis="h"):
    """Flip Horizontally / Vertically the internal shapes and lines `sids` about the centre of their box (closed
    shapes stay counter-clockwise)."""
    import garment_internal as gi
    shapes = [s for s in (gp.ishape(panels, sid)[1] for sid in sids) if s is not None]
    if not shapes:
        raise ValueError("no internal shape selected")
    c = gp.centre([q for s in shapes for q in s["pts"]])
    T = _reflect_T(axis, c)
    for s in shapes:
        for q in s["pts"]:
            gp.place(q, list(q), T)
        if s.get("closed") and gp.area(s["pts"]) < 0:
            s["pts"] = gi._reverse(s["pts"])
    return c


def direction(panels, eid):
    a, b = chord(panels, eid)
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _least(turn, period):
    """The smallest turn equal to `turn` modulo `period`."""
    return (turn + period / 2) % period - period / 2


def _turn(panels, eid, ang, names, pids, pivot=None):
    """Turn what Rotate is about: the internal shapes / lines of `pids`, else the panels `names`, else the panel
    (or the internal shape) that segment `eid` is on."""
    if not names and not pids:
        o = gp.edge_owner(panels, eid)
        if o is None:
            raise ValueError("no segment there")
        if o[1] is not None:
            pids = {q[3] for q in o[1]["pts"]}
        else:
            names = [o[0]["name"]]
    if pids:
        return rotate_points(panels, pids, ang, pivot)
    return rotate(panels, names, ang, pivot)


def align(panels, eid, axis, names=None, pids=None):
    """Align to X / Y: turn the selection (the panels `names` or the internal shapes / lines of `pids`; nothing
    selected: what segment `eid` is on) the least so the segment lies along the axis ("x" or "y").  -> the angle."""
    want = 0.0 if axis == "x" else math.pi / 2
    ang = _least(want - direction(panels, eid), math.pi)
    _turn(panels, eid, ang, names, pids)
    return ang


def parallel(panels, ref_eid, eid, names=None, pids=None):
    """Parallel To: turn the selection (default: what segment `eid` is on) the least, about the middle of `eid`, so
    `eid` is parallel to the reference segment `ref_eid`.  -> the angle."""
    if ref_eid == eid:
        raise ValueError("the reference and the segment to turn are the same")
    ang = _least(direction(panels, ref_eid) - direction(panels, eid), math.pi)
    a, b = chord(panels, eid)
    _turn(panels, eid, ang, names, pids, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    return ang


# ---- Flip Horizontally / Vertically (MD)
def _reflect_T(axis, c=None, line=None):
    if line is not None:
        (x0, y0), (x1, y1) = line
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        a, b, d = (dx * dx - dy * dy) / L2, 2 * dx * dy / L2, (dy * dy - dx * dx) / L2
        return (a, b, b, d, x0 - a * x0 - b * y0, y0 - b * x0 - d * y0)
    if axis == "h":
        return (-1.0, 0.0, 0.0, 1.0, 2 * c[0], 0.0)
    return (1.0, 0.0, 0.0, -1.0, 0.0, 2 * c[1])


def flip(panels, names, axis="h", line=None):
    """Flip Horizontally (axis "h": left-right) / Vertically ("v") the panels `names` about the centre of their box,
    or about `line` ((x0, y0), (x1, y1): a baseline).  The outline is stored counter-clockwise again, so each edge now
    starts at what was its end: -> {old edge id: new edge id}."""
    todo = [p for p in panels if p["name"] in names]
    if not todo:
        raise ValueError("no pattern selected")
    c = gp.centre([q for p in todo for q in gp.all_points(p)])
    T = _reflect_T(axis, c, line)
    emap = {}
    for p in todo:
        for eid_run in gp.edges(p):
            run, eid = eid_run
            emap[eid] = p["pts"][run[-1]][3]
        for q in gp.all_points(p):
            gp.place(q, list(q), T)
        rev = []
        for q in reversed(p["pts"]):                   # counter-clockwise again: the handles swap sides
            r = list(q[:4])
            gp.set_handle(r, IN, gp.handle(q, OUT))
            gp.set_handle(r, OUT, gp.handle(q, IN))
            rev.append(r)
        p["pts"] = rev
        for s in p.get("internals") or ():
            if s.get("closed") and gp.area(s["pts"]) < 0:
                import garment_internal as gi
                s["pts"] = gi._reverse(s["pts"])
    return emap


# ---- Match Up (MD: 2D Pattern Match Up)
def _where(panels, eid, where):
    a, b = chord(panels, eid)
    if where == "start":
        return a
    if where == "end":
        return b
    pts, run = edge_points(panels, eid)
    line = gp.curve([pts[i] for i in run])
    return gp.along(line, 0.5)[:2]


def match_up(panels, eid, target, where="start"):
    """Match Up: the panel of segment `eid` moves so the segment's start / centre / end lies on the target segment's.
    -> the move (dx, dy)."""
    panel = gp.edge_owner(panels, eid)[0]
    if panel is gp.edge_owner(panels, target)[0]:
        raise ValueError("pick a segment of another pattern as the target")
    p, q = _where(panels, eid, where), _where(panels, target, where)
    dx, dy = q[0] - p[0], q[1] - p[1]
    gp.move_points(panels, {r[3] for r in gp.all_points(panel)}, dx, dy)
    return dx, dy


def match_point(panels, pid, target):
    """Point Match Up: the panel of point `pid` moves so the point lies on point `target`.  -> the move."""
    o, t = gp.owner(panels, pid), gp.owner(panels, target)
    if o is None or t is None:
        raise ValueError("pick two points")
    if o[0] is t[0]:
        raise ValueError("pick a point of another pattern as the target")
    P = (o[1]["pts"] if o[1] else o[0]["pts"])[o[2]]
    Q = (t[1]["pts"] if t[1] else t[0]["pts"])[t[2]]
    dx, dy = Q[0] - P[0], Q[1] - P[1]
    gp.move_points(panels, {r[3] for r in gp.all_points(o[0])}, dx, dy)
    return dx, dy


def match_length(panels, eid, target, fixed="start", length=None):
    """Match Measurement: the outline segment `eid` gets the length of segment `target` (or `length`), changed about
    `fixed` ("start": its end moves, "end": its start moves, "middle": both).  -> (old, new length)."""
    panel, run = outline_edge(panels, eid)
    if panel is None:
        raise ValueError("Match Measurement changes an outline segment")
    tp, trun = edge_points(panels, target)
    L = length if length else gp.edge_length({"pts": tp}, trun)
    old = gp.set_length(panel, run, L, fixed)
    return old, L


# ---- Unfold / Unfold Symmetric Editing (with Sewing) (MD)
def unfold_shape(panels, eid, nextid):
    """Unfold of a closed internal shape about its straight segment `eid`: the shape and its mirror image are one,
    that segment gone.  -> nextid."""
    o = gp.edge_owner(panels, eid)
    if o is None or o[1] is None or not o[1].get("closed"):
        raise ValueError("Unfold takes a segment of a pattern outline or of a closed internal shape")
    panel, shape, run = o
    pts = shape["pts"]
    a, b = pts[run[0]], pts[run[-1]]
    if any(abs((b[0] - a[0]) * (pts[i][1] - a[1]) - (b[1] - a[1]) * (pts[i][0] - a[0])) > 1e-6 for i in run) or gp.handle(a, OUT) or gp.handle(b, IN):
        raise ValueError("Unfold takes a straight segment")
    T = _reflect_T(None, line=((a[0], a[1]), (b[0], b[1])))
    mirror = []
    for q in pts:
        r = list(q[:4])
        r[0], r[1] = gp.apply(T, q)
        gp.set_handle(r, IN, gp.apply_vec(T, gp.handle(q, OUT)))
        gp.set_handle(r, OUT, gp.apply_vec(T, gp.handle(q, IN)))
        r[3], nextid = nextid, nextid + 1
        mirror.append(r)
    mirror.reverse()
    m = len(mirror)
    k = (len(pts) - 1 - run[-1]) % m                   # the image of b, where the mirror run starts
    mrun = [(k + t) % m for t in range(len(run))]
    shape["pts"] = _join(pts, run, mirror, mrun)
    if gp.area(shape["pts"]) < 0:
        import garment_internal as gi
        shape["pts"] = gi._reverse(shape["pts"])
    return nextid


def unfold(panels, eid, nextid, symmetric=False, sew=True):
    """Unfold: the half pattern is mirrored about its straight outline segment `eid` and both halves become one
    panel; that segment goes.  symmetric: the halves stay linked (MD: Unfold Symmetric Editing): an edit of a point
    of one half moves its mirror point (sync_unfold), and with `sew` the seams on one half get mirror images on the
    other (garment_pattern.mirror_seams).  -> (panel name, {point id: mirror point id}, nextid)."""
    panel, run = outline_edge(panels, eid)
    if panel is None:
        raise ValueError("Unfold takes an outline segment")
    pts = panel["pts"]
    a, b = pts[run[0]], pts[run[-1]]
    if any(abs((b[0] - a[0]) * (pts[i][1] - a[1]) - (b[1] - a[1]) * (pts[i][0] - a[0])) > 1e-6 for i in run) or gp.handle(a, OUT) or gp.handle(b, IN):
        raise ValueError("Unfold takes a straight segment")
    T = _reflect_T(None, line=((a[0], a[1]), (b[0], b[1])))
    mirror, pairs = [], {}
    for q in pts:
        r = list(q[:4])
        r[0], r[1] = gp.apply(T, q)
        gp.set_handle(r, IN, gp.apply_vec(T, gp.handle(q, OUT)))
        gp.set_handle(r, OUT, gp.apply_vec(T, gp.handle(q, IN)))
        r[3] = nextid
        pairs[q[3]] = nextid
        nextid += 1
        mirror.append(r)
    mirror.reverse()
    inner = []
    for s in panel.get("internals") or ():
        t = copy.deepcopy(s)
        t["sid"], nextid = nextid, nextid + 1
        for q in t["pts"]:
            q[0], q[1] = gp.apply(T, q)
            for side in (IN, OUT):
                gp.set_handle(q, side, gp.apply_vec(T, gp.handle(q, side)))
            pairs[q[3]], q[3] = nextid, nextid
            nextid += 1
        if t.get("closed"):
            import garment_internal as gi
            if gp.area(t["pts"]) < 0:
                t["pts"] = gi._reverse(t["pts"])
        inner.append(t)
    name = panel["name"]
    tmp = {"name": gp._unique_name(panels, name + "_unfold"), "pts": mirror, "internals": inner}
    panels.append(tmp)
    mate = pairs[b[3]]                                 # the mirror of eid runs from b's image to a's image
    _, _, nextid = merge(panels, eid, mate, nextid, baseline=False)
    # merge gave the joint at a the id of a's image (the edge leaving it is the image's): pair the axis points
    now = {q[3] for q in gp.all_points(panel)}
    pairs = {k: v for k, v in pairs.items() if k in now and v in now}
    full = dict(pairs)
    full.update({v: k for k, v in pairs.items()})
    if symmetric:
        panel["unfold"] = {"pairs": full, "sew": bool(sew)}
    return name, full, nextid


def sync_unfold(panels, before):
    """Unfold Symmetric Editing: in every unfolded panel, a point moved on one half moves its mirror point to its
    mirror image (the axis: the line through the points that are their own mirror, else the best mirror fit)."""
    old = {p["name"]: p for p in before}
    for panel in panels:
        info = panel.get("unfold")
        if not info or panel["name"] not in old:
            continue
        was = {q[3]: q for q in gp.all_points(old[panel["name"]])}
        now = {q[3]: q for q in gp.all_points(panel)}
        pairs = {a: b for a, b in info["pairs"].items() if a in now and b in now}
        info["pairs"] = pairs
        if not pairs:
            continue
        src = [k for k in pairs if k in was and pairs[k] in was]
        if len(src) < 2:
            continue
        T = gp.fit([was[k][:2] for k in src], [was[pairs[k]][:2] for k in src], reflect=True)   # the mirror, as it was
        moved = lambda k: k in was and (abs(now[k][0] - was[k][0]) > 1e-9 or abs(now[k][1] - was[k][1]) > 1e-9 or
                                        gp.handle(now[k], IN) != gp.handle(was[k], IN) or gp.handle(now[k], OUT) != gp.handle(was[k], OUT))
        done = set()
        for a, b in pairs.items():
            if a in done or b in done:
                continue
            done |= {a, b}
            ma, mb = moved(a), moved(b)
            if ma == mb:
                continue
            lead, fol = (now[a], now[b]) if ma else (now[b], now[a])
            fol[0], fol[1] = gp.apply(T, lead)
            gp.set_handle(fol, IN, gp.apply_vec(T, gp.handle(lead, OUT)))
            gp.set_handle(fol, OUT, gp.apply_vec(T, gp.handle(lead, IN)))


# ---- Polygon Lasso Selection (MD)
def in_lasso(p, poly):
    """Point (x, y) inside the lasso polygon [(x, y), ...]."""
    import garment_internal as gi
    ring = list(poly) + [poly[0]]
    return gi.inside(p, ring)


def lasso_select(panels, poly):
    """What a lasso holds: (panel names wholly inside, point ids inside, edge ids with every control point inside)."""
    names, pids, eids = [], set(), set()
    for panel in panels:
        pts = gp.all_points(panel)
        inside = {q[3] for q in pts if in_lasso(q, poly)}
        pids |= inside
        if all(q[3] in inside for q in panel["pts"]):
            names.append(panel["name"])
        for run, eid in gp.edges(panel):
            if all(panel["pts"][i][3] in inside for i in run):
                eids.add(eid)
        for s in panel.get("internals") or ():
            for run, eid in gp.iedges(s):
                if all(s["pts"][i][3] in inside for i in run):
                    eids.add(eid)
    return names, pids, eids


# ---- the same on the node, with Garment Sew's seams carried over
def _sew_of(pat):
    return gp.downstream(pat)


def store_with_seams(pat, panels, nextid, label, emap=None, panel_names=None, drop=(), flipped=None):
    """Write the panels to the Garment Pattern node and fix the seams of the Garment Sew node it feeds, one undo
    step: edge ids renamed by emap (an edge that now runs the other way: Reverse toggles and its stretch is mirrored),
    panel names renamed by panel_names, seams on edges `drop` removed.  -> the Garment Sew node or None."""
    import hou
    sew = _sew_of(pat)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(pat, panels, nextid)
        if sew is None:
            return None
        if drop:
            gp.drop_seams(sew, drop)
        for i, r in enumerate(gp.seam_rows(sew), 1):
            turned = 0
            for side, key in (("a", "a"), ("b", "b")):
                e = r[key]
                if emap and e in emap:
                    sew.parm("edge%s%d" % (side, i)).set(int(emap[e]))
                    rng = r["r" + side]
                    sew.parmTuple("range%s%d" % (side, i)).set((round(1 - rng[1], 6), round(1 - rng[0], 6)))
                    pos = sew.parmTuple("pos%s%d" % (side, i)).eval()
                    if flipped:
                        sew.parmTuple("pos%s%d" % (side, i)).set((1 - pos[0], pos[1]) if flipped == "h" else (pos[0], 1 - pos[1]))
                    turned += 1
                if panel_names and r["panel" + side] in panel_names:
                    sew.parm("panel%s%d" % (side, i)).set(panel_names[r["panel" + side]])
            if turned == 1:
                sew.parm("flip%d" % i).set(int(not r["flip"]))
    return sew


def merge_node(pat, sew, ea, eb):
    """Merge on the node (MD: right mouse button on a sewing line or two outline segments > Merge): the two panels
    become one along ea / eb; the seams on them go and the other seams of the removed panel stay (by edge id).
    -> the merged panel's name."""
    panels, nextid = gp.load(pat)
    A, _ = outline_edge(panels, ea)
    B, _ = outline_edge(panels, eb)
    sym = A is not None and B is not None and (A.get("link") or {}).get("to") == B["name"]
    name, gone, nextid = merge(panels, ea, eb, nextid, baseline=True)
    store_with_seams(pat, panels, nextid, "merge symmetric patterns" if sym else "merge", panel_names={gone: name}, drop=(ea, eb))
    return name


def flip_node(pat, names, axis="h", line=None):
    """Flip Horizontally / Vertically on the node; the seams on the flipped panels' edges follow (one undo step).
    -> the edge id map."""
    panels, nextid = gp.load(pat)
    emap = flip(panels, names, axis, line)
    store_with_seams(pat, panels, nextid, "flip %s" % ("horizontally" if axis == "h" else "vertically"), emap=emap,
                     flipped=axis if line is None else None)
    return emap


def unfold_node(pat, eid, symmetric=False):
    """Unfold (symmetric: Unfold Symmetric Editing with Sewing) on the node; the seams on the fold line go, and with
    symmetric editing the seams of the half get their mirror images.  -> (panel name, pairs)."""
    import hou
    panels, nextid = gp.load(pat)
    name, pairs, nextid = unfold(panels, eid, nextid, symmetric)
    with hou.undos.group("Garment Pattern: unfold"):
        sew = store_with_seams(pat, panels, nextid, "unfold", drop=(eid,))
        if symmetric and sew is not None:
            gp.mirror_seams(sew, panels)
    return name, pairs
