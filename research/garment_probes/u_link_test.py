"""Probe U, headless round trip (runs in the Newton environment; no Houdini).

Starts u_newton_server.py as a child with a frame limit, plays Houdini's part through u_link.Client, and checks:
point count, every frame read whole (checksum), grabbed points reach the target, they come back when released,
control-to-frame latency, and that the solver ends by itself.
Run: <newton_env>/Scripts/python.exe u_link_test.py <prefix> [tag]"""
import os, subprocess, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import u_link

prefix, tag = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "m135")
FRAMES = 260
child = subprocess.Popen([sys.executable, os.path.join(HERE, "u_newton_server.py"), prefix, "--tag", tag, "--frames", str(FRAMES), "--idle", "10"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
d = np.load(os.path.join(HERE, "newton_%s.npz" % tag))
g = d["grab"]
L = u_link.Client(prefix, wait=120.0)
assert L.n == len(d["vertices"]), (L.n, len(d["vertices"]))

seen, bad, frames, log = 0, 0, 0, []
P0 = target = None
t0 = time.perf_counter()
while child.poll() is None and time.perf_counter() - t0 < 180:
    L.beat()
    if int(L.hdr[1]) == seen:
        time.sleep(0.0005); continue
    r = L.read()
    if r is None:
        continue
    h, P = r
    seen = int(h[1]); frames += 1
    bad += int(np.frombuffer(P.tobytes(), dtype=np.uint32).sum() & 0x7FFFFFFF) != int(h[7])
    if seen >= 30 and P0 is None:                           # grab the hem and ask for 0.25 m forward
        P0 = P.copy(); target = P0[g] + np.array([0, 0, 0.25], dtype=np.float32)
        L.send(g, target)
    if P0 is not None and seen in (60, 120, FRAMES - 1):
        log.append((seen, float(np.abs(P[g] - target).max()), float((P[g, 2] - P0[g, 2]).mean()), h[5] / 1000.0, float(P[:, 1].min()), float(P[:, 1].max())))
    if seen == 120:
        L.send([], [])                                      # release
out = child.communicate(timeout=30)[0]
wall = time.perf_counter() - t0

print("\n".join(l for l in out.splitlines() if l.startswith("solver")))
print("%s: %d points | client saw %d of %d frames in %.1f s | checksum mismatches %d | repeated reads %d" % (tag, L.n, frames, seen, wall, bad, L.torn))
for f, err, dz, edge, y0, y1 in log:
    print("  frame %3d: grabbed points %.4f m from the target, mean dz %.3f, edge max %.2f, garment y %.3f..%.3f" % (f, err, dz, edge, y0, y1))
print("  control -> first frame that used it: %s ms" % ", ".join("%.1f" % (x * 1000) for x in L.latency))
assert bad == 0, "torn frame"
assert log[0][1] < 1e-3 and log[1][1] < 1e-3, "grabbed points did not reach the target"
assert log[2][2] < 0.15, "points did not come back after release"
assert child.returncode == 0 and int(L.hdr[6]) == 2, "solver did not end cleanly"
print("OK")
