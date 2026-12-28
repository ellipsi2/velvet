"""Headless checks of ladder stage 2 wave 2B: Marvelous Designer's advanced 2D pattern edits (garment_edit.py and the
pattern tool houdini/viewer_states/garment_pattern_edit.py), Free / 1:N / 3D Segment Sewing, Edit Sewing Line Length,
Show / Hide Sewing and the Seamline Property (the sewing tool garment_sew_pick.py, the 3D tool garment_shape_drag.py,
the cloth solver garment_link.py).

1. The edits themselves (garment_edit): Smooth Curve (a rounded corner, a rounded segment made again), Create Smooth
   Curve (a side between two points one curve over their reference line; a range edited in proportion, D: one point),
   Offset Pattern Outline (Extend / Retract, Number of Offsets, Create Internal Line, Corner Default / Right Angled /
   Unfilled, a selected segment with Side Segment Type Perpendicular / Extend / Mirror), Merge and Merge Symmetric
   Patterns, Rotate / Align to X / Y / Parallel To (patterns and internal shapes), Flip Horizontally / Vertically /
   about a line (patterns and internal shapes), Match Up (start, centre, end, point to point, Match Measurement),
   Unfold (outline and closed internal shape) and Unfold Symmetric Editing, 1:N equal division, the Polygon Lasso test.
2. The pattern tool with made-up mouse, key and menu events (as tests/test_internals.py): Polygon Lasso (a double
   click on empty space, or the menu) and Invert Selection in Transform and Edit Pattern, the Transform Point/Segment
   box, the Smooth Curve tool (a corner or a rounded segment dragged, D, a click's window), the Create Smooth Curve
   tool (start, end, side, the reference line dragged, a range dragged with and without D held, Moving Distance,
   Ctrl+click, Del, Enter, Esc, an open line), the Pattern Edits menu (Offset with its six fields, Rotate, Align and
   Parallel To by picking lines, internal shapes rotated / flipped / aligned / unfolded, Match Up with two selected
   segments or points, Match Measurement, Flip, Merge, Unfold, Unfold Symmetric with Sewing, Remove Linked Editing)
   and the seams carried over by Flip, Merge and Create Smooth Curve.
3. The sewing tool: Free Sewing (two clicks a side, the blue guide catching the pointer, the length difference blue /
   red, Free Sewing Length), 1:N Free and Segment Sewing (Shift, letting Shift go, Delete takes the last pick back,
   Esc cancels, the one segment cut into equal parts), Edit Sewing Line Length (an end dragged, the window's Distance
   Moved / Total Length), Show / Hide Sewing, the Seamline Property window (Turned locks Fold, Sublayer Reverse
   Direction), Save / Open Sewing Style, Polygon Lasso by double click, Invert Selection, Merge from a sewing line.
4. The 3D tool on the Garment Chain starter (no simulation): 3D Segment Sewing (two clicks on the cloth, the seam in
   Garment Sew, the 2D sewing tool and the 3D sewing lines; the sewable edges drawn bold; M:N with Shift), 3D Edit
   Line (Trace as Internal Lines, Convert to Hole / Internal Shape), Hide Sewing in the 3D sewing lines.
5. The cloth solver on the GPU (one run after another): the starter with a side seam sewn by Free Sewing over its top
   70 % (that part closes within 2 mm, the bottom stays open), the starter's back side split and sewn 1:N to the front
   (every pair closed), and two panels in zero gravity with Fold Angle 0 / 90 / 180, Turned, Tension and Sublayer.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pattern_ops_sew.py   (exit code 1 when a check fails)"""
import copy
import math
import os
import sys
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_pattern as gp
import garment_internal as gi
import garment_edit as ge
import garment_tools as gt
import garment_shape as gs
import garment_link as gl
import garment_pattern_edit
import garment_sew_pick
import garment_shape_drag

C, K = gp.CORNER, gp.CURVE
GAP = 0.002
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


def near(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def xy(pts, nd=4):
    return [(round(p[0], nd) + 0.0, round(p[1], nd) + 0.0) for p in pts]


def square(w=0.4, h=0.4, name="a", x=0.0, P=None, n=1):
    P = [] if P is None else P
    n = gp.add_panel(P, n, [(x, 0), (x + w, 0), (x + w, h), (x, h)], name)
    return P, n


def panel(P, name):
    return next(p for p in P if p["name"] == name)


def eids(p):
    return [e for run, e in gp.edges(p)]


def pt(P, pid):
    o = gp.owner(P, pid)
    return (o[1]["pts"] if o[1] else o[0]["pts"])[o[2]]


def mid_of(P, eid):
    pts, run = ge.edge_points(P, eid)
    return gp.along(gp.curve([pts[i] for i in run], 48), 0.5)[:2]


# ==== 1. the edits
print("== edits")
P, n = square()
m = ge.smooth_segment(P, 1, -0.05)
check("Create Smooth Curve: the straight segment bends, its middle the depth aside (right of its direction: out)",
      len(gp.run_of(P[0], 1)) == 2 and near(mid_of(P, 1), (0.2, -0.05), 2e-4) and near(m, (0.2, -0.05)), str(mid_of(P, 1)))
try:
    ge.smooth_segment(P, 99, 0.01)
    check("Create Smooth Curve refuses a segment that is not there", False)
except ValueError:
    check("Create Smooth Curve refuses a segment that is not there", True)

P, n = square()
e, n = ge.round_corner(P, 3, 0.05, 0.5523, n)
a = P[0]
arc_mid = mid_of(P, e)
want = (0.35 + 0.05 * math.cos(math.radians(45)), 0.35 + 0.05 * math.sin(math.radians(45)))
check("Smooth Curve: the corner rounded 50 mm along each segment, a circular arc (curvature 55.23 %)",
      xy(a["pts"]) == [(0.0, 0.0), (0.4, 0.0), (0.4, 0.35), (0.35, 0.4), (0.0, 0.4)] and near(arc_mid, want, 3e-4),
      "%s, the arc's middle %s (circle %s)" % (xy(a["pts"]), xy([arc_mid]), xy([want])))
check("... the segments keep their ids (the arc a new one), the area as a circle's corner",
      eids(a) == [1, 2, e, 3, 4] and abs(gp.area(gi.shape_samples({"pts": a["pts"], "closed": True})[:-1]) - (0.16 - 0.05 ** 2 * (1 - math.pi / 4))) < 2e-5)
P, n = square()
e2, n = ge.round_corner(P, 3, 0.05, 0.0, n)
check("... curvature 0: a straight bevel", near(mid_of(P, e2), (0.375, 0.375), 1e-6), str(mid_of(P, e2)))

SQ = [(0.0, 0.0), (0.4, 0.0), (0.4, 0.4), (0.0, 0.4)]
P, n = square()
n = ge.offset_outline(P, "a", 0.01, 1, True, "default", False, n)
check("Offset Pattern Outline, Extend, Corner Default: a 420 mm square, the ids kept", xy(P[0]["pts"]) == [(-0.01, -0.01), (0.41, -0.01), (0.41, 0.41), (-0.01, 0.41)]
      and eids(P[0]) == [1, 2, 3, 4], str(xy(P[0]["pts"])))
P, n = square()
n = ge.offset_outline(P, "a", 0.01, 1, True, "unfilled", False, n)
check("... Corner Unfilled: the gaps at the corners closed straight (8 points)", len(P[0]["pts"]) == 8 and abs(gp.area(P[0]["pts"]) - (0.42 ** 2 - 4 * 0.01 ** 2 / 2)) < 1e-9,
      str(xy(P[0]["pts"])))
T = []
n = gp.add_panel(T, 1, [(0, 0), (0.4, 0), (0.2, 0.1)], "t")
Td, Tr = copy.deepcopy(T), copy.deepcopy(T)
ge.offset_outline(Td, "t", 0.01, 1, True, "default", False, n)
ge.offset_outline(Tr, "t", 0.01, 1, True, "right", False, n)
check("... on a sharp corner Default runs far out (a miter), Right Angled squares it off 10 mm past the old corner",
      len(Td[0]["pts"]) == 3 and Td[0]["pts"][0][0] < -0.04 and len(Tr[0]["pts"]) == 6 and (-0.01, -0.01) in xy(Tr[0]["pts"]) and (0.41, -0.01) in xy(Tr[0]["pts"]),
      "%s | %s" % (xy(Td[0]["pts"]), xy(Tr[0]["pts"])))
P, n = square()
n = ge.offset_outline(P, "a", 0.01, 2, True, "default", True, n)
s = P[0]["internals"][0]
check("... Number of Offsets 2 (20 mm in all) with Create Internal Line: a closed internal line where the outline was",
      xy(P[0]["pts"]) == [(-0.02, -0.02), (0.42, -0.02), (0.42, 0.42), (-0.02, 0.42)] and s["closed"] and xy(s["pts"]) == SQ, str(xy(P[0]["pts"])))
P, n = square()
n = ge.offset_outline(P, "a", 0.01, 3, False, "right", True, n)
check("... Retract takes the Distance alone (count, corner, internal line ignored)", xy(P[0]["pts"]) == [(0.01, 0.01), (0.39, 0.01), (0.39, 0.39), (0.01, 0.39)]
      and not P[0].get("internals"), str(xy(P[0]["pts"])))
P, n = square()
try:
    ge.offset_outline(P, "a", 0.25, 1, False, "default", False, n)
    check("... a retract past the middle is refused, the outline kept", False)
except ValueError:
    check("... a retract past the middle is refused, the outline kept", xy(P[0]["pts"]) == SQ)
TR = []
n = gp.add_panel(TR, 1, [(0, 0), (0.4, 0), (0.3, 0.4), (0.1, 0.4)], "tr")
got = {}
for side in ge.SIDES:
    Q = copy.deepcopy(TR)
    ge.offset_outline(Q, "tr", 0.05, 1, True, "default", side == "extend", n, eids=[3], side=side)
    got[side] = (xy(Q[0]["pts"]), [q[3] for q in Q[0]["pts"]], Q[0].get("internals"))
check("... a selected segment alone (Side Segment Type Extend): the sides run on along their lines, the ids kept",
      got["extend"][:2] == ([(0.0, 0.0), (0.4, 0.0), (0.2875, 0.45), (0.1125, 0.45)], [1, 2, 3, 4]) and xy(got["extend"][2][0]["pts"]) == [(0.3, 0.4), (0.1, 0.4)],
      str(got["extend"]))
check("... Perpendicular: new side segments square to it, the moved segment keeps its id",
      got["perpendicular"][:2] == ([(0.0, 0.0), (0.4, 0.0), (0.3, 0.4), (0.3, 0.45), (0.1, 0.45), (0.1, 0.4)], [1, 2, 5, 3, 6, 4]), str(got["perpendicular"]))
check("... Mirror: the side segments the mirror images of the old sides",
      got["mirror"][:2] == ([(0.0, 0.0), (0.4, 0.0), (0.3, 0.4), (0.3125, 0.45), (0.0875, 0.45), (0.1, 0.4)], [1, 2, 5, 3, 6, 4]), str(got["mirror"]))

# Create Smooth Curve (MD 2025.0): a reference line between two points, one side of it
P, n = square()
gone = ge.smooth_replace(P, 1, 3, True, -0.05)
want_mid = (0.2 + 0.05 * math.sqrt(0.5), 0.2 - 0.05 * math.sqrt(0.5))
check("Create Smooth Curve: the side from point 1 to 3 (through 2) one curve over the reference line, its middle the depth aside",
      xy(P[0]["pts"]) == [(0.0, 0.0), (0.4, 0.4), (0.0, 0.4)] and gone == [2] and near(mid_of(P, 1), want_mid, 3e-4), "%s %s" % (xy(P[0]["pts"]), mid_of(P, 1)))
P, n = square()
ge.smooth_replace(P, 1, 3, False, -0.05)
check("... the other side (through 4)", [q[3] for q in P[0]["pts"]] == [1, 2, 3] and near(mid_of(P, 3), (0.2 - 0.05 * math.sqrt(0.5), 0.2 + 0.05 * math.sqrt(0.5)), 3e-4))
T = []
n = gp.add_panel(T, 1, [(0, 0), (0.4, 0), (0.2, 0.1)], "t")
try:
    ge.smooth_replace(T, 1, 3, True, 0.01)
    check("... refused when the other side would keep fewer than 3 points", False)
except ValueError:
    check("... refused when the other side would keep fewer than 3 points", len(T[0]["pts"]) == 3)
B = []
n = gp.add_panel(B, 1, [(0, 0), (0.1, 0), (0.2, 0), (0.3, 0), (0.4, 0), (0.4, 0.4), (0, 0.4)], "r")
Bo = copy.deepcopy(B)
moved = ge.range_move(B, 1, 5, True, (0.2, 0.0), (0.0, -0.02))
check("... within a range: the point dragged moves the whole way, its neighbours in proportion, the ends stay",
      xy(B[0]["pts"])[:5] == [(0.0, 0.0), (0.1, -0.01), (0.2, -0.02), (0.3, -0.01), (0.4, 0.0)] and sorted(moved) == [2, 3, 4], str(xy(B[0]["pts"])))
ge.range_move(Bo, 1, 5, True, (0.2, 0.0), (0.0, -0.02), only={3})
check("... D: the pressed point alone", xy(Bo[0]["pts"])[:5] == [(0.0, 0.0), (0.1, 0.0), (0.2, -0.02), (0.3, 0.0), (0.4, 0.0)])
P, n = square()
e, n = ge.round_corner(P, 3, 0.05, 0.5523, n)
V = ge.rounded_corner(P, e)
ge.reround(P, e, 0.1)
check("Smooth Curve on a rounded segment: made again 100 mm from the corner it rounds, both ends keep their ids",
      near(V, (0.4, 0.4)) and xy(P[0]["pts"]) == [(0.0, 0.0), (0.4, 0.0), (0.4, 0.3), (0.3, 0.4), (0.0, 0.4)] and [q[3] for q in P[0]["pts"]] == [1, 2, e, 3, 4],
      str(xy(P[0]["pts"])))
try:
    ge.rounded_corner(P, 1)
    check("... a straight segment is not a rounded one", False)
except ValueError:
    check("... a straight segment is not a rounded one", True)

# internal shapes: Unfold, Flip, Rotate, Align / Parallel To with a selection
P, n = square()
sh, n = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.1), (0.2, 0.3), (0.1, 0.3)], n, True)
n = ge.unfold_shape(P, sh["pts"][1][3], n)
check("Unfold of a closed internal shape about its straight segment: one shape twice as wide, counter-clockwise",
      abs(gp.area(sh["pts"]) - 0.04) < 1e-12 and near(gp.bbox(sh["pts"]), (0.1, 0.1, 0.3, 0.3)) and xy(P[0]["pts"]) == SQ, str(xy(sh["pts"])))
