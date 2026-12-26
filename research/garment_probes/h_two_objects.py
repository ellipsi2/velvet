"""Probe H: pattern and simulation in two separate objects, joined by an Object Merge (the layout the mockup draws).

Does Object Merge keep the ordered seam groups, the detail strings and the attributes, and does Vellum Drape still
resolve its seams through channel references to the Object Merge node?
Run: hython h_two_objects.py   (after d_design.py)"""
import hou, os

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
hou.hipFile.load(HERE + "/prototype_v2.hiplc", suppress_save_prompt=True, ignore_load_warnings=True)
pat = hou.node("/obj/garment_v2")
flat = pat.node("panel_on_prims")
T = hou.sopNodeTypeCategory().nodeTypes()
print("object merge node type:", [k for k in T if "merge" in k and "object" in k])

sim = hou.node("/obj").createNode("geo", "garment_sim")
om = sim.createNode("object_merge", "from_pattern")
om.parm("objpath1").set(flat.path())
g = om.geometry()
src = flat.geometry()
print("Object Merge: pts %d (source %d), errors %s" % (len(g.points()), len(src.points()), om.errors()))
print("  detail attribs kept:", {n: g.attribValue(n) for n in ("numseams", "seam0_a", "seam0_b")})
print("  point attribs kept:", [a.name() for a in g.pointAttribs() if a.name() in ("pattern", "uv", "materialuv", "patch")], "prim:", [a.name() for a in g.primAttribs() if a.name() == "panel"])
grp = g.findPointGroup(g.attribValue("seam0_a"))
print("  seam group %s: %d pts, ordered %s, same order as source %s" % (grp.name(), len(grp.points()), grp.isOrdered(),
      [p.number() for p in grp.points()] == [p.number() for p in src.findPointGroup(grp.name()).points()]))

vc = sim.createNode("vellumconstraints", "cloth"); vc.setInput(0, om); vc.parm("constrainttype").set("cloth")
xf = sim.createNode("xform", "place_front"); xf.setInput(0, vc, 0); xf.parm("grouptype").set("prims"); xf.parm("group").set("@panel=front"); xf.parmTuple("t").set((0, 0, 0.2))
xb = sim.createNode("xform", "place_back"); xb.setInput(0, xf); xb.parm("grouptype").set("prims"); xb.parm("group").set("@panel=back"); xb.parmTuple("t").set((-0.7, 0, -0.2))
body = sim.createNode("object_merge", "body"); body.parm("objpath1").set(pat.node("body").path())
dr = sim.createNode("vellumdrape", "drape"); dr.setInput(0, xb); dr.setInput(1, vc, 1); dr.setInput(2, body)
dr.parm("doweld").set(1); dr.parm("numseam").set(16)
for i in range(1, 17):
    dr.parm("seam_group%d" % i).set('`details("../%s", "seam%d_a")`' % (om.name(), i - 1))
    dr.parm("seam_target%d" % i).set('`details("../%s", "seam%d_b")`' % (om.name(), i - 1))
    dr.parm("seam_enable%d" % i).setExpression('%d <= detail("../%s", "numseams", 0)' % (i, om.name()))
print("drape seam 1 resolves to", dr.parm("seam_group1").eval(), "<->", dr.parm("seam_target1").eval(), "| enabled slots", sum(dr.parm("seam_enable%d" % i).eval() for i in range(1, 17)))
for f in range(1, 61):
    hou.setFrame(f); dr.cook()
dg = dr.geometry(0)
gaps = []
for i in range(g.attribValue("numseams")):
    A, B = dg.findPointGroup(g.attribValue("seam%d_a" % i)).points(), dg.findPointGroup(g.attribValue("seam%d_b" % i)).points()
    gaps.append(max((a.position() - b.position()).length() for a, b in zip(A, B)))
print("drape in the second object, f60: max seam gap %.5f, welded points %d, errors %s" % (max(gaps), sum(1 for p in dg.points() if p.attribValue("weld") >= 0), dr.errors()))
