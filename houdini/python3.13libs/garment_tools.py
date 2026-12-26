"""Garment pattern tools: seven SOP assets and the shelf tool that builds the chain around them.

Design and evidence: research/garment_studio_plan.md (sections 4.1 - 4.3, 5.3).  The VEX is the code of the probe
research/garment_probes/d_design.py; the only new part is that Garment Sew reads its seams from a multiparm.

    garment_pattern panels drawn and edited in the viewport; one curve per edge, prim attributes panel + edge + edgeid
                    (run time in garment_pattern.py)
    garment_edges   the same output from outlines drawn with Curve nodes (no edgeid: seams are found by position)
    garment_cut     (optional, after Garment Edges) splits panels along a line; the pieces keep the panel name
    garment_sew     seams as pairs of edge ids, or of (panel, position inside the panel's bounding box) -> seam, seamside, rev, segs
    garment_mesh    per-panel triangle mesh, ordered edge groups <panel>_e<edge>, detail numseams / seam<i>_a / seam<i>_b
    garment_sim     the placed panels + the body: a cloth solver process sews and drapes them in real time and follows
                    the pattern while it is edited; its drag tool pulls the cloth (run time in garment_shape.py)
    garment_shape   the Vellum route, after Vellum Drape: welds the seams; the same drag tool, the solver runs only
                    while the tool is on

Build the asset file (Indie licence, run with hython):
    hython -c "import garment_tools; garment_tools.build_hdas()"
Shelf tool Garment > Garment Chain calls make_chain()."""
import functools, math, os, shutil, threading, time
import hou

HDA_FILE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "otls", "garment_tools.hdalc")).replace("\\", "/")
SHELF_FILE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "toolbar", "garment.shelf")).replace("\\", "/")
FRAMES = 40                                 # frames of a drape: seams weld by frame 12, the garment's extent is within 1 mm of its final value by 40 (zz_drape_conv.out)
# A run that continues from the last drape (zy_resume.out).  Only while every seam is nearly closed: a seam that is
# wide open on the draped garment (0.32 and 0.41 m tried) is pulled across the body and the cloth tears (edge 10x its
# length, points inside the body) whatever the Welding Frame Delay; 0.10 m held.  Above RESUME_GAP metres the run
# starts from the flat panels instead.  Below it the delay is RESUME_WELD..RESUME_WELD + 3 frames by the gap, and
# RESUME_SETTLE frames follow.
RESUME_WELD, RESUME_GAP, RESUME_SETTLE = 3, 0.15, 10
HOLD_FRAMES = 25                            # from the flat panels in the working chain (self collisions off): the garment's extent is within 2 mm of its 40-frame value at 1.2k and 5.2k points (zy_resume.out F)
TORN = 2.0                                  # edge / pattern length above which a drape counts as torn: sound runs gave 1.0 - 1.5, torn ones 9.6 and more
SLOTS = 16                                  # seam slots the chain gives Vellum Drape (Drape cannot grow them by itself)

VEX_EDGE_INDEX = '''
if (!hasprimattrib(0, "panel")) { error("Garment Edges: the outlines need a primitive string attribute 'panel' (Name SOP, Attribute 'panel', Class Primitives)"); return; }
int prims[] = findattribval(0, "prim", "panel", s@panel);
i@edge = find(prims, @primnum);
'''

VEX_SEW = '''
// a seam side = the id of an edge of a Garment Pattern node (it stays on that edge when points move), or, for
// outlines without ids, panel name + position relative to that panel's bounding box
int ns = chi("../seams");
float edgelen = chf("../edgelen");
if (!hasprimattrib(0, "panel") || !hasprimattrib(0, "edge")) { error("Garment Sew: connect the output of Garment Pattern or Garment Edges"); return; }
int has_id = hasprimattrib(0, "edgeid");
addprimattrib(0, "seam", -1); addprimattrib(0, "seamidx", -1); addprimattrib(0, "seamside", 0); addprimattrib(0, "segs", 1); addprimattrib(0, "rev", 0);
int np = nprimitives(0);
int used[]; resize(used, np);
for (int p = 0; p < np; p++)
    setprimattrib(0, "segs", p, max(1, int(ceil(primintrinsic(0, "measuredperimeter", p) / edgelen - 1e-6))));
int k = 0;                                            // seams made so far: `seam` counts those, `seamidx` is the entry in Seams
for (int i = 0; i < ns; i++) {
    int ea = chi(sprintf("../edgea%d", i + 1)), eb = chi(sprintf("../edgeb%d", i + 1));
    int a, b, rev;
    // an id names an edge only while one edge has it: Garment Cut and Mirror copy the id to both pieces
    int ca = has_id && ea >= 0 ? findattribvalcount(0, "prim", "edgeid", ea) : -1;
    int cb = has_id && eb >= 0 ? findattribvalcount(0, "prim", "edgeid", eb) : -1;
    if (has_id && ea >= 0 && eb >= 0 && (ca == 0 || cb == 0)) { warning("seam %d: its edge was deleted from the pattern; the seam is ignored", i + 1); continue; }
    if (ca == 1 && cb == 1) {
        a = findattribval(0, "prim", "edgeid", ea); b = findattribval(0, "prim", "edgeid", eb);
        rev = chi(sprintf("../flip%d", i + 1));
    } else {
        string pa = chs(sprintf("../panela%d", i + 1)), pb = chs(sprintf("../panelb%d", i + 1));
        vector2 qa = chu(sprintf("../posa%d", i + 1)), qb = chu(sprintf("../posb%d", i + 1));
        vector ra = set(qa.x, qa.y, 0), rb = set(qb.x, qb.y, 0);
        vector ua, ub, mn, mx;
        string ga = "@panel=" + pa, gb = "@panel=" + pb;
        if (pa == "" || pb == "" || len(expandprimgroup(0, ga)) == 0 || len(expandprimgroup(0, gb)) == 0) { error("seam %d: panel '%s' or '%s' not found", i + 1, pa, pb); continue; }
        getbbox(0, ga, mn, mx); xyzdist(0, ga, mn + ra * (mx - mn), a, ua);
        getbbox(0, gb, mn, mx); xyzdist(0, gb, mn + rb * (mx - mn), b, ub);
        // direction: each position is nearer to one end of its edge; if those ends differ, edge B is emitted reversed
        rev = (ua.x < 0.5) != (ub.x < 0.5);
    }
    if (a == b) { error("seam %d: both sides are the same edge", i + 1); continue; }
    if (used[a] || used[b]) { error("seam %d: edge already sewn", i + 1); continue; }
    used[a] = 1; used[b] = 1;
    float la = primintrinsic(0, "measuredperimeter", a), lb = primintrinsic(0, "measuredperimeter", b);
    float L = max(la, lb);
    if (L > 1.5 * min(la, lb)) warning("seam %d: edge lengths %.3f and %.3f differ by more than 1.5x", i + 1, la, lb);
    int n = max(1, int(ceil(L / edgelen - 1e-6)));
    setprimattrib(0, "seam", a, k); setprimattrib(0, "seamidx", a, i); setprimattrib(0, "seamside", a, 0); setprimattrib(0, "segs", a, n);
    setprimattrib(0, "seam", b, k); setprimattrib(0, "seamidx", b, i); setprimattrib(0, "seamside", b, 1); setprimattrib(0, "segs", b, n);
    setprimattrib(0, "rev", b, rev);
    k++;
}
if (k > @SLOTS@) warning("%d seams: the chain made by the Garment Chain tool gives Vellum Drape @SLOTS@ seam slots; the rest are not sewn", k);
setdetailattrib(0, "numseams", k);
setdetailattrib(0, "edgelen", edgelen);
'''.replace("@SLOTS@", str(SLOTS))

