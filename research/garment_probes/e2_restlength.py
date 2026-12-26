"""Probe E2: internal line follows mesh edges; restlength comes from the flat state and survives a non-rigid change of P.
Run: hython e2_restlength.py   (after e1_basics.py)"""
import hou, os
S = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
hou.hipFile.load(S + "/e1_basics.hiplc", suppress_save_prompt=True, ignore_load_warnings=True)
obj = hou.node("/obj/probe")

# (b) internal open line: do consecutive group points share a triangle edge?
g = obj.node("L_patch").geometry()
edges = set()
for pr in g.prims():
    pts = [v.point().number() for v in pr.vertices()]
    for i in range(len(pts)):
        edges.add(frozenset((pts[i], pts[(i + 1) % len(pts)])))
line = [p.number() for p in g.findPointGroup("L_seam4").points()]
ok = sum(1 for i in range(len(line) - 1) if frozenset((line[i], line[i + 1])) in edges)
ys = sorted(set(round(g.point(n).position()[1], 4) for n in line))
print("LINE consecutive pairs that are mesh edges: %d of %d ; y values %s" % (ok, len(line) - 1, ys))
bnd = [p.number() for p in g.findPointGroup("L_seam0").points()]
print("BOUNDARY seam0 pairs that are mesh edges: %d of %d" % (sum(1 for i in range(len(bnd) - 1) if frozenset((bnd[i], bnd[i + 1])) in edges), len(bnd) - 1))

# (a) restlength comes from the flat state and survives a NON-rigid change of P after the constraints
patch = obj.node("PA_patch")
vc = obj.createNode("vellumconstraints", "cloth_a")
vc.setInput(0, patch)
vc.parm("constrainttype").set("cloth")
flat = vc.geometry(0)
cg = vc.geometry(1)
tname = cg.findPrimAttrib("type")
dist = [p for p in cg.prims() if p.attribValue("type") == "distance"]
err = 0.0
pairs = []
for p in dist:
    a, b = [v.point().number() for v in p.vertices()][:2]
    L = (flat.point(a).position() - flat.point(b).position()).length()
    err = max(err, abs(L - p.attribValue("restlength")))
    pairs.append((a, b, L))
print("CONSTRAINT types", sorted(set(p.attribValue("type") for p in cg.prims())), "distance prims", len(dist), "max |restlength - flat edge length| = %.6f" % err)

sc = obj.createNode("xform", "nonrigid")
sc.setInput(0, vc, 0)
sc.parmTuple("s").set((1.3, 0.8, 1.0))
vs = obj.createNode("vellumsolver", "solve")
vs.setInput(0, sc)
vs.setInput(1, vc, 1)
gp = vs.parmTuple("gravity")
print("gravity parm", gp is not None)
if gp: gp.set((0, 0, 0))


def ratio(geo):
    r = [(geo.point(a).position() - geo.point(b).position()).length() / L for a, b, L in pairs]
    return sum(r) / len(r), min(r), max(r)


hou.setFrame(1); vs.cook()
print("frame 1  edge/flat mean %.3f min %.3f max %.3f" % ratio(vs.geometry(0)))
for f in range(2, 41):
    hou.setFrame(f); vs.cook()
print("frame 40 edge/flat mean %.3f min %.3f max %.3f" % ratio(vs.geometry(0)), "errors", vs.errors())
