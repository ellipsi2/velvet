"""Headless checks of ladder stage 4 wave 4A: layers and simulation state of the panels, colliders and several
garments in one solver (garment_layer.py, Garment Pattern / Sew / Mesh / Sim, the cloth solver garment_link.py and its
contacts garment_contact.py, the tools garment_pattern_edit / garment_sew_pick / garment_shape_drag).
docs/md_comparison.md rows 277, 339, 390, 435, 489, 490, 492, 493, 507, 508, 564.

  state    (no GPU) Use Layer through the pattern tool's menu (Layer + 1 / - 1, Set Layer...), Properties... and
           Garment Pattern's Layer parameters, the 2D window's name tags and blue layer outlines; Freeze / Deactivate
           (Pattern & Sewing / Pattern Only) / Activate (2D and 3D menus, ice blue / grey on Garment Mesh and in 2D),
           what the solver gets (point_layer, point_front, point_state, point_fixed, point_shrink; the seams of a
           Pattern & Sewing panel dropped, of a Pattern Only panel kept); Shrinkage dialog; Deactivate / Activate
           Sewing Lines (the sewing tool's menu, the pattern tool's on selected segments, the 3D tool's on selected
           panels; Garment Sew's Inactive, white in 2D and 3D, the pairs dropped); Avatar Collision Thickness (3D tool
           avatar menu); colliders of Garment Sim's fourth input (a prop with prim `collider`, a second Garment Avatar
           named by its path; the Colliders multiparm's Active / Collision Thickness to the solver); a second garment
           in Garment Sim's third input (panels <garment>/<panel>, seams, point `garment`, its own Layer / Freeze /
           Deactivate).
  layer    (GPU) a 20 cm square of Layer 1 starting 1 mm inside (under) a 30 cm square of Layer 0 over a box: it is
           pushed through to the outside and rests there; the same with both on layer 0 (Cloth Against Cloth on) stays
           under.
  freeze   (GPU) the lower square frozen in the air: it moves 0.000 mm, the upper square drapes on it (rests on it);
           Unfreeze: it falls onto the box.
  deactivate (GPU) Deactivate (Pattern & Sewing): the upper square, sewn to the lower one, falls through it (no seam);
           Pattern Only: falls through it but hangs by the seam from its edge (2 mm); Activate: lies on it, sewn.
  solidify (GPU) a square draped over a box, solidified (3D tool, strength 100), then the box taken away and its
           corners held: Solidify 100 keeps the tent, 0 sags as a hammock.
  shrink   (GPU, zero gravity) Shrinkage 80 / 100: the square ends 20 % narrower and as tall; 100 / 80 the other way.
  seam     (GPU) two squares held 30 mm further apart than sewn: the seam inactive stays open; activated in the running
           solver (Garment Sew's Inactive off, Garment Sim's cook sends the pairs) it closes within 2 mm; deactivated
           again it opens.
  props    (GPU) a square dropped on a prop box of Garment Sim's fourth input: Collision Thickness 0 / 20 mm (rests
           20 mm higher); the prop inactive: it falls through; on the main avatar (a box) Avatar Collision Thickness
           20 mm.
  clone    (GPU) Layer Clone Over of the T-shirt's front and Under of its back on the avatar's skin (drape_util.SKIN),
           through the 3D tool's menu: the copies beside the pattern, Layer +1 / -1, sewn to the panel on every outline
           segment, laid 5 mm outside / inside; draped to rest: seams within 2 mm, none inside the body, Over outside
           the front and Under inside the back.
  multi    (GPU) two garments in one solver on the avatar's skin: the T-shirt (Layer 0) and a second T-shirt (another
           Garment Chain, Layer 1, Shrinkage 108 %) through Garment Sim's third input: one model, one process; draped
           to rest, seams within 2 mm, none inside, the outer garment outside the inner.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_layers_state.py [section ...]   (exit code 1 when a check fails)"""
import json
import os
import sys
import time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_pattern as gp
import garment_tools as gt
import garment_shape as gs
import garment_link as gl
import garment_layer as gly
import garment_place as gpl
import garment_shape_drag
import garment_pattern_edit
import garment_sew_pick
import drape_util as du

SECTIONS = ("state", "layer", "freeze", "deactivate", "solidify", "shrink", "seam", "props", "clone", "multi")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


# ---- the tools with made-up events (as tests/test_fold_bond_fabric.py)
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

    def name(self):
        return "viewer"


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

    def paneTabs(self):
        return []

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = TextDrawable = Drawable
    ui = UI()

    def __getattr__(self, name):
        return getattr(hou, name)


class PSettings(object):
    def displayOrthoGrid(self):
        return True

    def setDisplayOrthoGrid(self, on):
        pass


class PViewport(Viewport):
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
garment_sew_pick.hou = Hou()
ui = Hou.ui
gs._say = lambda node, short, detail=None, warn=False: detail or short


def info_of(sim):
    return gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)


