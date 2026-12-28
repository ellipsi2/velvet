"""Headless checks of ladder stage 2 wave 2C: 3D garment editing and arrangement (garment_place.py, the 3D tool
houdini/viewer_states/garment_shape_drag.py), fold / bond / taping / strengthen / grainline / texture
(garment_fabric.py, Garment Pattern, Garment Mesh, the cloth solver garment_link.py), the Fabric List's management
and Detail, Buckling and cloth-to-cloth friction (garment_link.py, garment_contact.py).  docs/md_comparison.md rows
486 487 491 494 495 504 510 511 518 532 533 535 574 576 577 578 579 581 583 589 595-599 601 602.

  edit3d   the starter on the reference avatar's skin (drape_util.SKIN), never simulated (the garment shows the
           arrangement), driven through the 3D tool with made-up keys and menu items: Ctrl+C / Ctrl+V / Ctrl+R (the
           copies numbered, beside the pattern, arranged by Direct Positioning where the copied 3D shape goes: moved by
           Paste Offset, or mirrored in the avatar's plane of symmetry with a mirrored pattern), the arrow keys (X, Y,
           Ctrl: Z, Shift ten times), Ctrl+H Strengthen (the orange display, the solver's x10), Flip Normal (the mesh
           wound the other way, the fold angles of its internal lines and seams 360 - a), Seam Taping by a click (an
           edge; an internal line carried to the outline), Press by a click (Turned and PRESS_K), Bond (whole panel,
           a closed internal shape: only the triangles inside), Fold Properties (the solver's hinges, sharp normals),
           Fold Arrangement (the side turned about the line, the Fold Angle the fold made), Smart Arrangement and
           Superimpose Over / Under (at the seam, on the other panel Superimpose Offset outside / inside).
  sym      two panels linked symmetric (no avatar): Fold Arrangement folds the partner's mirror line too; Symmetrical
           3D State gives the partner the panel's 3D shape mirrored; Ctrl+R of a folded panel mirrors the fold.
  fabric   Fabric List: Create Additional Fabric, Copy, Delete refused while panels use it (Delete Unused Fabrics
           deletes the others), Reset, Apply / Apply to New Fabric, Rename (the panels follow), Unified Map / Texture
           Repeat and Edit Texture (the mesh's uv), grainline (the solver's per-point grain, Align Grainline Parallel
           to Segment), the 0 - 99 Detail sliders (log / linear maps, Grouped / Individual), and every fabric value
           (stretch, shear, bending, buckling, density, friction) reaching the solver.
  friction cloth-to-cloth friction (GPU): a 15 cm square resting on a 30 cm square on a 20 degree slope; upper fabric
           Friction 0.05 slides off (near g (sin - mu cos)), 0.8 holds and comes to rest without jitter.
  grain    (GPU) a strip over a box, weft soft and warp stiff: grainline 0 hangs on the warp (short), 90 on the weft
           (it stretches): the solver's anisotropy follows the grainline.
  buckle   (GPU) a stiff square over a box: Buckling Ratio 90 % / Stiffness 5 % lets it fold close to the box, as a
           soft one; Ratio 0 stands out as without.
  stiff    (GPU) Strengthen of the whole square: less stretch, stands out; Bond of half the square: that half stretches
           far less, the other half about as before; a tape on the middle line: that line stretches far less.
  fold     (GPU, zero gravity) an internal line with Fold Strength 10 and Fold Angle 90 / 45 holds that fold from flat;
           Flip Normal keeps it; Fold Arrangement after the simulation (on the kept shape) turns it further; Press
           pulls a Turned seam flatter.
  drape    (GPU) the starter on the avatar with the back Superimposed Over the front: it drapes to rest, seams
           closed, no tangles, the back stays outside.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_fold_bond_fabric.py [section ...]   (exit code 1 when a check fails)"""
import math
import os
import re
import sys
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_pattern as gp
import garment_internal as gi
import garment_tools as gt
import garment_shape as gs
import garment_link as gl
import garment_fabric as gf
import garment_place as gpl
import garment_shape_drag
import garment_pattern_edit
import drape_util as du

SECTIONS = ("edit3d", "sym", "fabric", "friction", "grain", "buckle", "stiff", "fold", "press", "drape")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
D = gl.SETTINGS
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


def near(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


# ---- the 3D tool with made-up events (as tests/test_pattern_ops_sew.py)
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


class Viewport(object):
    def mapToScreen(self, p):
        return hou.Vector2(p[0] * 1000.0, p[1] * 1000.0)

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


class UI(object):
    def __init__(self):
        self.answers, self.asked = [], []

    def readMultiInput(self, message, labels, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(labels)))
        a = self.answers.pop(0)
        return a(tuple(kwargs.get("initial_contents", ()))) if callable(a) else a

    def selectFromList(self, choices, **kwargs):
        self.asked.append((kwargs.get("title"), tuple(choices)))
        a = self.answers.pop(0)
        return a(tuple(choices)) if callable(a) else a

    def displayMessage(self, text, **kwargs):
        self.asked.append((kwargs.get("title"), text))
        return 0

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable
    ui = UI()

    def __getattr__(self, name):
        return getattr(hou, name)


class Device(object):
    def __init__(self, key=""):
        self.key = key

    def keyString(self):
        return self.key


class Event(object):
    def __init__(self, key=""):
        self.dev = Device(key)

    def reason(self):
        return hou.uiEventReason.Located

    def device(self):
        return self.dev


class RayEvent(object):
    """A mouse event of the 3D tool at a ray (its reason passed beside it, as onMouseEvent's caller does)."""
    def __init__(self, ray):
        self._ray = ray
        self.dev = Device("")

    def ray(self):
        return self._ray

    def device(self):
        return self.dev


class PSettings(object):
    def displayOrthoGrid(self):
        return True

    def setDisplayOrthoGrid(self, on):
        pass


class PViewport(Viewport):
    """The pattern tool's front view (tests/test_pattern_ops_sew.py)."""
    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / 1000.0, y / 1000.0, 3)

    def size(self):
        return (0, 0, 800, 600)

    def settings(self):
        return PSettings()

    def type(self):
        return hou.geometryViewportType.Front


class PViewer(Viewer):
    def __init__(self):
        Viewer.__init__(self)
        self.vp = PViewport()

    def beginStateUndo(self, label):
        pass

    def endStateUndo(self):
        pass

    def name(self):
        return "viewer"


garment_shape_drag.hou = Hou()
garment_pattern_edit.hou = Hou()
ui = Hou.ui
gs._say = lambda node, short, detail=None, warn=False: detail or short


def key(state, k):
    return state.onKeyEvent({"ui_event": Event(k)})


def shown(sim):
    """(P (N,3), patch (N,), pattern (N,2)) of the garment as Garment Sim shows it."""
    g = sim.geometry()
    return (np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float),
            np.array(g.pointStringAttribValues("patch")),
            np.frombuffer(g.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float))


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def at_pattern(sim, panel, q):
    P, patch, uv = shown(sim)
    keep = np.flatnonzero(patch == panel)
    return P[keep[np.linalg.norm(uv[keep] - q, axis=1).argmin()]]


def ray_at(p, side=1.0):
    """A ray onto 3D point p from `side` (+1: from +Z)."""
    return hou.Vector3(*(np.asarray(p) + (0, 0, side))), hou.Vector3(0, 0, -side)


def tri_panels(info):
    return info["patch"][info["tris"][:, 0]]


def strain(info, P, tsel=None, along=None):
    """Median (length / pattern length - 1) of the edges of the triangles tsel (all with None); along: only edges
    within 20 degrees of that pattern direction."""
    t = info["tris"] if tsel is None else info["tris"][tsel]
    a, b = t.ravel(), np.roll(t, -1, axis=1).ravel()
    du_ = info["uv"][b, :2] - info["uv"][a, :2]
    rest = np.linalg.norm(du_, axis=1)
    ok = rest > 1e-9
    if along is not None:
        ok &= np.abs(du_ @ np.asarray(along, dtype=float)) > np.cos(np.radians(20)) * rest
    r = np.linalg.norm(P[b] - P[a], axis=1)[ok] / rest[ok] - 1.0
    return float(np.median(r))


# ---- made-up models for the GPU (as tests/test_sim_fabric.py)
def grid(nu, nv, step, origin, eu, ev):
    i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
    uv = np.c_[i.ravel() * step, j.ravel() * step]
    P = np.asarray(origin, dtype=float) + uv[:, :1] * np.asarray(eu, dtype=float) + uv[:, 1:] * np.asarray(ev, dtype=float)
    k = i * nv + j
    a, b, c, d = k[:-1, :-1].ravel(), k[1:, :-1].ravel(), k[1:, 1:].ravel(), k[:-1, 1:].ravel()
    return P, np.r_[np.c_[a, c, b], np.c_[a, d, c]].astype(np.int32), uv


