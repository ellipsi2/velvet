"""Headless checks of the pattern edits that the pattern tool (houdini/viewer_states/garment_pattern_edit.py) calls:
Snap to Grid, Move with Arrow Keys, Delete All Curve Points, Change Length, Fix Grid Display, Snap to Pattern, Smart
Guide, Bezier handles (AI Bezier curve, Edit Curvature), and that a Garment Pattern node keeps an edited panel.
The pattern tool and the sewing tool (garment_sew_pick.py) are then driven with made-up mouse, key and menu events
and stand-in drawables (hython has no scene viewer); real clicks in an open Houdini are not tested here.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pattern.py   (exit code 1 when a check fails)"""
import math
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
check("pattern parms", all(node.parm(n) is not None for n in ("snapgrid", "gridsize", "arrowstep", "fixgrid", "snappattern", "smartguide")))
check("arrow keys known to the tool", set(garment_pattern_edit.ARROWS) == {"uparrow", "downarrow", "leftarrow", "rightarrow"})


def near(a, b, tol=1e-6):                          # positions stored in geometry are 32-bit floats
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def off(line, other):
    """Farthest distance of the samples of `line` from the polyline `other`."""
    return max(min(gp._seg_near(q, a, b)[0] for a, b in zip(other, other[1:])) for q in line)


# ---- Fix Grid Display: the same spacing whatever the zoom
for box in ((0.0, 0.0, 0.1, 0.1), (-1.0, -0.5, 1.0, 0.5)):
    minor, major = gp.grid_lines(box, 0.01)
    xs = sorted({round(a[0], 9) for a, b in minor + major if a[0] == b[0]})
    steps = {round(b - a, 9) for a, b in zip(xs, xs[1:])}
    check("fixed grid spacing over %s" % (box,), steps == {0.01} and all(abs(round(x / 0.01) * 0.01 - x) < 1e-9 for x in xs)
          and all(abs(round(a[0] / 0.1) * 0.1 - a[0]) < 1e-9 for a, b in major if a[0] == b[0]), "%d lines, steps %s" % (len(xs), steps))
check("a grid too dense is not drawn", gp.grid_lines((-100, -100, 100, 100), 0.01) == ([], []))

# ---- Snap to Pattern and Smart Guide (pure)
two = [{"name": "a", "pts": [[0, 0, C, 1], [0.2, 0, C, 2], [0.2, 0.2, C, 3], [0, 0.2, C, 4]]},
       {"name": "b", "pts": [[0.3, 0, C, 5], [0.5, 0, C, 6], [0.5, 0.2, C, 7], [0.3, 0.2, C, 8]]}]
check("snap to a point", gp.snap_to_pattern((0.204, 0.003), two, 0.01, {5}) == ((0.2, 0), "point"))
s = gp.snap_to_pattern((0.204, 0.103), two, 0.01, {5})
check("snap to the middle of a segment", s is not None and s[1] == "middle" and near(s[0], (0.2, 0.1)), str(s))
s = gp.snap_to_pattern((0.205, 0.05), two, 0.01, {5})
check("snap to the nearest place on a line", s is not None and s[1] == "line" and near(s[0], (0.2, 0.05)), str(s))
check("no snap to its own points", gp.snap_to_pattern((0.303, 0.002), two, 0.01, {5}) is None)
check("no snap out of reach", gp.snap_to_pattern((0.25, 0.1), two, 0.01) is None)
refs = gp.guide_refs(two, {8})
check("guide references: other points and centres", (0.1, 0.1) in refs and (0.3, 0.2) not in refs and (0.4, 0.1) not in refs and (0.5, 0.2) in refs)
dx, dy, guides = gp.smart_guide([(0.2035, 0.31)], refs, 0.006)
check("smart guide X", abs(dx + 0.0035) < 1e-9 and dy == 0 and len(guides) == 1 and guides[0][0][0] == guides[0][1][0] == 0.2, str(guides))
dx, dy, guides = gp.smart_guide([(0.35, 0.2042)], refs, 0.006)
check("smart guide Y", dx == 0 and abs(dy + 0.0042) < 1e-9 and len(guides) == 1 and abs(guides[0][0][1] - 0.2) < 1e-12 and abs(guides[0][1][1] - 0.2) < 1e-12, str(guides))
check("smart guide out of reach", gp.smart_guide([(0.35, 0.25)], refs, 0.006) == (0.0, 0.0, []))