def square(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def net(name, panels, seams=(), body=((0.1, 0.4, 0.1), (0.0, 0.2, 0.0)), **parms):
    """A network: Garment Pattern (panels [(name, outline)]), Garment Sew (seams [(panel a, edge k, panel b, edge k,
    reverse)], edges counted from the first corner, counter-clockwise), Garment Mesh, a box body (size, centre) and
    Garment Sim with these parameters."""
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
    gp.store(pat, P_, n_)
    sew.parm("edgelen").set(0.02)
    if seams:
        by = {p["name"]: p for p in gp.load(pat)[0]}
        gp.add_seams(sew, [(gp.edges(by[pa])[ka][1], gp.edges(by[pb])[kb][1], rev, pa, pb) for pa, ka, pb, kb, rev in seams])
    return {"g": g, "pat": pat, "sew": sew, "mesh": mesh, "body": box, "sim": sim}


def lay(info, place):
    """The model with each panel lying level, its front up: place {panel: (x, y, z)} where its pattern's lower left
    corner goes (pattern x along +x, pattern y along -z)."""
    out = dict(info)
    P = np.array(info["P"], dtype=np.float32)
    uv = info["uv"][:, :2].astype(float)
    for name, (x, y, z) in place.items():
        sel = info["patch"] == name
        lo = uv[sel].min(axis=0)
        P[sel] = np.c_[x + uv[sel, 0] - lo[0], np.full(sel.sum(), y), z - (uv[sel, 1] - lo[1])]
    out["P"] = P
    return out


def with_settings(info, **s):
    out = dict(info)
    out["settings"] = dict(info["settings"], **s)
    return out


def centre(P, sel):
    return P[sel].mean(axis=0)


def layer_line(out):
    return next((l for l in out.splitlines() if l.startswith("layers:")), "")


def state3d_tool(sim):
    st = garment_shape_drag.State(garment_shape_drag.NAME, Viewer())
    st.onEnter({"node": sim})
    return st


def pattern_tool(pat):
    pst = garment_pattern_edit.State(garment_pattern_edit.NAME, PViewer())
    pst.onEnter({"node": pat})
    return pst


def select_panels(pst, names):
    pst._load()
    pst.sel_pts, pst.sel_edges = set(), set()
    pst.sel_panels = {i for i, p in enumerate(pst.panels) if p["name"] in names}


def menu(st, item):
    return st.onMenuAction({"menu_item": item})


# ==== 1. state: the menus, the parameters and what the solver gets
if "state" in want:
    print("== state: Layer, Freeze, Deactivate, Shrinkage, Sewing Lines, colliders, garments (no GPU)")
    N = net("state", [("lo", square(0, 0, 0.3, 0.3)), ("up", square(0.4, 0, 0.3, 0.2))], seams=[("lo", 0, "up", 0, False)],
            body=((0.1, 0.4, 0.1), (3.0, 0.2, 0.0)))
    pat, sew, mesh, sim = N["pat"], N["sew"], N["mesh"], N["sim"]
    pst = pattern_tool(pat)
    select_panels(pst, ["up"])
    menu(pst, "layerup")
    menu(pst, "layerup")
    menu(pst, "layerdown")
    panels = {p["name"]: p for p in gp.load(pat)[0]}
    check("pattern tool Layer + 1 twice, Layer - 1: up on layer 1, lo on 0", gly.layer_of(panels["up"]) == 1 and gly.layer_of(panels["lo"]) == 0,
          "%d %d" % (gly.layer_of(panels["up"]), gly.layer_of(panels["lo"])))
    ui.answers[:] = [(0, ("3",))]
    menu(pst, "layerset")
    check("Set Layer... (dialog): layer 3", gly.layer_of({p["name"]: p for p in gp.load(pat)[0]}["up"]) == 3 and ui.asked[-1][1] == ("Layer",))
    ui.answers[:] = [lambda init: (0, ("", "", "", "1", init[4], init[5]))]
    done = pst.properties(ui=ui)
    check("Properties...: Layer 1 typed (the sheet has Layer and Shrinkage Weft / Warp)", done.get("layer") == 1
          and gly.layer_of({p["name"]: p for p in gp.load(pat)[0]}["up"]) == 1 and "Layer" in ui.asked[-1][1] and "Shrinkage Warp (%)" in ui.asked[-1][1], str(done))
    pst._load(); pst._redraw()
    tags = [t for t, _ in pst.names]
    lines = pst.guides["layerline"].geo
    check("2D window: the layer after the name ('up [L1]') and the layered panel's outline blue (its own drawable)",
          any(t.startswith("up") and "[L1]" in t for t in tags) and len(lines.prims()) > 0 and tuple(gly.LAYER_COLOR) == (0.25, 0.55, 1.0), str(tags))
    pat.parm("proppanel").set("lo")
    gly.state_to_parms(pat)
    pat.parm("player").set(2)
    gly.state_from_parms(pat)
    pat.parm("proppanel").set("up")
    gly.state_to_parms(pat)
    check("Garment Pattern's Layer parameter: lo set to 2 through it, choosing up shows up's 1",
          gly.layer_of({p["name"]: p for p in gp.load(pat)[0]}["lo"]) == 2 and pat.evalParm("player") == 1)
    gly.set_layer(pat, ["lo"], layer=0)
    info = info_of(sim)
    up_pts, lo_pts = info["patch"] == "up", info["patch"] == "lo"
    check("the solver gets point_layer (up 1, lo 0) and point_front (1: not flipped)", "point_layer" in info and (info["point_layer"][up_pts] == 1).all()
          and (info["point_layer"][lo_pts] == 0).all() and (info["point_front"] == 1).all())
    # Shrinkage dialog
    select_panels(pst, ["lo"])
    ui.answers[:] = [(0, ("80", "100"))]
    menu(pst, "shrinkage")
    info = info_of(sim)
    check("Shrinkage... 80 / 100: lo's points 0.8 / 1.0 in point_shrink, up's 1 / 1, the pattern unchanged", "point_shrink" in info
          and np.allclose(info["point_shrink"][lo_pts], (0.8, 1.0)) and np.allclose(info["point_shrink"][up_pts], (1.0, 1.0))
          and np.allclose(gp.bbox(next(p for p in gp.load(pat)[0] if p["name"] == "lo")["pts"]), (0, 0, 0.3, 0.3)))
    gly.set_shrink(pat, ["lo"], 100, 100)
    # Freeze
    menu(pst, "freeze")
    info = info_of(sim)
    cd = np.array(mesh.geometry().primFloatAttribValues("Cd")).reshape(-1, 3) if mesh.geometry().findPrimAttrib("Cd") else np.zeros((0, 3))
    mpanel = np.array(mesh.geometry().primStringAttribValues("panel"))
    pst._load(); pst._redraw()
    check("Freeze (2D menu): lo frozen: point_state 2 and fixed (kinematic), Garment Mesh ice blue, the 2D fill ice blue, 'Frozen' tag",
          (info["point_state"][lo_pts] == 2).all() and (info["point_state"][up_pts] == 0).all() and set(info["point_fixed"]) == set(np.flatnonzero(lo_pts))
          and len(cd) and np.allclose(cd[mpanel == "lo"], gly.FROZEN_COLOR) and gly.fill_color(gp.load(pat)[0][0])[:3] == gly.FROZEN_COLOR
          and any("Frozen" in t for t, _ in pst.names))
    menu(pst, "freeze")
    info = info_of(sim)
    check("Freeze again: Unfreeze (no state)", "point_state" not in info)
    # Deactivate (Pattern & Sewing / Pattern Only) / Activate
    pairs0 = len(info_of(sim)["pairs"])
    menu(pst, "deactivateall")
    info = info_of(sim)
    check("Deactivate (Pattern & Sewing): lo's points state 1 (kinematic, no cloth contact), its seam's %d pairs dropped" % pairs0,
          pairs0 > 5 and (info["point_state"][lo_pts] == 1).all() and len(info["pairs"]) == 0 and gp.load(pat)[0][0]["deactivate"] == "all")
    menu(pst, "deactivatepattern")
    info = info_of(sim)
    cd = np.array(mesh.geometry().primFloatAttribValues("Cd")).reshape(-1, 3)
    check("Deactivate (Pattern Only): lo state 1, the seam kept (%d pairs), grey on Garment Mesh" % len(info["pairs"]),
          (info["point_state"][lo_pts] == 1).all() and len(info["pairs"]) == pairs0 and np.allclose(cd[mpanel == "lo"], gly.DEACTIVE_COLOR))
    menu(pst, "activate")
    info = info_of(sim)
    check("Activate: no state, the seam sewn", "point_state" not in info and len(info["pairs"]) == pairs0)
    # the 3D tool's Layer & State menu
    st = state3d_tool(sim)
    st.selected = ["up"]
    menu(st, "layerup3d")
    menu(st, "freeze3d")
    p_ = {p["name"]: p for p in gp.load(pat)[0]}
    check("3D tool Layer + 1 and Freeze on up", gly.layer_of(p_["up"]) == 2 and p_["up"].get("frozen"))
    menu(st, "freeze3d"); menu(st, "deactivatepattern3d")
    check("3D tool Unfreeze, Deactivate (Pattern Only)", not {p["name"]: p for p in gp.load(pat)[0]}["up"].get("frozen")
          and {p["name"]: p for p in gp.load(pat)[0]}["up"].get("deactivate") == "pattern")
    menu(st, "activate3d"); menu(st, "layerdown3d"); menu(st, "layerdown3d")
    check("3D tool Activate, Layer - 1 twice: back to layer 0, active", gly.layer_of({p["name"]: p for p in gp.load(pat)[0]}["up"]) == 0
          and not {p["name"]: p for p in gp.load(pat)[0]}["up"].get("deactivate"))
    ui.answers[:] = [(0, ("90", "110"))]
    menu(st, "shrinkage3d")
    check("3D tool Shrinkage...: 90 / 110", {p["name"]: p for p in gp.load(pat)[0]}["up"].get("shrink") == [90.0, 110.0])
    gly.set_shrink(pat, ["up"], 100, 100)
    # Deactivate / Activate Sewing Lines: the sewing tool
    ss = garment_sew_pick.State(garment_sew_pick.NAME, Viewer())
    ss.node, ss.tool = sew, "edit"
    ss._refresh()
    ss.selected = 0
    menu(ss, "seamoff")
    info = info_of(sim)
    check("sewing tool Deactivate Sewing Lines: Garment Sew's Inactive on, the seam's pairs dropped, drawn white (not in its colour)",
          sew.evalParm("inactive1") == 1 and len(info["pairs"]) == 0 and len(ss.guides["seamoff"].geo.prims()) > 0 and list(sew.geometry().attribValue("seaminactive")) == [1])
    sim.parm("showsewing").set(1) if sim.parm("showsewing") is not None else None
    check("... Garment Sim's 3D sewing lines: the seam among the inactive (white) ones, not the sewn ones", len(gs.sewing_lines(sim, inactive=True)) > 0 and len(gs.sewing_lines(sim)) == 0)
    st3 = state3d_tool(sim)
    check("... the 3D tool draws them white", len(st3.draw["sewingoff"].geo.prims()) > 0 or len(gs.sewing_lines(sim, inactive=True)) > 0)
    menu(ss, "seamon")
    check("sewing tool Activate Sewing Lines: sewn again", sew.evalParm("inactive1") == 0 and len(info_of(sim)["pairs"]) == pairs0)
    # the pattern tool on a selected segment, the 3D tool on a selected panel
    select_panels(pst, [])
    pst.sel_edges = {gp.edges(gp.load(pat)[0][0])[0][1]}
    menu(pst, "seamoff")
    check("pattern tool Deactivate Sewing Lines on the sewn segment: inactive", sew.evalParm("inactive1") == 1)
    pst._load(); pst._redraw()
    menu(pst, "seamon")
    st.selected = ["lo"]
    menu(st, "seamsoff3d")
    a_ = sew.evalParm("inactive1")
    menu(st, "seamson3d")
    check("pattern tool Activate; 3D tool Deactivate / Activate Sewing Lines of the selected panels", a_ == 1 and sew.evalParm("inactive1") == 0)
    # Avatar Collision Thickness (the 3D tool's avatar menu)
    ui.answers[:] = [(0, ("20",))]
    menu(st, "avatarthick")
    info = info_of(sim)
    check("Avatar Collision Thickness... 20 mm: Garment Sim's parameter and the solver setting", abs(sim.evalParm("avatarthickness") - 0.02) < 1e-9
          and abs(info["settings"]["avatarthickness"] - 0.02) < 1e-9)
    sim.parm("avatarthickness").set(0.0)
    # colliders: a prop and a second Garment Avatar in the fourth input
    g = N["g"]
    prop = g.createNode("box", "shelf"); prop.parmTuple("size").set((0.2, 0.05, 0.2)); prop.parmTuple("t").set((0, 0.3, 0))
    tag = g.createNode("attribwrangle", "shelf_name"); tag.setInput(0, prop); tag.parm("class").set("primitive"); tag.parm("snippet").set('s@collider = "shelf";')
    merge = g.createNode("merge", "props"); merge.setInput(0, tag)
    avatar = None
    if os.path.exists(du.AVATAR):
        avatar = g.createNode("garment_avatar", "avatar2")
        avatar.parm("fbx").set(du.AVATAR); avatar.parm("skinparts").set(du.SKIN)
        merge.setInput(1, avatar, 0)
    sim.setInput(3, merge)
    names = gly.collider_names(sim)
    check("Garment Sim's fourth input: colliders by prim 'collider' (the prop's, Garment Avatar's own path)",
          "shelf" in names and (avatar is None or avatar.path() in names), str(names))
    gly.set_collider(sim, "shelf", active=True, thickness=0.02)
    if avatar is not None:
        gly.set_collider(sim, avatar.path(), active=False)
    info = info_of(sim)
    rows = gly.collider_rows(sim)
    k_shelf = names.index("shelf")
    check("... their Active and Collision Thickness to the solver (prop_ranges / prop_params): shelf on 20 mm%s" % (", the avatar off" if avatar else ""),
          "prop_ranges" in info and len(info["prop_ranges"]) == len(names) and np.allclose(info["prop_params"][k_shelf], (1.0, 0.02))
          and (avatar is None or info["prop_params"][names.index(avatar.path())][0] == 0.0) and info["prop_ranges"][k_shelf][3] - info["prop_ranges"][k_shelf][2] >= 12,
          "%s %s %s" % (info.get("prop_params").tolist(), info.get("prop_ranges").tolist(), rows))
    if avatar is not None:
        k_av = names.index(avatar.path())
        nskin = len(avatar.node("skin").geometry().prims())
        check("... the second avatar's whole skin as one collider (%d triangles from %d prims)" % (info["prop_ranges"][k_av][3] - info["prop_ranges"][k_av][2], nskin),
              info["prop_ranges"][k_av][3] - info["prop_ranges"][k_av][2] >= nskin)
    key0 = gly.collider_key(sim)
    gly.set_collider(sim, "shelf", thickness=0.03)
    check("a collider's change is a new model for a running session (collider_key)", gly.collider_key(sim) != key0)
    sim.setInput(3, None)
    # a second garment in the third input
    g2 = net("state_second", [("a", square(0, 0, 0.2, 0.2)), ("b", square(0.3, 0, 0.2, 0.2))], seams=[("a", 1, "b", 3, False)])
    gly.set_layer(g2["pat"], ["a", "b"], layer=1)
    gly.set_frozen(g2["pat"], ["b"], True)
    om = g.createNode("object_merge", "second"); om.parm("objpath1").set(g2["mesh"].path())
    sim.setInput(2, om)
    info = info_of(sim)
    gid = info.get("point_garment")
    patch = info["patch"]
    seams_n = sim.node("cloth_triangles").geometry().attribValue("numseams")
    check("third input: one model with the second garment's panels renamed garment2/a, garment2/b, point garment 1, its seam sewn too",
          set(patch) == {"lo", "up", "garment2/a", "garment2/b"} and gid is not None and (gid[np.char.startswith(patch.astype(str), "garment2/")] == 1).all()
          and (gid[~np.char.startswith(patch.astype(str), "garment2/")] == 0).all() and seams_n == 2 and len(info["pairs"]) > pairs0, "%s, %d seams, %d pairs" % (sorted(set(patch)), seams_n, len(info["pairs"])))
    sec = np.char.startswith(patch.astype(str), "garment2/")
    check("... its own Layer (1) and Freeze (b), the first garment's untouched", (info["point_layer"][sec] == 1).all() and (info["point_layer"][~sec] == 0).all()
          and (info["point_state"][patch == "garment2/b"] == 2).all() and (info["point_state"][~(patch == "garment2/b")] == 0).all())
    gly.set_active(pat, ["lo"], "all")
    info = info_of(sim)
    check("... Deactivate of the first garment's lo: only lo's points and seam; the second's seam kept", (info["point_state"][patch == "lo"] == 1).all()
          and (info["point_state"][patch == "up"] == 0).all() and len(info["pairs"]) > 0 and set(patch[info["pairs"].ravel()]) <= {"garment2/a", "garment2/b"})
    N["g"].destroy(); g2["g"].destroy()


# ==== 2. GPU: Layer 1 pushed through to the outside of Layer 0
BOX = ((0.1, 0.4, 0.1), (0.0, 0.2, 0.0))                     # a box body 10 x 10 cm, top at y 0.4


def under_over(info, P):
    """(upper's height over the lower's at the centre, the least of that over the box top (|x|, |z| < 4 cm))."""
    lo, up = np.flatnonzero(info["patch"] == "lo"), np.flatnonzero(info["patch"] == "up")
    top = up[(np.abs(P[up, 0]) < 0.04) & (np.abs(P[up, 2]) < 0.04)]
    near = lo[np.argmin(((P[lo][None, :, [0, 2]] - P[top][:, None, [0, 2]]) ** 2).sum(2), axis=1)]
    d = P[top, 1] - P[near, 1]
    return float(np.median(d)), float(d.min()), len(top)


if "layer" in want:
    print("== layer: Layer 1 starting 1 mm under Layer 0, over a box")
    N = net("layer", [("lo", square(0, 0, 0.3, 0.3)), ("up", square(0.4, 0, 0.2, 0.2))], body=BOX, ground=0)
    res = {}
    for label, layer, selfc in (("layered", 1, 0), ("same layer", 0, 1)):
        gly.set_layer(N["pat"], ["up"], layer=layer)
        N["sim"].parm("selfcollide").set(selfc)
        info = lay(info_of(N["sim"]), {"lo": (-0.15, 0.43, 0.15), "up": (-0.1, 0.429, 0.1)})
        t0 = time.time()
        out = du.run(info, frames=2400)                     # (pushed through, it swings a while: about 1000 frames to rest)
        P = out["P"].astype(float)
        res[label] = under_over(info, P) + ("(at rest)" in out["ended"], out["ended"])
        print("   %s: %s; up over lo by %.2f mm at the centre (least %.2f mm, %d points) %s (%.0f s)" % (
            label, out["ended"], res[label][0] * 1000, res[label][1] * 1000, res[label][2], layer_line(out["out"])[:140], time.time() - t0))
    check("Use Layer: Layer 1 started 1 mm inside Layer 0 and ends outside it (over it everywhere over the box) and rests",
          res["layered"][1] > 0.001 and res["layered"][3], "%.2f mm (least %.2f mm), %s" % (res["layered"][0] * 1000, res["layered"][1] * 1000, res["layered"][4]))
    check("... with both on layer 0 (Cloth Against Cloth) it stays under", res["same layer"][0] < -0.001, "%.2f mm" % (res["same layer"][0] * 1000))
    N["g"].destroy()


# ==== 3. GPU: Freeze / Unfreeze
if "freeze" in want:
    print("== freeze: the lower square frozen in the air, the upper one dropped on it")
    N = net("freeze", [("lo", square(0, 0, 0.3, 0.3)), ("up", square(0.4, 0, 0.2, 0.2))], body=BOX, ground=0)
    gly.set_frozen(N["pat"], ["lo"], True)
    info = lay(info_of(N["sim"]), {"lo": (-0.15, 0.45, 0.15), "up": (-0.1, 0.48, 0.1)})
    lo, up = info["patch"] == "lo", info["patch"] == "up"
    out = du.run(info, frames=900)
    P = out["P"].astype(float)
    moved = float(np.abs(P[lo] - info["P"][lo]).max())
    h = float(np.median(P[up, 1]) - 0.45)
    print("   %s; frozen moved %.6f mm, up %.2f mm over it; %s" % (out["ended"], moved * 1000, h * 1000, layer_line(out["out"])[:120]))
    check("Freeze: the frozen square moves 0.000 mm", moved == 0.0, "%.6f mm" % (moved * 1000))
    check("... and still collides: the upper square drapes on it (rests 1 - 6 mm over it, not through)", 0.001 < h < 0.006 and "(at rest)" in out["ended"],
          "%.2f mm, %s" % (h * 1000, out["ended"]))
    gly.set_frozen(N["pat"], ["lo"], False)
    info = lay(info_of(N["sim"]), {"lo": (-0.15, 0.45, 0.15), "up": (-0.1, 0.48, 0.1)})
    out = du.run(info, frames=120)
    P = out["P"].astype(float)
    drop = float(0.45 - P[lo, 1].mean())
    check("Unfreeze: simulated again (it falls onto the box: 2 cm or more in 2 s)", "point_state" not in info and drop > 0.02, "%.1f mm" % (drop * 1000))
    N["g"].destroy()


# ==== 4. GPU: Deactivate (Pattern & Sewing / Pattern Only) / Activate
if "deactivate" in want:
    print("== deactivate: the upper square sewn by its near edge to the lower one's")
    N = net("deact", [("lo", square(0, 0, 0.3, 0.3)), ("up", square(0.4, 0, 0.3, 0.2))], seams=[("lo", 0, "up", 0, False)], body=BOX, ground=0)
    place = {"lo": (-0.15, 0.45, 0.15), "up": (-0.15, 0.48, 0.15)}
    res = {}
    for kind in ("all", "pattern", None):
        gly.set_active(N["pat"], ["lo"], kind)
        info = lay(info_of(N["sim"]), place)
        lo, up = info["patch"] == "lo", info["patch"] == "up"
        out = du.run(info, frames=600)
        P = out["P"].astype(float)
        gap = float(np.linalg.norm(P[info["pairs"][:, 0]] - P[info["pairs"][:, 1]], axis=1).max()) if len(info["pairs"]) else None
        res[kind] = {"pairs": len(info["pairs"]), "up": float(np.median(P[up, 1])), "lo_moved": float(np.abs(P[lo] - info["P"][lo]).max()),
                     "lo": float(np.median(P[lo, 1])), "gap": gap, "ended": out["ended"]}
        print("   %s: %s; %d pairs (gap %s mm), up median height %.3f, lo %.3f (moved %.3f mm)" % (
            kind or "active", out["ended"], res[kind]["pairs"], "-" if gap is None else "%.2f" % (gap * 1000), res[kind]["up"], res[kind]["lo"], res[kind]["lo_moved"] * 1000))
    a, p, n = res["all"], res["pattern"], res[None]
    check("Deactivate (Pattern & Sewing): no seam, the lower square kinematic, the upper falls through it (2 cm or more below it)",
          a["pairs"] == 0 and a["lo_moved"] == 0.0 and a["up"] < 0.45 - 0.02, "%d pairs, up %.3f" % (a["pairs"], a["up"]))
    check("Deactivate (Pattern Only): it falls through too but hangs by the seam (kept, closed within 2 mm) from the lower square's edge",
          p["pairs"] > 5 and p["lo_moved"] == 0.0 and p["up"] < 0.45 - 0.02 and p["gap"] is not None and p["gap"] <= 0.002,
          "%d pairs, gap %.2f mm, up %.3f" % (p["pairs"], (p["gap"] or 0) * 1000, p["up"]))
    check("Activate: both simulated, the upper lies on the lower one (over it), sewn within 2 mm", n["pairs"] == p["pairs"] and n["up"] > n["lo"]
          and n["gap"] is not None and n["gap"] <= 0.002 and n["lo_moved"] > 0.01, "up %.3f over lo %.3f, gap %.2f mm" % (n["up"], n["lo"], (n["gap"] or 0) * 1000))
    N["g"].destroy()


# ==== 5. GPU: Solidify
if "solidify" in want:
    print("== solidify: a square draped over a box, solidified, the box taken away, its corners held")
    N = net("solid", [("sq", square(0, 0, 0.3, 0.3))], body=BOX, ground=0)
    sim = N["sim"]
    info = lay(info_of(sim), {"sq": (-0.15, 0.43, 0.15)})
    out = du.run(info, frames=900)
    Pd = out["P"].astype(float)
    gs._put(sim, "kept", np.arange(len(Pd)), Pd, "test: the draped square kept")
    st = state3d_tool(sim)
    st.selected = ["sq"]
    ui.answers[:] = [(0, ("100",))]
    said = menu(st, "solidify3d")
    shapes = gly.load_shapes(sim)
    sq = gp.load(N["pat"])[0][0]
    print("   draped: %s, centre %.3f m; Solidify: %s" % (out["ended"], Pd[:, 1].max(), sorted(shapes)))
    check("Solidify... (3D tool, strength 100): the draped shape captured in Garment Sim, the panel's strength 100",
          "sq" in shapes and len(shapes["sq"]["P"]) == 3 * len(Pd) and float(sq.get("solidify", 0)) == 100.0)
    uv = info["uv"][:, :2].astype(float)
    corners = np.array([np.argmin(np.linalg.norm(uv - c, axis=1)) for c in ((0, 0), (0.3, 0), (0.3, 0.3), (0, 0.3))])
    mid = int(np.argmin(np.linalg.norm(uv - (0.15, 0.15), axis=1)))
    res = {}
    for strength in (100.0, 0.0):
        gly.set_solidify_strength(N["pat"], ["sq"], strength)
        info2 = with_settings(info_of(sim), avatarcollide=0)
        info2["point_fixed"] = corners.astype(np.int32)
        nh = len(info2.get("hinges", ()))
        out2 = du.run(info2, frames=300)
        P2 = out2["P"].astype(float)
        res[strength] = (float(Pd[mid, 1] - P2[mid, 1]), float(np.linalg.norm(P2 - Pd, axis=1).mean()), nh, out2["ended"])
        print("   Solidify %g: %s; %d hinges; the centre dropped %.1f mm, mean distance from the draped shape %.1f mm" % (
            strength, out2["ended"], nh, res[strength][0] * 1000, res[strength][1] * 1000))
    check("Solidify 100 holds the draped tent with the box gone (centre drops under a third of Solidify 0's, which sags 3 cm or more)",
          res[0.0][0] > 0.03 and res[100.0][0] < res[0.0][0] / 3 and res[100.0][2] > res[0.0][2],
          "drop %.1f vs %.1f mm, hinges %d vs %d" % (res[100.0][0] * 1000, res[0.0][0] * 1000, res[100.0][2], res[0.0][2]))
    menu(st, "unsolidify3d")
    check("Unsolidify: strength 0, the captured shape dropped", not gly.load_shapes(sim) and not gp.load(N["pat"])[0][0].get("solidify"))
    N["g"].destroy()


# ==== 6. GPU: Shrinkage Weft / Warp
if "shrink" in want:
    print("== shrink: a 30 cm square in zero gravity")
    N = net("shrink", [("sq", square(0, 0, 0.3, 0.3))], body=((0.1, 0.1, 0.1), (3.0, 0.0, 0.0)), ground=0, gravity=0.0, avatarcollide=0)
    pst = pattern_tool(N["pat"])
    res = {}
    for w, h in ((80, 100), (100, 80)):
        select_panels(pst, ["sq"])
        ui.answers[:] = [(0, ("%d" % w, "%d" % h))]
        menu(pst, "shrinkage")
        info = lay(info_of(N["sim"]), {"sq": (-0.15, 0.5, 0.15)})
        out = du.run(info, frames=600)
        P = out["P"].astype(float)
        uv = info["uv"][:, :2].astype(float)
        # width along pattern x (3D x), height along pattern y (3D -z): the edges' mean lengths
        lft, rgt = uv[:, 0] < 1e-6, uv[:, 0] > 0.3 - 1e-6
        bot, top = uv[:, 1] < 1e-6, uv[:, 1] > 0.3 - 1e-6
        width = float(P[rgt, 0].mean() - P[lft, 0].mean())
        height = float(P[bot, 2].mean() - P[top, 2].mean())
        res[(w, h)] = (width, height, out["ended"])
        print("   %d / %d: %s; width %.1f mm, height %.1f mm (pattern 300 x 300)" % (w, h, out["ended"], width * 1000, height * 1000))
    a, b = res[(80, 100)], res[(100, 80)]
    check("Shrinkage 80 / 100: about 20 % narrower (240 mm within 3 %), as tall (300 mm within 3 %); the pattern stays 300 mm",
          abs(a[0] / 0.24 - 1) < 0.03 and abs(a[1] / 0.3 - 1) < 0.03, "%.1f x %.1f mm" % (a[0] * 1000, a[1] * 1000))
    check("Shrinkage 100 / 80: as wide, 20 % shorter", abs(b[0] / 0.3 - 1) < 0.03 and abs(b[1] / 0.24 - 1) < 0.03, "%.1f x %.1f mm" % (b[0] * 1000, b[1] * 1000))
    N["g"].destroy()


# ==== 7. GPU: Deactivate / Activate Sewing Lines in the running solver
class Proc(object):
    def poll(self):
        return None


def stand_in_session(sim, info, prefix, P):
    """A garment_shape session on the files du.run's solver reads (tests/test_zipper_skirt.py), so Garment Sim's cook
    sends to that solver as it does while simulated."""
    import garment_objtrim, garment_zipper as gz
    S = gs._Session()
    S.node, S.prefix, S.gen, S.proc, S.ready, S.dirty = sim, prefix, 0, Proc(), 1.0, False
    S.ctl, S.tgt, S.sew = gl.control(prefix)
    S.swp, S.zms = gl.props_file(prefix), gl.zmass_file(prefix)
    S.client = gl.attach(prefix, 0)
    S.settings, S.fabrics, S.objkey = info["settings"], info.get("fabrics"), garment_objtrim.key(sim)
    S.colkey = gly.collider_key(sim)
    S.key, S.seamkey, S.pairs, S.seam_of = info["key"], info["seamkey"], info["pairs"], info["seam_of"]
    S.zgen, S.zkey, S.zinfo = gz.genkey(sim), gz.key(sim), info["zipper"]
    S.P, S.mesh, S.tris, S.patch, S.uv = np.asarray(P, dtype=np.float32), None, info["tris"], info["patch"], info["uv"]
    hou.session._garment_shape = S
    return S


if "seam" in want:
    print("== seam: two squares held 30 mm further apart than sewn, the seam inactive / activated / deactivated live")
    N = net("seam", [("a", square(0, 0, 0.2, 0.2)), ("b", square(0.3, 0, 0.2, 0.2))], seams=[("a", 1, "b", 3, True)],
            body=((0.1, 0.1, 0.1), (3.0, 0.0, 0.0)), ground=0, gravity=0.0, avatarcollide=0)
    sew, sim = N["sew"], N["sim"]
    full = info_of(sim)
    sew.parm("inactive1").set(1)
    info = lay(info_of(sim), {"a": (0.0, 0.5, 0.0), "b": (0.23, 0.5, 0.0)})
    uv = info["uv"][:, :2].astype(float)
    held = np.flatnonzero(((info["patch"] == "a") & (uv[:, 0] < 0.005)) | ((info["patch"] == "b") & (uv[:, 0] > 0.495)))
    info["point_fixed"] = held.astype(np.int32)
    pairs = full["pairs"]
    run = {"phase": 0, "P": {}, "S": None, "sent": {}}

    def gap_of(P):
        return float(np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1).max())

    def on_line(line, prefix, ctl):
        ctl[1] += 1
        if not line.startswith("resting"):
            return
        c = gl.attach(prefix, 0)
        P = c.read().astype(float) if c is not None else None
        run["P"][run["phase"]] = P
        if run["phase"] in (0, 1):
            S = run["S"] = run["S"] or stand_in_session(sim, info, prefix, P)
            S.P = P.astype(np.float32)
            seq0 = int(S.sew[0])
            sew.parm("inactive1").set(0 if run["phase"] == 0 else 1)   # Activate / Deactivate Sewing Lines
            sim.node("from_solver").cook(force=True)
            run["sent"][run["phase"]] = (int(S.sew[0]) > seq0, int(S.sew[1]))
        else:
            _, tgt, _ = gl.control(prefix)
            gl.send(ctl, tgt, [], [], quit=True)
        run["phase"] += 1

    t0 = time.time()
    out = du.run(info, idle=60, on_line=on_line, frames=6000, until_rest=False)
    hou.session._garment_shape = None
    P0, P1, P2 = (run["P"].get(k) for k in range(3))
    print("   %s (%.0f s); sent %s; gaps %s mm" % (out["ended"], time.time() - t0, run["sent"],
                                                 ["%.1f" % (gap_of(p) * 1000) for p in (P0, P1, P2) if p is not None]))
    check("inactive seam: not sewn, it stays open (the held gap, 25 mm or more)", len(info["pairs"]) == 0 and P0 is not None and gap_of(P0) > 0.025,
          "%s pairs" % len(info["pairs"]))
    check("Activate Sewing Lines while simulated: the pairs go to the running solver at once (%d)" % len(pairs), run["sent"].get(0, (False, 0))[0]
          and run["sent"][0][1] == len(pairs))
    check("... and it sews: closed within 2 mm", P1 is not None and gap_of(P1) <= 0.002, "%.2f mm" % (gap_of(P1) * 1000) if P1 is not None else "no frame")
    check("Deactivate Sewing Lines while simulated: no pairs sent, it opens again (20 mm or more)", run["sent"].get(1, (False, 1))[0] and run["sent"][1][1] == 0
          and P2 is not None and gap_of(P2) > 0.02, "%.1f mm" % (gap_of(P2) * 1000) if P2 is not None else "no frame")
    N["g"].destroy()


