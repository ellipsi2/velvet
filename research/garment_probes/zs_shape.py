"""Probe ZS (plain hython, no package): Garment Shape built into a TEMPORARY asset file and run end to end without
the viewport.  The solver process is the real one (garment_link.py in the Newton environment); the timer's tick and
the drag tool's grab are called from this script.

S1 the chain with Garment Shape drapes; the node welds and keeps the pattern per vertex
S2 start: files for the solver, the solver comes up, frames reach the node
S3 grab hem points and pull, release
S4 stop: the last frame is kept in the node, the solver ends
S5 the kept shape survives saving and loading the scene
S6 a changed mesh: warning, the drape passes through; Reset Shape
S7 what cannot start says why
S8 rate at about 5.3k points (Edge Length 0.014)
S9 stopping while the solver is still starting leaves no solver process
Run: hython zs_shape.py   (S=S1,S2 runs some; S3..S6 need S2)"""
import sys, os, shutil, subprocess, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "houdini", "python3.13libs"))
import numpy as np
import hou
import garment_tools as gt

tmp = tempfile.mkdtemp().replace("\\", "/")
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
gt.HDA_FILE, gt.SHELF_FILE = tmp + "/garment_tools.hdalc", tmp + "/garment.shelf"
print("licence", hou.licenseCategory(), "| built", gt.build_hdas())
import garment_shape as gs
ONLY = [x for x in os.environ.get("S", "").split(",") if x]
print("newton python", gs.python_exe(), os.path.exists(gs.python_exe()))
print("gpu before:", subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip())


def chain(edgelen=None, frames=gt.FRAMES):
    r = gt.make_chain(workspace=False, solver="vellum")
    if edgelen:
        hou.node(r["sew"]).parm("edgelen").set(edgelen)
    drape(r, frames)
    return r


def drape(r, frames=gt.FRAMES):
    t0 = time.time()
    for f in range(1, frames + 1):
        hou.setFrame(f); hou.node(r["drape"]).cook()
    return time.time() - t0


def inside(P):
    """Cloth points inside the body ellipsoid (centre 0.25, 0.25, 0; radii 0.19, 0.4, 0.11): "count deeper than
    1 mm / deepest mm".  Depth is the first-order distance to the surface, (1 - q) / |grad q|."""
    R = np.array([0.19, 0.4, 0.11])
    d = P - np.array([0.25, 0.25, 0.0])
    q = np.sqrt(((d / R) ** 2).sum(axis=1))
    depth = (1.0 - q) * q / np.maximum(np.linalg.norm(d / R ** 2, axis=1), 1e-9)
    return "%d / %.1f mm" % (int((depth > 0.001).sum()), max(0.0, float(depth.max())) * 1000)


def P_of(node):
    return np.frombuffer(node.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)


def run(shape, frames, timeout=120.0):
    """What the timer does in the GUI: tick, and cook the node when a frame came.  Returns frames seen, seconds."""
    S = gs.session(shape)
    f0, t0, cook = S.seen, time.perf_counter(), 0.0
    while gs.session(shape) is not None and S.seen < f0 + frames and time.perf_counter() - t0 < timeout:
        seen = S.seen
        gs._tick()
        if S.seen != seen:
            t1 = time.perf_counter(); shape.cook(); cook += time.perf_counter() - t1
        else:
            time.sleep(0.001)
    return S.seen - f0, time.perf_counter() - t0, cook


def wait_ready(shape, timeout=180.0):
    S = gs.session(shape)
    t0 = time.perf_counter()
    while gs.session(shape) is not None and S.client is None and time.perf_counter() - t0 < timeout:
        gs._tick(); time.sleep(0.02)
    return S.client is not None


def wait_end(proc, timeout=15.0):
    t0 = time.perf_counter()
    while proc.poll() is None and time.perf_counter() - t0 < timeout:
        time.sleep(0.05)
    if proc.poll() is None:
        proc.kill(); return "KILLED after %.0f s" % timeout
    return "exit code %s after %.1f s" % (proc.returncode, time.perf_counter() - t0)


def section(name, fn):
    if ONLY and name.split()[0] not in ONLY:
        return
    print("\n==== " + name)
    try:
        fn()
    except Exception:
        import traceback; traceback.print_exc()
        gs.stop(keep=False)


R = {}


