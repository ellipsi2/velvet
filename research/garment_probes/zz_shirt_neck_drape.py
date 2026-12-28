"""The stage-2 shirt draped (as tests/test_button_topstitch_shirt.py shirt) once per argument N:R:D:O (N, R see below;
the collar's arrangement D m lower, Neck_Back_Collar O m off Neck_Back): how it ends, seams / stretch / inside, the
tangles, what still moves when it does not rest, and where the centre-front neckline,
the extension corners and the collar's front ends come to rest against the chin (its underside at y 1.116 in front of
the neck, zz_shirt_neck.py).
Runs 1 - 9 (zz_shirt_neck_drape*.out) were made against the arrangement before this probe's fix: the collar wrapped
6 cm out and 2 cm up; D and O were relative to that, so 0.29:0:0.02:0.02 (drape9) is garment_tools' arrangement now
(0.29:0:0:0.02 here today).  N (the fronts' neckline at the centre front) and R (the collar band curved up toward its
ends) were temporary settings in garment_tools for runs 1 - 7: R 0.03 put front_l's corner 1.4 - 2.5 mm inside the
chin in 4 of 4 runs (drape7), and neither kept the necklines from tangling.
Run: hython research/garment_probes/zz_shirt_neck_drape.py 0.29:0:0:0.02 ..."""
import sys, time
sys.path.insert(0, "J:/Dev/velvet/tests")
import hou, numpy as np
import drape_util as du, garment_tools as gtools, garment_shape as gs

finish = gtools._shirt_finish


def tangles(P, info, patch, uv):
    """drape_util.intersections' edges through faces, by (edge's panel, face's panel): count and the edges' middles
    (pattern space)."""
    tris, pairs, n = info["tris"], info["pairs"], len(P)
    root = np.arange(n)

    def find(i):
        while root[i] != i:
            i = root[i]
        return i
    for a, b in pairs:
        ra, rb = find(a), find(b)
        root[max(ra, rb)] = min(ra, rb)
    root = np.array([find(i) for i in range(n)])
    edges = np.unique(np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1), axis=0)
    A, B, C = P[tris[:, 0]], P[tris[:, 1]], P[tris[:, 2]]
    Nn = np.cross(B - A, C - B)
    ln = np.linalg.norm(Nn, axis=1)
    ok = ln > 1e-12
    Nn[ok] /= ln[ok, None]
    rt = root[tris]
    found = {}
    for a, b in edges:
        d1, d2 = ((P[a] - A) * Nn).sum(1), ((P[b] - A) * Nn).sum(1)
        m = ok & (d1 * d2 < 0) & ~(rt == root[a]).any(1) & ~(rt == root[b]).any(1)
        if not m.any():
            continue
        t = np.nonzero(m)[0]
        h = (P[a] * np.abs(d2[t])[:, None] + P[b] * np.abs(d1[t])[:, None]) / (np.abs(d1[t]) + np.abs(d2[t]))[:, None]
        inside = np.ones(len(t), dtype=bool)
        for u, v in ((A, B), (B, C), (C, A)):
            inside &= (np.cross(v[t] - u[t], h - u[t]) * Nn[t]).sum(1) > 0
        for f in t[inside]:
            found.setdefault((patch[a], patch[tris[f, 0]]), []).append(np.round((uv[a] + uv[b]) / 2, 3).tolist())
    return {"%s through %s" % k: (len(v), v[:3]) for k, v in found.items()}


def lowered(dy, off=None):                              # the collar's arrangement moved down by dy m; off: Neck_Back_Collar's offset
    def f(node):
        out = finish(node)
        out["arrange"] = [(p, a, (s[0], s[1] - dy) if p == "collar" else s) for p, a, s in out["arrange"]]
        if off is not None:
            out["points"] = [(n, l, off if n == "Neck_Back_Collar" else o) for n, l, o in out["points"]]
        return out
    return f


for arg in sys.argv[1:]:
    N, R, D, O = (float(x) for x in (arg + ":0:0:0").split(":")[:4])
    if (N, R) != (0.29, 0.0):
        raise SystemExit("N and R were a temporary garment_tools.SHIRT_NECK / SHIRT_COLLAR_RISE (removed: they did not help)")
    gtools._shirt_finish = lowered(D, O or None)
    hou.hipFile.clear(suppress_save_prompt=True)
    t0 = time.time()
    r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(r["shape"])
    body = sim.node("body_triangles").geometry()
    info = gs._gather(sim.node("start_from_last").geometry(), body, sim)
    sd0 = du.signed_distance(np.asarray(info["P"], dtype=float), body)
    print("   starts %.1f mm off the skin at the nearest" % (sd0.min() * 1000), flush=True)
    out = du.run(info, idle=60, on_line=lambda line, prefix, ctl: ctl.__setitem__(1, ctl[1] + 1), frames=2400, every=100)
    P = out["P"].astype(float)
    mm = du.measure(info, P, body)
    patch, uv = np.asarray(info["patch"]), np.asarray(info["uv"])[:, :2]

    def at(name, q):
        k = np.flatnonzero(patch == name)
        return k[np.argmin(np.linalg.norm(uv[k] - np.asarray(q), axis=1))]
    marks = {"front_r cf": at("front_r", (0.2, N + 0.002)), "front_r corner": at("front_r", (0.22, N)),
             "front_l cf": at("front_l", (0.2, N + 0.002)), "front_l corner": at("front_l", (0.18, N))}
    kc = np.flatnonzero(patch == "collar")
    cu = uv[kc]
    for end, x in (("collar end 0", cu[:, 0].min()), ("collar end 1", cu[:, 0].max())):
        sel = kc[np.abs(cu[:, 0] - x) < 1e-6]
        marks[end + " bottom"] = sel[np.argmin(uv[sel, 1])]
        marks[end + " top"] = sel[np.argmax(uv[sel, 1])]
    sd = du.signed_distance(P, body)
    print("N %.3f R %.3f D %.3f O %.3f: %s; seams %.2f mm, stretch %.3f, inside %d (deepest %.1f mm at %s %s), %d edges through faces (%.0f s)" % (
        N, R, D, O, out["ended"], mm["gap"] * 1000, mm["stretch"], mm["inside"], mm["deepest"] * 1000, patch[np.argmin(sd)],
        np.round(uv[np.argmin(sd)], 3), du.intersections(P, info), time.time() - t0), flush=True)
    if "at rest" not in out["ended"]:                   # what keeps it moving: its last progress lines
        import re
        for line in [l for l in out["out"].splitlines() if "frame" in l][-6:]:
            m = re.search(r"\(point (\d+)\)", line)
            k = int(m.group(1)) if m else None
            print("   | " + line[:400] + ("  <- %s %s at %s, skin %+.1f mm" % (patch[k], np.round(uv[k], 3), np.round(P[k], 3), sd[k] * 1000) if k is not None else ""), flush=True)
    print("   tangles: %s" % tangles(P, info, patch, uv), flush=True)
    for k, i in marks.items():
        print("   %-22s at %s, skin %+.1f mm" % (k, np.round(P[i], 3), sd[i] * 1000), flush=True)