VEX_CUT = '''
// after Clip (prim groups above / below) and unique points: every panel the line crosses gets the cut as two new
// edges, one per piece, and the piece on the side the normal points to is moved away by Gap.  The pieces KEEP the
// panel name, so seams (panel + position), placement groups (@panel=front) and fabrics that name the panel still
// apply; Garment Mesh meshes the separate outlines of one panel as separate pieces of cloth.
vector2 o2 = chu("../origin"); vector o = set(o2.x, o2.y, 0);
float ang = radians(chf("../angle"));
vector n = set(-sin(ang), cos(ang), 0), t = set(cos(ang), sin(ang), 0);
vector shift = n * chf("../gap");
string names[] = uniquevals(0, "prim", "panel");
int cuts = 0;
foreach (string pn; names) {
    int prims[] = findattribval(0, "prim", "panel", pn);
    int na = 0, nb = 0;
    foreach (int p; prims) { na += inprimgroup(0, "above", p); nb += inprimgroup(0, "below", p); }
    if (na == 0 || nb == 0) continue;                 // the line misses this panel (or the panel is not in Panel)
    float us[];                                       // where the outline meets the line, as distances along the line
    foreach (int p; prims) foreach (int pt; primpoints(0, p)) {
        vector P = point(0, "P", pt);
        if (abs(dot(P - o, n)) > 1e-5) continue;
        float u = dot(P - o, t); int dup = 0;
        foreach (float w; us) if (abs(w - u) < 1e-5) dup = 1;
        if (!dup) append(us, u);
    }
    us = sort(us);
    if (len(us) % 2) warning("panel %s: the line meets the outline at %d points (it touches a corner); the cut may be wrong", pn, len(us));
    foreach (int p; prims)
        if (inprimgroup(0, "above", p)) foreach (int pt; primpoints(0, p)) setpointattrib(0, "P", pt, vector(point(0, "P", pt)) + shift);
    for (int k = 0; k + 1 < len(us); k += 2)          // inside the panel between crossings 0-1, 2-3, ...
        for (int side = 0; side < 2; side++) {
            vector off = side ? shift : set(0, 0, 0);
            int q = addprim(0, "polyline");
            addvertex(0, q, addpoint(0, o + t * us[k] + off)); addvertex(0, q, addpoint(0, o + t * us[k + 1] + off));
            setprimattrib(0, "panel", q, pn);
        }
    cuts++;
}
if (cuts == 0) warning("Garment Cut: the line does not cross %s", chs("../panel") == "" ? "any panel" : "panel '" + chs("../panel") + "'");
'''

VEX_RESAMPLE = '''
// every edge becomes a polyline with exactly `segs` segments (both sides of a seam get the same count)
if (!hasprimattrib(0, "panel") || !hasprimattrib(0, "edge")) { error("Garment Mesh: connect the output of Garment Edges or Garment Sew"); return; }
int has_segs = hasprimattrib(0, "segs"), has_seam = hasprimattrib(0, "seam");
float edgelen = chf("../edgelen");
int np = nprimitives(0);
for (int p = 0; p < np; p++) {
    int rev = prim(0, "rev", p);
    int vt[] = primvertices(0, p); int M = len(vt) - 1;
    vector pos[]; float cum[]; resize(pos, M + 1); resize(cum, M + 1);
    for (int k = 0; k <= M; k++) {
        pos[k] = point(0, "P", vertexpoint(0, vt[k]));
        cum[k] = k == 0 ? 0 : cum[k - 1] + distance(pos[k], pos[k - 1]);
    }
    int n = has_segs ? prim(0, "segs", p) : max(1, int(ceil(cum[M] / edgelen - 1e-6)));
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
    setprimattrib(0, "seam", q, has_seam ? int(prim(0, "seam", p)) : -1);
    setprimattrib(0, "seamside", q, int(prim(0, "seamside", p)));
    removeprim(0, p, 1);
}
'''

VEX_TRIANGLES = '''
// per triangle: its three point numbers and the pattern position of each corner, for garment_shape.start
int vt[] = primvertices(0, @primnum);
if (len(vt) != 3) { i@p0 = -1; return; }
i@p0 = vertexpoint(0, vt[0]); i@p1 = vertexpoint(0, vt[1]); i@p2 = vertexpoint(0, vt[2]);
v@uv0 = vertex(0, "pattern", vt[0]); v@uv1 = vertex(0, "pattern", vt[1]); v@uv2 = vertex(0, "pattern", vt[2]);
'''

VEX_RESUME = '''
// start the simulation where the cloth was after the last one: each point takes the position that the nearest point
// of the same panel, in pattern space, had in the last drape (input 1: that drape with P = pattern, P3 = position)
if (npoints(1) == 0) return;
int pr; vector uv;
xyzdist(1, "@panel=" + s@patch, v@pattern, pr, uv);
if (pr < 0) return;                                 // a panel the last drape did not have stays where it was placed
@P = primuv(1, "P3", pr, uv);
// A point outside the old outline (the panel grew) would land on the old border, and all of them on the same spot:
// continue the nearest triangle's own map from pattern space to its position instead.  Inside the triangle this is
// the same position as above.
int pts[] = primpoints(1, pr);
if (len(pts) != 3) return;
vector a = point(1, "P", pts[0]), e1 = point(1, "P", pts[1]) - a, e2 = point(1, "P", pts[2]) - a, d = v@pattern - a;
float d11 = dot(e1, e1), d12 = dot(e1, e2), d22 = dot(e2, e2), det = d11 * d22 - d12 * d12;
if (det < 1e-14) return;
float s = (d22 * dot(d, e1) - d12 * dot(d, e2)) / det, t = (d11 * dot(d, e2) - d12 * dot(d, e1)) / det;
vector A = point(1, "P3", pts[0]);
@P = A + s * (vector(point(1, "P3", pts[1])) - A) + t * (vector(point(1, "P3", pts[2])) - A);
'''

VEX_STRETCH = '''
// longest edge of the draped cloth relative to its length in the pattern: about 1.0 - 1.4 for a sound drape, 10 and
// more when the cloth has torn (zy_resume.out)
float worst = 0;
for (int p = 0; p < nprimitives(0); p++) {
    int pts[] = primpoints(0, p);
    int n = len(pts);
    for (int k = 0; k < n; k++) {
        int a = pts[k], b = pts[(k + 1) % n];
        float flat = distance(vector(point(0, "pattern", a)), vector(point(0, "pattern", b)));
        if (flat > 1e-6) worst = max(worst, distance(vector(point(0, "P", a)), vector(point(0, "P", b))) / flat);
    }
}
f@maxstretch = worst;
'''

