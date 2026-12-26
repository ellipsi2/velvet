"""Probe E1: Planar Patch from Curves boundary counts, hole, internal line; Vellum Drape with equal and unequal seam counts.
Run: hython e1_basics.py"""
import hou, os, traceback

S = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
obj = hou.node("/obj").createNode("geo", "probe")


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def curves_geo(edges, extra=()):
    """edges: list of (p0, p1, npts) open polylines."""
    g = hou.Geometry()
    for p0, p1, n in list(edges) + list(extra):
        poly = g.createPolygon(is_closed=False)
        for i in range(n):
            pt = g.createPoint()
            pt.setPosition(lerp(p0, p1, i / (n - 1.0)))
            poly.addVertex(pt)
    return g


def square(counts, z=0.0, s=0.5):
    c = [(0, 0, z), (0, s, z), (s, s, z), (s, 0, z)]
    return [(c[i], c[(i + 1) % 4], counts[i]) for i in range(4)]


def file_node(name, geo):
    path = "%s/%s.bgeo.sc" % (S, name)
    geo.saveToFile(path)
    f = obj.createNode("file", name)
    f.parm("file").set(path)
    return f


def patch(name, src, prefix, resample=0):
    fuse = obj.createNode("fuse::2.0", name + "_fuse")
    fuse.setInput(0, src)
    pp = obj.createNode("planarpatchfromcurves", name + "_patch")
    pp.setInput(0, fuse)
    pp.parm("plane").set("xy") if "xy" in pp.parm("plane").menuItems() else None
    pp.parm("doresample").set(resample)
    pp.parm("edgelen").set(0.05)
    pp.parm("dogroup").set(1)
    pp.parm("seamgroup").set(prefix)
    pp.parm("dopatchname").set(1)
    pp.parm("patchname").set(name)
    return pp


def report(tag, node):
    try:
        g = node.geometry()
        if g is None or node.errors():
            print(tag, "ERRORS", node.errors())
            return None
        groups = {gr.name(): [p.number() for p in gr.points()] for gr in g.pointGroups()}
        area = sum(p.intrinsicValue("measuredarea") for p in g.prims())
        print(tag, "pts", len(g.points()), "prims", len(g.prims()), "area %.4f" % area,
              "groups", {k: len(v) for k, v in groups.items()}, "warn", node.warnings())
        return g
    except Exception:
        traceback.print_exc()


print("PLANE MENU", obj.createNode("planarpatchfromcurves").parm("plane").menuItems())

# --- Test A: boundary point counts preserved with resample off?
counts = (11, 7, 11, 9)
a = patch("A", file_node("A_src", curves_geo(square(counts))), "A_seam")
g = report("A(resample off)", a)
if g:
    for gr in sorted(g.pointGroups(), key=lambda x: x.name()):
        pts = gr.points()
        pos = [tuple(round(v, 3) for v in p.position()) for p in pts]
        print("   ", gr.name(), len(pts), "first", pos[0], "last", pos[-1], "ordered?", gr.isOrdered() if hasattr(gr, "isOrdered") else "n/a")
a2 = patch("A2", file_node("A2_src", curves_geo(square(counts))), "A2_seam", resample=1)
report("A2(resample on)", a2)

# --- Test B: hole + internal line
hole = [((0.2, 0.2, 0), (0.2, 0.3, 0), 3), ((0.2, 0.3, 0), (0.3, 0.3, 0), 3),
        ((0.3, 0.3, 0), (0.3, 0.2, 0), 3), ((0.3, 0.2, 0), (0.2, 0.2, 0), 3)]
b = patch("H", file_node("H_src", curves_geo(square(counts), hole)), "H_seam")
report("B hole (full area 0.25, with hole 0.24)", b)
line = [((0.1, 0.4, 0), (0.4, 0.4, 0), 7)]
b2 = patch("L", file_node("L_src", curves_geo(square(counts), line)), "L_seam")
g = report("B internal open line", b2)

# --- Test C: constraints on flat panels, rigid move, drape seams
A = patch("PA", file_node("PA_src", curves_geo(square(counts))), "PA_seam")
B = patch("PB", file_node("PB_src", curves_geo(square(counts))), "PB_seam")
xf = obj.createNode("xform", "moveB")
xf.setInput(0, B)
xf.parmTuple("t").set((0, 0, 0.3))
mg = obj.createNode("merge")
mg.setInput(0, A)
mg.setInput(1, xf)
vc = obj.createNode("vellumconstraints", "cloth")
vc.setInput(0, mg)
vc.parm("constrainttype").set("cloth")
cg = vc.geometry(1)
print("C constraints prims", len(cg.prims()), "prim attribs", [x.name() for x in cg.primAttribs()][:20])
rl0 = [p.attribValue("restlength") for p in cg.prims()][:5]

# move P after constraints: restlength must stay
xf2 = obj.createNode("xform", "arrange")
xf2.setInput(0, vc)
xf2.parmTuple("r").set((0, 35, 0))
print("C restlength kept by separate constraint stream:", rl0 == [p.attribValue("restlength") for p in vc.geometry(1).prims()][:5])


def drape(name, pairs, frames=40):
    d = obj.createNode("vellumdrape", name)
    d.setInput(0, xf2)
    d.setInput(1, vc, 1)
    d.parm("doweld").set(1)
    d.parm("numseam").set(len(pairs))
    for i, (s, t) in enumerate(pairs, 1):
        d.parm("seam_group%d" % i).set(s)
        d.parm("seam_target%d" % i).set(t)
    wf = d.parm("weldframe").eval()
    import time
    t0 = time.time()
    for f in range(1, frames + 1):
        hou.setFrame(f)
        d.cook(force=False)
        if f == 5:
            t5 = time.time()
    print(name, "per-frame after warmup %.3fs" % ((time.time() - t5) / (frames - 5)))
    g = d.geometry(0)
    print(name, "weldframe", wf, "cook %.1fs" % (time.time() - t0), "errors", d.errors(), "warn", d.warnings())
    for s, t in pairs:
        ps = g.findPointGroup(s).points()
        pt = g.findPointGroup(t).points()
        n = min(len(ps), len(pt))
        dmax = max((ps[i].position() - pt[i].position()).length() for i in range(n))
        print("   seam", s, len(ps), "<->", t, len(pt), "max gap %.5f" % dmax)
    wa = g.findPointAttrib("weld")
    if wa:
        print("   welded pts", sum(1 for p in g.points() if p.attribValue("weld") >= 0), "of", len(g.points()))
    return d


try:
    d = drape("drape_equal", [("PA_seam0", "PB_seam0"), ("PA_seam2", "PB_seam2")])
    pp = obj.createNode("vellumpostprocess")
    pp.setInput(0, d, 0)
    pp.setInput(1, d, 1)
    pp.parm("doweld").set(1)
    print("   postprocess applied welds: pts", len(d.geometry(0).points()), "->", len(pp.geometry().points()), pp.errors())
except Exception:
    traceback.print_exc()

try:
    hou.setFrame(1)
    drape("drape_unequal_11v7", [("PA_seam0", "PB_seam1")])
except Exception:
    traceback.print_exc()

obj.parent().parent()
hou.hipFile.save("%s/e1_basics.hiplc" % S)
print("DONE")
