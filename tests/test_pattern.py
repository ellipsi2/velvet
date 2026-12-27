"""Headless checks of the pattern edits that the pattern tool (houdini/viewer_states/garment_pattern_edit.py) calls:
Snap to Grid, Move with Arrow Keys, Delete All Curve Points, Change Length, Fix Grid Display, Snap to Pattern, Smart
Guide, Bezier handles (AI Bezier curve, Edit Curvature), and that a Garment Pattern node keeps an edited panel; then
the rest of ladder stage 1's 2D tools: Polygon length and Mirror Creation, Rectangle by size (Lock Ratio), Transform
Pattern box selection / size and rotation handles / pivot / arrow keys / F1, Edit Pattern box selection / F1 /
overlapping points and segments, deleting segments, Split Line, Change Length preview and Lock Curve Points, Edit and
Delete Curve Point from the right mouse button, and Linked Editing (symmetric with sewing, symmetric, instance, apply,
remove, the seams mirrored in the sewing tool).
The pattern tool and the sewing tool (garment_sew_pick.py) are then driven with made-up mouse, key and menu events
and stand-in drawables (hython has no scene viewer); real clicks in an open Houdini are not tested here.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pattern.py   (exit code 1 when a check fails)"""
import copy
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
Hou.ui.answers[:] = [(0, ("300", "off")), 0]                # Change Length window: 300 mm, Keep Start; preview: OK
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
states = {"reverse": {}, "delete": {}, "properties": {}, "checklength": {}, "snappattern": {}}
ss.onMenuPreOpen({"menu": garment_sew_pick.MENU, "menu_item_states": states})
ss.onMenuAction({"menu_item": "snappattern", "snappattern": False})
check("the sewing menu toggles the pattern's Snap to Pattern", states["snappattern"]["value"] is True and pat.evalParm("snappattern") == 0)

# ==== ladder stage 1: the rest of the 2D pattern tools (docs/md_comparison.md rows Polygon .. Linked Editing)
ui = Hou.ui
for nm in ("snapgrid", "snappattern", "smartguide", "fixgrid"):
    pat.parm(nm).set(0)
sew.parm("seams").set(0)
SQ = [(0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2)]                # ids 1-4: edge 1 bottom, 2 right, 3 top, 4 left


def fresh(named, key):
    """The pattern replaced by these panels, nothing selected, the tool of this key."""
    gp.set_panels(pat, named)
    state._load()
    state.sel_pts, state.sel_edges, state.sel_panels, state.pivot, state.cycle, state.hover, state.menu_at = set(), set(), set(), None, None, None, None
    state.placing, state.preview = None, []
    m.key(key)


def stored(panels, key):
    """The pattern replaced by these panels (ids kept), nothing selected, the tool of this key."""
    gp.store(pat, panels, 7)
    state._load()
    state.sel_pts, state.sel_edges, state.sel_panels, state.cycle, state.hover, state.menu_at = set(), set(), set(), None, None, None
    m.key(key)


def panel_of(name):
    return [p for p in gp.load(pat)[0] if p["name"] == name][0]


def right_click(x, y):
    """Move over (x, y), then the right mouse button: the menu opens on what is under the pointer."""
    m.ev(R.Located, x, y)
    state.onMenuPreOpen({"menu": garment_pattern_edit.MENU, "menu_item_states": {}})


def lengths(panel):
    return [gp.edge_length(panel, run) for run, e in gp.edges(panel)]


def is_image(A, B, mirror):
    """B is A mapped point for point through their link (a mirror when `mirror`), handles too.  -> worst error (m)."""
    pairs = A["link"]["pairs"]
    b = {p[3]: p for p in B["pts"]}
    if sorted(pairs.values()) != sorted(b) or len(A["pts"]) != len(B["pts"]):
        return 1.0
    src, dst = [p for p in A["pts"]], [b[pairs[p[3]]] for p in A["pts"]]
    T = gp.fit([p[:2] for p in src], [q[:2] for q in dst], mirror)
    err = max(math.hypot(gp.apply(T, p)[0] - q[0], gp.apply(T, p)[1] - q[1]) for p, q in zip(src, dst))
    for p, q in zip(src, dst):
        for side in (gp.IN, gp.OUT):
            h, g = gp.apply_vec(T, gp.handle(p, side)), gp.handle(q, (gp.OUT if side == gp.IN else gp.IN) if mirror else side)
            if (h is None) != (g is None):
                return 1.0
            if h:
                err = max(err, math.hypot(h[0] - g[0], h[1] - g[1]))
    return err


# ---- pure: dialogs' arithmetic
check("Polygon length: the point that far toward the pointer", near(gp.point_at_length((0, 0), (0.3, 0.4), 0.1), (0.06, 0.08), 1e-12))
half = [[0, 0.4, C, 1], [-0.2, 0.4, C, 2], [-0.2, 0, C, 3], [0, 0, C, 4]]
full = gp.mirror_creation(half, "y")
check("Mirror Creation Y-Axis: both halves, the axis points once", [tuple(map(lambda v: round(v, 9), p[:2])) for p in full]
      == [(0, 0.4), (-0.2, 0.4), (-0.2, 0), (0, 0), (0.2, 0), (0.2, 0.4)], str([p[:2] for p in full]))
