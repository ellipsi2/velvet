"""Probe (wave 4B): what fbxcharacterimport gives for Shinano (skin names, capture attributes, skeleton), the parms of
kinefx::rigpose and bonedeform, for Adjust Avatar Joints."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import hou
import drape_util as du
g = hou.node("/obj").createNode("geo", "probe")
imp = g.createNode("kinefx::fbxcharacterimport", "imp"); imp.parm("fbxfile").set(du.AVATAR)
for i in range(3):
    geo = imp.geometry(i)
    print("output", i, len(geo.points()), len(geo.prims()), [a.name() for a in geo.pointAttribs()][:20], [a.name() for a in geo.primAttribs()][:10])
geo0 = imp.geometry(0)
if geo0.findPrimAttrib("name"):
    print("names", sorted(set(geo0.primStringAttribValues("name")))[:40])
f = g.createNode("file"); f.parm("file").set(du.AVATAR)
fg = f.geometry()
print("file", len(fg.points()), len(fg.prims()), sorted(set(fg.primStringAttribValues("name")))[:40])
sk = imp.geometry(1)
names = sk.pointStringAttribValues("name")
print("joints", len(names), names[:90])
for n in names:
    if any(k in n.lower() for k in ("hips", "leg", "spine", "chest", "neck", "head", "arm", "shoulder", "foot")):
        print("  %-28s %s" % (n, tuple(round(c, 3) for c in sk.point(names.index(n)).position())))
for t in ("kinefx::rigpose", "bonedeform", "kinefx::bonedeform"):
    nt = hou.nodeType(hou.sopNodeTypeCategory(), t)
    print(t, nt is not None and nt.name())
rp = g.createNode("kinefx::rigpose")
print("rigpose parms", [p.name() for p in rp.parms()][:60])
bd = g.createNode("bonedeform")
print("bonedeform parms", [p.name() for p in bd.parms()][:40])
g.destroy()
