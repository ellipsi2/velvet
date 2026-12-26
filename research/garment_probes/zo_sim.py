"""Garment Sim headless: the chain of make_chain() (solver="newton"), its cloth solver session, and what the node does
when the seams, the mesh and the pattern change while the solver runs.  The timer of the GUI is replaced by calling
garment_shape._tick() and cooking the garment's output, as a viewer would.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zo_sim.py"""
import os, subprocess, time
import numpy as np
import hou
import garment_tools as gt
import garment_shape as gs
import garment_pattern as gp

HERE = os.path.dirname(os.path.abspath(__file__))
BODY = ((0.25, 0.25, 0.0), (0.19, 0.4, 0.11))


def gpu():
    return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()


def P_of(node):
    return np.frombuffer(node.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)


def state(out, sim):
    """Numbers of the garment the node shows now."""
    g = out.geometry()
    P = P_of(out)
    info = gs._gather(sim.node("from_solver").geometry(), sim.node("body_triangles").geometry(), sim)
    pairs = info["pairs"]
    gap = np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1) if len(pairs) else np.zeros(1)
    uv, tris = info["uv"], info["tris"]
    rest = np.linalg.norm(uv[tris] - uv[np.roll(tris, 1, axis=1)], axis=2)
    edge = np.linalg.norm(P[tris] - P[np.roll(tris, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)
    c, r = BODY
    return "%d points, %d seam pairs, gap max %.4f m | edge max %.2f | inside body %d | y %.3f..%.3f | warnings %s" % (
        len(P), len(pairs), gap.max(), edge.max(), int((((P - c) / r) ** 2).sum(1).__lt__(0.9).sum()), P[:, 1].min(), P[:, 1].max(),
        [w[:60] for w in sim.warnings()] or "-")


def run(out, sim, label, seconds=4.0, until="rest"):
    """Tick and cook for a while, as the GUI does.  until: "rest" (the solver sleeps), "frames" (just the time)."""
    t0, cooks, slow = time.perf_counter(), 0, 0.0
    S = gs.session(sim)
    f0, g0, closed, attached = S.seen, S.gen, None, None
    for _ in range(int(seconds / 0.004)):
        gs._tick()
        S = gs.session(sim)
        if S is None:
            print("   session ended:", said[-1] if said else "")
            break
        t1 = time.perf_counter()
        out.cook()
        slow = max(slow, time.perf_counter() - t1); cooks += 1
        if S.client is not None:
            if attached is None:
                attached = time.perf_counter() - t0
            if closed is None and int(S.client.hdr[7]) < 20 and int(S.client.hdr[1]) > 3:
                closed = time.perf_counter() - t0
            if until == "rest" and S.resting and (S.seen != f0 or S.gen != g0):
                break
        time.sleep(0.004)
    took = time.perf_counter() - t0
    S = gs.session(sim)
    print("%-52s %5.2f s | solver frame after %s, seams within 2 mm after %s | generation %d, seams sent %d times | slowest cook %.0f ms | resting %s | %s | gpu %s" % (
        label, took, "%.2f s" % attached if attached is not None else "-", "%.2f s" % closed if closed is not None else "-",
        S.gen if S else -1, S.sews if S else -1, slow * 1000, S.resting if S else "-", state(out, sim), gpu()))


said = []                                                  # what the node would flash in the viewers
gs._say = lambda node, short, detail=None, warn=False: said.append("%s | %s" % (short, detail)) or (detail or short)
print("gpu", gpu())
r = gt.make_chain(workspace=False)
sim, out, sew, pat = hou.node(r["shape"]), hou.node(r["out"]), hou.node(r["sew"]), hou.node(r["pattern"] + "/garment_pattern")
print("garment nodes", [n.name() + ":" + n.type().name() for n in hou.node(r["garment"]).children()])

t0 = time.perf_counter(); out.cook(); print("first cook of the garment object %.2f s |" % (time.perf_counter() - t0), state(out, sim))
ref = np.load(os.path.join(HERE, "zn_panels_1k.npz"))
info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
print("seam pairs as the Vellum route exported them: %s | flat panels equal: %s" % (
    np.array_equal(info["pairs"], ref["pairs"]), np.allclose(info["P"], ref["vertices"], atol=1e-5)))

print("\n-- 1. start")
t0 = time.perf_counter()
print("start ->", gs.start(sim))
run(out, sim, "four seams from the flat panels", 60.0)
S = gs.session(sim)
print("   ready after %.1f s | kept shape in the node: %s" % (S.ready, sim.parm("shape_kept").evalAsGeometry() is not None))

print("\n-- 2. seams change while the solver runs (no new model)")
sew.parm("seams").removeMultiParmInstance(0)
run(out, sim, "the right side seam deleted", 6.0)
n = sew.parm("seams").eval() + 1
sew.parm("seams").set(n); sew.parm("edgea%d" % n).set(2); sew.parm("edgeb%d" % n).set(8)
run(out, sim, "sewn again", 6.0)

print("\n-- 3. the mesh changes while the solver runs (the solver replaces its model)")
before = P_of(out).copy()
sew.parm("edgelen").set(0.014)
t0 = time.perf_counter(); hou.node(r["mesh"]).cook(); tm = time.perf_counter() - t0
t0 = time.perf_counter(); out.cook(); t1 = time.perf_counter() - t0
print("   Garment Mesh %.0f ms, then the garment object's cook that noticed it %.0f ms | the new mesh on the old shape: %s" % (tm * 1000, t1 * 1000, state(out, sim)))
run(out, sim, "Edge Length 0.014", 30.0)
panels, nextid = gp.load(pat)
[p for p in panels[0]["pts"] if p[3] == 1][0][1] = -0.1    # front hem, left corner 10 cm down
gp.store(pat, panels, nextid)
t0 = time.perf_counter(); hou.node(r["mesh"]).cook(); tm = time.perf_counter() - t0
t0 = time.perf_counter(); out.cook(); t1 = time.perf_counter() - t0
print("   Garment Mesh %.0f ms, then the garment object's cook that noticed it %.0f ms | the new mesh on the old shape: %s" % (tm * 1000, t1 * 1000, state(out, sim)))
run(out, sim, "a hem corner moved 10 cm down", 30.0)
sew.parm("edgelen").set(0.03)
t0 = time.perf_counter(); hou.node(r["mesh"]).cook(); tm = time.perf_counter() - t0
t0 = time.perf_counter(); out.cook(); t1 = time.perf_counter() - t0
print("   Garment Mesh %.0f ms, then the garment object's cook that noticed it %.0f ms | the new mesh on the old shape: %s" % (tm * 1000, t1 * 1000, state(out, sim)))
run(out, sim, "Edge Length 0.03 again", 30.0)
S = gs.session(sim)
print("   models built after a change: %s s" % " ".join("%.2f" % b for b in S.builds[1:]))

print("\n-- 4. drag: the points near a shoulder seam pulled up and forward")
P = P_of(out)
pairs = gs._gather(sim.node("from_solver").geometry(), sim.node("body_triangles").geometry(), sim)["pairs"]
near = np.where(np.linalg.norm(P - P[pairs[-3][0]], axis=1) < 0.03)[0].astype(np.int32)
S.client.send(near, P[near] + np.array([0.0, 0.15, 0.1], dtype=np.float32)); S.ngrab = len(near)
run(out, sim, "%d points grabbed" % len(near), 1.5, until="frames")
print("   moved %.3f m" % np.linalg.norm(P_of(out)[near] - P[near], axis=1).mean())
S.client.send([], []); S.ngrab = 0
run(out, sim, "released", 30.0)
print(gs.report())

print("\n-- 4b. Cloth Against Cloth toggled and the body changed while the solver runs")
sim.parm("selfcollide").set(1)
run(out, sim, "Cloth Against Cloth on", 30.0)
sim.parm("selfcollide").set(0)
run(out, sim, "Cloth Against Cloth off", 30.0)
body = hou.node(r["garment"] + "/body_placeholder")
body.parmTuple("rad").set((0.21, 0.4, 0.13))
run(out, sim, "the body 2 cm wider on each side", 30.0)
body.parmTuple("rad").set((0.19, 0.4, 0.11))
run(out, sim, "the body as before", 30.0)

print("\n-- 5. stop keeps the shape; without a solver the node shows it")
last = P_of(out).copy()
print("stop ->", gs.stop())
out.cook()
print("   after stop: max difference to the last frame %.5f m | %s" % (np.abs(P_of(out) - last).max(), state(out, sim)))
path = os.path.join(HERE, "zo_sim_test.hiplc").replace(os.sep, "/")
hou.hipFile.save(path)
hou.hipFile.clear(suppress_save_prompt=True)
hou.hipFile.load(path, suppress_save_prompt=True)
sim, out, sew, pat = hou.node(r["shape"]), hou.node(r["out"]), hou.node(r["sew"]), hou.node(r["pattern"] + "/garment_pattern")
out.cook()
print("   saved, scene cleared, loaded: max difference to the last frame %.5f m | %s" % (np.abs(P_of(out) - last).max(), state(out, sim)))
os.remove(path)
sew.parm("edgelen").set(0.02)
out.cook()
print("   Edge Length 0.02 without a solver: %s" % state(out, sim))

print("\n-- 6. start again (from the kept shape), then from the flat panels")
gs.start(sim)
run(out, sim, "started again at Edge Length 0.02", 60.0)
gs.start(sim, flat=True)
run(out, sim, "Simulate from Flat Panels", 30.0)
S = gs.session(sim)
proc = S.proc
print("stop ->", gs.stop())
for _ in range(200):
    if proc.poll() is not None:
        break
    time.sleep(0.05)
print("solver process ended:", proc.poll() is not None)
log = open(S.prefix + ".log").read().splitlines()
print("solver log: %d lines, %d with 'overflow', %d with 'Error' or 'Traceback'" % (len(log), sum("overflow" in s for s in log), sum("Error" in s or "Traceback" in s for s in log)))
for s in [s for s in log if s.startswith(("solver", "generation"))][-12:]:
    print("   |", s[:220])
print("gpu", gpu())
