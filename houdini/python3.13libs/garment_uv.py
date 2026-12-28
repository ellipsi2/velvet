"""UV layout of the output mesh (ladder stage 5, wave 5A; docs/md_comparison.md rows 852, 854, 855, 857).

MD's UV Editor shows each pattern as a UV island and packs them (UV Packing: spacing, Fidelity, Lock Ratio, rotation,
Advanced Placement), aligns, flips, fits them to 0 - 1, puts them back as the patterns lie (Arrange as Pattern),
selects patterns of the same property or sewn together, exports back and side UVs (2025.0) and saves the wireframe
as an image (UV Snapshot).  Here the islands are the panels of the remeshed garment in pattern space (metres), and an
island's place is a record

    {"tile": k (0: UDIM 1001, 1: 1002, ... ten a row), "offset": [u, v] of its lower left corner in its tile,
     "rot": degrees, "flip": bool (mirrored in u), "scale": uv a metre}

uv = tile corner + offset + scale * (M q - min of M q over the island), M the rotation after the mirror.  Garment
Finish keeps the records of the front faces in its `uvlayout` parameter (json); the back faces take the front's
place one tile row of tiles further (backuv "separate") or the same place ("shared"), the side faces strips in a tile
of their own.

pack(): islands rasterised at the Fidelity resolution (each touched pixel set), dilated by the spacing, placed one by
one (largest first; turned 0 / 90 / 180 / 270 degrees when allowed) at the lowest, then leftmost free place found by
FFT correlation with what is placed; the largest common scale that fits the tiles by bisection (Lock Ratio); with Lock
Ratio off the islands then grow one by one while they fit.  check() measures the result on the exact outlines:
overlapping pairs, the smallest gap between islands, islands outside their tile and the share of each tile covered."""
import json
import math

import numpy as np

UDIM_ROW = 10