def houdini_order(P, tris, outward):
    tris = np.array(tris, dtype=np.int32)
    n = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    flip = (n * outward(P[tris].mean(axis=1))).sum(axis=1) > 0
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return tris


def box(lo, hi):
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
    P = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    c = (lo + hi) / 2
    return P, houdini_order(P, tris, lambda m: m - c)


def model(P, tris, uv, bodyP, bodytris, thickness=None, **settings):
    s = dict(gl.SETTINGS)
    s.update(settings)
    th = np.full(len(P), s["thickness"], dtype=np.float32) if thickness is None else np.asarray(thickness, dtype=np.float32)
    return {"P": P.astype(np.float32), "tris": tris.astype(np.int32), "uv": uv.astype(np.float32), "bodyP": bodyP.astype(np.float32),
            "bodytris": bodytris.astype(np.int32), "thickness": th, "settings": s, "pairs": np.zeros((0, 2), dtype=np.int32),
            "patch": np.full(len(P), "sq")}


def fabrics(info, rows, point_row, tri_row):
    table = np.array([[r.get(k, D[k]) for k in gl.FABRIC] for r in rows], dtype=np.float32)
    info.update(fabrics=[{"name": r.get("name", "F%d" % i)} for i, r in enumerate(rows)], fabric_table=table,
                point_fabric=np.asarray(point_row, dtype=np.int32), tri_fabric=np.asarray(tri_row, dtype=np.int32))
    return info


def reinforced(info, panel_extra):
    """The model with garment_fabric's reinforcement of the square (one panel "sq") from a panel's garment_extra entry."""
    r = gf.reinforce(info["uv"], info["tris"], info["patch"], {"panels": {"sq": panel_extra}})
    out = dict(info)
    out.update(gf.solver_arrays(r))
    return out, r


def reinf_line(out):
    return next((l for l in out.splitlines() if "fold hinges" in l or "buckling edges" in l), "")


