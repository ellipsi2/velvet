"""Probe U: the solver process of the Houdini <-> Newton link (runs in the separate Newton environment).

Simulates the garment of newton_<tag>.npz with Newton's Style3D solver and shares every frame through the files of
u_link.py.  Points named in the control file become kinematic and follow their targets, at most MAXSTEP per frame.
The process ends by itself: on a quit request, when the heartbeat written by Houdini stops for --idle seconds, after
--seconds of wall time, or after --frames frames.
Run: <newton_env>/Scripts/python.exe u_newton_server.py <prefix> [--tag m135] [--idle 25] [--seconds 900] [--frames 0]"""
import argparse, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import u_link

ap = argparse.ArgumentParser()
ap.add_argument("prefix")
ap.add_argument("--tag", default="m135")
ap.add_argument("--idle", type=float, default=25.0)
ap.add_argument("--seconds", type=float, default=900.0)
ap.add_argument("--frames", type=int, default=0)
ap.add_argument("--mu", type=float, default=0.45)
a = ap.parse_args()

import warp as wp
import newton
from newton.solvers import style3d

wp.config.quiet = True
wp.init()
HERE = os.path.dirname(os.path.abspath(__file__))
FPS, SUB = 60, 10
MAXSTEP = 0.015                                             # metres a grabbed point may move per frame
ACTIVE = int(newton.ParticleFlags.ACTIVE)

d = np.load(os.path.join(HERE, "newton_%s.npz" % a.tag))
uv, uvidx, tris = d["panel_verts"], d["panel_indices"].copy(), d["indices"].copy()
t = uv[uvidx]
neg = ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])) < 0
tris[neg] = tris[neg][:, [0, 2, 1]]; uvidx[neg] = uvidx[neg][:, [0, 2, 1]]       # counter-clockwise in pattern space
rest = np.linalg.norm(uv[uvidx] - uv[np.roll(uvidx, 1, axis=1)], axis=2)

b = newton.ModelBuilder(up_axis=newton.Axis.Y)
newton.solvers.SolverStyle3D.register_custom_attributes(b)
style3d.add_cloth_mesh(
    b, pos=wp.vec3(0, 0, 0), rot=wp.quat_identity(), vel=wp.vec3(0, 0, 0),
    panel_verts=uv.tolist(), panel_indices=uvidx.reshape(-1).tolist(),
    vertices=d["vertices"].tolist(), indices=tris.reshape(-1).tolist(),
    density=0.3, scale=1.0, particle_radius=5.0e-3,
    tri_aniso_ke=wp.vec3(1.0e2, 1.0e2, 1.0e1), edge_aniso_ke=wp.vec3(2.0e-5, 1.0e-5, 5.0e-6))
b.add_shape_mesh(body=b.add_body(), xform=wp.transform(p=wp.vec3(0, 0, 0), q=wp.quat_identity()),
                 mesh=newton.Mesh(d["body_vertices"], d["body_indices"].reshape(-1)))
model = b.finalize()
model.soft_contact_ke, model.soft_contact_kd, model.soft_contact_mu = 1.0e1, 1.0e-5, a.mu
model.shape_material_mu.fill_(a.mu)
model.set_gravity((0.0, -9.81, 0.0))
solver = newton.solvers.SolverStyle3D(model=model, config=newton.solvers.SolverStyle3D.Config(iterations=4))
s0, s1 = model.state(), model.state()
control = model.control()
pipe = newton.CollisionPipeline(model)
contacts = pipe.contacts()
with wp.ScopedCapture() as cap:
    pipe.collide(s0, contacts)
    for _ in range(SUB):
        s0.clear_forces()
        solver.step(s0, s1, control, contacts, 1.0 / FPS / SUB)
        (s0, s1) = (s1, s0)
flags0 = model.particle_flags.numpy().copy()
n = model.particle_count

hdr, pos, ctl, tgt = u_link.create(a.prefix, n)
print("solver ready: %s, %d points, device %s, files %s.*" % (a.tag, n, wp.get_device(), a.prefix), flush=True)

P = s0.particle_q.numpy()
grab = np.zeros(0, dtype=np.int32)
pins = np.zeros((0, 3), dtype=np.float32)
t_start = time.time(); beat, beat_time = -1, time.time()
frame, cseq, times, why = 0, 0, [], "frame limit"
head = np.zeros(8, dtype=np.int32)
while not a.frames or frame < a.frames:
    c, _ = u_link.stable(ctl, lambda: (ctl[:8].copy(), ctl[8:8 + int(ctl[2])].copy(), tgt[:int(ctl[2])].copy()))
    now = time.time()
    if c is not None:
        head, idx, target = c
        if head[1] != beat:
            beat, beat_time = int(head[1]), now
        if head[3]:
            why = "quit request"; break
        if not np.array_equal(idx, grab):                   # the grabbed set changed: make it kinematic, free the rest
            fl = flags0.copy(); fl[idx] &= ~ACTIVE
            model.particle_flags.assign(fl)
            grab, pins = idx, P[idx].copy()
        cseq = int(head[0])
    if now - beat_time > a.idle:
        why = "no heartbeat for %.0f s" % a.idle; break
    if now - t_start > a.seconds:
        why = "time limit %.0f s" % a.seconds; break
    if head[4]:                                             # paused: leave the GPU alone, keep listening
        time.sleep(0.005); continue
    t0 = time.perf_counter()
    if len(grab):
        step = target - pins
        dist = np.linalg.norm(step, axis=1, keepdims=True)
        pins = pins + step * np.minimum(1.0, MAXSTEP / np.maximum(dist, 1e-9))
        P[grab] = pins
        s0.particle_q.assign(P); s1.particle_q.assign(P)
    wp.capture_launch(cap.graph)
    P = s0.particle_q.numpy()
    ms = (time.perf_counter() - t0) * 1000
    edge = np.linalg.norm(P[tris] - P[np.roll(tris, 1, axis=1)], axis=2) / np.maximum(rest, 1e-9)
    frame += 1
    hdr[0] += 1
    pos[:] = P
    hdr[1], hdr[2], hdr[3], hdr[5], hdr[6] = frame, int(ms * 1000), cseq, int(edge.max() * 1000), 1
    hdr[7] = int(np.frombuffer(P.tobytes(), dtype=np.uint32).sum() & 0x7FFFFFFF)       # checksum of this frame's positions
    hdr[0] += 1
    times.append(ms)
    if head[5]:                                             # throttle: idle this many milliseconds after every frame
        time.sleep(head[5] / 1000.0)
    if frame % 300 == 0:
        print("frame %d, last 300 frames %.1f ms median, %d grabbed, edge max %.2f, y %.3f..%.3f" % (
            frame, float(np.median(times[-300:])), len(grab), edge.max(), P[:, 1].min(), P[:, 1].max()), flush=True)

hdr[6] = 2
wall = time.time() - t_start
print("solver ended (%s): %d frames in %.1f s wall = %.1f frames/s, step median %.1f ms" % (
    why, frame, wall, frame / max(wall, 1e-9), float(np.median(times)) if times else 0.0), flush=True)
