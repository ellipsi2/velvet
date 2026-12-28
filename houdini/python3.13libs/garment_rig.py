"""Skin weights for the finished garment (ladder stage 5, wave 5B; plan 3.1: the garment goes to VRChat / Unity as a
skinned mesh on the avatar's skeleton).  MD has no such tool; this is what the destination needs.

Garment Finish takes the avatar from Garment Avatar's outputs 4 (its skin parts as KineFX character skin with the
FBX's boneCapture, posed and moved as the garment was draped on it) and 5 (its skeleton), both read at the Bind
Frame.  Each point of the finished garment gets the weights of the nearest place on the skin (the skin triangle's
three points' weights, blended by the place's barycentric coordinates; the triangle comes from the `rig_near`
wrangle: xyzdist on the skin), then:
  - the front, back and side points of one surface point (Rendering Thickness) get the mean of theirs, so the shell
    never opens;
  - Laplacian smoothing over the welded surface (Smooth Iterations, Smooth Strength), and more over the band of
    points along the seams and the borders (Seam Smooth Iterations; the band: seam and border points and their
    neighbours out to Seam Band rings), where the nearest skin place jumps from one body part to another;
  - at most Max Influences (4: Unity / VRChat) bones a point, the largest kept, the sum 1.
Trims (input 1) take the weights of the nearest garment point; a trim piece (connected part) smaller than Rigid
Size gets one set of weights for all its points (the mean), so buttons and zipper sliders move without bending.
The capture written is KineFX's: point arrays boneCapture_index / boneCapture_data, detail boneCapture_pCaptPath
(every joint of the skeleton, in its point order) and boneCapture_pCaptData (the inverse of each joint's world
transform at the Bind Frame, then 1 1 1 1), packed into boneCapture by Capture Attribute Pack.  Bone Deform with the
bind skeleton and the avatar's skeleton at the current frame poses the garment (Garment Finish output 3)."""
import numpy as np
import hou

MAX_INF = 4

# the nearest place on the bind skin (input 1: its triangles): the triangle's points and the barycentric weights of
# the place (a triangle's primuv (u, v) is P0 (1 - u - v) + P1 u + P2 v); point numbers as floats (exact below 2^24)
VEX_RIG_NEAR = '''
int pr; vector uv;
xyzdist(1, @P, pr, uv);
int pts[] = primpoints(1, pr);
if (len(pts) == 3) {
    v@rig_pts = set(pts[0], pts[1], pts[2]);
    v@rig_bary = set(1 - uv.x - uv.y, uv.x, uv.y);
} else {
    v@rig_pts = set(pts[0], pts[0], pts[0]);
    v@rig_bary = {1, 0, 0};
}
'''

# a trim point takes the capture of the nearest garment point (input 1: the rigged garment, capture unpacked)
VEX_TRIM_NEAR = '''
int pt = nearpoint(1, @P);
int idx[] = point(1, "boneCapture_index", pt);
float w[] = point(1, "boneCapture_data", pt);
i[]@boneCapture_index = idx;
f[]@boneCapture_data = w;
'''


def skeleton(geo):
    """(names, world (J,4,4) row-vector matrices, parent (J,)) of a KineFX skeleton geometry."""
    import garment_joints
    return garment_joints._skeleton(geo)


def skin_weights(geo, names=None):
    """(bone names, rows): per point of a geometry with unpacked capture (boneCapture_index / boneCapture_data
    arrays, detail boneCapture_pCaptPath unless names are given): (indices (k,), weights (k,))."""
    if names is None:
        names = list(geo.stringListAttribValue("boneCapture_pCaptPath"))
    rows = []
    for pt in geo.points():
        rows.append((np.asarray(pt.intListAttribValue("boneCapture_index"), dtype=np.int64),
                     np.asarray(pt.floatListAttribValue("boneCapture_data"), dtype=float)))
    return names, rows


def dense(rows, n_bones):
    """Rows (indices, weights) as a dense (N, n_bones) matrix (negative indices dropped)."""
    W = np.zeros((len(rows), n_bones))
    for i, (idx, w) in enumerate(rows):
        ok = (idx >= 0) & (idx < n_bones)
        np.add.at(W[i], idx[ok], w[ok])
    return W


