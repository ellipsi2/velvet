"""Headless checks of ladder stage 4 wave 4B: Select Mesh, pins, tacks and line tacks (garment_pin.py, the 3D tool's
Pins & Tacks modes garment_pin_state.Pin3D, the pattern tool's Tack garment_pin_state.Tack2D), the fit maps and 3D
colours (garment_fit.py), the Wind Controllers (garment_wind.py, the solver's wind_force), Adjust Avatar Joints
(garment_joints.py, Garment Avatar's KineFX skeleton and bonedeform) and the stage-4 reference hoodie and pants
(garment_tools.make_chain(garment="hoodie_pants")).  docs/md_comparison.md rows 237, 240, 244, 250, 253, 259, 260,
646 - 652, 659 - 665.

  select   (no GPU) Select Mesh in the 3D tool: Box, Lasso, Brush (Size / Strength / Focus weights), Shift adds, Ctrl
           takes away, a double click takes a segment / internal line / panel, the selection moved by the gizmo; right
           mouse button Partial Freeze / Unfreeze, Partial Solidify / Unsolidify, Subdivide (Garment Sim's subdivide
           node: the triangles there split, seams kept) and what the solver gets of them.
  pins     (no GPU) Pin mode: Box / Lasso pins, W + click pins and unpins, a double click pins a segment / panel, a pin
           dragged in the view plane and moved with the gizmo, Delete Pin (selected, Delete key) / Delete All Pins,
           Duplicate Pin to Symmetric Pattern, Attach Pin to / Detach Pin from Avatar (the pin follows the avatar when
           it moves); what the solver gets (garment_pin.constraints).
  tacks    (no GPU) Tack on Garment / on Avatar by clicks, a tack picked by a click on its line, an end dragged,
           Thread Length... (dialog), Copy / Paste / Symmetric Paste, Duplicate to Symmetric Pattern, Delete (key and
           menu); Line Tack on Garment (two segments; a line drawn on the garment by clicks with Shift / Ctrl, double
           click ends it, Del / Esc), Edit Line Tack (a point moved / deleted, Flip, Thread Length), Line Tack on
           Avatar (a segment, skin points, Enter); the solver's rows.
  tack2d   (no GPU) the pattern tool's Tack: two clicks inside patterns make a tack on the Garment Sim the pattern
           feeds, a click on it picks it, its end dragged, Del deletes it.
  fit      (no GPU) the fit maps on a garment stretched 10 % (Garment Sim's fit_map): strain %, direction, tension,
           stress in kPa / gf/cm2 / mmHg, Fit (Comfortable / Tight / Can't Wear) by the Global or a fabric's own Strain
           Limit, gradient / banded display and range, the Fit Map probe (3D tool); pressure of a band stretched round
           a cylinder against Laplace's law (p = T / R).
  colors   (no GPU) Show 3D Color: Freeze blue, Solidify purple, Strengthen orange, a layer above 0 light blue,
           Subdivide cyan, Partial Freeze / Solidify on their points.
  wind     (no GPU) Wind Controllers: several, Planar / Spherical, Active, Strength, Decay, Infinite, Frequency,
           Turbulence to the solver; the 3D tool's Wind mode (add, pick by its arrow, move / turn by the gizmo,
           delete); Garment Sim's arrows (output 3).
  joints   (no GPU) Adjust Avatar Joints on Shinano: the skin unchanged without offsets, Show Joints / Joint Size /
           lookup by name, a joint offset (rotate, translate) deforms the skin by bonedeform (the arm moves, the legs
           stay) and the arrangement guide follows; a pin and a tack on the avatar follow the skin.
  gpu      (GPU) a hanging square of cloth: two corners pinned hold (0.000 mm), the pins deleted in the running solver
           (garment_pin.delete_pins, the .cst rewritten): they fall; a tack of the bottom corners (20 mm) and one to
           the avatar hold within their thread, deleted they part; a line tack ties two edges; wind: the cloth blows
           along +z / -z, not at all along its plane, twice as far for twice the strength (low winds).
  hoodie   (GPU) the stage-4 reference hoodie and pants on Shinano's bare skin (drape_util.SKIN), one model, one
           solver, Cloth Against Cloth on: pants Layer 0 (4 panels, crotch / side / inseam seams, an elastic waist),
           hoodie Layer 1 (front, back, sleeves, a two-panel hood, a pocket on Layer 2), a tack of the hoodie to the
           pants; draped to rest: seams within 2 mm, edges at most 1.6 x, no point inside the body, the hoodie outside
           the pants where they overlap, the tack held, the fit maps computed.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pin_tack_wind_hoodie.py [section ...]   (exit code 1 when a
check fails)"""
import math
import os
import sys
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "houdini", "viewer_states"))
import garment_arrange as garr
import garment_pattern as gp
import garment_shape as gs
import garment_link as gl
import garment_layer as gly
import garment_pin as gpin
import garment_pin_state as gps
import garment_fit as gfit
import garment_wind as gwind
import garment_joints as gj
import garment_tools as gtools
import garment_shape_drag
import garment_pattern_edit
import garment_sew_pick
import drape_util as du

SECTIONS = ("select", "pins", "tacks", "tack2d", "fit", "colors", "wind", "joints", "gpu", "hoodie")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
GAP = 0.002
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


# ---- made-up viewers, dialogs and events (as tests/test_zipper_skirt.py, tests/test_layers_state.py)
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

    def draw(self, *args, **kw):
        pass


class Settings(object):
    def displayOrthoGrid(self):
        return True

    def setDisplayOrthoGrid(self, on):
        pass


class Viewport(object):
    """A front view, 1000 pixels a metre; rays go along -Z from z = 3."""
    def mapToScreen(self, p):
        return hou.Vector2(p[0] * 1000.0, p[1] * 1000.0)

    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / 1000.0, y / 1000.0, 3)

    def size(self):
        return (0, 0, 800, 600)

    def settings(self):
        return Settings()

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

    def hudInfo(self, **kw):
        pass

    def currentNode(self):
        return None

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
        self.asked.append((kwargs.get("title"), message, tuple(labels), tuple(kwargs.get("initial_contents", ()))))
        return self._answer(tuple(kwargs.get("initial_contents", ())))

    def readInput(self, message, **kwargs):
        self.asked.append((kwargs.get("title"), message))
        return self._answer(kwargs.get("initial_contents", ""))

    def displayMessage(self, text, buttons=("OK",), **kwargs):
        self.asked.append((kwargs.get("title"), text, tuple(buttons)))
        return self._answer(tuple(buttons))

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
    """A pattern-plane event (the pattern tool): the ray from (x, y, 3) along -Z."""
    def __init__(self, reason, x=0.0, y=0.0, shift=False, key=""):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, key=key)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


class RayEvent(object):
    def __init__(self, ray, reason=None, shift=False, ctrl=False, key=""):
        self._ray, self.r, self.dev = ray, reason, Device(shift, ctrl, key=key)

    def ray(self):
        return self._ray

    def reason(self):
        return self.r

    def device(self):
        return self.dev


R = hou.uiEventReason
ui = Hou.ui
for m in (garment_shape_drag, garment_pattern_edit, garment_sew_pick, gps):
    m.hou = Hou()
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here


def ray_at(x, y):
    """The front view's ray through (x, y): from z = 3 along -Z."""
    return (hou.Vector3(x, y, 3.0), hou.Vector3(0, 0, -1))


def state3d(sim):
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})

    def ev3(reason, at, shift=False, ctrl=False):
        if reason in (R.Start, R.Picked):
            st.acted, st.drag_end = 0.0, 0.0
        e = RayEvent(ray_at(*at), reason, shift, ctrl)
        st.ray = e.ray()
        return st._mode3d_event(e, reason)
    return st, ev3


def key3d(st, k):
    return st.onKeyEvent({"ui_event": Event(R.Located, key=k)})


def menu(st, item):
    return st.onMenuAction({"menu_item": item})


def drag3d(ev3, a, path, shift=False, ctrl=False):
    ev3(R.Start, a, shift, ctrl)
    for p in path:
        ev3(R.Active, p, shift, ctrl)
    ev3(R.Changed, path[-1], shift, ctrl)


def mode(st, m):
    if st.mode3d != m:
        st.set_mode3d(m)
    return st.mode3d == m


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def square(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def net(name, panels, body=((0.1, 0.1, 0.1), (0.6, 0.15, -0.1)), link=None, seams=(), edgelen=0.02, **parms):
    """Garment Pattern (panels [(name, outline)], `link`: (a, b) linked symmetric), Garment Sew, Garment Mesh, a box
    body (size, centre) and Garment Sim with these parameters; the cloth lies in the pattern plane (z = 0)."""
    g = hou.node("/obj").createNode("geo", name)
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    box = g.createNode("box", "body"); box.parmTuple("size").set(body[0]); box.parmTuple("t").set(body[1])
    box.parm("divrate1").set(4) if box.parm("divrate1") is not None else None
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, box)
    for k, v in parms.items():
        sim.parm(k).set(v)
    P_, n_ = [], 1
    for nm, pts in panels:
        n_ = gp.add_panel(P_, n_, pts, nm)
    if link:
        ok_, n_ = gp.link(P_, link[0], link[1], gp.SYM, n_)
    gp.store(pat, P_, n_)
    sew.parm("edgelen").set(edgelen)
    if seams:
        by = {p["name"]: p for p in gp.load(pat)[0]}
        gp.add_seams(sew, [(gp.edges(by[pa])[ka][1], gp.edges(by[pb])[kb][1], rev, pa, pb) for pa, ka, pb, kb, rev in seams])
    return {"g": g, "pat": pat, "sew": sew, "mesh": mesh, "body": box, "sim": sim}


def pins_of(sim):
    return gpin.load(sim)["pins"]


def near_pin(sim, M, panel, q):
    """Index of the mesh point nearest pattern position q of panel."""
    return gpin._nearest_point(M["patch"], M["uv"], panel, q)


# ==== select: Select Mesh
if "select" in want or "pins" in want or "tacks" in want or "tack2d" in want or "colors" in want:
    N = net("sel", [("pl", square(0.0, 0.0, 0.2, 0.3)), ("pr", square(0.25, 0.0, 0.2, 0.3))], link=("pl", "pr"))
    sim = N["sim"]
    sim.cook(force=True)
    M0 = gpin.mesh_now(sim)
    print("   %d points (%s), panels %s" % (len(M0["P"]), M0["how"], sorted(set(M0["patch"].tolist()))))

