"""Headless checks of ladder stage 2 wave 2D-1: buttons, buttonholes and topstitches (garment_trim.py, the pattern
tool's and the 3D tool's trim tools garment_trim_state.py, the cloth solver's buttons in garment_link.py) and the
stage-2 reference shirt (garment_tools.make_chain(garment="shirt")).  docs/md_comparison.md 25. Topstitch and
27. Button, stage-2 rows.

  styles   the three style lists on a Garment Pattern node: the undeletable defaults, Create / Copy / Rename / Reset /
           Delete (users go back to the default) / Delete Unused, values clamped and menus checked, a topstitch preset
           and a value changed after it (Custom), Register Custom OBJ as Button (mm, size from the mesh, 1000 vertices
           at most) and Custom Image as Buttonhole, Apply / Apply New Style, and the resolved styles downstream.
  place    Create Button / Buttonhole on the cloth only (not off it, not in a hole), the properties' ranges, Create
           Buttons along Pattern (even with offsets, repeat by spacing, reversed, grouped, buttonholes across the edge),
           Group Select / Ungroup, Copy / Paste (copies at an interval) / Mirror Paste, Move (fixed ones stay, a
           buttonhole only inside its pattern, a button onto another panel, the fastened partner with it), Align,
           Evenly Divide, Reset 3D Position, 2D Measurement, Delete (a fastening goes with the buttonhole).
  sym      Duplicate as Button / Buttonhole to Symmetric Pattern and Copy to Symmetric Pattern by side names (front_l /
           front_r) and by Linked Editing; a topstitch copied to the symmetric pattern on the mirrored segment.
  fasten   Fasten / Unfasten / toggle, a drag over many paired in order, one button a buttonhole, not on one panel;
           what the solver gets (garment_trim.solver_trim through Garment Sim's _gather): the buttons' weight on the
           points under them, one link a fastened pair with gmax = gmin + thread length, inactive buttons left out.
  stitch   Segment / Free / Seamline Topstitch, consecutive segments, Edit Topstitch (range, length, move, offset,
           flip, style, extend), the thread lines of every kind (straight dashes, double / triple at their spacing,
           zigzag, chain, overlock, pickstitch) at the offset inside the cloth, and garment_trim downstream to
           Garment Sim's input.
  state    the pattern tool's trim tools with made-up events: Button / Buttonhole clicks, Select/Move drag (Shift: the
           fastened partner too), arrow keys, Del, Fasten clicks (again: unfastened), Segment Topstitch (Shift: carried
           on), Free Topstitch, Seamline Topstitch, Edit Topstitch drag and dialog, the menu (Properties, Styles: create,
           edit, make current; along Pattern, Copy / Paste, Duplicate to Symmetric Pattern, Fix, Flip, Layers,
           Measurement), Show / Hide and the drawn geometry; Mirror Paste of a pattern (Ctrl+C, Ctrl+R) with its trim.
  state3d  the 3D tool's trim modes on the starter on the avatar's skin (drape_util.SKIN), never simulated: a button
           and a buttonhole clicked on the garment, fastened by two clicks, a button dragged over the cloth, a segment
           topstitch clicked near an edge, Flip / Activate / Delete of the picked one, Garment Sim's second output.
  weight   (GPU) a cloth square hung from two edges with a 0.5 g and a 50 g button in its middle: the heavy one sags
           it more by far (Button Weight in the points' mass).
  link     (GPU, zero gravity) two squares 3 cm apart and 2 cm aside, a button on one fastened to a buttonhole on the
           other: the buttonhole comes onto the button's line within gmin - gmax (thread length); unfastened they stay.
  attach   the 3D trim (Garment Sim's second output) follows the cloth: moved rigidly with it, buttons on the front
           normal, stitches half a thread above the surface, buttonholes their Z Offset.
  shirt    (GPU) the stage-2 shirt on the reference avatar's skin: its structure (darts, yoke Cut & Sew, folded
           collar, 5 fastened buttons, topstitches), it starts outside the skin, drapes to rest with seams closed
           within 2 mm, edges at most 1.6 x their pattern length, no point inside the body, every fastened button
           within its thread length of its buttonhole, the collar folded over its stand, and the 3D trim on the cloth.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_button_topstitch_shirt.py [section ...]   (exit code 1 when a check fails)"""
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
import garment_internal as gi
import garment_tools as gtools
import garment_shape as gs
import garment_link as gl
import garment_trim as gt
import garment_trim_state as gts
import garment_shape_drag
import garment_pattern_edit
import drape_util as du

SECTIONS = ("styles", "place", "sym", "fasten", "stitch", "state", "state3d", "weight", "link", "attach", "shirt")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


def near(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except ValueError:
        return True
    return False


# ---- made-up viewer, dialogs and events (as tests/test_internals.py, tests/test_fold_bond_fabric.py)
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown = hou.Geometry(), False

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, *args):
        pass

    def show(self, on):
        self.shown = on

    def draw(self, *args):
        pass


class Settings(object):
    def displayOrthoGrid(self):
        return True

    def setDisplayOrthoGrid(self, on):
        pass


class Viewport(object):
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
        self.vp, self.said = Viewport(), []

    def curViewport(self):
        return self.vp

    def flashMessage(self, icon, text, seconds):
        self.said.append(text)

    def setPromptMessage(self, text):
        self.said.append(text)

    def hudInfo(self, **kw):
        pass

    def beginStateUndo(self, label):
        pass

    def endStateUndo(self):
        pass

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
        return 0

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


class RayEvent(object):
    """A mouse event of the 3D tool at a ray (its reason passed beside it, as onMouseEvent's caller does)."""
    def __init__(self, ray):
        self._ray = ray
        self.dev = Device()

    def ray(self):
        return self._ray

    def device(self):
        return self.dev


R = hou.uiEventReason
ui = Hou.ui
garment_pattern_edit.hou = Hou()
garment_shape_drag.hou = Hou()
gts.hou = Hou()                                            # the trim tools' dialogs too
gs._say = lambda node, short, detail=None, warn=False: detail or short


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

    def at(self, x, y):
        self.ev(R.Located, x, y)


def squares(*names, size=0.4, gap=0.2):
    """Panels side by side: name k spans x k (size + gap) .. + size, y 0 .. size.  -> (panels, nextid)."""
    P, n = [], 1
    for k, name in enumerate(names):
        x = k * (size + gap)
        n = gp.add_panel(P, n, [(x, 0), (x + size, 0), (x + size, size), (x, size)], name)
    return P, n


def eid_near(panel, q):
    return gtools._edge_near(panel, q)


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


def ray_at(p, side=1.0):
    return hou.Vector3(*(np.asarray(p) + (0, 0, side))), hou.Vector3(0, 0, -side)


def trim_prims(geo):
    """{trimkind: [prim, ...]} of a trim geometry."""
    out = {}
    for pr in geo.prims():
        out.setdefault(pr.attribValue("trimkind"), []).append(pr)
    return out


def links_now(info, P):
    """[(distance, lateral, along the button's normal x sign, gmin, gmax)] of each fastened pair (garment_trim's
    button_links) in positions P."""
    out = []
    for row in np.asarray(info.get("button_links", np.zeros((0, 16))), dtype=float):
        a, wa, b, wb = row[0:3].astype(int), row[3:6], row[6:9].astype(int), row[9:12]
        xa, xb = wa @ P[a], wb @ P[b]
        n = np.cross(P[a[1]] - P[a[0]], P[a[2]] - P[a[0]])
        n /= np.linalg.norm(n)
        d = xb - xa
        along = float(d @ n) * row[15]
        out.append((float(np.linalg.norm(d)), float(np.linalg.norm(d - n * (d @ n))), along, row[12], row[13]))
    return out


