"""Headless checks of ladder stage 2 wave 2D-2: 3D OBJ trims (garment_objtrim.py, the 3D tool's modes
garment_objtrim_state.py, the cloth solver's trims in garment_link.py) and measurement (garment_measure.py: the
avatar's tape measures on Garment Avatar and the garment measures on Garment Sim).  docs/md_comparison.md 10. Measure
and 11. Trim, stage-2 rows.

  geometry  the measuring on shapes with known answers: a sphere's equator (2 pi r, basic = surface), a quarter great
            circle (geodesic), a plus-shaped prism (surface = its outline, basic = its convex hull; a line tape round a
            hollow corner: surface along it, basic bridging it, straight the chord), snapping (Shift).
  styles    OBJ trim styles: Default Trim undeletable, presets and their sizes, Create / Copy / Rename / Reset / Delete
            (users back to the default) / Delete Unused / Apply, an OBJ file registered (units, size from the mesh,
            Polygon Reduction), the properties' ranges, bad values refused.
  attach    Glue on a garment (the trim on the cloth's front at the glue point, its mesh in Garment Sim's second
            output, trimkind objtrim), a rigid move of the cloth moves the trim with it, Tack (the tacked point on its
            cloth point), Remove Tacks, status colours.
  transform the gizmo's moves on a trim: move (world), turn about a pivot, scale along its own axes (MD's scale gizmo)
            and size by numbers (keep ratio), Reset; Copy / Paste (offsets kept) / Paste Symmetrically (the mirrored
            place on the partner panel, mirrored); Delete; Show / Hide.
  state3d   the 3D tool on the starter on the avatar's skin (drape_util.SKIN), never simulated, with made-up events:
            Glue click, Select click, the gizmo's arrow and scale square dragged, the menu (Copy / Paste / Paste
            Symmetrically / Freeze / Inactive / Hide / Reset / Properties... / Styles... / Delete), Tack (two clicks),
            garment measures (Straight, Shift vertical, Surface Length ended by Enter, Circumference), Edit Garment
            Measure... (name, length, square, circle), Delete key, Garment Sim's third output.
  tapes     Avatar Measure on Shinano's naked skin (Garment Avatar, made-up events): Basic and Surface Circumference by
            three clicks (surface longer than basic), Shift+click a level one, Basic / Surface / Straight Tape ended by
            a double click (straight <= basic <= surface), Height (to the floor, with its floor square), a click
            selects a tape, Change Type, Edit Measurement..., Show / Hide one and all, Duplicate Symmetrically,
            Delete key, the node's third output, Match Length to Avatar Tape on a pattern edge.
  weight    (GPU) a square hung from two edges with an OBJ trim in its middle: Active 100 g sags it 1 cm or more
            deeper than Active 1 g, Inactive 100 g like 1 g (no weight), Freeze keeps its footprint fixed; the footprint
            keeps its shape (Stiffness); Garment Sim's second output draws the trim on the hung cloth.
  collide   (GPU) a cloth dropped on a square with a 2 cm high trim on it: Active (Collision on) holds the cloth on the
            trim's top, Inactive lets it through to the square.
  measure3d (GPU) the starter draped on the skin: a straight, a surface and a circumference garment measure made
            before the drape follow it (the third output recomputed: the lengths of the draped garment).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_obj_trim_measure.py [section ...]   (exit code 1 when a check fails)"""
import copy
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
import garment_tools as gtools
import garment_shape as gs
import garment_link as gl
import garment_trim as gt
import garment_objtrim as got
import garment_objtrim_state as gos
import garment_measure as gm
import garment_gizmo as gz
import garment_shape_drag
import garment_avatar_edit
import garment_pattern_edit
import drape_util as du

SECTIONS = ("geometry", "styles", "attach", "transform", "state3d", "tapes", "weight", "collide", "measure3d")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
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


# ---- made-up viewer, dialogs and events (as tests/test_button_topstitch_shirt.py)
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown = hou.Geometry(), False

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, *args):
        pass

    def show(self, on):
        self.shown = on

    def draw(self, *args, **kw):
        pass


class Settings(object):
    def displayOrthoGrid(self):
        return True

    def setDisplayOrthoGrid(self, on):
        pass


class Viewport(object):
    def type(self):
        return hou.geometryViewportType.Front

    def settings(self):
        return Settings()

    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / 1000.0, y / 1000.0, 3)

    def mapToScreen(self, p):
        return hou.Vector2(p[0] * 1000.0, p[1] * 1000.0)

    def size(self):
        return (0, 0, 800, 600)

    def draw(self):
        pass


class Viewer(object):
    def __init__(self):
        self.vp, self.said = Viewport(), []

    def curViewport(self):
        return self.vp

    def flashMessage(self, icon, text, seconds):
        self.said.append(text)

    def setPromptMessage(self, text):
        self.said.append(text)

    def hudInfo(self, **kw):
        pass

    def currentNode(self):
        return None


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
        return self._answer(None)

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable
    ui = UI()

    def __getattr__(self, name):
        return getattr(hou, name)


class Device(object):
    def __init__(self, shift=False, key=""):
        self.shift, self.key = shift, key

    def keyString(self):
        return self.key


class RayEvent(object):
    def __init__(self, ray, reason=None, shift=False, key=""):
        self._ray, self.r, self.dev = ray, reason, Device(shift, key)

    def ray(self):
        return self._ray

    def reason(self):
        return self.r

    def device(self):
        return self.dev


R = hou.uiEventReason
ui = Hou.ui
garment_shape_drag.hou = Hou()
garment_avatar_edit.hou = Hou()
gs._say = lambda node, short, detail=None, warn=False: detail or short


def ray_at(p, side=1.0):
    return hou.Vector3(*(np.asarray(p, dtype=float) + (0, 0, side))), hou.Vector3(0, 0, -side)


def squares(*names, size=0.4, gap=0.2):
    P, n = [], 1
    for k, name in enumerate(names):
        x = k * (size + gap)
        n = gp.add_panel(P, n, [(x, 0), (x + size, 0), (x + size, size), (x, size)], name)
    return P, n


def chain(name):
    """A Garment Pattern, Sew, Mesh and Sim with a far sphere as the body (no avatar) in a new object."""
    g = hou.node("/obj").createNode("geo", name)
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, body)
    return g, pat, sew, mesh, sim


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def shown(sim):
    g = sim.geometry()
    return (np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float),
            np.array(g.pointStringAttribValues("patch")),
            np.frombuffer(g.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float))


def at_pattern(sim, panel, q):
    P, patch, uv = shown(sim)
    keep = np.flatnonzero(patch == panel)
    return P[keep[np.linalg.norm(uv[keep] - q, axis=1).argmin()]]


def objtrim_points(sim):
    """{trimid: points (K,3)} of Garment Sim's second output's OBJ trims."""
    out = {}
    g = sim.geometry(1)
    for pr in g.prims():
        if pr.attribValue("trimkind") == "objtrim":
            out.setdefault(pr.attribValue("trimid"), []).extend(tuple(v.point().position()) for v in pr.vertices())
    return {k: np.array(v) for k, v in out.items()}


def keep_shape(sim, P):
    gs._put(sim, "kept", np.arange(len(P), dtype=np.int32), np.asarray(P, dtype=np.float32), "test: shape")


def run_pinned(info, pins, targets, watch, frames=900):
    """du.run with the points `pins` held at `targets` (kinematic from the solver's first frame) and the height of
    point `watch` every 30 frames.  -> (du.run's result, heights)."""
    seen = []

    def on_line(line, prefix, ctl):
        ctl[1] += 1
        if line.startswith("solver ready"):
            _, tgt, _ = gl.control(prefix)
            gl.send(ctl, tgt, pins, targets, np.ones(len(pins)))
        elif line.startswith("generation"):
            seen.append(float(np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3)[watch, 1]))
    return du.run(info, idle=60, on_line=on_line, frames=frames, every=30), seen


