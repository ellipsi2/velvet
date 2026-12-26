"""Probe D: the design as proposed, with the gaps of probe B closed.

D0 OpenCL device used by this hython; what Curve SOP 2.0 outputs
D1 chain with seams stored as two pattern-space anchor positions (no edge indices), stable seam group names,
   Vellum Drape driven by channel references only (no Python after the one-time setup)
D2 insert a knot upstream: seams must stay on the same edges without touching Sew or Drape
D3 mirrored panel: seam direction resolved automatically
D4 outline width driven by bbox() of a body MESH
D5 pull: soft-pinned points dragged away from the sewn garment
Run: hython d_design.py   (after b_chain.py and c_features.py)"""
import hou, os, math, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
EDGELEN = 0.03
SLOTS = 16
C, RAD = (0.25, 0.25, 0), (0.19, 0.4, 0.11)


def tok(parm, *words):
    for w in words:
        for it in parm.menuItems():
            if w in it.lower():
                return it
    raise RuntimeError("no menu item %s in %s" % (words, parm.menuItems()))


ONLY = [x for x in os.environ.get("SECTIONS", "").split(",") if x]     # e.g. SECTIONS=D1,D5 (D1 builds the chain the others use)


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


def outline(geo, name, knots, bulge):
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


def write_outlines(path, extra_knot=False, only_front=False):
    g = hou.Geometry()
    g.addAttrib(hou.attribType.Prim, "panel", "")
    f = [(0, 0, 0), (0.5, 0, 0), (0.5, 0.6, 0), (0.35, 0.6, 0), (0.15, 0.6, 0), (0, 0.6, 0)]
    b = [(0.7, 0, 0), (1.2, 0, 0), (1.2, 0.6, 0), (1.03, 0.6, 0), (0.87, 0.6, 0), (0.7, 0.6, 0)]
    neck = 3
    if extra_knot:                      # one more knot in the middle of each hem: every later edge index shifts by one
        f.insert(1, (0.25, 0, 0)); b.insert(1, (0.95, 0, 0)); neck = 4
    outline(g, "front", f, {neck: (0, -0.08, 0)})
    if not only_front:
        outline(g, "back", b, {neck: (0, -0.03, 0)})
    g.saveToFile(path)


