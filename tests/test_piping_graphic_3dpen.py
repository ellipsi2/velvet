"""Headless checks of wave 11B: Piping and Binding, Puckering, Register Topstitch, Graphic and 3D lines
(garment_piping.py, garment_pucker.py, garment_graphic.py, garment_pen.py, garment_decor_state.py, the new parts of
garment_trim.py and garment_bake.py, the 3D Lines menu of garment_avatar_edit.py).
docs/md_comparison.md rows 629, 631 - 639, 671 - 681, 687, 725, 726, 807 - 812.

  piping   (no GPU) Piping by two clicks on an outline and all round (the same place again), by two clicks on the
           garment; Edit Piping (select, drag the end: Edit Piping Length); Piping / Binding Property (name, width
           1 - 15 mm, particle distance 1 - 5 mm, caps, fabric, hide, mesh); Modify Status (delete, redrape, deactivate,
           freeze, quad / tri, hide, show all) and Show Piping; Binding Under / Over / Both (width 1 - 50 mm, length
           50 - 200 %, particle distance 4 - 20 mm); the tube and the bands on Garment Sim's TRIM output (their sizes,
           caps, quad / tri, material slot), the solver's point_mass_add (twice the width: twice the weight),
           point_fixed of a frozen piping and the binding's elastic (Length 80 %).
  pucker   (no GPU) Puckering styles (add, copy, material preset, rename carries users, assign, assign new, JSON save /
           open); Segment, Free and Seamline Puckering by the pattern tool; Edit Puckering (drag along, length, extend,
           offset, both sides, flip, style); the overlap refused; the 2D drawing.
  stitch   (no GPU) Register Topstitch: a custom OBJ (Y face, origin contact, mm; > 1000 vertices, a wrong origin and
           a standing stitch refused) instanced per stitch on the TRIM output; textures by the 5-map naming rule and a
           PNG set; .sst save / open; the menu of the pattern tool.
  graphic  (no GPU) Graphic styles (add image, copy, category, face, tile, Across Seam, maps, Normal Strength -10..10,
           replace image), Apply Graphic (click, drag a box, by distances to the outline / centre), Copy / Paste /
           Mirror Paste, Duplicate to Symmetric, Delete; Transform (click / Shift / box select, drag, Shift 45 degrees,
           arrows, F1, scale and rotate handles, Z Offset, lock), 2D Graphic Measurement; the decals on the TRIM output
           (both faces, tile, Across Seam onto the sewn panel, uv, material).
  bake     (no GPU) Bake Textures of the flat garment through Garment Finish: puckering changes Normal and Diffuse
           (shade) along its line only; the graphic's colour, roughness, opacity and normal (strength sign) go into
           the maps where it lies, its Across Seam part onto the other panel.
  pen3d    (no GPU) 3D Pen (Garment) by clicks on the cloth (a baseline on the 2D pattern), Edit 3D Pen (drag a
           point, Ctrl+click: a point), Cut & Sew, Symmetric Cut, Trace / Convert, Delete; Styleline Editing (a 3D move
           and a scale change the 2D pattern).
  avatar   (no GPU, Shinano) 3D Pen / Pencil / Eraser / Edit 3D Line on the bare skin (Symmetric, Space / Surface,
           add / move / delete points, Shift, Ctrl+A, the gizmo move, Show / Hide), Flatten of the closed regions
           (each a panel, auto-sewn; merged), Flattening as Straight Line.
  drape    (GPU, Shinano) the front and back regions between two rings and two side lines drawn on the bare skin,
           Flattened, sewn, laid back by Garment Arrange and draped: seams closed, nothing inside the body, the cloth's
           area within a few % of its pattern and of the skin region it was cut from.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_piping_graphic_3dpen.py [section ...]   (exit code 1 when a
check fails; run the GPU section on its own)"""
import json
import math
import os
import shutil
import sys
import tempfile
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "houdini", "viewer_states"))
import garment_pattern as gp
import garment_internal as gi
import garment_shape as gs
import garment_trim as gt
import garment_fabric as gf
import garment_image as gim
import garment_piping as gpi
import garment_pucker as gpk
import garment_graphic as ggr
import garment_pen as gpen
import garment_decor_state as gds
import garment_finish as gfin
import garment_bake as gb
import garment_tools as gtools
import garment_shape_drag
import garment_pattern_edit
import garment_avatar_edit
import drape_util as du

SECTIONS = ("piping", "pucker", "stitch", "graphic", "bake", "pen3d", "avatar", "drape")
want = [s for s in sys.argv[1:] if s in SECTIONS] or [s for s in SECTIONS if s != "drape"]
TMP = tempfile.mkdtemp(prefix="velvet_11b_")
hou.hipFile.setName(os.path.join(TMP, "w11b.hip").replace("\\", "/"))
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


def raises(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except (ValueError, hou.Error):
        return True
    return False


# ---- made-up viewers, dialogs and events (as tests/test_craft_physics.py)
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

    def selectFromList(self, choices, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(choices)))
        return self._answer(tuple(choices))

    def selectFile(self, **kwargs):
        self.asked.append((kwargs.get("title"), kwargs.get("pattern")))
        return self._answer(None)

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
    def __init__(self, reason, x=0.0, y=0.0, shift=False, ctrl=False, key="", alt=False, ray=None):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, ctrl, key, alt)
        self._ray = ray

    def reason(self):
        return self.r

    def ray(self):
        if self._ray is not None:
            return hou.Vector3(*self._ray[0]), hou.Vector3(*self._ray[1])
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


R = hou.uiEventReason
ui = Hou.ui
for m in (garment_shape_drag, garment_pattern_edit, garment_avatar_edit, gds):
    m.hou = Hou()
gs._say = lambda node, short, detail=None, warn=False: detail or short


def square(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def net(name, panels, seams=(), edgelen=0.02):
    """Garment Pattern, Garment Sew, Garment Mesh, a far box body, Garment Sim (the cloth in the pattern plane, z = 0)
    and Garment Finish."""
    g = hou.node("/obj").createNode("geo", name)
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    box = g.createNode("box", "body"); box.parmTuple("size").set((0.1, 0.1, 0.1)); box.parmTuple("t").set((3.0, 3.0, 3.0))
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, box)
    fin = g.createNode("garment_finish"); fin.setInput(0, sim, 0); fin.setInput(1, sim, 1)
    P_, n_ = [], 1
    for nm, pts in panels:
        n_ = gp.add_panel(P_, n_, pts, nm)
    gp.store(pat, P_, n_)
    sew.parm("edgelen").set(edgelen)
    if seams:
        by = {p["name"]: p for p in gp.load(pat)[0]}
        gp.add_seams(sew, [(gp.edges(by[pa])[ka][1], gp.edges(by[pb])[kb][1], rev, pa, pb) for pa, ka, pb, kb, rev in seams])
    return {"g": g, "pat": pat, "sew": sew, "mesh": mesh, "body": box, "sim": sim, "fin": fin}


def two_fronts(name):
    """front_l and front_r (30 x 50 cm, 2 cm apart), the centre front sewn: symmetric partners by their names."""
    return net(name, [("front_l", square(0.0, 0.0, 0.3, 0.5)), ("front_r", square(0.32, 0.0, 0.3, 0.5))], seams=[("front_l", 1, "front_r", 3, 1)])


def pattern_state(pat):
    st = garment_pattern_edit.State(garment_pattern_edit.NAME, Viewer())
    st.onEnter({"node": pat})

    def ev(reason, x, y, shift=False, ctrl=False, alt=False):
        if reason in (R.Start, R.Picked):
            st.acted, st.drag_end = 0.0, 0.0
        st.pointer = (x, y)
        return st.onMouseEvent({"ui_event": Event(reason, x, y, shift, ctrl, alt=alt)})

    def drag(a, b, shift=False, ctrl=False, alt=False, steps=3):
        ev(R.Start, a[0], a[1], shift, ctrl, alt)
        for k in range(1, steps + 1):
            t = k / float(steps)
            ev(R.Active, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, shift, ctrl, alt)
        ev(R.Changed, b[0], b[1], shift, ctrl, alt)
    return st, ev, drag


def mode3d(st, m):
    if st.mode3d != m:
        st.set_mode3d(m)


def state3d(sim):
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})

    def ev3(reason, at, shift=False, ctrl=False, alt=False):
        if reason in (R.Start, R.Picked):
            st.acted, st.drag_end = 0.0, 0.0
        e = Event(reason, at[0], at[1], shift, ctrl, alt=alt)
        st.ray = e.ray()
        return st._mode3d_event(e, reason)
    return st, ev3


def key(st, k):
    return st.onKeyEvent({"ui_event": Event(R.Located, key=k)})


def menu(st, item, **kw):
    return st.onMenuAction(dict({"menu_item": item}, **kw))


def panels_of(pat):
    return gp.load(pat)[0]


def panel_of(pat, name):
    return next(p for p in panels_of(pat) if p["name"] == name)


def trim_prims(geo):
    out = {}
    for pr in geo.prims():
        out.setdefault(pr.attribValue("trimkind"), []).append(pr)
    return out


