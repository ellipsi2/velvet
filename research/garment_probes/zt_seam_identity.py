"""Does a seam stay on its edge when ONE outline point is moved (what an Edit Pattern tool does)?
Seams are stored as panel name + position inside the panel's bounding box (plan 5.3).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zt_seam_identity.py"""
import hou
import garment_tools

r = garment_tools.make_chain(workspace=False, solver="vellum", outlines="add")
sew = hou.node(r["sew"])
add = hou.node(r["pattern"] + "/front_outline")


def seams():
    try:
        g = sew.geometry()
    except hou.OperationFailed:
        g = None
    if g is None:                                          # the node failed to cook
        return "COOK FAILED"
    return sorted((p.attribValue("seam"), p.attribValue("seamside"), p.attribValue("panel"), p.attribValue("edge"), p.attribValue("rev"))
                  for p in g.prims() if p.attribValue("seam") >= 0)


base = seams()
print("base", base, sew.errors(), sew.warnings())
# front outline points: 0 (0,0) hem left, 1 (0.5,0) hem right, 2 (0.5,0.6), 3 (0.35,0.6), 4 (0.15,0.6), 5 (0,0.6)
moves = (("hem right corner out 0.3 / down 0.2", 1, (0.8, -0.2, 0)),
         ("hem right corner far out 1.0", 1, (1.5, 0.0, 0)),
         ("hem left corner down 0.6", 0, (0.0, -0.6, 0)),
         ("shoulder tip up 0.3", 2, (0.5, 0.9, 0)),
         ("neck point up 0.4", 3, (0.35, 1.0, 0)))
for label, k, pos in moves:
    old = add.parmTuple("pt%d" % k).eval()
    add.parmTuple("pt%d" % k).set(pos)
    now = seams()
    same = now == base
    print("%-40s same edges and directions: %s  errors %s warnings %s" % (label, same, sew.errors(), [w[:60] for w in sew.warnings()]))
    if not same:
        print("    now", now)
    add.parmTuple("pt%d" % k).set(old)
print("restored", seams() == base)
