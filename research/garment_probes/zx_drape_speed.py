"""Where does a Vellum Drape run spend its time, and which settings make it short enough to work with?
The user's verdict (2026-11-18): about 10 s per simulation cannot be used for work.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zx_drape_speed.py [list|sweep]"""
import subprocess, sys, time
import hou
import garment_tools as gt

MODE = sys.argv[1] if len(sys.argv) > 1 else "sweep"
BODY = ((0.25, 0.25, 0.0), (0.19, 0.4, 0.11))             # centre and radii of the placeholder body of make_chain


def gpu():
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"],
                              capture_output=True, text=True).stdout.strip()
    except Exception as e:
        return repr(e)


r = gt.make_chain(workspace=False, solver="vellum")
drape, out = hou.node(r["drape"]), hou.node(r["out"])
if MODE == "list":
    for p in drape.parms():
        t = p.parmTemplate()
        if t.type() in (hou.parmTemplateType.Int, hou.parmTemplateType.Float, hou.parmTemplateType.Toggle, hou.parmTemplateType.Menu) and not p.name().startswith("seam_"):
            print("%-28s %-26s %s" % (p.name(), t.label()[:26], p.eval()))
    sys.exit(0)


def metrics():
    """points after the weld, y range, longest edge / its pattern length, points inside the body."""
    g = hou.node(r["shape"]).node("weld").geometry()
    P = g.pointFloatAttribValues("P")
    worst, n = 0.0, 0
    for prim in g.prims():
        vs = prim.vertices()
        for k in range(len(vs)):
            a, b = vs[k], vs[(k + 1) % len(vs)]
            flat = (hou.Vector3(a.attribValue("pattern")) - hou.Vector3(b.attribValue("pattern"))).length()
            if flat > 1e-6:
                worst = max(worst, (a.point().position() - b.point().position()).length() / flat)
    c, rad = BODY
    inside = sum(1 for i in range(0, len(P), 3)
                 if ((P[i] - c[0]) / rad[0]) ** 2 + ((P[i + 1] - c[1]) / rad[1]) ** 2 + ((P[i + 2] - c[2]) / rad[2]) ** 2 < 0.9)
    ys = P[1::3]
    return len(g.points()), round(min(ys), 3), round(max(ys), 3), round(worst, 2), inside


def run(label, frames=40, **parms):
    old = {k: drape.parm(k).eval() for k in parms}
    for k, v in parms.items():
        drape.parm(k).set(v)
    times = []
    for f in range(1, frames + 1):
        t0 = time.perf_counter()
        hou.setFrame(f)
        drape.cook(force=f == 1)
        times.append(time.perf_counter() - t0)
    m = metrics()
    print("%-44s %2d frames %5.2f s | first two %4.2f s | later %5.3f s/frame | points %d y %.3f..%.3f | edge max %.2f | inside body %d | %s"
          % (label, frames, sum(times), sum(times[:2]), sum(times[2:]) / max(1, len(times) - 2), m[0], m[1], m[2], m[3], m[4], drape.errors() or ""))
    for k, v in old.items():
        drape.parm(k).set(v)
    hou.setFrame(1)
    return sum(times)


print("gpu", gpu(), "| mesh points", len(hou.node(r["mesh"]).geometry().points()))
SWEEP = []
exec(open(__file__.replace(".py", "_cases.py")).read())      # SWEEP = [(label, frames, {parm: value}), ...]
for label, frames, parms in SWEEP:
    run(label, frames, **parms)
print("gpu", gpu())
