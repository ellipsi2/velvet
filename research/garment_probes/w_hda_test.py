"""Probe W (hython, fresh process): do the three Garment assets reproduce probe D, and do they behave as the plan says?

The assets come from houdini/otls/garment_tools.hdalc through the repo's package file; nothing is installed by hand.
W0 the node types exist            W1 = D1 (4 seams, Drape by channel references)     W2 = D2 (knot inserted upstream)
W3 = D3 (mirrored panel)           W4 parameter edits recook, errors on the asset node, edge length follows, Mesh without Sew
W5 the shelf tool's stored script builds a chain that drapes
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython w_hda_test.py   (reference numbers: d_design.out)"""
import hou, os, re, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
os.environ["SECTIONS"] = "__none__"                         # load d_design's helpers without running its sections
D = {}
exec(compile(open(HERE + "/d_design.py", encoding="utf-8").read().replace("os.path.abspath(__file__)", repr(HERE + "/d_design.py")), "d_design.py", "exec"), D)
import garment_tools as gt

SOP = hou.sopNodeTypeCategory()
DC = D["Chain"]                                             # its report functions work on any object with the same fields


class Chain:
    """Same network as d_design.Chain, with the three assets in place of the loose nodes."""

    def __init__(self, name, outlines_file, anchors, back_panel="back", back_shift=-0.7):
        obj = self.obj = hou.node("/obj").createNode("geo", name)
        self.back_shift = back_shift
        self.src = obj.createNode("file", "outlines"); self.src.parm("file").set(outlines_file)
        self.edges = obj.createNode("garment_edges", "garment_edges"); self.edges.setInput(0, self.src)
        self.sew = obj.createNode("garment_sew", "garment_sew"); self.sew.setInput(0, self.edges)
        self.sew.parm("seams").set(len(anchors))
        for i, (a, b) in enumerate(anchors, 1):
            self.sew.parm("panela%d" % i).set(a[0]); self.sew.parmTuple("posa%d" % i).set(a[1])
            self.sew.parm("panelb%d" % i).set(b[0]); self.sew.parmTuple("posb%d" % i).set(b[1])
        self.flat = self.be = self.sg = obj.createNode("garment_mesh", "garment_mesh"); self.flat.setInput(0, self.sew)
        self.vc = obj.createNode("vellumconstraints", "cloth"); self.vc.setInput(0, self.flat); self.vc.parm("constrainttype").set("cloth")
        xf = obj.createNode("xform", "place_front"); xf.setInput(0, self.vc, 0)
        xf.parm("grouptype").set("prims"); xf.parm("group").set("@panel=front"); xf.parmTuple("t").set((0, 0, 0.2))
        xb = obj.createNode("xform", "place_back"); xb.setInput(0, xf)
        xb.parm("grouptype").set("prims"); xb.parm("group").set("@panel=" + back_panel); xb.parmTuple("t").set((back_shift, 0, -0.2))
        self.body = obj.createNode("sphere", "body")
        self.body.parm("type").set("polymesh"); self.body.parmTuple("rad").set(D["RAD"]); self.body.parmTuple("t").set(D["C"])
        self.body.parm("rows").set(40); self.body.parm("cols").set(40)
        dr = self.drape = obj.createNode("vellumdrape", "drape")
        dr.setInput(0, xb); dr.setInput(1, self.vc, 1); dr.setInput(2, self.body)
        dr.parm("doweld").set(1); dr.parm("numseam").set(gt.SLOTS)
        for i in range(1, gt.SLOTS + 1):
            dr.parm("seam_group%d" % i).set('`details("../%s", "seam%d_a")`' % (self.flat.name(), i - 1))
            dr.parm("seam_target%d" % i).set('`details("../%s", "seam%d_b")`' % (self.flat.name(), i - 1))
            dr.parm("seam_enable%d" % i).setExpression('%d <= detail("../%s", "numseams", 0)' % (i, self.flat.name()))

    pairs, run, seam_groups, seam_report, stats = DC.pairs, DC.run, DC.seam_groups, DC.seam_report, DC.stats

    def sewn(self, extra=()):
        return sorted(tuple(p.attribValue(k) for k in ("panel", "edge") + tuple(extra)) for p in self.sew.geometry().prims() if p.attribValue("seam") >= 0)


