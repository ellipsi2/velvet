"""Probe S (runs in the separate Newton environment, NOT in Houdini's Python).

Three checks that q_newton_bench.py did not make:
  S1 release: after the pull, do the grabbed points really become free again?
  S2 self collision: a sheet dropped on another sheet, with and without the cloth-cloth contact terms.
  S3 friction: a cloth patch on a 20 degree slope at several friction coefficients.
  S4 frame time including reading the positions back to the CPU (a live link needs them every frame).
Run: <newton_env>/Scripts/python.exe s_newton_checks.py [s1 s2 s3 s4]"""
import os, sys, time
import numpy as np
import warp as wp
import newton
from newton.solvers import style3d

HERE = os.path.dirname(os.path.abspath(__file__))
wp.config.quiet = True
wp.init()
FPS, SUB = 60, 10
ACTIVE = int(newton.ParticleFlags.ACTIVE)


def ccw(uv, uvidx, tris):
    t = uv[uvidx]
    area = (t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])
    neg = area < 0
    tris, uvidx = tris.copy(), uvidx.copy()
    tris[neg] = tris[neg][:, [0, 2, 1]]; uvidx[neg] = uvidx[neg][:, [0, 2, 1]]
    return uvidx, tris


def grid(n, size):
    """n x n cells; returns pattern coordinates (N,2) and counter-clockwise triangles (T,3)."""
    a = np.linspace(0.0, size, n + 1)
    u, v = np.meshgrid(a, a, indexing="xy")
    uv = np.stack([u.ravel(), v.ravel()], axis=1)
    i = np.arange(n * (n + 1)).reshape(n, n + 1)[:, :n].ravel()
    tris = np.concatenate([np.stack([i, i + 1, i + n + 2], 1), np.stack([i, i + n + 2, i + n + 1], 1)])
    return uv, tris


def box(half, rot=np.eye(3), center=(0, 0, 0)):
    s = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], dtype=float) * np.array(half)
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return s @ rot.T + np.array(center), f


class Sim:
    def __init__(self, cloths, collider, pinned=(), mu=0.2, self_collision=True, iterations=4):
        b = newton.ModelBuilder(up_axis=newton.Axis.Y)
        newton.solvers.SolverStyle3D.register_custom_attributes(b)
        for uv, uvidx, P, tris in cloths:
            style3d.add_cloth_mesh(
                b, pos=wp.vec3(0, 0, 0), rot=wp.quat_identity(), vel=wp.vec3(0, 0, 0),
                panel_verts=uv.tolist(), panel_indices=uvidx.reshape(-1).tolist(),
                vertices=P.tolist(), indices=tris.reshape(-1).tolist(),
                density=0.3, scale=1.0, particle_radius=5.0e-3,
                tri_aniso_ke=wp.vec3(1.0e2, 1.0e2, 1.0e1), edge_aniso_ke=wp.vec3(2.0e-5, 1.0e-5, 5.0e-6))
        b.add_shape_mesh(body=b.add_body(), xform=wp.transform(p=wp.vec3(0, 0, 0), q=wp.quat_identity()),
                         mesh=newton.Mesh(collider[0], collider[1].reshape(-1)))
        self.model = b.finalize()
        self.n = self.model.particle_count
        if len(pinned):
            flags = self.model.particle_flags.numpy(); flags[pinned] &= ~ACTIVE
            self.model.particle_flags = wp.array(flags)
        self.model.soft_contact_ke, self.model.soft_contact_kd, self.model.soft_contact_mu = 1.0e1, 1.0e-5, mu
        self.model.shape_material_mu.fill_(mu)             # the kernel uses sqrt(soft_contact_mu * shape mu)
        self.model.set_gravity((0.0, -9.81, 0.0))
        self.solver = newton.solvers.SolverStyle3D(model=self.model, config=newton.solvers.SolverStyle3D.Config(iterations=iterations))
        if not self_collision:                             # cloth-cloth terms off, body contact stays on
            self.solver.collision.stiff_vf = self.solver.collision.stiff_ee = self.solver.collision.stiff_ef = 0.0
        self.s0, self.s1 = self.model.state(), self.model.state()
        self.control = self.model.control()
        self.pipe = newton.CollisionPipeline(self.model)
        self.contacts = self.pipe.contacts()
        with wp.ScopedCapture() as cap:
            self.pipe.collide(self.s0, self.contacts)
            for _ in range(SUB):
                self.s0.clear_forces()
                self.solver.step(self.s0, self.s1, self.control, self.contacts, 1.0 / FPS / SUB)
                (self.s0, self.s1) = (self.s1, self.s0)
        self.graph = cap.graph

    def frame(self, n=1):
        for _ in range(n):
            wp.capture_launch(self.graph)

    def P(self):
        return self.s0.particle_q.numpy()


def garment(tag):
    d = np.load(os.path.join(HERE, "newton_%s.npz" % tag))
    uvidx, tris = ccw(d["panel_verts"], d["panel_indices"], d["indices"])
    return (d["panel_verts"], uvidx, d["vertices"], tris), (d["body_vertices"], d["body_indices"]), d["grab"]


print("newton", newton.__version__, "| warp", wp.__version__, "| device", wp.get_device())

