"""Probe ZS-contact (Newton environment, no Houdini): how far the garment sinks into the body for several contact
stiffnesses (--ke of garment_link.py).  Uses the solver input that zs_shape.py saved (zs_shape_1k.npz, zs_shape_5k.npz).
Run: <newton_env>/Scripts/python.exe zs_contact.py zs_shape_1k.npz 10 100 1000"""
import os, shutil, subprocess, sys, tempfile, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "houdini", "python3.13libs"))
import garment_link as gl

R = np.array([0.19, 0.4, 0.11])
FRAMES = 300


def inside(P):
    d = P - np.array([0.25, 0.25, 0.0])
    q = np.sqrt(((d / R) ** 2).sum(axis=1))
    depth = (1.0 - q) * q / np.maximum(np.linalg.norm(d / R ** 2, axis=1), 1e-9)
    return "%3d deeper than 1 mm, deepest %4.1f mm" % (int((depth > 0.001).sum()), max(0.0, float(depth.max())) * 1000)


npz, tmp = sys.argv[1], tempfile.mkdtemp()
print("gpu:", subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip())
print("%s: %d points, drape: %s" % (npz, len(np.load(npz)["vertices"]), inside(np.load(npz)["vertices"])))
for ke in sys.argv[2:]:
    prefix = os.path.join(tmp, "ke" + ke)
    shutil.copy(npz, prefix + ".npz")
    proc = subprocess.Popen([sys.executable, gl.__file__, prefix, "--ke", ke, "--idle", "10"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c, shots = None, {}
    for _ in range(60000):                                  # at most 150 s
        if proc.poll() is not None:
            break
        c = c or gl.attach(prefix)
        if c is None:
            time.sleep(0.05); continue
        c.beat()
        f = int(c.hdr[1])
        for k in (FRAMES - 60, FRAMES):                     # the first frame at or after k
            if f >= k and k not in shots:
                shots[k] = (c.read(), int(c.hdr[5]) / 1000, int(c.hdr[2]) / 1000)
        if f >= FRAMES:
            c.send([], [], quit=True); break
        time.sleep(0.0025)
    try:
        out = proc.communicate(timeout=60)[0]
    except subprocess.TimeoutExpired:
        proc.kill(); out = "killed"
    if FRAMES not in shots:
        print("ke %s: no result | %s" % (ke, out.strip().splitlines()[-1:])); continue
    P, edge, ms = shots[FRAMES]
    print("ke %6s: frame %d %s | y %.3f..%.3f | edge max %.2f | moved in the last 60 frames max %.4f m | step %.1f ms" % (
        ke, FRAMES, inside(P), P[:, 1].min(), P[:, 1].max(), edge, np.linalg.norm(P - shots[FRAMES - 60][0], axis=1).max(), ms))