def sphere_mesh(r=0.1, rows=48, cols=96):
    th = np.linspace(0, math.pi, rows + 1)
    ph = np.linspace(0, 2 * math.pi, cols, endpoint=False)
    P = [(0.0, r, 0.0)] + [(r * math.sin(t) * math.cos(p), r * math.cos(t), r * math.sin(t) * math.sin(p)) for t in th[1:-1] for p in ph] + [(0.0, -r, 0.0)]
    T = []
    for j in range(cols):
        T.append((0, 1 + (j + 1) % cols, 1 + j))
    for i in range(rows - 2):
        for j in range(cols):
            a, b = 1 + i * cols + j, 1 + i * cols + (j + 1) % cols
            c, d = a + cols, b + cols
            T += [(a, b, d), (a, d, c)]
    last = len(P) - 1
    base = 1 + (rows - 2) * cols
    for j in range(cols):
        T.append((last, base + j, base + (j + 1) % cols))
    return np.array(P), np.array(T)


def plus_prism(w=0.02, arm=0.06, h=0.1, rows=10, per=4):
    """A prism of a plus-shaped outline (arms 2w wide reaching `arm` from the middle), height h: its side walls only
    (closed loops for every level cut), counter-clockwise from above."""
    O = [(arm, -w), (arm, w), (w, w), (w, arm), (-w, arm), (-w, w), (-arm, w), (-arm, -w), (-w, -w), (-w, -arm), (w, -arm), (w, -w)]
    ring = []
    for a, b in zip(O, O[1:] + O[:1]):
        for k in range(per):
            t = k / per
            ring.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    n = len(ring)
    P = np.array([(x, h * j / rows, z) for j in range(rows + 1) for x, z in ring])
    T = []
    for j in range(rows):
        for i in range(n):
            a, b = j * n + i, j * n + (i + 1) % n
            T += [(a, b + n, b), (a, a + n, b + n)]
    return P, np.array(T)


# ==== 1. measuring on known shapes
if "geometry" in want:
    print("== geometry: a sphere and a plus-shaped prism")
    P, T = sphere_mesh()
    ms = gm.mesh_of(P, T)
    got_ = gm.circumference(ms, np.zeros(3), np.array([0.0, 1.0, 0.0]))
    L = 2 * math.pi * 0.1
    check("a sphere's equator: surface and basic circumference 2 pi r within 0.2%, basic = surface (it is convex)",
          abs(got_["surface"] / L - 1) < 0.002 and abs(got_["basic"] / L - 1) < 0.002 and got_["closed"],
          "%.5f %.5f (%.5f)" % (got_["surface"], got_["basic"], L))
    g = gm.geodesic(ms, np.array([0.1, 0.0, 0.0]), np.array([0.0, 0.1, 0.0]))
    check("a quarter great circle: the geodesic within 0.5% of pi r / 2", abs(g["length"] / (math.pi * 0.05) - 1) < 0.005, "%.5f" % g["length"])
    P, T = plus_prism()
    mp = gm.mesh_of(P, T)
    c = gm.circumference(mp, np.array([0.0, 0.05, 0.0]), np.array([0.0, 1.0, 0.0]))
    hull = 4 * 0.04 + 4 * math.hypot(0.04, 0.04)
    check("a plus-shaped prism: surface circumference = its outline (0.48 m), basic = its convex hull (%.4f m)" % hull,
          abs(c["surface"] - 0.48) < 1e-6 and abs(c["basic"] - hull) < 1e-6, "%.6f %.6f" % (c["surface"], c["basic"]))
    A, B = np.array([0.06, 0.05, 0.0]), np.array([0.0, 0.05, 0.06])
    ll = gm.line_lengths(mp, [A, B])
    check("a line tape round a hollow corner: surface along the walls (0.12 m), basic bridging the hollow (0.0966 m), straight the chord (0.0849 m)",
          abs(ll["surface"] - 0.12) < 0.0006 and abs(ll["basic"] - (0.04 + math.hypot(0.04, 0.04))) < 0.0006 and abs(ll["straight"] - math.hypot(0.06, 0.06)) < 1e-9,
          "%.5f %.5f %.5f" % (ll["surface"], ll["basic"], ll["straight"]))
    n = gm.snap_normal([0.2, 0.9, 0.1])
    n2 = gm.snap_normal([0.9, 0.2, 0.1])
    n3 = gm.snap_normal([0.6, 0.65, 0.0])
    q = gm.snap_direction([0, 0, 0], [0.1, 0.01, 0.0])
    check("Shift: a plane turned horizontal / vertical / 45 degrees, a tape span turned horizontal (its length kept)",
          np.allclose(n, [0, 1, 0]) and np.allclose(n2, [1, 0, 0]) and np.allclose(n3, np.array([1, 1, 0]) / math.sqrt(2))
          and abs(q[1]) < 1e-12 and abs(np.linalg.norm(q) - math.hypot(0.1, 0.01)) < 1e-12, "%s %s %s %s" % (n, n2, n3, q))


# ==== 2. OBJ trim styles
if "styles" in want:
    print("== styles: the trim styles on a Garment Sim")
    g, pat, sew, mesh, sim = chain("ot_styles")
    d = got.load(sim)
    check("Default Trim is there and cannot be deleted or renamed", d["styles"][0]["name"] == got.DEFAULT
          and raises(got.delete_style, d, got.DEFAULT) and raises(got.rename_style, d, got.DEFAULT, "x"))
    s1 = got.add_style(d, source="sphere", size=[0.01, 0.01, 0.01])
    s2 = got.add_style(d, "Bead", source="cylinder", size=[0.008, 0.004, 0.008], color=[1, 0, 0])
    P_, T_ = got.style_mesh(s2)
    ext = P_.max(axis=0) - P_.min(axis=0)
    check("presets: a new style (Trim 1), a cylinder 8 x 4 x 8 mm standing on y = 0, centred", s1["name"] == "Trim 1"
          and np.allclose(ext, [0.008, 0.004, 0.008], atol=2e-4) and abs(P_[:, 1].min()) < 1e-9 and np.allclose(P_[:, [0, 2]].mean(axis=0), 0, atol=1e-4),
          str(np.round(ext * 1000, 3)))
    cp = got.copy_style(d, "Bead")
    got.rename_style(d, cp["name"], "Bead 2")
    got.set_style(d, "Bead 2", color=[0, 1, 0], size=[0.02, 0.02, 0.02])
    got.reset_style(d, "Bead 2")
    check("Copy, Rename, Reset (back to the default values, the name kept)", any(s["name"] == "Bead 2" for s in d["styles"])
          and got.style_of(d, "Bead 2")["color"] == got.STYLE["color"] and got.style_of(d, "Bead 2")["source"] == "box")
    tmp = tempfile.mkdtemp(prefix="velvet_objtrim_")
    path = os.path.join(tmp, "star.obj").replace("\\", "/")
    with open(path, "w") as f:                               # a 30 x 10 x 20 (cm in the file) box with 1000s of faces after subdivision
        f.write("v -15 0 -10\nv 15 0 -10\nv 15 0 10\nv -15 0 10\nv -15 10 -10\nv 15 10 -10\nv 15 10 10\nv -15 10 10\n"
                "f 1 2 3 4\nf 8 7 6 5\nf 1 5 6 2\nf 2 6 7 3\nf 3 7 8 4\nf 4 8 5 1\n")
    s3 = got.register_file(d, "Box File", path, units="mm")
    check("Register OBJ as trim: the file's mesh in metres by its units (mm), size from the mesh, base at y = 0",
          s3["source"] == "file" and np.allclose(s3["size"], [0.03, 0.01, 0.02], atol=1e-7) and len(s3["mesh"]["tris"]) >= 12, str(s3["size"]))
    s4 = got.register_file(d, "Box cm", path, units="cm", reduce=50.0)
    check("... in cm ten times as big; Polygon Reduction kept as asked", np.allclose(s4["size"], [0.3, 0.1, 0.2], atol=1e-6) and s4["reduce"] == 50.0)
    gp.store(pat, *squares("sq", size=0.3))
    d2 = got.load(sim)
    d2["styles"] = d["styles"]
    cl = got.cloth(sim.geometry())
    t1 = got.glue(d2, cl, "sq", (0.1, 0.1), style="Bead")
    t2 = got.glue(d2, cl, "sq", (0.2, 0.2), style="Bead 2")
    moved = got.delete_style(d2, "Bead 2")
    check("Delete a style: its trims go back to Default Trim", moved == [t2["oid"]] and got.find(d2, t2["oid"])["style"] == got.DEFAULT)
    gone = got.delete_unused_styles(d2)
    check("Delete Unused Styles: every style no trim uses but Default Trim", set(gone) == {"Trim 1", "Box File", "Box cm"} and
          [s["name"] for s in d2["styles"]] == [got.DEFAULT, "Bead"], str(gone))
    n = got.apply_style(d2, got.DEFAULT, [t1["oid"]])
    check("Apply a style to trims", n == 1 and got.find(d2, t1["oid"])["style"] == got.DEFAULT)
    got.set_props(d2, [t1["oid"]], weight=5000, cthick=1.0, stiffness=-3, sfriction=9)
    t1_ = got.find(d2, t1["oid"])
    check("Properties held to their ranges (weight 0 - 2000 g, thickness 0 - 20 mm, stiffness 0 - 100, friction 0 - 2)",
          (t1_["weight"], t1_["cthick"], t1_["stiffness"], t1_["sfriction"]) == (2000.0, 0.02, 0.0, 2.0))
    check("... a bad status, property or style refused", raises(got.set_props, d2, [t1["oid"]], status="floating")
          and raises(got.set_props, d2, [t1["oid"]], colour=1) and raises(got.set_props, d2, [t1["oid"]], style="none"))
    g.destroy()


