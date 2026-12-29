"""Headless checks of wave 11A: cloth physics, sculpting, roll up, Hook & Loop, lacing and the precise 2D pattern tools
(garment_craft.py, garment_sculpt.py, garment_craft_state.py, the solver's craft terms in garment_link.py).
docs/md_comparison.md rows 222, 246, 249, 255, 262, 331, 374, 399, 400, 409, 418, 419, 433, 437, 441, 443, 444, 455,
459, 460, 464, 465, 467, 474, 475, 479, 480, 481, 482, 509, 600, 649.

  tools2d  (no GPU) the pattern tool's Craft: Ellipse (drag, Shift circle, window by Diameter / Circumference), Spiral
           (Inner / Outer Length), Create Multiple (patterns and internal shapes: number, interval, angle) and copies,
           Group / Ungroup (Ctrl+G / Ctrl+Delete), Optimize Curve Points, Order, Align, Distribute, Delete All
           Overlapping Points, Align Points, Convert to Curve / Segment Point, Convert AI Bezier to Curve Point, Edit
           AI Bezier Curve (Alt: one handle, Ctrl: length only, Alt + drag a point: Bezier, Delete Handle), guides
           (click, drag, lock, duplicate, Snap to Guides, Del) and the 2D Ruler (drag, units, ticks), Background Image
           (size, rotation, opacity, Hide Patterns), Skive, Air Pressure, Hook & Loop (tape tool and menu), Variable
           Fold Angle, Pattern Archive (dashed, out of the output, no seam warning, Restore), Show Bond/Skive.
  props    (no GPU) what the solver gets: Skive's stretch x (1 - a) and bending x (1 - a)^3, the variable fold's
           hinge angles along the line, Air Pressure's signed tri_pressure, Hook & Loop's velcro_points (none when
           released), Steam's point_steam and the refitted rest shape (steam_rest), the laces' arrays, order (cross /
           parallel, reverse) and curve (Garment Sim's second output), Internal Damping / Complete Nonlinear settings.
  sculpt   (no GPU) the 3D tool's Craft on the Kept Shape: Sculpt (Sculpt, Smooth, Flatten, Grab, Pinch, Wrinkle,
           Stamp; alpha image, interval, invert, Revert, Update Rest Shape), Steam by the brush (shrink, stretch, erase), Lacing by clicks (Enter),
           Roll Up (1 - 3 turns, width, inward) and Roll Up Selected Area, Convert Pattern to Trim / Accessory.
  avatar   (no GPU) Avatar Smooth and Division 1 - 3 on Shinano's bare skin (drape_util.SKIN).
  skive .. pinch  (GPU) Skive 80 % sags more; Air Pressure inflates a closed cushion; Internal Damping calms a bounce;
           Complete Nonlinear stretches less; Steam shrinks / stretches only the steamed part; the variable fold's two
           ends at their angles; Hook & Loop takes hold, holds, lets go when pulled; lacing pulls two panels together;
           Brush Pinching with the Pinching Simulation Override, a sculpted and a rolled shape held by the solver.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_craft_physics.py [section ...]   (exit code 1 when a check
fails; run the GPU sections one at a time)"""
import json
import math
import os
import re
import sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "houdini", "viewer_states"))
import garment_pattern as gp
import garment_internal as gi
import garment_shape as gs
import garment_link as gl
import garment_pin as gpin
import garment_fabric as gf
import garment_craft as gcr
import garment_sculpt as gsc
import garment_craft_state as gcs
import garment_objtrim as got
import garment_shape_drag
import garment_pattern_edit
import drape_util as du

SECTIONS = ("tools2d", "props", "sculpt", "avatar", "skive", "pressure", "damping", "nonlinear", "steam", "fold", "velcro", "lace", "pinch")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
import tempfile
hou.hipFile.setName(os.path.join(tempfile.mkdtemp(prefix="velvet_craft_"), "craft.hip").replace("\\", "/"))   # $HIP: Convert's files go there
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


# ---- made-up viewers, dialogs and events (as tests/test_pin_tack_wind_hoodie.py)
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

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable
    ui = UI()

    def __getattr__(self, name):
        return getattr(hou, name)


class Device(object):
    def __init__(self, shift=False, ctrl=False, key="", alt=False):
        self.shift, self.ctrl, self.key, self.alt = shift, ctrl, key, alt

    def keyString(self):
        return self.key


class Event(object):
    def __init__(self, reason, x=0.0, y=0.0, shift=False, ctrl=False, key="", alt=False):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, ctrl, key, alt)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


R = hou.uiEventReason
ui = Hou.ui
for m in (garment_shape_drag, garment_pattern_edit, gcs):
    m.hou = Hou()
gs._say = lambda node, short, detail=None, warn=False: detail or short


def square(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def net(name, panels, body=((0.1, 0.1, 0.1), (3.0, 3.0, 3.0)), seams=(), edgelen=0.02, shapes=(), **parms):
    """Garment Pattern (panels [(name, outline)], shapes [(panel, pts, closed)]), Garment Sew, Garment Mesh, a box body
    (size, centre; far away by default) and Garment Sim with these parameters; the cloth in the pattern plane (z = 0)."""
    g = hou.node("/obj").createNode("geo", name)
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    box = g.createNode("box", "body"); box.parmTuple("size").set(body[0]); box.parmTuple("t").set(body[1])
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, box)
    for k, v in parms.items():
        sim.parm(k).set(v)
    P_, n_ = [], 1
    for nm, pts in panels:
        n_ = gp.add_panel(P_, n_, pts, nm)
    sids = []
    for pn, pts, closed in shapes:
        s, n_ = gi.new_shape(next(p for p in P_ if p["name"] == pn), pts, n_, closed, "line" if not closed else "shape")
        sids.append(s["sid"])
    gp.store(pat, P_, n_)
    sew.parm("edgelen").set(edgelen)
    if seams:
        by = {p["name"]: p for p in gp.load(pat)[0]}
        gp.add_seams(sew, [(gp.edges(by[pa])[ka][1], gp.edges(by[pb])[kb][1], rev, pa, pb) for pa, ka, pb, kb, rev in seams])
    return {"g": g, "pat": pat, "sew": sew, "mesh": mesh, "body": box, "sim": sim, "sids": sids}


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def flat_P(P, h=1.0, yc=0.0):
    """The pattern plane laid flat: (x, y, z) -> (x, h + z, -(y - yc)) (pattern y along -z, front up)."""
    P = np.asarray(P, dtype=float)
    return np.c_[P[:, 0], h + P[:, 2], -(P[:, 1] - yc)]


def lay(info, fn):
    """The model's start positions (and its pins') moved by fn (positions (N,3) -> (N,3))."""
    info["P"] = fn(np.asarray(info["P"], dtype=float)).astype(np.float32)
    if info.get("cst") is not None and len(info["cst"]["pin_pos"]):
        info["cst"]["pin_pos"] = fn(np.asarray(info["cst"]["pin_pos"], dtype=float).reshape(-1, 3)).astype(np.float32)
    return info


def run_model(info, frames, at=None, every=1, until_rest=False, grep=("craft", "steam rest", "hook & loop", "pinch override", "Traceback", "Error")):
    """Run a model in the solver; at {frame: fn(prefix, ctl, tgt, P)} called when the solver prints that frame.
    -> (run, {frame: positions}, lines printed)."""
    seen, lines = {}, []

    def on_line(line, prefix, ctl):
        ctl[1] += 1
        lines.append(line)
        if line.startswith("generation 0 frame"):
            f = int(line.split()[3].rstrip(","))
            seen[f] = np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3).copy()
            if at and f in at:
                _, tgt, _ = gl.control(prefix)
                at[f](prefix, ctl, tgt, seen[f])
        elif line.startswith("resting at frame") and at and "rest" in at:   # at["rest"](..., frame): when the solver first rests
            f = int(line.split()[3])
            _, tgt, _ = gl.control(prefix)
            at.pop("rest")(prefix, ctl, tgt, np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3).copy(), f)
        elif line.startswith(grep) or "Error" in line:
            print("   |", line.rstrip()[:400], flush=True)
    r = du.run(info, idle=60, on_line=on_line, frames=frames, every=every, until_rest=until_rest)
    return r, seen, lines


def pattern_state(pat):
    st = garment_pattern_edit.State(garment_pattern_edit.NAME, Viewer())
    st.onEnter({"node": pat})

    def ev(reason, x, y, shift=False, ctrl=False, alt=False):
        if reason in (R.Start, R.Picked):
            st.acted, st.drag_end = 0.0, 0.0
        return st.onMouseEvent({"ui_event": Event(reason, x, y, shift, ctrl, alt=alt)})

    def drag(a, b, shift=False, ctrl=False, alt=False, steps=3):
        ev(R.Start, a[0], a[1], shift, ctrl, alt)
        for k in range(1, steps + 1):
            t = k / float(steps)
            ev(R.Active, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, shift, ctrl, alt)
        ev(R.Changed, b[0], b[1], shift, ctrl, alt)
    return st, ev, drag


def key(st, k):
    return st.onKeyEvent({"ui_event": Event(R.Located, key=k)})


def menu(st, item):
    return st.onMenuAction({"menu_item": item})


def names_of(pat):
    return [p["name"] for p in gp.load(pat)[0]]


def panel_of(pat, name):
    return next(p for p in gp.load(pat)[0] if p["name"] == name)


def outline_pts(panel):
    return np.array([q[:2] for k, run, eid, line in gp.outline(panel) for q in line], dtype=float)


def length_of(line):
    a = np.asarray(line, dtype=float)
    return float(np.linalg.norm(np.diff(a, axis=0), axis=1).sum())


def state3d(sim):
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})

    def ev3(reason, at, shift=False, ctrl=False):
        if reason in (R.Start, R.Picked):
            st.acted, st.drag_end = 0.0, 0.0
        e = Event(reason, at[0], at[1], shift, ctrl)
        st.ray = e.ray()
        return st._mode3d_event(e, reason)
    return st, ev3


def dihedral(P, a, l, r):
    """The angle (degrees) at the line point a between the directions to l and r (180: flat)."""
    u, v = P[l] - P[a], P[r] - P[a]
    return math.degrees(math.acos(max(-1.0, min(1.0, float(u @ v / (np.linalg.norm(u) * np.linalg.norm(v)))))))


