"""Probe Q (part 1, hython): export the draped garment and the body for an external solver.

Reads the frozen drape written by m_sweep.py, welds the seams (Vellum Post-Process), keeps the 2D pattern position
per VERTEX so the welded mesh still knows each panel's flat shape, and writes newton_<tag>.npz:
  vertices (N,3) draped positions, indices (T,3), panel_verts (M,2) pattern coordinates, panel_indices (T,3),
  grab (K,) welded point numbers of the front hem region, body_vertices, body_indices.
Run: hython q_export.py"""
import hou, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
obj = hou.node("/obj").createNode("geo", "export")
body = obj.createNode("sphere"); body.parm("type").set("polymesh")
body.parmTuple("rad").set((0.19, 0.4, 0.11)); body.parmTuple("t").set((0.25, 0.25, 0)); body.parm("rows").set(40); body.parm("cols").set(40)
btri = obj.createNode("divide"); btri.setInput(0, body)
bg = btri.geometry()
bv = np.array(bg.pointFloatAttribValues("P")).reshape(-1, 3)
bi = np.array([[v.point().number() for v in p.vertices()] for p in bg.prims()])
print("body: %d points, %d triangles" % (len(bv), len(bi)))

for tag in ("m300", "m135", "m68"):
    fg = obj.createNode("file"); fg.parm("file").set("%s/%s_cloth.bgeo.sc" % (HERE, tag))
    fc = obj.createNode("file"); fc.parm("file").set("%s/%s_con.bgeo.sc" % (HERE, tag))
    pr = obj.createNode("attribpromote"); pr.setInput(0, fg)
    pr.parm("inname").set("pattern"); pr.parm("inclass").set("point"); pr.parm("outclass").set("vertex"); pr.parm("deletein").set(0)
    po = obj.createNode("vellumpostprocess"); po.setInput(0, pr); po.setInput(1, fc); po.parm("doweld").set(1)
    g = po.geometry()
    if g is None or po.errors() or pr.errors():
        print(tag, "errors", pr.errors(), po.errors()); continue
    P = np.array(g.pointFloatAttribValues("P")).reshape(-1, 3)
    tris, uvs = [], []
    for prim in g.prims():
        vs = prim.vertices()
        if len(vs) != 3:
            continue
        tris.append([v.point().number() for v in vs])
        uvs.append([v.attribValue("pattern")[:2] for v in vs])
    tris = np.array(tris); uvs = np.array(uvs).reshape(-1, 2)
    key = np.round(uvs / 1e-6).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    panel_verts = np.zeros((len(uniq), 2)); panel_verts[inv] = uvs
    panel_indices = inv.reshape(-1, 3)
    flat = uvs.reshape(-1, 3, 2)
    hem = (flat[:, :, 1] < 0.05) & (flat[:, :, 0] > 0.2) & (flat[:, :, 0] < 0.3)
    grab = np.unique(tris[hem])
    np.savez("%s/newton_%s.npz" % (HERE, tag), vertices=P, indices=tris, panel_verts=panel_verts, panel_indices=panel_indices, grab=grab, body_vertices=bv, body_indices=bi)
    e3 = np.linalg.norm(P[tris] - P[np.roll(tris, 1, axis=1)], axis=2)
    e2 = np.linalg.norm(flat - np.roll(flat, 1, axis=1), axis=2)
    ratio = e3 / np.maximum(e2, 1e-9)
    print("%s: unwelded points %d -> welded %d, triangles %d, pattern verts %d, grab points %d, edge/rest mean %.3f max %.3f, y %.3f..%.3f" % (
        tag, len(fg.geometry().points()), len(P), len(tris), len(panel_verts), len(grab), ratio.mean(), ratio.max(), P[:, 1].min(), P[:, 1].max()))