# ==== 3. glued, tacked, following the cloth
if "attach" in want:
    print("== attach: Glue and Tack on a cloth, the trim following it")
    g, pat, sew, mesh, sim = chain("ot_attach")
    gp.store(pat, *squares("sq", size=0.3))
    sew.parm("edgelen").set(0.01)
    t = got.node_glue(sim, "sq", (0.15, 0.12), angle=30.0)
    d = got.load(sim)
    cl = got.cloth(sim.geometry())
    W, T, Rm, c = got.world_mesh(d, d["trims"][0], cl)
    x0, F0 = got.frame_at(cl, "sq", (0.15, 0.12))
    n0 = F0[:, 1]
    base = W[np.abs((W - c) @ Rm[:, 1] - d["trims"][0]["skinoffset"]) < 1e-9]
    check("Glue: the trim stands on the cloth's front at the glue point (its base Skin Offset above it), turned 30 degrees",
          np.linalg.norm(c - x0) < 1e-6 and abs(Rm[:, 1] @ n0 - 1) < 1e-6 and len(base) > 0
          and abs(math.degrees(math.acos(np.clip(Rm[:, 0] @ [1.0, 0, 0], -1, 1))) - 30.0) < 0.5,
          "%s %s" % (np.round(c, 4), np.round(Rm[:, 0], 3)))
    pts = objtrim_points(sim)
    same = t["oid"] in pts and {tuple(q) for q in pts[t["oid"]].round(5)} == {tuple(q) for q in W[T.ravel()].round(5)}
    check("Garment Sim's second output: the trim's mesh (trimkind objtrim) where world_mesh puts it", same)
    P0 = cl["P"]
    ang = math.radians(40)
    Rr = np.array([[math.cos(ang), -math.sin(ang), 0], [math.sin(ang), math.cos(ang), 0], [0, 0, 1]])
    tr = np.array([0.2, 0.5, -0.1])
    keep_shape(sim, P0 @ Rr.T + tr)
    cl1 = got.cloth(sim.geometry())
    W1 = got.world_mesh(got.load(sim), got.load(sim)["trims"][0], cl1)[0]
    pts1 = objtrim_points(sim)[t["oid"]]
    check("a rigid move of the cloth moves the trim with it (mesh and second output)", np.abs(W1 - (W @ Rr.T + tr)).max() < 1e-5
          and abs(np.linalg.norm(pts1.mean(axis=0) - (pts[t["oid"]].mean(axis=0) @ Rr.T + tr))) < 1e-5)
    keep_shape(sim, P0)
    corner = W[np.argmax((W - c) @ Rm[:, 0])]
    a = got.node_tack(sim, t["oid"], corner, "sq", (float(corner[0]), float(corner[1])))   # the cloth place under that corner
    d = got.load(sim)
    check("Tack: a second attachment (the trim point and the cloth place)", len(d["trims"][0]["attach"]) == 2 and a["panel"] == "sq")
    # bend the cloth: the part right of x = 0.155 (the tack's side) turned up 30 degrees about that line
    Pb = P0.copy()
    m = Pb[:, 0] > 0.155
    bang = math.radians(30)
    dx = Pb[m, 0] - 0.155
    Pb[m, 0] = 0.155 + dx * math.cos(bang)
    Pb[m, 2] = Pb[m, 2] + dx * math.sin(bang)
    keep_shape(sim, Pb)
    clb = got.cloth(sim.geometry())
    Wb, Tb, Rb, cb = got.world_mesh(got.load(sim), got.load(sim)["trims"][0], clb)
    xt = got.frame_at(clb, "sq", a["pos"])[0]
    xg = got.frame_at(clb, "sq", (0.15, 0.12))[0]
    tacked = cb + Rb @ np.asarray(a["local"])
    check("... the cloth bent between them: the trim fitted to its glue and its tack (each within 1.5 mm of its cloth place, turned with the cloth)",
          np.linalg.norm(tacked - xt) < 0.0015 and np.linalg.norm(cb - xg) < 0.0015 and Rb[:, 1] @ Rm[:, 1] < math.cos(math.radians(5)), "%.2f / %.2f mm" % (np.linalg.norm(tacked - xt) * 1000, np.linalg.norm(cb - xg) * 1000))
    keep_shape(sim, P0)
    n_ = got.edit(sim, "untack", lambda d_: got.untack(d_, t["oid"]))
    check("Remove Tacks: the glue stays", n_ == 1 and len(got.load(sim)["trims"][0]["attach"]) == 1)
    got.edit(sim, "s", lambda d_: got.set_props(d_, [t["oid"]], status="freeze"))
    cols = {tuple(np.round(pr.attribValue("Cd"), 3)) for pr in sim.geometry(1).prims() if pr.attribValue("trimkind") == "objtrim"}
    check("Simulation Status colour: Freeze blue, Inactive grey", cols == {tuple(np.round(got.STATUS_COLOR["freeze"], 3))}, str(cols))
    got.edit(sim, "s", lambda d_: got.set_props(d_, [t["oid"]], status="inactive"))
    info = info_of(sim)
    check("... Inactive: nothing of it reaches the solver", "trim_points" not in info and float(np.asarray(info.get("point_mass_add", [0])).sum()) == 0.0)
    got.edit(sim, "s", lambda d_: got.set_props(d_, [t["oid"]], status="active", weight=40.0))
    info = info_of(sim)
    check("... Active: its 40 g on its footprint's points, its footprint and spheres in the solver's model",
          abs(float(info["point_mass_add"].sum()) - 0.04) < 1e-7 and len(info["trim_points"]) >= 3 and len(info["trim_spheres"]) > 0
          and len(info["point_fixed"]) == 0)
    sim.parm("showobjtrims").set(0)
    hid = objtrim_points(sim)
    sim.parm("showobjtrims").set(1)
    check("Show OBJ Trim off hides them", not hid and objtrim_points(sim))
    g.destroy()


