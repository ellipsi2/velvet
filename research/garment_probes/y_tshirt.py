"""Probe Y (hython with the repo package): a T-shirt with set-in sleeves through the three Garment assets.

Four panels (front, back, two sleeves), ten seams: two sides, two shoulders, and per sleeve the underarm seam (two
edges of the same panel) and the two halves of the sleeve cap onto the front and the back armhole.  The plan's stage 3
criterion is this garment; until now only two-panel garments had been run.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython y_tshirt.py"""
import hou, os, time
import garment_tools as gt

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")

BODY = [(0, 0), (0.5, 0), (0.5, 0.38), (0.44, 0.58), (0.33, 0.6), (0.17, 0.6), (0.06, 0.58), (0, 0.38)]
#        e0 hem   e1 side R    e2 armhole R   e3 shoulder R  e4 neck   e5 shoulder L   e6 armhole L   e7 side L
SLEEVE = [(0, 0), (0.3, 0), (0.33, 0.12), (0.15, 0.2), (-0.03, 0.12)]
#          e0 cuff   e1 underarm R   e2 cap, front half   e3 cap, back half   e4 underarm L
PANELS = {"front": (BODY, 0.0), "back": (BODY, 0.7), "sleeve_r": (SLEEVE, 1.5), "sleeve_l": (SLEEVE, 2.0)}


def anchor(panel, edge, end):
    """What a click near one end of an edge stores: the point a quarter of the way along the edge from that end,
    relative to the panel's bounding box.  end 0 = the edge's first point, 1 = its last point."""
    pts, _ = PANELS[panel]
    a, b = pts[edge], pts[(edge + 1) % len(pts)]
    t = 0.25 if end == 0 else 0.75
    p = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return panel, (round((p[0] - min(xs)) / (max(xs) - min(xs)), 4), round((p[1] - min(ys)) / (max(ys) - min(ys)), 4))


SEAMS = [  # (side A, side B): each given by panel, edge, and the end the two clicks are near (matching ends)
    ("side R", anchor("front", 1, 0), anchor("back", 1, 0)),
    ("side L", anchor("front", 7, 1), anchor("back", 7, 1)),
    ("shoulder R", anchor("front", 3, 0), anchor("back", 3, 0)),
    ("shoulder L", anchor("front", 5, 1), anchor("back", 5, 1)),
    ("sleeve R underarm", anchor("sleeve_r", 1, 0), anchor("sleeve_r", 4, 1)),         # cuff ends together
    ("sleeve R cap to front armhole", anchor("sleeve_r", 2, 0), anchor("front", 2, 0)),  # underarm ends together
    ("sleeve R cap to back armhole", anchor("sleeve_r", 3, 1), anchor("back", 2, 0)),
    ("sleeve L underarm", anchor("sleeve_l", 1, 0), anchor("sleeve_l", 4, 1)),
    ("sleeve L cap to front armhole", anchor("sleeve_l", 2, 0), anchor("front", 6, 1)),
    ("sleeve L cap to back armhole", anchor("sleeve_l", 3, 1), anchor("back", 6, 1)),
]


def build(name="tshirt", edgelen=0.03):
    obj = hou.node("/obj").createNode("geo", name)
    merge = obj.createNode("merge", "panels")
    for i, (pname, (pts, x)) in enumerate(PANELS.items()):
        add = obj.createNode("add", pname + "_outline")
        add.parm("points").set(len(pts))
        for k, (px, py) in enumerate(pts):
            add.parmTuple("pt%d" % k).set((x + px, py, 0))
        add.parm("prims").set(1); add.parm("prim0").set(" ".join(str(k) for k in range(len(pts)))); add.parm("closed0").set(1)
        nm = obj.createNode("name", pname); nm.setInput(0, add)
        nm.parm("attribname").set("panel"); nm.parm("class").set("primitive"); nm.parm("name1").set(pname)
        merge.setInput(i, nm)
    edges = obj.createNode("garment_edges", "garment_edges"); edges.setInput(0, merge)
    sew = obj.createNode("garment_sew", "garment_sew"); sew.setInput(0, edges)
    sew.parm("edgelen").set(edgelen); sew.parm("seams").set(len(SEAMS))
    for i, (_, a, b) in enumerate(SEAMS, 1):
        sew.parm("panela%d" % i).set(a[0]); sew.parmTuple("posa%d" % i).set(a[1])
        sew.parm("panelb%d" % i).set(b[0]); sew.parmTuple("posb%d" % i).set(b[1])
    mesh = obj.createNode("garment_mesh", "garment_mesh"); mesh.setInput(0, sew)
    cloth = obj.createNode("vellumconstraints", "cloth"); cloth.setInput(0, mesh); cloth.parm("constrainttype").set("cloth")
    # placement (P only, after the constraints were made on the flat mesh): body panels in front of and behind the
    # body, sleeves as horizontal sheets at the sides with the cap towards the armhole
    place = obj.createNode("attribwrangle", "place_panels"); place.setInput(0, cloth, 0)
    place.parm("class").set("point"); place.parm("snippet").set('''
string pn = prim(0, "panel", pointprims(0, @ptnum)[0]);
vector p = v@pattern;
if (pn == "front") @P = set(p.x, p.y, 0.2);
if (pn == "back") @P = set(p.x - 0.7, p.y, -0.2);
if (pn == "sleeve_r") @P = set(0.52 + (0.2 - p.y), 0.5, (p.x - 1.5) - 0.15);
if (pn == "sleeve_l") @P = set(-0.02 - (0.2 - p.y), 0.5, (p.x - 2.0) - 0.15);
''')
    body = obj.createNode("sphere", "body"); body.parm("type").set("polymesh")
    body.parmTuple("rad").set((0.19, 0.4, 0.11)); body.parmTuple("t").set((0.25, 0.25, 0)); body.parm("rows").set(40); body.parm("cols").set(40)
    dr = obj.createNode("vellumdrape", "drape"); dr.setInput(0, place); dr.setInput(1, cloth, 1); dr.setInput(2, body)
    dr.parm("doweld").set(1); dr.parm("numseam").set(gt.SLOTS)
    for i in range(1, gt.SLOTS + 1):
        dr.parm("seam_group%d" % i).set('`details("../%s", "seam%d_a")`' % (mesh.name(), i - 1))
        dr.parm("seam_target%d" % i).set('`details("../%s", "seam%d_b")`' % (mesh.name(), i - 1))
        dr.parm("seam_enable%d" % i).setExpression('%d <= detail("../%s", "numseams", 0)' % (i, mesh.name()))
    post = obj.createNode("vellumpostprocess", "apply_welds"); post.setInput(0, dr, 0); post.setInput(1, dr, 1); post.parm("doweld").set(1)
    obj.layoutChildren()
    return obj, sew, mesh, cloth, dr, post