def prim_points(prims):
    return np.array([v.point().position() for pr in prims for v in pr.vertices()], dtype=float).reshape(-1, 3)


def img(name, a):
    return gim.write(os.path.join(TMP, name), np.asarray(a, dtype=np.float32)).replace("\\", "/")


def write_obj(path, P, F):
    with open(path, "w") as f:
        for p in P:
            f.write("v %g %g %g\n" % tuple(p))
        for t in F:
            f.write("f %s\n" % " ".join(str(i + 1) for i in t))
    return path


def poly_area(ring):
    Q = np.array([q[:2] for q in ring], dtype=float)
    return 0.5 * abs(float(np.dot(Q[:, 0], np.roll(Q[:, 1], -1)) - np.dot(Q[:, 1], np.roll(Q[:, 0], -1))))


def tool(st, name):
    menu(st, "tool", tool=name)


# ==== 1. Piping and Binding
if "piping" in want:
    print("== piping: Piping / Binding in 2D and 3D, properties, status, the TRIM output and the solver")
    n = two_fronts("piping")
    pat, sim = n["pat"], n["sim"]
    st, ev, drag = pattern_state(pat)
    tool(st, "piping2d")
    ev(R.Picked, 0.0, 0.1)                                 # front_l's left edge (from (0, 0.5) down to (0, 0))
    ev(R.Picked, 0.1, 0.0)                                 # its bottom edge
    P_ = panels_of(pat)
    pp = gpi.objects(P_, "piping")
    L = gpi.line_length(P_, pp[0][1]) if pp else 0
    check("Piping: two clicks on an outline: from the first along the outline to the second", len(pp) == 1 and pp[0][0]["name"] == "front_l"
          and len(pp[0][1]["edges"]) == 2 and abs(L - 0.2) < 0.003, "%d, %.1f mm" % (len(pp), L * 1000))
    pid = pp[0][1]["pid"]
    ev(R.Picked, 0.62, 0.2)
    ev(R.Picked, 0.62, 0.2)
    pp = gpi.objects(panels_of(pat), "piping")
    loop = next((o for p, o in pp if o["pid"] != pid), None)
    check("... the same place again: all round the outline (a loop of 1.6 m)", loop is not None and loop["loop"]
          and abs(gpi.line_length(panels_of(pat), loop) - 1.6) < 0.01, str(loop and gpi.line_length(panels_of(pat), loop)))
    check("... drawn in the pattern view: the piping's two sides", len(st.guides["piping2d"].geo.prims()) >= 4 if "piping2d" in st.guides else False)
    tool(st, "editpiping2d")
    ev(R.Picked, 0.0, 0.05)
    check("Edit Piping: a click selects it", st.dec_sel["piping"] == {pid}, str(st.dec_sel))
    line = gpi.chain_line(panels_of(pat), gpi.find(panels_of(pat), "piping", pid)[1])[2]
    drag(line[-1], (0.05, 0.0))
    L2 = gpi.line_length(panels_of(pat), gpi.find(panels_of(pat), "piping", pid)[1])
    check("Edit Piping Length: the end dragged back along the outline shortens it", abs(L2 - 0.15) < 0.004, "%.1f mm" % (L2 * 1000))
    drag(gpi.chain_line(panels_of(pat), gpi.find(panels_of(pat), "piping", pid)[1])[2][0], (0.0, 0.04), ctrl=True)
    L3 = gpi.line_length(panels_of(pat), gpi.find(panels_of(pat), "piping", pid)[1])
    check("... Ctrl: its start dragged", abs(L3 - 0.09) < 0.004, "%.1f mm" % (L3 * 1000))
    ui.answers = [lambda init: (0, ("300", "start"))]
    st.decor2d("pipinglength2d", ui)
    L4 = gpi.line_length(panels_of(pat), gpi.find(panels_of(pat), "piping", pid)[1])
    check("Edit Piping Length... by a number (300 mm from its start)", abs(L4 - 0.3) < 0.002, "%.1f mm" % (L4 * 1000))
    ui.answers = [lambda init: (0, ("Edge piping", "20", "9", "1", "0", "Lining", "0", "tri"))]
    st.decor2d("pipingprops2d", ui)
    o = gpi.find(panels_of(pat), "piping", pid)[1]
    check("Piping Property: name, width (20 mm clamped to 15), particle distance (9 mm clamped to 5), caps, fabric, mesh",
          o["name"] == "Edge piping" and abs(o["width"] - 0.015) < 1e-9 and abs(o["pdist"] - 0.005) < 1e-9 and o["caps"] == [True, False]
          and o["fabric"] == "Lining" and o["mesh"] == "tri", json.dumps({k: o[k] for k in ("width", "pdist", "caps", "mesh")}))
    gpi.node_props(pat, "piping", [pid], width=0.005, pdist=0.002, mesh="quad", caps=[True, True], fabric="")
    # 3D: two clicks on the garment
    st3, ev3 = state3d(sim)
    st3.set_mode3d("piping3d")
    ev3(R.Picked, (0.32, 0.1))
    ev3(R.Picked, (0.32, 0.4))
    pp = gpi.objects(panels_of(pat), "piping")
    p3 = next((o for p, o in pp if o["pid"] not in (pid, loop["pid"])), None)
    check("Piping (Click on Garment): two clicks near front_r's centre front: a piping along it", p3 is not None
          and abs(gpi.line_length(panels_of(pat), p3) - 0.3) < 0.03, str(p3 and gpi.line_length(panels_of(pat), p3)))
    st3.set_mode3d("binding3d")
    ev3(R.Picked, (0.4, 0.5))
    ev3(R.Picked, (0.55, 0.5))
    bb = gpi.objects(panels_of(pat), "binding")
    check("Binding (Click on Garment): on front_r's neck edge", len(bb) == 1 and bb[0][0]["name"] == "front_r", str(len(bb)))
    st3.set_mode3d(None)
    nid3 = bb[0][1]["nid"] if bb else None
    # TRIM output
    tg = sim.geometry(1)
    tp = trim_prims(tg)
    pip = [pr for pr in tp.get("piping", []) if pr.attribValue("trimid") == pid]
    X = prim_points(pip)
    zs = np.ptp(X[:, 2]) if len(X) else 0
    check("TRIM: the piping's tube on the garment (8 sides, its diameter the width 5 mm), with caps and a material slot",
          len(pip) > 8 and abs(zs - 0.005) < 0.0008 and all(pr.attribValue("material_slot") for pr in pip)
          and any(pr.numVertices() == 3 for pr in pip) and any(pr.numVertices() == 4 for pr in pip), "%d prims, %.2f mm" % (len(pip), zs * 1000))
    gpi.node_status(pat, "piping", [pid], "tri")
    pip = [pr for pr in trim_prims(sim.geometry(1)).get("piping", []) if pr.attribValue("trimid") == pid]
    check("Modify Piping Status: Triangle Mesh", pip and all(pr.numVertices() == 3 for pr in pip))
    gpi.node_status(pat, "piping", [pid], "quad")
    gpi.node_status(pat, "piping", [pid], "hide")
    pip = [pr for pr in trim_prims(sim.geometry(1)).get("piping", []) if pr.attribValue("trimid") == pid]
    check("... Hide: not on the TRIM output; drawn grey in 2D", not pip and gpi.find(panels_of(pat), "piping", pid)[1]["hide"])
    st._load(); st._redraw()
    menu(st, "pipingshowall2d")
    check("... Show All", not any(o["hide"] for _, o in gpi.objects(panels_of(pat), "piping")))
    sim.parm("showpiping").set(0)
    off = trim_prims(sim.geometry(1))
    sim.parm("showpiping").set(1)
    check("Show / Hide Piping on Garment Sim", "piping" not in off and "piping" in trim_prims(sim.geometry(1)))
    # bindings: Under, Over, Both on front_l's neck
    gpi.node_status(pat, "binding", [nid3], "delete")
    top = gp.edges(panel_of(pat, "front_l"))[2][1]
    widths = {}
    for typ in gpi.TYPES:
        b = gpi.node_add(pat, "binding", [top], (0.0, 1.0), type=typ, width=0.01)
        pts = prim_points([pr for pr in trim_prims(sim.geometry(1)).get("binding", []) if pr.attribValue("trimid") == b["nid"]])
        widths[typ] = (np.ptp(pts[:, 1]) if len(pts) else 0, pts[:, 2].min() if len(pts) else 0, pts[:, 2].max() if len(pts) else 0)
        gpi.node_status(pat, "binding", [b["nid"]], "delete")
    check("Binding Under / Over / Both: the band 10 mm into the cloth; Over on the front, Under behind it, Both round the edge",
          all(abs(w[0] - 0.01 - 0.0) < 0.002 for w in widths.values()) and widths["over"][1] > -1e-4 and widths["under"][2] < 1e-4
          and widths["both"][1] < 0 < widths["both"][2], json.dumps({k: [round(x * 1000, 2) for x in v] for k, v in widths.items()}))
    check("... a wrong type refused; width / length / particle distance clamped to 1 - 50 mm, 50 - 200 %, 4 - 20 mm",
          raises(gpi.node_add, pat, "binding", [top], (0.0, 1.0), type="side")
          and (lambda b: abs(b["width"] - 0.05) < 1e-9 and b["length"] == 200.0 and abs(b["pdist"] - 0.004) < 1e-9)(
              gpi.node_add(pat, "binding", [top], (0.0, 1.0), width=0.2, length=500, pdist=0.001)))
    nid = gpi.objects(panels_of(pat), "binding")[-1][1]["nid"]
    st._load()
    st.dec_sel = {"piping": set(), "binding": {nid}, "pucker": set(), "graphic": set()}
    ui.answers = [lambda init: (0, ("Neck binding", "over", "12", "80", "6", "", "10", "0"))]
    st.decor2d("pipingprops2d", ui)
    o = gpi.find(panels_of(pat), "binding", nid)[1]
    check("Binding Property: name, type, width, length 80 %, particle distance", o["name"] == "Neck binding" and o["type"] == "over"
          and abs(o["width"] - 0.012) < 1e-9 and o["length"] == 80.0 and abs(o["pdist"] - 0.006) < 1e-9)
    # the solver
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    m1 = float(np.sum(info.get("point_mass_add", 0)))
    els = [e for e in gf.extra_of(panels_of(pat))["panels"]["front_l"].get("elastics", []) if e["eid"] == -nid]
    check("the binding's Length 80 %: an elastic gathering its line (garment_fabric), and weight on the cloth", len(els) == 1 and els[0]["ratio"] == 80.0
          and m1 > 0, "mass %.2f g" % (m1 * 1000))
    gpi.node_status(pat, "binding", [nid], "deactivate")
    info1 = info

    def loop_mass(width):
        gpi.node_props(pat, "piping", [loop["pid"]], width=width)
        inf = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
        return float(np.sum(inf["point_mass_add"]))
    gpi.node_status(pat, "piping", [pid, p3["pid"]], "deactivate")
    ma, mb = loop_mass(0.005), loop_mass(0.01)
    dens = next(f["density"] for f in info1["fabrics"] if f["name"] == gp.DEFAULT_FABRIC) / 1000.0 if info1.get("fabrics") else None
    expect = dens * math.pi * 0.005 * 1.6 if dens else None
    check("... only the loop: 10 mm weighs twice 5 mm, and 5 mm is pi x width x 1.6 m x the fabric's weight",
          abs(mb / max(ma, 1e-12) - 2.0) < 0.02 and (expect is None or abs(ma / expect - 1.0) < 0.05),
          "%.3f g, %.3f g, expected %s" % (ma * 1000, mb * 1000, expect and "%.3f g" % (expect * 1000)))
    gpi.node_status(pat, "piping", [loop["pid"]], "freeze")
    inf = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    fixed = np.asarray(inf.get("point_fixed", []))
    uvf = np.asarray(inf["uv"])[fixed][:, :2] if len(fixed) else np.zeros((0, 2))
    on_out = len(uvf) and all(min(abs(q[0] - 0.32), abs(q[0] - 0.62), abs(q[1]), abs(q[1] - 0.5)) < 0.003 for q in uvf)
    check("Freeze: the frozen piping's cloth points held (point_fixed, all on front_r's outline)", len(fixed) > 20 and on_out, "%d" % len(fixed))
    gpi.node_status(pat, "piping", [loop["pid"]], "redrape")
    o = gpi.find(panels_of(pat), "piping", loop["pid"])[1]
    check("Redrape: unfrozen and active", not o["frozen"] and o["active"])
    st._load()
    st.dec_sel = {"piping": {pid}, "binding": set(), "pucker": set(), "graphic": set()}
    menu(st, "pipingdelete2d")
    check("Delete Piping (menu)", gpi.find(panels_of(pat), "piping", pid)[1] is None)
    n["g"].destroy()


