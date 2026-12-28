"""Headless checks of ladder stage 3 wave 3A (the pleated skirt): Pleats, Pleats Fold, Pleats Sewing, Slash & Spread,
Elastic and M:N Segment / Free Sewing (garment_pleats.py, the pattern tool's mixin garment_pleats_state.py, the sewing
tool houdini/viewer_states/garment_sew_pick.py, the cloth solver garment_link.py).  docs/md_comparison.md rows 396,
410, 411, 503, 547, 548.

  pleats     the Pleats tool with made-up clicks (two outline points, the side) and the Pleats window: Knife / Box /
             Accordion, Number, Depth, Interval, Reverse Direction, Fold Angles and Strength.  The panel is wider by
             the pleats, the fold lines carry their angles, the waistband seam is sewn again over what shows (a
             Knife / Box pleat's two ends meet at one place of the band), Accordion over every segment; the mesh gets
             the fold lines (the solver's hinges).
  fold       the Pleats Fold tool: a stroke across internal lines gives them the type's angles in its order (Reverse
             Direction swaps), the lines drawn yellow (outside, toward 0) / light blue (inside, toward 360).
  pleatsew   Pleats Sewing in the sewing tool: a band sewn to a box-pleated top, only to its visible segments, the
             seams one M:N group (Edit Sewing selects them together).
  mn         M:N Segment Sewing (M = 2 edges 120 + 180 mm, N = 3 edges of 100 mm; Enter, Enter) and M:N Free Sewing
             (2 : 3 stretches): both sides cut in exact proportion, one group.
  slash      Slash & Spread with the tool and the Spread window: one side by an angle (dragged), both sides, by a
             distance, along an internal line; smooth outline (one curve, the seam stretched over it) and straight
             (a new segment, sewn on with the hem).
  elastic    the Elastic window on selected segments: on / Strength / Ratio, Length, Entire Length; garment_extra
             and the solver's springs (rest = Ratio of the pattern length).
  elasticgpu (GPU, zero gravity) a 500 mm waist tube with an elastic on its top: Ratio 60 % shrinks it to about
             300 mm and gathers the cloth under it, 150 % stretches it to about 750 mm, a weak Strength less.
  pleatsgpu  (GPU, zero gravity) Knife pleats with the band sewn again by Pleats, Box pleats sewn by Pleats Sewing,
             Accordion pleats: each fold line folds toward its angle and holds, the band seams close, a pleat's two
             ends meet at the band.
  mngpu      (GPU, zero gravity) M:N Segment 2:3 and M:N Free 2:3 sewn, simulated: every pair closed within 2 mm.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_pleats_elastic_mn.py [section ...]   (exit code 1 when a check fails)"""
import copy
import math
import os
import sys
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_pattern as gp
import garment_internal as gi
import garment_shape as gs
import garment_fabric as gf
import garment_place as gplace
import garment_pleats as gpl
import garment_pleats_state
import garment_pattern_edit
import garment_sew_pick
import drape_util as du

SECTIONS = ("pleats", "fold", "pleatsew", "mn", "slash", "elastic", "elasticgpu", "pleatsgpu", "mngpu")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
GAP = 0.002
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


def near(a, b, tol=1e-6):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def panel(P, name):
    return next(p for p in P if p["name"] == name)


# ---- made-up viewers, dialogs and events (as tests/test_pattern_ops_sew.py)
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

    def draw(self, *args):
        pass


class Settings(object):
    def __init__(self):
        self.grid = True

    def displayOrthoGrid(self):
        return self.grid

    def setDisplayOrthoGrid(self, on):
        self.grid = on


class Viewport(object):
    """A front view, 1000 pixels a metre; rays go along -Z from z = 3."""
    def __init__(self):
        self.scale, self.st = 1000.0, Settings()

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
    def __init__(self, shift=False, ctrl=False, key="", down=None):
        self.shift, self.ctrl, self.key, self.down = shift, ctrl, key, down

    def keyString(self):
        return self.key

    def isKeyDown(self):
        return self.down is True

    def isKeyUp(self):
        return self.down is False


class Event(object):
    def __init__(self, reason, x=0.0, y=0.0, shift=False, ctrl=False, key="", down=None):
        self.r, self.o, self.dev = reason, (x, y, 3.0), Device(shift, ctrl, key, down)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.o), hou.Vector3(0, 0, -1)

    def device(self):
        return self.dev


R = hou.uiEventReason
for mod in (garment_pattern_edit, garment_sew_pick, garment_pleats_state):
    mod.hou = Hou()
ui = Hou.ui
gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here


class Driver(object):
    def __init__(self, state, menu=None):
        self.s, self.menu_name = state, menu

    def ev(self, reason, x, y, **kw):
        if reason in (R.Start, R.Picked):
            self.s.acted, self.s.drag_end = 0.0, 0.0
        return self.s.onMouseEvent({"ui_event": Event(reason, x, y, **kw)})

    def click(self, x, y, **kw):
        return self.ev(R.Picked, x, y, **kw)

    def key(self, k):
        return self.s.onKeyEvent({"ui_event": Event(R.Located, key=k)})

    def rclick(self, x, y):
        self.ev(R.Located, x, y)
        self.s.onMenuPreOpen({"menu": self.menu_name or garment_pattern_edit.MENU, "menu_states": {}, "menu_item_states": {}})

    def menu(self, item, **kw):
        kw["menu_item"] = item
        self.s.onMenuAction(kw)


def chain(name, selfcollide=False):
    """A Garment Pattern -> Sew -> Mesh -> Sim chain in a new geo node (sim: no gravity, ground or avatar in reach;
    selfcollide: Cloth Against Cloth, so folded layers keep apart)."""
    g = hou.node("/obj").createNode("geo", name)
    pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
    mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
    body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
    sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, body)
    for k_, v in (("gravity", 0.0), ("ground", 0), ("avatarcollide", 0), ("selfcollide", int(selfcollide))):
        sim.parm(k_).set(v)
    return g, pat, sew, mesh, sim


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def skirt_band(x=0.0, w=0.3):
    """Panel skirt (w x 0.2, ids 1-4; its top, edge 3, runs right to left) and band (w x 0.05 above it, ids 5-8; its
    bottom, edge 5, runs left to right)."""
    P, n = [], 1
    n = gp.add_panel(P, n, [(x, 0), (x + w, 0), (x + w, 0.2), (x, 0.2)], "skirt")
    n = gp.add_panel(P, n, [(x, 0.25), (x + w, 0.25), (x + w, 0.3), (x, 0.3)], "band")
    return P, n