def s1():
    R["r"] = r = chain()
    shape, out = hou.node(r["shape"]), hou.node(r["out"])
    g, w = out.geometry(), shape.node("weld").geometry()
    bb = g.boundingBox()
    print("shape inputs %s | errors %s warnings %s" % ([i.name() if i else None for i in shape.inputs()], shape.errors(), shape.warnings()))
    print("OUT %d points (drape %d), y %.3f..%.3f, vertex pattern %s, point pattern %s, kept %s, state %s" % (
        len(g.points()), len(hou.node(r["drape"]).geometry().points()), bb.minvec()[1], bb.maxvec()[1],
        w.findVertexAttrib("pattern") is not None, w.findPointAttrib("pattern") is not None, shape.parm("shape_kept").evalAsGeometry(), shape.type().defaultState()))
    print("parms", [p.name() for p in shape.parms()], "| hidden", [p.name() for p in shape.parms() if p.parmTemplate().isHidden()])


def s2():
    r = R["r"]; shape = hou.node(r["shape"])
    t0 = time.perf_counter()
    print("start ->", gs.start(shape), "(%.2f s in start)" % (time.perf_counter() - t0))
    S = R["S"] = gs.session(shape)
    d = np.load(S.prefix + "_0.npz")
    print("npz: vertices %s, triangles %s, pattern verts %s, body %s / %s" % (d["vertices"].shape, d["indices"].shape, d["panel_verts"].shape, d["body_vertices"].shape, d["body_indices"].shape))
    e3 = np.linalg.norm(d["vertices"][d["indices"]] - d["vertices"][np.roll(d["indices"], 1, axis=1)], axis=2)
    uv = d["panel_verts"][d["panel_indices"]]
    e2 = np.linalg.norm(uv - np.roll(uv, 1, axis=1), axis=2)
    print("     edge/rest of the exported garment: mean %.3f min %.3f max %.3f" % ((e3 / e2).mean(), (e3 / e2).min(), (e3 / e2).max()))
    shutil.copy(S.prefix + "_0.npz", HERE + "/zs_shape_1k.npz")       # for zs_contact.py
    print("ready %s after %.1f s" % (wait_ready(shape), S.ready or -1))
    P0 = P_of(shape).copy()
    n, sec, cook = run(shape, 120)
    P = P_of(shape)
    print("120 frames: %d seen in %.1f s = %.1f frames/s (solver step %.1f ms), node cook %.2f ms/frame, cooks %d" % (n, sec, n / sec, int(S.client.hdr[2]) / 1000, cook / max(n, 1) * 1000, S.cooks))
    print("     moved from the drape: max %.4f m | y %.3f..%.3f | edge max %.2f | inside the body %s (drape %s)" % (
        np.linalg.norm(P - P0, axis=1).max(), P[:, 1].min(), P[:, 1].max(), int(S.client.hdr[5]) / 1000, inside(P), inside(P0)))


def s3():
    shape, S = hou.node(R["r"]["shape"]), R["S"]
    P = S.P
    hem = np.argmin(P[:, 1] + 10 * (P[:, 2] < 0))             # lowest point of the front
    dist = np.linalg.norm(P - P[hem], axis=1)
    idx = np.sort(np.where(dist < shape.evalParm("radius"))[0]).astype(np.int32)
    target = P[idx] + np.array([0, 0, 0.15], dtype=np.float32)
    S.ngrab = len(idx); S.client.send(idx, target)
    run(shape, 60)
    P1 = P_of(shape).copy()
    print("grabbed %d points at the front hem, target 0.15 m forward: after 60 frames %.4f m from the target, edge max %.2f, y %.3f..%.3f, inside the body %s" % (
        len(idx), np.abs(P1[idx] - target).max(), int(S.client.hdr[5]) / 1000, P1[:, 1].min(), P1[:, 1].max(), inside(P1)))
    S.ngrab = 0; S.client.send([], [])
    run(shape, 150)
    P2 = P_of(shape)
    print("released, 150 frames: hem %.4f m from where it was grabbed, edge max %.2f, y %.3f..%.3f, inside the body %s" % (
        np.linalg.norm(P2[idx] - P[idx], axis=1).mean(), int(S.client.hdr[5]) / 1000, P2[:, 1].min(), P2[:, 1].max(), inside(P2)))
    print("control -> frame latency ms:", ", ".join("%.0f" % (x * 1000) for x in S.client.latency))


def s4():
    shape, S = hou.node(R["r"]["shape"]), R["S"]
    proc = S.proc
    last = P_of(shape).copy()
    print("stop ->", gs.stop(), "| session", gs.session(), "| solver", wait_end(proc))
    print("solver log:", " | ".join(open(S.prefix + ".log").read().strip().splitlines()[-2:]))
    kept = shape.parm("shape_kept").evalAsGeometry()
    P = P_of(shape)
    R["kept"] = P.copy()
    print("kept %d points, key %r | node output vs last live frame: max %.5f m | vs drape: max %.4f m | errors %s warnings %s" % (
        len(kept.points()), kept.attribValue("key"), np.abs(P - last).max(), np.abs(P - P_of(shape.node("weld"))).max(), shape.errors(), shape.warnings()))


