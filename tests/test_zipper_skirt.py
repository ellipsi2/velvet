"""Headless checks of ladder stage 3 wave 3B: zippers (garment_zipper.py, the sewing tool's Create Zippers / Edit Zipper
in houdini/viewer_states/garment_sew_pick.py, the 3D tool's zipper mode garment_zipper_state.py, the cloth solver's
live seams and weights in garment_link.py) and the stage-3 reference pleated skirt (garment_tools.make_chain
garment="skirt").  docs/md_comparison.md 28. Zipper, rows 791, 792, 793, 795, 796, 797, 799, 800, 801.

  create   Create Zippers with made-up clicks: one side (start, end), the other side's start, the pointer snapping to
           the blue guide point where it is as long as the first; the zipper's seam marked (zipper# / zipseg#), its
           record on Garment Sim, its ladder on the mesh (bottom = first click); a double click ends a side once; Esc
           cancels, Delete takes the last pick back.
  edit     Edit Zipper: an end of the selected zipper dragged in Edit Sewing; the blue guide point on the other side
           where it is as long; on release the other side's end follows (both as long); guide_point / match_length.
  styles   Zipper styles: Default Zipper (not deleted or renamed), Add / Copy / Rename / Reset / Delete (its zippers
           back to the default) / Assign, One-Way / Two-Way, type, gauge (teeth width, slider and stoppers scaled),
           fill direction, per part name / size / weight, tape width / thickness / fold / physical values, slider
           flip / opposite side, bottom stopper open / closed end, bad values refused; Save / Open (json) round trip.
  objreg   Register Zipper OBJ: a slider and teeth from OBJ files (units, size from the mesh), drawn as that mesh;
           Unregister back to the built-in box; a wrong part or unit refused.
  solver   what the solver gets (garment_shape._gather / garment_zipper.live): slider 0 / 0.5 / 1 (closed end, open
           end), Two-Way (both sliders), Flip Tape Sewing Direction, Inactive (no pairs, no weight), Freeze (points
           fixed), the tapes (triangles stiffened, a new model only for them), Fold (pairs folded), weights (g) to
           the cloth points (type, slider at its place), live() as the full gather.
  trim3d   Garment Sim's second output: tape, teeth, slider, puller, top / bottom stoppers on the garment, the slider
           where its position says, Show / Hide of a part and of all zippers, Flip Normal (the other face), Two-Way
           (two sliders and pullers), the slider's and puller's turns, status colours, open bottom end.
  state3d  the 3D tool's Zipper mode with made-up events (simulation off): a click picks a zipper, the Slider Gizmo
           (arrow along the zipper = slider position, a ring turns the slider, the puller's ring turns the puller
           alone), one undo step a drag, the right mouse button items (Reset Placement, Unzip/Zip..., Zipper
           Properties..., Active / Inactive / Freeze, Flip Tape Sewing Direction, Flip Zipper Normal, Show / Hide of
           a part, Duplicate Symmetrically, Zipper Styles... with Add / Edit Values / Assign / Save / Open / Register
           Zipper OBJ / Rename / Copy / Reset / Delete), Esc, the Delete key.
  zipgpu   (GPU) two panels held at their outer edges, zipped together: closed (pairs within 2 mm); a 20 g slider
           (Zipper Styles..., while simulated) pulls the zipper's top down; the slider dragged with the 3D tool while
           simulated to 0.5: the pairs sent at once (a new seam file, no new model), the bottom half stays closed and
           the top half opens.
  skirt    (GPU) the reference pleated skirt on Shinano's naked skin (drape_util.SKIN): waistband (Elastic), pleated
           panels (Pleats, Pleats Sewing to the band), side zipper; zipped: at rest, seams and zipper within 2 mm,
           edges at most 1.6 x, no point in the body, pleats held, the 3D zipper on the side seam; the slider dragged
           to 0.5 with the 3D tool while simulated: the lower half stays closed, the upper half opens.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_zipper_skirt.py [section ...]   (exit code 1 when a check fails)"""
import json
import math
import os
import sys
import tempfile
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "houdini", "viewer_states"))
import garment_pattern as gp
import garment_shape as gs
import garment_link as gl
import garment_place as gplace
import garment_tools as gtools
import garment_objtrim as got
import garment_gizmo as gzm
import garment_zipper as gz
import garment_zipper_state as gzs
import garment_sew_pick
import garment_shape_drag
import drape_util as du

SECTIONS = ("create", "edit", "styles", "objreg", "solver", "trim3d", "state3d", "zipgpu", "skirt")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
GAP = 0.002
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except ValueError:
        return True
    return False


# ---- made-up viewers, dialogs and events (as tests/test_pleats_elastic_mn.py, tests/test_obj_trim_measure.py)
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


class SideViewport(Viewport):
    """A side view (looking along -X), 1000 pixels a metre."""
    def mapToScreen(self, p):
        return hou.Vector2(-p[2] * 1000.0, p[1] * 1000.0)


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

    def selectFromList(self, choices, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(choices)))
        return self._answer(tuple(choices))

    def selectFile(self, **kwargs):
        self.asked.append((kwargs.get("title"),))
        return self._answer(None)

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
    """A pattern-plane event (the sewing tool): the ray from (x, y, 3) along -Z."""
    def __init__(self, reason, x=0.0, y=0.0, shift=False, key=""):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, key=key)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


class RayEvent(object):
    """A 3D event (the 3D tool): any ray."""
    def __init__(self, ray, reason=None, shift=False, key=""):
        self._ray, self.r, self.dev = ray, reason, Device(shift, key=key)

    def ray(self):
        return self._ray

    def reason(self):
        return self.r

    def device(self):
        return self.dev


R = hou.uiEventReason
ui = Hou.ui
garment_sew_pick.hou = Hou()
garment_shape_drag.hou = Hou()
gzs.hou = Hou()
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here


class Driver(object):
    def __init__(self, state):
        self.s = state

    def ev(self, reason, x, y, **kw):
        if reason in (R.Start, R.Picked):
            self.s.acted, self.s.drag_end = 0.0, 0.0
        return self.s.onMouseEvent({"ui_event": Event(reason, x, y, **kw)})

    def click(self, x, y, **kw):
        return self.ev(R.Picked, x, y, **kw)

    def key(self, k):
        return self.s.onKeyEvent({"ui_event": Event(R.Located, key=k)})


def chain(name, gravity=0.0):
    """A Garment Pattern -> Sew -> Mesh -> Sim chain in a new geo node, a far sphere as the body."""
    g = hou.node("/obj").createNode("geo", name)
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, body)
    for k_, v in (("gravity", gravity), ("ground", 0), ("avatarcollide", 0)):
        sim.parm(k_).set(v)
    sew.parm("edgelen").set(0.01)
    return g, pat, sew, mesh, sim


def zip_panels(pat, sew, gap=0.05):
    """zA 200 x 300 mm (edges 1 bottom, 2 right going up, 3 top, 4 left going down) and zB `gap` to its right (5 - 8,
    8 its left going down)."""
    P, n = [], 1
    n = gp.add_panel(P, n, [(0, 0), (0.2, 0), (0.2, 0.3), (0, 0.3)], "zA")
    x = 0.2 + gap
    n = gp.add_panel(P, n, [(x, 0), (x + 0.2, 0), (x + 0.2, 0.3), (x, 0.3)], "zB")
    gp.store(pat, P, n, {})
    sew.parm("seams").set(0)
    return x


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def side_len(sew, n, side):
    """Pattern length (m) of half `side` of seam n (from 1)."""
    geo = sew.inputs()[0].geometry()
    r = gp.seam_rows(sew)[n - 1]
    prim = geo.globPrims("@edgeid=%d" % r["ab"[side]])[0]
    rng = r["r" + "ab"[side]]
    return prim.intrinsicValue("measuredperimeter") * abs(rng[1] - rng[0])


def point_on(sew, n, side, which):
    """(x, y) on the pattern of end `which` of half `side` of seam n."""
    geo = sew.inputs()[0].geometry()
    r = gp.seam_rows(sew)[n - 1]
    prim = geo.globPrims("@edgeid=%d" % r["ab"[side]])[0]
    p = gp.at_fraction(prim, r["r" + "ab"[side]][which])
    return (round(p[0], 5), round(p[1], 5))


def zip_prims(sim, part=None):
    """Garment Sim's second output: the zipper polygons (of one part)."""
    g = sim.geometry(1)
    if g is None or g.findPrimAttrib("zippart") is None:
        return []
    return [p for p in g.prims() if p.attribValue("trimkind") == "zipper" and (part is None or p.attribValue("zippart") == part)]


def centroid(prims):
    pts = {v.point().number(): v.point().position() for p in prims for v in p.vertices()}
    return np.array([tuple(q) for q in pts.values()], dtype=float).mean(axis=0) if pts else None


def ray_at(p, side=1.0, axis=2):
    o = np.asarray(p, dtype=float).copy()
    d = np.zeros(3)
    o[axis] += side
    d[axis] = -side
    return hou.Vector3(*o), hou.Vector3(*d)


