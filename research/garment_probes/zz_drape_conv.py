"""Probe ZZ (hython with the repo package): how many frames does a re-drape need?
Per frame: cook time, largest seam gap, largest point move since the previous frame, welded points.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zz_drape_conv.py"""
import hou, time, subprocess
import numpy as np
import garment_tools as gt
import y_tshirt

print("gpu before:", subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip())


def log(name, dr, flat_node, frames=90):
    flat = flat_node.geometry()
    ns = flat.attribValue("numseams")
    names = [(flat.attribValue("seam%d_a" % i), flat.attribValue("seam%d_b" % i)) for i in range(ns)]
    prev, rows, t_all = None, [], time.time()
    for f in range(1, frames + 1):
        t0 = time.time(); hou.setFrame(f); dr.cook(); dt = time.time() - t0
        geo = dr.geometry(0)
        P = np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3)
        gap = 0.0
        for a, b in names:
            A = [p.number() for p in geo.findPointGroup(a).points()]; B = [p.number() for p in geo.findPointGroup(b).points()]
            gap = max(gap, float(np.linalg.norm(P[A] - P[B], axis=1).max()))
        move = float(np.linalg.norm(P - prev, axis=1).max()) if prev is not None and len(prev) == len(P) else -1
        welded = sum(1 for w in geo.pointIntAttribValues("weld") if w >= 0) if geo.findPointAttrib("weld") else 0
        rows.append((f, dt, gap, move, welded, float(P[:, 1].min()), float(P[:, 1].max())))
        prev = P
    print("\n=== %s: %d points, %d seams, %.1f s for %d frames (%.2f s/frame)" % (name, len(prev), ns, time.time() - t_all, frames, (time.time() - t_all) / frames))
    print("frame: gap m / move m / welded / y range")
    for r in rows:
        if r[0] <= 3 or r[0] % 5 == 0:
            print("  %3d: %.4f / %.4f / %3d / %.3f..%.3f  (%.2f s)" % (r[0], r[2], r[3], r[4], r[5], r[6], r[1]))
    closed = next((r[0] for r in rows if r[2] < 1e-4), None)
    for tol in (0.002, 0.001, 0.0005):
        still = next((r[0] for r in rows if closed and r[0] >= closed and 0 <= r[3] < tol), None)
        print("seams closed at frame %s; first frame after that with max move < %.1f mm: %s" % (closed, tol * 1000, still))
    last = rows[-1]
    for f in (30, 40, 50, 60):
        r = rows[f - 1]
        print("  stopping at %d instead of %d: y range differs by %.4f / %.4f m" % (f, frames, r[5] - last[5], r[6] - last[6]))


dr = hou.node("/obj").createNode("geo", "probe")  # parm names once
d = dr.createNode("vellumdrape")
print("drape parms:", {p.name(): p.eval() for p in d.parms() if any(k in p.name() for k in ("weld", "substep", "iter", "startframe", "selfcoll", "delay", "timescale"))})
dr.destroy()

r = gt.make_chain(workspace=False, solver="vellum")
log("starter 2 panels", hou.node(r["drape"]), hou.node(r["mesh"]))
obj, sew, mesh, cloth, drp, post = y_tshirt.build("tshirt_conv")
log("T-shirt 4 panels", drp, mesh)
r = gt.make_chain(workspace=False, solver="vellum")
hou.node(r["sew"]).parm("edgelen").set(0.014)
log("starter at edge length 0.014", hou.node(r["drape"]), hou.node(r["mesh"]), frames=70)
print("gpu after:", subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip())
