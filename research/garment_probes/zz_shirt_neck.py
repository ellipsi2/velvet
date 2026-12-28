"""The point the stage-2 shirt leaves inside the body (front_r's extension corner at the neckline, [0.003 1.12 0.045]):
the skin around it, crossings of rays through it along +-z / +-y, and the signed distance on a small grid."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import hou, numpy as np
import drape_util as du, garment_tools as gtools

r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
sim = hou.node(r["shape"])
body = sim.node("body_triangles").geometry()
print("body: %d points %d prims, prim attribs %s" % (len(body.points()), len(body.prims()), [a.name() for a in body.primAttribs()]))
q = np.array([0.003, 1.12, 0.045])
names = body.findPrimAttrib("name")
for d in ((0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0)):
    o = hou.Vector3(*(q - 0.3 * np.array(d)))
    hits, start = [], o
    for _ in range(12):
        pos, nrm, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        pr = body.intersect(start, hou.Vector3(*d), pos, nrm, uvw)
        if pr < 0:
            break
        p = np.array(pos)
        t = float(np.dot(p - (q - 0.3 * np.array(d)), d))
        if t > 0.6:
            break
        hits.append("%.4f %s n.d %+.2f %s" % (t - 0.3, pr, float(np.dot(np.array(nrm), d)), body.prim(pr).attribValue("name") if names else ""))
        start = hou.Vector3(*(p + 1e-5 * np.array(d)))
    print("ray", d, "crossings (m from q):", hits)
g = np.array([[x, y, z] for x in (-0.01, 0.0, 0.01) for y in (1.10, 1.12, 1.14) for z in (0.03, 0.04, 0.045, 0.05, 0.06)])
sd = du.signed_distance(g, body)
for p, s in zip(g, sd):
    print("   %s sd %+.4f" % (np.round(p, 3), s))