class Chain:
    """outlines -> edges -> sew (anchors) -> resample -> mesh -> stable seam groups -> cloth -> arrange -> drape"""

    def __init__(self, name, outlines_file, anchors, back_panel="back", back_shift=-0.7, body=None):
        obj = self.obj = hou.node("/obj").createNode("geo", name)
        self.anchors = anchors
        self.back_shift = back_shift
        src = self.src = obj.createNode("file", "outlines"); src.parm("file").set(outlines_file)
        self.pre = src                  # hook: nodes inserted between outlines and the edge split
        carve = self.carve = obj.createNode("carve", "split_at_knots"); carve.setInput(0, src)
        for nm, v in (("firstu", 1), ("domainu1", 0), ("secondu", 1), ("domainu2", 1), ("onlybreakpoints1", 1), ("allubreakpoints", 1), ("keepin", 1), ("keepout", 1)):
            carve.parm(nm).set(v)
        poly = obj.createNode("resample", "edges_to_polylines"); poly.setInput(0, carve)
        poly.parm("dolength").set(1); poly.parm("length").set(0.002)
        edge = self.edge = self.wr("edge_index", poly, "prim", 'int prims[] = findattribval(0, "prim", "panel", s@panel);\ni@edge = find(prims, @primnum);')
        sew = self.sew = self.wr("sew", edge, "detail", "")
        self.set_anchors(anchors)
        rs = self.rs = self.wr("resample_edges", sew, "detail", '''
int np = nprimitives(0);
for (int p = 0; p < np; p++) {
    int n = prim(0, "segs", p); int rev = prim(0, "rev", p);
    int vt[] = primvertices(0, p); int M = len(vt) - 1;
    vector pos[]; float cum[]; resize(pos, M + 1); resize(cum, M + 1);
    for (int k = 0; k <= M; k++) {
        pos[k] = point(0, "P", vertexpoint(0, vt[k]));
        cum[k] = k == 0 ? 0 : cum[k - 1] + distance(pos[k], pos[k - 1]);
    }
    int q = addprim(0, "polyline");
    for (int j = 0; j <= n; j++) {
        float t = cum[M] * (rev ? n - j : j) / n;       // rev: emit the curve in the opposite direction
        int k = 0;
        while (k < M - 1 && cum[k + 1] < t) k++;
        float seg = cum[k + 1] - cum[k];
        addvertex(0, q, addpoint(0, lerp(pos[k], pos[k + 1], seg > 0 ? clamp((t - cum[k]) / seg, 0, 1) : 0)));
    }
    string pn = prim(0, "panel", p);
    setprimattrib(0, "panel", q, pn);
    setprimattrib(0, "edge", q, int(prim(0, "edge", p)));
    setprimattrib(0, "seam", q, int(prim(0, "seam", p)));
    setprimattrib(0, "seamside", q, int(prim(0, "seamside", p)));
    removeprim(0, p, 1);
}
''')
        bb = obj.createNode("block_begin", "foreach_panel_begin"); bb.setInput(0, rs)
        be = self.be = obj.createNode("block_end", "foreach_panel_end")
        bb.parm("method").set("piece"); bb.parm("blockpath").set("../" + be.name())
        fuse = obj.createNode("fuse::2.0", "fuse_corners"); fuse.setInput(0, bb)
        pp = self.patch = obj.createNode("planarpatchfromcurves", "patch"); pp.setInput(0, fuse)
        pp.parm("plane").set("xy"); pp.parm("doresample").set(0); pp.parm("edgelen").set(EDGELEN)
        pp.parm("dogroup").set(1); pp.parm("seamgroup").set('`prims("../%s", 0, "panel")`_e' % fuse.name())
        pp.parm("dopatchname").set(1); pp.parm("patchname").set('`prims("../%s", 0, "panel")`' % fuse.name())
        be.setInput(0, pp)
        be.parm("itermethod").set("pieces"); be.parm("method").set("merge"); be.parm("class").set("primitive")
        be.parm("useattrib").set(1); be.parm("attrib").set("panel")
        be.parm("blockpath").set("../" + bb.name()); be.parm("templatepath").set("../" + bb.name())
        # seam -> names of the ORDERED groups Planar Patch made, as detail strings seam<i>_a / seam<i>_b.
        # (Copying the points into new groups in VEX loses the order: VEX groups are unordered, measured in an earlier run.)
        sg = self.sg = self.wr("seam_groups", be, "detail", '''
int ns = detail(1, "numseams");
setdetailattrib(0, "numseams", ns);
for (int p = 0; p < nprimitives(1); p++) {
    int s = prim(1, "seam", p);
    if (s < 0) continue;
    string pn = prim(1, "panel", p); int e = prim(1, "edge", p); int side = prim(1, "seamside", p);
    setdetailattrib(0, sprintf("seam%d_%s", s, side ? "b" : "a"), sprintf("%s_e%d", pn, e));
}
''', inputs=(rs,))
        tag = self.wr("pattern_coords", sg, "point", 'v@pattern = @P;\nv@uv = set(@P.x, @P.y, 0);')
        flat = self.flat = self.wr("panel_on_prims", tag, "prim", 's@panel = point(0, "patch", primpoint(0, @primnum, 0));')
        vc = self.vc = obj.createNode("vellumconstraints", "cloth"); vc.setInput(0, flat); vc.parm("constrainttype").set("cloth")
        xf = obj.createNode("xform", "place_front"); xf.setInput(0, vc, 0)
        xf.parm("grouptype").set(tok(xf.parm("grouptype"), "prim")); xf.parm("group").set("@panel=front"); xf.parmTuple("t").set((0, 0, 0.2))
        xb = self.arranged = obj.createNode("xform", "place_back"); xb.setInput(0, xf)
        xb.parm("grouptype").set(tok(xb.parm("grouptype"), "prim")); xb.parm("group").set("@panel=" + back_panel); xb.parmTuple("t").set((back_shift, 0, -0.2))
        if body is None:
            body = obj.createNode("sphere", "body")
            body.parm("type").set(tok(body.parm("type"), "polymesh", "poly"))
            body.parmTuple("rad").set(RAD); body.parmTuple("t").set(C)
            body.parm("rows").set(40); body.parm("cols").set(40)
        self.body = body
        dr = self.drape = obj.createNode("vellumdrape", "drape")
        dr.setInput(0, xb); dr.setInput(1, vc, 1); dr.setInput(2, body)
        # ONE-TIME setup of Vellum Drape: fixed seam slots; group names and enable flags are channel references
        dr.parm("doweld").set(1); dr.parm("numseam").set(SLOTS)
        for i in range(1, SLOTS + 1):
            dr.parm("seam_group%d" % i).set('`details("../%s", "seam%d_a")`' % (flat.name(), i - 1))
            dr.parm("seam_target%d" % i).set('`details("../%s", "seam%d_b")`' % (flat.name(), i - 1))
            dr.parm("seam_enable%d" % i).setExpression('%d <= detail("../%s", "numseams", 0)' % (i, flat.name()))
        obj.layoutChildren()

    def wr(self, name, src, cls, code, inputs=()):
        w = self.obj.createNode("attribwrangle", name); w.setInput(0, src)
        for i, n in enumerate(inputs, 1):
            w.setInput(i, n)
        w.parm("class").set(tok(w.parm("class"), cls)); w.parm("snippet").set(code)
        return w

    def set_anchors(self, anchors):
        """What a Sew asset's multiparm (anchor A, anchor B per seam) turns into."""
        names = lambda side: ", ".join('"%s"' % s[side][0] for s in anchors)
        rels = lambda side: ", ".join("{%g, %g, 0}" % s[side][1] for s in anchors)
        self.sew.parm("snippet").set('''
// a seam side = panel name + position relative to that panel's bounding box (what a click on an edge stores)
string PA[] = { %s }; vector RA[] = { %s }; string PB[] = { %s }; vector RB[] = { %s };
float edgelen = %f;
addprimattrib(0, "seam", -1); addprimattrib(0, "seamside", 0); addprimattrib(0, "segs", 1); addprimattrib(0, "rev", 0);
int np = nprimitives(0);
int used[]; resize(used, np);
for (int p = 0; p < np; p++)
    setprimattrib(0, "segs", p, max(1, int(ceil(primintrinsic(0, "measuredperimeter", p) / edgelen - 1e-6))));
for (int i = 0; i < len(PA); i++) {
    int a, b; vector ua, ub, mn, mx;
    string ga = "@panel=" + PA[i], gb = "@panel=" + PB[i];
    if (len(expandprimgroup(0, ga)) == 0 || len(expandprimgroup(0, gb)) == 0) { error("seam %%d: panel '%%s' or '%%s' not found", i, PA[i], PB[i]); continue; }
    getbbox(0, ga, mn, mx); xyzdist(0, ga, mn + RA[i] * (mx - mn), a, ua);
    getbbox(0, gb, mn, mx); xyzdist(0, gb, mn + RB[i] * (mx - mn), b, ub);
    if (a == b) { error("seam %%d: both anchors resolve to the same edge", i); continue; }
    if (used[a] || used[b]) { error("seam %%d: edge already sewn", i); continue; }
    used[a] = 1; used[b] = 1;
    float la = primintrinsic(0, "measuredperimeter", a), lb = primintrinsic(0, "measuredperimeter", b);
    float L = max(la, lb);
    if (L > 1.5 * min(la, lb)) warning("seam %%d: edge lengths %%.3f and %%.3f differ by more than 1.5x", i, la, lb);
    int n = max(1, int(ceil(L / edgelen - 1e-6)));
    setprimattrib(0, "seam", a, i); setprimattrib(0, "seamside", a, 0); setprimattrib(0, "segs", a, n);
    setprimattrib(0, "seam", b, i); setprimattrib(0, "seamside", b, 1); setprimattrib(0, "segs", b, n);
    // direction: the anchor sits nearer to one end of each edge; if those ends differ, emit edge B reversed
    setprimattrib(0, "rev", b, (ua.x < 0.5) != (ub.x < 0.5));
}
setdetailattrib(0, "numseams", len(PA));
''' % (names(0), rels(0), names(1), rels(1), EDGELEN))

    def pairs(self):
        out = []
        for p in self.vc.geometry(1).prims():
            if p.attribValue("type") == "distance":
                a, b = [v.point().number() for v in p.vertices()][:2]
                out.append((a, b, p.attribValue("restlength")))
        return out

    def run(self, frames):
        for f in range(1, frames + 1):
            hou.setFrame(f); self.drape.cook()
        return self.drape.geometry(0)

    def seam_groups(self, geo, i):
        flat = self.flat.geometry()
        return geo.findPointGroup(flat.attribValue("seam%d_a" % i)), geo.findPointGroup(flat.attribValue("seam%d_b" % i))

    def seam_report(self, geo=None):
        geo = geo or self.flat.geometry()
        rows = []
        for i in range(self.flat.geometry().attribValue("numseams")):
            A, B = self.seam_groups(geo, i)
            names = (A.name(), B.name(), A.isOrdered() and B.isOrdered())
            A, B = A.points(), B.points()
            xa = sorted(set(round(p.attribValue("pattern")[0], 2) for p in A)); xb = sorted(set(round(p.attribValue("pattern")[0], 2) for p in B))
            # pairing error: pattern position of A[k] against B[k] moved by the arrangement shift (0 = the pairs line up)
            err = max((hou.Vector3(A[k].attribValue("pattern")) - hou.Vector3(B[k].attribValue("pattern")) - hou.Vector3(self.back_shift, 0, 0)).length() for k in range(min(len(A), len(B))))
            rows.append("seam%d: %s <-> %s ordered %s, %d/%d pts, A pattern x %s..%s, B pattern x %s..%s, max pairing error %.4f" % (
                (i,) + names + (len(A), len(B), xa[0], xa[-1], xb[0], xb[-1], err)))
        return rows

    def stats(self, geo, pairs):
        r = [(geo.point(a).position() - geo.point(b).position()).length() / L for a, b, L in pairs if L > 0]
        gaps = []
        for i in range(self.flat.geometry().attribValue("numseams")):
            A, B = self.seam_groups(geo, i)
            A, B = A.points(), B.points()
            gaps.append(max((A[k].position() - B[k].position()).length() for k in range(min(len(A), len(B)))))
        # depth of cloth points inside the collider MESH (the polygon sphere lies slightly inside the analytic ellipsoid)
        bg = self.body.geometry(); ctr = bg.boundingBox().center(); depth = 0.0; inside = 0
        for p in geo.points():
            q = p.position()
            if math.sqrt(sum(((q[k] - C[k]) / RAD[k]) ** 2 for k in range(3))) > 1.02:
                continue
            prim, u, v = bg.nearestPrim(q)[:3]
            s = prim.positionAtInterior(u, v)
            if (q - s).dot(s - ctr) < 0:
                inside += 1; depth = max(depth, (q - s).length())
        return "edge/rest mean %.3f min %.3f max %.3f | max seam gap %.5f | points inside body mesh %d (max depth %.4f m)" % (
            sum(r) / len(r), min(r), max(r), max(gaps), inside, depth)