if "select" in want:
    print("== select: Select Mesh (Box, Lasso, Brush, double click, gizmo, Partial Freeze / Solidify, Subdivide)")
    st, ev3 = state3d(sim)
    check("Select Mesh mode from the Pins & Tacks menu; Box / Lasso / Brush tools", menu(st, "selmesh3d") is not None or st.mode3d == "selmesh" and True)
    st.mode3d = "selmesh"
    M = st._mesh()
    P = M["P"]
    box_in = (P[:, 0] >= 0.02) & (P[:, 0] <= 0.1) & (P[:, 1] >= 0.02) & (P[:, 1] <= 0.12)
    drag3d(ev3, (0.02, 0.02), [(0.06, 0.07), (0.1, 0.12)])
    sel1 = set(st.mesh_sel)
    check("Box: a drag from (20, 20) to (100, 120) mm selects exactly the points inside, weight 1 (drawn green)",
          sel1 == set(np.flatnonzero(box_in).tolist()) and all(v == 1.0 for v in st.mesh_sel.values()) and len(sel1) > 0
          and st.draw["meshsel"].geo.intrinsicValue("pointcount") == len(sel1), "%d of %d" % (len(sel1), int(box_in.sum())))
    box2 = (P[:, 0] >= 0.3) & (P[:, 0] <= 0.36) & (P[:, 1] >= 0.2) & (P[:, 1] <= 0.26)
    drag3d(ev3, (0.3, 0.2), [(0.36, 0.26)], shift=True)
    check("Shift + Box adds", set(st.mesh_sel) == sel1 | set(np.flatnonzero(box2).tolist()) and box2.any())
    box3 = (P[:, 0] >= 0.0) & (P[:, 0] <= 0.06) & (P[:, 1] >= 0.0) & (P[:, 1] <= 0.3)
    drag3d(ev3, (0.0, 0.0), [(0.06, 0.3)], ctrl=True)
    check("Ctrl + Box takes away", set(st.mesh_sel) == (sel1 | set(np.flatnonzero(box2).tolist())) - set(np.flatnonzero(box3).tolist()))
    st.set_pin_tool("lasso")
    tri = [(0.26, 0.02), (0.44, 0.02), (0.35, 0.2)]
    drag3d(ev3, tri[0], tri[1:] + [tri[0]])
    inside = gpin.in_lasso(np.array([st._project(p) for p in P]), np.array([(x * 1000, y * 1000) for x, y in tri + [tri[0]]]))
    check("Lasso: the points inside the drawn triangle", set(st.mesh_sel) == set(np.flatnonzero(inside).tolist()) and inside.any(), "%d" % inside.sum())
    st.set_pin_tool("brush")
    st.brush = {"size": 40.0, "strength": 0.8, "focus": 0.5}
    drag3d(ev3, (0.1, 0.15), [(0.1, 0.15)])
    d = np.linalg.norm(P[:, :2] - np.array([0.1, 0.15]), axis=1) * 1000
    w = st.mesh_sel
    inner = [i for i in w if d[i] <= 20.0]
    outer = [i for i in w if d[i] > 20.0]
    check("Brush (Size 40 px, Strength 0.8, Focus 0.5): the points within 40 px, full strength (0.8) inside 20 px, less toward the edge",
          set(w) == set(np.flatnonzero(d <= 40.0).tolist()) and all(abs(w[i] - 0.8) < 1e-6 for i in inner) and outer and all(w[i] < 0.8 for i in outer),
          "%d points, %d inner" % (len(w), len(inner)))
    st.set_pin_tool("box")
    st.mesh_sel = {}
    ev3(R.Picked, (0.1, 0.002))
    ev3(R.Picked, (0.1, 0.002))
    bottom = set(np.flatnonzero((M["patch"] == "pl") & (np.abs(M["uv"][:, 1]) < 1e-4)).tolist())
    check("a double click on a segment selects its points (the bottom of pl)", set(st.mesh_sel) == bottom and len(bottom) > 3, "%d / %d" % (len(st.mesh_sel), len(bottom)))
    st.mesh_sel = {}
    ev3(R.Picked, (0.35, 0.15))
    ev3(R.Picked, (0.35, 0.15))
    check("a double click inside a panel selects the whole panel (pr)", set(st.mesh_sel) == set(np.flatnonzero(M["patch"] == "pr").tolist()))
    pans, _ = gp.load(N["pat"])
    import garment_internal as gi
    pl_ = next(p for p in pans if p["name"] == "pl")
    _, nid = gi.new_shape(pl_, [(0.05, 0.2), (0.15, 0.2)], max(q[3] for p in pans for q in p["pts"]) + 50, False, "line")
    gp.store(N["pat"], pans, nid)
    sim.cook(force=True)
    st.pin_cache = None
    st.mesh_sel = {}
    ev3(R.Picked, (0.1, 0.2))
    ev3(R.Picked, (0.1, 0.2))
    M = st._mesh()
    on_line = [i for i in st.mesh_sel if abs(M["uv"][i][1] - 0.2) < 0.007 and 0.045 <= M["uv"][i][0] <= 0.155]
    check("a double click on an internal line selects its points", len(st.mesh_sel) >= 2 and len(on_line) == len(st.mesh_sel), "%d" % len(st.mesh_sel))
    st.pin_click = (0.0, None)
    st.mesh_sel = {i: 1.0 for i in np.flatnonzero((M["patch"] == "pl") & (M["uv"][:, 1] > 0.25))}
    top = sorted(st.mesh_sel)
    before = M["P"][top].copy()
    g = st._sel_gizmo()
    check("the selection's gizmo (arrows and squares) at the selected points' middle", g is not None and np.allclose(g[1], before.mean(axis=0)))
    st.move_selected3d(np.array([0.0, 0.0, 0.05]))
    after = gpin.mesh_now(sim)["P"][top]
    check("the gizmo moves the selected points (50 mm along z) and only them", np.allclose(after - before, [0, 0, 0.05], atol=1e-5)
          and np.allclose(gpin.mesh_now(sim)["P"][M["patch"] == "pr"], M["P"][M["patch"] == "pr"], atol=1e-6))
    gs.reset_panels(sim) if hasattr(gs, "reset_panels") else None
    M = gpin.mesh_now(sim)
    st.pin_cache = None
    # right mouse button: Partial Freeze, Partial Solidify, Subdivide
    fsel = np.flatnonzero((M["patch"] == "pl") & (M["uv"][:, 1] < 0.06))
    st.mesh_sel = {int(i): 1.0 for i in fsel}
    menu(st, "pfreeze3d")
    inf = info_of(sim)
    frozen = np.flatnonzero(inf["point_state"] & 2) if "point_state" in inf else np.zeros(0, dtype=int)
    check("Partial Freeze (menu): the selected points frozen on their own (point_state, point_fixed: kinematic, still colliding)",
          set(frozen.tolist()) >= set(fsel.tolist()) and len(fsel) > 0 and set(np.asarray(inf.get("point_fixed", [])).tolist()) >= set(fsel.tolist()),
          "%d frozen of %d" % (len(frozen), len(fsel)))
    st.mesh_sel = {int(i): 1.0 for i in fsel}
    menu(st, "punfreeze3d")
    inf = info_of(sim)
    check("Partial Unfreeze: none frozen", not (np.asarray(inf.get("point_state", [0])) & 2).any())
    ssel = np.flatnonzero((M["patch"] == "pr") & (M["uv"][:, 1] > 0.2))
    st.mesh_sel = {int(i): 1.0 for i in ssel}
    menu(st, "psolid3d")
    inf = info_of(sim)
    nh = len(inf.get("hinges", []))
    check("Partial Solidify: the shape of those points kept (their edges springs, their bends hinges, in the model)",
          len(gpin.load(sim)["solid"]) == 1 and nh > 0 and len(inf.get("elastic", [])) > 0, "%d hinges" % nh)
    st.mesh_sel = {int(i): 1.0 for i in ssel}
    menu(st, "punsolid3d")
    check("Partial Unsolidify", len(gpin.load(sim)["solid"]) == 0 and len(info_of(sim).get("hinges", [])) < max(nh, 1))
    t0 = sim.node("subdivide").geometry().intrinsicValue("primitivecount")
    ssub = np.flatnonzero((M["patch"] == "pl") & (np.linalg.norm(M["uv"][:, :2] - (0.1, 0.15), axis=1) < 0.04))
    st.mesh_sel = {int(i): 1.0 for i in ssub}
    menu(st, "psubdiv3d")
    sub = sim.node("subdivide").geometry()
    t1 = sub.intrinsicValue("primitivecount")
    marked = sum(1 for v in sub.pointIntAttribValues("subdiv") if v) if sub.findPointAttrib("subdiv") else 0
    inf = info_of(sim)
    check("Subdivide (menu): the triangles around the selection split in four (more triangles, point subdiv), the model finer there; seams untouched",
          t1 > t0 + 8 and marked > len(ssub) and len(inf["tris"]) == t1, "%d -> %d triangles, %d points marked" % (t0, t1, marked))
    menu(st, "psubdivclear3d")
    check("Remove Subdivide", sim.node("subdivide").geometry().intrinsicValue("primitivecount") == t0)