# ---- Bezier handles in the data model
sq = [{"name": "q", "pts": [[0, 0, C, 1, None, (0.05, -0.05)], [0.2, 0, C, 2, (-0.05, -0.05), None], [0.2, 0.2, C, 3], [0, 0.2, C, 4]]}]
line = gp.outline(sq[0])[0][3]
B = gp.bezier([sq[0]["pts"][0], sq[0]["pts"][1]], 0)
check("a span with handles is a cubic Bezier", len(line) > 2 and near(line[12][:2], gp.bezier_at(B, 0.5)) and near(gp.bezier_at(B, 0.5), (0.1, -0.0375)), str(line[12]))
check("a straight span stays two points", len(gp.outline(sq[0])[1][3]) == 2)
old = gp.curve([[0, 0, C, 1], [0.1, 0.05, K, 2], [0.2, 0, C, 3]])
check("free curve points are drawn as before", len(old) == 25 and near(old[12][:2], (0.1, 0.05)))
p = sq[0]["pts"][0][:]
gp.set_handle(p, gp.OUT, None)
check("a point without handles is four values", p == [0, 0, C, 1])
geo_ = hou.node("/obj").createNode("geo")
pn = geo_.createNode("garment_pattern")
gp.store(pn, sq, 5)
back, _ = gp.load(pn)
check("handles are kept by the node", near(back[0]["pts"][0][gp.OUT], (0.05, -0.05)) and near(back[0]["pts"][1][gp.IN], (-0.05, -0.05)) and len(back[0]["pts"][2]) == 4
      and len(back[0]["pts"][0]) == 6 and back[0]["pts"][0][gp.IN] is None, str(back[0]["pts"]))
cw = []
gp.add_panel(cw, 1, [(0, 0, C), (0, 0.2, C, None, None, (0.05, 0.0)), (0.2, 0.2, C), (0.2, 0, C)])
pt = [q for q in cw[0]["pts"] if q[:2] == [0, 0.2]][0]
check("a clockwise outline is reversed with its handles", gp.area(cw[0]["pts"]) > 0 and gp.handle(pt, gp.IN) == (0.05, 0.0) and gp.handle(pt, gp.OUT) is None, str(pt))

ctrl = [sq[0]["pts"][0], sq[0]["pts"][1]]
before = gp.curve(ctrl)
panel = {"name": "q", "pts": [q[:] for q in sq[0]["pts"]]}
new = gp.split(panel, [0, 1], 0, gp.bezier_at(B, 0.3), C, 9)
after = gp.curve([panel["pts"][0], panel["pts"][1], panel["pts"][2]])
dev = off(before, after)
check("a point added on a Bezier span keeps its shape", panel["pts"][1] is new and gp.handle(new, gp.IN) and gp.handle(new, gp.OUT) and dev < 5e-4, "%.2e" % dev)

delta = (0.01, -0.02)
c1, c2 = gp.bend(B, 0.4, delta)
moved = gp.bezier_at((B[0], c1, c2, B[3]), 0.4)
check("Edit Curvature moves the grabbed place by the drag", near(moved, (gp.bezier_at(B, 0.4)[0] + 0.01, gp.bezier_at(B, 0.4)[1] - 0.02), 1e-12))

panel = {"name": "q", "pts": [q[:] for q in sq[0]["pts"]]}
before = gp.edge_length(panel, [0, 1])
gp.set_length(panel, [0, 1], 0.3, "start")
check("Change Length of a Bezier segment", abs(gp.edge_length(panel, [0, 1]) - 0.3) < 1e-9 and near(gp.handle(panel["pts"][0], gp.OUT), (0.05 * 0.3 / before, -0.05 * 0.3 / before)),
      "%.4f -> %.4f" % (before, gp.edge_length(panel, [0, 1])))
panel = {"name": "q", "pts": [q[:] for q in sq[0]["pts"]]}
n = gp.drop_curve_points([panel], {1, 2})
check("Delete All Curve Points takes the handles away", n == 2 and len(gp.outline(panel)[0][3]) == 2 and all(len(q) == 4 for q in panel["pts"]))


# ---- the viewer states, with made-up events and stand-in drawables (hython has no scene viewer)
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
    answer = (0, "300")

    def readInput(self, *args, **kwargs):
        return self.answer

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


class Driver(object):
    """Mouse and keys for a state."""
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


def pts_of(node, name):
    return {p[3]: p for p in [pn_ for pn_ in gp.load(node)[0] if pn_["name"] == name][0]["pts"]}


geo = hou.node("/obj").createNode("geo", "states")
pat = geo.createNode("garment_pattern")
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
viewer = Viewer()
state = garment_pattern_edit.State(garment_pattern_edit.NAME, viewer)
state.onEnter({"node": pat})
m = Driver(state)
check("the pattern tool starts on the node", state.node == pat and state.tool == "edit" and len(state.panels) == 2)

