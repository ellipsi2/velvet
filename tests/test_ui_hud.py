"""Headless checks of ladder stage 1's display, statistics, avatar menu and Property Editor (docs/md_comparison.md rows
Show Statistics, Show Simulation Speed, 2D / 3D display and surface modes, Arrangement Point Size, Menu, Avatar
right-click menu, Property Editor, Add Bounding Volume for hands and feet):

  parms    the new parameters: Garment Sim's Display folder and Fabric List, Garment Pattern's Display folder and
           panel Fabric, Garment Avatar's Avatar Translate, Arrangement Point Size and Add Hand and Foot Volumes.
  stats    Show Statistics: garment_shape.statistics against counts made here from the geometry (points, edges each
           once, triangles, patterns, seams); Show Simulation Speed with the real solver (a session whose frames come
           from garment_link.py): the frames a second over the last 2 s against the solver's own step time and its 60
           frames a second cap, the step time equal to the solver's header; the 3D tool puts them in the viewport's
           info panel (hudInfo) when Show Statistics is on and takes the panel away when it is off.
  display3d  on the stage-1 T-shirt on the reference avatar's skin (drape_util.SKIN): the garment object's VIEW (Show
           Garment, Show Avatar, Show Arrangement Points as spheres of Arrangement Point Size, 3D Surface Solid /
           Wireframe / Translucent), the 3D tool's Display menu setting them, Show Sewing Lines drawing one line per
           sewn point pair; OUT stays the garment alone with the render flag.
  avatar   hands and feet: default volumes Hand_L / Hand_R / Foot_L / Foot_R from the finger and toe joints, fitted to the
           naked skin, with their arrangement points; Add Hand and Foot Volumes on a node without them; the arm and leg
           volumes keep their size.  The avatar's right mouse button menu of the 3D tool: shown over the avatar alone,
           Hide / Show Avatar, Avatar Collision, Move to Ground / Center, Reset (one undo step each).  Arrangement
           Point Size: the guide's pscale and the dots of the arrangement and avatar tools.
  display2d  the pattern tool (garment_pattern_edit.py) with stand-ins: Display menu toggles and 2D Surface (Solid,
           Translucent, Wireframe, Random Color) in the fill drawable, sewing lines in each seam's colour, pattern
           names, grainlines, line lengths and link lines on and off.
  props    Property Editor and Select All with Same Property in the pattern tool, the sewing tool (seams: lengths,
           Reverse) and the 3D tool (Flip, Flat, Linked shown), with a stand-in dialog.

Real clicks and the drawn viewport are not tested: the states get made-up events and stand-in drawables.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_ui_hud.py [section ...]   (exit code 1 when a check fails)"""
import math, os, sys, time
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_pattern as gp
import garment_arrange as ga
import garment_shape as gs
import garment_link as gl
import drape_util as du

SECTIONS = ("parms", "stats", "display3d", "avatar", "display2d", "props")
want = [s for s in sys.argv[1:] if s in SECTIONS] or list(SECTIONS)
failed = []
R_ = hou.uiEventReason


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    sys.stdout.flush()
    if not ok:
        failed.append(name)


# ---- stand-ins for the scene viewer (hython has none)
class Drawable(object):
    def __init__(self, *args):
        self.geo, self.shown, self.params = hou.Geometry(), False, {}

    def setGeometry(self, g):
        self.geo = g

    def setParams(self, params):
        self.params.update(params)

    def show(self, on):
        self.shown = on

    def draw(self, handle, params=None):
        pass


class Text(Drawable):
    def __init__(self, *args):
        Drawable.__init__(self)
        self.texts = []

    def draw(self, handle, params=None):
        self.texts.append((params or {}).get("text", ""))


class Dialog(object):
    """hou.ui stand-in: readMultiInput answers from `answers` and records what it was asked."""
    def __init__(self):
        self.answers, self.asked = [], []

    def readMultiInput(self, message, labels, **kw):
        self.asked.append((message, labels, kw.get("initial_contents")))
        return self.answers.pop(0)

    def paneTabs(self):
        return []

    def __getattr__(self, name):
        return getattr(hou.ui, name)


class Hou(object):
    GeometryDrawable = Drawable
    TextDrawable = Text
    ui = Dialog()

    def __getattr__(self, name):
        return getattr(hou, name)


class Camera(object):
    """An orthographic front view, 1000 pixels a metre."""
    def __init__(self):
        self.right, self.up, self.back = np.array([1.0, 0, 0]), np.array([0.0, 1, 0]), np.array([0.0, 0, 1])
        self.s = 1000.0

    def mapToScreen(self, p):
        p = np.array(p, dtype=float)
        return hou.Vector2(float(p @ self.right * self.s), float(p @ self.up * self.s))

    def mapToWorld(self, x, y):
        return hou.Vector3(0, 0, -1), hou.Vector3(x / self.s, y / self.s, 5)

    def size(self):
        return (0, 0, 800, 600)

    def type(self):
        return hou.geometryViewportType.Front

    def changeType(self, t):
        pass

    def draw(self):
        pass


