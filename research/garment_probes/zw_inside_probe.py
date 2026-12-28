"""Are the hoodie probe's 'inside' points (signed distance to the nearest skin triangle < -1 mm) really inside the
closed skin?  Ray parity in 6 directions against Garment Sim's body (Close Skin Holes on), and the neck cap's extent.
Reads zw_hoodie_probe_P.npy (the last drape of zw_hoodie_probe.py)."""
import os, sys, time
import numpy as np
import hou
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
import garment_tools as gtools

r = gtools.make_chain(workspace=False, garment="hoodie_pants", fbx=du.AVATAR, skin=du.SKIN)
sim = hou.node(r["shape"])
body = sim.node("body_triangles").geometry()
Pc = np.load(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy")).astype(float)
sd = du.signed_distance(Pc, body)
bad = np.flatnonzero(sd < -0.001)
dirs = [hou.Vector3(*d) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
budget = time.monotonic() + 30.0                  # wall-clock budget of the ray loop (a few points only)
for i in bad[:12]:
    if time.monotonic() > budget:
        break
    counts = []
    for d in dirs:
        o, n = hou.Vector3(*Pc[i]), 0
        for _ in range(50):
            if time.monotonic() > budget:
                break
            p, nn, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            if body.intersect(o, d, p, nn, uvw) < 0:
                break
            n += 1
            o = p + d * 1e-5
        counts.append(n)
    print("point", i, Pc[i].round(3), "sd %.4f" % sd[i], "hits per direction", counts, "odd" if sum(c % 2 for c in counts) >= 4 else "even")
BP = np.array(body.pointFloatAttribValues("P")).reshape(-1, 3)
cap = BP[23185:]
m = (np.abs(cap[:, 0]) < 0.05) & (cap[:, 1] < 1.2) & (cap[:, 2] < 0.04)
print("neck cap points", int(m.sum()), "y %.3f..%.3f z %.3f..%.3f x %.3f..%.3f" % (cap[m, 1].min(), cap[m, 1].max(), cap[m, 2].min(), cap[m, 2].max(), cap[m, 0].min(), cap[m, 0].max()))