# ==== 8. GPU: colliders (Garment Sim's fourth input) and Avatar Collision Thickness
if "props" in want:
    print("== props: a 15 cm square dropped on a prop box (top at 0.30 m)")
    N = net("props", [("sq", square(0, 0, 0.15, 0.15))], body=((0.1, 0.1, 0.1), (3.0, 0.0, 0.0)), ground=0)
    g, sim = N["g"], N["sim"]
    prop = g.createNode("box", "shelf"); prop.parmTuple("size").set((0.2, 0.05, 0.2)); prop.parmTuple("t").set((0, 0.275, 0))
    tag = g.createNode("attribwrangle", "shelf_name"); tag.setInput(0, prop); tag.parm("class").set("primitive"); tag.parm("snippet").set('s@collider = "shelf";')
    sim.setInput(3, tag)
    res = {}
    for label, active, th in (("thickness 0", True, 0.0), ("thickness 20 mm", True, 0.02), ("inactive", False, 0.0)):
        gly.set_collider(sim, "shelf", active=active, thickness=th)
        info = lay(info_of(sim), {"sq": (-0.075, 0.34, 0.075)})
        out = du.run(info, frames=600 if active else 90)
        P = out["P"].astype(float)
        res[label] = (float(np.median(P[:, 1])), out["ended"], layer_line(out["out"]))
        print("   %s: %s; the square at %.4f m %s" % (label, out["ended"], res[label][0], res[label][2][res[label][2].find("avatar collision"):][:120]))
    d = res["thickness 20 mm"][0] - res["thickness 0"][0]
    check("prop box (Collision Thickness 0): the square rests on it (just over its top)", 0.3 < res["thickness 0"][0] < 0.31 and "(at rest)" in res["thickness 0"][1],
          "%.4f m, %s" % (res["thickness 0"][0], res["thickness 0"][1]))
    check("prop Collision Thickness 20 mm: it rests 20 mm higher (within 4 mm)", abs(d - 0.02) < 0.004, "%.1f mm" % (d * 1000))
    check("prop inactive (Colliders: Active off): it falls through (below the top in 1.5 s)", res["inactive"][0] < 0.25, "%.4f m" % res["inactive"][0])
    # the main avatar (the body input: the same box), Avatar Collision Thickness
    sim.setInput(3, None)
    N["body"].parmTuple("size").set((0.2, 0.05, 0.2)); N["body"].parmTuple("t").set((0, 0.275, 0))
    for th in (0.0, 0.02):
        sim.parm("avatarthickness").set(th)
        info = lay(info_of(sim), {"sq": (-0.075, 0.34, 0.075)})
        out = du.run(info, frames=600)
        res[th] = float(np.median(out["P"][:, 1]))
        print("   avatar thickness %g: %s; the square at %.4f m" % (th, out["ended"], res[th]))
    check("Avatar Collision Thickness 20 mm: the square rests 20 mm higher on the avatar (within 4 mm)", abs(res[0.02] - res[0.0] - 0.02) < 0.004,
          "%.1f mm" % ((res[0.02] - res[0.0]) * 1000))
    sim.parm("avatarcollide").set(0)
    info = lay(info_of(sim), {"sq": (-0.075, 0.34, 0.075)})
    out = du.run(info, frames=90)
    check("Deactivate Avatar (Avatar-Cloth Collision off): it falls through", float(np.median(out["P"][:, 1])) < 0.25, "%.4f m" % float(np.median(out["P"][:, 1])))
    g.destroy()


