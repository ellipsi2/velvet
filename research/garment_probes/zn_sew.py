"""Can Newton's Style3D solver do the draping AND pull the seams together, in real time?
Its solver does not evaluate springs (only XPBD and VBD do), so the seams are closed here by a kernel of our own
that runs after every substep: each pair of seam points moves towards each other by at most `step`, and once they
touch they share position and velocity.  The pairs live in arrays of fixed size, so seams can be switched on and
off while the simulation runs, without rebuilding the model.
Input: zn_panels_*.npz from zn_export.py (unwelded panels placed in front of and behind the body).
Run: <newton_env>/Scripts/python.exe zn_sew.py zn_panels_1k.npz"""
import subprocess, sys, time
import numpy as np
import warp as wp
import newton
from newton.solvers import style3d

FPS, SUB, MAXP = 60, 10, 4096
VMAX = float(next((a.split("=")[1] for a in sys.argv if a.startswith("vmax=")), 1.0))   # m/s each seam point may be pulled
CARRY = "carry" in sys.argv                   # give the pulled points the pull's velocity as well
SPRING = float(next((a.split("=")[1] for a in sys.argv if a.startswith("spring=")), 0.0))   # N/m: seams as springs INSIDE the solve
CLOSED, OPEN = 0.02, 0.10                     # widest seam (m) under which gravity comes on / over which it goes off again
ACTIVE = int(newton.ParticleFlags.ACTIVE)
BODY = ((0.25, 0.25, 0.0), (0.19, 0.4, 0.11))


@wp.kernel
def stitch(q: wp.array(dtype=wp.vec3), qd: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32),
           pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32), step: float, active: int, carry: float):
    i = wp.tid()
    if i >= count[0]:
        return
    a = pa[i]
    b = pb[i]
    free_a = (flags[a] & active) != 0
    free_b = (flags[b] & active) != 0
    if not free_a and not free_b:
        return
    d = q[b] - q[a]
    dist = wp.length(d)
    if free_a and free_b:
        if dist <= 2.0 * step:                 # closed: one position, one velocity
            mid = 0.5 * (q[a] + q[b])
            v = 0.5 * (qd[a] + qd[b])
            q[a] = mid
            q[b] = mid
            qd[a] = v
            qd[b] = v
        else:
            move = d / dist * step
            q[a] = q[a] + move
            q[b] = q[b] - move
            if carry > 0.0:
                qd[a] = move * carry
                qd[b] = -move * carry
    elif free_a:                               # the other side is held (grabbed): come to it
        if dist <= step:
            q[a] = q[b]
            qd[a] = qd[b]
        else:
            q[a] = q[a] + d / dist * step
    else:
        if dist <= step:
            q[b] = q[a]
            qd[b] = qd[a]
        else:
            q[b] = q[b] - d / dist * step


@wp.kernel
def seam_force(q: wp.array(dtype=wp.vec3), flags: wp.array(dtype=wp.int32), pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32),
               count: wp.array(dtype=wp.int32), length: wp.array(dtype=float), w: float, step: float, first: int, active: int,
               rhs: wp.array(dtype=wp.vec3), diags: wp.array(dtype=float)):
    """A spring per seam pair whose rest length follows the gap down, at most `step` per substep, to zero.
    Force into the right-hand side of the solve; its diagonal into the matrix once per substep."""
    i = wp.tid()
    if i >= count[0]:
        return
    a = pa[i]
    b = pb[i]
    d = q[b] - q[a]
    dist = wp.length(d)
    rest = length[i]
    if first != 0:
        rest = wp.max(0.0, wp.min(rest, dist) - step)
        length[i] = rest
        if (flags[a] & active) != 0:
            wp.atomic_add(diags, a, w)
        if (flags[b] & active) != 0:
            wp.atomic_add(diags, b, w)
    if dist > 1.0e-9:
        f = d * (w * (dist - rest) / dist)
        wp.atomic_add(rhs, a, f)
        wp.atomic_sub(rhs, b, f)


