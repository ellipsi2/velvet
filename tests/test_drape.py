"""Headless drape of the Garment Chain starter garment (hython with the repo package, the Newton environment and a GPU).

Houdini writes the solver's files as Simulate does (garment_shape._gather), the solver process garment_link.py runs
with --until-rest and ends when the cloth first rests, and the last frame is checked: seam gap, edge length against
the pattern, points inside the body, and the solver step time (reported; plan 1.5's floor is not measured yet).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython tests/test_drape.py   (exit code 1 when a check fails)
Reference: research/garment_probes/zo_sim.out, section 1 (gap 0.0001 m, edge max 1.37, inside body 0)."""
import os, subprocess, sys, tempfile
import numpy as np
import hou
import garment_tools as gt
import garment_shape as gs
import garment_link as gl

GAP, STRETCH = 0.002, 1.6           # seams within 2 mm (garment_shape's "closed"); sound drapes 1.0 - 1.5, torn ones 9.6 and more
BODY = ((0.25, 0.25, 0.0), (0.19, 0.4, 0.11))   # body_placeholder of make_chain: centre, radii
failed = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, " | " + detail if detail else ""))
    if not ok:
        failed.append(name)


r = gt.make_chain(workspace=False)
sim = hou.node(r["shape"])
info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
prefix = os.path.join(tempfile.mkdtemp(prefix="velvet_drape_"), "s").replace("\\", "/")
np.savez(prefix + "_0.npz", vertices=info["P"], indices=info["tris"], panel_verts=info["uv"], panel_indices=info["tris"],
         body_vertices=info["bodyP"], body_indices=info["bodytris"], selfcollide=info["selfcollide"])
ctl, tgt, sew = gl.control(prefix, create=True)
gl.write_sew(sew, info["pairs"], 0)
gl.write_generation(ctl, 0)
ctl.flush(); sew.flush()

env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}   # as garment_shape.start
run = subprocess.run([gs.python_exe(), gl.__file__, prefix, "--until-rest", "--idle", "60"], env=env, capture_output=True, text=True,
                     creationflags=subprocess.CREATE_NO_WINDOW)
ended = [l for l in run.stdout.splitlines() if l.startswith("solver ended")]
check("solver came to rest", run.returncode == 0 and bool(ended) and "(at rest)" in ended[0], ended[0] if ended else run.stdout[-400:] + run.stderr[-400:])

hdr = np.fromfile(prefix + "_0.hdr", dtype=np.int32)
P = np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3)
tris, uv, pairs = info["tris"], info["uv"], info["pairs"]
gap = np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1).max()
rest = np.linalg.norm(uv[tris] - uv[np.roll(tris, 1, axis=1)], axis=2)
stretch = (np.linalg.norm(P[tris] - P[np.roll(tris, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)).max()
c, rad = np.array(BODY[0]), np.array(BODY[1])
inside = int(((((P - c) / rad) ** 2).sum(1) < 0.9).sum())
check("seams closed", gap <= GAP, "widest %.4f m of %d point pairs" % (gap, len(pairs)))
check("cloth not torn", stretch <= STRETCH, "edge / pattern length max %.2f" % stretch)
check("no points inside the body", inside == 0, "%d points" % inside)
check("garment draped", np.linalg.norm(P - info["P"], axis=1).max() > 0.1, "frame %d, y %.3f..%.3f" % (hdr[1], P[:, 1].min(), P[:, 1].max()))
print("solver step (last frame) %.1f ms | %s" % (hdr[2] / 1000, ended[0] if ended else "-"))

print("%d checks failed: %s" % (len(failed), ", ".join(failed)) if failed else "all checks passed")
sys.exit(1 if failed else 0)