# ==== 9. GPU: Layer Clone (Over / Under) on the avatar
def beat(line, prefix, ctl):
    """du.solve_until_rest's on_line: keeps the solver's heartbeat (a long drape) and shows its progress lines."""
    ctl[1] += 1
    if line.startswith("generation") or line.startswith("layers:"):
        print("   |", line.strip()[:200], flush=True)


def outside(info, P, outer, inner):
    """(median, fraction > 0) of how far each `outer` point lies in front of the nearest `inner` point, along the inner
    panel's front normal (Use Layer: outside)."""
    import garment_trim
    uv = info["uv"][:, :2].astype(float)
    N_ = garment_trim.front_normals(P, uv, info["tris"].astype(np.int64), info["patch"], [])
    sewn = np.unique(info["pairs"].ravel())
    edge = sewn[np.isin(sewn, outer)]
    if len(edge):                                         # (beside the seams both layers meet: from 15 mm in)
        far = np.array([np.linalg.norm(uv[edge] - uv[b], axis=1).min() > 0.015 for b in outer])
        outer = outer[far]
    d = []
    for b in outer[::2]:
        k = inner[np.linalg.norm(P[inner] - P[b], axis=1).argmin()]
        d.append(float((P[b] - P[k]) @ N_[k]))
    d = np.array(d)
    return float(np.median(d)), float((d > 0).mean())