def outward(M, T):
    """+1 when every triangle of a closed convex mesh winds counter-clockwise seen from outside, -1 when every one
    winds clockwise, else 0."""
    c = M.mean(axis=0)
    sides = [np.sign(np.cross(M[t[1]] - M[t[0]], M[t[2]] - M[t[0]]) @ (M[t].mean(axis=0) - c)) for t in T]
    return int(sides[0]) if all(x == sides[0] for x in sides) else 0


def write_obj(path, P, F):
    with open(path, "w") as f:
        for q in P:
            f.write("v %g %g %g\n" % tuple(q))
        for t in F:
            f.write("f %s\n" % " ".join(str(i + 1) for i in t))


OCTA = ([(5, 0, 0), (-5, 0, 0), (0, 6, 0), (0, -6, 0), (0, 0, 8), (0, 0, -8)],
        [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)])   # mm: 10 x 12 x 16
TMP = tempfile.mkdtemp(prefix="velvet_zipper_")
OCTA_PATH = os.path.join(TMP, "octa.obj")
write_obj(OCTA_PATH, *OCTA)


# ==== 1. Create Zippers (the sewing tool)
def sew_tool(sew):
    st = garment_sew_pick.State(garment_sew_pick.NAME, Viewer())
    st.node = sew
    st._refresh()
    st._set_snap(True)
    return st, Driver(st)


def make_zipper_by_tool(sew, sim, gap=0.05):
    """Side A on zA's right edge from y 0.05 to 0.25, side B on zB's left edge from y 0.05 to the guide point."""
    st, d = sew_tool(sew)
    st._tool("zipper")
    x = 0.2 + gap
    d.click(0.2, 0.05)
    d.click(0.2, 0.25)
    side1 = (st.chain["side"], len(st.chain["sides"][0]), st._side_len(0)) if st.chain else None
    d.click(x, 0.05)
    d.ev(R.Located, x, 0.247)                              # 3 mm short of where side 2 is as long: the guide point
    guide = st._guide_end()
    at = st.at
    gpos = garment_sew_pick._fracs(st._edges().prim(guide[0]), [guide[1]])[0] if guide else None
    d.click(x, 0.247)
    return st, d, side1, guide, at, gpos


if any(s in want for s in ("create", "edit", "styles", "objreg", "solver", "trim3d", "state3d")):
    zg, zpat, zsew, zmesh, zsim = chain("zipper")
    zip_panels(zpat, zsew)
    if "create" not in want:                               # the sections after it work on its zipper
        make_zipper_by_tool(zsew, zsim)

if "create" in want:
    print("== create: Create Zippers in the sewing tool")
    st, d, side1, guide, at, gpos = make_zipper_by_tool(zsew, zsim)
    check("side 1: a click where it starts, a click where it ends closes it (200 mm)", side1 is not None and side1[0] == 1 and side1[1] == 1
          and abs(side1[2] - 0.2) < 1e-6, str(side1))
    check("side 2: the blue guide point where it is as long as side 1 (y 0.25 on zB's left edge); the pointer 3 mm off snaps to it",
          gpos is not None and abs(gpos[0] - 0.25) < 1e-6 and abs(gpos[1] - 0.25) < 1e-6 and at == guide, "%s %s %s" % (gpos, at, guide))
    zips = gz.zippers_of(zsew)
    rows = gp.seam_rows(zsew)
    check("the zipper is made: one seam marked zipper 1 (zipseg 0: along its edge), named, both sides 200 mm",
          zips == {1: [1]} and len(rows) == 1 and zsew.evalParm("zipseg1") == 0 and zsew.evalParm("sname1") == "Zipper 1"
          and abs(side_len(zsew, 1, 0) - 0.2) < 1e-6 and abs(side_len(zsew, 1, 1) - 0.2) < 1e-6 and any("Zipper created" in t for t in st.scene_viewer.said[-2:]),
          "%s %s" % (zips, st.scene_viewer.said[-1:]))
    data = gz.load(zsim)
    check("... Garment Sim has its record: Default Zipper, closed (slider 0), active", [(z["zid"], z["name"], z["style"], z["slider"], z["status"]) for z in data["zippers"]]
          == [(1, "Zipper 1", gz.DEFAULT, 0.0, "active")], str(data["zippers"]))
    lads = gz.ladders(zsim.geometry())
    L = lads.get(1)
    uv = np.array(zsim.geometry().pointFloatAttribValues("pattern")).reshape(-1, 3)
    check("... its ladder on the mesh: 21 pairs (10 mm edges) from the first click (y 0.05) to the top (0.25), 200 mm, s 0 .. 1",
          L is not None and len(L["a"]) == 21 and abs(uv[L["a"][0], 1] - 0.05) < 1e-4 and abs(uv[L["a"][-1], 1] - 0.25) < 1e-4
          and np.all(np.diff(uv[L["a"], 1]) > 0) and np.all(np.diff(uv[L["b"], 1]) > 0) and abs(L["length"] - 0.2) < 1e-4 and L["s"][0] == 0 and abs(L["s"][-1] - 1) < 1e-9,
          str(None if L is None else (len(L["a"]), uv[L["a"][[0, -1]], 1], L["length"])))
    # a double click ends a side once; Esc cancels; Delete takes picks back
    st._tool("zipper")
    d.click(0.0, 0.05)
    st.acted, st.drag_end = 0.0, 0.0
    st.onMouseEvent({"ui_event": Event(R.Picked, 0.0, 0.25)})
    st.onMouseEvent({"ui_event": Event(R.Picked, 0.0, 0.25)})   # the second click of a double click
    check("a double click ends the side (one stretch, the other side next)", st.chain is not None and st.chain["side"] == 1 and len(st.chain["sides"][0]) == 1
          and st.chain["start"] is None, str(st.chain))
    d.click(0.45, 0.05)
    started = st.chain is not None and st.chain["start"] is not None
    d.key("del")
    after1 = (st.chain["side"], st.chain["start"]) if st.chain else None
    d.key("del")
    check("Delete: the second side's start goes, then the first side's stretch (nothing left: no zipper started)", started and after1 == (1, None) and st.chain is None,
          "%s %s" % (after1, st.chain))
    d.click(0.0, 0.05)
    d.click(0.0, 0.25)
    d.click(0.45, 0.05)
    d.key("esc")
    check("Esc cancels the zipper being made", st.chain is None and gz.zippers_of(zsew) == {1: [1]} and len(gp.seam_rows(zsew)) == 1)
    st._tool("zipper")
    d.click(0.2, 0.1)
    check("a sewn place is refused as a start", (st.chain is None or st.chain["start"] is None) and any("sewn already" in t for t in st.scene_viewer.said[-2:]),
          str(st.scene_viewer.said[-1:]))
    d.key("esc")

if "edit" in want:
    print("== edit: Edit Zipper (an end dragged, the other side follows)")
    if not gz.zippers_of(zsew):
        make_zipper_by_tool(zsew, zsim)
    st, d = sew_tool(zsew)
    st._tool("edit")
    d.click(0.2, 0.15)
    check("Edit Sewing: a click on the zipper selects its seam", st._chosen() == {0}, str(st._chosen()))
    d.ev(R.Start, 0.2, 0.25)
    dr = dict(st.drag) if st.drag else None
    d.ev(R.Active, 0.2, 0.2)
    g_at = st.zip_guide_at
    gpos = garment_sew_pick._fracs(st._edges().prim(g_at[0]), [g_at[1]])[0] if g_at else None
    drawn = len(st.zip_guide or [])
    d.ev(R.Changed, 0.2, 0.2)
    check("a press on the top end of side A drags that end", dr is not None and dr["kind"] == "end" and dr["side"] == 0 and dr["which"] == 1, str(dr))
    check("... while dragged: the blue guide point on side B where it is as long (y 0.2), drawn", gpos is not None and abs(gpos[0] - 0.25) < 1e-6
          and abs(gpos[1] - 0.2) < 1e-4 and drawn == 1, "%s" % (gpos,))
    check("... released: side A 150 mm and side B's top end followed (150 mm, at y 0.2)", abs(side_len(zsew, 1, 0) - 0.15) < 1e-4 and abs(side_len(zsew, 1, 1) - 0.15) < 1e-4
          and point_on(zsew, 1, 1, 0)[1] == 0.2, "%.4f %.4f %s" % (side_len(zsew, 1, 0), side_len(zsew, 1, 1), point_on(zsew, 1, 1, 0)))
    # side B's bottom (its range end 1: the edge runs down) to y 0.0: guide_point says where A's bottom goes, match_length puts it there
    rb = gp.seam_rows(zsew)[0]["rb"]
    g_ = gz.guide_point(zsew, 1, 1, 1, 1.0)
    zsew.parmTuple("rangeb1").set((rb[0], 1.0))
    moved = gz.match_length(zsew, 1, 1, 1)
    check("guide_point / match_length: side B's bottom to y 0 moves side A's bottom to y 0 (both 200 mm)", g_ is not None and g_[0] == 0 and abs(g_[1]) < 1e-6
          and moved is not None and abs(side_len(zsew, 1, 0) - 0.2) < 1e-4 and point_on(zsew, 1, 0, 0)[1] == 0.0, "%s %s" % (g_, moved))
    lads = gz.ladders(zsim.geometry())
    check("... the ladder on the mesh follows (200 mm, y 0 .. 0.2)", 1 in lads and abs(lads[1]["length"] - 0.2) < 1e-4, str(lads.get(1, {}).get("length")))
    # back to the zipper of `create` (y 0.05 .. 0.25) for the sections after this one
    zsew.parmTuple("rangea1").set((0.05 / 0.3, 0.25 / 0.3))
    zsew.parmTuple("rangeb1").set((0.05 / 0.3, 0.25 / 0.3))