# ==== 2. Puckering
if "pucker" in want:
    print("== pucker: styles, Segment / Free / Seamline Puckering, Edit Puckering")
    n = two_fronts("pucker")
    pat = n["pat"]
    st, ev, drag = pattern_state(pat)
    rows = gpk.load_styles(pat)
    check("the default style: Default Puckering (cotton)", [r["name"] for r in rows] == [gpk.DEFAULT_NAME] and rows[0]["material"] == "cotton")
    a = gpk.add_style(pat)
    s = gpk.set_style(pat, a, material="denim")
    check("Add Puckering Style; material Denim sets its preset (width, depth, spacing, strength)", all(abs(s[k] - gpk.MATERIALS["denim"][k]) < 1e-12 for k in gpk.MATERIALS["denim"]))
    c = gpk.copy_style(pat, a)
    check("Copy Puckering Style", c != a and gpk.style_of(gpk.load_styles(pat), c)["material"] == "denim")
    check("... wrong values refused", raises(gpk.set_style, pat, a, material="silk") and raises(gpk.set_style, pat, a, bogus=1))
    tool(st, "pucker2d")
    ev(R.Picked, 0.15, 0.0)
    pk = gpk.objects(panels_of(pat))
    check("Segment Puckering: a click on a segment: all of it", len(pk) == 1 and pk[0][1]["kind"] == "segment" and pk[0][1]["range"] == [0.0, 1.0])
    k1 = pk[0][1]["kid"]
    ev(R.Picked, 0.15, 0.0)
    check("... the same segment again: refused (one puckering a line)", len(gpk.objects(panels_of(pat))) == 1)
    tool(st, "freepucker2d")
    ev(R.Picked, 0.0, 0.1)
    ev(R.Picked, 0.0, 0.4)
    pk = gpk.objects(panels_of(pat))
    fr = next((o for p, o in pk if o["kind"] == "free"), None)
    check("Free Puckering: two clicks on a line: the stretch between", fr is not None and abs((fr["range"][1] - fr["range"][0]) - 0.6) < 0.02, str(fr and fr["range"]))
    tool(st, "seampucker2d")
    ev(R.Picked, 0.3, 0.25)
    sm = [o for p, o in gpk.objects(panels_of(pat)) if o["kind"] == "seamline"]
    check("Seamline Puckering: a click on a sewn segment: both sides, each the other's pair", len(sm) == 2 and sm[0]["pair"] == sm[1]["kid"]
          and {p["name"] for p, o in gpk.objects(panels_of(pat)) if o["kind"] == "seamline"} == {"front_l", "front_r"})
    tool(st, "editpucker2d")
    ev(R.Picked, 0.15, 0.0)
    check("Edit Puckering: a click selects it", st.dec_sel["pucker"] == {k1})
    ui.answers = [lambda init: (0, ("100", "0", "1", "2", "1", "1", a))]
    st.decor2d("puckeredit2d", ui)
    o = gpk.find(panels_of(pat), k1)[1]
    check("Edit Puckering...: length 100 mm (a Free one now), extend, offset 2 mm, both sides, flip, style", abs(o["range"][1] - o["range"][0] - 1 / 3) < 1e-6
          and o["kind"] == "free" and o["extend"] and abs(o["offset"] - 0.002) < 1e-9 and o["both"] and o["flip"] and o["style"] == a, json.dumps(o)[:200])
    drag((0.05, 0.0), (0.15, 0.0))
    o2 = gpk.find(panels_of(pat), k1)[1]
    check("... dragged along its line 100 mm", abs(o2["range"][0] - (o["range"][0] + 1 / 3)) < 0.01, str(o2["range"]))
    gpk.set_style(pat, a, name="Jeans hem")
    check("renaming a style carries its puckerings", gpk.find(panels_of(pat), k1)[1]["style"] == "Jeans hem")
    st._load()
    st.dec_sel["pucker"] = {k1}
    ui.answers = [lambda choices: [list(choices).index(c)]]
    st.decor2d("puckerassign2d", ui)
    check("Assign Puckering Style", gpk.find(panels_of(pat), k1)[1]["style"] == c)
    st.decor2d("puckerassignnew2d", ui)
    nn = gpk.find(panels_of(pat), k1)[1]["style"]
    check("Assign to New Puckering: a new style of the old one's values", nn not in (c, "Jeans hem", gpk.DEFAULT_NAME) and gpk.style_of(gpk.load_styles(pat), nn)["material"] == "denim")
    jp = os.path.join(TMP, "puckers.json")
    gpk.save_styles(pat, jp)
    n2 = two_fronts("pucker2")
    got = gpk.open_styles(n2["pat"], jp)
    check("Save / Open Puckering Style (JSON): the styles in another pattern (the default one there already: numbered)",
          len(got) == len(gpk.load_styles(pat)) and set(r["name"] for r in gpk.load_styles(n2["pat"])) >= {"Jeans hem", c}, str(got))
    n2["g"].destroy()
    check("the 2D drawing: lines and bands", len(st.guides["pucker2d"].geo.prims()) >= 3 if "pucker2d" in st.guides else False)
    menu(st, "puckerdel2d")
    check("Delete Puckering", gpk.find(panels_of(pat), k1)[1] is None)
    n["g"].destroy()