VEX_SEAM_GROUPS = '''
// seam -> names of the ORDERED groups Planar Patch made (groups copied in VEX lose their order)
int ns = detail(1, "numseams");
setdetailattrib(0, "numseams", ns);
for (int p = 0; p < nprimitives(1); p++) {
    int s = prim(1, "seam", p);
    if (s < 0) continue;
    string pn = prim(1, "panel", p); int e = prim(1, "edge", p); int side = prim(1, "seamside", p);
    setdetailattrib(0, sprintf("seam%d_%s", s, side ? "b" : "a"), sprintf("%s_e%d", pn, e));
}
'''


def _main(fn):
    """Run on Houdini's main thread: the Python Shell pane runs code in its own thread."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        if threading.current_thread() is threading.main_thread():
            return fn(*args, **kwargs)
        import hdefereval
        return hdefereval.executeInMainThreadWithResult(fn, *args, **kwargs)
    return run


def _wrangle(parent, name, src, cls, code, inputs=()):
    w = parent.createNode("attribwrangle", name)
    w.setInput(0, src)
    for i, n in enumerate(inputs, 1):
        w.setInput(i, n)
    w.parm("class").set(cls)
    w.parm("snippet").set(code.strip() + "\n")
    return w


def _finish(sub, last, type_name, label, ptg, state=None, messages=None, inputs=1, min_inputs=1):
    out = sub.createNode("output", "output0")
    out.setInput(0, last)
    out.setDisplayFlag(True); out.setRenderFlag(True)
    sub.layoutChildren()
    node = sub.createDigitalAsset(name=type_name, hda_file_name=HDA_FILE, description=label, min_num_inputs=min_inputs, max_num_inputs=inputs,
                                  ignore_external_references=True, create_backup=False)
    d = node.type().definition()
    d.setParmTemplateGroup(ptg, create_backup=False)
    d.setIcon("SOP_planarpatchfromcurves")
    d.setComment("Garment pattern tools (research/garment_studio_plan.md)")
    if state:                                              # Type Properties > Node > Default State
        d.addSection("DefaultState", state)
    if messages:                                           # Type Properties > Node > Message Nodes: inner warnings show on the asset
        d.addSection("MessageNodes", messages)
    d.save(HDA_FILE, node, create_backup=False)
    return node


def _drape_button():
    """The garment keeps its old simulation when the pattern changes; every node that changes the pattern has this."""
    return hou.ButtonParmTemplate(
        "drape", "Drape Again", script_callback="import garment_tools; garment_tools.drape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Simulates the garment with the current pattern and seams. In a chain made by the Garment Chain tool it continues from the garment's present shape (13 to 16 frames) unless a seam is still wide open; otherwise, and at the start frame, it drapes from the flat panels. The garment view keeps the old result until this is pressed.")


def _cut_subnet(parent):
    """Garment Cut as a subnet + its parameters (plan 5.2 (b), probe c_features C6): Clip splits the edge curves at
    the line, a wrangle adds the cut as an edge of both pieces and moves the piece on the normal's side (above, for
    angle 0) away by Gap.  The pieces keep the panel name."""
    sub = parent.createNode("subnet", "garment_cut")
    clip = sub.createNode("clip::2.0", "split_at_line"); clip.setInput(0, sub.indirectInputs()[0])
    clip.parm("group").set('`ifs(strlen(chs("../panel")), "@panel=" + chs("../panel"), "")`')
    clip.parm("clipop").set("both"); clip.parm("dosplit").set(1)
    clip.parm("useaboveprims").set(1); clip.parm("aboveprims").set("above")
    clip.parm("usebelowprims").set(1); clip.parm("belowprims").set("below")
    for nm, expr in (("originx", 'ch("../originx")'), ("originy", 'ch("../originy")'), ("dirx", '-sin(ch("../angle"))'), ("diry", 'cos(ch("../angle"))')):
        clip.parm(nm).setExpression(expr)
    clip.parm("originz").set(0); clip.parm("dirz").set(0)
    uniq = sub.createNode("facet", "unique_points"); uniq.setInput(0, clip); uniq.parm("unique").set(1)   # so a piece can move alone
    cut = _wrangle(sub, "cut_edges", uniq, "detail", VEX_CUT)
    drop = sub.createNode("groupdelete", "drop_groups"); drop.setInput(0, cut); drop.parm("group1").set("above below")
    edge = _wrangle(sub, "edge_index", drop, "primitive", VEX_EDGE_INDEX)
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.StringParmTemplate("panel", "Panel", 1, help="Name of the panel to cut. Empty: every panel the line crosses."))
    ptg.append(hou.FloatParmTemplate("origin", "Origin", 2, default_value=(0.25, 0.3), help="A point on the cut line, in pattern space (metres)."))
    ptg.append(hou.FloatParmTemplate("angle", "Angle", 1, default_value=(0,), min=-90, max=90,
                                     help="Direction of the cut line in degrees: 0 is horizontal, 90 vertical."))
    ptg.append(hou.FloatParmTemplate("gap", "Gap", 1, default_value=(0.05,), min=0.005, max=0.3, min_is_strict=True,
                                     help="One piece is moved away from the line by this much in the pattern, so the pieces are separate outlines and the two cut edges can be clicked separately. It does not change the size of the cloth."))
    ptg.append(_drape_button())
    return sub, edge, ptg


def build_hdas():
    """Create the assets from scratch and write houdini/otls/garment_tools.hdalc."""
    if hou.licenseCategory() != hou.licenseCategoryType.Indie:
        raise RuntimeError("build with the Indie licence, this session is %s" % hou.licenseCategory())
    if HDA_FILE in [f.replace("\\", "/") for f in hou.hda.loadedFiles()]:
        hou.hda.uninstallFile(HDA_FILE)
    if os.path.exists(HDA_FILE):
        os.remove(HDA_FILE)
    os.makedirs(os.path.dirname(HDA_FILE), exist_ok=True)
    backup = os.path.join(os.path.dirname(HDA_FILE), "backup")
    had_backup = os.path.exists(backup)
    geo = hou.node("/obj").createNode("geo", "garment_hda_build")

    # ---- Garment Pattern: the panels live in a hidden Data parameter and are drawn with the node's viewer state
    sub = geo.createNode("subnet", "garment_pattern")
    py = sub.createNode("python", "build")
    py.parm("python").set("import garment_pattern\ngarment_pattern.cook(hou.pwd())\n")
    poly = sub.createNode("resample", "edges_to_polylines"); poly.setInput(0, py)
    poly.parm("dolength").set(1); poly.parm("length").set(0.002)
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.ButtonParmTemplate(
        "edit", "Edit in Viewport", script_callback="import garment_pattern; garment_pattern.edit(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the pattern tool. Keys: H Polygon, S Rectangle, A Transform Pattern, Z Edit Pattern, X Add Point, V Edit Curve Point, C Edit Curvature; N and B go to the sewing tools. Right mouse button: the same as a menu."))
    ptg.append(_drape_button())
    ptg.append(hou.DataParmTemplate("pattern", "Pattern", 1, is_hidden=True))
    _finish(sub, poly, "garment_pattern", "Garment Pattern", ptg, state="garment_pattern_edit", inputs=0, min_inputs=0)   # houdini/viewer_states/garment_pattern_edit.py

    # ---- Garment Edges: split every outline at its knots, one polyline per edge
    sub = geo.createNode("subnet", "garment_edges")
    carve = sub.createNode("carve", "split_at_knots"); carve.setInput(0, sub.indirectInputs()[0])
    for nm, v in (("firstu", 1), ("domainu1", 0), ("secondu", 1), ("domainu2", 1), ("onlybreakpoints1", 1), ("allubreakpoints", 1), ("keepin", 1), ("keepout", 1)):
        carve.parm(nm).set(v)                          # both breakpoint toggles are needed, one alone does not split
    poly = sub.createNode("resample", "edges_to_polylines"); poly.setInput(0, carve)
    poly.parm("dolength").set(1); poly.parm("length").set(0.002)
    edge = _wrangle(sub, "edge_index", poly, "primitive", VEX_EDGE_INDEX)
    _finish(sub, edge, "garment_edges", "Garment Edges", hou.ParmTemplateGroup())

    # ---- Garment Cut
    sub, last, ptg = _cut_subnet(geo)
    _finish(sub, last, "garment_cut", "Garment Cut", ptg, messages="cut_edges")

    # ---- Garment Sew
    sub = geo.createNode("subnet", "garment_sew")
    sew = _wrangle(sub, "sew", sub.indirectInputs()[0], "detail", VEX_SEW)
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.FloatParmTemplate("edgelen", "Edge Length", 1, default_value=(0.03,), min=0.002, max=0.2,
                                     help="Target spacing of points along the edges. Both edges of a seam get ceil(longer length / Edge Length) segments."))
    ptg.append(hou.ButtonParmTemplate(
        "pick", "Pick Seams in Viewport", script_callback="import garment_tools; garment_tools.pick_seams(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the seam picking tool: click the first edge of a seam, then the edge to sew it to. Each pair is added to Seams."))
    ptg.append(_drape_button())
    ptg.append(hou.ButtonParmTemplate(
        "drapeflat", "Drape from Flat Panels", script_callback="import garment_tools; garment_tools.drape(kwargs['node'], restart=True)",
        script_callback_language=hou.scriptLanguage.Python,
        help="Simulates the garment from the flat panels placed around the body (40 frames). Use it when the garment is tangled; Drape Again continues from the garment's present shape and is shorter."))
    ptg.append(hou.ButtonParmTemplate(
        "shape", "Shape Garment in Viewport", script_callback="import garment_tools; garment_tools.shape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the drag tool of the Garment Shape node behind this pattern's Vellum Drape: press on the cloth in the garment view and drag. The same as Shape in Viewport on that node."))
    seams = hou.FolderParmTemplate("seams", "Seams", folder_type=hou.folderType.MultiparmBlock)
    seams.addParmTemplate(hou.StringParmTemplate("panela#", "Panel A", 1, help="Name of the panel that owns edge A."))
    seams.addParmTemplate(hou.FloatParmTemplate("posa#", "Position A", 2, default_value=(0, 0), min=0, max=1,
                                                help="Position inside panel A's bounding box (0..1, 0..1). The nearest edge is sewn; put it near one end of the edge, the same end as on B."))
    seams.addParmTemplate(hou.StringParmTemplate("panelb#", "Panel B", 1))
    seams.addParmTemplate(hou.FloatParmTemplate("posb#", "Position B", 2, default_value=(0, 0), min=0, max=1))
    seams.addParmTemplate(hou.IntParmTemplate("edgea#", "Edge A", 1, default_value=(-1,), min=-1,
                                              help="Id of edge A in a Garment Pattern node (-1: find the edge by Panel and Position). With ids the seam stays on its edges when the outline is edited."))
    seams.addParmTemplate(hou.IntParmTemplate("edgeb#", "Edge B", 1, default_value=(-1,), min=-1))
    seams.addParmTemplate(hou.ToggleParmTemplate("flip#", "Reverse", default_value=False,
                                                 help="With edge ids: sew edge B in the opposite direction (Reverse Sewing)."))
    ptg.append(seams)
    _finish(sub, sew, "garment_sew", "Garment Sew", ptg, state="garment_sew_pick", messages="sew")   # houdini/viewer_states/garment_sew_pick.py

    # ---- Garment Mesh
    sub = geo.createNode("subnet", "garment_mesh")
    rs = _wrangle(sub, "resample_edges", sub.indirectInputs()[0], "detail", VEX_RESAMPLE)
    bb = sub.createNode("block_begin", "foreach_panel_begin"); bb.setInput(0, rs)
    be = sub.createNode("block_end", "foreach_panel_end")
    bb.parm("method").set("piece"); bb.parm("blockpath").set("../" + be.name())
    fuse = sub.createNode("fuse::2.0", "fuse_corners"); fuse.setInput(0, bb)
    pp = sub.createNode("planarpatchfromcurves", "patch"); pp.setInput(0, fuse)
    pp.parm("plane").set("xy"); pp.parm("doresample").set(0); pp.parm("edgelen").setExpression('ch("../edgelen")')
    pp.parm("dogroup").set(1); pp.parm("seamgroup").set('`prims("../%s", 0, "panel")`_e' % fuse.name())
    pp.parm("dopatchname").set(1); pp.parm("patchname").set('`prims("../%s", 0, "panel")`' % fuse.name())
    be.setInput(0, pp)
    be.parm("itermethod").set("pieces"); be.parm("method").set("merge"); be.parm("class").set("primitive")
    be.parm("useattrib").set(1); be.parm("attrib").set("panel")
    be.parm("blockpath").set("../" + bb.name()); be.parm("templatepath").set("../" + bb.name())
    sg = _wrangle(sub, "seam_groups", be, "detail", VEX_SEAM_GROUPS, inputs=(rs,))
    tag = _wrangle(sub, "pattern_coords", sg, "point", 'v@pattern = @P;\nv@uv = set(@P.x, @P.y, 0);')
    flat = _wrangle(sub, "panel_on_prims", tag, "primitive", 's@panel = point(0, "patch", primpoint(0, @primnum, 0));')
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.FloatParmTemplate(
        "edgelen", "Edge Length", 1, default_value=(0.03,), min=0.002, max=0.2,
        default_expression=('if(hasdetailattrib(opinputpath(".", 0), "edgelen"), detail(opinputpath(".", 0), "edgelen", 0), 0.03)',),
        default_expression_language=(hou.scriptLanguage.Hscript,),
        help="Triangle size inside the panels. Follows Garment Sew's Edge Length unless you overwrite it."))
    ptg.append(_drape_button())
    _finish(sub, flat, "garment_mesh", "Garment Mesh", ptg)

    # ---- Garment Shape (inputs: Vellum Drape geometry, Vellum Drape constraints, body)
    sub = geo.createNode("subnet", "garment_shape")
    ins = sub.indirectInputs()
    pv = sub.createNode("attribpromote", "pattern_to_vertices"); pv.setInput(0, ins[0])   # a welded seam point lies in two panels
    pv.parm("inname").set("pattern"); pv.parm("inclass").set("point"); pv.parm("outclass").set("vertex"); pv.parm("deletein").set(0)
    weld = sub.createNode("vellumpostprocess", "weld"); weld.setInput(0, pv); weld.setInput(1, ins[1]); weld.parm("doweld").set(1)
    py = sub.createNode("python", "from_solver"); py.setInput(0, weld)
    py.parm("python").set("import garment_shape\ngarment_shape.cook(hou.pwd())\n")
    _wrangle(sub, "cloth_triangles", weld, "primitive", VEX_TRIANGLES)          # side branches read by garment_shape.start
    div = sub.createNode("divide", "body_triangulate"); div.setInput(0, ins[2])
    _wrangle(sub, "body_triangles", div, "primitive", VEX_TRIANGLES)
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.ButtonParmTemplate(
        "shape", "Shape in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the cloth solver and enters the drag tool: press on the cloth and drag. Leaving the tool (Esc) keeps the shape in this node."))
    ptg.append(hou.ButtonParmTemplate(
        "reset", "Reset Shape", script_callback="import garment_shape; garment_shape.reset(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python, help="Forgets the kept shape: the node shows the drape again. Drape Again does this too."))
    ptg.append(hou.FloatParmTemplate("radius", "Grab Radius", 1, default_value=(0.03,), min=0.005, max=0.2,
                                     help="The points within this distance (metres) of the pressed point are grabbed."))
    ptg.append(hou.IntParmTemplate("seq", "Solver Frame", 1, is_hidden=True))
    ptg.append(hou.DataParmTemplate("shape_kept", "Kept Shape", 1, is_hidden=True))
    _finish(sub, py, "garment_shape", "Garment Shape", ptg, state="garment_shape_drag", messages="from_solver", inputs=3)   # houdini/viewer_states/garment_shape_drag.py

    # ---- Garment Sim (inputs: Garment Mesh's panels placed around the body, body): the cloth solver drapes it
    sub = geo.createNode("subnet", "garment_sim")
    ins = sub.indirectInputs()
    tri = _wrangle(sub, "cloth_triangles", ins[0], "primitive", VEX_TRIANGLES)   # unwelded panels: 'pattern' stays on the points
    div = sub.createNode("divide", "body_triangulate"); div.setInput(0, ins[1])
    body = _wrangle(sub, "body_triangles", div, "primitive", VEX_TRIANGLES)
    last = sub.createNode("python", "last_shape"); last.setInput(0, tri); last.setInput(1, body)   # cooks when panels or body change
    last.parm("python").set("import garment_shape\ngarment_shape.last(hou.pwd())\n")
    flat = _wrangle(sub, "last_in_pattern_space", last, "point", "v@P3 = @P; @P = v@pattern;")
    start = _wrangle(sub, "start_from_last", tri, "point", VEX_RESUME, inputs=(flat,))   # a changed mesh lies on the last shape
    py = sub.createNode("python", "from_solver"); py.setInput(0, start); py.setInput(1, body)
    py.parm("python").set("import garment_shape\ngarment_shape.cook(hou.pwd())\n")
    ptg = hou.ParmTemplateGroup()
    ptg.append(hou.ButtonParmTemplate(
        "simulate", "Simulate", script_callback="import garment_shape; garment_shape.start(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the cloth solver for this garment (a few seconds). It then runs while you work: new seams pull together, pattern edits and other Edge Lengths show on the garment at once. It sleeps while the cloth rests."))
    ptg.append(hou.ButtonParmTemplate(
        "restart", "Simulate from Flat Panels", script_callback="import garment_shape; garment_shape.start(kwargs['node'], flat=True)",
        script_callback_language=hou.scriptLanguage.Python,
        help="Starts the garment again from the flat panels as they are placed around the body. Use it when the garment is tangled."))
    ptg.append(hou.ButtonParmTemplate(
        "stopsim", "Stop", script_callback="import garment_shape; garment_shape.session(kwargs['node']) and garment_shape.stop()",
        script_callback_language=hou.scriptLanguage.Python, help="Ends the cloth solver. The shape stays in this node."))
    ptg.append(hou.ButtonParmTemplate(
        "shape", "Drag Cloth in Viewport", script_callback="import garment_shape; garment_shape.shape(kwargs['node'])",
        script_callback_language=hou.scriptLanguage.Python,
        help="Enters the drag tool: press on the cloth in the garment view and drag."))
    ptg.append(hou.FloatParmTemplate("radius", "Grab Radius", 1, default_value=(0.03,), min=0.005, max=0.2,
                                     help="The points within this distance (metres) of the pressed point are grabbed."))
    ptg.append(hou.ToggleParmTemplate("selfcollide", "Cloth Against Cloth", default_value=False,
                                      help="Collisions of the cloth with itself, for layered garments. It doubles the time of a step (5.3k points: 24 instead of 13 ms) and leaves the seams up to 5 mm open. The body is always collided with."))
    ptg.append(hou.IntParmTemplate("seq", "Solver Frame", 1, is_hidden=True))
    ptg.append(hou.DataParmTemplate("shape_kept", "Kept Shape", 1, is_hidden=True))
    _finish(sub, py, "garment_sim", "Garment Sim", ptg, state="garment_shape_drag", messages="from_solver", inputs=2)   # houdini/viewer_states/garment_shape_drag.py

    geo.destroy()
    if not had_backup and os.path.exists(backup):          # Houdini saves a copy on every definition edit; not wanted for a generated file
        shutil.rmtree(backup)
    _write_shelf()
    return HDA_FILE


def _write_shelf():
    os.makedirs(os.path.dirname(SHELF_FILE), exist_ok=True)
    with open(SHELF_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write('''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <toolshelf name="garment" label="Garment">
    <memberTool name="garment_chain"/>
    <memberTool name="garment_workspace"/>
    <memberTool name="garment_shape"/>
  </toolshelf>
  <tool name="garment_chain" label="Garment Chain" icon="SOP_vellumdrape">
    <helpText><![CDATA[Builds the garment chain: a pattern object (Garment Pattern, Garment Sew, Garment Mesh) and a garment object (the panels placed around a body, and Garment Sim: a cloth solver sews and drapes them and keeps running while you work, so new seams and pattern edits show on the garment at once). Pattern view keys: N Segment Sewing, B Edit Sewing, H Polygon, S Rectangle, A Transform Pattern, Z Edit Pattern, X Add Point, V Edit Curve Point, C Edit Curvature.]]></helpText>
    <script scriptType="python"><![CDATA[import garment_tools
garment_tools.make_chain()]]></script>
  </tool>
  <tool name="garment_workspace" label="Garment Workspace" icon="SOP_planarpatchfromcurves">
    <helpText><![CDATA[Arranges the views for an existing garment chain: the pattern in a front view with the seam tool on, the garment beside it. Select the Garment Sew node first, or have the Network Editor inside the pattern object.]]></helpText>
    <script scriptType="python"><![CDATA[import garment_tools
garment_tools.workspace()]]></script>
  </tool>
  <tool name="garment_shape" label="Garment Shape" icon="SOP_vellumdrape">
    <helpText><![CDATA[Starts the cloth solver for the draped garment and enters the drag tool in the garment view: press on the cloth and drag. Esc keeps the shape. Uses the selected Garment Sim or Garment Shape node, or the one of the chain the Network Editor shows.]]></helpText>
    <script scriptType="python"><![CDATA[import garment_tools
garment_tools.shape()]]></script>
  </tool>
</shelfDocument>
''')


@_main
def pick_seams(node, tool=None):
    """Button on Garment Sew: enter the sewing state for this node (houdini/viewer_states/garment_sew_pick.py),
    in the tool "sew" (Segment Sewing) or "edit" (Edit Sewing)."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    inside = [p for p in viewers if p.pwd() == node.parent()]         # a viewer already on the pattern (two-view layout)
    viewer = (inside or viewers)[0]
    node.setCurrent(True, clear_all_selected=True)
    if viewer.pwd() != node.parent():
        viewer.setPwd(node.parent())
    hou.session._garment_sew_node = node.path()            # the state reads this: a pinned viewer's current node is the display node
    hou.session._garment_sew_tool = (tool, time.monotonic())   # Houdini enters the state twice (by name, then for the selected node)
    viewer.setCurrentState("garment_sew_pick")
    return viewer.currentState()