def s1():
    print("\n##### S1 release after the pull (grabbed hem points, +z displacement from the start)")
    for tag in ("m135", "m68"):
        cloth, body, g = garment(tag)
        for release in (True, False):
            sc = Sim([cloth], body, pinned=g)
            P0 = sc.P().copy()
            for f in range(1, 41):
                for st in (sc.s0, sc.s1):
                    q = st.particle_q.numpy(); q[g] = P0[g] + np.array([0, 0, 0.25 * min(1.0, f / 20.0)]); st.particle_q.assign(q)
                sc.frame()
            held = sc.P()[g, 2] - P0[g, 2]
            if release:
                flags = sc.model.particle_flags.numpy(); flags[g] |= ACTIVE; sc.model.particle_flags.assign(flags)
            sc.frame(60)
            P = sc.P(); dz = P[g, 2] - P0[g, 2]
            print("  %s, %d points, released %-5s: held dz %.3f..%.3f | 60 frames later dz %.3f..%.3f (mean %.3f) | garment y %.3f..%.3f | finite %s" % (
                tag, sc.n, release, held.min(), held.max(), dz.min(), dz.max(), dz.mean(), P[:, 1].min(), P[:, 1].max(), bool(np.isfinite(P).all())))

def s2():
    print("\n##### S2 self collision: 0.25 m sheet dropped from 3 cm onto a 0.4 m sheet held by its border")
    uvL, tL = grid(30, 0.4); uvU, tU = grid(20, 0.25)
    PL = np.stack([uvL[:, 0], np.full(len(uvL), 0.5), uvL[:, 1]], 1)
    PU = np.stack([uvU[:, 0] + 0.078, np.full(len(uvU), 0.53), uvU[:, 1] + 0.071], 1)
    border = np.where((uvL[:, 0] < 1e-6) | (uvL[:, 0] > 0.4 - 1e-6) | (uvL[:, 1] < 1e-6) | (uvL[:, 1] > 0.4 - 1e-6))[0]
    far = box((0.5, 0.02, 0.5), center=(0.2, -5.0, 0.2))
    for on in (True, False):
        # the lower sheet's triangles face down in world space (x,z layout), the upper sheet's too: same winding for both
        sc = Sim([(uvL, tL, PL, tL), (uvU, tU, PU, tU)], far, pinned=border, self_collision=on)
        out = []
        for frames in (30, 60, 60):
            sc.frame(frames)
            P = sc.P(); L, U = P[:len(PL)], P[len(PL):]
            d2 = ((U[:, None, [0, 2]] - L[None, :, [0, 2]]) ** 2).sum(2)
            gap = U[:, 1] - L[d2.argmin(1), 1]                 # upper point height above the nearest lower point
            out.append("gap min %+.4f mean %+.4f m, below the lower sheet %d of %d" % (gap.min(), gap.mean(), int((gap < 0).sum()), len(U)))
        print("  cloth-cloth contact %-5s | after 0.5 s: %s | 1.5 s: %s | 2.5 s: %s | lower sheet sag %.3f m | finite %s" % (
            on, out[0], out[1], out[2], 0.5 - L[:, 1].min(), bool(np.isfinite(P).all())))

def s3():
    print("\n##### S3 friction: 0.2 m cloth patch on a 20 degree slope, 0.5 s (frictionless slide would be 0.42 m; tan 20 = 0.364)")
    th = np.radians(20.0)
    R = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1]])
    slab = box((1.5, 0.02, 0.5), rot=R)
    uvC, tC = grid(15, 0.2)
    flat = np.stack([uvC[:, 0] - 0.1, np.full(len(uvC), 0.02 + 0.006), uvC[:, 1] - 0.1], 1)      # 6 mm above the slab's top face
    PC = flat @ R.T
    down = -R[:, 0]                                             # downhill direction along the slope
    for mu in (0.0, 0.2, 0.6, 1.0):
        sc = Sim([(uvC, tC, PC, tC)], slab, mu=mu)
        sc.frame(30)
        P = sc.P()
        slide = float(((P - PC) @ down).mean()); lift = float(((P - PC) @ R[:, 1]).mean())
        print("  mu %.1f: slid %.3f m downhill, moved %+.4f m along the slope normal | finite %s" % (mu, slide, lift, bool(np.isfinite(P).all())))

def s4():
    print("\n##### S4 frame time with the positions read back to the CPU every frame (median of 55, 4 iterations, collisions on)")
    for tag in ("m300", "m135", "m68"):
        cloth, body, g = garment(tag)
        sc = Sim([cloth], body)
        sc.frame(5); wp.synchronize()
        a, b2 = [], []
        for _ in range(55):
            t0 = time.perf_counter(); sc.frame(); wp.synchronize(); t1 = time.perf_counter(); P = sc.P(); t2 = time.perf_counter()
            a.append(t1 - t0); b2.append(t2 - t0)
        a.sort(); b2.sort()
        print("  %s, %d points: step %.2f ms | step + read back %.2f ms" % (tag, sc.n, a[27] * 1000, b2[27] * 1000))


for name in (sys.argv[1:] or ["s1", "s2", "s3", "s4"]):                 # run a subset: s_newton_checks.py s4
    globals()[name]()
