"""3D garment editing and arrangement of the 3D tool (ladder stage 2, wave 2C; docs/md_comparison.md rows 486, 487,
494, 511, 518, 532, 533, 535): Copy / Paste Patterns in 3D (Ctrl+C, Ctrl+V, Ctrl+R symmetric), Fold Arrangement of an
internal line, Press of a seam, Move with Arrow Keys, Symmetrical 3D State, Smart Arrangement and Superimpose Over /
Under / Side.

They edit the garment as Garment Sim shows it: the running solver's frame, the Kept Shape, or (never simulated) the
arrangement, which then becomes the Kept Shape (garment_shape._put: one undo step; the solver takes the points at
rest).  Pattern changes (a pasted panel, a fold angle, a pressed seam) go to Garment Pattern / Garment Sew upstream."""
import copy
import math

import numpy as np
import hou

import garment_pattern as gp
import garment_shape as gs


def state3d(node):
    """(positions (N,3), "solver" | "kept") of the garment as shown; never simulated: the arrangement, "kept"."""
    P, how = gs._now(node)
    if how is None:
        geo = node.node("start_from_last").geometry()
        P, how = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).copy(), "kept"
    return np.asarray(P, dtype=float), how


def mesh(node):
    """(panel of each point, pattern position (N,2), triangles (T,3)) of Garment Sim's mesh."""
    geo = node.node("cloth_triangles").geometry()
    patch = np.array(geo.pointStringAttribValues("patch"))
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    tris = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1)
    return patch, uv, tris


def _put(node, how, idx, pos, what):
    gs._put(node, how, np.asarray(idx, dtype=np.int32), np.asarray(pos, dtype=np.float32), what)


def _nearest(src, dst):
    """Index into src of the point nearest each point of dst (N,2 or 3), in blocks."""
    src, dst = np.asarray(src, dtype=float), np.asarray(dst, dtype=float)
    out = np.zeros(len(dst), dtype=np.int64)
    for k in range(0, len(dst), 2048):
        d = ((dst[k:k + 2048, None, :] - src[None, :, :]) ** 2).sum(2)
        out[k:k + 2048] = d.argmin(1)
    return out


def surface_at(uv, P, tris, q):
    """3D positions (K,3) of pattern positions q (K,2) on the mesh piece (uv (N,2), P (N,3), triangles (T,3) of it):
    inside a triangle its barycentric blend, else (off the piece) the nearest point's position."""
    uv, P, q = np.asarray(uv, dtype=float), np.asarray(P, dtype=float), np.asarray(q, dtype=float).reshape(-1, 2)
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    out = P[_nearest(uv, q)].copy()
    if not len(tris):
        return out
    A, B, C = uv[tris[:, 0]], uv[tris[:, 1]], uv[tris[:, 2]]
    e1, e2 = B - A, C - A
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    ok = np.abs(det) > 1e-14
    for k in range(0, len(q), 256):
        d = q[k:k + 256, None, :] - A[None, :, :]
        s_ = np.where(ok, (d[..., 0] * e2[:, 1] - d[..., 1] * e2[:, 0]) / np.where(ok, det, 1.0), -1.0)
        t_ = np.where(ok, (e1[:, 0] * d[..., 1] - e1[:, 1] * d[..., 0]) / np.where(ok, det, 1.0), -1.0)
        w = np.minimum(np.minimum(s_, t_), 1.0 - s_ - t_)       # > -eps: inside
        j = w.argmax(axis=1)
        r = np.arange(len(j))
        inside = w[r, j] > -1e-9
        s1, t1 = s_[r, j], t_[r, j]
        tri = tris[j]
        blend = P[tri[:, 0]] * (1 - s1 - t1)[:, None] + P[tri[:, 1]] * s1[:, None] + P[tri[:, 2]] * t1[:, None]
        out[k:k + 256][inside] = blend[inside]
    return out


def _panel_piece(patch, uv, tris, P, name):
    """(uv, P, triangles renumbered) of one panel's points."""
    sel = np.flatnonzero(patch == name)
    m = np.full(len(patch), -1, dtype=np.int64)
    m[sel] = np.arange(len(sel))
    t = tris[np.isin(tris, sel).all(axis=1)]
    return uv[sel], P[sel], m[t]