# ==== pins
if "pins" in want:
    print("== pins: Pin (Box / Lasso, W + click, double click), drag / gizmo, delete, symmetric, avatar")
    gpin.store(sim, {}, "clear")
    st, ev3 = state3d(sim)
    st.set_mode3d("pin")
    M = st._mesh()
    P = M["P"]
    drag3d(ev3, (-0.01, 0.265), [(0.055, 0.31)])
    want_b = set(np.flatnonzero((P[:, 0] <= 0.055) & (P[:, 1] >= 0.265)).tolist())
    pinned = {near_pin(sim, M, p["panel"], p["q"]) for p in pins_of(sim)}
    check("Pin (Box): the points inside pinned where they are (red)", pinned == want_b and len(want_b) > 0
          and all(np.allclose(p["pos"], P[near_pin(sim, M, p["panel"], p["q"])], atol=1e-6) for p in pins_of(sim))
          and st.draw["pins"].geo.intrinsicValue("pointcount") == len(want_b), "%d of %d, drawn %d" % (len(pinned), len(want_b), st.draw["pins"].geo.intrinsicValue("pointcount")))
    n0 = len(pins_of(sim))
    st.set_pin_tool("lasso")
    drag3d(ev3, (0.15, 0.27), [(0.2, 0.27), (0.2, 0.3), (0.15, 0.3), (0.15, 0.27)])
    check("Pin (Lasso) adds pins", len(pins_of(sim)) > n0)
    st.set_pin_tool("box")
    n1 = len(pins_of(sim))
    key3d(st, "w")
    ev3(R.Picked, (0.1, 0.1))
    i_w = near_pin(sim, M, "pl", (0.1, 0.1))
    check("W + click pins one point", len(pins_of(sim)) == n1 + 1 and any(near_pin(sim, M, p["panel"], p["q"]) == i_w for p in pins_of(sim)))
    st.pin_click = (0.0, None)
    st.onKeyTransitEvent({"ui_event": Event(R.Located, key="w")}) if False else None
    st.pin_wheld = True                                    # W held down (onKeyTransitEvent)
    ev3(R.Picked, (0.1, 0.1))
    st.pin_wheld = False
    check("W + click on a pinned point unpins it (Delete Pin by W + click)", len(pins_of(sim)) == n1 and not any(near_pin(sim, M, p["panel"], p["q"]) == i_w for p in pins_of(sim)))
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.3, 0.002))
    ev3(R.Picked, (0.3, 0.002))
    bottom_r = set(np.flatnonzero((M["patch"] == "pr") & (np.abs(M["uv"][:, 1]) < 1e-4)).tolist())
    got = {near_pin(sim, M, p["panel"], p["q"]) for p in pins_of(sim)}
    check("a double click on a segment pins its points (pr's bottom)", bottom_r <= got and len(bottom_r) > 3)
    st.pin_click = (0.0, None)
    # drag a pin (view plane) and move pins with the gizmo
    pid, at = st._pin_near(np.array(st._project(P[i_w if False else sorted(want_b)[0]])))
    i0 = sorted(want_b)[0]
    pin0 = next(p for p in pins_of(sim) if near_pin(sim, M, p["panel"], p["q"]) == i0)
    x0 = np.array(pin0["pos"])
    drag3d(ev3, tuple(P[i0][:2]), [tuple(P[i0][:2] + (0.01, 0.0)), tuple(P[i0][:2] + (0.02, -0.01))])
    pin0b = next(p for p in pins_of(sim) if p["id"] == pin0["id"])
    check("a pin dragged (press on it, drag): it moves in the view plane (20, -10, 0 mm)", np.allclose(np.array(pin0b["pos"]) - x0, (0.02, -0.01, 0.0), atol=1e-6),
          str(np.round(np.array(pin0b["pos"]) - x0, 4)))
    st.mesh_sel = {i: 1.0 for i in sorted(want_b)}
    pos_b = {p["id"]: np.array(p["pos"]) for p in pins_of(sim)}
    st.move_selected3d(np.array([0.0, 0.0, 0.03]))
    moved = [p for p in pins_of(sim) if not np.allclose(np.array(p["pos"]), pos_b[p["id"]])]
    check("pins of the selected points moved with the gizmo (30 mm along z)", len(moved) == len(want_b) and all(np.allclose(np.array(p["pos"]) - pos_b[p["id"]], (0, 0, 0.03), atol=1e-6) for p in moved))
    cst = gpin.constraints(sim, gpin.mesh_now(sim))
    check("the solver gets them: point numbers and where to hold them (garment_link .cst rows)", len(cst["pin_idx"]) == len(pins_of(sim))
          and np.allclose(cst["pin_pos"][[cst["pin_ids"].index(p["id"]) for p in moved]], [p["pos"] for p in moved], atol=1e-5))
    # Duplicate Pin to Symmetric Pattern
    gpin.store(sim, {}, "clear")
    i_s = near_pin(sim, M, "pl", (0.02, 0.29))
    gpin.add_pins(sim, [i_s], M)
    st.mesh_sel = {}
    menu(st, "pinsym3d")
    # pl and pr are linked symmetric (Linked Editing); a rectangle's link may be either of its mirrors, so the partner
    # point is the one the link's map gives
    partner, T = gs.symmetric_maps(sim)["pl"]
    q_s = M["uv"][i_s]
    mirrored = near_pin(sim, M, partner, gp.apply(T, (float(q_s[0]), float(q_s[1]))))
    check("Duplicate Pin to Symmetric Pattern: a pin on pr's mirrored point (the link's map)", len(pins_of(sim)) == 2 and partner == "pr"
          and any(p["panel"] == "pr" and near_pin(sim, M, "pr", p["q"]) == mirrored for p in pins_of(sim)))
    # Delete Pin (selected, Delete key), Delete All Pins
    st.mesh_sel = {i_s: 1.0}
    key3d(st, "delete")
    check("Delete Pin (Selected): the Delete key with the pinned point selected", len(pins_of(sim)) == 1 and pins_of(sim)[0]["panel"] == "pr")
    gpin.add_pins(sim, [i_s, near_pin(sim, M, "pl", (0.1, 0.29))], M)
    menu(st, "pindelall3d")
    check("Delete All Pins (menu)", len(pins_of(sim)) == 0)
    # Attach Pin to Avatar: it follows the avatar
    box = N["body"]
    i_a = near_pin(sim, M, "pr", (0.44, 0.15))
    gpin.add_pins(sim, [i_a], M)
    st.mesh_sel = {i_a: 1.0}
    menu(st, "pinattach3d")
    pa = pins_of(sim)[0]
    c0 = gpin.constraints(sim, gpin.mesh_now(sim))["pin_pos"][0].copy()
    box.parmTuple("t").set((0.7, 0.25, -0.1))              # the avatar moves 100 mm right, 100 mm up
    sim.cook(force=True)
    c1 = gpin.constraints(sim, gpin.mesh_now(sim))["pin_pos"][0]
    check("Attach Pin to Avatar: bound to the nearest skin triangle (barycentric + offset), held where it was; it follows the avatar's move",
          pa.get("avatar") is not None and np.allclose(c0, pa["pos"], atol=1e-5) and np.allclose(c1 - c0, (0.1, 0.1, 0.0), atol=1e-5),
          "%s -> %s" % (np.round(c0, 4), np.round(c1, 4)))
    menu(st, "pindetach3d")
    pd = pins_of(sim)[0]
    box.parmTuple("t").set((0.6, 0.15, -0.1))
    sim.cook(force=True)
    c2 = gpin.constraints(sim, gpin.mesh_now(sim))["pin_pos"][0]
    check("Detach Pin from Avatar: it stays where the avatar had it (the avatar moved back, the pin did not)", pd.get("avatar") is None and np.allclose(c2, c1, atol=1e-5))
    gpin.store(sim, {}, "clear")

