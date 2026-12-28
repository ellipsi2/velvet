"""Probe: a zipper between two rectangles' left / right sides; its ladder, pairs by slider, 3D parts."""
import sys, time
import numpy as np
import hou
sys.path.insert(0, "J:/Dev/velvet/tests")
import garment_pattern as gp
import garment_shape as gs
import garment_zipper as gz

g = hou.node("/obj").createNode("geo", "zp")
pat = g.createNode("garment_pattern"); sew = g.createNode("garment_sew"); sew.setInput(0, pat)
mesh = g.createNode("garment_mesh"); mesh.setInput(0, sew)
body = g.createNode("sphere"); body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.05, 0.05, 0.05)); body.parmTuple("t").set((5, 5, 5))
sim = g.createNode("garment_sim"); sim.setInput(0, mesh); sim.setInput(1, body)
P, n = [], 1
n = gp.add_panel(P, n, [(0, 0), (0.2, 0), (0.2, 0.3), (0, 0.3)], "left")
n = gp.add_panel(P, n, [(0.25, 0), (0.45, 0), (0.45, 0.3), (0.25, 0.3)], "right")
gp.store(pat, P, n, {})
sew.parm("edgelen").set(0.01)
geo = pat.geometry()
for p in geo.prims():
    print(p.number(), p.attribValue("panel"), p.attribValue("edge"), p.attribValue("edgeid"), [tuple(round(c, 3) for c in v.point().position())[:2] for v in p.vertices()][:1], [tuple(round(c, 3) for c in v.point().position())[:2] for v in p.vertices()][-1:])
# left panel's right side (x 0.2) from y 0.05 up to 0.25; right panel's left side (x 0.25) the same
pr = lambda name, x: next(p for p in geo.prims() if p.attribValue("panel") == name and all(abs(v.point().position()[0] - x) < 1e-6 for v in p.vertices()))
ea, eb = pr("left", 0.2), pr("right", 0.25)
fa = lambda prim, y: gp.fraction_of(prim, (prim.vertices()[0].point().position()[0], y))[0]
A = [(ea.number(), fa(ea, 0.05), fa(ea, 0.25))]
B = [(eb.number(), fa(eb, 0.05), fa(eb, 0.25))]
print("A", A, "B", B)
zid = gz.create(sew, geo, A, B, sims=[sim])
print("zid", zid, "rows", gz.rows_of(sew, zid), [sew.parmTuple("range%s%d" % (s, n_)).eval() for n_ in gz.rows_of(sew, zid) for s in "ab"], sew.evalParm("flip1"))
print("sew errors", sew.errors(), mesh.errors(), sim.errors())
src = sim.node("start_from_last").geometry()
lads = gz.ladders(src)
uv = np.array(src.pointFloatAttribValues("pattern")).reshape(-1, 3)
for z, L in lads.items():
    print("ladder", z, len(L["a"]), "a y", uv[L["a"][[0, 1, -1]], 1].round(3), "b y", uv[L["b"][[0, -1]], 1].round(3), "len", round(L["length"], 4))
t0 = time.time()
info = gs._gather(src, sim.node("body_triangles").geometry(), sim)
print("gather %.3f s, pairs %d, zmass %s g" % (time.time() - t0, len(info["pairs"]), round(float(info["zmass"][:, 1].sum() * 1000), 3)))
gz.set_slider(sim, zid, 0.5)
info2 = gs._gather(src, sim.node("body_triangles").geometry(), sim)
print("slider 0.5: pairs", len(info2["pairs"]))
zinfo = info["zipper"]
t0 = time.time()
pr_, pp, so, zm = gz.live(zinfo, gz.load(sim))
print("live %.4f s pairs %d" % (time.time() - t0, len(pr_)))
geo3 = sim.node("trim_3d").geometry() if sim.node("trim_3d") else None
print("trim3d", sim.node("trim_3d").errors(), geo3 and len(geo3.prims()), geo3 and sorted(set(geo3.primStringAttribValues("zippart"))) if geo3 and geo3.findPrimAttrib("zippart") else None)