# per seam: (panel, relative position) for both sides, placed near the same end of both edges (as the user would click)
def seams_for(back):
    return [(("front", (1, 0.17)), (back, (1, 0.17))), (("front", (0, 0.17)), (back, (0, 0.17))),
            (("front", (0.94, 1)), (back, (0.94, 1))), (("front", (0.06, 1)), (back, (0.06, 1)))]


ANCHORS = seams_for("back")


# ------------------------------------------------------------------ D0
def d0():
    print("OpenCL API in hou:", [n for n in dir(hou) if "opencl" in n.lower() or n.lower().startswith("ocl")])
    for fn in ("openCLDevices", "currentOpenCLDevice", "openCLDevice"):
        if hasattr(hou, fn):
            try:
                v = getattr(hou, fn)()
                for d in (v if isinstance(v, (list, tuple)) else [v]):
                    print("  ", fn, "->", {m: getattr(d, m)() for m in dir(d) if not m.startswith("_") and m not in ("thisown",) and callable(getattr(d, m)) and m[:3] not in ("set",)})
            except Exception as e:
                print("  ", fn, "failed:", e)
    ocl = getattr(hou, "opencl", None)
    if ocl is not None:
        print("hou.opencl:", [n for n in dir(ocl) if not n.startswith("_")])
        for tname in [n for n in dir(hou.openCLDeviceType) if not n.startswith("_") and n != "thisown"]:
            try:
                for d in ocl.devices(getattr(hou.openCLDeviceType, tname)):
                    info = {}
                    for m in dir(d):
                        if not m.startswith("_") and m != "thisown" and callable(getattr(d, m)):
                            try:
                                info[m] = getattr(d, m)()
                            except Exception:
                                pass
                    print("   devices(%s) ->" % tname, info)
            except Exception as e:
                print("   devices(%s) failed: %s" % (tname, str(e)[:120]))
    print("env", {k: os.environ.get(k) for k in ("HOUDINI_OCL_DEVICETYPE", "HOUDINI_OCL_VENDOR", "HOUDINI_OCL_DEVICENUMBER")})
    obj = hou.node("/obj").createNode("geo", "curve_check")
    cv = obj.createNode("curve::2.0", "draw")
    print("Curve SOP 2.0 defaults: outputtype %s of %s, order %s, mode %s of %s" % (
        cv.parm("outputtype").evalAsString(), cv.parm("outputtype").menuItems(), cv.parm("order").eval(), cv.parm("mode").evalAsString(), cv.parm("mode").menuItems()))
    src = obj.createNode("file"); src.parm("file").set(HERE + "/outlines.bgeo.sc")
    cv.setInput(0, src)
    g = cv.geometry()
    print("outlines piped through Curve SOP 2.0: prims", len(g.prims()), "types", set(p.type().name() for p in g.prims()), "prim attribs", [a.name() for a in g.primAttribs()],
          "point attribs", [a.name() for a in g.pointAttribs()], "errors", cv.errors())
    carve = obj.createNode("carve"); carve.setInput(0, cv)
    for nm, v in (("firstu", 1), ("domainu1", 0), ("secondu", 1), ("domainu2", 1), ("onlybreakpoints1", 1), ("allubreakpoints", 1), ("keepin", 1), ("keepout", 1)):
        carve.parm(nm).set(v)
    print("Carve after Curve SOP: prims", len(carve.geometry().prims()), "(12 = one per edge)")
    # the same for a closed POLYGON outline (Curve SOP in polygon mode): every vertex is a corner
    pg = hou.Geometry(); poly = pg.createPolygon(is_closed=True)
    for x, y in ((0, 0), (0.5, 0), (0.5, 0.6), (0.35, 0.6), (0.15, 0.6), (0, 0.6)):
        pt = pg.createPoint(); pt.setPosition((x, y, 0)); poly.addVertex(pt)
    pg.saveToFile(HERE + "/outline_polygon.bgeo.sc")
    ps = obj.createNode("file"); ps.parm("file").set(HERE + "/outline_polygon.bgeo.sc")
    c2 = hou.copyNodesTo([carve], obj)[0]; c2.setInput(0, ps)
    cg = c2.geometry()
    print("Carve on a closed 6-vertex polygon: prims", len(cg.prims()) if cg else None, "vertices per prim", sorted(set(len(p.vertices()) for p in cg.prims())) if cg else None, c2.errors())
    pc = obj.createNode("polycut"); pc.setInput(0, ps)
    print("PolyCut menus: type", pc.parm("type").menuItems(), "strategy", pc.parm("strategy").menuItems())
    pc.parm("type").set(tok(pc.parm("type"), "point")); pc.parm("strategy").set(tok(pc.parm("strategy"), "cut"))
    cg = pc.geometry()
    print("PolyCut (cut at every point) on the polygon: prims", len(cg.prims()), "vertices per prim", sorted(set(len(p.vertices()) for p in cg.prims())), pc.errors())