def _others(viewer, mode):
    """Show (1) or hide (0) the other objects in a viewer (HOM has no call for it)."""
    hou.hscript("vieweroption -a %d %s.%s.world" % (mode, hou.ui.curDesktop().name(), viewer.name()))


def _workspace(pat, sim, sew, frames):
    """Leave the user in a place where something can be done at once: the pattern in a front view on one side, the
    garment on the other, the seam picking tool on, and the garment draping."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    if not viewers:
        return
    if len(viewers) == 1:                                  # one Scene View: split it, pattern left / garment right
        viewers[0].pane().splitHorizontally()
        viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    pat_view, sim_view = viewers[0], viewers[-1]
    for viewer, obj in ((pat_view, pat), (sim_view, sim)):
        if viewer.isPin():
            viewer.setPin(False)
        viewer.setPwd(obj)
        viewer.setPin(True)                                # each view stays on its object whatever is selected
        _others(viewer, 0)
    pat_view.curViewport().changeType(hou.geometryViewportType.Front)
    if sim_view is not pat_view:
        sim_view.curViewport().changeType(hou.geometryViewportType.Perspective)

    def frame():                                           # after the split panes have their final size
        pat_view.curViewport().frameBoundingBox(pat.displayNode().geometry().boundingBox())
        if sim_view is not pat_view:
            sim_view.curViewport().frameBoundingBox(sim.displayNode().geometry().boundingBox())

    import hdefereval
    hdefereval.executeDeferred(frame)
    for ne in (p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor):
        ne.setPwd(pat)
    pick_seams(sew)                                        # parameters of Garment Sew are shown, edges can be clicked
    if frames:
        drape(sew, frames)
    hou.ui.setStatusMessage("Garment Chain: pattern view keys: N Segment Sewing, B Edit Sewing, H Polygon, S Rectangle, A Transform Pattern, Z Edit Pattern "
                            "(right mouse button: menu). Shape Garment in Viewport: drag the cloth in the garment view.")


@_main
def workspace(node=None):
    """Shelf tool Garment Workspace: put an existing chain back into the two-view layout (pattern left in a front
    view with the seam tool on, garment right).  Uses the selected Garment Sew node, or the one in the network the
    Network Editor shows."""
    sews = [node] if node is not None else [n for n in hou.selectedNodes() if n.type().name() == "garment_sew"]
    if not sews:
        shown = [p.pwd() for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor]
        sews = [n for n in hou.nodeType(hou.sopNodeTypeCategory(), "garment_sew").instances() if n.parent() in shown]
    drapes = _drapes_of(sews[0], SOLVERS) if sews else []
    if not drapes:
        hou.ui.setStatusMessage("Garment Workspace: select a Garment Sew node that feeds a Garment Sim or a Vellum Drape" if not sews else
                                "Garment Workspace: no Garment Sim or Vellum Drape is fed by %s" % sews[0].path(), hou.severityType.Warning)
        return None
    _workspace(sews[0].parent(), drapes[0].parent(), sews[0], 0)
    return {"pattern": sews[0].parent().path(), "garment": drapes[0].parent().path()}


@_main
def shape(node=None):
    """Shelf tool Garment Shape and the Shape Garment button of Garment Sew: enter the drag tool of a Garment Shape
    node (garment_shape.shape) without having to find the node.  Given a Garment Sew node: the Garment Shape behind
    its Vellum Drape.  Given nothing: the selected Garment Shape, else the one in the network a Network Editor shows,
    else the one fed by the Garment Sew node that is selected or shown (the workspace leaves the Network Editor on
    the pattern)."""
    import garment_shape
    is_shape = lambda n: n.type().name() in ("garment_shape", "garment_sim")
    behind = lambda sew: [n for d in _drapes_of(sew, SOLVERS) for n in ([d] if is_shape(d) else d.outputs()) if is_shape(n)]
    if node is not None:
        found = [node] if is_shape(node) else behind(node)
    else:
        found = [n for n in hou.selectedNodes() if is_shape(n)]
    if not found and node is None:
        shown = [p.pwd() for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.NetworkEditor]
        found = [n for net in shown for n in net.children() if is_shape(n)]
        sews = [n for n in hou.selectedNodes() if n.type().name() == "garment_sew"] or                [n for n in hou.nodeType(hou.sopNodeTypeCategory(), "garment_sew").instances() if n.parent() in shown]
        found = found or [n for s in sews for n in behind(s)]
    if not found:
        hou.ui.setStatusMessage("Garment Shape: no Garment Sim or Garment Shape node found. Garment Sim takes the placed panels and the body; Garment Shape goes after a Vellum Drape.", hou.severityType.Warning)
        return None
    garment_shape.shape(found[0], select=False)            # the pattern's parameters and network stay in view
    return found[0].path()


@_main
def drape(node=None, frames=FRAMES, restart=False):
    """Simulate the garments made from this Garment Sew node (all garments when no node is given).

    A Garment Sim node: its cloth solver is started if it is not running (restart=True: again from the flat panels);
    a running one already follows the seams and the pattern.
    A Vellum Drape: a chain with the hold nodes continues from the garment's present shape (short run); restart=True
    drapes from the flat panels.  Vellum Drape keeps its simulation until it is cooked at the start frame again, so a
    changed seam or outline does not show on the garment before this."""
    fed = _drapes_of(node, SOLVERS)
    sims = [n for n in fed if n.type().name() == "garment_sim"]
    if sims:
        import garment_shape
        garment_shape.start(sims[0], flat=restart)         # one garment is simulated at a time
    if len(sims) < len(fed) or not fed:
        _drape(frames, node, restart)
    return frames


SOLVERS = ("vellumdrape", "garment_sim")


def _drapes_of(node, kinds=("vellumdrape",)):
    """Vellum Drape nodes (or the given node types) fed by this node through wires or references (the Object Merge
    in the garment object)."""
    todo = [node] if node is not None else list(hou.nodeType(hou.sopNodeTypeCategory(), "garment_sew").instances())
    seen, found = set(), []
    while todo:
        n = todo.pop()
        if n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name().split("::")[0] in kinds:
            found.append(n)
        else:
            todo.extend(n.outputs())
            todo.extend(n.dependents())
    return found


def _upstream(drape, name):
    """The node called `name` that feeds this Drape, or None."""
    todo, seen = [drape], set()
    for _ in range(256):
        if not todo:
            return None
        node = todo.pop()
        if node is None or node.path() in seen:
            continue
        seen.add(node.path())
        if node.name() == name:
            return node
        todo.extend(node.inputs())
    return None


def _restash(drapes):
    """Hand the current pattern to the garments: press Stash Input on the pattern_at_simulate node of each Drape."""
    n = 0
    for d in drapes:
        stash = _upstream(d, "pattern_at_simulate")
        if stash is not None:
            stash.parm("stashinput").pressButton()
            n += 1
    return n


def _seam_gap(geo):
    """Largest distance (m) between two points that a seam of this mesh will weld: its detail attributes name the
    ordered point groups of both sides."""
    gap = 0.0
    if geo is None or geo.findGlobalAttrib("numseams") is None:
        return gap
    for i in range(geo.attribValue("numseams")):
        a, b = geo.findPointGroup(geo.attribValue("seam%d_a" % i)), geo.findPointGroup(geo.attribValue("seam%d_b" % i))
        if a is None or b is None:
            continue
        for p, q in zip(a.points(), b.points()):
            gap = max(gap, (p.position() - q.position()).length())
    return gap


def stretch(drape):
    """Longest edge / its pattern length of this Drape's result (the stretch_check node of the chain), or None."""
    check = next((n for n in drape.outputs() if n.name() == "stretch_check"), None)
    geo = check.geometry() if check is not None else None
    return geo.attribValue("maxstretch") if geo is not None and geo.findGlobalAttrib("maxstretch") is not None else None


