"""Probe Z (plain hython, no package): Garment Cut built into a TEMPORARY asset file, so the live session's
houdini/otls/garment_tools.hdalc is not touched until this passes.

Z1 cut one panel of the starter chain: the pieces keep the panel name, the seams stay, nothing errors
Z2 cut both panels, sew the new edges with click-style anchors, drape
Z3 a line that misses, a line through a corner, a slanted line
Z4 a concave panel (four crossings)
Run: hython z_cut.py"""
import sys, os, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "houdini", "python3.13libs"))
import hou
import garment_tools as gt

tmp = tempfile.mkdtemp().replace("\\", "/")
gt.HDA_FILE, gt.SHELF_FILE = tmp + "/garment_tools.hdalc", tmp + "/garment.shelf"
print("licence", hou.licenseCategory(), "| built", gt.build_hdas())
print("types", [t for t in ("garment_edges", "garment_cut", "garment_sew", "garment_mesh") if hou.nodeType(hou.sopNodeTypeCategory(), t)])


OUTLINES = sys.argv[1] if len(sys.argv) > 1 else "add"     # "pattern": the chain that starts with a Garment Pattern node (edge ids)
print("outlines", OUTLINES)


def chain(panel, origin, angle, gap=0.05):
    r = gt.make_chain(workspace=False, solver="vellum", outlines=OUTLINES)
    pat = hou.node(r["pattern"])
    cut = pat.createNode("garment_cut", "garment_cut"); cut.setInput(0, pat.node("garment_edges") or pat.node("garment_pattern"))
    cut.parm("panel").set(panel); cut.parmTuple("origin").set(origin); cut.parm("angle").set(angle); cut.parm("gap").set(gap)
    hou.node(r["sew"]).setInput(0, cut)
    return r, cut


def msgs(n):
    try:
        n.cook(force=True)
    except hou.Error:
        pass
    return n.errors(), n.warnings()


def edges(geo):
    out = {}
    for p in geo.prims():
        out.setdefault(p.attribValue("panel"), []).append(round(p.intrinsicValue("measuredperimeter"), 3))
    return {k: out[k] for k in sorted(out)}


def sewn(sew):
    g = sew.geometry()
    return sorted((p.attribValue("seam") + 1, p.attribValue("panel"), p.attribValue("edge"), round(p.intrinsicValue("measuredperimeter"), 3), p.attribValue("rev")) for p in g.prims() if p.attribValue("seam") >= 0)


def areas(mesh):
    a = {}
    for p in mesh.geometry().prims():
        a[p.attribValue("panel")] = a.get(p.attribValue("panel"), 0) + p.intrinsicValue("measuredarea")
    return {k: round(a[k], 4) for k in sorted(a)}


def pieces(mesh):
    c = mesh.parent().createNode("connectivity"); c.setInput(0, mesh); c.parm("connecttype").set("prim")
    n = len(set(p.attribValue("class") for p in c.geometry().prims()))
    c.destroy()
    return n


def anchor(geo, pos):
    """What the pick tool stores for a click at pos (viewer_states/garment_sew_pick.py _click_free)."""
    prim, u, v = geo.nearestPrim(hou.Vector3(pos[0], pos[1], 0))[:3]
    u = u / max(1, len(prim.vertices()) - 1)
    a = prim.positionAtInterior(0.25 if u < 0.5 else 0.75, 0)
    panel = prim.attribValue("panel")
    box = geo.primBoundingBox("@panel=%s" % panel)
    mn, size = box.minvec(), box.sizevec()
    return panel, tuple(round((a[i] - mn[i]) / size[i], 4) if size[i] > 1e-9 else 0.0 for i in range(2))


def add_seam(sew, a, b):
    n = sew.parm("seams").eval() + 1
    sew.parm("seams").set(n)
    sew.parm("panela%d" % n).set(a[0]); sew.parmTuple("posa%d" % n).set(a[1])
    sew.parm("panelb%d" % n).set(b[0]); sew.parmTuple("posb%d" % n).set(b[1])
    return n


def drape_report(r, frames=60):
    dr, mesh, cloth = hou.node(r["drape"]), hou.node(r["mesh"]), hou.node(r["garment"]).node("cloth")
    t0 = time.time()
    for f in range(1, frames + 1):
        hou.setFrame(f); dr.cook()
    geo, flat = dr.geometry(0), mesh.geometry()
    gaps = []
    for i in range(flat.attribValue("numseams")):
        A = geo.findPointGroup(flat.attribValue("seam%d_a" % i)).points(); B = geo.findPointGroup(flat.attribValue("seam%d_b" % i)).points()
        gaps.append((len(A), len(B), round(max((a.position() - b.position()).length() for a, b in zip(A, B)), 4)))
    pairs = [(p.vertices()[0].point().number(), p.vertices()[1].point().number(), p.attribValue("restlength")) for p in cloth.geometry(1).prims() if p.attribValue("type") == "distance"]
    q = [(geo.point(a).position() - geo.point(b).position()).length() / L for a, b, L in pairs if L > 0]
    og = hou.node(r["out"]).geometry(); bb = og.boundingBox()
    return "drape f%d (%.2f s/frame): seams (ptsA, ptsB, gap) %s | edge/rest mean %.3f min %.3f max %.3f | OUT %d pts, y %.3f..%.3f | errors %s %s" % (
        frames, (time.time() - t0) / frames, gaps, sum(q) / len(q), min(q), max(q), len(og.points()), bb.minvec()[1], bb.maxvec()[1], dr.errors(), hou.node(r["out"]).errors())