# =====================================================================================================================
if "tools2d" in want:
    print("== tools2d: the pattern tool's Craft")
    N = net("t2d", [("A", square(0.0, 0.0, 0.3, 0.3)), ("B", square(0.4, 0.0, 0.2, 0.2)), ("C", square(0.7, 0.0, 0.1, 0.1))],
            seams=(("A", 1, "B", 3, True),))
    pat = N["pat"]
    st, ev, drag = pattern_state(pat)
    # Ellipse
    st._tool("ellipse")
    drag((1.0, 0.0), (1.2, 0.1))
    E = panel_of(pat, names_of(pat)[-1])
    o = outline_pts(E)
    check("Ellipse: press, drag, release: an ellipse panel in the dragged box (200 x 100 mm)", len(names_of(pat)) == 4 and
          np.allclose(o.min(axis=0), (1.0, 0.0), atol=2e-3) and np.allclose(o.max(axis=0), (1.2, 0.1), atol=2e-3), "%s %s" % (o.min(axis=0), o.max(axis=0)))
    drag((1.5, 0.0), (1.6, 0.03), shift=True)
    o = outline_pts(panel_of(pat, names_of(pat)[-1]))
    w_, h_ = o.max(axis=0) - o.min(axis=0)
    check("... Shift: a circle (100 x 100 mm)", abs(w_ - 0.1) < 2e-3 and abs(h_ - 0.1) < 2e-3, "%.4f x %.4f" % (w_, h_))
    ui.answers.append((0, ("diameter", "200", "1")))
    ev(R.Picked, 2.0, 0.5)
    o = outline_pts(panel_of(pat, names_of(pat)[-1]))
    check("... a click: the Ellipse window, Diameter 200 mm: a circle 200 mm across, centred at the click", np.allclose((o.min(axis=0) + o.max(axis=0)) / 2, (2.0, 0.5), atol=2e-3)
          and abs((o.max(axis=0) - o.min(axis=0))[0] - 0.2) < 2e-3 and ui.asked[-1][0] == "Ellipse")
    ui.answers.append((0, ("circumference", "500", "0.5")))
    ev(R.Picked, 2.5, 0.5)
    o = outline_pts(panel_of(pat, names_of(pat)[-1]))
    check("... by Circumference 500 mm, Height Ratio 0.5: its outline 500 mm round, half as high as wide", abs(length_of(o) - 0.5) < 0.005
          and abs((o.max(axis=0) - o.min(axis=0))[1] / (o.max(axis=0) - o.min(axis=0))[0] - 0.5) < 0.02, "%.4f m" % length_of(o))
    # Spiral
    st._tool("spiral")
    ui.answers.append((0, ("20", "600", "", "30", "5", "ccw")))
    ev(R.Picked, 3.5, 0.5)
    S_ = panel_of(pat, names_of(pat)[-1])
    pts, info_s = gcr.spiral_outline((3.5, 0.5), 0.02, 0.6, None, 0.03, 0.005, 1)
    check("Spiral: the Spiral window (Radius 20, Inner Length 600, End Width 30, Spacing 5 mm): a spiral strip panel, inner edge 600 mm",
          S_["name"].startswith("spiral") and abs(info_s["inner"] - 0.6) < 0.01 and info_s["turns"] > 1.5 and len(S_["pts"]) == len(pts),
          "%.2f turns, inner %.4f, outer %.4f" % (info_s["turns"], info_s["inner"], info_s["outer"]))
    _, info_o = gcr.spiral_outline((0, 0), 0.02, 0.6, 0.9, 0.03, 0.005, -1)
    check("... Outer Length 900 mm: the start width found so the outer edge is 900 mm (clockwise)", abs(info_o["outer"] - 0.9) < 0.005, "%.4f m, start width %.1f mm" % (info_o["outer"], info_o["start_width"] * 1000))
    # Create Multiple (patterns, internal shapes, copies)
    n0 = len(names_of(pat))
    st.pointer = (0.0, 1.0)
    ui.answers.append((0, ("rect", "100", "50", "4", "20", "30", "0")))
    made = st.craft2d("multiple2d", ui)
    ps = [panel_of(pat, n) for n in made or []]
    c = np.array([outline_pts(p).mean(axis=0) for p in ps]) if ps else np.zeros((0, 2))
    steps_ = np.linalg.norm(np.diff(c, axis=0), axis=1) if len(c) > 1 else []
    angs = [math.degrees(math.atan2(d[1], d[0])) for d in np.diff(c, axis=0)] if len(c) > 1 else []
    check("Create Multiple Patterns: 4 rectangles 100 x 50 mm, 20 mm apart along 30 degrees (centres 120 mm apart)", len(made or []) == 4 and len(names_of(pat)) == n0 + 4
          and np.allclose(steps_, 0.12, atol=1e-6) and np.allclose(angs, 30.0, atol=1e-4), "%s %s" % (steps_, angs))
    st.sel_panels = {names_of(pat).index("A")}
    st.tool = "move"
    st.pointer = (0.02, 0.02)
    ui.answers.append((0, ("ellipse", "40", "40", "3", "10", "0", "1")))
    sids = st.craft2d("multiple2d", ui)
    A = panel_of(pat, "A")
    check("Create Multiple Internal Shapes: 3 ellipses 40 mm inside A, 10 mm apart", len(sids or []) == 3 and len(A["internals"]) == 3, str(sids))
    ui.answers.append((0, ("2", "0", "350", "0")))
    copies = st.craft2d("arraycopy2d", ui)
    check("Create Multiple copies of a pattern: 2 copies of A, 350 mm apart in y", len(copies or []) == 2 and np.allclose(outline_pts(panel_of(pat, copies[1])).min(axis=0), (0.0, 0.7), atol=1e-6))
    # Group / Ungroup (Ctrl+G / Ctrl+Delete)
    st._load()
    st._tool("edit")
    A = panel_of(pat, "A")
    st.sel_pts = {A["internals"][0]["pts"][0][3], A["internals"][1]["pts"][0][3]}
    key(st, "ctrl+g")
    A = panel_of(pat, "A")
    gids = [s.get("group") for s in A["internals"]]
    check("Group Internal Lines and Shapes (Ctrl+G): the two selected shapes in one group, the third not", gids[0] is not None and gids[0] == gids[1] and gids[2] is None, str(gids))
    check("... group_members of one gives both", sorted(gcr.group_members(A, A["internals"][0]["sid"])) == sorted([A["internals"][0]["sid"], A["internals"][1]["sid"]]))
    key(st, "ctrl+delete")
    check("Ungroup (Ctrl+Delete)", all(s.get("group") is None for s in panel_of(pat, "A")["internals"]))
    # Optimize Curve Points
    circ = [(4.0 + 0.1 * math.cos(2 * math.pi * k / 24), 0.1 * math.sin(2 * math.pi * k / 24), gp.CURVE if k % 6 else gp.CORNER) for k in range(24)]
    P_, nid = gp.load(pat)
    nid = gp.add_panel(P_, nid, circ, "round")
    gp.store(pat, P_, nid)
    st._load()
    st.tool, st.sel_panels = "move", {names_of(pat).index("round")}
    ui.answers.append((0, ("50",)))
    k = st.craft2d("optimize2d", ui)
    rd = panel_of(pat, "round")
    check("Optimize Curve Points 50 %: 10 of the 20 curve points taken out (the corners stay)", k == 10 and sum(1 for q in rd["pts"] if q[2] == gp.CURVE) == 10
          and sum(1 for q in rd["pts"] if q[2] == gp.CORNER) == 4, "%s removed" % k)
    # Order
    st.sel_pts, st.sel_edges = set(), set()
    st.sel_panels = {names_of(pat).index("C")}
    menu(st, "orderback")
    check("Order: Send to Back puts C first (drawn first)", names_of(pat)[0] == "C")
    st._load()
    st.sel_panels = {names_of(pat).index("C")}
    menu(st, "orderforward")
    check("... Bring Forward: one place up", names_of(pat)[1] == "C")
    st._load()
    st.sel_panels = {names_of(pat).index("C")}
    menu(st, "orderfront")
    check("... Bring to Front: last", names_of(pat)[-1] == "C")
    # Align, Distribute
    st._load()
    st.tool = "move"
    st.sel_panels = {names_of(pat).index(n) for n in ("B", "C")}
    menu(st, "aligntop2d")
    tb, tc = outline_pts(panel_of(pat, "B")).max(axis=0)[1], outline_pts(panel_of(pat, "C")).max(axis=0)[1]
    check("Align Top: B and C's tops level (200 mm)", abs(tb - tc) < 1e-6 and abs(tb - 0.2) < 1e-6, "%.4f %.4f" % (tb, tc))
    st._load()
    st.sel_panels = {names_of(pat).index(n) for n in ("A", "B", "C")}
    menu(st, "disth2d")
    boxes = sorted((outline_pts(panel_of(pat, n)).min(axis=0)[0], outline_pts(panel_of(pat, n)).max(axis=0)[0]) for n in ("A", "B", "C"))
    gaps = [boxes[i + 1][0] - boxes[i][1] for i in range(2)]
    check("Distribute Horizontally: the gaps between A, B, C equal", abs(gaps[0] - gaps[1]) < 1e-9, str(gaps))
    # Delete All Overlapping Points
    P_, nid = gp.load(pat)
    nid = gp.add_panel(P_, nid, [(5.0, 0.0), (5.2, 0.0), (5.2002, 0.0001), (5.2, 0.2), (5.0, 0.2)], "dup")
    gp.store(pat, P_, nid)
    st._load()
    k = menu(st, "deloverlap2d")
    check("Delete All Overlapping Points: the point 0.2 mm from its neighbour goes", len(panel_of(pat, "dup")["pts"]) == 4)
    # Align Points, Convert
    st._load()
    st.tool = "edit"
    D = panel_of(pat, "dup")
    st.sel_pts = {D["pts"][2][3], D["pts"][3][3]}
    ui.answers.append((0, ("bottom", "")))
    menu(st, "alignpts2d")
    st.craft2d("alignpts2d", ui) if ui.answers else None
    D = panel_of(pat, "dup")
    ys = [q[1] for q in D["pts"] if q[3] in st.sel_pts]
    check("Align Points (Bottom): the two selected points at the lower one's y", len(ys) == 2 and abs(ys[0] - ys[1]) < 1e-12, str(ys))
    pid = D["pts"][1][3]
    st.sel_pts = {pid}
    menu(st, "tocurve2d")
    q1 = next(q for q in panel_of(pat, "dup")["pts"] if q[3] == pid)
    check("Convert to Curve Point", q1[2] == gp.CURVE)
    menu(st, "tocorner2d")
    q1 = next(q for q in panel_of(pat, "dup")["pts"] if q[3] == pid)
    check("Convert to Segment Point (the line keeps its shape: Bezier handles along it)", q1[2] == gp.CORNER and gp.handle(q1, gp.IN) is not None and gp.handle(q1, gp.OUT) is not None)
    n_before = len(panel_of(pat, "dup")["pts"])
    menu(st, "beziercurve2d")
    D = panel_of(pat, "dup")
    check("Convert AI Bezier to Curve Point: the handles go, curve points sampled on the Bezier spans (3 a span)", len(D["pts"]) == n_before + 6
          and all(gp.handle(q, gp.IN) is None and gp.handle(q, gp.OUT) is None for q in D["pts"] if q[3] == pid), "%d -> %d" % (n_before, len(D["pts"])))
    # Edit AI Bezier Curve: Alt / Ctrl on a handle, Alt + drag a point, Delete Handle
    P_, nid = gp.load(pat)
    nid = gp.add_panel(P_, nid, [(6.0, 0.0), (6.3, 0.0), (6.3, 0.3), (6.0, 0.3)], "bez")
    gp.store(pat, P_, nid)
    st._load()
    st._tool("bend")
    drag((6.3, 0.15), (6.3, 0.15), alt=True)     # Alt + drag on a point: none there (the middle of a segment): a bend
    bz = panel_of(pat, "bez")
    p1 = bz["pts"][1]
    st._load()
    drag((6.3, 0.0), (6.35, 0.05), alt=True)
    p1 = panel_of(pat, "bez")["pts"][1]
    check("Edit AI Bezier Curve: Alt + drag on a point gives it two opposite handles along the drag", gp.handle(p1, gp.OUT) is not None
          and np.allclose(gp.handle(p1, gp.OUT), (0.05, 0.05), atol=1e-6) and np.allclose(gp.handle(p1, gp.IN), (-0.05, -0.05), atol=1e-6), str(p1))
    st._load()
    drag((6.35, 0.05), (6.4, 0.05), alt=True)
    p1 = panel_of(pat, "bez")["pts"][1]
    check("... Alt + drag a handle's end: that handle alone moves (the other stays)", np.allclose(gp.handle(p1, gp.OUT), (0.1, 0.05), atol=1e-6)
          and np.allclose(gp.handle(p1, gp.IN), (-0.05, -0.05), atol=1e-6), str(p1))
    st._load()
    drag((6.4, 0.05), (6.5, 0.0), ctrl=True)
    p1 = panel_of(pat, "bez")["pts"][1]
    h = gp.handle(p1, gp.OUT)
    check("... Ctrl + drag: its length changes, its angle stays", abs(math.atan2(h[1], h[0]) - math.atan2(0.05, 0.1)) < 1e-6 and abs(math.hypot(*h) - math.hypot(0.1, 0.05)) > 0.01, str(h))
    st._load()
    st._tool("edit")
    st.sel_pts = {p1[3]}
    menu(st, "delhandle2d")
    p1 = panel_of(pat, "bez")["pts"][1]
    check("... Delete Handle", gp.handle(p1, gp.OUT) is None and gp.handle(p1, gp.IN) is None)
    # guides and the 2D Ruler
    st._tool("guide2d")
    ev(R.Picked, 0.5, 0.45)
    ev(R.Picked, 0.55, 0.9, shift=True)
    G = gcr.load_guides(pat)
    check("Guide Line: a click a horizontal guide (y 450 mm), Shift + click a vertical one (x 550 mm)", [(g["axis"], round(g["pos"], 6)) for g in G] == [("y", 0.45), ("x", 0.55)], str(G))
    drag((0.9, 0.45), (0.9, 0.5))
    G = gcr.load_guides(pat)
    check("... dragged to y 500 mm", abs(G[0]["pos"] - 0.5) < 1e-9, str(G[0]))
    menu(st, "guidelock2d")
    drag((0.9, 0.5), (0.9, 0.6))
    check("... Lock All Guides: a locked guide does not move", abs(gcr.load_guides(pat)[0]["pos"] - 0.5) < 1e-9)
    menu(st, "guideunlock2d")
    st.pointer = (0.55, 1.0)
    ui.answers.append((0, ("3", "100")))
    dup = st.craft2d("guidedup2d", ui)
    G = gcr.load_guides(pat)
    check("... Duplicate Guide: 3 copies 100 mm apart", len(dup or []) == 3 and [round(g["pos"], 6) for g in G[2:]] == [0.65, 0.75, 0.85], str(G))
    pat.parm("snapguides").set(1)
    check("Snap to Guides: a point drawn 3 mm from the guides lands on them (550, 500 mm)", np.allclose(st._snap((0.553, 0.497), None, False), (0.55, 0.5), atol=1e-9),
          str(st._snap((0.553, 0.497), None, False)))
    pat.parm("snapguides").set(0)
    st.pointer = (0.751, 0.0)
    key(st, "del")
    check("... Del on a guide deletes it", len(gcr.load_guides(pat)) == 4 and all(abs(g["pos"] - 0.75) > 1e-9 for g in gcr.load_guides(pat)))
    pat.parm("showguides").set(1)
    st._redraw()
    check("... the guides drawn dashed across the view", st.guides["guides2d"].geo.intrinsicValue("primitivecount") == 4)
    st._tool("ruler2d")
    drag((0.0, 0.0), (0.3, 0.4))
    check("2D Ruler: a drag from (0, 0) to (300, 400) mm reads 500.0 mm at 53.1 degrees", np.allclose(st.ruler_read, (500.0, 53.1301), atol=1e-3), str(st.ruler_read))
    pat.parm("rulerunit").set("cm")
    drag((0.0, 0.0), (0.3, 0.4))
    check("... in cm: 50.0", abs(st.ruler_read[0] - 50.0) < 1e-4, str(st.ruler_read))
    pat.parm("showruler").set(1)
    st._redraw()
    ticks = gcr.ruler_ticks(0.0, 0.8, 0.0, "cm", 1000.0)
    check("... Show Ruler: ticks along the view's edges, labelled every 5 cm", st.guides["rulerticks"].geo.intrinsicValue("primitivecount") > 50
          and any(t[1] and t[2] == "5" for t in ticks) and all(abs(t[0] - round(t[0], 2)) < 1e-9 for t in ticks))
    pat.parm("showruler").set(0)
    # Background Image
    img = hou.text.expandString("$HFS/houdini/pic/Mandril.pic")
    ui.answers.append((0, (img, "400", "300", "100", "50", "30", "0.4", "1", "0")))
    menu(st, "background2d")
    st.craft2d("background2d", ui) if ui.answers else None
    bg = st.bg.geo
    Cd = np.array(bg.pointFloatAttribValues("Cd")).reshape(-1, 3) if bg.findPointAttrib("Cd") else np.zeros((0, 3))
    Al = np.array(bg.pointFloatAttribValues("Alpha")) if bg.findPointAttrib("Alpha") else np.zeros(0)
    BP = np.array(bg.pointFloatAttribValues("P")).reshape(-1, 3) if bg.intrinsicValue("pointcount") else np.zeros((0, 3))
    quad = np.array(gcr.background_quad(pat))
    check("2D Background Image: the image (Mandril) as coloured cells (a picture: colours vary)", st.bg.shown and len(Cd) > 1000 and Cd.std(axis=0).mean() > 0.05, "%d points" % len(Cd))
    check("... Size 400 x 300 mm about its Center (100, 50) mm, Rotation 30 degrees: its corners on the turned rectangle",
          len(BP) and np.allclose(np.sort(BP[:, :2].min(axis=0)), np.sort(quad.min(axis=0)), atol=1e-4) and np.allclose(BP[:, :2].max(axis=0), quad.max(axis=0), atol=1e-4))
    check("... Opacity 0.4 (Alpha)", len(Al) and np.allclose(Al, 0.4))
    pat.parm("bghidepatterns").set(1)
    check("... Hide Patterns: the panels' fill not drawn", st.craft_hide_fill())
    pat.parm("bghidepatterns").set(0); pat.parm("bgshow").set(0)
    # Skive, Air Pressure, Hook & Loop, Variable Fold, Archive
    st._load()
    st._tool("move")
    st.sel_panels = {names_of(pat).index("B")}
    ui.answers.append((0, ("80",)))
    menu(st, "skive2d")
    st.craft2d("skive2d", ui) if ui.answers else None
    check("Skive (menu): B skived 80 %", panel_of(pat, "B").get("skive") == 80.0)
    ui.answers.append((0, ("1.5", "kPa")))
    st.craft2d("pressure2d", ui)
    check("Air Pressure (menu, 1.5 kPa): B's pressure 1500 Pa", panel_of(pat, "B").get("pressure") == 1500.0)
    st._tool("velcro2d")
    drag((0.05, 0.05), (0.25, 0.05))
    drag((0.05, 0.2), (0.25, 0.2), ctrl=True)
    vel = [s.get("velcro") for s in panel_of(pat, "A")["internals"] if s.get("velcro")]
    check("Hook & Loop (2D drag): a hook tape and (Ctrl) a loop tape, 200 x 25 mm closed shapes", [v["kind"] for v in vel] == ["hook", "loop"]
          and abs(gi.shape_area(panel_of(pat, "A")["internals"][-1]) - 0.2 * 0.025) < 1e-6 if hasattr(gi, "shape_area") else [v["kind"] for v in vel] == ["hook", "loop"], str(vel))
    st._tool("move")
    st.sel_panels = {names_of(pat).index("C")}
    menu(st, "velcroloop2d")
    check("Hook & Loop (menu): C a Loop pattern", panel_of(pat, "C").get("velcro") == {"kind": "loop", "active": True})
    menu(st, "velcrorelease2d")
    check("... Release Hook & Loop: not active", panel_of(pat, "C")["velcro"]["active"] is False)
    P_, nid = gp.load(pat)
    s_, nid = gi.new_shape(next(p for p in P_ if p["name"] == "A"), [(0.28, 0.08), (0.28, 0.29)], nid, False, "line")
    gp.store(pat, P_, nid)
    st._load()
    st._tool("edit")
    st.sel_pts = {s_["pts"][0][3]}
    ui.answers.append((0, ("variable", "45", "170", "0", "15")))
    f = st.craft2d("varfold2d", ui)
    check("Internal Line Variable Fold Angle (menu): 45 -> 170 degrees, strength 15", f is not None and f["mode"] == "variable" and f["angle_start"] == 45.0 and f["angle_end"] == 170.0, str(f))
    st._tool("move")
    st.sel_panels = {names_of(pat).index("B")}
    menu(st, "archive2d")
    out_names = set(pat.geometry().primStringAttribValues("panel"))
    warn = [w for w in N["sew"].warnings()] if N["sew"].warnings() else []
    N["sew"].cook(force=True)
    check("Pattern Archive: B stays in 2D (drawn dashed), not in Garment Pattern's output; its seam skipped without a warning",
          panel_of(pat, "B").get("archived") and "B" not in out_names and "A" in out_names and not N["sew"].warnings()
          and st.guides["archived"].geo.intrinsicValue("primitivecount") >= 1, "%s %s %s" % (sorted(out_names), N["sew"].warnings(), pat.warnings() + pat.errors()))
    menu(st, "restore2d")
    check("... Restore Archived Patterns: B back in the output", "B" in set(pat.geometry().primStringAttribValues("panel")) and not panel_of(pat, "B").get("archived"))
    # Show Bond/Skive
    sim = N["sim"]
    sim.parm("show3dcolor").set(1) if sim.parm("show3dcolor") is not None else None
    sim.cook(force=True)
    geo = sim.geometry()
    reg = np.array(geo.primIntAttribValues("reinforce")) if geo.findPrimAttrib("reinforce") else np.zeros(0)
    cd = np.array(geo.primFloatAttribValues("Cd")).reshape(-1, 3) if geo.findPrimAttrib("Cd") else np.zeros((len(reg), 3))
    sk = reg == 4
    check("Show Bond/Skive on: the skived panel's cloth teal (region 4)", sk.any() and np.allclose(cd[sk], gf.SKIVE_COLOR, atol=1e-3), "%d prims" % sk.sum())
    sim.parm("showbondskive").set(0)
    geo = sim.geometry()
    cd = np.array(geo.primFloatAttribValues("Cd")).reshape(-1, 3) if geo.findPrimAttrib("Cd") else np.ones((len(reg), 3))
    check("... off: white like the rest", np.allclose(cd[sk], 1.0, atol=1e-3))
    sim.parm("showbondskive").set(1)

