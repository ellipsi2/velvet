"""Headless checks of ladder stage 2 wave 2A: internal lines and shapes, holes, darts, Cut / Cut & Sew along an internal
line, Lock and 2D Measurements (garment_internal.py, the pattern tool houdini/viewer_states/garment_pattern_edit.py).

1. The edits themselves (garment_internal): internal rectangle, ellipse and diamond dart; Cut of a panel by an open
   line (ids kept, the seam rows of Cut & Sew, a gap) and by a closed shape (a hole and its seams); Add Point to
   Intersection, Add Perpendicular Internal Line, Offset as Internal Line (and along Curved), Divide, Extend/Trim,
   Replace as Pattern Outline, Merge Points, Trace, Clone as Pattern / Internal Shape, Segment Darts (cap, Keep Line
   Length, Edit Dart, tip drag on the arc), 2D Measurement distances, Garment Arrange rows of cut pieces.
2. The data model and Garment Mesh: internal lines round trip through the node, a hole is cut out of the mesh, an
   internal line's points are mesh edges, a baseline is not meshed, Lock is stored.
3. The pattern tool, driven with made-up mouse, key and menu events and stand-in drawables (as tests/test_pattern.py):
   G Internal Polygon/Line (Ctrl, Shift, double-click, Enter, closing, Length, Position, Mirror Creation), Internal
   Rectangle / Ellipse / Dart (drag, Shift, Ctrl, the windows with Position), the menu's internal line edits, Segment
   Darts, Lock blocking selection, move and delete, Show 2D Measurements.
4. Real drapes on the GPU (the Newton solver process; the Garment Chain starter on its placeholder ellipsoid):
   an internal dart and a segment dart close (their legs within 2 mm) and shape the cloth; the back cut in two by Cut &
   Sew and by Cut drapes sewn, seams closed.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_internals.py   (exit code 1 when a check fails)"""
import copy
import math
import os
import sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_pattern as gp
import garment_internal as gi
import garment_tools as gt
import garment_pattern_edit

C, K = gp.CORNER, gp.CURVE
GAP, STRETCH = 0.002, 1.6
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


