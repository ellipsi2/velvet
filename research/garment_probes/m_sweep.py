"""Probe M: wall-clock cost structure of the native solvers, and why the garment "falls".

M1 Vellum Brush step time against iterations and substeps (wall clock, 3 repeats)
M2 per-step log while the garment fails at low substeps: stretch or penetration?
M3 Vellum Brush at 5 substeps with fewer iterations: does it hold?
M4 Vellum Solver SOP in Minimal mode with a VDB Collider on the frozen, welded drape
Run: hython m_sweep.py [edgelen]     default 0.0135 (about 5.6k points).  HOUDINI_OCL_DEVICETYPE=CPU to compare devices."""
import hou, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
exec(open(HERE + "/i_gui_build.py", encoding="utf-8").read())
EL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0135
tag = "m%d" % round(EL * 10000)
try:
    dev = hou.hscriptExpression('ocldeviceinfo("name")')
except Exception as e:
    dev = "? (%s)" % str(e)[:60]
print("OpenCL device in use:", dev, "| HOUDINI_OCL_DEVICETYPE =", os.environ.get("HOUDINI_OCL_DEVICETYPE"))

r = build(edgelen=EL)
sim = hou.node(r["garment"]); dr = sim.node("drape"); om = sim.node("from_pattern").geometry()
t0 = time.time()
for f in range(1, 41):
    hou.setFrame(f); dr.cook()
print("points %d, drape 40 frames %.1f s" % (r["points"], time.time() - t0))
dr.geometry(0).saveToFile("%s/%s_cloth.bgeo.sc" % (HERE, tag)); dr.geometry(1).saveToFile("%s/%s_con.bgeo.sc" % (HERE, tag))
fg = sim.createNode("file", "frozen_cloth"); fg.parm("file").set("%s/%s_cloth.bgeo.sc" % (HERE, tag))
fc = sim.createNode("file", "frozen_constraints"); fc.parm("file").set("%s/%s_con.bgeo.sc" % (HERE, tag))
body = sim.node("body")

cg = fc.geometry()
ea, eb, rl = [], [], []
for p in cg.prims():
    if p.attribValue("type") == "distance" and p.attribValue("restlength") > 0:
        v = p.vertices(); ea.append(v[0].point().number()); eb.append(v[1].point().number()); rl.append(p.attribValue("restlength"))
ea, eb, rl = np.array(ea), np.array(eb), np.array(rl)
Cc, Rr = np.array([0.25, 0.25, 0.0]), np.array([0.19, 0.4, 0.11])
seams = [(np.array([p.number() for p in fg.geometry().findPointGroup(om.attribValue("seam%d_a" % i)).points()]),
          np.array([p.number() for p in fg.geometry().findPointGroup(om.attribValue("seam%d_b" % i)).points()])) for i in range(om.attribValue("numseams"))]


def metrics(geo):
    P = np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3)
    ratio = np.linalg.norm(P[ea] - P[eb], axis=1) / rl
    inside = int((np.linalg.norm((P - Cc) / Rr, axis=1) < 0.97).sum())
    gap = max(float(np.linalg.norm(P[a] - P[b], axis=1).max()) for a, b in seams)
    return {"ymin": round(float(P[:, 1].min()), 3), "ymax": round(float(P[:, 1].max()), 3), "edge_mean": round(float(ratio.mean()), 3),
            "edge_max": round(float(ratio.max()), 3), "inside": inside, "seam_gap": round(gap, 5)}


def new_brush(coll="volume", selfc=0, substeps=5, niter=20):
    br = sim.createNode("vellumbrush")
    br.setInput(0, fg); br.setInput(1, fc); br.setInput(2, body)
    br.parm("simmode").set("settle"); br.parm("omitdynamics").set(0)
    br.parm("enablecollisions").set(coll); br.parm("doselfcollisions").set(selfc)
    br.parm("passes_settle").set(substeps); br.parm("niter_settle").set(niter)
    return br


def tick(br, n=1):
    for _ in range(n):
        br.parm("simframe").set(br.parm("simframe").eval() + 1); br.cook(force=True)


