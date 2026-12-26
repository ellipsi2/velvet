"""Garment Pattern node (houdini/python3.13libs/garment_pattern.py) and edge-id seams in Garment Sew, headless.
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zu_pattern.py"""
import os, tempfile
import hou
import garment_tools as gt
import garment_pattern as gp

print("types", [t for t in ("garment_pattern", "garment_sew") if hou.nodeType(hou.sopNodeTypeCategory(), t)])


def drape(r, frames=40):
    for f in range(1, frames + 1):
        hou.setFrame(f)
        hou.node(r["drape"]).cook()
    g = hou.node(r["out"]).geometry()
    bb = g.boundingBox()
    return len(g.points()), round(bb.minvec()[1], 3), round(bb.maxvec()[1], 3)


def seams(sew):
    try:
        g = sew.geometry()
    except hou.OperationFailed:
        g = None
    if g is None:
        return "COOK FAILED %s" % (sew.errors(),)
    return sorted((p.attribValue("seamidx"), p.attribValue("seamside"), p.attribValue("panel"), p.attribValue("edge"), p.attribValue("rev"))
                  for p in g.prims() if p.attribValue("seam") >= 0)


def edge_table(node):
    return [(p.attribValue("panel"), p.attribValue("edge"), round(p.intrinsicValue("measuredperimeter"), 4)) for p in node.geometry().prims()]


print("\n-- P1 output contract, against the Add-node chain")
old = gt.make_chain(workspace=False, solver="vellum", outlines="add")
new = gt.make_chain(workspace=False, solver="vellum")
pat = hou.node(new["pattern"] + "/garment_pattern")
a, b = edge_table(hou.node(old["pattern"] + "/garment_edges")), edge_table(pat)
print("edges", len(a), len(b), "same panel / edge / length:", a == b)
g = pat.geometry()
print("attributes", sorted(x.name() for x in g.primAttribs()), "edge ids", [p.attribValue("edgeid") for p in g.prims()])
print("points per edge", sorted({len(p.vertices()) for p in g.prims()}), "errors", pat.errors())

print("\n-- P2 sewing by edge id")
sew, sew_old = hou.node(new["sew"]), hou.node(old["sew"])
print("seams", seams(sew))
print("same as by position:", seams(sew) == seams(sew_old), "errors", sew.errors(), sew.warnings())
m_new, m_old = hou.node(new["mesh"]).geometry(), hou.node(old["mesh"]).geometry()
print("mesh points", len(m_new.points()), len(m_old.points()), "numseams", m_new.attribValue("numseams"), m_old.attribValue("numseams"))

print("\n-- P3 drape, 40 frames (points, y min, y max)")
print("pattern node:", drape(new), " Add nodes:", drape(old))
hou.setFrame(1)

print("\n-- P4 one point moved (the moves of zt_seam_identity.out); front ids: 1 (0,0) 2 (0.5,0) 3 (0.5,0.6) 4 (0.35,0.6) 5 (0.15,0.6) 6 (0,0.6)")
base = seams(sew)
moves = (("hem right corner out 0.3 / down 0.2", 2, (0.8, -0.2)), ("hem right corner far out 1.0", 2, (1.5, 0.0)),
         ("hem left corner down 0.6", 1, (0.0, -0.6)), ("shoulder tip up 0.3", 3, (0.5, 0.9)), ("neck point up 0.4", 4, (0.35, 1.0)))
for label, pid, pos in moves:
    panels, nextid = gp.load(pat)
    pt = [p for p in panels[0]["pts"] if p[3] == pid][0]
    keep = pt[:2]
    pt[0], pt[1] = pos
    gp.store(pat, panels, nextid)
    print("%-40s same edges and directions: %s  errors %s warnings %s" % (label, seams(sew) == base, sew.errors(), [w[:58] for w in sew.warnings()]))
    pt[0], pt[1] = keep
    gp.store(pat, panels, nextid)
print("restored", seams(sew) == base)

print("\n-- P5 a sewn corner deleted (front shoulder tip, id 3: the shoulder edge 3 is gone, the side edge 2 now ends at id 4)")
panels, nextid = gp.load(pat)
saved = [list(p) for p in panels[0]["pts"]]
panels[0]["pts"] = [p for p in panels[0]["pts"] if p[3] != 3]
gp.store(pat, panels, nextid)
print("seams", seams(sew))
print("errors", sew.errors(), "warnings", sew.warnings())
m = hou.node(new["mesh"])
print("mesh errors", m.errors(), "numseams", m.geometry().attribValue("numseams"), "edge ids", [p.attribValue("edgeid") for p in pat.geometry().prims() if p.attribValue("panel") == "front"])
panels[0]["pts"] = saved
gp.store(pat, panels, nextid)
print("put back:", seams(sew) == base)

