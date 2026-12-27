"""Headless checks of Garment Arrange's arranging and of its viewer state (houdini/viewer_states/garment_arrange_pick.py)
driven by made-up mouse, key and menu events: side names, symmetric arrangement, Flip Wrap Direction, the preview
against the cooked node, Flip Horizontally / Vertically (rigid 180 degree turns, pattern and seams untouched), Direct
Positioning on the avatar and on the garment (Shift keeps the rotation), Reset 2D Arrangement and Reset 3D Arrangement
(selected panels and all) into a stopped garment's kept shape.  The running solver's side of Reset 3D Arrangement is
in tests/test_drape.py.  Uses the stage-1 T-shirt on the reference avatar (skipped without its FBX:
tests/drape_util.py AVATAR, or VELVET_AVATAR).  Real keys, clicks and the right mouse button menu need an open Houdini
and are not tested here: the state's handlers get made-up events, its drawables are stand-ins.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_arrange.py   (exit code 1 when a check fails)"""
import os, sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_arrange as ga
import garment_shape as gs
import drape_util as du

failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


names = {"sleeve_l": "sleeve_r", "Arm_L_Top": "Arm_R_Top", "Leg_R_Thigh_Front": "Leg_L_Thigh_Front", "Hand.L": "Hand.R",
         "LeftArm": None, "Body_Waist_Front": None, "collar": None}
got = {n: ga.mirror(n) for n in names}
check("names of the other side", got == names, str(got))

import garment_arrange_pick                         # hython has no viewer state templates: that it imports is all
check("viewer state module imports", garment_arrange_pick.NAME == "garment_arrange_pick")

if not os.path.exists(du.AVATAR):
    print("== avatar: skipped, no file at %s" % du.AVATAR)