# ==== 1. styles
if "styles" in want:
    print("== styles: the style lists on a Garment Pattern node")
    g = hou.node("/obj").createNode("geo", "trim_styles")
    pat = g.createNode("garment_pattern")
    P_, n_ = squares("a", "b")
    gp.store(pat, P_, n_)
    st = gt.load_styles(pat)
    check("the three lists each start with their undeletable default", [s[0]["name"] for s in (st["button"], st["hole"], st["stitch"])]
          == ["Default Button", "Default Buttonhole", "Default Topstitch"] and raises(gt.delete_style, pat, "button", "Default Button")
          and raises(gt.rename_style, pat, "hole", "Default Buttonhole", "X"))
    b1 = gt.add_style(pat, "button")
    b2 = gt.copy_style(pat, "button", b1)
    gt.set_style(pat, "button", b1, width=0.02, weight=900.0, shape="shank")
    s1 = gt.style_of(gt.load_styles(pat), "button", b1)
    check("Create Additional Style / Copy: new names; values set and clamped (weight 900 g -> 500 g), shape from the menu",
          (b1, b2) == ("Button 1", "Button 1 Copy") and abs(s1["width"] - 0.02) < 1e-12 and s1["weight"] == 500.0 and s1["shape"] == "shank",
          "%s, %s, %s" % (b1, b2, {k: s1[k] for k in ("width", "weight", "shape")}))
    check("... an unknown shape or key is refused", raises(gt.set_style, pat, "button", b1, shape="star") and raises(gt.set_style, pat, "hole", gt.DEFAULT["hole"], weight=3))
    # objects using styles
    c = [n_]
    P_ = gp.load(pat)[0]
    ba = gt.add(P_, c, "button", "a", (0.1, 0.1), style=b1)
    bb = gt.add(P_, c, "button", "a", (0.2, 0.1), style=b2)
    gp.store(pat, P_, c[0])
    new = gt.rename_style(pat, "button", b1, "Big")
    check("Rename: the buttons using it follow", new == "Big" and gt.find(gp.load(pat)[0], "button", ba["bid"])[1]["style"] == "Big")
    n_del = gt.delete_style(pat, "button", "Big")
    check("Delete Style: the buttons using it take the default", n_del == 1 and gt.find(gp.load(pat)[0], "button", ba["bid"])[1]["style"] == gt.DEFAULT["button"]
          and "Big" not in [s["name"] for s in gt.load_styles(pat)["button"]])
    gt.add_style(pat, "button", "Unused")
    gone = gt.delete_unused_styles(pat, "button")
    check("Delete Unused Styles: only the styles no button uses (the default stays)", gone == ["Unused"]
          and [s["name"] for s in gt.load_styles(pat)["button"]] == [gt.DEFAULT["button"], b2], str(gone))
    gt.set_style(pat, "button", b2, width=0.03)
    r = gt.reset_style(pat, "button", b2)
    check("Reset Style: back to the default values, the name kept", r["name"] == b2 and r["width"] == gt.BUTTON_STYLE["width"])
    t1 = gt.add_style(pat, "stitch", "Twin")
    s = gt.set_style(pat, "stitch", t1, preset="double")
    s2 = gt.set_style(pat, "stitch", t1, length=0.005)
    P_ = gp.load(pat)[0]
    tt = gt.add_stitch(P_, c, [eid_near(P_[0], (0.2, 0.0))], style=t1)
    gp.store(pat, P_, c[0])
    refused = raises(gt.delete_style, pat, "stitch", t1)
    gt.edit(pat, "x", lambda P, cc: gt.delete(P, "stitch", [tt["tid"]]))
    check("Delete Topstitch Style only while no topstitch uses it", refused and gt.delete_style(pat, "stitch", t1) == 0
          and t1 not in [x["name"] for x in gt.load_styles(pat)["stitch"]])
    t1 = gt.add_style(pat, "stitch", "Twin")
    check("Topstitch preset Double puts its values (2 lines); a value changed afterwards makes it Custom",
          s["lines"] == 2 and s["preset"] == "double" and s2["preset"] == "custom" and abs(s2["length"] - 0.005) < 1e-12 and s2["lines"] == 2)
    tmp = tempfile.mkdtemp(prefix="velvet_trim_")
    obj = os.path.join(tmp, "toggle.obj")
    with open(obj, "w") as f:                              # a 20 x 4 x 6 mm box (MD: mm, its face up +Y)
        for x in (-10, 10):
            for y in (0, 4):
                for z in (-3, 3):
                    f.write("v %g %g %g\n" % (x, y, z))
        for q in ((1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)):
            f.write("f %d %d %d %d\n" % q)
    big = os.path.join(tmp, "big.obj")
    with open(big, "w") as f:
        f.write("".join("v %d 0 0\n" % k for k in range(1001)) + "f 1 2 3\n")
    reg = gt.register_obj(pat, b2, obj)
    BP, BT, _ = gt.button_mesh(gt.style_of(gt.load_styles(pat), "button", b2))
    check("Register Custom OBJ as Button: the style's shape is the mesh (mm -> m), width and thickness from its size",
          reg["shape"] == "custom" and abs(reg["width"] - 0.02) < 1e-9 and abs(reg["thickness"] - 0.004) < 1e-9 and len(BP) == 8 and len(BT) == 12,
          "%s %.4f %.4f, %d points %d triangles" % (reg["shape"], reg["width"], reg["thickness"], len(BP), len(BT)))
    check("... an OBJ of more than 1000 vertices, a missing file are refused", raises(gt.register_obj, pat, b2, big) and raises(gt.register_obj, pat, b2, obj + "x"))
    png = os.path.join(tmp, "hole.png")
    open(png, "wb").close()
    h1 = gt.add_style(pat, "hole")
    reg = gt.register_image(pat, h1, png)
    check("Register Custom Image as Buttonhole: shape Image with the file; a file that is no image is refused",
          reg["shape"] == "image" and reg["image"].endswith("hole.png") and raises(gt.register_image, pat, h1, obj))
    n_app = gt.apply_style(pat, "button", b2, [bb["bid"]])
    nm = gt.apply_new_style(pat, "button", [ba["bid"]])
    P_ = gp.load(pat)[0]
    check("Apply Style / Apply New Style to the selected buttons", n_app == 1 and gt.find(P_, "button", bb["bid"])[1]["style"] == b2
          and gt.find(P_, "button", ba["bid"])[1]["style"] == nm and nm == "Default Button Copy", nm)
    trim = gt.trim_of_geo(pat.geometry())
    got = trim.get("panels", {}).get("a", {}).get("buttons", [])
    check("Garment Pattern's geometry carries garment_trim: the buttons with their styles resolved (the custom mesh too)",
          len(got) == 2 and {b["style"]["name"] for b in got} == {b2, nm} and any(b["style"]["shape"] == "custom" for b in got))
    g.destroy()


