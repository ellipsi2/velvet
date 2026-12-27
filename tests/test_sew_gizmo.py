"""Headless checks of ladder stage 1's sewing-line and 3D tools (docs/md_comparison.md rows Select/Move Sewing Lines,
Move/Rotate Pattern with Gizmo, Unified / Divided Gizmo, Gizmo Axis Setting, Modify Gizmo Scale, Select/Move (3D),
Quick Pinch / Advanced Pinch with Soft Selection):

  sewing   the sewing tool (garment_sew_pick.py, Edit Sewing) with made-up events: overlapping seams taken one per
           click and from the Select Overlapping Sewing list, Shift+click, box selection, Reverse of several seams,
           a half of a seam dragged onto another edge (direction and notch kept, Garment Mesh sews the new edge) with
           its mirror seam of Linked Editing with Sewing following, a drop on a sewn edge refused, one undo step.
  gizmo    the 3D tool (garment_shape_drag.py) with the simulation off on the stage-1 T-shirt on the reference
           avatar's skin (drape_util.SKIN; skipped without its FBX): panel selection, arrow / square / ring drags of
           the Unified gizmo in World, Local and Screen axes, Divided Q / W / E, gizmo scale (+ - = and the menu) in
           the drawn size and the pick radius; each move stored in Garment Arrange as Direct Positioning and made on
           the kept (draped) shape, one undo step.
  pinch    the falloff shapes; pinch() on a draped garment (surface vs straight distance, selected panels only,
           Quick); the 3D tool's pinch with the simulation on (a stand-in session: what it sends); and the cloth
           solver (garment_link.py --trace) given those grabs: straight distance pulls the layer behind, along the
           surface not; selected panels only leaves the sewn panel to the simulation; strength and falloff set how far
           and how hard the points are pulled (kinematic count per frame from the solver's trace).
  symmetric  Symmetric Pinch (Ctrl+Q) on the T-shirt with its sleeves linked as symmetric: a press on the left sleeve
           grabs the right sleeve's mirror-image points (pattern) with the same weights, the drag goes to them
           mirrored in the avatar's plane; Ctrl+Q and the menu turn it off and on; the solver holds both sleeves
           where the pinch pulls them.

Real clicks, keys and the drawn gizmo in an open Houdini are not tested here: the states get made-up events, their
drawables are stand-ins, the viewport is an orthographic stand-in camera (1000 pixels a metre).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_sew_gizmo.py   (exit code 1 when a check fails)"""
import math, os, re, sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_pattern as gp
import garment_arrange as ga
import garment_shape as gs
import garment_link as gl
import garment_gizmo as gz
import drape_util as du

failed = []
R_ = hou.uiEventReason


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


# ---- stand-ins for the scene viewer (hython has none)
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown = hou.Geometry(), False

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, *args):
        pass

    def show(self, on):
        self.shown = on

    def draw(self, handle):
        pass


class UI(object):
    def __init__(self):
        self.answers, self.asked = [], []

    def selectFromList(self, choices, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(choices)))
        return self.answers.pop(0)

    def paneTabs(self):
        return []

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable
    ui = UI()

    def __getattr__(self, name):
        return getattr(hou, name)


class Camera(object):
    """An orthographic view turned `yaw` degrees about Y from the front view, 1000 pixels a metre."""
    def __init__(self, yaw=0.0):
        a = math.radians(yaw)
        self.right, self.up, self.back = np.array([math.cos(a), 0, -math.sin(a)]), np.array([0.0, 1, 0]), np.array([math.sin(a), 0, math.cos(a)])
        self.s = 1000.0

    def mapToScreen(self, p):
        p = np.array(p, dtype=float)
        return hou.Vector2(float(p @ self.right * self.s), float(p @ self.up * self.s))

    def mapToWorld(self, x, y):
        return hou.Vector3(*(-self.back)), hou.Vector3(*(self.right * x / self.s + self.up * y / self.s + self.back * 5))

    def screen(self, p):
        """Screen position (metres, x right y up) of world point p."""
        p = np.asarray(p, dtype=float)
        return float(p @ self.right), float(p @ self.up)

    def size(self):
        return (0, 0, 800, 600)

    def type(self):
        return hou.geometryViewportType.Front

    def draw(self):
        pass


class Viewer(object):
    def __init__(self, cam=None):
        self.vp, self.said = cam or Camera(), []

    def curViewport(self):
        return self.vp

    def flashMessage(self, icon, text, seconds):
        self.said.append(text)

    def setPromptMessage(self, text):
        self.said.append(text)

    def name(self):
        return "viewer"


class Device(object):
    def __init__(self, shift=False, key=""):
        self.shift, self.key = shift, key

    def keyString(self):
        return self.key

    def isShiftKey(self):
        return self.shift


class Event(object):
    """A pointer at screen position (x, y) (metres) of the viewer's camera, or a key."""
    def __init__(self, cam, reason, x=0.0, y=0.0, shift=False, key=""):
        self.cam, self.r, self.xy, self.dev = cam, reason, (x, y), Device(shift, key)

    def reason(self):
        return self.r

    def ray(self):
        o = self.cam.right * self.xy[0] + self.cam.up * self.xy[1] + self.cam.back * 5
        return hou.Vector3(*o), hou.Vector3(*(-self.cam.back))

    def device(self):
        return self.dev


class Driver(object):
    def __init__(self, state, viewer):
        self.s, self.v = state, viewer

    def ev(self, reason, x, y, shift=False):
        if reason in (R_.Start, R_.Picked):
            self.s.acted = self.s.drag_end = 0.0
        return self.s.onMouseEvent({"ui_event": Event(self.v.vp, reason, x, y, shift)})

    def click(self, x, y, shift=False):
        return self.ev(R_.Picked, x, y, shift)

    def drag(self, a, b, shift=False, steps=2):
        self.ev(R_.Start, a[0], a[1], shift)
        for k in range(1, steps + 1):
            f = k / float(steps)
            self.ev(R_.Active, a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), shift)
        self.ev(R_.Changed, b[0], b[1], shift)

    def key(self, k):
        return self.s.onKeyEvent({"ui_event": Event(self.v.vp, R_.Located, key=k)})

    def menu(self, item, **kw):
        kw["menu_item"] = item
        self.s.onMenuAction(kw)


gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here

