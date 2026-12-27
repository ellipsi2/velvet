"""Why the starter garment does not come to rest on the ground plane (tests/test_drape.py "ground"): the solver's log
of each variant (its line every 300 frames gives the largest point motion of that frame).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zc_ground.py > zc_ground.out
     ... zc_ground.py eps > zc_ground_eps.out   (garment_link --eps: the speed under which friction is smoothed)"""
import os, sys, subprocess, tempfile, time
import numpy as np
import hou
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tests"))
import garment_tools as gt, garment_shape as gs, garment_link as gl

r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
hou.node(r["garment"] + "/body_placeholder").parmTuple("t").set((10.0, 0.0, 0.0))
sim.parm("groundheight").set(0.3)
VARIANTS = [("default", {}, []), ("friction 1.5", {"friction": 1.5}, []), ("cloth against cloth", {"selfcollide": 1}, [])] if sys.argv[1:] != ["eps"] else \
    [("eps %g" % e, {}, ["--eps", str(e)]) for e in (1e-3, 1e-4)]
for label, parms, extra in VARIANTS:
    for k, v in parms.items():
        sim.parm(k).set(v)
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    prefix = os.path.join(tempfile.mkdtemp(prefix="velvet_ground_"), "s").replace("\\", "/")
    np.savez(prefix + "_0.npz", vertices=info["P"], indices=info["tris"], panel_verts=info["uv"], panel_indices=info["tris"],
             body_vertices=info["bodyP"], body_indices=info["bodytris"], **info["settings"])
    ctl, tgt, sew = gl.control(prefix, create=True)
    gl.write_sew(sew, info["pairs"], 0); gl.write_generation(ctl, 0); ctl.flush(); sew.flush()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    t0 = time.time()
    run = subprocess.run([gs.python_exe(), gl.__file__, prefix, "--until-rest", "--idle", "18"] + extra, env=env, capture_output=True, text=True,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    print("== %s %s (%.1f s)" % (label, info["settings"], time.time() - t0))
    print("\n".join(l for l in run.stdout.splitlines() if l.startswith(("solver", "generation"))))
    for k in parms:
        sim.parm(k).revertToDefaults()