# ---- Copy / Paste Patterns (3D)
def _copy_panel(src, used, nextid, mirror, dx, cx):
    """A copy of panel dict `src` moved by dx (2D) and, mirrored, about x = cx: new point and shape ids, the outline
    counter-clockwise, internal shapes, tapes (on the copied edges and lines), Bond, folds kept; links and segment
    darts left behind.  -> (panel, nextid)."""
    p = copy.deepcopy(src)
    for k in ("link", "unfold", "darts", "locked"):
        p.pop(k, None)
    s_ = -1.0 if mirror else 1.0
    T = (s_, 0.0, 0.0, 1.0, (1 - s_) * cx + dx[0], dx[1])
    ids, fresh = {}, [nextid]

    def move(pts, reverse):
        out = []
        for q in pts:
            r = list(gp.apply(T, q)) + [q[2], fresh[0]]
            ids[q[3]] = fresh[0]
            fresh[0] += 1
            hin, hout = gp.apply_vec(T, gp.handle(q, gp.IN)), gp.apply_vec(T, gp.handle(q, gp.OUT))
            gp.set_handle(r, gp.IN, hout if reverse else hin)
            gp.set_handle(r, gp.OUT, hin if reverse else hout)
            out.append(r)
        if reverse:
            out = out[:1] + out[:0:-1]                     # counter-clockwise again, the first corner first
        return out
    before = {eid: (src["pts"][run[0]][3], src["pts"][run[-1]][3]) for run, eid in gp.edges(src)}
    p["pts"] = move(src["pts"], mirror)
    sids = {}
    for s in p.get("internals") or ():
        sids[s["sid"]] = fresh[0]
        s["sid"] = fresh[0]
        fresh[0] += 1
        s["pts"] = move(s["pts"], mirror and s.get("closed"))
        s.pop("pmeas", None)
    nextid = fresh[0]
    after = {frozenset((p["pts"][run[0]][3], p["pts"][run[-1]][3])): eid for run, eid in gp.edges(p)}
    tapes = []
    for t in p.get("tapes") or ():
        t = dict(t)
        if "edge" in t:
            a, b = before.get(t["edge"], (None, None))
            e = after.get(frozenset((ids.get(a), ids.get(b))))
            if e is None:
                continue
            t["edge"] = e
            if mirror:
                t["range"] = [1.0 - t["range"][1], 1.0 - t["range"][0]]
        elif t.get("sid") in sids:
            t["sid"] = sids[t["sid"]]
        else:
            continue
        tapes.append(t)
    if tapes:
        p["tapes"] = tapes
    else:
        p.pop("tapes", None)
    if mirror and p.get("grain"):
        p["grain"] = -p["grain"]
    # buttons, buttonholes and topstitches (garment_trim) go with the copy: new ids, moved (mirrored) with it, their
    # topstitches on the copied segments; fastenings, groups and seamline pairs stay with the source
    ends = dict(before)
    for s in src.get("internals") or ():
        ends.update({eid: (s["pts"][run[0]][3], s["pts"][run[-1]][3]) for k, run, eid, line in gp.ioutline(s)})
    found = {frozenset(k): v for k, v in after.items()}
    for s in p.get("internals") or ():
        found.update({frozenset((s["pts"][run[0]][3], s["pts"][run[-1]][3])): eid for k, run, eid, line in gp.ioutline(s)})
    for key, idk in (("buttons", "bid"), ("holes", "hid")):
        for o in p.get(key) or ():
            o[idk] = fresh[0]
            fresh[0] += 1
            o["pos"] = list(gp.apply(T, o["pos"]))
            if mirror:
                o["angle"] = (180.0 - float(o.get("angle", 0.0)) + 180.0) % 360.0 - 180.0
            o["group"] = None
            if key == "buttons":
                o["fasten"] = None
    stitches = []
    for t in p.get("stitches") or ():
        edges = [found.get(frozenset((ids.get(ends[e][0]), ids.get(ends[e][1])))) if e in ends else None for e in t["edges"]]
        if None in edges:
            continue
        t = dict(t, edges=edges, tid=fresh[0], pair=None)
        fresh[0] += 1
        if mirror:
            open_line = any(not s.get("closed") and e in {eid for k, run, eid, line in gp.ioutline(s)} for s in p.get("internals") or () for e in edges)
            if open_line:
                t["flip"] = not t.get("flip")              # an open line keeps its way: the mirror swaps its sides
            else:
                t["edges"] = edges[::-1]                   # the outline and closed shapes run the other way
                t["range"] = [1.0 - t["range"][1], 1.0 - t["range"][0]]
        stitches.append(t)
    if stitches:
        p["stitches"] = stitches
    else:
        p.pop("stitches", None)
    nextid = fresh[0]
    p["name"] = gp._unique_name(used, src["name"])
    return p, nextid