class Viewer(object):
    def __init__(self):
        self.vp, self.said, self.hud = Camera(), [], []

    def curViewport(self):
        return self.vp

    def flashMessage(self, icon, text, seconds):
        self.said.append(text)

    def setPromptMessage(self, text):
        self.said.append(text)

    def hudInfo(self, template=None, values=None, show=None, **kw):
        self.hud.append({"template": template, "values": values, "show": show})

    def name(self):
        return "viewer"


class Device(object):
    def __init__(self, key=""):
        self.key = key

    def keyString(self):
        return self.key

    def isShiftKey(self):
        return False


class Event(object):
    """A pointer at (x, y) metres in the front view, looking along -Z."""
    def __init__(self, reason, x=0.0, y=0.0):
        self.r, self.xy = reason, (x, y)

    def reason(self):
        return self.r

    def ray(self):
        return hou.Vector3(self.xy[0], self.xy[1], 5.0), hou.Vector3(0, 0, -1)

    def device(self):
        return Device()


def menu_states(items):
    """A stand-in of onMenuPreOpen's menu_item_states for these items."""
    return {k: {"enable": True, "value": False, "visible": True} for k in items}


gs._say = lambda node, short, detail=None, warn=False: detail or short   # no viewers here
have_avatar = os.path.exists(du.AVATAR)


def tshirt():
    """The stage-1 T-shirt on the reference avatar's naked skin, its arrangement kept as the shape (no solver)."""
    t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(t["shape"])
    kept = hou.Geometry()
    kept.merge(sim.node("start_from_last").geometry())
    sim.parm("shape_kept").set(kept)
    return t, sim


def prims_of(node):
    g = hou.node(node).geometry()
    return len(g.prims()), g


# ==== parameters
if "parms" in want:
    print("== parms")
    r = gt.make_chain(workspace=False)
    sim, pat = hou.node(r["shape"]), hou.node(r["pattern"] + "/garment_pattern")
    want_sim = {"showstats": 0, "showgarment": 1, "showavatar": 1, "showpoints": 0, "showsewing": 1, "surface3d": "solid", "fabrics": 0}
    got = {k: sim.evalParm(k) if sim.parm(k) is not None else None for k in want_sim}
    check("Garment Sim: Display folder and Fabric List with their defaults", got == want_sim, str(got))
    check("Garment Sim: a Fabric List row has every fabric value and Reset / Delete",
          all(sim.parmTemplateGroup().find(n) is not None for n in ("addfabric", "fabrics")) and
          set(gs.FABRIC_PARMS) == set(gl.FABRIC) | {"name"})
    want_pat = {"showseams": 1, "showlengths": 1, "shownames": 1, "showgrain": 0, "showlinks": 1, "surface2d": "solid", "pfabric": gl.DEFAULT_FABRIC}
    got = {k: pat.evalParm(k) if pat.parm(k) is not None else None for k in want_pat}
    check("Garment Pattern: Display folder and the panel Fabric", got == want_pat, str(got))
    av = hou.node(r["garment"]).createNode("garment_avatar", "avatar_parms")
    got = {"avatart": av.evalParmTuple("avatart") if av.parmTuple("avatart") else None, "pointsize": av.evalParm("pointsize") if av.parm("pointsize") else None,
           "addextremities": av.parm("addextremities") is not None}
    check("Garment Avatar: Avatar Translate, Arrangement Point Size, Add Hand and Foot Volumes", got == {"avatart": (0.0, 0.0, 0.0), "pointsize": 1.0, "addextremities": True}, str(got))
    view = hou.node(r["view"])
    check("the garment object displays VIEW and renders OUT", view.isDisplayFlagSet() and hou.node(r["out"]).isRenderFlagSet() and not hou.node(r["out"]).isDisplayFlagSet())

