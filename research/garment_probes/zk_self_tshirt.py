"""Cloth Against Cloth on the stage-1 T-shirt draped on the reference avatar's skin (drape_util.SKIN): each variant
(label=ENV:VALUE;@parm:VALUE, as zj_self_jitter.py) runs the solver until the cloth rests or ZK_FRAMES frames, then
prints rest, seam gap, stretch, points inside the body and tangles (drape_util.intersections).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zk_self_tshirt.py [variant ...]"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tests"))
import numpy as np
import hou
import garment_tools as gt
import drape_util as du

FRAMES = int(os.environ.get("ZK_FRAMES", "1500"))
t = gt.make_chain(workspace=False, garment="tshirt", fbx=du.AVATAR, skin=du.SKIN)
sim = hou.node(t["shape"])
sim.parm("selfcollide").set(1)
for label, envs in [a.split("=", 1) for a in sys.argv[1:]] or [["self", ""]]:
    saved, parms = dict(os.environ), {}
    for kv in filter(None, envs.split(";")):
        k, v = kv.split(":", 1)
        if k.startswith("@"):
            parms[k[1:]] = float(v)
        else:
            os.environ[k] = v
    for k, v in parms.items():
        sim.parm(k).set(v)
    t0 = time.time()
    info, P, hdr, ended = du.solve_until_rest(sim, frames=FRAMES)
    m = du.measure(info, P, sim.node("body_triangles").geometry())
    print("== %s [%s] %d points: %s (%.0f s)" % (label, envs, len(P), ended, time.time() - t0))
    print("   frame %d, seam gap %.4f m, stretch %.2f, inside %d (deepest %.4f), nearest %.4f, tangles %d, step %.1f ms" % (
        hdr[1], m["gap"], m["stretch"], m["inside"], m["deepest"], m["nearest"], du.intersections(P, info), hdr[2] / 1000))
    sys.stdout.flush()
    os.environ.clear(); os.environ.update(saved)
    for k in parms:
        sim.parm(k).revertToDefaults()