# ==== 2. place
if "place" in want:
    print("== place: buttons and buttonholes on the panels")
    P_, n_ = squares("a", "b")
    hole_shape, n_ = gi.new_shape(P_[0], [(0.25, 0.25), (0.35, 0.25), (0.35, 0.35), (0.25, 0.35)], n_, True, hole=True)
    c = [n_]
    b = gt.add(P_, c, "button", "a", (0.1, 0.1), thread=0.05, angle=270.0, layers=40)
    h = gt.add(P_, c, "hole", "b", (0.7, 0.1), zoff=0.02, bind=1.5)
    check("Create Button / Buttonhole on the cloth; thread length held to 0 - 1 cm, angle to -180..180, layers 1 - 10, Z Offset 0 - 5 mm, Bind 0 - 1",
          b["thread"] == gt.THREAD_MAX and b["angle"] == -90.0 and b["layers"] == 10 and h["zoff"] == 0.005 and h["bind"] == 1.0)
    check("... not off the cloth, not in a hole", raises(gt.add, P_, c, "button", "a", (0.5, 0.1)) and raises(gt.add, P_, c, "button", "a", (0.3, 0.3)))
    bottom = eid_near(P_[0], (0.2, 0.0))
    row = gt.add_along(P_, c, "button", bottom, count=5, start=0.02, end=0.02, inset=0.015)
    xs = [o["pos"][0] for o in row]
    check("Create Buttons along Pattern (even, 5, 2 cm from the ends, 1.5 cm inside): evenly spread, one group",
          np.allclose(xs, [0.02, 0.11, 0.2, 0.29, 0.38]) and all(abs(o["pos"][1] - 0.015) < 1e-9 for o in row) and len({o["group"] for o in row}) == 1,
          str(np.round(xs, 3)))
    rep = gt.add_along(P_, c, "hole", eid_near(P_[1], (0.8, 0.0)), spacing=0.07, start=0.03, end=0.03, inset=0.02, mode="repeat")
    rev = gt.add_along(P_, c, "button", bottom, count=2, start=0.05, end=0.1, inset=0.05, reverse=True)
    check("... Repeat every 7 cm from 3 cm (not past the end offset), buttonholes turned across the edge; Reverse measures from the other end",
          np.allclose([o["pos"][0] for o in rep], [0.63, 0.70, 0.77, 0.84, 0.91]) and all(abs(abs(o["angle"]) - 90) < 1e-9 for o in rep)
          and np.allclose([o["pos"][0] for o in rev], [0.35, 0.1]), "%s %s" % ([round(o["pos"][0], 3) for o in rep], [round(o["pos"][0], 3) for o in rev]))
    ids = [o["bid"] for o in row]
    grp = gt.group_of(P_, "button", ids[2])
    gt.ungroup(P_, "button", ids[:1])
    check("Group Select gives the whole row; Ungroup takes one out", sorted(grp) == sorted(ids) and sorted(gt.group_of(P_, "button", ids[2])) == sorted(ids[1:])
          and gt.group_of(P_, "button", ids[0]) == [ids[0]])
    clip = gt.copy_objects(P_, "button", ids[1:3])
    made = gt.paste(P_, c, clip, "a", (0.15, 0.2), count=3, step=(0.0, 0.03))
    pos = sorted(tuple(np.round(o["pos"], 4)) for o in made)
    check("Copy / Paste: 3 copies of 2 buttons at a 3 cm interval, the clipboard's centre at the pointer",
          len(made) == 6 and pos[0] == (0.105, 0.2) and pos[-1] == (0.195, 0.26), str(pos))
    clip2 = gt.copy_objects(P_, "hole", [rep[0]["hid"], rep[1]["hid"]])
    gt.set_props(P_, "hole", [rep[0]["hid"]], angle=30.0)
    clip2 = gt.copy_objects(P_, "hole", [rep[0]["hid"], rep[1]["hid"]])
    mir = gt.paste(P_, c, clip2, "b", (0.8, 0.2), mirror=True)
    check("Mirror Paste: places mirrored left-right about the centre, angles too (30 -> 150)",
          near(mir[0]["pos"], (0.835, 0.2), 1e-9) and near(mir[1]["pos"], (0.765, 0.2), 1e-9) and abs(mir[0]["angle"] - 150) < 1e-9,
          "%s %s %.1f" % (mir[0]["pos"], mir[1]["pos"], mir[0]["angle"]))
    off = gt.paste(P_, c, clip, "a", (0.39, 0.2))
    check("... a copy that would leave the cloth is left out", len(off) == 1, str(len(off)))
    gt.fasten(P_, b["bid"], h["hid"])
    moved = gt.move(P_, "button", [b["bid"]], 0.02, 0.01, with_partner=True)
    check("Move with the fastened partner (Shift): both moved", moved == [b["bid"]] and near(b["pos"], (0.12, 0.11), 1e-9) and near(h["pos"], (0.72, 0.11), 1e-9))
    gt.set_props(P_, "button", [b["bid"]], fixed=True)
    check("... a fixed button stays", gt.move(P_, "button", [b["bid"]], 0.02, 0.0) == [] and near(b["pos"], (0.12, 0.11), 1e-9))
    gt.set_props(P_, "button", [b["bid"]], fixed=False)
    check("... a buttonhole moved off its pattern is refused", raises(gt.move, P_, "hole", [h["hid"]], -0.3, 0.0) and near(h["pos"], (0.72, 0.11), 1e-9))
    gt.move(P_, "button", [b["bid"]], 0.5, 0.0)
    check("... a button moved onto another panel goes to it", gt.find(P_, "button", b["bid"])[0]["name"] == "b" and near(b["pos"], (0.62, 0.11), 1e-9))
    gt.move(P_, "button", [b["bid"]], -0.5, 0.0)
    a3 = [o["bid"] for o in made[:3]]
    gt.align(P_, "button", a3, "x")
    gt.distribute(P_, "button", ids[1:])
    P_a = {o["bid"]: o["pos"] for _, o in gt.objects(P_, "button")}
    check("Align Vertically: one x; Evenly Divide: even steps between the first and the last",
          len({round(P_a[i][0], 9) for i in a3}) == 1 and np.allclose(np.diff([P_a[i][0] for i in ids[1:]]), 0.09))
    gt.set_props(P_, "button", [b["bid"]], lift=[0.01, 0.0, 0.0])
    gt.reset_3d(P_, "button", [b["bid"]])
    m = gt.measure(P_, "button", b["bid"])
    check("Reset 3D Position clears the 3D move; 2D Measurement: the distances left / right / down / up to the outline",
          b["lift"] == [0.0, 0.0, 0.0] and abs(m["L"][0] - 0.12) < 1e-6 and abs(m["R"][0] - 0.28) < 1e-6 and abs(m["D"][0] - 0.11) < 1e-6,
          str({k: round(v[0], 4) for k, v in m.items()}))
    gt.delete(P_, "hole", [h["hid"]])
    check("Delete a buttonhole: the button fastened to it is unfastened", b["fasten"] is None and gt.find(P_, "hole", h["hid"])[1] is None)


# ==== 3. symmetric patterns
if "sym" in want:
    print("== sym: Duplicate to Symmetric Pattern")
    P_, n_ = [], 1
    n_ = gp.add_panel(P_, n_, [(0, 0), (0.2, 0), (0.2, 0.3), (0, 0.3)], "front_r")
    n_ = gp.add_panel(P_, n_, [(0.3, 0), (0.5, 0), (0.5, 0.3), (0.3, 0.3)], "front_l")
    c = [n_]
    bs = gt.add_along(P_, c, "button", eid_near(P_[0], (0.2, 0.15)), count=3, start=0.05, end=0.05, inset=0.02)
    pairs = gt.duplicate_symmetric(P_, c, "button", [o["bid"] for o in bs], swap=True)
    hs = [h for _, h in pairs]
    check("Duplicate as Buttonhole to Symmetric Pattern (front_r -> front_l by name): mirrored places, angles mirrored",
          all(gt.find(P_, "hole", h["hid"])[0]["name"] == "front_l" for h in hs) and all(near(h["pos"], (0.5 - b["pos"][0], b["pos"][1]), 1e-9)
                                                                                     and abs(abs(h["angle"]) - 180.0) < 1e-6 for b, h in pairs),
          str([(np.round(b["pos"], 3).tolist(), np.round(h["pos"], 3).tolist(), round(h["angle"], 1)) for b, h in pairs]))
    back = gt.duplicate_symmetric(P_, c, "hole", [hs[0]["hid"]], swap=True)
    cp = gt.duplicate_symmetric(P_, c, "button", [bs[0]["bid"]], swap=False)
    check("... a buttonhole gives a button back on the first panel; Copy to Symmetric Pattern keeps the kind",
          near(back[0][1]["pos"], bs[0]["pos"], 1e-9) and "bid" in back[0][1] and "bid" in cp[0][1] and gt.find(P_, "button", cp[0][1]["bid"])[0]["name"] == "front_l")
    t = gt.add_stitch(P_, c, [eid_near(P_[0], (0.2, 0.15))], (0.2, 0.6))
    t2 = gt.symmetric_stitches(P_, c, [t["tid"]])[0]
    base1 = gt.stitch_base(P_[0], P_, t)[0]
    base2 = gt.stitch_base(P_[1], P_, t2)[0]
    ys1, ys2 = sorted(round(q[1], 6) for q in (base1[0], base1[-1])), sorted(round(q[1], 6) for q in (base2[0], base2[-1]))
    check("Copy Topstitch to Symmetric Pattern: on the mirrored segment over the same stretch (its range reversed: the segment runs the other way)",
          gt.find(P_, "stitch", t2["tid"])[0]["name"] == "front_l" and ys1 == ys2 and all(abs(q[0] - 0.3) < 1e-9 for q in base2) and near(t2["range"], (0.4, 0.8), 1e-9),
          "%s %s %s" % (ys1, ys2, t2["range"]))
    # by Linked Editing (symmetric): panels named without sides
    L, nl = squares("p", "q", size=0.3, gap=0.1)
    ok, nl = gp.link(L, "p", "q", gp.SYM, nl)
    c = [nl]
    b = gt.add(L, c, "button", "p", (0.05, 0.1), angle=20.0)
    (_, hq), = gt.duplicate_symmetric(L, c, "button", [b["bid"]])
    qb = gp.bbox([(x[0], x[1]) for x in L[1]["pts"]])
    dx_, dy_ = sorted([hq["pos"][0] - qb[0], qb[2] - hq["pos"][0]]), sorted([hq["pos"][1] - qb[1], qb[3] - hq["pos"][1]])
    check("... by Linked Editing (Symmetric): the mirror image on the linked panel, its angle mirrored",
          ok and gt.find(L, "hole", hq["hid"])[0]["name"] == "q" and np.allclose(dx_, [0.05, 0.25], atol=1e-6) and np.allclose(dy_, [0.1, 0.2], atol=1e-6)
          and min(abs(hq["angle"] - 160.0), abs(hq["angle"] + 20.0)) < 1e-6, "%s %.1f in %s" % (np.round(hq["pos"], 4), hq["angle"], np.round(qb, 3)))