# ==== 3. Register Topstitch
if "stitch" in want:
    print("== stitch: Register Topstitch (OBJ, textures), .sst")
    n = two_fronts("stitch")
    pat, sim = n["pat"], n["sim"]
    st, ev, drag = pattern_state(pat)
    # a stitch: a 4 x 1.2 x 1 mm box lying along X, its bottom at Y 0, centred in X / Z
    B = np.array([[x, y, z] for x in (-2, 2) for y in (0, 1.2) for z in (-0.5, 0.5)], dtype=float)
    F = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    good = write_obj(os.path.join(TMP, "stitch_box.obj"), B, F)
    many = write_obj(os.path.join(TMP, "stitch_many.obj"), np.r_[B, np.random.RandomState(1).rand(1000, 3) * [4, 1, 1] - [2, 0, 0.5]], F)
    low = write_obj(os.path.join(TMP, "stitch_low.obj"), B - [0, 3, 0], F)
    tall = write_obj(os.path.join(TMP, "stitch_tall.obj"), np.array([[x, y, z] for x in (-0.5, 0.5) for y in (0, 8) for z in (-0.5, 0.5)], dtype=float), F)
    name = gt.add_style(pat, "stitch", "Box stitch")
    s = gt.register_stitch_obj(pat, name, good)
    check("Register Topstitch (3D OBJ): mm -> m, the mesh kept, render obj", s["render"] == "obj" and abs(s["mesh"]["length"] - 0.004) < 1e-9 and len(s["mesh"]["P"]) == 8)
    errs = []
    for p_ in (many, low, tall):
        try:
            gt.check_stitch_obj(p_)
            errs.append("")
        except ValueError as e:
            errs.append(str(e).split("|")[0])
    check("... refused: more than 1000 vertices, the origin not where it touches, a stitch standing up", errs == ["Too many vertices", "Origin", "Up axis"], str(errs))
    gt_edge = gp.edges(panel_of(pat, "front_l"))[0][1]
    P_, nid_ = gp.load(pat)
    cnt = [nid_]
    so = gt.add_stitch(P_, cnt, [gt_edge], (0.0, 1.0), style=name)
    gp.store(pat, P_, cnt[0])
    tp = trim_prims(sim.geometry(1))
    sp = tp.get("stitch", [])
    sty = gt.style_of(gt.load_styles(pat), "stitch", name)
    nt = len(sty["mesh"]["tris"])
    pieces = len(sp) / float(nt)
    expect = 0.3 / (sty["length"] + sty["space"])
    X = prim_points(sp)
    check("... on the TRIM output: one OBJ copy (its 12 triangles) per stitch along the 30 cm hem, standing 1.2 mm off the cloth",
          len(sp) > 0 and len(sp) % nt == 0 and abs(pieces - expect) <= 2 and abs(np.ptp(X[:, 2]) - 0.0012) < 2e-4,
          "%d prims, %.0f copies, expected %.0f, %.2f mm high" % (len(sp), pieces, expect, np.ptp(X[:, 2]) * 1000 if len(X) else 0))
    # textures
    base = np.ones((16, 32, 4), dtype=np.float32) * [0.2, 0.2, 0.8, 1.0]
    d = img("mystitch.png", base)
    img("mystitch_normal.png", np.ones((16, 32, 3)) * [0.5, 0.6, 0.9])
    img("mystitch_opacity.png", np.ones((16, 32, 3)) * 0.8)
    img("mystitch_roughness.png", np.ones((16, 32, 3)) * 0.4)
    img("mystitch_displacement.png", np.ones((16, 32, 3)) * 0.6)
    t2 = gt.add_style(pat, "stitch", "Tex stitch")
    s2 = gt.register_stitch_texture(pat, t2, d)
    check("Register Topstitch (Texture): by the naming rule the 5 maps", s2["render"] == "texture" and all(s2.get(k) for k in ("texture", "normalmap", "opacitymap", "roughnessmap", "displacementmap")))
    other = img("loose_diffuse.png", base)
    on = img("loose_n.png", np.ones((8, 8, 3)) * [0.5, 0.5, 1.0])
    t3 = gt.add_style(pat, "stitch", "Set stitch")
    s3 = gt.register_stitch_texture(pat, t3, maps={"texture": other, "normalmap": on})
    check("... or a set of PNGs", s3["texture"].endswith("loose_diffuse.png") and s3["normalmap"].endswith("loose_n.png") and not s3.get("opacitymap"))
    check("... refused: not an image, a missing file, a map that is not one", raises(gt.register_stitch_texture, pat, t3, good)
          and raises(gt.register_stitch_texture, pat, t3, maps={"texture": os.path.join(TMP, "none.png")}) and raises(gt.register_stitch_texture, pat, t3, maps={"bump": on}))
    sp_ = os.path.join(TMP, "tex.sst")
    gt.save_stitch_style(pat, t2, sp_)
    nm = gt.open_stitch_style(pat, sp_)
    s4 = gt.style_of(gt.load_styles(pat), "stitch", nm)
    check("Save / Open Topstitch Style (.sst)", nm != t2 and s4["render"] == "texture" and s4["normalmap"] == s2["normalmap"])
    st._load()
    st.trim_style = None
    ui.answers = [good]
    got = st.decor2d("stitchobj2d", ui)
    check("the pattern tool's Register Topstitch (3D OBJ)... (the default style: a new Custom Topstitch)", got is not None and got["render"] == "obj"
          and any(r["name"].startswith("Custom Topstitch") for r in gt.load_styles(pat)["stitch"]))
    n["g"].destroy()


# ==== 4. Graphic
def graphic_images():
    yy, xx = np.mgrid[0:64, 0:64]
    dot = np.hypot(xx - 31.5, yy - 31.5) < 26
    out = {"red": img("logo_red.png", np.stack([np.ones((64, 64)), np.zeros((64, 64)), np.zeros((64, 64)), dot.astype(np.float32)], -1)),
           "wide": img("label_wide.png", np.ones((32, 64, 4), dtype=np.float32) * [0.1, 0.9, 0.1, 1.0]),
           "blue": img("print_blue.png", np.ones((64, 64, 4), dtype=np.float32) * [0.1, 0.2, 0.9, 1.0]),
           "rough": img("g_rough.png", np.ones((8, 8, 3)) * 0.15),
           "nrm": img("g_normal.png", np.stack([0.5 + 0.4 * np.sin(xx / 64 * 2 * np.pi * 3), np.full((64, 64), 0.5), np.full((64, 64), 0.9)], -1))}
    return out


