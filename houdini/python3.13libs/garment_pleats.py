"""Pleats, Pleats Fold, Pleats Sewing, Slash & Spread, Elastic and M:N Segment / Free Sewing (ladder stage 3, wave 3A;
docs/md_comparison.md rows 396, 410, 411, 503, 547, 548).

Pleats (pleats): two points on a panel's outline give the reference line; the side picked moves away from it by the
width of the pleats, W = count x unit + (count - 1) x interval (unit: Knife 2 x depth, Box 4 x depth, Accordion 2 x
depth), and the strip in between gets a corner on both sides at every fold line and an internal line (kind "pleat")
with its Fold Angle (inside: the cloth turns to its back, default 360; outside: to its front, default 0; a knife
pleat's third line, where the pleat lies under its start again: 180) and Fold Strength.  The panel records the pleats
in "pleats": {"kind", "count", "depth", "interval", "reverse", "lines": [shape ids], "strip": [edge ids], "hidden":
[edge ids folded out of sight]}.  Point ids: the side that stays keeps its edges, the moving side keeps its edges, the
strip's edges are new; so a seam on any edge stays on it.  A seam that crossed the reference line (one segment sewn,
or two segments meeting there sewn on to one other stretch) is sewn again across the strip: the other side is shared
out in proportion to the visible parts only, so the two ends of a Knife or Box pleat meet at one place of it (the
pleat is folded shut there); Accordion pleats are sewn over every segment.

Pleats Fold (pleats_fold): the internal lines a stroke crosses, in its order, get the fold angles of a pleat type
(Knife: inside, outside, flat; Box: inside, outside, outside, inside; Accordion: inside, outside), Reverse Direction
swaps inside and outside.  Pleats Sewing (pleats_sew): the stretch of the other panel is sewn to the visible segments
of the pleated stretch (from "pleats"; a panel without it: every third segment, as MD's "every three segments").

Slash & Spread (slash_spread, slash_line): the slash runs from an outline point (where it opens) to a second one (the
pivot) or along an internal line (it opens at the end nearer the click).  The side picked turns about the pivot by the
Angle (Distance d: the opening is d wide, 2 asin(d / 2L)); both sides: half each, away from each other.  The opening
point is doubled; with smooth (MD10's smoothed outline) both copies and a pivot inserted on a segment are curve points,
so the segment keeps its id and runs through the opening as one curve; otherwise they are corners and the opening is a
new straight segment.  Internal lines on a turned side turn with it.

Elastic (set_elastic, elastic_length): an outline segment, an internal line or a stretch of one carries an elastic:
{"eid", "edge" | "sid", "range": [t0, t1], "on", "strength", "ratio" (percent 10 - 200 of its pattern length)} in the
panel's "elastic".  Garment Pattern writes it into garment_extra (garment_fabric.extra_of: "elastics"), the solver gets
a spring of rest length ratio x its pattern length on each mesh edge along it (garment_fabric.reinforce: "elastic";
garment_link elastic_force), stiffness ELASTIC_EA x strength over the edge's length.  Length / Entire Length give the
ratio from a length (of each segment / of them all).

M:N Segment / Free Sewing (sew_mn): M stretches sewn to N, both cut in proportion to their lengths (garment_pattern.
split_chains); the seams of one M:N sewing get one number in Garment Sew's `mngroup` so Edit Sewing takes them as one."""
import copy
import math

import garment_pattern as gp
import garment_internal as gi
from garment_pattern import CORNER, CURVE, IN, OUT

TYPES = ("knife", "box", "accordion")
INSIDE, OUTSIDE, FLAT = 360.0, 0.0, 180.0          # Fold Angle of an inside / outside fold line and of a line that is not folded
STRENGTH = 10.0                                    # Fold Strength of the pleats' lines (0 - 20)
EPS = 1e-6
ELASTIC_RATIO = (10.0, 200.0)                      # percent of the pattern length (MD: up to 200 %)
ELASTIC_STRENGTH = 10.0                            # MD's Strength: the elastic's stiffness (garment_fabric.ELASTIC_EA N a unit)
ON_OUTLINE = 0.002                                 # m: an end of a slash line this near the outline is on it