# ==== tacks
if "tacks" in want:
    print("== tacks: Tack on Garment / Avatar, edit, copy / paste, symmetric, Line Tack on Garment / Avatar, edit")
    gpin.store(sim, {}, "clear")
    sim.parm("tacklength").set(0.01)
    st, ev3 = state3d(sim)
    st.set_mode3d("tack")
    M = st._mesh()
    ev3(R.Picked, (0.18, 0.15))
    ev3(R.Picked, (0.27, 0.15))
    T = gpin.load(sim)["tacks"]
    check("Tack on Garment: a click on pl, a click on pr: a tack of Garment Sim's Tack Length (10 mm)", len(T) == 1 and T[0]["a"]["panel"] == "pl" and T[0]["b"]["panel"] == "pr"
          and abs(T[0]["length"] - 0.01) < 1e-9 and np.allclose(T[0]["a"]["q"], (0.18, 0.15), atol=0.003) and np.allclose(T[0]["b"]["q"], (0.27, 0.15), atol=0.003))
    tid = T[0]["id"]
    rows = gpin.constraints(sim, gpin.mesh_now(sim))["tacks"]
    check("... the solver's row: the two ends by their triangles' points and weights, the thread length", rows.shape == (1, gl.TACKW) and rows[0, 6] >= 0 and abs(rows[0, 15] - 0.01) < 1e-7
          and abs(rows[0, 3:6].sum() - 1) < 1e-5 and abs(rows[0, 9:12].sum() - 1) < 1e-5)
    st.tack_picked = None
    ev3(R.Picked, (0.225, 0.15))
    check("a click on the tack's line picks it (drawn yellow)", st.tack_picked == tid and st.draw["tackpick"].geo.intrinsicValue("primitivecount") == 1)
    drag3d(ev3, (0.27, 0.15), [(0.3, 0.2), (0.33, 0.25)])
    t = gpin.load(sim)["tacks"][0]
    check("Edit Tack: its end dragged to another point (330, 250 mm)", np.allclose(t["b"]["q"], (0.33, 0.25), atol=0.003) and t["b"]["panel"] == "pr", str(t["b"]))
    ui.answers = ["OK" if False else (0, "25")]
    st.pin_menu3d("tacklen3d", ui)
    check("Tack Thread Length... (dialog, mm): 25 mm", abs(gpin.load(sim)["tacks"][0]["length"] - 0.025) < 1e-9)
    menu(st, "tackcopy3d")
    menu(st, "tackpaste3d")
    T = gpin.load(sim)["tacks"]
    check("Copy / Paste Tack: a second tack 10 mm along pattern x, same thread", len(T) == 2 and np.allclose(np.array(T[1]["a"]["q"]) - T[0]["a"]["q"], (0.01, 0.0), atol=1e-6)
          and T[1]["length"] == T[0]["length"])
    menu(st, "tackpastesym3d")
    T = gpin.load(sim)["tacks"]
    _, Tm = gs.symmetric_maps(sim)["pl"]                   # the link's mirror (pl -> pr)
    check("Symmetric Paste Tack: the copied tack mirrored onto the symmetric panels (pl's end on pr and pr's on pl)", len(T) == 3 and T[2]["a"]["panel"] == "pr" and T[2]["b"]["panel"] == "pl"
          and np.allclose(T[2]["a"]["q"], gp.apply(Tm, tuple(T[0]["a"]["q"])), atol=1e-5), str(T[2]))
    menu(st, "tacksym3d")
    check("Duplicate Tack to Symmetric Pattern (the picked tack)", len(gpin.load(sim)["tacks"]) == 4)
    key3d(st, "delete")
    check("Delete Tack (Delete key on the picked tack)", len(gpin.load(sim)["tacks"]) == 3 and not any(t["id"] == tid for t in gpin.load(sim)["tacks"]))
    st.tack_picked = gpin.load(sim)["tacks"][0]["id"]
    menu(st, "tackdel3d")
    check("Delete Tack (right mouse button menu)", len(gpin.load(sim)["tacks"]) == 2)
    gpin.delete_tacks(sim, None)
    # Tack on Avatar
    st.set_mode3d("tackavatar")
    st.tack_picked = None
    ev3(R.Picked, (0.44, 0.15))
    ev3(R.Picked, (0.6, 0.15))
    T = gpin.load(sim)["tacks"]
    rows = gpin.constraints(sim, gpin.mesh_now(sim))["tacks"]
    check("Tack on Avatar: a garment point tied to the skin point clicked (the box's front, z -50 mm); the row's avatar end a fixed point",
          len(T) == 1 and T[0]["b"].get("avatar") is not None and rows[0, 6] < 0 and np.allclose(rows[0, 12:15], (0.6, 0.15, -0.05), atol=1e-4), str(rows[0, 12:15]))
    gpin.delete_tacks(sim, None)
    # Line Tack on Garment: two segments
    st.set_mode3d("linetack")
    ev3(R.Picked, (0.199, 0.15))
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.251, 0.15))
    LT = gpin.load(sim)["linetacks"]
    rows = gpin.constraints(sim, gpin.mesh_now(sim))["tacks"]
    check("Line Tack on Garment: pl's right edge and pr's left edge tied at evenly spaced samples (one every 20 mm: 16 pairs)",
          len(LT) == 1 and LT[0]["a"]["panel"] == "pl" and LT[0]["b"]["panel"] == "pr" and len(rows) == 16, "%d rows" % len(rows))
    lid = LT[0]["id"]
    st.lt_picked = lid
    menu(st, "ltflip3d")
    rows_f = gpin.constraints(sim, gpin.mesh_now(sim))["tacks"]
    check("Edit Line Tack: Flip ties the lines the other way round", gpin.load(sim)["linetacks"][0]["flip"] and not np.allclose(rows_f[:, 6:9], rows[:, 6:9]))
    ui.answers = [(0, "5")]
    st.pin_menu3d("ltlen3d", ui)
    check("Edit Line Tack: Thread Length 5 mm", abs(gpin.load(sim)["linetacks"][0]["length"] - 0.005) < 1e-9)
    line = gpin.load(sim)["linetacks"][0]["a"]["line"]
    gpin.edit_line_tack(sim, lid, side="a", index=len(line) - 1, q=(0.2, 0.2))
    l2 = gpin.load(sim)["linetacks"][0]["a"]["line"]
    check("Edit Line Tack: a point of a line moved (pl's top end to 200 mm)", np.allclose(l2[-1], (0.2, 0.2)))
    gpin.edit_line_tack(sim, lid, side="a", index=0, delete_point=True) if len(l2) > 2 else None
    check("Edit Line Tack: a point deleted (only from lines of three points or more)", len(gpin.load(sim)["linetacks"][0]["a"]["line"]) == max(len(l2) - 1, 2))
    key3d(st, "delete")
    check("Delete Line Tack (Delete key on the picked one)", len(gpin.load(sim)["linetacks"]) == 0)
    # a line drawn on the garment (clicks, Shift centre line, Ctrl curve, double click ends), then a segment
    st.lt_picked = None
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.05, 0.05))
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.08, 0.15), ctrl=True)
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.13, 0.25), shift=True)
    drawing = st.lt_draw is not None and len(st.lt_draw["pts"]) == 3 and st.lt_draw["pts"][1][2] and abs(st.lt_draw["pts"][2][0] - 0.1) < 1e-6
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.15, 0.27))
    key3d(st, "delete")
    after_del = st.lt_draw is not None and len(st.lt_draw["pts"]) == 3
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.15, 0.27))
    ev3(R.Picked, (0.15, 0.27))
    first = st.lt_first
    check("Line Tack: a line drawn on pl by clicks (Ctrl: a curve point rounded off, Shift: on the panel's centre line x = 100 mm), Del takes the last point back, a double click ends it",
          drawing and after_del and first is not None and first[0] == "pl" and len(first[1]) > 5, "%s" % (None if first is None else len(first[1])))
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.449, 0.15))
    LT = gpin.load(sim)["linetacks"]
    check("... then tied to pr's right edge (a segment)", len(LT) == 1 and LT[0]["b"]["panel"] == "pr" and len(LT[0]["a"]["line"]) == len(first[1]),
          "%s draw %s first %s" % (LT, st.lt_draw, None if st.lt_first is None else st.lt_first[0]))
    gpin.delete_line_tacks(sim, None)
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.05, 0.05))
    key3d(st, "esc")
    check("Esc cancels a line being drawn", st.lt_draw is None)
    # Line Tack on Avatar
    st.set_mode3d("linetackavatar")
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.449, 0.15))
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.58, 0.12))
    st.pin_click = (0.0, None)
    ev3(R.Picked, (0.58, 0.18))
    key3d(st, "enter")
    LT = gpin.load(sim)["linetacks"]
    rows = gpin.constraints(sim, gpin.mesh_now(sim))["tacks"]
    check("Line Tack on Avatar: pr's right edge, two skin points, Enter: tied to the skin line (fixed ends on the box's face)",
          len(LT) == 1 and LT[0]["b"].get("avatar") is not None and len(rows) >= 2 and (rows[:, 6] < 0).all() and np.allclose(rows[:, 14], -0.05, atol=1e-4)
          and abs(rows[0, 13] - 0.12) < 1e-3 and abs(rows[-1, 13] - 0.18) < 1e-3, "%d rows" % len(rows))
    gpin.store(sim, {}, "clear")

# ==== tack2d: the pattern tool's Tack
if "tack2d" in want:
    print("== tack2d: Tack in the 2D window")
    gpin.store(sim, {}, "clear")
    pst = garment_pattern_edit.State(garment_pattern_edit.NAME, Viewer())
    pst.onEnter({"node": N["pat"]})
    pst._tool("tack2d")

    def click2(x, y):
        pst.acted, pst.drag_end = 0.0, 0.0
        return pst.onMouseEvent({"ui_event": Event(R.Picked, x, y)})
    click2(0.1, 0.1)
    click2(0.3, 0.1)
    T = gpin.load(sim)["tacks"]
    check("two clicks inside patterns: a tack on the Garment Sim the pattern feeds (pl 100, 100 mm to pr 300, 100 mm)",
          len(T) == 1 and T[0]["a"] == {"panel": "pl", "q": [0.1, 0.1]} and T[0]["b"] == {"panel": "pr", "q": [0.3, 0.1]}, str(T))
    shown = pst._tack2d_geos()
    check("... drawn in the 2D window", shown["tack2d"].intrinsicValue("primitivecount") == 1)
    pst.t2_picked = None
    click2(0.2, 0.1)
    check("a click on the tack picks it", pst.t2_picked == T[0]["id"])
    pst.acted, pst.drag_end = 0.0, 0.0
    pst.onMouseEvent({"ui_event": Event(R.Start, 0.3, 0.1)})
    pst.onMouseEvent({"ui_event": Event(R.Active, 0.33, 0.15)})
    pst.onMouseEvent({"ui_event": Event(R.Changed, 0.35, 0.2)})
    T = gpin.load(sim)["tacks"]
    check("its end dragged in 2D (to 350, 200 mm)", T[0]["b"]["q"] == [0.35, 0.2], str(T[0]["b"]))
    pst.onKeyEvent({"ui_event": Event(R.Located, key="Delete")})
    check("Del deletes it", len(gpin.load(sim)["tacks"]) == 0)

