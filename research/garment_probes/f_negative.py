"""Probe F: the approaches that did NOT work, reproduced so the plan can cite them.

F1 Carve with only "Cut At All Internal U Breakpoints" (without "Only At Breakpoints") does not split
F2 a point group built in VEX is unordered: the seam order of a Planar Patch group is lost
F3 Vellum Brush wired straight to a live Vellum Drape does not simulate
Run: hython f_negative.py   (after b_chain.py)"""
import hou, os

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
hou.hipFile.load(HERE + "/prototype.hiplc", suppress_save_prompt=True, ignore_load_warnings=True)
obj = hou.node("/obj/garment")

print("=== F1")
for only in (0, 1):
    c = obj.createNode("carve")
    c.setInput(0, obj.node("outlines"))
    for nm, v in (("firstu", 1), ("domainu1", 0), ("secondu", 1), ("domainu2", 1), ("onlybreakpoints1", only), ("allubreakpoints", 1), ("keepin", 1), ("keepout", 1)):
        c.parm(nm).set(v)
    print("Carve allubreakpoints=1, onlybreakpoints1=%d -> prims %d" % (only, len(c.geometry().prims())))

print("=== F2")
flat = obj.node("panel_on_prims")
w = obj.createNode("attribwrangle", "copy_group_in_vex")
w.setInput(0, flat)
w.parm("class").set("detail")
w.parm("snippet").set('foreach (int pt; expandpointgroup(0, "front_e5")) setpointgroup(0, "copy", pt, 1);')
g = w.geometry()
src, cp = g.findPointGroup("front_e5"), g.findPointGroup("copy")
a, b = [p.number() for p in src.points()], [p.number() for p in cp.points()]
print("Planar Patch group front_e5: ordered %s, first/last point %d/%d" % (src.isOrdered(), a[0], a[-1]))
print("VEX copy of it             : ordered %s, first/last point %d/%d, same order %s, same members %s" % (cp.isOrdered(), b[0], b[-1], a == b, sorted(a) == sorted(b)))

print("=== F3")
drape = obj.node("drape")
for f in range(1, 61):
    hou.setFrame(f)
    drape.cook()
dg = drape.geometry(0)
gap = lambda geo: max((x.position() - y.position()).length() for x, y in zip(geo.findPointGroup("front_e1").points(), geo.findPointGroup("back_e1").points()))
print("drape at frame 60: side seam gap %.4f" % gap(dg))
br = obj.createNode("vellumbrush", "brush_on_live_drape")
for i in range(3):
    br.setInput(i, drape, i)
br.parm("simmode").set("settle")
g0 = br.geometry(0)
p0 = [p.position() for p in g0.points()]
print("brush wired to the live drape, frame 60: side seam gap %.4f (0.4 = panels still apart, as arranged)" % gap(g0))
br.parm("omitdynamics").set(0)
for _ in range(20):
    br.parm("simframe").set(br.parm("simframe").eval() + 1)
    br.cook()
g1 = br.geometry(0)
print("after 20 brush steps: max point move %.4f, side seam gap %.4f, errors %s" % (max((g1.point(i).position() - p0[i]).length() for i in range(len(p0))), gap(g1), br.errors()))