if "graphic" in want:
    print("== graphic: styles, Apply, Copy / Paste, Symmetric, Transform, Measurement, the decals")
    ims = graphic_images()
    n = two_fronts("graphic")
    pat, sim = n["pat"], n["sim"]
    st, ev, drag = pattern_state(pat)
    s = ggr.add_style(pat, ims["red"], category="logo", width=0.08)
    w = ggr.add_style(pat, ims["wide"], category="washing")
    check("Add Graphic: the style named by the file, its height by the image's aspect; Washing small", s["name"] == "logo_red" and abs(s["height"] - 0.08) < 1e-9
          and w["width"] == 0.03 and abs(w["height"] - 0.015) < 1e-9, "%s %s" % (s["height"], w["height"]))
    c = ggr.copy_style(pat, "logo_red")
    ggr.set_style(pat, c["name"], category="embroidery", face="both", tile="x", acrossseam=True, normalstrength=-12, normalmap=ims["nrm"], roughnessmap=ims["rough"])
    sc = ggr.style_of(ggr.load_styles(pat), c["name"])
    check("Graphic style: category, face, tile, Across Seam, PBR maps, Normal Strength clamped to -10", sc["face"] == "both" and sc["tile"] == "x" and sc["acrossseam"]
          and sc["normalstrength"] == -10.0 and sc["roughnessmap"] == ims["rough"])
    check("... wrong values refused", raises(ggr.set_style, pat, c["name"], face="side") and raises(ggr.set_style, pat, c["name"], tile="z")
          and raises(ggr.set_style, pat, c["name"], category="paint") and raises(ggr.add_style, pat, os.path.join(TMP, "none.png")))
    ggr.replace_image(pat, c["name"], ims["blue"])
    check("Replace Image", ggr.style_of(ggr.load_styles(pat), c["name"])["image"] == ims["blue"])
    # Apply Graphic by the tool
    st._load()
    st.graphic_style = "logo_red"
    tool(st, "graphic2d")
    ev(R.Picked, 0.15, 0.25)
    G = ggr.objects(panels_of(pat))
    check("Apply Graphic: a click on a panel: the style's size there", len(G) == 1 and G[0][0]["name"] == "front_l" and np.allclose(G[0][1]["pos"], (0.15, 0.25))
          and np.allclose(G[0][1]["size"], (0.08, 0.08)))
    g1 = G[0][1]["gid"]
    drag((0.4, 0.1), (0.5, 0.15))
    G = ggr.objects(panels_of(pat))
    g2 = G[-1][1]
    check("... press and drag: a box of that size", len(G) == 2 and np.allclose(g2["size"], (0.1, 0.05)) and np.allclose(g2["pos"], (0.45, 0.125)) and G[-1][0]["name"] == "front_r")
    g3 = ggr.node_apply(pat, "logo_red", "front_l", outline={"L": 0.02, "D": 0.03})
    d3 = ggr.distances(panels_of(pat), g3["gid"], "outline")
    check("... placed by its distances to the outline (left 20, down 30 mm)", abs(d3["L"][0] - 0.02) < 1e-6 and abs(d3["D"][0] - 0.03) < 1e-6, json.dumps({k: v[0] for k, v in d3.items()}))
    g4 = ggr.node_apply(pat, "logo_red", "front_l", center={"R": 0.1})
    d4 = ggr.distances(panels_of(pat), g4["gid"], "center")
    check("... or of its centre (right 100 mm)", abs(d4["R"][0] - 0.1) < 1e-6)
    ggr.node_delete(pat, [g3["gid"], g4["gid"]])
    # Transform Graphic
    st._load()
    tool(st, "graphicmove2d")
    ev(R.Picked, 0.15, 0.25)
    check("Transform Graphic: a click selects", st.dec_sel["graphic"] == {g1})
    ev(R.Picked, 0.45, 0.125, shift=True)
    check("... Shift+click adds", st.dec_sel["graphic"] == {g1, g2["gid"]})
    ev(R.Picked, 0.25, 0.45)
    drag((0.01, 0.01), (0.6, 0.3))
    check("... box select", st.dec_sel["graphic"] == {g1, g2["gid"]}, str(st.dec_sel["graphic"]))
    ev(R.Picked, 0.15, 0.25)
    drag((0.15, 0.25), (0.18, 0.27))
    pos = ggr.find(panels_of(pat), g1)[1]["pos"]
    check("... drag moves it", np.allclose(pos, (0.18, 0.27), atol=1e-9), str(pos))
    drag((0.18, 0.27), (0.21, 0.282), shift=True)
    pos2 = ggr.find(panels_of(pat), g1)[1]["pos"]
    check("... Shift: along 45 degree steps (the move horizontal)", abs(pos2[1] - 0.27) < 1e-6 and pos2[0] > 0.2, str(pos2))
    key(st, "rightarrow")
    pos3 = ggr.find(panels_of(pat), g1)[1]["pos"]
    check("... the arrow keys move it 1 mm", abs(pos3[0] - pos2[0] - 0.001) < 1e-9)
    ui.answers = [lambda init: (0, ("-10", "5"))]
    gds.hou.ui = ui
    key(st, "f1")
    pos4 = ggr.find(panels_of(pat), g1)[1]["pos"]
    check("... F1: Move by Distance", abs(pos4[0] - pos3[0] + 0.01) < 1e-9 and abs(pos4[1] - pos3[1] - 0.005) < 1e-9)
    box, rot = st._graphic_handles()
    g = ggr.find(panels_of(pat), g1)[1]
    drag(box[2], (box[2][0] + 0.04, box[2][1] + 0.04))
    gg = ggr.find(panels_of(pat), g1)[1]
    check("... a corner handle scales it (the ratio kept)", abs(gg["size"][0] / g["size"][0] - gg["size"][1] / g["size"][1]) < 1e-9 and gg["size"][0] > g["size"][0] * 1.4,
          "%s -> %s" % (g["size"], gg["size"]))
    box, rot = st._graphic_handles()
    cx, cy = np.mean(box, axis=0)
    drag(rot, (cx - (rot[1] - cy), cy))
    check("... the top handle turns it (90 degrees)", abs((ggr.find(panels_of(pat), g1)[1]["angle"] % 360) - 90.0) < 1.0, str(ggr.find(panels_of(pat), g1)[1]["angle"]))
    ui.answers = [lambda init: (0, ("60", "40", "0", "1.5", "1", "0"))]
    st.decor2d("graphicprops2d", ui)
    gg = ggr.find(panels_of(pat), g1)[1]
    check("Graphic Properties: width, height, angle, Z Offset, lock", np.allclose(gg["size"], (0.06, 0.04)) and gg["angle"] == 0.0 and abs(gg["zoff"] - 0.0015) < 1e-12 and gg["lock"])
    before = list(gg["pos"])
    key(st, "rightarrow")
    check("... a locked graphic stays", ggr.find(panels_of(pat), g1)[1]["pos"] == before)
    ggr.node_edit(pat, "unlock", lambda P, c_: ggr.set_props(P, [g1], lock=False))
    st._load()
    st.decor2d("graphicrevert2d")
    check("Revert to Original Size", np.allclose(ggr.find(panels_of(pat), g1)[1]["size"], (0.08, 0.08)))
    st.decor2d("graphicmeas2d")
    st._redraw()
    gm_ = ggr.find(panels_of(pat), g1)[1]
    d1 = ggr.distances(panels_of(pat), g1, "outline")
    c1 = ggr.corners(gm_)
    lo = np.min(c1, axis=0)
    check("2D Graphic Measurement: the distances to the outline drawn (left = the box's left x)", gm_["meas"] and abs(d1["L"][0] - lo[0]) < 1e-9
          and len(st.guides["graphicmeas"].geo.prims()) == 4 if "graphicmeas" in st.guides else False, json.dumps({k: round(v[0], 4) for k, v in d1.items()}))
    ui.answers = [lambda init: (0, ("50", "", "", "", "outline"))]
    st.decor2d("graphicplace2d", ui)
    check("Graphic Position...: left 50 mm", abs(ggr.distances(panels_of(pat), g1, "outline")["L"][0] - 0.05) < 1e-9)
    # copy / paste / mirror paste / symmetric
    st.dec_sel["graphic"] = {g1}
    key(st, "ctrl+c")
    st.pointer = (0.47, 0.35)
    key(st, "ctrl+v")
    pa = [g for p, g in ggr.objects(panels_of(pat)) if p["name"] == "front_r" and np.allclose(g["pos"], (0.47, 0.35))]
    st.pointer = (0.47, 0.42)
    key(st, "ctrl+r")
    pm = [g for p, g in ggr.objects(panels_of(pat)) if np.allclose(g["pos"], (0.47, 0.42))]
    check("Copy (Ctrl+C), Paste (Ctrl+V) at the pointer, Mirror Paste (Ctrl+R): flipped", len(pa) == 1 and len(pm) == 1 and pm[0]["flip"] and not pa[0].get("flip"))
    st.dec_sel["graphic"] = {g1}
    st._load()
    gpos = ggr.find(panels_of(pat), g1)[1]["pos"]
    out = st.decor2d("graphicsym2d")
    sym = out[0] if out else None
    check("Duplicate to Symmetric Pattern: on front_r, mirrored about the two panels' middle", sym is not None and abs(sym["pos"][0] - (0.62 - gpos[0])) < 1e-6
          and abs(sym["pos"][1] - gpos[1]) < 1e-6 and sym["flip"], str(sym and sym["pos"]))
    st.decor2d("graphicfront2d")
    allg = sorted(ggr.objects(panels_of(pat)), key=lambda x: x[1]["order"])
    check("Bring to Front", allg[-1][1]["gid"] == g1)
    ui.answers = [lambda choices: [list(choices).index(c["name"])]]
    st.dec_sel["graphic"] = {g2["gid"]}
    st.decor2d("graphicassign2d", ui)
    check("Assign Graphic Style", ggr.find(panels_of(pat), g2["gid"])[1]["style"] == c["name"])
    nn = st.decor2d("graphicassignnew2d")
    check("Assign to New Graphic Style", nn and ggr.find(panels_of(pat), g2["gid"])[1]["style"] == nn and nn != c["name"])
    # Across Seam: the big blue graphic over the centre front
    ggr.set_style(pat, nn, image=ims["blue"], face="both", tile="none", acrossseam=True)
    ggr.node_transform(pat, [g2["gid"]], move=(0.29 - 0.45, 0.25 - 0.125))
    ggr.node_edit(pat, "move", lambda P, c_: (ggr.find(P, g2["gid"])[0]["graphics"].remove(ggr.find(P, g2["gid"])[1]), P[0].setdefault("graphics", []).append(dict(ggr.find(panels_of(pat), g2["gid"])[1], pos=[0.29, 0.25]))))
    tg = sim.geometry(1)
    tp = trim_prims(tg)
    dec = [pr for pr in tp.get("graphic", []) if pr.attribValue("trimid") == g2["gid"]]
    X = prim_points(dec)
    check("TRIM: the Across Seam graphic's decal goes over onto front_r (x > 0.32), both faces (z = +/- Z Offset)", len(dec) > 0 and X[:, 0].max() > 0.325
          and X[:, 2].min() < -1e-4 and X[:, 2].max() > 1e-4, "%d tris, x %.3f - %.3f" % (len(dec), X[:, 0].min() if len(X) else 0, X[:, 0].max() if len(X) else 0))
    uvs = [v.attribValue("uv") for pr in dec for v in pr.vertices()]
    mats = json.loads(tg.attribValue("velvet_materials")) if tg.findGlobalAttrib("velvet_materials") else {}
    slot = dec[0].attribValue("material_slot") if dec else ""
    check("... with uv inside 0 - 1 and the image as its material's texture", uvs and min(min(u[0], u[1]) for u in uvs) >= -1e-6 and max(max(u[0], u[1]) for u in uvs) <= 1 + 1e-6
          and mats.get(slot, {}).get("texture") == ims["blue"], slot)
    ggr.set_style(pat, nn, acrossseam=False)
    X2 = prim_points([pr for pr in trim_prims(sim.geometry(1)).get("graphic", []) if pr.attribValue("trimid") == g2["gid"]])
    check("... Across Seam off: cut at its own panel's outline", len(X2) and X2[:, 0].max() <= 0.3 + 1e-4, "%.4f" % (X2[:, 0].max() if len(X2) else 0))
    ggr.set_style(pat, nn, tile="x")
    X3 = prim_points([pr for pr in trim_prims(sim.geometry(1)).get("graphic", []) if pr.attribValue("trimid") == g2["gid"]])
    check("... Tile X: the decal repeats across the whole panel's width, still 50 mm high", len(X3) and X3[:, 0].min() < 0.001 and X3[:, 0].max() > 0.299
          and abs(np.ptp(X3[:, 1]) - 0.05) < 1e-3, "x %.3f - %.3f, %.1f mm high" % (X3[:, 0].min(), X3[:, 0].max(), np.ptp(X3[:, 1]) * 1000) if len(X3) else "")
    ggr.set_style(pat, nn, tile="none")
    sim.parm("showgraphic").set(0)
    check("Show / Hide Graphic on Garment Sim", "graphic" not in trim_prims(sim.geometry(1)))
    sim.parm("showgraphic").set(1)
    st._load()
    st.dec_sel["graphic"] = {g1}
    key(st, "del")
    check("Delete (Del)", ggr.find(panels_of(pat), g1)[1] is None)
    n["g"].destroy()


