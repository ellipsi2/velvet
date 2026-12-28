"""Probe 2 for Adjust Avatar Joints: how the character-import skin differs from the file SOP's (nearest points both
ways), and which KineFX capture nodes exist."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import numpy as np
import hou
import drape_util as du

obj = hou.node("/obj").createNode("geo", "probe")
f = obj.createNode("file"); f.parm("file").set(du.AVATAR)
b1 = obj.createNode("blast"); b1.setInput(0, f); b1.parm("group").set(du.SKIN); b1.parm("grouptype").set("prims"); b1.parm("negate").set(1)
ch = obj.createNode("kinefx::fbxcharacterimport"); ch.parm("fbxfile").set(du.AVATAR)
b2 = obj.createNode("blast"); b2.setInput(0, ch, 0); b2.parm("group").set(du.SKIN); b2.parm("grouptype").set("prims"); b2.parm("negate").set(1)
A = np.frombuffer(b1.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
B = np.frombuffer(b2.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)

def nn(src, dst):
    out = np.zeros(len(dst))
    for k in range(0, len(dst), 512):
        d = ((dst[k:k + 512, None, :] - src[None, :, :]) ** 2).sum(2)
        out[k:k + 512] = np.sqrt(d.min(1))
    return out
dA = nn(B, A)
dB = nn(A, B)
print("file points -> nearest character point: max %.2e, > 1e-4: %d of %d" % (dA.max(), (dA > 1e-4).sum(), len(A)))
print("character points -> nearest file point: max %.2e, > 1e-4: %d of %d; y of those %s" % (dB.max(), (dB > 1e-4).sum(), len(B),
      (B[dB > 1e-4, 1].min().round(3), B[dB > 1e-4, 1].max().round(3)) if (dB > 1e-4).any() else None))
g2 = b2.geometry()
names = np.array(g2.primStringAttribValues("name"))
print("char prim names", {n: int((names == n).sum()) for n in set(names.tolist())})
g1 = b1.geometry()
names1 = np.array(g1.primStringAttribValues("name"))
print("file prim names", {n: int((names1 == n).sum()) for n in set(names1.tolist())})
for t in ("kinefx::jointcaptureproximity", "kinefx::jointcapturebiharmonic", "kinefx::captureattribunpack", "kinefx::captureattribpack", "attribtransfer", "kinefx::rigpose", "bonedeform", "kinefx::skeleton"):
    print(t, hou.nodeType(hou.sopNodeTypeCategory(), t) is not None)
