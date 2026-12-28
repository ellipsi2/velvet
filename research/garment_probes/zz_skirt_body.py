"""Probe: Shinano skin cross-sections near the waist and hips (for the stage-3 skirt) and the Body volume's points."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import numpy as np
import hou
import drape_util as du
import garment_arrange as ga

g = hou.node("/obj").createNode("geo", "probe")
av = g.createNode("garment_avatar"); av.parm("fbx").set(du.AVATAR); av.parm("skinparts").set(du.SKIN)
ga.fit_to_avatar(av)
skin = av.geometry()
P = np.array(skin.pointFloatAttribValues("P")).reshape(-1, 3)
print("skin points", len(P), "bbox", P.min(0).round(3), P.max(0).round(3))
for r in ga.points_of(av):
    if r["volume"] == "Body":
        print(r["name"], {k: r[k] for k in ("angle", "height", "offset")})
vols = av.geometry(1)
for pr in vols.prims()[:3]:
    print("vol prim attribs", [a.name() for a in vols.primAttribs()])
    break
for y in np.arange(0.40, 0.95, 0.025):
    s = P[np.abs(P[:, 1] - y) < 0.006]
    if not len(s):
        continue
    xz = s[:, [0, 2]]
    print("y %.3f: x %.3f..%.3f z %.3f..%.3f  n %d" % (y, xz[:, 0].min(), xz[:, 0].max(), xz[:, 1].min(), xz[:, 1].max(), len(s)))