# ==== 5. Bake
def bake_now(fn, tag):
    fin = gfin.compute(fn)
    return gb.bake(fin, os.path.join(TMP, "bake_" + tag), tag, 512, gb.MAPS, "01", (), 4)


def read_map(res, m):
    return gim.read(res["files"][m][1001])


if "bake" in want:
    print("== bake: puckering and graphics into the maps")
    ims = graphic_images()
    n = two_fronts("bake")
    pat, sim, fn = n["pat"], n["sim"], n["fin"]
    r0 = bake_now(fn, "plain")
    hem = gp.edges(panel_of(pat, "front_l"))[0][1]
    gpk.node_add(pat, [hem], (0.0, 1.0))
    r1 = bake_now(fn, "pucker")
    N0, N1 = read_map(r0, "Normal")[..., :3], read_map(r1, "Normal")[..., :3]
    D0, D1 = read_map(r0, "Diffuse")[..., :3], read_map(r1, "Diffuse")[..., :3]
    dn = np.abs(N1 - N0).max(axis=2) > 0.02
    dd = np.abs(D1 - D0).max(axis=2) > 0.01
    st1 = r1["stats"]["tiles"][1001]
    check("Puckering in the bake: the Normal map's wrinkles and the Diffuse shade change along the hem only",
          st1.get("pucker_texels", 0) > 100 and dn.sum() > 100 and dd.sum() > 50 and dn.mean() < 0.2,
          "texels %s, normal %d px, diffuse %d px" % (st1.get("pucker_texels"), dn.sum(), dd.sum()))
    darker = (D1.sum(axis=2) < D0.sum(axis=2) - 0.01).sum()
    check("... the shade darkens (Shadow Intensity)", darker > 50, "%d px" % darker)
    gpk.set_style(pat, gpk.DEFAULT_NAME, strength=0.0)
    r2 = bake_now(fn, "pucker0")
    check("... Strength 0: no wrinkle", np.abs(read_map(r2, "Normal")[..., :3] - N0).max() < 0.02)
    gpk.set_style(pat, gpk.DEFAULT_NAME, strength=1.0)
    gpk.node_edit(pat, "del", lambda P, c: gpk.delete(P, [o["kid"] for _, o in gpk.objects(P)]))
    # graphics
    s = ggr.add_style(pat, ims["red"], category="print", width=0.1, roughness=0.1, normalstrength=4.0)
    g = ggr.node_apply(pat, s["name"], "front_l", (0.15, 0.25))
    r3 = bake_now(fn, "graphic")
    D3 = read_map(r3, "Diffuse")[..., :3]
    red = (D3[..., 0] > 0.8) & (D3[..., 1] < 0.2) & (D3[..., 2] < 0.2)
    Rg3 = read_map(r3, "Roughness")[..., 0]
    R0 = read_map(r0, "Roughness")[..., 0]
    st3 = r3["stats"]["tiles"][1001]
    area_px = st3["covered"] * (math.pi * 0.0416 ** 2) / (0.3 * 0.5 + 0.3 * 0.5)
    check("Graphic in the bake: the red dot in Diffuse (its pixels about the dot's share of the cloth)", red.sum() > 0.5 * area_px and red.sum() < 1.5 * area_px,
          "%d red px, expected about %.0f" % (red.sum(), area_px))
    check("... its roughness 0.1 there", abs(np.median(Rg3[red]) - 0.1) < 0.03 and np.median(R0[red]) > 0.3, "%.3f (was %.3f)" % (np.median(Rg3[red]), np.median(R0[red])))
    N3 = read_map(r3, "Normal")[..., :3]
    edge = red & ~np.roll(red, 3, axis=1)
    check("... the dot's edge in the Normal map (the image's luminance, Normal Strength 4)", np.abs(N3 - N0).max(axis=2)[red | np.roll(red, 3, axis=1)].max() > 0.02)
    ggr.set_style(pat, s["name"], normalstrength=-4.0)
    r4 = bake_now(fn, "graphicneg")
    N4 = read_map(r4, "Normal")[..., :3]
    m = np.abs(N3 - N0).max(axis=2) > 0.02
    flip = (np.sign(N4[m] - 0.5) == -np.sign(N3[m] - 0.5))[:, :2].mean() if m.any() else 0
    check("... Normal Strength -4: the slopes reversed", flip > 0.7, "%.2f" % flip)
    ggr.set_style(pat, s["name"], face="back")
    r5 = bake_now(fn, "graphicback")
    red5 = (read_map(r5, "Diffuse")[..., 0] > 0.8) & (read_map(r5, "Diffuse")[..., 1] < 0.2)
    check("... Face Back: not on the front's texels", red5.sum() < 0.2 * red.sum(), "%d px" % red5.sum())
    ggr.set_style(pat, s["name"], face="front", opacity=0.5)
    r6 = bake_now(fn, "graphicop")
    D6 = read_map(r6, "Diffuse")[..., :3]
    mix = D6[red]
    check("... Opacity 0.5: half the red, half the fabric's colour", abs(np.median(mix[:, 1]) - 0.5 * np.median(D0[red][:, 1])) < 0.05 and np.median(mix[:, 0]) > 0.9, str(np.round(np.median(mix, axis=0), 3)))
    b = ggr.add_style(pat, ims["blue"], category="print", width=0.06, acrossseam=True)
    ggr.node_apply(pat, b["name"], "front_l", (0.29, 0.4))
    r7 = bake_now(fn, "across")
    st7 = r7["stats"]["tiles"][1001]
    check("Across Seam: part of the graphic baked onto front_r across the centre front seam", st7.get("graphic_across_texels", 0) > 20,
          str({k: v for k, v in st7.items() if k.startswith("graphic")}))
    n["g"].destroy()


