"""Probe B: node-based garment chain, built from native SOPs + small VEX wrangles.

Bezier outlines (what Curve SOP 2.0 outputs) -> one curve per edge -> seam attributes -> pairwise resample
-> per-panel Planar Patch from Curves (For-Each) -> Vellum Constraints -> arrange (P only) -> Vellum Drape
-> Vellum Post-Process.  Saves prototype.hiplc next to this file.
Run: hython b_chain.py"""
import hou, os, math, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
EDGELEN = 0.03
obj = hou.node("/obj").createNode("geo", "garment")


def menu_token(parm, *words):
    items = parm.menuItems()
    for w in words:
        for it in items:
            if w in it.lower():
                return it
    raise RuntimeError("no menu item %s in %s: %s" % (words, parm.name(), items))


# ---------------------------------------------------------------- 1. outlines (stand-in for Curve SOP 2.0 output)
def outline(geo, name, knots, bulge):
    """Closed cubic Bezier through knots; bulge[i] offsets the handles of edge i (knot i -> i+1)."""
    n = len(knots)
    prim = geo.createBezierCurve(3 * n, is_closed=True, order=4)
    vs = prim.vertices()
    for i in range(n):
        a, b = hou.Vector3(knots[i]), hou.Vector3(knots[(i + 1) % n])
        off = hou.Vector3(bulge.get(i, (0, 0, 0)))
        vs[3 * i].point().setPosition(a)
        vs[3 * i + 1].point().setPosition(a + (b - a) / 3.0 + off)
        vs[3 * i + 2].point().setPosition(a + (b - a) * 2.0 / 3.0 + off)
    prim.setAttribValue("panel", name)


g = hou.Geometry()
g.addAttrib(hou.attribType.Prim, "panel", "")
#           hem        side R      shoulder R   neck (curved)  shoulder L  side L
outline(g, "front", [(0, 0, 0), (0.5, 0, 0), (0.5, 0.6, 0), (0.35, 0.6, 0), (0.15, 0.6, 0), (0, 0.6, 0)], {3: (0, -0.08, 0)})
outline(g, "back", [(0.7, 0, 0), (1.2, 0, 0), (1.2, 0.6, 0), (1.03, 0.6, 0), (0.87, 0.6, 0), (0.7, 0.6, 0)], {3: (0, -0.03, 0)})
g.saveToFile(HERE + "/outlines.bgeo.sc")
src = obj.createNode("file", "outlines")
src.parm("file").set("$HIP/outlines.bgeo.sc")
hou.hipFile.save(HERE + "/prototype.hiplc")
print("1 outlines: prims", len(src.geometry().prims()), "types", set(p.type().name() for p in src.geometry().prims()),
      "attribs", [a.name() for a in src.geometry().primAttribs()])

# ---------------------------------------------------------------- 2. one curve per edge: Carve at all breakpoints
carve = obj.createNode("carve", "split_at_knots")
carve.setInput(0, src)
for name, val in (("firstu", 1), ("domainu1", 0), ("secondu", 1), ("domainu2", 1), ("onlybreakpoints1", 1),
                  ("allubreakpoints", 1), ("keepin", 1), ("keepout", 1)):
    if carve.parm(name):
        carve.parm(name).set(val)
cg = carve.geometry()
print("2 carve at all breakpoints: prims", len(cg.prims()) if cg else None, "errors", carve.errors(),
      "types", set(p.type().name() for p in cg.prims()) if cg else None,
      "panel kept", sorted(set(p.attribValue("panel") for p in cg.prims())) if cg else None)
