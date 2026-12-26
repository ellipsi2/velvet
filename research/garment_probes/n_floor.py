"""Probe N: the floor of a custom GPU step inside SOPs.

How long does one cook of an OpenCL SOP take when the kernel does almost nothing (upload + run + read back),
how does it grow with in-cook iterations, and what does a per-frame feedback loop (Solver SOP) add?
Run: hython n_floor.py"""
import hou, os, time

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
obj = hou.node("/obj").createNode("geo", "floor")
KERNEL = '''#bind point &P float3
#bind point &v float3

@KERNEL
{
    float3 p = @P;
    float3 vel = @v;
    vel.y -= 0.01f;
    p += vel * 0.01f;
    @v.set(vel);
    @P.set(p);
}
'''


def med(fn, n=20, warm=3):
    for _ in range(warm):
        fn()
    ts = []
    for _ in range(n):
        t0 = time.time(); fn(); ts.append(time.time() - t0)
    ts.sort()
    return ts[len(ts) // 2] * 1000


for rows in (75, 150, 300):
    grid = obj.createNode("grid"); grid.parm("rows").set(rows); grid.parm("cols").set(rows)
    tri = obj.createNode("divide"); tri.setInput(0, grid)
    w = obj.createNode("attribwrangle"); w.setInput(0, tri); w.parm("snippet").set("v@v = 0;")
    cl = obj.createNode("opencl"); cl.setInput(0, w)
    if rows == 75:
        print("opencl parms:", [p.name() for p in cl.parms() if "bind" in p.name()][:12])
    cl.parm("usecode").set(1); cl.parm("atbinding").set(1); cl.parm("kernelcode").set(KERNEL)
    if cl.parm("bindings"): cl.parm("bindings").set(0)        # the default empty binding row is an error with #bind directives
    npts = len(w.geometry().points())
    try:
        cl.cook(force=True)
    except hou.Error:
        pass
    if cl.errors():
        print("opencl errors:", cl.errors()); break
    moved = cl.geometry().point(0).position()[1] - w.geometry().point(0).position()[1]
    row = {}
    for it in (1, 20, 100, 500):
        cl.parm("iterations").set(it)
        row[it] = med(lambda: cl.cook(force=True))
    print("points %6d: one cook of the OpenCL SOP  iterations 1: %.2f ms | 20: %.2f | 100: %.2f | 500: %.2f   -> %.4f ms per extra iteration (kernel ran: dy %.6f, expected -0.000100)" % (
        npts, row[1], row[20], row[100], row[500], (row[500] - row[1]) / 499, moved))
    cl.parm("iterations").set(1)

    # feedback loop: Solver SOP that runs the same OpenCL SOP on the previous frame's result
    sv = obj.createNode("solver"); sv.setInput(0, w)
    inner = sv.node("d/s")
    prev = [c for c in inner.children() if c.type().name() == "dopimport" or "Prev_Frame" in c.name()]
    c2 = inner.createNode("opencl"); c2.parm("usecode").set(1); c2.parm("atbinding").set(1); c2.parm("kernelcode").set(KERNEL)
    if c2.parm("bindings"): c2.parm("bindings").set(0)
    c2.setInput(0, inner.node("Prev_Frame"))
    inner.node("OUT").setInput(0, c2)                      # the Solver SOP takes its result from the OUT node, not the display flag
    hou.setFrame(1); sv.cook(force=True)
    f = [2]
    def step():
        hou.setFrame(f[0]); sv.cook(); f[0] += 1
    t = med(step, n=30, warm=5)
    dy = sv.geometry().point(0).position()[1]
    print("              Solver SOP feedback loop with that OpenCL SOP inside: %.2f ms per frame (state carried: y %.5f after %d frames, errors %s)" % (t, dy, f[0] - 1, sv.errors()))
    hou.setFrame(1)