# ---- pleat layout
def layout(kind, count, depth, interval=0.0, reverse=False):
    """The pleats laid across the strip: (width W, [(offset from the reference line, "in" | "out" | "flat")], [(from,
    to) offsets folded out of sight]).  A line two pleats share (interval 0) is the fold one."""
    if kind not in TYPES:
        raise ValueError("Pleats Type: %s" % " / ".join(TYPES))
    count, d, interval = int(count), float(depth), float(interval)
    if count < 1 or d <= 0 or interval < 0:
        raise ValueError("Pleats: Number of Pleats 1 or more, Depth above 0, Interval 0 or more")
    unit = 4 * d if kind == "box" else 2 * d
    lines, hidden = {}, []
    for j in range(count):
        b = j * (unit + interval)
        if kind == "knife":
            pl = [(b, "flat"), (b + d, "out"), (b + 2 * d, "in")] if reverse else [(b, "in"), (b + d, "out"), (b + 2 * d, "flat")]
            hidden.append((b, b + 2 * d))
        else:
            a, c = ("out", "in") if reverse else ("in", "out")
            if kind == "box":
                pl = [(b, a), (b + d, c), (b + 3 * d, c), (b + 4 * d, a)]
                hidden.append((b, b + 4 * d))
            else:
                pl = [(b, a), (b + d, c), (b + 2 * d, a)]
        for o, how in pl:
            key = round(o, 9)
            if key not in lines or lines[key] == "flat":
                lines[key] = how
    return count * unit + (count - 1) * interval, sorted(lines.items()), hidden


def fold_angles(kind, reverse=False, inside=INSIDE, outside=OUTSIDE):
    """Pleats Fold: the angles given in turn to the lines crossed."""
    if kind not in TYPES:
        raise ValueError("Pleats Type: %s" % " / ".join(TYPES))
    i, o = (outside, inside) if reverse and kind != "knife" else (inside, outside)
    if kind == "knife":
        return [FLAT, outside, inside] if reverse else [inside, outside, FLAT]
    return [i, o, o, i] if kind == "box" else [i, o]


# ---- small geometry
def _panel(panels, name):
    p = next((p for p in panels if p["name"] == name), None)
    if p is None:
        raise ValueError("no panel %s" % name)
    return p


def _next(panels):
    return max([q[3] for p in panels for q in gp.all_points(p)] + [s["sid"] for p in panels for s in p.get("internals") or ()] + [0]) + 1


def _idx(panel, pid):
    return next(i for i, p in enumerate(panel["pts"]) if p[3] == pid)


def _frac_of_point(panel, eid, pid):
    """Fraction of edge eid's drawn length from its start to its control point pid."""
    run = gp.run_of(panel, eid)
    ctrl = [panel["pts"][i] for i in run]
    k = next(m for m, i in enumerate(run) if panel["pts"][i][3] == pid)
    line = gp.curve(ctrl, 48)
    cum, at = 0.0, None
    for j in range(len(line)):
        if j:
            cum += math.hypot(line[j][0] - line[j - 1][0], line[j][1] - line[j - 1][1])
        if at is None and (line[j][2] == k or (k == len(ctrl) - 1 and j == len(line) - 1)):
            at = cum
    return at / cum if cum > 0 else 0.0


def _locate(panel, q, nextid, kind=CORNER):
    """A point of the outline at q: the one already there (a curve point becomes a corner when kind is CORNER, the
    segment keeping its shape), else a new one on the nearest segment.  -> (point id, nextid, split) with split =
    (edge id cut, id of the new edge, fraction of the old edge's length where) or None."""
    pts = panel["pts"]
    near = min(pts, key=lambda p: math.hypot(p[0] - q[0], p[1] - q[1]))
    if math.hypot(near[0] - q[0], near[1] - q[1]) <= gi.TOL:
        if kind != CORNER or near[2] == CORNER:
            return near[3], nextid, None
        eid = next(e for run, e in gp.edges(panel) if near[3] in [pts[i][3] for i in run[1:-1]])
        gp.as_bezier(panel, gp.run_of(panel, eid))
        t = _frac_of_point(panel, eid, near[3])
        near[2] = CORNER
        return near[3], nextid, (eid, near[3], t)
    eid = gi._edge_at(panel, q)
    gp.insert_at(panel, eid, q, kind, nextid)
    split = None
    if kind == CORNER:
        la, lb = gp.edge_length(panel, gp.run_of(panel, eid)), gp.edge_length(panel, gp.run_of(panel, nextid))
        split = (eid, nextid, la / (la + lb) if la + lb > 0 else 0.5)
    return nextid, nextid + 1, split


def _between(panel, ia, ib):
    """Indices of the outline points after ia and before ib, in outline order."""
    n = len(panel["pts"])
    return [(ia + k) % n for k in range(1, (ib - ia) % n)]


def _ring(pts):
    """The closed polyline of an outline made of these points (closed by a straight line from the last to the first,
    which are corners)."""
    return gi.ring({"pts": [list(p) for p in pts]})


def _side_of(panel, ia, ib, side):
    """Which part the point `side` lies in: (moving indices, start index, end index) with the moving part running
    from start to end in outline order."""
    pts = panel["pts"]
    F, B = _between(panel, ia, ib), _between(panel, ib, ia)
    rf = _ring([pts[ia]] + [pts[i] for i in F] + [pts[ib]])
    rb = _ring([pts[ib]] + [pts[i] for i in B] + [pts[ia]])
    if gi.inside(side, rf):
        return F, ia, ib, rf
    if gi.inside(side, rb):
        return B, ib, ia, rb
    raise ValueError("Pick a side inside the pattern|click inside the pattern, on the side that moves")