ONLY = [x for x in os.environ.get("W", "").split(",") if x]              # e.g. W=W5 runs one section (W2 and W4 need W1)


def section(title, fn):
    if ONLY and title.split()[0] not in ONLY:
        return
    print("\n=== " + title)
    t0 = time.time()
    try:
        fn()
    except Exception:
        traceback.print_exc()
    print("    (%.1f s)" % (time.time() - t0))


state = {}


def w0():
    print("licence", hou.licenseCategory(), "| VELVET_ROOT", hou.getenv("VELVET_ROOT"))
    for n in ("garment_edges", "garment_sew", "garment_mesh"):
        t = hou.nodeType(SOP, n)
        print("  %s: %s" % (n, "MISSING" if t is None else "%s, file %s, parms %s" % (t.description(), t.definition().libraryFilePath(), [p.name() for p in t.parmTemplateGroup().entries()])))


def w1():
    ch = state["chain"] = Chain("garment_hda", HERE + "/outlines.bgeo.sc", D["ANCHORS"])
    flat = ch.flat.geometry()
    print("sew errors", ch.sew.errors(), "| seam attrs on edges", ch.sewn(("seam", "seamside", "rev")))
    print("mesh pts", len(flat.points()), "errors", ch.flat.errors(), "numseams", flat.attribValue("numseams"))
    for row in ch.seam_report():
        print("  ", row)
    dr = ch.drape
    print("drape slots: enabled", [dr.parm("seam_enable%d" % i).eval() for i in range(1, gt.SLOTS + 1)])
    print("drape slot 1..5 group parms evaluate to", [(dr.parm("seam_group%d" % i).eval(), dr.parm("seam_target%d" % i).eval()) for i in range(1, 6)])
    t0 = time.time()
    g = ch.run(60)
    print("drape f60:", ch.stats(g, ch.pairs()), "| %.2f s/frame | errors %s warnings %s" % ((time.time() - t0) / 60, dr.errors(), dr.warnings()))
    print("welded points", sum(1 for p in g.points() if p.attribValue("weld") >= 0))