def near(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def xy(pts, nd=4):
    return [(round(p[0], nd), round(p[1], nd)) for p in pts]


def square(w=0.4, h=0.4, name="a", x=0.0):
    panels = []
    nid = gp.add_panel(panels, 1, [(x, 0), (x + w, 0), (x + w, h), (x, h)], name)
    return panels, nid


# ---- 1. the edits
P, n = square()
r, n = gi.new_shape(P[0], gi.rect_points((0.1, 0.1, 0.2, 0.15)), n, True, "rect")
e, n = gi.new_shape(P[0], gi.ellipse_points((0.3, 0.3), 0.05, 0.03), n, True, "ellipse")
sm = gi.shape_samples(e)
area = abs(gp.area(sm[:-1]))
check("internal rectangle and ellipse (Bezier quarters)", gp.area(r["pts"]) > 0 and len(e["pts"]) == 4 and abs(area - math.pi * 0.05 * 0.03) < 2e-5
      and abs(gi.length(sm) - gi.ellipse_circumference(0.05, 0.03)) < 2e-4, "ellipse area %.6f, circumference %.4f" % (area, gi.length(sm)))
d, rows, n = gi.add_dart_shape(P[0], (0.2, 0.25), 0.02, 0.03, 0.08, 0.05, n)
ids = [p[3] for p in d["pts"]]
check("Dart (internal): a diamond hole, its legs sewn at both tips", d["hole"] and d["closed"] and xy(d["pts"]) == [(0.23, 0.25), (0.2, 0.33), (0.18, 0.25), (0.2, 0.2)]
      and rows == [(ids[0], ids[1], 1, "a", "a"), (ids[2], ids[3], 1, "a", "a")], str(rows))

P, n = square()
line, n = gi.new_shape(P[0], [(0.2, 0.0), (0.2, 0.4)], n, False)
made, rows, n = gi.cut(P, P[0], line, n)
a, a1 = P
ids_a, ids_a1 = [p[3] for p in a["pts"]], [p[3] for p in a1["pts"]]
check("Cut by an internal line: two pieces, the outline points keep their ids", [p["name"] for p in P] == ["a", "a1"] and xy(a["pts"]) == [(0.2, 0.0), (0.4, 0.0), (0.4, 0.4), (0.2, 0.4)]
      and xy(a1["pts"]) == [(0.2, 0.4), (0.0, 0.4), (0.0, 0.0), (0.2, 0.0)] and ids_a[1:3] == [2, 3] and ids_a1[1:3] == [4, 1] and "internals" not in a,
      "%s %s" % (ids_a, ids_a1))
check("Cut & Sew rows: the cut edges of the two pieces, reversed", rows == [(ids_a[-1], ids_a1[-1], 1, "a", "a1")], str(rows))
P, n = square()
line, n = gi.new_shape(P[0], [(0.1, 0.45), (0.1, 0.2), (0.3, 0.2), (0.3, -0.05)], n, False)
made, rows, n = gi.cut(P, P[0], line, n, gap=0.01)
corner = next(p for p in P[1]["pts"] if p[3] in (1, 2, 3, 4))
start = {1: (0, 0), 2: (0.4, 0), 3: (0.4, 0.4), 4: (0, 0.4)}[corner[3]]
check("Cut along a bent line, with a gap: the piece moved 10 mm off the cut", len(P) == 2 and all(abs(gp.area(p["pts"]) - 0.08) < 1e-9 for p in P) and len(rows) == 3
      and abs(math.dist(corner[:2], start) - 0.01) < 1e-9, "%d rows, a corner moved %.4f m" % (len(rows), math.dist(corner[:2], start)))
P, n = square()
s, n = gi.new_shape(P[0], gi.rect_points((0.1, 0.1, 0.2, 0.2)), n, True)
made, rows, n = gi.cut(P, P[0], s, n)
check("Cut by a closed shape: its inside a panel, a hole left, every edge sewn", len(P) == 2 and s["hole"] and xy(P[1]["pts"]) == xy(s["pts"]) and len(rows) == 4
      and all(r[2] == 0 for r in rows), str(rows))

P, n = square()
la, n = gi.new_shape(P[0], [(0.05, 0.2), (0.35, 0.2)], n, False)
lb, n = gi.new_shape(P[0], [(0.2, 0.05), (0.2, 0.35)], n, False)
new, n = gi.add_points_at_intersections(P, [la["pts"][0][3]], n)
check("Add Point to Intersection: a point on the selected line where it crosses", len(new) == 1 and xy(la["pts"]) == [(0.05, 0.2), (0.2, 0.2), (0.35, 0.2)] and len(lb["pts"]) == 2)
lc, n = gi.new_shape(P[0], [(-0.05, 0.3), (0.45, 0.3)], n, False)
new, n = gi.add_points_at_intersections(P, [lc["pts"][0][3]], n, selected_only=True)
check("to Intersection (Selected): only where selected lines cross", new == [])
new, n = gi.add_points_at_intersections(P, [lc["pts"][0][3]], n)
check("to Intersection: the outline and the other lines too", len(new) == 3 and xy(lc["pts"])[1:4] == [(0.0, 0.3), (0.2, 0.3), (0.4, 0.3)], str(xy(lc["pts"])))

P, n = square()
s1, n = gi.perp_from_point(P, 1, "local", 90, 0.1, False, False, False, n)
s2, n = gi.perp_from_segment(P, 2, 90, 0.05, None, True, False, n)
s3, n = gi.perp_from_point(P, 1, "x", 45, 0.1, False, False, False, n)
s4, n = gi.perp_from_point(P, 2, "local", 90, 0.1, False, True, False, n)
check("Add Perpendicular Internal Line: local, from a segment extended to the outline, from the X axis, opposite segment",
      xy(s1["pts"]) == [(0.0, 0.0), (0.0, 0.1)] and xy(s2["pts"]) == [(0.4, 0.2), (0.0, 0.2)] and xy(s3["pts"]) == [(0.0, 0.0), (0.0707, 0.0707)]
      and xy(s4["pts"]) == [(0.4, 0.0), (0.4, 0.1)], str([xy(s["pts"]) for s in (s1, s2, s3, s4)]))

P, n = square()
m1, n = gi.offset_lines(P, [1], 2, [0.02], n)
m2, n = gi.offset_lines(P, [1, 2, 3, 4], 1, [0.05], n)
ln, n = gi.new_shape(P[0], [(0.1, 0.1), (0.3, 0.3)], n, False)
m3, n = gi.offset_lines(P, [ln["pts"][0][3]], 1, [0.02], n, both=True, extend="outline")
m4, n = gi.offset_lines(P, [1], 2, [0.01, 0.03], n, offset_from="selected")
check("Offset as Internal Line: count, the whole outline closed, both sides extended to the outline, individual distances",
      [xy(s["pts"]) for s in m1] == [[(0.0, 0.02), (0.4, 0.02)], [(0.0, 0.04), (0.4, 0.04)]] and m2[0]["closed"] and xy(m2[0]["pts"]) == [(0.05, 0.05), (0.35, 0.05), (0.35, 0.35), (0.05, 0.35)]
      and [xy(s["pts"], 3) for s in m3] == [[(0.028, 0.0), (0.4, 0.372)], [(0.0, 0.028), (0.372, 0.4)]] and [s["pts"][0][1] for s in m4] == [0.01, 0.03],
      str([xy(s["pts"], 3) for s in m3]))
P, n = square()
a1, n = gi.offset_along(P, [1, 3], 3, 0.1, 0.1, n)
a2, n = gi.offset_along(P, [1, 3], 1, 0.1, 0.05, n, reverse=True)
check("Offset as Internal Line along Curved: lines across from the bottom to the top, Offset apart from Distance to Segment Edge; Reverse Direction",
      [xy(s["pts"]) for s in a1] == [[(0.1, 0.0), (0.1, 0.4)], [(0.2, 0.0), (0.2, 0.4)], [(0.3, 0.0), (0.3, 0.4)]] and xy(a2[0]["pts"]) == [(0.35, 0.0), (0.35, 0.4)],
      str([xy(s["pts"]) for s in a1 + a2]))
P = []
n = gp.add_panel(P, 1, [(0, 0), (0.4, 0), (0.5, 0.2, K), (0.4, 0.4), (0, 0.4)], "a")
a3, n = gi.offset_along(P, [1, 4], 1, 0.0, 0.2, n)
mid = a3[0]["pts"][2]
check("... the line bends like the outline on either side (Coons blend: half the side's bulge in the middle)",
      len(a3[0]["pts"]) == 5 and abs(mid[0] - 0.25) < 2e-3 and abs(mid[1] - 0.2) < 1e-6 and xy([a3[0]["pts"][0], a3[0]["pts"][-1]]) == [(0.2, 0.0), (0.2, 0.4)], str(xy(a3[0]["pts"])))
P = []
n = gp.add_panel(P, 1, [(0, 0), (0.4, 0), (0.3, 0.4), (0.1, 0.4)], "a")
b1, n = gi.offset_along(P, [1, 3], 1, 0.0, 0.1, n, straight=True)
b2, n = gi.offset_along(P, [1, 3], 1, 0.0, 0.1, n, perpendicular=True)
b3, n = gi.offset_along(P, [1, 3], 1, 0.0, 0.05, n, opposite=True, straight=True)
check("... Straight Line: to the same fraction of the other line; Perpendicular Direction: at a right angle; Opposite Segment: measured along the other",
      [xy(s["pts"]) for s in b1 + b2 + b3] == [[(0.1, 0.0), (0.15, 0.4)], [(0.1, 0.0), (0.1, 0.4)], [(0.1, 0.0), (0.15, 0.4)]], str([xy(s["pts"]) for s in b1 + b2 + b3]))
P, n = square()
l1, n = gi.new_shape(P[0], [(0.05, 0.1), (0.35, 0.1)], n, False)
l2, n = gi.new_shape(P[0], [(0.35, 0.3), (0.05, 0.3)], n, False)
b4, n = gi.offset_along(P, [l1["pts"][0][3], l2["pts"][0][3]], 1, 0.0, 0.15, n)
check("... between two internal lines (drawn either way)", xy(b4[0]["pts"]) == [(0.2, 0.1), (0.2, 0.3)], str(xy(b4[0]["pts"])))
cv = [[0.0, 0.0, C, 1], [0.4, 0.0, C, 2], [0.4, 0.4, C, 3, (0.0, 0.0), (-0.1, 0.1)], [0.0, 0.4, C, 4, (0.1, 0.1), None]]
P = [{"name": "a", "pts": cv}]
m5, n = gi.offset_lines(P, [3], 1, [0.02], 5)
check("Offset of a Bezier segment: a curve point in the middle of the offset", len(m5[0]["pts"]) == 3 and m5[0]["pts"][1][2] == K, str(xy(m5[0]["pts"])))

P, n = square()
ln, n = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.1), (0.3, 0.1), (0.3, 0.3)], n, False)
ok, n = gi.divide_line(P, ln["pts"][1][3], n)
parts = [xy(s["pts"]) for s in P[0]["internals"]]
check("Divide Internal Line: the segment a line of its own, the rest two lines", ok and parts == [[(0.1, 0.1), (0.2, 0.1)], [(0.3, 0.1), (0.3, 0.3)], [(0.2, 0.1), (0.3, 0.1)]], str(parts))
sq, n = gi.new_shape(P[0], gi.rect_points((0.05, 0.25, 0.1, 0.3)), n, True)
ok, n = gi.divide_point(P, sq["pts"][2][3], n)
check("Divide Internal Point: a closed shape cut open there", ok and not sq["closed"] and len(sq["pts"]) == 5 and xy(sq["pts"])[0] == xy(sq["pts"])[-1] and sq["pts"][0][3] != sq["pts"][-1][3])

P, n = square()
ln, n = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.2)], n, False)
pid, n = gi.extend_trim(P, ln["pts"][-1][3], "outline", n)
l2, n = gi.new_shape(P[0], [(0.05, 0.3), (0.15, 0.3)], n, False)
l3, n = gi.new_shape(P[0], [(0.1, 0.32), (0.1, 0.38)], n, False)
pid3, n = gi.extend_trim(P, l3["pts"][0][3], "internal", n)
l4, n = gi.new_shape(P[0], [(0.3, 0.05), (0.3, 0.38)], n, False)
pid4, n = gi.extend_trim(P, l4["pts"][-1][3], "internal", n)
check("Extend/Trim & Add Point: extended to the outline (its corner), extended to an internal line (a point added), trimmed back",
      pid == 3 and near(ln["pts"][-1], (0.4, 0.4)) and near(l3["pts"][0], (0.1, 0.3)) and len(l2["pts"]) == 3 and l2["pts"][1][3] == pid3
      and near(l4["pts"][-1], (0.3, 0.3)) and len(ln["pts"]) == 3, "%s %s %s" % (xy(l3["pts"]), xy(l2["pts"]), xy(l4["pts"])))