# ==== 4. fasten and what the solver gets
if "fasten" in want:
    print("== fasten: Fasten / Unfasten, the solver's buttons")
    P_, n_ = squares("a", "b")
    c = [n_]
    b1 = gt.add(P_, c, "button", "a", (0.3, 0.1))
    b2 = gt.add(P_, c, "button", "a", (0.3, 0.3))
    h1 = gt.add(P_, c, "hole", "b", (0.65, 0.1))
    h2 = gt.add(P_, c, "hole", "b", (0.65, 0.3))
    ha = gt.add(P_, c, "hole", "a", (0.1, 0.1))
    check("Fasten: a button and a buttonhole of one panel are not fastened", raises(gt.fasten, P_, b1["bid"], ha["hid"]))
    on1 = gt.toggle_fasten(P_, b1["bid"], h1["hid"])
    on2 = gt.toggle_fasten(P_, b1["bid"], h1["hid"])
    check("a click on the pair fastens, the same again unfastens", on1 is True and on2 is False and b1["fasten"] is None)
    got = gt.fasten_many(P_, [b2["bid"], b1["bid"]], [h2["hid"], h1["hid"]])
    check("a drag over many: paired in order along the way they spread", sorted(got) == sorted([(b1["bid"], h1["hid"]), (b2["bid"], h2["hid"])]), str(got))
    gt.fasten(P_, b2["bid"], h1["hid"])
    check("a buttonhole holds one button: fastening another takes it from the first", b2["fasten"] == h1["hid"] and b1["fasten"] is None)
    gt.fasten(P_, b1["bid"], h1["hid"]); gt.fasten(P_, b2["bid"], h2["hid"])
    g, pat, sew, mesh, sim = chain("trim_fasten")
    gp.store(pat, P_, c[0])
    gt.add_style(pat, "button", "Heavy"); gt.set_style(pat, "button", "Heavy", weight=20.0)
    gt.edit(pat, "style", lambda P, cc: gt.set_props(P, "button", [b2["bid"]], style="Heavy", thread=0.004))
    sew.parm("edgelen").set(0.02)
    info = info_of(sim)
    madd = info.get("point_mass_add", np.zeros(0))
    links = np.asarray(info.get("button_links", np.zeros((0, 16))))
    check("the solver's buttons: their weight on the cloth (1 g + 20 g), one link a fastened pair, gmax = gmin + thread length",
          abs(float(madd.sum()) - 0.021) < 1e-6 and len(links) == 2 and np.allclose(sorted(links[:, 13] - links[:, 12]), [0.001, 0.004], atol=1e-7)
          and (links[:, 12] > 0).all() and np.allclose(links[:, 14], gt.BUTTON_K),
          "%.4f kg, %d links, slack %s" % (madd.sum(), len(links), np.round(links[:, 13] - links[:, 12], 4)))
    uvp = info["uv"][:, :2]
    heavy = np.linalg.norm(uvp - [0.3, 0.3], axis=1) < 0.025
    check("... the 20 g on the points under the button (within its radius, or its triangle's at 2 cm spacing), on panel a", abs(float(madd[heavy].sum()) - 0.020) < 1e-6
          and set(info["patch"][madd > 0]) == {"a"}, "%.5f kg on %d points" % (madd[heavy].sum(), heavy.sum()))
    gt.edit(pat, "inactive", lambda P, cc: gt.set_props(P, "button", [b2["bid"]], active=False))
    info = info_of(sim)
    check("... a deactivated button: no weight, no link", abs(float(info.get("point_mass_add", np.zeros(1)).sum()) - 0.001) < 1e-6
          and len(info.get("button_links", ())) == 1)
    g.destroy()


# ==== 5. topstitches
if "stitch" in want:
    print("== stitch: topstitches and their thread lines")
    g, pat, sew, mesh, sim = chain("trim_stitch")
    P_, n_ = squares("a", "b")
    line, n_ = gi.new_shape(P_[0], [(0.1, 0.1), (0.3, 0.3)], n_, False)
    gp.store(pat, P_, n_)
    gp.add_seams(sew, [(eid_near(P_[0], (0.4, 0.2)), eid_near(P_[1], (0.6, 0.2)), 1, "a", "b")])
    sew.parm("edgelen").set(0.02)
    P_ = gp.load(pat)[0]
    c = [n_]
    bottom, right = eid_near(P_[0], (0.2, 0.0)), eid_near(P_[0], (0.4, 0.2))
    seg = gt.add_stitch(P_, c, [bottom])
    two = gt.add_stitch(P_, c, gt.outline_chain(P_[0], bottom, right))
    check("Segment Topstitch on one segment; consecutive segments in one; segments that do not follow are refused",
          seg["edges"] == [bottom] and two["edges"] == [bottom, right] and raises(gt.add_stitch, P_, c, [right, bottom]))
    st = gt.load_styles(pat)
    lines = gt.stitch_lines(P_, P_[0], seg, st)
    base = np.array(gt.stitch_base(P_[0], P_, seg)[0])
    pts = np.array([q for l in lines for q in l])
    S = gt.STITCH_STYLE
    check("Default Topstitch: dashes of Stitch Length with Space between them, Offset inside the cloth",
          abs(len(lines) - 0.4 / (S["length"] + S["space"])) <= 1 and np.allclose(pts[:, 1], S["offset"]) and all(abs(math.dist(l[0], l[-1]) - S["length"]) < 1e-9 for l in lines[:-1]),
          "%d dashes at y %.4f" % (len(lines), pts[:, 1].mean()))
    def lines_of(**values):
        s = dict(gt.STITCH_STYLE, **values)
        return gt.thread_lines([(0.0, 0.0), (0.4, 0.0)], 1.0, s)
    dbl = lines_of(**dict(gt.STITCH_PRESETS["double"], offset=0.004))
    tri = lines_of(**dict(gt.STITCH_PRESETS["triple"], offset=0.004))
    zz = lines_of(**gt.STITCH_PRESETS["zigzag"])
    ch = lines_of(**gt.STITCH_PRESETS["chain"])
    ov = lines_of(**gt.STITCH_PRESETS["overlock"])
    pk = lines_of(**gt.STITCH_PRESETS["pickstitch"])
    ys = lambda ls: sorted({round(float(q[1]), 6) for l in ls for q in l})
    zy = ys(zz)
    check("Double / Triple: lines at Offset + k Spacing; Zigzag between +-Width/2; Chain loops; Overlock from the line to Width inward; Pickstitch short stitches far apart",
          ys(dbl) == [0.004, 0.01] and ys(tri) == [0.004, 0.009, 0.014] and abs(zy[0] - (0.005 - 0.0015)) < 1e-9 and abs(zy[-1] - (0.005 + 0.0015)) < 1e-9
          and len(ch) > 50 and all(len(l) == 9 for l in ch) and abs(min(ys(ov)) - 0.0) < 1e-9 and abs(max(ys(ov)) - 0.004) < 1e-9 and len(pk) == math.ceil(0.4 / (0.0008 + 0.006)),
          "%s %s zigzag %s..%s chain %d overlock %s..%s pick %d" % (ys(dbl), ys(tri), zy[0], zy[-1], len(ch), min(ys(ov)), max(ys(ov)), len(pk)))
    gt.edit_stitch(P_, seg["tid"], rng=(0.1, 0.5))
    r1 = list(seg["range"])
    gt.edit_stitch(P_, seg["tid"], length=0.08)
    r2 = list(seg["range"])
    gt.edit_stitch(P_, seg["tid"], move=0.4)
    r3 = list(seg["range"])
    gt.edit_stitch(P_, seg["tid"], offset=0.01, flip=True, style="Default Topstitch", extend=True)
    ext = gt.stitch_base(P_[0], P_, seg)[0]
    check("Edit Topstitch: range, length from its start, moved along (held inside the segment), offset, flip, Extend (over all of the segment)",
          near(r1, (0.1, 0.5), 1e-6) and near(r2, (0.1, 0.3), 1e-6) and near(r3, (0.8, 1.0), 1e-6) and seg["offset"] == 0.01 and seg["flip"] and abs(math.dist(ext[0], ext[-1]) - 0.4) < 1e-6,
          "%s %s %s" % (r1, r2, r3))
    il = gt.add_stitch(P_, c, [line["pts"][0][3]], offset=0.003)
    ilf = gt.add_stitch(P_, c, [line["pts"][0][3]], offset=0.003, flip=True)
    a_ = np.array(gt.stitch_lines(P_, P_[0], il, st)[0][0]); f_ = np.array(gt.stitch_lines(P_, P_[0], ilf, st)[0][0])
    sd = lambda q: (0.2 * (q[1] - 0.1) - 0.2 * (q[0] - 0.1)) / math.hypot(0.2, 0.2)
    check("on an internal line: Offset to its left, Flip to its right", abs(sd(a_) - 0.003) < 1e-9 and abs(sd(f_) + 0.003) < 1e-9, "%.4f %.4f" % (sd(a_), sd(f_)))
    gp.store(pat, P_, c[0])
    sa, sb = gt.node_seamline_stitch(pat, sew, 0)
    P_ = gp.load(pat)[0]
    check("Seamline Topstitch: one on each side of the seam, each the other's pair", sa["pair"] == sb["tid"] and sb["pair"] == sa["tid"]
          and gt.find(P_, "stitch", sa["tid"])[0]["name"] == "a" and gt.find(P_, "stitch", sb["tid"])[0]["name"] == "b")
    trim = gt.trim_of_geo(sim.node("start_from_last").geometry())
    n_st = {k: len(e.get("stitches", ())) for k, e in trim.get("panels", {}).items()}
    check("garment_trim reaches Garment Sim's input: every topstitch's thread lines", n_st == {"a": 5, "b": 1}, str(n_st))
    gt.delete(P_, "stitch", [sa["tid"]])
    check("Delete one side of a seamline topstitch: the other forgets its pair", gt.find(P_, "stitch", sb["tid"])[1]["pair"] is None)
    g.destroy()


