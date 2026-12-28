"""Where the stage-2 shirt starts (arranged, before the solver): the collar's ends (its arrangement moved down by each argument, m), the fronts' centre-front neckline and
extension corners, against the chin (its 1 cm slab at y 1.113 - 1.123 in front of the neck, zz_chin_sign.py).  Arguments
"D:O": the collar's arrangement D m lower and Neck_Back_Collar O m off Neck_Back; run (0 0.02 0.04 / 0.04:0.06 ... 0.02:0.03)
before garment_tools took 0.02:0.02 of that as its arrangement (collar 2 cm out, no shift up)."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import hou, numpy as np
import drape_util as du, garment_tools as gtools, garment_shape as gs

finish = gtools._shirt_finish


def lowered(dy, off=None):                              # off: Neck_Back_Collar's offset from Neck_Back (m)
    def f(node):
        out = finish(node)
        out["arrange"] = [(p, a, (s[0], s[1] + dy) if p == "collar" else s) for p, a, s in out["arrange"]]
        if off is not None:
            out["points"] = [(n, l, off if n == "Neck_Back_Collar" else o) for n, l, o in out["points"]]
        return out
    return f


for arg in sys.argv[1:] or ["0.0"]:                      # the collar's arrangement moved down by arg m
    dy, off = (arg.split(":") + [None])[:2]
    gtools._shirt_finish = lowered(-float(dy), None if off is None else float(off))
    hou.hipFile.clear(suppress_save_prompt=True)
    r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(r["shape"])
    body = sim.node("body_triangles").geometry()
    info = gs._gather(sim.node("start_from_last").geometry(), body, sim)
    P, patch, uv = np.asarray(info["P"], dtype=float), np.asarray(info["patch"]), np.asarray(info["uv"])[:, :2]
    sd = du.signed_distance(P, body)
    N = gtools.SHIRT_NECK

    def at(name, q):
        k = np.flatnonzero(patch == name)
        return k[np.argmin(np.linalg.norm(uv[k] - np.asarray(q), axis=1))]
    kc = np.flatnonzero(patch == "collar")
    marks = {"front_r cf": at("front_r", (0.2, N + 0.002)), "front_r corner": at("front_r", (0.22, N)),
             "front_l cf": at("front_l", (0.2, N + 0.002)), "front_l corner": at("front_l", (0.18, N))}
    for end, x in (("collar end 0", uv[kc, 0].min()), ("collar end 1", uv[kc, 0].max())):
        sel = kc[np.abs(uv[kc, 0] - x) < 1e-6]
        marks[end + " bottom"], marks[end + " top"] = sel[np.argmin(uv[sel, 1])], sel[np.argmax(uv[sel, 1])]
    print("collar down %s: collar y %.3f .. %.3f, fronts y %.3f .. %.3f" % (arg, P[kc, 1].min(), P[kc, 1].max(),
          P[np.isin(patch, ["front_r", "front_l"]), 1].min(), P[np.isin(patch, ["front_r", "front_l"]), 1].max()))
    i0 = int(np.argmin(sd))
    print("   nearest the skin: %s %s at %s, %+.1f mm; collar %+.1f mm, fronts %+.1f mm" % (patch[i0], np.round(uv[i0], 3), np.round(P[i0], 3), sd[i0] * 1000,
          sd[kc].min() * 1000, sd[np.isin(patch, ["front_r", "front_l"])].min() * 1000))
    for k, i in marks.items():
        print("   %-22s at %s, skin %+.1f mm" % (k, np.round(P[i], 3), sd[i] * 1000))