def section(title, fn):
    print("\n=== " + title)
    t0 = time.time()
    fn()
    print("    (%.1f s)" % (time.time() - t0))


def z1():
    r, cut = chain("front", (0.25, 0.3), 0)
    sew, mesh = hou.node(r["sew"]), hou.node(r["mesh"])
    print("cut msgs", msgs(cut), "| unique points", len(cut.geometry().points()) == sum(len(p.vertices()) for p in cut.geometry().prims()))
    print("edges (lengths) per panel", edges(cut.geometry()))
    print("edge numbers", {k: sorted(p.attribValue("edge") for p in cut.geometry().prims() if p.attribValue("panel") == k) for k in edges(cut.geometry())})
    b = cut.geometry().primBoundingBox("@panel=front")
    print("front y range", (round(b.minvec()[1], 3), round(b.maxvec()[1], 3)), "(0..0.6 before; the upper piece moved up by the gap)")
    print("sew msgs", msgs(sew))
    print("sewn (seam, panel, edge, length, rev)", sewn(sew))
    print("mesh msgs", msgs(mesh), "| areas", areas(mesh), "| numseams", mesh.geometry().attribValue("numseams"))
    print(drape_report(r))


def z2():
    r, cut = chain("", (0.25, 0.3), 0)
    sew, mesh = hou.node(r["sew"]), hou.node(r["mesh"])
    g = cut.geometry()
    print("cut msgs", msgs(cut), "| edges per panel", {k: len(v) for k, v in edges(g).items()})
    print("sew msgs before new seams", msgs(sew), "| sewn", sewn(sew))
    gap = cut.parm("gap").eval()
    clicks = [  # (click on A, click on B): upper side seams, then each panel's two cut edges
        ((0.5, 0.35 + gap), (1.2, 0.35 + gap)), ((0.0, 0.35 + gap), (0.7, 0.35 + gap)),
        ((0.1, 0.3 + gap), (0.1, 0.3)), ((0.8, 0.3 + gap), (0.8, 0.3)),
    ]
    for a, b in clicks:
        A, B = anchor(g, a), anchor(g, b)
        print("  seam %d: %s <-> %s" % (add_seam(sew, A, B), A, B))
    print("sew msgs", msgs(sew), "| sewn", sewn(sew))
    print("mesh msgs", msgs(mesh), "| areas", areas(mesh), "sum %.4f (uncut 2 x 0.3)" % sum(areas(mesh).values()))
    print(drape_report(r))


def z3():
    for label, panel, origin, angle in (("misses (y = 2)", "front", (0.25, 2.0), 0), ("through the corner (0, 0) at 45 deg", "front", (0, 0), 45),
                                        ("slanted 20 deg", "front", (0.25, 0.3), 20), ("vertical through the neck", "front", (0.25, 0.3), 90)):
        r, cut = chain(panel, origin, angle)
        sew, mesh = hou.node(r["sew"]), hou.node(r["mesh"])
        print(label, "| cut msgs", msgs(cut), "| edges", {k: len(v) for k, v in edges(cut.geometry()).items()}, "| sew msgs", msgs(sew), "| mesh msgs", msgs(mesh),
              "| areas", areas(mesh), "| mesh pieces", len(hou.node(r["mesh"]).geometry().findPrimAttrib("panel").strings()), "panels,", pieces(mesh), "connected pieces")


def z4():
    r, cut = chain("front", (0.25, 0.5), 0)
    add = hou.node(r["pattern"]).node("front_outline")       # a U shape: the line at y 0.5 crosses both arms
    pts = ((0, 0), (0.5, 0), (0.5, 0.6), (0.35, 0.6), (0.35, 0.2), (0.15, 0.2), (0.15, 0.6), (0, 0.6))
    add.parm("points").set(len(pts))
    for k, (px, py) in enumerate(pts):
        add.parmTuple("pt%d" % k).set((px, py, 0))
    add.parm("prim0").set(" ".join(str(k) for k in range(len(pts))))
    sew, mesh = hou.node(r["sew"]), hou.node(r["mesh"])
    sew.parm("seams").set(0)
    print("cut msgs", msgs(cut), "| edges", edges(cut.geometry()))
    print("mesh msgs", msgs(mesh), "| areas", areas(mesh), "(U shape 0.5 x 0.6 minus 0.2 x 0.4 = 0.22)")


section("Z1 cut front only: old seams stay on the pieces", z1)
section("Z2 cut both panels, sew the new edges, drape", z2)
section("Z3 lines that miss, touch a corner, slant", z3)
if OUTLINES == "add":                                     # Z4 edits the Add node of the front outline
    section("Z4 concave panel, four crossings", z4)
