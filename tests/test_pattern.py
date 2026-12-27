"""Headless checks of the pattern edits that the pattern tool (houdini/viewer_states/garment_pattern_edit.py) calls:
Snap to Grid, Move with Arrow Keys, Delete All Curve Points, and that a Garment Pattern node keeps an edited panel.
The keys and clicks themselves need an open Houdini and are not tested here.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pattern.py   (exit code 1 when a check fails)"""
import sys
import hou
import garment_pattern as gp
import garment_tools  # noqa: F401  (installs the assets)
import garment_pattern_edit

failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


C, K = gp.CORNER, gp.CURVE
check("snap to grid", gp.snap_grid((0.0149, -0.026), 0.01) == (0.01, -0.03) and gp.snap_grid((0.0149, 0.2), 0) == (0.0149, 0.2))


def square():
    # corners 1-4, a curve point 5 on the edge 2-3 and 6 on the edge 3-4
    return [{"name": "a", "pts": [[0, 0, C, 1], [0.2, 0, C, 2], [0.25, 0.1, K, 5], [0.2, 0.2, C, 3], [0.1, 0.25, K, 6], [0, 0.2, C, 4]]}]


panels = square()
n = gp.move_points(panels, {2, 3, 5}, 0.001, -0.002)
pts = {p[3]: p[:2] for p in panels[0]["pts"]}
check("arrow keys move the selected points", n == 3 and abs(pts[2][0] - 0.201) < 1e-9 and abs(pts[5][1] - 0.098) < 1e-9 and pts[1] == [0, 0], str(pts))

panels = square()
n = gp.drop_curve_points(panels, {2, 3})
check("delete all curve points of a selected segment", n == 1 and [p[3] for p in panels[0]["pts"]] == [1, 2, 3, 6, 4], str([p[3] for p in panels[0]["pts"]]))
panels = square()
n = gp.drop_curve_points(panels, {6})
check("delete a selected curve point", n == 1 and 6 not in [p[3] for p in panels[0]["pts"]])
panels = square()
check("corners stay", gp.drop_curve_points(panels, {1}) == 0 and len(panels[0]["pts"]) == 6)

panels = square()
run = gp.edges(panels[0])[1][0]                    # 2 -> 5 -> 3, curved
before = gp.edge_length(panels[0], run)
gp.set_length(panels[0], run, 0.3, "start")
pts = {p[3]: p[:2] for p in panels[0]["pts"]}
check("change length of a curved segment", abs(gp.edge_length(panels[0], run) - 0.3) < 1e-6 and pts[2] == [0.2, 0], "%.4f -> %.4f" % (before, gp.edge_length(panels[0], run)))
panels = square()
run = gp.edges(panels[0])[0][0]                    # 1 -> 2, straight 0.2
gp.set_length(panels[0], run, 0.1, "middle")
pts = {p[3]: p[:2] for p in panels[0]["pts"]}
check("change length about the middle", abs(pts[1][0] - 0.05) < 1e-9 and abs(pts[2][0] - 0.15) < 1e-9, str(pts))
gp.set_length(panels[0], run, 0.2, "end")
pts = {p[3]: p[:2] for p in panels[0]["pts"]}
check("change length keeping the end", abs(pts[1][0] + 0.05) < 1e-9 and abs(pts[2][0] - 0.15) < 1e-9, str(pts))

geo = hou.node("/obj").createNode("geo")
node = geo.createNode("garment_pattern")
panels = square()
gp.drop_curve_points(panels, {2, 3})
gp.store(node, panels, 7)
back, nextid = gp.load(node)
check("the node keeps the edit", [p[3] for p in back[0]["pts"]] == [1, 2, 3, 6, 4] and nextid == 7 and not node.errors(), str(node.errors()))
check("pattern parms", all(node.parm(n) is not None for n in ("snapgrid", "gridsize", "arrowstep")))
check("arrow keys known to the tool", set(garment_pattern_edit.ARROWS) == {"uparrow", "downarrow", "leftarrow", "rightarrow"})

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