@wp.kernel
def seam_mul(x: wp.array(dtype=wp.vec3), pa: wp.array(dtype=wp.int32), pb: wp.array(dtype=wp.int32), count: wp.array(dtype=wp.int32),
             w: float, hx: wp.array(dtype=wp.vec3)):
    """The springs' off-diagonal part of matrix * x."""
    i = wp.tid()
    if i >= count[0]:
        return
    a = pa[i]
    b = pb[i]
    wp.atomic_sub(hx, a, x[b] * w)
    wp.atomic_sub(hx, b, x[a] * w)


def gpu():
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"],
                              capture_output=True, text=True).stdout.strip()
    except Exception as e:
        return repr(e)


class Sim:
    def __init__(self, d, ke=100.0, mu=0.45):
        t0 = time.perf_counter()
        welded = "panel_verts" in d
        uv, tris = (d["panel_verts"] if welded else d["uv"]), d["indices"].copy()
        uvidx = d["panel_indices"].copy() if welded else tris
        t = uv[uvidx]
        neg = ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])) < 0
        tris[neg] = tris[neg][:, [0, 2, 1]]                 # counter-clockwise in pattern space
        if welded:
            uvidx[neg] = uvidx[neg][:, [0, 2, 1]]
        else:
            uvidx = tris
        self.tris, self.uv, self.uvidx = tris, uv, uvidx
        self.rest = np.linalg.norm(uv[uvidx] - uv[np.roll(uvidx, 1, axis=1)], axis=2)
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
        self.model = model = b.finalize()
        model.soft_contact_ke, model.soft_contact_kd, model.soft_contact_mu = ke, 1.0e-5, mu
        model.shape_material_mu.fill_(mu)
        model.set_gravity((0.0, -9.81, 0.0))
        self.solver = newton.solvers.SolverStyle3D(model=model, config=newton.solvers.SolverStyle3D.Config(iterations=4))
        if "noself" in sys.argv:                            # cloth against cloth off (the body contact stays)
            self.solver.collision.stiff_vf = self.solver.collision.stiff_ee = self.solver.collision.stiff_ef = 0.0
        self.s0, self.s1 = model.state(), model.state()
        control = model.control()
        pipe = newton.CollisionPipeline(model)
        contacts = pipe.contacts()
        self.pa = wp.zeros(MAXP, dtype=wp.int32)
        self.pb = wp.zeros(MAXP, dtype=wp.int32)
        self.count = wp.zeros(1, dtype=wp.int32)
        self.length = wp.full(MAXP, 1.0e9, dtype=float)
        dt = 1.0 / FPS / SUB
        if SPRING > 0:                                      # newton 1.8.0: the solver calls these two once per iteration
            col = self.solver.collision
            acc, mul = col.accumulate_contact_force, col.hessian_multiply

            def accumulate(dt, it, s_in, s_out, contacts, rhs, x_prev, diags=None):
                acc(dt, it, s_in, s_out, contacts, rhs, x_prev, diags)
                wp.launch(seam_force, dim=MAXP, inputs=[s_in.particle_q, self.solver._particle_flags, self.pa, self.pb, self.count,
                                                        self.length, SPRING, VMAX * dt, int(it == 0), ACTIVE], outputs=[rhs, diags])

            def multiply(x):
                hx = mul(x)
                wp.launch(seam_mul, dim=MAXP, inputs=[x, self.pa, self.pb, self.count, SPRING], outputs=[hx])
                return hx
            col.accumulate_contact_force, col.hessian_multiply = accumulate, multiply
        s0, s1 = self.s0, self.s1
        with wp.ScopedCapture() as cap:                     # one frame = SUB substeps, replayed as a CUDA graph
            pipe.collide(s0, contacts)
            for _ in range(SUB):
                s0.clear_forces()
                self.solver.step(s0, s1, control, contacts, dt)
                if SPRING <= 0:
                    wp.launch(stitch, dim=MAXP, inputs=[s1.particle_q, s1.particle_qd, model.particle_flags, self.pa, self.pb, self.count, VMAX * dt, ACTIVE, (1.0 / dt) if CARRY else 0.0])
                (s0, s1) = (s1, s0)
        self.graph = cap.graph
        self.pairs = np.zeros((0, 2), dtype=np.int32)
        self.falling = True
        self.build_s = time.perf_counter() - t0

    def sew(self, pairs):
        """Switch the seams: no rebuild, only the pair arrays change."""
        self.pairs = np.asarray(pairs, dtype=np.int32).reshape(-1, 2)[:MAXP]
        a = np.zeros(MAXP, dtype=np.int32); b = np.zeros(MAXP, dtype=np.int32)
        a[:len(self.pairs)], b[:len(self.pairs)] = self.pairs[:, 0], self.pairs[:, 1]
        self.pa.assign(a); self.pb.assign(b); self.count.assign(np.array([len(self.pairs)], dtype=np.int32))
        self.length.fill_(1.0e9)

    def run(self, frames, label, every=30, log=0):
        """Gravity is off while a seam is still open (the panels would fall past the body before they are joined)
        and comes on once the widest seam is under CLOSED; it goes off again when a seam opens beyond OPEN."""
        times = []
        for f in range(1, frames + 1):
            t0 = time.perf_counter()
            wp.capture_launch(self.graph)
            P = self.s0.particle_q.numpy()
            times.append((time.perf_counter() - t0) * 1000)
            widest = float(np.linalg.norm(P[self.pairs[:, 0]] - P[self.pairs[:, 1]], axis=1).max()) if len(self.pairs) else 0.0
            on = "nogate" in sys.argv or widest < (OPEN if self.falling else CLOSED)
            if on != self.falling:
                self.falling = on
                self.model.set_gravity((0.0, -9.81 if on else 0.0, 0.0))
                print("  %-34s frame %3d | gravity %s (widest seam %.3f m)" % (label, f, "on" if on else "off", widest))
            if f <= log:
                e = np.linalg.norm(P[self.tris] - P[np.roll(self.tris, 1, axis=1)], axis=2) / np.maximum(self.rest, 1e-9)
                print("  %-34s frame %3d | widest seam %.4f m | edge max %.2f, 99th percentile %.3f" % (label, f, widest, e.max(), np.percentile(e, 99)))
            if f % every == 0 or f == frames:
                gap = np.linalg.norm(P[self.pairs[:, 0]] - P[self.pairs[:, 1]], axis=1) if len(self.pairs) else np.zeros(1)
                edge = np.linalg.norm(P[self.tris] - P[np.roll(self.tris, 1, axis=1)], axis=2) / np.maximum(self.rest, 1e-9)
                c, r = BODY
                inside = int((((P - c) / r) ** 2).sum(1).__lt__(0.9).sum())
                print("  %-34s frame %3d | seam gap max %.4f mean %.4f m | edge max %.2f | inside body %d | y %.3f..%.3f | %.1f ms/frame (median of the last %d)"
                      % (label, f, gap.max(), gap.mean(), edge.max(), inside, P[:, 1].min(), P[:, 1].max(), float(np.median(times[-every:])), min(every, len(times))))
        return P