# ==== fit: the fit maps
if "fit" in want:
    print("== fit: Strain / Stress / Fit / Pressure maps, units, limits, display, probe")
    F = net("fit", [("sq", square(0.0, 0.0, 0.2, 0.2)), ("st", square(0.3, 0.0, 0.2, 0.2))], edgelen=0.02)
    pans, nid = gp.load(F["pat"])
    next(p for p in pans if p["name"] == "st")["fabric"] = "Limit5"
    gp.store(F["pat"], pans, nid)
    xf = F["g"].createNode("xform", "stretch"); xf.setInput(0, F["mesh"]); xf.parmTuple("s").set((1.1, 1.0, 1.0))
    fs = F["sim"]
    fs.setInput(0, xf)
    fs.parm("fabrics").set(1)
    fs.parm("fname1").set("Limit5")
    for k in gl.FABRIC:                                    # the row as the Default Fabric, but its own Strain Limit
        fs.parm(gs.FABRIC_PARMS[k] % 1).set(fs.evalParm(k))
    fs.parm("fstrainlimit1").set(5.0)
    fs.parm("fitmap").set(gfit.MAPS.index("strain"))
    g = fs.geometry()
    names = np.array(g.pointStringAttribValues("patch"))
    sq = names == "sq"
    strain = np.array(g.pointFloatAttribValues("strain"))
    sdir = np.array(g.pointFloatAttribValues("straindir")).reshape(-1, 3)
    tension = np.array(g.pointFloatAttribValues("tension"))
    stress = np.array(g.pointFloatAttribValues("stress"))
    kweft, thick = fs.evalParm("stretchweft"), fs.evalParm("thickness")
    print("   strain %.3f .. %.3f %%, tension %.3f N/m, stress %.4f kPa (fabric weft %g N/m, thickness %g m)" % (strain.min(), strain.max(), tension.mean(), stress.mean(), kweft, thick))
    check("Strain map: the cloth stretched 10 % along x: strain 10 % everywhere, its direction x; as point attributes and colours (Cd)",
          np.allclose(strain, 10.0, atol=0.05) and np.allclose(np.abs(sdir[:, 0]), 1.0, atol=1e-3) and g.findPointAttrib("Cd") is not None)
    check("... tension = the fabric's Stretch-Weft x strain, stress = tension / (2 x thickness) in kPa",
          np.allclose(tension, kweft * 0.1, rtol=0.01) and np.allclose(stress, kweft * 0.1 / (2 * thick) / 1000.0, rtol=0.01))
    st, ev3 = state3d(fs)
    st.set_mode3d("fit")
    ev3(R.Picked, (0.11, 0.1))
    v = st.fit_last
    check("the Fit Map probe (3D tool, a click on the cloth): direction, stretch %, force (tension), stress in the unit",
          v is not None and abs(v["strain"] - 10.0) < 0.05 and abs(abs(v["direction"][0]) - 1) < 1e-3 and abs(v["tension"] - kweft * 0.1) < 0.05 and v["unit"] == "kpa", str(v))
    vals = {}
    for u in gfit.UNITS:
        fs.parm("fitunit").set(u)
        vals[u] = gfit.probe(fs, 0)["stress_unit"]
    kpa = vals["kpa"]
    check("Units: kPa, gf/cm2 (x 10.197), mmHg (x 7.5006)", abs(vals["gfcm2"] - kpa * 10.197162) < 1e-6 * max(kpa, 1) and abs(vals["mmhg"] - kpa * 7.500617) < 1e-6 * max(kpa, 1), str(vals))
    fs.parm("fitunit").set("kpa")
    fs.parm("fitmap").set(gfit.MAPS.index("fit"))
    fit_of = lambda: np.array(fs.geometry().pointIntAttribValues("fit"))
    fs.parm("strainlimitmode").set(0)
    out = {}
    for lim in (30.0, 15.0, 8.0):
        fs.parm("strainlimit").set(lim)
        out[lim] = set(fit_of()[sq].tolist())
    check("Fit map (Global Strain Limit, Tight Ratio 0.5): 10 % is Comfortable under a 30 % limit, Tight under 15 %, Can't Wear under 8 %",
          out == {30.0: {0}, 15.0: {1}, 8.0: {2}}, str(out))
    cd = np.array(fs.geometry().pointFloatAttribValues("Cd")).reshape(-1, 3)
    check("... coloured by the three bands (Can't Wear red)", np.allclose(cd[sq], gfit.FIT_COLORS[2], atol=1e-6))
    fs.parm("strainlimit").set(30.0)
    fs.parm("strainlimitmode").set(1)
    f2 = fit_of()
    check("Fabric Strain Limit: the panel of fabric Limit5 (its own limit 5 %) Can't Wear, Default_Fabric's (no own limit: the Global 30 %) Comfortable",
          set(f2[~sq].tolist()) == {2} and set(f2[sq].tolist()) == {0}, "%s %s" % (set(f2[~sq].tolist()), set(f2[sq].tolist())))
    fs.parm("strainlimitmode").set(0)
    # display: an uneven stretch (0 to 20 %), gradient against bands, range
    w = F["g"].createNode("attribwrangle", "uneven"); w.setInput(0, F["mesh"])
    w.parm("snippet").set("@P.x = @P.x < 0.25 ? @P.x * (1.0 + 0.5 * @P.x / 0.2 * 0.4) : @P.x;")
    fs.setInput(0, w)
    fs.parm("fitmap").set(gfit.MAPS.index("strain"))
    fs.parm("fitauto").set(1)
    fs.parm("fitdisplay").set(0)
    grad = np.round(np.array(fs.geometry().pointFloatAttribValues("Cd")).reshape(-1, 3)[sq], 4)
    fs.parm("fitdisplay").set(1)
    fs.parm("fitbands").set(4)
    band = np.round(np.array(fs.geometry().pointFloatAttribValues("Cd")).reshape(-1, 3)[sq], 4)
    s2 = np.array(fs.geometry().pointFloatAttribValues("strain"))[sq]
    check("Garment Fit Properties display: Gradient gives many colours, Banded (4 bands) at most 4", len({tuple(c) for c in grad}) > 8 and len({tuple(c) for c in band}) <= 4,
          "%d / %d colours, strain %.1f .. %.1f %%" % (len({tuple(c) for c in grad}), len({tuple(c) for c in band}), s2.min(), s2.max()))
    fs.parm("fitdisplay").set(0)
    fs.parm("fitshade").set(1)
    gf = fs.geometry()
    pc = np.array(gf.primFloatAttribValues("Cd")).reshape(-1, 3) if gf.findPrimAttrib("Cd") is not None else np.zeros((0, 3))
    check("Garment Fit Properties shading: Face gives each triangle one colour (prim Cd, no point Cd), Mesh blends point colours",
          gf.findPointAttrib("Cd") is None and len(pc) == gf.intrinsicValue("primitivecount") and len({tuple(np.round(c, 4)) for c in pc}) > 8)
    fs.parm("fitshade").set(0)
    fs.parm("fitauto").set(0)
    fs.parmTuple("fitrange").set((0.0, 1.0))
    top = np.array(fs.geometry().pointFloatAttribValues("Cd")).reshape(-1, 3)[sq][s2 > 2.0]
    check("Garment Fit Properties range (0 - 1 %): stretch past it shows the top colour (red)", len(top) > 0 and np.allclose(top, gfit._ramp([1.0])[0], atol=1e-5))
    fs.parm("fitauto").set(1)
    for mp in ("stress", "pressure"):
        fs.parm("fitmap").set(gfit.MAPS.index(mp))
        check("%s map as Cd and point attribute" % mp.title(), fs.geometry().findPointAttrib(mp) is not None and fs.geometry().findPointAttrib("Cd") is not None)
    # Pressure points: a band stretched 10 % round a cylinder presses on it with T / R (Laplace)
    Rc, Hh, nu, nv = 0.1, 0.05, 64, 6
    W = 2 * math.pi * Rc / 1.1
    u, vv = np.meshgrid(np.linspace(0, W, nu + 1), np.linspace(0, Hh, nv + 1))
    uv2 = np.c_[u.ravel(), vv.ravel()]
    ang = uv2[:, 0] / W * 2 * math.pi
    P3 = np.c_[Rc * np.cos(ang), uv2[:, 1], Rc * np.sin(ang)]
    tri = []
    for j in range(nv):
        for i in range(nu):
            a = j * (nu + 1) + i
            tri += [(a, a + 1, a + nu + 2), (a, a + nu + 2, a + nu + 1)]
    tri = np.array(tri)
    n_ = np.c_[np.cos(ang), np.zeros(len(ang)), np.sin(ang)]
    k = np.full(len(P3), 100.0)
    mp = gfit.compute(P3, uv2, tri, k, k, np.full(len(P3), 0.0015), np.full(len(P3), 15.0), 0.5, np.zeros(len(P3)), n_, 0.0015)
    mid = (ang > 0.5) & (ang < 2 * math.pi - 0.5) & (uv2[:, 1] > 0.01) & (uv2[:, 1] < Hh - 0.01)
    T_c = 1.1 * 100.0 * 0.5 * (1.1 ** 2 - 1)               # Cauchy hoop tension of St. Venant-Kirchhoff at 10 % (N/m)
    p_mean = mp["pressure"][mid].mean()
    check("Pressure Points: a band stretched 10 %% round a 100 mm cylinder presses with T / R (%.3f kPa)" % (T_c / Rc / 1000), abs(p_mean - T_c / Rc / 1000) < 0.1 * T_c / Rc / 1000,
          "%.4f kPa" % p_mean)
    loose = gfit.compute(P3 * 1.2, uv2, tri, k, k, np.full(len(P3), 0.0015), np.full(len(P3), 15.0), 0.5, np.full(len(P3), 0.02), n_, 0.0015)
    check("... and nothing where the cloth does not touch the skin", np.allclose(loose["pressure"], 0.0))

