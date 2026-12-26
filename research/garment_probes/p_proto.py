"""Probe P: prototype of a lean GPU cloth step built from native SOPs only (one OpenCL SOP inside a Solver SOP).

Position-based stretch constraints (Jacobi, gather per point), seam welds, analytic ellipsoid body, gravity.
NOT included: bending, self collision, friction, SDF collider, drag UI.  Input: the frozen drape written by m_sweep.py.
Compared with Vellum Brush on the same frozen garment by the same metrics (m_sweep.py M3).
Run: hython p_proto.py [edgelen]     default 0.0135 (5.6k points); needs m<edgelen*1e4>_cloth/_con.bgeo.sc"""
import hou, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
EL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0135
tag = "m%d" % round(EL * 10000)
obj = hou.node("/obj").createNode("geo", "proto")
fg = obj.createNode("file", "frozen_cloth"); fg.parm("file").set("%s/%s_cloth.bgeo.sc" % (HERE, tag))
fc = obj.createNode("file", "frozen_constraints"); fc.parm("file").set("%s/%s_con.bgeo.sc" % (HERE, tag))


def wr(name, src, cls, code, second=None):
    w = obj.createNode("attribwrangle", name); w.setInput(0, src)
    if second: w.setInput(1, second)
    w.parm("class").set(cls); w.parm("snippet").set(code)
    return w


init = wr("init", fg, "point", 'i[]@nbrs = {}; f[]@rest = {}; v@v = 0; v@pprev = @P; v@Pn = @P; f@pinw = 0; v@pintgt = @P;\n'
          'i@wp = (i@weld >= 0 && i@weld != @ptnum) ? i@weld : -1;')
topo = wr("constraints_to_arrays", init, "detail", '''
int np1 = nprimitives(1);
for (int pr = 0; pr < np1; pr++) {
    string t = prim(1, "type", pr);
    if (t != "distance") continue;
    int pts[] = primpoints(1, pr);
    float r = prim(1, "restlength", pr);
    setpointattrib(0, "nbrs", pts[0], pts[1], "append"); setpointattrib(0, "rest", pts[0], r, "append");
    setpointattrib(0, "nbrs", pts[1], pts[0], "append"); setpointattrib(0, "rest", pts[1], r, "append");
}
for (int pt = 0; pt < npoints(0); pt++) {          // make the weld partner symmetric
    int w = point(0, "wp", pt);
    if (w >= 0 && point(0, "wp", w) < 0) setpointattrib(0, "wp", w, pt);
}
''', second=fc)
g0 = topo.geometry()
npts = len(g0.points())
ent = [len(p.attribValue("nbrs")) for p in g0.points()[:2000]]
print("points %d, errors %s %s, neighbours per point avg %.1f max %d, welded points %d" % (
    npts, init.errors(), topo.errors(), sum(ent) / len(ent), max(ent), sum(1 for p in g0.points() if p.attribValue("wp") >= 0)))

cg = fc.geometry()
ea, eb, rl = [], [], []
for p in cg.prims():
    if p.attribValue("type") == "distance" and p.attribValue("restlength") > 0:
        v = p.vertices(); ea.append(v[0].point().number()); eb.append(v[1].point().number()); rl.append(p.attribValue("restlength"))
ea, eb, rl = np.array(ea), np.array(eb), np.array(rl)
Cc, Rr = np.array([0.25, 0.25, 0.0]), np.array([0.19, 0.4, 0.11])
wp = np.array(g0.pointIntAttribValues("wp")); widx = np.nonzero(wp >= 0)[0]


SEAM_GROUPS = [(np.array([p.number() for p in g0.findPointGroup(x).points()]), np.array([p.number() for p in g0.findPointGroup(y).points()]))
               for x, y in (("front_e1", "back_e1"), ("front_e5", "back_e5"), ("front_e2", "back_e2"), ("front_e4", "back_e4"))]


def metrics(geo):
    P = np.array(geo.pointFloatAttribValues("P")).reshape(-1, 3)
    ratio = np.linalg.norm(P[ea] - P[eb], axis=1) / rl
    inside = int((np.linalg.norm((P - Cc) / Rr, axis=1) < 0.97).sum())
    gap = float(np.linalg.norm(P[widx] - P[wp[widx]], axis=1).max())
    for ga, gb in SEAM_GROUPS:                      # the same seam pairs as on the Vellum side, by the Planar Patch groups
        gap = max(gap, float(np.linalg.norm(P[ga] - P[gb], axis=1).max()))
    return {"ymin": round(float(P[:, 1].min()), 3), "ymax": round(float(P[:, 1].max()), 3), "edge_mean": round(float(ratio.mean()), 3),
            "edge_max": round(float(ratio.max()), 3), "inside": inside, "seam_gap": round(gap, 5)}


