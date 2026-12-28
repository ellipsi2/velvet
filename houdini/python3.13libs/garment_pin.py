"""Select Mesh, Pins, Tacks and Line Tacks of Garment Sim (ladder stage 4, wave 4B; docs/md_comparison.md rows 646 -
652, 659 - 665).

Everything is stored on Garment Sim's hidden parameter `pins` (json) by pattern position, so it outlives a new mesh
(Edge Length, an edited outline, Subdivide):
  "pins"       [{"id", "panel", "q": [x, y] pattern position, "pos": [x, y, z] where it holds the point,
                 "avatar": None | {"tri", "bary", "off"}}]: a pinned point is kinematic and goes to `pos` (Pin, MD's W
                 key); pinned to the avatar (Attach Pin to Avatar) it goes to the point `bary` of body triangle `tri`
                 plus `off` in that triangle's frame (edge, normal x edge, normal), so it follows the avatar (Garment
                 Avatar's Adjust Avatar Joints, Avatar Translate).
  "tacks"      [{"id", "a": end, "b": end, "length"}], an end {"panel", "q"} on the garment or {"avatar": {"tri",
                 "bary", "off"}} on the avatar: the two ends are tied by a thread of `length` m (Tack, Tack on Avatar).
  "linetacks"  [{"id", "a": {"panel", "line": [[x, y], ...]}, "b": the same or {"avatar": [{"tri", "bary", "off"},
                 ...]}, "samples", "length", "flip"}]: two lines tied at `samples` places evenly along each (b's run
                 the other way with flip) (Line Tack on Garment / on Avatar).
  "freeze"     [{"panel", "q": [[x, y], ...]}]: points frozen on their own (Partial Freeze): kinematic, still colliding.
  "solid"      [{"panel", "q", "P", "tris", "strength"}]: the 3D shape of some points kept as Solidify keeps a panel's
                 (Partial Solidify): every mesh edge among them a spring to its captured length, a hinge to its
                 captured bend.
  "subdiv"     [{"panel", "poly": [[x, y], ...]}]: Subdivide: the triangles of the panel whose centre lies inside the
                 polygon (pattern space) are split in four (cook_subdivide, the subdivide node of Garment Sim), their
                 neighbours in two or three, so the cloth there is finer.
The solver gets the pins and tacks live (garment_link's .cst file, constraints()): a new or deleted pin, a moved pin, a
new tack, a changed thread length or a deleted tack act at once, without a new model.  Partial Freeze / Solidify and
Subdivide are part of the model (solver_arrays()).

Select Mesh (the 3D tool's Select Mesh: Box / Lasso / Brush, Shift adds, Ctrl takes away; a double click takes a
segment, an internal line or a panel) chooses mesh points; the selection lives in the tool, by point number, with a
weight (the brush's Strength and Focus).  Its right mouse button menu: Pin, Partial Freeze, Partial Solidify,
Subdivide."""
import copy
import json
import math
import zlib

import numpy as np
import hou

import garment_pattern as gp

TACK_LENGTH = 0.0                                   # m: a new tack's thread length (Garment Sim's Tack Length)
LINE_SAMPLES = 0                                    # a line tack's samples; 0: one every LINE_STEP of the longer line
LINE_STEP = 0.02                                    # m
NEAR_LINE = 0.006                                   # m (pattern space): a mesh point this near a segment / internal line is on it
PICK_LINE = 0.015                                   # m (pattern space): a double click this near a segment / internal line takes it
SUBDIV_MARGIN = 0.004                               # m: Subdivide's polygon grows by this round the selected points
_CLIP = {"tacks": []}                               # Copy Tack: the copied tacks


# ---- the data
def load(node):
    raw = {}
    parm = node.parm("pins") if node is not None else None
    if parm is not None and parm.eval():
        try:
            raw = json.loads(parm.eval())
        except ValueError:
            raw = {}
    for k in ("pins", "tacks", "linetacks", "freeze", "solid", "subdiv"):
        raw.setdefault(k, [])
    raw.setdefault("nextid", 1)
    return raw


def store(node, data, label):
    text = json.dumps(data, separators=(",", ":"))
    with hou.undos.group("Garment Sim: " + label):
        node.parm("pins").set(text)


def edit(node, label, fn):
    """fn(data) on Garment Sim's pins, tacks and partial states, one undo step.  -> fn's result."""
    data = load(node)
    out = fn(data)
    store(node, data, label)
    return out


def key(node):
    """Everything stored (a change makes Garment Sim look again)."""
    parm = node.parm("pins") if node is not None else None
    return zlib.crc32(parm.eval().encode("utf-8")) if parm is not None else 0


def _new_id(data):
    i = int(data["nextid"])
    data["nextid"] = i + 1
    return i


def _r(v, k=6):
    return [round(float(x), k) for x in np.asarray(v, dtype=float).reshape(-1)]


# ---- the mesh and the avatar as Garment Sim shows them
def mesh_now(node):
    """{"P" (N,3) now, "how", "patch", "uv" (N,2), "tris", "bodyP", "bodytris"} of Garment Sim."""
    import garment_place as gpl
    P, how = gpl.state3d(node)
    patch, uv, tris = gpl.mesh(node)
    bodyP, bodytris = body(node)
    return {"P": P, "how": how, "patch": patch, "uv": uv, "tris": tris, "bodyP": bodyP, "bodytris": bodytris}


def body(node):
    """(points (M,3), triangles (K,3)) of Garment Sim's body as the solver gets it."""
    geo = node.node("body_triangles").geometry()
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    T = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1).astype(np.int64)
    return P, T[T.min(axis=1) >= 0]


def _frame(A, B, C):
    """Rows (edge, normal x edge, normal) of triangles A B C (K,3)."""
    e = B - A
    e = e / np.maximum(np.linalg.norm(e, axis=-1, keepdims=True), 1e-12)
    n = np.cross(B - A, C - A)
    n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
    return np.stack([e, np.cross(n, e), n], axis=-2)