def _toward(ring, a, b):
    """Unit normal of the line a-b toward the middle of the polyline ring."""
    tx, ty = b[0] - a[0], b[1] - a[1]
    L = math.hypot(tx, ty)
    if L < 1e-9:
        raise ValueError("The two points are one|pick two different points")
    n = (-ty / L, tx / L)
    cx = sum(p[0] for p in ring) / len(ring) - a[0]
    cy = sum(p[1] for p in ring) / len(ring) - a[1]
    return n if n[0] * cx + n[1] * cy >= 0 else (-n[0], -n[1])


def _inner_points(panel, ring):
    """The points of the panel's internal shapes inside the closed polyline."""
    return [p for s in panel.get("internals") or () for p in s["pts"] if gi.inside(p, ring)]


# ---- Pleats
def pleats(panels, name, a, b, side, kind="knife", count=3, depth=0.03, interval=0.0, reverse=False, inside=INSIDE, outside=OUTSIDE,
           strength=STRENGTH, nextid=None):
    """MD's Pleats on panel `name`: reference line from outline point a to outline point b (x, y), `side` a point in
    the part that moves.  -> (info, nextid); info = {"W", "lines": [shape ids], "strip", "hidden", "splits": [(edge,
    new edge, fraction)], "joins": [(edge in, edge out, [(edge id, length, sewable)])]} (the seams' rebuild, resew)."""
    panel = _panel(panels, name)
    nextid = nextid or _next(panels)
    W, lines, hidden = layout(kind, count, depth, interval, reverse)
    pa, nextid, sa = _locate(panel, a, nextid)
    pb, nextid, sb = _locate(panel, b, nextid)
    if pa == pb:
        raise ValueError("The two points are one|pick two different points of the outline")
    pts = panel["pts"]
    moving, S, E, ring = _side_of(panel, _idx(panel, pa), _idx(panel, pb), side)
    Sp, Ep = pts[S], pts[E]
    n = _toward(ring, Sp, Ep)
    for p in _inner_points(panel, ring):
        p[0] += W * n[0]; p[1] += W * n[1]
    for i in moving:
        pts[i][0] += W * n[0]; pts[i][1] += W * n[1]
    inner = [o for o, how in lines if EPS < o < W - EPS]

    def at(P, o, pid):
        return [P[0] + o * n[0], P[1] + o * n[1], CORNER, pid]
    S_fixed = list(Sp[:4]); gp.set_handle(S_fixed, IN, gp.handle(Sp, IN)); S_fixed[3] = nextid; nextid += 1
    s_strip = []
    for o in inner:
        s_strip.append(at(Sp, o, nextid)); nextid += 1
    S_move = Sp                                            # keeps its id: the moved segment after it keeps its own
    gp.set_handle(S_move, IN, None)
    S_move[0] += W * n[0]; S_move[1] += W * n[1]
    E_move = list(Ep[:4]); gp.set_handle(E_move, IN, gp.handle(Ep, IN)); E_move[3] = nextid; nextid += 1
    E_move[0] += W * n[0]; E_move[1] += W * n[1]
    e_strip = []
    for o in reversed(inner):
        e_strip.append(at(Ep, o, nextid)); nextid += 1
    E_fixed = Ep                                           # keeps its id: the segment after it stays
    gp.set_handle(E_fixed, IN, None)
    rest = _between(panel, E, S)
    panel["pts"] = [S_fixed] + s_strip + [S_move] + [pts[i] for i in moving] + [E_move] + e_strip + [E_fixed] + [pts[i] for i in rest]
    gp.set_handle(S_fixed, OUT, None)
    gp.set_handle(E_move, OUT, None)
    # the strip's segments on both sides, with what of them shows when the pleats are folded
    offs = [0.0] + inner + [W]
    hid = lambda o0, o1: any(h0 - EPS <= min(o0, o1) and max(o0, o1) <= h1 + EPS for h0, h1 in hidden)
    s_ids = [S_fixed[3]] + [p[3] for p in s_strip]
    e_ids = [E_move[3]] + [p[3] for p in e_strip]
    s_pieces = [(s_ids[k], offs[k + 1] - offs[k], not hid(offs[k], offs[k + 1])) for k in range(len(offs) - 1)]
    r_offs = offs[::-1]
    e_pieces = [(e_ids[k], r_offs[k] - r_offs[k + 1], not hid(r_offs[k], r_offs[k + 1])) for k in range(len(offs) - 1)]
    # the fold lines across the panel
    sids = []
    for o, how in lines:
        shape, nextid = gi.new_shape(panel, [(S_fixed[0] + o * n[0], S_fixed[1] + o * n[1]), (E_fixed[0] + o * n[0], E_fixed[1] + o * n[1])],
                                     nextid, False, "pleat")
        shape["fold"] = {"angle": float({"in": inside, "out": outside, "flat": FLAT}[how]), "strength": float(min(max(strength, 0.0), 20.0)), "rendering": "smooth"}
        sids.append(shape["sid"])
    rec = {"kind": kind, "count": int(count), "depth": float(depth), "interval": float(interval), "reverse": bool(reverse), "lines": sids,
           "strip": [e for e, _, _ in s_pieces + e_pieces], "hidden": [e for e, _, vis in s_pieces + e_pieces if not vis]}
    panel["pleats"] = list(panel.get("pleats") or []) + [rec]
    e_in_S = next(e for run, e in gp.edges(panel) if panel["pts"][run[-1]][3] == S_fixed[3])
    e_in_E = next(e for run, e in gp.edges(panel) if panel["pts"][run[-1]][3] == E_move[3])
    sew_all = kind == "accordion"
    joins = [(e_in_S, S_move[3], [(e, L, vis or sew_all) for e, L, vis in s_pieces]),
             (e_in_E, E_fixed[3], [(e, L, vis or sew_all) for e, L, vis in e_pieces])]
    return {"W": W, "n": n, "lines": sids, "strip": rec["strip"], "hidden": rec["hidden"], "splits": [s for s in (sa, sb) if s],
            "joins": joins, "panel": name, "moved": [S_move[3], E_move[3]], "fixed": [S_fixed[3], E_fixed[3]]}, nextid