def stretch(sim, pairs):
    P = sim.s0.particle_q.numpy()
    edge = np.linalg.norm(P[sim.tris] - P[np.roll(sim.tris, 1, axis=1)], axis=2) / np.maximum(sim.rest, 1e-9)
    seam_pts = set(np.asarray(pairs).reshape(-1).tolist())
    bad = np.argwhere(edge > 1.3)
    on_seam = sum(1 for t, k in bad if sim.tris[t][k] in seam_pts or sim.tris[t][(k - 1) % 3] in seam_pts)
    print("stretch: median %.3f, 99th percentile %.3f, max %.2f | corners over 1.3: %d of %d, of them %d touch a seam point"
          % (np.median(edge), np.percentile(edge, 99), edge.max(), len(bad), edge.size, on_seam))
    for t, k in sorted(map(tuple, np.argwhere(edge > 1.3)), key=lambda tk: -edge[tk])[:6]:
        print("   edge %.2f: pattern positions %s %s | pattern length %.4f m" % (
            edge[t, k], sim.uv[sim.uvidx[t][k]].round(3), sim.uv[sim.uvidx[t][(k - 1) % 3]].round(3), sim.rest[t, k]))


files = [a for a in sys.argv[1:] if a.endswith(".npz")]
d = np.load(files[0])
wp.config.quiet = True
wp.init()
print("gpu", gpu(), "|", " ".join(sys.argv[1:]), "|", len(d["vertices"]), "points")