full = gp.mirror_creation([[0, 0, C, 1], [0.1, 0.1, C, 2], [0.2, 0.1, C, 3]], "x")
check("Mirror Creation X-Axis", [tuple(round(v, 9) for v in p[:2]) for p in full] == [(0, 0), (0.1, 0.1), (0.2, 0.1), (0.2, -0.1), (0.1, -0.1)])
full = gp.mirror_creation([[0, 0, C, 1], [0.1, 0.1, K, 2, None, (0.05, 0.0)], [0.2, 0, C, 3]], "local")
check("Mirror Creation Local (axis first-last point): a curve point and its handle mirrored", len(full) == 4 and near(full[3][:2], (0.1, -0.1))
      and full[3][2] == K and near(full[3][gp.IN], (0.05, 0.0)) and full[3][gp.OUT] is None, str(full))
check("Lock Ratio: the changed width drives the height", near(gp.rect_size((400, 200), (600, 200), True), (600, 300), 1e-9)
      and near(gp.rect_size((400, 200), (400, 100), True), (200, 100), 1e-9) and gp.rect_size((400, 200), (600, 50), False) == (600, 50))
check("Move by Distance: a changed distance goes along the drag", near(gp.typed_offset(("10.0", "10.0", "0.0"), ("25", "10.0", "0.0"), (0.01, 0)), (0.025, 0), 1e-12))
check("Move by Distance: X and Y", near(gp.typed_offset(("10.0", "10.0", "0.0"), ("10.0", "3", "-4"), (0.01, 0)), (0.003, -0.004), 1e-12)
      and gp.typed_offset(("1", "1", "0"), ("x", "1", "0"), (1, 0)) is None)
sd = lambda req: [round(x, 9) for x in gp.split_distances(0.2, req)]
check("Split into Two Lines: Line 1, Line 2, ratio", sd({"mode": "two", "line1": 0.05}) == [0.05] and sd({"mode": "two", "line2": 0.05}) == [0.15]
      and sd({"mode": "two", "ratio": 0.25}) == [0.05])
check("Split by Length: every 60 mm, a count, reversed", sd({"mode": "length", "seglen": 0.06, "count": 0}) == [0.06, 0.12, 0.18]
      and sd({"mode": "length", "seglen": 0.06, "count": 2}) == [0.06, 0.12] and sd({"mode": "length", "seglen": 0.06, "count": 2, "reverse": True}) == [0.08, 0.14])
check("Uniform Split", sd({"mode": "uniform", "count": 4}) == [0.05, 0.1, 0.15])
check("Split by Length from the center: the pieces about the middle, the rest shared by both ends",
      sd({"mode": "length", "seglen": 0.06, "count": 0, "center": True}) == [0.01, 0.07, 0.13, 0.19]
      and sd({"mode": "length", "seglen": 0.06, "count": 2, "center": True}) == [0.04, 0.1, 0.16])
shown = ("50.0", "150.0", "25.0", "50.0", "2", "off")
check("Split Line window: the field changed is the one used", gp.split_request(shown, ("50.0", "40", "25.0", "50.0", "2", "off"), 0) == {"mode": "two", "line2": 0.04, "reverse": False}
      and gp.split_request(shown, ("50.0", "150.0", "75", "50.0", "2", "off"), 0)["ratio"] == 0.75
      and gp.split_request(shown, shown[:4] + ("3", "on"), 2) == {"mode": "uniform", "count": 3, "reverse": True} and gp.split_request(shown, shown, 3) is None)

# ---- pure: Split Line, Delete segment, Lock Curve Points, maps
pn = {"name": "a", "pts": [[x, y, C, i] for i, (x, y) in enumerate(SQ, 1)]}
ids, nid = gp.split_chain(pn, [1], [0.05, 0.1], C, 10)
check("split a straight edge at 50 and 100 mm", ids == [10, 11] and nid == 12 and [round(L, 9) for L in lengths(pn)][:3] == [0.05, 0.05, 0.1], str(lengths(pn)))
pn = {"name": "a", "pts": [[x, y, C, i] for i, (x, y) in enumerate(SQ, 1)]}
ids, nid = gp.split_chain(pn, [1, 2], gp.split_distances(0.4, {"mode": "uniform", "count": 4}), C, 10)
xy = {p[3]: tuple(round(v, 9) for v in p[:2]) for p in pn["pts"]}
check("two neighbouring edges split as one line (the corner between counts)", len(ids) == 2 and {xy[i] for i in ids} == {(0.1, 0.0), (0.2, 0.1)}, str(xy))
pn = square()[0]
before = [q for k_, r_, e_, l_ in gp.outline(pn) for q in l_]
L0 = gp.edge_length(pn, gp.run_of(pn, 2))
ids, nid = gp.split_chain(pn, [2], [L0 * 0.3], C, 10)
after = [q for k_, r_, e_, l_ in gp.outline(pn) for q in l_]
dev = off(before, after)
first = gp.edge_length(pn, gp.run_of(pn, 2))
check("a curved edge split keeps its shape and the length asked", dev < 1e-3 and abs(first - 0.3 * L0) < 0.01 * L0, "dev %.1e, %.4f of %.4f" % (dev, first, L0))
pn = {"name": "a", "pts": [[x, y, C, i] for i, (x, y) in enumerate(SQ, 1)]}
check("delete a segment: its ends become one corner in its middle", gp.delete_segments(pn, [1]) == (1, 0)
      and [(p[3], round(p[0], 9), round(p[1], 9)) for p in pn["pts"]] == [(2, 0.1, 0.0), (3, 0.2, 0.2), (4, 0.0, 0.2)], str(pn["pts"]))
check("a triangle keeps its segments", gp.delete_segments(pn, [3]) == (0, 1) and len(pn["pts"]) == 3)
pn = square()[0]
run = gp.run_of(pn, 2)
gp.set_length(pn, run, 0.3, "start", keep_curve=True)
xy = {p[3]: p[:2] for p in pn["pts"]}
check("Lock Curve Points: only the end corner moves", abs(gp.edge_length(pn, run) - 0.3) < 1e-6 and xy[5] == [0.25, 0.1] and xy[2] == [0.2, 0]
      and abs(xy[3][0] - 0.2) < 1e-9 and xy[3][1] > 0.2, str(xy))