def pleats_fold(panels, name, a, b, kind="knife", reverse=False, inside=INSIDE, outside=OUTSIDE, strength=STRENGTH):
    """MD's Pleats Fold: the internal lines of panel `name` that the stroke a -> b crosses, in its order, get the fold
    angles of the pleat type and the strength.  -> [(shape id, angle)]."""
    panel = _panel(panels, name)
    angles = fold_angles(kind, reverse, inside, outside)
    hits = []
    for s in panel.get("internals") or ():
        if s.get("closed") or s.get("baseline"):
            continue
        samples = gi.shape_samples(s)
        for p, q in zip(samples, samples[1:]):
            c = gi.seg_cross(a, b, p, q)
            if c is not None:
                hits.append((c[0], s))
                break
    hits.sort(key=lambda h: h[0])
    out = []
    for k, (_, s) in enumerate(hits):
        ang = float(angles[k % len(angles)])
        s["fold"] = {"angle": ang, "strength": float(min(max(strength, 0.0), 20.0)), "rendering": (s.get("fold") or {}).get("rendering", "smooth")}
        out.append((s["sid"], ang))
    return out


def fold_color(angle):
    """Pleats Fold's highlight of a line: yellow toward 0 (outside), light blue toward 360 (inside), None flat."""
    if angle is None or abs(angle - FLAT) < 1e-6:
        return None
    return (1.0, 0.9, 0.1) if angle < FLAT else (0.45, 0.8, 1.0)


# ---- Slash & Spread
def _rot(p, c, ang):
    x, y = p[0] - c[0], p[1] - c[1]
    cs, sn = math.cos(ang), math.sin(ang)
    return c[0] + cs * x - sn * y, c[1] + sn * x + cs * y


def _rot_point(p, c, ang):
    p[0], p[1] = _rot(p, c, ang)
    for side in (IN, OUT):
        h = gp.handle(p, side)
        if h:
            gp.set_handle(p, side, _rot(h, (0.0, 0.0), ang))


def spread_angle(L, distance):
    """The angle (degrees) that opens a slash L long by `distance` at its open end."""
    if L <= 0 or distance < 0:
        raise ValueError("Spread: Distance 0 or more")
    return math.degrees(2 * math.asin(min(1.0, distance / (2 * L))))