def tile_corner(k):
    return np.array([k % UDIM_ROW, k // UDIM_ROW], dtype=float)


def udim(k):
    return 1001 + int(k)


# ==== islands
def islands(flat, faces=None, fpanel=None):
    """{panel: {"pts" (global point numbers), "q" (V,2), "faces" local, "area", "border" (E,2) local}} of the
    remeshed garment (garment_retopo.flatten)."""
    faces = flat["faces"] if faces is None else faces
    fpanel = flat["fpanel"] if fpanel is None else fpanel
    out = {}
    for name in dict.fromkeys(np.asarray(fpanel).tolist()):
        fs = [f for f, p in zip(faces, fpanel) if p == name]
        pts = sorted({v for f in fs for v in f})
        loc = {v: k for k, v in enumerate(pts)}
        lf = [[loc[v] for v in f] for f in fs]
        q = flat["q"][pts]
        area = sum(abs(_poly_area(q[f])) for f in lf)
        es = {}
        for f in lf:
            for k in range(len(f)):
                es[(f[k], f[(k + 1) % len(f)])] = 1
        border = np.array([(a, b) for (a, b) in es if (b, a) not in es], dtype=np.int64).reshape(-1, 2)
        out[name] = {"pts": np.array(pts), "q": q, "faces": lf, "area": area, "border": border}
    return out


def _poly_area(P):
    x, y = P[:, 0], P[:, 1]
    return 0.5 * float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum())


def _M(rot, flip):
    a = math.radians(rot)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    F = np.diag([-1.0, 1.0]) if flip else np.eye(2)
    return R @ F


def transform(q, rec):
    """uv (V,2) of an island's pattern positions by its record."""
    X = np.asarray(q, dtype=float) @ _M(rec.get("rot", 0.0), rec.get("flip", False)).T
    return tile_corner(rec.get("tile", 0)) + np.asarray(rec.get("offset", (0.0, 0.0)), dtype=float) + float(rec["scale"]) * (X - X.min(axis=0))


def transform_pts(q_isl, rec, Q):
    """uv of other pattern positions Q of an island (its lines, its simulation mesh) by its record: the island's own
    points set the corner."""
    M = _M(rec.get("rot", 0.0), rec.get("flip", False))
    lo = (np.asarray(q_isl, dtype=float) @ M.T).min(axis=0)
    X = np.asarray(Q, dtype=float) @ M.T
    return tile_corner(rec.get("tile", 0)) + np.asarray(rec.get("offset", (0.0, 0.0)), dtype=float) + float(rec["scale"]) * (X - lo)


def size_of(q, rec):
    X = np.asarray(q, dtype=float) @ _M(rec.get("rot", 0.0), rec.get("flip", False)).T
    return (X.max(axis=0) - X.min(axis=0)) * float(rec["scale"])


# ==== rasterising
def _edge(p, q, xs, ys):
    """Edge function of p -> q at the pixel centres (> 0 left of it), computed the same way for q -> p (negated
    exactly), and whether its zeros belong to this side (top-left rule: of the two directions exactly one)."""
    flip = (q[0], q[1]) < (p[0], p[1])
    a, b = (q, p) if flip else (p, q)
    E = (b[0] - a[0]) * (ys - a[1]) - (b[1] - a[1]) * (xs - a[0])
    ey, ex = q[1] - p[1], q[0] - p[0]
    incl = ey < 0 or (ey == 0 and ex > 0)
    return (-E if flip else E), incl


def raster_each(T, W, H):
    """For each triangle (pixel coords) the pixels whose centres it covers: (k, rows, cols, barycentric (M,3)).  A
    pixel centre on an edge shared by two triangles goes to exactly one of them (top-left rule)."""
    for k in range(len(T)):
        a, b, c = (np.asarray(v, dtype=float) for v in T[k])
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-14:
            continue
        order = (0, 1, 2) if area > 0 else (0, 2, 1)
        V = [a, b, c]
        A, B, C = V[order[0]], V[order[1]], V[order[2]]
        x0, x1 = int(max(math.floor(min(a[0], b[0], c[0]) - 0.5), 0)), int(min(math.ceil(max(a[0], b[0], c[0]) - 0.5), W - 1))
        y0, y1 = int(max(math.floor(min(a[1], b[1], c[1]) - 0.5), 0)), int(min(math.ceil(max(a[1], b[1], c[1]) - 0.5), H - 1))
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        e0, i0 = _edge(B, C, xs, ys)                       # opposite A
        e1, i1 = _edge(C, A, xs, ys)
        e2, i2 = _edge(A, B, xs, ys)
        m = ((e0 > 0) | ((e0 == 0) & i0)) & ((e1 > 0) | ((e1 == 0) & i1)) & ((e2 > 0) | ((e2 == 0) & i2))
        if not m.any():
            continue
        r, cc = np.nonzero(m)
        tot = abs(area)
        w = np.zeros((len(r), 3))
        w[:, order[0]], w[:, order[1]], w[:, order[2]] = e0[m] / tot, e1[m] / tot, e2[m] / tot
        yield k, r + y0, cc + x0, w


def raster_tris(T, W, H):
    """Triangles T (K,3,2) in pixel units (x right, y along rows) -> (face (H,W) int, -1 none; barycentric (H,W,3))."""
    fid = -np.ones((H, W), dtype=np.int64)
    bar = np.zeros((H, W, 3), dtype=np.float32)
    for k, r, c, w in raster_each(T, W, H):
        fid[r, c] = k
        bar[r, c] = w
    return fid, bar


def fan(faces):
    """(triangle corner lists, face of each triangle) of polygons as fans."""
    tris, owner = [], []
    for i, f in enumerate(faces):
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1])); owner.append(i)
    return np.array(tris, dtype=np.int64).reshape(-1, 3), np.array(owner, dtype=np.int64)


def dilate(mask, r):
    """Square dilation of a bool mask by r pixels."""
    if r <= 0:
        return mask
    m = mask
    for axis in (0, 1):
        out = m.copy()
        for d in range(1, r + 1):
            sh = np.zeros_like(m)
            if axis == 0:
                sh[d:] = m[:-d]; out |= sh
                sh = np.zeros_like(m); sh[:-d] = m[d:]; out |= sh
            else:
                sh[:, d:] = m[:, :-d]; out |= sh
                sh = np.zeros_like(m); sh[:, :-d] = m[:, d:]; out |= sh
        m = out
    return m


def fill_outline(A, B, w, h):
    """Even-odd fill of the closed outline made of segments A -> B (pixel units): pixel centres inside, (h, w) bool."""
    ys = np.arange(h) + 0.5
    y0, y1 = A[:, 1], B[:, 1]
    lo, hi = np.minimum(y0, y1), np.maximum(y0, y1)
    par = np.zeros((h, w + 1), dtype=np.uint8)
    for e in np.flatnonzero(hi > lo):
        r = np.flatnonzero((ys >= lo[e]) & (ys < hi[e]))
        if not len(r):
            continue
        t = (ys[r] - y0[e]) / (y1[e] - y0[e])
        x = A[e, 0] + t * (B[e, 0] - A[e, 0])
        c = np.clip(np.ceil(x - 0.5), 0, w).astype(np.int64)
        np.add.at(par, (r, c), 1)
    return (np.cumsum(par, axis=1)[:, :w] % 2).astype(bool)


