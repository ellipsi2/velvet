"""Probe C: feature checks on top of prototype.hiplc (run b_chain.py first).

C1 Vellum Brush keeps the sewn garment together when its own simulation is stepped
C2 pattern edit: carry the draped shape over to a re-meshed pattern
C3 retopology: Quad Remesh in pattern space + carry
C4 parametric: outline width driven by a channel reference to the body
C5 Mirror SOP on edge curves
C6 cut: Clip SOP splits a panel into two sewable panels
C7 Bend SOP after constraints (wrap) / Planar Pleat
Run: hython c_features.py"""
import hou, os, math, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
hou.hipFile.load(HERE + "/prototype.hiplc", suppress_save_prompt=True, ignore_load_warnings=True)
obj = hou.node("/obj/garment")
N = obj.node
SEAMS = [("front", 1, "back", 1), ("front", 5, "back", 5), ("front", 2, "back", 2), ("front", 4, "back", 4)]
C, RAD = (0.25, 0.25, 0), (0.19, 0.4, 0.11)


def tok(parm, *words):
    for w in words:
        for it in parm.menuItems():
            if w in it.lower():
                return it
    raise RuntimeError("no menu item %s in %s" % (words, parm.menuItems()))


def wrangle(name, src, cls, code, inputs=()):
    w = obj.createNode("attribwrangle", name)
    w.setInput(0, src)
    for i, n in enumerate(inputs, 1):
        w.setInput(i, n[0], n[1]) if isinstance(n, tuple) else w.setInput(i, n)
    w.parm("class").set(tok(w.parm("class"), cls))
    w.parm("snippet").set(code)
    return w


def rest_pairs(vc):
    out = []
    for p in vc.geometry(1).prims():
        if p.attribValue("type") == "distance":
            a, b = [v.point().number() for v in p.vertices()][:2]
            out.append((a, b, p.attribValue("restlength")))
    return out


def stats(geo, pairs, seams=SEAMS):
    r = [(geo.point(a).position() - geo.point(b).position()).length() / L for a, b, L in pairs if L > 0]
    gaps = []
    for pa, ea, pb, eb in seams:
        A, B = geo.findPointGroup("%s_e%d" % (pa, ea)), geo.findPointGroup("%s_e%d" % (pb, eb))
        if A and B:
            A, B = A.points(), B.points()
            gaps.append(max((A[k].position() - B[k].position()).length() for k in range(min(len(A), len(B)))))
    imp = min(math.sqrt(sum(((p.position()[k] - C[k]) / RAD[k]) ** 2 for k in range(3))) for p in geo.points())
    bb = geo.boundingBox()
    return "edge/rest mean %.3f min %.3f max %.3f | max seam gap %.5f | body clearance %.3f | y %.3f..%.3f" % (
        sum(r) / len(r), min(r), max(r), max(gaps) if gaps else -1, imp, bb.minvec()[1], bb.maxvec()[1])


def run(node, frames, out=0):
    for f in range(1, frames + 1):
        hou.setFrame(f)
        node.cook()
    return node.geometry(out)


ONLY = [x for x in os.environ.get("SECTIONS", "").split(",") if x]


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


drape, vc, flat = N("drape"), N("cloth"), N("panel_on_prims")
pairs0 = rest_pairs(vc)
draped = run(drape, 60)
print("baseline drape f60:", stats(draped, pairs0))
flat.geometry().saveToFile(HERE + "/stash_flat.bgeo.sc")
draped.saveToFile(HERE + "/stash_draped.bgeo.sc")
drape.geometry(1).saveToFile(HERE + "/stash_draped_constraints.bgeo.sc")
old_flat = obj.createNode("file", "stash_flat"); old_flat.parm("file").set("$HIP/stash_flat.bgeo.sc")
old_draped = obj.createNode("file", "stash_draped"); old_draped.parm("file").set("$HIP/stash_draped.bgeo.sc")