def limit(W, k=MAX_INF):
    """At most k largest weights a row, normalized to sum 1 (a row of zeros stays zero)."""
    W = np.where(np.isfinite(W), np.maximum(W, 0.0), 0.0)
    if W.shape[1] > k:
        cut = np.argpartition(-W, k - 1, axis=1)[:, :k]
        keep = np.zeros_like(W, dtype=bool)
        np.put_along_axis(keep, cut, True, axis=1)
        W = np.where(keep, W, 0.0)
    s = W.sum(1, keepdims=True)
    return np.where(s > 1e-12, W / np.maximum(s, 1e-12), 0.0)


def edges_of(faces, n):
    """Unique undirected edges (E,2) of polygon faces."""
    e = []
    for f in faces:
        f = list(f)
        for a, b in zip(f, f[1:] + f[:1]):
            if a != b:
                e.append((min(a, b), max(a, b)))
    return np.unique(np.array(e, dtype=np.int64).reshape(-1, 2), axis=0) if e else np.zeros((0, 2), np.int64)


def smooth(W, edges, iters, strength=0.5, mask=None):
    """Laplacian smoothing of the rows of W over the graph: each pass a point moves `strength` of the way to its
    neighbours' mean (only the points in mask, when given)."""
    if iters <= 0 or len(edges) == 0:
        return W
    n = len(W)
    deg = np.bincount(edges.ravel(), minlength=n).astype(float)
    a, b = edges[:, 0], edges[:, 1]
    for _ in range(int(iters)):
        acc = np.zeros_like(W)
        np.add.at(acc, a, W[b])
        np.add.at(acc, b, W[a])
        mean = np.where(deg[:, None] > 0, acc / np.maximum(deg[:, None], 1), W)
        new = W + strength * (mean - W)
        W = np.where(mask[:, None], new, W) if mask is not None else new
    return W


def band(edges, n, seeds, rings):
    """Mask of the seed points and their neighbours out to `rings` edges."""
    m = np.zeros(n, dtype=bool)
    m[np.asarray(list(seeds), dtype=np.int64)] = True
    a, b = edges[:, 0], edges[:, 1]
    for _ in range(int(rings)):
        g = m.copy()
        g[a[m[b]]] = True
        g[b[m[a]]] = True
        m = g
    return m


def surface_band(surface_faces, panel_of_face, n):
    """Seed points of the seam / border band of a welded surface: points on a border edge and points whose faces
    belong to two or more panels (a seam welded them)."""
    import garment_retopo as gr
    seeds = set()
    for a, b, _ in gr.border_edges(surface_faces):
        seeds.add(a); seeds.add(b)
    owner = {}
    for f, pn in zip(surface_faces, panel_of_face):
        for v in f:
            owner.setdefault(v, set()).add(pn)
    seeds |= {v for v, s in owner.items() if len(s) > 1}
    return seeds


def transfer(tri_pts, bary, skin_rows, skin_names, joint_names, surfpt=None, surface_faces=None, panel_of_face=None,
             iters=2, strength=0.5, seam_iters=6, rings=2, max_inf=MAX_INF):
    """Weights (N, J) over `joint_names` of N points from the skin: tri_pts (N,3) skin points of the nearest
    triangle, bary (N,3); skin_rows / skin_names the skin's capture.  surfpt (N,): each point's surface point (the
    shell's front / back / side share it); surface_faces, panel_of_face: the welded surface for the smoothing.
    -> (W (N, J) limited and normalized, stats)."""
    jindex = {n: i for i, n in enumerate(joint_names)}
    remap = np.array([jindex.get(n, -1) for n in skin_names], dtype=np.int64)
    used = sorted({int(remap[i]) for idx, _ in skin_rows for i in idx if 0 <= i < len(remap) and remap[i] >= 0})
    col = {j: k for k, j in enumerate(used)}
    S = np.zeros((len(skin_rows), len(used)))
    missing = set()
    for p, (idx, w) in enumerate(skin_rows):
        for i, x in zip(idx, w):
            j = remap[i] if 0 <= i < len(remap) else -1
            if j < 0:
                missing.add(skin_names[i] if 0 <= i < len(skin_names) else str(i))
                continue
            S[p, col[j]] += x
    S = S / np.maximum(S.sum(1, keepdims=True), 1e-12)
    tri_pts = np.asarray(tri_pts, dtype=np.int64)
    bary = np.asarray(bary, dtype=float)
    Wr = (S[tri_pts] * bary[:, :, None]).sum(1)
    N = len(Wr)
    if surfpt is not None:
        surfpt = np.asarray(surfpt, dtype=np.int64)
        ns = int(surfpt.max()) + 1 if len(surfpt) else 0
        acc = np.zeros((ns, Wr.shape[1]))
        np.add.at(acc, surfpt, Wr)
        cnt = np.bincount(surfpt, minlength=ns).astype(float)
        Ws = acc / np.maximum(cnt[:, None], 1)
        if surface_faces is not None:
            E = edges_of(surface_faces, ns)
            Ws = smooth(Ws, E, iters, strength)
            if seam_iters > 0:
                m = band(E, ns, surface_band(surface_faces, panel_of_face, ns), rings)
                Ws = smooth(Ws, E, seam_iters, strength, mask=m)
        Wr = Ws[surfpt]
    Wl = limit(Wr, max_inf)
    W = np.zeros((N, len(joint_names)))
    if used:
        W[:, used] = Wl
    return W, {"bones_used": [joint_names[j] for j in used], "skin_bones_missing": sorted(missing)}