# ==== 6. the pattern tool
if "state" in want:
    print("== state: the pattern tool's trim tools")
    g, pat, sew, mesh, sim = chain("trim_state")
    viewer = Viewer()
    state = garment_pattern_edit.State(garment_pattern_edit.NAME, viewer)
    P_, n_ = squares("a", "b")
    gp.store(pat, P_, n_)
    gp.add_seams(sew, [(2, 8, 1, "a", "b")])               # a's right side to b's left side
    state.onEnter({"node": pat})
    m = Driver(state)
    tools = [t[0] for t in garment_pattern_edit.TOOLS]
    check("the trim tools are in the pattern tool's tool list", all(t in tools for t in gts.TRIM_TOOLS))

    def objs(kind):
        return [(p["name"], o) for p, o in gt.objects(gp.load(pat)[0], kind)]
    state._tool("button")
    m.click(0.1, 0.1)
    m.click(0.5, 0.1)
    state._tool("buttonhole")
    m.click(0.7, 0.1)
    B, H = objs("button"), objs("hole")
    check("Button / Buttonhole: a click on a panel's cloth places one; between the panels nothing",
          len(B) == 1 and B[0][0] == "a" and near(B[0][1]["pos"], (0.1, 0.1)) and len(H) == 1 and H[0][0] == "b", str(B))
    bid, hid = B[0][1]["bid"], H[0][1]["hid"]
    state._tool("fasten")
    m.click(0.1, 0.1); m.click(0.7, 0.1)
    f1 = objs("button")[0][1]["fasten"]
    m.click(0.1, 0.1); m.click(0.7, 0.1)
    f2 = objs("button")[0][1]["fasten"]
    m.click(0.7, 0.1); m.click(0.1, 0.1)
    check("Fasten Button: a button then a buttonhole fastens, again unfastens, the other way round fastens again",
          f1 == hid and f2 is None and objs("button")[0][1]["fasten"] == hid)
    state._tool("bselect")
    m.drag((0.1, 0.1), (0.15, 0.12))
    p1, ph1 = objs("button")[0][1]["pos"], objs("hole")[0][1]["pos"]
    m.drag((0.15, 0.12), (0.15, 0.15), shift=True)
    p2, ph2 = objs("button")[0][1]["pos"], objs("hole")[0][1]["pos"]
    check("Select/Move Button: a drag moves the button; Shift: its fastened buttonhole with it",
          near(p1, (0.15, 0.12)) and near(ph1, (0.7, 0.1)) and near(p2, (0.15, 0.15)) and near(ph2, (0.7, 0.13)), "%s %s %s %s" % (p1, ph1, p2, ph2))
    m.click(0.15, 0.15)
    m.key("rightarrow")
    step = pat.evalParm("arrowstep")
    check("the arrow keys move the selected button by Arrow Key Step", near(objs("button")[0][1]["pos"], (0.15 + step, 0.15)))
    # Properties dialog
    ui.answers = [lambda shown: (0, ("30", "5", "0", shown[3], "3", "1", "1", "0", "1 2 3"))]
    m.menu("trimprops")
    o = objs("button")[0][1]
    check("Button Properties: angle, thread length, collision, layers, flip, 3D offset",
          o["angle"] == 30.0 and abs(o["thread"] - 0.005) < 1e-12 and not o["collide"] and o["layers"] == 3 and o["flip"] and np.allclose(o["lift"], (0.001, 0.002, 0.003)))
    # styles through the menu: create, edit, make current
    ui.answers = [[0], [0], [gts.STYLE_ACTIONS.index("Create Additional Style")]]
    made = state.trim_menu("trimstyles")
    keys = [k for k in gt.STYLE["button"] if k not in ("mesh", "obj", "image")]

    def edit_answer(shown):
        v = list(shown)
        v[keys.index("shape")], v[keys.index("width")], v[keys.index("weight")] = "2hole", "20", "25"
        return 0, tuple(v)
    ui.answers = [[0], [1], [gts.STYLE_ACTIONS.index("Edit...")], edit_answer]
    state.trim_menu("trimstyles")
    s1 = gt.style_of(gt.load_styles(pat), "button", "Button 1")
    state.style_dialog(kind="button", name="Button 1", action="Make Current")
    state._tool("button")
    m.click(0.3, 0.3)
    nb = [o for _, o in objs("button") if o["bid"] != bid]
    check("Styles...: Create Additional Style, Edit... (shape 2-hole, 20 mm, 25 g), Make Current: the next button takes it",
          made == "Button 1" and s1["shape"] == "2hole" and abs(s1["width"] - 0.02) < 1e-9 and s1["weight"] == 25.0 and len(nb) == 1 and nb[0]["style"] == "Button 1",
          "%s %s" % (made, {k: s1[k] for k in ("shape", "width", "weight")}))
    # Create Buttons along Pattern on a selected segment
    state.sel_edges = {1}
    ui.answers = [(0, ("3", "0", "20", "20", "15", "even", "0"))]
    state._tool("bselect")
    out = state.trim_menu("trimalong")
    check("Create Buttons along Pattern... on the selected segment: 3 evenly from 2 cm to 2 cm before its end, 1.5 cm in",
          out is not None and np.allclose(sorted(o["pos"][0] for o in out), [0.02, 0.2, 0.38]) and all(abs(o["pos"][1] - 0.015) < 1e-9 for o in out)
          and all(o["style"] == "Button 1" for o in out))
    state.sel_edges = set()
    # Copy / Paste with the keys at the pointer, Mirror Paste
    m.click(0.02, 0.015)
    m.key("ctrl+c")
    m.at(0.2, 0.25)
    ui.answers = [(0, ("2", "0", "-30"))]
    m.key("ctrl+v")
    nb2 = len(objs("button"))
    m.at(0.3, 0.35)
    m.key("ctrl+r")
    check("Ctrl+C / Ctrl+V at the pointer (2 copies, 3 cm apart), Ctrl+R Mirror Paste", nb2 == 7 and len(objs("button")) == 8
          and any(near(o["pos"], (0.2, 0.25)) for _, o in objs("button")) and any(near(o["pos"], (0.2, 0.22)) for _, o in objs("button")), str(nb2))
    # Fix, Flip, Layers, Measurement on a selection; Delete
    m.click(0.2, 0.25)
    m.menu("trimfix")
    sel = list(state.trim_sel["button"])[0]
    ui.answers = [(0, ("4",))]
    m.menu("trimlayers")
    m.menu("trimmeas")
    o = gt.find(gp.load(pat)[0], "button", sel)[1]
    geos = state._trim_geos()
    check("Fix, Sewing Layer Count, 2D Measurement on the selected button (measure lines drawn)", o["fixed"] and o["layers"] == 4 and o["meas"]
          and len(geos["trimmeas"].prims()) == 4 and len(state._trim_labels()) == 4)
    m.drag((0.2, 0.25), (0.25, 0.25))
    check("... a fixed button does not move", near(gt.find(gp.load(pat)[0], "button", sel)[1]["pos"], (0.2, 0.25)))
    m.key("del")
    check("Del deletes the selected button", gt.find(gp.load(pat)[0], "button", sel)[1] is None and len(objs("button")) == 7)
    # drawn geometry and Show / Hide
    geos = state._trim_geos()
    nbut = len(geos["trimbutton"].prims())
    pat.parm("showbuttons").set(0)
    geos2 = state._trim_geos()
    pat.parm("showbuttons").set(1)
    check("the 2D drawing: the buttons (rim and holes), the buttonhole, the fastening line; Show Button off hides the buttons",
          nbut >= 7 and len(geos["trimhole"].prims()) == 2 and len(geos["trimfastened"].prims()) == 1 and len(geos2["trimbutton"].prims()) == 0, str(nbut))
    # topstitches
    state._tool("stitch")
    m.click(0.2, 0.0)
    m.click(0.4, 0.2, shift=True)
    T = objs("stitch")
    check("Segment Topstitch: a click on a segment, Shift+click the next carries it on", len(T) == 1 and T[0][1]["edges"] == [1, 2], str(T and T[0][1]["edges"]))
    state._tool("freestitch")
    m.click(0.3, 0.4); m.click(0.1, 0.4)
    T = objs("stitch")
    fr = T[-1][1]
    check("Free Topstitch: two clicks on a segment: the stretch between", len(T) == 2 and fr["edges"] == [3] and near(fr["range"], (0.25, 0.75), 1e-6), str(fr["range"]))
    state._tool("seamstitch")
    m.click(0.4, 0.2)
    T = objs("stitch")
    check("Seamline Topstitch: a click on the sewn segment: both sides", len(T) == 4 and {T[2][0], T[3][0]} == {"a", "b"} and T[2][1]["pair"] == T[3][1]["tid"])
    state._tool("editstitch")
    m.drag((0.2, 0.4), (0.15, 0.4))
    fr = gt.find(gp.load(pat)[0], "stitch", fr["tid"])[1]
    check("Edit Topstitch: a drag along it moves it", near(fr["range"], (0.375, 0.875), 1e-6), str(fr["range"]))
    ui.answers = [(0, ("10", "60", "", "3", "1", "Default Topstitch", "0"))]
    m.menu("stitchedit")
    fr = gt.find(gp.load(pat)[0], "stitch", fr["tid"])[1]
    check("Edit Topstitch...: start / end, offset, flip", near(fr["range"], (0.1, 0.6), 1e-6) and abs(fr["offset"] - 0.003) < 1e-12 and fr["flip"])
    m.key("del")
    check("Del deletes the selected topstitch", gt.find(gp.load(pat)[0], "stitch", fr["tid"])[1] is None)
    # Duplicate as Buttonhole to Symmetric Pattern after Linked Editing
    P_ = gp.load(pat)[0]
    ok, nx = gp.link(P_, "a", "b", gp.SYM, state.nextid)
    gp.store(pat, P_, nx)
    state._load()
    state._tool("bselect")
    m.click(0.38, 0.015)
    pick = sorted(state.trim_sel["button"])
    m.menu("trimsym")
    Hs = objs("hole")
    Tm = gt.sym_map(gp.load(pat)[0], "a")[1]
    want_pos = gp.apply(Tm, gt.find(gp.load(pat)[0], "button", pick[0])[1]["pos"]) if pick else None
    check("Duplicate as Buttonhole to Symmetric Pattern (menu): a buttonhole at the mirror image on the linked panel",
          ok and len(pick) == 1 and len(Hs) == 2 and any(near(o["pos"], want_pos, 1e-6) and p_ == "b" for p_, o in Hs), "%s, want %s" % ([o["pos"] for _, o in Hs], want_pos))
    # Mirror Paste of a pattern (Ctrl+C, Ctrl+R at the pointer): its buttons, buttonholes and topstitches go with it
    state._tool("move")
    state.sel_panels = {0}
    m.key("ctrl+c")
    m.at(0.2, 0.8)
    m.key("ctrl+r")
    P_ = gp.load(pat)[0]
    src, cp = P_[0], P_[-1]
    ids_all = [q[3] for p in P_ for q in gp.all_points(p)] + [o[gt.ID[k]] for k in gt.KINDS for _, o in gt.objects(P_, k)]
    mir = sorted((round(0.4 - o["pos"][0], 6), round(o["pos"][1] + 0.6, 6)) for o in src.get("buttons") or ())
    got = sorted((round(o["pos"][0], 6), round(o["pos"][1], 6)) for o in cp.get("buttons") or ())
    lens = [round(gt._length(gt.stitch_base(src, P_, t)[0]), 6) for t in src.get("stitches") or ()]
    lens2 = [round(gt._length(gt.stitch_base(cp, P_, t)[0]), 6) for t in cp.get("stitches") or ()]
    check("Mirror Paste (Ctrl+C, Ctrl+R in the pattern tool): a mirrored copy at the pointer with its buttons mirrored and its topstitches on the copied segments, all ids new",
          len(P_) == 3 and cp["name"] not in ("a", "b") and got == mir and len(got) > 0 and sorted(lens) == sorted(lens2) and len(lens) > 0
          and len(ids_all) == len(set(ids_all)) and all(o["fasten"] is None for o in cp.get("buttons") or ()), "%s %s %s" % (cp["name"], got[:2], lens2))
    g.destroy()