if "styles" in want:
    print("== styles: zipper styles")
    d = gz.load(zsim)
    check("Default Zipper is there and is neither deleted nor renamed", d["styles"][0]["name"] == gz.DEFAULT and raises(gz.delete_style, d, gz.DEFAULT)
          and raises(gz.rename_style, d, gz.DEFAULT, "X"))
    s1 = gz.add_style(d)
    s2 = gz.add_style(d, "Jeans", ways="twoway", type="metal")
    c1 = gz.copy_style(d, "Jeans")
    check("Add (Zipper Style 1; one with values), Copy (Jeans Copy 1, its values)", s1["name"] == "Zipper Style 1" and s2["ways"] == "twoway" and s2["type"] == "metal"
          and c1["name"] == "Jeans Copy 1" and c1["type"] == "metal" and len(d["styles"]) == 4)
    gz.ensure(d, 1)
    check("Assign: the zipper takes the style", gz.assign(d, ["Jeans"][0], [1]) == 1 and gz.record(d, 1)["style"] == "Jeans" and raises(gz.assign, d, "Nope", [1]))
    gz.rename_style(d, "Jeans", "Denim")
    check("Rename: the zipper follows its style; a taken name refused", gz.record(d, 1)["style"] == "Denim" and raises(gz.rename_style, d, "Denim", "Zipper Style 1"))
    w0, sz0 = gz.style_of(d, "Denim")["teeth"]["width"], list(gz.style_of(d, "Denim")["slider"]["size"])
    gz.set_style(d, "Denim", gauge=10)
    s = gz.style_of(d, "Denim")
    check("Gauge #10: teeth 10 mm wide, the slider and stoppers twice their #5 size", s["gauge"] == 10 and abs(s["teeth"]["width"] - 0.010) < 1e-9
          and np.allclose(s["slider"]["size"], np.array(sz0) * 2), "%s %s" % (w0, s["slider"]["size"]))
    gz.set_style(d, "Denim", fill="down", color=[0.2, 0.3, 0.6], **{"tape.width": 0.015, "tape.thickness": 0.001, "tape.fold": 120.0, "tape.foldstrength": 3.0,
                                                                     "tape.stretch": 5.0, "tape.bend": 6.0, "tape.weight": 1.5, "teeth.weight": 2.0})
    gz.set_style(d, "Denim", slider={"name": "Auto Lock", "size": [0.01, 0.006, 0.016], "weight": 4.0, "flip": True, "opposite": True},
                 puller={"weight": 2.5}, topstop={"name": "Top", "weight": 0.3}, bottomstop={"end": "open", "weight": 0.5})
    s = gz.style_of(d, "Denim")
    check("tape (width, thickness, fold, strength, stretch, bend, weight), teeth weight, fill, colour; parts' name / size / weight; slider flip / opposite; open end",
          s["fill"] == "down" and s["tape"]["width"] == 0.015 and s["tape"]["fold"] == 120.0 and s["tape"]["stretch"] == 5.0 and s["teeth"]["weight"] == 2.0
          and s["slider"]["name"] == "Auto Lock" and s["slider"]["weight"] == 4.0 and s["slider"]["flip"] and s["slider"]["opposite"] and s["puller"]["weight"] == 2.5
          and s["topstop"]["name"] == "Top" and s["bottomstop"]["end"] == "open" and s["color"] == [0.2, 0.3, 0.6])
    check("bad values refused (a type, ways, part key, end; negative weight clamped)", raises(gz.set_style, d, "Denim", type="wood") and raises(gz.set_style, d, "Denim", ways="three")
          and raises(gz.set_style, d, "Denim", **{"slider.colour": 1}) and raises(gz.set_style, d, "Denim", bottomstop={"end": "half"})
          and gz.set_style(d, "Zipper Style 1", **{"puller.weight": -3})["puller"]["weight"] == 0.0)
    path = os.path.join(TMP, "styles.json")
    n_saved = gz.save_styles(d, path)
    d2 = gz.load(None)
    added = gz.open_styles(d2, path)
    d2b = gz.open_styles(d2, path)
    check("Save Styles / Open Styles: all four saved, opened as they were; opened again: renamed (not overwritten)", n_saved == 4
          and added == ["Default Zipper 1", "Zipper Style 1", "Denim", "Jeans Copy 1"] and gz.style_of(d2, "Denim") == gz.style_of(d, "Denim")
          and all(n not in (gz.DEFAULT, "Denim") for n in d2b), "%s / %s" % (added, d2b))
    gz.register_obj(d, "Denim", "slider", OCTA_PATH)
    r_ = gz.reset_style(d, "Denim")
    check("Reset: the default's values, its name and registered OBJ parts kept", r_["name"] == "Denim" and r_["gauge"] == 5 and r_["ways"] == "oneway"
          and r_["tape"]["width"] == gz.STYLE["tape"]["width"] and "slider" in r_["meshes"])
    moved = gz.delete_style(d, "Denim")
    check("Delete: its zipper back to Default Zipper", moved == [1] and gz.record(d, 1)["style"] == gz.DEFAULT and all(s_["name"] != "Denim" for s_ in d["styles"]))
    gz.store(zsim, d, "test")
    check("the styles live on Garment Sim (json): load gives them back", [s_["name"] for s_ in gz.load(zsim)["styles"]] == [s_["name"] for s_ in d["styles"]])

if "objreg" in want:
    print("== objreg: Register Zipper OBJ")
    path = OCTA_PATH
    d = gz.load(zsim)
    gz.ensure(d, 1)
    s = gz.register_obj(d, gz.DEFAULT, "slider", path, "mm")
    M, T = gz.part_mesh(s, "slider")
    check("a slider OBJ (mm): its mesh (6 points, 8 triangles), the slider's size 10 x 12 x 16 mm from it, base at y 0",
          len(M) == 6 and len(T) == 8 and np.allclose(s["slider"]["size"], [0.010, 0.012, 0.016], atol=1e-7) and abs(M[:, 1].min()) < 1e-9, str(s["slider"]["size"]))
    s = gz.register_obj(d, gz.DEFAULT, "teeth", path, "cm")
    check("a teeth OBJ in cm: teeth 100 mm wide, 120 high", abs(s["teeth"]["width"] - 0.1) < 1e-7 and abs(s["teeth"]["height"] - 0.12) < 1e-7)
    s = gz.register_obj(d, gz.DEFAULT, "slider", path, "mm", axes="x z -y")
    M2, T2 = gz.part_mesh(s, "slider")
    check("... its axes turned (file Z out of the cloth, -Y up the zipper): 10 x 16 x 12 mm, base at y 0, the faces still outward",
          np.allclose(s["slider"]["size"], [0.010, 0.016, 0.012], atol=1e-7) and abs(M2[:, 1].min()) < 1e-9 and s["meshes"]["slider"]["axes"] == "x z -y"
          and outward(M2, T2) == outward(M, T) != 0, "%s %d %d" % (s["slider"]["size"], outward(M2, T2), outward(M, T)))
    check("a wrong part, unit or axes refused", raises(gz.register_obj, d, gz.DEFAULT, "tape", path) and raises(gz.register_obj, d, gz.DEFAULT, "slider", path, "inch")
          and raises(gz.register_obj, d, gz.DEFAULT, "slider", path, "mm", axes="x x y"))
    gz.unregister_obj(d, gz.DEFAULT, "teeth")
    gz.reset_style(d, gz.DEFAULT)
    s = gz.register_obj(d, gz.DEFAULT, "slider", path, "mm")
    gz.store(zsim, d)
    n_sl = len(zip_prims(zsim, "slider"))
    check("Garment Sim's second output draws the slider as that mesh (8 triangles)", n_sl == 8, str(n_sl))
    d = gz.load(zsim)
    gz.unregister_obj(d, gz.DEFAULT, "slider")
    gz.reset_style(d, gz.DEFAULT)
    gz.store(zsim, d)
    check("Unregister: the built-in box again (12 triangles)", len(zip_prims(zsim, "slider")) == 12)

