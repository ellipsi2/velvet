import sys, numpy as np, hou
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
import garment_tools as gtools
r = gtools.make_chain(workspace=False, garment="hoodie_pants", fbx=du.AVATAR, skin=du.SKIN)
sim = hou.node(r["shape"])
for path in (r["body"],):
    g = hou.node(path).geometry()
    P = np.array(g.pointFloatAttribValues("P")).reshape(-1, 3)
    print(path, len(P), g.intrinsicValue("primitivecount"), P.min(0).round(3), P.max(0).round(3))
    hi = P[P[:, 1] > 1.2]
    print("above 1.2:", len(hi))
    print("attribs", [a.name() for a in g.primAttribs()], [a.name() for a in g.pointAttribs()])
    if "name" in [a.name() for a in g.primAttribs()]:
        from collections import Counter
        print(Counter(g.primStringAttribValues("name")))
bt = sim.node("body_triangles").geometry()
P = np.array(bt.pointFloatAttribValues("P")).reshape(-1, 3)
print("body_triangles", len(P), bt.intrinsicValue("primitivecount"), P.min(0).round(3), P.max(0).round(3), "above 1.2:", int((P[:, 1] > 1.2).sum()))
for n in hou.node(r["body"]).parent().children():
    print(" ", n.path(), n.type().name())
H = P[P[:, 1] > 1.15]
for z0 in np.arange(-0.10, 0.10, 0.02):
    m = (H[:, 2] >= z0) & (H[:, 2] < z0 + 0.02)
    print("z %.2f..%.2f: %4d pts, y %s, |x| max %s" % (z0, z0 + 0.02, m.sum(), (H[m, 1].min().round(3), H[m, 1].max().round(3)) if m.any() else "-", np.abs(H[m, 0]).max().round(3) if m.any() else "-"))
for y0 in np.arange(1.10, 1.32, 0.02):
    m = (P[:, 1] >= y0) & (P[:, 1] < y0 + 0.02) & (np.abs(P[:, 0]) < 0.2)
    print("y %.2f: %4d pts z %s..%s" % (y0, m.sum(), P[m, 2].min().round(3) if m.any() else "-", P[m, 2].max().round(3) if m.any() else "-"))