def slash_spread(panels, name, s0, s1, side, angle=None, distance=None, both=False, smooth=True, nextid=None):
    """MD's Slash & Spread of panel `name`: the slash from outline point s0 (it opens there) to outline point s1 (the
    pivot); the part holding `side` turns about the pivot by `angle` degrees (or as far as opens `distance` m), both:
    each part half of it.  -> (info, nextid); info = {"angle", "distance", "open": (fixed copy id, moved copy id),
    "pivot", "splits", "joins", "remap": [(edge, old fraction of the opening, new fractions of its two copies)]} (the
    seams' rebuild, resew)."""
    panel = _panel(panels, name)
    nextid = nextid or _next(panels)
    L = math.hypot(s1[0] - s0[0], s1[1] - s0[1])
    if angle is None:
        if distance is None:
            raise ValueError("Spread: give a Distance or an Angle")
        angle = spread_angle(L, distance)
    th = math.radians(float(angle))
    corner_at = lambda q: any(p[2] == CORNER and math.hypot(p[0] - q[0], p[1] - q[1]) <= gi.TOL for p in panel["pts"])
    k0 = CORNER if (not smooth or corner_at(s0)) else CURVE
    k1 = CORNER if (not smooth or corner_at(s1)) else CURVE
    e0 = None if k0 == CORNER else gi._edge_at(panel, s0)
    p0, nextid, sp0 = _locate(panel, s0, nextid, k0)
    p1, nextid, sp1 = _locate(panel, s1, nextid, k1)
    if p0 == p1:
        raise ValueError("The two points are one|pick two different points of the outline")
    t0_old = _frac_of_point(panel, e0, p0) if e0 is not None else None
    pts = panel["pts"]
    i0, i1 = _idx(panel, p0), _idx(panel, p1)
    moving, S, E, ring = _side_of(panel, i0, i1, side)
    F_other = _between(panel, E, S)
    oring = _ring([pts[E]] + [pts[i] for i in F_other] + [pts[S]])
    O, Pv = pts[i0], pts[i1]
    c = (Pv[0], Pv[1])
    n = _toward(ring, Pv, O)
    perp = (-(O[1] - c[1]), O[0] - c[0])                   # where a turn by + moves the open end
    sign = 1.0 if perp[0] * n[0] + perp[1] * n[1] >= 0 else -1.0
    am, ao = (sign * th / 2, -sign * th / 2) if both else (sign * th, 0.0)
    inner_m, inner_o = _inner_points(panel, ring), (_inner_points(panel, oring) if both else [])
    dup = list(O[:4])
    gp.set_handle(dup, IN, gp.handle(O, IN)); gp.set_handle(dup, OUT, gp.handle(O, OUT))
    # the copy on the moving side: when the moving part starts at the open end it follows the open end (the moved
    # segment keeps its id); when it ends there it precedes it and gets the new id
    if S == i0:
        fixed_pt, move_pt = dup, O
        dup[3] = nextid
    else:
        fixed_pt, move_pt = O, dup
        dup[3] = nextid
    nextid += 1
    if k0 == CORNER:
        if S == i0:
            gp.set_handle(fixed_pt, OUT, None); gp.set_handle(move_pt, IN, None)
        else:
            gp.set_handle(move_pt, OUT, None); gp.set_handle(fixed_pt, IN, None)
    else:                                                  # curve points: the curve through them finds its own tangents
        for p in (fixed_pt, move_pt):
            gp.set_handle(p, IN, None); gp.set_handle(p, OUT, None)
    for i in moving:
        _rot_point(pts[i], c, am)
    _rot_point(move_pt, c, am)
    for p in inner_m:
        _rot_point(p, c, am)
    if both:
        for i in F_other:
            _rot_point(pts[i], c, ao)
        _rot_point(fixed_pt, c, ao)
        for p in inner_o:
            _rot_point(p, c, ao)
    if S == i0:
        order = [fixed_pt, move_pt] + [pts[i] for i in moving] + [Pv] + [pts[i] for i in F_other]
    else:
        order = [Pv] + [pts[i] for i in moving] + [move_pt, fixed_pt] + [pts[i] for i in F_other]
    panel["pts"] = order
    info = {"angle": math.degrees(th), "distance": 2 * L * math.sin(th / 2), "open": (fixed_pt[3], move_pt[3]), "pivot": p1,
            "splits": [s for s in (sp0, sp1) if s], "joins": [], "remap": []}
    first, second = (fixed_pt, move_pt) if S == i0 else (move_pt, fixed_pt)
    if k0 == CORNER:                                       # the opening is a new straight segment: sewn on with what crosses it
        gap = math.hypot(first[0] - second[0], first[1] - second[1])
        e_in = next(e for run, e in gp.edges(panel) if panel["pts"][run[-1]][3] == first[3])
        info["joins"] = [(e_in, second[3], [(first[3], gap, True)])]
    else:                                                  # one curve through the opening: its seams stretched over it
        info["remap"] = [(e0, t0_old, _frac_of_point(panel, e0, first[3]), _frac_of_point(panel, e0, second[3]))]
    return info, nextid


def slash_line(panels, sid, click, side, angle=None, distance=None, both=False, smooth=True, nextid=None):
    """Slash & Spread along an internal line (both ends on the outline): it opens at the end nearer `click`, turns
    about the other; the line is the cut, so it goes.  -> (info, nextid)."""
    panel, shape = gp.ishape(panels, sid)
    if shape is None or shape.get("closed"):
        raise ValueError("Slash line: an open internal line")
    a, b = shape["pts"][0], shape["pts"][-1]
    rim = gi.ring(panel)
    for p in (a, b):
        if min(gp._seg_near(p, u, v)[0] for u, v in zip(rim, rim[1:])) > ON_OUTLINE:
            raise ValueError("Slash line not on the outline|both ends of the internal line have to be on the outline")
    s0, s1 = ((a, b) if math.hypot(a[0] - click[0], a[1] - click[1]) <= math.hypot(b[0] - click[0], b[1] - click[1]) else (b, a))
    on_rim = lambda p: min(((gp._seg_near(p, u, v)) for u, v in zip(rim, rim[1:])), key=lambda r: r[0])[1]
    gi.remove_shape(panel, shape)
    return slash_spread(panels, panel["name"], on_rim(s0), on_rim(s1), side, angle, distance, both, smooth, nextid)