def on_avatar(bodyP, bodytris, X):
    """Avatar references [{"tri", "bary", "off"}] of points X (K,3): the nearest skin triangle, the barycentric
    weights of the nearest point on it, and the offset to X in that triangle's frame."""
    import garment_measure as gm
    X = np.asarray(X, dtype=float).reshape(-1, 3)
    if not len(X):
        return []
    Q, T = gm.closest(gm.mesh_of(bodyP, bodytris), X)
    out = []
    for x, q, t in zip(X, Q, T):
        A, B, C = bodyP[bodytris[t]]
        e1, e2, d = B - A, C - A, q - A
        d11, d12, d22 = e1 @ e1, e1 @ e2, e2 @ e2
        det = d11 * d22 - d12 * d12
        s = (d22 * (d @ e1) - d12 * (d @ e2)) / det if det > 1e-20 else 0.0
        r = (d11 * (d @ e2) - d12 * (d @ e1)) / det if det > 1e-20 else 0.0
        F = _frame(A[None], B[None], C[None])[0]
        out.append({"tri": int(t), "bary": _r([1.0 - s - r, s, r]), "off": _r(F @ (x - q))})
    return out


def avatar_point(bodyP, bodytris, ref):
    """World position of an avatar reference ({"tri", "bary", "off"}); None when the body has no such triangle."""
    t = int(ref["tri"])
    if t < 0 or t >= len(bodytris):
        return None
    A, B, C = bodyP[bodytris[t]]
    w = np.asarray(ref["bary"], dtype=float)
    F = _frame(A[None], B[None], C[None])[0]
    return A * w[0] + B * w[1] + C * w[2] + F.T @ np.asarray(ref.get("off") or (0, 0, 0), dtype=float)


def _nearest_point(patch, uv, panel, q):
    sel = np.flatnonzero(patch == panel)
    if not len(sel):
        return -1
    return int(sel[np.argmin(((uv[sel] - np.asarray(q, dtype=float)[None, :2]) ** 2).sum(1))])


def locate(patch, uv, tris, panel, q):
    """(the three points, their weights) of pattern position q on `panel`: the triangle holding it, else the panel's
    nearest point (weights 1, 0, 0).  None when the mesh has no such panel."""
    q = np.asarray(q, dtype=float)[:2]
    sel = patch == panel
    if not sel.any():
        return None
    ts = tris[sel[tris[:, 0]]]
    if len(ts):
        A, B, C = uv[ts[:, 0]], uv[ts[:, 1]], uv[ts[:, 2]]
        e1, e2, d = B - A, C - A, q[None, :] - A
        det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        ok = np.abs(det) > 1e-16
        s = np.where(ok, (d[:, 0] * e2[:, 1] - d[:, 1] * e2[:, 0]) / np.where(ok, det, 1.0), -1.0)
        r = np.where(ok, (e1[:, 0] * d[:, 1] - e1[:, 1] * d[:, 0]) / np.where(ok, det, 1.0), -1.0)
        w = np.minimum(np.minimum(s, r), 1.0 - s - r)
        k = int(w.argmax())
        if w[k] > -1e-6:
            return [int(x) for x in ts[k]], [float(1.0 - s[k] - r[k]), float(s[k]), float(r[k])]
    p = _nearest_point(patch, uv, panel, q)
    return [p, p, p], [1.0, 0.0, 0.0]


# ---- what the solver gets
def _end_row(end, M):
    """(three points, weights, world point or None) of a tack end on mesh M (the dict of mesh_now / _gather)."""
    if end.get("avatar") is not None:
        x = avatar_point(M["bodyP"], M["bodytris"], end["avatar"])
        return None if x is None else ([-1, -1, -1], [0.0, 0.0, 0.0], x)
    loc = locate(M["patch"], M["uv"], M["tris"], end["panel"], end["q"])
    return None if loc is None else (loc[0], loc[1], None)


def _tack_row(a, b, length):
    """garment_link's tack row (TACKW floats) from two ends of _end_row (a on the garment)."""
    row = list(a[0]) + list(a[1]) + list(b[0]) + list(b[1]) + list(b[2] if b[2] is not None else (0.0, 0.0, 0.0)) + [max(float(length), 0.0)]
    return row


def _arc_samples(line, k):
    """k points evenly along a polyline (by length)."""
    L = np.asarray(line, dtype=float).reshape(-1, np.asarray(line[0]).size if len(line) else 2)
    if len(L) == 1 or k <= 1:
        return L[:1].repeat(max(k, 1), axis=0)
    seg = np.linalg.norm(np.diff(L, axis=0), axis=1)
    cum = np.r_[0.0, np.cumsum(seg)]
    at = np.linspace(0.0, cum[-1], k)
    return np.stack([np.interp(at, cum, L[:, c]) for c in range(L.shape[1])], axis=1)