# Fix Grid Display in the tool: drawn at Grid Spacing at two zooms, Houdini's own grid hidden and given back
pat.parm("gridsize").set(0.02)
m.menu("fixgrid", fixgrid=True)
spacing = []
for scale in (1000.0, 250.0):
    viewer.vp.scale = scale
    state._redraw()
    prims = state.guides["grid"].geo.prims() + state.guides["gridmajor"].geo.prims()
    xs = sorted({round(pr.vertices()[0].point().position()[0], 6) for pr in prims
                 if abs(pr.vertices()[0].point().position()[0] - pr.vertices()[-1].point().position()[0]) < 1e-12})
    spacing.append({round(b - a, 6) for a, b in zip(xs, xs[1:])})
check("Fix Grid Display: the same spacing at two zooms", pat.evalParm("fixgrid") == 1 and spacing == [{0.02}, {0.02}] and state.guides["grid"].shown
      and state.guides["gridmajor"].shown and viewer.vp.st.grid is False, str(spacing))
states = {"fixgrid": {}, "snapgrid": {}, "snappattern": {}, "smartguide": {}}
state.onMenuPreOpen({"menu": "garment_pattern_env", "menu_item_states": states})
check("the 2D Environment menu shows the toggles", states["fixgrid"]["value"] is True and states["snappattern"]["value"] is False)
m.menu("fixgrid", fixgrid=False)
check("Fix Grid off: no grid, Houdini's grid back", not state.guides["grid"].shown and viewer.vp.st.grid is True)
viewer.vp.scale = 1000.0
pat.parm("gridsize").set(0.01)

# Snap to Pattern: points dragged (Z) and drawn (H) land on the other panel's corner, middle of a segment, line
m.menu("snappattern", snappattern=True)
m.key("z")
for to, want, what in (((0.204, 0.003), (0.2, 0.0), "corner"), ((0.204, 0.103), (0.2, 0.1), "middle"), ((0.205, 0.05), (0.2, 0.05), "line")):
    gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
    state._load()
    m.click(0.3, 0.0)
    m.drag((0.3, 0.0), to)
    got = pts_of(pat, "b")[5][:2]
    check("Snap to Pattern: a dragged point lands on the %s" % what, near(got, want) and viewer.undo == 0, str(got))
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
state._load()
m.click(0.3, 0.0)
m.drag((0.3, 0.0), (0.303, 0.002))
check("Snap to Pattern: not onto its own place", near(pts_of(pat, "b")[5][:2], (0.303, 0.002)))
m.key("h")
m.ev(R.Located, 0.203, 0.198)
check("Snap to Pattern: the pointer shows where it lands", state.snapped is not None and near(state.snapped, (0.2, 0.2)) and state.guides["snappt"].shown)
m.click(0.203, 0.198)
check("Snap to Pattern: a polygon point lands on the corner", near(state.draft[0][:2], (0.2, 0.2)))
m.key("esc")
m.menu("snappattern", snappattern=False)

# Smart Guide: a point lines up with X / Y of another, a moved panel too; the dashed guide is drawn
m.menu("smartguide", smartguide=True)
m.key("z")
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
state._load()
m.click(0.3, 0.2)
m.ev(R.Start, 0.3, 0.2)
m.ev(R.Active, 0.35, 0.2042)
got, shown = pts_of(pat, "b")[8][:2], state.guides["smart"].shown
g = state.guides["smart"].geo
ys = {round(pt.position()[1], 6) for pt in g.points()}
check("Smart Guide Y: the point lines up and a horizontal guide shows", near(got, (0.35, 0.2)) and shown and ys == {0.2}, "%s %s" % (got, ys))
m.ev(R.Active, 0.2035, 0.31)
got = pts_of(pat, "b")[8][:2]
xs = {round(pt.position()[0], 6) for pt in state.guides["smart"].geo.points()}
check("Smart Guide X: the point lines up and a vertical guide shows", near(got, (0.2, 0.31)) and xs == {0.2}, "%s %s" % (got, xs))
m.ev(R.Changed, 0.2035, 0.31)
check("the guide goes when the drag ends", not state.guides["smart"].shown)
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
state._load()
m.key("a")
m.click(0.4, 0.1)
m.drag((0.4, 0.1), (0.5, 0.104))
b = pts_of(pat, "b")
check("Smart Guide: a moved panel lines up", near(b[5][:2], (0.4, 0.0)) and near(b[7][:2], (0.6, 0.2)), str(b[5][:2]))
m.key("h")
m.click(0.0, 0.5)
m.ev(R.Located, 0.1033, 0.3)
check("Smart Guide while drawing: the pointer lines up with a panel centre", near(state.cursor, (0.1, 0.3)) and state.guides["smart"].shown, str(state.cursor))
m.key("esc")
m.menu("smartguide", smartguide=False)

