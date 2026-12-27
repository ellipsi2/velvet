"""Headless drape helpers for tests/ and research probes (hython with the repo package, the Newton environment, a GPU).

solve_until_rest() hands a Garment Sim node's input to the solver process as Simulate does (garment_shape._gather),
runs garment_link.py with --until-rest and returns the last frame.  measure() gives the numbers plan 3.5 asks of a
reference garment: seam gap, edge length against the pattern, and how far points lie inside the body (signed
distance to the nearest body triangle, negative behind its face)."""
import os, subprocess, tempfile
import numpy as np
import hou
import garment_shape as gs
import garment_link as gl

# the reference avatar of plan 3.4 (a purchased VRChat avatar, not in the repository).  Its skin parts are the
# collision body; the clothes, hair and other parts of the FBX are left out
AVATAR = os.environ.get("VELVET_AVATAR", "J:/Cache/Booth/b6106863/Shinano_ver1.02_AMSv0.0.12/Shinano_ver1.02_AMSv0.0.12/FBX/Shinano.fbx")
SKIN = "@name=Body_base @name=Body"

SIGNED = '''
int pr; vector uv;
float d = xyzdist(1, @P, pr, uv);
f@sd = dot(@P - primuv(1, "P", pr, uv), prim_normal(1, pr, uv)) < 0 ? -d : d;
'''


def avatar_skin(parent):
    """A file and a blast node in `parent` that give the avatar's skin; None when the FBX is not on this machine."""
    if not os.path.exists(AVATAR):
        return None
    f = parent.createNode("file", "avatar"); f.parm("file").set(AVATAR)
    skin = parent.createNode("blast", "avatar_skin"); skin.setInput(0, f)
    skin.parm("group").set(SKIN); skin.parm("grouptype").set("prims"); skin.parm("negate").set(1)
    return skin


def solve_until_rest(sim, idle=60, on_line=None, trace=False):
    """-> (info of _gather, positions (N,3) of the last frame, hdr of that frame, the solver's last line).
    on_line(line, prefix, ctl): called with each line the solver prints, as it prints it; it may send requests to
    the running solver (garment_link.write_reset, garment_link.send).  trace: the solver prints a line for every
    frame in which points are grabbed."""
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    prefix = os.path.join(tempfile.mkdtemp(prefix="velvet_drape_"), "s").replace("\\", "/")
    np.savez(prefix + "_0.npz", vertices=info["P"], indices=info["tris"], panel_verts=info["uv"], panel_indices=info["tris"],
             body_vertices=info["bodyP"], body_indices=info["bodytris"], **info["settings"])
    ctl, tgt, sew = gl.control(prefix, create=True)
    gl.write_sew(sew, info["pairs"], 0)
    gl.write_generation(ctl, 0)
    ctl.flush(); sew.flush()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}   # as garment_shape.start
    cmd = [gs.python_exe(), gl.__file__, prefix, "--until-rest", "--idle", str(idle)] + (["--trace"] if trace else [])
    if on_line is None:
        run = subprocess.run(cmd, env=env, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        out = run.stdout + run.stderr
    else:
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        seen = []
        for line in proc.stdout:                           # ends when the solver ends (at rest, or no heartbeat for idle s)
            seen.append(line)
            on_line(line, prefix, ctl)
        proc.communicate()
        out = "".join(seen)
    lines = [l for l in out.splitlines() if l.startswith("solver ended")] or [out.strip()[-400:]]
    hdr = np.fromfile(prefix + "_0.hdr", dtype=np.int32) if os.path.exists(prefix + "_0.hdr") else np.zeros(gl.HDR, dtype=np.int32)
    P = np.fromfile(prefix + "_0.pos", dtype=np.float32).reshape(-1, 3) if os.path.exists(prefix + "_0.pos") else info["P"]
    return info, P, hdr, lines[0]


def signed_distance(P, body):
    """Signed distance (m) of each point to the body geometry (triangles with outward faces)."""
    g, b = hou.Geometry(), hou.Geometry()
    g.createPoints(P.astype(float).tolist())
    b.merge(body)
    obj = hou.node("/obj").createNode("geo", "signed_distance")   # attribwrangle has no verb: a small network, removed after
    try:
        pts, tri = obj.createNode("stash"), obj.createNode("stash")
        pts.parm("stash").set(g); tri.parm("stash").set(b)
        w = obj.createNode("attribwrangle"); w.setInput(0, pts); w.setInput(1, tri)
        w.parm("class").set("point"); w.parm("snippet").set(SIGNED)
        return np.array(w.geometry().pointFloatAttribValues("sd"))
    finally:
        obj.destroy()


def measure(info, P, body):
    tris, uv, pairs = info["tris"], info["uv"], info["pairs"]
    rest = np.linalg.norm(uv[tris] - uv[np.roll(tris, 1, axis=1)], axis=2)
    sd = signed_distance(P, body)
    return {"gap": float(np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1).max()) if len(pairs) else 0.0,
            "stretch": float((np.linalg.norm(P[tris] - P[np.roll(tris, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)).max()),
            "inside": int((sd < -0.001).sum()), "deepest": float(max(0.0, -sd.min())), "nearest": float(sd.min()), "moved": float(np.linalg.norm(P - info["P"], axis=1).max())}