P, n = square()
ln, n = gi.new_shape(P[0], [(0.4, 0.1), (0.3, 0.2), (0.4, 0.3)], n, False)
n = gi.replace_outline(P, P[0], ln, 2, n)
base = P[0]["internals"]
check("Replace as Pattern Outline: the line is outline, the old part a reference line", xy(P[0]["pts"]) == [(0.4, 0.3), (0.4, 0.4), (0.0, 0.4), (0.0, 0.0), (0.4, 0.0), (0.4, 0.1), (0.3, 0.2)]
      and len(base) == 1 and base[0]["baseline"] and xy(base[0]["pts"]) == [(0.4, 0.1), (0.4, 0.3)] and gp.area(P[0]["pts"]) > 0, str(xy(P[0]["pts"])))
P, n = square()
ln, n = gi.new_shape(P[0], [(0.4, 0.1), (0.3, 0.2), (0.4, 0.3)], n, False)
n = gi.replace_outline(P, P[0], ln, 4, n)
check("Replace as Pattern Outline: the other side of the line when that one is selected", xy(P[0]["pts"]) == [(0.4, 0.1), (0.4, 0.3), (0.3, 0.2)], str(xy(P[0]["pts"])))

results = []
for how, want in (("overlap", None), ("point", (0.2, 0.2)), ("average", (0.21, 0.205)), ("intersect", (0.4, 0.4))):
    P, n = square()
    la, n = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.2)], n, False)
    lb, n = gi.new_shape(P[0], [(0.25, 0.1), (0.22, 0.21) if how != "intersect" else (0.3, 0.2)], n, False)
    try:
        gi.merge_points(P, la["pts"][-1][3], lb["pts"][-1][3], how)
        results.append((how, len(P[0]["internals"]) == 1 and near(P[0]["internals"][0]["pts"][1], want, 1e-9)))
    except ValueError:
        results.append((how, want is None))
check("Merge Points on Internal Lines: overlap refused when apart, to point, to average, intersect & merge", all(ok for h, ok in results), str(results))
P, n = square()
la, n = gi.new_shape(P[0], [(0.1, 0.1), (0.2, 0.1), (0.2, 0.2), (0.1, 0.2), (0.1, 0.1001)], n, False)
gi.merge_points(P, la["pts"][0][3], la["pts"][-1][3], "overlap")
check("Join Overlapping Points of one line: a closed shape", la["closed"] and len(la["pts"]) == 4)

P, n = square()
lines = [gi.new_shape(P[0], pts, 0, False)[0] for pts in ([(0.05, 0.1), (0.35, 0.1)], [(0.3, 0.05), (0.3, 0.35)], [(0.35, 0.3), (0.05, 0.3)], [(0.1, 0.35), (0.1, 0.05)])]
for k, s in enumerate(lines):                                # ids out of the way
    s["sid"] = 100 + 10 * k
    for j, p in enumerate(s["pts"]):
        p[3] = 101 + 10 * k + j
inner, n = gi.new_shape(P[0], [(0.15, 0.15), (0.25, 0.25)], 200, False)
new, n = gi.trace(P, P[0], lines, "pattern", n)
check("Trace as a Pattern: crossing lines cut at the crossings, ends dropped, the line inside goes with it",
      sorted(xy(new["pts"])) == sorted([(0.1, 0.1), (0.3, 0.1), (0.3, 0.3), (0.1, 0.3)]) and len(new.get("internals") or ()) == 1, str(xy(new["pts"])))
s, n = gi.trace(P, P[0], lines, "shape", n)
made, n = gi.trace(P, P[0], lines[:2], "lines", n)
check("Trace as an Internal Shape / as Internal Lines", s["closed"] and len(s["pts"]) == 4 and len(made) == 2 and not made[0]["closed"])

P, n = square()
s, n = gi.new_shape(P[0], gi.rect_points((0.1, 0.1, 0.2, 0.2)), n, True)
new, rows, n = gi.clone_as_pattern(P, P[0], s, (0.7, 0.2), n, sew=True)
c, n = gi.clone_as_internal(P, new, P[0], (0.3, 0.3), n)
check("Clone as Pattern (With Sewing), Clone as Internal Shape", near(gp.centre(new["pts"]), (0.7, 0.2)) and len(rows) == 4 and all(r[2] == 0 and r[4] == new["name"] for r in rows)
      and near(gp.centre(c["pts"]), (0.3, 0.3)) and c["closed"], str(rows))

P, n = square()
dart, rows, n = gi.add_dart(P[0], 1, (0.2, 0.0), {"total": 0.04, "arm": 0.02, "depth": 0.1, "cap": True}, n)
check("Segment Dart: a V into the outline, its legs sewn, a cap reference line", xy(P[0]["pts"]) == [(0.0, 0.0), (0.18, 0.0), (0.2, 0.1), (0.22, 0.0), (0.4, 0.0), (0.4, 0.4), (0.0, 0.4)]
      and rows == [(dart["a"], dart["t"], 1, "a", "a")] and P[0]["internals"][0]["baseline"] and P[0]["internals"][0]["kind"] == "dartcap", str(xy(P[0]["pts"])))
cap = P[0]["internals"][0]["pts"][1]
fold = (cap[0] - 0.2, cap[1])
check("Dart cap folded to the end side: its point on the dart's centre line, below the opening", abs(cap[0] - 0.2) < 1e-9 and cap[1] < 0, str(cap[:2]))
check("Dart Angle, Leg Length and the window's fields", abs(gi.dart_angle(0.04, 0.02, 0.1) - 2 * math.degrees(math.atan2(0.02, 0.1))) < 1e-9
      and gi.dart_fields(dart["opts"])[:5] == ("40.0", "20.0", "22.62", "100.0", "102.0"), str(gi.dart_fields(dart["opts"])))
o = gi.dart_request(gi.dart_fields(dart["opts"]), ("40.0", "20.0", "30", "100.0", "102.0", "off", "start", "on", "off", "end"), dart["opts"])
check("Dart window: the angle typed sets the length", abs(gi.dart_angle(o["total"], o["arm"], o["depth"]) - 30) < 1e-6 and o["fold"] == "start" and o["blend"] and o["keep"] == "end")
before = (dart["a"], dart["t"], dart["b"])
d2, n = gi.edit_dart(P[0], dart, dict(dart["opts"], depth=0.15, keep="start", blend=True), n)
check("Edit Dart: the same ids, longer, Keep Line Length, blending curve points", (d2["a"], d2["t"], d2["b"]) == before and near(P[0]["pts"][[p[3] for p in P[0]["pts"]].index(d2["t"])], (0.2, 0.15))
      and near(next(p for p in P[0]["pts"] if p[3] == 2), (0.44, 0.0)) and sum(1 for p in P[0]["pts"] if p[2] == K) == 2, str(xy(P[0]["pts"])))
snapped = gi.move_dart_tip(P[0], d2, (0.21, 0.145), 0.01)
T = next(p for p in P[0]["pts"] if p[3] == d2["t"])
off = gi.move_dart_tip(P[0], d2, (0.2, 0.2), 0.01, radius=0.15)
check("Dart tip drag: lands on the arc of its length near it, elsewhere the length changes", snapped and abs(math.hypot(0.21 - 0.2, 0.145) - math.hypot(T[0] - 0.2, T[1])) > 0 and
      not off and abs(d2["opts"]["depth"] - 0.2) < 1e-9)