def edge_ends(p, eid):
    run = gp.run_of(p, eid)
    pts = p["pts"]
    return (pts[run[0]][0], pts[run[0]][1]), (pts[run[-1]][0], pts[run[-1]][1])


def sewn_x(P, row, side="a"):
    """The x span (lo, hi) of a seam's stretch on a straight horizontal edge."""
    p = panel(P, row["panel" + side])
    (x0, _), (x1, _) = edge_ends(p, row[side])
    r = row["r" + side]
    a, b = x0 + (x1 - x0) * r[0], x0 + (x1 - x0) * r[1]
    return (min(a, b), max(a, b))


def tiles(spans, lo, hi, tol=1e-6):
    """The spans cover lo - hi end to end with neither gap nor overlap."""
    s = sorted(spans)
    return bool(s) and abs(s[0][0] - lo) < tol and abs(s[-1][1] - hi) < tol and all(abs(s[k][1] - s[k + 1][0]) < tol for k in range(len(s) - 1))


def pleat_lines(p):
    """[(x of the fold line, angle, strength)] of a panel's pleat lines (vertical), sorted by x."""
    return sorted((round(s["pts"][0][0], 6), s["fold"]["angle"], s["fold"]["strength"]) for s in p.get("internals") or () if s.get("kind") == "pleat")


# the pattern tool
pviewer = Viewer()
state = garment_pattern_edit.State(garment_pattern_edit.NAME, pviewer)
m = Driver(state)


def fresh(pat, P, n, seams=()):
    gp.store(pat, P, n, {})
    sew = gp.downstream(pat)
    sew.parm("seams").set(0)
    gp.add_seams(sew, list(seams))
    if state.node is not pat:
        state.onEnter({"node": pat})
    state._load()
    state.sel_pts, state.sel_edges, state.sel_panels = set(), set(), set()
    state.pl = None
    return sew


def band_spans(P, sew, skirt="skirt"):
    """(skirt spans sewn, band spans sewn, rows) of the seams between skirt and band."""
    rows = [r for r in gp.seam_rows(sew) if {r["panela"], r["panelb"]} == {skirt, "band"}]
    sk, bd = [], []
    for r in rows:
        s_side, b_side = ("a", "b") if r["panela"] == skirt else ("b", "a")
        sk.append(sewn_x(P, r, s_side)); bd.append(sewn_x(P, r, b_side))
    return sk, bd, rows


# ==== 1. Pleats
if "pleats" in want or "pleatsgpu" in want:
    pg, ppat, psew, pmesh, psim = chain("pleats", selfcollide=True)