def s5():
    r = R["r"]
    path = tmp + "/zs_shape.hiplc"
    hou.hipFile.save(path)
    hou.hipFile.load(path)
    print("loaded, frame %d" % hou.frame())
    drape(r)
    shape = hou.node(r["shape"])
    P = P_of(shape)
    print("after save, load and draping again: node output vs kept shape max %.6f m | errors %s warnings %s" % (np.abs(P - R["kept"]).max(), shape.errors(), shape.warnings()))
    for f in (5, 20):
        hou.setFrame(f); hou.node(r["drape"]).cook()
        try:
            shape.cook(force=True)
        except hou.Error:
            pass
        P = P_of(shape)
        print("at frame %d: %d points, %s, warnings %s" % (f, len(P), "output equals the kept shape" if len(P) == len(R["kept"]) and np.abs(P - R["kept"]).max() == 0 else "output is the drape", [w.splitlines()[-1][:60] for w in shape.warnings()]))
    hou.setFrame(gt.FRAMES)


def s6():
    r = R["r"]; shape, sew = hou.node(r["shape"]), hou.node(r["sew"])
    sew.parm("edgelen").set(0.02)
    drape(r)
    try:
        shape.cook(force=True)
    except hou.Error:
        pass
    print("Edge Length 0.02: %d points | errors %s | warnings %s | output equals the weld: %s" % (
        len(shape.geometry().points()), shape.errors(), shape.warnings(), np.abs(P_of(shape) - P_of(shape.node("weld"))).max() == 0))
    gs.reset(shape)
    shape.cook(force=True)
    print("Reset Shape: kept %s | warnings %s" % (shape.parm("shape_kept").evalAsGeometry(), shape.warnings()))
    sew.parm("edgelen").set(0.03)


def s7():
    r = gt.make_chain(workspace=False, solver="vellum"); drape(r, 12)
    shape = hou.node(r["shape"])
    shape.setInput(2, None)
    print("no body:", gs.start(shape), "| session", gs.session())
    shape.setInput(2, hou.node(r["garment"]).node("body_placeholder"))
    os.environ["NEWTON_PYTHON"] = "C:/nowhere/python.exe"
    print("no environment:", gs.start(shape), "| session", gs.session())
    del os.environ["NEWTON_PYTHON"]
    box = shape.parent().createNode("box"); shape.setInput(0, box); shape.setInput(1, None)
    print("not a garment:", gs.start(shape), "| session", gs.session())


def s8():
    r = chain(edgelen=0.014)
    shape = hou.node(r["shape"])
    print("gpu:", subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip())
    gs.start(shape)
    S = gs.session(shape); proc = S.proc
    shutil.copy(S.prefix + "_0.npz", HERE + "/zs_shape_5k.npz")
    print("%d points | ready %s after %.1f s" % (len(S.P), wait_ready(shape), S.ready or -1))
    run(shape, 30)
    n, sec, cook = run(shape, 200)
    P = P_of(shape)
    print("200 frames: %.1f frames/s received (solver step %.1f ms), node cook %.2f ms/frame | y %.3f..%.3f, edge max %.2f, inside the body %s" % (
        n / sec, int(S.client.hdr[2]) / 1000, cook / max(n, 1) * 1000, P[:, 1].min(), P[:, 1].max(), int(S.client.hdr[5]) / 1000, inside(P)))
    print("stop ->", gs.stop(), "| solver", wait_end(proc))


section("S1 chain with Garment Shape", s1)
section("S2 start", s2)
section("S3 grab and release", s3)
section("S4 stop keeps the shape", s4)
section("S5 save and load", s5)
section("S6 changed mesh", s6)
section("S7 cannot start", s7)
def s9():
    r = gt.make_chain(workspace=False, solver="vellum"); drape(r, 14)
    shape = hou.node(r["shape"])
    count = lambda: subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*garment_link*' } | Measure-Object).Count"], capture_output=True, text=True).stdout.strip()
    print("start ->", gs.start(shape), "| solver processes", count())
    print("stop at once ->", gs.stop(), "| session", gs.session(), "| solver processes", count())


section("S8 5.3k points", s8)
section("S9 stop while starting", s9)
gs.stop(keep=False)