gi.remove_dart(P[0], d2)
check("a dart removed: the segment as before (cap gone)", xy(P[0]["pts"]) == [(0.0, 0.0), (0.4, 0.0), (0.4, 0.4), (0.0, 0.4)] and not P[0].get("internals") and not P[0].get("darts"))
P, n = square()
dart, rows, n = gi.add_dart(P[0], 3, (0.2, 0.4), {"total": 0.04, "arm": 0.01, "depth": 0.05, "flip": True}, n)
T = next(p for p in P[0]["pts"] if p[3] == dart["t"])
check("Segment Dart: Dart Arm Width before the place, Flip Side outside", near(T, (0.2, 0.45)) and near(next(p for p in P[0]["pts"] if p[3] == dart["a"]), (0.21, 0.4)))
gi.dart_to_outline(P[0], dart)
check("Convert Dart to Outline: plain outline points, the legs stay", not P[0].get("darts") and len(P[0]["pts"]) == 7)

P, n = square()
s, n = gi.new_shape(P[0], gi.rect_points((0.1, 0.1, 0.2, 0.15)), n, True)
d1 = gi.distances(P[0], gi.shape_samples(s), "outline")
d2 = gi.distances(P[0], gi.shape_samples(s), "center")
f = gi.position_fields(P[0], gi.shape_samples(s), "outline")
check("2D Measurements: to outline from the shape's sides, to center from its centre", {k: round(v[0], 6) for k, v in d1.items()} == {"L": 0.1, "R": 0.2, "U": 0.25, "D": 0.1}
      and {k: round(v[0], 6) for k, v in d2.items()} == {"L": 0.15, "R": 0.25, "U": 0.275, "D": 0.125} and f == ("100.0", "200.0", "250.0", "100.0"))
check("Position fields: a distance typed moves the shape", gi.reposition(P[0], None, "outline", f, ("50", f[1], f[2], f[3])) == (-0.05, 0.0)
      and gi.reposition(P[0], None, "outline", f, (f[0], f[1], "200", f[3])) == (0.0, 0.05))
s["meas"], s["pmeas"] = {"outline": "LU"}, {s["pts"][0][3]: "D"}
got = gi.measurements(P[0], s)
check("a shape's 2D Measurements on: the directions asked, and its points'", [(m[0], m[1], round(m[2], 6)) for m in got] == [("outline", "L", 0.1), ("outline", "U", 0.25), ("point", "D", 0.1)])

# Garment Arrange: a piece cut off keeps its place on the avatar
obj = hou.node("/obj").createNode("geo", "arrange_rows")
arr = obj.createNode("garment_arrange")
import garment_arrange as ga
i = ga.arrange(arr, "a", "Body_Waist_Front")
arr.parmTuple("shift%d" % i).set((0.01, 0.02))
P, n = square()
line, n = gi.new_shape(P[0], [(0.3, -0.01), (0.3, 0.41)], n, False)
before = gp.centre(gi.ring(P[0]))
made, rows, n = gi.cut(P, P[0], line, n, gap=0.05)
j = gi.arrange_piece(arr, "a", made[0], before)
gi.arrange_moved(arr, "a", before, gp.centre(gi.ring(P[0])))
check("Garment Arrange rows of a cut: each piece where it was on the point (the gap left out)", ga.row_of(arr, "a1") == j and arr.evalParm("point%d" % j) == "Body_Waist_Front"
      and near(arr.parmTuple("shift%d" % i).eval(), (0.01 + 0.15, 0.02)) and near(arr.parmTuple("shift%d" % j).eval(), (0.01 - 0.05, 0.02)),
      "%s %s" % (arr.parmTuple("shift%d" % i).eval(), arr.parmTuple("shift%d" % j).eval()))
obj.destroy()

# ---- 2. the node and Garment Mesh
geo = hou.node("/obj").createNode("geo", "internals")
pat = geo.createNode("garment_pattern")
sew = geo.createNode("garment_sew"); sew.setInput(0, pat)
mesh = geo.createNode("garment_mesh"); mesh.setInput(0, sew)
P, n = square()
gp.store(pat, P, n)
plain = pat.node("build").geometry()
check("a pattern without internal lines cooks as before (no internal attributes)", plain.findPrimAttrib("internal") is None and len(plain.prims()) == 4)
ln, n = gi.new_shape(P[0], [(0.05, 0.05), (0.15, 0.12)], n, False)
hole, n = gi.new_shape(P[0], gi.rect_points((0.25, 0.25, 0.35, 0.35)), n, True, "rect", hole=True)
rect, n = gi.new_shape(P[0], gi.rect_points((0.05, 0.25, 0.15, 0.35)), n, True, "rect")
base, n = gi.new_shape(P[0], [(0.2, 0.0), (0.2, 0.4)], n, False, "line", baseline=True)
rect["meas"], rect["pmeas"] = {"center": "LR"}, {rect["pts"][0][3]: "U"}
P[0]["locked"] = True
gp.store(pat, P, n, {"patterns": False, "internals": True})
back, n2 = gp.load(pat)
inner = back[0]["internals"]
check("internal lines round trip through the node (closed, hole, baseline, kind, 2D Measurements, Lock)",
      [(s["closed"], s["hole"], s["baseline"], s["kind"], len(s["pts"])) for s in inner] == [(False, False, False, "line", 2), (True, True, False, "rect", 4), (True, False, False, "rect", 4), (False, False, True, "line", 2)]
      and inner[2]["meas"] == {"center": "LR"} and inner[2]["pmeas"] == {rect["pts"][0][3]: "U"} and back[0]["locked"] and gp.load_locks(pat) == {"patterns": False, "internals": True} and n2 == n)
P[0].pop("locked")
gp.store(pat, P, n, {})
g = mesh.geometry()
check("Garment Mesh with internal lines: no errors", not mesh.errors(), str(mesh.errors()))


def tris_in(box):
    out = 0
    for pr in g.prims():
        Q = [v.point().position() for v in pr.vertices()]
        c = (sum(q[0] for q in Q) / 3, sum(q[1] for q in Q) / 3)
        out += box[0] < c[0] < box[2] and box[1] < c[1] < box[3]
    return out
check("a hole is cut out of the cloth, an internal shape is not", tris_in((0.25, 0.25, 0.35, 0.35)) == 0 and tris_in((0.05, 0.25, 0.15, 0.35)) > 10,
      "%d / %d triangles inside" % (tris_in((0.25, 0.25, 0.35, 0.35)), tris_in((0.05, 0.25, 0.15, 0.35))))
edges = set()
for pr in g.prims():
    v = [x.point().number() for x in pr.vertices()]
    edges |= {tuple(sorted((v[k], v[(k + 1) % 3]))) for k in range(3)}