if not cg or len(cg.prims()) != 12:
    # fallback: split the closed Bezier into spans in VEX (unit u is uniform over the spans)
    print("  carve did not give 12 spans -> VEX span split")
    carve = obj.createNode("attribwrangle", "split_at_knots_vex")
    carve.setInput(0, src)
    carve.parm("class").set(menu_token(carve.parm("class"), "detail"))
    carve.parm("snippet").set('''
int np = nprimitives(0);
for (int p = 0; p < np; p++) {
    int spans = len(primvertices(0, p)) / 3;
    string pn = prim(0, "panel", p);
    for (int s = 0; s < spans; s++) {
        int q = addprim(0, "polyline");
        for (int k = 0; k <= 64; k++)
            addvertex(0, q, addpoint(0, primuv(0, "P", p, set((s + k / 64.0) / spans, 0, 0))));
        setprimattrib(0, "panel", q, pn);
    }
    removeprim(0, p, 1);
}
''')
    cg = carve.geometry()
    ends = [tuple(round(x, 4) for x in p.vertices()[0].point().position()) for p in cg.prims()]
    print("  VEX split: prims", len(cg.prims()), "errors", carve.errors(), "span start points", ends)

edge = obj.createNode("attribwrangle", "edge_index")
edge.setInput(0, carve)
edge.parm("class").set(menu_token(edge.parm("class"), "prim"))
edge.parm("snippet").set('int prims[] = findattribval(0, "prim", "panel", s@panel);\ni@edge = find(prims, @primnum);')
print("  edge index per panel", {pn: [p.attribValue("edge") for p in edge.geometry().prims() if p.attribValue("panel") == pn] for pn in ("front", "back")})
print("  edge lengths", {(p.attribValue("panel"), p.attribValue("edge")): round(p.intrinsicValue("measuredperimeter"), 4) for p in edge.geometry().prims()})

# ---------------------------------------------------------------- 3. seams as attributes (what a Sew HDA's multiparm would write)
SEAMS = [("front", 1, "back", 1), ("front", 5, "back", 5), ("front", 2, "back", 2), ("front", 4, "back", 4)]
sew = obj.createNode("attribwrangle", "sew")
sew.setInput(0, edge)
sew.parm("class").set(menu_token(sew.parm("class"), "detail"))
sew.parm("snippet").set('''
string pa[] = {%s}; int ea[] = {%s}; string pb[] = {%s}; int eb[] = {%s};
float edgelen = %f;
addprimattrib(0, "seam", -1); addprimattrib(0, "seamside", 0); addprimattrib(0, "segs", 1);
int np = nprimitives(0);
for (int p = 0; p < np; p++) {
    float L = primintrinsic(0, "measuredperimeter", p);
    setprimattrib(0, "segs", p, max(1, int(ceil(L / edgelen - 1e-6))));
}
for (int i = 0; i < len(pa); i++) {
    int a = -1, b = -1;
    for (int p = 0; p < np; p++) {
        string pn = prim(0, "panel", p); int e = prim(0, "edge", p);
        if (pn == pa[i] && e == ea[i]) a = p;
        if (pn == pb[i] && e == eb[i]) b = p;
    }
    if (a < 0 || b < 0) { error("seam %%d: edge not found", i); continue; }
    float L = max(primintrinsic(0, "measuredperimeter", a), primintrinsic(0, "measuredperimeter", b));
    int n = max(1, int(ceil(L / edgelen - 1e-6)));
    setprimattrib(0, "seam", a, i); setprimattrib(0, "seamside", a, 0); setprimattrib(0, "segs", a, n);
    setprimattrib(0, "seam", b, i); setprimattrib(0, "seamside", b, 1); setprimattrib(0, "segs", b, n);
}
''' % (", ".join('"%s"' % s[0] for s in SEAMS), ", ".join(str(s[1]) for s in SEAMS),
       ", ".join('"%s"' % s[2] for s in SEAMS), ", ".join(str(s[3]) for s in SEAMS), EDGELEN))
print("3 sew attrs: errors", sew.errors(), {(p.attribValue("panel"), p.attribValue("edge")): (p.attribValue("seam"), p.attribValue("segs")) for p in sew.geometry().prims()})