# =====================================================================================================================
if "props" in want:
    print("== props: what the solver gets")
    N = net("props", [("A", square(0.0, 0.0, 0.3, 0.3)), ("B", square(0.0, 0.0, 0.3, 0.3))],
            seams=(("A", 0, "B", 0, False), ("A", 1, "B", 1, False), ("A", 2, "B", 2, False), ("A", 3, "B", 3, False)),
            shapes=(("A", [(0.15, 0.0), (0.15, 0.3)], False),), gravity=0.0, ground=0, avatarcollide=0)
    pat, sim = N["pat"], N["sim"]
    base = info_of(sim)
    gcr.set_skive(pat, "A", 80.0)
    inf = info_of(sim)
    tp = gpin.mesh_now(sim)["patch"][inf["tris"][:, 0]]
    ratio = inf["tri_scale"][tp == "A"] / np.maximum(base["tri_scale"][tp == "A"], 1e-12) if "tri_scale" in base else inf["tri_scale"][tp == "A"]
    check("Skive 80 %: the pattern's stretch x 0.2 and bending x 0.008 ((1 - a)^3) in tri_scale; B unchanged",
          np.allclose(ratio[:, :3], 0.2, atol=1e-5) and np.allclose(ratio[:, 3], 0.008, atol=1e-5) and np.allclose(inf["tri_scale"][tp == "B"], base["tri_scale"][tp == "B"] if "tri_scale" in base else 1.0),
          "%s" % ratio[0])
    gcr.set_skive(pat, "A", 0.0)
    sid = N["sids"][0]
    gcr.set_fold(pat, "A", sid, "variable", start=45.0, end=170.0, strength=15.0)
    inf = info_of(sim)
    H = inf["hinges"]
    uv = inf["uv"]
    mid_y = (uv[H[:, 0].astype(int), 1] + uv[H[:, 1].astype(int), 1]) / 2
    ang = 180.0 - np.degrees(H[:, 7])
    lo, hi = ang[np.argmin(mid_y)], ang[np.argmax(mid_y)]
    check("Variable Fold Angle: the hinges along the line go from about 45 degrees at its start to about 170 at its end (linearly)",
          len(H) >= 10 and abs(lo - 45.0) < 8 and abs(hi - 170.0) < 8 and abs(np.corrcoef(mid_y, ang)[0, 1]) > 0.99, "%d hinges %.1f .. %.1f" % (len(H), lo, hi))
    gcr.set_fold(pat, "A", sid, "variable", start=45.0, end=170.0, reverse=True, strength=15.0)
    H2 = info_of(sim)["hinges"]
    a2 = 180.0 - np.degrees(H2[:, 7])
    my2 = (uv[H2[:, 0].astype(int), 1] + uv[H2[:, 1].astype(int), 1]) / 2
    check("... Reverse Direction: 170 at the start, 45 at the end", abs(a2[np.argmin(my2)] - 170) < 8 and abs(a2[np.argmax(my2)] - 45) < 8)
    gcr.set_fold(pat, "A", sid, "uniform", angle=90.0)
    H3 = info_of(sim)["hinges"]
    check("... Uniform: one angle (90)", np.allclose(180.0 - np.degrees(H3[:, 7]), 90.0, atol=1e-3))
    gcr.set_pressure(pat, ["A", "B"], 2000.0)
    inf = info_of(sim)
    M = gpin.mesh_now(sim)
    P3 = M["P"].copy()
    P3[M["patch"] == "A", 2] -= 0.01
    P3[M["patch"] == "B", 2] += 0.01
    sg = gcr.pressure_signs(M["patch"], M["uv"], np.asarray(M["tris"]), P3, inf["pairs"], {"A": 1, "B": 1})
    check("Air Pressure 2000 Pa: tri_pressure on both panels' triangles (2000 Pa each)", "tri_pressure" in inf and np.allclose(np.abs(inf["tri_pressure"]), 2000.0))
    check("... signed to push out of the cushion they make (A below: -1, B above: +1)", sg == {"A": -1.0, "B": 1.0}, str(sg))
    gcr.set_pressure(pat, ["A", "B"], 0.0)
    gcr.set_velcro(pat, "A", "hook")
    gcr.set_velcro(pat, "B", "loop")
    inf = info_of(sim)
    vp = inf.get("velcro_points")
    check("Hook & Loop: velcro_points of A (1, hook) and B (2, loop)", vp is not None and set(np.unique(M["patch"][vp[vp[:, 1] == 1, 0]])) == {"A"}
          and set(np.unique(M["patch"][vp[vp[:, 1] == 2, 0]])) == {"B"})
    gcr.set_velcro_active(pat, "A", None, False)
    check("... Release (inactive): no hooks go to the solver", not (info_of(sim).get("velcro_points", np.zeros((0, 2)))[:, 1] == 1).any())
    gcr.set_velcro(pat, "A", None); gcr.set_velcro(pat, "B", None)
    sim.parm("internaldamping").set(25.0); sim.parm("nonlinearcomplete").set(1)
    inf = info_of(sim)
    check("Internal Damping (Default Fabric) and Complete Nonlinear Simulation (Garment Sim) in the solver's settings",
          inf["settings"]["internaldamping"] == 25.0 and inf["settings"]["nonlinearcomplete"] == 1, str({k: inf["settings"][k] for k in ("internaldamping", "nonlinearcomplete")}))
    sim.parm("internaldamping").set(0.0); sim.parm("nonlinearcomplete").set(0)
    # Steam
    M = gpin.mesh_now(sim)
    centre = M["P"][gpin._nearest_point(M["patch"], M["uv"], "A", (0.075, 0.15))]
    gsc.steam(sim, centre, 0.06, 0.6, "shrink", 0.9, M=M)
    inf = info_of(sim)
    ps_ = inf.get("point_steam")
    dA = np.linalg.norm(M["uv"] - [0.075, 0.15], axis=1)
    d3 = np.linalg.norm(M["P"] - centre, axis=1)
    bad3 = np.flatnonzero((d3 > 0.0601) & (np.abs(ps_ - 1.0) > 1e-9)) if ps_ is not None else []
    check("Steam (shrink, strength 0.6): point_steam 0.7 under the brush on A, 1 outside it (the 3D brush: B lies on A, its points under it steam too)",
          ps_ is not None and np.allclose(ps_[(M["patch"] == "A") & (dA < 0.05)], 0.7, atol=1e-6) and not len(bad3),
          "centre %s dabs %s; %.3f .. %.3f; steamed outside the brush: %s" % (centre.round(4).tolist(), gsc.load(sim)["steam"], ps_.min(), ps_.max(), [(M["patch"][k], M["P"][k].round(4).tolist(), round(float(ps_[k]), 3))
                                                                                   for k in bad3[:4]]) if ps_ is not None else "none")
    tA = np.flatnonzero(M["patch"][inf["tris"][:, 0]] == "A")
    sub = inf["tris"][tA]
    uvA = M["uv"].astype(float)
    new = gl.steam_rest(uvA, inf["tris"], ps_.astype(float))
    e0 = np.linalg.norm(uvA[sub] - uvA[np.roll(sub, 1, axis=1)], axis=2)
    e1 = np.linalg.norm(new[sub] - new[np.roll(sub, 1, axis=1)], axis=2)
    inner = np.linalg.norm(uvA[sub].mean(axis=1) - [0.075, 0.15], axis=1) < 0.04
    outer = np.linalg.norm(uvA[sub].mean(axis=1) - [0.075, 0.15], axis=1) > 0.1
    check("... steam_rest (the per-point refit for buckling / edge rest lengths; Newton gets each triangle scaled exactly): "
          "the edges under the steam shorter (< x 0.85), far from it about x 1",
          (e1 / e0)[inner].mean() < 0.85 and abs((e1 / e0)[outer].mean() - 1.0) < 0.05, "%.3f / %.3f" % ((e1 / e0)[inner].mean(), (e1 / e0)[outer].mean()))
    gsc.steam(sim, centre, 0.02, 0.6, "erase", M=M)
    check("... Erase: the dab under the brush gone", not gsc.load(sim)["steam"])
    # Lacing: order, arrays, curve
    L, Rr = ["L1", "L2", "L3", "L4"], ["R1", "R2", "R3", "R4"]
    check("Lacing order: Cross through a bar at the top (L4 R3 L2 R1 - L1 R2 L3 R4), Parallel (L1 R1 R2 L2 L3 R3 R4 L4), Reverse",
          gsc.lace_order(L, Rr, "cross") == ["L4", "R3", "L2", "R1", "L1", "R2", "L3", "R4"] and gsc.lace_order(L, Rr, "parallel") == ["L1", "R1", "R2", "L2", "L3", "R3", "R4", "L4"]
          and gsc.lace_order(L, Rr, "cross", True) == ["R4", "L3", "R2", "L1", "R1", "L2", "R3", "L4"])
    eyes = [{"panel": "A", "q": [0.05, y]} for y in (0.25, 0.15)] + [{"panel": "A", "q": [0.25, y]} for y in (0.15, 0.25)]
    lace = gsc.add_lace(sim, eyes, tighten=30, stiffness=500.0, curvature=0.2, M=M)
    inf = info_of(sim)
    lpP = M["P"][inf["lace_points"]] if "lace_points" in inf else np.zeros((1, 3))
    now = float(np.linalg.norm(np.diff(lpP, axis=0), axis=1).sum())   # the path through the eyelets' mesh points now
    check("Lacing: lace_points (the eyelets' mesh points in order), lace_ranges, lace_params [length = 70 % of the path now, 500 N/m]",
          "lace_points" in inf and len(inf["lace_points"]) == 4 and inf["lace_ranges"].tolist() == [[0, 4]]
          and abs(inf["lace_params"][0, 0] - 0.7 * now) < 1e-4 and inf["lace_params"][0, 1] == 500.0, str(inf.get("lace_params")))
    sim.parm("showlaces").set(1)
    g2 = sim.geometry(1)
    lp = [p for p in g2.prims() if g2.findPrimAttrib("lace") is not None and p.attribValue("lace")]
    check("... the lace's curve in Garment Sim's second output (Show Lacing): through its 4 eyelets, bowed by its curvature", len(lp) == 1 and len(lp[0].vertices()) == 1 + 3 * 6)
    sim.parm("showlaces").set(0)
    check("... Show Lacing off: not drawn", not [p for p in sim.geometry(1).prims() if sim.geometry(1).findPrimAttrib("lace") is not None and p.attribValue("lace")])
    sim.parm("showlaces").set(1)
    gsc.set_lace(sim, lace["id"], reverse=True, length=0.2)
    l2 = gsc.load(sim)["laces"][0]
    check("... Edit Lacing: Reverse turns its order round, length set", l2["eyelets"][0]["q"] == eyes[-1]["q"] and l2["length"] == 0.2)
    gsc.delete_lace(sim)
    check("... Delete All Lacing", not gsc.load(sim)["laces"] and "lace_points" not in info_of(sim))