P, n = square()
sh, n = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.1), (0.13, 0.2)], n, True)
ge.flip_shapes(P, [sh["sid"]], "h")
check("Flip Horizontally of an internal shape: mirrored about its box's centre, counter-clockwise, the outline kept",
      sorted(xy(sh["pts"])) == sorted([(0.2, 0.1), (0.1, 0.1), (0.17, 0.2)]) and gp.area(sh["pts"]) > 0 and xy(P[0]["pts"]) == SQ, str(xy(sh["pts"])))
ge.rotate_points(P, {q[3] for q in sh["pts"]}, math.pi / 2)
check("Rotate of an internal shape (its points about their box's centre)", sorted(xy(sh["pts"])) == sorted([(0.2, 0.1), (0.2, 0.2), (0.1, 0.17)]) and xy(P[0]["pts"]) == SQ,
      str(xy(sh["pts"])))
P, n = square()
sh, n = gi.new_shape(P[0], [(0.1, 0.1), (0.3, 0.2), (0.15, 0.3)], n, True)
ge.align(P, sh["pts"][0][3], "x", pids={q[3] for q in sh["pts"]})
check("Align to X Axis with internal shapes selected: they turn, the pattern stays", abs(ge.direction(P, sh["pts"][0][3])) < 1e-9 and xy(P[0]["pts"]) == SQ)
ge.parallel(P, 2, sh["pts"][0][3])
check("Parallel To on an internal shape's line (nothing selected): the shape turns", abs(math.cos(ge.direction(P, sh["pts"][0][3]))) < 1e-9 and xy(P[0]["pts"]) == SQ)

P, n = square()
P, n = square(name="b", x=0.4, P=P, n=n)
ga_, gb_, n = ge.merge(P, 2, 8, n)
A = P[0]
base = [s for s in A.get("internals") or () if s.get("baseline")]
check("Merge: two panels touching along a segment are one, the touching line a baseline", len(P) == 1 and (ga_, gb_) == ("a", "b")
      and abs(gp.area(A["pts"]) - 0.32) < 1e-9 and len(base) == 1 and xy(base[0]["pts"]) == [(0.4, 0.0), (0.4, 0.4)], str(xy(A["pts"])))
check("... the other segments keep their ids (B's bottom keeps B's)", sorted(eids(A)) == [3, 4, 1, 5, 6, 7] or sorted(eids(A)) == [1, 3, 4, 5, 6, 7], str(eids(A)))
P, n = square()
P, n = square(name="b", x=0.7, P=P, n=n)
gp.move_points(P, {5, 6, 7, 8}, 0.0, 0.3)
ge.rotate(P, ["b"], math.radians(30))
ge.merge(P, 2, 8, n)
check("... apart but as long as each other: B is moved onto A first", len(P) == 1 and abs(gp.area(P[0]["pts"]) - 0.32) < 1e-9
      and abs(gp.bbox(P[0]["pts"])[2] - 0.8) < 1e-9, str(xy(P[0]["pts"])))
P = []
n = gp.add_panel(P, 1, [(0, 0), (0.2, 0), (0.2, 0.4), (0, 0.4)], "l")
_, n = gp.clone(P, ["l"], gp.SYM, (0.3, 0.2), n)
check("(a symmetric clone beside it)", len(P) == 2 and P[1].get("link") and abs(gp.bbox(P[1]["pts"])[0] - 0.2) < 1e-9)
name, gone, n = ge.merge_symmetric(P, 2, n)
check("Merge Symmetric Patterns: the halves are one, the link gone, the joint a baseline", len(P) == 1 and abs(gp.area(P[0]["pts"]) - 0.16) < 1e-9
      and not P[0].get("link") and any(s.get("baseline") for s in P[0]["internals"]), "%s %s" % (name, gone))
P, n = square()
try:
    ge.merge_symmetric(P, 2, n)
    check("... refused without a symmetric partner", False)
except ValueError:
    check("... refused without a symmetric partner", True)

P, n = square()
ge.rotate(P, ["a"], math.radians(90))
check("Rotate 90 degrees CCW about the box's centre", xy(P[0]["pts"]) == [(0.4, 0.0), (0.4, 0.4), (0.0, 0.4), (0.0, 0.0)], str(xy(P[0]["pts"])))
P, n = square()
ge.rotate(P, ["a"], math.radians(-45), (0.0, 0.0))
check("Rotate 45 degrees CW about a point", near(P[0]["pts"][1], (0.4 * math.cos(math.radians(45)), -0.4 * math.sin(math.radians(45)))))
P = []
n = gp.add_panel(P, 1, [(0, 0), (0.3, 0.1), (0.1, 0.3)], "t")
ang = ge.align(P, 1, "x")
d1 = ge.direction(P, 1)
ge.align(P, 1, "y")
d2 = ge.direction(P, 1)
check("Align to X / Y Axis: the segment along the axis, the least turn", abs(d1) < 1e-9 and abs(abs(d2) - math.pi / 2) < 1e-9 and abs(ang + math.atan2(0.1, 0.3)) < 1e-9,
      "%.4f %.4f" % (d1, d2))
P, n = square()
n = gp.add_panel(P, n, [(0.6, 0), (0.9, 0.2), (0.7, 0.4)], "t")
ge.parallel(P, 1, 5)
check("Parallel To: the segment turned parallel to the reference", abs(math.sin(ge.direction(P, 5) - ge.direction(P, 1))) < 1e-9 and abs(gp.area(P[1]["pts"]) - gp.area([(0.6, 0), (0.9, 0.2), (0.7, 0.4)])) < 1e-12)

P = []
n = gp.add_panel(P, 1, [(0, 0), (0.4, 0), (0.1, 0.3)], "f")
emap = ge.flip(P, ["f"], "h")
f = P[0]
check("Flip Horizontally: mirrored about the box's centre, counter-clockwise again, each edge named by its new start",
      sorted(xy(f["pts"])) == sorted([(0.4, 0.0), (0.0, 0.0), (0.3, 0.3)]) and gp.area(f["pts"]) > 0 and emap == {1: 2, 2: 3, 3: 1}
      and xy(ge.chord(P, 2)) == [(0.0, 0.0), (0.4, 0.0)], "%s %s" % (xy(f["pts"]), emap))
ge.flip(P, ["f"], "v")
check("Flip Vertically", sorted(xy(f["pts"])) == sorted([(0.4, 0.3), (0.0, 0.3), (0.3, 0.0)]) and gp.area(f["pts"]) > 0)
ge.flip(P, ["f"], line=((0, 0.5), (1, 0.5)))
check("Flip about a baseline (y = 0.5)", sorted(xy(f["pts"])) == sorted([(0.4, 0.7), (0.0, 0.7), (0.3, 1.0)]) and gp.area(f["pts"]) > 0, str(xy(f["pts"])))

P, n = square()
n = gp.add_panel(P, n, [(0.6, 0.1), (0.9, 0.1), (0.9, 0.4), (0.6, 0.4)], "b")
mv = ge.match_up(P, 1, 5, "start")
s1 = xy([pt(P, 1)])
ge.match_up(P, 1, 5, "center")
s2 = xy(ge.chord(P, 1))
ge.match_up(P, 1, 5, "end")
s3 = xy([pt(P, 2)])
check("Match Up To Start / Center / End: the segment's start, middle, end on the target's", s1 == [(0.6, 0.1)] and s2 == [(0.55, 0.1), (0.95, 0.1)] and s3 == [(0.9, 0.1)],
      "%s %s %s" % (s1, s2, s3))
ge.match_point(P, 3, 7)
check("Point to Point Match Up", xy([pt(P, 3)]) == [(0.9, 0.4)] and abs(gp.area(P[0]["pts"]) - 0.16) < 1e-9)
old, new = ge.match_length(P, 1, 5)
check("Match Measurement: the segment gets the reference's length (its end moves)", abs(old - 0.4) < 1e-9 and abs(gp.edge_length(P[0], gp.run_of(P[0], 1)) - 0.3) < 1e-9,
      "%.4f -> %.4f" % (old, new))