def copy_panels(node, names):
    """Ctrl+C: the panels (as Garment Pattern has them) and their 3D shape now.  -> their names."""
    pat = gs.pattern_of(node)
    if pat is None or not names:
        raise ValueError("Nothing to copy|select panels (no Garment Pattern upstream, or nothing selected)")
    panels = [copy.deepcopy(p) for p in gp.load(pat)[0] if p["name"] in names]
    P, how = state3d(node)
    patch, uv, tris = mesh(node)
    shapes = {p["name"]: _panel_piece(patch, uv, tris, P, p["name"]) for p in panels}
    hou.session._garment_clipboard = {"panels": panels, "shapes": shapes, "node": node.path()}
    return [p["name"] for p in panels]


def paste_panels(node, symmetric=False, offset=None):
    """Ctrl+V (Ctrl+R symmetric): copies of the copied panels, numbered names, beside the pattern in 2D; in 3D at the
    copied place moved by `offset` (Garment Sim's Paste Offset), or mirrored in the avatar's plane of symmetry
    (mirror_x; the pattern mirrored too).
    Garment Arrange gets each a Direct Positioning row there.  -> the new names."""
    clip = getattr(hou.session, "_garment_clipboard", None)
    if not clip or not clip.get("panels"):
        raise ValueError("Nothing copied|Ctrl+C on selected panels first")
    pat = gs.pattern_of(node)
    panels, nextid = gp.load(pat)
    allpts = [q for p in panels for q in p["pts"]]
    srcpts = [q for p in clip["panels"] for q in p["pts"]]
    box, sbox = gp.bbox(allpts), gp.bbox(srcpts)
    cx = (sbox[0] + sbox[2]) / 2
    dx = (box[2] + 0.1 - sbox[0], 0.0)                     # to the right of every panel
    made = []
    for src in clip["panels"]:
        p, nextid = _copy_panel(src, panels, nextid, symmetric, dx, cx)
        panels.append(p)
        made.append((src["name"], p["name"]))
    if offset is None:
        offset = node.parmTuple("pasteoffset").eval() if node.parmTuple("pasteoffset") is not None else (0.05, 0.0, 0.0)
    off = np.zeros(3) if symmetric else np.asarray(offset, dtype=float)
    M = np.diag([-1.0, 1.0, 1.0]) if symmetric else np.eye(3)
    x0 = mirror_x(node) if symmetric else 0.0
    shift = np.array([2 * x0, 0.0, 0.0]) if symmetric else off   # X -> M X + shift: mirrored in x = x0, or moved
    arr = gs.arrange_of(node)
    with hou.undos.group("Paste Patterns" + (" Symmetrically" if symmetric else "")):
        gp.store(pat, panels, nextid)
        if arr is not None:
            import garment_arrange as ga
            for a, b in made:
                f = ga.panel_frame(arr, a) if a in ga.menu_panels(arr)[::2] else None
                if f is None:
                    continue
                c, A = f
                X, Y = (-M @ A[0], M @ A[1]) if symmetric else (A[0], A[1])
                ga.position_directly(arr, b, M @ c + shift, np.cross(X, Y), Y)
        node.cook(force=True)
        P, how = state3d(node)
        patch, uv, tris = mesh(node)
        idx, pos = [], []
        for a, b in made:
            q_src, X_src, t_src = clip["shapes"].get(a, (np.zeros((0, 2)), np.zeros((0, 3)), np.zeros((0, 3))))
            sel = np.flatnonzero(patch == b)
            if not len(sel) or not len(q_src):
                continue
            q = uv[sel].copy()                             # back to the copied panel's pattern place
            q[:, 0] -= dx[0]
            if symmetric:
                q[:, 0] = 2 * cx - q[:, 0]
            X = surface_at(q_src, X_src, t_src, q) @ M.T + shift
            idx.append(sel)
            pos.append(X)
        if idx:
            _put(node, how, np.concatenate(idx), np.concatenate(pos), "Paste Patterns")
    return [b for a, b in made]