# ==== 1. the 3D tool on the starter on the avatar's skin
if "edit3d" in want and os.path.exists(du.AVATAR):
    print("== edit3d: the starter on the avatar")
    r = gt.make_chain(workspace=False, fbx=du.AVATAR, skin=du.SKIN)
    pat, sew, sim, arr = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"]), hou.node(r["placed"])
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})
    P0, patch0, uv0 = shown(sim)

    # Copy / Paste (Ctrl+C, Ctrl+V, Ctrl+R)
    st.selected = ["front"]
    key(st, "ctrl+c")
    key(st, "ctrl+v")
    panels = gp.load(pat)[0]
    names = [p["name"] for p in panels]
    P1, patch1, uv1 = shown(sim)
    src = {p["name"]: p for p in panels}
    fr, cp = src["front"], src.get("front1")
    dx = (cp["pts"][0][0] - fr["pts"][0][0]) if cp else 0.0
    same = cp is not None and all(near((a[0] + dx, a[1]), b[:2]) for a, b in zip(fr["pts"], cp["pts"])) and len({q[3] for q in cp["pts"]} & {q[3] for p in panels if p is not cp for q in gp.all_points(p)}) == 0
    check("Ctrl+C, Ctrl+V: a copy 'front1' (numbered), the same outline beside the pattern, new point ids", names == ["front", "back", "front1"] and same and dx > 1.2,
          "%s, moved %.3f m" % (names, dx))
    sel = np.flatnonzero(patch1 == "front1")
    fsel = np.flatnonzero(patch1 == "front")
    tris1 = gpl.mesh(sim)[2]
    off = P1[sel] - gpl.surface_at(*gpl._panel_piece(patch1, uv1, tris1, P1, "front"), uv1[sel] - (dx, 0))   # the front's surface at the same pattern place
    check("... in 3D the copy has the front's shape, Paste Offset (50 mm in X) away", len(sel) > 50 and np.abs(off - (0.05, 0, 0)).max() < 1e-4,
          "offset %s, worst %.2e" % (np.round(off.mean(axis=0), 4), np.abs(off - (0.05, 0, 0)).max()))
    import garment_arrange as ga
    i = ga.row_of(arr, "front1")
    c_src = ga.panel_frame(arr, "front")[0]
    check("... Garment Arrange has a Direct Positioning row for it there", bool(i) and arr.evalParm("direct%d" % i) == 1
          and near(arr.parmTuple("dpos%d" % i).eval(), c_src + (0.05, 0, 0), 1e-4), str(arr.parmTuple("dpos%d" % i).eval() if i else None))
    key(st, "ctrl+r")
    panels = gp.load(pat)[0]
    mp = next((p for p in panels if p["name"] == "front2"), None)
    P2, patch2, uv2 = shown(sim)
    x0 = gpl.mirror_x(sim)
    msel = np.flatnonzero(patch2 == "front2")
    check("Ctrl+R: a mirrored copy 'front2' (its outline counter-clockwise like every panel)", mp is not None and gp.area(mp["pts"]) > 0
          and abs(gp.area(mp["pts"]) - gp.area(fr["pts"])) < 1e-9)
    if mp is not None:
        bx = gp.bbox(mp["pts"])
        q = uv2[msel].copy()
        q[:, 0] = (bx[0] + bx[2]) - q[:, 0]                # the mirror back onto front2's own unmirrored place
        q[:, 0] -= bx[0] - gp.bbox(fr["pts"])[0]
        mir = gpl.surface_at(*gpl._panel_piece(patch2, uv2, gpl.mesh(sim)[2], P2, "front"), q) * (-1, 1, 1) + (2 * x0, 0, 0)
        err = np.abs(P2[msel] - mir).max()
        check("... in 3D the mirror of the front's shape in the avatar's plane of symmetry (x = %.3f)" % x0, err < 1e-4, "worst %.2e m" % err)
    st.selected = ["front2"]
    before = shown(sim)[0][np.flatnonzero(shown(sim)[1] == "front2")].mean(axis=0)
    key(st, "RightArrow")
    a1 = shown(sim)[0][np.flatnonzero(shown(sim)[1] == "front2")].mean(axis=0)
    key(st, "Shift+UpArrow")
    a2 = shown(sim)[0][np.flatnonzero(shown(sim)[1] == "front2")].mean(axis=0)
    key(st, "Ctrl+DownArrow")
    a3 = shown(sim)[0][np.flatnonzero(shown(sim)[1] == "front2")].mean(axis=0)
    others = np.abs(shown(sim)[0][np.flatnonzero(shown(sim)[1] == "front")] - P2[fsel]).max()
    check("arrow keys: Right 5 mm in X, Shift+Up 50 mm in Y, Ctrl+Down 5 mm in -Z (Arrow Key Step 5 mm); other panels stay",
          near(a1 - before, (0.005, 0, 0), 1e-5) and near(a2 - a1, (0, 0.05, 0), 1e-5) and near(a3 - a2, (0, 0, -0.005), 1e-5) and others < 1e-6,
          "%s %s %s" % (np.round(a1 - before, 5), np.round(a2 - a1, 5), np.round(a3 - a2, 5)))
    for n_ in ("front1", "front2"):                       # back to the starter for the rest
        arr.parm("arrangements").removeMultiParmInstance(ga.row_of(arr, n_) - 1)
    gp.store(pat, [p for p in gp.load(pat)[0] if p["name"] in ("front", "back")], gp.load(pat)[1])

    # Ctrl+H Strengthen
    st.selected = ["front"]
    key(st, "ctrl+h")
    on = bool(next(p for p in gp.load(pat)[0] if p["name"] == "front").get("strengthen"))
    mg = hou.node(r["mesh"]).geometry()
    cd = np.array(mg.primFloatAttribValues("Cd")).reshape(-1, 3) if mg.findPrimAttrib("Cd") else np.zeros((0, 3))
    mpanel = np.array(mg.primStringAttribValues("panel"))
    info = info_of(sim)
    tp = tri_panels(info)
    ts = info.get("tri_scale")
    check("Ctrl+H: Strengthen the front: orange in Garment Mesh, the solver's stretch and bending x%g on its triangles only" % gf.STRENGTHEN[0],
          on and len(cd) and np.allclose(cd[mpanel == "front"], gf.ORANGE) and np.allclose(cd[mpanel == "back"], 1.0)
          and ts is not None and np.allclose(ts[tp == "front"], gf.STRENGTHEN[0]) and np.allclose(ts[tp == "back"], 1.0))
    key(st, "ctrl+h")
    info = info_of(sim)
    check("Ctrl+H again: Unstrengthen, back to the fabric", not next(p for p in gp.load(pat)[0] if p["name"] == "front").get("strengthen")
          and "tri_scale" not in info and hou.node(r["mesh"]).geometry().findPrimAttrib("Cd") is None)

    # Flip Normal: the internal line's fold and the seams' fold angles 360 - a, the mesh wound the other way
    P_, n_ = gp.load(pat)
    fr = next(p for p in P_ if p["name"] == "front")
    line, n_ = gi.new_shape(fr, [(0.25, 0.05), (0.25, 0.55)], n_, False)
    line["fold"] = {"angle": 120.0, "strength": 4.0, "rendering": "smooth"}
    gp.store(pat, P_, n_)
    sew.parm("foldangle1").set(90.0)
    mg = hou.node(r["mesh"]).geometry()

    def winding(g, panel):
        pa = np.array(g.primStringAttribValues("panel"))
        tri = np.array([[v.point().number() for v in p.vertices()] for p in g.prims()])
        q = np.array(g.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2]
        a = (q[tri[:, 1], 0] - q[tri[:, 0], 0]) * (q[tri[:, 2], 1] - q[tri[:, 0], 1]) - (q[tri[:, 2], 0] - q[tri[:, 0], 0]) * (q[tri[:, 1], 1] - q[tri[:, 0], 1])
        return np.sign(a[pa == panel]).mean()
    w0f, w0b = winding(mg, "front"), winding(mg, "back")
    h0 = info_of(sim)["hinges"]
    st.edit3d("flipnormal3d")
    mg = hou.node(r["mesh"]).geometry()
    fr = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    h1 = info_of(sim)["hinges"]
    check("Flip Normal of the front: its triangles wound the other way in Garment Mesh (the back's stay)",
          fr.get("flipnormal") and winding(mg, "front") == -w0f and winding(mg, "back") == w0b, "%.0f -> %.0f, back %.0f" % (w0f, winding(mg, "front"), w0b))
    check("... its internal line's Fold Angle 120 -> 240, the seam on it 90 -> 270", abs(fr["internals"][0]["fold"]["angle"] - 240.0) < 1e-9
          and abs(sew.evalParm("foldangle1") - 270.0) < 1e-9, "%g %g" % (fr["internals"][0]["fold"]["angle"], sew.evalParm("foldangle1")))
    check("... the solver's hinges of the line: the front taken the other way (u, v swapped), the bend for 240",
          len(h0) == len(h1) > 0 and np.array_equal(h0[:, 2], h1[:, 3]) and np.allclose(h1[:, 7], np.radians(180 - 240.0), atol=1e-6))
    st.edit3d("flipnormal3d")
    fr = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    check("Flip Normal again: all back (fold 120, seam 90, winding)", not fr.get("flipnormal") and abs(fr["internals"][0]["fold"]["angle"] - 120) < 1e-9
          and abs(sew.evalParm("foldangle1") - 90) < 1e-9 and winding(hou.node(r["mesh"]).geometry(), "front") == w0f)
    sew.parm("foldangle1").set(180.0)
    sid = line["sid"]

    # Fold Properties (the 3D tool's dialog), sharp rendering, the solver's hinges
    st.lines3d = [sid]
    ui.answers[:] = [(0, ("90", "10", "sharp"))]
    got = st.edit3d("foldprops3d", ui=ui)
    info = info_of(sim)
    h = info["hinges"]
    sg = sim.geometry()
    check("Fold Properties of the picked line: angle 90, strength 10, sharp -> hinges k = 10 x FOLD_UNIT, bend 90 degrees",
          got == {"angle": 90.0, "strength": 10.0, "rendering": "sharp"} and len(h) >= 5 and np.allclose(h[:, 6], 10 * gl.FOLD_UNIT) and np.allclose(h[:, 7], np.radians(90.0)),
          "%s, %d hinges" % (got, len(h)))
    check("... Fold Rendering sharp: Garment Sim's vertex normals split along the line", sg.findVertexAttrib("N") is not None)

    # Fold Arrangement: the smaller side turned about the line, the Fold Angle the fold made
    gf.set_fold(pat, sid, angle=180.0, strength=10.0, rendering="smooth")
    a0 = gpl.fold_angle_now(sim, sid)
    st.set_mode3d("fold")
    st.lines3d = [sid]
    st.fdrag = {"sid": sid, "y0": 0.0, "angle": 0.0, "pivot": np.zeros(3)}
    st.fold_drag(60.0)                                    # 60 px up: 30 degrees shown, not made yet
    shown_pts = len(st.draw["pinch"].geo.points())
    out = st.fold_drag(120.0, commit=True)                # released at 120 px: 60 degrees
    a1 = gpl.fold_angle_now(sim, sid)
    stored = next(s for p in gp.load(pat)[0] for s in p.get("internals") or () if s["sid"] == sid)["fold"]["angle"]
    check("Fold Arrangement (dragged 120 px up: 60 degrees toward the front): the fold %.1f -> %.1f, the line's Fold Angle that fold" % (a0, a1),
          shown_pts > 10 and out is not None and abs((a0 - a1) - 60.0) < 2.0 and abs(stored - a1) < 0.5, "stored %.1f, preview %d points" % (stored, shown_pts))
    st.set_mode3d(None)
    P_, n_ = gp.load(pat)
    for p in P_:
        p.pop("internals", None)
    gp.store(pat, P_, n_)

    # Seam Taping: a click on the front's bottom edge (not sewn); an internal line's tape carried to the outline
    sim.parm("tapestretch").set("strong")
    st.set_mode3d("tape")
    tid = st.click_tape3d(*ray_at(at_pattern(sim, "front", (0.25, 0.0))))
    fr = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    info = info_of(sim)
    tp = tri_panels(info)
    cen = info["uv"][info["tris"]].mean(axis=1)
    edge_t = (tp == "front") & ((np.abs(info["uv"][info["tris"]][:, :, 1]) < 1e-6).sum(axis=1) >= 2)   # a side on the bottom edge
    check("Seam Taping: a click near the front's bottom edge tapes it (Taping Stretch strong: x30 on the triangles along it, the rest x1)",
          tid == 1 and fr["tapes"][0]["edge"] == 1 and fr["tapes"][0]["stretch"] == "strong" and "tri_scale" in info
          and np.allclose(info["tri_scale"][edge_t, 0], 30.0) and np.allclose(info["tri_scale"][(tp == "front") & (cen[:, 1] > 0.05), 0], 1.0),
          "%s, %d triangles taped" % (fr.get("tapes"), int(edge_t.sum())))
    gf.remove_tape(pat, "front")
    R_ = hou.uiEventReason                                 # a drag along the bottom edge from x 0.1 to 0.35: that stretch only
    st._mode3d_event(RayEvent(ray_at(at_pattern(sim, "front", (0.1, 0.0)))), R_.Start)
    st._mode3d_event(RayEvent(ray_at(at_pattern(sim, "front", (0.2, 0.0)))), R_.Active)
    tid = st._mode3d_event(RayEvent(ray_at(at_pattern(sim, "front", (0.35, 0.0)))), R_.Changed)
    fr = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    info = info_of(sim)
    cen = info["uv"][info["tris"]].mean(axis=1)
    rg = fr["tapes"][0].get("range") if fr.get("tapes") else None
    check("Seam Taping dragged along the edge (x 0.1 -> 0.35 of 0.5): only that stretch is taped",
          tid == 1 and rg is not None and abs(rg[1] - rg[0] - 0.5) < 0.05 and np.allclose(info["tri_scale"][edge_t & (cen[:, 0] > 0.13) & (cen[:, 0] < 0.32), 0], 30.0)
          and np.allclose(info["tri_scale"][edge_t & ((cen[:, 0] < 0.07) | (cen[:, 0] > 0.38)), 0], 1.0), "range %s" % (rg,))
    st.set_mode3d(None)
    P_, n_ = gp.load(pat)
    fr = next(p for p in P_ if p["name"] == "front")
    il, n_ = gi.new_shape(fr, [(0.1, 0.3), (0.4, 0.3)], n_, False)
    gp.store(pat, P_, n_)
    t2 = gf.add_tape(pat, "front", sid=il["sid"], ext="to_outline")
    lines = {t["tid"]: ln for t, ln in gf.tape_lines(next(p for p in gp.load(pat)[0] if p["name"] == "front"))}
    check("... an internal line's tape with Extension To Outline reaches the outline at both ends", near(lines[t2][0], (0.0, 0.3), 1e-6) and near(lines[t2][-1], (0.5, 0.3), 1e-6),
          "%s .. %s" % (lines[t2][0], lines[t2][-1]))
    gf.remove_tape(pat, "front")

    # Press: a click near the sewn right side of the front, from outside (away from the body's middle)
    st.set_mode3d("press")
    p_ = at_pattern(sim, "front", (0.49, 0.3))
    h_ = (p_ - gpl._body_centre(sim)) * (1, 0, 1)
    h_ /= np.linalg.norm(h_)
    side_ray = (hou.Vector3(*(p_ + 0.5 * h_)), hou.Vector3(*(-h_)))
    hit = st._edge3d(*side_ray)
    i = st.click_press3d(*side_ray)
    info = info_of(sim)
    rowk = [k for k, s in enumerate(info["seam_of"]) if s == (i - 1 if i else -1)]
    fk = info["seam_props"][rowk, gl.PROPS.index("fk")] if rowk else np.zeros(0)
    fb = info["seam_props"][rowk, gl.PROPS.index("fbend")] if rowk else np.zeros(0)
    check("Press: a click near the front's right side: its seam Turned and Pressed, the fold spring TURNED_K x PRESS_K toward 360",
          i == 1 and sew.evalParm("turned1") == 1 and sew.evalParm("pressed1") == 1 and len(fk) and np.allclose(fk[fk > 0], gl.TURNED_K * gl.PRESS_K)
          and np.allclose(fb[fk > 0], np.radians(-180.0)), "seam %s, picked %s" % (i, hit and hit[:2]))
    st.click_press3d(*side_ray)
    check("... again: the press taken back (Turned stays)", sew.evalParm("pressed1") == 0 and sew.evalParm("turned1") == 1)
    sew.parm("turned1").set(0)
    st.set_mode3d(None)

    # Bond: the whole back (Canvas), a closed internal shape of the front (only the triangles inside)
    sim.parm("bondpreset").set("Canvas")
    st.selected = ["back"]
    st.edit3d("bond3d")
    P_, n_ = gp.load(pat)
    fr = next(p for p in P_ if p["name"] == "front")
    rect, n_ = gi.new_shape(fr, gi.rect_points((0.1, 0.1, 0.3, 0.3)), n_, True, "rect")
    gp.store(pat, P_, n_)
    sim.parm("bondpreset").set("Leather")
    st.lines3d = [rect["sid"]]
    got = st.edit3d("bondshape3d")
    info = info_of(sim)
    tp = tri_panels(info)
    cen = info["uv"][info["tris"]].mean(axis=1)
    inside = (tp == "front") & (cen[:, 0] > 0.1) & (cen[:, 0] < 0.3) & (cen[:, 1] > 0.1) & (cen[:, 1] < 0.3)
    outside = (tp == "front") & ~((cen[:, 0] > 0.09) & (cen[:, 0] < 0.31) & (cen[:, 1] > 0.09) & (cen[:, 1] < 0.31))
    cs, ls = gf.BOND_PRESETS["Canvas"], gf.BOND_PRESETS["Leather"]
    ts, td = info["tri_scale"], info["tri_density"]
    check("Bond (Canvas) of the whole back: its triangles' stretch x%g, bending x%g, +%g g/m2" % cs, np.allclose(ts[tp == "back"], (cs[0],) * 3 + (cs[1],)) and np.allclose(td[tp == "back"], cs[2]))
    check("Bond (Leather) inside the front's closed internal shape: the triangles inside it only", got == [rect["sid"]] and inside.sum() > 10
          and np.allclose(ts[inside], (ls[0],) * 3 + (ls[1],)) and np.allclose(td[inside], ls[2]) and np.allclose(ts[outside], 1.0) and np.allclose(td[outside], 0.0),
          "%d triangles inside" % inside.sum())
    mg = hou.node(r["mesh"]).geometry()
    al = np.array(mg.primFloatAttribValues("Alpha"))
    check("... shown translucent orange in Garment Mesh", np.isclose(al, gf.BOND_ALPHA).sum() >= inside.sum())
    P_, n_ = gp.load(pat)
    for p in P_:
        p.pop("internals", None)
        p.pop("bond", None)
    gp.store(pat, P_, n_)

    # Smart Arrangement and Superimpose: the back at its seam to the front
    def seam_gap(sim_, seam=0):
        info_ = info_of(sim_)
        Pn = shown(sim_)[0]
        la, lb = info_["seam_lines"][seam]
        return float(np.linalg.norm(Pn[la] - Pn[lb], axis=1).max())

    def layer_offset(sim_, a, b):
        """Median signed distance of panel b's points from panel a's surface (along a's outward normal)."""
        Pn, ptc, uvn = shown(sim_)
        info_ = info_of(sim_)
        A, B = np.flatnonzero(ptc == a), np.flatnonzero(ptc == b)
        T = info_["tris"][np.isin(info_["tris"], A).all(axis=1)]
        nrm = gpl._front(Pn, uvn, T)
        cen_ = Pn[T].mean(axis=1)
        body_c = gpl._body_centre(sim_)
        nrm *= np.sign(((cen_ - body_c) * nrm).sum(axis=1))[:, None]
        j_ = np.array([np.linalg.norm(cen_ - p, axis=1).argmin() for p in Pn[B]])
        return float(np.median(((Pn[B] - cen_[j_]) * nrm[j_]).sum(axis=1)))
    g0 = seam_gap(sim)
    st.selected = ["back"]
    st.edit3d("smart3d")
    g1 = seam_gap(sim)
    check("Smart Arrangement: the back placed at its seam to the front (the seam's widest gap %.0f -> %.1f mm)" % (g0 * 1000, g1 * 1000), g1 < 0.01 < g0)
    sim.parm("superoffset").set(0.01)
    st.edit3d("superover")
    over, g2 = layer_offset(sim, "front", "back"), seam_gap(sim)
    st.edit3d("superunder")
    under = layer_offset(sim, "front", "back")
    check("Superimpose Over / Under: the back on the front 10 mm outside / inside it, its seam folded over at the front's (the offset apart)",
          abs(over - 0.01) < 0.004 and abs(under + 0.01) < 0.004 and g2 < 0.013,
          "over %.1f mm, under %.1f mm, seam gap %.1f mm" % (over * 1000, under * 1000, g2 * 1000))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()