# ==== 7. the 3D tool
if "state3d" in want and os.path.exists(du.AVATAR):
    print("== state3d: the 3D tool's trim modes on the starter on the avatar")
    r = gtools.make_chain(workspace=False, fbx=du.AVATAR, skin=du.SKIN)
    pat, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["shape"])
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})

    def ev3(mode_reason, p, side=1.0):
        st.acted = 0.0
        return st._mode3d_event(RayEvent(ray_at(p, side)), mode_reason)
    st.set_mode3d("button3d")
    ev3(R.Picked, at_pattern(sim, "front", (0.25, 0.3)))
    st.set_mode3d("hole3d")
    ev3(R.Picked, at_pattern(sim, "back", (0.95, 0.3)), -1.0)
    P_ = gp.load(pat)[0]
    B, H = gt.objects(P_, "button"), gt.objects(P_, "hole")
    check("Button / Buttonhole (click on garment): made at the pattern place of the hit",
          len(B) == 1 and B[0][0]["name"] == "front" and math.dist(B[0][1]["pos"], (0.25, 0.3)) < 0.02 and len(H) == 1 and H[0][0]["name"] == "back"
          and math.dist(H[0][1]["pos"], (0.95, 0.3)) < 0.02, "%s %s" % (B and B[0][1]["pos"], H and H[0][1]["pos"]))
    bid, hid = B[0][1]["bid"], H[0][1]["hid"]
    st.set_mode3d("fasten3d")
    ev3(R.Picked, at_pattern(sim, "front", B[0][1]["pos"]))
    ev3(R.Picked, at_pattern(sim, "back", H[0][1]["pos"]), -1.0)
    check("Fasten (3D): a click on the button, then on the buttonhole", gt.find(gp.load(pat)[0], "button", bid)[1]["fasten"] == hid)
    st.set_mode3d("movebutton3d")
    ev3(R.Start, at_pattern(sim, "front", B[0][1]["pos"]))
    ev3(R.Active, at_pattern(sim, "front", (0.28, 0.33)))
    ev3(R.Changed, at_pattern(sim, "front", (0.3, 0.35)))
    pos = gt.find(gp.load(pat)[0], "button", bid)[1]["pos"]
    check("Move Button (3D): pressed on the button, released over the cloth: it goes there", math.dist(pos, (0.3, 0.35)) < 0.02, str(np.round(pos, 3)))
    st.set_mode3d("stitch3d")
    ev3(R.Picked, at_pattern(sim, "front", (0.24, 0.0)))
    T = gt.objects(gp.load(pat)[0], "stitch")
    check("Segment Topstitch (3D): a click near the hem: a topstitch along it", len(T) == 1 and T[0][0]["name"] == "front"
          and T[0][1]["edges"] == [eid_near(T[0][0], (0.25, 0.0))])
    st.set_mode3d(None)
    st.trim3d_picked = ("button", bid)
    st.trim_action3d("trimflip3d")
    st.trim_action3d("trimactive3d")
    o = gt.find(gp.load(pat)[0], "button", bid)[1]
    check("Flip / Activate of the picked button", o["flip"] and not o["active"])
    trim3d = trim_prims(sim.geometry(1))
    check("Garment Sim's second output: the button, the buttonhole and the topstitch on the garment",
          {"button", "hole", "stitch", "thread"} <= set(trim3d), str({k: len(v) for k, v in trim3d.items()}))
    sim.parm("showstitches").set(0)
    off = trim_prims(sim.geometry(1))
    sim.parm("showstitches").set(1)
    check("... Show Topstitch off hides the topstitch", "stitch" not in off and "button" in off)
    st.trim_action3d("trimdelete3d")
    check("Delete of the picked button", gt.find(gp.load(pat)[0], "button", bid)[1] is None)
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()