Pm = {pt.number(): tuple(pt.position()) for pt in g.points()}
on = [i for i, q in Pm.items() if gp._seg_near(q, (0.05, 0.05), (0.15, 0.12))[0] < 1e-5]
covered = sum(math.dist(Pm[a][:2], Pm[b][:2]) for a, b in edges if a in on and b in on)
check("an internal line's points are edges of the triangles", abs(covered - math.dist((0.05, 0.05), (0.15, 0.12))) < 1e-5, "%.5f of %.5f m" % (covered, math.dist((0.05, 0.05), (0.15, 0.12))))
crossing = [i for i, q in Pm.items() if abs(q[0] - 0.2) < 1e-6 and 0.01 < q[1] < 0.39]
check("a baseline is not meshed (no points along it)", len(crossing) < 3, "%d points on x = 0.2" % len(crossing))
groups = sorted(x.name() for x in g.pointGroups() if x.name().startswith("a_e"))
check("seam groups of the internal edges after the outline's", groups == sorted("a_e%d" % k for k in range(13)), " ".join(groups))
d, rows, n = gi.add_dart_shape(P[0], (0.3, 0.1), 0.02, 0.02, 0.06, 0.04, n)
gp.store(pat, P, n, {})
gp.add_seams(sew, rows)
check("a dart's seams on its hole's edges sew without errors", not sew.errors() and not mesh.errors() and len(gp.seam_rows(sew)) == 2, str(sew.errors() or mesh.errors()))
geo.destroy()


# ---- 3. the pattern tool, with made-up events
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown = hou.Geometry(), False

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, *args):
        pass

    def show(self, on):
        self.shown = on


class Settings(object):
    def __init__(self):
        self.grid = True

    def displayOrthoGrid(self):
        return self.grid

    def setDisplayOrthoGrid(self, on):
        self.grid = on


class Viewport(object):
    def __init__(self):
        self.scale, self.st = 1000.0, Settings()                 # a front view, 1000 pixels a metre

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
    def __init__(self, shift=False, ctrl=False, key=""):
        self.shift, self.ctrl, self.key = shift, ctrl, key

    def keyString(self):
        return self.key


class Event(object):
    def __init__(self, reason, x=0.0, y=0.0, shift=False, ctrl=False, key=""):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, ctrl, key)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


R = hou.uiEventReason
garment_pattern_edit.hou = Hou()
ui = Hou.ui


class Driver(object):
    def __init__(self, state):
        self.s = state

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

    def menu(self, item, **kw):
        kw["menu_item"] = item
        self.s.onMenuAction(kw)

    def rmb(self, x, y):
        """Right mouse button at (x, y): the pointer there, then the menu opens (MD: what is under it is selected)."""
        self.ev(R.Located, x, y)
        self.s.onMenuPreOpen({"menu": garment_pattern_edit.MENU, "menu_states": {}, "menu_item_states": {}})


geo = hou.node("/obj").createNode("geo", "internal_states")
pat = geo.createNode("garment_pattern")
sew = geo.createNode("garment_sew"); sew.setInput(0, pat)
mesh = geo.createNode("garment_mesh"); mesh.setInput(0, sew)
viewer = Viewer()
state = garment_pattern_edit.State(garment_pattern_edit.NAME, viewer)


def fresh(*shapes, panels=None):
    """Panels a (0-0.4 square, ids 1-4) and b (0.6-1.0, ids 5-8) with internal lines [(panel, pts, closed)]; the
    tool reloads them, Garment Sew has no seams."""
    P = panels or []
    if not P:
        n = gp.add_panel(P, 1, [(0, 0), (0.4, 0), (0.4, 0.4), (0, 0.4)], "a")
        n = gp.add_panel(P, n, [(0.6, 0), (1.0, 0), (1.0, 0.4), (0.6, 0.4)], "b")
    else:
        n = max(p[3] for pn in P for p in gp.all_points(pn)) + 1
    made = []
    for pi, pts, closed in shapes:
        s, n = gi.new_shape(P[pi], pts, n, closed)
        made.append(s)
    gp.store(pat, P, n, {})
    sew.parm("seams").set(0)
    state._load()
    state.sel_pts, state.sel_edges, state.sel_panels = set(), set(), set()
    return made


def internals(name="a"):
    return next(p for p in gp.load(pat)[0] if p["name"] == name).get("internals") or []


fresh()
state.onEnter({"node": pat})
m = Driver(state)
m.key("g")
check("G: Internal Polygon/Line", state.tool == "ipolygon")
m.click(0.05, 0.05)
m.click(0.15, 0.06, shift=True)
m.click(0.2, 0.1, ctrl=True)
m.click(0.25, 0.05)
m.click(0.25, 0.05)
got = internals()
check("Internal Line: clicks inside a panel, Shift straight, Ctrl curve point, a double-click ends it", len(got) == 1 and not got[0]["closed"]
      and xy(got[0]["pts"]) == [(0.05, 0.05), (0.15, 0.05), (0.2, 0.1), (0.25, 0.05)] and [p[2] for p in got[0]["pts"]] == [C, C, K, C], str(got and xy(got[0]["pts"])))
m.click(0.3, 0.3); m.click(0.35, 0.3); m.click(0.35, 0.35); m.click(0.3001, 0.3)
got = internals()
check("Internal Polygon: a click on the first point closes it", len(got) == 2 and got[1]["closed"] and gp.area(got[1]["pts"]) > 0 and len(got[1]["pts"]) == 3)
m.click(0.05, 0.3); m.click(0.1, 0.35); m.key("enter")
m.click(0.05, 0.2); m.ev(R.Located, 0.2, 0.2)
ui.answers.append(lambda shown: (0, ("50", "off") + shown[2:]))
m.menu("polylength")
m.key("enter")
got = internals()
check("Enter ends a line; Length: the next point that far toward the pointer", len(got) == 4 and xy(got[2]["pts"]) == [(0.05, 0.3), (0.1, 0.35)] and xy(got[3]["pts"]) == [(0.05, 0.2), (0.1, 0.2)])
check("... the Create Internal Polygon/Line window shows the Position (mm to the outline left, right, top, bottom)",
      ui.asked[-1][0] == "Create Internal Polygon/Line" and ui.asked[-1][2][2:] == ("50.0", "350.0", "200.0", "200.0"), str(ui.asked[-1]))
m.click(0.1, 0.3); m.click(0.15, 0.32)
ui.answers.append(lambda shown: (0, ("", "x", "80") + shown[3:]))
m.menu("polylength")
m.key("enter")
got = internals()
check("Position: Left 80 mm moves the drawing; Mirror Creation (X-Axis): the mirror half too, a closed internal shape",
      len(got) == 5 and got[4]["closed"] and sorted((round(x, 6), round(y, 6)) for x, y in xy(got[4]["pts"])) == [(0.08, 0.3), (0.13, 0.28), (0.13, 0.32)],
      str(got[-1]["closed"]) + str(xy(got[-1]["pts"])))
state.mirror = "off"
said = len(viewer.said)
m.click(0.5, 0.5)
check("Internal Polygon/Line outside any panel: nothing drawn, said why", not state.draft and any("inside a panel" in t for t in viewer.said[said:]))
m.click(0.62, 0.1); m.click(0.7, 0.1); m.key("esc")
check("Esc drops the line drawn", not state.draft and len(internals("b")) == 0)

pat.parm("showmeas").set(1)
m.key("z"); state._tool("irect")
m.ev(R.Located, 0.1, 0.3)
lens = sorted(round(float(t), 1) for t, at in state.labels)
check("Show 2D Measurements: the pointer's distances to the outline in the internal shape tools", state.guides["meas"].shown and len(state.guides["meas"].geo.prims()) == 4
      and lens == [100.0, 100.0, 300.0, 300.0], str(lens))