# ==== 4. transform, copy / paste, delete
if "transform" in want:
    print("== transform: move, turn, scale, Copy / Paste / Paste Symmetrically")
    g, pat, sew, mesh, sim = chain("ot_transform")
    P_, n_ = squares("front_l", "front_r", size=0.3)
    gp.store(pat, P_, n_)
    sew.parm("edgelen").set(0.02)
    t = got.node_glue(sim, "front_l", (0.1, 0.15))
    oid = t["oid"]

    def W_():
        d = got.load(sim)
        return got.world_mesh(d, got.find(d, oid), got.cloth(sim.geometry()))
    W0, T0, R0, c0 = W_()
    got.node_transform(sim, oid, t_d=np.array([0.01, 0.02, 0.005]))
    W1 = W_()[0]
    check("Move (gizmo arrows / squares): the mesh moves by the world move", np.abs(W1 - W0 - [0.01, 0.02, 0.005]).max() < 1e-7)
    pivot = W1.mean(axis=0)
    Rd = gz.rotation([0.3, 1.0, 0.2], 0.7)
    got.node_transform(sim, oid, R_d=Rd, pivot=pivot)
    W2 = W_()[0]
    check("Rotate (gizmo rings): the mesh turned about the pivot", np.abs(W2 - (pivot + (W1 - pivot) @ Rd.T)).max() < 1e-6)
    d = got.load(sim)
    s0 = got.size_of(d, got.find(d, oid))
    got.node_transform(sim, oid, factors=np.array([2.0, 1.0, 1.0]))
    d = got.load(sim)
    s1 = got.size_of(d, got.find(d, oid))
    W3 = W_()[0]
    check("Scale (an axis square): twice as long along the trim's own x only; the turn kept", np.allclose(s1, s0 * [2, 1, 1])
          and abs(np.ptp((W3 - W3.mean(0)) @ (R0 @ got.euler(got.find(d, oid)["rot"]))[:, 0]) - s1[0]) < 1e-6, "%s -> %s" % (s0, s1))
    got.edit(sim, "size", lambda d_: got.set_size(d_, oid, [0.0, 0.009, 0.0], keep_ratio=True, axis=1))
    d = got.load(sim)
    check("Size by numbers with Keep Ratio: Y 9 mm, the others in proportion", np.allclose(got.size_of(d, got.find(d, oid)), s1 * 1.5))
    got.edit(sim, "reset", lambda d_: got.reset_transform(d_, [oid]))
    check("Reset: back on its glue point unturned, unscaled", np.abs(W_()[0] - W0).max() < 1e-7)
    d = got.load(sim)
    clip = got.copy_trims(d, [oid])
    got.node_paste(sim, clip, "front_l", (0.2, 0.2))
    d = got.load(sim)
    pasted = d["trims"][-1]
    check("Copy / Paste: a new trim (own id, name) with the copied properties at the pasted place", len(d["trims"]) == 2 and pasted["oid"] != oid
          and np.allclose(pasted["attach"][0]["pos"], [0.2, 0.2]) and pasted["weight"] == t["weight"] and pasted["style"] == t["style"])
    got.edit(sim, "rot", lambda d_: got.set_props(d_, [oid], rot=[0.0, 25.0, 0.0], move=[0.003, 0.0, 0.0]))
    clip = got.copy_trims(got.load(sim), [oid])
    out = got.node_paste_symmetric(sim, clip)
    d = got.load(sim)
    m_ = d["trims"][-1]
    check("Paste Symmetrically: on the partner panel at the mirrored place (front_l x 0.1 -> front_r 0.8 - 0.1 = 0.7), mirrored, its turn mirrored",
          len(out) == 1 and m_["attach"][0]["panel"] == "front_r" and np.allclose(m_["attach"][0]["pos"], [0.7, 0.15], atol=1e-6) and m_["mirror"]
          and m_["rot"] == [0.0, -25.0, -0.0] and m_["move"][0] == -0.003, "%s %s" % (m_["attach"][0], m_["rot"]))
    Wl = got.world_mesh(d, got.find(d, oid), got.cloth(sim.geometry()))[0]
    Wr = got.world_mesh(d, m_, got.cloth(sim.geometry()))[0]
    check("... the two meshes mirror each other across the line between the panels", abs((Wl[:, 0].max() - Wl[:, 0].min()) - (Wr[:, 0].max() - Wr[:, 0].min())) < 1e-6
          and abs(np.ptp(Wl[:, 1]) - np.ptp(Wr[:, 1])) < 1e-6)
    got.edit(sim, "hide", lambda d_: got.set_props(d_, [oid], show=False))
    check("Hide one: not drawn, not pickable", oid not in objtrim_points(sim) and got.trim_at(got.load(sim), got.cloth(sim.geometry()),
                                                                                              *[np.asarray(v) for v in ray_at(at_pattern(sim, "front_l", (0.1, 0.15)))]) is None)
    n = got.edit(sim, "del", lambda d_: got.delete(d_, [oid]))
    check("Delete", n == 1 and got.find(got.load(sim), oid) is None and len(got.load(sim)["trims"]) == 2)
    g.destroy()