def run_pinned(info, pins, targets, watch, frames=900):
    """du.run with the points `pins` held at `targets` (kinematic, from the solver's first frame; a grabbed cloth is
    never "at rest" for the solver) and the height of point `watch` every 30 frames.  -> (du.run's result, heights)."""
    seen = []

    def on_line(line, prefix, ctl):
        ctl[1] += 1                                        # heartbeat
        if line.startswith("solver ready"):
            _, tgt, _ = gl.control(prefix)
            gl.send(ctl, tgt, pins, targets, np.ones(len(pins)))
        elif line.startswith("generation"):
            seen.append(float(np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3)[watch, 1]))
    return du.run(info, idle=60, on_line=on_line, frames=frames, every=30), seen


# ==== 8. GPU: Button Weight
if "weight" in want:
    print("== weight: a square hung from two edges, a 0.5 g and a 50 g button in its middle")
    g, pat, sew, mesh, sim = chain("trim_weight")
    for k_, v in (("ground", 0), ("avatarcollide", 0), ("airdamping", 1.0)):
        sim.parm(k_).set(v)
    P_, n_ = squares("sq", size=0.3)
    c = [n_]
    b = gt.add(P_, c, "button", "sq", (0.15, 0.15), style="Load")
    gp.store(pat, P_, c[0])
    gt.add_style(pat, "button", "Load")
    sew.parm("edgelen").set(0.02)
    res = {}
    for grams in (0.5, 50.0):
        gt.set_style(pat, "button", "Load", weight=grams)
        info = info_of(sim)
        uv = info["uv"][:, :2].astype(float)
        P0 = np.c_[uv[:, 0], np.full(len(uv), 0.5), -uv[:, 1]]      # lying level at 0.5 m
        info["P"] = P0.astype(np.float32)
        pins = np.flatnonzero((uv[:, 0] < 1e-6) | (uv[:, 0] > 0.3 - 1e-6))
        tg = P0[pins] + np.where(uv[pins, :1] < 0.15, 0.03, -0.03) * np.array([1.0, 0.0, 0.0])   # the edges 24 cm apart: it hangs
        t0 = time.time()
        mid = int(np.argmin(np.linalg.norm(uv - [0.15, 0.15], axis=1)))
        out, ys = run_pinned(info, pins, tg, mid)
        Pd = out["P"].astype(float)
        settled = len(ys) >= 3 and abs(ys[-1] - ys[-3]) < 0.0005       # the last 60 frames
        res[grams] = (0.5 - Pd[mid, 1], settled, float(info["point_mass_add"].sum()))
        line = next((l for l in out["out"].splitlines() if l.startswith("buttons:")), "")
        print("   %g g: %s; middle %.1f mm under the edges (%s mm over the last 60 frames); %s (%.0f s)" % (
            grams, out["ended"], res[grams][0] * 1000, np.round((np.array(ys[-3:]) - 0.5) * 1000, 2).tolist(), line, time.time() - t0))
    check("Button Weight reaches the solver (the points under the button carry it)", abs(res[0.5][2] - 0.0005) < 1e-7 and abs(res[50.0][2] - 0.05) < 1e-6)
    check("the 50 g button sags the cloth visibly more than the 0.5 g one (1 cm or more deeper), both settled (moved under 0.5 mm in their last 60 frames)",
          res[50.0][0] > res[0.5][0] + 0.01 and res[50.0][1] and res[0.5][1],
          "%.1f mm vs %.1f mm" % (res[50.0][0] * 1000, res[0.5][0] * 1000))
    g.destroy()


# ==== 9. GPU: a fastened button holds its buttonhole
if "link" in want:
    print("== link: two squares 3 cm apart, zero gravity, a button fastened to a buttonhole")
    g, pat, sew, mesh, sim = chain("trim_link")
    for k_, v in (("gravity", 0.0), ("ground", 0), ("avatarcollide", 0), ("airdamping", 1.0)):
        sim.parm(k_).set(v)
    P_, n_ = squares("a", "b", size=0.1, gap=0.1)
    c = [n_]
    b = gt.add(P_, c, "button", "a", (0.05, 0.05), thread=0.003)
    h = gt.add(P_, c, "hole", "b", (0.25, 0.05))
    gp.store(pat, P_, c[0])
    sew.parm("edgelen").set(0.01)
    res, linked = {}, None
    for fastened in (True, False):
        gt.edit(pat, "f", (lambda P, cc: gt.fasten(P, b["bid"], h["hid"])) if fastened else (lambda P, cc: gt.unfasten(P, b["bid"])))
        info = info_of(sim)
        linked = linked or info                             # the pair measured on the same points unfastened
        uv = info["uv"][:, :2].astype(float)
        P0 = np.c_[uv[:, 0], uv[:, 1], np.zeros(len(uv))]
        fn = gt.front_normals(P0, uv, info["tris"], info["patch"])
        side = 1.0 if fn[info["patch"] == "a", 2].mean() > 0 else -1.0
        P0[info["patch"] == "b"] += [-0.2 + 0.02, 0.0, 0.03 * side]   # b in front of a, its buttonhole 2 cm aside of the button
        info["P"] = P0.astype(np.float32)
        out = du.run(info, idle=60, frames=900)
        Pd = out["P"].astype(float)
        res[fastened] = (links_now(linked, Pd), out["ended"], len(info.get("button_links", ())))
        print("   %s (%d links): %s; start %s; end %s" % ("fastened" if fastened else "unfastened", res[fastened][2], out["ended"],
                                                       np.round(links_now(linked, P0), 4).tolist(), np.round(res[fastened][0], 4).tolist()))
    d, lat, along, gmin, gmax = res[True][0][0]
    check("Fasten: the buttonhole comes onto the button's line on its front, within gmin - gmax (thread 3 mm) + 1 mm, at rest",
          gmin - 0.001 <= d <= gmax + 0.001 and lat < 0.0015 and along > 0 and "(at rest)" in res[True][1],
          "distance %.2f mm (gmin %.2f, gmax %.2f), %.2f mm aside" % (d * 1000, gmin * 1000, gmax * 1000, lat * 1000))
    d2 = res[False][0][0][0]
    check("... unfastened (no link) they stay apart", d2 > 0.03 and res[False][2] == 0, "%.1f mm" % (d2 * 1000))
    g.destroy()