if "pleats" in want:
    print("== pleats: the Pleats tool on a skirt sewn to a waistband")
    P, n = skirt_band()
    fresh(ppat, P, n, [(3, 5, 1, "skirt", "band")])
    state._tool("pleats")
    m.click(0.15, 0.2)
    m.click(0.15, 0.0)
    ui.answers[:] = [lambda shown: (0, ("knife", "2", "20", "20", "0", "360", "0", "10"))]
    m.click(0.25, 0.1)
    P = gp.load(ppat)[0]
    sk = panel(P, "skirt")
    check("Pleats tool: reference line from two outline clicks, the side clicked, the Pleats window (8 fields)",
          ui.asked[-1][0] == "Pleats" and len(ui.asked[-1][1]) == 8 and state.pl is None, str(ui.asked[-1][:2]))
    xs = [p[0] for p in sk["pts"]]
    check("Knife x2, depth 20, interval 20: the right side moved out by W = 2 x 40 + 20 = 100 mm (the pattern 400 mm wide)",
          abs(max(xs) - 0.4) < 1e-6 and abs(min(xs)) < 1e-6, "%.4f - %.4f" % (min(xs), max(xs)))
    lines = pleat_lines(sk)
    check("... fold lines at 150 / 170 / 190 / 210 / 230 / 250 mm, Inside 360, Outside 0, the pleat's return flat (180), Strength 10",
          [l[0] for l in lines] == [0.15, 0.17, 0.19, 0.21, 0.23, 0.25] and [l[1] for l in lines] == [360, 0, 180, 360, 0, 180] and all(l[2] == 10 for l in lines),
          str(lines))
    rec = sk["pleats"][0]
    check("... the panel records the pleats (kind, count, depth, interval, lines, strip, hidden)", rec["kind"] == "knife" and rec["count"] == 2
          and abs(rec["depth"] - 0.02) < 1e-12 and len(rec["lines"]) == 6 and len(rec["strip"]) == 10 and len(rec["hidden"]) == 8, str(rec))
    skx, bdx, rows = band_spans(P, psew)
    hidden_sewn = [r for r in rows if r["a"] in rec["hidden"] or r["b"] in rec["hidden"]]
    check("... the waistband seam sewn again over what shows: 0-150, 190-210, 250-400 mm of the skirt; the band covered end to end",
          sorted((round(a, 6), round(b, 6)) for a, b in skx) == [(0.0, 0.15), (0.19, 0.21), (0.25, 0.4)] and tiles(bdx, 0.0, 0.3) and not hidden_sewn
          and not psew.errors(), "%s | %s" % (skx, bdx))
    meet = sorted(bdx)
    check("... a pleat's two ends meet at one place of the band (its start at 150 and its return at 190 mm share it)",
          abs(meet[0][1] - meet[1][0]) < 1e-9 and abs(meet[1][1] - meet[2][0]) < 1e-9, str(meet))
    geos = state._pleats_geos()
    check("... drawn: outside folds yellow (2 lines), inside light blue (2), the flat returns not",
          len(geos["foldout"].prims()) == 2 and len(geos["foldin"].prims()) == 2, "%d / %d" % (len(geos["foldout"].prims()), len(geos["foldin"].prims())))
    info = info_of(psim)
    hinge_x = sorted({round(float(x), 3) for x in info["uv"][np.asarray(info.get("hinges", np.zeros((0, 4))))[:, :2].astype(int).ravel(), 0]}) if len(info.get("hinges", ())) else []
    check("... Garment Mesh puts the fold lines in the mesh, the solver gets their hinges (the flat ones need none)", not pmesh.errors() and len(info.get("hinges", ())) > 0
          and {0.15, 0.17, 0.21, 0.23} <= set(hinge_x), str(hinge_x))

    # Box, by the window's options, the left side
    P, n = skirt_band()
    fresh(ppat, P, n, [(3, 5, 1, "skirt", "band")])
    info = state.make_pleats("skirt", (0.15, 0.2), (0.15, 0.0), (0.05, 0.1), opts={"kind": "box", "count": 2, "depth": 15.0, "interval": 20.0, "reverse": False,
                                                                               "inside": 360.0, "outside": 0.0, "strength": 10.0})
    P = gp.load(ppat)[0]
    sk = panel(P, "skirt")
    lines = pleat_lines(sk)
    check("Box x2, depth 15, interval 20, the left side: it moved out by W = 2 x 60 + 20 = 140 mm, lines (from the reference line out) in / out / out / in",
          abs(min(p[0] for p in sk["pts"]) + 0.14) < 1e-6 and [l[0] for l in lines] == [0.01, 0.025, 0.055, 0.07, 0.09, 0.105, 0.135, 0.15]
          and [l[1] for l in lines][::-1] == [360, 0, 0, 360, 360, 0, 0, 360], str(lines))
    skx, bdx, rows = band_spans(P, psew)
    check("... the band sewn again to what shows (the moved part -140 - 10, the interval 70 - 90, the part that stays 150 - 300 mm), end to end",
          sorted((round(a, 6), round(b, 6)) for a, b in skx) == [(-0.14, 0.01), (0.07, 0.09), (0.15, 0.3)] and tiles(bdx, 0.0, 0.3) and info["resewn"] == 3,
          str(skx))
    rev = gpl.fold_angles("box", True)
    check("... Reverse Direction swaps inside and outside (Box: out / in / in / out)", list(rev) == [0, 360, 360, 0], str(rev))

    # Accordion by the tool, interval 0
    P, n = skirt_band()
    fresh(ppat, P, n, [(3, 5, 1, "skirt", "band")])
    state._tool("pleats")
    m.click(0.1, 0.2)
    m.click(0.1, 0.0)
    ui.answers[:] = [lambda shown: (0, ("accordion", "3", "10", "0") + shown[4:])]
    m.click(0.2, 0.1)
    P = gp.load(ppat)[0]
    sk = panel(P, "skirt")
    lines = pleat_lines(sk)
    skx, bdx, rows = band_spans(P, psew)
    check("Accordion x3, depth 10: W = 60 mm, seven lines alternating in / out (shared lines once), nothing hidden",
          [l[0] for l in lines] == [0.1, 0.11, 0.12, 0.13, 0.14, 0.15, 0.16] and [l[1] for l in lines] == [360, 0, 360, 0, 360, 0, 360]
          and sk["pleats"][0]["hidden"] == [], str(lines))
    check("... the band sewn again over every segment of the strip (8 seams), end to end", len(rows) == 8 and tiles(bdx, 0.0, 0.3)
          and tiles(skx, 0.0, 0.36), "%d rows %s" % (len(rows), sorted(skx)))
    # Reverse Knife
    P, n = skirt_band()
    fresh(ppat, P, n)
    state.make_pleats("skirt", (0.15, 0.2), (0.15, 0.0), (0.25, 0.1), opts={"kind": "knife", "count": 1, "depth": 20.0, "interval": 0.0, "reverse": True,
                                                                         "inside": 330.0, "outside": 30.0, "strength": 15.0})
    lines = pleat_lines(panel(gp.load(ppat)[0], "skirt"))
    check("Knife, Reverse Direction, Inside 330 / Outside 30, Strength 15: flat / out / in", [l[1] for l in lines] == [180, 30, 330] and all(l[2] == 15 for l in lines), str(lines))
    m.key("esc")
    state._tool("pleats")
    m.click(0.1, 0.2)
    m.key("del")
    check("Pleats tool: Delete takes the first point back (nothing picked)", state.pl is None)
    m.click(0.1, 0.2)
    m.click(0.5, 0.5)
    check("... a second point off the outline is refused (the first kept)", state.pl is not None and "b" not in state.pl)
    m.key("esc")
    check("... Esc cancels", state.pl is None)

# ==== 2. Pleats Fold
if "fold" in want:
    print("== fold: the Pleats Fold tool")
    fg, fpat, fsew, fmesh, fsim = chain("pleatsfold")
    P, n = [], 1
    n = gp.add_panel(P, n, [(0, 0), (0.4, 0), (0.4, 0.3), (0, 0.3)], "pf")
    sids = []
    for x in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3):
        s, n = gi.new_shape(P[0], [(x, 0.0), (x, 0.3)], n, False)
        sids.append(s["sid"])
    fresh(fpat, P, n)
    state._tool("pleatsfold")
    m.click(0.02, 0.15)
    ui.answers[:] = [lambda shown: (0, ("box", "0", "360", "0", "12"))]
    m.click(0.33, 0.16)
    folds = [(s["sid"], s["fold"]["angle"], s["fold"]["strength"]) for s in gp.load(fpat)[0][0]["internals"]]
    check("Pleats Fold (Box): the six lines the stroke crosses get in / out / out / in, in / out in its order, Strength 12",
          ui.asked[-1][0] == "Pleats Fold" and [f[1] for f in folds] == [360, 0, 0, 360, 360, 0] and all(f[2] == 12 for f in folds), str(folds))
    geos = state._pleats_geos()
    check("... drawn yellow (outside, 3 lines) and light blue (inside, 3 lines)", len(geos["foldout"].prims()) == 3 and len(geos["foldin"].prims()) == 3)
    check("... the colours: toward 0 yellow, toward 360 light blue, flat none", gpl.fold_color(0) == (1.0, 0.9, 0.1) and gpl.fold_color(90) == (1.0, 0.9, 0.1)
          and gpl.fold_color(360) == (0.45, 0.8, 1.0) and gpl.fold_color(180) is None)
    got = state.fold_pleats("pf", (0.33, 0.2), (0.02, 0.2), opts={"kind": "knife", "reverse": True, "inside": 360.0, "outside": 0.0, "strength": 8.0})
    folds = [s["fold"]["angle"] for s in gp.load(fpat)[0][0]["internals"]]
    check("... Knife, Reverse Direction, a stroke from right to left: from the right flat / out / in, flat / out / in", folds[::-1] == [180, 0, 360, 180, 0, 360]
          and [g[0] for g in got] == sids[::-1], str(folds))
    geos = state._pleats_geos()
    check("... the flat ones no longer drawn", len(geos["foldout"].prims()) == 2 and len(geos["foldin"].prims()) == 2)
    out = gpl.pleats_fold_node(fpat, "pf", (0.0, 0.05), (0.12, 0.05), kind="accordion")
    check("pleats_fold on the node (Accordion, the first two lines)", out == [(sids[0], 360.0), (sids[1], 0.0)], str(out))
    fg.destroy()