T = gp.fit([(0, 0), (1, 0), (0, 2)], [(5, 1), (4, 1), (5, 3)], True)
check("fit: a mirror image", max(math.hypot(gp.apply(T, p)[0] - q[0], gp.apply(T, p)[1] - q[1]) for p, q in zip([(0, 0), (1, 0), (0, 2)], [(5, 1), (4, 1), (5, 3)])) < 1e-12)
check("box tests", gp.line_hits_box([(0, 0), (1, 1)], (0.4, 0.4, 0.6, 0.45)) and not gp.line_hits_box([(0, 0), (1, 1)], (0.4, 0.6, 0.5, 0.9)) and not gp.line_hits_box([(0, 0), (1, 0)], (0.4, 0.1, 0.5, 0.2)))

# ---- pure: Linked Editing keeps the partner an image of the edited panel
pl = [{"name": "sleeve_l", "pts": [[x + 0.3, y, C, i] for i, (x, y) in enumerate(SQ, 1)]}]
made, nid = gp.clone(pl, ["sleeve_l"], gp.SYM, (-0.5, 0.1), 5)
A, B = pl
check("clone as symmetric: the other side's name, a mirror image, counter-clockwise", made == ["sleeve_r"] and B["name"] == "sleeve_r" and gp.area(B["pts"]) > 0
      and is_image(A, B, True) < 1e-12 and near(gp.centre(B["pts"]), (-0.5, 0.1), 1e-12), str(B["pts"]))
base = copy.deepcopy(pl)
was = list([p for p in B["pts"] if p[3] == A["link"]["pairs"][3]][0][:2])
A["pts"][2][0] += 0.02; A["pts"][2][1] += 0.03                 # point 3 moved
nid = gp.sync_links(pl, base, nid)
q3 = [p for p in B["pts"] if p[3] == A["link"]["pairs"][3]][0]
check("the mirror partner follows a moved point mirrored", is_image(A, B, True) < 1e-9 and near(q3[:2], (was[0] - 0.02, was[1] + 0.03), 1e-9), "%s %s" % (was, q3))
base = copy.deepcopy(pl)
ids, nid = gp.split_chain(A, [1], [0.05], C, nid)
nid = gp.sync_links(pl, base, nid)
check("a point added is added to the partner", len(B["pts"]) == 5 and is_image(A, B, True) < 1e-9)
base = copy.deepcopy(pl)
A["pts"] = [p for p in A["pts"] if p[3] != ids[0]]
gp.set_handle(A["pts"][0], gp.OUT, (0.03, -0.02))
nid = gp.sync_links(pl, base, nid)
check("a point deleted and a handle set: the same on the partner", len(B["pts"]) == 4 and is_image(A, B, True) < 1e-9)
base = copy.deepcopy(pl)
gp.move_points(pl, {p[3] for p in A["pts"]}, 0.1, 0.0)
bb = copy.deepcopy(B["pts"])
nid = gp.sync_links(pl, base, nid)
check("moving a linked panel as a whole is not followed", B["pts"] == bb)
base = copy.deepcopy(pl)
B["pts"][0][1] -= 0.01
nid = gp.sync_links(pl, base, nid)
check("the partner leads when it is the one edited", is_image(B, A, True) < 1e-9)
check("Remove Linked Editing", gp.unlink(pl, ["sleeve_r"]) == ["sleeve_l", "sleeve_r"] and not A.get("link") and not B.get("link"))

# ---- Polygon (H): Length and Mirror Creation from the menu
fresh([], "h")
m.click(0.0, 0.0)
m.ev(R.Located, 0.1, 0.05)
ui.answers[:] = [lambda shown: (0, ("100", shown[1]))]
m.menu("polylength")
check("Polygon: Length puts the next point 100 mm toward the pointer", len(state.draft) == 2 and near(state.draft[1][:2], (0.1 * 2 / 5 ** 0.5, 0.1 / 5 ** 0.5), 1e-9)
      and ui.asked[-1][0] == "Create Polygon", str(state.draft))
m.key("esc")
m.click(0.0, 0.4)
m.click(-0.2, 0.4)
m.click(-0.2, 0.0)
ui.answers[:] = [(0, ("", "y"))]
m.menu("polylength")
m.click(0.0, 0.0)
m.ev(R.Located, 0.0, 0.0)
check("Mirror Creation: the mirror half is drawn while drawing", state.mirror == "y" and state.guides["preview"].shown
      and {round(pt.position()[0], 6) for pt in state.guides["preview"].geo.points()} >= {0.2}, str([pt.position() for pt in state.guides["preview"].geo.points()]))
m.click(0.0, 0.4)
made = gp.load(pat)[0]
xs = sorted(round(p[0], 6) for p in made[0]["pts"]) if made else []
check("Mirror Creation (Y-Axis): closing makes both halves as one panel", len(made) == 1 and len(made[0]["pts"]) == 6 and xs == [-0.2, -0.2, 0.0, 0.0, 0.2, 0.2]
      and gp.area(made[0]["pts"]) > 0 and not state.draft, str(made))
ui.answers[:] = [(0, ("", "off"))]
m.menu("polylength")