# ==== Show Statistics / Show Simulation Speed
if "stats" in want:
    print("== stats")
    r = gt.make_chain(workspace=False)
    sim = hou.node(r["shape"])
    kept = hou.Geometry()
    kept.merge(sim.node("start_from_last").geometry())
    sim.parm("shape_kept").set(kept)
    st = gs.statistics(sim)
    geo = sim.geometry()
    tris = np.array([[v.point().number() for v in p.vertices()] for p in geo.prims()])
    edges = {tuple(sorted((a, b))) for t in tris for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
    ref = {"points": len(geo.points()), "edges": len(edges), "triangles": len(tris), "patterns": len({p.attribValue("panel") for p in geo.prims()}),
           "seams": hou.node(r["sew"]).evalParm("seams")}
    print("statistics %s; counted here %s" % (st, ref))
    check("statistics: points, edges (each once), triangles, patterns, seams", all(st[k] == v for k, v in ref.items()) and ref["seams"] == 4 and ref["patterns"] == 2)
    check("statistics without a solver: no speed, solver off", st["fps"] is None and st["step"] is None and st["state"] == "off")

    # the solver runs; a session made here takes its frames as the timer would (garment_shape._tick's log rows)
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    S = gs._Session()
    S.node, S.settings, S.fabrics, S.P, S.key = sim, gs.solver_settings(sim), gs.fabric_list(sim), info["P"], info["key"]
    S.seamkey, S.pairs, S.seam_of, S.tris, S.patch, S.uv = info["seamkey"], info["pairs"], info["seam_of"], info["tris"], info["patch"], info["uv"]
    got = {}

    def on_line(line, prefix, ctl):
        ctl[1] += 1                                        # heartbeat
        if not line.startswith("generation 0 frame"):
            return
        if S.client is None:
            S.client = gl.attach(prefix, 0)
            if S.client is None:
                return
            hou.session._garment_shape = S
        f = int(S.client.hdr[1])
        S.log.append((time.perf_counter(), f, S.cooks, S.draws, 0, int(S.client.hdr[5]), int(S.client.hdr[2])))
        if f >= 240 and "stats" not in got:
            got["stats"] = gs.statistics(sim)
            got["hdr_step"] = int(S.client.hdr[2]) / 1000.0
            got["median"] = float(line.split("last 300 frames ")[1].split(" ms")[0])
    run = du.run(info, frames=300, every=1, on_line=on_line)
    hou.session._garment_shape = None
    st = got.get("stats")
    if st is None:
        check("statistics while the solver runs", False, run["ended"])
    else:
        cap = min(60.0, 1000.0 / max(got["median"], 1e-3))
        print("while simulating: %s; the solver's step %.2f ms (median %.2f), so at most %.1f frames a second" % (st, got["hdr_step"], got["median"], cap))
        check("Show Simulation Speed: frames a second over the last 2 s, as fast as the solver's step and 60 a second allow",
              st["fps"] is not None and 0.75 * cap <= st["fps"] <= 61.0, "%s frames/s, cap %.1f" % (st["fps"], cap))
        check("step time: the solver's header (ms)", st["step"] is not None and abs(st["step"] - got["hdr_step"]) < 1e-9 and 0.2 * got["median"] <= st["step"] <= 5.0 * got["median"],
              "%s ms, median %.2f" % (st["step"], got["median"]))
        check("statistics while the solver runs: the same counts, simulating", st["state"] == "simulating" and all(st[k] == v for k, v in ref.items()))
        text = gs.statistics_text(st)
        check("the info panel's text", text["fps"].endswith("frames/s") and text["step"].endswith(" ms") and text["points"] == str(ref["points"]), str(text))

    import garment_shape_drag as gsd
    gsd.hou = Hou()
    v = Viewer()
    state = gsd.State(gsd.NAME, v)
    state.onEnter({"node": sim})
    state.onDraw({"draw_handle": None})
    check("Show Statistics off: no info panel", not [h for h in v.hud if h["show"]], str(v.hud))
    state.onMenuAction({"menu_item": "showstats"})
    shown = [h for h in v.hud if h["show"] is True]
    check("Show Statistics on (the menu): the info panel shows the statistics", sim.evalParm("showstats") == 1 and shown
          and shown[-1]["values"]["points"] == str(ref["points"]) and shown[-1]["values"]["seams"] == str(ref["seams"])
          and [row["id"] for row in shown[-1]["template"]["rows"]] == [k for k, _ in gs.STAT_ROWS], str(shown[-1:]))
    state.hud_at = 0.0
    state.onDraw({"draw_handle": None})
    check("it is kept up to date while drawing", v.hud[-1]["values"] is not None and v.hud[-1]["template"] is None)
    state.onMenuAction({"menu_item": "showstats"})
    check("Show Statistics off again: the info panel goes", sim.evalParm("showstats") == 0 and v.hud[-1]["show"] is False)
    state.onExit({})

# ==== the garment view and the 3D tool's Display menu
if "display3d" in want and not have_avatar:
    print("== display3d: skipped, no avatar at %s" % du.AVATAR)
elif "display3d" in want:
    print("== display3d")
    t, sim = tshirt()
    view, out = t["view"], t["out"]
    n_cloth, _ = prims_of(out)
    n_all, g = prims_of(view)
    body = hou.node(t["body"]).geometry()
    check("VIEW: the garment and the avatar (Show Garment, Show Avatar on; points off)", n_all == n_cloth + len(body.prims()), "%d = %d + %d" % (n_all, n_cloth, len(body.prims())))
    import garment_shape_drag as gsd
    gsd.hou = Hou()
    v = Viewer()
    state = gsd.State(gsd.NAME, v)
    state.onEnter({"node": sim})
    state.onMenuAction({"menu_item": "showpoints"})
    guide = hou.node(t["body"]).geometry(1)
    named = [p for p in guide.points() if p.attribValue("pscale") > 0]   # the arrangement points (not the joints or volume lines)
    n_pts, g = prims_of(view)
    per = (n_pts - n_all) / max(len(named), 1)
    check("Show Arrangement Points (menu): a sphere on every arrangement point", sim.evalParm("showpoints") == 1 and n_pts > n_all and per == int(per),
          "%d more prims for %d points" % (n_pts - n_all, len(named)))
    sp = hou.node(t["garment"] + "/view_point_spheres").geometry()
    first = np.array([p.position() for p in sp.points()[:int(len(sp.points()) / len(named))]])
    r1 = float(np.ptp(first, axis=0).max() / 2)
    hou.node(t["body"]).parm("pointsize").set(2.0)
    sp = hou.node(t["garment"] + "/view_point_spheres").geometry()
    first = np.array([p.position() for p in sp.points()[:int(len(sp.points()) / len(named))]])
    r2 = float(np.ptp(first, axis=0).max() / 2)
    check("Arrangement Point Size: the spheres are POINT_RADIUS x size", abs(r1 - ga.POINT_RADIUS) < 0.15 * ga.POINT_RADIUS and abs(r2 - 2 * ga.POINT_RADIUS) < 0.3 * ga.POINT_RADIUS,
          "%.4f / %.4f m" % (r1, r2))
    hou.node(t["body"]).parm("pointsize").set(1.0)
    state.onMenuAction({"menu_item": "showpoints"})
    state.onMenuAction({"menu_item": "showgarment"})
    n, g = prims_of(view)
    check("Show Garment off (menu): the avatar alone; OUT still the garment", sim.evalParm("showgarment") == 0 and n == len(body.prims()) and prims_of(out)[0] == n_cloth)
    state.onMenuAction({"menu_item": "showgarment"})
    for k, mode in enumerate(("wireframe", "translucent", "solid")):
        state.onMenuAction({"menu_item": "surface3d", "surface3d": ("solid", "wireframe", "translucent").index(mode)})
        n, g = prims_of(view)
        polys = [p for p in g.prims() if p.type() == hou.primType.Polygon]
        if mode == "wireframe":
            open_ = sum(1 for p in polys if not p.isClosed())
            check("3D Surface Wireframe: the garment as its edges (open lines)", sim.evalParm("surface3d") == "wireframe" and open_ > n_cloth, "%d lines" % open_)
        elif mode == "translucent":
            # vertex Alpha, the class of the avatar's own (FBX) Alpha; the garment comes first in VIEW
            alpha = np.array(g.vertexFloatAttribValues("Alpha")) if g.findVertexAttrib("Alpha") else np.zeros(0)
            n_vtx = sum(len(p.vertices()) for p in hou.node(out).geometry().prims())
            own = np.array(body.vertexFloatAttribValues("Alpha")) if body.findVertexAttrib("Alpha") else np.ones(len(alpha) - n_vtx)
            check("3D Surface Translucent: the garment's vertices see-through (Alpha 0.35), the avatar's its own", len(alpha) == n_vtx + len(own)
                  and np.allclose(alpha[:n_vtx], 0.35) and np.allclose(alpha[n_vtx:], own), "garment %s, avatar %s" % (np.unique(np.round(alpha[:n_vtx], 3)), np.unique(np.round(alpha[n_vtx:], 3))))
        else:
            alpha = np.array(g.vertexFloatAttribValues("Alpha")) if g.findVertexAttrib("Alpha") else np.ones(n_vtx)
            check("3D Surface Solid: as the garment is (not see-through)", n == n_all and g.findPointAttrib("Alpha") is None and not np.isclose(alpha[:n_vtx], 0.35).any())
    state._update()
    pairs = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)["pairs"]
    check("Show Sewing Lines: a line per sewn point pair", len(state.draw["sewing"].geo.prims()) == len(pairs) > 0,
          "%d lines, %d pairs" % (len(state.draw["sewing"].geo.prims()), len(pairs)))
    state.onMenuAction({"menu_item": "showsewing"})
    check("Show Sewing Lines off: none", len(state.draw["sewing"].geo.prims()) == 0)
    state.onMenuAction({"menu_item": "showsewing"})

    def line_lengths():
        g = state.draw["sewing"].geo
        return np.array([(p.vertices()[0].point().position() - p.vertices()[1].point().position()).length() for p in g.prims()])

    # while the solver runs the lines follow the cloth: a new frame of the session redraws them from the garment as it
    # is now (here a shape with the seams pulled closed), without any other event
    before = line_lengths()
    start = sim.node("start_from_last").geometry()
    closed = hou.Geometry()
    closed.merge(start)
    P = np.frombuffer(closed.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).copy()
    P[pairs[:, 1]] = P[pairs[:, 0]]
    closed.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
    kept_before = sim.parm("shape_kept").eval()
    sim.parm("shape_kept").set(closed)
    sim.cook(force=True)                                   # cooked before the stand-in session (Garment Sim's cook reads a real one)

    class Running:
        log, draws = [(0.0, 7, 0, 0, 0, 0, 0)], 0
    real_session = gs.session
    gs.session = lambda node=None: Running
    try:
        state.onDraw({"draw_handle": None})
        after_first = line_lengths()
        state.onDraw({"draw_handle": None})                # the same frame: kept as it is
    finally:
        gs.session = real_session
    now = np.array([np.linalg.norm(a - b) for a, b in gs.sewing_lines(sim)])
    check("Show Sewing Lines while simulating: each new frame redraws them from the cloth as it is (not the shape at entering)",
          len(before) and len(after_first) == len(now) == len(before) and np.allclose(after_first, now, atol=1e-6) and np.abs(now - before).max() > 0.01,
          "%d lines: longest %.3f m at entering, %.3f m after the frame, the garment's now %.3f m" % (
              len(before), before.max() if len(before) else -1, after_first.max() if len(after_first) else -1, now.max() if len(now) else -1))
    sim.parm("shape_kept").set(kept_before)
    state._update()
    st = {k: {"value": None} for k, _ in gsd.DISPLAY}
    state.onMenuPreOpen({"menu": gsd.NAME + "_display", "menu_item_states": st, "menu_states": {}})
    check("the Display menu shows the toggles", all(st[k]["value"] == bool(sim.evalParm(k)) for k, _ in gsd.DISPLAY), str(st))
    ms = {}
    state.onMenuPreOpen({"menu": "surface3d", "menu_item_states": {}, "menu_states": ms})
    check("the 3D Surface strip shows the node's", ms.get("value") == "solid")
    state.onExit({})