# ---- Elastic
def elastic_of(panel, eid):
    return next((e for e in panel.get("elastic") or () if e["eid"] == eid), None)


def set_elastic(panels, name, edge=None, sid=None, rng=(0.0, 1.0), on=True, strength=None, ratio=None):
    """Elastic on an outline segment (`edge`) or internal line (`sid`) of panel `name`, over the stretch rng; the one
    already on that stretch is changed.  ratio: percent of the pattern length (10 - 200).  -> its id (eid)."""
    if (edge is None) == (sid is None):
        raise ValueError("Elastic: an outline segment or an internal line")
    panel = _panel(panels, name)
    if edge is not None and gp.run_of(panel, edge) is None:
        raise ValueError("%s has no outline segment %d" % (name, edge))
    if sid is not None and not any(s["sid"] == sid for s in panel.get("internals") or ()):
        raise ValueError("%s has no internal line %d" % (name, sid))
    r = [float(min(rng)), float(max(rng))]
    key = ("edge", int(edge)) if edge is not None else ("sid", int(sid))
    els = list(panel.get("elastic") or [])
    el = next((e for e in els if e.get(key[0]) == key[1] and abs(e["range"][0] - r[0]) < 1e-6 and abs(e["range"][1] - r[1]) < 1e-6), None)
    if el is None:
        el = {"eid": max([e["eid"] for e in els] + [0]) + 1, key[0]: key[1], "range": r, "on": True, "strength": ELASTIC_STRENGTH, "ratio": 100.0}
        els.append(el)
    el["on"] = bool(on)
    if strength is not None:
        el["strength"] = float(max(strength, 0.0))
    if ratio is not None:
        el["ratio"] = float(min(max(ratio, ELASTIC_RATIO[0]), ELASTIC_RATIO[1]))
    panel["elastic"] = els
    return el["eid"]


def remove_elastic(panels, name, eid=None):
    panel = _panel(panels, name)
    els = [e for e in panel.get("elastic") or () if eid is not None and e["eid"] != eid]
    if els:
        panel["elastic"] = els
    else:
        panel.pop("elastic", None)


def elastic_line_length(panel, el):
    import garment_fabric as gf
    line = next((ln for e, ln in gf.elastic_lines(panel, every=True) if e is el), None)
    return gf._polyline_length(line) if line else 0.0


def elastic_length(panels, name, eids, length, entire=False):
    """MD's Length / Entire Length: the elastics `eids` of panel `name` get the ratio that makes each (entire: all of
    them together) `length` m long.  -> {eid: ratio}."""
    panel = _panel(panels, name)
    els = [elastic_of(panel, e) for e in eids]
    if any(e is None for e in els) or not els:
        raise ValueError("no elastic %s on %s" % (eids, name))
    lens = [elastic_line_length(panel, e) for e in els]
    out = {}
    for e, L in zip(els, lens):
        base = sum(lens) if entire else L
        e["ratio"] = float(min(max(100.0 * length / base, ELASTIC_RATIO[0]), ELASTIC_RATIO[1])) if base > 0 else e["ratio"]
        out[e["eid"]] = e["ratio"]
    return out


# ---- the seams of Garment Sew through an edit (pleats, slash)
def _other(s):
    return "b" if s == "a" else "a"


def _paired(r, s, start):
    """The other side's place that meets side s's stretch start (start) or end."""
    q0, q1 = r["r" + _other(s)]
    same = not r["flip"]
    return (q0 if same else q1) if start else (q1 if same else q0)


def _set(r, s, e, rng):
    out = dict(r, i=None)
    out[s] = e
    out["r" + s] = (round(min(max(min(rng), 0.0), 1.0), 6), round(min(max(max(rng), 0.0), 1.0), 6))
    return out


def _split_rows(rows, e, p, tp):
    """Edge e was cut at fraction tp of its length; the part after it is edge p."""
    out = []
    for r in rows:
        cur = [r]
        for s in "ab":
            nxt = []
            for q in cur:
                if q[s] != e:
                    nxt.append(q)
                    continue
                r0, r1 = q["r" + s]
                if r1 <= tp + EPS:
                    nxt.append(_set(q, s, e, (r0 / tp, r1 / tp)))
                elif r0 >= tp - EPS:
                    nxt.append(_set(q, s, p, ((r0 - tp) / (1 - tp), (r1 - tp) / (1 - tp))))
                else:
                    u = (tp - r0) / (r1 - r0)
                    o = _other(s)
                    q0, q1 = q["r" + o]
                    if not q["flip"]:
                        qm = q0 + u * (q1 - q0); oa, ob = (q0, qm), (qm, q1)
                    else:
                        qm = q1 - u * (q1 - q0); oa, ob = (qm, q1), (q0, qm)
                    nxt.append(_set(_set(q, s, e, (r0 / tp, 1.0)), o, q[o], oa))
                    nxt.append(_set(_set(q, s, p, (0.0, (r1 - tp) / (1 - tp))), o, q[o], ob))
            cur = nxt
        out += cur
    return out