# ==== 3. Pleats Sewing
if "pleatsew" in want or "pleatsgpu" in want:
    sg, spat, ssew, smesh, ssim = chain("pleatsew", selfcollide=True)


def box_for_sewing(depth=0.015):
    """Box pleats x2 (interval 20 mm) on the skirt's top right of x 150 mm, the band not sewn."""
    P, n = skirt_band()
    gp.store(spat, P, n, {})
    ssew.parm("seams").set(0)
    return gpl.pleats_node(spat, "skirt", (0.15, 0.2), (0.15, 0.0), (0.25, 0.1), kind="box", count=2, depth=depth, interval=0.02)


def sew_tool(sew):
    st = garment_sew_pick.State(garment_sew_pick.NAME, Viewer())
    st.node = sew
    st._refresh()
    st._set_snap(True)                                     # Snap to Pattern: a click near an end takes the end
    return st, Driver(st)


if "pleatsew" in want:
    print("== pleatsew: Pleats Sewing of a band to box pleats")
    box_for_sewing()
    ss, s = sew_tool(ssew)
    ss._tool("pleatsew")
    s.click(0.0015, 0.25)
    s.click(0.2985, 0.25)
    check("Pleats Sewing: the band's stretch, then the pleats", ss.chain is not None and ss.chain["side"] == 1, str(ss.chain))
    s.click(0.0015, 0.2)
    s.click(0.4385, 0.2)
    P = gp.load(spat)[0]
    rec = panel(P, "skirt")["pleats"][0]
    skx, bdx, rows = band_spans(P, ssew)
    check("... sewn to what shows of the pleats only (0-150, 210-230, 290-440 mm), the band end to end, nothing on a folded segment",
          sorted((round(a, 6), round(b, 6)) for a, b in skx) == [(0.0, 0.15), (0.21, 0.23), (0.29, 0.44)] and tiles(bdx, 0.0, 0.3)
          and not any(r["a"] in rec["hidden"] or r["b"] in rec["hidden"] for r in rows) and not ssew.errors(), "%s | %s" % (sorted(skx), sorted(bdx)))
    groups = {gpl.group_of(ssew, i) for i in range(1, ssew.evalParm("seams") + 1)}
    check("... the three seams are one M:N group", len(groups) == 1 and 0 not in groups, str(groups))
    ss._refresh()
    ss._tool("edit")
    s.click(0.05, 0.25)
    check("Edit Sewing: a click on one selects the whole group", ss._chosen() == {0, 1, 2}, str(ss._chosen()))
    ssew.parm("seams").set(0)
    P = gp.load(spat)[0]
    src = ssew.inputs()[0].geometry()
    prim = {(p.attribValue("panel"), p.attribValue("edgeid")): p.number() for p in src.prims()}
    # a panel without the record: every third segment (MD: three segments a pleat)
    bare = copy.deepcopy(P)
    panel(bare, "skirt").pop("pleats")
    top = [(prim[("skirt", e)], 0.0, 1.0) for e in (9, 10, 11, 12)]
    check("visible(): without the pleats record every third segment shows", gpl.visible(bare, src, top) == [top[2]], str(gpl.visible(bare, src, top)))

# ==== 4. M:N Segment / Free Sewing
if "mn" in want or "mngpu" in want:
    mg, mpat, msew, mmesh, msim = chain("mnsew")


def mn_panels():
    """mA: 120 x 180 mm (edge 1 bottom 120, edge 2 right 180); mB: 100 mm square at x 0.4 (edges 5, 6, 7: bottom,
    right, top)."""
    P, n = [], 1
    n = gp.add_panel(P, n, [(0, 0), (0.12, 0), (0.12, 0.18), (0, 0.18)], "mA")
    n = gp.add_panel(P, n, [(0.4, 0), (0.5, 0), (0.5, 0.1), (0.4, 0.1)], "mB")
    gp.store(mpat, P, n, {})
    msew.parm("seams").set(0)


def free_panels():
    P, n = [], 1
    n = gp.add_panel(P, n, [(0, 0), (0.4, 0), (0.4, 0.2), (0, 0.2)], "fA")
    n = gp.add_panel(P, n, [(0.6, 0), (1.0, 0), (1.0, 0.2), (0.6, 0.2)], "fB")
    gp.store(mpat, P, n, {})
    msew.parm("seams").set(0)


def rounded(rows):
    return sorted((r["a"], r["b"], tuple(round(x, 4) for x in r["ra"]), tuple(round(x, 4) for x in r["rb"])) for r in rows)


def mn_segment_by_tool():
    mn_panels()
    st, d = sew_tool(msew)
    st._tool("mnsew")
    d.click(0.03, 0.0)                                     # nearer the start of each edge: sewn from its start
    d.click(0.12, 0.04)
    d.key("enter")
    side_m = (st.chain["side"], len(st.chain["sides"][0]), st._side_len(0)) if st.chain else None
    d.click(0.42, 0.0)
    d.click(0.5, 0.02)
    d.ev(R.Located, 0.48, 0.1)
    txt = st.text
    d.click(0.48, 0.1)
    d.key("enter")
    return st, d, side_m, txt


def mn_free_by_tool():
    free_panels()
    st, d = sew_tool(msew)
    st._tool("mnfree")
    for x0, x1 in ((0.02, 0.14), (0.16, 0.34)):
        d.click(x0, 0.0); d.click(x1, 0.0)
    d.key("enter")
    for x0, x1 in ((0.62, 0.72), (0.75, 0.85), (0.88, 0.98)):
        d.click(x0, 0.0); d.click(x1, 0.0)
    d.key("enter")
    return st, d


