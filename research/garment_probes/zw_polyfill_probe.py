"""Garment Avatar's Close Skin Holes on Shinano's skin (drape_util.SKIN): point / prim counts, open edges left, the
patches' extent, and the signed distance of points that are outside the head (a hood's start beside it, behind the
face) and inside the neck.  Earlier trials (in this file's history): polyfill tris on every loop (no new points)
gave a folded triangulation of the head's open back, wrong signs beside the head; gridquads with smoothing on every
loop bulged the neck's end (a small loop inside the head) out below it."""
import sys
from collections import Counter
import numpy as np
import hou
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du

OUT = np.array([(0.1, 1.178, -0.112), (0.1, 1.174, -0.087), (0.1, 1.199, -0.102), (0.1, 1.309, 0.035), (0.1, 1.338, 0.03), (0.1, 1.396, 0.067),
                (-0.1, 1.166, -0.072), (-0.1, 1.293, 0.026), (0, 1.30, -0.05), (0, 1.25, -0.12), (0.05, 1.22, -0.09), (0, 1.35, 0.0), (0, 1.0, -0.2),
                (0.022, 1.116, 0.013), (0.02, 1.098, 0.024), (-0.015, 1.102, 0.03), (0.104, 1.163, 0.083), (-0.113, 1.155, 0.067)])
IN = np.array([(0, 1.0, 0.0), (0, 1.25, 0.03)])


def open_edges(geo):
    c = Counter()
    for pr in geo.prims():
        v = [x.point().number() for x in pr.vertices()]
        for a, b in zip(v, v[1:] + v[:1]):
            c[(min(a, b), max(a, b))] += 1
    return sum(1 for k in c.values() if k == 1)


g = hou.node("/obj").createNode("geo", "pf")
av = g.createNode("garment_avatar"); av.parm("fbx").set(du.AVATAR); av.parm("skinparts").set(du.SKIN)
for on in (0, 1):
    av.parm("closeholes").set(on)
    geo = av.geometry(0).freeze()
    so, si = du.signed_distance(OUT, geo), du.signed_distance(IN, geo)
    P = np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3)
    new = P[23185:]
    print("closeholes %d: pts %d prims %d open edges %d | outside min %.4f (%d wrong) | inside %s" % (
        on, geo.intrinsicValue("pointcount"), geo.intrinsicValue("primitivecount"), open_edges(geo), so.min(), int((so <= 0).sum()), np.round(si, 4)))
    print("    outside", np.round(so, 3))
    if len(new):
        print("    new points %d: x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f" % (len(new), *[v for k in range(3) for v in (new[:, k].min(), new[:, k].max())]))
    print("    big-hole edges", len(av.node("skin_hole_group").geometry().findEdgeGroup("skin_holes_big").edges()) if on else "-")