print("start:", metrics(fg.geometry()))

print("\n=== M1 brush step time (ms), Dense Volume, self collisions off; median of 3 x 8 steps")
print("%9s %s" % ("substeps", "".join("  niter=%-3d" % n for n in (5, 10, 20, 40))))
grid = {}
for sub in (1, 2, 5):
    row = []
    for ni in (5, 10, 20, 40):
        br = new_brush("volume", 0, sub, ni); tick(br, 3)
        reps = []
        for _ in range(3):
            t0 = time.time(); tick(br, 8); reps.append((time.time() - t0) / 8)
        grid[(sub, ni)] = sorted(reps)[1] * 1000; row.append("%9.1f " % grid[(sub, ni)])
        br.destroy()
    print("%9d %s" % (sub, "".join(row)))
per_iter = (grid[(1, 40)] - grid[(1, 5)]) / 35
per_sub_fixed = grid[(1, 5)] - 5 * per_iter
print("slopes: %.2f ms per constraint iteration, %.1f ms per substep besides iterations; 5 substeps x 20 iter predicted %.0f ms, measured %.0f ms" % (
    per_iter, per_sub_fixed, 5 * (per_sub_fixed + 20 * per_iter), grid[(5, 20)]))

print("\n=== M2 per-step log, Dense Volume, self off, 1 substep, 20 iterations (the setting that 'fell')")
br = new_brush("volume", 0, 1, 20)
for step in range(0, 61):
    if step in (0, 1, 2, 3, 5, 8, 12, 16, 20, 30, 40, 60):
        print("  step %3d  %s" % (step, metrics(br.geometry(0))))
    tick(br)
br.destroy()

print("\n=== M3 hold test after 60 steps: 5 substeps with fewer iterations, and 2 substeps with more")
for coll, sub, ni in (("volume", 5, 5), ("volume", 5, 10), ("volume", 5, 20), ("volume", 2, 40), ("volume", 1, 100), ("polygon", 5, 10)):
    br = new_brush(coll, 0, sub, ni); tick(br, 3)
    t0 = time.time(); tick(br, 57); dt = (time.time() - t0) / 57
    print("  %-8s substeps %d niter %-3d  %6.1f ms/step  %s  errors %s" % (coll, sub, ni, dt * 1000, metrics(br.geometry(0)), br.errors()))
    br.destroy()

if os.environ.get("SKIP_M4"):
    sys.exit(0)
print("\n=== M4 Vellum Solver SOP, Minimal mode, VDB Collider, input = frozen welded drape")
try:
    vdb = sim.createNode("vdbcollider", "body_vdb"); vdb.setInput(0, body)
    print("  vdbcollider errors", vdb.errors(), "prims", [p.type().name() for p in vdb.geometry().prims()][:4])
    for mode, sub in (("minimal", None), ("minimal", 5), ("full", None)):
        vs = sim.createNode("vellumsolver")
        vs.setInput(0, fg); vs.setInput(1, fc); vs.setInput(2, vdb if mode == "minimal" else body)
        vs.parm("solvermode").set(mode)
        if sub: vs.parm("substeps").set(sub)
        if mode == "full": vs.parm("doselfcollisions").set(0)
        info = {n: vs.parm(n).eval() for n in ("substeps", "niter", "smoothiter", "collisionsiter", "postcollisioniter", "doselfcollisions")}
        try:
            for f in range(1, 5):
                hou.setFrame(f); vs.cook()
            t0 = time.time()
            for f in range(5, 45):
                hou.setFrame(f); vs.cook()
            dt = (time.time() - t0) / 40
            print("  %-7s %s  %6.1f ms/frame  %s  errors %s" % (mode, info, dt * 1000, metrics(vs.geometry(0)), vs.errors()))
        except Exception as e:
            print("  %-7s %s  FAILED: %s | %s" % (mode, info, str(e).strip().splitlines()[-1][:100], vs.errors()))
        vs.destroy()
except Exception as e:
    print("  M4 failed:", e)