else:
    t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    node = hou.node(t["placed"])
    check("Garment Arrange has the viewer state", node.type().definition().sections()["DefaultState"].contents() == "garment_arrange_pick")

    def panel_P(name):
        geo = node.geometry()
        pts = sorted({v.point().number() for p in geo.prims() if p.attribValue("panel") == name for v in p.vertices()})
        return np.array([geo.point(i).position() for i in pts])

    node.parm("arrangements").set(0)
    done = ga.arrange_symmetric(node, "sleeve_l", "Arm_L_Top")
    check("symmetric arrangement", done == [("sleeve_l", "Arm_L_Top"), ("sleeve_r", "Arm_R_Top")], str(done))
    left, right = panel_P("sleeve_l"), panel_P("sleeve_r")
    check("sleeves on opposite arms", left[:, 0].min() > 0.1 and right[:, 0].max() < -0.1,
          "x %.3f..%.3f and %.3f..%.3f" % (left[:, 0].min(), left[:, 0].max(), right[:, 0].min(), right[:, 0].max()))
    check("mirror images", np.allclose(np.sort(left[:, 0]), np.sort(-right[:, 0]), atol=0.01), "")
    done = ga.arrange_symmetric(node, "front", "Body_Waist_Front")
    check("a panel without a side goes alone", done == [("front", "Body_Waist_Front")] and node.evalParm("arrangements") == 3, str(done))

    guide = ga.read_points(node.inputGeometry(1))
    prev = ga.preview(node.geometry(), "front", guide["Body_Waist_Front"])
    check("preview is where the node puts the panel", np.allclose(np.array(prev.pointFloatAttribValues("P")).reshape(-1, 3), panel_P("front"), atol=1e-5))

    before = panel_P("front")
    flipped = ga.flip_wrap(node, "front")
    after = panel_P("front")
    check("Flip Wrap Direction", flipped is True and not np.allclose(before, after, atol=1e-3) and np.allclose(before.mean(axis=0), after.mean(axis=0), atol=0.01),
          "centre %s -> %s" % (np.round(before.mean(axis=0), 3), np.round(after.mean(axis=0), 3)))
    check("flip of a panel with no row", ga.flip_wrap(node, "collar") is None)
    ga.arrange(node, "front", "Body_Chest_Front")
    check("moving keeps the flip", node.evalParm("flip%d" % ga.row_of(node, "front")) == 1)

    # ---- the viewer state, with made-up events and stand-in drawables
    class Drawable(object):
        def __init__(self, *args):
            self.geo = hou.Geometry()

        def setGeometry(self, g):
            self.geo = g

        def setParams(self, *args):
            pass

        def show(self, *args):
            pass

    class Hou(object):                                  # hou with stand-in drawables (hython has no scene viewer)
        GeometryDrawable = TextDrawable = Drawable

        def __getattr__(self, name):
            return getattr(hou, name)

    class Viewport(object):
        def mapToScreen(self, p):                       # a front view, 1000 pixels a metre
            return hou.Vector2(p[0] * 1000, p[1] * 1000)

        def draw(self):
            pass

    class Viewer(object):
        said = []

        def flashMessage(self, icon, text, seconds):
            self.said.append(text)

        def setPromptMessage(self, text):
            self.said.append(text)

        def curViewport(self):
            return Viewport()

    class Device(object):
        def __init__(self, shift, key):
            self.shift, self.key = shift, key

        def mouseX(self):                               # far from every arrangement point: rays alone pick
            return -1.0e6

        def mouseY(self):
            return -1.0e6

        def isShiftKey(self):
            return self.shift

        def keyString(self):
            return self.key

    class Event(object):
        def __init__(self, reason=hou.uiEventReason.Start, origin=(0, 0, 3), direction=(0, 0, -1), shift=False, key=""):
            self.r, self.o, self.d, self.dev = reason, origin, direction, Device(shift, key)

        def reason(self):
            return self.r

        def ray(self):
            return hou.Vector3(self.o), hou.Vector3(self.d)

        def device(self):
            return self.dev

    garment_arrange_pick.hou = Hou()
    state = garment_arrange_pick.State(garment_arrange_pick.NAME, Viewer())
    state.onEnter({"node": node})

    def click(origin, direction, shift=False, reason=hou.uiEventReason.Start):
        state.acted = 0.0
        state.onMouseEvent({"ui_event": Event(reason, origin, direction, shift)})

    def key(k):
        state.onKeyEvent({"ui_event": Event(key=k)})

    def menu(item):
        state.onMenuAction({"menu_item": item})

    def points_of(geo, name):
        return np.array(sorted({v.point().number() for p in geo.prims() if p.attribValue("panel") == name for v in p.vertices()}))

    def P_of(geo, name):
        return np.array(geo.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)[points_of(geo, name)]

    def outer(geo, name):
        """The panel's outer side from its triangles: each 3D triangle normal signed by the triangle's turn in the
        pattern (counter-clockwise there = the outer side, +Z), summed and normalised."""
        P = np.array(geo.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
        Q = np.array(geo.pointFloatAttribValues("pattern"), dtype=float).reshape(-1, 3)
        total = np.zeros(3)
        for prim in geo.prims():
            if prim.attribValue("panel") == name:
                a, b, c = [v.point().number() for v in prim.vertices()]
                turn = np.sign(np.cross(Q[b] - Q[a], Q[c] - Q[a])[2])
                total += turn * np.cross(P[b] - P[a], P[c] - P[a])
        return total / np.linalg.norm(total)

    def edges(geo, name):
        P = np.array(geo.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
        tri = np.array([[v.point().number() for v in prim.vertices()] for prim in geo.prims() if prim.attribValue("panel") == name])
        return np.linalg.norm(P[tri] - P[np.roll(tri, 1, axis=1)], axis=2)

    def turn(a, b):
        """The linear map (least squares) from shape a to shape b about their centres."""
        A, B = a - a.mean(axis=0), b - b.mean(axis=0)
        return np.linalg.lstsq(A, B, rcond=None)[0].T

    def centre_ray(name):
        """A ray at the panel's middle point from outside it, along its outer side."""
        geo = node.geometry()
        P = P_of(geo, name)
        mid = P[np.argmin(np.linalg.norm(P - P.mean(axis=0), axis=1))]
        n = outer(geo, name)
        return tuple(mid + 1.5 * n), tuple(-n)

    sim = hou.node(t["shape"])
    seams_before = gs._gather(sim.node("cloth_triangles").geometry(), sim.node("body_triangles").geometry(), sim)
    ga.arrange(node, "front", "Body_Waist_Front", flip=False)
    click(*centre_ray("front"))
    check("click selects a panel", state.selected == ["front"] and state.panel == "front", str(state.selected))
    geo = node.geometry()
    before, out0, e0 = P_of(geo, "front"), outer(geo, "front"), edges(geo, "front")
    c0, A0 = ga.panel_frame(node, "front")
    key("h")
    geo = node.geometry()
    after, M = P_of(geo, "front"), turn(before, P_of(geo, "front"))
    axis_h = np.linalg.svd(M + np.eye(3))[0][:, 0]      # a 180 degree turn: M + I = 2 a a^T
    check("Flip Horizontally (H): a rigid turn, not a mirror", np.abs(edges(geo, "front") - e0).max() < 1e-5 and abs(np.linalg.det(M) - 1) < 1e-3
          and np.allclose(M @ M.T, np.eye(3), atol=1e-3), "det %.4f, edge change %.1e" % (np.linalg.det(M), np.abs(edges(geo, "front") - e0).max()))
    check("Flip Horizontally: 180 degrees about the panel's own y axis through its centre", abs(np.trace(M) + 1) < 1e-3 and abs(abs(axis_h @ A0[1]) - 1) < 1e-3
          and np.allclose(ga.panel_frame(node, "front")[0], c0, atol=1e-6), "trace %.4f, axis %s, y %s" % (np.trace(M), np.round(axis_h, 3), np.round(A0[1], 3)))
    check("Flip Horizontally: the other side faces out", outer(geo, "front") @ out0 < -0.9, "outer %s -> %s" % (np.round(out0, 3), np.round(outer(geo, "front"), 3)))
    check("Flip Horizontally: arrangement stored", node.evalParm("fliph%d" % ga.row_of(node, "front")) == 1)
    sd = du.signed_distance(after, sim.node("body_triangles").geometry())
    check("Flip Horizontally: the turned panel stays outside the skin", sd.min() > 0.01, "nearest %.3f m" % sd.min())
    flipped = gs._gather(sim.node("cloth_triangles").geometry(), sim.node("body_triangles").geometry(), sim)
    check("flips leave pattern, triangles and seam point pairs alone", np.array_equal(flipped["uv"], seams_before["uv"]) and np.array_equal(flipped["tris"], seams_before["tris"])
          and np.array_equal(flipped["pairs"], seams_before["pairs"]))
    key("h")
    check("Flip Horizontally twice: back", np.allclose(P_of(node.geometry(), "front"), before, atol=1e-5))
    key("v")
    geo = node.geometry()
    M = turn(before, P_of(geo, "front"))
    axis_v = np.linalg.svd(M + np.eye(3))[0][:, 0]
    check("Flip Vertically (V): rigid, 180 degrees about the panel's x axis", abs(np.linalg.det(M) - 1) < 1e-3 and abs(np.trace(M) + 1) < 1e-3 and abs(abs(axis_v @ A0[0]) - 1) < 1e-3
          and outer(geo, "front") @ out0 < -0.9, "axis %s, x %s" % (np.round(axis_v, 3), np.round(A0[0], 3)))
    menu("fliph")
    geo = node.geometry()
    M = turn(before, P_of(geo, "front"))
    axis_z = np.linalg.svd(M + np.eye(3))[0][:, 0]
    check("menu Flip Horizontally after Vertically: 180 degrees about the outer side, which faces out again",
          abs(np.trace(M) + 1) < 1e-3 and abs(abs(axis_z @ A0[2]) - 1) < 1e-3 and outer(geo, "front") @ out0 > 0.9, "axis %s" % np.round(axis_z, 3))
    menu("fliph"); menu("flipv")
    check("menu flips back", np.allclose(P_of(node.geometry(), "front"), before, atol=1e-5))

    # Direct Positioning: on the avatar's thigh (no cloth there), then from behind with Shift (rotation kept)
    skin = hou.node(t["body"]).geometry(0)
    p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
    thigh = ((0.06, 0.4, 3.0), (0.0, 0.0, -1.0))
    check("the thigh ray meets the skin", skin.intersect(hou.Vector3(thigh[0]), hou.Vector3(thigh[1]), p, n, uvw) >= 0)
    hit, nrm = np.array(p), np.array(n) / n.length()
    nrm = -nrm if nrm[2] < 0 else nrm
    key("d")
    check("D starts Direct Positioning", state.direct and len(state.surf) == 2, str(Viewer.said[-1:]))
    state.onMouseEvent({"ui_event": Event(hou.uiEventReason.Located, *thigh)})
    off = node.evalParm("doffset")
    check("the selected panel follows the pointer on the surface", state.target is not None and np.allclose(state.target[0], hit + off * nrm, atol=1e-4),
          "target %s, hit %s" % (None if state.target is None else np.round(state.target[0], 4), np.round(hit, 4)))
    shown = np.array(state.draw["preview"].geo.pointFloatAttribValues("P")).reshape(-1, 3)
    click(*thigh)
    geo = node.geometry()
    c1, A1 = ga.panel_frame(node, "front")
    i = ga.row_of(node, "front")
    check("click places it: centre Positioning Offset off the skin", not state.direct and node.evalParm("direct%d" % i) == 1 and np.allclose(c1, hit + off * nrm, atol=1e-4),
          "centre %s" % np.round(c1, 4))
    check("its outer side faces along the surface normal, its y up", outer(geo, "front") @ nrm > 0.99 and A1[1][1] > 0.85,
          "outer %s, normal %s, y %s" % (np.round(outer(geo, "front"), 3), np.round(nrm, 3), np.round(A1[1], 3)))
    check("the preview was where the click puts it", np.allclose(shown, P_of(geo, "front"), atol=1e-5))
    check("Direct Positioning is rigid", np.abs(edges(geo, "front") - e0).max() < 1e-5 and abs(np.linalg.det(turn(before, P_of(geo, "front"))) - 1) < 1e-3)
    behind = ((0.06, 0.4, -3.0), (0.0, 0.0, 1.0))
    skin.intersect(hou.Vector3(behind[0]), hou.Vector3(behind[1]), p, n, uvw)
    hit2, nrm2 = np.array(p), np.array(n) / n.length()
    nrm2 = -nrm2 if nrm2[2] > 0 else nrm2
    key("d")
    state.onMouseEvent({"ui_event": Event(hou.uiEventReason.Located, *behind)})
    check("without Shift it turns to the surface behind", state.target is not None and state.target[1] @ nrm2 > 0.99)
    state.onMouseEvent({"ui_event": Event(hou.uiEventReason.Located, *behind, shift=True)})
    check("with Shift it keeps its rotation", state.target is not None and np.allclose(state.target[1], A1[2], atol=1e-6) and np.allclose(state.target[2], A1[1], atol=1e-6))
    click(*behind, shift=True)
    geo = node.geometry()
    c2, A2 = ga.panel_frame(node, "front")
    check("Shift+click: moved behind the thigh, turned as before", np.allclose(c2, hit2 + off * nrm2, atol=1e-4) and np.allclose(A2, A1, atol=1e-6),
          "centre %s" % np.round(c2, 4))
    key("h")
    check("Flip Horizontally after Direct Positioning turns about the placed panel's own axis",
          np.allclose(ga.panel_frame(node, "front")[0], c2, atol=1e-6) and outer(node.geometry(), "front") @ A1[2] < -0.9)
    key("d"); key("esc")
    check("Esc leaves Direct Positioning, nothing changes", not state.direct and node.evalParm("fliph%d" % i) == 1)
    # on the garment: from behind at the chest the back panel is in the way
    ga.arrange(node, "back", "Body_Waist_Back")
    chest = ((0.02, 0.92, -3.0), (0.0, 0.0, 1.0))
    key("d")
    state.onMouseEvent({"ui_event": Event(hou.uiEventReason.Located, *chest)})
    back = hou.Geometry()
    back.merge(sim.geometry())
    back.deletePrims([q for q in back.prims() if q.attribValue("panel") != "back"])
    on_back = ga.surface_hit([back], *chest)
    on_back = state.target is not None and on_back is not None and np.allclose(state.target[0] - off * state.target[1], on_back[0], atol=1e-5)
    click(*chest)
    check("Direct Positioning on the garment: the surface under the pointer is the back panel", on_back and node.evalParm("direct%d" % i) == 1)
    ga.arrange(node, "front", "Body_Waist_Front")
    check("arranging on a point clears Direct Positioning and the flips", np.allclose(P_of(node.geometry(), "front"), before, atol=1e-5)
          and node.evalParm("direct%d" % i) == 0 and node.evalParm("fliph%d" % i) == 0)
    state.selected, state.panel = [], None
    key("d")
    check("D without a selected panel", not state.direct and "Select a panel first" in Viewer.said[-2:])

    # Reset 2D Arrangement: selected (menu), then all (button)
    inP = np.array(node.inputGeometry(0).pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    click(*centre_ray("sleeve_l"))
    menu("reset2d")
    geo = node.geometry()
    check("Reset 2D Arrangement (Selected): the panel as in the 2D window", ga.row_of(node, "sleeve_l") is None
          and np.allclose(P_of(geo, "sleeve_l"), inP[points_of(geo, "sleeve_l")], atol=1e-6) and ga.row_of(node, "sleeve_r") is not None)
    node.parm("reset2d").pressButton()
    geo = node.geometry()
    check("Reset 2D Arrangement (All)", node.evalParm("arrangements") == 0 and np.allclose(np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3), inP, atol=1e-6))
    for name, point, shift in gt._tshirt()["arrange"]:
        node.parmTuple("shift%d" % ga.arrange(node, name, point)).set(shift)

    # Reset 3D Arrangement into a stopped garment: its kept shape (a made-up drape: the arrangement moved 5 cm)
    arrP = np.array(sim.node("cloth_triangles").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    kept = hou.Geometry()
    kept.merge(sim.node("start_from_last").geometry())
    drapedP = arrP + (0.0, -0.05, 0.01)
    kept.setPointFloatAttribValuesFromString("P", drapedP.astype(np.float32).tobytes(), hou.numericData.Float32)
    sim.parm("shape_kept").set(kept)
    simP = lambda: np.array(sim.geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    check("the garment shows the kept shape", np.allclose(simP(), drapedP, atol=1e-5) and not sim.warnings(), str(sim.warnings()))
    front = points_of(sim.geometry(), "front")
    click(*centre_ray("front"))
    check("click on the draped garment selects the panel", state.selected == ["front"], str(state.selected))
    menu("reset3d")
    rest = np.setdiff1d(np.arange(len(arrP)), front)
    check("Reset 3D Arrangement (Selected): that panel back at its arrangement, the rest as draped",
          np.allclose(simP()[front], arrP[front], atol=1e-5) and np.allclose(simP()[rest], drapedP[rest], atol=1e-5))
    hou.undos.performUndo()
    check("one undo step brings the drape back", np.allclose(simP(), drapedP, atol=1e-5))
    click(*centre_ray("sleeve_r"))
    menu("reset2d")
    sr = points_of(sim.geometry(), "sleeve_r")
    check("Reset 2D Arrangement reaches the simulated garment", np.allclose(simP()[sr], inP[sr], atol=1e-5) and np.allclose(simP()[front], drapedP[front], atol=1e-5))
    click(*centre_ray("front"))
    unflipped = simP()
    key("v")
    flippedP = np.array(sim.node("cloth_triangles").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    M = turn(drapedP[front], simP()[front])
    axis_v = np.linalg.svd(M + np.eye(3))[0][:, 0]
    off_by = np.linalg.norm(simP()[front] - (flippedP[front] + (0.0, -0.05, 0.01)), axis=1).max()
    check("Flip Vertically turns the draped panel as it is, rigidly about its own x axis", abs(np.linalg.det(M) - 1) < 1e-3 and abs(np.trace(M) + 1) < 1e-3
          and abs(abs(axis_v @ A0[0]) - 1) < 1e-3 and np.allclose(simP()[rest], unflipped[rest], atol=1e-5), "axis %s" % np.round(axis_v, 4))
    check("the draped turn matches the turned arrangement moved as the drape was", off_by < 0.005, "%.4f m apart" % off_by)
    key("d")
    check("Direct Positioning of a simulated panel moves it as draped", state.direct and state.sim is not None and state.sim.path() == sim.path())
    state.onMouseEvent({"ui_event": Event(hou.uiEventReason.Located, *thigh)})
    shown = np.array(state.draw["preview"].geo.pointFloatAttribValues("P")).reshape(-1, 3)
    unmoved = simP()
    click(*thigh)
    M = turn(unmoved[front], simP()[front])
    c3 = gs.panel_frame_now(sim, "front")[0]
    check("Direct Positioning of the draped panel: rigid, its centre Positioning Offset off the skin, its outer side along the normal",
          abs(np.linalg.det(M) - 1) < 1e-3 and np.allclose(M @ M.T, np.eye(3), atol=1e-3) and np.allclose(c3, hit + off * nrm, atol=1e-4)
          and outer(sim.geometry(), "front") @ nrm > 0.99 and np.allclose(simP()[rest], unmoved[rest], atol=1e-5),
          "centre %s, outer %s" % (np.round(c3, 4), np.round(outer(sim.geometry(), "front"), 3)))
    check("the draped preview was where the click puts it", np.allclose(shown, simP()[front], atol=1e-5))
    menu("reset3dall")
    arrP = np.array(sim.node("cloth_triangles").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    check("Reset 3D Arrangement (All)", np.allclose(simP(), arrP, atol=1e-5))
    sim.parm("shape_kept").set(None)
    check("Reset 3D Arrangement of a garment never simulated: nothing to do", ga.reset_3d(node, ["front"]) == [(sim, None)])

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