def w2():
    ch = state["chain"]
    before = ch.sewn()
    ch.src.parm("file").set(HERE + "/outlines_knot.bgeo.sc")
    print("edges per panel 6 -> %d ; sewn edge indices before %s" % (len(ch.sew.geometry().prims()) // 2, before))
    print("                          sewn edge indices after  %s" % ch.sewn())
    for row in ch.seam_report():
        print("  ", row)
    g = ch.run(60)
    print("drape f60 (Sew and Drape untouched):", ch.stats(g, ch.pairs()), ch.drape.errors())
    ch.src.parm("file").set(HERE + "/outlines.bgeo.sc")


def w3():
    for rev_nml in (1, 0):
        ch = Chain("mirror_hda_reversenml%d" % rev_nml, HERE + "/outline_front.bgeo.sc", D["seams_for"]("front_m"), back_panel="front_m")
        mir = ch.obj.createNode("mirror", "mirror_panel"); mir.setInput(0, ch.src)
        mir.parmTuple("origin").set((0.6, 0, 0)); mir.parm("consolidatepts").set(0); mir.parm("reversenml").set(rev_nml)
        mir.parm("createoutputgroup").set(1); mir.parm("outputgroup").set("mirrored")
        ren = ch.obj.createNode("attribwrangle", "name_mirrored"); ren.setInput(0, mir)
        ren.parm("class").set("primitive"); ren.parm("snippet").set('if (inprimgroup(0, "mirrored", @primnum)) s@panel += "_m";')
        ch.edges.setInput(0, ren)
        print("Mirror reversenml=%d: panels %s, edges reversed by Sew %s, errors %s %s" % (
            rev_nml, sorted(set(p.attribValue("panel") for p in ch.sew.geometry().prims())),
            sorted((p.attribValue("panel"), p.attribValue("edge")) for p in ch.sew.geometry().prims() if p.attribValue("rev")), ch.sew.errors(), ch.flat.errors()))
        for row in ch.seam_report():
            print("  ", row)
        g = ch.run(40)
        print("   drape f40:", ch.stats(g, ch.pairs()), ch.drape.errors())


def errs(node):
    try:
        node.cook()
    except hou.Error:
        pass
    return node.errors(), node.warnings()


def w4():
    ch = state["chain"]; sew, mesh = ch.sew, ch.flat
    hou.setFrame(1)
    n0 = len(mesh.geometry().points())
    # a) parameter edits must reach downstream without a forced cook
    sew.parm("seams").set(3)
    a = (mesh.geometry().attribValue("numseams"), ch.drape.parm("seam_enable4").eval(), ch.sewn())
    sew.parm("seams").set(4)                               # the 4th instance comes back with default values (empty panel names)
    b = errs(sew)
    for nm, v in (("panela4", "front"), ("panelb4", "back")):
        sew.parm(nm).set(v)
    sew.parmTuple("posa4").set((0.06, 1)); sew.parmTuple("posb4").set((0.06, 1))
    c = (mesh.geometry().attribValue("numseams"), ch.drape.parm("seam_enable4").eval(), errs(sew)[0], ch.sewn())
    print("a) seams 4 -> 3: mesh numseams %s, drape slot 4 enabled %s, sewn edges %s" % a)
    print("   seams 3 -> 4 with an empty instance: sew errors/warnings %s" % (b,))
    print("   instance filled in again: mesh numseams %s, slot 4 enabled %s, sew errors %s, sewn edges %s" % c)
    sew.parmTuple("posa3").set((0.06, 1))                  # seam 3 now names the edge seam 4 already uses
    d = (errs(sew), errs(mesh)[0], mesh.geometry() is None)
    sew.parmTuple("posa3").set((0.94, 1))
    print("   position edited so two seams share an edge: sew %s | mesh errors %s (no geometry: %s) | after undoing the edit: sew %s, mesh pts %d" % (d + (errs(sew)[0], len(mesh.geometry().points()))))
    sew.parm("panelb2").set("bacc")
    print("   missing panel name: sew %s | mesh errors %s" % (errs(sew), errs(mesh)[0]))
    sew.parm("panelb2").set("back")
    # b) edge length: one value moves both nodes
    e0 = (sew.parm("edgelen").eval(), mesh.parm("edgelen").eval(), n0)
    sew.parm("edgelen").set(0.015)
    e1 = (sew.parm("edgelen").eval(), mesh.parm("edgelen").eval(), len(mesh.geometry().points()))
    seam = ch.seam_report()[0]
    sew.parm("edgelen").set(0.03)
    print("b) edge length (sew, mesh, mesh pts): %s -> %s -> back %s | at 0.015: %s" % (e0, e1, (sew.parm("edgelen").eval(), mesh.parm("edgelen").eval(), len(mesh.geometry().points())), seam))
    # c) Mesh straight after Edges, no Sew
    m2 = ch.obj.createNode("garment_mesh", "mesh_without_sew"); m2.setInput(0, ch.edges)
    g = m2.geometry()
    print("c) Garment Mesh without Garment Sew: errors %s, pts %d, panels %s, numseams %s, edge length %s, groups %s ordered %s" % (
        errs(m2), len(g.points()), sorted(set(p.attribValue("panel") for p in g.prims())), g.attribValue("numseams"), m2.parm("edgelen").eval(),
        sorted(x.name() for x in g.pointGroups())[:4], all(x.isOrdered() for x in g.pointGroups())))
    # d) Garment Edges on outlines without a panel name
    box = ch.obj.createNode("grid", "no_panel_name"); box.parm("orient").set("xy"); box.parm("rows").set(2); box.parm("cols").set(2)
    e2 = ch.obj.createNode("garment_edges", "edges_without_name"); e2.setInput(0, box)
    print("d) Garment Edges without a panel attribute: %s" % (errs(e2),))
    nm = ch.obj.createNode("name", "named"); nm.setInput(0, box); nm.parm("attribname").set("panel"); nm.parm("class").set("primitive"); nm.parm("name1").set("sq")
    e2.setInput(0, nm)
    print("   same grid with Name SOP (panel=sq): errors %s, edges %s" % (errs(e2), sorted((p.attribValue("panel"), p.attribValue("edge"), round(p.intrinsicValue("measuredperimeter"), 3)) for p in e2.geometry().prims())))


def w5():
    src = open(gt.SHELF_FILE, encoding="utf-8").read()
    script = re.search(r'<script scriptType="python"><!\[CDATA\[(.*?)\]\]></script>', src, re.S).group(1)
    try:
        tool = hou.shelves.tools().get("garment_chain")
        print("hou.shelves has the tool: %s | its script equals the file's: %s" % (tool is not None, tool is not None and tool.script().strip() == script.strip()))
        if tool is not None:
            script = tool.script()
    except Exception as e:
        print("hou.shelves not usable here (%s); running the script text from the shelf file" % e)
    before = set(n.path() for n in hou.node("/obj").children())
    exec(script, {})
    new = sorted(n.path() for n in hou.node("/obj").children() if n.path() not in before)
    print("tool script created", new)
    made = hou.node([p for p in new if "garment" in p][0])
    made.node("OUT").cook()
    print("the shelf chain's garment object: %s | errors %s | OUT %d points" % (
        [n.name() + ":" + n.type().name() for n in made.children()], [(n.name(), n.errors()) for n in made.children() if n.errors()], len(made.node("OUT").geometry().points())))
    old = gt.make_chain(workspace=False, solver="vellum")   # the Vellum route, which the shelf tool made before plan 5.7: the checks below are for it
    pat, sim = hou.node(old["pattern"]), hou.node(old["garment"])
    bad = [(n.path(), n.errors()) for o in (pat, sim) for n in o.children() if errs(n)[0]]
    mesh, om, dr = pat.node("garment_mesh"), sim.node("from_pattern"), sim.node("drape")
    g = mesh.geometry()
    print("node errors %s | mesh pts %d, panels %s, numseams %d, seams %s | drape slots enabled %d, slot 1 %s" % (
        bad, len(g.points()), sorted(set(p.attribValue("panel") for p in g.prims())), g.attribValue("numseams"),
        [(g.attribValue("seam%d_a" % i), g.attribValue("seam%d_b" % i)) for i in range(g.attribValue("numseams"))],
        sum(dr.parm("seam_enable%d" % i).eval() for i in range(1, gt.SLOTS + 1)), (dr.parm("seam_group1").eval(), dr.parm("seam_target1").eval())))
    out = sim.node("OUT")
    for f in range(1, 61):
        hou.setFrame(f); out.cook()
    dg, omg = dr.geometry(0), om.geometry()
    gaps = []
    for i in range(omg.attribValue("numseams")):
        A = dg.findPointGroup(omg.attribValue("seam%d_a" % i)).points(); B = dg.findPointGroup(omg.attribValue("seam%d_b" % i)).points()
        gaps.append((len(A), len(B), max((a.position() - b.position()).length() for a, b in zip(A, B))))
    og = out.geometry()
    print("drape f60: seams (ptsA, ptsB, max gap) %s | drape pts %d -> OUT after Apply Welds %d pts | OUT y %.3f..%.3f | errors %s %s" % (
        [(a, b, round(c, 5)) for a, b, c in gaps], len(dg.points()), len(og.points()), og.boundingBox().minvec()[1], og.boundingBox().maxvec()[1], dr.errors(), out.errors()))
    # add a seam on the Sew node only: the drape must follow without any script
    sew = pat.node("garment_sew"); hou.setFrame(1)
    n = sew.parm("seams").eval() + 1                       # the hems, front to back
    sew.parm("seams").set(n); sew.parm("panela%d" % n).set("front"); sew.parmTuple("posa%d" % n).set((0.8, 0)); sew.parm("panelb%d" % n).set("back"); sew.parmTuple("posb%d" % n).set((0.8, 0))
    print("seam %d added on Garment Sew: sew errors %s | drape slots enabled %d, slot %d %s" % (
        n, errs(sew)[0], sum(dr.parm("seam_enable%d" % i).eval() for i in range(1, gt.SLOTS + 1)), n, (dr.parm("seam_group%d" % n).eval(), dr.parm("seam_target%d" % n).eval())))


section("W0 node types from the package, nothing installed by hand", w0)
section("W1 = D1: anchor seams from the multiparm, Drape by channel references", w1)
section("W2 = D2: knot inserted upstream", w2)
section("W3 = D3: mirrored panel", w3)
section("W4 edits recook, errors on the asset node, edge length, Mesh without Sew, Edges without a name", w4)
section("W5 shelf tool script", w5)