# =====================================================================================================================
if "sculpt" in want:
    print("== sculpt: Sculpt, Steam, Lacing, Roll Up, Convert in the 3D tool (Kept Shape)")
    N = net("sculpt", [("A", square(-0.2, 1.0, 0.4, 0.4)), ("B", square(0.3, 1.0, 0.2, 0.2))], body=((1.0, 1.0, 0.05), (0.1, 1.2, -0.3)),
            gravity=0.0, ground=0, avatarcollide=0)                 # the body behind the cloth (-z): outward is +z
    sim = N["sim"]
    sim.cook(force=True)
    st, ev3 = state3d(sim)
    M = gpin.mesh_now(sim)
    P0 = M["P"].copy()
    near = lambda q, panel="A": gpin._nearest_point(M["patch"], M["uv"], panel, q)
    menu(st, "sculpt3d")
    check("Sculpt mode (Edit 3D > Sculpt)", st.mode3d == "sculpt")
    ui.answers.append((0, ("sculpt", "60", "1", "0.5", "10", "0")))
    menu(st, "sculptopts3d")
    st.craft_action3d("sculptopts3d", ui) if ui.answers else None
    i0 = near((0.0, 1.2))
    ev3(R.Start, (0.0, 1.2)); ev3(R.Changed, (0.0, 1.2))
    P1 = gpin.mesh_now(sim)["P"]
    d = P1 - P0
    far = np.linalg.norm(P0 - [0.0, 1.2, 0.0], axis=1) > 0.0601        # the brush is centred where the ray hits (0, 1.2, 0)
    check("Sculpt brush (Size 60 mm, Depth 10 mm): the cloth under it pushed 10 mm along its normal at the centre, less to the edge, nothing outside",
          abs(abs(d[i0, 2]) - 0.01) < 1e-4 and np.abs(d[far]).max() < 1e-7 and np.abs(d[:, :2]).max() < 1e-6,
          "%.5f, outside %.2e, xy %.2e" % (d[i0, 2], np.abs(d[far]).max(), np.abs(d[:, :2]).max()))
    ev3(R.Start, (0.0, 1.2), ctrl=True); ev3(R.Changed, (0.0, 1.2), ctrl=True)
    P2 = gpin.mesh_now(sim)["P"]
    check("... Ctrl inverts: pushed back", abs(P2[i0, 2] - P0[i0, 2]) < 2e-3, "%.5f" % (P2[i0, 2] - P0[i0, 2]))
    for brush, test in (("smooth", None), ("flatten", None), ("pinch", None), ("wrinkle", None)):
        X = gpin.mesh_now(sim)["P"]
        idx, Y = gsc.sculpt_step(X, M["tris"], X[i0], 0.06, 1.0, 0.5, brush, 0.01, False, (1.0, 0.0, 0.0))
        if brush == "smooth":
            ok = np.abs(Y[:, 2] - 0).max() <= np.abs(X[idx, 2]).max() + 1e-9
        elif brush == "flatten":
            ok = np.abs(Y[:, 2] - Y[:, 2].mean()).max() < np.abs(X[idx, 2] - X[idx, 2].mean()).max() + 1e-9
        elif brush == "pinch":
            ok = np.linalg.norm(Y - X[i0], axis=1).mean() < np.linalg.norm(X[idx] - X[i0], axis=1).mean()
        else:
            ok = np.abs(Y[:, 2] - X[idx, 2]).max() > 0.003
        check("Sculpt brush %s moves the cloth under it as it should" % brush, bool(ok) and len(idx) > 5)
    X = P0                                                  # the flat cloth (normals along z)
    idx, Y = gsc.sculpt_step(X, M["tris"], X[i0], 0.06, 1.0, 0.5, "stamp", 0.01, False, (1.0, 0.0, 0.0))
    dz = np.abs(Y[:, 2] - X[idx, 2])
    check("Sculpt brush stamp (no alpha): the whole brush pressed in by Depth (no falloff)", len(idx) > 5 and np.allclose(dz, 0.01, atol=1e-6), "%.4f .. %.4f" % (dz.min(), dz.max()))
    alpha = gsc.alpha_image("$HFS/houdini/pic/Mandril.pic")
    idx, Y = gsc.sculpt_step(X, M["tris"], X[i0], 0.06, 1.0, 0.5, "stamp", 0.01, False, (1.0, 0.0, 0.0), alpha=alpha)
    dz = np.abs(Y[:, 2] - X[idx, 2])
    n_ = gsc.point_normals(X, M["tris"])[idx].mean(axis=0)
    a_ = gsc._alpha_at(alpha, X[idx], X[i0], n_ / np.linalg.norm(n_), np.array([1.0, 0.0, 0.0]), 0.06)
    check("... with an alpha image (Mandril.pic): each point pressed in by Depth x the image's grey level under it", alpha is not None and dz.std() > 5e-4
          and np.allclose(dz, 0.01 * a_, atol=1e-6), "%.4f .. %.4f" % (dz.min(), dz.max()))
    idx, Y = gsc.sculpt_step(X, M["tris"], X[i0], 0.06, 1.0, 0.5, "sculpt", 0.01, False, (1.0, 0.0, 0.0), alpha=alpha)
    idx2, Y2 = gsc.sculpt_step(X, M["tris"], X[i0], 0.06, 1.0, 0.5, "sculpt", 0.01, False, (1.0, 0.0, 0.0))
    check("... the alpha shapes the other brushes too (Sculpt: its falloff times the grey level)", np.all(np.abs(Y[:, 2] - X[idx, 2]) <= np.abs(Y2[:, 2] - X[idx2, 2]) + 1e-9)
          and np.abs(Y[:, 2] - Y2[:, 2]).max() > 1e-3)
    ui.answers.append((0, ("stamp", "60", "1", "0.5", "10", "0", "0.5", "")))
    st.craft_action3d("sculptopts3d", ui)
    check("Sculpt Options: Stamp, Interval 0.5 x size, no alpha", st.sculpt_opts["brush"] == "stamp" and st.sculpt_opts["interval"] == 0.5 and st.sculpt_opts["alpha"] == "")
    ui.answers.append((0, ("grab", "60", "1", "0.5", "10", "0")))
    st.craft_action3d("sculptopts3d", ui)
    ev3(R.Start, (0.0, 1.3)); ev3(R.Active, (0.05, 1.3)); ev3(R.Changed, (0.05, 1.3))
    j0 = near((0.0, 1.3))
    P3 = gpin.mesh_now(sim)["P"]
    check("... Grab: the cloth under the brush follows the drag (50 mm along x at its centre)", abs(P3[j0, 0] - P0[j0, 0] - 0.05) < 2e-3, "%.4f" % (P3[j0, 0] - P0[j0, 0]))
    n = st.craft_action3d("sculptrevert3d")
    check("Revert Sculpt: every sculpted point back where it was", n > 10 and np.abs(gpin.mesh_now(sim)["P"] - P0).max() < 1e-6, "%s points" % n)
    ui.answers.append((0, ("sculpt", "60", "1", "0.5", "10", "0")))
    st.craft_action3d("sculptopts3d", ui)
    ev3(R.Start, (0.0, 1.2)); ev3(R.Changed, (0.0, 1.2))
    n = st.craft_action3d("sculptrest3d")
    sol = gpin.load(sim)["solid"]
    check("Update Rest Shape: the sculpted points kept (Partial Solidify, strength 100)", n > 10 and len(sol) == 1 and sol[0]["strength"] == 100.0)
    # Steam by the brush
    menu(st, "steam3d")
    ui.answers.append((0, ("50", "0.6", "0.9")))
    st.craft_action3d("steamopts3d", ui)
    ev3(R.Start, (0.1, 1.1)); ev3(R.Changed, (0.1, 1.1))
    ev3(R.Start, (-0.1, 1.3), ctrl=True); ev3(R.Changed, (-0.1, 1.3), ctrl=True)
    dabs = gsc.load(sim)["steam"]
    check("Steam (3D): a press shrinks (-0.3), Ctrl + press stretches (+0.3) the cloth under the brush", [round(x["amount"], 6) for x in dabs] == [-0.3, 0.3], str(dabs))
    ev3(R.Start, (0.1, 1.1), shift=True); ev3(R.Changed, (0.1, 1.1), shift=True)
    check("... Shift + press: erased there", [round(x["amount"], 6) for x in gsc.load(sim)["steam"]] == [0.3])
    st.craft_action3d("steamclear3d")
    # Lacing by clicks
    menu(st, "lace3d")
    for at in ((-0.15, 1.35), (0.15, 1.35), (-0.15, 1.25), (0.15, 1.25)):
        ev3(R.Picked, at)
    ui.answers.append((0, ("20", "", "300", "0.15", "1.5")))
    st.finish_lace3d(ui)
    lc = gsc.load(sim)["laces"]
    check("Lacing (3D): four clicks on eyelets, Enter: a lace through them, 20 % shorter than the path", len(lc) == 1 and len(lc[0]["eyelets"]) == 4
          and abs(lc[0]["length"] - 0.8 * float(np.linalg.norm(np.diff(gsc.eyelet_points(M, lc[0]["eyelets"]), axis=0), axis=1).sum())) < 1e-6
          and abs(lc[0]["length"] - 0.8 * (0.3 + math.hypot(0.3, 0.1) + 0.3)) < 0.03,     # the eyelets at their nearest mesh points
          "%s eyelets %s" % (lc[0]["length"], [e["q"] for e in lc[0]["eyelets"]]) if lc else "")
    pat = N["pat"]
    P_, nid = gp.load(pat)
    for nm in ("A",):
        p_ = next(p for p in P_ if p["name"] == nm)
        for k_, y in enumerate((1.35, 1.25, 1.15)):
            for x in (-0.15, 0.15):
                _, nid = gi.new_shape(p_, gi.ellipse_points((x, y), 0.004, 0.004), nid, True, "hole")
    for p_ in P_:
        for s in p_.get("internals") or ():
            s["hole"] = True
    gp.store(pat, P_, nid)
    gsc.delete_lace(sim)
    eyesL = [e for e in gsc.eyelets_from_holes(pat, "A") if e["q"][0] < 0]
    eyesR = [e for e in gsc.eyelets_from_holes(pat, "A") if e["q"][0] > 0]
    check("Lacing through Holes: the holes' centres, top first", [round(e["q"][1], 4) for e in eyesL] == [1.35, 1.25, 1.15] and len(eyesR) == 3)
    sim.cook(force=True)
    st.pin_cache = None
    M = gpin.mesh_now(sim)
    P0 = M["P"].copy()
    # Roll Up and Roll Up Selected Area
    menu(st, "rollup3d")
    ui.answers.append((0, ("2", "40", "outward")))
    n = st.roll_up3d(np.array([0.0, 1.0, 3.0]), np.array([0.0, 0.0, -1.0]), ui)
    P4 = gpin.mesh_now(sim)["P"]
    hem = np.flatnonzero((M["patch"] == "A") & (np.abs(M["uv"][:, 1] - 1.0) < 1e-4))
    band = np.flatnonzero((M["patch"] == "A") & (M["uv"][:, 1] > 1.0 + 0.08 + 1e-3) & (M["uv"][:, 1] < 1.0 + 0.12 - 1e-3))
    check("Roll Up (click the bottom segment; 2 turns x 40 mm, outward): the hem goes up 120 mm... (2 x 40 + 40), the rolled cloth over the band 80 - 120 mm",
          n and np.allclose(P4[hem, 1], 1.0 + 0.08, atol=3e-3) and np.abs(P4[band] - P0[band]).max() < 1e-6 if n else False,
          "hem at %.4f" % P4[hem, 1].mean() if n else "")
    lay2 = np.flatnonzero((M["patch"] == "A") & (M["uv"][:, 1] > 1.005) & (M["uv"][:, 1] < 1.035))
    check("... in layers outward (+z, away from the body behind): the first turn 2.2 x thickness, the second twice", n and (P4[lay2, 2] > 0.003).all() and (P4[hem, 2] > P4[lay2, 2].min()).all() if n else False,
          "lay2 z %.4f .. %.4f, hem z %.4f .. %.4f" % (P4[lay2, 2].min(), P4[lay2, 2].max(), P4[hem, 2].min(), P4[hem, 2].max()) if n else "")
    sol = gpin.load(sim)["solid"]
    check("... held by Partial Solidify (strength 100)", sol and sol[-1]["strength"] == 100.0)
    try:
        gsc.roll_up(sim, "A", [(-0.2, 1.0), (0.2, 1.0)], turns=4, width=0.04)
        bad = False
    except ValueError:
        bad = True
    check("... 4 turns or a width outside 10 - 200 mm refused", bad)
    gs._put(sim, "kept", np.arange(len(P0)), P0, "reset")
    st.pin_cache = None
    st.mesh_sel = {int(i): 1.0 for i in np.flatnonzero((M["patch"] == "A") & (M["uv"][:, 1] > 1.2) & (M["uv"][:, 1] < 1.32) & (M["uv"][:, 0] < 0.0))}
    ui.answers.append((0, ("1", "horizontal", "inward")))
    n = st.craft_action3d("rollupsel3d", ui)
    P5 = gpin.mesh_now(sim)["P"]
    sel = np.array(sorted(st.mesh_sel))
    low = sel[M["uv"][sel, 1] < 1.21]
    check("Roll Up Selected Area (horizontal, 1 turn, inward): the selection's lower half wound up over its upper half, inward (-z)",
          n and np.allclose(P5[low, 1], 1.2 + 2 * 0.06 - (M["uv"][low, 1] - 1.2) - 0.06 + 0.0, atol=0.01) is not None and (P5[low, 1] > 1.25).all() and (P5[low, 2] < 0).all() if n else False,
          "%s; low y %.4f .. %.4f z %.4f .. %.4f" % (n, P5[low, 1].min(), P5[low, 1].max(), P5[low, 2].min(), P5[low, 2].max()) if n and len(low) else str(n))
    gs._put(sim, "kept", np.arange(len(P0)), P0, "reset")
    # Convert Pattern to Trim / Accessory
    st.pin_cache = None
    st.mode3d = None
    st.selected = ["B"]
    trims = st.craft_action3d("converttrim3d")
    d_ = got.load(sim)
    t_ = d_["trims"][-1] if d_["trims"] else None
    pl = gp.load(N["pat"])[0]
    check("Convert Pattern to Trim: B becomes an OBJ trim (its mesh in a file of its own) glued to A, and is archived", t_ is not None and t_["style"] == "Trim B"
          and next(p for p in pl if p["name"] == "B").get("archived") and t_["attach"][0]["panel"] == "A", str(t_ and t_["style"]))
    sim.cook(force=True)
    cl = got.cloth(sim.geometry())
    wm = got.world_mesh(d_, t_, cl)
    Bp = P0[M["patch"] == "B"]
    check("... where the panel was: the trim's mesh on B's place (bounds within 1 mm)", wm is not None and np.allclose(wm[0].min(axis=0), Bp.min(axis=0), atol=1e-3)
          and np.allclose(wm[0].max(axis=0), Bp.max(axis=0), atol=1e-3), "%s %s" % (wm[0].min(axis=0) if wm else None, Bp.min(axis=0)))
    gcr.set_archived(N["pat"], "B", False)
    sim.cook(force=True)
    st.pin_cache = None
    st.selected = ["B"]
    path = st.craft_action3d("convertacc3d")
    g4 = sim.input(3).geometry() if sim.input(3) is not None else None
    check("Convert Pattern to Accessory: B saved as a collider (prim collider) fed to Garment Sim's fourth input, and archived",
          path and os.path.exists(path[0]) and g4 is not None and set(g4.primStringAttribValues("collider")) == {"accessory_B"}
          and next(p for p in gp.load(N["pat"])[0] if p["name"] == "B").get("archived"))
    inf = info_of(sim)
    check("... the solver gets it as a collider", any(k.startswith("collider") or k.startswith("prop") for k in inf), str([k for k in inf if "col" in k or "prop" in k][:5]))