def _remap_rows(rows, e, tp, f_first, f_second):
    """Edge e runs on through an opening at fraction tp of its old length: the part before it is now 0 - f_first of
    the edge, the part after it f_second - 1; a stretch over tp runs over the opening."""
    lin = lambda t, a0, a1, b0, b1: b0 + (t - a0) * (b1 - b0) / (a1 - a0) if a1 - a0 > EPS else b0
    lo = lambda t: lin(t, 0.0, tp, 0.0, f_first) if t < tp - EPS else lin(t, tp, 1.0, f_second, 1.0)
    hi = lambda t: lin(t, 0.0, tp, 0.0, f_first) if t <= tp + EPS else lin(t, tp, 1.0, f_second, 1.0)
    out = []
    for r in rows:
        q = r
        for s in "ab":
            if q[s] == e:
                r0, r1 = q["r" + s]
                q = _set(q, s, e, (lo(r0), hi(r1)))
        out.append(q)
    return out


def _join_rows(rows, e_in, e_out, pieces, lengths):
    """A seam line through the place where edge e_in ends and e_out starts (two seams meeting there on one stretch of
    another edge) sewn again over e_in, the sewable pieces put in between [(edge id, length, sewable)] and e_out."""
    for r1 in rows:
        for s in "ab":
            if r1[s] != e_in or abs(r1["r" + s][1] - 1.0) > 1e-4:
                continue
            o = _other(s)
            q_end = _paired(r1, s, False)
            for r2 in rows:
                if r2 is r1:
                    continue
                for s2 in "ab":
                    o2 = _other(s2)
                    if r2[s2] != e_out or abs(r2["r" + s2][0]) > 1e-4 or r2[o2] != r1[o] or abs(_paired(r2, s2, True) - q_end) > 1e-3:
                        continue
                    a0, b1 = r1["r" + s][0], r2["r" + s2][1]
                    A = [(e_in, a0, 1.0, lengths[e_in] * (1.0 - a0))] + [(e, 0.0, 1.0, L) for e, L, ok in pieces if ok and L > EPS] \
                        + [(e_out, 0.0, b1, lengths[e_out] * b1)]
                    B = [(r1[o], _paired(r1, s, True), _paired(r2, s2, False), 1.0)]
                    new = []
                    for ae, x0, x1, be, y0, y1 in gp.split_chains(A, B):
                        q = _set(_set(r1, s, ae, (x0, x1)), o, be, (y0, y1))
                        q["flip"] = int((x0 > x1) != (y0 > y1))
                        new.append(q)
                    return [q for q in rows if q is not r1 and q is not r2] + new
    return rows


def read_rows(sew):
    """Garment Sew's seams with their Seamline Property: gp.seam_rows + "i" (from 1), "props"."""
    rows = []
    for i, r in enumerate(gp.seam_rows(sew), 1):
        props = {}
        for name in gp.SEAM_PARMS + ("mngroup",):
            p = sew.parm("%s%d" % (name, i))
            if p is not None:
                props[name] = p.eval()
        rows.append(dict(r, i=i, props=props))
    return rows


def write_rows(sew, before, after):
    """Garment Sew's seams from `before` to `after`: the changed ones go, the new ones (i None) are added with the
    Seamline Property of the seam they came from."""
    keep = {r["i"] for r in after if r.get("i")}
    for i in sorted({r["i"] for r in before} - keep, reverse=True):
        sew.parm("seams").removeMultiParmInstance(i - 1)
    for r in after:
        if r.get("i"):
            continue
        n = sew.evalParm("seams") + 1
        sew.parm("seams").set(n)
        for s in "ab":
            sew.parm("edge%s%d" % (s, n)).set(int(r[s]))
            sew.parm("panel%s%d" % (s, n)).set(r["panel" + s])
            sew.parmTuple("pos%s%d" % (s, n)).set(tuple(r["pos" + s]))
            if sew.parmTuple("range%s%d" % (s, n)) is not None:
                sew.parmTuple("range%s%d" % (s, n)).set(tuple(r["r" + s]))
        sew.parm("flip%d" % n).set(int(bool(r["flip"])))
        for name, v in (r.get("props") or {}).items():
            p = sew.parm("%s%d" % (name, n))
            if p is not None:
                p.set(v)