# ------------------------------------------------------------------ C1
def c1():
    # static inputs: the frozen drape result (geometry + constraints), as after Vellum Drape's Freeze / Save to Disk
    fg = obj.createNode("file", "frozen_cloth"); fg.parm("file").set("$HIP/stash_draped.bgeo.sc")
    fc = obj.createNode("file", "frozen_constraints"); fc.parm("file").set("$HIP/stash_draped_constraints.bgeo.sc")
    kinds = {}
    for p in fc.geometry().prims():
        kinds[p.attribValue("type")] = kinds.get(p.attribValue("type"), 0) + 1
    print("drape constraint output: types", kinds)
    br = obj.createNode("vellumbrush", "brush")
    br.setInput(0, fg); br.setInput(1, fc); br.setInput(2, N("body"))
    print("brush parms", {p.name(): p.eval() for p in br.parms() if p.name() in ("enablecollisions", "doselfcollisions", "omitdynamics", "simframe", "autostash")})
    br.parm("simmode").set("settle")

    def tick(n):                       # what tickSim() in the brush's viewer state does on every live-simulation step
        br.parm("omitdynamics").set(0)
        for _ in range(n):
            br.parm("simframe").set(br.parm("simframe").eval() + 1)
            br.cook()

    g0 = br.geometry(0)
    p0 = [p.position() for p in g0.points()]
    print("brush start       :", stats(g0, pairs0), "errors", br.errors())
    t0 = time.time()
    tick(40)
    g = br.geometry(0)
    moved = max((g.point(i).position() - p0[i]).length() for i in range(len(p0)))
    print("brush settle x40  :", stats(g, pairs0), "| max point move %.4f | %.3f s/step | errors %s" % (moved, (time.time() - t0) / 40, br.errors()))
    br.parm("gravity_settley").set(br.parm("gravity_settley").eval() * 4)
    tick(40)
    g = br.geometry(0)
    moved = max((g.point(i).position() - p0[i]).length() for i in range(len(p0)))
    print("brush 4x gravity  :", stats(g, pairs0), "| max point move %.4f | gravity %.2f | errors %s" % (moved, br.parm("gravity_settley").eval(), br.errors()))


section("C1 Vellum Brush: step its simulation on the sewn garment", c1)


# ------------------------------------------------------------------ C2
def c2():
    # edit the pattern: hem 10 cm longer on both panels, finer mesh
    g = hou.Geometry(); g.loadFromFile(HERE + "/outlines.bgeo.sc")
    for p in g.points():
        if abs(p.position()[1]) < 1e-6:
            p.setPosition(p.position() + hou.Vector3(0, -0.1, 0))
    for pr in g.prims():           # handles next to the hem knots keep the sides straight
        vs = pr.vertices(); n = len(vs)
        for i in range(n):
            a, b = vs[i].point().position(), vs[(i + 3) % n].point().position()
            if i % 3 == 0:
                vs[(i + 1) % n].point().setPosition(a + (b - a) / 3.0) if abs(a[0] - b[0]) < 1e-6 else None
                vs[(i + 2) % n].point().setPosition(a + (b - a) * 2 / 3.0) if abs(a[0] - b[0]) < 1e-6 else None
    g.saveToFile(HERE + "/outlines_edit.bgeo.sc")
    N("outlines").parm("file").set("$HIP/outlines_edit.bgeo.sc")
    N("sew").parm("snippet").set(N("sew").parm("snippet").eval().replace("float edgelen = 0.030000;", "float edgelen = 0.024000;"))
    N("patch").parm("edgelen").set(0.024)
    newflat = flat.geometry()
    print("re-meshed: pts 1179 ->", len(newflat.points()), "errors", N("foreach_panel_end").errors(), N("sew").errors(),
          "bbox y %.2f..%.2f" % (newflat.boundingBox().minvec()[1], newflat.boundingBox().maxvec()[1]))
    groups = {gr.name(): len(gr.points()) for gr in newflat.pointGroups()}
    print("seam counts still equal:", all(groups["%s_e%d" % (a, ea)] == groups["%s_e%d" % (b, eb)] for a, ea, b, eb in SEAMS))
    pairs1 = rest_pairs(vc)
    # fresh drape from the arrangement, for comparison
    fresh = run(drape, 25)
    print("fresh drape  f25:", stats(fresh, pairs1))
    fresh1 = run(drape, 1)
    # carry: look every new point up in the OLD flat mesh by pattern position, read the OLD draped position
    carry = wrangle("carry_drape", N("place_back"), "point", '''
int pr; vector uvw;
xyzdist(1, "@panel=" + s@patch, v@pattern, pr, uvw);
@P = primuv(2, "P", pr, uvw);
''', inputs=(old_flat, old_draped))
    drape.setInput(0, carry)
    cgeo = carry.geometry()
    print("carried, no sim :", stats(cgeo, pairs1), "errors", carry.errors())
    print("carried drape f1 :", stats(run(drape, 1), pairs1))
    print("carried drape f25:", stats(run(drape, 25), pairs1), drape.errors())


section("C2 pattern edit (hem +10 cm, finer mesh): carry the draped shape", c2)