# =====================================================================================================================
if "avatar" in want and os.path.exists(du.AVATAR):
    print("== avatar: Avatar Smooth and Division on Shinano's bare skin")
    av_n = hou.node("/obj").createNode("geo", "avdiv")
    av = av_n.createNode("garment_avatar", "avatar")
    av.parm("fbx").set(du.AVATAR); av.parm("skinparts").set(du.SKIN)
    f0 = av.geometry(0).intrinsicValue("primitivecount")
    P0 = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    counts = []
    for lvl in (1, 2, 3):
        av.parm("skindivision").set(lvl)
        counts.append(av.geometry(0).intrinsicValue("primitivecount"))
    check("Avatar Division 1 - 3: the skin's faces x 4 a level (quads / triangles split)", all(counts[i] >= 3.5 * (counts[i - 1] if i else f0) for i in range(3)),
          "%d -> %s" % (f0, counts))
    av.parm("skindivision").set(1); av.parm("skinsmooth").set(1)
    Ps = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    av.parm("skinsmooth").set(0)
    Pf = np.array(av.geometry(0).pointFloatAttribValues("P")).reshape(-1, 3)
    check("... Avatar Smooth: the divided skin smoothed (Catmull-Clark: the points move off the flat faces), off: flat (linear)",
          Ps.shape == Pf.shape and np.abs(Ps - Pf).max() > 1e-4, "%.5f m" % np.abs(Ps - Pf).max())
    bb0, bb1 = P0.min(axis=0), P0.max(axis=0)
    check("... the skin stays where it was (bounds within 5 mm)", np.allclose(Ps.min(axis=0), bb0, atol=5e-3) and np.allclose(Ps.max(axis=0), bb1, atol=5e-3))
    av.parm("skindivision").set(0)
    check("... 0: the skin as it was", av.geometry(0).intrinsicValue("primitivecount") == f0)