if "swap" in sys.argv:                                      # the model replaced again and again in one process, as mesh changes would
    import gc
    sim = None
    for k, f in enumerate(files):
        d = np.load(f)
        del sim
        gc.collect()
        sim = Sim(d)
        print("\nSWAP %d: %s, %d points, build %.2f s" % (k, f, len(d["vertices"]), sim.build_s), flush=True)
        sim.sew(d["pairs"])
        sim.run(120, "model %d" % k, every=60)
        sys.stdout.flush()
    print("gpu", gpu())
    sys.exit()

if "panel_verts" in d:                                      # the WELDED garment of Garment Shape (zs_shape_*.npz): no stitching at all
    sim = Sim(d)
    print("welded garment, build %.2f s" % sim.build_s)
    sim.run(300, "welded, no stitch", every=100, log=0 if "short" in sys.argv else 12)
    stretch(sim, [])
    print("gpu", gpu())
    sys.exit()

pairs, seam_of = d["pairs"], d["seam_of"]
sim = Sim(d)
print("first build (kernels loaded or compiled, model, solver, graph capture): %.2f s, %d seam pairs" % (sim.build_s, len(pairs)))
if "both" in sys.argv:                                      # a second model alive beside the first (this broke body contact)
    other = Sim(d)
    print("second build beside the first: %.2f s" % other.build_s)

print("\nA. all four seams from the flat panels placed 0.4 m apart")
sim.sew(pairs)
sim.run(300, "drape + sew", log=14)
stretch(sim, pairs)
if "short" in sys.argv:
    print("gpu", gpu())
    sys.exit()

print("\nB. the right side seam switched off while the simulation runs (no rebuild), then on again")
side = pairs[seam_of == 0]
sim.sew(pairs[seam_of != 0])
sim.run(180, "side seam off", every=60)
P = sim.s0.particle_q.numpy()
g = np.linalg.norm(P[side[:, 0]] - P[side[:, 1]], axis=1)
print("  the open side before it is sewn again: gap max %.4f mean %.4f m" % (g.max(), g.mean()))
t0 = time.perf_counter()
sim.sew(pairs)
print("  switching the seams took %.4f s" % (time.perf_counter() - t0))
sim.run(240, "side seam on again", log=14)
stretch(sim, pairs)

print("\nC. a WIDE opening on a draped garment: both side seams off, the front pulled 0.3 m forward at the hem, then sewn")
sides = pairs[(seam_of == 0) | (seam_of == 1)]
sim.sew(pairs[(seam_of != 0) & (seam_of != 1)])
sim.run(120, "both sides off", every=120)
P = sim.s0.particle_q.numpy()
front = P[:, 2] > 0.0
P[front, 2] += 0.3 * np.clip((0.55 - P[front, 1]) / 0.55, 0.0, 1.0)      # hinge at the shoulders
sim.s0.particle_q.assign(P); sim.s1.particle_q.assign(P)
g = np.linalg.norm(P[sides[:, 0]] - P[sides[:, 1]], axis=1)
print("  the open sides before they are sewn: gap max %.4f mean %.4f m" % (g.max(), g.mean()))
sim.sew(pairs)
sim.run(240, "wide sides sewn", every=60, log=20)
stretch(sim, pairs)
print("gpu", gpu())