print("\n-- P6 a point added on a sewn edge (front side, id 2 -> 3), and P7 a curve point on the hem")
panels, nextid = gp.load(pat)
i = [k for k, p in enumerate(panels[0]["pts"]) if p[3] == 2][0]
panels[0]["pts"].insert(i + 1, [0.5, 0.3, gp.CORNER, nextid]); nextid += 1
gp.store(pat, panels, nextid)
print("seams", seams(sew))
after_split = seams(sew)
print("warnings", sew.warnings(), "front edges", [(p.attribValue("edgeid"), round(p.intrinsicValue("measuredperimeter"), 3)) for p in pat.geometry().prims() if p.attribValue("panel") == "front"])
panels[0]["pts"].insert(1, [0.25, -0.05, gp.CURVE, nextid]); nextid += 1
gp.store(pat, panels, nextid)
print("hem with a curve point 5 cm below its middle: length %.4f (straight 0.5), edges of front %d, seams unchanged %s"
      % ([p for p in pat.geometry().prims() if p.attribValue("edgeid") == 1][0].intrinsicValue("measuredperimeter"),
         len([p for p in pat.geometry().prims() if p.attribValue("panel") == "front"]), seams(sew) == after_split))
print("mesh errors", hou.node(new["mesh"]).errors(), "mesh points", len(hou.node(new["mesh"]).geometry().points()))

print("\n-- P8 add_panel: clockwise input is stored counter-clockwise, names are unique")
panels, nextid = gp.load(pat)
nextid = gp.add_panel(panels, nextid, [(2, 0), (2, 0.3), (2.4, 0.3), (2.4, 0)])
nextid = gp.add_panel(panels, nextid, [(3, 0), (3.2, 0), (3.2, 0.2)], "front")
print("names", [p["name"] for p in panels], "areas", [round(gp.area(p["pts"]), 4) for p in panels])
gp.store(pat, panels, nextid)
print("edges now", len(pat.geometry().prims()), "errors", pat.errors(), sew.errors())

print("\n-- P9 saved with the scene")
path = os.path.join(tempfile.gettempdir(), "zu_pattern_test.hiplc")
before = gp.load(pat)
hou.hipFile.save(path)
hou.hipFile.load(path, suppress_save_prompt=True)
pat = hou.node(new["pattern"] + "/garment_pattern")
print("same after save and load:", gp.load(pat) == before, "seams", len(seams(hou.node(new["sew"]))) // 2)
os.remove(path)

print("\n-- P10 hold=True: the garment reads the pattern through a Stash node that is refreshed only when it is simulated")
hou.hipFile.clear(suppress_save_prompt=True)
h = gt.make_chain(workspace=False, solver="vellum", hold=True)
sew, drp, pat = hou.node(h["sew"]), hou.node(h["drape"]), hou.node(h["pattern"] + "/garment_pattern")
stash = hou.node(h["garment"] + "/pattern_at_simulate")
print("garment nodes", [n.name() for n in hou.node(h["garment"]).children()])
print("first drape", drape(h))
counts = (stash.cookCount(), drp.cookCount())
n = sew.parm("seams").eval() + 1                       # sew the two hems (edge ids 1 and 7): a fifth seam
sew.parm("seams").set(n); sew.parm("edgea%d" % n).set(1); sew.parm("edgeb%d" % n).set(7)
panels, nextid = gp.load(pat)
[p for p in panels[0]["pts"] if p[3] == 3][0][1] = 0.7     # and move the front shoulder tip up 10 cm
gp.store(pat, panels, nextid)
on = lambda: sum(drp.parm("seam_enable%d" % i).eval() for i in range(1, gt.SLOTS + 1))
print("after a seam and a point edit: mesh numseams", hou.node(h["mesh"]).geometry().attribValue("numseams"), "| Drape slots on", on(),
      "| stash / drape need a cook", (stash.needsToCook(), drp.needsToCook()), "| cook counts unchanged", (stash.cookCount(), drp.cookCount()) == counts)
print("garment still", (len(hou.node(h["out"]).geometry().points()),))
print("_restash pressed", gt._restash(gt._drapes_of(sew)), "| Drape slots on", on())
hou.setFrame(1)
print("second drape", drape(h), "errors", drp.errors())