def island_mask(isl, scale, rot, flip, R):
    """The island rasterised at R pixels a uv unit: pixel centres inside its outline, grown by one pixel (so every
    pixel the island touches is set), the island's lower left corner at pixel (1, 1) of the mask."""
    X = isl["q"] @ _M(rot, flip).T
    X = (X - X.min(axis=0)) * scale * R + 1
    w, h = int(math.ceil(X[:, 0].max())) + 2, int(math.ceil(X[:, 1].max())) + 2
    b = isl["border"]
    return dilate(fill_outline(X[b[:, 0]], X[b[:, 1]], w, h), 1)


def _spectrum(occ):
    R1, R0 = occ.shape
    s = (2 * R1, 2 * R0)
    return np.fft.rfft2(occ.astype(np.float64), s), s


def _place(occ, m, spec=None):
    """The lowest, then leftmost (row, column) where mask m lies on no set pixel of occ, None."""
    R1, R0 = occ.shape
    kh, kw = m.shape
    if kh > R1 or kw > R0:
        return None
    F, s = spec or _spectrum(occ)
    K = np.fft.rfft2(m.astype(np.float64), s)
    corr = np.fft.irfft2(F * np.conj(K), s)[:R1 - kh + 1, :R0 - kw + 1]
    ys, xs = np.nonzero(corr < 0.5)
    if not len(ys):
        return None
    k = np.lexsort((xs, ys + kh))[0]
    return int(ys[k]), int(xs[k])


def _blank(R, margin):
    occ = np.zeros((R, R), dtype=bool)
    if margin > 0:
        occ[:margin] = occ[-margin:] = True
        occ[:, :margin] = occ[:, -margin:] = True
    return occ


def _try(isls, names, scale, tiles, R, pad, rotate, margin, scales=None, fixed=None):
    """Records placing every island at `scale` (times its own factor), None when one does not fit.  fixed: records
    of islands already placed (Lock Remesh / pinned islands) that stay."""
    occ = [_blank(R, margin) for _ in range(tiles)]
    out = {}
    for n, rec in (fixed or {}).items():
        m = island_mask(isls[n], rec["scale"], rec.get("rot", 0.0), rec.get("flip", False), R)
        t = rec.get("tile", 0)
        if t >= tiles:
            continue
        y, x = int(round(rec["offset"][1] * R)) - 1, int(round(rec["offset"][0] * R)) - 1
        _stamp(occ[t], dilate(np.pad(m, pad), pad), y - pad, x - pad)
        out[n] = dict(rec)
    for name in names:
        if name in out:
            continue
        s = scale * (scales or {}).get(name, 1.0)
        best = None
        specs = {}
        for rot in ((0.0, 90.0, 180.0, 270.0) if rotate else (0.0,)):
            m = island_mask(isls[name], s, rot, False, R)
            for t in range(tiles):
                if t not in specs:
                    specs[t] = _spectrum(occ[t])
                got = _place(occ[t], m, specs[t])
                if got is None:
                    continue
                key = (t, got[0] + m.shape[0], got[1] + m.shape[1])
                if best is None or key < best[0]:
                    best = (key, rot, t, got[0], got[1], m)
                break
        if best is None:
            return None
        _, rot, t, y, x, m = best
        _stamp(occ[t], dilate(np.pad(m, pad), pad), y - pad, x - pad)
        out[name] = {"tile": t, "offset": [(x + 1) / float(R), (y + 1) / float(R)], "rot": rot, "flip": False, "scale": s}
    return out


def _stamp(occ, m, y, x):
    """occ |= m put at (y, x), clipped to occ."""
    H, W = occ.shape
    y0, x0 = max(y, 0), max(x, 0)
    y1, x1 = min(y + m.shape[0], H), min(x + m.shape[1], W)
    if y1 > y0 and x1 > x0:
        occ[y0:y1, x0:x1] |= m[y0 - y:y1 - y, x0 - x:x1 - x]