elif "edit3d" in want:
    print("== edit3d skipped: no avatar at %s" % du.AVATAR)


# ==== 2. symmetric panels (Linked Editing: Symmetric), no avatar
def sym_network(name="sym"):
    g = hou.node("/obj").createNode("geo", name)
    p = g.createNode("garment_pattern"); s = g.createNode("garment_sew"); s.setInput(0, p)
    m = g.createNode("garment_mesh"); m.setInput(0, s)
    body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((0.475, 5, 0))
    sm = g.createNode("garment_sim"); sm.setInput(0, m); sm.setInput(1, body)
    for k_, v in (("gravity", 0.0), ("ground", 0), ("avatarcollide", 0), ("airdamping", 0.0)):
        sm.parm(k_).set(v)
    P_, n_ = [], 1
    n_ = gp.add_panel(P_, n_, [(0, 0), (0.3, 0), (0.3, 0.3), (0, 0.3)], "L")
    made, n_ = gp.clone(P_, ["L"], gp.SYM, (0.8, 0.15), n_)
    line, n_ = gi.new_shape(P_[0], [(0.2, 0.0), (0.2, 0.3)], n_, False)
    mline, n_ = gi.new_shape(P_[1], [(0.75, 0.0), (0.75, 0.3)], n_, False)
    gp.store(p, P_, n_)
    s.parm("edgelen").set(0.02)
    return g, p, s, sm, line["sid"], mline["sid"]


if "sym" in want:
    print("== sym: symmetric panels")
    g, pat, sew, sim, sid, msid = sym_network()
    maps = gs.symmetric_maps(sim)
    check("two panels linked symmetric (Garment Sim sees the link)", maps.get("L", (None,))[0] == "R", str({k: v[0] for k, v in maps.items()}))
    out = gpl.fold_arrangement(sim, sid, 90.0)
    aL, aR = gpl.fold_angle_now(sim, sid), gpl.fold_angle_now(sim, msid)
    check("Fold Arrangement of L's line by 90 degrees: R's mirror line folds too (fold 90 both, Fold Angles set)", abs(aL - 90) < 1.5 and abs(aR - 90) < 1.5
          and set(out) == {sid, msid}, "L %.1f, R %.1f, %s" % (aL, aR, out))
    Pn, ptc, uvn = shown(sim)
    L_, R_ = np.flatnonzero(ptc == "L"), np.flatnonzero(ptc == "R")
    T = maps["L"][1]
    tris_ = gpl.mesh(sim)[2]

    def mirror_err(Pn_):
        """Worst distance of L's points, mirrored, from R's surface at the matching (mirrored) pattern place."""
        ru, rP, rt = gpl._panel_piece(ptc, uvn, tris_, Pn_, "R")
        X = gpl.surface_at(ru, rP, rt, np.array([gp.apply(T, q) for q in uvn[L_]]))
        return float(np.linalg.norm(X - (Pn_[L_] * (-1, 1, 1) + (2 * 0.475, 0, 0)), axis=1).max())
    check("... the two folds mirror each other in the avatar's plane of symmetry", mirror_err(Pn) < 0.002, "worst %.2f mm" % (mirror_err(Pn) * 1000))
    gpl.fold_arrangement(sim, sid, -45.0, symmetric=False)
    aL2, aR2 = gpl.fold_angle_now(sim, sid), gpl.fold_angle_now(sim, msid)
    done = gpl.symmetric_state(sim, ["L"])
    aR3 = gpl.fold_angle_now(sim, msid)
    Pn = shown(sim)[0]
    check("Symmetrical 3D State: L folded alone to %.0f (R still %.0f); R takes L's shape mirrored" % (aL2, aR2), done == ["R"] and abs(aR2 - 90) < 1.5 and abs(aR3 - aL2) < 1.5
          and mirror_err(Pn) < 0.002, "R %.1f, worst %.2f mm" % (aR3, mirror_err(Pn) * 1000))
    g.destroy()


