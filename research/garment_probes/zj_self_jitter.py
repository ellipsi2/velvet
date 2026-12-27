"""Cloth Against Cloth on the ground: the starter garment (Garment Chain) dropped onto a ground plane with its body
moved away (as tests/test_drape.py "ground") never came to rest with Cloth Against Cloth on; its largest point motion
per frame stayed 5 - 7 mm (zc_ground.out, "cloth against cloth").  Each variant runs the solver for a fixed number
of frames (ZJ_FRAMES, default 900) and prints its progress line every 60 frames (largest motion of that frame,
widest seam).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zj_self_jitter.py [variant ...] > zj_self_jitter.out
A variant is label=ENV:VALUE[;ENV:VALUE] (environment variables of the solver process) or label=parm:VALUE[;...]
with parm a Garment Sim parameter (prefixed '@')."""
import os, sys, subprocess, tempfile, time
import numpy as np
import hou
import garment_tools as gt, garment_shape as gs, garment_link as gl
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tests"))
import drape_util as du

FRAMES = int(os.environ.get("ZJ_FRAMES", "900"))
r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
hou.node(r["garment"] + "/body_placeholder").parmTuple("t").set((10.0, 0.0, 0.0))
sim.parm("groundheight").set(0.3)
sim.parm("selfcollide").set(1)
variants = [a.split("=", 1) for a in sys.argv[1:]] or [["selfcollide", ""]]
for label, envs in variants:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    parms = {}
    for kv in filter(None, envs.split(";")):
        k, v = kv.split(":", 1)
        if k.startswith("@"):
            parms[k[1:]] = float(v)
        else:
            env[k] = v
    for k, v in parms.items():
        sim.parm(k).set(v)
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    prefix = os.path.join(tempfile.mkdtemp(prefix="velvet_zj_"), "s").replace("\\", "/")
    gs.write_model(prefix + "_0.npz", info)
    ctl, tgt, sew = gl.control(prefix, create=True)
    gl.write_sew(sew, info["pairs"], 0); gl.write_generation(ctl, 0); ctl.flush(); sew.flush()
    t0 = time.time()
    run = subprocess.run([gs.python_exe(), gl.__file__, prefix, "--until-rest", "--idle", "60", "--frames", str(FRAMES), "--every", "60"],
                         env=env, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    print("== %s [%s] (%.1f s)" % (label, envs, time.time() - t0))
    print("\n".join(l for l in (run.stdout + run.stderr).splitlines() if l.startswith(("solver", "generation", "Traceback", "  File", "   ")) or "Error" in l))
    P = np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3)
    print("last frame: tangles %d, seam gap %.4f m" % (du.intersections(P, info), float(np.linalg.norm(P[info["pairs"][:, 0]] - P[info["pairs"][:, 1]], axis=1).max())))
    sys.stdout.flush()
    for k in parms:
        sim.parm(k).revertToDefaults()
    sim.parm("groundheight").set(0.3)
