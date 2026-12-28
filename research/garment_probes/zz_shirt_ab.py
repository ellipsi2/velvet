"""A/B: the stage-2 shirt's model on the HEAD solver (zz_gl_head.py: `git show 27b636b:houdini/python3.13libs/garment_link.py`
put next to garment_link.py for the run, removed after) and on the working one, same du.run as the test.  Both rested
with one point inside the chin at times (zz_shirt_ab*.out): the failure was not the solver change."""
import sys, time, os
sys.path.insert(0, "J:/Dev/velvet/tests")
import hou, numpy as np
import drape_util as du, garment_tools as gtools, garment_shape as gs, garment_link as gl
if "imports" in sys.argv:                                  # the test's imports (the viewer states)
    sys.path.insert(0, "J:/Dev/velvet/houdini/viewer_states")
    import garment_trim_state, garment_shape_drag, garment_pattern_edit

r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
sim = hou.node(r["shape"])
info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
body = sim.node("body_triangles").geometry()
new = gl.__file__
old = os.path.join(os.path.dirname(new), "zz_gl_head.py")
for tag in [a for a in sys.argv[1:] if a in ("old", "new")] or ["old", "new"]:
    gl.__file__ = old if tag == "old" else new
    t0 = time.time()
    out = du.run(info, idle=60, on_line=lambda line, prefix, ctl: ctl.__setitem__(1, ctl[1] + 1), frames=2400, every=100)
    mm = du.measure(info, out["P"].astype(float), body)
    print(tag, out["ended"], "seams %.2f mm stretch %.3f inside %d (%.0f s)" % (mm["gap"] * 1000, mm["stretch"], mm["inside"], time.time() - t0), flush=True)
gl.__file__ = new