def pcapt_data(world):
    """KineFX's boneCapture_pCaptData of joints with world matrices (J,4,4): each joint's inverse, then 1 1 1 1."""
    inv = np.linalg.inv(world)
    return np.concatenate([inv.reshape(-1, 16), np.ones((len(world), 4))], axis=1).ravel()


def write_capture(geo, W, joint_names, world):
    """Point arrays boneCapture_index / boneCapture_data (nonzero weights) and the detail path / data on geo."""
    for name, kind in (("boneCapture_index", int), ("boneCapture_data", float)):
        if geo.findPointAttrib(name) is None:
            geo.addArrayAttrib(hou.attribType.Point, name, hou.attribData.Int if kind is int else hou.attribData.Float, 1)
    pts = geo.points()
    for pt, row in zip(pts, W):
        nz = np.flatnonzero(row > 0)
        pt.setAttribValue("boneCapture_index", [int(i) for i in nz])
        pt.setAttribValue("boneCapture_data", [float(row[i]) for i in nz])
    if geo.findGlobalAttrib("boneCapture_pCaptPath") is None:
        geo.addArrayAttrib(hou.attribType.Global, "boneCapture_pCaptPath", hou.attribData.String, 1)
    if geo.findGlobalAttrib("boneCapture_pCaptData") is None:
        geo.addArrayAttrib(hou.attribType.Global, "boneCapture_pCaptData", hou.attribData.Float, 20)
    geo.setGlobalAttribValue("boneCapture_pCaptPath", list(joint_names))
    geo.setGlobalAttribValue("boneCapture_pCaptData", [float(x) for x in pcapt_data(world)])


def read_capture(geo):
    """(names, W (N, J) dense) of a geometry with unpacked capture arrays."""
    names, rows = skin_weights(geo)
    return names, dense(rows, len(names))


DEFAULTS = {"iters": 10, "strength": 0.5, "seam_iters": 6, "rings": 2, "max_inf": MAX_INF, "rigid": 0.05}


def settings_of(node):
    """The Rig folder's values of Garment Finish (DEFAULTS where a parameter is missing)."""
    names = {"iters": "rigsmooth", "strength": "rigstrength", "seam_iters": "rigseamsmooth", "rings": "rigband", "max_inf": "riginf", "rigid": "rigrigid"}
    out = dict(DEFAULTS)
    for k, p in names.items():
        if node is not None and node.parm(p) is not None:
            out[k] = type(DEFAULTS[k])(node.evalParm(p))
    return out


def surface_points(fin):
    """The surface point of every point of the finished garment (front, back and side rows of one surface point
    share it): from each face's corners."""
    sp = np.zeros(len(fin["P"]), dtype=np.int64)
    for f, c in zip(fin["faces"], fin["corner"]):
        for v, (s, _, _) in zip(f, c):
            sp[v] = s
    return sp