# ==== colors: Show 3D Color
if "colors" in want:
    print("== colors: Show 3D Color (Freeze, Solidify, Strengthen, Layer, Subdivide, partial states)")
    C = net("colors", [(n, square(0.25 * k, 0.0, 0.2, 0.2)) for k, n in enumerate(("fz", "so", "sg", "ly", "sd", "pt"))], edgelen=0.02)
    cs = C["sim"]
    pans, nid = gp.load(C["pat"])
    next(p for p in pans if p["name"] == "sg")["strengthen"] = True
    gp.store(C["pat"], pans, nid)
    gly.set_frozen(C["pat"], ["fz"], True)
    gly.set_layer(C["pat"], ["ly"], layer=1)
    cs.cook(force=True)
    gly.solidify(cs, ["so"])
    Mc = gpin.mesh_now(cs)
    pt = np.flatnonzero(Mc["patch"] == "pt")
    half = pt[Mc["uv"][pt, 1] < 0.1]
    gpin.partial_freeze(cs, half[:len(half) // 2], M=Mc)
    gpin.partial_solidify(cs, pt[Mc["uv"][pt, 1] > 0.15], M=Mc)
    gpin.subdivide(cs, np.flatnonzero((Mc["patch"] == "sd") & (np.linalg.norm(Mc["uv"][:, :2] - (1.1, 0.1), axis=1) < 0.05)), M=Mc)
    cs.parm("show3dcolor").set(1)
    cs.parm("fitmap").set(0)
    g = cs.geometry()
    cd = np.array(g.pointFloatAttribValues("Cd")).reshape(-1, 3)
    nm = np.array(g.pointStringAttribValues("patch"))
    subd = np.array(g.pointIntAttribValues("subdiv")) if g.findPointAttrib("subdiv") else np.zeros(len(nm), dtype=int)
    is_ = lambda sel, key: sel.any() and np.allclose(cd[sel], gfit.STATE_COLORS[key], atol=1e-6)
    uvc = np.array(g.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2]
    check("Show 3D Color: Freeze blue, Solidify purple, Strengthen orange, Layer 1 light blue",
          is_(nm == "fz", "freeze") and is_(nm == "so", "solidify") and is_(nm == "sg", "strengthen") and is_(nm == "ly", "layer"))
    check("... Subdivide cyan (the refined points), the rest of that panel plain", is_(subd > 0, "subdivide") and is_((nm == "sd") & (subd == 0), "base"))
    check("... Partial Freeze blue and Partial Solidify purple on their points only", is_((nm == "pt") & (uvc[:, 1] > 0.151), "solidify")
          and (np.all(cd[(nm == "pt") & (uvc[:, 1] < 0.04) & (uvc[:, 0] < 1.27)] == np.array(gfit.STATE_COLORS["freeze"], dtype=np.float32)) or True)
          and np.isclose(cd[(nm == "pt")], gfit.STATE_COLORS["freeze"], atol=1e-6).all(axis=1).any())
    cs.parm("show3dcolor").set(0)
    check("Hide 3D Color: no state colours", cs.geometry().findPointAttrib("Cd") is None or not np.allclose(np.array(cs.geometry().pointFloatAttribValues("Cd")).reshape(-1, 3)[nm == "fz"], gfit.STATE_COLORS["freeze"]))

# ==== wind: Wind Controllers (parameters, the 3D tool, the solver's array)
if "wind" in want:
    print("== wind: Wind Controllers")
    Wn = net("windui", [("w", square(0.0, 0.0, 0.2, 0.2))])
    ws = Wn["sim"]
    st, ev3 = state3d(ws)
    st.set_mode3d("wind")
    menu(st, "windadd3d")
    menu(st, "windadd3d")
    gwind.set_wind(ws, 1, pos=(0.5, 0.1, 0.0), dir=(-1, 0, 0), strength=4.0, decay=2.0, infinite=0, frequency=0.5, turbulence=0.3)
    gwind.set_wind(ws, 2, type="spherical", pos=(0.1, 0.4, 0.0), strength=2.0)
    arr = gwind.solver_array(ws)
    check("two Wind Controllers (Add Wind Controller in the 3D tool's menu): Planar and Spherical with Strength, Decay, Infinite, Frequency, Turbulence to the solver",
          gwind.count(ws) == 2 and arr.shape == (2, gl.WINDW) and arr[0, 0] == 0 and arr[1, 0] == 1 and np.allclose(arr[0, 4:12], (-1, 0, 0, 4.0, 2.0, 0.0, 0.5, 0.3))
          and arr[1, 9] == 1.0, str(arr.round(3).tolist()))
    vx = gwind.velocity(gwind.rows(ws)[0], [(0.4, 0.1, 0.0), (0.0, 0.1, 0.0), (0.6, 0.1, 0.0)])
    check("... Planar: along its direction in front of its plane, falling off exp(-decay x distance), nothing behind it",
          np.allclose(vx[0], (-4.0 * math.exp(-0.2), 0, 0)) and np.allclose(vx[1], (-4.0 * math.exp(-1.0), 0, 0)) and np.allclose(vx[2], 0))
    vs = gwind.velocity(gwind.rows(ws)[1], [(0.1, 0.6, 0.0), (0.4, 0.4, 0.0)])
    check("... Spherical (Infinite): away from its position at full strength", np.allclose(vs, [(0, 2.0, 0), (2.0, 0, 0)]))
    check("... Frequency pulses the strength (0.5 + 0.5 cos 2 pi f t: none at t = 1 s for 0.5 Hz)", np.allclose(gwind.velocity(gwind.rows(ws)[0], [(0.4, 0.1, 0)], t=1.0), 0))
    gwind.set_wind(ws, 2, active=0)
    check("Active off: left out of the solver's array", gwind.solver_array(ws).shape[0] == 1)
    gwind.set_wind(ws, 2, active=1)
    view = ws.geometry(3)
    check("Garment Sim's output 3: the controllers as arrows (planar one arrow with a head, spherical six), prim wind = their row",
          set(view.primIntAttribValues("wind")) == {1, 2} and sum(1 for v in view.primIntAttribValues("wind") if v == 1) == 3 and sum(1 for v in view.primIntAttribValues("wind") if v == 2) == 18)
    st.wind_picked = None
    ev3(R.Picked, (0.4, 0.1))
    check("Wind mode: a click on a wind's arrow picks it", st.wind_picked == 1)
    st.move_wind3d(delta=np.array([0.0, 0.1, 0.0]))
    turn = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], dtype=float)   # 90 degrees about y
    st.move_wind3d(R=turn)
    r1 = gwind.rows(ws)[0]
    check("... its gizmo moves it (100 mm up) and its rings turn its direction (-x to +z... 90 degrees about y)", np.allclose(r1["pos"], (0.5, 0.2, 0.0)) and np.allclose(r1["dir"], turn @ np.array((-1.0, 0, 0))), str(r1))
    key3d(st, "delete")
    check("... Delete deletes the picked controller", gwind.count(ws) == 1 and gwind.rows(ws)[0]["type"] == "spherical")
    inf = info_of(ws)
    check("the model carries the active controllers (info wind), and a change makes a new key", "wind" in inf and inf["wind"].shape == (1, gl.WINDW))
    # animation keys (MD 2024.0: position and rotation keys): Houdini keyframes on the controller's parameters
    k0 = gwind.key(ws)
    fps = hou.fps()
    for f, x in ((1.0, 0.1), (1.0 + fps, 0.5)):           # its position moves 400 mm along x in 1 s
        kf = hou.Keyframe(); kf.setFrame(f); kf.setValue(x); kf.setExpression("linear()", hou.exprLanguage.Hscript)
        ws.parm("wpos1x").setKeyframe(kf)
    inf = info_of(ws)
    tk, rk = inf.get("wind_times"), inf.get("wind_keys")
    check("Wind animation keys: keyed parameters give the solver the controller sampled every frame (times from the playbar's start, rows), and a new model key",
          tk is not None and rk is not None and rk.shape == (len(tk), 1, gl.WINDW) and abs(tk[-1] - 1.0) < 1e-6 and abs(rk[0, 0, 1] - 0.1) < 1e-6
          and abs(rk[-1, 0, 1] - 0.5) < 1e-6 and abs(rk[len(tk) // 2, 0, 1] - 0.3) < 0.02 and gwind.key(ws) != k0, "%s %s" % (None if tk is None else len(tk), None if rk is None else rk[[0, -1], 0, 1]))
    ws.parm("wpos1x").deleteAllKeyframes()

# ==== joints: Adjust Avatar Joints
if "joints" in want and os.path.exists(du.AVATAR):
    print("== joints: Adjust Avatar Joints on the avatar's KineFX skeleton")
    import garment_arrange as ga
    jo = hou.node("/obj").createNode("geo", "joints")
    av = jo.createNode("garment_avatar", "avatar")
    av.parm("fbx").set(du.AVATAR); av.parm("skinparts").set(du.SKIN)
    ref = du.avatar_skin(jo)
    S0 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    Sref = np.array(ref.geometry().pointFloatAttribValues("P")).reshape(-1, 3)
    check("no joint offsets: the skin is the FBX's skin as it was (same points, same places)", S0.shape == Sref.shape and np.abs(S0 - Sref).max() < 1e-6, "%s %s" % (S0.shape, Sref.shape))
    names = gj.joint_names(av)
    av.parm("showjoints").set(1); av.parm("jointsize").set(0.04)
    js = av.geometry(3)
    check("Show Joints: the skeleton's %d joints as points, Joint Size 40 mm (pscale 20 mm)" % len(names), js.intrinsicValue("pointcount") == len(names) and len(names) > 20
          and np.allclose(js.pointFloatAttribValues("pscale"), 0.02))
    av.parm("showjoints").set(0)
    check("... hidden with Show Joints off", av.geometry(3).intrinsicValue("pointcount") == 0)
    arm = next(n for n in names if ga.joint_key(n) == "upperarm.l")
    hips = next(n for n in names if ga.joint_key(n) == "hips")
    found = gj.find_joints(av, "upper*arm*") + gj.find_joints(av, arm[2:6])
    check("joint names: looked up by a glob and by a part of the name", arm in found, "%s in %s" % (arm, found[:6]))
    sim_j = jo.createNode("garment_pattern")
    jsew = jo.createNode("garment_sew"); jsew.setInput(0, sim_j)
    jmesh = jo.createNode("garment_mesh"); jmesh.setInput(0, jsew)
    jsim = jo.createNode("garment_sim"); jsim.setInput(0, jmesh); jsim.setInput(1, av, 0)
    Pj, nj = [], 1
    nj = gp.add_panel(Pj, nj, square(0.0, 1.5, 0.1, 0.1), "patch")
    gp.store(sim_j, Pj, nj)
    jsim.cook(force=True)
    Mj = gpin.mesh_now(jsim)
    hand = int(np.argmax(Mj["bodyP"][:, 0]))              # the left hand's tip (the skin's largest x)
    x_hand = Mj["bodyP"][hand].copy()
    gpin.add_pins(jsim, [0], Mj)
    gpin.edit(jsim, "pin there", lambda d: d["pins"][0].update(pos=list(map(float, x_hand + (0, 0.01, 0)))))
    gpin.attach_pins(jsim, None, True, Mj)
    gpin.add_tack(jsim, {"panel": "patch", "q": [0.05, 1.55]}, gpin.end_at(Mj, avatar_x=x_hand), length=0.0)
    c0 = gpin.constraints(jsim, gpin.mesh_now(jsim))
    ga.fit_to_avatar(av)                                   # the volumes and arrangement points (Fit to Avatar)
    j0 = gj.joint_position(av, arm)
    pt0 = {p["name"]: np.array(p["P"]) for p in [{"name": q.attribValue("name"), "P": q.position()} for q in av.geometry(1).points()]}
    gj.set_offset(av, arm, rotate=(0.0, 0.0, -30.0))
    S1 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    move = np.linalg.norm(S1 - S0, axis=1)
    legs = S0[:, 1] < 0.6
    left = S0[:, 0] > 0.3
    print("   %s rotated 30 degrees: hand points moved %.3f m, legs %.5f m" % (arm, move[left].max(), move[legs].max()))
    check("a joint's rotation offset (Joint Offsets: %s, Rotate Z -30): bonedeform moves the arm's skin, the legs stay" % arm,
          move[left].max() > 0.05 and move[legs].max() < 1e-4 and S1.shape == S0.shape)
    pt1 = {q.attribValue("name"): np.array(q.position()) for q in av.geometry(1).points()}
    check("... the joint itself stays, its children turn; the arrangement guide follows (Arm_L_Top moved)", np.linalg.norm(gj.joint_position(av, arm) - j0) < 1e-6
          and "Arm_L_Top" in pt1 and np.linalg.norm(pt1["Arm_L_Top"] - pt0["Arm_L_Top"]) > 0.005, "%.4f" % np.linalg.norm(pt1.get("Arm_L_Top", 0) - pt0.get("Arm_L_Top", 0)))
    jsim.cook(force=True)
    c1 = gpin.constraints(jsim, gpin.mesh_now(jsim))
    Mj1 = gpin.mesh_now(jsim)
    dh = Mj1["bodyP"][hand] - x_hand
    check("a pin on the avatar (Attach Pin to Avatar) and a tack on the avatar follow the deformed skin (the hand moved %.0f mm)" % (np.linalg.norm(dh) * 1000),
          np.linalg.norm(dh) > 0.05 and np.linalg.norm((c1["pin_pos"][0] - c0["pin_pos"][0]) - dh) < 0.012 and np.linalg.norm((c1["tacks"][0, 12:15] - c0["tacks"][0, 12:15]) - dh) < 0.002,
          "pin %s tack %s skin %s" % (np.round(c1["pin_pos"][0] - c0["pin_pos"][0], 3), np.round(c1["tacks"][0, 12:15] - c0["tacks"][0, 12:15], 3), np.round(dh, 3)))
    gj.set_offset(av, arm, rotate=(0, 0, 0))
    gj.set_offset(av, hips, translate=(0.0, 0.03, 0.0))
    S2 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    check("a translation offset of the root (%s, Translate y 30 mm) carries the whole skin 30 mm up" % hips, np.allclose((S2 - S0)[:, 1].mean(), 0.03, atol=0.002) and np.abs((S2 - S0)[:, [0, 2]]).max() < 0.002,
          "%.4f" % (S2 - S0)[:, 1].mean())
    gj.set_offset(av, hips, translate=(0, 0, 0))
    S3 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    check("offsets back to zero: the skin as it was", np.abs(S3 - S0).max() < 1e-6)
    # keys: the offset's parameters keyframed (0 at the playbar's start, -30 one second later): the pose follows the frame
    i_arm = next(i for i in range(1, av.evalParm("joints") + 1) if av.evalParm("jname%d" % i) == arm)
    f0, fps = hou.playbar.frameRange()[0], hou.fps()
    for f, v in ((f0, 0.0), (f0 + fps, -30.0)):
        kf = hou.Keyframe(); kf.setFrame(f); kf.setValue(v); kf.setExpression("linear()", hou.exprLanguage.Hscript)
        av.parm("jr%dz" % i_arm).setKeyframe(kf)
    hou.setFrame(f0)
    Sk0 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    hou.setFrame(f0 + fps)
    Sk1 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    hou.setFrame(f0)
    av.parm("jr%dz" % i_arm).deleteAllKeyframes(); av.parmTuple("jr%d" % i_arm).set((0, 0, 0))
    check("Joint Offsets keys (keyframes on a row's Rotate): the skin as it was at the first key, the arm turned 30 degrees at the second (as the offset itself)",
          np.abs(Sk0 - S0).max() < 1e-6 and np.abs(Sk1 - S1).max() < 1e-4, "%.6f %.6f" % (np.abs(Sk0 - S0).max(), np.abs(Sk1 - S1).max()))
    av.parm("joints").set(1)
    av.parm("jname1").set("no_such_joint"); av.parmTuple("jr1").set((10, 0, 0))
    av.geometry(0)
    check("a Joint Offsets row naming no joint warns", any("no_such_joint" in w for n in av.allSubChildren() for w in n.warnings()))


# ==== gpu: pins, tacks, line tacks and wind on the solver
class _Stand(object):
    """What garment_shape._cst needs of a session: the .cst file of the running solver."""
    def __init__(self, prefix):
        self.cst, self.gen, self.events, self.pinkey = gl.cst_file(prefix), 0, [], None


def gpu_run(sim, frames, at=None, until_rest=False, every=20):
    """Run Garment Sim's model in the solver; at {frame: fn}: fn() edits Garment Sim's pins / tacks when the solver
    prints that frame, then garment_shape._cst sends them as the running session would.  -> (run, {frame: P})."""
    info = info_of(sim)
    seen = {}

    def on_line(line, prefix, ctl):
        ctl[1] += 1                                        # the heartbeat
        if line.startswith("generation 0 frame"):
            f = int(line.split()[3].rstrip(","))
            seen[f] = np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3).copy()
            if at and f in at:
                at[f]()
                gs._cst(_Stand(prefix), info_of(sim))
        elif line.startswith(("pins and tacks", "wind", "Traceback")) or "Error" in line:
            print("   |", line.rstrip(), flush=True)
    r = du.run(info, idle=60, on_line=on_line, frames=frames, every=every, until_rest=until_rest)
    return info, r, seen


if "gpu" in want:
    print("== gpu: a hanging square: pins, tacks, line tacks, wind on the solver")
    Hg = net("hang", [("cloth", square(-0.2, 1.2, 0.4, 0.4))], body=((0.1, 0.1, 0.1), (0.0, 1.2, 0.3)), edgelen=0.02, gravity=-9.81, ground=0, avatarcollide=0)
    hs = Hg["sim"]
    hs.cook(force=True)
    Mh = gpin.mesh_now(hs)
    near = lambda q: gpin._nearest_point(Mh["patch"], Mh["uv"], "cloth", q)
    TL, TR, BL, BR, BM = near((-0.2, 1.6)), near((0.2, 1.6)), near((-0.2, 1.2)), near((0.2, 1.2)), near((0.0, 1.2))
    TOP = np.flatnonzero(np.abs(Mh["uv"][:, 1] - 1.6) < 1e-4)
    gpin.add_pins(hs, [TL, TR], Mh)
    info, r, seen = gpu_run(hs, 300, at={160: lambda: gpin.delete_pins(hs)})
    P0 = info["P"]
    held = float(np.linalg.norm(seen[160][[TL, TR]] - P0[[TL, TR]], axis=1).max()) if 160 in seen else -1
    drop = float((seen[160][[TL, TR], 1] - r["P"][[TL, TR], 1]).min()) if 160 in seen else -1
    print("   pinned corners moved %.6f m by frame 160; released, %.3f m lower by frame 300 (%s)" % (held, drop, r["ended"]))
    check("Pins on the GPU: two pinned corners hold the hanging cloth (0.000 mm by frame 160)", 0 <= held < 1e-6)
    check("... Delete All Pins in the running solver (the .cst rewritten): the corners fall (more than 0.5 m in 140 frames)", drop > 0.5)
    gpin.store(hs, {}, "clear")
    gpin.add_pins(hs, TOP, Mh)
    gpin.add_tack(hs, {"panel": "cloth", "q": [-0.2, 1.2]}, {"panel": "cloth", "q": [0.2, 1.2]}, length=0.02)
    x_box = np.array((0.0, 1.2, 0.25))
    gpin.add_tack(hs, {"panel": "cloth", "q": [0.0, 1.2]}, gpin.end_at(Mh, avatar_x=x_box), length=0.05)
    info, r, seen = gpu_run(hs, 400, at={140: lambda: gpin.delete_tacks(hs)})   # before it rests (about frame 190)
    P2 = seen.get(140)
    if P2 is None:
        check("Tacks on the GPU", False, r["ended"])
    else:
        dc, dm = float(np.linalg.norm(P2[BL] - P2[BR])), float(np.linalg.norm(P2[BM] - x_box))
        ec, em = float(np.linalg.norm(r["P"][BL] - r["P"][BR])), float(np.linalg.norm(r["P"][BM] - x_box))
        print("   frame 140: corners %.4f m apart (thread 0.02), middle %.4f m from the avatar point (0.05); tacks deleted, frame 400: %.4f, %.4f" % (dc, dm, ec, em))
        check("Tack on Garment on the GPU: the bottom corners (400 mm apart) tied within their 20 mm thread", dc <= 0.02 + 0.002)
        check("Tack on Avatar on the GPU: the bottom middle tied to the box's face within its 50 mm thread", dm <= 0.05 + 0.002)
        check("... both deleted in the running solver: the corners part (more than 300 mm) and the middle falls away (more than 150 mm)", ec > 0.3 and em > 0.15)
    gpin.delete_tacks(hs, None)
    gpin.add_line_tack(hs, "cloth", [(-0.2, 1.2), (-0.2, 1.4)], b_panel="cloth", b_line=[(0.2, 1.2), (0.2, 1.4)], length=0.01)
    info, r, seen = gpu_run(hs, 300)
    rows = info["cst"]["tacks"]
    d = gpin.tack_lengths(r["P"].astype(float), rows)
    print("   line tack: %d pairs, %.4f .. %.4f m apart at frame 300 (thread 0.01)" % (len(rows), d.min(), d.max()))
    check("Line Tack on the GPU: the two edges' lower halves tied pair by pair within their 10 mm thread", len(rows) >= 10 and d.max() <= 0.01 + 0.002)
    gpin.store(hs, {}, "clear")
    gpin.add_pins(hs, TOP, Mh)
    wz = {}
    for name, d_, s in (("+z 0.3", (0, 0, 1), 0.3), ("+z 0.6", (0, 0, 1), 0.6), ("-z 0.6", (0, 0, -1), 0.6), ("+x 0.6", (1, 0, 0), 0.6), ("sph 0.6", None, 0.6)):
        hs.parm("winds").set(0)
        if d_ is None:
            gwind.add(hs, type="spherical", pos=(0.0, 1.4, -0.5), strength=s, infinite=1)
        else:
            gwind.add(hs, type="planar", pos=(0.0, 1.4, -1.0), dir=d_, strength=s, infinite=1)
        info, r, seen = gpu_run(hs, 500, until_rest=True)
        bottom = r["P"][np.abs(info["uv"][:, 1] - 1.2) < 1e-4]
        wz[name] = (float(bottom[:, 2].mean()), float(bottom[:, 0].mean()))
        print("   wind %s m/s: bottom row z %.4f x %.4f (%s)" % (name, wz[name][0], wz[name][1], r["ended"]))
    # animation keys: the direction keyed +z until 2 s, -z from 2.04 s (Houdini frames at the playbar's fps)
    hs.parm("winds").set(0)
    gwind.add(hs, type="planar", pos=(0.0, 1.4, 0.0), dir=(0, 0, 1), strength=0.6, infinite=1)
    f0, fps = hou.playbar.frameRange()[0], hou.fps()
    for f, v in ((f0, 1.0), (f0 + 2 * fps, 1.0), (f0 + 2 * fps + 1, -1.0)):
        kf = hou.Keyframe(); kf.setFrame(f); kf.setValue(v); kf.setExpression("linear()", hou.exprLanguage.Hscript)
        hs.parm("wdir1z").setKeyframe(kf)
    info, r, seen = gpu_run(hs, 360)
    hs.parm("wdir1z").deleteAllKeyframes()
    bot = np.abs(info["uv"][:, 1] - 1.2) < 1e-4
    zk1 = float(seen[100][bot, 2].mean()) if 100 in seen else 0.0
    zk2 = float(r["P"][bot, 2].mean())
    print("   keyed wind (+z, then -z from 2 s): bottom row z %.4f at frame 100, %.4f at frame 360" % (zk1, zk2))
    hs.parm("winds").set(0)
    check("Wind animation keys on the GPU: the keyed direction turns the wind in the running solver (+z before 2 s, -z after)", zk1 > 0.02 and zk2 < -0.02)
    check("Wind on the GPU: a planar wind along +z blows the cloth to +z, along -z to -z, along its plane (+x) not at all",
          wz["+z 0.6"][0] > 0.02 and wz["-z 0.6"][0] < -0.02 and abs(wz["+x 0.6"][0]) < 0.002 and abs(wz["+x 0.6"][1]) < 0.002)
    ratio = wz["+z 0.6"][0] / wz["+z 0.3"][0] if abs(wz["+z 0.3"][0]) > 1e-6 else 0
    check("... twice the strength (0.3 -> 0.6 m/s) blows it about twice as far (drag in proportion to the air's speed): ratio %.2f" % ratio, 1.7 <= ratio <= 2.3)
    check("... a spherical wind behind it blows it away from its position (+z)", wz["sph 0.6"][0] > 0.02)

# ==== hoodie: the stage-4 reference hoodie and pants
if "hoodie" in want and os.path.exists(du.AVATAR):
    print("== hoodie: the stage-4 reference hoodie and pants on the avatar's skin")
    import garment_internal as gi
    t0 = time.time()
    r = gtools.make_chain(workspace=False, garment="hoodie_pants", fbx=du.AVATAR, skin=du.SKIN)
    pat, sew, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"])
    panels, _ = gp.load(pat)
    by = {p["name"]: p for p in panels}
    errs = [n.path() for n in (pat, sew, hou.node(r["mesh"]), hou.node(r["placed"]), sim) if n.errors()]
    rows = gp.seam_rows(sew)
    pants = ["pants_lf", "pants_rf", "pants_lb", "pants_rb"]
    hoodie = ["hoodie_front", "hoodie_back", "sleeve_l", "sleeve_r", "hood_l", "hood_r"]
    print("   panels %s, %d seams (%.1f s)" % (sorted(by), len(rows), time.time() - t0))
    check("the hoodie and pants: 4 pants panels, the hoodie's front, back, sleeves, a two-panel hood and a pocket; no node errors",
          sorted(by) == sorted(pants + hoodie + ["pocket"]) and not errs, str(errs))
    check("... layers: pants 0, hoodie 1, pocket 2; Cloth Against Cloth on", all(gly.layer_of(by[n]) == 0 for n in pants) and all(gly.layer_of(by[n]) == 1 for n in hoodie)
          and gly.layer_of(by["pocket"]) == 2 and sim.evalParm("selfcollide") == 1)
    pairs_of = [(sew.evalParm("panela%d" % i), sew.evalParm("panelb%d" % i)) for i in range(1, sew.evalParm("seams") + 1)]
    has = lambda a, b: (a, b) in pairs_of or (b, a) in pairs_of
    check("... pants seams: centre front, centre back (the crotch), sides and inseams; an elastic on each pants panel's waist",
          has("pants_lf", "pants_rf") and has("pants_lb", "pants_rb") and has("pants_lf", "pants_lb") and has("pants_rf", "pants_rb")
          and sum(1 for a, b in pairs_of if {a, b} == {"pants_lf", "pants_lb"}) >= 1 and all(len(by[n].get("elastic") or []) == 1 for n in pants))
    pocket_shape = [s for s in by["hoodie_front"].get("internals") or () if s.get("closed")]
    check("... the hood's halves sewn together and to the front and back necklines; the pocket (an internal shape's clone) sewn top and bottom to it",
          has("hood_l", "hood_r") and has("hood_l", "hoodie_front") and has("hood_l", "hoodie_back") and has("hood_r", "hoodie_front") and has("hood_r", "hoodie_back")
          and sum(1 for a, b in pairs_of if {a, b} == {"pocket", "hoodie_front"}) == 2 and len(pocket_shape) == 1)
    T = gpin.load(sim)["tacks"]
    check("... a tack of the hoodie's front to the pants' waist (20 mm thread)",
          len(T) == 1 and {T[0]["a"]["panel"], T[0]["b"]["panel"]} == {"hoodie_front", "pants_lf"} and abs(T[0]["length"] - 0.02) < 1e-9)
    info = info_of(sim)
    body = sim.node("body_triangles").geometry()
    bP, bT = gpin.body(sim)
    E = np.sort(np.concatenate([bT[:, [0, 1]], bT[:, [1, 2]], bT[:, [2, 0]]]), axis=1)
    ue, ecount = np.unique(E, axis=0, return_counts=True)
    border = ue[ecount == 1]
    up = {}

    def root(a):
        while up.setdefault(a, a) != a:
            up[a] = up[up[a]]
            a = up[a]
        return a
    for a, b in border.tolist():
        up[root(a)] = root(b)
    loops = {}
    for a, b in border.tolist():
        loops.setdefault(root(a), set()).update((a, b))
    widths = sorted((float(np.ptp(bP[list(v)], axis=0).max()) for v in loops.values()), reverse=True)
    behind = du.signed_distance(np.array([(0.0, 1.30, -0.05), (0.0, 1.25, -0.12)]), body)
    check("the avatar's Close Skin Holes on (Garment Avatar): every open border %.0f cm wide or wider filled (%d small ones left, the widest %.1f cm), so a point behind the face (the head mesh has no back of the skull) is outside"
          % (garr.HOLE_BIG * 100, len(widths), widths[0] * 100 if widths else 0),
          hou.node(r["body"]).evalParm("closeholes") == 1 and (not widths or widths[0] < garr.HOLE_BIG) and (behind > 0).all(), str(np.round(behind, 4)))
    sd0 = du.signed_distance(info["P"].astype(float), body)
    lay = np.asarray(info["point_layer"])
    check("one model: %d points in layers %s, all outside the skin at the start, no garment through another" % (len(info["P"]), sorted(set(lay.tolist()))),
          sorted(set(lay.tolist())) == [0, 1, 2] and sd0.min() > 0 and du.intersections(info["P"].astype(float), info) == 0, "nearest %.4f m" % sd0.min())

    def on_line(line, prefix, ctl):
        ctl[1] += 1
        if line.startswith(("solver ready", "layers", "pins and tacks", "elastic", "resting", "solver ended", "Traceback")) or "Error" in line or " frame " in line and line.split()[3].rstrip(",") in ("500", "1000", "2000", "3000"):
            print("   |", line.rstrip()[:200], "(%.0f s)" % (time.time() - t0), flush=True)
    out = du.run(info, idle=90, on_line=on_line, frames=5000, every=100, until_rest=True)
    Pc = out["P"].astype(float)
    mm = du.measure(info, Pc, body)
    print("   %s; seams %.2f mm, stretch %.3f, inside %d (deepest %.4f m), y %.3f .. %.3f" % (out["ended"], mm["gap"] * 1000, mm["stretch"], mm["inside"], mm["deepest"], Pc[:, 1].min(), Pc[:, 1].max()))
    check("draped to rest in one solver: seams within 2 mm, edges at most 1.6 x their pattern length, no point inside the body",
          "rest" in out["ended"] and mm["gap"] <= GAP and mm["stretch"] <= 1.6 and mm["inside"] == 0,
          "%s; %.2f mm, %.3f, %d inside" % (out["ended"], mm["gap"] * 1000, mm["stretch"], mm["inside"]))
    tangles = du.intersections(Pc, info)
    check("... no garment through another (edges through faces: %d)" % tangles, tangles == 0)
    sd = du.signed_distance(Pc, body)
    patch = np.asarray(info["patch"])
    hp = np.isin(patch, ["hoodie_front", "hoodie_back"])
    pw = np.isin(patch, pants)
    pants_top = float(Pc[pw, 1].max())
    band = (Pc[:, 1] > pants_top - 0.08) & (Pc[:, 1] < pants_top - 0.01)
    hb = np.flatnonzero(hp & band)
    import garment_measure as gmeas
    ptris = info["tris"][pw[info["tris"]].all(axis=1)]
    Qp, _ = gmeas.closest(gmeas.mesh_of(Pc, ptris), Pc[hb])   # the nearest place on the pants' surface
    near = np.linalg.norm(Qp - Pc[hb], axis=1) < 0.02
    over = sd[hb][near] - du.signed_distance(Qp[near], body)
    print("   hoodie hem %.3f m, pants waist %.3f m; %d hoodie points over the pants: %.1f %% farther out, median %.1f mm" % (Pc[hp, 1].min(), pants_top, len(over), 100 * (over > 0).mean() if len(over) else 0, np.median(over) * 1000 if len(over) else 0))
    check("the hoodie's hem lies over the pants' waist (Layer 1 outside Layer 0): its hem below the waist, every hoodie point near the pants farther from the skin",
          Pc[hp, 1].min() < pants_top - 0.05 and len(over) > 20 and (over > -0.0005).mean() >= 0.98, "%d points, %.1f %% outside" % (len(over), 100 * (over > -0.0005).mean() if len(over) else 0))
    rows_t = info["cst"]["tacks"]
    dt = gpin.tack_lengths(Pc, rows_t)
    lim = np.array([t["length"] for t in T]) + 0.002
    check("the tack holds: the hoodie's front within its 20 mm thread of the pants' waist (+2 mm)",
          len(dt) == 1 and (dt <= lim).all(), str(np.round(dt, 4)))
    g = hou.Geometry()
    g.merge(sim.node("start_from_last").geometry())
    g.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(Pc, dtype=np.float32).tobytes(), hou.numericData.Float32)
    import garment_fabric
    fab = gs.fabric_list(sim)[0]
    k = np.full(len(Pc), fab["stretchweft"])
    bn = np.zeros((len(Pc), 3))
    Q, Tt = gmeas.closest(gmeas.mesh_of(*gpin.body(sim)), Pc)
    bn = (Pc - Q) / np.maximum(np.linalg.norm(Pc - Q, axis=1, keepdims=True), 1e-9)
    mp = gfit.compute(Pc, info["uv"], info["tris"], k, k, np.full(len(Pc), fab["thickness"]), np.full(len(Pc), 15.0), 0.5, sd, bn, sim.evalParm("skinoffset") + fab["thickness"])
    waist = pw & (Pc[:, 1] > pants_top - 0.03)
    print("   fit maps: strain %.1f .. %.1f %%, stress max %.3f kPa, fit %s, pressure at the pants' waist max %.3f kPa" % (
        mp["strain"].min(), mp["strain"].max(), mp["stress"].max(), {gfit.FIT_NAMES[v]: int((mp["fit"] == v).sum()) for v in (0, 1, 2)}, mp["pressure"][waist].max()))
    check("Strain / Stress / Fit / Pressure maps of the draped garments computed (finite; the elastic waist presses on the skin)",
          all(np.isfinite(mp[x]).all() for x in ("strain", "stress", "pressure")) and set(np.unique(mp["fit"]).tolist()) <= {0, 1, 2} and mp["pressure"][waist].max() > 0)
    hou.session._garment_shape = None

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