def line_tack_pairs(lt, M):
    """[(end a, end b)] of a line tack on mesh M, as tack ends ({"panel", "q"} / {"avatar"})."""
    a = lt["a"]
    la = np.asarray(a["line"], dtype=float).reshape(-1, 2)
    if lt["b"].get("avatar") is not None:
        refs = lt["b"]["avatar"]
        xb = np.array([x for x in (avatar_point(M["bodyP"], M["bodytris"], r) for r in refs) if x is not None]).reshape(-1, 3)
        lb_len = float(np.linalg.norm(np.diff(xb, axis=0), axis=1).sum()) if len(xb) > 1 else 0.0
    else:
        lb = np.asarray(lt["b"]["line"], dtype=float).reshape(-1, 2)
        lb_len = float(np.linalg.norm(np.diff(lb, axis=0), axis=1).sum()) if len(lb) > 1 else 0.0
    la_len = float(np.linalg.norm(np.diff(la, axis=0), axis=1).sum()) if len(la) > 1 else 0.0
    k = int(lt.get("samples") or 0) or max(2, int(math.ceil(max(la_len, lb_len) / LINE_STEP)) + 1)
    qa = _arc_samples(la, k)
    if lt["b"].get("avatar") is not None:
        xb_s = _arc_samples(xb, k) if len(xb) else np.zeros((0, 3))
        ends_b = [{"world": x} for x in xb_s]
    else:
        ends_b = [{"panel": lt["b"]["panel"], "q": q} for q in _arc_samples(lb, k)]
    if lt.get("flip"):
        ends_b = ends_b[::-1]
    return [({"panel": a["panel"], "q": q}, e) for q, e in zip(qa, ends_b)]


def constraints(node, M):
    """{"pin_idx" (K,), "pin_pos" (K,3), "tacks" (T, TACKW), "pin_ids", "tack_ids"} of Garment Sim's pins and tacks on
    mesh M (patch, uv, tris, bodyP, bodytris).  Ends a mesh does not have (a deleted panel) are left out."""
    import garment_link as gl
    data = load(node)
    idx, pos, ids = [], [], []
    for p in data["pins"]:
        i = _nearest_point(M["patch"], M["uv"], p["panel"], p["q"])
        if i < 0:
            continue
        x = avatar_point(M["bodyP"], M["bodytris"], p["avatar"]) if p.get("avatar") else np.asarray(p["pos"], dtype=float)
        if x is None:
            continue
        idx.append(i); pos.append(x); ids.append(p["id"])
    rows, tids = [], []
    for t in data["tacks"]:
        a, b = t["a"], t["b"]
        if a.get("avatar") is not None:                    # the garment end first
            a, b = b, a
        ra, rb = _end_row(a, M), _end_row(b, M)
        if ra is None or rb is None or ra[2] is not None:
            continue
        rows.append(_tack_row(ra, rb, t.get("length", TACK_LENGTH))); tids.append(t["id"])
    for lt in data["linetacks"]:
        for ea, eb in line_tack_pairs(lt, M):
            ra = _end_row(ea, M)
            rb = ([-1, -1, -1], [0.0, 0.0, 0.0], np.asarray(eb["world"], dtype=float)) if "world" in eb else _end_row(eb, M)
            if ra is None or rb is None:
                continue
            rows.append(_tack_row(ra, rb, lt.get("length", TACK_LENGTH))); tids.append(lt["id"])
    return {"pin_idx": np.array(idx, dtype=np.int64), "pin_pos": np.array(pos, dtype=np.float32).reshape(-1, 3),
            "tacks": np.array(rows, dtype=np.float32).reshape(-1, gl.TACKW), "pin_ids": ids, "tack_ids": tids}


def tack_lengths(P, tacks):
    """Distance (m) between the two ends of each tack row (garment_link's tack rows) on positions P."""
    tacks = np.asarray(tacks, dtype=float).reshape(-1, 16)
    if not len(tacks):
        return np.zeros(0)
    A = tacks[:, 0:3].astype(np.int64)
    xa = (P[A] * tacks[:, 3:6, None]).sum(axis=1)
    xb = tacks[:, 12:15].copy()
    on = tacks[:, 6] >= 0
    if on.any():
        xb[on] = (P[tacks[on, 6:9].astype(np.int64)] * tacks[on, 9:12, None]).sum(axis=1)
    return np.linalg.norm(xb - xa, axis=1)


def solver_arrays(node, patch, uv, tris, P, flipped=()):
    """Partial Freeze and Partial Solidify for the model: {"point_fixed", "point_state", "hinges", "elastic"} (the parts
    there are), and the points of each (for the 3D colours)."""
    import garment_layer as gl_
    import garment_place as gpl
    data = load(node)
    patch, uv = np.asarray(patch), np.asarray(uv, dtype=float)[:, :2]
    out = {}
    frozen = []
    for f in data["freeze"]:
        for q in f["q"]:
            i = _nearest_point(patch, uv, f["panel"], q)
            if i >= 0:
                frozen.append(i)
    if frozen:
        out["partial_frozen"] = np.unique(np.array(frozen, dtype=np.int64)).astype(np.int32)
    H, E, solid = [], [], []
    for s in data["solid"]:
        cq = np.asarray(s["q"], dtype=float).reshape(-1, 2)
        cX = np.asarray(s["P"], dtype=float).reshape(-1, 3)
        ct = np.asarray(s.get("tris") or [], dtype=np.int64).reshape(-1, 3)
        sel = np.unique([i for i in (_nearest_point(patch, uv, s["panel"], q) for q in cq) if i >= 0]).astype(np.int64)
        if len(sel) < 3:
            continue
        X = np.asarray(P, dtype=float).copy()
        X[sel] = gpl.surface_at(cq, cX, ct, uv[sel])
        h, el = gl_.solid_rows(X, uv, np.asarray(tris, dtype=np.int64), sel, float(s.get("strength", 100.0)), s["panel"] in set(flipped))
        H.append(h); E.append(el); solid.append(sel)
    if H:
        out["partial_hinges"] = np.concatenate(H).astype(np.float32)
        out["partial_elastic"] = np.concatenate(E).astype(np.float32)
        out["partial_solid"] = np.unique(np.concatenate(solid)).astype(np.int32)
    return out