section("D0 OpenCL device, Curve SOP 2.0 output", d0)

state = {}


# ------------------------------------------------------------------ D1
def d1():
    ch = state["chain"] = Chain("garment_v2", HERE + "/outlines.bgeo.sc", ANCHORS)
    for n in ch.obj.children():
        try:
            n.cook()
        except hou.Error:
            pass
        if n.errors():
            print("NODE ERROR", n.name(), n.errors())
    flat = ch.flat.geometry()
    print("sew errors", ch.sew.errors(), "| seam attrs on edges", sorted((p.attribValue("panel"), p.attribValue("edge"), p.attribValue("seam"), p.attribValue("seamside"), p.attribValue("rev")) for p in ch.sew.geometry().prims() if p.attribValue("seam") >= 0))
    print("mesh pts", len(flat.points()), "errors", ch.be.errors(), ch.sg.errors(), "numseams", flat.attribValue("numseams"))
    for row in ch.seam_report():
        print("  ", row)
    dr = ch.drape
    print("drape slots: numseam", dr.parm("numseam").eval(), "enabled", [dr.parm("seam_enable%d" % i).eval() for i in range(1, SLOTS + 1)])
    print("drape slot 1..5 group parms evaluate to", [(dr.parm("seam_group%d" % i).eval(), dr.parm("seam_target%d" % i).eval()) for i in range(1, 6)],
          "| raw", dr.parm("seam_group1").unexpandedString())
    t0 = time.time()
    g = ch.run(60)
    print("drape f60:", ch.stats(g, ch.pairs()), "| %.2f s/frame | errors %s warnings %s" % ((time.time() - t0) / 60, dr.errors(), dr.warnings()))
    print("welded points", sum(1 for p in g.points() if p.attribValue("weld") >= 0))