if "mn" in want:
    print("== mn: M:N Segment and Free Sewing")
    st, d, side_m, txt = mn_segment_by_tool()
    check("M:N Segment Sewing: clicks gather M, Enter ends it (2 segments, 300 mm)", side_m is not None and side_m[0] == 1 and side_m[1] == 2 and abs(side_m[2] - 0.3) < 1e-6, str(side_m))
    check("... the difference to M shown while N is picked (two picked and the third under the pointer: 300 / 300 mm, blue)", txt is not None and txt[0].startswith("0.0 (300.0 / 300.0)") and txt[1][2] > txt[1][0], str(txt))
    rows = gp.seam_rows(msew)
    got = rounded(rows)
    want_rows = [(1, 5, (0.0, 0.8333), (0.0, 1.0)), (1, 6, (0.8333, 1.0), (0.0, 0.2)), (2, 6, (0.0, 0.4444), (0.2, 1.0)), (2, 7, (0.4444, 1.0), (0.0, 1.0))]
    check("... Enter sews M (120 + 180) to N (100 + 100 + 100) in exact proportion: four seams", got == want_rows and not msew.errors(), str(got))
    groups = {gpl.group_of(msew, i) for i in range(1, len(rows) + 1)}
    check("... one M:N group", len(groups) == 1 and 0 not in groups, str(groups))
    st._refresh()
    st._tool("edit")
    d.click(0.05, 0.0)
    check("Edit Sewing selects the M:N seams together", st._chosen() == {0, 1, 2, 3}, str(st._chosen()))
    st._tool("mnsew")
    d.click(0.05, 0.0)
    check("... a sewn segment is refused", st.chain is None)
    msew.parm("seams").set(0)
    st._refresh()
    d.click(0.05, 0.0)
    d.click(0.12, 0.08)
    d.key("del")
    check("Delete takes the last segment back", st.chain is not None and len(st.chain["sides"][0]) == 1)
    d.key("esc")
    check("Esc cancels", st.chain is None and not gp.seam_rows(msew))

    st, d = mn_free_by_tool()
    rows = gp.seam_rows(msew)
    got = rounded(rows)
    want_rows = [(1, 5, (0.05, 0.3), (0.05, 0.3)), (1, 5, (0.3, 0.35), (0.375, 0.425)), (1, 5, (0.4, 0.6), (0.425, 0.625)), (1, 5, (0.6, 0.85), (0.7, 0.95))]
    check("M:N Free Sewing 2 : 3 (120 + 180 mm to 3 x 100 mm stretches): Enter, Enter, cut in exact proportion", got == want_rows and not msew.errors(), str(got))
    check("... one M:N group", len({gpl.group_of(msew, i) for i in range(1, len(rows) + 1)} - {0}) == 1)

# ==== 5. Slash & Spread
if "slash" in want:
    print("== slash: Slash & Spread")
    lg, lpat, lsew, lmesh, lsim = chain("slash")

    def kh(seam=True, iline=False):
        """Panel k 400 x 600 (ids 1-4), hem h under it (ids 5-8, top edge 7 runs right to left) sewn to k's bottom."""
        P, n = [], 1
        n = gp.add_panel(P, n, [(0, 0), (0.4, 0), (0.4, 0.6), (0, 0.6)], "k")
        n = gp.add_panel(P, n, [(0, -0.2), (0.4, -0.2), (0.4, -0.1), (0, -0.1)], "h")
        sid = None
        if iline:
            s, n = gi.new_shape(P[0], [(0.2, 0.0), (0.2, 0.6)], n, False)
            sid = s["sid"]
        fresh(lpat, P, n, [(1, 7, 1, "k", "h")] if seam else [])
        return sid

    def corner(P, q):
        return next((p[0], p[1]) for p in panel(P, "k")["pts"] if p[3] == q)

    kh()
    state._tool("slash")
    m.click(0.2, 0.0)
    m.click(0.2, 0.6)
    m.click(0.3, 0.3)
    c, frm = (0.2, 0.6), (0.3, 0.3)
    a = math.radians(20.0)
    to = (c[0] + math.cos(a) * (frm[0] - c[0]) - math.sin(a) * (frm[1] - c[1]), c[1] + math.sin(a) * (frm[0] - c[0]) + math.cos(a) * (frm[1] - c[1]))
    m.ev(R.Located, *to)
    prev = state._spread_preview()
    m.click(*to)
    P = gp.load(lpat)[0]
    k = panel(P, "k")
    br = corner(P, 2)
    want_br = (0.2 + math.cos(a) * 0.2 + math.sin(a) * 0.6, 0.6 + math.sin(a) * 0.2 - math.cos(a) * 0.6)   # (0.4, 0) turned about (0.2, 0.6)
    check("Slash & Spread, one side by the pointer: the right part turned 20 degrees about the pivot (its bottom corner at %.4f, %.4f)" % want_br,
          near(br, want_br, 1e-6) and len(prev) >= 1, "%s" % (br,))
    op = [p for p in k["pts"] if p[2] == gp.CURVE and p[1] < 0.3]       # (the pivot is a curve point of the top)
    gap = math.hypot(op[0][0] - op[1][0], op[0][1] - op[1][1]) if len(op) == 2 else -1
    check("... smooth outline: the opening's two copies are curve points of the one bottom segment, %.1f mm apart (2 x 600 sin 10)" % (gap * 1000),
          len(op) == 2 and abs(gap - 1.2 * math.sin(math.radians(10))) < 1e-6 and len(gp.edges(k)) == 4, str(op))
    rows = gp.seam_rows(lsew)
    check("... the hem stays sewn to the whole bottom", len(rows) == 1 and near(rows[0]["ra"], (0, 1)) and near(rows[0]["rb"], (0, 1)) and not lsew.errors(), str(rows))

    # both sides (the side click on the slash line), the angle in the Spread window, straight outline
    kh()
    state._tool("slash")
    m.click(0.2, 0.0)
    m.click(0.2, 0.6)
    m.click(0.2, 0.3)
    both = state.pl.get("both") if state.pl else None
    ui.answers[:] = [lambda shown: (0, ("", "20", shown[2], "0"))]
    m.menu("spread")
    P = gp.load(lpat)[0]
    k = panel(P, "k")
    br, bl = corner(P, 2), corner(P, 1)
    h = math.radians(10.0)
    check("Both sides (the side click on the slash line), Spread... Angle 20: each side turned 10 degrees, mirror images",
          both is True and ui.asked[-1][0] == "Spread" and near(br, (0.2 + math.cos(h) * 0.2 + math.sin(h) * 0.6, 0.6 + math.sin(h) * 0.2 - math.cos(h) * 0.6), 1e-6)
          and near(bl, (0.4 - br[0], br[1]), 1e-6), "%s %s" % (br, bl))
    rows = gp.seam_rows(lsew)
    skx = [sewn_x(P, r, "b") for r in rows]
    check("... straight outline: the opening a new segment, the hem sewn again over all three parts in proportion",
          len(rows) == 3 and tiles(skx, 0.0, 0.4) and len(gp.edges(k)) == 7 and not lsew.errors(), str([(r["a"], r["ra"], r["rb"]) for r in rows]))

    # by distance, one side (left)
    kh(seam=False)
    state._tool("slash")
    m.click(0.2, 0.0)
    m.click(0.2, 0.6)
    m.click(0.1, 0.3)
    ui.answers[:] = [lambda shown: (0, ("100", "", "0", "0"))]
    m.menu("spread")
    P = gp.load(lpat)[0]
    k = panel(P, "k")
    bottom = sorted((p for p in k["pts"] if p[1] < 0.05), key=lambda p: p[0])
    gaps = [math.hypot(bottom[i + 1][0] - bottom[i][0], bottom[i + 1][1] - bottom[i][1]) for i in range(len(bottom) - 1)]
    check("Spread... Distance 100 mm, the left side: the slash opens exactly 100 mm (angle 2 asin(100 / 1200) = %.2f degrees), the right side stays"
          % math.degrees(2 * math.asin(0.1 / 1.2)), any(abs(g - 0.1) < 1e-6 for g in gaps) and near(corner(P, 2), (0.4, 0.0)), str(gaps))

    # along an internal line: it opens at the end nearer the click
    sid = kh(iline=True)
    state._tool("slash")
    m.click(0.2, 0.05)
    check("An internal line clicked: the slash runs along it", state.pl is not None and state.pl.get("sid") == sid, str(state.pl))
    m.click(0.3, 0.3)
    ui.answers[:] = [lambda shown: (0, ("", "15", "0", "1"))]
    m.menu("spread")
    P = gp.load(lpat)[0]
    k = panel(P, "k")
    a = math.radians(15.0)
    check("... Spread 15 degrees: it opened at its bottom end (the nearer), the right side turned about the top end, the line gone",
          near(corner(P, 2), (0.2 + math.cos(a) * 0.2 + math.sin(a) * 0.6, 0.6 + math.sin(a) * 0.2 - math.cos(a) * 0.6), 1e-6)
          and not any(s["sid"] == sid for s in k.get("internals") or ()), str(corner(P, 2)))
    rows = gp.seam_rows(lsew)
    check("... the hem still sewn over the whole (smoothed) bottom", len(rows) == 1 and near(rows[0]["ra"], (0, 1)) and not lsew.errors(), str(rows))
    info = gpl.slash_node(lpat, "k", (0.0, 0.3), (0.4, 0.3), (0.2, 0.5), angle=5.0)
    check("slash_node: a sideways slash (left side opens, the right point the pivot), %.1f mm open" % (info["distance"] * 1000),
          abs(info["distance"] - 0.8 * math.sin(math.radians(2.5))) < 1e-9)
    m.key("esc")
    lg.destroy()