# ==== Select/Move Sewing Lines (Edit Sewing)
print("== sewing lines")
import garment_sew_pick
garment_sew_pick.hou = Hou()
obj = hou.node("/obj").createNode("geo", "sewing")
pat = obj.createNode("garment_pattern")
gp.set_panels(pat, [("front_l", [(0, 0), (0.2, 0), (0.2, 0.3), (0, 0.3)]), ("sleeve_l", [(0.3, 0), (0.5, 0), (0.5, 0.15), (0.3, 0.15)]),
                    ("x", [(1.0, 0), (1.2, 0), (1.2, 0.2), (1.0, 0.2)]), ("y", [(1.0, 0.2), (1.2, 0.2), (1.2, 0.4), (1.0, 0.4)])])
panels, nextid = gp.load(pat)
_, nextid = gp.clone(panels, ["front_l", "sleeve_l"], gp.SYM_SEW, (-0.5, 0.15), nextid)
gp.store(pat, panels, nextid)
sew = obj.createNode("garment_sew"); sew.setInput(0, pat)
mesh = obj.createNode("garment_mesh"); mesh.setInput(0, sew)
# edge ids: an edge has the id of its first corner.  front_l 1-4 (2 right, 3 top), sleeve_l 5-8 (8 left), x 9-12 (9 bottom,
# 11 top), y 13-16 (13 bottom, 15 top)
for i, (a, b, pa, pb, flip) in enumerate([(2, 8, "front_l", "sleeve_l", 1)], 1):
    sew.parm("seams").set(i)
    sew.parm("edgea%d" % i).set(a); sew.parm("edgeb%d" % i).set(b); sew.parm("flip%d" % i).set(flip)
    sew.parm("panela%d" % i).set(pa); sew.parm("panelb%d" % i).set(pb)
gp.mirror_seams(sew, gp.load(pat)[0])                 # seam 2: the mirror image on front_r / sleeve_r
for a, b, pa, pb in ((11, 15, "x", "y"), (13, 9, "y", "x")):
    n = sew.evalParm("seams") + 1
    sew.parm("seams").set(n)
    sew.parm("edgea%d" % n).set(a); sew.parm("edgeb%d" % n).set(b); sew.parm("panela%d" % n).set(pa); sew.parm("panelb%d" % n).set(pb)
check("seams of the sewing test", sew.evalParm("seams") == 4 and not sew.errors() and sew.geometry().attribValue("numseams") == 4,
      "%d seams, %s" % (sew.evalParm("seams"), sew.errors()))
sv = Viewer()
ss = garment_sew_pick.State(garment_sew_pick.NAME, sv)
ss.node, ss.tool = sew, "sew"
ss._refresh()
m = Driver(ss, sv)
ss.onKeyEvent({"ui_event": Event(sv.vp, R_.Located, key="b")})
check("B: Edit Sewing", ss.tool == "edit")
m.click(1.1, 0.2)                                     # x's top and y's bottom lie on each other: seams 3 and 4
first = ss._chosen()
m.click(1.1, 0.2)
second = ss._chosen()
m.click(1.1, 0.2)
third = ss._chosen()
check("overlapping seams: each click at the same place takes the next", first == {2} and second == {3} and third == {2}
      and any("2 seams lie here" in t for t in sv.said[-3:]), "%s %s %s" % (first, second, third))
Hou.ui.answers[:] = [(1,)]
ss.onMenuAction({"menu_item": "overlap"})
check("Select Overlapping Sewing lists the seams there and selects the one chosen", ss._chosen() == {3} and len(Hou.ui.asked[-1][1]) == 2
      and Hou.ui.asked[-1][0] == "Select Overlapping Sewing", str(Hou.ui.asked[-1:]))
m.click(0.2, 0.15, shift=True)
check("Shift+click adds a seam", ss._chosen() == {0, 3}, str(ss._chosen()))
m.click(0.2, 0.15, shift=True)
check("Shift+click on a selected seam removes it", ss._chosen() == {3}, str(ss._chosen()))
m.drag((-0.05, -0.05), (0.55, 0.35))
check("box selection: the seams with a half inside", ss._chosen() == {0}, str(ss._chosen()))
lo = min(p[0] for pn in gp.load(pat)[0] if pn["name"] in ("front_r", "sleeve_r") for p in pn["pts"])
m.drag((lo - 0.05, -0.05), (-0.1, 0.35), shift=True)
check("Shift+box adds", ss._chosen() == {0, 1}, str(ss._chosen()))
check("box selection draws the selected halves and their links", len(ss.guides["selected"].geo.prims()) == 4 and len(ss.guides["link"].geo.prims()) == 4)
m.drag((0.95, -0.05), (1.25, 0.45))
check("box over the overlapping panels", ss._chosen() == {2, 3}, str(ss._chosen()))
flips = [sew.evalParm("flip%d" % i) for i in (3, 4)]
ss.onKeyEvent({"ui_event": Event(sv.vp, R_.Located, key="ctrl+b")})
check("Ctrl+B reverses every selected seam", [sew.evalParm("flip%d" % i) for i in (3, 4)] == [1 - f for f in flips] and not sew.errors())
ss.onKeyEvent({"ui_event": Event(sv.vp, R_.Located, key="ctrl+b")})

# drag a half: seam 1's front_l half (right side, edge 2) onto front_l's top (edge 3)
rows0 = gp.seam_rows(sew)
ends0 = ss.seams[0]["ends"]
groups0 = (mesh.geometry().attribValue("seam0_a"), mesh.geometry().attribValue("seam1_a"), mesh.geometry().attribValue("seam1_b"))
pl = gp.load(pat)[0]
mirror_top = gp.mirror_edge(pl, 3)
m.ev(R_.Start, 0.2, 0.15)
m.ev(R_.Active, 0.15, 0.25)
m.ev(R_.Active, 0.1, 0.3)
over = ss.drag is not None and ss.drag["target"] is not None and len(ss.guides["target"].geo.prims()) == 1
m.ev(R_.Changed, 0.1, 0.3)
rows = gp.seam_rows(sew)
check("drag a half of a seam: the free edge under the pointer is shown", over)
check("the half moves to that edge, the other half and the direction stay", rows[0]["a"] == 3 and rows[0]["b"] == 8 and rows[0]["flip"] == rows0[0]["flip"]
      and rows[0]["panela"] == "front_l", str(rows[0]))