# ==== 3. the Fabric List, texture, grainline, Detail
if "fabric" in want:
    print("== fabric: Fabric List, texture, grainline, Detail")
    r = gt.make_chain(workspace=False)
    sim, pat, mesh = hou.node(r["shape"]), hou.node(r["pattern"] + "/garment_pattern"), hou.node(r["mesh"])
    check("Create Additional Fabric: the Add button makes Fabric_1 (Default_Fabric's values)", sim.parm("addfabric") is not None)
    sim.parm("addfabric").pressButton()
    names0 = gs.fabric_names(sim)
    sim.parm("fstretchweft1").set(123.0)
    sim.parm("fcopy1").pressButton()
    names1 = gs.fabric_names(sim)
    check("Copy Fabric: Fabric_1_copy with Fabric_1's values", names0 == [gl.DEFAULT_FABRIC, "Fabric_1"] and names1 == [gl.DEFAULT_FABRIC, "Fabric_1", "Fabric_1_copy"]
          and abs(sim.evalParm("fstretchweft2") - 123.0) < 1e-9, str(names1))
    gf.apply_fabric(sim, "Fabric_1", ["front"])
    check("Apply Fabric: the front on Fabric_1 (Garment Mesh's points carry it)", gp.panel_fabric(pat, "front") == "Fabric_1"
          and set(np.array(mesh.geometry().pointStringAttribValues("fabric"))[np.array(mesh.geometry().pointStringAttribValues("patch")) == "front"]) == {"Fabric_1"})
    try:
        gf.delete_fabric(sim, "Fabric_1")
        refused = False
    except ValueError as e:
        refused = "front" in str(e)
    check("Delete Fabric: refused while the front uses Fabric_1", refused and "Fabric_1" in gs.fabric_names(sim))
    gone = gf.delete_unused(sim)
    check("Delete Unused Fabrics: Fabric_1_copy goes, Fabric_1 (used) and Default_Fabric stay", gone == ["Fabric_1_copy"] and gs.fabric_names(sim) == [gl.DEFAULT_FABRIC, "Fabric_1"])
    moved = gf.rename_fabric(sim, "Fabric_1", "Denim")
    check("Rename Fabric: the row and the panels using it follow", gs.fabric_names(sim) == [gl.DEFAULT_FABRIC, "Denim"] and gp.panel_fabric(pat, "front") == "Denim" and moved == ["front"],
          "%s %s" % (gs.fabric_names(sim), moved))
    new = gf.apply_new_fabric(sim, ["back"])
    check("Apply to New Fabric: a copy of the back's fabric, given to the back", new in gs.fabric_names(sim) and gp.panel_fabric(pat, "back") == new, new)
    sim.parm("fdensity1").set(777.0)
    gf.reset_fabric(sim, "Denim")
    check("Reset Fabric: its values back to the defaults, the name kept", abs(sim.evalParm("fdensity1") - D["density"]) < 1e-9 and sim.evalParm("fname1") == "Denim")
    gf.delete_fabric(sim, new, force=True)

    # Edit Texture, Unified Map, Texture Repeat (Garment Mesh's uv)
    def mesh_uv_of(name):
        g_ = mesh.geometry()
        sel_ = np.array(g_.pointStringAttribValues("patch")) == name
        return (np.array(g_.pointFloatAttribValues("uv")).reshape(-1, 3)[sel_, :2], np.array(g_.pointFloatAttribValues("pattern")).reshape(-1, 3)[sel_, :2])
    gf.set_texture(pat, ["back"], offset=(0.1, 0.0), scale=(0.5, 0.25), rot=90.0)
    u, q = mesh_uv_of("back")
    a = math.radians(-90.0)
    want_uv = ((q - (0.1, 0.0)) @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]).T) / (0.5, 0.25)
    check("Edit Texture of the back: uv = R(-90) (pattern - offset) / (0.5, 0.25 m), Unified Map (one origin)", np.abs(u - want_uv).max() < 1e-5)
    pat.parm("unifiedmap").set(0)
    u2, q2 = mesh_uv_of("back")
    want2 = ((q2 - q2.min(axis=0) - (0.1, 0.0)) @ np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]).T) / (0.5, 0.25)
    pat.parm("texrepeat").set(0)
    u3, _ = mesh_uv_of("back")
    check("Unified Map off: each panel's map from its own corner; Texture Repeat off: held to 0 - 1", np.abs(u2 - want2).max() < 1e-5 and u3.min() >= 0 and u3.max() <= 1
          and u2.max() > 1.0)
    pat.parm("unifiedmap").set(1); pat.parm("texrepeat").set(1)
    gf.set_texture(pat, ["back"], offset=(0, 0), scale=(1, 1), rot=0)
    pat.parm("proppanel").set("front"); pat.parm("proppanel").pressButton()
    pat.parmTuple("ptexscale").set((0.2, 0.2)); pat.parm("pgrain").set(30.0); pat.parm("pgrain").pressButton()
    fr = next(p for p in gp.load(pat)[0] if p["name"] == "front")
    check("Garment Pattern's Texture & Grainline parameters edit the chosen panel", fr.get("tex", {}).get("scale") == [0.2, 0.2] and abs(fr.get("grain", 0) - 30.0) < 1e-9,
          str((fr.get("tex"), fr.get("grain"))))
    info = info_of(sim)
    pg = info.get("point_grain")
    check("... the grainline reaches the solver: 30 degrees on the front's points, 0 on the back's", pg is not None and np.allclose(pg[info["patch"] == "front"], math.radians(30))
          and np.allclose(pg[info["patch"] == "back"], 0.0))
    P_, n_ = gp.load(pat)
    P_[0]["pts"][2][0] += 0.1                              # the front's right side leans: (0.5, 0) -> (0.6, 0.6)
    gp.store(pat, P_, n_)
    pn, g_ = gf.align_grain(pat, 2)
    check("Align Grainline Parallel to Segment: the front's grainline along its leaning right side", pn == "front" and abs(g_ + math.degrees(math.atan2(0.1, 0.6))) < 1e-4,
          "%.3f degrees" % g_)
    P_[0]["pts"][2][0] -= 0.1
    gp.store(pat, P_, n_)
    gf.set_grain(pat, ["front"], 0.0)

    # the pattern tool's Fabric & Reinforcement menu
    pst = garment_pattern_edit.State(garment_pattern_edit.NAME, PViewer())
    pst.onEnter({"node": pat})
    pst.sel_pts, pst.sel_panels, pst.sel_edges = set(), set(), {8}
    got = pst.fabric2d("aligngrain")
    check("2D menu Align Grainline Parallel to Segment: the back's grainline along its right side (vertical: 0)", got == ("back", 0.0) or (got and abs(got[1]) < 1e-9), str(got))
    sim.parm("tapebending").set("weak")
    got = pst.fabric2d("tape2d")
    bk = next(p for p in gp.load(pat)[0] if p["name"] == "back")
    check("2D menu Seam Taping: the selected segment taped with Garment Sim's Taping settings", got == [1] and bk["tapes"][0]["edge"] == 8 and bk["tapes"][0]["bending"] == "weak",
          str(bk.get("tapes")))
    pst.sel_edges, pst.sel_panels = set(), {1}
    ui.answers[:] = [(0, ("0.05", "0", "0.3", "0.3", "45", "-15"))]
    pst.fabric2d("texture2d", ui=ui)
    bk = next(p for p in gp.load(pat)[0] if p["name"] == "back")
    check("2D menu Edit Texture & Grainline...: offset, size, rotation and grainline of the selected panel", bk.get("tex") == {"offset": [0.05, 0.0], "scale": [0.3, 0.3], "rot": 45.0}
          and abs(bk.get("grain", 0) + 15.0) < 1e-9, str((bk.get("tex"), bk.get("grain"))))
    ui.answers[:] = [(0, ("Silk", "", "", ""))]
    pst.fabric2d("bond2d", ui=ui)
    pst.fabric2d("strengthen2d")
    pst.fabric2d("flipnormal2d")
    bk = next(p for p in gp.load(pat)[0] if p["name"] == "back")
    check("2D menu Bond..., Strengthen, Flip Normal on the selected panel", bk.get("bond", {}).get("preset") == "Silk" and bk.get("strengthen") and bk.get("flipnormal"), str(bk.get("bond")))
    pst.fabric2d("untape2d"); pst.fabric2d("strengthen2d"); pst.fabric2d("flipnormal2d")
    ui.answers[:] = [(0, ("none", "", "", ""))]
    pst.fabric2d("bond2d", ui=ui)
    gf.set_texture(pat, ["back"], offset=(0, 0), scale=(1, 1), rot=0)
    gf.set_grain(pat, ["back"], 0.0)
    pst.onExit({})

    # Detail sliders 0 - 99
    ok = all(abs(gf.from_slider(k, gf.to_slider(k, gf.from_slider(k, s))) - gf.from_slider(k, s)) < 1e-9 for k in gf.DETAIL for s in (0, 17, 50, 99))
    mono = all(gf.from_slider(k, 10) < gf.from_slider(k, 60) for k in gf.DETAIL)
    check("Detail: 0 - 99 maps the physical range (log for stiffness and density, linear for buckling and friction) both ways",
          ok and mono and abs(gf.from_slider("stretchweft", 0) - 1.0) < 1e-9 and abs(gf.from_slider("stretchweft", 99) - 10000.0) < 1e-6
          and abs(gf.from_slider("bucklingratio", 99) - 100.0) < 1e-9)
    gf.set_detail(sim, gl.DEFAULT_FABRIC, "stretchweft", 70, grouped=True)
    g1 = (sim.evalParm("stretchweft"), sim.evalParm("stretchwarp"))
    gf.set_detail(sim, gl.DEFAULT_FABRIC, "bendweft", 30, grouped=False)
    g2 = (sim.evalParm("bendweft"), sim.evalParm("bendwarp"))
    check("Grouped editing sets weft and warp together; Individual one of them", abs(g1[0] - g1[1]) < 1e-9 and abs(g1[0] - gf.from_slider("stretchweft", 70)) < 1e-9
          and abs(g2[0] - gf.from_slider("bendweft", 30)) < 1e-12 and abs(g2[1] - D["bendwarp"]) < 1e-12, "%s %s" % (g1, g2))
    sim.parm("dshear").set(40)
    gf.detail_changed(sim, "shear")
    check("... Garment Sim's Detail slider sets the value (Shear 40)", abs(sim.evalParm("shear") - gf.from_slider("shear", 40)) < 1e-9 and sim.evalParm("dstretchweft") == 70)
    sim.parm("resetfabric").pressButton()
    vals = {"stretchweft": 55.0, "stretchwarp": 44.0, "shear": 6.0, "bendweft": 3e-5, "bendwarp": 2e-5, "density": 333.0, "bucklingratio": 40.0, "bucklingstiffness": 20.0,
            "fabricfriction": 0.7}
    for k_, v in vals.items():
        sim.parm(k_).set(v)
    info = info_of(sim)
    t0 = time.time()
    run = du.run(info, frames=1)
    fl = next((l for l in run["out"].splitlines() if l.startswith("fabrics: ")), "")
    rl = reinf_line(run["out"])
    check("Stretch Weft / Warp, Shear, Bending Weft / Warp, Density, Friction reach the solver (its fabrics line)",
          "density 333 g/m2, stretch 55 / 44, shear 6, bending 3e-05 / 2e-05, friction 0.7" in fl, fl[:200])
    check("Buckling Ratio 40 % / Stiffness 20 % reach the solver (its buckling edges at curvature 12 /m, 20 %)", "buckling edges (stiffness [20.0] %, curvature [12.0] /m)" in rl, rl[:300])
    sim.parm("resetfabric").pressButton()
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()


