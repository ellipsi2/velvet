"""Probe ZB (hython): the stage-1 T-shirt on the reference avatar through Garment Avatar and Garment Arrange.

A: the bounding volumes Fit to Avatar gives and the arrangement points.  B: the four panels arranged (Garment
Arrange): how far they start from the skin.  C: draped by the solver until it rests (tests/drape_util.py): seam gap,
stretch, points inside the body; the draped garment is saved to zb_tshirt.bgeo.sc (point attribute sd: signed
distance to the skin).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zb_tshirt.py"""
import os, sys, time
import numpy as np
import hou
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tests"))
import garment_tools as gt
import garment_arrange as ga
import drape_util as du

r = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
avatar, placed, sim = hou.node(r["body"]), hou.node(r["placed"]), hou.node(r["shape"])
print("== A. bounding volumes (start, end, centre, radii in m)")
for v in ga.volumes_of(avatar):
    print("%-6s %-10s %-11s centre %s radii %s" % (v["name"], v["start"], v["end"], np.round(v["centre"], 3), np.round(v["radii"], 3)))
print("arrangement points:", len(ga.points_of(avatar)), [p["name"] for p in ga.points_of(avatar)][:12], "...")
errs = [(n.path(), n.errors(), n.warnings()) for n in hou.node(r["garment"]).allSubChildren() + hou.node(r["pattern"]).allSubChildren()
        if n.type().category() == hou.sopNodeTypeCategory() and (n.errors() or n.warnings()) and n.type().name() != "garment_sim"]
print("node errors/warnings:", errs)

print("\n== B. arranged panels")
body = sim.node("body_triangles").geometry()
start = sim.node("start_from_last").geometry()
P0 = np.array(start.pointFloatAttribValues("P")).reshape(-1, 3)
sd0 = du.signed_distance(P0, body)
names = np.array([""] * len(P0), dtype=object)
for prim in start.prims():
    for v in prim.vertices():
        names[v.point().number()] = prim.attribValue("panel")
for name in ("front", "back", "sleeve_l", "sleeve_r"):
    sel = names == name
    print("%-8s %4d points | bbox %s .. %s | nearest to the skin %.3f m, inside %d" % (
        name, sel.sum(), P0[sel].min(0).round(3), P0[sel].max(0).round(3), sd0[sel].min(), int((sd0[sel] < 0).sum())))

print("\n== C. drape")
t0 = time.time()
info, P, hdr, ended = du.solve_until_rest(sim)
m = du.measure(info, P, body)
print("%s | %.1f s" % (ended, time.time() - t0))
print("frame %d | seam gap max %.4f m (%d pairs) | edge/pattern max %.2f | points >1 mm inside the body %d, deepest %.4f m | moved max %.3f m | step %.1f ms" % (
    hdr[1], m["gap"], len(info["pairs"]), m["stretch"], m["inside"], m["deepest"], m["moved"], hdr[2] / 1000))
sd = du.signed_distance(P, body)
for name in ("front", "back", "sleeve_l", "sleeve_r"):
    sel = names == name
    print("%-8s bbox %s .. %s | skin distance percentiles 0/50/100 %% %s" % (name, P[sel].min(0).round(3), P[sel].max(0).round(3), np.percentile(sd[sel], (0, 50, 100)).round(3)))
out = hou.Geometry(); out.merge(start)
out.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
out.addAttrib(hou.attribType.Point, "sd", 0.0); out.setPointFloatAttribValues("sd", sd.tolist())
out.saveToFile(os.path.join(HERE, "zb_tshirt.bgeo.sc"))
print("saved zb_tshirt.bgeo.sc")