if "clone" in want and os.path.exists(du.AVATAR):
    print("== clone: Layer Clone Over of the T-shirt's front, Under of its back, on the avatar")
    r = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    pat, sew, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"])
    st = state3d_tool(sim)
    P0 = gpl.state3d(sim)[0]
    before = {p["name"] for p in gp.load(pat)[0]}
    seams0 = sew.evalParm("seams")
    st.selected = ["front"]
    menu(st, "layerclone_over")
    st.selected = ["back"]
    menu(st, "layerclone_under")
    panels = {p["name"]: p for p in gp.load(pat)[0]}
    made = sorted(set(panels) - before)
    over = next((n for n in made if n.startswith("front")), None)
    under = next((n for n in made if n.startswith("back")), None)
    rows = gp.seam_rows(sew)
    def covered(clone, src):
        """Edges of the clone's outline whose whole length is sewn to `src` (summed over its stretches), and its seams."""
        got, n = {}, 0
        for x in rows:
            if x["panela"] == clone and x["panelb"] == src:
                got[x["a"]] = got.get(x["a"], 0.0) + x["ra"][1] - x["ra"][0]
                n += 1
        eids = [e for _, e in gp.edges(panels[clone])]
        return sum(1 for e in eids if abs(got.get(e, 0.0) - 1.0) < 1e-6), n
    (n_over, s_over), (n_under, s_under) = covered(over, "front"), covered(under, "back")
    pb_front = gp.bbox(panels["front"]["pts"])
    pb_over = gp.bbox(panels[over]["pts"]) if over else (0, 0, 0, 0)
    check("Layer Clone Over / Under (3D tool menu): copies %s beside the pattern on Layer 1 / -1" % made, over is not None and under is not None
          and gly.layer_of(panels[over]) == 1 and gly.layer_of(panels[under]) == -1 and pb_over[0] > max(gp.bbox(p["pts"])[2] for n, p in panels.items() if n in before))
    check("... each sewn to its panel along every outline segment, whole (%d of %d, %d of %d; %d + %d seams sharing the panel's sewn stretches), Garment Sew without errors" % (
          n_over, len(gp.edges(panels["front"])), n_under, len(gp.edges(panels["back"])), s_over, s_under),
          n_over == len(gp.edges(panels["front"])) and n_under == len(gp.edges(panels["back"])) and sew.evalParm("seams") == seams0 + s_over + s_under
          and not sew.errors(), str(sew.errors())[:300])
    P1, _ = gpl.state3d(sim)
    patch, uv, tris = gpl.mesh(sim)
    N_ = __import__("garment_trim").front_normals(P1, uv, tris.astype(np.int64), patch, [])
    for name, src, sign in ((over, "front", 1.0), (under, "back", -1.0)):
        sel = np.flatnonzero(patch == name)
        ssel = np.flatnonzero(patch == src)
        near = ssel[np.argmin(((P1[ssel][None, :, :] - P1[sel][:, None, :]) ** 2).sum(2), axis=1)]
        off = ((P1[sel] - P1[near]) * N_[near]).sum(1)
        check("... %s laid %s mm %s %s (along its front normals)" % (name, "5", "outside" if sign > 0 else "inside", src),
              abs(np.median(off) - sign * 0.005) < 0.0015, "median %.2f mm" % (np.median(off) * 1000))
    t0 = time.time()
    info, Pd, hdr, ended = du.solve_until_rest(sim, idle=60, frames=3000, on_line=beat)
    mm = du.measure(info, Pd, sim.node("body_triangles").geometry())
    ptc = info["patch"]
    F, O, B, U = (np.flatnonzero(ptc == n) for n in ("front", over, "back", under))
    (ro, fo), (ru, fu) = outside(info, Pd, O, F), outside(info, Pd, B, U)
    print("   %s; seams %.2f mm, inside %d; Over %.2f mm in front of the front (%.0f %% of its points), the back %.2f mm in front of Under (%.0f %%) (%.0f s)" % (
        ended, mm["gap"] * 1000, mm["inside"], ro * 1000, fo * 100, ru * 1000, fu * 100, time.time() - t0))
    check("Layer Clone drape: at rest, every seam (the clones' too) within 2 mm, none inside the body", "(at rest)" in ended and mm["gap"] <= 0.002 and mm["inside"] == 0,
          "%s, %.2f mm, %d inside" % (ended, mm["gap"] * 1000, mm["inside"]))
    check("... Over lies outside the front and Under inside the back (in front of / behind them along their front normals, 95 % of the points)",
          ro > 0 and ru > 0 and fo >= 0.95 and fu >= 0.95, "%.2f mm (%.0f %%), %.2f mm (%.0f %%)" % (ro * 1000, fo * 100, ru * 1000, fu * 100))
    hou.node(r["pattern"]).destroy(); hou.node(r["garment"]).destroy()