pat.parm("showmeas").set(0)
m.ev(R.Located, 0.1, 0.3)
check("Show 2D Measurements off: none", not state.guides["meas"].shown)

fresh()
state._tool("irect")
m.drag((0.1, 0.1), (0.2, 0.15), shift=True)
m.drag((0.3, 0.1), (0.32, 0.12), ctrl=True)
got = internals()
check("Internal Rectangle: drag, Shift a square, Ctrl from the centre", len(got) == 2 and near(gp.bbox(got[0]["pts"]), (0.1, 0.1, 0.2, 0.2))
      and near(gp.bbox(got[1]["pts"]), (0.28, 0.08, 0.32, 0.12)) and got[0]["kind"] == "rect", str([gp.bbox(s["pts"]) for s in got]))
ui.answers.append(lambda shown: (0, ("60", "40", "outline", "20") + tuple(shown[4:])))
m.click(0.2, 0.3)
got = internals()
check("Internal Rectangle window: Width, Height, Left (outline) typed", len(got) == 3 and near(gp.bbox(got[2]["pts"]), (0.02, 0.28, 0.08, 0.32)) and ui.asked[-1][0] == "Create Internal Rectangle",
      str(gp.bbox(got[2]["pts"])))
ui.answers.append(lambda shown: (0, shown[:2] + ("center",) + (shown[3], shown[4], shown[5], "100")))
m.click(0.3, 0.2)
got = internals()
c = gp.centre(got[3]["pts"])
check("Position Center: the centre 100 mm above the outline below", near(c, (0.3, 0.1)), str(c))
state._tool("iellipse")
m.drag((0.1, 0.1), (0.2, 0.16), shift=True)
got = internals()
check("Internal Ellipse: Shift a circle", len(got) == 5 and near(gp.bbox(gi.shape_samples(got[4])), (0.1, 0.1, 0.2, 0.2), 1e-6) and got[4]["kind"] == "ellipse")
ui.answers.append(lambda shown: (0, (shown[0], shown[1], "30", shown[3]) + tuple(shown[4:])))
m.click(0.3, 0.3)
ui.answers.append(lambda shown: (0, (shown[0], shown[1], shown[2], "100") + tuple(shown[4:])))
m.click(0.12, 0.3)
got = internals()
check("Internal Ellipse window: Radius, Circumference", len(got) == 7 and near(gp.bbox(gi.shape_samples(got[5])), (0.27, 0.27, 0.33, 0.33), 1e-6)
      and abs(gi.length(gi.shape_samples(got[6])) - 0.1) < 2e-4, "%.4f" % gi.length(gi.shape_samples(got[6])))
state._tool("dart")
m.drag((0.7, 0.1), (0.76, 0.3))
got = internals("b")
rows = gp.seam_rows(sew)
check("Dart: a diamond hole, its legs sewn in Garment Sew", len(got) == 1 and got[0]["hole"] and got[0]["kind"] == "dart" and len(rows) == 2
      and all(r["flip"] == 1 and r["panela"] == "b" for r in rows) and xy(got[0]["pts"]) == [(0.76, 0.2), (0.73, 0.3), (0.7, 0.2), (0.73, 0.1)], str(rows))
ui.answers.append(lambda shown: (0, ("10", "20", "50", "30") + tuple(shown[4:])))
m.click(0.85, 0.2)
got = internals("b")
check("Dart window: Width Left / Right, Height Up / Down", len(got) == 2 and xy(got[1]["pts"]) == [(0.87, 0.2), (0.85, 0.25), (0.84, 0.2), (0.85, 0.17)] and len(gp.seam_rows(sew)) == 4,
      str(xy(got[1]["pts"])))

# Edit Pattern and Transform Pattern on internal lines
made = fresh((0, [(0.1, 0.1), (0.2, 0.1), (0.3, 0.1)], False), (0, gi.rect_points((0.1, 0.2, 0.2, 0.3)), True))
m.key("z")
m.click(0.15, 0.1)
check("Z: a click selects an internal segment", state.sel_edges == {made[0]["pts"][0][3]})
m.drag((0.15, 0.1), (0.15, 0.12))
got = internals()
check("Z: a drag moves it (the outline stays)", xy(got[0]["pts"]) == [(0.1, 0.12), (0.2, 0.12), (0.3, 0.1)] and xy(gp.load(pat)[0][0]["pts"]) == [(0, 0), (0.4, 0), (0.4, 0.4), (0, 0.4)])
m.click(0.25, 0.11)
m.key("del")
got = internals()
check("Del of an internal segment: taken out of its line", len(got) == 2 and xy(got[0]["pts"]) == [(0.1, 0.12), (0.2, 0.12)])
m.key("a")
m.click(0.15, 0.2)
check("A: a click on an internal shape selects it whole", state.sel_pts == {p[3] for p in made[1]["pts"]} and not state.sel_panels)
m.drag((0.15, 0.2), (0.17, 0.2))
check("A: and drags it", near(gp.bbox(internals()[1]["pts"]), (0.12, 0.2, 0.22, 0.3)))
m.click(0.3, 0.3)
check("A: a click inside the panel selects the panel", state.sel_panels == {0})

# Lock
fresh((0, [(0.1, 0.1), (0.3, 0.1)], False))
m.key("z")
m.menu("lockinternal")
m.click(0.2, 0.1)
check("Lock All Internal Lines: an internal line can not be selected, the outline can", not state.sel_pts and gp.load_locks(pat)["internals"])
m.click(0.2, 0.0)
check("... the outline can", state.sel_edges == {1})
m.menu("unlockinternal")
m.menu("lockall")
m.click(0.2, 0.0)
check("Lock All Patterns: the outline can not be selected", not state.sel_edges)
m.click(0.2, 0.1)
check("... the internal lines can", len(state.sel_edges) == 1)
m.key("a")
m.click(0.3, 0.3)
check("... nor a panel in Transform Pattern", not state.sel_panels)
m.key("z")
state._load()
m.menu("unlockall")
m.key("a")
m.click(0.8, 0.3)
m.menu("lockpattern")
check("Lock Pattern: the selected panel", gp.load(pat)[0][1].get("locked") and not state.sel_panels)
m.click(0.8, 0.3)
m.key("z")
m.click(0.6, 0.0)
m.drag((0.6, 0.0), (0.65, 0.05))
m.key("del")
check("a locked pattern can not be selected, moved or deleted", not state.sel_pts and xy(gp.load(pat)[0][1]["pts"])[0] == (0.6, 0.0) and len(gp.load(pat)[0]) == 2)
state._redraw()
check("locked lines drawn grey", state.guides["locked"].shown and len(state.guides["locked"].geo.prims()) == 4)
m.menu("unlockall")
check("Unlock All Patterns: the locked pattern too", not gp.load(pat)[0][1].get("locked"))

# the menu: Cut, Cut & Sew, Convert, Clone, Trace
m.key("z")
fresh((0, [(0.2, -0.02), (0.2, 0.42)], False))
m.click(0.2, 0.2)
m.menu("cutsew")
P = gp.load(pat)[0]
rows = gp.seam_rows(sew)
check("Cut & Sew: the panel in two, the cut sewn", [p["name"] for p in P] == ["a", "b", "a1"] and len(rows) == 1 and rows[0]["flip"] == 1
      and {rows[0]["panela"], rows[0]["panelb"]} == {"a", "a1"} and not P[0].get("internals"), str(rows))