# ---- Fold Arrangement (MD: Fold Arrangement / Fold Pattern with the fold gizmo)
def _front(P, uv, tris):
    """Unit normals of triangles taken counter-clockwise in pattern space (the front of the pattern)."""
    t = np.array(tris)
    a = (uv[t[:, 1], 0] - uv[t[:, 0], 0]) * (uv[t[:, 2], 1] - uv[t[:, 0], 1]) - (uv[t[:, 2], 0] - uv[t[:, 0], 0]) * (uv[t[:, 1], 1] - uv[t[:, 0], 1])
    t[a < 0] = t[a < 0][:, [0, 2, 1]]
    n = np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)


def rotate(X, o, t, ang):
    """Points X turned by ang (radians) about the axis through o along unit t (Rodrigues)."""
    r = np.asarray(X, dtype=float) - o
    c, s = math.cos(ang), math.sin(ang)
    return o + r * c + np.cross(t, r) * s + np.outer(r @ t, t) * (1 - c)


def fold_geometry(P, patch, uv, tris, panel, line, flipped=False, side=None):
    """The fold of a panel at an internal line (samples in pattern space): {"on": points on the line, "moving": the
    points of the turned side (the smaller, or `side` +1 / -1), "o", "t": the axis, "sign": the turn toward the
    front, "fixed_n": the front of the side that stays, "bend": its bend now (radians, toward the front)}."""
    import garment_fabric as gf
    psel = np.flatnonzero(patch == panel)
    d, sd = gf._dist_to_line(uv[psel], line)
    on = psel[d < gf.ON_LINE]
    if len(on) < 2:
        raise ValueError("No line on the mesh|the internal line has no mesh points on it")
    off = psel[d >= gf.ON_LINE]
    sides = {1: off[sd[d >= gf.ON_LINE] > 0], -1: off[sd[d >= gf.ON_LINE] < 0]}
    if side is None:
        side = 1 if len(sides[1]) <= len(sides[-1]) else -1
    moving, fixed = sides[side], sides[-side]
    X = P[on]
    c = X.mean(axis=0)
    t = np.linalg.svd(X - c)[2][0]                          # the line's direction (fitted)
    tsel = np.flatnonzero(np.isin(tris, psel).all(axis=1))
    near = tsel[np.isin(tris[tsel], on).any(axis=1)]
    fixed_t = near[np.isin(tris[near], fixed).any(axis=1)]
    n = _front(P, uv, tris[fixed_t]).sum(axis=0)
    n = n / max(np.linalg.norm(n), 1e-20) * (-1.0 if flipped else 1.0)
    n = n - t * (n @ t)
    n /= max(np.linalg.norm(n), 1e-20)
    mv = moving[np.argsort(np.linalg.norm(P[moving] - c, axis=1))[:max(1, len(moving) // 4)]] if len(moving) else moving
    fx = fixed[np.argsort(np.linalg.norm(P[fixed] - c, axis=1))[:max(1, len(fixed) // 4)]] if len(fixed) else fixed
    rb = (P[mv] - c).mean(axis=0) if len(mv) else np.zeros(3)
    rb -= t * (rb @ t)
    ra = (P[fx] - c).mean(axis=0) if len(fx) else -rb
    ra -= t * (ra @ t)
    xa = ra / max(np.linalg.norm(ra), 1e-20)
    n = n - xa * (n @ xa)                                  # square to the fixed side (a curved panel's front leans): an angle measure
    n /= max(np.linalg.norm(n), 1e-20)
    sign = 1.0 if np.cross(t, rb) @ n > 0 else -1.0
    bend = math.atan2(rb @ n, -(rb @ xa)) if np.linalg.norm(rb) > 0 else 0.0
    return {"on": on, "moving": moving, "o": c, "t": t, "sign": sign, "fixed_n": n, "bend": bend, "side": side}


def _partner_line(node, panel, line):
    """(partner panel, its internal line's samples and sid) of the symmetric partner of `panel` whose internal line is
    the mirror of `line`, or None."""
    import garment_internal as gi
    maps = gs.symmetric_maps(node)
    if panel not in maps:
        return None
    partner, T = maps[panel]
    pat = gs.pattern_of(node)
    other = next((p for p in gp.load(pat)[0] if p["name"] == partner), None)
    if other is None:
        return None
    mapped = np.array([gp.apply(T, q)[:2] for q in line])
    best = None
    for s in other.get("internals") or ():
        if s.get("closed"):
            continue
        smp = np.array(gi.shape_samples(s))
        err = float(np.mean(np.min(np.linalg.norm(mapped[:, None, :] - smp[None, :, :], axis=2), axis=1)))
        if best is None or err < best[0]:
            best = (err, s, smp)
    if best is None or best[0] > 0.01:
        return None
    return partner, [tuple(q) for q in best[2]], best[1]["sid"], T


CURVED = 0.005   # m: a fold line whose 3D points lie farther than this from one straight axis folds about its own bends


def _line_param(Q, line):
    """Arc length along a pattern polyline of the nearest point of each of Q (N,2)."""
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    L = np.asarray(line, dtype=float)[:, :2]
    best, s, run = np.full(len(Q), np.inf), np.zeros(len(Q)), 0.0
    for a, b in zip(L[:-1], L[1:]):
        e = b - a
        ee = float(e @ e)
        if ee <= 0:
            continue
        t = np.clip(((Q - a) @ e) / ee, 0.0, 1.0)
        d = np.linalg.norm(Q - (a + t[:, None] * e), axis=1)
        m = d < best
        best[m], s[m] = d[m], run + t[m] * math.sqrt(ee)
        run += math.sqrt(ee)
    return s


def fold_local(P, patch, uv, tris, panel, g, line, flipped, degrees):
    """Fold Arrangement of a curved line (a collar wrapped around the neck): each point of the turned side turns about
    the line's own tangent where it is nearest (by pattern position), toward the front of the side that stays there.
    -> (new positions of g["moving"], the fold angle now (degrees, the median over the line))."""
    on, moving = g["on"], g["moving"]
    psel = np.flatnonzero(patch == panel)
    s_on = _line_param(uv[on], line)
    order = np.argsort(s_on)
    s_on, X = s_on[order], P[on][order]
    keep = np.r_[True, np.diff(s_on) > 1e-6]
    s_on, X = s_on[keep], X[keep]
    T = np.gradient(X, s_on, axis=0) if len(s_on) > 1 else np.tile(g["t"], (1, 1))
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-20)
    # the front of the staying side at each on-line point: its triangles that touch the line
    fixed = np.setdiff1d(psel, moving)                    # the staying side and the line
    tsel = np.flatnonzero(np.isin(tris, psel).all(axis=1))
    near = tsel[np.isin(tris[tsel], on[order][keep]).any(axis=1) & np.isin(tris[tsel], np.setdiff1d(fixed, on)).any(axis=1)]
    fn = _front(P, uv, tris[near]) * (-1.0 if flipped else 1.0)
    Nn = np.zeros_like(X)
    idx = {int(p): k for k, p in enumerate(on[order][keep])}
    for f, tri in zip(fn, tris[near]):
        for p in tri:
            if int(p) in idx:
                Nn[idx[int(p)]] += f
    Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-20)

    def at(s):
        O = np.stack([np.interp(s, s_on, X[:, k]) for k in range(3)], axis=1)
        t = np.stack([np.interp(s, s_on, T[:, k]) for k in range(3)], axis=1)
        n = np.stack([np.interp(s, s_on, Nn[:, k]) for k in range(3)], axis=1)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-20)
        n -= t * (n * t).sum(1, keepdims=True)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
        return O, t, n
    O, t, n = at(_line_param(uv[moving], line))
    r = P[moving] - O
    rb = r - t * (r * t).sum(1, keepdims=True)
    sign = np.where((np.cross(t, rb) * n).sum(1) > 0, 1.0, -1.0)
    ang = sign * math.radians(degrees)
    c, s_ = np.cos(ang)[:, None], np.sin(ang)[:, None]
    out = O + r * c + np.cross(t, r) * s_ + t * (r * t).sum(1, keepdims=True) * (1 - c)
    # the fold now (180 flat, 0 folded onto the staying side): at each turned point, its direction from the line
    # against that of the staying side's point nearest the line at about the same place along it
    import garment_fabric as gf
    fx = np.setdiff1d(fixed, on)
    if not len(fx):
        return out, 180.0 - degrees
    d_fx = gf._dist_to_line(uv[fx], line)[0]
    fx = fx[d_fx <= np.quantile(d_fx, 0.34)]
    s_fx = _line_param(uv[fx], line)
    Of, tf, _ = at(s_fx)
    ra = P[fx] - Of
    ra -= tf * (ra * tf).sum(1, keepdims=True)
    ra /= np.maximum(np.linalg.norm(ra, axis=1, keepdims=True), 1e-20)
    pick = np.abs(_line_param(uv[moving], line)[:, None] - s_fx[None, :]).argmin(axis=1)
    rbn = out - O
    rbn -= t * (rbn * t).sum(1, keepdims=True)
    rbn /= np.maximum(np.linalg.norm(rbn, axis=1, keepdims=True), 1e-20)
    return out, float(np.degrees(np.median(np.arccos(np.clip((rbn * ra[pick]).sum(1), -1.0, 1.0)))))


def fold_arrangement(node, sid, degrees, side=None, symmetric=True, set_angle=True):
    """Fold Arrangement: the side of the internal line `sid` (the smaller, or `side`) turns `degrees` about the line
    toward the panel's front (negative: toward its back), in the garment as shown, and the symmetric partner's mirror
    line with it.  A line that is not straight in 3D (farther than CURVED from one axis: a collar wrapped around the
    neck) folds about its own tangent at each point (fold_local).  set_angle: the line's Fold Angle becomes the fold
    now (180 - bend), so a Fold Strength holds it in the simulation.  -> {sid: fold angle now (degrees)}."""
    import garment_internal as gi
    import garment_fabric as gf
    pat = gs.pattern_of(node)
    panels, _ = gp.load(pat)
    panel, s = gp.ishape(panels, sid)
    if s is None or s.get("closed"):
        raise ValueError("Not an internal line|pick an internal line (open) to fold at")
    P, how = state3d(node)
    patch, uv, tris = mesh(node)
    jobs = [(panel["name"], gi.shape_samples(s), sid, bool(panel.get("flipnormal")), side)]
    if symmetric:
        pl = _partner_line(node, panel["name"], jobs[0][1])
        if pl is not None:
            other = next(p for p in panels if p["name"] == pl[0])
            g0 = fold_geometry(P, patch, uv, tris, panel["name"], jobs[0][1], jobs[0][3], side)
            ref = np.array([gp.apply(pl[3], q)[:2] for q in uv[g0["moving"][:1]]])   # the mirror of the turned side
            jobs.append((pl[0], pl[1], pl[2], bool(other.get("flipnormal")), ref))
    out, idx, pos = {}, [], []
    for name, line, lsid, flipped, sd in jobs:
        if isinstance(sd, np.ndarray):                     # the partner: the side holding the mirror of the turned side
            d, ss = gf._dist_to_line(sd, line)
            sd = 1 if ss[0] > 0 else -1
        g = fold_geometry(P, patch, uv, tris, name, line, flipped, sd)
        X3 = P[g["on"]]
        if np.linalg.norm(np.cross(X3 - g["o"], g["t"]), axis=1).max() > CURVED:
            X, out[lsid] = fold_local(P, patch, uv, tris, name, g, line, flipped, degrees)
        else:
            X = rotate(P[g["moving"]], g["o"], g["t"], g["sign"] * math.radians(degrees))
            out[lsid] = 180.0 - math.degrees(g["bend"] + math.radians(degrees))
        P[g["moving"]] = X
        idx.append(g["moving"])
        pos.append(X)
    _put(node, how, np.concatenate(idx), np.concatenate(pos), "Fold Arrangement")
    if set_angle:
        for lsid, a in out.items():
            gf.set_fold(pat, lsid, angle=min(max(a, 0.0), 360.0))
    return out


def fold_angle_now(node, sid):
    """The fold (degrees, 180 flat) of the garment at internal line `sid` as shown."""
    import garment_internal as gi
    pat = gs.pattern_of(node)
    panels, _ = gp.load(pat)
    panel, s = gp.ishape(panels, sid)
    P, how = state3d(node)
    patch, uv, tris = mesh(node)
    g = fold_geometry(P, patch, uv, tris, panel["name"], gi.shape_samples(s), bool(panel.get("flipnormal")))
    return 180.0 - math.degrees(g["bend"])


# ---- Press (MD: Press a seam: Turned and pressed flat)
def press(sew, index, on=True):
    """Press seam `index` (from 1) of Garment Sew: Turned and Pressed (garment_link.PRESS_K times a Turned seam's fold
    spring), one undo step; on=False takes the press back (Turned stays)."""
    with hou.undos.group("Press Seam %d" % index):
        if on:
            sew.parm("turned%d" % index).set(1)
        sew.parm("pressed%d" % index).set(int(bool(on)))
    return index


def seam_at_edge(sew, eid, t=0.5):
    """The seam (index from 1) that sews edge `eid` at fraction t, or None."""
    for i, r in enumerate(gp.seam_rows(sew), 1):
        for e, rng in ((r["a"], r["ra"]), (r["b"], r["rb"])):
            if e == eid and rng[0] - 1e-6 <= t <= rng[1] + 1e-6:
                return i
    return None


# ---- Move with Arrow Keys (3D)
ARROWS = {"left": (-1, 0, 0), "right": (1, 0, 0), "up": (0, 1, 0), "down": (0, -1, 0)}


def arrow_step(key, step):
    """(displacement, key without modifiers) of an arrow key: Left / Right X, Up / Down Y, Ctrl+Up / Down Z (Up toward
    the viewer: +Z), Shift ten times as far; None when it is no arrow key."""
    parts = key.lower().split("+")
    base = parts[-1].replace("arrow", "")                 # Houdini's key strings: UpArrow, Shift+LeftArrow, Ctrl+DownArrow
    if base not in ARROWS:
        return None
    d = np.array(ARROWS[base], dtype=float)
    if "ctrl" in parts and base in ("up", "down"):
        d = np.array((0.0, 0.0, d[1]))
    return d * step * (10.0 if "shift" in parts else 1.0)


def move_by(node, names, d):
    """The panels moved by d: in the running simulation (at rest there), else as the gizmo moves them (Garment Arrange
    and the kept shape)."""
    if gs.session(node) is not None:
        now, how = gs._panels_now(node, names)
        return gs._send(node, how, [(sel, X + d) for sel, X, f in now.values()], "Move with Arrow Keys")
    done = gs.move_panels(node, list(names), np.eye(3), d, np.zeros(3))
    return "arranged" if done["arranged"] or done["kept"] else None


# ---- Symmetrical 3D State
def mirror_x(node):
    """X of the avatar's plane of symmetry: the middle of the body's box (Garment Sim's second input)."""
    geo = node.node("body_triangles").geometry()
    bb = geo.boundingBox()
    return float((bb.minvec()[0] + bb.maxvec()[0]) / 2)


def symmetric_state(node, names):
    """MD's Symmetrical 3D State: each panel's symmetric partner (Linked Editing) takes the panel's 3D shape as shown,
    mirrored in the avatar's plane of symmetry.  -> the partners changed."""
    maps = gs.symmetric_maps(node)
    P, how = state3d(node)
    patch, uv, tris = mesh(node)
    x0 = mirror_x(node)
    idx, pos, done = [], [], []
    for name in names:
        if name not in maps:
            continue
        partner, T = maps[name]
        src, dst = np.flatnonzero(patch == name), np.flatnonzero(patch == partner)
        if not len(src) or not len(dst):
            continue
        a, b, c, d, tx, ty = T                             # the partner's pattern back onto the panel's
        det = a * d - b * c
        Ti = (d / det, -b / det, -c / det, a / det, -(d * tx - b * ty) / det, -(-c * tx + a * ty) / det)
        su, sP, st = _panel_piece(patch, uv, tris, P, name)
        X = surface_at(su, sP, st, np.array([gp.apply(Ti, w) for w in uv[dst]]))
        X[:, 0] = 2 * x0 - X[:, 0]
        idx.append(dst)
        pos.append(X)
        done.append(partner)
    if not done:
        raise ValueError("No symmetric partner|the panels have no symmetric partner (Linked Editing: Symmetric)")
    _put(node, how, np.concatenate(idx), np.concatenate(pos), "Symmetrical 3D State")
    return done


# ---- Smart Arrangement and Superimpose
def _edge_samples(panels, eid, rng, n=17):
    own = gp.edge_owner(panels, eid)
    if own is None:
        return None, None
    panel, shape, run = own
    pts = (shape or panel)["pts"]
    line = gp.curve([pts[i] for i in run])
    import garment_fabric as gf
    sub = gf.sub_line(line, rng[0], rng[1])
    L = np.array(sub)
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))])
    return panel["name"], np.array([gf._at([tuple(q) for q in L], cum, s) for s in np.linspace(0.0, cum[-1], n)])