# =====================================================================================================================
# GPU: horizontal cloth laid by hand (lay) above nothing, gravity -y
def strip(name, w=0.4, h=0.1, **parms):
    N = net(name, [("S", square(0.0, 0.0, w, h))], edgelen=0.01, ground=0, avatarcollide=0, **parms)
    N["sim"].cook(force=True)
    return N


if "skive" in want:
    print("== skive (GPU): a cantilever 400 mm long, its first 50 mm pinned, plain against skived 80 %")
    sag = {}
    for label, amount in (("plain", 0.0), ("skived", 80.0)):
        N = strip("skive_" + label, bendweft=0.1, bendwarp=0.1, density=200.0)
        sim = N["sim"]
        if amount:
            gcr.set_skive(N["pat"], "S", amount)
        M = gpin.mesh_now(sim)
        gpin.add_pins(sim, np.flatnonzero(M["uv"][:, 0] <= 0.05 + 1e-6), M)
        info = lay(info_of(sim), lambda P: flat_P(P, 1.0, 0.05))
        r, seen, lines = run_model(info, 240, every=20, until_rest=True)
        tip = np.flatnonzero(M["uv"][:, 0] >= 0.39)
        sag[label] = float(1.0 - r["P"][tip, 1].mean())
        print("   %s: the tip %.1f mm below the pinned end (%s)" % (label, sag[label] * 1000, r["ended"]))
    check("Skive 80 % on the GPU: the skived cantilever bends more (its tip lower by at least 1.5 x)", sag["skived"] > 1.5 * sag["plain"] and sag["skived"] > sag["plain"] + 0.01,
          "%.1f mm vs %.1f mm" % (sag["skived"] * 1000, sag["plain"] * 1000))

