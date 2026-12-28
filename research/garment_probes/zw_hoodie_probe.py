"""Probe for the stage-4 hoodie and pants: make_chain(garment="hoodie_pants") on Shinano's bare skin -- node errors,
the panels as arranged (bounding boxes, nearest distance to the skin, the nearest point of another layer), the seams,
layers, elastic, the tack and the model the solver gets.  DRAPE=1 also drapes it (until rest, or FRAMES) and measures
it, saving the last frame to zw_hoodie_probe_P.npy; LOAD=1 / MOVES=1 / INTER=1 / WHERE=<panel> read that file: points
inside the skin, the largest moves, tangles per panel and pair, and each edge through a face of <panel>.  PTS=i,j,..
prints points (seam partners too); HP='{"hood_shift": [0.06, 0.15]}' tries other garment_tools.HP values.
zw_hoodie_probe.out: the final HP (hood_shift 0.1475).  With 0.15 two edges at the hood's shoulder-seam end went
through the hood within the first 4 frames (a pinch as the seams closed) and stayed: 0.12 - 0.145 start in the
skin, 0.1475 / 0.149 drape clean; hood_offset 0.04 / 0.06 and a 10 x stiffer bending (Fleece 2e-4) kept the pinch."""
import os, sys, time
sys.path.insert(0, "J:/Dev/velvet/tests")
import numpy as np
import hou
import drape_util as du
import garment_tools as gtools
import garment_pattern as gp
import garment_shape as gs

t0 = time.time()
if os.environ.get("HP"):                                   # HP='{"hood_offset": 0.06}': trial values of garment_tools.HP
    import json
    gtools.HP.update({k: tuple(v) if isinstance(v, list) else v for k, v in json.loads(os.environ["HP"]).items()})
    print("HP", gtools.HP)
r = gtools.make_chain(workspace=False, garment="hoodie_pants", fbx=du.AVATAR, skin=du.SKIN)
pat, sew, sim = hou.node(r["pattern"]).node("garment_pattern"), hou.node(r["sew"]), hou.node(r["shape"])
for n in (pat, sew, hou.node(r["mesh"]), hou.node(r["placed"]), hou.node(r["body"]), sim):
    n.cook(force=True)
    if n.errors() or n.warnings():
        print("node", n.path(), n.errors(), n.warnings())
panels, _ = gp.load(pat)
print("panels", [(p["name"], p.get("layer", 0), len(p.get("elastic") or [])) for p in panels], "%.1f s" % (time.time() - t0))
print("seams", len(gp.seam_rows(sew)))
info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
P = info["P"].astype(float)
body = sim.node("body_triangles").geometry()
sd = du.signed_distance(P, body)
names = np.array(info["patch"]) if "patch" in info else None
print("model: points %d tris %d pairs %d; keys %s" % (len(P), len(info["tris"]), len(info["pairs"]), sorted(k for k in info if not k.startswith("_"))[:60]))
lay = info.get("point_layer")
for name in sorted(set(names.tolist())):
    m = names == name
    q = P[m]
    others = P[(lay != lay[m][0])] if lay is not None else None
    near = ""
    if others is not None and len(others):
        d = np.linalg.norm(q[::7, None, :] - others[None, ::5, :], axis=2).min()
        near = " nearest other layer %.4f" % d
    print("%-14s n %5d x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f skin %.4f layer %s%s" % (name, m.sum(), q[:, 0].min(), q[:, 0].max(), q[:, 1].min(), q[:, 1].max(),
          q[:, 2].min(), q[:, 2].max(), sd[m].min(), None if lay is None else int(lay[m][0]), near))
c = info.get("cst")
print("cst", None if c is None else {k: (np.asarray(v).shape) for k, v in c.items()}, None if c is None else np.asarray(c["tacks"]).round(3).tolist())
print("inside at start", int((sd < 0).sum()), "intersections at start", du.intersections(P, info))
if os.environ.get("DRAPE"):
    def on_line(l, p, c):
        c[1] += 1                                          # the heartbeat
        if not l.startswith("Module"):
            print("   |", l.strip(), "(%.0f s)" % (time.time() - t0), flush=True)
    out = du.run(info, idle=90, frames=int(os.environ.get("FRAMES", "3000")), every=100, on_line=on_line)
    Pc = out["P"].astype(float)
    mm = du.measure(info, Pc, body)
    print("ended", out["ended"])
    print("measure", {k: round(v, 4) for k, v in mm.items()})
    np.save(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy"), Pc)
    sd2 = du.signed_distance(Pc, body)
    for name in sorted(set(names.tolist())):
        m = names == name
        print("%-14s y %.3f..%.3f skin min %.4f inside %d" % (name, Pc[m, 1].min(), Pc[m, 1].max(), sd2[m].min(), int((sd2[m] < -0.001).sum())))
    print("intersections", du.intersections(Pc, info))
bad = np.flatnonzero(sd < 0)
if len(bad):
    BP = np.array(body.pointFloatAttribValues("P")).reshape(-1, 3)
    for i in bad:
        j = np.argmin(np.linalg.norm(BP - P[i], axis=1))
        print("inside point", i, names[i], P[i].round(3), "sd %.4f" % sd[i], "nearest skin point", BP[j].round(3), "%.4f" % np.linalg.norm(BP[j] - P[i]))
for i in [int(x) for x in os.environ.get("PTS", "").split(",") if x]:
    print("point", i, names[i], "uv", np.round(info["uv"][i][:2], 3), "start", P[i].round(3), "layer", None if lay is None else int(lay[i]),
          "in pairs", int((info["pairs"] == i).sum()), "partners", [(int(j), names[j], P[j].round(3).tolist()) for pr in info["pairs"] if i in pr for j in pr if j != i], "elastic", int((np.asarray(info.get("elastic", np.zeros((0, 4))))[:, :2].astype(int) == i).sum()) if "elastic" in info else 0)
if os.environ.get("LOAD"):
    Pc = np.load(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy")).astype(float)
    sd2 = du.signed_distance(Pc, body)
    BP = np.array(body.pointFloatAttribValues("P")).reshape(-1, 3)
    bt = np.array([[v.point().number() for v in pr.vertices()] for pr in body.prims()])
    from collections import Counter
    ec = Counter(tuple(sorted(e)) for t in bt for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])))
    border = {v for e, c in ec.items() if c == 1 for v in e}
    for i in np.flatnonzero(sd2 < -0.001):
        d = np.linalg.norm(BP - Pc[i], axis=1)
        j = int(np.argmin(d))
        print("draped inside", i, names[i], Pc[i].round(3), "sd %.4f" % sd2[i], "nearest skin pt", j, BP[j].round(3), "%.4f" % d[j], "border skin pts within 2cm", sum(1 for k in np.flatnonzero(d < 0.02) if k in border))
    print("skin border points", len(border))
