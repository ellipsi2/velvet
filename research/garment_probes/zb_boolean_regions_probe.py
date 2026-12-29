"""Probe: cut Shinano's skin along curtain ribbons (Boolean SOP seam) and find the regions between the cuts."""
import hou, sys, time, numpy as np
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
t0 = time.time()
g = hou.node("/obj").createNode("geo")
skin = du.avatar_skin(g)
d = g.createNode("divide"); d.setInput(0, skin)
geo = d.geometry()
print("skin", len(geo.points()), len(geo.prims()), "%.1fs" % (time.time() - t0))


def hit(o, dirn):
    p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
    pr = geo.intersect(hou.Vector3(*o), hou.Vector3(*dirn), p, n, uvw)
    return (np.array(p), np.array(n)) if pr >= 0 else None


def ring(y, k=180):
    out = []
    for a in np.linspace(0, 2 * np.pi, k, endpoint=False):
        dv = np.array([np.sin(a), 0, np.cos(a)])
        h = hit(np.array([0, y, 0.0]) + dv * 0.5, -dv)
        if h is not None:
            out.append(h)
    return out


def vline(x, z0, ys):
    out = []
    for y in ys:
        dv = np.array([np.sign(x), 0, 0.0])
        h = hit(np.array([0, y, z0]) + dv * 0.5, -dv)
        if h is not None:
            out.append(h)
    return out


lines = [(ring(0.95), True), (ring(0.80), True), (vline(0.2, 0.0, np.linspace(0.97, 0.78, 40)), False), (vline(-0.2, 0.0, np.linspace(0.97, 0.78, 40)), False)]
print("lines", [len(l) for l, c in lines], "%.1fs" % (time.time() - t0))
cg = hou.Geometry()
for L, closed in lines:
    P = np.array([h[0] for h in L]); N = np.array([h[1] for h in L])
    N = N / np.linalg.norm(N, axis=1)[:, None]
    m = len(P)
    pts = cg.createPoints([tuple(x) for x in np.vstack([P - N * 0.004, P + N * 0.004])])
    for i in range(m if closed else m - 1):
        j = (i + 1) % m
        pr = cg.createPolygon()
        for q in (pts[i], pts[j], pts[m + j], pts[m + i]):
            pr.addVertex(q)
sop = g.createNode("python", "curtains")
sop.parm("python").set("")
# put the curtains in through a stash
st = g.createNode("stash", "cur"); st.parm("stash").set(cg)
b = g.createNode("boolean::2.0"); b.setInput(0, d); b.setInput(1, st)
for p in b.parms():
    if p.name() in ("asurface", "bsurface", "booleanop", "subtractchoices", "shattertype") or "seam" in p.name():
        print(p.name(), p.eval(), list(p.menuItems()) if p.parmTemplate().type() == hou.parmTemplateType.Menu else "")
b.parm("asurface").set("surface"); b.parm("bsurface").set("surface"); b.parm("booleanop").set("seam")
t1 = time.time()
out = b.geometry()
print("boolean %.1fs" % (time.time() - t1), len(out.points()), len(out.prims()), [gp.name() for gp in out.edgeGroups()], [gp.name() for gp in out.primGroups()],
      [a.name() for a in out.primAttribs()])
for p in b.parms():
    if "group" in p.name() and p.eval():
        print(" ", p.name(), p.eval())
eg = out.edgeGroups()
for e in eg:
    print(e.name(), len(e.edges()))
print("seam prims types", set(p.type().name() for p in out.prims()))
for op in ("shatter", "subtract"):
    b.parm("booleanop").set(op)
    b.parm("useabseamedges").set(1)
    t1 = time.time()
    out = b.geometry()
    print(op, "%.1fs" % (time.time() - t1), len(out.points()), len(out.prims()), [(e.name(), len(e.edges())) for e in out.edgeGroups()], [(x.name(), len(x.prims())) for x in out.primGroups()],
          [a.name() for a in out.primAttribs()], [a.name() for a in out.pointAttribs()])
    if b.errors() or b.warnings():
        print(b.errors(), b.warnings())
b.parm("booleanop").set("shatter")
cn = g.createNode("connectivity"); cn.setInput(0, b)
print([p.name() for p in cn.parms()])
cn.parm("connecttype").set("prim")
if cn.parm("useseamgroup") is not None:
    cn.parm("useseamgroup").set(1)
cn.parm("seamgroup").set("abseams")
t1 = time.time()
o = cn.geometry()
cls = np.array(o.primIntAttribValues("class"))
ar = np.array([p.intrinsicValue("measuredarea") for p in o.prims()])
u, cnt = np.unique(cls, return_counts=True)
A = np.bincount(cls, ar)
order = np.argsort(-A)
print("classes", len(u), "%.1fs" % (time.time() - t1))
for k in order[:8]:
    sel = np.flatnonzero(cls == k)
    c = np.array([o.prim(int(i)).positionAtInterior(0.33, 0.33) for i in sel[:2000]])
    print(k, cnt[k], "area %.4f" % A[k], "bbox", np.round(c.min(0), 3), np.round(c.max(0), 3))