def seam_partner(node, panel):
    """(my edge samples (n,2), the other panel, its edge samples (n,2), in the order they are sewn) of the first seam
    of `panel` to another panel, or None."""
    sew = gs.sew_of(node)
    pat = gs.pattern_of(node)
    if sew is None or pat is None:
        return None
    panels, _ = gp.load(pat)
    for r in gp.seam_rows(sew):
        pa, A = _edge_samples(panels, r["a"], r["ra"])
        pb, B = _edge_samples(panels, r["b"], r["rb"])
        if pa is None or pb is None or pa == pb:
            continue
        if r["flip"]:
            B = B[::-1]
        if pa == panel:
            return A, pb, B
        if pb == panel:
            return B, pa, A
    return None


def _body_centre(node):
    geo = node.node("body_triangles").geometry()
    return np.array(geo.boundingBox().center(), dtype=float)


def place_at_seam(node, panel, mode="side", offset=None):
    """Smart Arrangement / Superimpose: `panel` placed at its seam to a panel already in 3D.  side (Smart
    Arrangement, Superimpose Side): it carries on the other panel's surface across the seam; over / under: it lies
    on the other panel, `offset` (Garment Sim's Superimpose Offset) outside / inside it (away from / toward the
    body).  -> (the other panel, mode)."""
    sp = seam_partner(node, panel)
    if sp is None:
        raise ValueError("Not sewn|the panel has no seam to another panel")
    mine2, other, oth2 = sp
    P, how = state3d(node)
    patch, uv, tris = mesh(node)
    osel, msel = np.flatnonzero(patch == other), np.flatnonzero(patch == panel)
    if not len(osel) or not len(msel):
        raise ValueError("Not in 3D|%s or %s has no mesh" % (panel, other))
    O3 = P[osel[_nearest(uv[osel], oth2)]]                 # the other side of the seam in 3D
    t3 = O3[-1] - O3[0]
    t3 /= max(np.linalg.norm(t3), 1e-20)
    mid3 = O3.mean(axis=0)
    otri = tris[np.isin(tris, osel).all(axis=1)]
    nrm = _front(P, uv, otri)
    cen = P[otri].mean(axis=1)
    near = np.argsort(np.linalg.norm(cen - mid3, axis=1))[:max(4, len(otri) // 10)]
    n3 = nrm[near].sum(axis=0)
    body = _body_centre(node)
    if n3 @ (mid3 - body) < 0:
        n3 = -n3                                           # away from the body
    n3 -= t3 * (n3 @ t3)
    n3 /= max(np.linalg.norm(n3), 1e-20)
    inside = cen[near].mean(axis=0) - mid3                 # from the seam into the other panel
    out3 = np.cross(n3, t3)
    if out3 @ inside > 0:
        out3 = -out3                                       # across the seam, away from the other panel
    t2 = mine2[-1] - mine2[0]
    t2 /= max(np.linalg.norm(t2), 1e-20)
    mid2 = mine2.mean(axis=0)
    i2 = uv[msel].mean(axis=0) - mid2
    i2 -= t2 * (i2 @ t2)
    i2 /= max(np.linalg.norm(i2), 1e-20)
    h = 1.0 if t2[0] * i2[1] - t2[1] * i2[0] > 0 else -1.0
    tgt = out3 if mode == "side" else -out3
    B2 = np.array([[t2[0], i2[0], 0.0], [t2[1], i2[1], 0.0], [0.0, 0.0, h]])
    B3 = np.c_[t3, tgt, np.cross(t3, tgt)]                 # det 1 as B2's: R turns, never mirrors
    R = B3 @ np.linalg.inv(B2)
    q = np.c_[uv[msel] - mid2, np.zeros(len(msel))]
    X = mid3 + q @ R.T
    if mode in ("over", "under"):
        off = float(node.evalParm("superoffset") if offset is None and node.parm("superoffset") else (0.01 if offset is None else offset))
        sgn = 1.0 if mode == "over" else -1.0
        # onto the other panel: each point keeps its place along the surface and goes `offset` off it
        on_pts = osel
        vn = np.zeros((len(P), 3))
        np.add.at(vn, otri.ravel(), np.repeat(nrm, 3, axis=0))
        vn = vn[on_pts]
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-20)
        flip_ = np.sign(vn @ n3)
        vn *= np.where(flip_ == 0, 1.0, flip_)[:, None]   # the same way as at the seam: away from the body
        j = _nearest(P[on_pts], X)
        base = P[on_pts][j]
        nj = vn[j]
        X = X - nj * ((X - base) * nj).sum(axis=1, keepdims=True) + nj * (sgn * off)
    _put(node, how, msel, X, {"side": "Smart Arrangement", "over": "Superimpose Over", "under": "Superimpose Under"}[mode])
    return other, mode