if os.environ.get("LOAD") or os.environ.get("DRAPE"):
    Pc = np.load(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy")).astype(float)
    tris, uv = info["tris"], info["uv"][:, :2].astype(float)
    E = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    r = np.linalg.norm(Pc[E[:, 0]] - Pc[E[:, 1]], axis=1) / np.maximum(np.linalg.norm(uv[E[:, 0]] - uv[E[:, 1]], axis=1), 1e-9)
    for k in np.argsort(-r)[:8]:
        a, b = E[k]
        print("edge %.3f %s uv %s-%s P %s-%s" % (r[k], names[a], uv[a].round(3), uv[b].round(3), Pc[a].round(3), Pc[b].round(3)))
    for i in [int(x) for x in os.environ.get("PTS", "").split(",") if x]:
        print("final", i, names[i], Pc[i].round(3))
if os.environ.get("MOVES"):
    Pc = np.load(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy")).astype(float)
    sdm = du.signed_distance(Pc, body)
    for name in ("hood_l", "hood_r", "hoodie_front", "hoodie_back"):
        m = np.flatnonzero(names == name)
        d = np.linalg.norm(Pc[m] - P[m], axis=1)
        print(name, "mean move %.4f" % d.mean())
        for k in m[np.argsort(-d)[:6]]:
            print("  move", k, "uv", info["uv"][k][:2].round(3), P[k].round(3), "->", Pc[k].round(3), "sd %.4f" % sdm[k], "paired", int((info["pairs"] == k).sum()))
if os.environ.get("MOVES"):
    ins = np.flatnonzero(sdm < -0.001)
    print("inside now", len(ins))
    for k in ins[np.argsort(sdm[ins])][:12]:
        print("  in", k, names[k], "uv", info["uv"][k][:2].round(3), P[k].round(3), "->", Pc[k].round(3), "sd %.4f" % sdm[k], "paired", int((info["pairs"] == k).sum()))
if os.environ.get("INTER"):
    Pc = np.load(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy")).astype(float)
    nm = sorted(set(names.tolist()))
    for a in nm:
        n_self = du.intersections(Pc, info, keep=names == a)
        if n_self:
            print("tangle in", a, n_self)
    for ia, a in enumerate(nm):
        for b in nm[ia + 1:]:
            k = du.intersections(Pc, info, keep=(names == a) | (names == b)) - du.intersections(Pc, info, keep=names == a) - du.intersections(Pc, info, keep=names == b)
            if k:
                print("tangle between", a, b, k)
if os.environ.get("WHERE"):
    # where the tangles are: each edge of the named panel through a face of it (as du.intersections counts them)
    Pc = np.load(os.path.join(os.path.dirname(__file__), "zw_hoodie_probe_P.npy")).astype(float)
    keep = names == os.environ["WHERE"]
    tris = info["tris"][keep[info["tris"]].all(axis=1)]
    A, B, C = Pc[tris[:, 0]], Pc[tris[:, 1]], Pc[tris[:, 2]]
    N = np.cross(B - A, C - B); N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
    edges = np.unique(np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1), axis=0)
    for a, b in edges:
        d1, d2 = ((Pc[a] - A) * N).sum(1), ((Pc[b] - A) * N).sum(1)
        m = (d1 * d2 < 0) & ~(tris == a).any(1) & ~(tris == b).any(1)
        for t in np.nonzero(m)[0]:
            h = (Pc[a] * abs(d2[t]) + Pc[b] * abs(d1[t])) / (abs(d1[t]) + abs(d2[t]))
            if all(np.dot(np.cross(v - u, h - u), N[t]) > 0 for u, v in ((A[t], B[t]), (B[t], C[t]), (C[t], A[t]))):
                print("edge", a, b, "uv", info["uv"][a][:2].round(3), info["uv"][b][:2].round(3), "through tri", tris[t], "uv", info["uv"][tris[t][0]][:2].round(3), "at", h.round(3),
                      "start", P[a].round(3), "paired", int((info["pairs"] == a).sum()), int((info["pairs"] == b).sum()))
