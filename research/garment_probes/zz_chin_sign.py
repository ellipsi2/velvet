"""Under the avatar's chin (where the stage-2 shirt's extension corner stays 3 mm inside the skin): inside / outside of
the body as the solver's contact tells it (Newton's open-mesh pseudo-normal sign) against the nearest face's normal
(drape_util.signed_distance, the test's measure) and the winding number, on a line of points through the corner.
Run twice: hython zz_chin_sign.py <out.npz>  (exports the skin and Houdini's signed distances), then
newton_env python zz_chin_sign.py <out.npz>  (Warp's queries)."""
import sys
import numpy as np

path = sys.argv[1]
ys = np.linspace(1.100, 1.140, 41)
pts = np.array([[x, y, z] for x, z in ((0.0, 0.054), (0.004, 0.051), (-0.01, 0.045)) for y in ys])

try:
    import hou
except ImportError:
    hou = None

if hou is not None:
    sys.path.insert(0, "J:/Dev/velvet/tests")
    import drape_util as du, garment_tools as gtools, garment_shape as gs
    r = gtools.make_chain(workspace=False, garment="shirt", fbx=du.AVATAR, skin=du.SKIN)
    sim = hou.node(r["shape"])
    body = sim.node("body_triangles").geometry()
    info = gs._gather(sim.node("start_from_last").geometry(), body, sim)
    np.savez(path, bodyP=np.asarray(info["bodyP"], dtype=np.float64), bodytris=np.asarray(info["bodytris"], dtype=np.int64),
             pts=pts, sd=du.signed_distance(pts, body))
    print("exported", len(info["bodyP"]), "points", len(info["bodytris"]), "triangles")
else:
    import warp as wp
    d = np.load(path)
    V = d["bodyP"].astype(np.float32)
    T = d["bodytris"][:, [0, 2, 1]].astype(np.int32)          # as the solver: Houdini's clockwise -> Warp's counter-clockwise
    mesh = wp.Mesh(points=wp.array(V, dtype=wp.vec3), indices=wp.array(T.reshape(-1), dtype=wp.int32), support_winding_number=True)

    @wp.kernel
    def q(mesh: wp.uint64, P: wp.array(dtype=wp.vec3), out: wp.array(dtype=wp.vec4)):
        i = wp.tid()
        a = wp.mesh_query_point_sign_normal(mesh, P[i], 1.0)
        b = wp.mesh_query_point_sign_winding_number(mesh, P[i], 1.0, 2.0, 0.5)
        d = float(0.0)
        if a.result:
            d = wp.length(P[i] - wp.mesh_eval_position(mesh, a.face, a.u, a.v))
        out[i] = wp.vec4(a.sign, b.sign, d, float(a.face))

    P = wp.array(d["pts"].astype(np.float32), dtype=wp.vec3)
    out = wp.zeros(len(P), dtype=wp.vec4)
    wp.launch(q, dim=len(P), inputs=[mesh.id, P], outputs=[out])
    o = out.numpy()
    for p, s, r_ in zip(d["pts"], d["sd"], o):
        print("%s  houdini %+.4f   newton normal %+d winding %+d (nearest %.4f, face %d)%s" % (
            np.round(p, 3), s, int(r_[0]), int(r_[1]), r_[2], int(r_[3]), "   <- differ" if (s < 0) != (r_[0] < 0) else ""))
