"""How short can a simulation be made?  (user, 2026-11-18: about 10 s per simulation cannot be used for work)
  A-C  a run that CONTINUES from the garment's present shape (garment_tools._begin_run, chain made with hold=True),
       with the delay and frame count forced, to find where it breaks
  E    what garment_tools does by itself (continue only while every seam is nearly closed, else from the flat panels)
  F    a run from the flat panels with fewer frames
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zy_resume.py"""
import subprocess, time
import hou
import garment_tools as gt
import garment_pattern as gp

BODY = ((0.25, 0.25, 0.0), (0.19, 0.4, 0.11))             # centre and radii of the placeholder body of make_chain


def gpu():
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader"],
                              capture_output=True, text=True).stdout.strip()
    except Exception as e:
        return repr(e)


def metrics(r):
    """points after the weld, y range, longest edge / its pattern length (measured here and by the chain's
    stretch_check node), points inside the body."""
    g = hou.node(r["shape"]).node("weld").geometry()
    P = g.pointFloatAttribValues("P")
    worst = 0.0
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
    return "points %d | y %.3f..%.3f | edge max %.2f (node %.2f) | inside body %d" % (
        len(g.points()), min(ys), max(ys), worst, gt.stretch(hou.node(r["drape"])) or 0, inside)


def run(r, label, restart=False, frames=None, weld=None, flat=None):
    """One simulation the way garment_tools.drape does it, without the timer.  frames + weld: force a continued
    run with that length and Welding Frame Delay, whatever the gap.  flat: frames of a run from the flat panels."""
    sew, drape = hou.node(r["sew"]), hou.node(r["drape"])
    fixed, limit = frames is not None, gt.RESUME_GAP
    if fixed:
        gt.RESUME_GAP = 1e9
    t0 = time.perf_counter()
    drapes, n, continued = gt._begin_run(sew, flat or gt.FRAMES, restart)
    gt.RESUME_GAP = limit
    if fixed and continued:
        n = frames
        drape.parm("weldframe").set(weld)
    prep = time.perf_counter() - t0
    for f in range(1, n + 1):
        hou.setFrame(f)
        drape.cook(force=f in (1, n))
    total = time.perf_counter() - t0
    print("%-48s %s %2d frames, weld %2d, widest seam %.3f m | %5.2f s (prepare %.2f) | %s | %s"
          % (label, "continued " if continued else "from flat ", n, drape.parm("weldframe").eval(), 0 if restart else getattr(hou.session, "_garment_drape_gap", 0),
             total, prep, metrics(r), drape.errors() or ""))
    return total


def chain(self_collisions=None):
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.session._garment_drape_gap = 0
    r = gt.make_chain(workspace=False, solver="vellum", hold=True)
    if self_collisions is not None:
        hou.node(r["drape"]).parm("doselfcollisions").set(self_collisions)
    return r, hou.node(r["sew"]), hou.node(r["pattern"] + "/garment_pattern")


def remove_seam(sew, k):
    sew.parm("seams").removeMultiParmInstance(k)


def add_seam(sew, a, b):
    n = sew.parm("seams").eval() + 1
    sew.parm("seams").set(n); sew.parm("edgea%d" % n).set(a); sew.parm("edgeb%d" % n).set(b)


print("gpu", gpu())
r, sew, pat = chain()
print("mesh points", len(hou.node(r["mesh"]).geometry().points()), "| garment nodes", [n.name() for n in hou.node(r["garment"]).children()],
      "| self collisions of the chain", hou.node(r["drape"]).parm("doselfcollisions").eval())

print("\n-- A. nothing changed: does a continued run keep the garment where it is?  (self collisions off)")
run(r, "first drape")
for frames, weld in ((12, 4), (8, 3), (6, 2)):
    run(r, "continue, nothing changed", frames=frames, weld=weld)

print("\n-- B. the garment draped with one side open, then that side sewn and the run CONTINUED (forced)")
for sc in (1, 0):
    for frames, weld in ((20, 10), (16, 6), (12, 4), (8, 3)):
        r, sew, pat = chain(sc)
        remove_seam(sew, 0)                                # seam 1 = the right side seam (edges 2 and 8)
        run(r, "self collisions %d: from flat, side open" % sc, restart=True)
        add_seam(sew, 2, 8)
        run(r, "   continue with the new side seam", frames=frames, weld=weld)

print("\n-- C. the mesh changes: Edge Length 0.03 -> 0.024, and a pattern point moved, then continue (12 frames, weld 4)")
r, sew, pat = chain()
run(r, "first drape")
sew.parm("edgelen").set(0.024)
run(r, "continue after Edge Length 0.024", frames=12, weld=4)
panels, nextid = gp.load(pat)
[p for p in panels[0]["pts"] if p[3] == 1][0][1] = -0.1    # front hem, left corner 10 cm down: the panel grows
gp.store(pat, panels, nextid)
run(r, "continue after the hem corner moved 10 cm down", frames=12, weld=4)
run(r, "from flat with the same pattern (reference)", restart=True)

print("\n-- E. as shipped: self collisions off; continue while every seam is within %.2f m, else from the flat panels" % gt.RESUME_GAP)
r, sew, pat = chain()
run(r, "first drape")
run(r, "nothing changed")
remove_seam(sew, 0)
run(r, "the side seam deleted")
add_seam(sew, 2, 8)
run(r, "the side seam sewn again (it had opened a little)")
run(r, "once more (settling)")
remove_seam(sew, 3)
run(r, "from flat with the side open (wide)", restart=True)
add_seam(sew, 2, 8)
run(r, "the side seam sewn (wide open)")
run(r, "once more")
sew.parm("edgelen").set(0.014)
run(r, "after Edge Length 0.014")
remove_seam(sew, 3)
run(r, "from flat at 0.014 with the side open", restart=True)
add_seam(sew, 2, 8)
run(r, "the side seam sewn (wide open, 5k points)")

print("\n-- F. from the flat panels with fewer frames (self collisions off): the case of a new seam across an opening")
for edgelen in (0.03, 0.014):
    for flat in (40, 30, 25, 20, 16):
        r, sew, pat = chain()
        sew.parm("edgelen").set(edgelen)
        run(r, "Edge Length %.3f, all four seams" % edgelen, restart=True, flat=flat)
print("gpu", gpu())