def _begin_run(node=None, frames=FRAMES, restart=False):
    """Prepare the garments of `node` for a simulation; -> (drapes, frames to run, continued).

    A chain made with hold=True continues from the shape the garment has now (unless restart, or the timeline is at
    the start): that shape is copied into the last_drape Stash, the start_from_last_drape wrangle puts the new mesh
    on it, and the run is short (Welding Frame Delay by the widest open seam, then RESUME_SETTLE frames).  A seam that
    is more than RESUME_GAP open makes the run start from the flat panels instead (HOLD_FRAMES frames in such a chain,
    `frames` in a chain without the hold nodes)."""
    drapes = _drapes_of(node)
    continued, run, flat = False, 0, frames
    with hou.undos.disabler():
        for d in drapes:
            last, start = _upstream(d, "last_drape"), _upstream(d, "start_from_last_drape")
            if last is None or start is None:
                continue
            flat = min(frames, HOLD_FRAMES)
            # only after a run of ours: asking a Drape that was never simulated for its geometry at a late frame
            # makes it simulate all the way there first
            draped = d.userData("garment_draped") == "1"
            d.setUserData("garment_draped", "1")
            geo = None if restart or not draped or hou.frame() <= d.parm("startframe").eval() else d.geometry()
            if geo is not None and len(geo.points()) and geo.findPointAttrib("pattern") is not None and geo.findPrimAttrib("panel") is not None:
                keep = hou.Geometry()
                keep.merge(geo)
                last.parm("stash").set(keep)
                start.bypass(False)
                continued = True
            else:
                start.bypass(True)
                d.parm("weldframe").set(int(d.userData("garment_weldframe") or 10))
        _restash(drapes)
        if continued:
            for d in drapes:
                start = _upstream(d, "start_from_last_drape")
                if start is None or start.isBypassed():
                    continue
                full = int(d.userData("garment_weldframe") or 10)
                gap = _seam_gap(start.geometry())          # the new mesh on the old shape, with the seams of now
                hou.session._garment_drape_gap = round(gap, 3)
                if gap > RESUME_GAP:                       # too far apart to pull together around the body: from the flat panels
                    start.bypass(True)
                    d.parm("weldframe").set(full)
                    run = max(run, flat)
                else:
                    weld = RESUME_WELD + int(math.ceil(3 * gap / RESUME_GAP))
                    d.parm("weldframe").set(weld)
                    run = max(run, weld + RESUME_SETTLE)
            continued = run < flat
    import garment_shape
    for n in (n for d in drapes for n in d.outputs() if n.type().name() == "garment_shape"):
        garment_shape.reset(n)                             # a kept shape belongs to the drape it was made from
    return drapes, (run if continued else flat), continued