def pack(isls, padding=0.008, tiles=1, rotate=True, lock_ratio=True, fidelity=256, names=None, fixed=None):
    """Records placing the islands in `tiles` UDIM tiles from 1001 (a row of ten), `padding` uv between islands and
    half of it to the tile border; the scale the largest found (bisection) that fits, the same for all islands with
    Lock Ratio, each island grown on its own after that without.  fixed: records kept as they are.
    -> {panel: record}."""
    names = [n for n in (names or isls) if n not in (fixed or {})]
    names.sort(key=lambda n: -isls[n]["area"])
    R = int(fidelity)
    pad = int(math.ceil(padding * R))
    margin = int(math.ceil(padding * R / 2))
    total = sum(isls[n]["area"] for n in names) or 1e-12
    free = tiles - sum(isls[n]["area"] * r["scale"] ** 2 for n, r in (fixed or {}).items())
    hi = math.sqrt(max(free, 1e-6) / total)
    lo = hi * 0.25
    while _try(isls, names, lo, tiles, R, pad, rotate, margin, fixed=fixed) is None:
        lo *= 0.5
        if lo < hi * 1e-4:
            raise ValueError("UV packing: the islands do not fit the tiles")
    for _ in range(10):
        mid = (lo + hi) / 2
        if _try(isls, names, mid, tiles, R, pad, rotate, margin, fixed=fixed) is None:
            hi = mid
        else:
            lo = mid
    best = _try(isls, names, lo, tiles, R, pad, rotate, margin, fixed=fixed)
    if not lock_ratio:                                     # each island grows while all still fit
        scales = {n: 1.0 for n in names}
        for n in names:
            for g in (1.6, 1.3, 1.12, 1.05):
                trial = dict(scales, **{n: scales[n] * g})
                got = _try(isls, names, lo, tiles, R, pad, rotate, margin, trial, fixed)
                if got is not None:
                    scales, best = trial, got
                    break
    return best


# ==== checks on the exact outlines
def _segments(isl, rec):
    uv = transform(isl["q"], rec)
    return uv[isl["border"][:, 0]], uv[isl["border"][:, 1]], uv


def _seg_dist(A0, A1, B0, B1):
    """Smallest distance between two sets of segments (0 when any cross)."""
    best = np.inf
    for s in range(0, len(A0), 256):
        a0, a1 = A0[s:s + 256, None], A1[s:s + 256, None]
        b0, b1 = B0[None], B1[None]
        d1 = _pt_seg(a0, b0, b1); d2 = _pt_seg(a1, b0, b1); d3 = _pt_seg(b0, a0, a1); d4 = _pt_seg(b1, a0, a1)
        d = np.minimum(np.minimum(d1, d2), np.minimum(d3, d4))
        cr = _cross_seg(a0, a1, b0, b1)
        d = np.where(cr, 0.0, d)
        best = min(best, float(d.min()))
    return best