p1 = xy([pt(P, 1), pt(P, 2)])
ge.match_length(P, 1, 5, "end", 0.2)
check("... Direction: its start moves instead; a Measurement typed", abs(gp.edge_length(P[0], gp.run_of(P[0], 1)) - 0.2) < 1e-9 and xy([pt(P, 2)]) == p1[1:],
      str(xy([pt(P, 1), pt(P, 2)])))
try:
    ge.match_up(P, 1, 2, "start")
    check("Match Up refuses a target on the same pattern", False)
except ValueError:
    check("Match Up refuses a target on the same pattern", True)

P = []
n = gp.add_panel(P, 1, [(0, 0), (0.2, 0), (0.2, 0.4), (0, 0.4)], "h")
name, pairs, n = ge.unfold(P, 4, n, symmetric=False)
h = P[0]
check("Unfold: the half mirrored about the segment, one panel twice the area, the fold segment gone",
      len(P) == 1 and abs(gp.area(h["pts"]) - 0.16) < 1e-9 and 4 not in eids(h) and near(gp.bbox(h["pts"]), (-0.2, 0.0, 0.2, 0.4)) and "unfold" not in h,
      "%s %s" % (xy(h["pts"]), eids(h)))
P = []
n = gp.add_panel(P, 1, [(0, 0), (0.2, 0), (0.2, 0.4), (0, 0.4)], "h")
name, pairs, n = ge.unfold(P, 4, n, symmetric=True)
h = P[0]
before = copy.deepcopy(P)
pt(P, 2)[0], pt(P, 2)[1] = 0.25, -0.02
n = gp.sync_links(P, before, n)
mate = pt(P, pairs[2])
check("Unfold Symmetric Editing: a point moved on one half moves its mirror", near(mate, (-0.25, -0.02)) and h["unfold"]["pairs"][2] == pairs[2],
      str(xy([mate])))
gp.unlink(P, ["h"])
before = copy.deepcopy(P)
pt(P, 3)[0] = 0.3
gp.sync_links(P, before, n)
check("Remove Linked Editing releases the halves", "unfold" not in h and near(pt(P, pairs[3]), (-0.2, 0.4)))
try:
    P = []
    n = gp.add_panel(P, 1, [(0, 0), (0.2, 0), (0.2, 0.4), (0, 0.4)], "h")
    ge.smooth_segment(P, 4, 0.02)
    ge.unfold(P, 4, n)
    check("Unfold refuses a curved segment", False)
except ValueError:
    check("Unfold refuses a curved segment", True)

eq = gp.split_chains([(1, 0.0, 1.0, 0.2)], [(2, 0.0, 1.0, 0.1), (3, 0.0, 1.0, 0.3)], ([1], [1, 1]))
pr = gp.split_chains([(1, 0.0, 1.0, 0.2)], [(2, 0.0, 1.0, 0.1), (3, 0.0, 1.0, 0.3)])
check("1:N Segment Sewing cuts the one segment into N equal parts (Free Sewing: in proportion to length)",
      [tuple(round(v, 6) for v in q) for q in eq] == [(1, 0.0, 0.5, 2, 0.0, 1.0), (1, 0.5, 1.0, 3, 0.0, 1.0)] and round(pr[0][2], 6) == 0.25, "%s %s" % (eq, pr))
P, n = square()
P, n = square(name="b", x=0.6, P=P, n=n)
got = ge.lasso_select(P, [(-0.05, -0.05), (0.45, -0.05), (0.45, 0.45), (0.2, 0.6), (-0.05, 0.45)])
got2 = ge.lasso_select(P, [(-0.05, -0.05), (0.45, -0.05), (0.45, 0.05), (-0.05, 0.05)])
check("Polygon Lasso: what lies inside (panels whole, points, segments with every point inside)",
      got == (["a"], {1, 2, 3, 4}, {1, 2, 3, 4}) and got2 == ([], {1, 2}, {1}), "%s %s" % (got, got2))


# ==== 2. the pattern tool, with made-up events
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown = hou.Geometry(), False

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, *args):
        pass

    def show(self, on):
        self.shown = on

    def enable(self, on):
        pass

    def draw(self, *args):
        pass


class Settings(object):
    def __init__(self):
        self.grid = True

    def displayOrthoGrid(self):
        return self.grid

    def setDisplayOrthoGrid(self, on):
        self.grid = on


class Viewport(object):
    """A front view, 1000 pixels a metre; rays go along -Z from z = 3."""
    def __init__(self):
        self.scale, self.st = 1000.0, Settings()
        self.right, self.up, self.back = np.array([1.0, 0, 0]), np.array([0.0, 1, 0]), np.array([0.0, 0, 1])

    def mapToScreen(self, p):
        return hou.Vector2(p[0] * self.scale, p[1] * self.scale)

    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / self.scale, y / self.scale, 3)

    def size(self):
        return (0, 0, 800, 600)

    def settings(self):
        return self.st

    def type(self):
        return hou.geometryViewportType.Front

    def draw(self):
        pass


class Viewer(object):
    def __init__(self):
        self.vp, self.said, self.undo = Viewport(), [], 0

    def curViewport(self):
        return self.vp

    def flashMessage(self, icon, text, seconds):
        self.said.append(text)

    def setPromptMessage(self, text):
        self.said.append(text)

    def beginStateUndo(self, label):
        self.undo += 1

    def endStateUndo(self):
        self.undo -= 1

    def name(self):
        return "viewer"


class UI(object):
    """Dialogs answered from a queue: an answer is a value, or a function of what the dialog shows."""
    def __init__(self):
        self.answers, self.asked = [], []

    def _answer(self, shown):
        a = self.answers.pop(0)
        return a(shown) if callable(a) else a

    def readMultiInput(self, message, labels, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(labels), tuple(kwargs.get("initial_contents", ()))))
        return self._answer(tuple(kwargs.get("initial_contents", ())))

    def displayMessage(self, text, buttons=("OK",), **kwargs):
        self.asked.append((kwargs.get("title"), text))
        return self._answer(text)

    def selectFromList(self, choices, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(choices)))
        return self._answer(tuple(choices))

    def paneTabs(self):
        return []

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable
    ui = UI()

    def __getattr__(self, name):
        return getattr(hou, name)


class Device(object):
    def __init__(self, shift=False, ctrl=False, key="", down=None):
        self.shift, self.ctrl, self.key, self.down = shift, ctrl, key, down

    def keyString(self):
        return self.key

    def isKeyDown(self):
        return self.down is True

    def isKeyUp(self):
        return self.down is False


class Event(object):
    def __init__(self, reason, x=0.0, y=0.0, shift=False, ctrl=False, key="", down=None):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, ctrl, key, down)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


R = hou.uiEventReason
for mod in (garment_pattern_edit, garment_sew_pick, garment_shape_drag):
    mod.hou = Hou()
ui = Hou.ui
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here


class Driver(object):
    def __init__(self, state, menu=None):
        self.s, self.menu_name = state, menu

    def ev(self, reason, x, y, **kw):
        if reason in (R.Start, R.Picked):
            self.s.acted, self.s.drag_end = 0.0, 0.0
        return self.s.onMouseEvent({"ui_event": Event(reason, x, y, **kw)})

    def click(self, x, y, **kw):
        return self.ev(R.Picked, x, y, **kw)

    def drag(self, a, b, **kw):
        self.ev(R.Start, a[0], a[1], **kw)
        self.ev(R.Active, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, **kw)
        self.ev(R.Active, b[0], b[1], **kw)
        self.ev(R.Changed, b[0], b[1], **kw)

    def key(self, k):
        return self.s.onKeyEvent({"ui_event": Event(R.Located, key=k)})

    def transit(self, k, down):
        """A key pressed (down) or let go."""
        return self.s.onKeyTransitEvent({"ui_event": Event(R.Located, key=k, down=down)})

    def rclick(self, x, y):
        """The right mouse button over (x, y): what is there becomes the menu's subject (onMenuPreOpen)."""
        self.ev(R.Located, x, y)
        self.s.onMenuPreOpen({"menu": self.menu_name or getattr(type(self.s), "MENU", None) or garment_pattern_edit.MENU, "menu_states": {}, "menu_item_states": {}})

    def menu(self, item, **kw):
        kw["menu_item"] = item
        self.s.onMenuAction(kw)

    def lasso(self, corners, **kw):
        for c in corners:
            self.click(*c)
        self.click(*corners[0], **kw)                      # the first corner again closes it


print("== pattern tool")
geo = hou.node("/obj").createNode("geo", "ops_states")
pat = geo.createNode("garment_pattern")
sew = geo.createNode("garment_sew"); sew.setInput(0, pat)
mesh = geo.createNode("garment_mesh"); mesh.setInput(0, sew)
viewer = Viewer()
state = garment_pattern_edit.State(garment_pattern_edit.NAME, viewer)


def fresh(panels=None, seams=()):
    """Panels a (0-0.4 square, ids 1-4) and b (0.6-1.0, ids 5-8) unless given; Garment Sew gets `seams`."""
    P = panels
    if P is None:
        P, n = square()
        P, n = square(name="b", x=0.6, P=P, n=n)
    n = max(p[3] for pn in P for p in gp.all_points(pn)) + 1
    gp.store(pat, P, n, {})
    sew.parm("seams").set(0)
    gp.add_seams(sew, list(seams))
    state._load()
    state.sel_pts, state.sel_edges, state.sel_panels = set(), set(), set()
    state.lasso, state.picking, state.pivot = None, None, None
    return P


def node_panels():
    return gp.load(pat)[0]


fresh()
state.onEnter({"node": pat})
m = Driver(state)
m.key("a")
m.click(-0.05, -0.05)
m.click(-0.05, -0.05)
started = state.lasso is not None and len(state.lasso) == 1 and near(state.lasso[0], (-0.05, -0.05))
for c_ in [(0.45, -0.05), (0.45, 0.45), (-0.05, 0.45), (-0.05, -0.05)]:
    m.click(*c_)
check("Polygon Lasso in Transform Pattern: a double click on empty space starts it there, the panels inside",
      started and state.tool == "move" and state.sel_panels == {0} and state.lasso is None, str(state.sel_panels))
m.menu("invert")
check("Invert Selection in Transform Pattern: the other panels", state.sel_panels == {1})
m.key("z")
state.sel_pts, state.sel_edges = set(), set()
m.menu("lasso")
m.click(-0.05, -0.05); m.click(0.45, -0.05); m.click(0.45, 0.05); m.click(-0.05, 0.05)
m.ev(R.Located, 0.3, 0.3)
check("... the lasso is drawn while it is made (the pointer as its last corner)", len(state._lasso_lines()) == 1 and len(state._lasso_lines()[0]) == 6)
m.key("enter")
check("Polygon Lasso in Edit Pattern: the points inside and the segments with both ends inside (Enter closes)", state.sel_pts == {1, 2} and state.sel_edges == {1},
      "%s %s" % (state.sel_pts, state.sel_edges))
m.menu("invert")
check("Invert Selection in Edit Pattern", state.sel_pts == {3, 4, 5, 6, 7, 8} and state.sel_edges == {2, 3, 4, 5, 6, 7, 8}, "%s %s" % (state.sel_pts, state.sel_edges))
m.menu("lasso")
m.click(0, 0); m.click(0.1, 0)
m.key("esc")
check("Esc drops the lasso", state.lasso is None and state.sel_pts == {3, 4, 5, 6, 7, 8})