elif "clone" in want:
    print("== clone skipped: no avatar at %s" % du.AVATAR)


# ==== 10. GPU: two garments in one solver (Garment Sim's third input)
if "multi" in want and os.path.exists(du.AVATAR):
    print("== multi: the T-shirt (Layer 0) and an outer T-shirt (Layer 1, Shrinkage 108 %) in one solver, on the avatar")
    ra = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    rb = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    pa, pb = hou.node(ra["pattern"]).node("garment_pattern"), hou.node(rb["pattern"]).node("garment_pattern")
    sim = hou.node(ra["shape"])
    outer_names = [p["name"] for p in gp.load(pb)[0]]
    gly.set_layer(pb, outer_names, layer=1)
    gly.set_shrink(pb, outer_names, 108, 108)
    om = hou.node(ra["garment"]).createNode("object_merge", "outer_garment")
    om.parm("objpath1").set(hou.node(rb["shape"]).inputs()[0].path())   # the second chain's arranged garment
    sim.setInput(2, om)
    t0 = time.time()
    info, Pd, hdr, ended = du.solve_until_rest(sim, idle=60, frames=3000, on_line=beat)
    mm = du.measure(info, Pd, sim.node("body_triangles").geometry())
    ptc = info["patch"].astype(str)
    outer = np.flatnonzero(np.char.startswith(ptc, "garment2/"))
    inner = np.flatnonzero(~np.char.startswith(ptc, "garment2/"))
    rr, fr = outside(info, Pd, outer, inner)
    print("   %d + %d points in one model; %s; seams %.2f mm, inside %d, outer %.2f mm in front of the inner (%.0f %% of its points) (%.0f s)" % (
        len(inner), len(outer), ended, mm["gap"] * 1000, mm["inside"], rr * 1000, fr * 100, time.time() - t0))
    check("two garments in one model and one solver process: the outer's panels garment2/..., point_garment, layers 0 / 1",
          len(outer) > 0 and len(inner) > 0 and (info["point_garment"][outer] == 1).all() and (info["point_layer"][outer] == 1).all() and (info["point_layer"][inner] == 0).all())
    check("multi-garment drape: at rest, every seam of both within 2 mm, none inside the body", "(at rest)" in ended and mm["gap"] <= 0.002 and mm["inside"] == 0,
          "%s, %.2f mm, %d inside" % (ended, mm["gap"] * 1000, mm["inside"]))
    check("... the outer garment (Layer 1) lies outside the inner one (in front of it along its front normals, 95 % of the points)", rr > 0 and fr >= 0.95,
          "%.2f mm, %.0f %%" % (rr * 1000, fr * 100))
    for r_ in (ra, rb):
        hou.node(r_["pattern"]).destroy(); hou.node(r_["garment"]).destroy()
elif "multi" in want:
    print("== multi skipped: no avatar at %s" % du.AVATAR)

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