# ---- Select Mesh: box, lasso, brush in screen space; segments, internal lines, panels by a double click
def combine(current, mask, weights=None, op="replace"):
    """The selection {point: weight} after a box / lasso / brush (mask: bool (N,), weights (N,) or 1): replace, add
    (Shift) or subtract (Ctrl)."""
    w = np.where(mask, 1.0 if weights is None else np.asarray(weights, dtype=float), 0.0)
    out = {} if op == "replace" else dict(current)
    for i in np.flatnonzero(mask):
        if op == "subtract":
            left = out.get(int(i), 0.0) - float(w[i])
            if left <= 1e-6:
                out.pop(int(i), None)
            else:
                out[int(i)] = left
        else:
            out[int(i)] = max(out.get(int(i), 0.0), float(w[i]))
    return out


def in_box(screen, a, b):
    """Points (N,2 screen) inside the box with corners a, b."""
    s = np.asarray(screen, dtype=float)
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    return (s[:, 0] >= lo[0]) & (s[:, 0] <= hi[0]) & (s[:, 1] >= lo[1]) & (s[:, 1] <= hi[1])


def in_lasso(screen, poly):
    """Points (N,2 screen) inside the closed polygon (even-odd)."""
    s = np.asarray(screen, dtype=float)
    poly = np.asarray(poly, dtype=float).reshape(-1, 2)
    inside = np.zeros(len(s), dtype=bool)
    if len(poly) < 3:
        return inside
    for a, b in zip(poly, np.roll(poly, -1, axis=0)):
        cross = (a[1] > s[:, 1]) != (b[1] > s[:, 1])
        with np.errstate(divide="ignore", invalid="ignore"):
            x = a[0] + (s[:, 1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
        inside ^= cross & (s[:, 0] < x)
    return inside


def brush(screen, centre, size, strength=1.0, focus=0.5):
    """(mask, weights) of the brush at `centre` (screen) of radius `size` px: full Strength within Focus x size, falling
    off linearly to 0 at the edge (MD's brush: Size, Strength, Focus)."""
    d = np.linalg.norm(np.asarray(screen, dtype=float) - np.asarray(centre, dtype=float)[None, :2], axis=1)
    r = max(float(size), 1e-6)
    inner = min(max(float(focus), 0.0), 1.0) * r
    w = np.where(d <= inner, 1.0, np.clip((r - d) / max(r - inner, 1e-9), 0.0, 1.0)) * float(strength)
    return d <= r, w


def lines_of(pat_node, panel):
    """[(kind "segment" / "internal", id, polyline (K,2))] of a panel of Garment Pattern."""
    import garment_internal as gi
    panels, _ = gp.load(pat_node)
    p = next((x for x in panels if x["name"] == panel), None)
    if p is None:
        return []
    out = [("segment", eid, np.array([(q[0], q[1]) for q in line], dtype=float)) for k, run, eid, line in gp.outline(p)]
    out += [("internal", s["sid"], np.array(gi.shape_samples(s), dtype=float)) for s in p.get("internals") or ()]
    return [r for r in out if len(r[2]) >= 2]


def _dist_to_polyline(Q, line):
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    best = np.full(len(Q), np.inf)
    for a, b in zip(line[:-1], line[1:]):
        ab = b - a
        L2 = max(float(ab @ ab), 1e-20)
        t = np.clip(((Q - a) @ ab) / L2, 0.0, 1.0)
        best = np.minimum(best, np.linalg.norm(Q - (a + t[:, None] * ab), axis=1))
    return best


def pick_line(pat_node, panel, q):
    """The segment or internal line of `panel` a double click at pattern position q takes: (kind, id, polyline), or
    None (then the panel)."""
    best = None
    for kind, i, line in lines_of(pat_node, panel):
        d = float(_dist_to_polyline([q], line)[0])
        if d <= PICK_LINE and (best is None or d < best[0]):
            best = (d, (kind, i, line))
    return None if best is None else best[1]


def points_on(patch, uv, panel, line):
    """Mesh points of `panel` on the polyline (within NEAR_LINE), in order along it."""
    sel = np.flatnonzero(patch == panel)
    if not len(sel) or line is None:
        return sel
    d = _dist_to_polyline(uv[sel], line)
    on = sel[d <= NEAR_LINE]
    seg = np.linalg.norm(np.diff(line, axis=0), axis=1)
    cum = np.r_[0.0, np.cumsum(seg)]

    def along(p):
        best, at = np.inf, 0.0
        for k, (a, b) in enumerate(zip(line[:-1], line[1:])):
            ab = b - a
            t = float(np.clip((uv[p] - a) @ ab / max(ab @ ab, 1e-20), 0.0, 1.0))
            dd = float(np.linalg.norm(uv[p] - (a + t * ab)))
            if dd < best:
                best, at = dd, cum[k] + t * seg[k]
        return at
    return np.array(sorted(on.tolist(), key=along), dtype=np.int64)


def double_click(node, panel, q, patch, uv):
    """Select Mesh / Pin by a double click: the points of the segment or internal line under pattern position q, else
    of the whole panel.  -> (points, what)."""
    import garment_shape as gs
    pat = gs.pattern_of(node)
    hit = pick_line(pat, panel, q) if pat is not None else None
    if hit is None:
        return np.flatnonzero(np.asarray(patch) == panel), ("panel", panel)
    return points_on(np.asarray(patch), np.asarray(uv), panel, hit[2]), (hit[0], hit[1])


def move_selection(node, sel, delta):
    """The selected points (a selection {point: weight}) move by delta x their weight, at rest (Select Mesh's drag and
    gizmo).  -> "solver" / "kept"."""
    import garment_place as gpl
    if not sel:
        return None
    P, how = gpl.state3d(node)
    idx = np.array(sorted(sel), dtype=np.int64)
    w = np.array([sel[i] for i in idx], dtype=float)
    gpl._put(node, how, idx, P[idx] + w[:, None] * np.asarray(delta, dtype=float)[None, :], "Move Mesh")
    return how


# ---- Pins
def add_pins(node, idx, M=None):
    """Pins on mesh points idx where they are now (a point pinned already is left).  -> the new ids."""
    M = M or mesh_now(node)

    def fn(d):
        have = {(p["panel"], tuple(_r(p["q"]))) for p in d["pins"]}
        new = []
        for i in np.asarray(idx, dtype=np.int64).reshape(-1):
            k = (str(M["patch"][i]), tuple(_r(M["uv"][i][:2])))
            if k in have:
                continue
            have.add(k)
            pid = _new_id(d)
            d["pins"].append({"id": pid, "panel": k[0], "q": list(k[1]), "pos": _r(M["P"][i]), "avatar": None})
            new.append(pid)
        return new
    return edit(node, "Pin", fn)


def pin_at(node, i, M=None):
    """W + click: the point is pinned, or (pinned already) unpinned.  -> ("pinned" | "unpinned", id)."""
    M = M or mesh_now(node)
    data = load(node)
    for p in data["pins"]:
        if p["panel"] == M["patch"][i] and _nearest_point(M["patch"], M["uv"], p["panel"], p["q"]) == i:
            delete_pins(node, [p["id"]])
            return "unpinned", p["id"]
    return "pinned", add_pins(node, [i], M)[0]


def delete_pins(node, ids=None):
    """Delete Pin (Selected) / Delete All Pins (ids None).  -> how many."""
    def fn(d):
        n = len(d["pins"])
        d["pins"] = [p for p in d["pins"] if ids is not None and p["id"] not in set(ids)]
        return n - len(d["pins"])
    return edit(node, "Delete Pin", fn)


def pins_on(node, idx, M=None):
    """Ids of the pins on mesh points idx."""
    M = M or mesh_now(node)
    want = set(int(i) for i in np.asarray(idx).reshape(-1))
    return [p["id"] for p in load(node)["pins"] if _nearest_point(M["patch"], M["uv"], p["panel"], p["q"]) in want]


def move_pins(node, ids, delta, M=None):
    """The pins move by delta (drag, gizmo); a pin on the avatar moves its offset, so it still follows the avatar."""
    delta = np.asarray(delta, dtype=float)
    M = M or mesh_now(node)

    def fn(d):
        n = 0
        for p in d["pins"]:
            if p["id"] not in set(ids):
                continue
            if p.get("avatar"):
                t = int(p["avatar"]["tri"])
                A, B, C = M["bodyP"][M["bodytris"][t]]
                F = _frame(A[None], B[None], C[None])[0]
                p["avatar"]["off"] = _r(np.asarray(p["avatar"]["off"], dtype=float) + F @ delta)
            p["pos"] = _r(np.asarray(p["pos"], dtype=float) + delta)
            n += 1
        return n
    return edit(node, "Move Pin", fn)


def attach_pins(node, ids=None, on=True, M=None):
    """Attach Pin to Avatar (on) / Detach Pin from Avatar of the pins ids (all with None).  -> how many changed."""
    M = M or mesh_now(node)

    def fn(d):
        n = 0
        for p in d["pins"]:
            if ids is not None and p["id"] not in set(ids):
                continue
            if on and not p.get("avatar"):
                p["avatar"] = on_avatar(M["bodyP"], M["bodytris"], [p["pos"]])[0]
                n += 1
            elif not on and p.get("avatar"):
                x = avatar_point(M["bodyP"], M["bodytris"], p["avatar"])
                p["pos"], p["avatar"] = _r(x if x is not None else p["pos"]), None
                n += 1
        return n
    return edit(node, "Attach Pin to Avatar" if on else "Detach Pin from Avatar", fn)


def _partner(maps, panel, q):
    """(partner panel, mirrored pattern position) of a point on a panel with a symmetric partner, or None."""
    if panel not in maps:
        return None
    partner, T = maps[panel]
    m = gp.apply(T, (float(q[0]), float(q[1])))
    return partner, [float(m[0]), float(m[1])]


def duplicate_pins_symmetric(node, ids=None, M=None):
    """Duplicate Pin to Symmetric Pattern: a pin on the partner panel's matching point (where that point is now).
    -> the new ids."""
    import garment_shape as gs
    M = M or mesh_now(node)
    maps = gs.symmetric_maps(node)
    data = load(node)
    idx = []
    for p in data["pins"]:
        if ids is not None and p["id"] not in set(ids):
            continue
        m = _partner(maps, p["panel"], p["q"])
        if m is None:
            continue
        i = _nearest_point(M["patch"], M["uv"], m[0], m[1])
        if i >= 0:
            idx.append(i)
    return add_pins(node, idx, M) if idx else []


# ---- Tacks
def end_at(M, i=None, panel=None, q=None, avatar_x=None):
    """A tack end: on the garment (mesh point i, or panel + pattern position q) or on the avatar at avatar_x."""
    if avatar_x is not None:
        return {"avatar": on_avatar(M["bodyP"], M["bodytris"], [avatar_x])[0]}
    if i is not None:
        return {"panel": str(M["patch"][i]), "q": _r(M["uv"][i][:2])}
    return {"panel": panel, "q": _r(q)}


def add_tack(node, a, b, length=None):
    """Tack (on Garment, on Avatar: b an avatar end) of two ends.  -> its id."""
    L = float(node.evalParm("tacklength")) if length is None and node.parm("tacklength") is not None else float(length or 0.0)

    def fn(d):
        tid = _new_id(d)
        d["tacks"].append({"id": tid, "a": copy.deepcopy(a), "b": copy.deepcopy(b), "length": L})
        return tid
    return edit(node, "Tack", fn)


def edit_tack(node, tid, a=None, b=None, length=None):
    """Edit Tack: move an end, or change the thread length.  -> the tack, or None."""
    def fn(d):
        t = next((x for x in d["tacks"] if x["id"] == tid), None)
        if t is None:
            return None
        if a is not None:
            t["a"] = copy.deepcopy(a)
        if b is not None:
            t["b"] = copy.deepcopy(b)
        if length is not None:
            t["length"] = max(float(length), 0.0)
        return copy.deepcopy(t)
    return edit(node, "Edit Tack", fn)


def delete_tacks(node, ids=None):
    """Delete Tack (Delete key, right mouse button) / all of them (None).  -> how many."""
    def fn(d):
        n = len(d["tacks"])
        d["tacks"] = [t for t in d["tacks"] if ids is not None and t["id"] not in set(ids)]
        return n - len(d["tacks"])
    return edit(node, "Delete Tack", fn)


def copy_tacks(node, ids):
    """Copy Tack: the tacks go to the clipboard.  -> how many."""
    _CLIP["tacks"] = [copy.deepcopy(t) for t in load(node)["tacks"] if t["id"] in set(ids)]
    return len(_CLIP["tacks"])


def _shifted(end, dq):
    if end.get("avatar") is not None:
        return copy.deepcopy(end)
    return {"panel": end["panel"], "q": _r(np.asarray(end["q"], dtype=float) + np.asarray(dq, dtype=float))}


def _mirrored(end, maps):
    if end.get("avatar") is not None:
        return None
    m = _partner(maps, end["panel"], end["q"])
    return None if m is None else {"panel": m[0], "q": _r(m[1])}


def paste_tacks(node, offset=(0.0, 0.0), symmetric=False, tacks=None):
    """Paste (both garment ends moved by `offset` in pattern space) / Symmetric Paste (both ends on the symmetric
    partner panels, mirrored) of the copied tacks.  -> the new ids."""
    import garment_shape as gs
    src = tacks if tacks is not None else _CLIP["tacks"]
    maps = gs.symmetric_maps(node) if symmetric else {}

    def fn(d):
        new = []
        for t in src:
            if symmetric:
                a, b = _mirrored(t["a"], maps), _mirrored(t["b"], maps) if t["b"].get("avatar") is None else None
                if a is None or (b is None and t["b"].get("avatar") is None):
                    continue
                if b is None:                               # on the avatar: the mirrored skin point (x -> -x)
                    b = copy.deepcopy(t["b"])
                    b["mirror"] = True
            else:
                a, b = _shifted(t["a"], offset), _shifted(t["b"], offset)
            tid = _new_id(d)
            d["tacks"].append({"id": tid, "a": a, "b": b, "length": t["length"]})
            new.append(tid)
        return new
    out = edit(node, "Paste Tack", fn)
    if symmetric:
        _resolve_mirrored_avatar(node)
    return out


def _resolve_mirrored_avatar(node):
    """Avatar ends marked "mirror" (Symmetric Paste of a tack on the avatar) become the skin point mirrored in x = 0."""
    data = load(node)
    if not any(t["b"].get("mirror") for t in data["tacks"]):
        return
    bodyP, bodytris = body(node)

    def fn(d):
        for t in d["tacks"]:
            if t["b"].get("mirror"):
                x = avatar_point(bodyP, bodytris, t["b"]["avatar"])
                t["b"] = {"avatar": on_avatar(bodyP, bodytris, [x * np.array([-1.0, 1.0, 1.0])])[0]} if x is not None else t["b"]
                t["b"].pop("mirror", None)
    edit(node, "Symmetric Paste Tack", fn)


def duplicate_tacks_symmetric(node, ids):
    """Duplicate Tack to Symmetric Pattern.  -> the new ids."""
    return paste_tacks(node, symmetric=True, tacks=[t for t in load(node)["tacks"] if t["id"] in set(ids)])


# ---- Line Tacks
def add_line_tack(node, a_panel, a_line, b=None, b_panel=None, b_line=None, avatar_X=None, length=None, samples=None, flip=False):
    """Line Tack on Garment (b_panel + b_line pattern polyline) or on Avatar (avatar_X: the line's 3D points on the
    skin).  -> its id."""
    L = float(node.evalParm("tacklength")) if length is None and node.parm("tacklength") is not None else float(length or 0.0)
    if avatar_X is not None:
        bodyP, bodytris = body(node)
        b = {"avatar": on_avatar(bodyP, bodytris, avatar_X)}
    elif b is None:
        b = {"panel": b_panel, "line": [_r(q) for q in b_line]}

    def fn(d):
        tid = _new_id(d)
        d["linetacks"].append({"id": tid, "a": {"panel": a_panel, "line": [_r(q) for q in a_line]}, "b": b, "length": L,
                               "samples": int(samples or LINE_SAMPLES), "flip": bool(flip)})
        return tid
    return edit(node, "Line Tack", fn)


def edit_line_tack(node, tid, side=None, index=None, q=None, delete_point=False, flip=None, length=None, samples=None):
    """Edit Line Tack: move point `index` of line `side` ("a" / "b") to pattern position q, delete it, flip the
    direction (the lines tie the other way round) or change the thread length / samples.  -> the line tack or None."""
    def fn(d):
        lt = next((x for x in d["linetacks"] if x["id"] == tid), None)
        if lt is None:
            return None
        if side is not None and index is not None and lt[side].get("line") is not None:
            line = lt[side]["line"]
            if delete_point and len(line) > 2:
                del line[index]
            elif q is not None:
                line[index] = _r(q)
        if flip is not None:
            lt["flip"] = bool(flip)
        if length is not None:
            lt["length"] = max(float(length), 0.0)
        if samples is not None:
            lt["samples"] = int(samples)
        return copy.deepcopy(lt)
    return edit(node, "Edit Line Tack", fn)


def delete_line_tacks(node, ids=None):
    def fn(d):
        n = len(d["linetacks"])
        d["linetacks"] = [t for t in d["linetacks"] if ids is not None and t["id"] not in set(ids)]
        return n - len(d["linetacks"])
    return edit(node, "Delete Line Tack", fn)


# ---- Partial Freeze, Partial Solidify, Subdivide of the selected points
def _by_panel(M, idx):
    out = {}
    for i in np.asarray(idx, dtype=np.int64).reshape(-1):
        out.setdefault(str(M["patch"][i]), []).append(int(i))
    return out


def partial_freeze(node, idx, on=True, M=None):
    """Partial Freeze (on) / Unfreeze of mesh points idx.  -> how many points are frozen on their own now."""
    M = M or mesh_now(node)
    groups = _by_panel(M, idx)

    def fn(d):
        if on:
            for panel, pts in groups.items():
                d["freeze"].append({"panel": panel, "q": [_r(M["uv"][i][:2]) for i in pts]})
        else:
            gone = {(str(M["patch"][i]), tuple(_r(M["uv"][i][:2]))) for i in np.asarray(idx).reshape(-1)}
            for f in d["freeze"]:
                f["q"] = [q for q in f["q"] if (f["panel"], tuple(_r(q))) not in gone]
            d["freeze"] = [f for f in d["freeze"] if f["q"]]
        return sum(len(f["q"]) for f in d["freeze"])
    return edit(node, "Partial Freeze" if on else "Partial Unfreeze", fn)


def partial_solidify(node, idx, strength=100.0, M=None):
    """Partial Solidify: the 3D shape of mesh points idx (and the triangles among them) as it is now is kept with
    `strength` (0 - 100).  -> how many pieces."""
    M = M or mesh_now(node)
    groups = _by_panel(M, idx)

    def fn(d):
        for panel, pts in groups.items():
            pts = np.array(pts, dtype=np.int64)
            m = np.full(len(M["patch"]), -1, dtype=np.int64)
            m[pts] = np.arange(len(pts))
            t = M["tris"][np.isin(M["tris"], pts).all(axis=1)]
            d["solid"].append({"panel": panel, "q": [_r(M["uv"][i][:2]) for i in pts], "P": [_r(M["P"][i]) for i in pts],
                               "tris": m[t].reshape(-1).tolist(), "strength": float(strength)})
        return len(d["solid"])
    return edit(node, "Partial Solidify", fn)


def partial_unsolidify(node, idx, M=None):
    M = M or mesh_now(node)
    gone = {(str(M["patch"][i]), tuple(_r(M["uv"][i][:2]))) for i in np.asarray(idx).reshape(-1)}

    def fn(d):
        d["solid"] = [s for s in d["solid"] if not any((s["panel"], tuple(_r(q))) in gone for q in s["q"])]
        return len(d["solid"])
    return edit(node, "Partial Unsolidify", fn)


def _hull(Q):
    """Convex hull (counter-clockwise) of 2D points."""
    pts = sorted(set((round(float(x), 7), round(float(y), 7)) for x, y in np.asarray(Q, dtype=float).reshape(-1, 2)))
    if len(pts) < 3:
        return pts
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def subdivide(node, idx, M=None):
    """Subdivide (local refinement) of the triangles around mesh points idx: a region per panel, the convex hull of
    their pattern positions grown by SUBDIV_MARGIN.  -> how many regions."""
    M = M or mesh_now(node)
    groups = _by_panel(M, idx)

    def fn(d):
        for panel, pts in groups.items():
            Q = M["uv"][np.array(pts)][:, :2]
            h = np.array(_hull(Q), dtype=float).reshape(-1, 2)
            if len(h) < 3:                                 # a line or a point: a box round it
                lo, hi = Q.min(axis=0), Q.max(axis=0)
                h = np.array([lo, (hi[0], lo[1]), hi, (lo[0], hi[1])], dtype=float)
            c = h.mean(axis=0)
            v = h - c
            h = h + v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12) * SUBDIV_MARGIN
            d["subdiv"].append({"panel": panel, "poly": [_r(p) for p in h]})
        return len(d["subdiv"])
    return edit(node, "Subdivide", fn)


def clear_subdivide(node):
    def fn(d):
        n = len(d["subdiv"])
        d["subdiv"] = []
        return n
    return edit(node, "Remove Subdivide", fn)


# ---- Subdivide: the Python SOP `subdivide` of Garment Sim (between the garments and the solver's triangles)
def _inside(poly, Q):
    """Points Q (K,2) inside the polygon (even-odd)."""
    return in_lasso(Q, poly)


def refine(P, uv, tris, marked, keep_edges=()):
    """Red-green refinement: the marked triangles are split in four at their edges' midpoints, a neighbour with one or
    two split edges in two or three.  Edges in keep_edges (sorted pairs: seam edges) are not split, so a triangle on
    one is split in fewer.  -> (new points as (a, b) midpoint pairs (K,2), new triangles (T',3) over the old and new
    point numbers (new points numbered from len(P) on), parent triangle of each new one)."""
    tris = np.asarray(tris, dtype=np.int64)
    keep = set(tuple(e) for e in keep_edges)
    split = {}
    for t in np.flatnonzero(marked):
        a, b, c = (int(x) for x in tris[t])
        for x, y in ((a, b), (b, c), (c, a)):
            e = (min(x, y), max(x, y))
            if e not in keep:
                split.setdefault(e, None)
    n = len(P)
    pairs = []
    for e in sorted(split):
        split[e] = n + len(pairs)
        pairs.append(e)
    out, parent = [], []
    for t, (a, b, c) in enumerate(tris.tolist()):
        m = [split.get((min(x, y), max(x, y))) for x, y in ((a, b), (b, c), (c, a))]
        k = sum(x is not None for x in m)
        if k == 0:
            out.append((a, b, c)); parent.append(t)
            continue
        if k == 3:
            ab, bc, ca = m
            new = [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
        elif k == 1:
            j = next(i for i in range(3) if m[i] is not None)
            v = [a, b, c]
            x, y, z = v[j], v[(j + 1) % 3], v[(j + 2) % 3]   # the split edge x-y, z opposite
            mm = m[j]
            new = [(x, mm, z), (mm, y, z)]
        else:                                              # two split edges: the corner between them cut off, the rest in two
            j = next(i for i in range(3) if m[i] is None)   # edge j not split
            v = [a, b, c]
            x, y, z = v[j], v[(j + 1) % 3], v[(j + 2) % 3]   # x-y not split; y-z and z-x split
            myz, mzx = m[(j + 1) % 3], m[(j + 2) % 3]
            new = [(mzx, myz, z), (x, y, myz), (x, myz, mzx)]
        out += new; parent += [t] * len(new)
    return np.array(pairs, dtype=np.int64).reshape(-1, 2), np.array(out, dtype=np.int64).reshape(-1, 3), np.array(parent, dtype=np.int64)


def cook_subdivide(py):
    """Body of Garment Sim's subdivide SOP: the triangles of each Subdivide region split (refine()), point attributes
    interpolated at the midpoints (strings and integers from the first end), primitive attributes from the parent,
    ordered seam groups kept (seam edges are not split), other point groups take a midpoint of two of their points.
    Point int `subdiv` 1 on the points of the refined region (3D colours).  With no region the input passes as it is."""
    geo = py.geometry()
    node = py.parent()
    regions = load(node)["subdiv"] if node.parm("pins") is not None else []
    if not regions or geo.findPointAttrib("pattern") is None or geo.findPointAttrib("patch") is None:
        return
    prims = list(geo.prims())
    tris = []
    for pr in prims:
        v = [x.point().number() for x in pr.vertices()]
        tris.append(v if len(v) == 3 else (v + [v[-1]] * 3)[:3])
    tris = np.array(tris, dtype=np.int64).reshape(-1, 3)
    tri_ok = np.array([len(pr.vertices()) == 3 for pr in prims])
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    patch = np.array(geo.pointStringAttribValues("patch"))
    cen = uv[tris].mean(axis=1)
    marked = np.zeros(len(tris), dtype=bool)
    for r in regions:
        on = (patch[tris[:, 0]] == r["panel"]) & tri_ok
        if on.any():
            marked[on] |= _inside(np.asarray(r["poly"], dtype=float), cen[on])
    if not marked.any():
        return
    keep = []
    if geo.findGlobalAttrib("numseams") is not None:
        for i in range(geo.attribValue("numseams")):
            for s in "ab":
                nm = "seam%d_%s" % (i, s)
                g = geo.findPointGroup(geo.attribValue(nm)) if geo.findGlobalAttrib(nm) is not None and geo.attribValue(nm) else None
                if g is not None:
                    ps = [p.number() for p in g.points()]
                    keep += [(min(x, y), max(x, y)) for x, y in zip(ps, ps[1:])]
    n = len(uv)
    pairs, new_tris, parent = refine(np.zeros((n, 3)), uv, tris, marked, keep)
    # new points with their attributes
    pts = geo.createPoints([(0.0, 0.0, 0.0)] * len(pairs))
    for a in geo.pointAttribs():
        if a.dataType() == hou.attribData.String:
            vals = geo.pointStringAttribValues(a.name())
            geo.setPointStringAttribValues(a.name(), tuple(vals[:n]) + tuple(vals[int(x)] for x in pairs[:, 0]))
            continue
        size = a.size()
        if a.dataType() == hou.attribData.Float:
            V = np.array(geo.pointFloatAttribValues(a.name()), dtype=float).reshape(-1, size)
            V[n:] = (V[pairs[:, 0]] + V[pairs[:, 1]]) / 2.0
            geo.setPointFloatAttribValues(a.name(), V.reshape(-1).tolist())
        elif a.dataType() == hou.attribData.Int:
            V = np.array(geo.pointIntAttribValues(a.name()), dtype=np.int64).reshape(-1, size)
            V[n:] = V[pairs[:, 0]]
            geo.setPointIntAttribValues(a.name(), V.reshape(-1).tolist())
    sub = geo.addAttrib(hou.attribType.Point, "subdiv", 0) if geo.findPointAttrib("subdiv") is None else geo.findPointAttrib("subdiv")
    flag = np.zeros(n + len(pairs), dtype=np.int64)
    flag[n:] = 1
    flag[np.unique(tris[marked])] = 1
    geo.setPointIntAttribValues("subdiv", flag.tolist())
    for g in geo.pointGroups():                            # unordered groups: a midpoint of two of their points joins
        if g.isOrdered():
            continue
        inside = np.zeros(n + len(pairs), dtype=bool)
        for p in g.points():
            inside[p.number()] = True
        add = [pts[k] for k, (x, y) in enumerate(pairs) if inside[x] and inside[y]]
        if add:
            g.add(add)
    # the triangles: the unchanged stay, the split ones are replaced (their primitive attributes copied)
    changed = np.unique(parent[np.bincount(parent, minlength=len(tris))[parent] > 1]) if len(parent) else np.zeros(0, dtype=np.int64)
    changed = np.union1d(changed, np.unique([t for t, c in zip(parent, new_tris) if tuple(c) != tuple(tris[t])]))
    attrs = [a for a in geo.primAttribs()]
    vals = {a.name(): [prims[int(t)].attribValue(a) for t in changed] for a in attrs}
    lookup = {int(t): k for k, t in enumerate(changed)}
    made = geo.createPolygons([tuple(int(x) for x in c) for c, t in zip(new_tris, parent) if int(t) in lookup])
    src = [lookup[int(t)] for t in parent if int(t) in lookup]
    for pr, k in zip(made, src):
        for a in attrs:
            pr.setAttribValue(a, vals[a.name()][k])
    geo.deletePrims([prims[int(t)] for t in changed])