# ------------------------------------------------------------------ C3
def c3():
    qr = obj.createNode("quadremesh", "retopo_flat")
    qr.setInput(0, flat)
    t0 = time.time()
    qg = qr.geometry()
    if qg is None:
        print("quadremesh errors", qr.errors()); return
    sizes = {}
    for p in qg.prims():
        sizes[len(p.vertices())] = sizes.get(len(p.vertices()), 0) + 1
    print("Quad Remesh on flat panels: %.1f s, prims by vertex count %s, pts %d, errors %s warnings %s" % (
        time.time() - t0, sizes, len(qg.points()), qr.errors(), qr.warnings()))
    print("  attribs kept: point", [a.name() for a in qg.pointAttribs()], "prim", [a.name() for a in qg.primAttribs()], "vertex", [a.name() for a in qg.vertexAttribs()])
    zs = [abs(p.position()[2]) for p in qg.points()]
    print("  still planar: max |z| %.5f" % max(zs))
    cur = run(drape, 25)
    cur.saveToFile(HERE + "/stash_draped2.bgeo.sc")
    flat.geometry().saveToFile(HERE + "/stash_flat2.bgeo.sc")
    f2 = obj.createNode("file", "stash_flat2"); f2.parm("file").set("$HIP/stash_flat2.bgeo.sc")
    d2 = obj.createNode("file", "stash_draped2"); d2.parm("file").set("$HIP/stash_draped2.bgeo.sc")
    lift = wrangle("retopo_draped", qr, "point", '''
int pr; vector uvw;
f@lookup_dist = xyzdist(1, @P, pr, uvw);
v@uv = set(@P.x, @P.y, 0);
@P = primuv(2, "P", pr, uvw);
''', inputs=(f2, d2))
    lg = lift.geometry()
    bb = lg.boundingBox()
    print("  carried to draped shape: errors %s, max lookup distance %.5f, bbox y %.3f..%.3f z %.3f..%.3f" % (
        lift.errors(), max(p.attribValue("lookup_dist") for p in lg.points()), bb.minvec()[1], bb.maxvec()[1], bb.minvec()[2], bb.maxvec()[2]))


section("C3 retopology: Quad Remesh in pattern space, then carry", c3)


# ------------------------------------------------------------------ C4
def c4():
    fit = obj.createNode("xform", "fit_to_body")
    fit.setInput(0, N("outlines"))
    N("split_at_knots").setInput(0, fit)
    fit.parm("sx").setExpression('ch("../body/radx") / 0.19')
    w = []
    for rad in (0.19, 0.24):
        N("body").parm("radx").set(rad)
        g = flat.geometry()
        groups = {gr.name(): len(gr.points()) for gr in g.pointGroups()}
        front = [p.position()[0] for pr in g.prims() if pr.attribValue("panel") == "front" for p in pr.points()]
        eq = all(groups["%s_e%d" % (a, ea)] == groups["%s_e%d" % (b, eb)] for a, ea, b, eb in SEAMS)
        w.append(max(front) - min(front))
        print("body radx %.2f -> front panel width %.4f, pts %d, seam counts equal %s, errors %s" % (rad, w[-1], len(g.points()), eq, N("foreach_panel_end").errors()))
    print("width ratio %.4f (expected %.4f)" % (w[1] / w[0], 0.24 / 0.19))
    N("body").parm("radx").set(0.19)


section("C4 parametric: outline width follows the body through a channel reference", c4)


# ------------------------------------------------------------------ C5
def c5():
    keep = obj.createNode("blast", "only_front_edges")
    keep.setInput(0, N("edge_index"))
    keep.parm("group").set("@panel=front"); keep.parm("negate").set(1)
    keep.parm("grouptype").set(tok(keep.parm("grouptype"), "prim"))
    mir = obj.createNode("mirror", "mirror_panel")
    mir.setInput(0, keep)
    mir.parmTuple("origin").set((-0.1, 0, 0))
    print("mirror parms: dirtype", mir.parm("dirtype").menuItems(), "dir", mir.parmTuple("dir").eval(), "keepOriginal", mir.parm("keepOriginal").eval(),
          "consolidatepts", mir.parm("consolidatepts").eval(), "reversenml", mir.parm("reversenml").eval())
    mir.parm("consolidatepts").set(0)
    mir.parm("createoutputgroup").set(1); mir.parm("outputgroup").set("mirrored")
    ren = wrangle("name_mirrored", mir, "prim", 'if (inprimgroup(0, "mirrored", @primnum)) s@panel += "_m";')
    g = ren.geometry()
    names = {}
    for p in g.prims():
        names.setdefault(p.attribValue("panel"), []).append(p.attribValue("edge"))
    print("after Mirror + rename:", names, "errors", mir.errors(), ren.errors())
    for pn in names:
        e1 = [p for p in g.prims() if p.attribValue("panel") == pn and p.attribValue("edge") == 1][0]
        a, b = e1.positionAtInterior(0, 0) if hasattr(e1, "positionAtInterior") else None, None
        vs = e1.vertices()
        print("   %s edge 1: start %s end %s" % (pn, tuple(round(x, 3) for x in vs[0].point().position()), tuple(round(x, 3) for x in vs[-1].point().position())))