fresh((0, [(0.2, -0.02), (0.2, 0.42)], False))
ui.answers.append((0, ("10",)))
m.menu("cutgap")
m.click(0.2, 0.2)
m.menu("cut")
P = gp.load(pat)[0]
check("Cut with a gap: no seam, the piece 10 mm away", len(P) == 3 and not gp.seam_rows(sew) and near(gp.bbox(gi.ring(P[2])), (-0.01, 0.0, 0.19, 0.4)), str(gp.bbox(gi.ring(P[2]))))
ui.answers.append((0, ("0",)))
m.menu("cutgap")
fresh((0, gi.rect_points((0.1, 0.1, 0.2, 0.2)), True))
m.click(0.15, 0.1)
m.menu("cutsew")
P = gp.load(pat)[0]
check("Cut & Sew of a closed shape: its inside a panel, the hole sewn to it", len(P) == 3 and P[0]["internals"][0]["hole"] and len(gp.seam_rows(sew)) == 4)
fresh((0, gi.rect_points((0.1, 0.1, 0.2, 0.2)), True))
m.click(0.15, 0.1)
m.menu("tohole")
h1 = internals()[0]["hole"]
m.menu("toshape")
check("Convert to Hole / Internal Shape", h1 and not internals()[0]["hole"])
m.click(0.15, 0.1)
m.menu("clonepatternsew")
m.ev(R.Located, 0.8, 0.8)
check("Clone as Pattern follows the pointer", state.guides["preview"].shown)
m.click(0.8, 0.8)
P = gp.load(pat)[0]
check("Clone as Pattern (With Sewing): placed at the click, its edges sewn to the shape's", len(P) == 3 and near(gp.centre(P[2]["pts"]), (0.8, 0.8)) and len(gp.seam_rows(sew)) == 4
      and all(r["flip"] == 0 for r in gp.seam_rows(sew)))
m.click(0.15, 0.1)
m.menu("clonepattern")
m.click(1.3, 0.2)
check("Clone as Pattern: no seams", len(gp.load(pat)[0]) == 4 and len(gp.seam_rows(sew)) == 4)
m.key("a")
m.click(0.9, 0.3)
m.menu("cloneinternal")
m.click(0.3, 0.3)
got = internals()
check("Clone as Internal Shape: panel b's outline inside panel a at the click", len(got) == 2 and near(gp.centre(got[1]["pts"]), (0.3, 0.3)) and got[1]["closed"])
m.key("z")
made = fresh((0, [(0.05, 0.1), (0.35, 0.1)], False), (0, [(0.3, 0.05), (0.3, 0.35)], False), (0, [(0.35, 0.3), (0.05, 0.3)], False), (0, [(0.1, 0.35), (0.1, 0.05)], False))
for x, y in ((0.2, 0.1), (0.3, 0.2), (0.2, 0.3), (0.1, 0.2)):
    m.click(x, y, shift=True)
m.menu("tracepattern")
P = gp.load(pat)[0]
check("Trace as a Pattern of four selected lines", len(P) == 3 and sorted(xy(P[2]["pts"])) == sorted([(0.1, 0.1), (0.3, 0.1), (0.3, 0.3), (0.1, 0.3)]), str(len(P)))
m.menu("traceshape")
check("Trace as an Internal Shape", len(internals()) == 5 and internals()[4]["closed"])

# Add Point, Perpendicular, Offset, Divide, Extend/Trim, Replace, Merge, 2D Measurements
made = fresh((0, [(0.05, 0.2), (0.35, 0.2)], False), (0, [(0.2, 0.05), (0.2, 0.35)], False))
m.click(0.1, 0.2)
m.menu("isect")
check("Add Point > to Intersection", len(internals()[0]["pts"]) == 3 and near(internals()[0]["pts"][1], (0.2, 0.2)))
fresh()
m.click(0.0, 0.0)
ui.answers.append((0, ("local", "90", "100", "off", "off", "off")))
m.menu("perp")
check("Add Perpendicular Internal Line from a point (local, 100 mm)", xy(internals()[0]["pts"]) == [(0.0, 0.0), (0.0, 0.1)])
m.rmb(0.4, 0.1)
ui.answers.append((0, ("local", "90", "100", "on", "off", "off")))
m.menu("perp")
check("... from the right-clicked place of a segment, extended to the outline", xy(internals()[1]["pts"]) == [(0.4, 0.1), (0.0, 0.1)], str(xy(internals()[1]["pts"])))
fresh()
m.click(0.2, 0.0)
ui.answers.append((0, ("2", "20", "previous", "off", "off", "off")))
m.menu("offset")
check("Offset as Internal Line: two lines 20 mm apart", [xy(s["pts"]) for s in internals()] == [[(0.0, 0.02), (0.4, 0.02)], [(0.0, 0.04), (0.4, 0.04)]])
fresh()
m.click(0.2, 0.0)
m.click(0.2, 0.4, shift=True)
ui.answers.append((0, ("3", "100", "100", "off", "off", "off", "off")))
m.menu("offsetcurved")
check("Offset as Internal Line along Curved: the two selected segments, three lines across", [xy(s["pts"]) for s in internals()]
      == [[(0.1, 0.0), (0.1, 0.4)], [(0.2, 0.0), (0.2, 0.4)], [(0.3, 0.0), (0.3, 0.4)]], str([xy(s["pts"]) for s in internals()]))
made = fresh((0, [(0.1, 0.1), (0.2, 0.1), (0.3, 0.1)], False))
m.click(0.15, 0.1)
m.menu("divide")
check("Divide Internal Lines: the selected segment", len(internals()) == 2)
made = fresh((0, [(0.1, 0.1), (0.2, 0.2)], False))
m.click(0.2, 0.2)
m.menu("extoutline")
check("Extend/Trim & Add Point to Pattern Outline", near(internals()[0]["pts"][-1], (0.4, 0.4)))
made = fresh((0, [(0.4, 0.1), (0.3, 0.2), (0.4, 0.3)], False))
m.click(0.35, 0.15)
m.click(0.4, 0.2, shift=True)
m.menu("replaceoutline")
P = gp.load(pat)[0]
check("Replace as Pattern Outline (the line and the outline segment selected)", len(P[0]["pts"]) == 7 and P[0]["internals"][0]["baseline"], str(xy(P[0]["pts"])))
made = fresh((0, [(0.1, 0.1), (0.2, 0.2)], False), (0, [(0.25, 0.1), (0.3, 0.2)], False))
m.click(0.2, 0.2)
m.click(0.3, 0.2, shift=True)
m.menu("mergeisect")
check("Merge Points: Intersect & Merge", len(internals()) == 1 and near(internals()[0]["pts"][1], (0.4, 0.4)))
made = fresh((0, [(0.1, 0.1), (0.2, 0.2)], False), (0, [(0.25, 0.1), (0.3, 0.2)], False))
m.click(0.2, 0.2)
m.click(0.3, 0.2, shift=True)
m.rmb(0.3, 0.2)
m.menu("mergepoint")
got = internals()
check("Merge Points: Merge to Point goes to the right-clicked point", len(got) == 1 and near(got[0]["pts"][1], (0.3, 0.2)), str(got and xy(got[0]["pts"])))
made = fresh((0, gi.rect_points((0.1, 0.1, 0.2, 0.15)), True))
m.click(0.15, 0.1)
ui.answers.append((0, ("LR", "UD", "")))
m.menu("meas2d")
lens = sorted(round(float(t), 1) for t, at in state.labels if (t, at) in state.labels)
check("2D Measurements of a shape: To Outline left / right, To Center up / down, shown", pat.evalParm("showmeas") == 1 and internals()[0]["meas"] == {"outline": "LR", "center": "UD"}
      and len(state.guides["meas"].geo.prims()) == 4 and {100.0, 200.0, 275.0, 125.0} <= set(lens), str(lens))
