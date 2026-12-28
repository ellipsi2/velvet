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

# the side by the body's point normals interpolated at the nearest place (not the nearest face's normal): a point
# beside a crease (a skin patch meeting the skin at an angle, Close Skin Holes) is outside when it is in front of
# either face, as the pseudo-normal tells (research/garment_probes/zw_polyfill_probe.py)
SIGNED = '''
int pr; vector uv;
float d = xyzdist(1, @P, pr, uv);
vector at = primuv(1, "P", pr, uv), n = primuv(1, "sdN", pr, uv);
f@sd = dot(@P - at, n) < 0 ? -d : d;
'''


def avatar_skin(parent):
    """A file and a blast node in `parent` that give the avatar's skin; None when the FBX is not on this machine."""
    if not os.path.exists(AVATAR):
        return None
    f = parent.createNode("file", "avatar"); f.parm("file").set(AVATAR)
    skin = parent.createNode("blast", "avatar_skin"); skin.setInput(0, f)
    skin.parm("group").set(SKIN); skin.parm("grouptype").set("prims"); skin.parm("negate").set(1)
    return skin


def solve_until_rest(sim, idle=60, on_line=None, trace=False, frames=0):
    """-> (info of _gather, positions (N,3) of the last frame, hdr of that frame, the solver's last line).
    on_line(line, prefix, ctl): called with each line the solver prints, as it prints it; it may send requests to
    the running solver (garment_link.write_reset, garment_link.send).  trace: the solver prints a line for every
    frame in which points are grabbed.  frames: the solver ends after this many frames if the cloth has not rested
    by then (0: no limit but idle)."""
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    r = run(info, idle, on_line, trace, frames)
    return info, r["P"], r["hdr"], r["ended"]


def run(info, idle=60, on_line=None, trace=False, frames=0, every=0, until_rest=True):
    """Run the solver process on a model (the dict _gather gives, or one made up with the same keys) until it rests,
    ends after `frames`, or has no heartbeat for `idle` s (until_rest False: it goes on after resting, printing "resting
    at frame", until a quit request, `frames` or no heartbeat).  every: it prints its progress line every this many frames.
    -> {"P": last frame (N,3), "hdr": its header, "ended": the solver's last line, "ready": its "solver ready" line,
    "out": everything it printed}."""
    prefix = os.path.join(tempfile.mkdtemp(prefix="velvet_drape_"), "s").replace("\\", "/")
    gs.write_model(prefix + "_0.npz", info)
    ctl, tgt, sew = gl.control(prefix, create=True)
    swp = gl.props_file(prefix, create=True)
    zms = gl.zmass_file(prefix, create=True)             # the zippers' weight (garment_zipper)
    gl.write_sew(sew, info["pairs"], 0, info.get("seam_props"), swp, info.get("zmass"), zms)
    cst = gl.cst_file(prefix, create=True)                # pins and tacks (garment_pin)
    if info.get("cst") is not None:
        c = info["cst"]
        gl.write_cst(cst, 0, c["pin_idx"], c["pin_pos"], c["tacks"])
    gl.write_generation(ctl, 0)
    ctl.flush(); sew.flush(); swp.flush(); cst.flush()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}   # as garment_shape.start
    cmd = [gs.python_exe(), gl.__file__, prefix] + (["--until-rest"] if until_rest else []) + ["--idle", str(idle)] + (["--trace"] if trace else []) + (["--frames", str(frames)] if frames else []) \
        + (["--every", str(every)] if every else [])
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
    ready = [l for l in out.splitlines() if l.startswith("solver ready")]
    return {"P": P, "hdr": hdr, "ended": lines[0], "ready": ready[0] if ready else "", "out": out}


def signed_distance(P, body):
    """Signed distance (m) of each point to the body geometry (triangles with outward faces)."""
    g, b = hou.Geometry(), hou.Geometry()
    g.createPoints(P.astype(float).tolist())
    b.merge(body)
    obj = hou.node("/obj").createNode("geo", "signed_distance")   # attribwrangle has no verb: a small network, removed after
    try:
        pts, tri = obj.createNode("stash"), obj.createNode("stash")
        pts.parm("stash").set(g); tri.parm("stash").set(b)
        nrm = obj.createNode("normal"); nrm.setInput(0, tri)   # point normals (angle weighted, no cusps) as sdN
        nrm.parm("type").set("typepoint"); nrm.parm("cuspangle").set(180.0)
        nrm.parm("overridenormal").set(1); nrm.parm("normalattrib").set("sdN")
        w = obj.createNode("attribwrangle"); w.setInput(0, pts); w.setInput(1, nrm)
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


def intersections(P, info, keep=None):
    """Edges of the garment that go through one of its faces (a tangle), counted as garment_contact.ef_untangle finds
    them: points sewn together count as one point, and a face that shares a point with the edge is skipped.  keep: a
    point mask; only edges and faces whose points are all kept count."""
    tris, pairs, n = info["tris"], info["pairs"], len(P)
    if keep is not None:
        tris = tris[keep[tris].all(axis=1)]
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
    N = np.cross(B - A, C - B)
    ln = np.linalg.norm(N, axis=1)
    ok = ln > 1e-12
    N[ok] /= ln[ok, None]
    rt = root[tris]
    count = 0
    for a, b in edges:
        d1, d2 = ((P[a] - A) * N).sum(1), ((P[b] - A) * N).sum(1)
        m = ok & (d1 * d2 < 0) & ~(rt == root[a]).any(1) & ~(rt == root[b]).any(1)
        if not m.any():
            continue
        t = np.nonzero(m)[0]
        h = (P[a] * np.abs(d2[t])[:, None] + P[b] * np.abs(d1[t])[:, None]) / (np.abs(d1[t]) + np.abs(d2[t]))[:, None]
        inside = np.ones(len(t), dtype=bool)
        for u, v in ((A, B), (B, C), (C, A)):
            inside &= (np.cross(v[t] - u[t], h - u[t]) * N[t]).sum(1) > 0
        count += int(inside.sum())
    return count