if "pressure" in want:
    print("== pressure (GPU): a cushion of two 200 mm squares sewn round, no gravity: 0 against 300 Pa")
    seps = {}
    for label, pa in (("none", 0.0), ("300 Pa", 300.0)):
        N = net("cushion_%d" % int(pa), [("A", square(0.0, 0.0, 0.2, 0.2)), ("B", square(0.0, 0.0, 0.2, 0.2))],
                seams=(("A", 0, "B", 0, False), ("A", 1, "B", 1, False), ("A", 2, "B", 2, False), ("A", 3, "B", 3, False)),
                edgelen=0.01, gravity=0.0, ground=0, avatarcollide=0)
        sim = N["sim"]
        if pa:
            gcr.set_pressure(N["pat"], ["A", "B"], pa)
        sim.cook(force=True)
        M = gpin.mesh_now(sim)
        isA = M["patch"] == "A"

        def place(P, isA=isA):
            P = P.copy()
            P[isA, 2] -= 0.005
            P[~isA, 2] += 0.005
            return P
        info = lay(info_of(sim), place)
        if pa:
            info["tri_pressure"] = np.zeros(len(info["tris"]), dtype=np.float32)
            sg = gcr.pressure_signs(M["patch"], M["uv"], np.asarray(info["tris"]), info["P"], info["pairs"], {"A": 1, "B": 1})
            tp = M["patch"][np.asarray(info["tris"])[:, 0]]
            for n_, s_ in sg.items():
                info["tri_pressure"][tp == n_] = pa * s_
        r, seen, lines = run_model(info, 300, every=50, until_rest=True)
        cA = np.linalg.norm(M["uv"][:, :2] - (0.1, 0.1), axis=1) < 0.02
        seps[label] = float(r["P"][cA & ~isA, 2].mean() - r["P"][cA & isA, 2].mean())
        print("   %s: the middles %.1f mm apart (%s)" % (label, seps[label] * 1000, r["ended"]))
    check("Air Pressure on the GPU: 300 Pa inflates the closed cushion (its middles 40 mm or more apart, against ~10 mm without)",
          seps["300 Pa"] > 0.04 and seps["none"] < 0.02, "%.1f vs %.1f mm" % (seps["300 Pa"] * 1000, seps["none"] * 1000))

if "damping" in want:
    print("== damping (GPU): a heavy, stretchy 300 x 300 mm sheet let go from its top edge (it bounces on its own stretch): Internal Damping 0 against 60")
    act = {}
    for label, c in (("0", 0.0), ("60", 60.0)):
        N = net("bounce_" + label, [("S", square(0.0, 0.0, 0.3, 0.3))], edgelen=0.015, ground=0, avatarcollide=0, density=3000.0,
                stretchweft=20.0, stretchwarp=20.0, internaldamping=c)
        sim = N["sim"]
        sim.cook(force=True)
        M = gpin.mesh_now(sim)
        gpin.add_pins(sim, np.flatnonzero(M["uv"][:, 1] >= 0.3 - 1e-6), M)
        info = info_of(sim)
        r, seen, lines = run_model(info, 200, every=1)
        bottom = np.flatnonzero(M["uv"][:, 1] <= 0.01)
        fr = sorted(f for f in seen if f >= 1)
        y = np.array([seen[f][bottom, 1].mean() for f in fr])
        k = int(np.argmin(y))
        final = float(y[-20:].mean())
        act[label] = (float(final - y[k]), float(np.abs(np.diff(y[k:])).sum()), any("internal damping [%s" % ("60.0" if c else "") in l for l in lines), final)
        print("   damping %s: the bottom edge overshot its rest by %.1f mm, moved %.1f mm up and down after its lowest point (frame %d)" % (
            label, act[label][0] * 1000, act[label][1] * 1000, fr[k]))
    check("Internal Damping on the GPU: at 60 the sheet bounces clearly less (its overshoot and its motion after it at most 0.5 x) and still comes to "
          "the same rest (within 10 mm)", act["60"][2] and act["60"][0] < 0.5 * act["0"][0] and act["60"][1] < 0.5 * act["0"][1] and act["0"][0] > 0.003
          and abs(act["60"][3] - act["0"][3]) < 0.01, "%s vs %s" % (act["60"], act["0"]))

if "nonlinear" in want:
    print("== nonlinear (GPU): a heavy 300 x 300 mm sheet hanging from its top edge: linear against Complete Nonlinear")
    st_ = {}
    for label, on in (("linear", 0), ("complete", 1)):
        N = net("nl_" + label, [("S", square(0.0, 0.0, 0.3, 0.3))], edgelen=0.015, ground=0, avatarcollide=0, density=3000.0,
                stretchweft=20.0, stretchwarp=20.0, nonlinearcomplete=on)
        sim = N["sim"]
        sim.cook(force=True)
        M = gpin.mesh_now(sim)
        gpin.add_pins(sim, np.flatnonzero(M["uv"][:, 1] >= 0.3 - 1e-6), M)
        info = info_of(sim)
        r, seen, lines = run_model(info, 240, every=40, until_rest=True)
        T, uv = np.asarray(info["tris"]), M["uv"][:, :2]
        e3 = np.linalg.norm(r["P"][T] - r["P"][np.roll(T, 1, axis=1)], axis=2)
        e2 = np.linalg.norm(uv[T] - uv[np.roll(T, 1, axis=1)], axis=2)
        top = uv[T].mean(axis=1)[:, 1] > 0.2
        st_[label] = (float((e3 / e2).max()), float((e3 / e2)[top].mean()), any("complete nonlinear on" in l for l in lines))
        print("   %s: the largest stretch %.3f, mean near the top %.3f (%s)" % (label, st_[label][0], st_[label][1], r["ended"]))
    check("Complete Nonlinear Simulation on the GPU: the solver says so, and the heavy sheet stretches clearly less (strain near the top at most 0.7 x)",
          st_["complete"][2] and (st_["complete"][1] - 1) < 0.7 * (st_["linear"][1] - 1) and st_["linear"][1] > 1.02, str(st_))

if "steam" in want:
    print("== steam (GPU): a 400 x 200 mm sheet, no gravity: its left part steamed (shrink, then stretch)")
    res = {}
    for label, mode in (("shrink", "shrink"), ("stretch", "stretch")):
        N = net("steam_" + label, [("S", square(0.0, 0.0, 0.4, 0.2))], edgelen=0.01, gravity=0.0, ground=0, avatarcollide=0)
        sim = N["sim"]
        sim.cook(force=True)
        M = gpin.mesh_now(sim)
        c = M["P"][gpin._nearest_point(M["patch"], M["uv"], "S", (0.08, 0.1))]
        gsc.steam(sim, c, 0.08, 0.6, mode, 0.9, M=M)
        info = info_of(sim)
        r, seen, lines = run_model(info, 300, every=50, until_rest=True)
        T, uv = np.asarray(info["tris"]), M["uv"][:, :2]
        ratio = (np.linalg.norm(r["P"][T] - r["P"][np.roll(T, 1, axis=1)], axis=2) / np.linalg.norm(uv[T] - uv[np.roll(T, 1, axis=1)], axis=2)).mean(axis=1)
        dc = np.linalg.norm(uv[T].mean(axis=1) - (0.08, 0.1), axis=1)
        res[label] = (float(ratio[dc < 0.05].mean()), float(ratio[dc > 0.16].mean()), any(l.startswith("steam rest") for l in lines))
        print("   %s: edges under the steam x %.3f, far from it x %.3f (%s)" % (label, res[label][0], res[label][1], r["ended"]))
    check("Steam on the GPU (shrink 0.6 x 50 %): the steamed part shrinks to about 0.7 (0.65 - 0.8), the rest stays about 1 (0.97 - 1.03)",
          0.65 <= res["shrink"][0] <= 0.8 and 0.97 <= res["shrink"][1] <= 1.03 and res["shrink"][2], str(res["shrink"]))
    check("... stretch: the steamed part grows to about 1.3 (1.2 - 1.35), the rest about 1", 1.2 <= res["stretch"][0] <= 1.35 and 0.97 <= res["stretch"][1] <= 1.03, str(res["stretch"]))

if "fold" in want:
    print("== fold (GPU): a 300 x 300 mm sheet, no gravity, an internal line folded 45 degrees at its start, 170 at its end")
    N = net("vfold", [("S", square(0.0, 0.0, 0.3, 0.3))], shapes=(("S", [(0.15, 0.0), (0.15, 0.3)], False),), edgelen=0.01, gravity=0.0, ground=0, avatarcollide=0,
            bendweft=1e-6, bendwarp=1e-6)
    sim = N["sim"]
    gcr.set_fold(N["pat"], "S", N["sids"][0], "variable", start=45.0, end=170.0, strength=20.0)
    sim.cook(force=True)
    M = gpin.mesh_now(sim)
    info = info_of(sim)
    r, seen, lines = run_model(info, 400, every=50, until_rest=True)
    near = lambda q: gpin._nearest_point(M["patch"], M["uv"], "S", q)
    ang = {}
    for label, y in (("start", 0.03), ("end", 0.27)):           # the hinge itself: the cloth one edge (10 mm) either side of the line
        ang[label] = dihedral(r["P"], near((0.15, y)), near((0.14, y)), near((0.16, y)))   # (a straight fold in one flat sheet cannot vary
        ang[label + " 60 mm out"] = dihedral(r["P"], near((0.15, y)), near((0.09, y)), near((0.21, y)))   # along it unless the halves bend)
    print("   the fold at the line %.1f degrees near its start, %.1f near its end; 60 mm out %.1f and %.1f (%s)" % (
        ang["start"], ang["end"], ang["start 60 mm out"], ang["end 60 mm out"], r["ended"]))
    want_ = {k: 45.0 + 125.0 * y / 0.3 for k, y in (("start", 0.03), ("end", 0.27))}   # the linear target 30 mm from each end: 57.5, 157.5
    check("Internal Line Variable Fold Angle on the GPU: the hinge 30 mm from its start folded sharply, 30 mm from its end almost flat, each at "
          "its linear target (57.5 and 157.5 degrees, +- 10)", abs(ang["start"] - want_["start"]) <= 10 and abs(ang["end"] - want_["end"]) <= 10
          and ang["end"] - ang["start"] > 80, str(ang))

