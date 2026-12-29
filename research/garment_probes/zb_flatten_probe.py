"""Probe: garment_pen lines -> regions -> LSCM + ARAP flatten on Shinano's bare torso."""
import hou, sys, time, numpy as np
sys.path.insert(0, "J:/Dev/velvet/tests")
import drape_util as du
import garment_measure as gmeas
import garment_pen as gpen
t0 = time.time()
g = hou.node("/obj").createNode("geo")
skin = du.avatar_skin(g)
d = g.createNode("divide"); d.setInput(0, skin)
mesh = gmeas.mesh_of_geo(d.geometry())
geo = d.geometry()


def hit(o, dirn):
    p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
    pr = geo.intersect(hou.Vector3(*o), hou.Vector3(*dirn), p, n, uvw)
    return np.array(p) if pr >= 0 else None


def ring(y, k=8):
    out = []
    for a in np.linspace(0, 2 * np.pi, k, endpoint=False):
        dv = np.array([np.sin(a), 0, np.cos(a)])
        out.append(hit(np.array([0, y, 0.0]) + dv * 0.5, -dv))
    return out


def side(x, y0, y1):
    dv = np.array([np.sign(x), 0, 0.0])
    return [hit(np.array([0, y, 0.0]) + dv * 0.5, -dv) for y in (y0, y1)]


lines = []
for i, (pts, closed) in enumerate([(ring(0.95), True), (ring(0.80), True), (side(0.2, 0.97, 0.78), False), (side(-0.2, 0.97, 0.78), False)], 1):
    l = dict(gpen.LINE, id=i, name="L%d" % i, pts=np.array(pts).tolist(), kinds=[0] * len(pts), closed=closed)
    lines.append(l)
straight = len(sys.argv) > 1
if straight:
    lines.append(dict(gpen.LINE, id=9, name="CF", pts=np.array([hit(np.array([0, 0.97, 0.5]), np.array([0, 0, -1.0])), hit(np.array([0, 0.78, 0.5]), np.array([0, 0, -1.0]))]).tolist(),
                      kinds=[0, 0], closed=False, straight=True))
off = np.zeros(3)
ev = [(l, gpen.evaluate(mesh, l, off)) for l in lines]
print("evaluated %.1fs" % (time.time() - t0), [len(X) for _, X in ev])
R = gpen.regions_of(mesh, ev)
print("regions %.1fs" % (time.time() - t0), [(r["rid"], round(r["area"], 4), r["lines"], np.round(r["centre"], 3).tolist(), len(r["tris"])) for r in R["regions"]])
for r in R["regions"]:
    V, F, used = gpen._region_mesh(R, [r["rid"]])
    t1 = time.time()
    loops = gpen._loops(F)
    outer = max(loops, key=len)
    corners = np.array([np.array(l["pts"][k]) for l, X in R["lines"] for k in range(len(l["pts"])) if l["kinds"][k] == 0])
    runs = gpen._runs(np.array(outer), V, R, used, corners)
    stl = [np.array(outer)[idx] for lid, idx in runs if lid == 9 and len(idx) >= 3]
    U = gpen.flatten_tris(V, F, stl)
    st = gpen.flat_stats(V, F, U)
    print("region", r["rid"], "verts", len(V), "loops", [len(x) for x in loops], "runs", [(lid, len(idx)) for lid, idx in runs], "%.1fs" % (time.time() - t1), st)
    for idx in stl:
        Q = U[idx]
        a, e = Q[0], Q[-1]
        dd = (e - a) / np.linalg.norm(e - a)
        dev = np.abs((Q - a) @ np.array([-dd[1], dd[0]])).max()
        print("  straight run deviation %.6f m, length 2D %.4f 3D %.4f" % (dev, np.linalg.norm(np.diff(Q, axis=0), axis=1).sum(), np.linalg.norm(np.diff(V[idx], axis=0), axis=1).sum()))
print("total %.1fs" % (time.time() - t0))