# ==== 6. Elastic
if "elastic" in want or "elasticgpu" in want:
    eg, epat, esew, emesh, esim = chain("elastic")

    def tube_panel():
        P, n = [], 1
        n = gp.add_panel(P, n, [(0, 0), (0.5, 0), (0.5, 0.2), (0, 0.2)], "w")
        gp.store(epat, P, n, {})
        esew.parm("seams").set(0)
        gp.add_seams(esew, [(2, 4, 1, "w", "w")])
        esew.parm("edgelen").set(0.02)

if "elastic" in want:
    print("== elastic: the Elastic window")
    tube_panel()
    P, n = gp.load(epat)
    fresh(epat, P, n, [(2, 4, 1, "w", "w")])
    state._tool("edit")
    state.sel_edges = {3}
    ui.answers[:] = [lambda shown: (0, ("1", "10", "60", "", ""))]
    m.menu("elastic2d")
    el = gp.load(epat)[0][0].get("elastic")
    check("Elastic... on the selected top segment: on, Strength 10, Ratio 60 %", ui.asked[-1][0] == "Elastic" and el is not None and len(el) == 1
          and el[0]["edge"] == 3 and el[0]["on"] and el[0]["strength"] == 10 and el[0]["ratio"] == 60, str(el))
    ex = gf.extra_of(gp.load(epat)[0])
    els = ex["panels"]["w"]["elastics"]
    check("... garment_extra carries it (its line along the top, ratio, strength)", len(els) == 1 and abs(els[0]["ratio"] - 60) < 1e-9
          and near(sorted(q[0] for q in els[0]["line"]), (0.0, 0.5)), str(els))
    info = info_of(esim)
    E = np.asarray(info.get("elastic", np.zeros((0, 4))))
    uv = info["uv"][:, :2]
    d0 = np.linalg.norm(uv[E[:, 1].astype(int)] - uv[E[:, 0].astype(int)], axis=1) if len(E) else np.zeros(0)
    check("... the solver gets a spring on every mesh edge of the top: rest 60 %% of its pattern length, stiffness %g x Strength / length" % gf.ELASTIC_EA,
          len(E) >= 20 and abs(d0.sum() - 0.5) < 1e-4 and np.allclose(E[:, 2], 0.6 * d0, atol=1e-6) and np.allclose(E[:, 3], gf.ELASTIC_EA * 10 / d0, rtol=1e-4),
          "%d springs, %.4f m" % (len(E), d0.sum()))
    check("... drawn purple along the segment", len(state._pleats_geos()["elastic"].prims()) == 1)
    ui.answers[:] = [lambda shown: (0, (shown[0], shown[1], shown[2], "300", ""))]
    m.menu("elastic2d")
    el = gp.load(epat)[0][0]["elastic"]
    check("Length 300 mm: the 500 mm segment's ratio becomes 60 %% (the window showed the current values)", len(el) == 1 and abs(el[0]["ratio"] - 60) < 1e-9
          and ui.asked[-1][2][:3] == ("1", "10", "60"), str(el))
    state.sel_edges = {1, 3}
    ui.answers[:] = [lambda shown: (0, ("1", "5", "100", "", "750"))]
    m.menu("elastic2d")
    el = gp.load(epat)[0][0]["elastic"]
    check("Entire Length 750 mm over two 500 mm segments: both at 75 %, Strength 5", sorted((e["edge"], e["ratio"], e["strength"]) for e in el) == [(1, 75.0, 5.0), (3, 75.0, 5.0)], str(el))
    ui.answers[:] = [lambda shown: (0, ("0",) + shown[1:])]
    m.menu("elastic2d")
    ex = gf.extra_of(gp.load(epat)[0])
    check("Elastic off: kept on the panel, nothing for the solver", all(not e["on"] for e in gp.load(epat)[0][0]["elastic"]) and not ex.get("panels", {}).get("w", {}).get("elastics"))
    P = gp.load(epat)[0]
    gpl.set_elastic(P, "w", edge=3, ratio=500.0)
    gpl.set_elastic(P, "w", edge=1, ratio=1.0)
    check("Ratio clamped to 10 - 200 % (500 -> 200, 1 -> 10)", sorted(e["ratio"] for e in P[0]["elastic"]) == [10.0, 200.0], str(P[0]["elastic"]))
    sid_shape, n2 = gi.new_shape(P[0], [(0.05, 0.1), (0.45, 0.1)], gp.load(epat)[1], False)
    eid = gpl.set_elastic(P, "w", sid=sid_shape["sid"], rng=(0.25, 0.75), ratio=50.0)
    lines = [ln for e, ln in gf.elastic_lines(P[0]) if e["eid"] == eid]
    check("An elastic on a stretch of an internal line (its middle half): the line 200 mm long, from x 150 to 350 mm",
          len(lines) == 1 and abs(gf._polyline_length(lines[0]) - 0.2) < 1e-6 and near(sorted(q[0] for q in (lines[0][0], lines[0][-1])), (0.15, 0.35), 1e-6), str(lines))