def _pt_seg(p, a, b):
    d = b - a
    t = np.clip(((p - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-30), 0, 1)
    return np.linalg.norm(a + d * t[..., None] - p, axis=-1)


def _cross_seg(a0, a1, b0, b1):
    def o(p, q, r):
        return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
    return (np.sign(o(a0, a1, b0)) * np.sign(o(a0, a1, b1)) < 0) & (np.sign(o(b0, b1, a0)) * np.sign(o(b0, b1, a1)) < 0)


def _inside_faces(p, uv, faces):
    for f in faces:
        P = uv[f]
        x, y = P[:, 0], P[:, 1]
        xn, yn = np.roll(x, -1), np.roll(y, -1)
        c = ((y > p[1]) != (yn > p[1])) & (p[0] < x + (p[1] - y) * (xn - x) / np.where(yn - y == 0, 1e-30, yn - y))
        if c.sum() % 2 == 1:
            return True
    return False


def check(isls, layout):
    """{"overlaps": [(a, b)], "min_gap": uv, "outside": [panel], "coverage": {tile: share of the tile},
    "area": {tile: uv area}}."""
    segs = {n: _segments(isls[n], layout[n]) for n in isls if n in layout}
    names = list(segs)
    overlaps, gap, outside = [], np.inf, []
    cover = {}
    for n in names:
        t = layout[n].get("tile", 0)
        uv = segs[n][2]
        c0 = tile_corner(t)
        if (uv < c0 - 1e-9).any() or (uv > c0 + 1 + 1e-9).any():
            outside.append(n)
        cover[udim(t)] = cover.get(udim(t), 0.0) + isls[n]["area"] * layout[n]["scale"] ** 2
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if layout[a].get("tile", 0) != layout[b].get("tile", 0):
                continue
            d = _seg_dist(segs[a][0], segs[a][1], segs[b][0], segs[b][1])
            inside = _inside_faces(segs[b][2][isls[b]["border"][0, 0]], segs[a][2], isls[a]["faces"]) or \
                _inside_faces(segs[a][2][isls[a]["border"][0, 0]], segs[b][2], isls[b]["faces"])
            if d <= 0 or inside:
                overlaps.append((a, b))
            gap = min(gap, d)
    return {"overlaps": overlaps, "min_gap": gap, "outside": outside, "coverage": cover}


def overlap_share(uv_faces, res=1024):
    """Share of the covered texels that two or more faces cover (UV overlap), per UDIM tile: faces as uv arrays."""
    out = {}
    by_tile = {}
    for P in uv_faces:
        t = tuple(np.floor(np.asarray(P).mean(axis=0)).astype(int))
        by_tile.setdefault(t, []).append(np.asarray(P) - np.array(t))
    for t, fs in by_tile.items():
        tris = [np.array([P[0], P[k], P[k + 1]]) * res for P in fs for k in range(1, len(P) - 1)]
        cnt = np.zeros((res, res), dtype=np.int32)
        for k, r, c, w in raster_each(np.array(tris), res, res):
            cnt[r, c] += 1
        covered = (cnt > 0).sum()
        out[udim(t[0] + UDIM_ROW * t[1])] = float((cnt > 1).sum()) / max(covered, 1)
    return out


# ==== edits of the records (MD: UV Editor > Edit UV)
def bbox(isls, layout, names):
    pts = np.vstack([transform(isls[n]["q"], layout[n]) for n in names])
    return pts.min(axis=0), pts.max(axis=0)


def move(layout, names, du, dv):
    for n in names:
        layout[n]["offset"] = [layout[n]["offset"][0] + float(du), layout[n]["offset"][1] + float(dv)]
    return layout


def _keep_corner(isls, layout, n, fn):
    lo0, hi0 = bbox(isls, layout, [n])
    c0 = (lo0 + hi0) / 2
    fn(layout[n])
    lo1, hi1 = bbox(isls, layout, [n])
    c1 = (lo1 + hi1) / 2
    layout[n]["offset"] = list(np.asarray(layout[n]["offset"]) + (c0 - c1))


def rotate(isls, layout, names, degrees):
    """Turn each island about its own centre."""
    for n in names:
        _keep_corner(isls, layout, n, lambda r: r.__setitem__("rot", (r.get("rot", 0.0) + float(degrees)) % 360.0))
    return layout


def flip(isls, layout, names, axis="h"):
    """Mirror each island in place: h across u, v across v (a mirror and half a turn)."""
    for n in names:
        def fn(r):
            r["flip"] = not r.get("flip", False)
            if axis == "v":
                r["rot"] = (r.get("rot", 0.0) + 180.0) % 360.0
        _keep_corner(isls, layout, n, fn)
    return layout


def align(isls, layout, names, how):
    """Align the islands' boxes: left, right, top, bottom, hcenter, vcenter (to the selection's box)."""
    lo, hi = bbox(isls, layout, names)
    for n in names:
        l, h = bbox(isls, layout, [n])
        d = {"left": (lo[0] - l[0], 0.0), "right": (hi[0] - h[0], 0.0), "bottom": (0.0, lo[1] - l[1]), "top": (0.0, hi[1] - h[1]),
             "hcenter": ((lo[0] + hi[0]) / 2 - (l[0] + h[0]) / 2, 0.0), "vcenter": (0.0, (lo[1] + hi[1]) / 2 - (l[1] + h[1]) / 2)}.get(how)
        if d is None:
            raise ValueError("align: left, right, top, bottom, hcenter or vcenter")
        move(layout, [n], *d)
    return layout


def fit01(isls, layout, names, padding=0.0):
    """Scale the islands (as one group, keeping their arrangement and ratio) to fit their tile's 0 - 1."""
    lo, hi = bbox(isls, layout, names)
    t = layout[names[0]].get("tile", 0)
    c0 = tile_corner(t)
    size = (hi - lo).max()
    f = (1.0 - 2 * padding) / max(size, 1e-12)
    for n in names:
        l, _ = bbox(isls, layout, [n])
        r = layout[n]
        r["scale"] = r["scale"] * f
        r["tile"] = t
        r["offset"] = list((l - lo) * f + padding)
    return layout


def arrange_as_pattern(isls, names=None, padding=0.01):
    """MD: Arrange as Pattern: the islands where the panels lie in the 2D pattern, together scaled into 0 - 1."""
    names = list(names or isls)
    lo = np.min([isls[n]["q"].min(axis=0) for n in names], axis=0)
    hi = np.max([isls[n]["q"].max(axis=0) for n in names], axis=0)
    s = (1.0 - 2 * padding) / max((hi - lo).max(), 1e-12)
    return {n: {"tile": 0, "offset": list((isls[n]["q"].min(axis=0) - lo) * s + padding), "rot": 0.0, "flip": False, "scale": s} for n in names}


def select_same(panel_fabric, panel, key="fabric"):
    """MD: Select All with Same Property (in the UV Editor): the panels of the same fabric."""
    v = panel_fabric.get(panel)
    return sorted(n for n, f in panel_fabric.items() if f == v)


def select_sewn(seam_panels, panel):
    """MD: Select All Sewn Patterns: the panel and every panel sewn to it (through any chain of seams)."""
    seen, todo = {panel}, [panel]
    while todo:
        p = todo.pop()
        for a, b in seam_panels:
            for x, y in ((a, b), (b, a)):
                if x == p and y not in seen:
                    seen.add(y); todo.append(y)
    return sorted(seen)


# ==== UV Snapshot
def snapshot(uv_faces, path, res=(2048, 2048), tiles=((0, 0), (0, 0)), color=(0.0, 0.0, 0.0), alpha=1.0, background=None,
             antialias=True, width=1.0):
    """The wireframe of uv faces (list of (K,2) arrays) as an image over the tiles from tiles[0] to tiles[1] (tile
    columns and rows, inclusive), res pixels a tile: line colour, width (pixels), anti-aliased edges, background
    None (transparent) or an RGB(A) colour.  PNG or JPEG by the extension.  -> (path, image array)."""
    import garment_image
    (u0, v0), (u1, v1) = tiles
    nu, nv = u1 - u0 + 1, v1 - v0 + 1
    W, H = int(res[0]) * nu, int(res[1]) * nv
    cov = np.zeros((H, W), dtype=np.float32)
    seen = set()
    hw = float(width) / 2.0
    for P in uv_faces:
        for k in range(len(P)):
            a, b = P[k], P[(k + 1) % len(P)]
            key = (round(a[0], 7), round(a[1], 7), round(b[0], 7), round(b[1], 7))
            if key in seen or key[2:] + key[:2] in seen:
                continue
            seen.add(key)
            ax, ay = (a[0] - u0) * res[0], (v1 + 1 - a[1]) * res[1]
            bx, by = (b[0] - u0) * res[0], (v1 + 1 - b[1]) * res[1]
            x0, x1 = int(max(math.floor(min(ax, bx) - hw - 1), 0)), int(min(math.ceil(max(ax, bx) + hw + 1), W - 1))
            y0, y1 = int(max(math.floor(min(ay, by) - hw - 1), 0)), int(min(math.ceil(max(ay, by) + hw + 1), H - 1))
            if x1 < x0 or y1 < y0:
                continue
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = _pt_seg(np.stack([xs, ys], -1), np.array([ax, ay]), np.array([bx, by]))
            c = np.clip(hw + 0.5 - d, 0.0, 1.0) if antialias else (d <= max(hw, 0.5)).astype(np.float32)
            sub = cov[y0:y1 + 1, x0:x1 + 1]
            np.maximum(sub, c, out=sub)
    a = cov * float(alpha)
    rgb = np.broadcast_to(np.asarray(color, dtype=np.float32)[:3], (H, W, 3))
    if background is None:
        img = np.concatenate([np.ones((H, W, 3), dtype=np.float32) * rgb, a[:, :, None]], axis=2)
        if path.lower().endswith((".jpg", ".jpeg")):                  # JPEG has no alpha: over white
            img = img[:, :, :3] * a[:, :, None] + (1 - a[:, :, None])
    else:
        bg = np.asarray(background, dtype=np.float32)
        bgc = bg[:3]
        img = rgb * a[:, :, None] + bgc * (1 - a[:, :, None])
        if len(bg) == 4 and not path.lower().endswith((".jpg", ".jpeg")):
            img = np.concatenate([img, np.maximum(a, bg[3])[:, :, None]], axis=2)
    garment_image.write(path, img)
    return path, img