# ==== 5. the 3D tool's modes
if "state3d" in want and os.path.exists(du.AVATAR):
    print("== state3d: the 3D tool's OBJ trim and garment measure modes on the starter on the avatar")
    r = gtools.make_chain(workspace=False, fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(r["shape"])
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})

    def ev3(reason, p, side=1.0, shift=False, at=None):
        st.acted, st.drag_end = 0.0, 0.0
        e = RayEvent(ray_at(p, side) if at is None else at, reason, shift)
        st.ray = e.ray()
        return st._mode3d_event(e, reason)

    def click3(p, side=1.0, shift=False):
        ev3(R.Start, p, side, shift)
        return ev3(R.Picked, p, side, shift)
    st.set_mode3d("objglue")
    xg = at_pattern(sim, "front", (0.25, 0.3))
    click3(xg)
    d = got.load(sim)
    check("Glue OBJ Trim mode: a click (Start, Picked) on the garment glues one trim there (Default Trim)",
          len(d["trims"]) == 1 and d["trims"][0]["attach"][0]["panel"] == "front" and math.dist(d["trims"][0]["attach"][0]["pos"], (0.25, 0.3)) < 0.02
          and d["trims"][0]["style"] == got.DEFAULT, str(d["trims"] and d["trims"][0]["attach"]))
    oid = d["trims"][0]["oid"]
    st.set_mode3d(None)
    st.set_mode3d("objselect")
    st.obj_picked = None
    W = got.world_mesh(d, d["trims"][0], got.cloth(sim.geometry()))[0]
    click3(W.mean(axis=0) + [0, 0, 0.0])
    check("Select / Transform: a click on the trim picks it", st.obj_picked == oid)
    gzm = st._obj_gizmo()
    parts, pivot, axes, L = gzm[0], gzm[1], gzm[2], gzm[3]
    check("... its gizmo: arrows, plane squares, rings and the scale squares (three axes and the middle)",
          {"a0", "a1", "a2", "p01", "r0", "s0", "s1", "s2", "sc"} <= set(parts))
    a0 = parts["a0"]
    grab = a0[0] + 0.85 * (a0[1] - a0[0])
    c_before = W.mean(axis=0)
    ev3(R.Start, grab)
    ev3(R.Active, grab + 0.01 * axes[0])
    ev3(R.Active, grab + 0.02 * axes[0])
    ev3(R.Changed, grab + 0.02 * axes[0])
    d = got.load(sim)
    W2 = got.world_mesh(d, got.find(d, oid), got.cloth(sim.geometry()))[0]
    want_t = gz.drag("a0", pivot, axes, (np.asarray(ray_at(grab)[0]), np.asarray(ray_at(grab)[1])), (np.asarray(ray_at(grab + 0.02 * axes[0])[0]), np.asarray(ray_at(grab)[1])))[1]
    check("... the x arrow dragged: the trim moves along it as the gizmo says (and 1 cm or more)", np.abs(W2.mean(axis=0) - c_before - want_t).max() < 1e-6
          and np.linalg.norm(want_t) > 0.01, "%s" % np.round((W2.mean(axis=0) - c_before) * 1000, 2))
    gzm = st._obj_gizmo()
    parts, pivot, axes = gzm[0], gzm[1], gzm[2]
    s0c = parts["s0"][:4].mean(axis=0)
    size0 = got.size_of(d, got.find(d, oid))
    ev3(R.Start, s0c)
    ev3(R.Active, pivot + (s0c - pivot) * 1.5)
    ev3(R.Changed, pivot + (s0c - pivot) * 1.5)
    d = got.load(sim)
    size1 = got.size_of(d, got.find(d, oid))
    check("... the x scale square dragged half as far again: 1.5 x as long along x", abs(size1[0] / size0[0] - 1.5) < 0.05 and np.allclose(size1[1:], size0[1:]),
          "%s -> %s" % (np.round(size0 * 1000, 2), np.round(size1 * 1000, 2)))
    check("... the drawn gizmo (scale squares) and the picked trim's outline", len(st.draw["gs"].geo.prims()) == 4 and len(st.draw["objsel"].geo.prims()) > 0)
    st.edit3d("objcopy3d", ui)
    st.ray = ray_at(at_pattern(sim, "front", (0.2, 0.15)))
    st.edit3d("objpaste3d", ui)
    st.edit3d("objpastesym3d", ui)
    d = got.load(sim)
    check("Copy, Paste at the pointer (menu); Paste Symmetrically says the starter's front has no symmetric pattern (made in 'transform')",
          len(d["trims"]) == 2 and math.dist(d["trims"][1]["attach"][0]["pos"], (0.2, 0.15)) < 0.02 and "No symmetric pattern" in st.scene_viewer.said[-2],
          str([(t_["attach"][0]["panel"], np.round(t_["attach"][0]["pos"], 3).tolist()) for t_ in d["trims"]]))
    st.obj_picked = oid
    for item, want_ in (("objfreeze3d", "freeze"), ("objinactive3d", "inactive"), ("objactive3d", "active")):
        st.edit3d(item, ui)
        check("menu %s: Simulation Status %s" % (item, want_), got.find(got.load(sim), oid)["status"] == want_)
    st.edit3d("objhide3d", ui)
    h1 = got.find(got.load(sim), oid)["show"]
    st.edit3d("objhide3d", ui)
    check("menu Show / Hide OBJ Trim", h1 is False and got.find(got.load(sim), oid)["show"] is True)
    st.edit3d("objreset3d", ui)
    t_ = got.find(got.load(sim), oid)
    check("menu Reset OBJ Trim Transform", t_["move"] == [0.0, 0.0, 0.0] and t_["scale"] == [1.0, 1.0, 1.0])
    ui.answers = [lambda init: (0, ("Pocket rivet", "100", "off", "2", "1", "0.5", "0.4", "60", "freeze", "30 10 20", "1 0 0", "0 45 0"))]
    st.edit3d("objprops3d", ui)
    t_ = got.find(got.load(sim), oid)
    d = got.load(sim)
    check("OBJ Trim Properties...: name, weight, collision, thickness, skin offset, friction, stiffness, status, size, move, rotation",
          (t_["name"], t_["weight"], t_["collide"], t_["cthick"], t_["skinoffset"], t_["sfriction"], t_["kfriction"], t_["stiffness"], t_["status"])
          == ("Pocket rivet", 100.0, False, 0.002, 0.001, 0.5, 0.4, 60.0, "freeze") and np.allclose(got.size_of(d, t_), [0.03, 0.01, 0.02])
          and np.allclose(t_["move"], [0.001, 0, 0]) and np.allclose(t_["rot"], [0, 45, 0]), str(t_))
    # Styles...: a new preset, used for the next Glue
    ui.answers = [(0,), lambda buttons: buttons.index("New Preset..."), (0, ("Rivet", "cylinder", "12 5 12", "0.8 0.8 0.85"))]
    st.edit3d("objstyles3d", ui)
    st.set_mode3d("objglue")
    click3(at_pattern(sim, "front", (0.3, 0.45)))
    d = got.load(sim)
    check("OBJ Trim Styles...: New Preset (cylinder 12 x 5 x 12 mm), then Glue uses it", st.obj_style == "Rivet" and d["trims"][-1]["style"] == "Rivet"
          and np.allclose(got.size_of(d, d["trims"][-1]), [0.012, 0.005, 0.012], atol=2e-4))
    ui.answers = [lambda rows: (next(i for i, r_ in enumerate(rows) if r_.startswith("Rivet")),), lambda buttons: buttons.index("Apply to Picked Trim")]
    st.obj_picked = oid
    st.edit3d("objstyles3d", ui)
    check("... Apply to Picked Trim", got.find(got.load(sim), oid)["style"] == "Rivet")
    # Tack: a point of the trim, then the cloth
    st.set_mode3d("objtack")
    d = got.load(sim)
    new = d["trims"][-1]
    Wn = got.world_mesh(d, new, got.cloth(sim.geometry()))[0]
    click3(Wn.mean(axis=0))
    click3(at_pattern(sim, "front", (0.33, 0.45)))
    check("Tack OBJ Trim mode: a click on the trim, then on the garment: a second attachment", len(got.find(got.load(sim), new["oid"])["attach"]) == 2)
    st.set_mode3d("objselect")
    st.obj_picked = new["oid"]
    st.meas_picked = None
    st.onKeyEvent({"ui_event": RayEvent(None, key="Del")})
    check("Delete key: the picked trim deleted", got.find(got.load(sim), new["oid"]) is None)
    # garment measures
    st.set_mode3d("measstraight")
    click3(at_pattern(sim, "front", (0.1, 0.1)))
    click3(at_pattern(sim, "front", (0.4, 0.1)))
    ms = gm.load_measures(sim)["items"]
    now = dict((m["id"], e) for m, e in gm.measures_now(sim))
    xa, xb = at_pattern(sim, "front", (0.1, 0.1)), at_pattern(sim, "front", (0.4, 0.1))
    check("Garment Measure: Straight by two clicks: the distance of the two cloth points", len(ms) == 1 and abs(now[ms[0]["id"]]["length"] - np.linalg.norm(xb - xa)) < 0.005,
          "%.1f vs %.1f mm" % (now[ms[0]["id"]]["length"] * 1000, np.linalg.norm(xb - xa) * 1000) if ms else "")
    click3(at_pattern(sim, "front", (0.2, 0.1)))
    click3(at_pattern(sim, "front", (0.3, 0.5)), shift=True)
    m2 = gm.load_measures(sim)["items"][-1]
    e2 = dict((m["id"], e) for m, e in gm.measures_now(sim))[m2["id"]]
    check("... Shift on the second click: vertical (its end straight above / under the first)", m2["vertical"] and np.allclose(e2["path"][1][[0, 2]], e2["path"][0][[0, 2]]))
    st.set_mode3d("meassurface")
    for q in ((0.1, 0.2), (0.25, 0.25), (0.4, 0.2)):
        click3(at_pattern(sim, "front", q))
    st.onKeyEvent({"ui_event": RayEvent(None, key="Enter")})
    m3 = gm.load_measures(sim)["items"][-1]
    e3 = dict((m["id"], e) for m, e in gm.measures_now(sim))[m3["id"]]
    chord = sum(np.linalg.norm(b - a) for a, b in zip(e3["pts"][:-1], e3["pts"][1:]))
    check("Garment Measure: Surface Length by three clicks and Enter: along the cloth, not shorter than the straight spans",
          m3["kind"] == "surface" and len(m3["pts"]) == 3 and e3["length"] >= chord - 1e-6, "%.1f mm (spans %.1f)" % (e3["length"] * 1000, chord * 1000))
    st.set_mode3d("meascirc")
    click3(at_pattern(sim, "front", (0.25, 0.25)), shift=True)
    m4 = gm.load_measures(sim)["items"][-1]
    check("Garment Measure: Circumference with Shift: one click, a level loop", m4["kind"] == "circ" and m4["vertical"] and len(m4["pts"]) == 1)
    out3 = sim.geometry(2)
    kinds = sorted({p.attribValue("measurekind") for p in out3.prims()})
    check("Garment Sim's third output: the measures (lines, end squares, circles)", kinds == ["circ", "straight", "surface"] or kinds == ["straight", "surface"], str(kinds))
    st.meas_picked = ms[0]["id"]
    ui.answers = [lambda init: (0, ("Chest width", "250", "20", "8"))]
    st.edit3d("measedit3d", ui)
    m1 = next(m for m in gm.load_measures(sim)["items"] if m["id"] == ms[0]["id"])
    L1 = dict((m["id"], e) for m, e in gm.measures_now(sim))[m1["id"]]["length"]
    check("Edit Garment Measure...: name, length (its end moved along it onto the cloth), end square, circle",
          m1["name"] == "Chest width" and abs(L1 - 0.25) < 0.001 and m1["square"] == 0.02 and m1["circle"] == 0.008, "%.1f mm" % (L1 * 1000))
    st.set_mode3d("meassurface")
    st.meas_picked = m3["id"]
    st.onKeyEvent({"ui_event": RayEvent(None, key="Del")})
    check("Delete key in a measure mode: the picked measure deleted", all(m["id"] != m3["id"] for m in gm.load_measures(sim)["items"]))
    sim.parm("showmeasures").set(0)
    check("Show Garment Measures off: none drawn", len(sim.geometry(2).prims()) == 0)
    sim.parm("showmeasures").set(1)
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()


