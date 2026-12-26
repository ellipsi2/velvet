"""Export the starter garment as UNWELDED panels placed around the body, with the point pairs of its seams, for a
solver that pulls the seams together itself (zn_sew.py, run in the Newton environment).
Run: HOUDINI_PACKAGE_DIR=J:/Dev/velvet hython zn_export.py"""
import os
import numpy as np
import hou
import garment_tools as gt

HERE = os.path.dirname(os.path.abspath(__file__))
for tag, edgelen in (("1k", 0.03), ("5k", 0.014)):
    hou.hipFile.clear(suppress_save_prompt=True)
    r = gt.make_chain(workspace=False, solver="vellum")
    hou.node(r["sew"]).parm("edgelen").set(edgelen)
    g = hou.node(r["garment"] + "/place_back").geometry()          # flat panels in front of and behind the body
    P = np.array(g.pointFloatAttribValues("P"), dtype=np.float32).reshape(-1, 3)
    uv = np.array(g.pointFloatAttribValues("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2]
    tris = np.array([[v.point().number() for v in p.vertices()] for p in g.prims() if len(p.vertices()) == 3], dtype=np.int32)
    pairs, seam_of = [], []
    for i in range(g.attribValue("numseams")):
        a, b = g.findPointGroup(g.attribValue("seam%d_a" % i)), g.findPointGroup(g.attribValue("seam%d_b" % i))
        for p, q in zip(a.points(), b.points()):
            pairs.append((p.number(), q.number())); seam_of.append(i)
    body = hou.node(r["shape"]).node("body_triangulate").geometry()
    bv = np.array(body.pointFloatAttribValues("P"), dtype=np.float32).reshape(-1, 3)
    bt = np.array([[v.point().number() for v in p.vertices()] for p in body.prims() if len(p.vertices()) == 3], dtype=np.int32)
    path = os.path.join(HERE, "zn_panels_%s.npz" % tag)
    np.savez(path, vertices=P, uv=uv, indices=tris, pairs=np.array(pairs, dtype=np.int32), seam_of=np.array(seam_of, dtype=np.int32),
             body_vertices=bv, body_indices=bt)
    gap = np.linalg.norm(P[[a for a, b in pairs]] - P[[b for a, b in pairs]], axis=1)
    print("%s: %d points, %d triangles, %d seam pairs in %d seams, gaps %.3f..%.3f m, body %d points / %d triangles -> %s"
          % (tag, len(P), len(tris), len(pairs), g.attribValue("numseams"), gap.min(), gap.max(), len(bv), len(bt), os.path.basename(path)))