check("the notch stays at the same end of the half", ss.seams[0]["ends"] == ends0, "%s -> %s" % (ends0, ss.seams[0]["ends"]))
k = [rows0[1]["a"], rows0[1]["b"]].index(gp.mirror_edge(pl, 2)[0])
check("Linked Editing with Sewing: the mirror seam's half moves to the mirror image of the new edge",
      mirror_top is not None and rows[1]["ab"[k]] == mirror_top[0] and rows[1]["ab"[1 - k]] == rows0[1]["ab"[1 - k]] and rows[1]["flip"] == rows0[1]["flip"]
      and sew.evalParm("seams") == 4, "mirror %s -> %s (mirror of edge 3: %s)" % ((rows0[1]["a"], rows0[1]["b"]), (rows[1]["a"], rows[1]["b"]), mirror_top))
g = mesh.geometry()
check("Garment Mesh sews the new edges", not sew.errors() and g.attribValue("numseams") == 4 and g.attribValue("seam0_a") == "front_l_e2"
      and groups0[0] == "front_l_e1" and (g.attribValue("seam1_a"), g.attribValue("seam1_b")) != groups0[1:],
      "seam0_a %s -> %s, seam1 %s -> %s" % (groups0[0], g.attribValue("seam0_a"), groups0[1:], (g.attribValue("seam1_a"), g.attribValue("seam1_b"))))
hou.undos.performUndo()
check("one undo step puts both seams back", [(r["a"], r["b"]) for r in gp.seam_rows(sew)] == [(r["a"], r["b"]) for r in rows0])
ss._refresh()
m.drag((0.2, 0.15), (1.1, 0.0))                       # onto x's bottom, which is sewn
check("a drop on a sewn edge is refused", [(r["a"], r["b"]) for r in gp.seam_rows(sew)] == [(r["a"], r["b"]) for r in rows0]
      and any("Edge taken" in t for t in sv.said[-3:]), str(sv.said[-2:]))
ss.selected, ss.multi = None, set()
m.click(1.1, 0.2)
m.click(1.1, 0.2, shift=True)                         # the overlapping one added
ss.onKeyEvent({"ui_event": Event(sv.vp, R_.Located, key="del")})
check("Del deletes every selected seam", sew.evalParm("seams") == 2 and [(r["a"], r["b"]) for r in gp.seam_rows(sew)] == [(r["a"], r["b"]) for r in rows0[:2]],
      str([(r["a"], r["b"]) for r in gp.seam_rows(sew)]))

# ==== the 3D tool with the simulation off: selection and the gizmo
import garment_shape_drag
garment_shape_drag.hou = Hou()
if not os.path.exists(du.AVATAR):
    print("== gizmo: skipped, no avatar at %s" % du.AVATAR)