# ---------------------------------------------------------------- 4. resample every edge to its segment count (arc length)
rs = obj.createNode("attribwrangle", "resample_edges")
rs.setInput(0, sew)
rs.parm("class").set(menu_token(rs.parm("class"), "detail"))
rs.parm("snippet").set('''
int np = nprimitives(0);
for (int p = 0; p < np; p++) {
    int n = prim(0, "segs", p);
    int M = 256;
    vector pos[]; float cum[]; resize(pos, M + 1); resize(cum, M + 1);
    for (int k = 0; k <= M; k++) {
        pos[k] = primuv(0, "P", p, set(float(k) / M, 0, 0));
        cum[k] = k == 0 ? 0 : cum[k - 1] + distance(pos[k], pos[k - 1]);
    }
    int q = addprim(0, "polyline");
    int k = 0;
    for (int j = 0; j <= n; j++) {
        float t = cum[M] * j / n;
        while (k < M - 1 && cum[k + 1] < t) k++;
        float seg = cum[k + 1] - cum[k];
        float f = seg > 0 ? clamp((t - cum[k]) / seg, 0, 1) : 0;
        addvertex(0, q, addpoint(0, lerp(pos[k], pos[k + 1], f)));
    }
    string pn = prim(0, "panel", p);
    setprimattrib(0, "panel", q, pn);
    setprimattrib(0, "edge", q, int(prim(0, "edge", p)));
    setprimattrib(0, "seam", q, int(prim(0, "seam", p)));
    setprimattrib(0, "seamside", q, int(prim(0, "seamside", p)));
    removeprim(0, p, 1);
}
''')
rg = rs.geometry()
print("4 resample: errors", rs.errors(), "prims", len(rg.prims()), "points per edge",
      {(p.attribValue("panel"), p.attribValue("edge")): len(p.vertices()) for p in rg.prims()})
for i in range(len(SEAMS)):
    pair = [p for p in rg.prims() if p.attribValue("seam") == i]
    print("   seam", i, [(p.attribValue("panel"), p.attribValue("edge"), len(p.vertices()), round(p.intrinsicValue("measuredperimeter"), 4)) for p in pair])

# native alternative for step 4: can Resample SOP give an exact segment count on a Bezier span?
try:
    r2 = obj.createNode("resample", "native_resample_check")
    r2.setInput(0, sew)
    r2.parm("dolength").set(0); r2.parm("dosegs").set(1); r2.parm("segs").set(7)
    counts = sorted(set(len(p.vertices()) for p in r2.geometry().prims()))
    neck = [p for p in r2.geometry().prims() if p.attribValue("panel") == "front" and p.attribValue("edge") == 3][0]
    ymin = min(v.point().position()[1] for v in neck.vertices())
    print("   Resample SOP segs=7 on Bezier spans: vertices per prim", counts, "neck lowest y %.4f (flat would be 0.6)" % ymin,
          "attribs kept", [a.name() for a in r2.geometry().primAttribs()])
except Exception:
    traceback.print_exc()

# ---------------------------------------------------------------- 5. mesh each panel: For-Each panel -> Fuse -> Planar Patch from Curves
bb = obj.createNode("block_begin", "foreach_panel_begin")
bb.setInput(0, rs)
be = obj.createNode("block_end", "foreach_panel_end")
print("5 block menus begin.method", bb.parm("method").menuItems(), "end.itermethod", be.parm("itermethod").menuItems(),
      "end.method", be.parm("method").menuItems(), "end.class", be.parm("class").menuItems())