section("C5 Mirror SOP on edge curves", c5)


# ------------------------------------------------------------------ C6
def c6():
    keep = N("only_front_edges")
    dense = obj.createNode("resample", "to_polylines")
    dense.setInput(0, keep)
    dense.parm("dolength").set(1); dense.parm("length").set(0.005)
    clip = obj.createNode("clip::2.0", "cut_panel")
    clip.setInput(0, dense)
    print("clip menus: clipop", clip.parm("clipop").menuItems(), "dirtype", clip.parm("dirtype").menuItems())
    clip.parmTuple("origin").set((0, 0.3, 0)); clip.parmTuple("dir").set((0, 1, 0))
    clip.parm("clipop").set(tok(clip.parm("clipop"), "all", "both", "split"))
    clip.parm("dosplit").set(1)
    clip.parm("useaboveprims").set(1); clip.parm("aboveprims").set("above")
    clip.parm("usebelowprims").set(1); clip.parm("belowprims").set("below")
    cg = clip.geometry()
    print("Clip: prims %d -> %d, errors %s, groups %s, attribs %s" % (len(dense.geometry().prims()), len(cg.prims()), clip.errors(),
          {gr.name(): len(gr.prims()) for gr in cg.primGroups()}, [a.name() for a in cg.primAttribs()]))
    # name the two halves, add the cut line as a new edge on both sides, re-index edges per panel
    cut = wrangle("cut_edge", clip, "detail", '''
int np = nprimitives(0);
int on[];                                   // points lying on the cut line
for (int pt = 0; pt < npoints(0); pt++) { vector P = point(0, "P", pt); if (abs(P.y - 0.3) < 1e-5) append(on, pt); }
for (int p = 0; p < np; p++) {
    string pn = prim(0, "panel", p);
    setprimattrib(0, "panel", p, pn + (inprimgroup(0, "above", p) ? "_up" : "_lo"));
}
vector a = point(0, "P", on[0]); vector b = a;
foreach (int pt; on) { vector P = point(0, "P", pt); if (P.x < a.x) a = P; if (P.x > b.x) b = P; }
foreach (string side; {"front_up", "front_lo"}) {
    int q = addprim(0, "polyline");
    addvertex(0, q, addpoint(0, a)); addvertex(0, q, addpoint(0, b));
    setprimattrib(0, "panel", q, side);
}
setdetailattrib(0, "cutpoints", len(on));
''')
    idx = wrangle("edge_index_cut", cut, "prim", 'int prims[] = findattribval(0, "prim", "panel", s@panel);\ni@edge = find(prims, @primnum);')
    g = idx.geometry()
    print("cut points on line", g.attribValue("cutpoints"), "errors", cut.errors(), "edges per panel",
          {n: sum(1 for p in g.prims() if p.attribValue("panel") == n) for n in sorted(set(p.attribValue("panel") for p in g.prims()))})
    # sew the two cut edges back together (last edge of each half) and mesh both halves with copies of the chain nodes
    n_up = sum(1 for p in g.prims() if p.attribValue("panel") == "front_up") - 1
    n_lo = sum(1 for p in g.prims() if p.attribValue("panel") == "front_lo") - 1
    sew2 = hou.copyNodesTo([N("sew")], obj)[0]
    sew2.setInput(0, idx)
    code = sew2.parm("snippet").eval()
    head_end = code.index("float edgelen")
    sew2.parm("snippet").set('string pa[] = {"front_up"}; int ea[] = {%d}; string pb[] = {"front_lo"}; int eb[] = {%d};\n' % (n_up, n_lo) + code[head_end:])
    rs2 = hou.copyNodesTo([N("resample_edges")], obj)[0]; rs2.setInput(0, sew2)
    blk = hou.copyNodesTo([N("foreach_panel_begin"), N("fuse_corners"), N("patch"), N("foreach_panel_end")], obj)
    by = {n.type().name(): n for n in blk}
    bb, fu, pp, be = by["block_begin"], by["fuse::2.0"], by["planarpatchfromcurves"], by["block_end"]
    fu.setInput(0, bb); pp.setInput(0, fu); be.setInput(0, pp)
    print("copied block:", [n.name() for n in (bb, fu, pp, be)])
    bb.setInput(0, rs2)
    bb.parm("blockpath").set("../" + be.name()); be.parm("blockpath").set("../" + bb.name()); be.parm("templatepath").set("../" + bb.name())
    # copyNodesTo already re-points the `prims("../fuse_corners", ...)` expressions at the copied Fuse node
    print("into loop: panels", sorted(set(p.attribValue("panel") for p in rs2.geometry().prims())), "prims", len(rs2.geometry().prims()), "errors", rs2.errors(), sew2.errors(),
          "| begin", bb.parm("method").eval(), bb.parm("blockpath").eval(), "| end", be.parm("attrib").eval(), be.parm("useattrib").eval(), be.parm("itermethod").eval(), be.parm("blockpath").eval(),
          "| patchname", pp.parm("patchname").unexpandedString(), "->", pp.parm("patchname").eval())
    mg = be.geometry()
    if mg is None:
        print("mesh errors", be.errors(), pp.errors(), rs2.errors(), sew2.errors()); return
    area = {}
    for p in mg.prims():
        nm = mg.point(p.vertices()[0].point().number()).attribValue("patch")
        area[nm] = area.get(nm, 0) + p.intrinsicValue("measuredarea")
    groups = {gr.name(): len(gr.points()) for gr in mg.pointGroups()}
    uncut = sum(p.intrinsicValue("measuredarea") for p in flat.geometry().prims() if p.attribValue("panel") == "front")
    print("meshed halves: area", {k: round(v, 4) for k, v in area.items()}, "sum %.4f (uncut front panel now %.4f)" % (sum(area.values()), uncut), "errors", be.errors(), sew2.errors())
    print("cut seam groups: front_up_e%d = %s, front_lo_e%d = %s" % (n_up, groups.get("front_up_e%d" % n_up), n_lo, groups.get("front_lo_e%d" % n_lo)))