else:
    print("== gizmo")
    t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    sim, arr = hou.node(t["shape"]), hou.node(t["placed"])
    check("Garment Sim has the pinch and gizmo parameters", all(sim.parm(n) is not None for n in (
        "pinchmode", "grabradius", "falloff", "pinchstrength", "pinchdist", "pinchselectedonly", "gizmomode", "gizmotool", "gizmoaxis", "gizmoscale", "selectmove")))
    check("Garment Sim finds its Garment Arrange", gs.arrange_of(sim) is not None and gs.arrange_of(sim).path() == arr.path())
    arrP0 = np.array(sim.node("cloth_triangles").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    kept = hou.Geometry()
    kept.merge(sim.node("start_from_last").geometry())
    keptP0 = arrP0 + (0.0, -0.05, 0.01)               # a made-up drape: the arrangement moved 5 cm
    kept.setPointFloatAttribValuesFromString("P", keptP0.astype(np.float32).tobytes(), hou.numericData.Float32)
    sim.parm("shape_kept").set(kept)
    patch = np.array(sim.geometry().pointStringAttribValues("patch"))
    front = np.flatnonzero(patch == "front")
    rest = np.flatnonzero(patch != "front")
    simP = lambda: np.array(sim.geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    arrP = lambda: np.array(sim.node("cloth_triangles").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    check("the garment shows the kept shape", np.allclose(simP(), keptP0, atol=1e-5))

    cam = Camera()
    gv = Viewer(cam)
    st = garment_shape_drag.State(garment_shape_drag.NAME, gv)
    st.onEnter({"node": sim})
    gm = Driver(st, gv)
    check("simulation off: the tool selects", not st._simulating() and any("Click a panel" in s for s in gv.said[-2:]))
    pv = lambda: (simP()[front].min(axis=0) + simP()[front].max(axis=0)) / 2

    def pick_front(shift=False):
        """A click on the front panel well away from the gizmo (14 cm below the panel's middle)."""
        gm.click(*cam.screen(pv() + (0.03, -0.14, 0.0)), shift=shift)

    pick_front()
    check("click selects a panel", st.selected == ["front"], str(st.selected))
    gm.click(*cam.screen(simP()[np.flatnonzero(patch == "sleeve_l")].mean(axis=0)), shift=True)
    check("Shift+click adds a panel", st.selected == ["front", "sleeve_l"], str(st.selected))
    pick_front()
    check("click alone selects one again", st.selected == ["front"])

    def drawn(key):
        g = st.draw[key].geo
        return [np.array([v.point().position() for v in p.vertices()]) for p in g.prims()]

    def L():
        return gz.length(sim.evalParm("gizmoscale"), 1000.0)

    pivot = pv()
    a0 = drawn("g0")
    tip = max(float((q - pivot) @ (1, 0, 0)) for line in a0 for q in line)
    check("Unified Gizmo: arrow and ring per axis, three squares", [len(drawn(k)) for k in ("g0", "g1", "g2", "gp")] == [2, 2, 2, 3],
          str([len(drawn(k)) for k in ("g0", "g1", "g2", "gp")]))
    check("gizmo at the selection's centre, 100 pixels at scale 1", abs(tip - 0.1) < 1e-6, "arrow tip %.4f m from the pivot" % tip)

    def gizmo_drag(a, b, steps=2):
        before_arr, before_kept = arrP(), simP()
        gm.drag(cam.screen(a), cam.screen(b), steps=steps)
        return before_arr, before_kept

    def moved_by(before, after, R, tv, pivot, sel):
        return np.abs(after[sel] - gs.rigid(before[sel], R, tv, pivot)).max()

    # World: X arrow
    ba, bk = gizmo_drag(pivot + 0.6 * L() * np.array([1, 0, 0]), pivot + 0.6 * L() * np.array([1, 0, 0]) + (0.05, 0.03, 0))
    i = ga.row_of(arr, "front")
    e1, e2 = moved_by(ba, arrP(), np.eye(3), (0.05, 0, 0), pivot, front), moved_by(bk, simP(), np.eye(3), (0.05, 0, 0), pivot, front)
    check("World X arrow: the panel moves along X only (the pointer's Y part is dropped)", e1 < 1e-5 and e2 < 1e-5, "arrangement off %.1e, draped off %.1e" % (e1, e2))
    check("the move is stored as Direct Positioning in Garment Arrange", i is not None and arr.evalParm("direct%d" % i) == 1)
    check("the rest of the garment stays", np.allclose(arrP()[rest], ba[rest], atol=1e-6) and np.allclose(simP()[rest], bk[rest], atol=1e-6))
    hou.undos.performUndo()
    check("one undo step: arrangement and draped shape back", np.allclose(arrP(), ba, atol=1e-6) and np.allclose(simP(), bk, atol=1e-6))
    st.cache = None
    # World: the XY square
    pivot = pv()
    corner = pivot + 0.35 * L() * np.array([1, 1, 0])
    ba, bk = gizmo_drag(corner, corner + (-0.02, 0.04, 0))
    e1, e2 = moved_by(ba, arrP(), np.eye(3), (-0.02, 0.04, 0), pivot, front), moved_by(bk, simP(), np.eye(3), (-0.02, 0.04, 0), pivot, front)
    check("World XY square: the panel moves in the plane", e1 < 1e-5 and e2 < 1e-5, "%.1e %.1e" % (e1, e2))
    # World: the Z ring, a quarter turn
    pivot = pv()
    r = gz.RING * L()
    a, b = pivot + r * np.array([0.7071, 0.7071, 0]), pivot + r * np.array([-0.7071, 0.7071, 0])
    ba, bk = gizmo_drag(a, b, steps=6)
    Rz = gz.rotation((0, 0, 1), math.pi / 2)
    e1, e2 = moved_by(ba, arrP(), Rz, (0, 0, 0), pivot, front), moved_by(bk, simP(), Rz, (0, 0, 0), pivot, front)
    check("World Z ring: a quarter turn about Z through the gizmo", e1 < 1e-4 and e2 < 1e-4, "%.1e %.1e" % (e1, e2))
    c, A = ga.panel_frame(arr, "front")
    check("Direct Positioning holds the turned frame: the panel's y now along -X", A[1] @ (-1, 0, 0) > 0.9, "panel y now %s" % np.round(A[1], 3))
    hou.undos.performUndo()
    hou.undos.performUndo()
    check("undo, undo: back where it was", np.allclose(arrP(), arrP0, atol=1e-5) and np.allclose(simP(), keptP0, atol=1e-5))
    st.cache = None

    # Local and Screen axes, seen from a view turned 30 degrees
    cam30 = Camera(30.0)
    gv.vp = cam = cam30
    st.onMenuAction({"menu_item": "gizmoaxis", "gizmoaxis": "local"})
    check("Gizmo Axis from the menu: Local", sim.evalParm("gizmoaxis") == "local")
    pivot = pv()
    A = gs.panel_frame_now(sim, "front")[1]
    _, axes = st._frame()
    check("Local axes: the panel's own pattern x, y and outer side (draped)", np.allclose(axes, A, atol=1e-6))
    ba, bk = gizmo_drag(pivot + 0.6 * L() * A[0], pivot + (0.6 * L() + 0.03) * A[0])
    e1, e2 = moved_by(ba, arrP(), np.eye(3), 0.03 * A[0], pivot, front), moved_by(bk, simP(), np.eye(3), 0.03 * A[0], pivot, front)
    check("Local x arrow: the panel moves along its own x", e1 < 1e-5 and e2 < 1e-5, "%.1e %.1e, x %s" % (e1, e2, np.round(A[0], 3)))
    hou.undos.performUndo()
    st.cache = None
    sim.parm("gizmoaxis").set("screen")
    pivot = pv()
    _, axes = st._frame()
    check("Screen axes: the view's right, up and depth", np.allclose(axes, [cam30.right, cam30.up, cam30.back], atol=1e-6), str(np.round(axes, 4)))
    ba, bk = gizmo_drag(pivot + 0.6 * L() * cam30.right, pivot + (0.6 * L() + 0.04) * cam30.right)
    e1 = moved_by(ba, arrP(), np.eye(3), 0.04 * cam30.right, pivot, front)
    check("Screen x arrow: the panel moves along the view's right", e1 < 1e-5, "%.1e, right %s" % (e1, np.round(cam30.right, 3)))
    hou.undos.performUndo()
    sim.parm("gizmoaxis").set("world")
    gv.vp = cam = Camera()
    st.cache = None
    pick_front()

    # Divided gizmo: Q W E
    pivot = pv()
    gm.key("w")
    check("W: Divided Gizmo, Move: arrows and squares only", sim.evalParm("gizmomode") == "divided" and sim.evalParm("gizmotool") == "move"
          and [len(drawn(k)) for k in ("g0", "g1", "g2", "gp")] == [1, 1, 1, 3])
    gm.key("e")
    check("E: Rotate: rings only", sim.evalParm("gizmotool") == "rotate" and [len(drawn(k)) for k in ("g0", "g1", "g2", "gp")] == [1, 1, 1, 0])
    ba, bk = gizmo_drag(pivot + 0.95 * L() * np.array([1, 0, 0]), pivot + 0.95 * L() * np.array([1, 0, 0]) + (0.05, 0, 0))
    check("Rotate: where the X arrow's tip was, nothing moves", np.allclose(arrP(), ba, atol=1e-7) and st.selected == ["front"])
    gm.key("q")
    check("Q: Select: no gizmo", sim.evalParm("gizmotool") == "select" and sum(len(drawn(k)) for k in ("g0", "g1", "g2", "gp")) == 0)
    ba, bk = gizmo_drag(pivot + 0.6 * L() * np.array([1, 0, 0]), pivot + 0.6 * L() * np.array([1, 0, 0]) + (0.05, 0, 0))
    check("Select: a drag on the panel moves nothing", np.allclose(arrP(), ba, atol=1e-7))
    pick_front()
    st.onMenuAction({"menu_item": "gizmomode", "gizmomode": 0})
    check("menu: Unified Gizmo again", sim.evalParm("gizmomode") == "unified" and [len(drawn(k)) for k in ("g0", "g1", "g2", "gp")] == [2, 2, 2, 3])
    states = {}
    st.onMenuPreOpen({"menu": "gizmotool", "menu_states": states})
    check("the menu shows the settings", states.get("value") == "select")

    # Modify Gizmo Scale
    pivot = pv()
    far = pivot + np.array([0.12, 0, 0])
    st.onMouseEvent({"ui_event": Event(cam, R_.Located, *cam.screen(far))})
    miss = st.hot
    gm.key("+")
    st.onMouseEvent({"ui_event": Event(cam, R_.Located, *cam.screen(far))})
    hot = st.hot
    tip = max(float((q - pivot) @ (1, 0, 0)) for line in drawn("g0") for q in line)
    check("+: Gizmo Scale 1.25: drawn bigger", abs(sim.evalParm("gizmoscale") - 1.25) < 1e-9 and abs(tip - 0.125) < 1e-6, "tip %.4f" % tip)
    check("and picked farther out", miss is None and hot == "a0", "%s -> %s" % (miss, hot))
    ba, bk = gizmo_drag(far, far + (0.02, 0, 0))
    check("the bigger arrow drags", moved_by(ba, arrP(), np.eye(3), (0.02, 0, 0), pivot, front) < 1e-5)
    hou.undos.performUndo()
    gm.key("-"); gm.key("-")
    check("-, -: smaller", abs(sim.evalParm("gizmoscale") - 0.8) < 1e-9)
    gm.key("=")
    check("=: back to 1", sim.evalParm("gizmoscale") == 1.0)
    st.onMenuAction({"menu_item": "gizmobigger"})
    check("menu: Gizmo Bigger", abs(sim.evalParm("gizmoscale") - 1.25) < 1e-9)
    st.onMenuAction({"menu_item": "gizmoreset"})
    gm.key("esc")
    check("Esc: nothing selected, no gizmo", st.selected == [] and sum(len(drawn(k)) for k in ("g0", "g1", "g2", "gp")) == 0)
    check("the settings changes are not undo steps", np.allclose(arrP(), arrP0, atol=1e-5) and np.allclose(simP(), keptP0, atol=1e-5))
    sim.parm("shape_kept").set(None)
    pick_front()
    pivot = pv()
    ba, _ = gizmo_drag(pivot + 0.6 * L() * np.array([0, 1, 0]), pivot + 0.6 * L() * np.array([0, 1, 0]) + (0, 0.03, 0))
    check("never simulated: the move goes to the arrangement alone", moved_by(ba, arrP(), np.eye(3), (0, 0.03, 0), pivot, front) < 1e-5
          and np.allclose(simP(), arrP(), atol=1e-6))
    hou.undos.performUndo()

# ==== Quick Pinch / Advanced Pinch with Soft Selection
print("== pinch")
T = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
want = {"smooth": 1 - T * T * (3 - 2 * T), "linear": 1 - T, "bell": np.exp(-0.5 * (T / gs.BELL) ** 2), "constant": np.ones(5)}
got = {k: gs.falloff(T, k) for k in gs.FALLOFFS}
check("falloff shapes", all(np.allclose(got[k], want[k]) for k in want) and got["smooth"][4] == 0 and got["linear"][2] == 0.5 and got["bell"][2] < got["smooth"][2],
      " ".join("%s %s" % (k, np.round(v, 3)) for k, v in got.items()))

# a draped garment with two layers close together: the starter on a flat body (front and back 9 cm apart through it,
# 25 cm and more apart along the cloth)
r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
hou.node(r["garment"] + "/body_placeholder").parmTuple("rad").set((0.19, 0.4, 0.04))
info, draped, hdr, ended = du.solve_until_rest(sim)
check("pinch garment draped", "(at rest)" in ended, ended)
kept = hou.Geometry()
kept.merge(sim.node("start_from_last").geometry())
kept.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(draped, dtype=np.float32).tobytes(), hou.numericData.Float32)
sim.parm("shape_kept").set(kept)
P, tris, pairs, patch = draped.astype(float), info["tris"], info["pairs"], info["patch"]
fr, bk = np.flatnonzero(patch == "front"), np.flatnonzero(patch == "back")


def tri_at(p):
    c = P[tris].mean(axis=1)
    k = int(np.argmin(np.linalg.norm(c - p, axis=1)))
    return k, c[k]


fmid = P[fr][np.argmin(np.linalg.norm(P[fr] - P[fr].mean(axis=0), axis=1))]
tc, hc = tri_at(fmid)                                  # the middle of the front
side = P[fr][np.argmax(P[fr][:, 0] - 0.1 * np.abs(P[fr][:, 1] - fmid[1]))]
ts, hs = tri_at(side)                                  # the front at its right side seam, at mid height
straight_d = np.linalg.norm(P[bk] - hc, axis=1).min()
print("front middle %s, nearest back point %.3f m straight" % (np.round(hc, 3), straight_d))
base = {"mode": "advanced", "radius": 0.15, "falloff": "constant", "strength": 1.0, "dist": "straight", "only": False}
sc = {
    "straight": (dict(base), tc, hc),
    "surface": (dict(base, dist="surface"), tc, hc),
    "seam": (dict(base, dist="surface", radius=0.12), ts, hs),
    "seam only": (dict(base, dist="surface", radius=0.12, only=True), ts, hs),
    "strength 0.4": (dict(base, dist="surface", strength=0.4), tc, hc),
    "smooth": (dict(base, dist="surface", falloff="smooth"), tc, hc),
    "quick": (dict(base, mode="quick"), tc, hc),
}
grabs = {k: gs.pinch(P, tris, pairs, patch, h, tri, s) for k, (s, tri, h) in sc.items()}
nback = {k: int(np.isin(g[0], bk).sum()) for k, g in grabs.items()}
check("straight distance reaches the layer behind", straight_d < 0.15 and nback["straight"] > 10, "%d back points" % nback["straight"])
check("along the surface it does not", nback["surface"] == 0 and np.isin(grabs["surface"][0], fr).sum() > 10, "%d back, %d front points" % (nback["surface"], np.isin(grabs["surface"][0], fr).sum()))
geo_d = gs.surface_distance(P, tris, pairs, tris[tc], np.linalg.norm(P[tris[tc]] - hc, axis=1), 10.0)
check("surface distance to the back is longer than straight", geo_d[bk].min() > 0.2 and geo_d[bk].min() > straight_d + 0.1, "%.3f vs %.3f m" % (geo_d[bk].min(), straight_d))
check("at the side seam the surface goes on into the sewn panel", nback["seam"] > 5, "%d back points" % nback["seam"])
check("selected panels only: just the pressed panel", nback["seam only"] == 0 and len(grabs["seam only"][0]) > 5)
sel_back = gs.pinch(P, tris, pairs, patch, hs, ts, sc["seam only"][0], ["back"])[0]
check("selected panels: the selection decides (a press on the front near the seam pulls the selected back across it)", len(sel_back) > 5 and set(patch[sel_back]) == {"back"})
check("selected panels only, nothing selected reachable: nothing pulled", len(gs.pinch(P, tris, pairs, patch, hc, tc, sc["seam only"][0], ["back"])[0]) == 0)
w = grabs["smooth"][1]
d_ = gs.surface_distance(P, tris, pairs, tris[tc], np.linalg.norm(P[tris[tc]] - hc, axis=1), 0.15)[grabs["smooth"][0]]
check("smooth weights: falloff of the surface distance", np.allclose(w, gs.falloff(d_ / 0.15, "smooth"), atol=1e-6) and w.max() <= 1 and w.min() > 0)
check("strength scales the weights", np.allclose(grabs["strength 0.4"][1], 0.4))
check("Quick Pinch: the one nearest point", len(grabs["quick"][0]) == 1 and grabs["quick"][0][0] == int(np.argmin(np.linalg.norm(P - hc, axis=1))))

# the 3D tool's pinch while simulating, with a stand-in session: what it sends to the solver
import garment_shape_drag
garment_shape_drag.hou = Hou()


class Client(object):
    def __init__(self):
        self.sent, self.hdr = [], np.zeros(gl.HDR, dtype=np.int32)

    def send(self, idx, targets, weights=None, quit=False):
        self.sent.append((np.array(idx), np.array(targets, dtype=float).reshape(-1, 3), None if weights is None else np.array(weights)))

    def read(self):
        return draped


class Proc(object):
    def poll(self):
        return None


S = gs._Session()
gi = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
S.node, S.P, S.tris, S.patch, S.pairs, S.gen, S.client, S.proc = sim, draped.copy(), gi["tris"], gi["patch"], gi["pairs"], 0, Client(), Proc()
S.ctl, S.settings, S.key, S.seamkey, S.mesh, S.ready = np.zeros(gl.CTL, dtype=np.int32), gi["settings"], gi["key"], gi["seamkey"], None, 1.0
hou.session._garment_shape = S
sim.parm("pinchmode").set("advanced"); sim.parm("grabradius").set(0.15); sim.parm("falloff").set("smooth"); sim.parm("pinchdist").set("surface")
pcam = Camera()
pv_ = Viewer(pcam)
ps = garment_shape_drag.State(garment_shape_drag.NAME, pv_)
ps.onEnter({"node": sim})
pm = Driver(ps, pv_)
x, y = pcam.screen(hc)
pm.ev(R_.Start, x, y)
sent0 = S.client.sent[-1] if S.client.sent else None
hp, hn, huvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
o_, d_ray = Event(pcam, R_.Start, x, y).ray()
htri = sim.geometry().intersect(o_, d_ray, hp, hn, huvw)
want_idx, want_w = gs.pinch(draped, gi["tris"], gi["pairs"], gi["patch"], np.array(hp), htri, gs.pinch_settings(sim))
check("simulation on: a press grabs what pinch() takes, with its weights", sent0 is not None and np.array_equal(sent0[0], want_idx) and np.allclose(sent0[2], want_w)
      and np.allclose(sent0[1], draped[want_idx], atol=1e-6), "%s points" % (None if sent0 is None else len(sent0[0])))
pm.ev(R_.Active, x, y + 0.04)
s1 = S.client.sent[-1]
check("dragging: each point is pulled its weight times the pointer's move", np.allclose(s1[1], gs.pinch_targets(draped[want_idx], want_w, (0, 0.04, 0)), atol=1e-5)
      and abs(np.linalg.norm(s1[1] - draped[want_idx], axis=1).max() - 0.04 * want_w.max()) < 1e-5)
check("the grabbed points are drawn", len(ps.draw["pinch"].geo.points()) == len(want_idx))
pm.ev(R_.Changed, x, y + 0.04)
check("release lets go", len(S.client.sent[-1][0]) == 0 and ps.idx is None)
ps.onMenuAction({"menu_item": "pinchmode", "pinchmode": "quick"})
pm.ev(R_.Start, x, y)
check("menu Quick Pinch: one point, weight 1", sim.evalParm("pinchmode") == "quick" and len(S.client.sent[-1][0]) == 1 and S.client.sent[-1][2][0] == 1.0)
pm.ev(R_.Changed, x, y)
hou.session._garment_shape = None

# the solver given these grabs: each is held for HOLD frames, its positions read, then everything is put back on the
# draped shape (Reset, velocity zero) and the next one starts
HOLD, LIFT = 45, np.array([0.0, 0.05, 0.0])
order = list(sc)
res, kin, log = {}, {}, []
run = {"k": -1, "ctl": None, "frames": 0}


def start_next(prefix, ctl, tgt):
    run["k"] += 1
    run["frames"] = 0
    if run["k"] >= len(order):
        gl.send(ctl, tgt, [], [], quit=True)
        return
    idx, w = grabs[order[run["k"]]]
    gl.send(ctl, tgt, idx, gs.pinch_targets(draped[idx], w, LIFT), w)
    run["ctl"] = int(ctl[0])


def on_line(line, prefix, ctl):
    log.append(line)
    ctl[1] += 1                                        # heartbeat
    _, tgt, _ = gl.control(prefix)
    if line.startswith("solver ready"):
        start_next(prefix, ctl, tgt)
        return
    m_ = re.match(r"grab frame (\d+): (\d+) points grabbed, (\d+) kinematic, control (\d+)", line)
    if m_ and int(m_.group(4)) == run["ctl"] and run["k"] < len(order):
        run["frames"] += 1
        kin[order[run["k"]]] = (int(m_.group(2)), int(m_.group(3)))
        if run["frames"] == HOLD:
            c = gl.attach(prefix, 0)
            res[order[run["k"]]] = c.read() if c is not None else None
            gl.send(ctl, tgt, [], [])
            gl.write_reset(ctl, prefix, 0, np.arange(len(draped)), draped)
        return
    if line.startswith("reset "):
        start_next(prefix, ctl, tgt)


print("== pinch in the solver: %s" % ", ".join(order))
_, _, hdr, ended = du.solve_until_rest(sim, on_line=on_line, trace=True)
check("solver ran every pinch", len(res) == len(order) and all(v is not None for v in res.values()) and "quit request" in ended, "%s | %s" % (sorted(res), ended))


def lift(k, pts):
    return float(np.mean((res[k][pts] - draped[pts]) @ (0, 1, 0))) if k in res and res[k] is not None else float("nan")


sb = grabs["straight"][0][np.isin(grabs["straight"][0], bk)]
nearest = grabs["quick"][0]
print("lift of the back points within 15 cm straight: straight %.4f, surface %.4f m" % (lift("straight", sb), lift("surface", sb)))
check("solver: straight distance lifts the layer behind with the front", abs(lift("straight", sb) - 0.05) < 0.003, "%.4f m" % lift("straight", sb))
check("solver: along the surface the layer behind is left to the cloth", lift("surface", sb) < 0.5 * lift("straight", sb), "%.4f m" % lift("surface", sb))
sbk = grabs["seam"][0][np.isin(grabs["seam"][0], bk)]
far = sbk[np.argsort(-np.linalg.norm(draped[sbk] - hs, axis=1))][:max(1, len(sbk) // 4)]
print("lift of the back points within 12 cm of the side seam: not only %.4f, selected only %.4f m (the farthest quarter %.4f / %.4f)" % (
    lift("seam", sbk), lift("seam only", sbk), lift("seam", far), lift("seam only", far)))
check("solver: across the seam the sewn panel is pulled as grabbed", abs(lift("seam", sbk) - 0.05) < 0.003)
# the back panel is sewn to the lifted front, so its seam drags it up; away from the seam it lags behind the pointer
check("solver: selected panels only: the sewn panel is not grabbed", kin.get("seam only", (9, 0))[0] == kin.get("seam only", (9, 0))[1] < kin.get("seam", (0, 0))[0],
      "%s vs %s" % (kin.get("seam only"), kin.get("seam")))
check("solver: selected panels only leaves it to the simulation", lift("seam only", far) < lift("seam", far) - 0.005, "%.4f vs %.4f m" % (lift("seam only", far), lift("seam", far)))
check("solver: constant falloff, strength 1: every grabbed point kinematic", kin.get("surface", (0, -1))[0] == kin.get("surface", (0, -1))[1] > 10, str(kin.get("surface")))
check("solver: smooth falloff: the points below weight 1 stay simulated", kin.get("smooth", (0, 9))[0] > 10 and kin.get("smooth", (0, 9))[1] <= 3, str(kin.get("smooth")))
check("solver: strength 0.4: none kinematic", kin.get("strength 0.4", (0, 9))[1] == 0, str(kin.get("strength 0.4")))
gc_ = grabs["surface"][0][:5]                          # the points nearest the press
print("lift at the press: strength 1 %.4f, strength 0.4 %.4f m" % (lift("surface", gc_), lift("strength 0.4", gc_)))
check("solver: strength 1 lifts the pressed place with the pointer", abs(lift("surface", gc_) - 0.05) < 0.002)
check("solver: strength 0.4 lifts it about 0.4 as far", abs(lift("strength 0.4", gc_) - 0.02) < 0.008, "%.4f m" % lift("strength 0.4", gc_))
ring = grabs["smooth"][0][(grabs["smooth"][1] > 0.25) & (grabs["smooth"][1] < 0.45)]
print("lift of the smooth falloff's points of weight 0.25 - 0.45: smooth %.4f, constant %.4f m" % (lift("smooth", ring), lift("surface", ring)))
check("solver: smooth falloff lifts the outer points less than constant", len(ring) > 3 and lift("smooth", ring) < lift("surface", ring) - 0.01)
check("solver: Quick Pinch: one kinematic point that follows the pointer", kin.get("quick") == (1, 1) and abs(lift("quick", nearest) - 0.05) < 0.002, "%s %.4f" % (kin.get("quick"), lift("quick", nearest)))

# ==== Symmetric Pinch (MD: Ctrl+Q): the T-shirt's sleeves linked as symmetric (Linked Editing); a pinch on the left
# sleeve pulls the right one too, its drag mirrored
if not os.path.exists(du.AVATAR):
    print("== symmetric pinch: skipped, no avatar at %s" % du.AVATAR)
else:
    print("== symmetric pinch")
    t2 = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    tsim, tpat = hou.node(t2["shape"]), hou.node(t2["pattern"] + "/garment_pattern")
    panels, nid = gp.load(tpat)
    linked, nid = gp.link(panels, "sleeve_l", "sleeve_r", gp.SYM, nid)
    gp.store(tpat, panels, nid)
    maps = gs.symmetric_maps(tsim)
    check("sleeves linked as symmetric: each maps onto the other", linked and maps.get("sleeve_l", ("",))[0] == "sleeve_r" and maps.get("sleeve_r", ("",))[0] == "sleeve_l",
          str({k: v[0] for k, v in maps.items()}))
    g2 = gs._gather(tsim.node("start_from_last").geometry(), tsim.node("body_triangles").geometry(), tsim)
    P2 = g2["P"].astype(float)

    class SymClient(Client):
        def read(self):                                   # float32, as the solver's position file
            return P2.astype(np.float32)

    S2 = gs._Session()
    S2.node, S2.P, S2.tris, S2.patch, S2.pairs, S2.uv, S2.gen, S2.client, S2.proc = tsim, P2.astype(np.float32), g2["tris"], g2["patch"], g2["pairs"], g2["uv"], 0, SymClient(), Proc()
    S2.ctl, S2.settings, S2.key, S2.seamkey, S2.mesh, S2.ready = np.zeros(gl.CTL, dtype=np.int32), g2["settings"], g2["key"], g2["seamkey"], None, 1.0
    hou.session._garment_shape = S2
    for k, v in (("pinchmode", "advanced"), ("grabradius", 0.05), ("falloff", "smooth"), ("pinchdist", "surface"), ("pinchsym", 1)):
        tsim.parm(k).set(v)
    scam = Camera()
    sv2 = Viewer(scam)
    sst = garment_shape_drag.State(garment_shape_drag.NAME, sv2)
    sst.onEnter({"node": tsim})
    sm = Driver(sst, sv2)
    sl = np.flatnonzero(g2["patch"] == "sleeve_l")
    press = None
    for i in sl[np.argsort(-P2[sl, 2])]:                  # a sleeve_l point the front view sees first
        hp, hn, huvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        o_, d_ = Event(scam, R_.Start, *scam.screen(P2[i])).ray()
        tri = tsim.geometry().intersect(o_, d_, hp, hn, huvw)
        if tri >= 0 and g2["patch"][g2["tris"][tri][0]] == "sleeve_l":
            press = scam.screen(np.array(hp))
            break
    sm.ev(R_.Start, *press)
    sent = S2.client.sent[-1]
    own, mate = sent[0][g2["patch"][sent[0]] == "sleeve_l"], sent[0][g2["patch"][sent[0]] == "sleeve_r"]
    check("Symmetric Pinch: a press on the left sleeve grabs points of both sleeves", sst.sym is not None and len(own) > 3 and len(mate) > 3
          and set(g2["patch"][sent[0]]) == {"sleeve_l", "sleeve_r"}, "%d + %d points" % (len(own), len(mate)))
    T = maps["sleeve_l"][1]
    mirrored_uv = np.array([gp.apply(T, g2["uv"][i])[:2] for i in own])
    check("the partner points are the mirror images in the pattern, with the same weights",
          np.linalg.norm(mirrored_uv[:, None, :] - g2["uv"][mate][None, :, :], axis=2).min(axis=1).max() < 0.02
          and np.isclose(sent[2][g2["patch"][sent[0]] == "sleeve_l"].max(), sent[2][g2["patch"][sent[0]] == "sleeve_r"].max()))
    normal = sst.sym[3]
    check("the mirror plane is the avatar's (normal along x)", normal is not None and abs(normal[0]) > 0.95, str(np.round(normal, 3)))
    drag = np.array([0.03, 0.02, 0.0])
    sm.ev(R_.Active, press[0] + drag[0], press[1] + drag[1])
    sent = S2.client.sent[-1]
    k_own, k_mate = g2["patch"][sent[0]] == "sleeve_l", g2["patch"][sent[0]] == "sleeve_r"
    w = sent[2]
    d_own = (sent[1][k_own] - P2[sent[0][k_own]]) / w[k_own, None]
    d_mate = (sent[1][k_mate] - P2[sent[0][k_mate]]) / w[k_mate, None]
    check("dragging: the left sleeve follows the pointer, the right one the pointer mirrored",
          # the sent targets within 10 um of P + weight x (the drag | the drag mirrored); not (target - P) / weight,
          # which divides the float32 rounding of the targets by the smallest falloff weights
          np.abs(sent[1][k_own] - P2[sent[0][k_own]] - w[k_own, None] * drag).max() < 1e-5
          and np.abs(sent[1][k_mate] - P2[sent[0][k_mate]] - w[k_mate, None] * gs.mirrored(drag, normal)).max() < 1e-5
          and d_mate[:, 0].mean() < -0.025 and abs(d_mate[:, 1].mean() - 0.02) < 0.002,
          "left %s, right %s, weights %.3f - %.3f" % (np.round(d_own.mean(axis=0), 4), np.round(d_mate.mean(axis=0), 4), w.min(), w.max()))
    sm.ev(R_.Changed, press[0] + drag[0], press[1] + drag[1])
    sst.onKeyEvent({"ui_event": Event(scam, R_.Located, key="ctrl+q")})
    check("Ctrl+Q turns Symmetric Pinch off", tsim.evalParm("pinchsym") == 0)
    sm.ev(R_.Start, *press)
    check("off: only the pressed sleeve", set(g2["patch"][S2.client.sent[-1][0]]) == {"sleeve_l"})
    sm.ev(R_.Changed, *press)
    sst.onMenuAction({"menu_item": "pinchsym"})
    check("the menu turns it on again", tsim.evalParm("pinchsym") == 1)
    sm.ev(R_.Start, *press)
    grab = S2.client.sent[-1]
    sm.ev(R_.Changed, *press)
    hou.session._garment_shape = None

    # the solver given that grab, lifted 4 cm (mirrored for the right sleeve): both sleeves are pulled
    LIFT2 = np.array([0.0, 0.04, 0.0])
    gidx, gw = grab[0], grab[2]
    gtargets = np.concatenate([gs.pinch_targets(P2[gidx[k]], gw[k], d) for k, d in (
        (g2["patch"][gidx] == "sleeve_l", LIFT2), (g2["patch"][gidx] == "sleeve_r", gs.mirrored(LIFT2, normal)))])
    gidx = np.concatenate([gidx[g2["patch"][gidx] == "sleeve_l"], gidx[g2["patch"][gidx] == "sleeve_r"]])
    gw = np.concatenate([grab[2][g2["patch"][grab[0]] == "sleeve_l"], grab[2][g2["patch"][grab[0]] == "sleeve_r"]])
    held = {"n": 0, "P": None}

    def on_sym(line, prefix, ctl):
        ctl[1] += 1
        _, tgt, _ = gl.control(prefix)
        if line.startswith("solver ready"):
            gl.send(ctl, tgt, gidx, gtargets, gw)
        elif line.startswith("grab frame"):
            held["n"] += 1
            if held["n"] == 45:
                c = gl.attach(prefix, 0)
                held["P"] = c.read() if c is not None else None
                gl.send(ctl, tgt, [], [], quit=True)
    _, _, _, ended = du.solve_until_rest(tsim, on_line=on_sym, trace=True)
    hard = gw >= 0.999
    if held["P"] is not None:
        off = np.linalg.norm(held["P"][gidx[hard]] - gtargets[hard], axis=1)
        lifted = {s_: float((held["P"][gidx[g2["patch"][gidx] == s_]] - P2[gidx[g2["patch"][gidx] == s_]])[:, 1].mean()) for s_ in ("sleeve_l", "sleeve_r")}
    check("solver: both sleeves held where the symmetric pinch pulls them", held["P"] is not None and hard.sum() >= 2 and off.max() < 0.002
          and min(lifted.values()) > 0.02, "%s | %s" % ("" if held["P"] is None else "weight-1 points %.4f m from their targets, lifted %s" % (off.max(), lifted), ended))

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