# Create AI Bezier Curve: click, press-drag (two handles), click the last point (break), Del takes a point back
gp.set_panels(pat, [])
state._load()
m.key("h")
m.click(0.0, 0.0)
m.drag((0.2, 0.0), (0.25, 0.05))
p2 = state.draft[1]
check("a press-drag gives the point two handles", near(gp.handle(p2, gp.OUT), (0.05, 0.05)) and near(gp.handle(p2, gp.IN), (-0.05, -0.05)) and len(state.draft) == 2,
      str(p2))
check("the handles are drawn while drawing", len(state.guides["handles"].geo.prims()) == 2 and len(state.guides["handletips"].geo.points()) == 2)
m.click(0.2, 0.0)
check("a click on the last point takes its outgoing handle away", gp.handle(state.draft[1], gp.OUT) is None and gp.handle(state.draft[1], gp.IN) is not None and len(state.draft) == 2)
m.click(0.2, 0.2)
m.click(0.1, 0.3)
m.key("backspace")
check("Backspace takes the last point back", len(state.draft) == 3)
m.click(0.0, 0.2)
m.key("delete")
m.click(0.0, 0.2)
m.click(0.0, 0.0)
made = gp.load(pat)[0]
check("the polygon closes into a panel", len(made) == 1 and len(made[0]["pts"]) == 4 and not state.draft, str(made))
if made:
    lines = gp.outline(made[0])
    first = lines[0][3]
    check("the dragged point's line is curved, the next one straight", len(first) > 2 and len(lines[1][3]) == 2
          and min(q[1] for q in first) < -0.01, "%d / %d samples" % (len(first), len(lines[1][3])))

# Edit Curvature: a drag on a straight segment gives its corners handles (no point added), a handle end adjusts it
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
state._load()
m.key("c")
m.drag((0.1, 0.0), (0.1, -0.03))
a = pts_of(pat, "a")
line = gp.outline([pn_ for pn_ in gp.load(pat)[0] if pn_["name"] == "a"][0])[0][3]
low = min(line, key=lambda q: q[1])
check("Edit Curvature: handles at both corners, no point added", len(a) == 4 and gp.handle(a[1], gp.OUT) and gp.handle(a[2], gp.IN) and viewer.undo == 0, str(a))
check("Edit Curvature: the line follows the pointer", abs(min(math.hypot(q[0] - 0.1, q[1] + 0.03) for q in line)) < 5e-4 and low[1] < -0.025, str(low))
check("Edit Curvature shows handles, not points", not state.guides["corners"].shown and len(state.guides["handles"].geo.prims()) == 2)
tip = (a[1][0] + gp.handle(a[1], gp.OUT)[0], a[1][1] + gp.handle(a[1], gp.OUT)[1])
m.ev(R.Located, *tip)
check("the end of a handle is hit", state.hover is not None and state.hover[0] == "handle")
m.drag(tip, (0.05, -0.06))
a = pts_of(pat, "a")
check("dragging the end of a handle sets it", near(gp.handle(a[1], gp.OUT), (0.05, -0.06)), str(gp.handle(a[1], gp.OUT)))

# Garment Sew and Garment Mesh take the Bezier segment
sew = geo.createNode("garment_sew")
sew.setInput(0, pat)
sew.parm("seams").set(1)
sew.parm("edgea1").set(1); sew.parm("edgeb1").set(7)        # a's bent bottom edge (starts at corner 1) and b's top edge
mesh = geo.createNode("garment_mesh")
mesh.setInput(0, sew)
mg = mesh.geometry()
bent = [pn_ for pn_ in gp.load(pat)[0] if pn_["name"] == "a"][0]
ring = [q for k_, run_, eid_, line_ in gp.outline(bent) for q in line_[:-1]]
want = abs(gp.area(ring))
got = sum(pr.intrinsicValue("measuredarea") for pr in mg.prims() if pr.attribValue("panel") == "a")
check("Garment Mesh meshes the Bezier outline", not mesh.errors() and not sew.errors() and abs(got - want) / want < 0.01 and mg.attribValue("numseams") == 1,
      "area %.5f / %.5f, errors %s %s" % (got, want, mesh.errors(), sew.errors()))
ys = [pt.position()[1] for pt in mg.points() if pt.attribValue("patch") == "a"] if mg.findPointAttrib("patch") else []
check("the mesh follows the bent line", ys and min(ys) < -0.025, "min y %.4f" % (min(ys) if ys else 0))

