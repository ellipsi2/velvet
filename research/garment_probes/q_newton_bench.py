"""Probe Q (part 2, runs in the separate Newton environment, NOT in Houdini's Python).

Newton's Style3D cloth solver on the garment exported by q_export.py: step time, does the garment stay on the body,
pull test.  Simulated time per frame is 1/60 s, the same as one Vellum Brush Settle step (time scale 0.4 at 24 fps).
Run: <newton_env>/Scripts/python.exe q_newton_bench.py [m300 m135 m68]"""
import os, sys, time
import numpy as np
import warp as wp
import newton
from newton.solvers import style3d

HERE = os.path.dirname(os.path.abspath(__file__))
wp.config.quiet = True
wp.init()
dev = wp.get_device()
print("newton", newton.__version__, "| warp", wp.__version__, "| device", dev, getattr(dev, "name", ""), "| python", sys.version.split()[0])
C, R = np.array([0.25, 0.25, 0.0]), np.array([0.19, 0.4, 0.11])
FPS, SUB = 60, 10


class Scene:
    def __init__(self, tag, iterations=4, collision=True, pinned=(), contact_ke=1.0e1):
        d = np.load(os.path.join(HERE, "newton_%s.npz" % tag))
        self.tris, self.puv, self.pidx = d["indices"], d["panel_verts"], d["panel_indices"]
        uv = self.puv[self.pidx]                           # make every panel triangle counter-clockwise in pattern space
        area = (uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 2, 0] - uv[:, 0, 0]) * (uv[:, 1, 1] - uv[:, 0, 1])
        neg = area < 0
        self.tris = self.tris.copy(); self.pidx = self.pidx.copy()
        self.tris[neg] = self.tris[neg][:, [0, 2, 1]]; self.pidx[neg] = self.pidx[neg][:, [0, 2, 1]]
        self.flipped = int(neg.sum())
        self.grab = d["grab"]
        b = newton.ModelBuilder(up_axis=newton.Axis.Y)
        newton.solvers.SolverStyle3D.register_custom_attributes(b)
        style3d.add_cloth_mesh(
            b, pos=wp.vec3(0, 0, 0), rot=wp.quat_identity(), vel=wp.vec3(0, 0, 0),
            panel_verts=self.puv.tolist(), panel_indices=self.pidx.reshape(-1).tolist(),      # flat index lists, 3 per face
            vertices=d["vertices"].tolist(), indices=self.tris.reshape(-1).tolist(),
            density=0.3, scale=1.0, particle_radius=5.0e-3,
            tri_aniso_ke=wp.vec3(1.0e2, 1.0e2, 1.0e1), edge_aniso_ke=wp.vec3(2.0e-5, 1.0e-5, 5.0e-6))
        b.add_shape_mesh(body=b.add_body(), xform=wp.transform(p=wp.vec3(0, 0, 0), q=wp.quat_identity()),
                         mesh=newton.Mesh(d["body_vertices"], d["body_indices"].reshape(-1)))
        self.model = b.finalize()
        self.n = self.model.particle_count
        if len(pinned):
            flags = self.model.particle_flags.numpy()
            flags[pinned] = flags[pinned] & ~int(newton.ParticleFlags.ACTIVE)
            self.model.particle_flags = wp.array(flags)
        self.model.soft_contact_ke = contact_ke
        self.model.soft_contact_kd = 1.0e-5
        self.model.soft_contact_mu = 0.2
        self.model.set_gravity((0.0, -9.81, 0.0))
        self.solver = newton.solvers.SolverStyle3D(model=self.model, config=newton.solvers.SolverStyle3D.Config(iterations=iterations))
        if not collision:                                  # this switches off body contact as well as self collision
            self.solver.collision = None
        self.s0, self.s1 = self.model.state(), self.model.state()
        self.control = self.model.control()
        self.pipe = newton.CollisionPipeline(self.model)
        self.contacts = self.pipe.contacts()
        self.dt = 1.0 / FPS / SUB
        self.graph = None

    def simulate(self):
        self.pipe.collide(self.s0, self.contacts)
        for _ in range(SUB):
            self.s0.clear_forces()
            self.solver.step(self.s0, self.s1, self.control, self.contacts, self.dt)
            (self.s0, self.s1) = (self.s1, self.s0)

    def capture(self):
        with wp.ScopedCapture() as cap:
            self.simulate()
        self.graph = cap.graph

    def frame(self):
        if self.graph is not None:
            wp.capture_launch(self.graph)
        else:
            self.simulate()

    def P(self):
        return self.s0.particle_q.numpy()

    def metrics(self):
        P = self.P()
        e3 = np.linalg.norm(P[self.tris] - P[np.roll(self.tris, 1, axis=1)], axis=2)
        uv = self.puv[self.pidx]
        e2 = np.linalg.norm(uv - np.roll(uv, 1, axis=1), axis=2)
        r = e3 / np.maximum(e2, 1e-9)
        inside = int((np.linalg.norm((P - C) / R, axis=1) < 0.97).sum())
        return "y %.3f..%.3f | edge/rest mean %.3f max %.3f | inside body %d | finite %s" % (
            P[:, 1].min(), P[:, 1].max(), r.mean(), r.max(), inside, bool(np.isfinite(P).all()))