def resew(sew, panels, info):
    """Garment Sew's seams carried through a pleat or a slash (info of pleats / slash_spread).  -> how many seams
    were made again."""
    before = read_rows(sew)
    rows = list(before)
    for e, p, tp in info.get("splits") or ():
        rows = _split_rows(rows, e, p, tp)
    for e, tp, f_first, f_second in info.get("remap") or ():
        rows = _remap_rows(rows, e, tp, f_first, f_second)
    lengths = {}
    for panel in panels:
        for run, e in gp.edges(panel):
            lengths[e] = gp.edge_length(panel, run)
    for e_in, e_out, pieces in info.get("joins") or ():
        rows = _join_rows(rows, e_in, e_out, pieces, lengths)
    write_rows(sew, before, rows)
    return sum(1 for r in rows if not r.get("i"))


# ---- on the node (one undo step each, Garment Sew's seams carried over)
def _store(pat, panels, nextid, label, info=None):
    import hou
    sew = gp.downstream(pat)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(pat, panels, nextid)
        if sew is not None and info is not None:
            info["resewn"] = resew(sew, panels, info)
    return info


def pleats_node(pat, name, a, b, side, **kw):
    """Pleats on the Garment Pattern node.  -> info (pleats)."""
    panels, nextid = gp.load(pat)
    info, nextid = pleats(panels, name, a, b, side, nextid=nextid, **kw)
    return _store(pat, panels, nextid, "Pleats", info)


def pleats_fold_node(pat, name, a, b, **kw):
    panels, nextid = gp.load(pat)
    out = pleats_fold(panels, name, a, b, **kw)
    _store(pat, panels, nextid, "Pleats Fold")
    return out


def slash_node(pat, name, s0, s1, side, **kw):
    panels, nextid = gp.load(pat)
    info, nextid = slash_spread(panels, name, s0, s1, side, nextid=nextid, **kw)
    return _store(pat, panels, nextid, "Slash & Spread", info)


def slash_line_node(pat, sid, click, side, **kw):
    panels, nextid = gp.load(pat)
    info, nextid = slash_line(panels, sid, click, side, nextid=nextid, **kw)
    return _store(pat, panels, nextid, "Slash & Spread", info)


def elastic_node(pat, name, **kw):
    panels, nextid = gp.load(pat)
    eid = set_elastic(panels, name, **kw)
    _store(pat, panels, nextid, "Elastic")
    return eid


def elastic_length_node(pat, name, eids, length, entire=False):
    panels, nextid = gp.load(pat)
    out = elastic_length(panels, name, eids, length, entire)
    _store(pat, panels, nextid, "Elastic Length")
    return out


# ---- M:N and Pleats Sewing on Garment Sew's edges (geo: its input, one polyline per edge)
def next_group(sew):
    """A number for a new M:N group of seams (Garment Sew's mngroup#)."""
    if sew.parm("mngroup1") is None and sew.evalParm("seams"):
        return 0
    return max([sew.evalParm("mngroup%d" % i) for i in range(1, sew.evalParm("seams") + 1) if sew.parm("mngroup%d" % i) is not None] + [0]) + 1


def group_of(sew, i):
    """The M:N group (0: none) of seam i (from 1)."""
    p = sew.parm("mngroup%d" % i)
    return p.eval() if p is not None else 0


def _grouped(sew, made):
    g = next_group(sew)
    if g:
        for i in made:
            if sew.parm("mngroup%d" % i) is not None:
                sew.parm("mngroup%d" % i).set(g)
    return g


def sew_mn(sew, geo, A, B):
    """MD's M:N Segment / Free Sewing: the stretches A [(prim number, from, to)] sewn to B, both cut in proportion
    to their lengths; the seams made share one mngroup.  -> the numbers of the seams added."""
    made = gp.sew_chains(sew, geo, A, B, None)
    _grouped(sew, made)
    return made


def visible(panels, geo, chain):
    """The stretches of a pleated chain that show when its pleats are folded: those not on a hidden strip segment
    ("pleats" of the panel); a panel without that record: every third (MD: every three segments a pleat)."""
    hidden = {e for p in panels for rec in p.get("pleats") or () for e in rec.get("hidden") or ()}
    has_ids = geo.findPrimAttrib("edgeid") is not None
    ids = [geo.prim(e).attribValue("edgeid") if has_ids else -1 for e, t0, t1 in chain]
    names = {geo.prim(e).attribValue("panel") for e, t0, t1 in chain}
    if any(p["name"] in names and p.get("pleats") for p in panels):
        return [c for c, i in zip(chain, ids) if i not in hidden]
    return [c for k, c in enumerate(chain) if k % 3 == 2]


def pleats_sew(sew, geo, panels, A, B):
    """MD's Pleats Sewing: the stretches A of the other panel sewn to the pleated stretches B, only to what shows
    when the pleats are folded (so each pleat's two ends meet at one place of A).  -> the seams added."""
    Bv = visible(panels, geo, B)
    if not Bv:
        raise ValueError("no visible segment of the pleats in that stretch")
    made = gp.sew_chains(sew, geo, A, Bv, None)
    _grouped(sew, made)
    return made