# Transform Point/Segment: the box round selected points in Edit Pattern
fresh()
m.key("z")
m.click(0.2, 0.4)
box = state._xbox()
check("Edit Pattern: a segment selected has the transform box round it", state.sel_pts == {3, 4} and box is not None and near(box["box"], (-0.014, 0.386, 0.414, 0.414), 1e-6),
      str(box and box["box"]))
m.drag(box["e"], (box["e"][0] + 0.2, box["e"][1]))
want3 = -0.014 + (0.4 + 0.014) * (0.614 + 0.014) / (0.414 + 0.014)
got = node_panels()[0]["pts"]
check("Transform Point/Segment: the side handle sizes the selected points only (the other corners stay)",
      abs(pt(node_panels(), 3)[0] - want3) < 1e-6 and abs(pt(node_panels(), 3)[1] - 0.4) < 1e-6 and xy([pt(node_panels(), 1), pt(node_panels(), 2)]) == [(0.0, 0.0), (0.4, 0.0)],
      str(xy(got)))
box = state._xbox()
c = box["centre"]
L0 = math.dist(pt(node_panels(), 3)[:2], pt(node_panels(), 4)[:2])
m.drag(box["rot"], (c[0] - (box["rot"][1] - c[1]), c[1]))   # a quarter turn counter-clockwise about the box's centre
p3, p4 = pt(node_panels(), 3), pt(node_panels(), 4)
check("Transform Point/Segment: the rotation handle turns the selected points about the box's centre",
      abs(math.dist(p3[:2], p4[:2]) - L0) < 1e-6 and abs(p3[0] - p4[0]) < 1e-6 and abs((p3[0] + p4[0]) / 2 - c[0]) < 1e-6, str(xy([p3, p4])))

# the Smooth Curve tool (MD): a corner or a rounded segment dragged; a click: Round Corner by Length
fresh()
state._tool("smooth")
m.drag((0.4, 0.4), (0.4, 0.35))
a = node_panels()[0]
check("Smooth Curve tool: a drag from a corner rounds it, the drag's length along each segment",
      len(a["pts"]) == 5 and xy(a["pts"])[2:4] == [(0.4, 0.35), (0.35, 0.4)] and near(mid_of([a], a["pts"][2][3]), want, 3e-4), str(xy(a["pts"])))
arc = a["pts"][2][3]
m.key("d")
m.drag((0.0, 0.4), (0.0, 0.375))
a = node_panels()[0]
k = next(i for i, q in enumerate(a["pts"]) if near(q, (0.0, 0.35)))
check("D: the drag sets the curvature instead (25 of 50 mm: 50 %)", state.smooth_d and abs(state.smooth_curv - 0.5) < 1e-9 and near(a["pts"][k - 1], (0.05, 0.4))
      and near(gp.handle(a["pts"][k - 1], gp.OUT), (-0.025, 0.0)), str(xy(a["pts"])))
m.key("d")
m.drag(mid_of(node_panels(), arc), (0.4, 0.37))
a = node_panels()[0]
check("... a drag from a rounded segment rounds it again (30 mm from the corner it rounds), its ends keep their ids",
      xy(a["pts"])[2:4] == [(0.4, 0.37), (0.37, 0.4)] and a["pts"][2][3] == arc and a["pts"][3][3] == 3, str(xy(a["pts"])))
before = xy(node_panels()[0]["pts"])
m.drag((0.2, 0.0), (0.2, -0.03))
check("... a straight segment is no rounded one: nothing changes", xy(node_panels()[0]["pts"]) == before)
ui.answers[:] = [lambda shown: (0, ("20", "100"))]
m.click(0.4, 0.0)
a = node_panels()[0]
check("... a click on a corner: Round Corner by Length (Length, Curvature)", ui.asked[-1][0] == "Smooth Curve" and ui.asked[-1][1] == ("Length (mm)", "Curvature (%)")
      and any(near(q, (0.38, 0.0)) for q in a["pts"]) and any(near(q, (0.4, 0.02)) for q in a["pts"]), str(xy(a["pts"])))
ui.answers[:] = [lambda shown: (0, ("50", "55.23"))]
m.click(*mid_of(node_panels(), arc))
a = node_panels()[0]
check("... a click on a rounded segment: the window, the curve made again", ui.asked[-1][0] == "Smooth Curve" and any(near(q, (0.4, 0.35)) for q in a["pts"])
      and any(near(q, (0.35, 0.4)) for q in a["pts"]) and near(mid_of([a], arc), want, 3e-4), str(xy(a["pts"])))
hou.undos.performUndo()
check("... one undo step each", any(near(q, (0.4, 0.37)) for q in node_panels()[0]["pts"]))

# the Create Smooth Curve tool (MD 2025.0)
fresh(seams=[(2, 8, 0, "a", "b"), (4, 6, 0, "a", "b")])
state._tool("csmooth")
m.click(0.0, 0.0)
m.ev(R.Located, 0.3, 0.3)
rubber = len(state.guides["scbase"].geo.points()) == 2
m.click(0.4, 0.2)
added = state.sc["b"]
check("Create Smooth Curve: a click on a point (the start) and one on a segment (a point added there for the end)",
      state.sc["a"] == 1 and near(pt(node_panels(), added), (0.4, 0.2)) and state.sc["stage"] == "side" and rubber)
m.click(0.2, 0.0)
check("... a closed outline: a click chooses the side (through point 2), drawn highlighted with the reference line",
      state.sc["fwd"] is True and state.sc["stage"] == "edit" and len(state.guides["scside"].geo.points()) > 2 and len(state.guides["scbase"].geo.points()) == 2)
nrm = (0.2 / math.hypot(0.4, 0.2), -0.4 / math.hypot(0.4, 0.2))   # right of the reference line (0, 0) -> (0.4, 0.2)
m.drag((0.2, 0.1), (0.2 + 0.02 * nrm[0], 0.1 + 0.02 * nrm[1]))
a = node_panels()[0]
rows = gp.seam_rows(sew)
check("... a drag of the reference line: the side one smooth curve over it (point 2 gone), its middle where the pointer went",
      [q[3] for q in a["pts"]] == [1, added, 3, 4] and near(mid_of([a], 1), (0.2 + 0.02 * nrm[0], 0.1 + 0.02 * nrm[1]), 3e-4), "%s %s" % (xy(a["pts"]), mid_of([a], 1)))
check("... the seam on the replaced side goes with it (one undo step), the other stays", [(r["a"], r["b"]) for r in rows] == [(4, 6)] and not sew.errors(), str(rows))
ui.answers[:] = [lambda shown: (0, ("30",))]
m.rclick(0.2, 0.5)
m.menu("scdistance")
check("... right mouse button > Moving Distance: the drag done again 30 mm", ui.asked[-1][0] == "Create Smooth Curve" and ui.asked[-1][2] == ("20.0",)
      and near(mid_of(node_panels(), 1), (0.2 + 0.03 * nrm[0], 0.1 + 0.03 * nrm[1]), 3e-4), str(mid_of(node_panels(), 1)))
m.key("del")
check("... Del takes the last step back", near(mid_of(node_panels(), 1), (0.2 + 0.02 * nrm[0], 0.1 + 0.02 * nrm[1]), 3e-4) and state.sc is not None)
m.key("enter")
check("... Enter: done", state.sc is None and len(node_panels()[0]["pts"]) == 4)
fresh(panels=[{"name": "r", "pts": [[0, 0, C, 1], [0.1, 0, C, 2], [0.2, 0, C, 3], [0.3, 0, C, 4], [0.4, 0, C, 5], [0.4, 0.4, C, 6], [0, 0.4, C, 7]]}])
state._tool("csmooth")
m.click(0.0, 0.0); m.click(0.4, 0.0); m.click(0.25, 0.0)
m.drag((0.2, 0.0), (0.2, -0.02))
check("... a point of the side dragged: its neighbours follow in proportion, the ends stay",
      xy(node_panels()[0]["pts"])[:5] == [(0.0, 0.0), (0.1, -0.01), (0.2, -0.02), (0.3, -0.01), (0.4, 0.0)], str(xy(node_panels()[0]["pts"])))
m.transit("d", True)
m.drag((0.1, -0.01), (0.1, -0.04))
m.transit("d", False)
check("... D held: the pressed point alone", xy(node_panels()[0]["pts"])[:5] == [(0.0, 0.0), (0.1, -0.04), (0.2, -0.02), (0.3, -0.01), (0.4, 0.0)] and not state.sc_only,
      str(xy(node_panels()[0]["pts"])))
m.click(0.35, -0.005, ctrl=True)
check("... Ctrl+click on the side: a curve point", any(q[2] == K and near(q, (0.35, -0.005), 1e-4) for q in node_panels()[0]["pts"]))
m.key("esc")
check("... Esc: everything of the curve undone", state.sc is None and xy(node_panels()[0]["pts"]) == xy([(0, 0), (0.1, 0), (0.2, 0), (0.3, 0), (0.4, 0), (0.4, 0.4), (0, 0.4)]))
P = fresh()
P = gp.load(pat)[0]
line_, nn = gi.new_shape(P[0], [(0.1, 0.2), (0.2, 0.2), (0.3, 0.2)], 9, False)
gp.store(pat, P, nn, {})
state._load()
state._tool("csmooth")
m.click(0.1, 0.2); m.click(0.3, 0.2)
stage = state.sc["stage"]
m.drag((0.2, 0.2), (0.2, 0.25))
il = node_panels()[0]["internals"][0]
check("... on an open internal line there is one side: straight to editing, its middle point dragged", stage == "edit" and xy(il["pts"]) == [(0.1, 0.2), (0.2, 0.25), (0.3, 0.2)],
      str(xy(il["pts"])))
m.key("enter")

# the Pattern Edits menu
fresh()
m.key("z")
m.menu("smoothcurve")
check("Pattern Edits > Create Smooth Curve: the tool", state.tool == "csmooth")
fresh()
m.key("z")
m.click(0.4, 0.4)
ui.answers[:] = [lambda shown: (0, ("40", "55.23"))]
m.menu("roundcorner")
check("Pattern Edits > Smooth Curve on the selected corner", len(node_panels()[0]["pts"]) == 5 and any(near(q, (0.4, 0.36)) for q in node_panels()[0]["pts"]))
state.sel_pts, state.sel_edges = set(), set()
arc = next(q[3] for q in node_panels()[0]["pts"] if near(q, (0.4, 0.36)))
m.click(*mid_of(node_panels(), arc))
ui.answers[:] = [lambda shown: (0, ("10", "55.23"))]
m.menu("roundcorner")
check("... on a selected rounded segment: made again", any(near(q, (0.4, 0.39)) for q in node_panels()[0]["pts"]), str(xy(node_panels()[0]["pts"])))
fresh()
m.key("a")
m.click(0.2, 0.2)
ui.answers[:] = [lambda shown: (0, ("extend", "10", "2", "on", "extend", "default"))]
m.menu("offsetoutline")
a = node_panels()[0]
check("Pattern Edits > Offset Pattern Outline (Direction, Distance, Number of Offsets, Create Internal Line, Side Segment Type, Corner)",
      ui.asked[-1][0] == "Offset Pattern Outline" and len(ui.asked[-1][1]) == 6 and len(a["pts"]) == 4 and abs(gp.bbox(a["pts"])[2] - 0.42) < 1e-6
      and len(a.get("internals") or []) == 1 and len(node_panels()[1]["pts"]) == 4 and any("20.0 mm in all" in t for t in viewer.said[-2:]), str(ui.asked[-1]))