def report(mesh, cloth, dr, geo):
    flat = mesh.geometry()
    rows = []
    for i in range(flat.attribValue("numseams")):
        ga, gb = flat.attribValue("seam%d_a" % i), flat.attribValue("seam%d_b" % i)
        A, B = geo.findPointGroup(ga).points(), geo.findPointGroup(gb).points()
        fa, fb = flat.findPointGroup(ga), flat.findPointGroup(gb)
        la = sum((fa.points()[k].position() - fa.points()[k + 1].position()).length() for k in range(len(A) - 1))
        lb = sum((fb.points()[k].position() - fb.points()[k + 1].position()).length() for k in range(len(B) - 1))
        gap = max((a.position() - b.position()).length() for a, b in zip(A, B))
        rows.append("  seam %2d %-30s %-12s <-> %-12s %2d/%2d pts, lengths %.3f / %.3f, ordered %s, max gap %.5f" % (
            i + 1, SEAMS[i][0], ga, gb, len(A), len(B), la, lb, fa.isOrdered() and fb.isOrdered(), gap))
    pairs = [(p.vertices()[0].point().number(), p.vertices()[1].point().number(), p.attribValue("restlength")) for p in cloth.geometry(1).prims() if p.attribValue("type") == "distance"]
    r = [(geo.point(a).position() - geo.point(b).position()).length() / L for a, b, L in pairs if L > 0]
    bb = geo.boundingBox()
    return "\n".join(rows) + "\n  edge/rest mean %.3f min %.3f max %.3f | bbox x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f | welded points %d" % (
        sum(r) / len(r), min(r), max(r), bb.minvec()[0], bb.maxvec()[0], bb.minvec()[1], bb.maxvec()[1], bb.minvec()[2], bb.maxvec()[2],
        sum(1 for p in geo.points() if p.attribValue("weld") >= 0) if geo.findPointAttrib("weld") else -1)


if __name__ == "__main__":
    print("licence", hou.licenseCategory())
    obj, sew, mesh, cloth, dr, post = build()
    try:
        sew.cook()
    except hou.Error:
        pass
    sg = sew.geometry()
    print("sew errors %s warnings %s" % (sew.errors(), sew.warnings()))
    if sg is not None:
        print("sewn edges (panel, edge, seam, side, rev, segs):", sorted((p.attribValue("panel"), p.attribValue("edge"), p.attribValue("seam") + 1, p.attribValue("seamside"), p.attribValue("rev"), p.attribValue("segs")) for p in sg.prims() if p.attribValue("seam") >= 0))
    flat = mesh.geometry()
    print("mesh errors %s | points %d, panels %s, numseams %s" % (mesh.errors(), len(flat.points()) if flat else -1, sorted(set(p.attribValue("panel") for p in flat.prims())) if flat else None, flat.attribValue("numseams") if flat else None))
    print("drape slots enabled", sum(dr.parm("seam_enable%d" % i).eval() for i in range(1, gt.SLOTS + 1)))
    for upto in (1, 40, 80, 120):
        t0 = time.time()
        for f in range(int(hou.frame()) + (0 if upto == 1 else 1), upto + 1):
            hou.setFrame(f); dr.cook()
        print("frame %d (%.1f s): drape errors %s warnings %s" % (upto, time.time() - t0, dr.errors(), dr.warnings()))
        print(report(mesh, cloth, dr, dr.geometry(0)))
    og = post.geometry()
    print("after Apply Welds: %d points (drape %d), errors %s" % (len(og.points()), len(dr.geometry(0).points()), post.errors()))
    hou.hipFile.save(HERE + "/tshirt.hiplc")
    print("saved tshirt.hiplc")
