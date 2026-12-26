"""The solver process of garment_link.py driven the way Houdini drives it, without Houdini: start, sew, switch a seam
off and on, grab a seam point, rest (the solver sleeps), wake, replace the mesh, quit.
Input: zn_panels_*.npz (zn_export.py).  Run: <newton_env>/Scripts/python.exe zo_link.py"""
import os, subprocess, sys, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "houdini", "python3.13libs"))
import garment_link as gl

BODY = ((0.25, 0.25, 0.0), (0.19, 0.4, 0.11))


def gpu():
    return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()


def write_generation(prefix, gen, name, P=None):
    d = np.load(os.path.join(HERE, name))
    np.savez("%s_%d.npz" % (prefix, gen), vertices=d["vertices"] if P is None else P, indices=d["indices"], panel_verts=d["uv"],
             panel_indices=d["indices"], body_vertices=d["body_vertices"], body_indices=d["body_indices"], selfcollide=0)
    return d


def wait(prefix, gen, seconds=60.0):
    t0 = time.perf_counter()
    for _ in range(int(seconds / 0.05)):
        c = gl.attach(prefix, gen)
        if c is not None:
            return c, time.perf_counter() - t0
        time.sleep(0.05)
    raise RuntimeError("generation %d never came" % gen)


def watch(c, d, label, seconds, pairs=None, until_rest=False):
    """Follow the solver for `seconds` (or until it rests) and report."""
    pairs = d["pairs"] if pairs is None else pairs
    t0, f0, closed = time.perf_counter(), int(c.hdr[1]), None
    for _ in range(int(seconds / 0.005)):
        c.beat()
        if closed is None and int(c.hdr[7]) < 20 and int(c.hdr[1]) > f0:
            closed = (time.perf_counter() - t0, int(c.hdr[1]) - f0)
        if until_rest and int(c.hdr[8]):
            break
        c.read()                                            # as Houdini does on every frame; it also times control -> frame
        time.sleep(0.005)
    took = time.perf_counter() - t0
    P = c.read()
    gap = np.linalg.norm(P[pairs[:, 0]] - P[pairs[:, 1]], axis=1) if len(pairs) else np.zeros(1)
    c0, r = BODY
    inside = int((((P - c0) / r) ** 2).sum(1).__lt__(0.9).sum())
    print("%-46s %5.2f s, %3d frames (%.0f /s, step %.1f ms) | seams within 2 mm after %s | gap max %.4f m | edge max %.2f | inside body %d | y %.3f..%.3f | resting %d | gpu %s"
          % (label, took, int(c.hdr[1]) - f0, (int(c.hdr[1]) - f0) / took, int(c.hdr[2]) / 1000,
             "%.2f s (%d frames)" % closed if closed else "-", gap.max(), int(c.hdr[5]) / 1000, inside, P[:, 1].min(), P[:, 1].max(), int(c.hdr[8]), gpu()))
    return P


folder = os.path.join(tempfile.gettempdir(), "garment_zo_link")
os.makedirs(folder, exist_ok=True)
prefix = os.path.join(folder, "%d_%s" % (os.getpid(), time.strftime("%H%M%S"))).replace("\\", "/")
print("gpu", gpu())
ctl, tgt, sew = gl.control(prefix, create=True)
d = write_generation(prefix, 0, "zn_panels_1k.npz")
pairs, seam_of = d["pairs"], d["seam_of"]
gl.write_sew(sew, pairs, 0)
log = open(prefix + ".log", "w")
t0 = time.perf_counter()
proc = subprocess.Popen([sys.executable, gl.__file__, prefix], stdout=log, stderr=subprocess.STDOUT)
try:
    c, _ = wait(prefix, 0)
    print("solver ready after %.1f s: %d points" % (time.perf_counter() - t0, c.n))
    watch(c, d, "1. four seams from the flat panels", 3.0)
    P = watch(c, d, "   until the cloth rests", 20.0, until_rest=True)
    f = int(c.hdr[1]); time.sleep(1.0); c.beat()
    print("   resting: %d frames in the next second, gpu %s" % (int(c.hdr[1]) - f, gpu()))

    gl.write_sew(sew, pairs[seam_of != 0], 0)
    watch(c, d, "2. the right side seam removed", 2.0, pairs=pairs[seam_of != 0])
    P = c.read()
    side = pairs[seam_of == 0]
    print("   the open side: gap max %.4f m" % np.linalg.norm(P[side[:, 0]] - P[side[:, 1]], axis=1).max())
    gl.write_sew(sew, pairs, 0)
    watch(c, d, "   sewn again", 2.0)

    a = int(pairs[seam_of == 2][3][0])                      # a point of a shoulder seam
    P = c.read()
    near = np.where(np.linalg.norm(P - P[a], axis=1) < 0.03)[0].astype(np.int32)
    c.send(near, P[near] + np.array([0.0, 0.15, 0.1], dtype=np.float32))
    c.latency.clear()
    watch(c, d, "3. %d points at a shoulder seam pulled 18 cm" % len(near), 1.5)
    Q = c.read()
    print("   the grabbed points moved %.3f m; control -> frame latency median %.0f ms (%d samples)" % (
        np.linalg.norm(Q[near] - P[near], axis=1).mean(), 1000 * float(np.median(c.latency)) if c.latency else -1, len(c.latency)))
    c.send([], [])
    watch(c, d, "   released", 20.0, until_rest=True)

    Pold = c.read()
    d5 = write_generation(prefix, 1, "zn_panels_5k.npz")    # the mesh changes: 5.3k points, from the flat panels
    gl.write_sew(sew, d5["pairs"], 1)
    gl.write_generation(ctl, 1)
    t0 = time.perf_counter()
    c5, _ = wait(prefix, 1)
    print("4. mesh replaced: generation 1 with %d points ready after %.2f s; old generation's state %d" % (c5.n, time.perf_counter() - t0, int(c.hdr[6])))
    watch(c5, d5, "   5.3k points from the flat panels", 3.0)
    watch(c5, d5, "   until the cloth rests", 30.0, until_rest=True)
    d1 = write_generation(prefix, 2, "zn_panels_1k.npz", P=Pold)   # and back, starting from the shape the 1k garment had
    gl.write_sew(sew, pairs, 2)
    gl.write_generation(ctl, 2)
    t0 = time.perf_counter()
    c2, _ = wait(prefix, 2)
    print("5. generation 2 (1.2k points, starting from its earlier shape) ready after %.2f s" % (time.perf_counter() - t0))
    watch(c2, d1, "   from the earlier shape", 20.0, until_rest=True)
    c2.send([], [], quit=True)
    for _ in range(100):
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    print("quit: process ended %s" % ("yes" if proc.poll() is not None else "NO"))
finally:
    if proc.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    log.close()
    lines = open(prefix + ".log").read().splitlines()
    print("solver log: %d lines, %d with 'overflow', %d with 'Error' or 'Traceback'" % (
        len(lines), sum("overflow" in s for s in lines), sum("Error" in s or "Traceback" in s for s in lines)))
    for s in [s for s in lines if not s.startswith(("Module", "    Module", "   ", "Warp")) and "precompute" not in s][-14:]:
        print("   |", s[:230])
print("gpu", gpu())