# ==== hands, feet and the avatar menu
if "avatar" in want and not have_avatar:
    print("== avatar: skipped, no avatar at %s" % du.AVATAR)
elif "avatar" in want:
    print("== avatar")
    t, sim = tshirt()
    av = hou.node(t["body"])
    js = ga.joints(av.node("skeleton_out").geometry())
    check("finger and toe ends found on the avatar", all(k in js for k in ("fingers.l", "fingers.r", "toe.l", "toe.r")),
          " ".join(sorted(k for k in js if "." in k)))
    vols = {v["name"]: v for v in ga.volumes_of(av)}
    check("Fit to Avatar made the hand and foot volumes", all(n in vols for n in ga.HAND_FOOT), " ".join(vols))
    skin = np.array(av.node("skin").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    print("skin: %d points (%s)" % (len(skin), du.SKIN))
    for name in ga.HAND_FOOT:
        v = vols[name]
        a, b = ga.axis(js, v)
        u, s_, f_ = ga.frame(a, b)
        L = float(np.linalg.norm(b - a))
        p = skin - a
        tt = p @ u
        c = a + v["centre"][0] * s_ + v["centre"][1] * f_
        q = skin - c
        rs_, rf_ = q @ s_, q @ f_
        along = (tt >= 0) & (tt <= L)
        near = along & (np.hypot(rs_ / v["radii"][0], rf_ / v["radii"][1]) <= 1.6)
        inside = near & (np.hypot(rs_ / v["radii"][0], rf_ / v["radii"][1]) <= 1.0)
        print("%s: %.3f m long, radii %.3f / %.3f m, centre %.3f / %.3f; %d skin points near, %.1f %% inside" % (
            name, L, v["radii"][0], v["radii"][1], v["centre"][0], v["centre"][1], near.sum(), 100.0 * inside.sum() / max(near.sum(), 1)))
        check("%s: fitted to the skin around it (radii 1.5 - 8 cm, the skin beside it inside)" % name,
              0.015 <= min(v["radii"]) and max(v["radii"]) <= 0.08 and near.sum() > 50 and inside.sum() >= 0.95 * near.sum(), str(v["radii"]))
    guide = av.geometry(1)
    names = {p.attribValue("name") for p in guide.points() if p.attribValue("name")}
    check("arrangement points on the hands and feet", all(any(n.startswith(v + "_") for n in names) for v in ga.HAND_FOOT),
          " ".join(sorted(n for n in names if n.startswith(("Hand", "Foot")))))
    arm = dict(vols["Arm_L"])
    # a node without them: Add Hand and Foot Volumes adds them, the volumes it has stay
    keep = [v for v in ga.volumes_of(av) if v["name"] not in ga.HAND_FOOT]
    ga._set_rows(av, "volumes", ga.VOL_PARMS, keep)
    before = {v["name"]: v for v in ga.volumes_of(av)}
    added = ga.add_hand_foot_volumes(av)
    after = {v["name"]: v for v in ga.volumes_of(av)}
    check("Add Hand and Foot Volumes: the four added, the others unchanged", sorted(added) == sorted(ga.HAND_FOOT)
          and all(after[n] == before[n] for n in before), str(added))
    check("again: nothing to add", ga.add_hand_foot_volumes(av) == [])
    vols_no = [dict(v) for v in keep]
    ga.fit(js, vols_no, skin)
    arm_no = next(v for v in vols_no if v["name"] == "Arm_L")
    check("the arm volume keeps its size with or without the hand volume (the hand's skin is the hand's)",
          np.allclose(arm["radii"], arm_no["radii"], atol=0.004), "%s vs %s" % (arm["radii"], arm_no["radii"]))

    import garment_shape_drag as gsd
    gsd.hou = Hou()
    v = Viewer()
    state = gsd.State(gsd.NAME, v)
    state.onEnter({"node": sim})
    cloth = sim.geometry()
    chest = np.array(cloth.boundingBox().center())
    # over the avatar: a ray through the middle of the head (no cloth there); over the cloth: through the chest
    skin_box = av.node("skin").geometry().boundingBox()
    top = np.array(skin_box.maxvec())
    head = (0.0, float(top[1]) - 0.08)
    every = [k for k, _ in gsd.AVATAR] + list(gsd.CLOTH_ITEMS)

    def open_menu(x, y):
        state.onMouseEvent({"ui_event": Event(R_.Located, x, y)})
        sts = menu_states(every)
        state.onMenuPreOpen({"menu": gsd.MENU, "menu_item_states": sts, "menu_states": {}})
        return sts
    sts = open_menu(*head)
    check("right mouse button over the avatar: its menu alone", state.on_avatar and all(sts[k]["visible"] for k, _ in gsd.AVATAR)
          and not any(sts[k]["visible"] for k in gsd.CLOTH_ITEMS))
    sts = open_menu(float(chest[0]), float(chest[1]))
    check("over the cloth: the cloth's menu, not the avatar's", not state.on_avatar and not any(sts[k]["visible"] for k, _ in gsd.AVATAR)
          and all(sts[k]["visible"] for k in gsd.CLOTH_ITEMS))
    open_menu(*head)
    n0 = len(hou.node(t["view"]).geometry().prims())
    state.onMenuAction({"menu_item": "avatarshow"})
    n1 = len(hou.node(t["view"]).geometry().prims())
    check("Hide Avatar: Garment Sim's Show Avatar off, the avatar leaves VIEW", sim.evalParm("showavatar") == 0 and n1 == n0 - len(av.geometry().prims()))
    hou.undos.performUndo()
    check("Hide Avatar is one undo step", sim.evalParm("showavatar") == 1)
    state.onMenuAction({"menu_item": "avatarcollide"})
    check("Deactivate Avatar Collision: Garment Sim's Avatar-Cloth Collision off", sim.evalParm("avatarcollide") == 0)
    state.onMenuAction({"menu_item": "avatarcollide"})
    check("Activate Avatar Collision", sim.evalParm("avatarcollide") == 1)
    av.parmTuple("avatart").set((0.3, 0.2, -0.1))
    state.onMenuAction({"menu_item": "avatarground"})
    lo = av.node("skin").geometry().boundingBox().minvec()[1]
    check("Move Avatar to Ground: its lowest skin point on the ground", abs(lo - sim.evalParm("groundheight")) < 1e-4, "lowest %.5f m" % lo)
    state.onMenuAction({"menu_item": "avatarcenter"})
    c = av.node("skin").geometry().boundingBox().center()
    check("Move Avatar to Center: its bounding box centred on the Y axis", abs(c[0]) < 1e-4 and abs(c[2]) < 1e-4, "%.5f %.5f" % (c[0], c[2]))
    hou.undos.performUndo()
    check("Move Avatar to Center is one undo step", abs(av.node("skin").geometry().boundingBox().center()[0]) > 1e-3)
    state.onMenuAction({"menu_item": "avatarreset"})
    check("Reset Avatar Transform: translate 0", av.evalParmTuple("avatart") == (0.0, 0.0, 0.0))
    state.onExit({})

    # Arrangement Point Size in the guide and the tools' dots
    sizes = {}
    for size in (1.0, 2.5):
        av.parm("pointsize").set(size)
        g = av.geometry(1)
        ps = {p.attribValue("pscale") for p in g.points() if p.attribValue("name")}
        sizes[size] = ps
    # the arrangement points carry POINT_RADIUS x size, the named joints 0 (no sphere)
    check("Arrangement Point Size: the guide's pscale", np.allclose(sorted(sizes[1.0]), [0.0, ga.POINT_RADIUS])
          and np.allclose(sorted(sizes[2.5]), [0.0, 2.5 * ga.POINT_RADIUS]), str(sizes))
    import garment_arrange_pick as gap_, garment_avatar_edit as gae
    gap_.hou = Hou(); gae.hou = Hou()
    ap = gap_.State(gap_.NAME, Viewer())
    ap.onEnter({"node": hou.node(t["placed"])})
    ae = gae.State(gae.NAME, Viewer())
    ae.onEnter({"node": av})
    check("the arrangement tool's and the avatar tool's dots grow with it", abs(ap.draw["points"].params.get("radius", 0) - 9.0 * 2.5) < 1e-6
          and abs(ae.dots.params.get("radius", 0) - gae.DOT * 2.5) < 1e-6, "%s / %s" % (ap.draw["points"].params.get("radius"), ae.dots.params.get("radius")))
    av.parm("pointsize").set(1.0)

# ==== the pattern tool's Display
if "display2d" in want:
    print("== display2d")
    r = gt.make_chain(workspace=False)
    pat, sew = hou.node(r["pattern"] + "/garment_pattern"), hou.node(r["sew"])
    import garment_pattern_edit as gpe
    gpe.hou = Hou()
    v = Viewer()
    ps = gpe.State(gpe.NAME, v)
    ps.onEnter({"node": pat})
    panels = gp.load(pat)[0]
    fill = lambda: ps.fill.geo

    def colors():
        g = fill()
        return {(round(c[0], 3), round(c[1], 3), round(c[2], 3), round(a, 3)) for c, a in zip(
            [g.prim(i).attribValue("Cd") for i in range(len(g.prims()))], [g.prim(i).attribValue("Alpha") for i in range(len(g.prims()))])}
    area = lambda g: sum(p.intrinsicValue("measuredarea") for p in g.prims())
    want_area = sum(abs(gp.area([q[:2] for q in p["pts"]])) for p in panels)
    check("2D Surface Solid: each panel filled, opaque", ps.fill.shown and abs(area(fill()) - want_area) < 0.01 * want_area and colors() == {tuple(round(x, 3) for x in gpe.FILL["solid"])},
          "%.4f / %.4f m2, %s" % (area(fill()), want_area, colors()))
    ps.onMenuAction({"menu_item": "surface2d", "surface2d": gpe.SURFACES.index("translucent")})
    check("Translucent: see-through", pat.evalParm("surface2d") == "translucent" and {c[3] for c in colors()} == {gpe.FILL["translucent"][3]})
    ps.onMenuAction({"menu_item": "surface2d", "surface2d": gpe.SURFACES.index("random")})
    check("Random Color: a colour a panel", len(colors()) == len(panels), str(colors()))
    ps.onMenuAction({"menu_item": "surface2d", "surface2d": gpe.SURFACES.index("wireframe")})
    check("Wireframe: no fill, the outlines", len(fill().prims()) == 0 and not ps.fill.shown and len(ps.guides["outline"].geo.prims()) > 0)
    ps.onMenuAction({"menu_item": "surface2d", "surface2d": gpe.SURFACES.index("solid")})
    seams = ps.guides["seamline"].geo
    cds = {tuple(round(x, 3) for x in p.points()[0].attribValue("Cd")) for p in seams.prims()}
    check("Show Sewing Lines: both edges of every seam in its colour, a dashed line between them", len(seams.prims()) == 2 * sew.evalParm("seams")
          and len(cds) == sew.evalParm("seams") and len(ps.guides["seamlink"].geo.prims()) == sew.evalParm("seams"), "%d edges, colours %s" % (len(seams.prims()), cds))
    ps.onMenuAction({"menu_item": "showseams", "showseams": False})
    check("Show Sewing Lines off", pat.evalParm("showseams") == 0 and len(ps.guides["seamline"].geo.prims()) == 0)
    v.vp = Camera()
    ps.onDraw({"draw_handle": None})
    texts = [x for x in ps.label.texts if any(p["name"] in x for p in panels)]
    check("Show Pattern Names: each panel's name drawn", len(texts) == len(panels), str(texts))
    ps.onMenuAction({"menu_item": "shownames", "shownames": False})
    ps.label.texts = []
    ps.onDraw({"draw_handle": None})
    check("Show Pattern Names off", not any(p["name"] in x for x in ps.label.texts for p in panels))
    ps.onMenuAction({"menu_item": "showgrain", "showgrain": True})
    grain = ps.guides["grain"].geo
    vertical = [p for p in grain.prims() if len(p.points()) == 2]
    check("Show Grainline: a vertical line (pattern y) through each panel with arrow heads", len(vertical) == len(panels)
          and all(abs(p.points()[0].position()[0] - p.points()[1].position()[0]) < 1e-9 for p in vertical) and len(grain.prims()) == 3 * len(panels))
    ps.tool = "edit"
    ps.sel_panels, ps.sel_pts = set(), {q[3] for q in panels[0]["pts"]}
    ps._redraw()
    n_on = len(ps.labels)
    ps.onMenuAction({"menu_item": "showlengths", "showlengths": False})
    check("Show Line Lengths off: none written", n_on > 0 and len(ps.labels) == 0 and pat.evalParm("showlengths") == 0, "%d before" % n_on)
    panels2, nextid = gp.load(pat)
    ok_link, nextid = gp.link(panels2, "front", "back", gp.INSTANCE, nextid)
    gp.store(pat, panels2, nextid)
    ps._load(); ps._redraw()
    n_links = len(ps.guides["linkline"].geo.prims())
    ps.onMenuAction({"menu_item": "showlinks", "showlinks": False})
    check("Show Symmetry / Link Lines: linked panels' outlines in blue, off: none", n_links > 0 and len(ps.guides["linkline"].geo.prims()) == 0, "%d lines" % n_links)
    ps.onMenuAction({"menu_item": "showlinks", "showlinks": True})
    sts = {k: {"value": None} for k, _, _ in gpe.DISPLAY}
    ps.onMenuPreOpen({"menu": "garment_pattern_display", "menu_item_states": sts, "menu_states": {}})
    check("the Display menu shows the node's toggles", all(sts[k]["value"] == bool(pat.evalParm(k)) for k, _, _ in gpe.DISPLAY), str(sts))
    ms = {}
    ps.onMenuPreOpen({"menu": "surface2d", "menu_item_states": {}, "menu_states": ms})
    check("the 2D Surface strip shows the node's", ms.get("value") == "solid")
    ps.onExit({})

# ==== Property Editor and Select All with Same Property
if "props" in want:
    print("== props")
    r = gt.make_chain(workspace=False)
    sim, pat, sew = hou.node(r["shape"]), hou.node(r["pattern"] + "/garment_pattern"), hou.node(r["sew"])
    gs.add_fabric(sim, "Denim", stretchweft=800.0, stretchwarp=800.0)
    import garment_pattern_edit as gpe
    gpe.hou = Hou()
    v = Viewer()
    ps = gpe.State(gpe.NAME, v)
    ps.onEnter({"node": pat})
    ps._tool("move")
    ps.sel_panels = {0, 1}
    dlg = Hou.ui
    dlg.answers = [(0, ("Denim", "12", ""))]
    done = ps.properties(ui=dlg)
    msg, labels, initial = dlg.asked[-1]
    check("pattern tool Properties...: the dialog lists both panels with their fabric, distances and link", "front:" in msg and "back:" in msg
          and "Default_Fabric" in msg and labels[0] == "Fabric" and initial[0] == gl.DEFAULT_FABRIC, msg)
    check("what is typed is set on both: Fabric and Particle Distance (mm)", gp.panel_fabric(pat, "front") == gp.panel_fabric(pat, "back") == "Denim"
          and np.isclose(gp.panel_properties(pat, "front")["pdist"], 0.012) and np.isclose(gp.panel_properties(pat, "back")["pdist"], 0.012)
          and gp.panel_properties(pat, "front")["cthick"] is None, str(done))
    dlg.answers = [(0, ("Silk", "", ""))]
    ps.properties(ui=dlg)
    check("a fabric not in the Fabric List is refused", gp.panel_fabric(pat, "front") == "Denim" and any("no fabric 'Silk'" in s for s in v.said[-2:]), v.said[-1])
    hou.undos.performUndo()
    check("Properties... is one undo step", gp.panel_fabric(pat, "front") == gl.DEFAULT_FABRIC and gp.panel_properties(pat, "front")["pdist"] is None,
          "%s %s" % (gp.panel_fabric(pat, "front"), gp.panel_properties(pat, "front")))
    gp.set_panel_fabric(pat, "back", "Denim")
    ps._load()
    ps.sel_panels = {1}
    same = ps.select_same("fabric")
    check("Select All with Same Property (fabric): the panels of the selected one's fabric", same == ["back"] and ps.sel_panels == {1})
    gp.set_panel_fabric(pat, "front", "Denim")
    ps._load()
    check("both on Denim: both selected", ps.select_same("fabric") == ["front", "back"] and ps.sel_panels == {0, 1})
    gp.set_panel_properties(pat, "front", pdist=0.02)
    ps._load()
    ps.sel_panels = {0}
    check("Same Particle Distance: only the panel with 20 mm", ps.select_same("pdist") == ["front"])
    ps.onExit({})

    # the sewing tool: seams' Property Editor
    import garment_sew_pick as gsp
    gsp.hou = Hou()
    sv = Viewer()
    ss = gsp.State(gsp.NAME, sv)
    ss.onEnter({"node": sew})
    ss._tool("edit")
    ss.multi, ss.selected = {0, 1}, 1
    rows = ss.seam_sheet()
    check("sewing tool Properties: each seam's two lengths and their difference", len(rows) == 2 and all(abs(r_["diff"] - (r_["len"][0] - r_["len"][1])) < 1e-12 for r_ in rows),
          str(rows))
    flip0 = [sew.evalParm("flip%d" % i) for i in (1, 2)]
    dlg.answers = [(0, ("on",))]
    flipped = ss.properties(ui=dlg)
    msg = dlg.asked[-1][0]
    check("the dialog compares the lengths (mm) and says the direction", "seam 1:" in msg and "seam 2:" in msg and "difference" in msg and "mm" in msg, msg)
    check("Reverse on: both seams reversed", sorted(flipped) == [0, 1] and all(r_["reverse"] for r_ in ss.seam_sheet()),
          "%s, flip %s -> %s" % (flipped, flip0, [sew.evalParm("flip%d" % i) for i in (1, 2)]))
    ss.multi, ss.selected = {0}, 0
    same = ss.select_same("reverse")
    check("Same Direction: the reversed seams", same == [0, 1], str(same))
    ss.multi, ss.selected = {2}, 2
    same = ss.select_same("reverse")
    check("Same Direction from a seam not reversed: the others not reversed", same == [2, 3], str(same))
    same = ss.select_same("match")
    check("Same Length Check: the seams whose halves match (within 5 mm) like seam 3", 2 in same and all(
        ss.seam_sheet([i])[0]["match"] == ss.seam_sheet([2])[0]["match"] for i in same), str(same))
    ss.onExit({})

    # the 3D tool: Flip / Flat / Linked shown, Select All with Same Property
    if have_avatar:
        t, sim3 = tshirt()
        pat3 = gs.pattern_of(sim3)
        import garment_shape_drag as gsd
        gsd.hou = Hou()
        v3 = Viewer()
        st3 = gsd.State(gsd.NAME, v3)
        st3.onEnter({"node": sim3})
        st3.selected = ["sleeve_l", "sleeve_r"] if all(n in [p["name"] for p in gp.load(pat3)[0]] for n in ("sleeve_l", "sleeve_r")) else [gp.load(pat3)[0][0]["name"]]
        dlg.answers = [(1, ("", "", ""))]
        st3.properties(ui=dlg)
        msg = dlg.asked[-1][0]
        check("3D tool Properties...: Flip, Flat and the arrangement point shown with Fabric and link", "Flip" in msg and "Flat" in msg and "point" in msg
              and ("linked" in msg.lower()), msg)
        names3 = [p["name"] for p in gp.load(pat3)[0]]
        check("3D tool Same Fabric: every panel (all Default_Fabric)", sorted(st3.select_same("fabric")) == sorted(names3))
        st3.onExit({})

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
