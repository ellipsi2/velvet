"""Probe for Adjust Avatar Joints: does Shinano's skin from kinefx::fbxcharacterimport (output 0, with boneCapture)
match the file SOP's, and does bonedeform with the rest skeleton (output 1) as rest and as pose give the skin back?"""
import sys, time
sys.path.insert(0, "J:/Dev/velvet/tests")
import numpy as np
import hou
import drape_util as du

obj = hou.node("/obj").createNode("geo", "probe")
f = obj.createNode("file"); f.parm("file").set(du.AVATAR)
b1 = obj.createNode("blast"); b1.setInput(0, f); b1.parm("group").set(du.SKIN); b1.parm("grouptype").set("prims"); b1.parm("negate").set(1)
ch = obj.createNode("kinefx::fbxcharacterimport"); ch.parm("fbxfile").set(du.AVATAR)
b2 = obj.createNode("blast"); b2.setInput(0, ch, 0); b2.parm("group").set(du.SKIN); b2.parm("grouptype").set("prims"); b2.parm("negate").set(1)
bd = obj.createNode("bonedeform"); bd.setInput(0, b2); bd.setInput(1, ch, 1); bd.setInput(2, ch, 1)
for n in (b1, b2, bd):
    t = time.time(); g = n.geometry(); dt = time.time() - t
    P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    print(n.name(), len(P), "pts", len(g.prims()), "prims", "bbox", P.min(0).round(4), P.max(0).round(4), "cook %.2f s" % dt,
          "attribs", [a.name() for a in g.pointAttribs()])
A = np.frombuffer(b1.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
B = np.frombuffer(b2.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
C = np.frombuffer(bd.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
print("bonedeform rest/rest vs its input: max %.2e m" % np.abs(C - B).max())
import garment_measure as gm
m = gm.mesh_of_geo(b1.geometry())
idx = np.random.default_rng(0).choice(len(B), 400, replace=False)
q, _ = gm.closest(m, B[idx].astype(float))
print("character skin points to the file skin surface: max %.2e m" % np.linalg.norm(q - B[idx], axis=1).max())
sk = ch.geometry(1)
print("skeleton attribs", [a.name() for a in sk.pointAttribs()], "prims", len(sk.prims()), "verts of prim 0", len(sk.prims()[0].vertices()))
print("prim attribs", [a.name() for a in sk.primAttribs()])
names = sk.pointStringAttribValues("name")
pr = sk.prims()[0]
print("prim 0 points", [names[v.point().number()] for v in pr.vertices()])
# pose: Upper_leg.L turned 30 degrees about x in a python sop
py = obj.createNode("python"); py.setInput(0, ch, 1)
py.parm("python").set('''
import numpy as np
geo = hou.pwd().geometry()
names = geo.pointStringAttribValues("name")
i = names.index("Upper_leg.L")
kids = set()
par = {}
for pr in geo.prims():
    v = [x.point().number() for x in pr.vertices()]
    for a, b in zip(v, v[1:]):
        par[b] = a
def under(j):
    while j in par:
        j = par[j]
        if j == i: return True
    return False
c = np.cos(np.radians(30)); s = np.sin(np.radians(30))
R = hou.Matrix3(((1, 0, 0), (0, c, s), (0, -s, c)))
p0 = geo.point(i).position()
for pt in geo.points():
    k = pt.number()
    if k == i or under(k):
        M = hou.Matrix3(pt.attribValue("transform"))
        pt.setAttribValue("transform", (M * R).asTuple())
        pt.setPosition((pt.position() - p0) * hou.Matrix4(R) + p0)
''')
bd2 = obj.createNode("bonedeform"); bd2.setInput(0, b2); bd2.setInput(1, ch, 1); bd2.setInput(2, py)
D = np.frombuffer(bd2.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
mv = np.linalg.norm(D - B, axis=1)
print("leg turned 30 deg: %d points moved > 1 mm, max %.3f m, mean x of moved %.3f" % ((mv > 1e-3).sum(), mv.max(), D[mv > 1e-3, 0].mean()))
print("errors", bd2.errors(), bd2.warnings())