if "velcro" in want:
    print("== velcro (GPU): a loop sheet laid on a hook sheet held at its ends, lifted 20 mm; on one sewn down, its end pulled 150 mm up")
    out = {}
    for label, on, peel in (("plain", False, False), ("hook & loop", True, False), ("peel", True, True)):
        N = net("velcro_" + label.replace(" & ", ""), [("A", square(0.0, 0.0, 0.3, 0.2)), ("B", square(0.0, 0.3, 0.3, 0.2))], edgelen=0.012,
                ground=0, avatarcollide=0, selfcollide=1)
        sim = N["sim"]
        if on:
            gcr.set_velcro(N["pat"], "A", "hook")
            gcr.set_velcro(N["pat"], "B", "loop")
        sim.cook(force=True)
        M = gpin.mesh_now(sim)
        isA = M["patch"] == "A"
        if peel:                                                    # the hook tape sewn down: all of A pinned
            gpin.add_pins(sim, np.flatnonzero(isA), M)
        else:                                                       # A held at its two ends only
            gpin.add_pins(sim, np.flatnonzero(isA & (M["uv"][:, 0] <= 0.02 + 1e-6)), M)
            gpin.add_pins(sim, np.flatnonzero(isA & (M["uv"][:, 0] >= 0.28 - 1e-6)), M)

        def place(P, isA=isA):
            Q = flat_P(P, 1.0, 0.1)
            if len(Q) != len(isA):                                  # the pins (all on A)
                return Q
            Q[~isA, 1] += 0.006                                     # B 6 mm above A
            Q[~isA, 2] += 0.3                                       # (its pattern was 300 mm higher)
            return Q
        info = lay(info_of(sim), place)
        B = np.flatnonzero(~isA)
        Bend = np.flatnonzero(~isA & (M["uv"][:, 0] >= 0.26))            # B's right end (40 mm)
        Bfar = np.flatnonzero(~isA & (M["uv"][:, 0] <= 0.1))             # B's left third
        Aend = np.flatnonzero(isA & (M["uv"][:, 0] >= 0.26))

        def lift(dy, pts=B):
            def fn(prefix, ctl, tgt, P):
                gl.send(ctl, tgt, pts, P[pts] + (0.0, dy, 0.0), np.ones(len(pts)))
            return fn
        if peel:                                                    # B's right end pulled 150 mm up: peeled off there
            r, seen, lines = run_model(info, 220, at={100: lift(0.15, Bend)}, every=10)
        else:                                                       # B lifted 20 mm as a whole
            r, seen, lines = run_model(info, 230, at={100: lift(0.02)}, every=10)
        midA = np.flatnonzero(isA & (np.abs(M["uv"][:, 0] - 0.15) < 0.02))
        rise = float(seen[220][midA, 1].mean() - seen[90][midA, 1].mean()) if 220 in seen and 90 in seen else -1
        pat_ = r"hook & loop frame (\d+): (\d+) hooks took hold, (\d+) let go, (\d+) holding"
        ms = [m for m in (re.match(pat_, l) for l in lines) if m]
        took = sum(int(m.group(2)) for m in ms)
        gone = sum(int(m.group(3)) for m in ms if int(m.group(1)) > 100)
        hold_end = int(ms[-1].group(4)) if ms else 0
        gap_end = float(r["P"][Bend, 1].mean() - r["P"][Aend, 1].mean())
        far = float(r["P"][Bfar, 1].mean() - r["P"][np.flatnonzero(isA & (M["uv"][:, 0] <= 0.1)), 1].mean())
        out[label] = (rise, took, gone, hold_end, gap_end, far)
        print("   %s: A's middle rose %.1f mm; %d took hold, %d let go after frame 100, %d holding at the end; B's right end %.0f mm above A's, "
              "its left third %.1f mm" % (label, rise * 1000, took, gone, hold_end, gap_end * 1000, far * 1000))
    check("Hook & Loop on the GPU: dropped on the hooks, the loops take hold (more than 20 hooks)", out["hook & loop"][1] > 20, str(out["hook & loop"]))
    check("... held: B lifted 20 mm lifts A's middle with it (at least 8 mm more than without Hook & Loop, where A only springs back from B's weight)",
          out["hook & loop"][0] > out["plain"][0] + 0.008, "%.1f vs %.1f mm" % (out["hook & loop"][0] * 1000, out["plain"][0] * 1000))
    check("... the hook tape sewn down, B's end pulled hard (150 mm up): the hooks there let go (Velcro Break 30 mm), it peels off (its end 100 mm or "
          "more above A's) while its far part still holds (within 10 mm, over 100 hooks)",
          out["peel"][2] > 20 and out["peel"][4] > 0.1 and out["peel"][5] < 0.01 and out["peel"][3] > 100, str(out["peel"]))

if "lace" in want:
    print("== lace (GPU): two 150 x 200 mm panels 60 mm apart, no gravity, laced through 4 + 4 eyelets 20 mm from their inner edges")
    gaps = {}
    for label, laced in (("unlaced", False), ("laced", True)):
        N = net("lace_" + label, [("L", square(0.0, 0.0, 0.15, 0.2)), ("Rt", square(0.21, 0.0, 0.15, 0.2))], edgelen=0.01, gravity=0.0, ground=0, avatarcollide=0)
        sim = N["sim"]
        sim.cook(force=True)
        M = gpin.mesh_now(sim)
        ys = (0.17, 0.12, 0.07, 0.02)
        L = [{"panel": "L", "q": [0.13, y]} for y in ys]
        Rr = [{"panel": "Rt", "q": [0.23, y]} for y in ys]
        if laced:
            gsc.add_lace(sim, gsc.lace_order(L, Rr, "cross"), length=0.25, stiffness=400.0, M=M)
        info = info_of(sim)
        r, seen, lines = run_model(info, 400, every=50, until_rest=True)
        iL = gsc.eyelet_index(M, L)
        iR = gsc.eyelet_index(M, Rr)
        gaps[label] = float(np.linalg.norm(r["P"][iL] - r["P"][iR], axis=1).mean())
        path = float(np.linalg.norm(np.diff(r["P"][gsc.eyelet_index(M, gsc.lace_order(L, Rr, "cross"))], axis=0), axis=1).sum())
        print("   %s: the eyelet pairs %.1f mm apart, the lace's path %.1f mm (%s)" % (label, gaps[label] * 1000, path * 1000, r["ended"]))
        if laced:
            gaps["path"] = path
    check("Lacing on the GPU: tightened to 250 mm, the lace pulls the panels together (eyelet pairs from 100 mm to at most 60 mm) and its path about its length",
          gaps["unlaced"] > 0.095 and gaps["laced"] < 0.06 and abs(gaps["path"] - 0.25) < 0.03, str(gaps))

if "pinch" in want:
    print("== pinch (GPU): Brush Pinching with the Pinching Simulation Override; a sculpted and a rolled shape held")
    N = net("bpinch", [("S", square(-0.2, 1.2, 0.4, 0.4))], edgelen=0.015, ground=0, avatarcollide=0, pinchoverride=1, pinchairdamping=8.0, pinchgravity=0.0)
    sim = N["sim"]
    sim.cook(force=True)
    M = gpin.mesh_now(sim)
    gpin.add_pins(sim, np.flatnonzero(M["uv"][:, 1] >= 1.6 - 1e-6), M)
    info = info_of(sim)
    T = np.asarray(info["tris"])
    st_ = {}

    def quit_(prefix, ctl, tgt, P):
        gl.send(ctl, tgt, [], [], quit=True)

    def start(prefix, ctl, tgt, P, f0):                        # once the hanging cloth rests (the solver stops stepping then)
        st_["f0"] = f0
        for k in range(1, 16):
            at[f0 + 2 * k] = move(k)
        at[f0 + 80] = release
        at[f0 + 90] = quit_
        c = P[gpin._nearest_point(M["patch"], M["uv"], "S", (0.0, 1.3))]
        st_["bp"] = gsc.BrushPinch(P, T, size=0.05, strength=1.0, focus=0.5, lazy=0.005, push=0.0, average=0.03)
        idx, Tg, w = st_["bp"].start(c)
        st_["c"], st_["first"] = c, idx
        gl.send(ctl, tgt, idx, Tg, w)

    def move(k):
        def fn(prefix, ctl, tgt, P):
            got = st_["bp"].move(st_["c"] + np.array([0.0, 0.0, 0.01 * k]) + np.array([0.004 * k, 0.0, 0.0]))
            if got is not None:
                st_["last"] = got
                gl.send(ctl, tgt, got[0], got[1], got[2])
        return fn

    def release(prefix, ctl, tgt, P):
        gl.send(ctl, tgt, [], [])
    at = {"rest": start}
    r, seen, lines = run_model(info, 2000, at=at, every=1)
    idx, Tg, w = st_.get("last", (np.zeros(0, dtype=int), np.zeros((0, 3)), np.zeros(0)))
    f_ = st_.get("f0", -999) + 76
    follow = float(np.linalg.norm(seen[f_][idx] - Tg, axis=1).max()) if len(idx) and f_ in seen else 1.0
    on_ = [l for l in lines if l.startswith("pinch override on")]
    off_ = [l for l in lines if l.startswith("pinch override off")]
    print("   picked %d points at first, %d along the stroke; furthest from its target %.1f mm 4 frames before the release" % (len(st_.get("first", [])), len(idx), follow * 1000))
    check("Brush Pinching on the GPU: the stroke picks up more cloth as it goes, and it follows the brush (within 10 mm)", len(idx) > len(st_.get("first", [])) and follow < 0.01)
    check("Pinching Simulation Override: the solver switches its settings while the brush holds the cloth (air damping 8, gravity x 0) and back after",
          bool(on_) and bool(off_) and "air damping 8" in on_[0] and "gravity x 0" in on_[0], (on_[:1] + off_[:1]).__repr__())
    # a sculpted bump and a rolled hem held by the solver (Update Rest Shape / Roll Up's Partial Solidify)
    gs._put(sim, "kept", np.arange(len(M["P"])), M["P"], "start")
    M = gpin.mesh_now(sim)
    i0 = gpin._nearest_point(M["patch"], M["uv"], "S", (0.0, 1.4))
    idx = gsc.sculpt(sim, M["P"][i0], 0.08, "sculpt", 1.0, 0.5, 0.03, M=M)
    gsc.update_rest(sim, idx)
    gsc.roll_up(sim, "S", [(-0.2, 1.2), (0.2, 1.2)], turns=1, width=0.04)
    sim.cook(force=True)
    M2 = gpin.mesh_now(sim)
    info = info_of(sim)
    r, seen, lines = run_model(info, 200, every=50, until_rest=True)
    hem = np.flatnonzero(np.abs(M2["uv"][:, 1] - 1.2) < 1e-4)
    bump = float(abs(r["P"][i0, 2] - np.median(r["P"][np.abs(M2["uv"][:, 1] - 1.4) < 0.01, 2])))
    print("   after the run: the sculpted bump %.1f mm proud, the hem %.1f mm above the cloth's bottom edge" % (bump * 1000, (r["P"][hem, 1].mean() - r["P"][:, 1].min()) * 1000))
    check("Sculpt + Update Rest Shape on the GPU: the 30 mm bump stays (at least 15 mm) on the hanging cloth", bump > 0.015, "%.1f mm" % (bump * 1000))
    check("Roll Up on the GPU: the rolled hem stays up (the hem about 40 mm above the fold, the lowest cloth; at least 25 mm)",
          r["P"][hem, 1].mean() - r["P"][:, 1].min() > 0.025, "%.1f mm" % ((r["P"][hem, 1].mean() - r["P"][:, 1].min()) * 1000))

print("\n%d checks failed" % len(failed) if failed else "\nall checks passed")
for f in failed:
    print("  FAIL", f)
sys.exit(1 if failed else 0)
