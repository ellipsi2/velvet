"""Probe for the stage-4 hoodie and pants: Shinano's bare skin (SKIN) in horizontal slices -- the gap between the legs,
the width and depth of the hips and waist -- and the bounding volumes / arrangement points Fit to Avatar makes."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import numpy as np
import hou
import drape_util as du

obj = hou.node("/obj").createNode("geo", "probe")
skin = du.avatar_skin(obj)
g = skin.geometry()
P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
print("skin points", len(P), "bbox", P.min(0).round(3), P.max(0).round(3))
for y in (1.30, 1.20, 1.10, 1.05, 1.0, 0.95, 0.90, 0.86, 0.82, 0.78, 0.75, 0.72, 0.70, 0.68, 0.66, 0.64, 0.62, 0.60, 0.55, 0.50, 0.45, 0.40, 0.35, 0.30):
    s = P[np.abs(P[:, 1] - y) < 0.006]
    if not len(s):
        continue
    body = s[np.abs(s[:, 0]) < 0.25]
    left = body[body[:, 0] > 0]
    gap = left[:, 0].min() if len(left) else None
    near0 = body[np.abs(body[:, 0]) < 0.01]
    print("y %.2f: x %.3f..%.3f z %.3f..%.3f | left side inner x %s | pts near x=0: %d (z %s)" % (
        y, body[:, 0].min(), body[:, 0].max(), body[:, 2].min(), body[:, 2].max(), None if gap is None else round(float(gap), 4),
        len(near0), None if not len(near0) else (round(float(near0[:, 2].min()), 3), round(float(near0[:, 2].max()), 3))))
av = obj.createNode("garment_avatar", "av")
av.parm("fbx").set(du.AVATAR); av.parm("skinparts").set(du.SKIN)
import garment_arrange as ga
ga.fit_to_avatar(av)
for i in range(1, av.evalParm("volumes") + 1):
    print("volume", av.evalParm("vname%d" % i), av.evalParm("vstart%d" % i), av.evalParm("vend%d" % i), av.parmTuple("vcentre%d" % i).eval(), av.parmTuple("vradii%d" % i).eval())
guide = av.geometry(1)
for pt in guide.points():
    nm = pt.attribValue("name") if guide.findPointAttrib("name") else ""
    if nm and ("Leg" in nm or "Body" in nm or "Neck" in nm or "Arm" in nm) and pt.attribValue("pscale") > 0:
        print("point %-24s %s" % (nm, tuple(round(x, 3) for x in pt.position())))