if "solver" in want:
    print("== solver: what the cloth solver gets")
    gz.store(zsim, {"nextid": 2, "styles": [], "zippers": [dict(gz.ZIPPER, zid=1, name="Zipper 1")]})
    info = info_of(zsim)
    z = info["zipper"]
    L = z["ladders"][1]
    K = len(L["a"])
    zpairs = lambda inf: [tuple(p) for p in inf["pairs"] if (int(p[0]), int(p[1])) in set(zip(L["a"].tolist(), L["b"].tolist()))]
    g_ = lambda inf: float(inf["zmass"][:, 1].sum() * 1000) if len(inf["zmass"]) else 0.0
    want_g = 2.0 * (1.2 * 1.0 + 2 * 1.0) + 1.5 + 1.0 + 2 * 0.1 + 0.2
    check("closed (slider 0): all 21 ladder pairs sewn; the parts' weight: 200 mm of teeth and tapes 6.4 g + slider, puller, stoppers 2.9 g = 9.3 g",
          len(zpairs(info)) == K == 21 and abs(g_(info) - want_g) < 1e-3, "%d pairs, %.3f g" % (len(zpairs(info)), g_(info)))
    sl = np.argsort(np.abs(L["s"] - 1.0))[:2]
    zm = dict(zip(info["zmass"][:, 0].astype(int), info["zmass"][:, 1]))
    check("... the slider and puller (2.5 g) at the slider (the top: slider 0)", all(zm[int(L["a"][k])] > zm[int(L["a"][K // 2])] + 0.0005 for k in sl))
    res = {}
    for label, vals, sty in (("half", {"slider": 0.5}, {}), ("open closed-end", {"slider": 1.0}, {}), ("open open-end", {"slider": 1.0}, {"bottomstop": {"end": "open"}}),
                             ("two-way", {"slider": 0.25, "slider2": 0.25}, {"ways": "twoway"}), ("flip", {"slider": 0.5, "flipdir": True}, {}),
                             ("inactive", {"status": "inactive"}, {}), ("metal", {}, {"type": "metal"})):
        d = gz.load(zsim)
        gz.set_props(d, 1, **dict({"slider": 0.0, "slider2": 0.0, "flipdir": False, "status": "active"}, **vals))
        gz.reset_style(d, gz.DEFAULT)
        if sty:
            gz.set_style(d, gz.DEFAULT, **sty)
        gz.store(zsim, d)
        inf = info_of(zsim)
        res[label] = (zpairs(inf), g_(inf), inf)
    s_of = {(int(a), int(b)): s for a, b, s in zip(L["a"], L["b"], L["s"])}
    half = [s_of[p] for p in res["half"][0]]
    check("slider 0.5: the 11 pairs of the bottom half sewn (s <= 0.5), the top half free", len(half) == 11 and max(half) <= 0.5 + 1e-6, "%d, s up to %.2f" % (len(half), max(half or [0])))
    check("slider 1 (open), closed end: the bottom stopper keeps the bottom pair; open end: none", [s_of[p] for p in res["open closed-end"][0]] == [0.0]
          and res["open open-end"][0] == [], "%s %s" % (res["open closed-end"][0], res["open open-end"][0]))
    tw = sorted(s_of[p] for p in res["two-way"][0])
    check("Two-Way (top slider 0.25, bottom slider 0.25): sewn between them (s 0.25 .. 0.75, 11 pairs); a second slider and puller (+2.5 g)",
          len(tw) == 11 and abs(tw[0] - 0.25) < 1e-6 and abs(tw[-1] - 0.75) < 1e-6 and abs(res["two-way"][1] - (want_g + 2.5)) < 1e-3, "%s %.3f g" % (tw[:1] + tw[-1:], res["two-way"][1]))
    fl = sorted(s_of[p] for p in res["flip"][0])
    check("Flip Tape Sewing Direction: slider 0.5 opens the other half (the top half sewn)", len(fl) == 11 and fl[0] >= 0.5 - 1e-9, str(fl[:1]))
    check("Inactive: no zipper pairs and no weight", res["inactive"][0] == [] and res["inactive"][1] == 0.0)
    check("Metal teeth (1.8 x): 200 mm of teeth weigh 1.92 g more", abs(res["metal"][1] - want_g - 2.0 * 1.2 * 0.8) < 1e-3, "%.3f g" % res["metal"][1])
    d = gz.load(zsim)
    gz.set_props(d, 1, slider=0.3, flipdir=False, status="active")
    gz.reset_style(d, gz.DEFAULT)
    gz.store(zsim, d)
    inf = info_of(zsim)
    pr, pp, so, zm_ = gz.live(info["zipper"], gz.load(zsim))
    check("live() (the slider moved while simulated, no new model) sends what a full gather sends", np.array_equal(pr, inf["pairs"]) and np.allclose(pp, inf["seam_props"])
          and np.array_equal(so, inf["seam_of"]) and np.allclose(zm_, inf["zmass"]))
    k0, gk0 = gz.key(zsim), gz.genkey(zsim)
    gz.set_slider(zsim, 1, 0.6)
    k1, gk1 = gz.key(zsim), gz.genkey(zsim)
    gz.node_set(zsim, 1, status="freeze")
    gk2 = gz.genkey(zsim)
    inf = info_of(zsim)
    check("a slider move changes the zippers' key, not the model's; Freeze needs a new model: the zipper's points fixed (kinematic)",
          k1 != k0 and gk1 == gk0 and gk2 != gk1 and set(np.r_[L["a"], L["b"]].tolist()) <= set(np.asarray(inf.get("point_fixed", [])).tolist()))
    gz.node_set(zsim, 1, status="active")
    ts = inf["tri_scale"]
    uv = inf["uv"][:, :2]
    cen = uv[inf["tris"]].mean(axis=1)
    near_a = np.abs(cen[:, 0] - 0.2) < 0.012 * 0.5
    far = np.abs(cen[:, 0] - 0.1) < 0.02
    check("the tapes: triangles within the tape's width (12 mm) of the zipper 3 x stretch, 4 x bend; the rest as the fabric",
          ts is not None and np.allclose(ts[near_a & (cen[:, 1] > 0.07) & (cen[:, 1] < 0.23), :3], 3.0) and np.allclose(ts[near_a & (cen[:, 1] > 0.07) & (cen[:, 1] < 0.23), 3], 4.0)
          and np.allclose(ts[far], 1.0), "%s" % (None if ts is None else np.unique(ts[:, 0])))
    d = gz.load(zsim)
    gz.set_style(d, gz.DEFAULT, **{"tape.fold": 90.0, "tape.foldstrength": 2.0})
    gz.set_props(d, 1, slider=0.0)
    gz.store(zsim, d)
    inf = info_of(zsim)
    zp = [k for k, p in enumerate(inf["pairs"]) if (int(p[0]), int(p[1])) in s_of]
    fk = inf["seam_props"][zp, gl.PROPS.index("fk")]
    fb = inf["seam_props"][zp, gl.PROPS.index("fbend")]
    check("Tape Fold 90 degrees, strength 2: the zipper's pairs fold (bend 90 degrees) like a seam's Fold Angle", (fk > 0).sum() >= len(zp) - 2 and np.allclose(fk[fk > 0], 2.0 * gz.TAPE_FOLD_K)
          and np.allclose(fb[fk > 0], math.radians(90.0)), "%d of %d" % ((fk > 0).sum(), len(zp)))
    d = gz.load(zsim)
    gz.reset_style(d, gz.DEFAULT)
    gz.store(zsim, d)

if "trim3d" in want:
    print("== trim3d: the zipper on the garment (Garment Sim's second output)")
    gz.store(zsim, {"nextid": 2, "styles": [], "zippers": [dict(gz.ZIPPER, zid=1, name="Zipper 1")]})
    parts = {p: len(zip_prims(zsim, p)) for p in gz.PARTS}
    check("tape, teeth, slider, puller, top and bottom stoppers on the garment (trimkind zipper, trimid 1)", all(parts[p] > 0 for p in gz.PARTS)
          and all(p.attribValue("trimid") == 1 for p in zip_prims(zsim)), str(parts))
    check("... 2 tapes along the 21 pairs (40 quads), 50 teeth (200 mm / 4 mm pitch), two top stoppers, one closed bottom stopper",
          parts["tape"] == 40 and parts["teeth"] == 50 * 12 and parts["topstop"] == 24 and parts["bottomstop"] == 12, str(parts))
    fr, lads = gz.node_frames(zsim)
    top = fr[1]["path"][-1]
    c0 = centroid(zip_prims(zsim, "slider"))
    gz.set_slider(zsim, 1, 0.5)
    c5 = centroid(zip_prims(zsim, "slider"))
    mid = gz._interp(fr[1]["s"], fr[1]["path"], 0.5)[0]
    check("the slider where its position says: at the top closed, half way down at 0.5", np.linalg.norm(c0[:2] - top[:2]) < 0.008 and np.linalg.norm(c5[:2] - mid[:2]) < 0.008,
          "%s / %s, %s / %s" % (np.round(c0, 3), np.round(top, 3), np.round(c5, 3), np.round(mid, 3)))
    nz = fr[1]["n"][len(fr[1]["n"]) // 2]
    side0 = float((c5 - mid) @ nz)
    gz.node_set(zsim, 1, flipnormal=True)
    c5f = centroid(zip_prims(zsim, "slider"))
    check("Flip Zipper Normal: the slider on the other face of the cloth", side0 > 0 and float((c5f - mid) @ nz) < 0, "%.4f %.4f" % (side0, float((c5f - mid) @ nz)))
    gz.node_set(zsim, 1, flipnormal=False)
    gz.show_part(zsim, 1, "teeth", False)
    check("Hide Teeth: no teeth drawn, the rest is", len(zip_prims(zsim, "teeth")) == 0 and len(zip_prims(zsim, "slider")) == 12)
    gz.show_part(zsim, 1, "teeth")
    check("... toggled back", len(zip_prims(zsim, "teeth")) == 600)
    zsim.parm("showzippers").set(0)
    check("Show Zipper off: none drawn", len(zip_prims(zsim)) == 0)
    zsim.parm("showzippers").set(1)
    f_ = gz.node_frames(zsim)[0][1]
    x0 = f_["slider"][1][0]
    gz.node_set(zsim, 1, rot=[0.0, 30.0, 0.0], pullrot=40.0)
    f_ = gz.node_frames(zsim)[0][1]
    a_sl = math.degrees(math.acos(np.clip(f_["slider"][1][0] @ x0, -1, 1)))
    a_pl = math.degrees(math.acos(np.clip(f_["puller"][1][2] @ f_["slider"][1][2], -1, 1)))
    check("the slider turned 30 degrees about its own Y (out of the cloth), the puller 40 degrees about its hinge from the slider", abs(a_sl - 30) < 0.5 and abs(a_pl - 40) < 0.5,
          "%.1f %.1f" % (a_sl, a_pl))
    hinge0 = gz.node_frames(zsim)[0][1]["puller"][0]
    d = gz.load(zsim)
    gz.set_style(d, gz.DEFAULT, puller={"hinge": [0.0, 0.001, 0.003]})
    gz.store(zsim, d)
    f_ = gz.node_frames(zsim)[0][1]
    check("the puller's hinge moved (3 mm along the slider, 1 mm out)", np.allclose(f_["puller"][0] - hinge0, np.asarray(f_["slider"][1]).T @ [0.0, 0.001, 0.003], atol=1e-9))
    tdir = (f_["path"][-1] - f_["path"][0]) / np.linalg.norm(f_["path"][-1] - f_["path"][0])
    along = {}
    for fill in ("up", "down"):
        d = gz.load(zsim)
        gz.reset_style(d, gz.DEFAULT)
        gz.set_style(d, gz.DEFAULT, fill=fill, **{"teeth.pitch": 0.003})
        gz.store(zsim, d)
        along[fill] = (float((centroid(zip_prims(zsim, "teeth")) - f_["path"][0]) @ tdir), len(zip_prims(zsim, "teeth")) // 12)
    check("Fill Direction: 66 whole teeth (3 mm pitch) from the bottom (up) or from the top (down): the 2 mm left over at the other end",
          along["up"][1] == along["down"][1] == 66 and abs(along["down"][0] - along["up"][0] - 0.002) < 0.0003, str(along))
    d = gz.load(zsim)
    gz.reset_style(d, gz.DEFAULT)
    gz.store(zsim, d)
    gz.reset_placement(zsim, 1)
    check("Reset Placement: no turns", gz.record(gz.load(zsim), 1)["rot"] == [0.0, 0.0, 0.0] and gz.record(gz.load(zsim), 1)["pullrot"] == 0.0)
    d = gz.load(zsim)
    gz.set_style(d, gz.DEFAULT, ways="twoway", bottomstop={"end": "open"})
    gz.set_props(d, 1, slider=0.3, slider2=0.2)
    gz.store(zsim, d)
    check("Two-Way: two sliders and two pullers; open end: a bottom stopper on each side", len(zip_prims(zsim, "slider")) == 24 and len(zip_prims(zsim, "puller")) == 24
          and len(zip_prims(zsim, "bottomstop")) == 24)
    d = gz.load(zsim)
    gz.reset_style(d, gz.DEFAULT)
    gz.set_props(d, 1, slider=0.0, slider2=0.0, status="inactive")
    gz.store(zsim, d)
    cols = {tuple(round(c, 2) for c in p.attribValue("Cd")) for p in zip_prims(zsim)}
    check("Inactive: drawn grey; Freeze: blue", cols == {gz.STATUS_COLOR["inactive"]} and (gz.node_set(zsim, 1, status="freeze") or True)
          and {tuple(round(c, 2) for c in p.attribValue("Cd")) for p in zip_prims(zsim)} == {gz.STATUS_COLOR["freeze"]}, str(cols))
    gz.node_set(zsim, 1, status="active")


# ==== the 3D tool
def state3d(sim):
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})

    def ev3(reason, ray, shift=False):
        if reason in (R.Start, R.Picked):
            st.acted, st.drag_end = 0.0, 0.0
        e = RayEvent(ray, reason, shift)
        st.ray = e.ray()
        return st._mode3d_event(e, reason)
    return st, ev3


def press_drag(ev3, ray0, rays):
    ev3(R.Start, ray0)
    for r in rays:
        ev3(R.Active, r)
    ev3(R.Changed, rays[-1])


def ring_point(ring, pivot, axis, k, deg):
    """Point k of a ring turned `deg` about `axis` through the pivot."""
    return pivot + gzm.rotation(axis, math.radians(deg)) @ (ring[k] - pivot)


if "state3d" in want:
    print("== state3d: the 3D tool's zipper mode (simulation off)")
    gz.store(zsim, {"nextid": 2, "styles": [], "zippers": [dict(gz.ZIPPER, zid=1, name="Zipper 1")]})
    st, ev3 = state3d(zsim)
    st.set_mode3d("zipselect")
    fr, lads = gz.node_frames(zsim)
    f1 = fr[1]
    mid = gz._interp(f1["s"], f1["path"], 0.5)[0]
    ev3(R.Start, ray_at(mid))
    ev3(R.Picked, ray_at(mid))
    check("Zipper mode: a click on the zipper's middle line picks it", st.zip_picked == 1 and len(st.draw["zipsel"].geo.prims()) == 1, str(st.zip_picked))
    g = st._zip_gizmo()
    check("... the Slider Gizmo at its slider: the arrow along the zipper, three rings, the puller's ring",
          g is not None and set(g[0]) == {"a2", "r0", "r1", "r2", "q0"} and np.allclose(g[1], f1["slider"][0]), str(g and sorted(g[0])))
    shaft = g[0]["a2"][0] * 0.5 + g[0]["a2"][1] * 0.5
    ev3(R.Located, ray_at(shaft))
    hot = st.zip_hot
    target = gz._interp(f1["s"], f1["path"], 0.6)[0]
    labels0 = len(hou.undos.undoLabels()) if hasattr(hou.undos, "undoLabels") else None
    press_drag(ev3, ray_at(shaft), [ray_at(gz._interp(f1["s"], f1["path"], 0.8)[0]), ray_at(target)])
    rec = gz.record(gz.load(zsim), 1)
    labels1 = hou.undos.undoLabels() if hasattr(hou.undos, "undoLabels") else None
    check("the arrow dragged along the zipper to 60 % of its length: slider 0.4 (open from the top), one undo step",
          hot == "a2" and abs(rec["slider"] - 0.4) < 0.03 and (labels1 is None or len(labels1) == labels0 + 1 and "Unzip/Zip" in labels1[0]),
          "%s %.3f %s" % (hot, rec["slider"], labels1[:2] if labels1 else None))
    g = st._zip_gizmo()
    pivot, axes = g[1], np.asarray(g[2])
    r1 = g[0]["r1"]
    k = int(np.argmax(r1 @ axes[0]))
    press_drag(ev3, ray_at(r1[k]), [ray_at(ring_point(r1, pivot, axes[1], k, 15)), ray_at(ring_point(r1, pivot, axes[1], k, 30))])
    rec = gz.record(gz.load(zsim), 1)
    f_ = gz.node_frames(zsim)[0][1]
    ang = math.degrees(math.acos(np.clip(f_["slider"][1][0] @ axes[0], -1, 1)))
    check("the ring about the slider's Y (out of the cloth) dragged 30 degrees: the slider turned 30 degrees", abs(ang - 30) < 2.0, "rot %s, %.1f" % (np.round(rec["rot"], 1), ang))
    g = st._zip_gizmo()
    q0 = g[0]["q0"]
    hinge, paxes = gz.node_frames(zsim)[0][1]["puller"]
    paxes = np.asarray(paxes)
    k = int(np.argmax(q0 @ paxes[1]))
    side = lambda p: ray_at(p, 1.0, axis=0)                   # the puller's ring is seen edge-on from the front: a side view
    front, st.scene_viewer.vp = st.scene_viewer.vp, SideViewport()
    press_drag(ev3, side(q0[k]), [side(ring_point(q0, hinge, paxes[0], k, 20)), side(ring_point(q0, hinge, paxes[0], k, 40))])
    st.scene_viewer.vp = front
    rec = gz.record(gz.load(zsim), 1)
    check("the puller's ring dragged 40 degrees: the puller alone turns (pullrot), the slider stays", abs(abs(rec["pullrot"]) - 40) < 2.0 and abs(ang - 30) < 2.0,
          "pullrot %.1f" % rec["pullrot"])
    st.edit3d("zipreset3d", ui)
    rec = gz.record(gz.load(zsim), 1)
    check("right mouse button > Reset Zipper Placement: slider and puller back", rec["rot"] == [0.0, 0.0, 0.0] and rec["pullrot"] == 0.0)
    ui.answers.append(lambda shown: (0, ("75", shown[1])))
    st.edit3d("zipunzip3d", ui)
    check("Unzip/Zip...: typed 75 %: slider 0.75", abs(gz.record(gz.load(zsim), 1)["slider"] - 0.75) < 1e-9 and ui.asked[-1][0] == "Unzip/Zip")
    ui.answers.append((0, ("Side Zipper", gz.DEFAULT, "active")))
    st.edit3d("zipprops3d", ui)
    check("Zipper Properties...: renamed", gz.record(gz.load(zsim), 1)["name"] == "Side Zipper")
    stat = []
    for item in ("zipinactive3d", "zipfreeze3d", "zipactive3d"):
        st.edit3d(item, ui)
        stat.append(gz.record(gz.load(zsim), 1)["status"])
    check("Zipper Status: Inactive, Freeze, Active", stat == ["inactive", "freeze", "active"], str(stat))
    st.edit3d("zipflipdir3d", ui)
    st.edit3d("zipflipnormal3d", ui)
    rec = gz.record(gz.load(zsim), 1)
    check("Flip Tape Sewing Direction, Flip Zipper Normal", rec["flipdir"] and rec["flipnormal"])
    st.edit3d("zipflipdir3d", ui)
    st.edit3d("zipflipnormal3d", ui)
    pz0 = gz.node_frames(zsim)[0][1]["puller"][1][2]
    st.edit3d("zipflipslider3d", ui)
    pz1 = gz.node_frames(zsim)[0][1]["puller"][1][2]
    check("Flip Slider: the puller to the other end (turned 180 degrees)", gz.record(gz.load(zsim), 1)["flipslider"] and pz0 @ pz1 < -0.999, "%.3f" % (pz0 @ pz1))
    st.edit3d("zipflipslider3d", ui)
    st.edit3d("zipshow_puller", ui)
    hid = len(zip_prims(zsim, "puller"))
    st.edit3d("zipshow_puller", ui)
    check("Show / Hide Zipper Puller: hidden, then shown", hid == 0 and len(zip_prims(zsim, "puller")) == 12)
    # Zipper Styles...
    pick = lambda name: (lambda rows: [next(i for i, r in enumerate(rows) if r.startswith(name + "  "))])
    act = lambda label: (lambda buttons: buttons.index(label))
    ui.answers += [pick(gz.DEFAULT), act("Add")]
    st.edit3d("zipstyles3d", ui)
    ui.answers += [pick("Zipper Style 1"), act("Edit Values..."),
                   lambda init: (0, ("twoway", "metal", "8", "10", "2 3", "1.5", "2", "3", "2", "open", "down", "1.2", "120 3", "on off"))]
    st.edit3d("zipstyles3d", ui)
    s = gz.style_of(gz.load(zsim), "Zipper Style 1")
    check("Zipper Styles...: Add (Zipper Style 1); Edit Values (Two-Way, metal, #8, tape 10 mm, 2 x / 3 x, weights, open end, fill down, tape 1.2 mm thick, "
          "fold 120 degrees strength 3, slider flipped)",
          s["name"] == "Zipper Style 1" and s["ways"] == "twoway" and s["type"] == "metal" and s["gauge"] == 8 and abs(s["tape"]["width"] - 0.01) < 1e-9
          and s["tape"]["stretch"] == 2 and s["tape"]["bend"] == 3 and s["slider"]["weight"] == 3 and s["bottomstop"]["end"] == "open" and s["fill"] == "down"
          and abs(s["tape"]["thickness"] - 0.0012) < 1e-9 and s["tape"]["fold"] == 120 and s["tape"]["foldstrength"] == 3 and s["slider"]["flip"] and not s["slider"]["opposite"],
          str((s["ways"], s["gauge"], s["fill"], s["tape"]["fold"])))
    ui.answers += [pick("Zipper Style 1"), act("Assign to Picked Zipper")]
    st.edit3d("zipstyles3d", ui)
    check("... Assign to Picked Zipper", gz.record(gz.load(zsim), 1)["style"] == "Zipper Style 1")
    spath = os.path.join(TMP, "tool_styles.json")
    ui.answers += [pick("Zipper Style 1"), act("Save Styles..."), spath]
    st.edit3d("zipstyles3d", ui)
    saved = json.load(open(spath))["zipper_styles"] if os.path.exists(spath) else []
    ui.answers += [pick(gz.DEFAULT), act("Open Styles..."), spath]
    st.edit3d("zipstyles3d", ui)
    names = [s_["name"] for s_ in gz.load(zsim)["styles"]]
    check("... Save Styles (a json file), Open Styles (added, renamed)", [s_["name"] for s_ in saved] == [gz.DEFAULT, "Zipper Style 1"]
          and names == [gz.DEFAULT, "Zipper Style 1", "Default Zipper 1", "Zipper Style 1 1"], str(names))
    opath = OCTA_PATH
    ui.answers += [pick("Zipper Style 1"), act("Register Zipper OBJ..."), opath, lambda init: (0, ("puller", "mm", "0", "x z -y"))]
    st.edit3d("zipstyles3d", ui)
    sz = gz.style_of(gz.load(zsim), "Zipper Style 1")["puller"]["size"]
    check("... Register Zipper OBJ (a puller, mm, file Z as its Y): the zipper's puller is that mesh (two pullers of 8 triangles), 10 x 16 x 12 mm",
          len(zip_prims(zsim, "puller")) == 16 and np.allclose(sz, [0.010, 0.016, 0.012], atol=1e-7), "%d %s" % (len(zip_prims(zsim, "puller")), sz))
    ui.answers += [pick("Zipper Style 1"), act("Rename..."), (0, "Heavy")]
    st.edit3d("zipstyles3d", ui)
    ui.answers += [pick("Heavy"), act("Copy")]
    st.edit3d("zipstyles3d", ui)
    ui.answers += [pick("Heavy"), act("Reset")]
    st.edit3d("zipstyles3d", ui)
    d = gz.load(zsim)
    check("... Rename (the zipper follows), Copy, Reset", gz.record(d, 1)["style"] == "Heavy" and any(s_["name"] == "Heavy Copy 1" and s_["ways"] == "twoway" for s_ in d["styles"])
          and gz.style_of(d, "Heavy")["ways"] == "oneway")
    ui.answers += [pick("Heavy"), act("Delete")]
    st.edit3d("zipstyles3d", ui)
    check("... Delete (the zipper back to Default Zipper)", gz.record(gz.load(zsim), 1)["style"] == gz.DEFAULT and "Heavy" not in [s_["name"] for s_ in gz.load(zsim)["styles"]])
    st.edit3d("zipsym3d", ui)
    zips = gz.zippers_of(zsew)
    new = max(zips)
    rows = gp.seam_rows(zsew)
    rn = rows[zips[new][0] - 1]
    lad2 = gz.ladders(zsim.geometry()).get(new)
    uvz = np.array(zsim.geometry().pointFloatAttribValues("pattern")).reshape(-1, 3)
    ends2 = (round(float(uvz[lad2["a"][0], 1]), 3), round(float(uvz[lad2["a"][-1], 1]), 3)) if lad2 else None
    check("Duplicate Zipper Symmetrically: a second zipper on the mirror images (zA's left edge, zB's right edge), 200 mm, bottom (y 0.05) to top, its record copied",
          len(zips) == 2 and {rn["panela"], rn["panelb"]} == {"zA", "zB"} and abs(side_len(zsew, zips[new][0], 0) - 0.2) < 1e-4
          and {point_on(zsew, zips[new][0], 0, 0)[0], point_on(zsew, zips[new][0], 1, 0)[0]} == {0.0, 0.45} and gz.record(gz.load(zsim), new)["slider"] == 0.75
          and ends2 == (0.05, 0.25), "%s %s, bottom .. top %s" % (zips, rn, ends2))
    st.zip_key("esc")
    check("Esc: nothing picked", st.zip_picked is None)
    fr, _ = gz.node_frames(zsim)
    mid2 = gz._interp(fr[new]["s"], fr[new]["path"], 0.5)[0]
    ev3(R.Start, ray_at(mid2))
    ev3(R.Picked, ray_at(mid2))
    picked = st.zip_picked
    st.onKeyEvent({"ui_event": RayEvent(ray_at(mid2), R.Located, key="Delete")})
    check("the Delete key deletes the picked zipper (its seams and its record)", picked == new and new not in gz.zippers_of(zsew) and gz.find(gz.load(zsim), new) is None,
          "%s %s" % (picked, gz.zippers_of(zsew)))
    gz.set_slider(zsim, 1, 0.0)


# ==== GPU: live slider and weight while simulated
class Proc(object):
    def poll(self):
        return None


def stand_in_session(sim, info, prefix, P):
    """A garment_shape session on the files du.run's solver reads (its seams, properties and zipper weights), so the
    3D tool and Garment Sim's cook send to that solver as they do while simulated."""
    import garment_objtrim
    S = gs._Session()
    S.node, S.prefix, S.gen, S.proc, S.ready, S.dirty = sim, prefix, 0, Proc(), 1.0, False
    S.ctl, S.tgt, S.sew = gl.control(prefix)
    S.swp, S.zms = gl.props_file(prefix), gl.zmass_file(prefix)
    S.client = gl.attach(prefix, 0)
    S.settings, S.fabrics, S.objkey = info["settings"], info.get("fabrics"), garment_objtrim.key(sim)
    S.key, S.seamkey, S.pairs, S.seam_of = info["key"], info["seamkey"], info["pairs"], info["seam_of"]
    S.zgen, S.zkey, S.zinfo = gz.genkey(sim), gz.key(sim), info["zipper"]
    S.P, S.mesh, S.tris, S.patch, S.uv = np.asarray(P, dtype=np.float32), None, info["tris"], info["patch"], info["uv"]
    hou.session._garment_shape = S
    return S


def slide_by_tool(st, ev3, sim, zid, to_s):
    """Simulated: a press on the zipper near its slider, dragged along it to s = to_s (the 3D tool's Unzip / Zip)."""
    fr, _ = gz.node_frames(sim)
    f = fr[zid]
    rec = gz.record(gz.load(sim), zid)
    s0 = gz.slider_s(rec)
    start = gz._interp(f["s"], f["path"], min(max(s0, 0.02), 0.98))[0]
    press_drag(ev3, ray_at(start), [ray_at(gz._interp(f["s"], f["path"], (s0 + to_s) / 2)[0]), ray_at(gz._interp(f["s"], f["path"], to_s)[0])])
    return gz.record(gz.load(sim), zid)


if "zipgpu" in want:
    print("== zipgpu: a zipper on the GPU, its weight and its slider live")
    hg, hpat, hsew, hmesh, hsim = chain("zipper_gpu", gravity=-9.81)
    x = zip_panels(hpat, hsew, gap=0.03)
    geo = hsew.inputs()[0].geometry()
    on_x = lambda name, x_: next(p for p in geo.prims() if p.attribValue("panel") == name and all(abs(v.point().position()[0] - x_) < 1e-6 for v in p.vertices()))
    ea, eb = on_x("zA", 0.2), on_x("zB", x)                  # zA's right edge runs up, zB's left edge down
    gz.create(hsew, geo, [(ea.number(), 0.0, 1.0)], [(eb.number(), 1.0, 0.0)], name="Fly", sims=[hsim])
    info = info_of(hsim)
    uv = info["uv"][:, :2]
    held = np.flatnonzero(((info["patch"] == "zA") & (uv[:, 0] < 0.005)) | ((info["patch"] == "zB") & (uv[:, 0] > x + 0.195)))
    info["point_fixed"] = held.astype(np.int32)              # the outer edges held where they are (a made-up frame)
    L = info["zipper"]["ladders"][1]
    print("   %d points, %d held, ladder %d pairs %.3f m, zipper weight %.2f g" % (len(info["P"]), len(held), len(L["a"]), L["length"], info["zmass"][:, 1].sum() * 1000))
    run = {"phase": 0, "P": {}, "S": None, "sent": {}}
    st, ev3 = state3d(hsim)
    st.set_mode3d("zipselect")

    def on_line(line, prefix, ctl):
        ctl[1] += 1
        if line.startswith("zipper weight") or line.startswith("resting"):
            print("   |", line.strip(), flush=True)
        if not line.startswith("resting"):
            return
        c = gl.attach(prefix, 0)
        P = c.read().astype(float) if c is not None else None
        run["P"][run["phase"]] = P
        if run["phase"] == 0:                               # zipped: a 20 g slider (Zipper Styles..., while simulated)
            S = run["S"] = stand_in_session(hsim, info, prefix, P)
            seq0 = int(S.sew[0])
            ui.answers += [lambda rows: [0], lambda b: b.index("Edit Values..."),
                           lambda init: (0, init[:7] + ("20",) + init[8:])]
            st.edit3d("zipstyles3d", ui)
            run["sent"][0] = (int(S.sew[0]) > seq0, int(S.sew[1]), int(S.sew[3]), float(np.array(S.zms[:int(S.sew[3])])[:, 1].sum() * 1000))
        elif run["phase"] == 1:                             # the slider dragged with the 3D tool to half open
            S = run["S"]
            S.P = P.astype(np.float32)
            seq0 = int(S.sew[0])
            rec = slide_by_tool(st, ev3, hsim, 1, 0.5)
            run["sent"][1] = (int(S.sew[0]) > seq0, int(S.sew[1]), rec["slider"])
        else:
            _, tgt, _ = gl.control(prefix)
            gl.send(ctl, tgt, [], [], quit=True)
        run["phase"] += 1

    t0 = time.time()
    out = du.run(info, idle=60, on_line=on_line, frames=9000, every=0, until_rest=False)
    hou.session._garment_shape = None
    print("   %s (%.0f s)" % (out["ended"], time.time() - t0))
    lines = [l for l in out["out"].splitlines() if l.startswith("zipper weight")]
    P0, P1, P2 = (run["P"].get(k) for k in range(3))
    rec = gz.record(gz.load(hsim), 1)
    st_ = gz.style_of(gz.load(hsim), rec["style"])
    if P0 is not None:
        cg, _ = gz.open_gap(P0, L, dict(rec, slider=0.0), st_)
        check("zipped on the GPU: the zipper's pairs within 2 mm (the panels' outer edges held 30 mm further apart than they meet)", cg <= GAP, "%.2f mm" % (cg * 1000))
        check("... the solver took the zipper's weight (300 mm: 12.5 g on its 62 points)", bool(lines) and "62 points carry 12.50 g" in lines[0], lines[0] if lines else "")
    else:
        check("zipped on the GPU", False, out["ended"])
    sent = run["sent"].get(0)
    check("a 20 g slider while simulated: the new weights sent at once (a new seam file, the same pairs, 12.5 + 18.5 = 31 g)", sent is not None and sent[0]
          and sent[1] == len(info["pairs"]) and abs(sent[3] - 31.0) < 1e-3, str(sent))
    if P0 is not None and P1 is not None:
        top = np.r_[L["a"][-2:], L["b"][-2:]]
        drop = float(P0[top, 1].mean() - P1[top, 1].mean())
        check("... the solver took it (zipper weight 31.00 g) and the zipper's top, where the slider is, hangs lower (by 3 mm or more)",
              any("carry 31.00 g" in l for l in lines) and drop >= 0.003, "%.1f mm; %s" % (drop * 1000, lines[1:2]))
    sent = run["sent"].get(1)
    check("the slider dragged with the 3D tool while simulated to half open: the pairs sent at once (the bottom 16 of the 31 zipper pairs)", sent is not None and sent[0]
          and sent[1] == 16 and abs(sent[2] - 0.5) < 0.03, str(sent))
    if P2 is not None:
        cg, og = gz.open_gap(P2, L, dict(rec, slider=sent[2] if sent else 0.5), st_)
        gaps = np.linalg.norm(P2[L["a"]] - P2[L["b"]], axis=1)
        check("... on the GPU the bottom half stays closed (2 mm) and the top half opens (the top 15 mm or more, the open part 5 mm on average)",
              cg <= GAP and og >= 0.005 and gaps[-1] >= 0.015, "closed %.2f mm, open mean %.1f mm, top %.1f mm" % (cg * 1000, og * 1000, gaps[-1] * 1000))
    else:
        check("half open on the GPU", False, out["ended"])
    hg.destroy()


# ==== the reference skirt
def fold_at(info, Pn, panel_name, x, y, d):
    """The fold (degrees, 180 flat, toward 0: the right side onto the front, toward 360: onto the back) of panel
    `panel_name` at its vertical line x, at height y between points d to its left and right (as
    tests/test_pleats_elastic_mn.py)."""
    uv = info["uv"][:, :2].astype(float)
    own = np.flatnonzero(info["patch"] == panel_name)
    at = lambda q: own[np.linalg.norm(uv[own] - q, axis=1).argmin()]
    o, a, b = at((x, y)), at((x - d, y)), at((x + d, y))
    t = Pn[at((x, y + 0.02))] - Pn[at((x, y - 0.02))]
    t /= np.linalg.norm(t)
    tris = info["tris"]
    tsel = tris[np.isin(tris, own).all(axis=1)]
    cen = uv[tsel].mean(axis=1)
    near_a = tsel[np.argsort(np.linalg.norm(cen - (x - d / 2, y), axis=1))[:4]]
    nrm = gplace._front(Pn, uv, near_a).sum(axis=0)
    nrm -= t * nrm.dot(t); nrm /= np.linalg.norm(nrm)
    xa = Pn[a] - Pn[o]; xa -= t * xa.dot(t); xa -= nrm * xa.dot(nrm); xa /= np.linalg.norm(xa)
    wb = Pn[b] - Pn[o]; wb -= t * wb.dot(t)
    return (180.0 - float(np.degrees(np.arctan2(wb.dot(nrm), -wb.dot(xa))))) % 360.0


def _with_positions(sim, P):
    """Garment Sim's garment with the points at P (a frame of the solver)."""
    g = hou.Geometry()
    g.merge(sim.node("start_from_last").geometry())
    g.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)
    return g


def body_centre_x(body):
    b = body.boundingBox()
    return (b.minvec()[0] + b.maxvec()[0]) / 2


if "skirt" in want and os.path.exists(du.AVATAR):
    print("== skirt: the stage-3 reference pleated skirt on the avatar's skin")
    import garment_pleats as gpl
    t0 = time.time()
    r = gtools.make_chain(workspace=False, garment="skirt", fbx=du.AVATAR, skin=du.SKIN)
    pat, sew, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"])
    P_, _ = gp.load(pat)
    byname = {p["name"]: p for p in P_}
    errs = [n.path() for n in (pat, sew, hou.node(r["mesh"]), sim) if n.errors()]
    pleats = {n: [s for s in byname[n].get("internals") or () if s.get("kind") == "pleat"] for n in ("skirt_front", "skirt_back")}
    elastic = {n: [(e["ratio"], e["on"]) for e in byname[n].get("elastic") or []] for n in ("band_front", "band_back")}
    zips = gz.zippers_of(sew)
    rows = gp.seam_rows(sew)
    groups = {gpl.group_of(sew, i) for i in range(1, len(rows) + 1)} - {0}
    print("   panels %s; %d seams (%d Pleats Sewing groups), zippers %s; pleat lines %s; elastic %s (%.1f s)" % (sorted(byname), len(rows), len(groups), zips,
          {k: len(v) for k, v in pleats.items()}, elastic, time.time() - t0))
    check("the skirt: waistband front / back, skirt front / back; no node errors", sorted(byname) == ["band_back", "band_front", "skirt_back", "skirt_front"] and not errs, str(errs))
    check("... knife pleats on both skirt panels (2 pleats: 5 fold lines each, inside and outside ones), the band sewn to them by Pleats Sewing, an elastic (90 %) on each band's top",
          all(len(v) == 5 and any(s_["fold"]["angle"] > 180 for s_ in v) and any(s_["fold"]["angle"] < 180 for s_ in v) for v in pleats.values()) and len(groups) >= 2 and all(byname[n].get("pleats") for n in ("skirt_front", "skirt_back"))
          and all(elastic[n] == [(90.0, True)] for n in ("band_front", "band_back")), "%s %s %s" % ({k: len(v) for k, v in pleats.items()}, groups, elastic))
    data = gz.load(sim)
    check("... a side zipper (its record on Garment Sim: Side Zipper, closed)", len(zips) == 1 and [(z["name"], z["slider"]) for z in data["zippers"]] == [("Side Zipper", 0.0)],
          str(data["zippers"]))
    info = info_of(sim)
    zid = list(zips)[0]
    L = info["zipper"]["ladders"][zid]
    body = sim.node("body_triangles").geometry()
    sd0 = du.signed_distance(info["P"].astype(float), body)
    check("it starts outside the skin; the zipper (182 mm: 142 of skirt, 40 of band) weighs on the cloth", sd0.min() > 0 and abs(L["length"] - 0.182) < 0.002
          and len(info["zmass"]) > 0, "nearest %.4f m, %.3f m" % (sd0.min(), L["length"]))
    run = {"phase": 0, "P": {}, "S": None, "sent": None}
    st, ev3 = state3d(sim)
    st.set_mode3d("zipselect")

    def on_line(line, prefix, ctl):
        ctl[1] += 1
        if line.startswith("zipper weight") or line.startswith("resting"):
            print("   |", line.strip(), "(%.0f s)" % (time.time() - t0), flush=True)
        if not line.startswith("resting"):
            return
        c = gl.attach(prefix, 0)
        P = c.read().astype(float) if c is not None else None
        run["P"][run["phase"]] = P
        if run["phase"] == 0:                               # the slider dragged half open with the 3D tool, simulated
            S = run["S"] = stand_in_session(sim, info, prefix, P)
            seq0 = int(S.sew[0])
            rec = slide_by_tool(st, ev3, sim, zid, 0.5)
            run["sent"] = (int(S.sew[0]) > seq0, int(S.sew[1]), rec["slider"])
        else:
            _, tgt, _ = gl.control(prefix)
            gl.send(ctl, tgt, [], [], quit=True)
        run["phase"] += 1

    out = du.run(info, idle=60, on_line=on_line, frames=9000, every=0, until_rest=False)
    hou.session._garment_shape = None
    print("   %s (%.0f s)" % (out["ended"], time.time() - t0))
    Pc, Po = run["P"].get(0), run["P"].get(1)
    rec0 = dict(gz.record(gz.load(sim), zid), slider=0.0)
    stl = gz.style_of(gz.load(sim), rec0["style"])
    if Pc is None:
        check("the skirt drapes to rest", False, out["ended"])
    else:
        mm = du.measure(info, Pc, body)
        cg, _ = gz.open_gap(Pc, L, rec0, stl)
        print("   zipped: seams %.2f mm, zipper %.2f mm, stretch %.3f, inside %d, nearest %.4f m, y %.3f .. %.3f" % (
            mm["gap"] * 1000, cg * 1000, mm["stretch"], mm["inside"], mm["nearest"], Pc[:, 1].min(), Pc[:, 1].max()))
        check("zipped (slider 0): the skirt drapes to rest; seams within 2 mm, the zipper within 2 mm, edges at most 1.6 x, no point inside the body",
              mm["gap"] <= GAP and cg <= GAP and mm["stretch"] <= 1.6 and mm["inside"] == 0, "%.2f mm, %.2f mm, %.3f, %d inside" % (mm["gap"] * 1000, cg * 1000, mm["stretch"], mm["inside"]))
        folds = []
        for name in ("skirt_front", "skirt_back"):
            sk = byname[name]
            top = max(q[1] for q in sk["pts"])
            for s in pleats[name]:
                xl = s["pts"][0][0]
                folds.append((name, round(xl, 3), s["fold"]["angle"], fold_at(info, Pc, name, xl, top - 0.04, sk["pleats"][0]["depth"] / 2)))
        ins = [f[3] for f in folds if f[2] > 180]
        outs = [f[3] for f in folds if f[2] < 180]
        check("... the pleats hold: each fold line folded to its side, at least 60 degrees past flat (inside past 240, outside under 120), 40 mm below the band",
              len(folds) == 10 and len(ins) >= 2 and len(outs) >= 2 and all(v > 240 for v in ins) and all(v < 120 for v in outs), ", ".join("%s %.3f %g %.0f" % f for f in folds))
        g3, fr3 = gz.build3d(gz.load(sim), got.cloth(_with_positions(sim, Pc)), {zid: L})
        parts3 = sorted({p.attribValue("zippart") for p in g3.prims()})
        Z = np.array([tuple(p.position()) for p in g3.points()], dtype=float)
        path = fr3[zid]["path"]
        dz = np.min(np.linalg.norm(Z[:, None, :] - path[None, ::2, :], axis=2), axis=1)
        side_x = np.abs(path[:, 0] - body_centre_x(body)).mean()
        check("... the 3D zipper on the draped skirt: all its parts, every point within 30 mm of the zipper's line, on the skirt's side (100 mm or more off the middle)",
              parts3 == sorted(gz.PARTS) and dz.max() <= 0.03 and side_x >= 0.1, "%s, %.1f mm, side %.3f m" % (parts3, dz.max() * 1000, side_x))
    sent = run["sent"]
    check("the slider dragged with the 3D tool while simulated to 0.5: the pairs sent at once (no new model)", sent is not None and sent[0] and abs(sent[2] - 0.5) < 0.03
          and sent[1] < len(info["pairs"]), str(sent))
    if Po is not None:
        mo = du.measure(info, Po, body)
        rec5 = dict(rec0, slider=sent[2] if sent else 0.5)
        cg, og = gz.open_gap(Po, L, rec5, stl)
        gaps = np.linalg.norm(Po[L["a"]] - Po[L["b"]], axis=1)
        print("   half open: zipper closed part %.2f mm, open part %.1f mm on average (top %.1f mm); stretch %.3f, inside %d" % (
            cg * 1000, og * 1000, gaps[-1] * 1000, mo["stretch"], mo["inside"]))
        check("... half open on the GPU: the lower half stays closed (2 mm), the upper half opens (10 mm or more on average), still no point inside the body",
              cg <= GAP and og >= 0.01 and mo["inside"] == 0, "%.2f mm, %.1f mm, %d inside" % (cg * 1000, og * 1000, mo["inside"]))
    else:
        check("half open on the GPU", False, out["ended"])


print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