def hull_free_ring(P, info, y):
    uv = info["uv"][:, :2].astype(float)
    k = np.flatnonzero(np.abs(uv[:, 1] - y) < 1e-4)
    k = k[np.argsort(uv[k, 0])]
    return float(np.linalg.norm(np.diff(P[k], axis=0), axis=1).sum()), k


if "elasticgpu" in want:
    print("== elasticgpu: a 500 mm waist tube with an elastic on its top (zero gravity)")
    tube_panel()
    Rr = 0.5 / (2 * math.pi)

    def tube_run(ratio=None, strength=None):
        P, n = gp.load(epat)
        P[0].pop("elastic", None)
        gp.store(epat, P, n, {})
        if ratio is not None:
            gpl.elastic_node(epat, "w", edge=3, ratio=ratio, strength=strength)
        info = info_of(esim)
        uv = info["uv"][:, :2].astype(float)
        th = uv[:, 0] / Rr
        info["P"] = np.c_[Rr * np.sin(th), uv[:, 1], Rr * np.cos(th)].astype(np.float32)   # sewn round, as on a body
        t0 = time.time()
        out = du.run(info, idle=60, frames=900)
        Pn = out["P"].astype(float)
        top, k = hull_free_ring(Pn, info, 0.2)
        bot, _ = hull_free_ring(Pn, info, 0.0)
        b = np.flatnonzero((uv[:, 1] > 0.17) & (uv[:, 1] < 0.195))
        b = b[np.argsort(uv[b, 0])]
        kept = np.linalg.norm(np.diff(Pn[b], axis=0), axis=1).sum() / np.linalg.norm(np.diff(uv[b], axis=0), axis=1).sum()
        c = Pn[k][:, [0, 2]].mean(axis=0)
        circ = 2 * math.pi * np.linalg.norm(Pn[b][:, [0, 2]] - c, axis=1).mean()
        el = [l for l in out["out"].splitlines() if l.startswith("elastic")]
        gap = float(np.linalg.norm(Pn[info["pairs"][:, 0]] - Pn[info["pairs"][:, 1]], axis=1).max())
        print("   ratio %s strength %s: top %.1f mm, bottom %.1f mm; 5-30 mm under the top: %.3f of its length kept, circumference %.1f mm; seam gap %.2f mm; %s; %s (%.0f s)" % (
            ratio, strength, top * 1000, bot * 1000, kept, circ * 1000, gap * 1000, out["ended"][:60], el[0] if el else "no elastic", time.time() - t0))
        return {"top": top, "bot": bot, "kept": kept, "circ": circ, "gap": gap, "el": el}

    base = tube_run()
    r60 = tube_run(60.0, 10.0)
    r60w = tube_run(60.0, 2.0)
    r150 = tube_run(150.0, 10.0)
    check("Elastic Ratio 60 %%, Strength 10: the 500 mm waist shrinks to about 300 mm (within 5 %%: %.1f mm), the bottom stays 500" % (r60["top"] * 1000),
          abs(r60["top"] - 0.3) <= 0.015 and abs(r60["bot"] - 0.5) < 0.005 and base["top"] > 0.495 and r60["el"], "%.1f / %.1f mm" % (r60["top"] * 1000, r60["bot"] * 1000))
    check("... the cloth under it gathers: it keeps its length (over 95 %%) on a circumference %.0f %% of the plain tube's" % (100 * r60["circ"] / base["circ"]),
          r60["kept"] > 0.95 and r60["circ"] < 0.9 * base["circ"], "kept %.3f, circumference %.1f vs %.1f mm" % (r60["kept"], r60["circ"] * 1000, base["circ"] * 1000))
    check("Ratio 150 %%: the waist stretches to about 750 mm (within 5 %%: %.1f mm)" % (r150["top"] * 1000), abs(r150["top"] - 0.75) <= 0.0375, "%.1f mm" % (r150["top"] * 1000))
    check("Strength 2 (weaker): the waist shrinks less (%.1f mm against %.1f at Strength 10)" % (r60w["top"] * 1000, r60["top"] * 1000), r60w["top"] > r60["top"] + 0.01)
    check("... the side seam stays closed in every run (2 mm)", max(r["gap"] for r in (base, r60, r60w, r150)) <= GAP)


# ==== 7. GPU: pleats hold their folds
def fold_at(info, Pn, panel_name, x, y, d):
    """The fold (degrees, 180 flat, toward 0: the right side onto the front, toward 360: onto the back) of panel
    `panel_name` at its vertical line x, measured at height y between points d to its left and right."""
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