# ==== 6. 3D Pen on the garment, Styleline Editing
if "pen3d" in want:
    print("== pen3d: 3D Pen (Garment), Edit 3D Pen, Cut & Sew, Symmetric Cut, Styleline Editing")
    n = two_fronts("pen3d")
    pat, sim, sew = n["pat"], n["sim"], n["sew"]
    st3, ev3 = state3d(sim)
    mode3d(st3, "pen3d")
    for q in ((0.005, 0.3), (0.15, 0.32), (0.295, 0.3)):
        ev3(R.Picked, q)
    key(st3, "enter")
    sh = [s for p in panels_of(pat) for s in p.get("internals") or () if s.get("kind") == "pen3d"]
    check("3D Pen (Garment): three clicks on the cloth and Enter: a baseline on front_l's 2D pattern (the end clicks 5 mm in: on the outline)",
          len(sh) == 1 and sh[0]["baseline"] and len(sh[0]["pts"]) == 3 and np.allclose([q[:2] for q in sh[0]["pts"]], [(0.0, 0.3), (0.15, 0.32), (0.3, 0.3)], atol=0.003), str(sh and [q[:2] for q in sh[0]["pts"]]))
    sid = sh[0]["sid"]
    mode3d(st3, "editpen3d")
    ev3(R.Start, (0.15, 0.32))
    ev3(R.Active, (0.15, 0.34))
    ev3(R.Changed, (0.15, 0.35))
    s = next(s for p in panels_of(pat) for s in p.get("internals") or () if s["sid"] == sid)
    check("Edit 3D Pen: a point dragged on the garment moves in 2D", abs(s["pts"][1][1] - 0.35) < 0.003, str(s["pts"][1][:2]))
    ev3(R.Picked, (0.08, 0.325), ctrl=True)
    s = next(s for p in panels_of(pat) for s in p.get("internals") or () if s["sid"] == sid)
    check("... Ctrl+click on the line: a point there", len(s["pts"]) == 4)
    ev3(R.Picked, (0.22, 0.325))
    check("... a click picks the line", st3.pen_sel == sid)
    seams0 = len(gp.seam_rows(sew))
    st3.edit3d("pen3dcutsew")
    names = sorted(p["name"] for p in panels_of(pat))
    check("Cut & Sew along it: front_l in two, the cut sewn", len(names) == 3 and len(gp.seam_rows(sew)) > seams0, "%s, %d seams" % (names, len(gp.seam_rows(sew))))
    # symmetric cut and the converts
    mode3d(st3, "pen3d")
    for q in ((0.5, 0.005), (0.52, 0.2), (0.5, 0.495)):
        ev3(R.Picked, q)
    key(st3, "enter")
    sid2 = st3.pen_sel
    mode3d(st3, "editpen3d")
    ev3(R.Picked, (0.51, 0.1))
    st3.edit3d("pen3dtrace")
    s2 = next((s for p in panels_of(pat) for s in p.get("internals") or () if s["sid"] == sid2), None)
    check("Trace as Internal Line: the 3D Pen line an internal line", s2 is not None and s2["kind"] == "line" and not s2.get("baseline"))
    mode3d(st3, "pen3d")
    for q in ((0.4, 0.1), (0.45, 0.1), (0.45, 0.15), (0.4, 0.15), (0.4, 0.1)):
        ev3(R.Picked, q)
    sid3 = st3.pen_sel
    s3 = next((s for p in panels_of(pat) for s in p.get("internals") or () if s["sid"] == sid3), None)
    check("... the first point again closes it", s3 is not None and s3["closed"])
    st3.pen_sel = sid3
    st3.edit3d("pen3dhole")
    s3 = next((s for p in panels_of(pat) for s in p.get("internals") or () if s["sid"] == sid3), None)
    check("Convert to Hole", s3 is not None and s3.get("hole"))
    mode3d(st3, "pen3d")
    for q in ((0.33, 0.45), (0.45, 0.46), (0.45, 0.46)):
        ev3(R.Picked, q)
    s5 = [s for p in panels_of(pat) for s in p.get("internals") or () if s.get("kind") == "pen3d"]
    check("3D Pen: a double click on the last point ends the line (open, two points)", len(s5) == 1 and len(s5[0]["pts"]) == 2 and not s5[0]["closed"]
          and st3.pen_hits == [], str([len(x["pts"]) for x in s5]))
    mode3d(st3, "editpen3d")
    key(st3, "del")
    check("Delete (Del) of the picked 3D Pen line", not [s for p in panels_of(pat) for s in p.get("internals") or () if s.get("kind") == "pen3d"])
    # Symmetric Cut on two fresh fronts
    n2 = two_fronts("pen3dsym")
    st4, ev4 = state3d(n2["sim"])
    mode3d(st4, "pen3d")
    for q in ((0.1, 0.005), (0.12, 0.25), (0.1, 0.495)):
        ev4(R.Picked, q)
    key(st4, "enter")
    st4.edit3d("pen3dsymcut")
    nm = sorted(p["name"] for p in panels_of(n2["pat"]))
    check("Symmetric Cut: front_l and front_r both cut along mirror lines", len(nm) == 4, str(nm))
    n2["g"].destroy()
    # Styleline Editing
    mode3d(st3, "styleline3d")
    top_r = gp.edges(panel_of(pat, "front_r"))[2][1]
    y0 = panel_of(pat, "front_r")["pts"][2][1]
    ev3(R.Start, (0.47, 0.5))
    ev3(R.Active, (0.47, 0.51))
    ev3(R.Changed, (0.47, 0.52))
    pr = panel_of(pat, "front_r")
    check("Styleline Editing: front_r's top segment dragged up 20 mm on the garment: the 2D pattern's segment up 20 mm",
          abs(pr["pts"][2][1] - (y0 + 0.02)) < 0.002 and abs(pr["pts"][3][1] - (y0 + 0.02)) < 0.002, str([q[:2] for q in pr["pts"]]))
    ui.answers = [lambda init: (0, ("50",))]
    st3.edit3d("stylescale3d", ui)
    pr = panel_of(pat, "front_r")
    w = abs(pr["pts"][2][0] - pr["pts"][3][0])
    check("... Styleline Scale 50 %: the segment half as long about its middle", abs(w - 0.15) < 0.002, "%.1f mm" % (w * 1000))
    n["g"].destroy()


# ==== 7. 3D lines on the avatar, Flatten
def avatar_rig():
    r = gtools.make_chain(workspace=False, fbx=du.AVATAR, skin=du.SKIN)
    body = hou.node(r["body"])
    pat = hou.node(r["pattern"]).node("garment_pattern")
    gp.store(pat, [], 1)
    sew = hou.node(r["sew"])
    sew.parm("seams").set(0)
    placed = hou.node(r["placed"])
    if placed.parm("arrangements") is not None:
        placed.parm("arrangements").set(0)
    body.parm("flattento").set(pat.path())
    return r, body, pat, sew


def radial(av, y, a, off):
    """The skin point seen from outside at height y (avatar space), angle a about the vertical (0: the front)."""
    dv = np.array([math.sin(a), 0.0, math.cos(a)])
    o = np.array([off[0], y + off[1], off[2]]) + dv * 0.6
    return o, -dv


def aclick(av, ray, reason=R.Picked, shift=False, ctrl=False, alt=False):
    return av.onMouseEvent({"ui_event": Event(reason, shift=shift, ctrl=ctrl, alt=alt, ray=(tuple(ray[0]), tuple(ray[1])))})


def draw_band(av, off, y0=0.95, y1=0.80):
    """Two rings round the torso (pen: closed by the first point again) and the two side lines (pencil strokes)."""
    av.set_pen_mode("pen")
    for y in (y0, y1):
        for a in np.linspace(0, 2 * math.pi, 10, endpoint=False):
            aclick(av, radial(av, y, a, off))
        aclick(av, radial(av, y, 0.0, off))
    av.set_pen_mode("pen")
    av.set_pen_mode("pencil")
    for side in (math.pi / 2, -math.pi / 2):
        ys = np.linspace(y0 + 0.02, y1 - 0.02, 12)
        aclick(av, radial(av, ys[0], side, off), R.Start)
        for y in ys[1:]:
            aclick(av, radial(av, y, side, off), R.Active)
        aclick(av, radial(av, ys[-1], side, off), R.Changed)
    av.set_pen_mode("pencil")