bb.parm("method").set(menu_token(bb.parm("method"), "piece"))
bb.parm("blockpath").set("../" + be.name())
fuse = obj.createNode("fuse::2.0", "fuse_corners")
fuse.setInput(0, bb)
pp = obj.createNode("planarpatchfromcurves", "patch")
pp.setInput(0, fuse)
pp.parm("plane").set("xy")
pp.parm("doresample").set(0)
pp.parm("edgelen").set(EDGELEN)
pp.parm("dogroup").set(1)
pp.parm("seamgroup").set('`prims("../%s", 0, "panel")`_e' % fuse.name())
pp.parm("dopatchname").set(1)
pp.parm("patchname").set('`prims("../%s", 0, "panel")`' % fuse.name())
be.setInput(0, pp)
be.parm("itermethod").set(menu_token(be.parm("itermethod"), "piece"))
be.parm("method").set(menu_token(be.parm("method"), "merge"))
be.parm("class").set(menu_token(be.parm("class"), "prim"))
be.parm("useattrib").set(1)
be.parm("attrib").set("panel")
be.parm("blockpath").set("../" + bb.name())
be.parm("templatepath").set("../" + bb.name())
tag = obj.createNode("attribwrangle", "pattern_coords")
tag.setInput(0, be)
tag.parm("class").set(menu_token(tag.parm("class"), "point"))
tag.parm("snippet").set('v@pattern = @P;\nv@uv = set(@P.x, @P.y, 0);')
# Planar Patch writes the patch name as a POINT attribute; make it a primitive attribute for grouping
pan = obj.createNode("attribwrangle", "panel_on_prims")
pan.setInput(0, tag)
pan.parm("class").set(menu_token(pan.parm("class"), "prim"))
pan.parm("snippet").set('s@panel = point(0, "patch", primpoint(0, @primnum, 0));')
tag = pan
mg = tag.geometry()
print("  materialuv vs P", [(tuple(round(x, 3) for x in mg.point(i).attribValue("materialuv")), tuple(round(x, 3) for x in mg.point(i).position())) for i in (0, 700)])
print("  mesh errors", be.errors(), pp.errors(), "pts", len(mg.points()), "prims", len(mg.prims()),
      "prim attribs", [a.name() for a in mg.primAttribs()], "point attribs", [a.name() for a in mg.pointAttribs()])
groups = {gr.name(): len(gr.points()) for gr in mg.pointGroups()}
print("  groups", groups)
print("  area by patch", {n: round(sum(p.intrinsicValue("measuredarea") for p in mg.prims() if p.attribValue("panel") == n), 4) for n in ("front", "back")})
ok = True
for i, (pa, ea, pb, eb) in enumerate(SEAMS):
    ca, cb = groups.get("%s_e%d" % (pa, ea)), groups.get("%s_e%d" % (pb, eb))
    ok &= ca is not None and ca == cb
    print("   seam", i, "%s_e%d" % (pa, ea), ca, "<->", "%s_e%d" % (pb, eb), cb)
print("  SEAM COUNTS EQUAL:", ok)

# ---------------------------------------------------------------- 6. cloth constraints on the flat mesh
vc = obj.createNode("vellumconstraints", "cloth")
vc.setInput(0, tag)
vc.parm("constrainttype").set("cloth")
flat = vc.geometry(0)
cgeo = vc.geometry(1)
pairs = []
for p in cgeo.prims():
    if p.attribValue("type") == "distance":
        a, b = [v.point().number() for v in p.vertices()][:2]
        pairs.append((a, b, p.attribValue("restlength")))
print("6 constraints", len(cgeo.prims()), "distance", len(pairs))

# per-panel fabric: does a primitive group restrict the constraints?
try:
    vcf = obj.createNode("vellumconstraints", "cloth_front_only")
    vcf.setInput(0, tag)
    vcf.parm("constrainttype").set("cloth")
    vcf.parm("grouptype").set(menu_token(vcf.parm("grouptype"), "prim"))
    vcf.parm("group").set("@panel=front")
    n_front = len(vcf.geometry(1).prims())
    print("   group '@panel=front' restricts constraints:", n_front, "of", len(cgeo.prims()), vcf.errors())
except Exception:
    traceback.print_exc()

# ---------------------------------------------------------------- 7. arrange: move P only, after the constraints
xf_f = obj.createNode("xform", "place_front")
xf_f.setInput(0, vc, 0)
xf_f.parm("grouptype").set(menu_token(xf_f.parm("grouptype"), "prim"))
xf_f.parm("group").set("@panel=front")
xf_f.parmTuple("t").set((0, 0, 0.2))
xf_b = obj.createNode("xform", "place_back")
xf_b.setInput(0, xf_f)
xf_b.parm("grouptype").set(menu_token(xf_b.parm("grouptype"), "prim"))
xf_b.parm("group").set("@panel=back")
xf_b.parmTuple("t").set((-0.7, 0, -0.2))
ag = xf_b.geometry()
zs = {n: sorted(set(round(pt.position()[2], 3) for pr in ag.prims() if pr.attribValue("panel") == n for pt in pr.points())) for n in ("front", "back")}
print("7 arrange: z per panel", zs, xf_f.errors(), xf_b.errors())