def _arrays(geo, name, width, kind):
    a = geo.findPointAttrib(name)
    if a is None:
        return None
    raw = geo.pointIntAttribValuesAsString(name) if kind is int else geo.pointFloatAttribValuesAsString(name)
    return np.frombuffer(raw, dtype=np.int32 if kind is int else np.float32).reshape(-1, width)


def cook(py, asset=None):
    """Python SOP `rig` of Garment Finish (asset: the Garment Finish node; None: the SOP's parent): input 0 the
    finished garment with rig_pts / rig_bary (the rig_near wrangle: the nearest place on the bind skin), input 1
    the bind skin with its capture unpacked, input 2 the bind skeleton."""
    import json
    import garment_finish as gf
    geo = py.geometry()
    asset = asset or py.parent()
    ins = py.inputs()
    skin, skel = ins[1].geometry(), ins[2].geometry()
    tp, by = _arrays(geo, "rig_pts", 3, float), _arrays(geo, "rig_bary", 3, float)
    tp = np.rint(tp).astype(np.int64) if tp is not None else None
    if tp is None or skin.findPointAttrib("boneCapture_index") is None or skel.findPointAttrib("name") is None:
        raise hou.NodeError("Garment Finish rig: connect Garment Avatar's rig skin (output 4, with its boneCapture) and skeleton (output 5)")
    s = settings_of(asset)
    names, world, parent = skeleton(skel)
    snames, rows = skin_weights(skin)
    fin = gf.compute(asset)
    if len(fin["P"]) != len(tp):
        raise hou.NodeError("Garment Finish rig: the garment changed while rigging")
    sf = fin["surface_faces"]
    W, st = transfer(tp, by, rows, snames, names, surface_points(fin), sf, list(fin["panel"][:len(sf)]),
                     s["iters"], s["strength"], s["seam_iters"], s["rings"], s["max_inf"])
    write_capture(geo, W, names, world)
    for a in ("rig_pts", "rig_bary"):
        geo.findPointAttrib(a).destroy()
    st.update(check_dense(W), bones=len(names), settings=s)
    geo.addAttrib(hou.attribType.Global, "velvet_rig", "")
    geo.setGlobalAttribValue("velvet_rig", json.dumps(st, sort_keys=True))


def cook_trim(py, asset=None):
    """Python SOP `rig_trim`: the trims (input 0, each point with the arrays of its nearest garment point copied by
    the rig_trim_near wrangle and rig_piece per connected piece) made rigid per small piece and limited; input 1 the
    rigged garment (its detail capture path and data)."""
    geo = py.geometry()
    asset = asset or py.parent()
    g = py.inputs()[1].geometry()
    if not geo.points() or g.findGlobalAttrib("boneCapture_pCaptPath") is None:
        return
    s = settings_of(asset)
    names = list(g.stringListAttribValue("boneCapture_pCaptPath"))
    _, rows = skin_weights(geo, names)
    W = dense(rows, len(names))
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    piece = _arrays(geo, "rig_piece", 1, int)
    piece = piece[:, 0] if piece is not None else np.zeros(len(P), np.int32)
    for c in np.unique(piece):
        m = piece == c
        if np.linalg.norm(P[m].max(0) - P[m].min(0)) <= s["rigid"]:
            W[m] = W[m].mean(0)
    W = limit(W, s["max_inf"])
    data = np.array(g.floatListAttribValue("boneCapture_pCaptData"), dtype=float).reshape(-1, 20)
    world = np.linalg.inv(data[:, :16].reshape(-1, 4, 4))
    write_capture(geo, W, names, world)
    if geo.findPointAttrib("rig_piece") is not None:
        geo.findPointAttrib("rig_piece").destroy()


# ==== checks (tests and the Rig folder's report)
def check_dense(W):
    """{"points", "sum_err" (max |sum - 1|), "max_influences", "nan", "unweighted"} of dense weights (N, J)."""
    s = W.sum(1)
    return {"points": len(W), "sum_err": float(np.abs(s - 1).max()) if len(W) else 0.0, "max_influences": int((W > 0).sum(1).max()) if len(W) else 0,
            "nan": int((~np.isfinite(W)).sum()), "unweighted": int((s < 1e-9).sum())}


def check(geo):
    """check_dense of a geometry's unpacked capture, with "bones"."""
    names, W = read_capture(geo)
    return dict(check_dense(W), bones=len(names))