# ---- Rectangle (S): a click opens Create Rectangle (Width, Height, Lock Ratio)
fresh([], "s")
ui.answers[:] = [lambda shown: (0, ("300", shown[1], "on"))]
m.click(0.6, 0.0)
r1 = panel_of("panel1") if gp.load(pat)[0] else None
ui.answers[:] = [lambda shown: (0, (shown[0], "150", "off"))]
m.click(1.0, 0.0)
r2 = [p for p in gp.load(pat)[0] if p["name"] != "panel1"]
size = lambda p: tuple(round(v, 6) for v in (gp.bbox(p["pts"])[2] - gp.bbox(p["pts"])[0], gp.bbox(p["pts"])[3] - gp.bbox(p["pts"])[1]))
check("Rectangle click, Lock Ratio: 300 wide makes it 300 high (shown 500 x 500)", r1 is not None and size(r1) == (0.3, 0.3) and near(r1["pts"][0][:2], (0.6, 0.0)), str(r1))
check("Rectangle click, unlinked: 300 x 150", len(r2) == 1 and size(r2[0]) == (0.3, 0.15) and ui.asked[-1][2][:2] == ("300.0", "300.0"), str(ui.asked[-1]))
m.drag((0.0, 0.5), (0.1, 0.6))
check("Rectangle: a drag still draws", len(gp.load(pat)[0]) == 3)

# ---- Transform Pattern (A): box selection, size and rotation handles, pivot, arrow keys, F1
TWO = [("a", SQ), ("b", [(0.3, 0), (0.5, 0), (0.5, 0.2), (0.3, 0.2)])]
fresh(TWO, "a")
m.drag((-0.05, -0.05), (0.25, 0.25))
check("Transform: a box selects the panels inside it", state.sel_panels == {0} and viewer.undo == 0, str(state.sel_panels))
m.drag((0.25, 0.05), (0.35, 0.1), ctrl=True)
check("Transform: Ctrl+box selects the panels it touches", state.sel_panels == {1}, str(state.sel_panels))
m.drag((0.25, -0.05), (0.45, 0.25))
check("Transform: a panel half in the box is not selected", state.sel_panels == set())
m.click(0.1, 0.1)
m.ev(R.Located, 0.2, 0.2)
check("Transform: the selection box shows 8 size handles and a rotation handle", len(state.guides["xhandles"].geo.points()) == 9
      and state.guides["xbox"].shown and state.hover == ("xhandle", "ne"), str(state.hover))
m.drag((0.2, 0.2), (0.3, 0.25))
a = pts_of(pat, "a")
check("Transform: a corner handle sizes about the opposite corner", near(a[3][:2], (0.3, 0.25)) and near(a[1][:2], (0, 0)) and near(a[2][:2], (0.3, 0))
      and near(pts_of(pat, "b")[5][:2], (0.3, 0)) and viewer.undo == 0, str(a))
m.drag((0.3, 0.25), (0.6, 0.3), shift=True)
a = pts_of(pat, "a")
check("Transform: Shift keeps the ratio", abs((a[3][0] - a[1][0]) / (a[3][1] - a[1][1]) - 1.2) < 1e-5 and a[3][0] > 0.4, str(a[3]))
fresh(TWO, "a")
m.click(0.1, 0.1)
m.drag((0.2, 0.1), (0.3, 0.17))
a = pts_of(pat, "a")
check("Transform: a side handle sizes one way", near(a[3][:2], (0.3, 0.2)) and near(a[2][:2], (0.3, 0)), str(a))
fresh(TWO, "a")
m.click(0.1, 0.1)
rot = state._xbox()["rot"]
m.drag(rot, (-0.025, 0.1))
a = pts_of(pat, "a")
check("Transform: the rotation handle turns about the centre", near(rot, (0.1, 0.225)) and near(a[1][:2], (0.2, 0.0)) and near(a[3][:2], (0.0, 0.2)), str(a))
fresh(TWO, "a")
m.click(0.1, 0.1)
ang = math.radians(90 + 47)
m.drag((0.1, 0.225), (0.1 + 0.1 * math.cos(ang), 0.1 + 0.1 * math.sin(ang)), shift=True)
a = pts_of(pat, "a")
want = gp.apply(gp.rotate_T((0.1, 0.1), math.radians(45)), (0, 0))
check("Transform: Shift turns in 15 degree steps", near(a[1][:2], want), "%s %s" % (a[1][:2], want))
fresh(TWO, "a")
m.click(0.1, 0.1)
m.click(0.1, 0.1)
m.click(0.1, 0.1)
check("Transform: a double click on the pivot puts it to use", state.pivot is not None and near(state.pivot, (0.1, 0.1)) and state.guides["pivoton"].shown)
m.drag((0.1, 0.1), (0.05, 0.05))
check("Transform: the pivot in use is dragged", near(state.pivot, (0.05, 0.05)), str(state.pivot))
m.drag((0.2, 0.2), (0.35, 0.35))
a = pts_of(pat, "a")
check("Transform: sizing goes about the pivot", near(a[1][:2], (-0.05, -0.05)) and near(a[3][:2], (0.35, 0.35)), str(a))
rot = state._xbox()["rot"]
c = (0.05, 0.05)
a0 = math.atan2(rot[1] - c[1], rot[0] - c[0])
m.drag(rot, (c[0] + 0.3 * math.cos(a0 + math.pi / 2), c[1] + 0.3 * math.sin(a0 + math.pi / 2)))
b4 = a
a = pts_of(pat, "a")
check("Transform: rotation goes about the pivot", near(a[1][:2], gp.apply(gp.rotate_T(c, math.pi / 2), b4[1][:2]), 1e-5), "%s" % (a[1][:2],))
m.click(0.6, 0.6)
check("Transform: a click on empty space drops the selection and the pivot", not state.sel_panels and state.pivot is None)
fresh(TWO, "a")
m.click(0.1, 0.1)
m.key("rightarrow")
m.key("shift+uparrow")
a = pts_of(pat, "a")
check("Transform: arrow keys move the panel (Shift: ten times)", near(a[1][:2], (0.001, 0.01)) and near(pts_of(pat, "b")[5][:2], (0.3, 0)), str(a[1]))
ui.answers[:] = [lambda shown: (0, ("25", shown[1], shown[2]))]
m.key("f1")
a = pts_of(pat, "a")
check("Transform: F1 Move by Distance along the last move", ui.asked[-1][2] == ("10.0", "0.0", "10.0") and near(a[1][:2], (0.001, 0.035)), "%s %s" % (ui.asked[-1], a[1]))
ui.answers[:] = [lambda shown: (0, (shown[0], "-1", "-35"))]
m.menu("move")
check("Transform: Move by Distance X and Y", near(pts_of(pat, "a")[1][:2], (0.0, 0.0)))