body = obj.createNode("sphere", "body")
body.parm("type").set(menu_token(body.parm("type"), "polymesh", "poly"))
body.parmTuple("rad").set((0.19, 0.4, 0.11))
body.parmTuple("t").set((0.25, 0.25, 0))
for nm in ("rows", "cols"):
    if body.parm(nm):
        body.parm(nm).set(40)
print("  body prims", len(body.geometry().prims()))

# ---------------------------------------------------------------- 8. drape: seams pushed into Vellum Drape's own seam list
dr = obj.createNode("vellumdrape", "drape")
dr.setInput(0, xf_b)
dr.setInput(1, vc, 1)
dr.setInput(2, body)
dr.parm("doweld").set(1)
dr.parm("numseam").set(len(SEAMS))
for i, (pa, ea, pb, eb) in enumerate(SEAMS, 1):
    dr.parm("seam_group%d" % i).set("%s_e%d" % (pa, ea))
    dr.parm("seam_target%d" % i).set("%s_e%d" % (pb, eb))
FRAMES = 60
t0 = time.time()
for f in range(1, FRAMES + 1):
    hou.setFrame(f)
    dr.cook()
    if f == 5:
        t5 = time.time()
dg = dr.geometry(0)
print("8 drape: %d frames, %.3f s/frame after warmup, errors %s warnings %s" % (FRAMES, (time.time() - t5) / (FRAMES - 5), dr.errors(), dr.warnings()))
for i, (pa, ea, pb, eb) in enumerate(SEAMS):
    A = dg.findPointGroup("%s_e%d" % (pa, ea)).points()
    B = dg.findPointGroup("%s_e%d" % (pb, eb)).points()
    gap = max((A[k].position() - B[k].position()).length() for k in range(min(len(A), len(B))))
    print("   seam", i, len(A), len(B), "max gap %.5f" % gap)
r = [(dg.point(a).position() - dg.point(b).position()).length() / L for a, b, L in pairs if L > 0]
print("  edge length / rest: mean %.3f min %.3f max %.3f" % (sum(r) / len(r), min(r), max(r)))
c, rad = hou.Vector3(0.25, 0.25, 0), (0.19, 0.4, 0.11)
imp = [math.sqrt(sum(((p.position()[k] - c[k]) / rad[k]) ** 2 for k in range(3))) for p in dg.points()]
bbx = dg.boundingBox()
print("  min implicit distance to body %.3f (>=1 is outside)" % min(imp), "bbox y %.3f..%.3f z %.3f..%.3f" % (bbx.minvec()[1], bbx.maxvec()[1], bbx.minvec()[2], bbx.maxvec()[2]))
print("  attribs kept through drape: point", [a.name() for a in dg.pointAttribs() if a.name() in ("pattern", "uv", "weld")], "prim", [a.name() for a in dg.primAttribs() if a.name() in ("panel",)])

# ---------------------------------------------------------------- 9. output: apply welds
po = obj.createNode("vellumpostprocess", "apply_welds")
po.setInput(0, dr, 0)
po.setInput(1, dr, 1)
po.parm("doweld").set(1)
og = po.geometry()
print("9 post-process: pts", len(dg.points()), "->", len(og.points()), "uv kept", og.findPointAttrib("uv") is not None or og.findVertexAttrib("uv") is not None, po.errors())
out = obj.createNode("null", "OUT")
out.setInput(0, po)
out.setDisplayFlag(True)
out.setRenderFlag(True)
obj.layoutChildren()
hou.hipFile.save(HERE + "/prototype.hiplc")
print("DONE saved prototype.hiplc")
