"""Probe: Boolean shatter as a SOP verb on hou.Geometry; are the cut's points split, is abseams on both sides."""
import hou, sys, time, numpy as np
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
g = hou.node("/obj").createNode("geo")
skin = du.avatar_skin(g)
d = g.createNode("divide"); d.setInput(0, skin)
geo = d.geometry().freeze()


def hit(o, dirn):
    p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
    pr = geo.intersect(hou.Vector3(*o), hou.Vector3(*dirn), p, n, uvw)
    return (np.array(p), np.array(n)) if pr >= 0 else None


def ring(y, k=120):
    out = []
    for a in np.linspace(0, 2 * np.pi, k, endpoint=False):
        dv = np.array([np.sin(a), 0, np.cos(a)])
        h = hit(np.array([0, y, 0.0]) + dv * 0.5, -dv)
        if h is not None:
            out.append(h)
    return out


lines = [(ring(0.95), True), (ring(0.80), True)]
cg = hou.Geometry()
for L, closed in lines:
    P = np.array([h[0] for h in L]); N = np.array([h[1] for h in L]); N /= np.linalg.norm(N, axis=1)[:, None]
    m = len(P)
    pts = cg.createPoints([tuple(x) for x in np.vstack([P - N * 0.004, P + N * 0.004])])
    for i in range(m if closed else m - 1):
        j = (i + 1) % m
        pr = cg.createPolygon()
        for q in (pts[i], pts[j], pts[m + j], pts[m + i]):
            pr.addVertex(q)
cat = hou.sopNodeTypeCategory()
v = cat.nodeVerb("boolean::2.0")
print("verb", v)
print(sorted(v.parms().keys())[:80])
print({k: v.parms()[k] for k in ("asurface", "booleanop", "useabseamedges", "abseamedges")}); v.setParms({"asurface": 1, "bsurface": 1, "booleanop": 3, "useabseamedges": 1})
out = hou.Geometry()
t = time.time()
v.execute(out, [geo, cg])
print("shatter verb %.2fs" % (time.time() - t), len(out.points()), len(out.prims()), [(e.name(), len(e.edges())) for e in out.edgeGroups()])
dv = cat.nodeVerb("divide")
tri = hou.Geometry()
dv.execute(tri, [out])
print("divided", len(tri.prims()), [(e.name(), len(e.edges())) for e in tri.edgeGroups()])
t = time.time()
T = np.array([[vv.point().number() for vv in pr.vertices()] for pr in tri.prims()])
print("tris %.2fs" % (time.time() - t), T.shape, set(len(x) for x in T) if T.dtype == object else "")
E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
u, c = np.unique(E, axis=0, return_counts=True)
border = u[c == 1]
grp = tri.findEdgeGroup("abseams")
S = np.sort(np.array([[e.points()[0].number(), e.points()[1].number()] for e in grp.edges()]), axis=1)
sset = set(map(tuple, S))
print("border edges", len(border), "in group", sum(tuple(b) in sset for b in border), "group edges interior", sum(1 for s in S if tuple(s) not in set(map(tuple, border))))
P = np.array(tri.pointFloatAttribValues("P")).reshape(-1, 3)
r, inv = np.unique(np.round(P, 7), axis=0, return_inverse=True)
print("points", len(P), "unique positions", len(r))
