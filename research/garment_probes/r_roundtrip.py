"""Probe R (hython): what does it cost Houdini to take point positions computed by another process?

A Python SOP reads an (N,3) float32 array from a memory-mapped file and writes it to P.  This is the Houdini side of
an out-of-process solver link; the solver side writes the same file.
Run: hython r_roundtrip.py"""
import hou, os, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
obj = hou.node("/obj").createNode("geo", "link")
for tag in ("m300", "m135", "m68"):
    d = np.load("%s/newton_%s.npz" % (HERE, tag))
    P = d["vertices"].astype(np.float32)
    path = "%s/link_%s.f32" % (HERE, tag)
    mm = np.memmap(path, dtype=np.float32, mode="w+", shape=P.shape); mm[:] = P; mm.flush()
    g = hou.Geometry()
    g.createPoints([tuple(p) for p in P.tolist()])
    for tri in d["indices"].tolist():
        poly = g.createPolygon()
        for i in tri:
            poly.addVertex(g.point(i))
    g.saveToFile("%s/link_%s.bgeo.sc" % (HERE, tag))
    src = obj.createNode("file"); src.parm("file").set("%s/link_%s.bgeo.sc" % (HERE, tag))
    py = obj.createNode("python"); py.setInput(0, src)
    py.parm("python").set('''import numpy as np
node = hou.pwd(); geo = node.geometry()
mm = np.memmap(r"%s", dtype=np.float32, mode="r", shape=(%d, 3))
geo.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(mm).tobytes(), hou.numericData.Float32)
''' % (path, len(P)))
    nrm = obj.createNode("normal"); nrm.setInput(0, py)
    def cook(node):
        ts = []
        for k in range(25):
            mm[:, 1] = P[:, 1] + 0.001 * k; mm.flush()
            t0 = time.perf_counter(); node.cook(force=True); ts.append(time.perf_counter() - t0)
        ts.sort(); return ts[len(ts) // 2] * 1000
    t_py = cook(py)
    moved = py.geometry().point(0).position()[1] - P[0, 1]
    t_nrm = cook(nrm)
    print("%s: %6d points, %6d triangles | Python SOP writes P from the shared file: %.2f ms | + Normal SOP: %.2f ms | P updated: %s (dy %.4f) | errors %s" % (
        tag, len(P), len(d["indices"]), t_py, t_nrm, abs(moved - 0.024) < 1e-4, moved, py.errors()))
    del mm