if "avatar" in want and os.path.exists(du.AVATAR):
    print("== avatar: 3D Pen / Pencil / Eraser / Edit on Shinano's bare skin, Flatten")
    t0 = time.time()
    r, body, pat, sew = avatar_rig()
    av = garment_avatar_edit.State(garment_avatar_edit.NAME, Viewer())
    av.onEnter({"node": body})
    off = gpen._offset(body)
    draw_band(av, off)
    L = gpen.load_lines(body)["lines"]
    check("3D Pen (Avatar): two rings of 10 clicks, closed by the first point again; 3D Pencil: two side strokes",
          len(L) == 4 and sum(l["closed"] for l in L) == 2 and {l["tool"] for l in L} == {"pen", "pencil"}, str([(l["tool"], len(l["pts"]), l["closed"]) for l in L]))
    out6 = body.geometry(6)
    check("Garment Avatar's seventh output: the lines (on the skin) and their control points", out6 is not None and len([p for p in out6.prims()]) == 4
          and out6.findPointAttrib("ctrl") is not None)
    R_ = gpen.regions(body)
    check("the lines close regions on the skin (the band's front and back, above and below)", len(R_["regions"]) >= 2, str([round(x["area"], 4) for x in R_["regions"]]))
    # symmetric drawing, space mode, edit
    av.pen_sym = True
    av.set_pen_mode("pen")
    aclick(av, radial(av, 0.76, 0.3, off))
    aclick(av, radial(av, 0.70, 0.3, off))
    key(av, "enter")
    av.pen_sym = False
    L = gpen.load_lines(body)["lines"]
    a, b = L[-2], L[-1]
    pa, pb = np.array(a["pts"]), np.array(b["pts"])
    check("Symmetric Drawing: the line and its mirror (x -> -x)", len(L) == 6 and np.allclose(pa[:, 0], -pb[:, 0], atol=0.004) and np.allclose(pa[:, 1], pb[:, 1], atol=0.004),
          str(np.round(pa, 3).tolist()))
    key(av, "p")
    aclick(av, radial(av, 0.76, -0.6, off))
    aclick(av, radial(av, 0.70, -0.9, off))
    key(av, "enter")
    key(av, "p")
    sp = gpen.load_lines(body)["lines"][-1]
    check("Draw in Space (P): a line of mode space; P again: on the surface", sp["mode"] == "space" and not av.pen_space)
    av.set_pen_mode("edit")
    lid = sp["id"]
    av.edit_click(lid, None)
    check("Edit 3D Line: a click selects", av.psel == {lid})
    av.edit_click(a["id"], None, shift=True)
    check("... Shift+click: more", av.psel == {lid, a["id"]})
    key(av, "ctrl+a")
    check("... Ctrl+A: all", av.psel == {l["id"] for l in gpen.load_lines(body)["lines"]})
    gpen.move_point(body, lid, 1, np.array(gpen.load_lines(body)["lines"][-1]["pts"][1]) + off + (0, 0.02, 0))
    m1 = np.array(gpen.load_lines(body)["lines"][-1]["pts"][1])
    check("... a point moved (pressed back onto the skin)", m1[1] > np.array(sp["pts"][1])[1] + 0.01)
    k = gpen.insert_point(body, lid, (np.array(sp["pts"][0]) + np.array(sp["pts"][1])) / 2 + off, True)
    l2 = next(l for l in gpen.load_lines(body)["lines"] if l["id"] == lid)
    check("... Ctrl+Alt+click: a curve point added", len(l2["pts"]) == 3 and l2["kinds"][k] == 1)
    av.psel = {lid}
    ui.answers = [lambda init: (0, ("0", "-10", "0"))]
    av.pen_action("linemove", ui)
    l3 = next(l for l in gpen.load_lines(body)["lines"] if l["id"] == lid)
    check("... the gizmo / Move: the picked lines moved 10 mm down", np.mean(np.array(l3["pts"])[:, 1]) < np.mean(np.array(l2["pts"])[:, 1]) - 0.005)
    av.pen_action("lineshow")
    check("... Show / Hide Line: hidden, not on the output", not next(l for l in gpen.load_lines(body)["lines"] if l["id"] == lid)["show"]
          and lid not in body.geometry(6).primIntAttribValues("lineid"))
    av.pen_action("lineshowall")
    check("... Show All", all(l["show"] for l in gpen.load_lines(body)["lines"]))
    av.last_point = (lid, 0)
    key(av, "del")
    l4 = next((l for l in gpen.load_lines(body)["lines"] if l["id"] == lid), None)
    check("... Del: the pressed point", l4 is not None and len(l4["pts"]) == 2)
    av.last_point = None
    av.psel = {lid, a["id"], b["id"]}
    key(av, "del")
    check("... Del: the selected lines", len(gpen.load_lines(body)["lines"]) == 4)
    # eraser
    av.set_pen_mode("pencil")
    aclick(av, radial(av, 0.77, -0.3, off), R.Start)
    for y in np.linspace(0.77, 0.67, 8)[1:]:
        aclick(av, radial(av, y, -0.3, off), R.Active)
    aclick(av, radial(av, 0.67, -0.3, off), R.Changed)
    nl = len(gpen.load_lines(body)["lines"])
    av.set_pen_mode("eraser")
    aclick(av, radial(av, 0.72, -0.6, off), R.Start)
    for a_ in np.linspace(-0.6, 0.0, 8)[1:]:
        aclick(av, radial(av, 0.72, a_, off), R.Active)
    aclick(av, radial(av, 0.72, 0.0, off), R.Changed)
    after = gpen.load_lines(body)["lines"]
    check("Eraser: the stroke across the pencil line rubs its middle out (two pieces left)", len(after) == nl + 1, "%d -> %d" % (nl, len(after)))
    gpen.delete_lines(body, [l["id"] for l in after[4:]])
    # flatten: pick the front and back of the band
    av.set_pen_mode("flatten")
    yb = 0.875
    aclick(av, radial(av, yb, 0.0, off))
    aclick(av, radial(av, yb, math.pi, off))
    check("Flatten: the clicks pick two regions (lit)", len(av.regions_on) == 2 and len(av.draw["regions"].geo.prims()) > 10, str(av.regions_on))
    rids = list(av.regions_on)
    key(av, "enter")
    P_ = panels_of(pat)
    rows = gp.seam_rows(sew)
    check("Flatten (Enter): each region a panel, their shared side lines sewn", len(P_) == 2 and len(rows) >= 2, "%s, %d seams" % ([p["name"] for p in P_], len(rows)))
    Rg = {x["rid"]: x for x in gpen.regions(body)["regions"]}
    ar2d = sorted(poly_area(gi.ring(p)) for p in P_)
    ar3d = sorted(Rg[x]["area"] for x in rids)
    check("... the panels' areas within 3 % of the regions' on the skin", all(abs(a2 / a3 - 1) < 0.03 for a2, a3 in zip(ar2d, ar3d)),
          "2D %s, skin %s" % (np.round(ar2d, 4).tolist(), np.round(ar3d, 4).tolist()))
    check("... each with its flat map (Garment Arrange lays it back on the skin)", all(p.get("flatmap") for p in P_))
    gp.store(pat, [], 1)
    sew.parm("seams").set(0)
    out = gpen.flatten(body, rids, pat, merge=True)
    check("Flatten merged (Shift+Enter): one panel of both", len(out["panels"]) == 1 and len(panels_of(pat)) == 1)
    gp.store(pat, [], 1)
    # Flattening as Straight Line: one side line straight; the flat outline's side that comes of it straight
    def straightest(panel):
        """(deviation from its chord, length) of the straightest outline edge longer than 5 cm."""
        best = None
        for k, run, eid, line in gp.outline(panel):
            Q = np.array([q[:2] for q in line], dtype=float)
            L = float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum())
            d = (Q[-1] - Q[0]) / max(np.linalg.norm(Q[-1] - Q[0]), 1e-12)
            dev = float(np.abs((Q - Q[0]) @ np.array([-d[1], d[0]])).max())
            if L > 0.05 and (best is None or dev < best[0]):
                best = (dev, L)
        return best
    gpen.flatten(body, rids[:1], pat)
    plain = straightest(panels_of(pat)[0])
    gp.store(pat, [], 1)
    side = next(l for l in gpen.load_lines(body)["lines"] if l["tool"] == "pencil")
    av.set_pen_mode("edit")
    av.psel = {side["id"]}
    av.pen_action("linestraight")
    check("Flattening as Straight Line: set on the picked line", next(l for l in gpen.load_lines(body)["lines"] if l["id"] == side["id"])["straight"])
    out = gpen.flatten(body, rids[:1], pat)
    flat = straightest(panels_of(pat)[0])
    st_ = out["stats"][out["panels"][0]]
    check("... the region flattened with that side a straight edge (its points within 0.3 mm of the chord; the plain flatten's straightest side "
          "bowed more), area within 5 %", flat[0] < 0.0003 and flat[0] < plain[0] and st_["area_err"] < 0.05,
          "straight %.3f mm over %.1f mm, plain %.3f mm over %.1f mm, area err %.1f %%" % (flat[0] * 1000, flat[1] * 1000, plain[0] * 1000, plain[1] * 1000, st_["area_err"] * 100))
    gp.store(pat, [], 1)
    print("avatar %.1f s" % (time.time() - t0))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()


# ==== 8. GPU: drape the flattened band
if "drape" in want and os.path.exists(du.AVATAR):
    print("== drape: Flatten -> sew -> Garment Arrange -> GPU drape on bare Shinano")
    t0 = time.time()
    r, body, pat, sew = avatar_rig()
    av = garment_avatar_edit.State(garment_avatar_edit.NAME, Viewer())
    av.onEnter({"node": body})
    off = gpen._offset(body)
    draw_band(av, off)
    av.set_pen_mode("flatten")
    aclick(av, radial(av, 0.875, 0.0, off))
    aclick(av, radial(av, 0.875, math.pi, off))
    rids = list(av.regions_on)
    key(av, "enter")
    P_ = panels_of(pat)
    rows = gp.seam_rows(sew)
    check("drawn and flattened: two panels, sewn", len(P_) == 2 and len(rows) >= 2, "%s %d" % ([p["name"] for p in P_], len(rows)))
    sim = hou.node(r["shape"])
    info, P, hdr, ended = du.solve_until_rest(sim, idle=90, frames=1500)
    bodyg = sim.node("body_triangles").geometry()
    m = du.measure(info, P, bodyg)
    tris, uv = info["tris"], np.asarray(info["uv"])[:, :2]
    a3 = 0.5 * np.linalg.norm(np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]]), axis=1).sum()
    e1, e2 = uv[tris[:, 1]] - uv[tris[:, 0]], uv[tris[:, 2]] - uv[tris[:, 0]]
    a2 = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum()
    skin_area = sum(x["area"] for x in gpen.regions(body)["regions"] if x["rid"] in rids)
    check("GPU drape: the seams closed (gap < 3 mm)", m["gap"] < 0.003, "%.2f mm, %s" % (m["gap"] * 1000, ended.strip()[:80]))
    check("... nothing inside the body (penetration 0)", m["inside"] == 0, "%d inside, deepest %.2f mm" % (m["inside"], m["deepest"] * 1000))
    check("... the draped cloth's area within 3 % of its pattern's, and of the skin regions it was cut from (5 %)",
          abs(a3 / a2 - 1) < 0.03 and abs(a2 / skin_area - 1) < 0.05, "draped %.4f, pattern %.4f, skin %.4f m2" % (a3, a2, skin_area))
    print("drape %.1f s" % (time.time() - t0))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()

shutil.rmtree(TMP, ignore_errors=True)
if failed:
    print("%d checks failed: %s" % (len(failed), failed))
    sys.exit(1)
print("all checks passed")
