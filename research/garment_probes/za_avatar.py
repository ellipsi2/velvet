"""Probe ZA (hython): the reference avatar as Garment Sim's body.

The reference avatar of plan 3.4 (VRChat avatar Shinano, FBX; path in VELVET_AVATAR or the default below).  Collision
body = the skin parts only (name Body_base and Body); the clothes, hair, ears and tail of the FBX are left out.
A: what the FBX holds.  B: the Garment Chain starter garment (two 0.5 x 0.6 m panels, four seams) placed around the
torso and draped by the solver until it rests (tests/drape_util.py): seam gap, stretch, points inside the body.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython za_avatar.py"""
import collections, os, sys, time
import numpy as np
import hou
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tests"))
import garment_tools as gt
import drape_util as du

print("== A. the FBX")
r = gt.make_chain(workspace=False)
garment = hou.node(r["garment"])
skin = du.avatar_skin(garment)
f = skin.input(0)
geo = f.geometry()
print("file %s | errors %s | %d points, %d polygons, bbox %s" % (os.path.basename(du.AVATAR), f.errors(), len(geo.points()), len(geo.prims()), geo.boundingBox()))
print("parts (name: polygons):", dict(collections.Counter(geo.primStringAttribValues("name")).most_common()))
sg = skin.geometry()
print("skin: %d points, %d polygons, bbox %s" % (len(sg.points()), len(sg.prims()), sg.boundingBox()))

print("\n== B. starter garment on the avatar")
sim = hou.node(r["shape"])
sim.setInput(1, skin)
# panels: x 0..0.5 (front) and 0.7..1.2 (back), y 0..0.6.  Centred on the avatar (x = 0), top edge at the shoulders
# (y 1.08 measured in A's skin bbox run), 0.2 m in front of and behind the body's centre plane
hou.node(r["garment"] + "/place_front").parmTuple("t").set((-0.25, 0.48, 0.2))
hou.node(r["garment"] + "/place_back").parmTuple("t").set((-0.95, 0.48, -0.2))
body = sim.node("body_triangles").geometry()
start = sim.node("start_from_last").geometry()
sd0 = du.signed_distance(np.array(start.pointFloatAttribValues("P"), dtype=np.float32).reshape(-1, 3), body)
print("body triangles %d | placed panels: %d points, nearest to the body %.3f m, inside %d" % (len(body.prims()), len(start.points()), sd0.min(), int((sd0 < 0).sum())))
t0 = time.time()
info, P, hdr, ended = du.solve_until_rest(sim)
m = du.measure(info, P, body)
print("%s | %.1f s" % (ended, time.time() - t0))
print("frame %d | seam gap max %.4f m (%d pairs) | edge/pattern max %.2f | points >1 mm inside the body %d, deepest %.4f m | moved max %.3f m | y %.3f..%.3f | step %.1f ms" % (
    hdr[1], m["gap"], len(info["pairs"]), m["stretch"], m["inside"], m["deepest"], m["moved"], P[:, 1].min(), P[:, 1].max(), hdr[2] / 1000))
sd = du.signed_distance(P, body)
print("signed distance to the skin: percentiles 0/1/5/50 %% = %s m" % np.percentile(sd, [0, 1, 5, 50]).round(4))
out = hou.Geometry(); out.merge(start)
out.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
out.addAttrib(hou.attribType.Point, "sd", 0.0); out.setPointFloatAttribValues("sd", sd.tolist())
out.saveToFile(os.path.join(HERE, "za_draped.bgeo.sc"))
print("draped garment saved to za_draped.bgeo.sc (point attribute sd)")