section("C6 cut: Clip SOP splits a panel, the cut becomes a sewable edge on both halves", c6)


# ------------------------------------------------------------------ C7
def c7():
    bend = obj.createNode("bend", "wrap")
    bend.setInput(0, vc, 0)
    names = [p.name() for p in bend.parms()]
    print("bend capture parms", [n for n in names if any(k in n for k in ("origin", "dir", "length", "up", "capture"))])
    bend.parm("group").set("@panel=front"); bend.parm("grouptype").set(tok(bend.parm("grouptype"), "prim"))
    bend.parm("bend").set(180)
    for nm, val in (("upx", 0), ("upy", 0), ("upz", 1), ("originx", 0), ("originy", 0.3), ("originz", 0),
                    ("dirx", 1), ("diry", 0), ("dirz", 0), ("length", 0.5)):
        if bend.parm(nm):
            bend.parm(nm).set(val)
    g = bend.geometry()
    pairs = rest_pairs(vc)
    fr = [p.number() for pr in g.prims() if pr.attribValue("panel") == "front" for p in pr.points()]
    frs = set(fr)
    r = [(g.point(a).position() - g.point(b).position()).length() / L for a, b, L in pairs if a in frs and b in frs and L > 0]
    zs = [g.point(i).position()[2] for i in frs]
    print("Bend 180 deg on front panel: z range %.3f..%.3f (flat was 0), edge/rest mean %.3f min %.3f max %.3f, errors %s" % (
        min(zs), max(zs), sum(r) / len(r), min(r), max(r), bend.errors()))
    pl = obj.createNode("planarpleat", "pleat")
    pl.setInput(0, flat)
    print("pleat type menu", pl.parm("type").menuItems(), "defaults angle", pl.parm("angle").eval(), "inside", pl.parm("inside").eval(), "outside", pl.parm("outside").eval())
    pl.parmTuple("t").set((0.25, 0.3, 0)); pl.parm("postpleat").set(3)
    pg = pl.geometry()
    moved = sum(1 for i, p in enumerate(pg.points()) if (p.position() - flat.geometry().point(i).position()).length() > 1e-6)
    zs = [p.position()[2] for p in pg.points()]
    print("Planar Pleat on flat mesh: points moved %d of %d, z range %.3f..%.3f, errors %s" % (moved, len(pg.points()), min(zs), max(zs), pl.errors()))


section("C7 Bend after constraints, Planar Pleat", c7)
hou.hipFile.save(HERE + "/prototype_features.hiplc")
print("\nDONE saved prototype_features.hiplc")
