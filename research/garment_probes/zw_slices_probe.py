"""Probe (wave 4B hoodie / pants): Shinano's bare skin in horizontal slices: the left leg's own x / z range (x > 0
below the crotch), the torso's x / z range above it, the head's."""
import sys
sys.path.insert(0, "J:/Dev/velvet/tests")
import numpy as np
import hou
import drape_util as du

obj = hou.node("/obj").createNode("geo", "probe")
g = du.avatar_skin(obj).geometry()
P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
for y in np.arange(1.40, 0.10, -0.04):
    s = P[np.abs(P[:, 1] - y) < 0.008]
    if not len(s):
        print("y %.2f: none" % y); continue
    core = s[np.abs(s[:, 0]) < 0.2]
    left = core[core[:, 0] > 0.0]
    print("y %.2f: |x|<0.2: x %.3f..%.3f z %.3f..%.3f | x>0: x %.3f..%.3f z %.3f..%.3f | all x %.3f..%.3f" % (
        y, core[:, 0].min(), core[:, 0].max(), core[:, 2].min(), core[:, 2].max(),
        left[:, 0].min(), left[:, 0].max(), left[:, 2].min(), left[:, 2].max(), s[:, 0].min(), s[:, 0].max()))