def _drape(frames, node=None, restart=False):
    """Simulate the garments of `node` from frame 1, one frame per timer tick so the views keep updating.  Each
    Vellum Drape is cooked explicitly at every frame, the start frame included: moving the timeline alone lets the
    viewer skip frames, and then the Drape keeps its old simulation.  Stops if the user starts playback."""
    from PySide6 import QtCore
    old = getattr(hou.session, "_garment_drape_timer", None)
    if old is not None:
        old.stop()
    began = time.monotonic()
    full = frames
    drapes, frames, continued = _begin_run(node, frames, restart)
    timer = QtCore.QTimer()
    timer.setInterval(0)
    done, busy = [0], [False]

    def step():
        if busy[0]:                                        # a slow cook lets Houdini run timers: this tick is inside the last one
            hou.session._garment_drape_nested = getattr(hou.session, "_garment_drape_nested", 0) + 1
            return
        if done[0] >= frames or hou.playbar.isPlaying():
            timer.stop()
            hou.session._garment_drape_took = (done[0], round(time.monotonic() - began, 2))   # frames, seconds
            worst = max([stretch(d) or 0.0 for d in drapes] or [0.0]) if done[0] >= frames else 0.0
            hou.session._garment_drape_stretch = round(worst, 2)
            if continued and worst > TORN:                 # a continued run that tore the cloth: do it again from the flat panels
                hou.ui.setStatusMessage("Garment: the cloth tore (an edge is %.1f times its length); simulating from the flat panels" % worst, hou.severityType.Warning)
                _drape(full, node, restart=True)
                return
            hou.ui.setStatusMessage("Garment: simulated %d frames in %.1f s" % hou.session._garment_drape_took
                                    + (" (continued from the last shape)" if continued else " (from the flat panels)"))
            return
        busy[0] = hou.session._garment_drape_busy = True    # the viewer states do not cook anything while this is set
        done[0] += 1
        try:
            hou.setFrame(done[0])
            for d in drapes:
                # forced at both ends: once a Drape kept showing the garment of the previous seams after a run that
                # had simulated the new ones (zw_sew_3d.out); a forced cook of a cached frame costs nothing
                d.cook(force=done[0] in (1, frames))
        except hou.Error as e:                             # a deleted node ends it too
            timer.stop()
            hou.session._garment_drape_error = (done[0], repr(e))
            hou.ui.setStatusMessage("Garment: the simulation stopped at frame %d: %s" % (done[0], e), hou.severityType.Error)
        finally:
            busy[0] = hou.session._garment_drape_busy = False

    timer.timeout.connect(step)
    hou.session._garment_drape_timer = timer               # keeps the timer alive
    timer.start()