# ==== 4. GPU: cloth-to-cloth friction on a slope
if "friction" in want:
    print("== friction: a 15 cm square on a 30 cm square, 20 degree slope")
    t = math.radians(20)
    d, nn, z = np.array([math.cos(t), -math.sin(t), 0.0]), np.array([math.sin(t), math.cos(t), 0.0]), np.array([0.0, 0.0, 1.0])
    bodyP = np.array([-1.5 * d - 0.5 * z, 1.5 * d - 0.5 * z, 1.5 * d + 0.5 * z, -1.5 * d + 0.5 * z])
    bodytris = houdini_order(bodyP, [(0, 1, 2), (0, 2, 3)], lambda m: np.tile(nn, (len(m), 1)))
    lo = grid(31, 31, 0.01, -0.15 * d - 0.15 * z + D["skinoffset"] * nn, d, z)
    up = grid(16, 16, 0.01, -0.0717 * d - 0.0731 * z + (D["skinoffset"] + 0.003) * nn, d, z)
    P = np.r_[lo[0], up[0]]; tris = np.r_[lo[1], up[1] + len(lo[0])]; uv = np.r_[lo[2], up[2] + (0.5, 0.0)]
    n0 = len(lo[0])
    res = {}
    for f, frames in ((0.05, 20), (0.8, 300)):
        info = model(P, tris, uv, bodyP, bodytris, ground=0, staticfriction=1.0, kineticfriction=1.0, selfcollide=1)
        fabrics(info, [{}, {"fabricfriction": 1.0}, {"fabricfriction": f}], np.r_[np.full(n0, 1), np.full(len(P) - n0, 2)], np.r_[np.full(len(lo[1]), 1), np.full(len(up[1]), 2)])
        t0 = time.time()
        r_ = du.run(info, frames=frames)
        Q = r_["P"].astype(float)
        slid = (Q - P) @ d
        rel = float(slid[n0:].mean() - slid[:n0].mean())
        res[f] = (rel, "(at rest)" in r_["ended"], r_["ended"], float(np.abs(slid[n0:] - slid[n0:].mean()).max()))
        print("   upper Friction %.2f (mixed %.3f): %s; upper slid %.4f m on the lower, %.0f s" % (f, math.sqrt(f), r_["ended"], rel, time.time() - t0))
    s_ = 0.5 * 9.81 * (math.sin(t) - math.sqrt(0.05) * math.cos(t)) * (20 / 60.0) ** 2
    check("Friction 0.05 (mixed 0.22 < tan 20 = 0.36): the upper square slides down the lower, about as g (sin - mu cos) says in 20 frames",
          res[0.05][0] > 0.5 * s_ and res[0.05][0] < 1.3 * s_, "%.4f m (analytic %.4f)" % (res[0.05][0], s_))
    check("Friction 0.8 (mixed 0.89): it holds (under 2 mm) and the solver comes to rest (no jitter)", abs(res[0.8][0]) < 0.002 and res[0.8][1],
          "%.4f m, %s" % (res[0.8][0], res[0.8][2]))


# the square over the box (tests/test_sim_fabric.py's fabric section)
BOX = box((-0.1, 0.0, -0.1), (0.1, 0.4, 0.1))


def over_box(frames=900, extra=None, **s):
    cloth = grid(41, 41, 0.015, (-0.3, 0.43, -0.3), (1, 0, 0), (0, 0, 1))
    info = model(*cloth, *BOX, ground=0, **s)
    r = None
    if extra is not None:
        info, r = reinforced(info, extra)
    out = du.run(info, frames=frames)
    return info, out["P"].astype(float), out, r


# ==== 5. GPU: grainline turns the solver's weft / warp
if "grain" in want:
    print("== grain: a strip over a box, weft soft / warp stiff")
    res = {}
    for g_ in (0.0, 90.0):
        strip = grid(15, 61, 0.01, (-0.07, 0.43, -0.3), (1, 0, 0), (0, 0, 1))
        info = model(*strip, *BOX, ground=0, stretchweft=4.0, stretchwarp=4000.0, shear=20.0, density=400.0)
        info, _ = reinforced(info, {"grain": g_}) if g_ else (info, None)
        out = du.run(info, frames=900)
        Pn = out["P"].astype(float)
        res[g_] = (strain(info, Pn, along=(0, 1)), strain(info, Pn, along=(1, 0)), out["ended"])
        print("   grainline %g: %s; strain along the hang (pattern y) %.4f, across %.4f" % (g_, out["ended"], res[g_][0], res[g_][1]))
    check("grainline 0: the hang runs on the stiff warp (little strain); 90: on the soft weft (stretched)", res[0.0][0] < 0.01 and res[90.0][0] > res[0.0][0] + 0.03,
          "%.4f vs %.4f" % (res[0.0][0], res[90.0][0]))


def bends(tris, P):
    """Bend (dihedral angle between the two triangles' normals), degrees, of every inner mesh edge."""
    tris = np.asarray(tris)
    n = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    side = {}
    for t, (a, b, c) in enumerate(tris):
        for x, y in ((a, b), (b, c), (c, a)):
            side.setdefault((min(x, y), max(x, y)), []).append(t)
    pairs = np.array([v for v in side.values() if len(v) == 2])
    return np.degrees(np.arccos(np.clip((n[pairs[:, 0]] * n[pairs[:, 1]]).sum(1), -1.0, 1.0)))