# ==== 10. the 3D trim follows the cloth
if "attach" in want:
    print("== attach: Garment Sim's second output follows the cloth")
    g, pat, sew, mesh, sim = chain("trim_attach")
    P_, n_ = squares("a", "b", size=0.2, gap=0.1)
    c = [n_]
    b = gt.add(P_, c, "button", "a", (0.1, 0.1), angle=30.0)
    h = gt.add(P_, c, "hole", "b", (0.4, 0.1), zoff=0.001)
    t = gt.add_stitch(P_, c, [eid_near(P_[0], (0.1, 0.0))])
    gt.fasten(P_, b["bid"], h["hid"])
    gp.store(pat, P_, c[0])
    sew.parm("edgelen").set(0.02)
    info = info_of(sim)
    P0 = info["P"].astype(float)
    uv, tris, patch = info["uv"][:, :2].astype(float), info["tris"], info["patch"]
    trim = gt.trim_of_geo(sim.node("start_from_last").geometry())
    a0 = gt.build3d(P0, uv, patch, tris, trim)
    ang = math.radians(35)
    Rm = np.array([[math.cos(ang), 0, math.sin(ang)], [0, 1, 0], [-math.sin(ang), 0, math.cos(ang)]])
    tr = np.array([0.3, -0.2, 0.5])
    P1 = P0 @ Rm.T + tr
    a1 = gt.build3d(P1, uv, patch, tris, trim)
    e_b = np.linalg.norm(a1["buttons"][b["bid"]]["origin"] - (a0["buttons"][b["bid"]]["origin"] @ Rm.T + tr))
    e_n = np.linalg.norm(a1["buttons"][b["bid"]]["normal"] - a0["buttons"][b["bid"]]["normal"] @ Rm.T)
    e_s = np.abs(a1["stitches"][t["tid"]][0] - (a0["stitches"][t["tid"]][0] @ Rm.T + tr)).max()
    e_h = np.abs(a1["holes"][h["hid"]]["points"] - (a0["holes"][h["hid"]]["points"] @ Rm.T + tr)).max()
    check("the button, its frame, the buttonhole and the topstitch move with the cloth (a rigid move of the garment)",
          max(e_b, e_n, e_s, e_h) < 1e-6, "%.2g %.2g %.2g %.2g" % (e_b, e_n, e_s, e_h))
    sp, ss = a0["stitches"][t["tid"]]
    hp = a0["holes"][h["hid"]]
    st_ = gt.style_of(gt.load_styles(pat), "stitch", gt.DEFAULT["stitch"])
    bi = a0["buttons"][b["bid"]]
    check("topstitch half a thread above the cloth, buttonhole Z Offset above it, the fastened button on top of the buttonhole",
          np.allclose(np.linalg.norm(sp - ss, axis=1), st_["thickness"] / 2 + 0.0001) and np.allclose(np.linalg.norm(hp["points"] - hp["surface"], axis=1), 0.001)
          and float((hp["bind"] - bi["attach"]) @ bi["normal"]) < bi["lift"])
    gs._put(sim, "kept", np.arange(len(P1), dtype=np.int32), P1.astype(np.float32), "test: moved")
    geo = sim.geometry(1)
    pts = np.array([p.position() for p in geo.points()])
    built = np.array([p.position() for p in a1["geo"].points()])
    check("Garment Sim's second output (trim_3d) on the kept shape: the 3D trim of the moved cloth",
          len(pts) == len(built) and len(pts) > 0 and np.abs(pts - built).max() < 1e-5, "%d points" % len(pts))
    g.destroy()


# ==== 11. GPU: the stage-2 shirt on the avatar
if "shirt" in want and os.path.exists(du.AVATAR):
    print("== shirt: the stage-2 reference shirt on the avatar's skin")
    t0 = time.time()
    r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
    pat, sew, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"])
    P_ = gp.load(pat)[0]
    names = sorted(p["name"] for p in P_)
    byname = {p["name"]: p for p in P_}
    B, H, T = gt.objects(P_, "button"), gt.objects(P_, "hole"), gt.objects(P_, "stitch")
    fold = next((s for s in byname["collar"].get("internals") or () if s.get("fold")), None)
    darts = sum(1 for p in P_ for s in p.get("internals") or () if s.get("dart") or s.get("kind") == "dart")
    print("   panels %s, %d seams, %d buttons, %d buttonholes, %d topstitches, collar fold %s" % (names, len(gp.seam_rows(sew)), len(B), len(H), len(T), fold and fold["fold"]))
    check("the shirt: fronts, yoke and back (Cut & Sew), sleeves, collar with a fold line; 5 buttons on front_r fastened to 5 buttonholes on front_l; 4 topstitches",
          names == ["back", "collar", "front_l", "front_r", "sleeve_l", "sleeve_r", "yoke"] and fold is not None and len(B) == 5 and len(H) == 5
          and all(p["name"] == "front_r" and o["fasten"] in {h["hid"] for _, h in H} for p, o in B) and all(p["name"] == "front_l" for p, _ in H) and len(T) == 4)
    info = info_of(sim)
    body = sim.node("body_triangles").geometry()
    sd0 = du.signed_distance(info["P"].astype(float), body)
    links = np.asarray(info.get("button_links", np.zeros((0, 16))))
    check("it starts outside the skin; the solver gets the 5 buttons' 7.5 g and 5 links", sd0.min() > 0 and abs(float(info["point_mass_add"].sum()) - 0.0075) < 1e-6
          and len(links) == 5, "nearest %.4f m" % sd0.min())
    # cloth against cloth (the fronts overlap, the collar's two layers) settles in 500 - 1200 frames: a heartbeat lets
    # the solver run past du.run's 60 s
    out = du.run(info, idle=60, on_line=lambda line, prefix, ctl: ctl.__setitem__(1, ctl[1] + 1), frames=2400, every=100)
    Pd = out["P"].astype(float)
    mm = du.measure(info, Pd, body)
    tangles = du.intersections(Pd, info)
    bl = next((l for l in out["out"].splitlines() if l.startswith("buttons:")), "")
    print("   %s; seams %.2f mm, stretch %.3f, inside %d, nearest %.4f m, %d edges through faces; %s (%.0f s)" % (
        out["ended"], mm["gap"] * 1000, mm["stretch"], mm["inside"], mm["nearest"], tangles, bl, time.time() - t0))
    if mm["inside"]:
        sdd = du.signed_distance(Pd, body)
        for i in np.flatnonzero(sdd < -0.001)[:10]:
            print("   inside the body: %s at pattern %s, %.1f mm deep, at %s" % (info["patch"][i], np.round(info["uv"][i, :2], 3), -sdd[i] * 1000, np.round(Pd[i], 3)))
    check("the shirt drapes to rest: seams within 2 mm, edges at most 1.6 x their pattern length, no point inside the body",
          "(at rest)" in out["ended"] and mm["gap"] <= 0.002 and mm["stretch"] <= 1.6 and mm["inside"] == 0,
          "%s, %.2f mm, %.3f, %d inside" % (out["ended"], mm["gap"] * 1000, mm["stretch"], mm["inside"]))
    L = links_now(info, Pd)
    worst = max(d - gmax for d, lat, al, gmin, gmax in L)
    check("every fastened button within its thread length of its buttonhole's Bind Position (+1 mm), on the front side",
          len(L) == 5 and worst <= 0.001 and all(al > 0 for _, _, al, _, _ in L),
          "distances %s mm, gmax %s mm" % (np.round([x[0] * 1000 for x in L], 2).tolist(), np.round([x[4] * 1000 for x in L], 2).tolist()))
    uv, patch = info["uv"][:, :2].astype(float), info["patch"]
    mc = patch == "collar"
    stand = fold["pts"][0][1]
    angles = []
    for x0 in np.linspace(0.02, uv[mc, 0].max() - 0.02, 7):
        i = np.flatnonzero(mc & (np.abs(uv[:, 0] - x0) < 0.008))
        lo, hi, mid = i[np.argmin(uv[i, 1])], i[np.argmax(uv[i, 1])], i[np.argmin(np.abs(uv[i, 1] - stand))]
        a_, b_ = Pd[lo] - Pd[mid], Pd[hi] - Pd[mid]
        angles.append(float(np.degrees(np.arccos(a_ @ b_ / np.linalg.norm(a_) / np.linalg.norm(b_)))))
    check("the collar stays folded: its fall turned down over its stand along all of it (stand-fall angle under 90 degrees)",
          max(angles) < 90.0, "%s degrees" % np.round(angles).astype(int).tolist())
    trim = gt.trim_of_geo(sim.node("start_from_last").geometry())
    a3 = gt.build3d(Pd, uv, patch, info["tris"], trim)
    cloth = hou.Geometry()
    cloth.createPoints(Pd.tolist())
    for tr_ in info["tris"]:
        pr = cloth.createPolygon()
        for k in tr_:
            pr.addVertex(cloth.point(int(k)))
    sp = np.vstack([v[0] for v in a3["stitches"].values()])
    dcl = np.abs(du.signed_distance(sp, cloth))
    bo = np.array([v["origin"] for v in a3["buttons"].values()])
    sdb = du.signed_distance(bo, body)
    print("   3D trim: %d buttons, %d buttonholes, %d topstitches (%d points), %d prims; stitch points %.2f mm from the cloth at most; buttons %.1f - %.1f mm outside the skin" % (
        len(a3["buttons"]), len(a3["holes"]), len(a3["stitches"]), len(sp), len(a3["geo"].prims()), dcl.max() * 1000, sdb.min() * 1000, sdb.max() * 1000))
    check("the 3D buttons, buttonholes and topstitches on the draped shirt: topstitches on its surface (within 1 mm), buttons outside the skin",
          len(a3["buttons"]) == 5 and len(a3["holes"]) == 5 and len(a3["stitches"]) == 4 and dcl.max() < 0.001 and sdb.min() > 0)
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