@_main
def make_chain(workspace=True, frames=FRAMES, outlines="pattern", hold=None, solver="newton"):
    """Two objects: the flat pattern and the sewn garment (plan 4.1).  The starter panels are two six-point outlines
    in a Garment Pattern node (draw and edit them in the viewport); outlines="add" makes them with Add nodes and
    Garment Edges instead, the route for outlines drawn with Curve nodes.

    solver="newton": the garment object is the placed panels and a Garment Sim node, whose cloth solver process
    sews and drapes in real time and follows the pattern while it is edited (plan 5.7).  solver="vellum": Vellum
    Drape and Garment Shape, simulated on request over 13 to 40 frames; hold belongs to this route.

    With workspace=True (the shelf tool) it also arranges the views, turns the seam picking tool on and drapes, so
    the result is on screen instead of two closed objects.

    hold (default: on when the workspace is made): the garment object reads the pattern through a Stash node that is
    refreshed only when the garment is simulated (drape()).  Without it every pattern or seam edit makes the garment
    view cook the whole garment chain again (2.5 s for the starter garment) to show the same old drape."""
    newton = solver == "newton"
    if hold is None:
        hold = bool(workspace and hou.isUIAvailable())
    hold = hold and not newton
    with hou.undos.group("Garment Chain"):
        root = hou.node("/obj")
        pat = root.createNode("geo", "pattern")
        pts = ((0, 0), (0.5, 0), (0.5, 0.6), (0.35, 0.6), (0.15, 0.6), (0, 0.6))   # hem, side, shoulder, neck, shoulder, side
        seams = ((1, 0.17), (0, 0.17), (0.94, 1), (0.06, 1))  # two side seams and two shoulder seams (the outline probe D sewed and draped)
        if outlines == "pattern":
            import garment_pattern
            edges = pat.createNode("garment_pattern", "garment_pattern")
            garment_pattern.set_panels(edges, [(name, [(x + px, py) for px, py in pts]) for name, x in (("front", 0.0), ("back", 0.7))])
            ids = ((2, 8), (6, 12), (3, 9), (5, 11))           # point ids are 1..6 and 7..12; an edge has the id of its first corner
        else:
            merge = pat.createNode("merge", "panels")
            for i, (name, x) in enumerate((("front", 0.0), ("back", 0.7))):
                add = pat.createNode("add", name + "_outline")
                add.parm("points").set(len(pts))
                for k, (px, py) in enumerate(pts):
                    add.parmTuple("pt%d" % k).set((x + px, py, 0))
                add.parm("prims").set(1); add.parm("prim0").set(" ".join(str(k) for k in range(len(pts)))); add.parm("closed0").set(1)
                nm = pat.createNode("name", name); nm.setInput(0, add)
                nm.parm("attribname").set("panel"); nm.parm("class").set("primitive"); nm.parm("name1").set(name)
                merge.setInput(i, nm)
            edges = pat.createNode("garment_edges", "garment_edges"); edges.setInput(0, merge)
            ids = ()
        sew = pat.createNode("garment_sew", "garment_sew"); sew.setInput(0, edges)
        sew.parm("seams").set(len(seams))
        for i, pos in enumerate(seams, 1):
            sew.parm("panela%d" % i).set("front"); sew.parmTuple("posa%d" % i).set(pos)
            sew.parm("panelb%d" % i).set("back"); sew.parmTuple("posb%d" % i).set(pos)
            if ids:
                sew.parm("edgea%d" % i).set(ids[i - 1][0]); sew.parm("edgeb%d" % i).set(ids[i - 1][1])
        mesh = pat.createNode("garment_mesh", "garment_mesh"); mesh.setInput(0, sew)
        mesh.setDisplayFlag(True); mesh.setRenderFlag(True)
        pat.layoutChildren()

        sim = root.createNode("geo", "garment")
        om = sim.createNode("object_merge", "from_pattern"); om.parm("objpath1").set(mesh.path())
        if hold:
            mesh.cook()
            om = sim.createNode("stash", "pattern_at_simulate")   # the pattern as it was at the last simulation
            om.setInput(0, sim.node("from_pattern"))
            om.parm("stashinput").pressButton()
        if newton:
            cloth = om
        else:
            cloth = sim.createNode("vellumconstraints", "cloth"); cloth.setInput(0, om); cloth.parm("constrainttype").set("cloth")
        front = sim.createNode("xform", "place_front"); front.setInput(0, cloth, 0)
        front.parm("grouptype").set("prims"); front.parm("group").set("@panel=front"); front.parmTuple("t").set((0, 0, 0.2))
        back = sim.createNode("xform", "place_back"); back.setInput(0, front)
        back.parm("grouptype").set("prims"); back.parm("group").set("@panel=back"); back.parmTuple("t").set((-0.7, 0, -0.2))
        body = sim.createNode("sphere", "body_placeholder")
        body.parm("type").set("polymesh"); body.parmTuple("rad").set((0.19, 0.4, 0.11)); body.parmTuple("t").set((0.25, 0.25, 0))
        body.parm("rows").set(40); body.parm("cols").set(40)
        drape = None if newton else sim.createNode("vellumdrape", "drape")
        if newton:
            shape = sim.createNode("garment_sim", "sim")       # the cloth solver sews and drapes; its drag tool pulls the cloth (plan 5.7)
            shape.setInput(0, back); shape.setInput(1, body)
        else:
            start = back
            if hold:                                           # a later simulation continues from the last one (_begin_run)
                last = sim.createNode("stash", "last_drape")
                in_pattern = _wrangle(sim, "last_in_pattern_space", last, "point", "v@P3 = @P; @P = v@pattern;")
                start = _wrangle(sim, "start_from_last_drape", back, "point", VEX_RESUME, inputs=(in_pattern,))
                start.bypass(True)
            drape.setInput(0, start); drape.setInput(1, cloth, 1); drape.setInput(2, body)
            drape.setUserData("garment_weldframe", str(drape.parm("weldframe").eval()))
            _wrangle(sim, "stretch_check", drape, "detail", VEX_STRETCH)     # read by drape(): did the cloth tear?
            if hold:
                # the working chain: 0.08 instead of 0.13 s per frame at 1.2k points, same drape for one layer of cloth
                # (zx_drape_speed.out).  Turn Self Collisions on again on the Drape for layered garments.
                drape.parm("doselfcollisions").set(0)
            # one-time setup: fixed seam slots whose groups and enable flags follow the mesh through channel references
            drape.parm("doweld").set(1); drape.parm("numseam").set(SLOTS)
            for i in range(1, SLOTS + 1):
                drape.parm("seam_group%d" % i).set('`details("../%s", "seam%d_a")`' % (om.name(), i - 1))
                drape.parm("seam_target%d" % i).set('`details("../%s", "seam%d_b")`' % (om.name(), i - 1))
                drape.parm("seam_enable%d" % i).setExpression('%d <= detail("../%s", "numseams", 0)' % (i, om.name()))
            shape = sim.createNode("garment_shape", "shape")   # welds the seams; its drag tool pulls the cloth (plan 5.6)
            shape.setInput(0, drape, 0); shape.setInput(1, drape, 1); shape.setInput(2, body)
        out = sim.createNode("null", "OUT"); out.setInput(0, shape)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        sim.layoutChildren()
        root.layoutChildren((pat, sim))
    if workspace and hou.isUIAvailable():
        _workspace(pat, sim, sew, frames)
    return {"pattern": pat.path(), "garment": sim.path(), "sew": sew.path(), "mesh": mesh.path(), "drape": drape.path() if drape else None,
            "shape": shape.path(), "out": out.path()}