# ==== 6. Avatar Measure on the naked skin
if "tapes" in want and os.path.exists(du.AVATAR):
    print("== tapes: Avatar Measure on Shinano's skin")
    r = gtools.make_chain(workspace=False, fbx=du.AVATAR, skin=du.SKIN)
    body = hou.node(r["body"])
    av = garment_avatar_edit.State(garment_avatar_edit.NAME, Viewer())
    av.onEnter({"node": body})
    off = gm._offset(body)
    mesh = gm.skin_mesh(body)

    def front(x, y):
        """The skin point seen from the front at (x, y)."""
        o, dd = ray_at((x, y, 0.0), 3.0)
        p = av._skin_hit(RayEvent((o, dd)))
        return p

    def aclick(x, y, shift=False):
        return av.onMouseEvent({"ui_event": RayEvent(ray_at((x, y, 0.0), 3.0), R.Picked, shift)})

    def by_name(name):
        return next(t for t in gm.load_tapes(body)["tapes"] if t["name"] == name)
    lens = lambda: dict((t["id"], e) for t, e in gm.tapes_now(body))
    yb = 1.0 + off[1]
    for k, mode in ((0, ("circ", "basic")), (1, ("circ", "surface"))):
        av.set_tape_mode(mode)
        for x in (-0.05, 0.0, 0.05):
            aclick(x, yb)
        av.set_tape_mode(None)
    T_ = gm.load_tapes(body)["tapes"]
    E = lens()
    pts = np.array([front(x, yb) for x in (-0.05, 0.0, 0.05)])
    ref = gm.circumference(mesh, pts[0], gm.plane_of(pts)[1], near=pts)
    check("Basic / Surface Circumference by three clicks round the bust: the cut of the skin through them (basic: its convex hull)",
          len(T_) == 2 and abs(E[T_[0]["id"]]["length"] - ref["basic"]) < 1e-6 and abs(E[T_[1]["id"]]["length"] - ref["surface"]) < 1e-6
          and 0.4 < ref["basic"] < ref["surface"] < 0.7, "basic %.1f mm, surface %.1f mm" % (ref["basic"] * 1000, ref["surface"] * 1000))
    av.set_tape_mode(("circ", "surface"))
    aclick(0.0, 0.9 + off[1], shift=True)
    av.set_tape_mode(None)
    tw = gm.load_tapes(body)["tapes"][-1]
    ew = lens()[tw["id"]]
    check("... Shift+click: a level circumference at the waist (its loop all at the click's height)", tw.get("snap") == "horizontal"
          and np.ptp(ew["path"][:, 1]) < 1e-6 and 0.3 < ew["length"] < 0.8, "%.1f mm" % (ew["length"] * 1000))
    lines = {}
    for type_ in ("basic", "surface", "straight"):
        av.set_tape_mode(("line", type_))
        aclick(0.06, 1.03 + off[1])
        aclick(0.05, 0.88 + off[1])
        aclick(0.05, 0.88 + off[1])                       # a double click ends it
        av.set_tape_mode(None)
        lines[type_] = gm.load_tapes(body)["tapes"][-1]
    E = lens()
    Ls = {k: E[t["id"]]["length"] for k, t in lines.items()}
    check("Basic / Surface / Straight Tape: two clicks and a double click; straight <= basic <= surface",
          all(len(t["pts"]) == 2 for t in lines.values()) and Ls["straight"] <= Ls["basic"] + 1e-9 <= Ls["surface"] + 2e-9 and Ls["straight"] > 0.1,
          ", ".join("%s %.1f mm" % (k, v * 1000) for k, v in Ls.items()))
    av.set_tape_mode(("line", "surface"))
    aclick(0.06, 1.03 + off[1])
    aclick(-0.04, 1.015 + off[1], shift=True)
    av.onKeyEvent({"ui_event": RayEvent(None, key="Enter")})
    av.set_tape_mode(None)
    ts = gm.load_tapes(body)["tapes"][-1]
    p0, p1 = np.array(ts["pts"][0]), np.array(ts["pts"][1])
    check("... Shift: the next span horizontal (then onto the skin; clicked 15 mm lower); Enter ends a tape", ts["kind"] == "line" and len(ts["pts"]) == 2
          and abs(p1[1] - p0[1]) < 0.003 and p1[0] < 0,
          "%.1f mm higher" % ((p1[1] - p0[1]) * 1000))
    av.set_tape_mode(("height", "straight"))
    aclick(0.0, 1.0 + off[1])
    av.set_tape_mode(None)
    th = gm.load_tapes(body)["tapes"][-1]
    eh = lens()[th["id"]]
    check("Height: one click, its height above the floor (y = 0)", th["kind"] == "height" and abs(eh["length"] - eh["pts"][0][1]) < 1e-9
          and abs(eh["length"] - (1.0 + off[1])) < 0.002, "%.1f mm" % (eh["length"] * 1000))
    out = body.geometry(2)
    floor = [p for p in out.prims() if p.attribValue("tapeid") == th["id"] and tuple(np.round(p.attribValue("Cd"), 3)) == tuple(np.round(gm.FLOOR, 3))]
    vert = [p for p in out.prims() if p.attribValue("tapeid") == th["id"] and p not in floor]
    check("... drawn: the vertical line down to the floor and the floor square (light green)", len(floor) == 1 and len(vert) == 1
          and abs(min(v.point().position()[1] for v in floor[0].vertices())) < 1e-9 and len(floor[0].vertices()) == 4)
    check("the node's third output: every tape (prims tapeid, tapename, tapekind, tapetype, length)",
          {p.attribValue("tapeid") for p in out.prims()} == {t["id"] for t in gm.load_tapes(body)["tapes"]})
    # select by a click on its line, change type, edit, show / hide, mirror, delete
    tb = lines["basic"]
    path = lens()[tb["id"]]["path"]
    mid = path[len(path) // 2]
    av.onMouseEvent({"ui_event": RayEvent(ray_at((mid[0], mid[1], 0.0), 3.0), R.Picked)})
    check("a click on a tape's line selects it (yellow)", av.tape_sel == tb["id"] and len(av.draw["tapesel"].geo.prims()) >= 1)
    av._act("tapetype")
    check("Change Tape Type: Basic -> Surface", gm._tape(gm.load_tapes(body), tb["id"])["type"] == "surface"
          and abs(lens()[tb["id"]]["length"] - Ls["surface"]) < 1e-9)
    av._act("tapetype")
    ui.answers = [lambda init: (0, ("Chest to waist", "surface", "on"))]
    av.tape_action("tapeedit", ui)
    t_ = gm._tape(gm.load_tapes(body), tb["id"])
    asked = ui.asked[-1]
    check("Edit Measurement...: name and type set; its basic and surface lengths shown", t_["name"] == "Chest to waist" and t_["type"] == "surface"
          and "Basic" in asked[1] and "Surface" in asked[1], asked[1])
    av._act("tapeshow")
    shown_ids = {p.attribValue("tapeid") for p in body.geometry(2).prims()}
    check("Show / Hide one tape", tb["id"] not in shown_ids and len(shown_ids) == len(gm.load_tapes(body)["tapes"]) - 1)
    av._act("tapeshow")
    av._act("tapehideall")
    n_hidden = len(body.geometry(2).prims())
    av._act("tapeshowall")
    check("Show / Hide All Tape Measures (Show Tape Measures)", n_hidden == 0 and len(body.geometry(2).prims()) > 0 and body.evalParm("showtapes") == 1)
    av._act("tapemirror")
    tm = gm.load_tapes(body)["tapes"][-1]
    check("Duplicate Tape Symmetrically: a mirrored copy, the same length within 3%", np.allclose(np.array(tm["pts"])[:, 0], -np.array(t_["pts"])[:, 0])
          and abs(lens()[tm["id"]]["length"] / lens()[tb["id"]]["length"] - 1) < 0.03, "%.1f vs %.1f mm" % (lens()[tm["id"]]["length"] * 1000, lens()[tb["id"]]["length"] * 1000))
    av.tape_sel = tm["id"]
    av.onKeyEvent({"ui_event": RayEvent(None, key="Del")})
    check("Delete key: the selected tape deleted", all(t["id"] != tm["id"] for t in gm.load_tapes(body)["tapes"]) and av.tape_sel is None)
    # Match Length to Avatar Tape on a pattern edge
    pat = hou.node(r["pattern"]).node("garment_pattern")
    panels, _ = gp.load(pat)
    garment_pattern_edit.hou = Hou()
    pe = garment_pattern_edit.State(garment_pattern_edit.NAME, Viewer())
    pe.onEnter({"node": pat})
    fr = next(p for p in panels if p["name"] == "front")
    run, eid = next(iter(gp.edges(fr)))
    pe.sel_edges = {eid}
    ui.answers = [lambda choices: (next(i for i, c_ in enumerate(choices) if "Chest to waist" in c_),)]
    got_ = pe.match_tape(ui)
    p2 = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    check("Match Length to Avatar Tape...: the picked edge takes the tape's length", got_ is not None and abs(gp.edge_length(p2, run) - lens()[tb["id"]]["length"]) < 1e-4,
          "%s" % (got_,))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()


# ==== 7. GPU: weight, freeze, inactive, stiffness
weight_out = None
if "weight" in want:
    print("== weight: a square hung from two edges, an OBJ trim in its middle")
    g, pat, sew, mesh, sim = chain("ot_weight")
    for k_, v in (("ground", 0), ("avatarcollide", 0), ("airdamping", 1.0)):
        sim.parm(k_).set(v)
    gp.store(pat, *squares("sq", size=0.3))
    sew.parm("edgelen").set(0.02)
    t = got.node_glue(sim, "sq", (0.15, 0.15))
    res = {}
    # the 0 g one has Stiffness 0 too: an Active trim that only collides (the cloth under its base is not pushed), so
    # it should hang as the cloth with no trim does
    for case, (grams, status, stiff) in (("0 g active", (0.0, "active", 0.0)), ("1 g active", (1.0, "active", 100.0)), ("100 g active", (100.0, "active", 100.0)),
                                         ("100 g inactive", (100.0, "inactive", 100.0)), ("100 g freeze", (100.0, "freeze", 100.0))):
        got.edit(sim, "w", lambda d_: got.set_props(d_, [t["oid"]], weight=grams, status=status, stiffness=stiff))
        info = info_of(sim)
        uv = info["uv"][:, :2].astype(float)
        P0 = np.c_[uv[:, 0], np.full(len(uv), 0.5), -uv[:, 1]]
        info["P"] = P0.astype(np.float32)
        pins = np.flatnonzero((uv[:, 0] < 1e-6) | (uv[:, 0] > 0.3 - 1e-6))
        tg = P0[pins] + np.where(uv[pins, :1] < 0.15, 0.03, -0.03) * np.array([1.0, 0.0, 0.0])
        mid = int(np.argmin(np.linalg.norm(uv - [0.15, 0.15], axis=1)))
        t0 = time.time()
        out, ys = run_pinned(info, pins, tg, mid, frames=1500)
        Pd = out["P"].astype(float)
        foot = np.asarray(info.get("trim_points", []), dtype=int)
        dist = 0.0
        if len(foot):
            D0 = np.linalg.norm(P0[foot][:, None] - P0[foot][None], axis=2)
            D1 = np.linalg.norm(Pd[foot][:, None] - Pd[foot][None], axis=2)
            dist = float(np.abs(D1 - D0).max())
        settled = len(ys) >= 3 and abs(ys[-1] - ys[-3]) < 0.0005
        res[case] = {"sag": 0.5 - Pd[mid, 1], "settled": settled, "mass": float(np.asarray(info.get("point_mass_add", [0])).sum()), "foot": foot,
                     "P0": P0, "P": Pd, "distort": dist, "info": info}
        line = next((l for l in out["out"].splitlines() if l.startswith("trims:")), "(no trims line)")
        print("   %s: %s; middle %.1f mm under the edges (%s mm over the last 60 frames), footprint %d points distorted %.2f mm; %s (%.0f s)" % (
            case, out["ended"], res[case]["sag"] * 1000, np.round((np.array(ys[-3:]) - 0.5) * 1000, 2).tolist(), len(foot), dist * 1000, line, time.time() - t0))
        if case == "100 g active":
            weight_out = (Pd, info)
    a0, a1, a100, i100, f100 = res["0 g active"], res["1 g active"], res["100 g active"], res["100 g inactive"], res["100 g freeze"]
    check("OBJ Trim Weight reaches the solver: Active 1 g / 100 g on its footprint's points, Inactive nothing, Freeze no weight",
          abs(a1["mass"] - 0.001) < 1e-8 and abs(a100["mass"] - 0.1) < 1e-6 and i100["mass"] == 0.0 and f100["mass"] == 0.0)
    check("Active: the 100 g trim sags the cloth 1 cm or more deeper than the 1 g one, both settled",
          a100["sag"] > a1["sag"] + 0.01 and a100["settled"] and a1["settled"], "%.1f mm vs %.1f mm" % (a100["sag"] * 1000, a1["sag"] * 1000))
    check("Inactive: 100 g sags it as an Active 0 g one (Stiffness 0) does, within 1 mm (no weight; the trim's collision leaves the cloth it is glued to alone)",
          abs(i100["sag"] - a0["sag"]) < 0.001, "%.1f vs %.1f mm" % (i100["sag"] * 1000, a0["sag"] * 1000))
    fm = np.linalg.norm(f100["P"][f100["foot"]] - f100["P0"][f100["foot"]], axis=1).max() if len(f100["foot"]) else 1.0
    others = np.setdiff1d(np.arange(len(f100["P"])), f100["foot"])
    check("Freeze: its footprint stays where it was (under 0.1 mm) while the cloth round it sags",
          len(f100["foot"]) >= 3 and fm < 1e-4 and np.linalg.norm(f100["P"][others] - f100["P0"][others], axis=1).max() > 0.01, "%.3f mm" % (fm * 1000))
    check("Stiffness 100: the 100 g trim's footprint keeps its shape (distances within 0.5 mm)", a100["distort"] < 0.0005, "%.2f mm" % (a100["distort"] * 1000))
    # the trim drawn on the hung cloth (Garment Sim's second output on the kept shape)
    got.edit(sim, "w", lambda d_: got.set_props(d_, [t["oid"]], weight=100.0, status="active"))
    Pd, info = weight_out
    keep_shape(sim, Pd)
    d = got.load(sim)
    cl = got.cloth(sim.geometry())
    W, T, Rm, c = got.world_mesh(d, d["trims"][0], cl)
    pts = objtrim_points(sim)[t["oid"]]
    xg, Fg = got.frame_at(cl, "sq", (0.15, 0.15))
    n_ = Fg[:, 1]
    check("TRIM (second output) on the hung cloth: the trim at its glue point, standing on the cloth's normal there",
          np.linalg.norm(c - xg) < 1e-6 and Rm[:, 1] @ n_ > 0.999 and abs(np.linalg.norm(pts.mean(axis=0) - W[T.ravel()].mean(axis=0))) < 1e-5,
          "%.2f mm off, normal %.3f" % (np.linalg.norm(c - xg) * 1000, Rm[:, 1] @ n_))
    g.destroy()


# ==== 8. GPU: collision
if "collide" in want:
    print("== collide: a cloth dropped on a square with a 2 cm high trim")
    g, pat, sew, mesh, sim = chain("ot_collide")
    for k_, v in (("ground", 0), ("avatarcollide", 0), ("airdamping", 1.0)):
        sim.parm(k_).set(v)
    gp.store(pat, *squares("a", "b", size=0.2, gap=0.1))
    sew.parm("edgelen").set(0.01)
    got.edit(sim, "style", lambda d_: got.add_style(d_, "Block", source="box", size=[0.04, 0.02, 0.04]))
    t = got.node_glue(sim, "a", (0.1, 0.1), style="Block")
    res = {}
    for status in ("active", "inactive"):
        got.edit(sim, "s", lambda d_: got.set_props(d_, [t["oid"]], status=status))
        info = info_of(sim)
        uv = info["uv"][:, :2].astype(float)
        isa = info["patch"] == "a"
        P0 = np.c_[uv[:, 0], np.full(len(uv), 0.5), -uv[:, 1]]
        P0[~isa] += [-0.3, 0.06, 0.0]
        info["P"] = P0.astype(np.float32)
        pins = np.flatnonzero(isa)
        mid_b = int(np.flatnonzero(~isa)[np.argmin(np.linalg.norm(uv[~isa] - [0.4, 0.1], axis=1))])
        t0 = time.time()
        out, ys = run_pinned(info, pins, P0[pins], mid_b, frames=600)
        Pd = out["P"].astype(float)
        res[status] = Pd[mid_b, 1] - 0.5
        line = next((l for l in out["out"].splitlines() if l.startswith("trims:")), "(no trims line)")
        print("   %s: %s; the dropped cloth's middle %.1f mm over the square; %s (%.0f s)" % (status, out["ended"], res[status] * 1000, line, time.time() - t0))
    top = 0.0005 + 0.02 + 0.001 + float(sim.evalParm("thickness"))   # skin offset, height, Collision Thickness, the cloth's thickness
    check("Collision (Active): the dropped cloth lies on the trim's top (skin offset + 20 mm + collision thickness + the cloth's, within 2 mm)",
          abs(res["active"] - top) < 0.002, "%.1f mm (top %.1f mm)" % (res["active"] * 1000, top * 1000))
    check("Inactive: no collision, it falls through the trim (to the square, or past it)", res["inactive"] < 0.008, "%.1f mm" % (res["inactive"] * 1000))
    g.destroy()


# ==== 9. GPU: garment measures follow the drape
if "measure3d" in want and os.path.exists(du.AVATAR):
    print("== measure3d: garment measures made before the drape follow it")
    r = gtools.make_chain(workspace=False, fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(r["shape"])
    m1 = gm.add_measure(sim, "straight", [("front", (0.1, 0.3)), ("front", (0.4, 0.3))])
    m2 = gm.add_measure(sim, "surface", [("front", (0.1, 0.4)), ("back", (0.9, 0.4))])
    m3 = gm.add_measure(sim, "circ", [("front", (0.25, 0.3))], vertical=True)
    before = {m["id"]: e["length"] for m, e in gm.measures_now(sim)}
    out_before = {p.attribValue("measureid"): p.attribValue("length") for p in sim.geometry(2).prims()}
    t0 = time.time()
    info, P, hdr, ended = du.solve_until_rest(sim, idle=60, frames=1500)
    print("   drape: %s (%.0f s)" % (ended, time.time() - t0))
    keep_shape(sim, P)
    after = {m["id"]: e for m, e in gm.measures_now(sim)}
    out_after = {}
    for p in sim.geometry(2).prims():
        out_after.setdefault(p.attribValue("measureid"), p.attribValue("length"))
    xa, xb = at_pattern(sim, "front", (0.1, 0.3)), at_pattern(sim, "front", (0.4, 0.3))
    print("   before %s, after %s mm" % ({k: round(v * 1000, 1) for k, v in before.items()}, {k: round(e["length"] * 1000, 1) for k, e in after.items()}))
    check("the third output recomputed after the drape (every measure's length changed with the garment)",
          all(abs(out_after[k] - out_before[k]) > 1e-4 for k in before) and all(abs(out_after[k] - after[k]["length"]) < 1e-6 for k in before))
    check("Straight: the distance of its two cloth points on the draped garment", abs(after[m1["id"]]["length"] - np.linalg.norm(xb - xa)) < 0.005,
          "%.1f vs %.1f mm" % (after[m1["id"]]["length"] * 1000, np.linalg.norm(xb - xa) * 1000))
    sp = after[m2["id"]]
    check("Surface: from the front over the seam to the back, along the cloth (not shorter than the straight line)",
          sp["length"] >= np.linalg.norm(sp["pts"][1] - sp["pts"][0]) - 1e-9 and sp["length"] > 0.05, "%.1f mm" % (sp["length"] * 1000))
    ci = after[m3["id"]]
    skin = gm.circumference(gm.skin_mesh(hou.node(r["body"])), ci["pts"][0], np.array([0.0, 1.0, 0.0]), near=ci["pts"][:1])
    print("   circumference at y %.3f: garment %.1f mm (%.0f mm wide), skin %.1f mm" % (ci["pts"][0][1], ci["length"] * 1000, np.ptp(ci["path"][:, 0]) * 1000,
                                                                          skin["surface"] * 1000 if skin else -1))
    gmesh, _ = gm.garment_mesh(sim.geometry())
    y0 = float(ci["pts"][0][1])
    sv = gmesh.P[:, 1] - y0
    direct = 0.0                                          # the plane's cut of every triangle, summed (no chaining)
    for t_ in gmesh.T:
        v_ = sv[t_]
        if (v_ > 0).all() or (v_ <= 0).all():
            continue
        cut = [gmesh.P[t_[a_]] + v_[a_] / (v_[a_] - v_[b_]) * (gmesh.P[t_[b_]] - gmesh.P[t_[a_]]) for a_, b_ in ((0, 1), (1, 2), (2, 0)) if (v_[a_] > 0) != (v_[b_] > 0)]
        if len(cut) == 2:
            direct += float(np.linalg.norm(cut[1] - cut[0]))
    loops = sum(gm._poly_len(Q_, c_) for Q_, c_ in gm.sections(gmesh, ci["pts"][0], np.array([0.0, 1.0, 0.0])))
    check("... its loops are the plane's cut of the garment's triangles (their summed length, counted triangle by triangle, within 0.1 mm)",
          abs(loops - direct) < 1e-4, "%.2f vs %.2f mm" % (loops * 1000, direct * 1000))
    lo, hi = ci["path"].min(axis=0), ci["path"].max(axis=0)
    inside = skin is not None and (skin["loop"][:, [0, 2]] > lo[[0, 2]]).all() and (skin["loop"][:, [0, 2]] < hi[[0, 2]]).all()
    check("Circumference (Shift: level): the closed level loop round the draped garment, round the body (the skin's loop there inside it, "
          "longer than the skin's; the starter is loose, its gathers counted along the cloth)",
          ci["closed"] and np.ptp(ci["path"][:, 1]) < 1e-6 and inside and ci["length"] > skin["surface"],
          "%.1f mm, skin %.1f mm" % (ci["length"] * 1000, skin["surface"] * 1000 if skin else -1))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()


print("\n%d failed: %s" % (len(failed), ", ".join(failed)) if failed else "\nall passed")
sys.exit(1 if failed else 0)