def timed(scene, frames, warm=5):
    for _ in range(warm):
        scene.frame()
    wp.synchronize()
    ts = []
    for _ in range(frames):
        t0 = time.perf_counter(); scene.frame(); wp.synchronize(); ts.append(time.perf_counter() - t0)
    ts.sort()
    return ts[len(ts) // 2] * 1000


for tag in (sys.argv[1:] or ["m300", "m135", "m68"]):
    print("\n##### %s" % tag)
    try:
        sc = Scene(tag)
        print("particles %d, triangles in model %d of %d (flipped to CCW in pattern space: %d) | start: %s" % (sc.n, sc.model.tri_count, len(sc.tris), sc.flipped, sc.metrics()))
    except Exception as e:
        import traceback; traceback.print_exc(); continue
    warm = Scene(tag); warm.capture()
    for _ in range(8):                                 # compile and load every kernel before anything is timed
        warm.frame()
    wp.synchronize()
    for it, coll, graph, ke in ((4, True, True, 1e1), (4, True, False, 1e1), (2, True, True, 1e1), (10, True, True, 1e1), (4, True, True, 1e3), (4, False, True, 1e1)):
        try:
            sc = Scene(tag, iterations=it, collision=coll, contact_ke=ke)
            if graph:
                sc.capture()
            ms = timed(sc, 55)          # 5 warm + 55 timed = 60 frames = 1 s of simulated time
            print("  iterations %2d, collision %-5s, contact ke %-6g, cuda graph %-5s: %6.2f ms/frame (%d substeps) | after 60 frames: %s" % (it, coll, ke, graph, ms, SUB, sc.metrics()))
        except Exception as e:
            print("  iterations %d collision %s graph %s FAILED: %s" % (it, coll, graph, str(e).splitlines()[-1][:160]))
    # pull: the hem points become kinematic and are moved 0.25 m in +z over 20 frames, held 20 frames, then released
    try:
        sc = Scene(tag, pinned=np.load(os.path.join(HERE, "newton_%s.npz" % tag))["grab"])
        sc.capture()
        P0 = sc.P().copy()
        g = sc.grab
        ts = []
        for f in range(1, 41):
            for st in (sc.s0, sc.s1):
                q = st.particle_q.numpy(); q[g] = P0[g] + np.array([0, 0, 0.25 * min(1.0, f / 20.0)]); st.particle_q.assign(q)
            t0 = time.perf_counter(); sc.frame(); wp.synchronize(); ts.append(time.perf_counter() - t0)
        dz = sc.P()[g, 2] - P0[g, 2]
        held = sc.metrics()
        flags = sc.model.particle_flags.numpy(); flags[g] = flags[g] | int(newton.ParticleFlags.ACTIVE); sc.model.particle_flags.assign(flags)
        for f in range(60):
            sc.frame()
        wp.synchronize(); ts.sort()
        print("  pull: %d points moved %.3f..%.3f m, %.2f ms/frame | while held: %s | 60 frames after release: %s" % (len(g), dz.min(), dz.max(), ts[len(ts) // 2] * 1000, held, sc.metrics()))
    except Exception as e:
        import traceback; traceback.print_exc()