fresh()
m.key("z")
m.click(0.4, 0.2)
ui.answers[:] = [lambda shown: (0, ("extend", "50", "1", "off", "perpendicular", "default"))]
m.menu("offsetoutline")
a = node_panels()[0]
check("... Edit Pattern with a segment selected: that segment alone, perpendicular side segments",
      xy(a["pts"]) == [(0.0, 0.0), (0.4, 0.0), (0.45, 0.0), (0.45, 0.4), (0.4, 0.4), (0.0, 0.4)], str(xy(a["pts"])))
fresh()
m.key("a")
m.click(0.2, 0.2)
ui.answers[:] = [lambda shown: (0, ("retract", "10", "3", "on", "mirror", "right"))]
m.menu("offsetoutline")
a = node_panels()[0]
check("... Retract: the Distance alone", xy(a["pts"]) == [(0.01, 0.01), (0.39, 0.01), (0.39, 0.39), (0.01, 0.39)] and not a.get("internals"), str(xy(a["pts"])))
fresh()
m.key("a")
m.click(0.2, 0.2)
m.menu("rot90ccw")
check("Rotate > 90 CCW", xy(node_panels()[0]["pts"]) == [(0.4, 0.0), (0.4, 0.4), (0.0, 0.4), (0.0, 0.0)])
m.menu("rot45cw")
m.menu("rot45cw")
check("Rotate > 45 CW twice: back", xy(node_panels()[0]["pts"]) == [(0.0, 0.0), (0.4, 0.0), (0.4, 0.4), (0.0, 0.4)], str(xy(node_panels()[0]["pts"])))
ui.answers[:] = [lambda shown: (0, ("30",))]
m.menu("rotate")
check("Rotate...: the angle typed", abs(ge.direction(node_panels(), 1) - math.radians(30)) < 1e-6 and ui.asked[-1][0] == "Rotate")
p1, p2 = pt(state.panels, 1), pt(state.panels, 2)
m.menu("alignx")
waiting = state.picking is not None
m.click((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
check("Rotate > Align to X Axis: the menu, then a click on the line to align (the selected pattern turns)", waiting and abs(ge.direction(node_panels(), 1)) < 1e-6)
m.menu("aligny")
p1, p2 = pt(state.panels, 1), pt(state.panels, 2)
m.click((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
check("Rotate > Align to Y Axis", abs(abs(ge.direction(node_panels(), 1)) - math.pi / 2) < 1e-6)
P = fresh()
P = gp.load(pat)[0]
sh, nn = gi.new_shape(P[0], [(0.1, 0.1), (0.3, 0.2), (0.15, 0.3)], 9, True)
gp.store(pat, P, nn, {})
state._load()
m.key("a")
m.click(0.2, 0.15)
shape_sel = state.sel_pts == {q[3] for q in sh["pts"]}
m.menu("rot90ccw")
P = node_panels()
check("Rotate with an internal shape selected: the shape turns, the pattern stays", shape_sel and xy(P[0]["pts"]) == SQ
      and sorted(xy(P[0]["internals"][0]["pts"])) == sorted(xy([(0.3, 0.1), (0.2, 0.3), (0.1, 0.15)])), str(xy(P[0]["internals"][0]["pts"])))
m.menu("fliph")
P = node_panels()
check("Flip Horizontally with an internal shape selected", xy(P[0]["pts"]) == SQ and sorted(xy(P[0]["internals"][0]["pts"])) == sorted(xy([(0.1, 0.1), (0.2, 0.3), (0.3, 0.15)]))
      and gp.area(P[0]["internals"][0]["pts"]) > 0, str(xy(P[0]["internals"][0]["pts"])))
m.menu("alignx")
q0, q1 = P[0]["internals"][0]["pts"][0], P[0]["internals"][0]["pts"][1]
m.click((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2)
P = node_panels()
check("Align to X Axis with an internal shape selected: the shape turns", xy(P[0]["pts"]) == SQ and abs(math.sin(ge.direction(P, q0[3]))) < 1e-6)
fresh()
gp.store(pat, [panel(node_panels(), "a"), {"name": "b", "pts": [[0.6, 0.0, C, 5], [0.9, 0.2, C, 6], [0.7, 0.4, C, 7]]}], 8, {})
state._load()
m.key("z")
state.sel_pts, state.sel_edges = set(), set()
m.click(0.75, 0.1)
m.menu("parallel")
m.click(0.2, 0.0)
ref_red = state.picking is not None and state.picking.get("ref") == 1 and len(state.guides["pickref"].geo.points()) >= 2
m.click(0.75, 0.1)
check("Rotate > Parallel To: the menu, a click on the reference (drawn red), a click on the line of what turns",
      ref_red and abs(math.sin(ge.direction(node_panels(), 5))) < 1e-6 and state.picking is None)
fresh()
m.key("z")
m.click(0.8, 0.0)
m.click(0.2, 0.0, shift=True)
m.rclick(0.2, 0.0)
m.menu("matchstart")
check("Match Up > To Start (two segments selected): the other pattern moves, the right-clicked one stays",
      near(pt(node_panels(), 5), (0.0, 0.0)) and near(pt(node_panels(), 1), (0.0, 0.0)) and near(pt(node_panels(), 6), (0.4, 0.0)))
fresh()
m.key("z")
m.click(0.8, 0.0)
m.menu("matchend")
m.click(0.2, 0.0)
check("... one segment selected: a click names the target", near(pt(node_panels(), 6), (0.4, 0.0)))
fresh()
m.key("z")
m.click(0.6, 0.4)
m.click(0.4, 0.4, shift=True)
m.rclick(0.4, 0.4)
m.menu("matchpoint")
check("Match Up > Point to Point (two points selected): onto the right-clicked one", near(pt(node_panels(), 8), (0.4, 0.4)) and near(pt(node_panels(), 6), (0.8, 0.0)))
fresh(panels=square()[0] + [{"name": "b", "pts": [[0.6, 0, C, 5], [0.9, 0, C, 6], [0.9, 0.3, C, 7], [0.6, 0.3, C, 8]]}])
m.key("z")
m.click(0.2, 0.0)
m.click(0.75, 0.0, shift=True)
m.rclick(0.75, 0.0)
ui.answers[:] = [lambda shown: (0, shown)]
m.menu("matchlength")
L1 = gp.edge_length(node_panels()[0], gp.run_of(node_panels()[0], 1))
check("Match Up > Match Measurement: Match to (the right-clicked one), Direction, Measurement (its length shown)",
      ui.asked[-1][0] == "Match Measurement" and ui.asked[-1][2] == ("1", "end", "300.0") and abs(L1 - 0.3) < 1e-6 and near(pt(node_panels(), 1), (0.0, 0.0)), str(ui.asked[-1]))
ui.answers[:] = [lambda shown: (0, ("1", "both", "250"))]
m.menu("matchlength")
check("... Direction both, a Measurement typed: 250 mm about its middle", xy([pt(node_panels(), 1), pt(node_panels(), 2)]) == [(0.025, 0.0), (0.275, 0.0)],
      str(xy([pt(node_panels(), 1), pt(node_panels(), 2)])))

# Flip and Merge carry the seams over
fresh(seams=[(2, 8, 0, "a", "b")])
rows0 = gp.seam_rows(sew)
m.key("a")
m.click(0.2, 0.2)
m.menu("fliph")
rows = gp.seam_rows(sew)
a = node_panels()[0]
check("Flip Horizontally (Pattern Edits): mirrored in place, counter-clockwise", sorted(xy(a["pts"])) == sorted(xy([(0, 0), (0.4, 0), (0.4, 0.4), (0, 0.4)])) and gp.area(a["pts"]) > 0
      and near(pt(node_panels(), 1), (0.4, 0.0)))
check("... its seam follows: the edge renamed (now edge 3, the mirror of 2), Reverse toggled, no errors", rows[0]["a"] == 3 and rows[0]["b"] == 8
      and rows[0]["flip"] == 1 - rows0[0]["flip"] and not sew.errors() and mesh.geometry().attribValue("numseams") == 1, str(rows[0]))
check("... the seam stays on the mirror image of its edge: the side now at x = 0", xy(ge.chord(node_panels(), 3)) == [(0.0, 0.4), (0.0, 0.0)])
m.menu("flipv")
check("Flip Vertically (Pattern Edits)", near(pt(node_panels(), 1), (0.4, 0.4)) and gp.area(node_panels()[0]["pts"]) > 0 and not sew.errors())
fresh(seams=[(2, 8, 0, "a", "b"), (1, 5, 0, "a", "b")])
m.key("z")
m.click(0.4, 0.2)
m.click(0.6, 0.2, shift=True)
m.menu("mergepatterns")
P = node_panels()
check("Merge (two segments selected): one pattern, the joint a baseline, B moved onto A", len(P) == 1 and abs(gp.area(P[0]["pts"]) - 0.32) < 1e-6
      and any(s.get("baseline") for s in P[0].get("internals") or ()), str(xy(P[0]["pts"])))
rows = gp.seam_rows(sew)
check("... the seam on the joint gone, the other kept with B's panel renamed", [(r["a"], r["b"], r["panela"], r["panelb"]) for r in rows] == [(1, 5, "a", "a")]
      and not sew.errors(), str(rows))
fresh()
gp.store(pat, [{"name": "l", "pts": [[0, 0, C, 1], [0.2, 0, C, 2], [0.2, 0.4, C, 3], [0, 0.4, C, 4]]}], 5, {})
Pl, nl = gp.load(pat)
_, nl = gp.clone(Pl, ["l"], gp.SYM_SEW, (0.3, 0.2), nl)
gp.store(pat, Pl, nl, {})
state._load()
m.key("z")
m.click(0.2, 0.2)
m.menu("mergesym")
check("Merge Symmetric Patterns (one segment selected)", len(node_panels()) == 1 and abs(gp.area(node_panels()[0]["pts"]) - 0.16) < 1e-6 and not node_panels()[0].get("link"))

# Unfold, Unfold Symmetric Editing with Sewing, Remove Linked Editing
fresh()
m.key("z")
m.click(0.0, 0.2)
m.menu("unfold")
a = node_panels()[0]
check("Unfold (Pattern Edits)", abs(gp.area(a["pts"]) - 0.32) < 1e-6 and near(gp.bbox(a["pts"]), (-0.4, 0.0, 0.4, 0.4)) and "unfold" not in a)
P = fresh()
P = gp.load(pat)[0]
sh, nn = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.1), (0.2, 0.3), (0.1, 0.3)], 9, True)
gp.store(pat, P, nn, {})
state._load()
m.key("z")
m.click(0.2, 0.2)
m.menu("unfold")
s_ = node_panels()[0]["internals"][0]
check("Unfold on a straight segment of a closed internal shape (Pattern Edits)", abs(gp.area(s_["pts"]) - 0.04) < 1e-6 and near(gp.bbox(s_["pts"]), (0.1, 0.1, 0.3, 0.3))
      and xy(node_panels()[0]["pts"]) == SQ, str(xy(s_["pts"])))
fresh(panels=[{"name": "fh", "pts": [[0, 0, C, 1], [0.2, 0, C, 2], [0.2, 0.4, C, 3], [0, 0.4, C, 4]]},
              {"name": "bh", "pts": [[0.6, 0, C, 5], [0.8, 0, C, 6], [0.8, 0.4, C, 7], [0.6, 0.4, C, 8]]}])
m.key("z")
m.click(0.0, 0.2)
m.menu("unfoldsym")
m.click(0.8, 0.2)
m.menu("unfoldsym")
P = node_panels()
check("Unfold Symmetric Editing on both halves", all(p.get("unfold") and p["unfold"]["sew"] for p in P) and near(gp.bbox(P[0]["pts"]), (-0.2, 0.0, 0.2, 0.4))
      and near(gp.bbox(P[1]["pts"]), (0.6, 0.0, 1.0, 0.4)), str([gp.bbox(p["pts"]) for p in P]))
gp.add_seams(sew, [(2, 8, 1, "fh", "bh")])
added = gp.mirror_seams(sew, P)
rows = gp.seam_rows(sew)
ma, mb = gp.mirror_edge(P, 2)[0], gp.mirror_edge(P, 8)[0]
check("... with Sewing: a seam on one half gets its mirror image on the other halves", added == 1 and (rows[1]["a"], rows[1]["b"]) == (ma, mb)
      and xy(ge.chord(P, ma))[0][0] == -0.2 and xy(ge.chord(P, mb))[0][0] == 1.0 and not sew.errors(), str(rows))
state._load()
state.sel_pts, state.sel_edges = set(), set()
m.drag((0.2, 0.4), (0.25, 0.45))
P = node_panels()
mirror3 = pt(P, P[0]["unfold"]["pairs"][3])
check("... an edit of one half (Edit Pattern drag) is mirrored on the other", near(pt(P, 3), (0.25, 0.45)) and near(mirror3, (-0.25, 0.45)), str(xy([mirror3])))
m.key("a")
m.click(0.0, 0.2)
m.menu("unlink")
m.key("z")
state.sel_pts, state.sel_edges, state.sel_panels = set(), set(), set()
m.drag((0.25, 0.45), (0.3, 0.45))
P = node_panels()
check("Remove Linked Editing releases the halves", "unfold" not in P[0] and near(pt(P, 3), (0.3, 0.45)) and near(pt(P, mirror3[3]), (-0.25, 0.45)))
geo.destroy()


# ==== 3. the sewing tool
print("== sewing tool")
geo = hou.node("/obj").createNode("geo", "ops_sewing")
pat = geo.createNode("garment_pattern")
sew = geo.createNode("garment_sew"); sew.setInput(0, pat)
mesh = geo.createNode("garment_mesh"); mesh.setInput(0, sew)
P, n = square(name="x")
P, n = square(name="y", x=0.6, P=P, n=n)
P, n = square(w=0.2, h=0.2, name="z", x=1.2, P=P, n=n)
gp.store(pat, P, n, {})
sv = Viewer()
ss = garment_sew_pick.State(garment_sew_pick.NAME, sv)
ss.node, ss.tool = sew, "sew"
ss._refresh()
s = Driver(ss)
src = sew.inputs()[0].geometry()
prim_of = {(p.attribValue("panel"), p.attribValue("edgeid")): p.number() for p in src.prims()}

# 1:N Free Sewing: side 1 two stretches of x's right edge (Shift), side 2 one stretch of y's left edge
s.key("m")
check("M: Free Sewing", ss.tool == "free")
s.click(0.4, 0.05)
s.ev(R.Located, 0.4, 0.15)
s.click(0.4, 0.15, shift=True)
s.click(0.4, 0.25)
s.key("del")
check("Delete takes the last pick back (the start of the next stretch)", ss.chain is not None and ss.chain["start"] is None and len(ss.chain["sides"][0]) == 1)
s.click(0.4, 0.25)
s.click(0.4, 0.35)
check("1:N Free Sewing: Shift keeps side 1 open, a pick without Shift ends it", ss.chain["side"] == 1 and len(ss.chain["sides"][0]) == 2
      and abs(ss._side_len(0) - 0.2) < 1e-9, str(ss.chain))
s.click(0.6, 0.05)
s.ev(R.Located, 0.6, 0.2)
g = ss._guide_end()
check("Free Sewing: the blue guide marks where side 2 is as long as side 1 (from its start toward the pointer)",
      g is not None and g[0] == prim_of[("y", 8)] and abs(gp.at_fraction(src.prim(g[0]), g[1])[1] - 0.25) < 1e-6 and len(ss.guides["guide"].geo.prims()) >= 1,
      str(g))
ui.answers[:] = [lambda shown: (0, ("300",))]
s.menu("freelength")
rows = gp.seam_rows(sew)
check("Free Sewing Length...: side 2 ends 300 mm along, 1:N sews it in proportion (two seams)", ui.asked[-1][0] == "Free Sewing Length" and ui.asked[-1][2] == ("200.0",)
      and len(rows) == 2 and ss.chain is None, str(ui.asked[-1]))
ok = [(r["a"], r["b"], r["flip"]) for r in rows] == [(2, 8, 1), (2, 8, 1)] and near(rows[0]["ra"], (0.125, 0.375)) and near(rows[1]["ra"], (0.625, 0.875)) \
    and near(rows[0]["rb"], (0.5, 0.875)) and near(rows[1]["rb"], (0.125, 0.5))
check("... the stretches exact: x 50-150 and 250-350 mm sewn to y 50-200 and 200-350 mm, the same way up", ok, str([(r["ra"], r["rb"], r["flip"]) for r in rows]))
check("... Garment Sew makes both on the one pair of edges", not sew.errors() and sew.geometry().attribValue("numseams") == 2 and len(ss.seams) == 2 and all(ss.seams))
s.click(0.4, 0.1)
check("a start on a sewn stretch is refused", ss.chain is None or ss.chain["start"] is None)
s.click(0.4, 0.2)
s.click(0.4, 0.24)
s.key("esc")
check("Esc cancels everything picked", ss.chain is None and len(gp.seam_rows(sew)) == 2)

# 1:N Segment Sewing: z's bottom edge to the two stretches of x's left edge... (Shift on the second side)
s.key("n")
s.click(1.25, 0.0)
s.click(0.0, 0.1, shift=True)
s.click(1.4, 0.05, shift=True)
s.key("del")
check("1:N Segment Sewing: Shift adds edges to the second side, Delete takes the last back", ss.chain["side"] == 1 and len(ss.chain["sides"][1]) == 1)
s.click(0.2, 0.4, shift=True)
s.key("enter")
rows = gp.seam_rows(sew)
z1, x4, x3 = 9, 4, 3
new = rows[2:]
check("... Enter sews: z's bottom (200 mm) cut into two equal parts for x's left and top (800 mm)", len(new) == 2 and [(r["a"], r["b"]) for r in new] == [(z1, x4), (z1, x3)]
      and near(new[0]["ra"], (0.0, 0.5)) and near(new[1]["ra"], (0.5, 1.0)) and not sew.errors(), str([(r["a"], r["b"], r["ra"], r["rb"]) for r in new]))

# Edit Sewing Line Length
ss._refresh()
s.key("b")
s.click(0.4, 0.1)
check("Edit Sewing: a click on a sewn stretch selects its seam", ss._chosen() == {0}, str(ss._chosen()))
s.drag((0.4, 0.15), (0.4, 0.22))
r0 = gp.seam_rows(sew)[0]
check("Edit Sewing Line Length: a drag of the seam's end along its edge", near(r0["ra"], (0.125, 0.55)), str(r0["ra"]))
s.drag((0.4, 0.22), (0.4, 0.3))
check("... it stops short of the next stretch sewn on the edge", near(gp.seam_rows(sew)[0]["ra"], (0.125, 0.625)), str(gp.seam_rows(sew)[0]["ra"]))
ui.answers[:] = [lambda shown: (0, (shown[0], "100"))]
s.menu("seamlength")
check("Sewing Line Length...: Total Length", ui.asked[-1][0] == "Sewing Line Length" and ui.asked[-1][1] == ("Distance Moved (mm)", "Total Length (mm)")
      and near(gp.seam_rows(sew)[0]["ra"], (0.125, 0.375)) and abs(ss.seams[0]["len"][0] - 0.1) < 1e-6, str(gp.seam_rows(sew)[0]["ra"]))
ui.answers[:] = [lambda shown: (0, ("-20", shown[1]))]
s.menu("seamlength")
check("... Distance Moved (shorter by 20 mm)", near(gp.seam_rows(sew)[0]["ra"], (0.125, 0.325)) and not sew.errors(), str(gp.seam_rows(sew)[0]["ra"]))

# the Seamline Property
ui.answers[:] = [lambda shown: (0, ("", "side seam", "off", "90", "60", "stretch", "250", "0.9", "front"))]
s.menu("properties")
ok = sew.evalParm("sname1") == "side seam" and sew.evalParm("foldangle1") == 90 and sew.evalParm("foldstrength1") == 60 and sew.evalParm("tensiontype1") == 1 \
    and sew.evalParm("tension1") == 250 and abs(sew.evalParm("ratio1") - 0.9) < 1e-6 and sew.evalParm("sublayer1") == 2 and sew.evalParm("foldangle2") == 180
check("Sewing Properties: Name, Fold Angle / Strength, Tension (stretch), Ratio, Sublayer set on the selected seam", ok and ui.asked[-1][0] == "Sewing Properties",
      str(ui.asked[-1][1]))
props = np.array(sew.geometry().attribValue("seamprops")).reshape(-1, 10)
check("... Garment Sew writes them for the solver (seamprops, seamnames)", near(props[0][1:8], (0, 90, 60, 1, 250, 0.9, 2), 1e-5)
      and sew.geometry().attribValue("seamnames")[0] == "side seam", str(props[0].tolist()))
ui.answers[:] = [lambda shown: (0, ("", shown[1], "on") + shown[3:])]
s.menu("properties")
check("... Turned (the other fields as they were)", sew.evalParm("turned1") == 1 and sew.evalParm("foldangle1") == 90 and sew.evalParm("sname1") == "side seam")
ui.answers[:] = [lambda shown: (0, shown[:3] + ("45", "10") + shown[5:])]
s.menu("properties")
check("... Fold is locked while Turned (Fold Angle / Strength not taken)", sew.evalParm("foldangle1") == 90 and sew.evalParm("foldstrength1") == 60
      and any("locked while Turned" in t for t in sv.said[-2:]), sv.said[-1])
r_before = gp.seam_rows(sew)[0]
ui.answers[:] = [lambda shown: (0, shown[:-1] + ("on",))]
s.menu("properties")
r_after = gp.seam_rows(sew)[0]
check("... Sublayer Reverse Direction: the sewing line and the sewed line change places", ui.asked[-1][1][-1].startswith("Sublayer Reverse Direction")
      and (r_after["a"], r_after["b"], r_after["panela"], r_after["panelb"]) == (r_before["b"], r_before["a"], r_before["panelb"], r_before["panela"])
      and near(r_after["ra"], r_before["rb"]) and near(r_after["rb"], r_before["ra"]) and r_after["flip"] == r_before["flip"] and not sew.errors(), str(r_after))
ui.answers[:] = [lambda shown: (0, shown[:-1] + ("on",))]
s.menu("properties")
check("... and back", (gp.seam_rows(sew)[0]["a"], gp.seam_rows(sew)[0]["b"]) == (r_before["a"], r_before["b"]))
style_file = os.path.join(hou.text.expandString("$HOUDINI_TEMP_DIR"), "ops_sewing_style.json")
saved = ss.save_style(style_file)
ss.selected, ss.multi = 1, {1}
opened = ss.open_style(style_file)
check("Save / Open Sewing Style: seam 1's Seamline Property onto seam 2 (the name stays)", saved == opened and sew.evalParm("foldangle2") == 90 and sew.evalParm("turned2") == 1
      and sew.evalParm("tension2") == 250 and sew.evalParm("sublayer2") == 2 and sew.evalParm("sname2") != "side seam", str(opened))
ui.answers[:] = [lambda shown: (0, shown[:2] + ("off", "180", "50", "ease", "0", "1", "none"))]
s.menu("properties")
check("... (seam 2 plain again)", sew.evalParm("turned2") == 0 and sew.evalParm("foldangle2") == 180 and sew.evalParm("sublayer2") == 0)
ss.selected, ss.multi = 0, {0}

# Polygon Lasso, Invert Selection, Hide / Show
s.click(0.3, -0.05)
s.click(0.3, -0.05)
started = ss.lasso is not None and len(ss.lasso) == 1 and near(ss.lasso[0], (0.3, -0.05))
for c_ in [(0.45, -0.05), (0.45, 0.45), (0.3, 0.45), (0.3, -0.05)]:          # the first corner again closes it
    s.click(*c_)
check("Polygon Lasso: a double click on empty space (Edit Sewing) starts it, the seams with a half inside", started and ss._chosen() == {0, 1}, str(ss._chosen()))
s.menu("invert")
check("Invert Selection: the other seams", ss._chosen() == {2, 3}, str(ss._chosen()))
s.click(0.4, 0.1)
before = len(ss.guides["seam0"].geo.prims())
s.menu("hidesel")
check("Hide Sewing: the selected seam is hidden (it still sews), not drawn, not picked", sew.evalParm("hidden1") == 1 and ss.seams[0]["hidden"]
      and len(ss.guides["seam0"].geo.prims()) == before - 2 and not ss._sewn_at((0.4, 0.1)) and gp.seam_rows(sew)[0]["hidden"]
      and np.array(sew.geometry().attribValue("seamprops")).reshape(-1, 10)[0][8] == 1, "%d -> %d" % (before, len(ss.guides["seam0"].geo.prims())))
s.menu("lasso")
s.lasso([(0.35, -0.05), (0.45, -0.05), (0.45, 0.45), (0.35, 0.45)])
check("... a lasso leaves it out", ss._chosen() == {1})
s.menu("showall")
check("Show All Sewing", sew.evalParm("hidden1") == 0 and not ss.seams[0]["hidden"] and ss._sewn_at((0.4, 0.1)))

# Merge from a sewing line
ss.selected, ss.multi = 0, {0}
s.menu("merge")
P = gp.load(pat)[0]
check("Merge (right mouse button on a sewing line): its two panels are one, the seams on the joint gone, the others kept",
      [p["name"] for p in P] == ["x", "z"] and abs(gp.area(P[0]["pts"]) - 0.32) < 1e-6 and len(gp.seam_rows(sew)) == 2 and not sew.errors()
      and all(r["panelb"] == "x" for r in gp.seam_rows(sew)), str([(r["a"], r["b"], r["panela"], r["panelb"]) for r in gp.seam_rows(sew)]))

# Free Sewing: the blue guide point catches the pointer; the length difference next to it (blue, red past an inch)
ss._refresh()
s.key("m")
s.click(1.25, 0.2); s.click(1.35, 0.2)
s.click(0.05, 0.0)
s.ev(R.Located, 0.12, 0.0)
far = ss.text
s.ev(R.Located, 0.14, 0.0)
close = ss.text
s.ev(R.Located, 0.153, 0.0)
caught = ss.at == ss._guide_end()
s.click(0.153, 0.0)
row = gp.seam_rows(sew)[-1]
check("Free Sewing: the difference shown red past 25.4 mm, blue within", far[0].startswith("30.0") and far[1] == (1.0, 0.25, 0.2) and close[0].startswith("10.0")
      and close[1] == (0.35, 0.65, 1.0), "%s %s" % (far[:2], close[:2]))
check("... 3 mm from the blue guide point the pointer is on it: side 2 exactly as long as side 1 (100 mm)", caught and len(gp.seam_rows(sew)) == 3
      and abs((row["rb"][1] - row["rb"][0]) * 0.4 - 0.1) < 1e-6 and abs((row["ra"][1] - row["ra"][0]) * 0.2 - 0.1) < 1e-6, str(row))
# 1:N Segment Sewing: letting Shift go completes it, the one segment cut into equal parts
s.key("n")
s.click(1.4, 0.1)
s.click(0.6, 0.0, shift=True)
s.click(1.2, 0.1, shift=True)
waiting = ss.chain is not None and len(ss.chain["sides"][1]) == 2
s.transit("shift", False)
new = gp.seam_rows(sew)[3:]
check("1:N Segment Sewing: Shift let go sews; z's right side (200 mm) halved for y's bottom (400 mm) and z's left (200 mm), not 2:1 by length",
      waiting and ss.chain is None and len(new) == 2 and sorted(tuple(round(v, 6) for v in r_["ra"]) for r_ in new) == [(0.0, 0.5), (0.5, 1.0)] and not sew.errors(),
      str([(r["a"], r["b"], r["ra"], r["rb"]) for r in new]))
geo.destroy()


# ==== 4. the 3D tool on the starter
print("== 3D tool")


def starter():
    r = gt.make_chain(workspace=False)
    return r, hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["pattern"]).node("garment_sew"), hou.node(r["shape"])


def at_pattern(sim, panel_name, q):
    """3D position on the garment (as Garment Sim shows it) of the mesh point of `panel_name` nearest pattern place q."""
    g = sim.geometry()
    Pp = np.array(g.pointFloatAttribValues("P")).reshape(-1, 3)
    Q = np.array(g.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2]
    keep = np.array(g.pointStringAttribValues("patch")) == panel_name
    i = np.flatnonzero(keep)[np.linalg.norm(Q[keep] - q, axis=1).argmin()]
    return Pp[i], float(np.linalg.norm(Q[i] - q))


r, spat, ssew, ssim = starter()
lines0 = len(gs.sewing_lines(ssim))
ssew.parm("seams").removeMultiParmInstance(2)              # the seam 3 <-> 9 (the right shoulders) goes; 3D Segment Sewing makes it again
lines1 = len(gs.sewing_lines(ssim))
cam = Viewer()
st = garment_shape_drag.State(garment_shape_drag.NAME, cam)
st.onEnter({"node": ssim})
st.set_mode3d("sew")
pf, df = at_pattern(ssim, "front", (0.42, 0.592))
pb, db = at_pattern(ssim, "back", (1.12, 0.592))
first = st.click_sew3d(hou.Vector3(*(pf + (0, 0, 1))), hou.Vector3(0, 0, -1))
picked = st._picked3d()
made = st.click_sew3d(hou.Vector3(*(pb - (0, 0, 1))), hou.Vector3(0, 0, 1))
rows = gp.seam_rows(ssew)
check("3D Segment Sewing: a click near an edge on the cloth, then near the other edge: the seam made", first is True and len(picked) == 1 and len(picked[0]) == 17
      and made == len(rows) and (rows[-1]["a"], rows[-1]["b"], rows[-1]["flip"]) == (3, 9, 0) and not ssew.errors(), str(rows[-1]))
check("... the 3D sewing lines have it again", len(gs.sewing_lines(ssim)) == lines0 and lines1 < lines0, "%d -> %d -> %d" % (lines0, lines1, len(gs.sewing_lines(ssim))))
sv2 = Viewer()
s2 = garment_sew_pick.State(garment_sew_pick.NAME, sv2)
s2.node, s2.tool = ssew, "sew"
s2._refresh()
check("... and the 2D sewing tool shows it", len(s2.seams) == 4 and s2.seams[-1] is not None and s2.seams[-1]["panels"] == ("front", "back"))
again = st.click_sew3d(hou.Vector3(*(pf + (0, 0, 1))), hou.Vector3(0, 0, -1))
check("... a sewn edge is refused", again is None)
s2.selected, s2.multi = 3, {3}
s2.hide()
check("Hide Sewing: the 3D sewing lines leave the hidden seam out", len(gs.sewing_lines(ssim)) == lines1)
s2.show_all()

P, n = gp.load(spat)
line, n = gi.new_shape(P[0], [(0.1, 0.3), (0.4, 0.3)], n, False)
rect, n = gi.new_shape(P[0], gi.rect_points((0.15, 0.1, 0.25, 0.18)), n, True)
gp.store(spat, P, n)
st.set_mode3d("line")
q3, d3 = at_pattern(ssim, "front", (0.25, 0.3))
sid = st.click_line3d(hou.Vector3(*(q3 + (0, 0, 1))), hou.Vector3(0, 0, -1))
check("3D Edit Line: a click on the cloth near an internal line picks it", sid == line["sid"] and st.lines3d == [line["sid"]] and len(st._picked3d()) == 1, str(sid))
before = len(gp.load(spat)[0][0]["internals"])
st.edit_line3d("line3dtracelines")
check("... Trace as Internal Lines/Shapes: a copy made in the pattern", len(gp.load(spat)[0][0]["internals"]) == before + 1 and st.lines3d == [])
q4, _ = at_pattern(ssim, "front", (0.2, 0.1))
sid = st.click_line3d(hou.Vector3(*(q4 + (0, 0, 1))), hou.Vector3(0, 0, -1))
tris0 = len(ssim.node("cloth_triangles").geometry().prims()) if ssim.node("cloth_triangles") else None
st.edit_line3d("line3dtohole")
hole = next(s_ for s_ in gp.load(spat)[0][0]["internals"] if s_["sid"] == rect["sid"])
tris1 = len(ssim.node("cloth_triangles").geometry().prims()) if ssim.node("cloth_triangles") else None
check("... Convert to Hole: the shape is a hole, cut out of the cloth", sid == rect["sid"] and hole.get("hole") and tris0 is not None and tris1 < tris0, "%s -> %s" % (tris0, tris1))
st.lines3d = [rect["sid"]]
st.edit_line3d("line3dtoshape")
check("... Convert to Internal Shape: back", not next(s_ for s_ in gp.load(spat)[0][0]["internals"] if s_["sid"] == rect["sid"]).get("hole"))
st.set_mode3d(None)

# M:N 3D Segment Sewing: the sewable edges bold; the front's right side to the back's, split at 250 mm (Shift)
ssew.parm("seams").removeMultiParmInstance(0)              # the side seam 2 <-> 8
P, n = gp.load(spat)
gp.insert_at(panel(P, "back"), 8, (1.2, 0.25), C, n)
gp.store(spat, P, n + 1)
st.set_mode3d("sew")
src3 = ssew.inputs()[0].geometry()
taken = gp.sewn_stretches(ssew)
free_n = sum(1 for p_ in src3.prims() if not taken.get(p_.number()) and not (src3.findPrimAttrib("baseline") and p_.attribValue("baseline")))
check("3D Segment Sewing: every sewable edge drawn bold on the garment", len(st.draw["free3d"].geo.prims()) == free_n and free_n > 4,
      "%d of %d" % (len(st.draw["free3d"].geo.prims()), free_n))
pf, _ = at_pattern(ssim, "front", (0.5, 0.2))              # nearer its lower end: the notch ends match
pb1, _ = at_pattern(ssim, "back", (1.2, 0.1))
pb2, _ = at_pattern(ssim, "back", (1.2, 0.4))
m3 = Driver(st)
st.acted = 0.0
st.click_sew3d(hou.Vector3(*(pf + (0, 0, 1))), hou.Vector3(0, 0, -1))
st.click_sew3d(hou.Vector3(*(pb1 - (0, 0, 1))), hou.Vector3(0, 0, 1), shift=True)
st.click_sew3d(hou.Vector3(*(pb2 - (0, 0, 1))), hou.Vector3(0, 0, 1), shift=True)
waiting = st.m3d is not None and len(st.m3d["sides"][1]) == 2 and len(st._picked3d()) == 3
m3.transit("shift", False)
rows = gp.seam_rows(ssew)[-2:]
check("M:N 3D Segment Sewing: Shift adds edges, letting it go sews; the one edge halved for the two (equal parts)",
      waiting and st.m3d is None and [(r_["a"], r_["b"]) for r_ in rows] == [(2, 8), (2, n)] and near(rows[0]["ra"], (0.0, 0.5), 1e-5)
      and near(rows[1]["ra"], (0.5, 1.0), 1e-5) and not ssew.errors(), str([(r_["a"], r_["b"], r_["ra"]) for r_ in rows]))
check("... the sewn edges are no longer drawn as sewable", len(st.draw["free3d"].geo.prims()) == free_n - 3, str(len(st.draw["free3d"].geo.prims())))
st.set_mode3d(None)


# ==== 5. the cloth solver on the GPU
import drape_util as du

print("== drapes")


def side_points(info, x, ylo, yhi):
    uv = info["uv"][:, :2]
    return np.flatnonzero((np.abs(uv[:, 0] - x) < 1e-6) & (uv[:, 1] >= ylo - 1e-9) & (uv[:, 1] <= yhi + 1e-9))


# Free Sewing over the top 70 % of the right side (front edge 2 <-> back edge 8) through the sewing tool
r, fpat, fsew, fsim = starter()
fsew.parm("seams").removeMultiParmInstance(0)              # the whole-side seam 2 <-> 8 goes
fv = Viewer()
fs = garment_sew_pick.State(garment_sew_pick.NAME, fv)
fs.node, fs.tool = fsew, "free"
fs._refresh()
f = Driver(fs)
f.click(0.5, 0.18)
f.ev(R.Located, 0.5, 0.4)
ui.answers[:] = [lambda shown: (0, ("420",))]
f.menu("freelength")
f.click(1.2, 0.18)
f.ev(R.Located, 1.2, 0.4)
ui.answers[:] = [lambda shown: (0, shown)]                # side 2's length: side 1's (shown)
f.menu("freelength")
row = gp.seam_rows(fsew)[-1]
check("Free Sewing on the starter: the right side from 180 mm up to the armhole, exactly", (row["a"], row["b"], row["flip"]) == (2, 8, 0)
      and near(row["ra"], (0.3, 1.0)) and near(row["rb"], (0.3, 1.0)) and not fsew.errors(), str(row))
info, Pf, hdr, ended = du.solve_until_rest(fsim)
check("Free Sewing drape: solver came to rest", "(at rest)" in ended, ended)
la, lb = info["seam_lines"][sorted(info["seam_lines"])[-1]]
gaps = np.linalg.norm(Pf[la] - Pf[lb], axis=1)
ys = info["uv"][la][:, 1]
check("... the pairs only over the sewn stretch (y 180-600 mm)", ys.min() >= 0.18 - 1e-6 and ys.max() <= 0.6 + 1e-6 and len(la) > 5, "y %.3f-%.3f, %d pairs" % (ys.min(), ys.max(), len(la)))
check("... the sewn part closed within 2 mm", gaps.max() <= GAP, "widest %.2f mm" % (gaps.max() * 1000))
fa, fb = side_points(info, 0.5, 0.0, 0.1), side_points(info, 1.2, 0.0, 0.1)
open_ = min(float(np.linalg.norm(Pf[i] - Pf[fb], axis=1).min()) for i in fa)
check("... the bottom 100 mm of the side stays open", open_ > 0.01, "the nearest front / back side points %.1f mm apart" % (open_ * 1000))

# 1:N Segment Sewing: the back's right side split at 250 mm, the front's right side sewn to both pieces
r, npat, nsew, nsim = starter()
nsew.parm("seams").removeMultiParmInstance(0)
P, n = gp.load(npat)
gp.insert_at(panel(P, "back"), 8, (1.2, 0.25), C, n)
gp.store(npat, P, n + 1)
nv = Viewer()
ns = garment_sew_pick.State(garment_sew_pick.NAME, nv)
ns.node, ns.tool = nsew, "sew"
ns._refresh()
d = Driver(ns)
d.click(0.5, 0.2)
d.click(1.2, 0.1, shift=True)
d.click(1.2, 0.4, shift=True)
d.transit("shift", False)
rows = gp.seam_rows(nsew)[-2:]
check("1:N Segment Sewing on the starter (Shift let go): two seams, the front side halved for the two back pieces (250 / 350 mm)",
      [(r_["a"], r_["b"]) for r_ in rows] == [(2, 8), (2, n)] and near(rows[0]["ra"], (0.0, 0.5), 1e-5) and near(rows[1]["ra"], (0.5, 1.0), 1e-5) and not nsew.errors(), str([(r_["a"], r_["b"], r_["ra"], r_["rb"]) for r_ in rows]))
info, Pn, hdr, ended = du.solve_until_rest(nsim)
check("1:N drape: solver came to rest", "(at rest)" in ended, ended)
mm = du.measure(info, Pn, nsim.node("body_triangles").geometry())
check("1:N drape: every seam closed within 2 mm", mm["gap"] <= GAP, "widest %.2f mm of %d pairs" % (mm["gap"] * 1000, len(info["pairs"])))

# Fold Angle, Turned, Tension, Sublayer: two panels sewn along one side, no gravity, no body in reach
fgeo = hou.node("/obj").createNode("geo", "fold")
fpat = fgeo.createNode("garment_pattern"); fsew = fgeo.createNode("garment_sew"); fsew.setInput(0, fpat)
fmesh = fgeo.createNode("garment_mesh"); fmesh.setInput(0, fsew)
body = fgeo.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
fsim = fgeo.createNode("garment_sim"); fsim.setInput(0, fmesh); fsim.setInput(1, body)
for k_, v in (("gravity", 0.0), ("ground", 0), ("avatarcollide", 0), ("airdamping", 0.0)):
    fsim.parm(k_).set(v)
P, n = square(0.3, 0.3)
P, n = square(0.3, 0.3, "b", 0.3, P, n)
gp.store(fpat, P, n)
gp.add_seams(fsew, [(2, 8, 1, "a", "b")])
fsew.parm("edgelen").set(0.03)


def fold_angle(info, Pd, dist=0.06):
    """The angle (degrees) between the two panels across the seam, 180 flat, measured `dist` from it at mid height."""
    uv = info["uv"][:, :2]
    tris = info["tris"]
    pa = uv[:, 0] < 0.3 - 1e-6
    T = tris[pa[tris].all(1)]
    t2 = uv[T]
    neg = ((t2[:, 1, 0] - t2[:, 0, 0]) * (t2[:, 2, 1] - t2[:, 0, 1]) - (t2[:, 2, 0] - t2[:, 0, 0]) * (t2[:, 1, 1] - t2[:, 0, 1])) < 0
    T[neg] = T[neg][:, [0, 2, 1]]
    s_ = np.argmin(np.linalg.norm(uv - [0.3, 0.15], axis=1))
    ia = np.argmin(np.linalg.norm(uv - [0.3 - dist, 0.15], axis=1))
    ib = np.argmin(np.linalg.norm(uv - [0.3 + dist, 0.15], axis=1))
    nb = T[(np.linalg.norm(uv[T].mean(1) - [0.3 - dist / 2, 0.15], axis=1)).argsort()[:4]]
    nrm = np.cross(Pd[nb[:, 1]] - Pd[nb[:, 0]], Pd[nb[:, 2]] - Pd[nb[:, 0]]).sum(0)
    nrm /= np.linalg.norm(nrm)
    t = Pd[np.argmin(np.linalg.norm(uv - [0.3, 0.2], axis=1))] - Pd[np.argmin(np.linalg.norm(uv - [0.3, 0.1], axis=1))]
    t -= nrm * t.dot(nrm); t /= np.linalg.norm(t)
    xa = Pd[ia] - Pd[s_]; xa -= t * xa.dot(t); xa -= nrm * xa.dot(nrm); xa /= np.linalg.norm(xa)
    wb = Pd[ib] - Pd[s_]; wb -= t * wb.dot(t)
    return 180.0 - float(np.degrees(np.arctan2(wb.dot(nrm), -wb.dot(xa)))), nrm


def fold_run(label, **parms):
    base = {"foldangle1": 180.0, "foldstrength1": 0.0, "turned1": 0, "tension1": 0.0, "ratio1": 1.0, "tensiontype1": 0, "sublayer1": 0}
    base.update(parms)
    for k_, v in base.items():
        fsew.parm(k_).set(v)
    fsim.parm("airdamping").set(1.0 if base["tension1"] > 0 else 0.0)
    info = gs._gather(fsim.node("start_from_last").geometry(), fsim.node("body_triangles").geometry(), fsim)
    t0 = time.time()
    out = du.run(info, idle=60, frames=600)
    ang, nrm = fold_angle(info, out["P"])
    la, lb = info["seam_lines"][0]
    L = sum(np.linalg.norm(out["P"][la[k + 1]] - out["P"][la[k]]) for k in range(len(la) - 1))
    off = float(np.mean([(out["P"][b] - out["P"][a]).dot(nrm) for a, b in info["pairs"]]))
    print("   %s: angle %.1f, seam line %.4f m, b off a's front %.2f mm (%.1f s)" % (label, ang, L, off * 1000, time.time() - t0))
    return ang, L, off, info


angles = {}
for target in (0, 90, 180):
    angles[target] = fold_run("fold %d" % target, foldangle1=float(target), foldstrength1=100.0)[0]
check("Fold Angle 0 / 90 / 180 (strength 100): the panels fold toward the target, clearly apart",
      abs(angles[0] - 0) < 20 and abs(angles[90] - 90) < 20 and abs(angles[180] - 180) < 20 and angles[180] - angles[90] > 45 and angles[90] - angles[0] > 45,
      ", ".join("%d -> %.1f" % kv for kv in sorted(angles.items())))
turned = fold_run("turned", turned1=1)[0]
check("Turned: the seam folds all the way back (toward 360)", turned > 300, "%.1f" % turned)
_, L0, _, _ = fold_run("no tension", tension1=0.0)
_, L1, _, _ = fold_run("tension", tension1=300.0, ratio1=0.8, tensiontype1=1)
check("Tension 300 N/m at ratio 0.8 (stretch): the seam line shrinks", L1 < L0 - 0.02, "%.4f -> %.4f m" % (L0, L1))
_, _, off_f, info_f = fold_run("sublayer front", sublayer1=2)
_, _, off_b, _ = fold_run("sublayer back", sublayer1=1)
want = float(np.mean(info_f["thickness"])) * 2
check("Sublayer front / back: side b sewn in front of / behind side a by two collision thicknesses", off_f > 0.5 * want and off_b < -0.5 * want,
      "%.2f / %.2f mm (two thicknesses %.2f mm)" % (off_f * 1000, off_b * 1000, want * 1000))

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