ui.answers.append(lambda shown: (0, ("L", "", "")))
state.properties()
check("Properties... of an internal shape: its 2D Measurements (Property Editor > 2D Measurements)", ui.asked[-1][0] == "2D Measurements"
      and ui.asked[-1][2][:2] == ("LR", "UD") and internals()[0]["meas"] == {"outline": "L"}, str(ui.asked[-1]))
pat.parm("showmeas").set(0)

# Segment Darts in Edit Pattern
fresh()
sew.parm("seams").set(0)
m.rmb(0.2, 0.0)
ui.answers.append(lambda shown: (0, ("40", "20", shown[2], "100", shown[4], "off", "end", "off", "on", "off")))
m.menu("adddart")
P = gp.load(pat)[0]
dart = P[0]["darts"][0]
rows = gp.seam_rows(sew)
check("Add Dart on the right-clicked segment: its legs sewn, its cap", xy(P[0]["pts"])[:5] == [(0.0, 0.0), (0.18, 0.0), (0.2, 0.1), (0.22, 0.0), (0.4, 0.0)]
      and len(rows) == 1 and (rows[0]["a"], rows[0]["b"], rows[0]["flip"]) == (dart["a"], dart["t"], 1) and P[0]["internals"][0]["kind"] == "dartcap", str(xy(P[0]["pts"])))
m.click(0.2, 0.1)
m.ev(R.Start, 0.2, 0.1)
m.ev(R.Active, 0.205, 0.12)
check("the tip's drag shows the arc of the dart's length", state.guides["preview"].shown)
m.ev(R.Active, 0.21, 0.0996)
m.ev(R.Changed, 0.21, 0.0996)
P = gp.load(pat)[0]
T = next(p for p in P[0]["pts"] if p[3] == dart["t"])
check("Dart tip drag: snaps onto the arc of its length", abs(math.hypot(T[0] - 0.2, T[1]) - 0.1) < 1e-9 and viewer.undo == 0, str(T[:2]))
m.drag((T[0], T[1]), (0.2, 0.13))
P = gp.load(pat)[0]
check("... elsewhere the length changes", abs(P[0]["darts"][0]["opts"]["depth"] - 0.13) < 1e-6, str(P[0]["darts"][0]["opts"]["depth"]))
m.click(0.2, 0.13)
ui.answers.append(lambda shown: (0, shown[:3] + ("80",) + shown[4:]))
m.menu("editdart")
P = gp.load(pat)[0]
T = next(p for p in P[0]["pts"] if p[3] == dart["t"])
check("Edit Dart: Length 80 mm, its ids and seam kept", near(T, (0.2, 0.08)) and len(gp.seam_rows(sew)) == 1 and P[0]["darts"][0]["t"] == dart["t"])
m.click(0.2, 0.08)
m.menu("dartoutline")
check("Convert Dart to Outline", not gp.load(pat)[0][0].get("darts"))
geo.destroy()


# ---- 4. drapes on the GPU
import drape_util as du


def drape(label, sim):
    print("== " + label)
    info, P, hdr, ended = du.solve_until_rest(sim)
    check(label + ": solver came to rest", "(at rest)" in ended, ended)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check(label + ": seams closed", m["gap"] <= GAP, "widest %.4f m of %d point pairs" % (m["gap"], len(info["pairs"])))
    check(label + ": cloth not torn", m["stretch"] <= STRETCH, "edge / pattern length max %.2f" % m["stretch"])
    check(label + ": no points inside the body", m["inside"] == 0, "%d points more than 1 mm inside, deepest %.4f m" % (m["inside"], m["deepest"]))
    print("solver step (last frame) %.1f ms" % (hdr[2] / 1000))
    return info, P


def point_at(info, at, pattern_x=0.0):
    """Index of the mesh point at pattern place `at`."""
    uv = info["uv"][:, :2]
    d = np.linalg.norm(uv - np.array([at[0] + pattern_x, at[1]]), axis=1)
    return int(d.argmin()), float(d.min())


def starter():
    r = gt.make_chain(workspace=False)
    return r, hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["pattern"]).node("garment_sew"), hou.node(r["shape"])


# darts on the front: an internal one (a diamond hole) and a segment dart in the hem
r, pat, sew, sim = starter()
P, n = gp.load(pat)
front = P[0]
dshape, rows, n = gi.add_dart_shape(front, (0.25, 0.32), 0.025, 0.025, 0.12, 0.08, n)
dart, rows2, n = gi.add_dart(front, 1, (0.25, 0.0), {"total": 0.05, "arm": 0.025, "depth": 0.12}, n)
gp.store(pat, P, n)
gp.add_seams(sew, rows + rows2)
info, Pd = drape("darts", sim)
uv = info["uv"][:, :2]
checks = []
for label, a, b in (("internal dart", (0.275, 0.32), (0.225, 0.32)), ("segment dart", (0.225, 0.0), (0.275, 0.0))):
    ia, da = point_at(info, a)
    ib, db = point_at(info, b)
    flat = float(np.linalg.norm(uv[ia] - uv[ib]))
    closed = float(np.linalg.norm(Pd[ia] - Pd[ib]))
    checks.append((label, da < 1e-6 and db < 1e-6 and closed <= GAP and flat > 0.04, "%s: legs %.1f mm apart in the pattern, %.2f mm on the body" % (label, flat * 1000, closed * 1000)))
for label, ok, detail in checks:
    check("darts: the %s is closed by the solver (its opening points within 2 mm)" % label, ok, detail)

# the back in two pieces: Cut & Sew, then Cut
for sewn in (True, False):
    r, pat, sew, sim = starter()
    P, n = gp.load(pat)
    back = P[1]
    line, n = gi.new_shape(back, [(0.95, -0.02), (0.95, 0.62)], n, False)
    made, rows, n = gi.cut(P, back, line, n)
    gp.store(pat, P, n)
    if sewn:
        gp.add_seams(sew, rows)
    hou.node(r["garment"] + "/place_back").parm("group").set("@panel=back*")
    label = "Cut & Sew" if sewn else "Cut"
    check("%s: the back in two, the old seams on their pieces" % label, [p["name"] for p in gp.load(pat)[0]] == ["front", "back", "back1"]
          and len(gp.seam_rows(sew)) == 4 + (1 if sewn else 0) and not sew.errors(), str([(r_["a"], r_["b"]) for r_ in gp.seam_rows(sew)]))
    info, Pc = drape(label, sim)
    if sewn:
        widest = max(float(np.linalg.norm(Pc[a] - Pc[b])) for a, b in info["pairs"] if abs(info["uv"][a][0] - 0.95) < 1e-6 or abs(info["uv"][b][0] - 0.95) < 1e-6)
        check("Cut & Sew: the cut is sewn shut by the solver", widest <= GAP, "%.2f mm" % (widest * 1000))
    else:
        cut_pairs = [1 for a, b in info["pairs"] if abs(info["uv"][a][0] - 0.95) < 1e-6 and abs(info["uv"][b][0] - 0.95) < 1e-6]
        check("Cut: the cut is not sewn", not cut_pairs)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
