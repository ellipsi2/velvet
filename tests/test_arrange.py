"""Headless checks of Garment Arrange's arranging (what its viewer state, houdini/viewer_states/garment_arrange_pick.py,
calls on a click): side names, symmetric arrangement, Flip Wrap Direction, the preview against the cooked node.  Uses
the stage-1 T-shirt on the reference avatar (skipped without its FBX: tests/drape_util.py AVATAR, or VELVET_AVATAR).
The clicks themselves need an open Houdini and are not tested here.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_arrange.py   (exit code 1 when a check fails)"""
import os, sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import garment_arrange as ga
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

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
