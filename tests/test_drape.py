"""Headless drapes (hython with the repo package, the Newton environment and a GPU).

ellipsoid: the Garment Chain starter garment on its placeholder body (closed: Newton tells inside from outside by ray
parity).  tshirt: the stage-1 T-shirt (garment_tools._tshirt) on the reference avatar's skin through Garment Avatar
and Garment Arrange (open at the neck and wrists: Newton uses the face normals there, so a wrong winding shows only
on it); skipped when the avatar's FBX is not on this machine (drape_util.AVATAR, or VELVET_AVATAR).  The solver
process runs until the cloth first rests and the last frame is checked: seam gap, edge length against the pattern,
points inside the body.  The solver step time is reported; plan 1.5's floor is not measured yet.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_drape.py   (exit code 1 when a check fails)
Reference: research/garment_probes/zo_sim.out section 1 (ellipsoid), zb_tshirt.out (tshirt)."""
import os, sys
import numpy as np
import hou
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import garment_tools as gt
import drape_util as du

GAP, STRETCH = 0.002, 1.6           # seams within 2 mm (garment_shape's "closed"); sound drapes 1.0 - 1.5, torn ones 9.6 and more
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


def drape(label, sim):
    print("== " + label)
    info, P, hdr, ended = du.solve_until_rest(sim)
    check(label + ": solver came to rest", "(at rest)" in ended, ended)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    check(label + ": seams closed", m["gap"] <= GAP, "widest %.4f m of %d point pairs" % (m["gap"], len(info["pairs"])))
    check(label + ": cloth not torn", m["stretch"] <= STRETCH, "edge / pattern length max %.2f" % m["stretch"])
    check(label + ": no points inside the body", m["inside"] == 0, "%d points more than 1 mm inside, deepest %.4f m" % (m["inside"], m["deepest"]))
    check(label + ": garment draped", m["moved"] > 0.1, "frame %d, moved up to %.3f m" % (hdr[1], m["moved"]))
    print("solver step (last frame) %.1f ms, nearest point %.4f m from the body" % (hdr[2] / 1000, m["nearest"]))
    return info, P, m


r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
drape("ellipsoid", sim)

# Ground: the body moved out of the way, the garment falls onto a ground plane above y 0 and stays Skin Offset over it
hou.node(r["garment"] + "/body_placeholder").parmTuple("t").set((10.0, 0.0, 0.0))
sim.parm("groundheight").set(0.3)
info, P, m = drape("ground", sim)
low = float(P[:, 1].min()) - 0.3
check("ground: cloth lies on the ground at Skin Offset", abs(low - sim.evalParm("skinoffset")) < 0.002, "lowest point %.4f m over the ground" % low)

if not os.path.exists(du.AVATAR):
    print("== tshirt: skipped, no avatar at %s" % du.AVATAR)
else:
    t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(t["shape"])
    nodes = [n for n in hou.node(t["garment"]).children() + hou.node(t["pattern"]).children() if n.type().name() != "garment_sim"]
    check("tshirt: chain without node errors or warnings", not any(n.errors() or n.warnings() for n in nodes),
          str([(n.name(), n.errors(), n.warnings()) for n in nodes if n.errors() or n.warnings()]))
    start = sim.node("start_from_last").geometry()
    sd = du.signed_distance(np.array(start.pointFloatAttribValues("P")).reshape(-1, 3), sim.node("body_triangles").geometry())
    check("tshirt: arranged panels start outside the skin", sd.min() > 0.01, "nearest %.3f m" % sd.min())
    drape("tshirt", sim)
    sim.parm("skinoffset").set(0.012)
    info, P, m = drape("tshirt, Skin Offset 12 mm", sim)
    check("tshirt, Skin Offset 12 mm: nearest point keeps the offset", m["nearest"] > 0.010, "nearest %.4f m" % m["nearest"])

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