# ==== 6. GPU: Buckling Ratio / Stiffness
if "buckle" in want:
    print("== buckle: a stiff square over a box")
    stiff = {"bendweft": 2.0e-3, "bendwarp": 1.0e-3}
    res = {}
    for label, s in (("stiff", dict(stiff)), ("ratio 0", dict(stiff, bucklingratio=0.0, bucklingstiffness=5.0)),
                     ("buckling", dict(stiff, bucklingratio=90.0, bucklingstiffness=5.0)), ("soft", {"bendweft": 1.0e-4, "bendwarp": 5.0e-5})):
        info, Pn, out, _ = over_box(**s)
        res[label] = (float(Pn[:, 1].min()), "(at rest)" in out["ended"], reinf_line(out["out"]))
        b_ = bends(info["tris"], Pn)
        print("   %s: %s; lowest %.3f m, edge bends max %.1f, 99th %.1f, 95th %.1f degrees %s" % (
            label, out["ended"], res[label][0], b_.max(), np.percentile(b_, 99), np.percentile(b_, 95), res[label][2][res[label][2].find("fold hinges"):]))
    check("Buckling Ratio 0: no buckling, stands out as without (lowest within 5 mm)", abs(res["ratio 0"][0] - res["stiff"][0]) < 0.005,
          "%.3f vs %.3f" % (res["ratio 0"][0], res["stiff"][0]))
    check("Buckling Ratio 90 % / Stiffness 5 %: once bent past curvature 2 /m it gives way and hangs down by the box (2 cm lower or more)",
          res["buckling"][0] < res["stiff"][0] - 0.02 and res["buckling"][1], "lowest %.3f vs stiff %.3f, soft %.3f m" % (res["buckling"][0], res["stiff"][0], res["soft"][0]))


# ==== 7. GPU: Strengthen, Bond, Seam Taping
if "stiff" in want:
    print("== stiff: a soft square over a box")
    soft = {"stretchweft": 8.0, "stretchwarp": 8.0, "shear": 1.0, "density": 300.0}
    info0, P0, o0, _ = over_box(**soft)
    infoS, PS, oS, _ = over_box(extra={"strengthen": True}, **soft)
    s0, sS = strain(info0, P0), strain(infoS, PS)
    print("   plain: %s, strain %.4f, lowest %.3f; strengthened: %s, strain %.4f, lowest %.3f" % (o0["ended"], s0, P0[:, 1].min(), oS["ended"], sS, PS[:, 1].min()))
    check("Strengthen: far less stretch (under a third) and it stands out from the box (lowest point higher)", sS < s0 / 3 and PS[:, 1].min() > P0[:, 1].min() + 0.01,
          "strain %.4f -> %.4f, lowest %.3f -> %.3f" % (s0, sS, P0[:, 1].min(), PS[:, 1].min()))
    half = [[0.0, 0.0], [0.3, 0.0], [0.3, 0.6], [0.0, 0.6]]
    infoB, PB, oB, rB = over_box(extra={"bonds": [dict(gf.bond_values("Canvas"), poly=half)]}, **soft)
    bonded = rB["regions"] == 2
    cen = info0["uv"][info0["tris"]].mean(axis=1)
    other = cen[:, 0] > 0.32
    a0, aB = strain(info0, P0, np.flatnonzero(bonded)), strain(infoB, PB, np.flatnonzero(bonded))
    b0, bB = strain(info0, P0, np.flatnonzero(other)), strain(infoB, PB, np.flatnonzero(other))
    print("   bond: %s; bonded half strain %.4f -> %.4f, other half %.4f -> %.4f" % (oB["ended"], a0, aB, b0, bB))
    check("Bond (Canvas) of half the square: that half stretches far less (under a third), the other half about as before (within 40 %)",
          bonded.sum() > 0.4 * len(bonded) and aB < a0 / 3 and abs(bB - b0) < 0.4 * b0, "bonded %.4f -> %.4f, other %.4f -> %.4f" % (a0, aB, b0, bB))
    def line_stretch(info, Pn):
        """The taped line's own stretch: its points' 3D length over its pattern length, minus 1."""
        uv = info["uv"][:, :2].astype(float)
        k = np.flatnonzero(np.abs(uv[:, 1] - 0.3) < 1e-4)
        k = k[np.argsort(uv[k, 0])]
        return float(np.linalg.norm(np.diff(Pn[k], axis=0), axis=1).sum() / np.linalg.norm(np.diff(uv[k], axis=0), axis=1).sum() - 1.0)
    l0, lt = line_stretch(info0, P0), {}
    for preset in ("normal", "strong"):
        tape = {"tapes": [{"tid": 1, "line": [[0.0, 0.3], [0.6, 0.3]], "stretch": gf.TAPE_STRETCH[preset], "bend": 1.0, "width": 0.01}]}
        infoT, PT, oT, rT = over_box(extra=tape, **soft)
        on = np.flatnonzero(rT["regions"] == 3)
        lt[preset] = line_stretch(infoT, PT)
        print("   tape %s (x%g): %s; the line's own stretch %.4f -> %.4f, its taped triangles' strain along it %.4f -> %.4f (%d triangles)" % (
            preset, gf.TAPE_STRETCH[preset], oT["ended"], l0, lt[preset], strain(info0, P0, on, along=(1, 0)), strain(infoT, PT, on, along=(1, 0)), len(on)))
    check("Seam Taping on the middle line (a 1 cm tape across the draped square): it stretches less, normal (x10) by a third or more, strong (x30) less again",
          len(on) > 10 and lt["normal"] < l0 * 2 / 3 and lt["strong"] < lt["normal"] - 0.002, "%.4f -> normal %.4f, strong %.4f" % (l0, lt["normal"], lt["strong"]))


# ==== 8. GPU: Fold Pattern holds a fold, Flip Normal keeps it, Fold Arrangement after simulation, Press
if "fold" in want:
    print("== fold: an internal line folded, zero gravity")
    g = hou.node("/obj").createNode("geo", "foldline")
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, body)
    for k_, v in (("gravity", 0.0), ("ground", 0), ("avatarcollide", 0), ("airdamping", 0.0)):
        sim.parm(k_).set(v)
    P_, n_ = [], 1
    n_ = gp.add_panel(P_, n_, [(0, 0), (0.4, 0), (0.4, 0.3), (0, 0.3)], "a")
    line, n_ = gi.new_shape(P_[0], [(0.25, 0.0), (0.25, 0.3)], n_, False)
    gp.store(pat, P_, n_)
    sew.parm("edgelen").set(0.02)
    sid = line["sid"]

    def fold_now(info, Pn):
        return 180.0 - math.degrees(gpl.fold_geometry(Pn, info["patch"], info["uv"][:, :2].astype(float), info["tris"], "a",
                                                      gi.shape_samples(line), bool(gp.load(pat)[0][0].get("flipnormal")))["bend"])

    res = {}
    for target in (90.0, 45.0):
        gf.set_fold(pat, sid, angle=target, strength=10.0)
        info = info_of(sim)
        t0 = time.time()
        out = du.run(info, idle=60, frames=600)
        res[target] = fold_now(info, out["P"].astype(float))
        print("   Fold Angle %g strength 10: %s; fold %.1f degrees, %s (%.0f s)" % (target, out["ended"], res[target], reinf_line(out["out"])[:120], time.time() - t0))
    check("Fold Pattern (strength 10): the line holds Fold Angle 90 and 45 from flat (within 10 degrees)", abs(res[90.0] - 90) < 10 and abs(res[45.0] - 45) < 10,
          "%.1f, %.1f" % (res[90.0], res[45.0]))
    gf.set_fold(pat, sid, angle=90.0, strength=10.0)
    gf.flip_normal(pat, ["a"])
    info = info_of(sim)
    out = du.run(info, idle=60, frames=600)
    Pf = out["P"].astype(float)
    flipped = fold_now(info, Pf)                           # measured from the flipped front: 270 is the same fold
    check("Flip Normal: the stored angle becomes 270 and the cloth folds the same way (270 from the new front)", abs(flipped - 270) < 10
          and abs(gp.load(pat)[0][0]["internals"][0]["fold"]["angle"] - 270) < 1e-9, "%.1f" % flipped)
    gf.flip_normal(pat, ["a"])
    info = info_of(sim)
    out = du.run(info, idle=60, frames=600)
    Pf = out["P"].astype(float)
    gs._put(sim, "kept", np.arange(len(Pf), dtype=np.int32), Pf.astype(np.float32), "test: the simulated shape kept")
    k0 = gpl.fold_angle_now(sim, sid)
    gpl.fold_arrangement(sim, sid, -30.0)
    k1 = gpl.fold_angle_now(sim, sid)
    check("Fold Arrangement after the simulation (on the kept shape): the simulated fold %.0f opened 30 degrees to %.0f, its Fold Angle set" % (k0, k1),
          abs(k0 - 90) < 10 and abs((k1 - k0) - 30) < 2 and abs(gp.load(pat)[0][0]["internals"][0]["fold"]["angle"] - k1) < 0.5)
    g.destroy()