# ---- Edit Pattern (Z): box selection, F1 during a drag, overlapping points and segments
fresh(TWO, "z")
m.drag((-0.05, -0.05), (0.25, 0.05))
check("Edit Pattern: a box selects the points and segments inside it", state.sel_pts == {1, 2} and state.sel_edges == {1}, "%s %s" % (state.sel_pts, state.sel_edges))
m.drag((0.45, -0.05), (0.55, 0.05), shift=True)
check("Edit Pattern: Shift+box adds", state.sel_pts == {1, 2, 6})
m.click(0.2, 0.2)
m.ev(R.Start, 0.2, 0.2)
m.ev(R.Active, 0.24, 0.2)
ui.answers[:] = [lambda shown: (0, ("30", shown[1], shown[2]))]
m.key("f1")
m.ev(R.Changed, 0.24, 0.2)
check("Edit Pattern: F1 while dragging moves that far along the drag instead", ui.asked[-1][2][0] == "40.0" and near(pts_of(pat, "a")[3][:2], (0.23, 0.2))
      and viewer.undo == 0, "%s %s" % (ui.asked[-1], pts_of(pat, "a")[3]))
ui.answers[:] = [lambda shown: (0, (shown[0], "0", "-10"))]
m.menu("move")
check("Edit Pattern: Move by Distance X and Y", near(pts_of(pat, "a")[3][:2], (0.23, 0.19)))
fresh([("a", SQ), ("c", [(0.2, 0.2), (0.4, 0.2), (0.4, 0.4), (0.2, 0.4)])], "z")
picks = []
for k_ in range(3):
    m.click(0.201, 0.2)
    picks.append(set(state.sel_pts))
check("Edit Pattern: points on each other: each click takes the next", picks == [{3}, {5}, {3}], str(picks))
ui.answers[:] = [(1,)]
m.menu("overlap")
check("Edit Pattern: Select Overlapping lists them", state.sel_pts == {5} and len(ui.asked[-1][1]) == 2, str(ui.asked[-1]))
fresh([("a", SQ), ("d", [(0.2, 0), (0.4, 0), (0.4, 0.2), (0.2, 0.2)])], "z")
picks = []
for k_ in range(2):
    m.click(0.2, 0.1)
    picks.append(set(state.sel_edges))
check("Edit Pattern: segments on each other: each click takes the next", picks == [{2}, {8}], str(picks))

# ---- Delete a segment (Z): the key, the right mouse button, a triangle kept
fresh([("a", SQ)], "z")
m.click(0.1, 0.0)
m.key("delete")
a = panel_of("a")
check("Delete: a selected segment goes, its ends one corner", [(p[3], round(p[0], 6), round(p[1], 6)) for p in a["pts"]] == [(2, 0.1, 0.0), (3, 0.2, 0.2), (4, 0.0, 0.2)], str(a))
fresh([("a", SQ)], "z")
right_click(0.2, 0.1)
check("Delete: the right mouse button selects the segment under it", state.sel_edges == {2})
m.menu("delete")
check("Delete from the menu: the segment goes", sorted(p[3] for p in panel_of("a")["pts"]) == [1, 3, 4] and near(pts_of(pat, "a")[3][:2], (0.2, 0.1)))
fresh([("t", [(0, 0), (0.2, 0), (0.1, 0.2)])], "z")
m.click(0.1, 0.0)
m.key("delete")
check("Delete: a triangle keeps its segment", len(panel_of("t")["pts"]) == 3 and any("kept" in t for t in viewer.said[-2:]), str(viewer.said[-2:]))

# ---- Split Line (X, Z, V)
for answer, want, what in ((lambda s: (0, s), [0.05], "Line 1 to the place right-clicked"), (lambda s: (0, (s[0], s[1], "75") + s[3:]), [0.15], "a ratio"),
                           (lambda s: (0, (s[0], "30") + s[2:]), [0.17], "Line 2"), (lambda s: (1, s[:3] + ("60", "0", "off")), [0.06, 0.12, 0.18], "by length"),
                           (lambda s: (1, s[:3] + ("60", "2", "end")), [0.08, 0.14], "by length, reversed"),
                           (lambda s: (1, s[:3] + ("60", "2", "center")), [0.04, 0.1, 0.16], "by length, from the center"), (lambda s: (2, s[:4] + ("4", "start")), [0.05, 0.1, 0.15], "uniform")):
    fresh([("a", SQ)], "x")
    right_click(0.05, 0.0)
    ui.answers[:] = [answer]
    m.menu("split")
    xs = sorted(round(p[0], 6) for p in panel_of("a")["pts"] if abs(p[1]) < 1e-9 and 1e-6 < p[0] < 0.2 - 1e-6)
    check("Split Line (X): %s" % what, xs == want and ui.asked[-1][2][:3] == ("50.0", "150.0", "25.0") and ui.asked[-1][2][5] == "start" and all(p[2] == C for p in panel_of("a")["pts"]), "%s %s" % (xs, ui.asked[-1][2]))