KERNEL = '''#bind point &P float3
#bind point &v float3
#bind point &pprev float3
#bind point &Pn float3
#bind point nbrs int[]
#bind point rest float[]
#bind point wp int
#bind point pinw float
#bind point pintgt float3

#define NITER %(niter)d
#define DT %(dt).8ff
#define OMEGA %(omega).4ff
#define CENTER ((float3)(0.25f, 0.25f, 0.0f))
#define RADII ((float3)(0.19f, 0.4f, 0.11f))

@KERNEL
{
    int ph = @Iteration %% (NITER + 2);
    float3 p = @P;
    if (ph == 0) {                                  // predict
        float3 vel = @v;
        vel.y += -9.80665f * DT;
        vel *= %(damp).6ff;
        @v.set(vel);
        @pprev.set(p);
        @Pn.set(p + vel * DT);
    } else if (ph <= NITER) {                       // one Jacobi pass over the stretch constraints of this point
        float3 corr = (float3)(0.0f);
        int n = @nbrs.entries;
        for (int k = 0; k < n; k++) {
            float3 d = p - @P(@nbrs.comp(k));
            float len = length(d);
            if (len > 1e-9f) corr -= 0.5f * (len - @rest.comp(k)) * d / len;
        }
        if (n > 0) p += corr * (OMEGA / (float)n);
        float3 q = (p - CENTER) / RADII;            // body: analytic ellipsoid with a small skin
        float f = length(q);
        if (f < 1.02f && f > 1e-6f) {                 // push out along the surface normal by the approximate distance
            float3 grad = q / (f * RADII);
            p += normalize(grad) * ((1.02f - f) / length(grad));
        }
        if (@pinw > 0.0f) p = mix(p, @pintgt, @pinw);
        @Pn.set(p);
    } else {                                        // velocity from the position change
        @v.set((p - @pprev) / DT);
        @Pn.set(p);
    }
}

@WRITEBACK
{
    float3 p = @Pn;
    int w = @wp;
    if (w >= 0) p = 0.5f * (p + @Pn(w));            // welded seam points share one position
    @P.set(p);
}
'''


def make_solver(sub, niter, omega=1.0, timescale=0.4, src=None):
    sv = obj.createNode("solver"); sv.setInput(0, src or topo)
    inner = sv.node("d/s")
    cl = inner.createNode("opencl")
    cl.parm("usecode").set(1); cl.parm("atbinding").set(1); cl.parm("bindings").set(0)
    dt = timescale / 24.0 / sub
    cl.parm("kernelcode").set(KERNEL % {"niter": niter, "dt": dt, "omega": omega, "damp": 1.0 - 0.05 / sub})
    cl.parm("usewritebackkernel").set(1)
    cl.parm("iteration").set(1); cl.parm("iterations").set(sub * (niter + 2))
    cl.setInput(0, inner.node("Prev_Frame")); inner.node("OUT").setInput(0, cl)
    return sv, cl


def run(sv, frames, start=2):
    for f in range(start, start + frames):
        hou.setFrame(f); sv.cook()


print("start:", metrics(g0))
print("\\n=== P1 hold and speed after 60 steps (timescale 0.4 like Vellum Brush Settle)".replace("\\n", "\n"))
# iterations-heavy settings first, then 'small steps' (many substeps, few passes each)
for sub, niter, omega in ((5, 20, 1.0), (5, 40, 1.0), (5, 100, 1.0), (5, 40, 1.9), (5, 100, 1.9), (1, 200, 1.9),
                         (20, 2, 1.0), (40, 1, 1.0), (40, 2, 1.0), (80, 1, 1.0), (80, 2, 1.0), (160, 1, 1.0)):
    sv, cl = make_solver(sub, niter, omega)
    hou.setFrame(1); sv.cook(force=True)
    try:
        run(sv, 3, 2)
        ts = []
        for f in range(5, 62):
            hou.setFrame(f); t0 = time.time(); sv.cook(); ts.append(time.time() - t0)
        ts.sort()
        print("  substeps %2d iter %3d omega %.1f  %6.2f ms/step (median)  %s  errors %s" % (sub, niter, omega, ts[len(ts) // 2] * 1000, metrics(sv.geometry()), (sv.errors() or cl.errors())))
    except Exception as e:
        print("  substeps %d iter %d FAILED %s | %s" % (sub, niter, str(e).strip().splitlines()[-1][:120], cl.errors()))
    hou.setFrame(1)
    best = (sv, cl)

print("\n=== P2 pull: hem points pinned to a target that moves 0.25 m in +z, held, then released")
pin = wr("pin", topo, "point", 'if (v@pattern.y < 0.05 && v@pattern.x > 0.2 && v@pattern.x < 0.3) { f@pinw = 1; i@group_grab = 1; }')
grab = [p.number() for p in pin.geometry().findPointGroup("grab").points()]
P0 = np.array(pin.geometry().pointFloatAttribValues("P")).reshape(-1, 3)
for sub, niter, pull_steps in ((40, 2, 20), (80, 2, 20), (160, 1, 20), (160, 1, 60)):
    sv, cl = make_solver(sub, niter, 1.0, src=pin)
    inner = sv.node("d/s")
    mv = inner.createNode("attribwrangle"); mv.setInput(0, inner.node("Prev_Frame"))
    hold_end = pull_steps + 20
    mv.parm("snippet").set('if (@Frame > %d) f@pinw = 0;\nif (f@pinw > 0) { vector r = point(1, "P", @ptnum); v@pintgt = r + set(0, 0, 0.25 * min(1.0, (@Frame - 1) / %d.0)); }' % (hold_end + 1, pull_steps))
    mv.setInput(1, inner.node("Input_1")); cl.setInput(0, mv)
    hou.setFrame(1); sv.cook(force=True)
    ts = []
    for f in range(2, hold_end + 2):
        hou.setFrame(f); t0 = time.time(); sv.cook(); ts.append(time.time() - t0)
    g = sv.geometry(); P = np.array(g.pointFloatAttribValues("P")).reshape(-1, 3)
    dz = P[grab, 2] - P0[grab, 2]
    held = metrics(g)
    for f in range(hold_end + 2, hold_end + 62):
        hou.setFrame(f); sv.cook()
    ts.sort()
    print("  %3d x %d, pull over %2d steps: %d grabbed points moved %.3f..%.3f m | while held %s | 60 steps after release %s | %.1f ms/step | errors %s %s" % (
        sub, niter, pull_steps, len(grab), dz.min(), dz.max(), held, metrics(sv.geometry()), ts[len(ts) // 2] * 1000, sv.errors(), cl.errors()))
    hou.setFrame(1)