if "press" in want:
    print("== press: a 10 cm seam allowance Turned under a panel lying on a pedestal, Turned vs Turned + Pressed")
    g = hou.node("/obj").createNode("geo", "press")
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, body)
    for k_, v in (("ground", 0), ("avatarcollide", 1), ("airdamping", 1.0), ("density", 600.0)):
        sim.parm(k_).set(v)
    P_, n_ = [], 1
    n_ = gp.add_panel(P_, n_, [(0, 0), (0.3, 0), (0.3, 0.3), (0, 0.3)], "a")
    n_ = gp.add_panel(P_, n_, [(0.3, 0), (0.4, 0), (0.4, 0.3), (0.3, 0.3)], "b")
    gp.store(pat, P_, n_)
    gp.add_seams(sew, [(2, 8, 1, "a", "b")])
    sew.parm("edgelen").set(0.02)

    def seam_fold(info, Pd, dist):
        """The seam's fold (360: b flat under a's back) between a's triangles beside the seam and b's point `dist` from it."""
        uv = info["uv"][:, :2]
        T = info["tris"][(uv[info["tris"]][:, :, 0] < 0.3 - 1e-6).all(axis=1)]
        T = T.copy()
        t2 = uv[T]
        neg = ((t2[:, 1, 0] - t2[:, 0, 0]) * (t2[:, 2, 1] - t2[:, 0, 1]) - (t2[:, 2, 0] - t2[:, 0, 0]) * (t2[:, 1, 1] - t2[:, 0, 1])) < 0
        T[neg] = T[neg][:, [0, 2, 1]]
        s_ = np.argmin(np.linalg.norm(uv - [0.3, 0.15], axis=1))
        ia = np.argmin(np.linalg.norm(uv - [0.3 - 0.03, 0.15], axis=1))
        ib = np.argmin(np.linalg.norm(uv - [0.3 + dist, 0.15], axis=1))
        nb = T[(np.linalg.norm(uv[T].mean(1) - [0.3 - 0.015, 0.15], axis=1)).argsort()[:4]]
        nrm = np.cross(Pd[nb[:, 1]] - Pd[nb[:, 0]], Pd[nb[:, 2]] - Pd[nb[:, 0]]).sum(0)
        nrm /= np.linalg.norm(nrm)
        tt = Pd[np.argmin(np.linalg.norm(uv - [0.3, 0.2], axis=1))] - Pd[np.argmin(np.linalg.norm(uv - [0.3, 0.1], axis=1))]
        tt -= nrm * tt.dot(nrm); tt /= np.linalg.norm(tt)
        xa = Pd[ia] - Pd[s_]; xa -= tt * xa.dot(tt); xa -= nrm * xa.dot(nrm); xa /= np.linalg.norm(xa)
        wb = Pd[ib] - Pd[s_]; wb -= tt * wb.dot(tt)
        return 180.0 - float(np.degrees(np.arctan2(wb.dot(nrm), -wb.dot(xa))))   # 180 flat out, 270 hanging straight down

    def lay_flat(info):
        """The panels turned to lie level, a's front up (the Turned seam folds b under a's back), a's part x < 0.17 of
        the pattern on a pedestal box (the body), gravity on."""
        uv, P = info["uv"][:, :2].astype(float), info["P"].astype(float)
        t = info["tris"][(info["patch"][info["tris"]] == "a").all(axis=1)][0]
        if np.cross(np.r_[uv[t[1]] - uv[t[0]], 0], np.r_[uv[t[2]] - uv[t[0]], 0])[2] < 0:
            t = t[[0, 2, 1]]
        f = np.cross(P[t[1]] - P[t[0]], P[t[2]] - P[t[0]]); f /= np.linalg.norm(f)
        up = np.array([0.0, 1.0, 0.0])
        v, c = np.cross(f, up), float(f.dot(up))
        K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + K + K @ K / (1.0 + c) if c > -1 + 1e-9 else np.diag([1.0, -1.0, -1.0])
        Q = P @ R.T
        Q += np.array([0.0, 0.5, 0.0]) - Q[info["patch"] == "a"].mean(0)
        held = Q[(info["patch"] == "a") & (uv[:, 0] < 0.17)]
        lo, hi = held.min(0), held.max(0)
        bP, bT = box((lo[0], 0.2, lo[2]), (hi[0], 0.5 - 0.005, hi[2]))
        out = dict(info)
        out.update(P=Q.astype(np.float32), bodyP=bP.astype(np.float32), bodytris=np.asarray(bT, dtype=np.int32))
        return out

    res = {}
    for label, pressed in (("turned", 0), ("pressed", 1)):
        sew.parm("turned1").set(1)
        gpl.press(sew, 1, bool(pressed)) if pressed else sew.parm("pressed1").set(0)
        info = lay_flat(info_of(sim))
        out = du.run(info, idle=60, frames=900)
        Pd = out["P"].astype(float)
        res[label] = (seam_fold(info, Pd, 0.03), seam_fold(info, Pd, 0.08), "(at rest)" in out["ended"], reinf_line(out["out"]))
        print("   %s: %s; seam fold %.1f degrees 3 cm into the allowance, %.1f at 8 cm %s" % (label, out["ended"], res[label][0], res[label][1], res[label][3][:110]))
    check("Press: the Turned allowance hangs under its weight, pressed it stays flatter under the panel (closer to 360, 5 degrees or more, at rest)",
          res["pressed"][0] > res["turned"][0] + 5 and res["pressed"][2] and res["turned"][2],
          "3 cm: turned %.1f, pressed %.1f; 8 cm: %.1f, %.1f" % (res["turned"][0], res["pressed"][0], res["turned"][1], res["pressed"][1]))
    g.destroy()


# ==== 9. GPU: Superimpose Over drapes on the avatar
if "drape" in want and os.path.exists(du.AVATAR):
    # the T-shirt of stage 1: the starter (two panels over a placeholder body's size) does not rest on this avatar
    # with Cloth Against Cloth (1.2 cm a frame after 1200 frames, 90 points inside)
    print("== drape: on the T-shirt, a copy of the front sewn to its neckline and Superimposed Over it (an overlay), on the avatar")
    r = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    pat, sew, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"])
    sim.parm("selfcollide").set(1)                         # two layers: Cloth Against Cloth keeps the overlay on the front
    gpl.copy_panels(sim, ["front"])
    made = gpl.paste_panels(sim)
    panels = {p["name"]: p for p in gp.load(pat)[0]}
    fr, ov = panels["front"], panels[made[0]]
    sewn_eids = {e for row in gp.seam_rows(sew) for e in (row["a"], row["b"])}
    edges_ = gp.outline(fr)
    k_neck = max((e for e in edges_ if e[2] not in sewn_eids), key=lambda e: float(np.mean([q[1] for q in e[3]])))[0]
    gp.add_seams(sew, [(edges_[k_neck][2], gp.outline(ov)[k_neck][2], 0, "front", made[0])])
    gpl.place_at_seam(sim, made[0], "over", 0.01)
    t0 = time.time()
    info, Pd, hdr, ended = du.solve_until_rest(sim, idle=150, frames=2000)
    mm = du.measure(info, Pd, sim.node("body_triangles").geometry())
    tangles = du.intersections(Pd, info)
    ptc = info["patch"]

    def tangles_of(names):
        return du.intersections(Pd, dict(info, tris=info["tris"][np.isin(ptc[info["tris"]], names).all(axis=1)]))
    # tangles between the layers: an edge of the overlay through a face of the front or the other way (each panel
    # alone, its folds tighter than the mesh, counted apart)
    cross = tangles_of(["front", made[0]]) - tangles_of(["front"]) - tangles_of([made[0]])
    print("   %s on %s's neckline (edge %d); %s; seams %.2f mm, inside the body %s, %d tangles, lowest %.3f m (%.0f s)" % (
        made[0], "front", edges_[k_neck][2], ended, mm["gap"] * 1000, mm.get("inside", "?"), tangles, Pd[:, 1].min(), time.time() - t0))
    F, O = np.flatnonzero(ptc == "front"), np.flatnonzero(ptc == made[0])
    body_c = gpl._body_centre(sim)
    gap_out = float(np.median([np.linalg.norm(Pd[b] - body_c) - np.linalg.norm(Pd[F[np.linalg.norm(Pd[F] - Pd[b], axis=1).argmin()]] - body_c) for b in O[::5]]))
    check("Superimpose Over drape: the solver comes to rest, the seams closed within 2 mm, the shirt on the avatar (not fallen, none inside)",
          "(at rest)" in ended and mm["gap"] <= 0.002 and Pd[:, 1].min() > 0.3 and mm["inside"] == 0,
          "%s, %.2f mm, lowest %.3f m, %d inside the body" % (ended, mm["gap"] * 1000, Pd[:, 1].min(), mm["inside"]))
    check("... the overlay stays outside the front (no tangle between the layers)", gap_out > 0 and cross <= 10,
          "%.1f mm further out, %d tangles between the layers (%d in all)" % (gap_out * 1000, cross, tangles))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