def pleat_drape(sim, pat, name, label):
    info = info_of(sim)
    t0 = time.time()
    out = du.run(info, idle=60, frames=900)
    Pn = out["P"].astype(float)
    sk = panel(gp.load(pat)[0], name)
    rec = sk["pleats"][0]
    folds = []
    for s in sk["internals"]:
        if s.get("kind") == "pleat":
            x = s["pts"][0][0]
            folds.append((round(x, 4), s["fold"]["angle"], fold_at(info, Pn, name, x, 0.1, rec["depth"] / 2)))
    folds.sort()
    gap = float(np.linalg.norm(Pn[info["pairs"][:, 0]] - Pn[info["pairs"][:, 1]], axis=1).max()) if len(info["pairs"]) else 0.0
    tangles = du.intersections(Pn, info)
    uvy = info["uv"][:, 1]
    away = du.intersections(Pn, info, keep=(uvy < 0.19) | (uvy > 0.26))   # not at the waist, where a pleat's ends are sewn to one point
    print("   %s: %s; folds (x, target, now) %s; seam gap %.2f mm; %d tangles, %d of them away from the waist seam (%.0f s)" % (
        label, out["ended"][:70], ", ".join("%.3f %g %.0f" % f for f in folds), gap * 1000, tangles, away, time.time() - t0))
    check("... %s: no tangles away from the waist seam (Cloth Against Cloth keeps the folded layers apart)" % label, away == 0, "%d (%d with the seam)" % (away, tangles))
    return info, Pn, folds, gap


def folds_hold(folds):
    """Every fold line held on its own side, at least 60 degrees past flat (inside lines past 240, outside under 120);
    the flat returns anything."""
    ins = [f[2] for f in folds if f[1] > 180]
    outs = [f[2] for f in folds if f[1] < 180]
    return all(v > 240 for v in ins) and all(v < 120 for v in outs), ins, outs



def tops_meet(info, Pn, name, xs):
    """The 3D distance between the tops (y 0.2) of two pleat lines."""
    uv = info["uv"][:, :2].astype(float)
    own = np.flatnonzero(info["patch"] == name)
    at = lambda q: own[np.linalg.norm(uv[own] - q, axis=1).argmin()]
    return float(np.linalg.norm(Pn[at((xs[0], 0.2))] - Pn[at((xs[1], 0.2))]))


if "pleatsgpu" in want:
    print("== pleatsgpu: pleats drape (zero gravity)")
    psew.parm("edgelen").set(0.006)
    P, n = skirt_band()
    gp.store(ppat, P, n, {})
    psew.parm("seams").set(0)
    gp.add_seams(psew, [(3, 5, 1, "skirt", "band")])
    gpl.pleats_node(ppat, "skirt", (0.15, 0.2), (0.15, 0.0), (0.25, 0.1), kind="knife", count=2, depth=0.03, interval=0.02)
    info, Pn, folds, gap = pleat_drape(psim, ppat, "skirt", "knife x2, depth 30 (the band sewn again by Pleats)")
    ok, ins, outs = folds_hold(folds)
    check("Knife pleats on the GPU: the inside lines fold toward 360, the outside toward 0, and hold (each at least 60 degrees past flat)", ok, "in %s, out %s" % (
        ["%.0f" % v for v in ins], ["%.0f" % v for v in outs]))
    meets = [tops_meet(info, Pn, "skirt", (0.15, 0.21)), tops_meet(info, Pn, "skirt", (0.23, 0.29))]
    check("... the band seams closed (2 mm), each pleat's start and return meet at the band (within 4 mm)", gap <= GAP and max(meets) <= 2 * GAP,
          "gap %.2f mm, tops %s mm" % (gap * 1000, ["%.2f" % (v * 1000) for v in meets]))

    ssew.parm("edgelen").set(0.006)
    box_for_sewing(0.025)                                  # W = 2 x 100 + 20: the strip 150 - 370, the moved part to 520 mm
    ss, s = sew_tool(ssew)
    ss._tool("pleatsew")
    s.click(0.0015, 0.25); s.click(0.2985, 0.25)
    s.click(0.0015, 0.2); s.click(0.5185, 0.2)
    info, Pn, folds, gap = pleat_drape(ssim, spat, "skirt", "box x2, depth 25 (Pleats Sewing)")
    ok, ins, outs = folds_hold(folds)
    check("Box pleats sewn by Pleats Sewing on the GPU: in / out / out / in folds hold (as Knife)", ok and len(gp.seam_rows(ssew)) == 3, "in %s, out %s" % (
        ["%.0f" % v for v in ins], ["%.0f" % v for v in outs]))
    meets = [tops_meet(info, Pn, "skirt", (0.15, 0.25)), tops_meet(info, Pn, "skirt", (0.27, 0.37))]
    check("... the band seams closed (2 mm), each box pleat's two ends meet at the band (within 4 mm)", gap <= GAP and max(meets) <= 2 * GAP,
          "gap %.2f mm, tops %s mm" % (gap * 1000, ["%.2f" % (v * 1000) for v in meets]))

    P, n = skirt_band()
    P = [P[0]]
    gp.store(ppat, P, n, {})
    psew.parm("seams").set(0)
    gpl.pleats_node(ppat, "skirt", (0.1, 0.2), (0.1, 0.0), (0.2, 0.1), kind="accordion", count=3, depth=0.03)
    info, Pn, folds, gap = pleat_drape(psim, ppat, "skirt", "accordion x3, depth 30 (no band)")
    ok, ins, outs = folds_hold(folds)
    check("Accordion pleats on the GPU: the lines fold alternately toward 360 and 0 and hold (as Knife)", ok, "in %s, out %s" % (
        ["%.0f" % v for v in ins], ["%.0f" % v for v in outs]))

# ==== 8. GPU: M:N sewing closes
if "mngpu" in want:
    print("== mngpu: M:N Segment and Free 2:3 simulated (zero gravity)")
    msew.parm("edgelen").set(0.01)
    for label, by_tool in (("M:N Segment 2:3 (120 + 180 mm to 3 x 100 mm)", mn_segment_by_tool), ("M:N Free 2:3", mn_free_by_tool)):
        by_tool()
        rows = gp.seam_rows(msew)
        info = info_of(msim)
        t0 = time.time()
        out = du.run(info, idle=60, frames=900)
        Pn = out["P"].astype(float)
        gaps = np.linalg.norm(Pn[info["pairs"][:, 0]] - Pn[info["pairs"][:, 1]], axis=1)
        start = np.linalg.norm(info["P"][info["pairs"][:, 0]] - info["P"][info["pairs"][:, 1]], axis=1)
        print("   %s: %d seams, %d pairs, %s, from %.0f mm apart to %.2f mm (%.0f s)" % (label, len(rows), len(gaps), out["ended"][:60], start.max() * 1000, gaps.max() * 1000, time.time() - t0))
        check("%s simulated: every pair closed within 2 mm" % label, len(rows) == 4 and len(gaps) > 10 and gaps.max() <= GAP, "widest %.2f mm" % (gaps.max() * 1000))

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