section("D1 anchor-based seams, stable group names, Drape driven by channel references", d1)


# ------------------------------------------------------------------ D2
def d2():
    ch = state["chain"]
    write_outlines(HERE + "/outlines_knot.bgeo.sc", extra_knot=True)
    before = sorted((p.attribValue("panel"), p.attribValue("edge")) for p in ch.sew.geometry().prims() if p.attribValue("seam") >= 0)
    ch.src.parm("file").set(HERE + "/outlines_knot.bgeo.sc")
    after = sorted((p.attribValue("panel"), p.attribValue("edge")) for p in ch.sew.geometry().prims() if p.attribValue("seam") >= 0)
    print("edges per panel 6 -> %d ; sewn edge indices before %s" % (len(ch.sew.geometry().prims()) // 2, before))
    print("                          sewn edge indices after  %s" % after)
    for row in ch.seam_report():
        print("  ", row)
    g = ch.run(60)
    print("drape f60 (Sew and Drape untouched):", ch.stats(g, ch.pairs()), ch.drape.errors())
    ch.src.parm("file").set(HERE + "/outlines.bgeo.sc")


section("D2 knot inserted upstream: do the seams stay on the same edges?", d2)


# ------------------------------------------------------------------ D3
def d3():
    write_outlines(HERE + "/outline_front.bgeo.sc", only_front=True)
    # seams: front side L <-> mirror image of front side R, and so on (see the mirror at x = 0.6)
    anchors = seams_for("front_m")
    for rev_nml in (1, 0):
        ch = Chain("mirror_reversenml%d" % rev_nml, HERE + "/outline_front.bgeo.sc", anchors, back_panel="front_m", back_shift=-0.7)
        mir = ch.obj.createNode("mirror", "mirror_panel"); mir.setInput(0, ch.src)
        mir.parmTuple("origin").set((0.6, 0, 0)); mir.parm("consolidatepts").set(0); mir.parm("reversenml").set(rev_nml)
        mir.parm("createoutputgroup").set(1); mir.parm("outputgroup").set("mirrored")
        ren = ch.wr("name_mirrored", mir, "prim", 'if (inprimgroup(0, "mirrored", @primnum)) s@panel += "_m";')
        ch.carve.setInput(0, ren)
        print("Mirror reversenml=%d: panels %s, edges reversed by Sew %s, errors %s %s" % (
            rev_nml, sorted(set(p.attribValue("panel") for p in ch.sew.geometry().prims())),
            sorted((p.attribValue("panel"), p.attribValue("edge")) for p in ch.sew.geometry().prims() if p.attribValue("rev")), ch.sew.errors(), ch.be.errors()))
        for row in ch.seam_report():
            print("  ", row)
        g = ch.run(40)
        print("   drape f40:", ch.stats(g, ch.pairs()), ch.drape.errors())


section("D3 mirrored panel: seam direction", d3)


# ------------------------------------------------------------------ D4
def d4():
    ch = state["chain"]
    fit = ch.obj.createNode("xform", "fit_to_body"); fit.setInput(0, ch.src); ch.carve.setInput(0, fit)
    fit.parm("sx").setExpression('bbox("../%s", D_XSIZE) / 0.38' % ch.body.name())
    w = []
    for rad in (0.19, 0.24):
        ch.body.parm("radx").set(rad)
        g = ch.flat.geometry()
        xs = [p.position()[0] for pr in g.prims() if pr.attribValue("panel") == "front" for p in pr.points()]
        w.append(max(xs) - min(xs))
        print("body mesh x size %.3f -> front panel width %.4f, pts %d, errors %s" % (ch.body.geometry().boundingBox().sizevec()[0], w[-1], len(g.points()), ch.be.errors() + ch.sew.errors()))
        for row in ch.seam_report():
            print("  ", row.split(", max pairing")[0])     # pairing error assumes the unscaled layout, not meaningful here
    print("width ratio %.4f, body size ratio %.4f" % (w[1] / w[0], 0.48 / 0.38))
    ch.body.parm("radx").set(0.19); ch.carve.setInput(0, ch.src)


section("D4 parametric: outline width from bbox() of the body mesh", d4)


# ------------------------------------------------------------------ D5
def d5():
    ch = state["chain"]
    if ch.flat.geometry() is None:
        print("chain invalid, skipped"); return
    g = ch.run(60)
    pairs = ch.pairs()
    g.saveToFile(HERE + "/d_draped.bgeo.sc"); ch.drape.geometry(1).saveToFile(HERE + "/d_draped_constraints.bgeo.sc")
    obj = ch.obj
    fg = obj.createNode("file", "frozen_cloth"); fg.parm("file").set(HERE + "/d_draped.bgeo.sc")
    fc = obj.createNode("file", "frozen_constraints"); fc.parm("file").set(HERE + "/d_draped_constraints.bgeo.sc")
    grab = ch.wr("grab_group", fg, "point", 'if (v@pattern.y < 0.05 && v@pattern.x > 0.2 && v@pattern.x < 0.3) i@group_grab = 1;')
    ngrab = len(grab.geometry().findPointGroup("grab").points())
    pull = obj.createNode("xform", "pull_target"); pull.setInput(0, grab)
    pull.parm("grouptype").set("points"); pull.parm("group").set("grab")       # exact token: "point" also matches "breakpoints"
    pull.parm("tz").setExpression("0.25 * min(1, ($F - 1) / 20)")
    pin = obj.createNode("vellumconstraints", "pin_grab"); pin.setInput(0, pull); pin.setInput(1, fc)
    pin.parm("constrainttype").set("pin")
    print("pin menus: pintype", pin.parm("pintype").menuItems(), "| matchanimation default", pin.parm("matchanimation").eval())
    print("pin grouptype menu", pin.parm("grouptype").menuItems())
    pin.parm("grouptype").set([m for m in pin.parm("grouptype").menuItems() if m.lower() in ("points", "point")][0]); pin.parm("group").set("grab"); pin.parm("matchanimation").set(1)
    print("pin constraints created:", sum(1 for p in pin.geometry(1).prims() if p.attribValue("type") in ("pin", "pinorient")) or
          sorted(set(p.attribValue("type") for p in pin.geometry(1).prims())), "| pintype", pin.parm("pintype").evalAsString())
    vs = obj.createNode("vellumsolver", "pull_solve"); vs.setInput(0, pin, 0); vs.setInput(1, pin, 1); vs.setInput(2, ch.body)
    pin.parm("pintype").set("soft")
    start = {p.number(): p.position() for p in grab.geometry().findPointGroup("grab").points()}
    for f in range(1, 41):
        hou.setFrame(f); vs.cook()
    og = vs.geometry(0)
    tg = pull.geometry()
    n0 = next(iter(start))
    print("pin type soft: constraint types", sorted(set(p.attribValue("type") for p in pin.geometry(1).prims())),
          "| target at frame 40 moved %.3f m" % (tg.point(n0).position()[2] - start[n0][2]),
          "| tz", pull.parm("tz").eval(), "frame", hou.frame(), "group", pull.parm("group").eval(), pull.parm("grouptype").evalAsString(), pull.errors(), pull.warnings())
    moved = [og.point(n).position()[2] - start[n][2] for n in start]
    near = [(og.point(a).position() - og.point(b).position()).length() / L for a, b, L in pairs if (a in start or b in start) and L > 0]
    print("grabbed %d hem points, pulled 0.25 m in +z: they moved %.3f..%.3f m" % (ngrab, min(moved), max(moved)))
    print("after pull:", ch.stats(og, pairs), "| edge/rest next to the grabbed points max %.3f | errors %s" % (max(near), vs.errors()))


section("D5 pull: pinned hem points dragged away from the sewn garment", d5)
if not ONLY:
    hou.hipFile.save(HERE + "/prototype_v2.hiplc")
    print("\nDONE saved prototype_v2.hiplc")