# Change Length (menu) of the bent segment, then Delete All Curve Points
state._load()
state.sel_pts = {1, 2}
m.menu("length")
bent = [pn_ for pn_ in gp.load(pat)[0] if pn_["name"] == "a"][0]
run = gp.edges(bent)[0][0]
check("Change Length of the Bezier segment from the menu", abs(gp.edge_length(bent, run) - 0.3) < 1e-6 and near(bent["pts"][0][:2], (0, 0)), "%.5f" % gp.edge_length(bent, run))
m.key("z")
state.sel_pts = {1, 2}
m.menu("flatten")
bent = [pn_ for pn_ in gp.load(pat)[0] if pn_["name"] == "a"][0]
check("Delete All Curve Points makes the Bezier segment straight", len(gp.outline(bent)[0][3]) == 2 and all(len(q) == 4 for q in bent["pts"]))

# Add Point (X) on a Bezier segment keeps its shape
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)])])
state._load()
m.key("c")
m.drag((0.1, 0.0), (0.1, -0.03))
before = gp.outline([pn_ for pn_ in gp.load(pat)[0]][0])[0][3]
m.key("x")
m.click(*min(before, key=lambda q: q[1])[:2])
panel = gp.load(pat)[0][0]
after = [q for k_, run_, eid_, line_ in gp.outline(panel) for q in line_]
dev = off(before, after)
check("Add Point on a Bezier segment keeps the line", len(panel["pts"]) == 5 and dev < 1e-3, "%.2e" % dev)

# ---- Snap to Pattern in the sewing tool: the ends picked land on an end or the middle of an edge
import garment_sew_pick  # noqa: E402
garment_sew_pick.hou = Hou()
gp.set_panels(pat, [("a", [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])])
sew.parm("seams").set(0)
sv = Viewer()
ss = garment_sew_pick.State(garment_sew_pick.NAME, sv)
ss.node, ss.tool = sew, "sew"
ss._refresh()


def hit(x, y):
    h = ss._hit(Event(R.Located, x, y))
    return h and (h[0].attribValue("panel"), h[0].attribValue("edge"), round(h[1], 6))


pat.parm("snappattern").set(0)
raw = hit(0.196, 0.002)
pat.parm("snappattern").set(1)
check("sewing without Snap to Pattern: the place under the pointer", raw is not None and 0 < raw[2] < 1 and ss.snap_at is None, str(raw))
snapped = hit(0.196, 0.002)
check("sewing with Snap to Pattern: an end of the edge", snapped == ("a", 0, 1.0) and near(ss.snap_at, (0.2, 0, 0)), "%s %s" % (snapped, ss.snap_at))
check("sewing: where two edges meet, the edge under the pointer", hit(0.203, 0.004) == ("a", 1, 0.0), str(hit(0.203, 0.004)))
check("sewing: the middle of an edge", hit(0.104, 0.004) == ("a", 0, 0.5) and near(ss.snap_at, (0.1, 0, 0)), str(hit(0.104, 0.004)))
h = hit(0.05, 0.008)
check("sewing: the nearest place on a line", h is not None and h[:2] == ("a", 0) and near(ss.snap_at, (0.05, 0, 0), 1e-4), "%s %s" % (h, ss.snap_at))
ss.onMouseEvent({"ui_event": Event(R.Located, 0.196, 0.002)})
check("sewing: the snap is marked", len(ss.guides["snap"].geo.prims()) == 1 and ss.guides["snap"].shown)
for x, y in ((0.196, 0.002), (0.495, 0.198)):        # a's bottom edge at its end 1, b's top edge at its start
    ss.acted = ss.drag_end = 0.0
    ss.onMouseEvent({"ui_event": Event(R.Picked, x, y)})
check("sewing with snapped ends makes the seam", sew.evalParm("seams") == 1 and sew.evalParm("edgea1") == 1 and sew.evalParm("edgeb1") == 7 and sew.evalParm("flip1") == 1
      and not sew.errors(), "seams %d, edges %d %d, flip %d" % (sew.evalParm("seams"), sew.evalParm("edgea1"), sew.evalParm("edgeb1"), sew.evalParm("flip1")))
states = {"reverse": {}, "delete": {}, "check": {}, "snappattern": {}}
ss.onMenuPreOpen({"menu": garment_sew_pick.MENU, "menu_item_states": states})
ss.onMenuAction({"menu_item": "snappattern", "snappattern": False})
check("the sewing menu toggles the pattern's Snap to Pattern", states["snappattern"]["value"] is True and pat.evalParm("snappattern") == 0)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