fresh([("a", SQ)], "z")
m.click(0.1, 0.0)
m.click(0.2, 0.1, shift=True)
state.hover = None
state.onMenuPreOpen({"menu": garment_pattern_edit.MENU, "menu_item_states": {}})
ui.answers[:] = [lambda s: (2, s[:4] + ("4", "off"))]
m.menu("split")
got = sorted((round(p[0], 6), round(p[1], 6)) for p in panel_of("a")["pts"] if p[3] > 4)
check("Split Line (Z): two selected neighbouring segments are one line", got == [(0.1, 0.0), (0.2, 0.1)] and ui.asked[-1][2][1] == "200.0", "%s %s" % (got, ui.asked[-1][2]))
stored(square(), "x")
line = state.lines[0][1][3]
before = [q for k_, r_, e_, l_ in state.lines[0] for q in l_]
right_click(*line[len(line) // 2][:2])
ui.answers[:] = [lambda s: (0, (s[0], s[1], "30") + s[3:])]
L0 = gp.edge_length(panel_of("a"), gp.run_of(panel_of("a"), 2))
m.menu("split")
a = panel_of("a")
after = [q for k_, r_, e_, l_ in gp.outline(a) for q in l_]
check("Split Line of a curved segment keeps the line", off(before, after) < 1e-3 and abs(gp.edge_length(a, gp.run_of(a, 2)) - 0.3 * L0) < 0.01 * L0,
      "dev %.1e" % off(before, after))
fresh([("a", SQ)], "v")
right_click(0.1, 0.0)
ui.answers[:] = [lambda s: (2, s[:4] + ("3", "off"))]
m.menu("split")
a = panel_of("a")
new = [p for p in a["pts"] if p[3] > 4]
check("Split Line (V): curve points, the segment stays one edge", len(new) == 2 and all(p[2] == K for p in new) and len(gp.edges(a)) == 4
      and sorted(round(p[0], 6) for p in new) == [round(0.2 / 3, 6), round(0.4 / 3, 6)] and state.sel_pts == {p[3] for p in new}, str(new))

# ---- Change Length: the preview, Lock Curve Points
stored(square(), "z")
state.sel_edges, state.sel_pts = {2}, {2, 5, 3}
seen = {}


def look(text, answer):
    def at(shown):
        g = state.guides["preview"].geo
        prims = g.prims()
        seg = [pt.position() for pt in prims[1].points()] if len(prims) > 1 else []
        seen[answer] = (state.guides["preview"].shown, sum((b - a).length() for a, b in zip(seg, seg[1:])), pts_of(pat, "a")[3][:2])
        return answer
    return at


ui.answers[:] = [(0, ("300", "on")), look("300", 1), (0, ("250", "on")), look("250", 0)]
m.menu("length")
a = pts_of(pat, "a")
run = gp.run_of(panel_of("a"), 2)
check("Change Length: the new segment is drawn before it is applied", seen.get(1, (0,))[0] and abs(seen[1][1] - 0.3) < 0.005 and near(seen[1][2], (0.2, 0.2)), str(seen))
check("Change Length: Change goes back, OK applies with Lock Curve Points", abs(gp.edge_length(panel_of("a"), run) - 0.25) < 1e-5 and near(a[5][:2], (0.25, 0.1))
      and near(a[2][:2], (0.2, 0)) and not state.guides["preview"].shown and state.keep_curve, "%s" % a)
stored(square(), "z")
state.sel_edges, state.sel_pts = {2}, {2, 5, 3}
ui.answers[:] = [(0, ("250", "off")), 2]
m.menu("length")
check("Change Length: Cancel in the preview leaves the segment", near(pts_of(pat, "a")[3][:2], (0.2, 0.2)) and not state.guides["preview"].shown)

# ---- Edit Curve Point (V): several curve points, arrows, F1; Delete Curve Point from the right mouse button
stored(square(), "v")
m.click(0.25, 0.1)
m.click(0.1, 0.25, shift=True)
check("Edit Curve Point: Shift+click selects several curve points", state.sel_pts == {5, 6})
m.drag((0.25, 0.1), (0.26, 0.12))
a = pts_of(pat, "a")
check("Edit Curve Point: they move together", near(a[5][:2], (0.26, 0.12)) and near(a[6][:2], (0.11, 0.27)) and near(a[3][:2], (0.2, 0.2)), str(a))
m.key("uparrow")
m.key("shift+leftarrow")
a = pts_of(pat, "a")
check("Edit Curve Point: arrow keys (Shift: ten times)", near(a[5][:2], (0.25, 0.121)) and near(a[6][:2], (0.1, 0.271)), str(a))
ui.answers[:] = [lambda s: (0, (s[0], "5", "0"))]
m.key("f1")
check("Edit Curve Point: F1 moves them by X and Y", near(pts_of(pat, "a")[5][:2], (0.255, 0.121)) and near(pts_of(pat, "a")[6][:2], (0.105, 0.271)))
m.click(0.5, 0.5)
m.drag((0.3, 0.02), (0.22, 0.15))
check("Edit Curve Point: a box takes the curve points in it", state.sel_pts == {5}, str(state.sel_pts))
right_click(0.105, 0.271)
check("Delete Curve Point: the right mouse button selects the curve point", state.sel_pts == {6})
m.menu("delete")
check("Delete Curve Point: Delete from the menu", 6 not in pts_of(pat, "a") and len(pts_of(pat, "a")) == 5)
stored(square(), "z")
line = state.lines[0][1][3]
right_click(*line[5][:2])
check("Delete All Curve Points: the right mouse button selects the segment under it", state.sel_edges == {2})
m.menu("flatten")
a = panel_of("a")
check("Delete All Curve Points from a right click on the segment", 5 not in [p[3] for p in a["pts"]] and len(gp.outline(a)[1][3]) == 2)

# ---- Linked Editing: Clone as Symmetric (with Sewing), edits on both, the seams mirrored
fresh([("front_l", [(0, 0), (0.2, 0), (0.2, 0.3), (0, 0.3)]), ("sleeve_l", [(0.3, 0), (0.5, 0), (0.5, 0.15), (0.3, 0.15)])], "a")
sew.parm("seams").set(1)
sew.parm("panela1").set("front_l"); sew.parm("panelb1").set("sleeve_l")
sew.parm("edgea1").set(2); sew.parm("edgeb1").set(8); sew.parm("flip1").set(1)   # front's right side and the sleeve's left side
m.click(0.1, 0.1)
m.click(0.4, 0.1, shift=True)
m.menu("clonesymsew")
m.ev(R.Located, -0.4, 0.1)
check("Clone: the clone follows the pointer before it is placed", state.placing is not None and state.guides["preview"].shown
      and min(pt.position()[0] for pt in state.guides["preview"].geo.points()) < -0.5)
m.click(-0.4, 0.1)
ps = {p["name"]: p for p in gp.load(pat)[0]}
F, Fr, S_, Sr = ps.get("front_l"), ps.get("front_r"), ps.get("sleeve_l"), ps.get("sleeve_r")
check("Clone as Symmetric (with Sewing): mirrored, linked panels named for the other side", Fr is not None and Sr is not None
      and Fr["link"] == {"to": "front_l", "kind": gp.SYM_SEW, "pairs": Fr["link"]["pairs"]} and is_image(F, Fr, True) < 1e-6 and is_image(S_, Sr, True) < 1e-6
      and near(gp.centre(Fr["pts"] + Sr["pts"]), (-0.4, 0.1), 1e-6), str(sorted(ps)))
check("Clone with Sewing: the seam is mirrored onto the clones", sew.evalParm("seams") == 2 and sew.evalParm("edgea2") == F["link"]["pairs"][3]
      and sew.evalParm("edgeb2") == S_["link"]["pairs"][5] and sew.evalParm("flip2") == 1 and sew.evalParm("panela2") == "front_r",
      "seams %d: %d %d" % (sew.evalParm("seams"), sew.evalParm("edgea2"), sew.evalParm("edgeb2")))
sg = sew.geometry()
check("Garment Sew sews both seams", not sew.errors() and sg.attribValue("numseams") == 2, "%s %s" % (sew.errors(), sew.warnings()))
m.key("z")
m.click(0.2, 0.3)
m.drag((0.2, 0.3), (0.22, 0.33))
ps = {p["name"]: p for p in gp.load(pat)[0]}
q3 = {p[3]: p for p in ps["front_r"]["pts"]}[ps["front_l"]["link"]["pairs"][3]]
check("Linked Editing: a point moved on one side moves mirrored on the other", is_image(ps["front_l"], ps["front_r"], True) < 1e-5
      and near(q3[:2], ({p[3]: p for p in Fr["pts"]}[q3[3]][0] - 0.02, {p[3]: p for p in Fr["pts"]}[q3[3]][1] + 0.03), 1e-5) and viewer.undo == 0, str(q3))
m.key("x")
m.click(0.1, 0.0)
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Linked Editing: Add Point on one side adds it on the other", len(ps["front_l"]["pts"]) == 5 and len(ps["front_r"]["pts"]) == 5 and is_image(ps["front_l"], ps["front_r"], True) < 1e-5)
m.key("z")
m.click(0.1, 0.0)
m.key("delete")
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Linked Editing: a point deleted on one side goes on the other", len(ps["front_r"]["pts"]) == 4 and is_image(ps["front_l"], ps["front_r"], True) < 1e-5)
cp = copy.deepcopy(gp.load(pat)[0])
was = copy.deepcopy(cp)
seg = {p["name"]: p for p in cp}["front_l"]
gp.delete_segments(seg, [gp.edges(seg)[0][1]])
gp.sync_links(cp, was, 1000)
cp = {p["name"]: p for p in cp}
check("Linked Editing: a segment deleted on one side goes on the other (the save's sync_links)", len(cp["front_l"]["pts"]) == 3
      and len(cp["front_r"]["pts"]) == 3 and is_image(cp["front_l"], cp["front_r"], True) < 1e-5)
m.key("c")
m.drag((0.1, 0.0), (0.1, -0.03))
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Linked Editing: Bezier handles of Edit Curvature are mirrored", any(gp.handle(p, gp.OUT) for p in ps["front_r"]["pts"]) and is_image(ps["front_l"], ps["front_r"], True) < 1e-5)
m.key("z")
state.sel_edges, state.sel_pts = {4}, {4, 1}
ui.answers[:] = [(0, ("250", "off")), 0]
m.menu("length")
ps = {p["name"]: p for p in gp.load(pat)[0]}
mirror_run = gp.run_of(ps["front_r"], ps["front_l"]["link"]["pairs"][1])
check("Linked Editing: Change Length is made on the other side", abs(gp.edge_length(ps["front_r"], mirror_run) - 0.25) < 1e-4
      and is_image(ps["front_l"], ps["front_r"], True) < 1e-5, "%.4f" % gp.edge_length(ps["front_r"], mirror_run))
ui.answers[:] = [lambda s: (2, s[:4] + ("2", "off"))]
right_click(*gp.along(gp.outline(ps["sleeve_l"])[2][3], 0.5))
m.menu("split")
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Linked Editing: Split Line on one side splits the other", len(ps["sleeve_r"]["pts"]) == 5 and is_image(ps["sleeve_l"], ps["sleeve_r"], True) < 1e-5)
fr = copy.deepcopy(ps["front_r"]["pts"])
m.key("a")
m.click(0.1, 0.15)
m.drag((0.1, 0.15), (0.15, 0.2))
check("Linked Editing: moving a panel does not move its partner", gp.load(pat)[0][[p["name"] for p in gp.load(pat)[0]].index("front_r")]["pts"] == fr)
m.key("z")
q = ps["front_r"]["pts"][0]
m.click(q[0], q[1])
m.drag((q[0], q[1]), (q[0] - 0.01, q[1]))
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Linked Editing: an edit of the clone is made on the original", is_image(ps["front_r"], ps["front_l"], True) < 1e-5)

# the sewing tool: a new seam on a linked panel gets its mirror image, deleting one deletes both
garment_sew_pick.hou = Hou()
ss = garment_sew_pick.State(garment_sew_pick.NAME, Viewer())
ss.node, ss.tool = sew, "sew"
ss._refresh()
ps = {p["name"]: p for p in gp.load(pat)[0]}
top_f = [l for k_, r_, e_, l in gp.outline(ps["front_l"]) if e_ == 4][0]     # front's left side
cuff = [l for k_, r_, e_, l in gp.outline(ps["sleeve_l"]) if e_ == 5][0]     # the sleeve's bottom
for line in (top_f, cuff):
    ss.acted = ss.drag_end = 0.0
    x, y = gp.along(line, 0.3)
    ss.onMouseEvent({"ui_event": Event(R.Picked, x, y)})
rows = gp.seam_rows(sew)
check("Segment Sewing on a linked panel adds the mirror seam", len(rows) == 4 and {rows[2]["a"], rows[2]["b"]} == {4, 5}
      and {rows[3]["a"], rows[3]["b"]} == {ps["front_l"]["link"]["pairs"][1], ps["sleeve_l"]["link"]["pairs"][6]}, str([(r["a"], r["b"]) for r in rows]))
ss._refresh()
ss.selected = 2
ss._delete()
check("Deleting a seam deletes its mirror image", sew.evalParm("seams") == 2, str([(r["a"], r["b"]) for r in gp.seam_rows(sew)]))
sew.parm("seams").set(0)

# Apply Linked Editing to existing panels; instances; Remove Linked Editing
P = [(0, 0), (0.2, 0), (0.25, 0.2), (0, 0.15)]
fresh([("p", P), ("q", [(1 - x, y) for x, y in P]), ("r", [(0, 1), (0.2, 1), (0.2, 1.2), (0.1, 1.3), (0, 1.2)]), ("s", [(x + 2, y) for x, y in P])], "a")
m.click(0.1, 0.05)
m.click(0.9, 0.05, shift=True)
m.menu("linksym")
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Apply Linked Editing (Symmetric): two mirror-image panels are linked", (ps["p"].get("link") or {}).get("to") == "q" and is_image(ps["p"], ps["q"], True) < 1e-6)
m.click(5.0, 5.0)
m.click(0.1, 0.05)
m.click(0.1, 1.1, shift=True)
m.menu("linksym")
check("Apply Linked Editing refuses panels that are not mirror images", not panel_of("r").get("link") and any("Not linked" in t for t in viewer.said[-2:]))
m.click(5.0, 5.0)
m.click(0.1, 0.05)
m.click(2.1, 0.05, shift=True)
m.menu("linkinst")
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Apply Linked Editing (Instance): the copy is linked, the old link removed", (ps["p"].get("link") or {}).get("to") == "s" and not ps["q"].get("link")
      and is_image(ps["p"], ps["s"], False) < 1e-6)
m.key("z")
m.click(0.25, 0.2)
m.drag((0.25, 0.2), (0.27, 0.25))
sid = panel_of("p")["link"]["pairs"][3]
check("Linked Editing (Instance): the copy follows without a mirror", near(pts_of(pat, "s")[sid][:2], (2.27, 0.25), 1e-5), str(pts_of(pat, "s")))
m.key("a")
m.click(0.1, 0.05)
m.menu("unlink")
m.key("z")
m.click(0.27, 0.25)
m.drag((0.27, 0.25), (0.3, 0.3))
check("Remove Linked Editing: the copy no longer follows", not panel_of("p").get("link") and not panel_of("s").get("link") and near(pts_of(pat, "s")[sid][:2], (2.27, 0.25), 1e-5))
m.key("a")
m.click(0.1, 0.05)
m.menu("cloneinst")
m.click(0.5, -1.0)
ps = {p["name"]: p for p in gp.load(pat)[0]}
check("Clone as Instance: a linked copy, not mirrored", "p1" in ps and ps["p1"]["link"]["kind"] == gp.INSTANCE and is_image(ps["p"], ps["p1"], False) < 1e-6
      and near(gp.centre(ps["p1"]["pts"]), (0.5, -1.0), 1e-6), str(sorted(ps)))
m.menu("clonesym")
m.key("esc")
check("Esc cancels a clone", state.placing is None and len(gp.load(pat)[0]) == 5)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
