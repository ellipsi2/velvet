"""Probe G: remaining gaps of the design (uses the Chain class of d_design.py).

G1 Sew errors: an edge used by two seams; a panel name that does not exist
G2 a knot inserted on a SEWN edge
G3 a seam between two edges of the SAME panel (sleeve / tube)
G4 giving a Curve SOP 2.0 output its panel name with a Name SOP
G5 speed against point count (Vellum Drape frames, Vellum Brush steps)
Run: hython g_gaps.py"""
import os, time
os.environ["SECTIONS"] = "__none__"                      # load d_design.py's definitions without running its sections
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
src = open(HERE + "/d_design.py", encoding="utf-8").read().replace("os.path.abspath(__file__)", repr(HERE + "/d_design.py"))
exec(compile(src, "d_design.py", "exec"))
ONLY[:] = []


def errs(node):
    try:
        node.cook(force=True)
    except hou.Error:
        pass
    short = lambda t: [" ".join(x.split())[-150:] for x in t]
    return short(node.errors()), short(node.warnings())


def g1():
    ch = Chain("g1", HERE + "/outlines.bgeo.sc", ANCHORS)
    print("valid seams         -> errors %s warnings %s" % errs(ch.sew))
    ch.set_anchors(ANCHORS + [(("front", (1, 0.5)), ("back", (0, 0.5)))])
    print("edge in two seams   -> errors %s" % errs(ch.sew)[0])
    ch.set_anchors([(("front", (1, 0.17)), ("bacc", (1, 0.17)))])
    print("unknown panel name  -> errors %s" % errs(ch.sew)[0])
    print("downstream mesh node while Sew is in error: geometry is None = %s" % (ch.flat.geometry() is None))


section("G1 Sew error reporting", g1)


def g2():
    g = hou.Geometry(); g.addAttrib(hou.attribType.Prim, "panel", "")
    outline(g, "front", [(0, 0, 0), (0.5, 0, 0), (0.5, 0.3, 0), (0.5, 0.6, 0), (0.35, 0.6, 0), (0.15, 0.6, 0), (0, 0.6, 0)], {4: (0, -0.08, 0)})
    outline(g, "back", [(0.7, 0, 0), (1.2, 0, 0), (1.2, 0.6, 0), (1.03, 0.6, 0), (0.87, 0.6, 0), (0.7, 0.6, 0)], {3: (0, -0.03, 0)})
    g.saveToFile(HERE + "/outlines_knot_on_seam.bgeo.sc")
    ch = Chain("g2", HERE + "/outlines_knot_on_seam.bgeo.sc", ANCHORS)
    e, w = errs(ch.sew)
    sewn = sorted((p.attribValue("panel"), p.attribValue("edge"), round(p.intrinsicValue("measuredperimeter"), 3)) for p in ch.sew.geometry().prims() if p.attribValue("seam") == 0)
    print("front side R now has a knot at half height. seam 0 joins:", sewn)
    print("Sew errors %s warnings %s" % (e, w))


section("G2 knot inserted on a sewn edge", g2)


def g3():
    write_outlines(HERE + "/outline_front.bgeo.sc", only_front=True)
    ch = Chain("g3", HERE + "/outline_front.bgeo.sc", [(("front", (1, 0.17)), ("front", (0, 0.17)))], back_panel="none", back_shift=0)
    ch.body.parmTuple("t").set((10, 0, 0))               # no collider in the way: the panel only has to close into a tube
    print("Sew errors %s warnings %s" % errs(ch.sew))
    flat = ch.flat.geometry()
    A, B = ch.seam_groups(flat, 0)
    print("seam 0: %s (%d pts, ordered %s) <-> %s (%d pts, ordered %s)" % (A.name(), len(A.points()), A.isOrdered(), B.name(), len(B.points()), B.isOrdered()))
    g = ch.run(60)
    pairs = ch.pairs()
    r = [(g.point(a).position() - g.point(b).position()).length() / L for a, b, L in pairs if L > 0]
    A, B = ch.seam_groups(g, 0)
    gap = max((x.position() - y.position()).length() for x, y in zip(A.points(), B.points()))
    bb = g.boundingBox()
    print("drape f60: seam gap %.5f, edge/rest mean %.3f min %.3f max %.3f, bbox size %s, errors %s" % (
        gap, sum(r) / len(r), min(r), max(r), tuple(round(v, 3) for v in bb.sizevec()), ch.drape.errors()))


section("G3 seam between two edges of the same panel", g3)


def g4():
    obj = hou.node("/obj").createNode("geo", "g4")
    f = obj.createNode("file"); f.parm("file").set(HERE + "/outline_polygon.bgeo.sc")     # an outline without any panel attribute
    cv = obj.createNode("curve::2.0", "draw"); cv.setInput(0, f)
    nm = obj.createNode("name", "panel_name"); nm.setInput(0, cv)
    print("Name SOP parms: class menu", nm.parm("class").menuItems(), "| attribname default", nm.parm("attribname").eval())
    nm.parm("attribname").set("panel"); nm.parm("class").set(tok(nm.parm("class"), "prim")); nm.parm("name1").set("front")
    g = nm.geometry()
    print("after Name SOP: prim attribs", [a.name() for a in g.primAttribs()], "values", sorted(set(p.attribValue("panel") for p in g.prims())), "errors", nm.errors())


section("G4 panel name from a Name SOP after Curve SOP 2.0", g4)


def g5():
    global EDGELEN
    for el in (0.03, 0.0135, 0.0068):
        EDGELEN = el
        ch = Chain("g5_%d" % round(el * 10000), HERE + "/outlines.bgeo.sc", ANCHORS)
        n = len(ch.flat.geometry().points())
        frames = 20
        for f in range(1, 4):
            hou.setFrame(f); ch.drape.cook()
        t0 = time.time()
        for f in range(4, frames + 1):
            hou.setFrame(f); ch.drape.cook()
        dt = (time.time() - t0) / (frames - 3)
        g = ch.drape.geometry(0)
        g.saveToFile(HERE + "/g5_cloth.bgeo.sc"); ch.drape.geometry(1).saveToFile(HERE + "/g5_con.bgeo.sc")
        fg = ch.obj.createNode("file"); fg.parm("file").set(HERE + "/g5_cloth.bgeo.sc")
        fc = ch.obj.createNode("file"); fc.parm("file").set(HERE + "/g5_con.bgeo.sc")
        br = ch.obj.createNode("vellumbrush"); br.setInput(0, fg); br.setInput(1, fc); br.setInput(2, ch.body)
        br.parm("simmode").set("settle"); br.parm("omitdynamics").set(0)
        for _ in range(3):
            br.parm("simframe").set(br.parm("simframe").eval() + 1); br.cook()
        t0 = time.time()
        for _ in range(10):
            br.parm("simframe").set(br.parm("simframe").eval() + 1); br.cook()
        bt = (time.time() - t0) / 10
        print("edge length %.4f -> %6d points: Vellum Drape %.3f s/frame, Vellum Brush %.3f s/step (errors %s %s)" % (el, n, dt, bt, ch.drape.errors(), br.errors()))
    EDGELEN = 0.03


section("G5 speed against point count (headless)", g5)
