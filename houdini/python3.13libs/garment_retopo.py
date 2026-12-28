"""Output meshes of a draped garment (ladder stage 5, wave 5A; docs/md_comparison.md rows 427, 497, 505, 605, 818 - 823).

MD turns the simulated garment into the mesh it exports: Triangle (its simulation mesh), Quad Grid (2024.0: quads on
a grid along the 2D pattern's axes) and Quad Optimized (quads that follow the pattern outline, Remeshing to
Retopology with a polygon count), and gives the patterns a thickness (Add Pattern Thickness: front, back and side
faces, Curved Side Geometry).  Here, from Garment Sim's output (the panels unwelded, each point with its pattern
position `pattern` and panel `patch`, seams as ordered point groups):

  remesh(src, mode, size, target)  per panel, in pattern space, then put on the draped surface: each new point lies in
      one triangle of the panel in pattern space and takes that triangle's barycentric 3D position.
        triangle   the simulation triangles
        quadgrid   the panel cut by the lines x = k size, y = k size of pattern space (its grainline turned when
                   grid="grain"): whole cells are quads, cells at the outline polygons split into quads and triangles
        quadopt    the outline resampled (seams with the same count on both sides), the inside triangulated (Houdini's
                   Triangulate 2D: constrained Delaunay, refined to an edge length, at least 25 degrees), the
                   triangles paired into quads, then one Catmull-Clark style split: every face becomes quads; the
                   edge length is chosen so the quad count comes near `target`
      Seams stay matched (MD: ghost points on the sewing's other side): each point on a sewn stretch has a place
      along that stretch (segment index + fraction of the seam's ordered points); every place of one side is put on
      the other (Quad Grid: the grid crossings of each side), so both sides have points at the same places.
  weld(mesh, src)  the points of both sides of every seam at one place become one point (a union of all seams; the
      garment becomes one surface whose border is its hems, neckline and cuffs).
  thicken(...)     front faces moved along the point normals, back faces (wound the other way) and side faces along
      the border: both / front / back, the side's profile an ellipse arc of side_subdiv rows bulging by curvature x
      the thickness (0.5: a half circle, MD's limit of 50 %).  manifold() checks the result is closed and outward.
Faces are wound counter-clockwise in pattern space (the front of the pattern, as garment_trim.front_normals; Flip
Normal panels the other way), so their normals are the pattern's front."""
import math

import numpy as np
import hou

EPS = 1e-12
SNAP = 1e-7                                            # m: a pattern position this near a grid line is on it
GHOST_TOL = 1e-4                                       # places along a seam (segments) closer than this are one place
MODES = ("triangle", "quadgrid", "quadopt")


# ==== the draped garment as arrays
def source(geo):
    """{"P", "q", "patch", "tris", "seams": [(seam, points a, points b)], "extra", "flipped"} of Garment Sim's output
    geometry (inactive seams left out)."""
    import garment_trim, garment_fabric
    P, q, patch, tris = garment_trim.mesh_arrays(geo)
    extra = garment_fabric.extra_of_geo(geo)
    inactive = list(geo.attribValue("seaminactive")) if geo.findGlobalAttrib("seaminactive") is not None else []
    seams = []
    for i in range(geo.attribValue("numseams") if geo.findGlobalAttrib("numseams") is not None else 0):
        ga, gb = ("seam%d_%s" % (i, s) for s in "ab")
        if geo.findGlobalAttrib(ga) is None or geo.findGlobalAttrib(gb) is None or (i < len(inactive) and inactive[i]):
            continue
        a, b = geo.findPointGroup(geo.attribValue(ga)), geo.findPointGroup(geo.attribValue(gb))
        if a is None or b is None:
            continue
        la, lb = [p.number() for p in a.points()], [p.number() for p in b.points()]
        if len(la) == len(lb) and len(la) >= 2:
            seams.append((i, np.array(la), np.array(lb)))
    flipped = {n for n, e in (extra.get("panels") or {}).items() if e.get("flip")}
    fabric = np.array(geo.pointStringAttribValues("fabric")) if geo.findPointAttrib("fabric") is not None else np.full(len(P), "Default_Fabric")
    return {"P": P, "q": q, "patch": patch, "tris": tris, "seams": seams, "extra": extra, "flipped": flipped, "fabric": fabric}


def _area2(a, b, c):
    return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (c[..., 0] - a[..., 0]) * (b[..., 1] - a[..., 1])


def panels_of(src):
    """{panel: {"idx": global point numbers, "q", "P", "tris" (local, counter-clockwise in pattern space)}}."""
    out = {}
    for name in dict.fromkeys(src["patch"].tolist()):
        idx = np.flatnonzero(src["patch"] == name)
        loc = -np.ones(len(src["P"]), dtype=np.int64)
        loc[idx] = np.arange(len(idx))
        t = src["tris"][(src["patch"][src["tris"][:, 0]] == name)]
        t = loc[t]
        q = src["q"][idx]
        neg = _area2(q[t[:, 0]], q[t[:, 1]], q[t[:, 2]]) < 0
        t[neg] = t[neg][:, [0, 2, 1]]
        out[name] = {"idx": idx, "q": q, "P": src["P"][idx], "tris": t}
    return out


def boundary_loops(tris):
    """Boundary loops of a counter-clockwise triangle set: lists of local points, the inside on the left."""
    nxt = {}
    edges = set()
    for t in tris:
        for k in range(3):
            edges.add((int(t[k]), int(t[(k + 1) % 3])))
    for a, b in edges:
        if (b, a) not in edges:
            nxt.setdefault(a, []).append(b)
    loops, used = [], set()
    for a in list(nxt):
        for b0 in nxt[a]:
            if (a, b0) in used:
                continue
            loop, cur, b = [a], a, b0
            used.add((a, b))
            while b != a and len(loop) < 100000:
                loop.append(b)
                cands = [c for c in nxt.get(b, []) if (b, c) not in used]
                if not cands:
                    break
                used.add((b, cands[0]))
                cur, b = b, cands[0]
            loops.append(loop)
    return loops


# ==== point location in pattern space
def locate(q_tri, Q, chunk=4096):
    """For points Q (M,2): (triangle index, barycentric (M,3)) of the triangle (T,3,2) containing each, else the
    nearest (barycentric held to the triangle)."""
    A, B, C = q_tri[:, 0], q_tri[:, 1], q_tri[:, 2]
    v0, v1 = B - A, C - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-30, 1e-30, den)
    ti = np.zeros(len(Q), dtype=np.int64)
    bw = np.zeros((len(Q), 3))
    for s in range(0, len(Q), chunk):
        X = Q[s:s + chunk]
        v2 = X[:, None, :] - A[None]
        d20, d21 = (v2 * v0[None]).sum(2), (v2 * v1[None]).sum(2)
        v = (d11[None] * d20 - d01[None] * d21) / den[None]
        w = (d00[None] * d21 - d01[None] * d20) / den[None]
        u = 1.0 - v - w
        score = np.minimum(np.minimum(u, v), w)                # >= 0 inside
        best = np.argmax(score, axis=1)
        r = np.arange(len(X))
        bu, bv, bwv = u[r, best], v[r, best], w[r, best]
        out = score[r, best] < -1e-9
        if out.any():                                       # outside every triangle: the nearest one, its barycentric held
            ub = np.clip(np.stack([bu, bv, bwv], 1), 0, None)
            for j in np.flatnonzero(out):
                x = X[j]
                cand = _nearest_tri(q_tri, x)
                best[j] = cand[0]
                ub[j] = cand[1]
            ub /= ub.sum(1, keepdims=True)
            bu, bv, bwv = ub[:, 0], ub[:, 1], ub[:, 2]
        ti[s:s + chunk] = best
        bw[s:s + chunk] = np.stack([bu, bv, bwv], 1)
    return ti, bw


def _seg_closest(P, A, B):
    d = B - A
    t = np.clip(((P - A) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-30), 0, 1)
    return A + d * t[..., None], t


def _nearest_tri(q_tri, x):
    best = (1e30, 0, None)
    for k in range(3):
        a, b = q_tri[:, k], q_tri[:, (k + 1) % 3]
        c, t = _seg_closest(x[None], a, b)
        dist = np.linalg.norm(c - x, axis=1)
        j = int(np.argmin(dist))
        if dist[j] < best[0]:
            w = np.zeros(3)
            w[k], w[(k + 1) % 3] = 1 - t[j], t[j]
            best = (dist[j], j, w)
    return best[1], best[2]


def project(pan, Q):
    """3D positions of pattern positions Q (M,2) of a panel on its draped surface."""
    T = pan["tris"]
    ti, bw = locate(pan["q"][T], np.asarray(Q, dtype=float))
    return (pan["P"][T[ti]] * bw[:, :, None]).sum(1)


# ==== seams: places along a sewn stretch
def _seam_sides(src, pans):
    """[(seam, panel a, local points a, panel b, local points b)] of the seams."""
    out = []
    loc = {}
    for name, pan in pans.items():
        for k, g in enumerate(pan["idx"]):
            loc[int(g)] = (name, k)
    for i, la, lb in src["seams"]:
        pa, pb = loc[int(la[0])][0], loc[int(lb[0])][0]
        out.append((i, pa, np.array([loc[int(g)][1] for g in la]), pb, np.array([loc[int(g)][1] for g in lb])))
    return out


def polyline_params(Q, line, tol=1e-6):
    """Place (segment index + fraction) along polyline line (K,2) of each point of Q (M,2) within tol of it, else nan."""
    Q = np.asarray(Q, dtype=float)
    A, B = line[:-1], line[1:]
    c, t = _seg_closest(Q[:, None, :], A[None], B[None])
    d = np.linalg.norm(c - Q[:, None, :], axis=2)
    k = np.argmin(d, axis=1)
    r = np.arange(len(Q))
    s = k + t[r, k]
    s[d[r, k] > tol] = np.nan
    return s


def at_param(line, s):
    s = np.asarray(s, dtype=float)
    k = np.clip(np.floor(s).astype(np.int64), 0, len(line) - 2)
    t = (s - k)[..., None]
    return line[k] * (1 - t) + line[k + 1] * t


# ==== Quad Grid
def _clip(poly, flags, axis, value, keep_above):
    """Sutherland-Hodgman of one polygon against x (axis 0) or y >= / <= value.  poly: list of (x, y, keep),
    flags[i]: the edge poly[i] -> poly[i+1] lies on the panel's outline."""
    out, oflags = [], []
    n = len(poly)
    if n == 0:
        return out, oflags
    # points within SNAP of the line are put on it (pattern positions are float32: an outline on a grid line lies a
    # few nanometres off it, which would leave slivers and lose its points)
    snapped = []
    for p in poly:
        if abs(p[axis] - value) < SNAP and p[axis] != value:
            p = list(p)
            p[axis] = value
            p = tuple(p)
        snapped.append(p)
    poly = snapped

    def inside(p):
        return (p[axis] >= value - EPS) if keep_above else (p[axis] <= value + EPS)
    in_flag = []                                          # the flag of the edge that ends at each output point
    for i in range(n):
        cur, nxt, f = poly[i], poly[(i + 1) % n], flags[i]
        ci, ni = inside(cur), inside(nxt)
        if ci and ni:
            out.append(nxt); in_flag.append(f)
        elif ci and not ni:
            t = (value - cur[axis]) / (nxt[axis] - cur[axis])
            p = [cur[0] + t * (nxt[0] - cur[0]), cur[1] + t * (nxt[1] - cur[1]), bool(f)]
            p[axis] = value
            out.append(tuple(p)); in_flag.append(f)
        elif not ci and ni:
            t = (value - cur[axis]) / (nxt[axis] - cur[axis])
            p = [cur[0] + t * (nxt[0] - cur[0]), cur[1] + t * (nxt[1] - cur[1]), bool(f)]
            p[axis] = value
            out.append(tuple(p)); in_flag.append(False)     # reached along the clip line
            out.append(nxt); in_flag.append(f)
    m = len(out)
    oflags = [in_flag[(i + 1) % m] for i in range(m)] if m else []
    return out, oflags


def _ear_tris(poly2):
    """Ear clipping of a simple counter-clockwise polygon (K,2) -> triangles of its indices."""
    idx = list(range(len(poly2)))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        made = False
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            pa, pb, pc = poly2[a], poly2[b], poly2[c]
            if _area2(pa, pb, pc) <= 1e-18:
                continue
            ok = True
            for o in idx:
                if o in (a, b, c):
                    continue
                po = poly2[o]
                if _area2(pa, pb, po) >= -1e-18 and _area2(pb, pc, po) >= -1e-18 and _area2(pc, pa, po) >= -1e-18:
                    ok = False
                    break
            if ok:
                tris.append((a, b, c))
                idx.pop(k)
                made = True
                break
        if not made:                                       # degenerate: fan the rest
            break
    for k in range(1, len(idx) - 1):
        tris.append((idx[0], idx[k], idx[k + 1]))
    return tris


def _quad_quality(Q4):
    """Largest corner deviation from 90 degrees of a quad (4,2), inf when it is not convex."""
    worst = 0.0
    sgn = None
    for k in range(4):
        a, b, c = Q4[k - 1], Q4[k], Q4[(k + 1) % 4]
        cr = _area2(a, b, c)
        if cr <= 1e-20:
            return float("inf")
        u, v = a - b, c - b
        ang = math.degrees(math.acos(max(-1.0, min(1.0, float(u @ v) / max(np.linalg.norm(u) * np.linalg.norm(v), 1e-30)))))
        worst = max(worst, abs(ang - 90.0))
    return worst


def pair_quads(Q, tris, max_dev=60.0):
    """Greedy pairing of counter-clockwise triangles (T,3) on points Q (N,2) into quads across their shared edges,
    best (most rectangular) first.  -> list of faces (3 or 4 points, counter-clockwise)."""
    edge = {}
    for t, tri in enumerate(tris):
        for k in range(3):
            a, b = int(tri[k]), int(tri[(k + 1) % 3])
            edge[(a, b)] = (t, k)
    cands = []
    for (a, b), (t, k) in edge.items():
        if (b, a) in edge and a < b:
            u, kk = edge[(b, a)]
            c = int(tris[t][(k + 2) % 3]); d = int(tris[u][(kk + 2) % 3])
            quad = [a, d, b, c]                            # t = (a, b, c), u = (b, a, d): a d b c counter-clockwise
            qq = _quad_quality(Q[quad])
            if qq <= max_dev:
                cands.append((qq, t, u, quad))
    cands.sort(key=lambda x: x[0])
    used = np.zeros(len(tris), dtype=bool)
    faces = []
    for qq, t, u, quad in cands:
        if used[t] or used[u]:
            continue
        used[t] = used[u] = True
        faces.append(quad)
    faces += [list(map(int, tris[t])) for t in np.flatnonzero(~used)]
    return faces


def _grid_frame(pan, grid_angle):
    a = math.radians(grid_angle)
    R = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])   # pattern -> grid axes
    return R


def quad_grid(pans, sides, size, grid_angles=None):
    """Quad Grid of every panel.  -> {panel: {"q" (V,2), "faces": [[v]]}}."""
    grid_angles = grid_angles or {}
    # ghost places: for each seam side, the grid crossings of the other side (as places along the seam)
    ghosts = {name: {} for name in pans}                  # panel -> {(local a, local b): [t along that edge]}

    def crossings(name, line):
        R = _grid_frame(pans[name], grid_angles.get(name, 0.0))
        L = line @ R.T
        out = []
        for k in range(len(L) - 1):
            a, b = L[k], L[k + 1]
            for ax in (0, 1):
                lo, hi = sorted((a[ax], b[ax]))
                for g in range(int(math.ceil(lo / size - 1e-9)), int(math.floor(hi / size + 1e-9)) + 1):
                    v = g * size
                    if abs(b[ax] - a[ax]) < 1e-15:
                        continue
                    t = (v - a[ax]) / (b[ax] - a[ax])
                    if SNAP < t < 1 - SNAP:
                        out.append(k + t)
        return np.array(sorted(out))
    for i, pa, la, pb, lb in sides:
        ca, cb = crossings(pa, pans[pa]["q"][la]), crossings(pb, pans[pb]["q"][lb])
        for name, lv, own, other in ((pa, la, ca, cb), (pb, lb, cb, ca)):
            for s in other:
                if len(own) and np.min(np.abs(own - s)) < GHOST_TOL:
                    continue
                k = min(int(math.floor(s)), len(lv) - 2)
                t = s - k
                if t < GHOST_TOL or t > 1 - GHOST_TOL:          # at a point the side has already
                    continue
                ghosts[name].setdefault((int(lv[k]), int(lv[k + 1])), []).append(t)
    out = {}
    for name, pan in pans.items():
        R = _grid_frame(pan, grid_angles.get(name, 0.0))
        q = pan["q"] @ R.T                                 # grid space
        tris = pan["tris"]
        bedges = set()
        es = set()
        for t in tris:
            for k in range(3):
                es.add((int(t[k]), int(t[(k + 1) % 3])))
        for a, b in es:
            if (b, a) not in es:
                bedges.add((a, b))
        gh = {}
        for (a, b), ts in ghosts[name].items():           # the edge a -> b of a seam side, either way round in the triangles
            if (a, b) in bedges:
                gh[(a, b)] = sorted(ts)
            elif (b, a) in bedges:
                gh[(b, a)] = sorted(1 - t for t in ts)
        cells = {}
        for t in tris:
            poly, flags = [], []
            for k in range(3):
                a, b = int(t[k]), int(t[(k + 1) % 3])
                isb = (a, b) in bedges
                poly.append((q[a, 0], q[a, 1], isb or _on_boundary(a, bedges)))
                flags.append(isb)
                for s in gh.get((a, b), ()):
                    p = q[a] * (1 - s) + q[b] * s
                    poly.append((p[0], p[1], True)); flags.append(True)
            P2 = np.array([[p[0], p[1]] for p in poly])
            i0, i1 = int(math.floor(P2[:, 0].min() / size)), int(math.floor(P2[:, 0].max() / size))
            j0, j1 = int(math.floor(P2[:, 1].min() / size)), int(math.floor(P2[:, 1].max() / size))
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    pc, fc = poly, flags
                    for axis, val, above in ((0, i * size, True), (0, (i + 1) * size, False), (1, j * size, True), (1, (j + 1) * size, False)):
                        pc, fc = _clip(pc, fc, axis, val, above)
                        if len(pc) < 3:
                            break
                    if len(pc) >= 3 and abs(_poly_area(pc)) > 1e-16:
                        cells.setdefault((i, j), []).append(pc)
        out[name] = _cells_to_faces(cells, size, R)
    return out


def _on_boundary(a, bedges):
    return any(a == e[0] or a == e[1] for e in bedges)


def _poly_area(pc):
    s = 0.0
    for k in range(len(pc)):
        x0, y0 = pc[k][0], pc[k][1]
        x1, y1 = pc[(k + 1) % len(pc)][0], pc[(k + 1) % len(pc)][1]
        s += x0 * y1 - x1 * y0
    return s / 2


def _key(x, y):
    return (int(round(x * 1e7)), int(round(y * 1e7)))


def _cells_to_faces(cells, size, R):
    """The pieces of each grid cell joined (their shared edges cancel), the points on cell sides that are neither a
    cell corner nor on the outline dropped, n-gons split into quads and triangles.  -> {"q", "faces"}."""
    verts, keep, faces = {}, {}, []

    def vid(p):
        k = _key(p[0], p[1])
        if k not in verts:
            verts[k] = len(verts)
            keep[k] = bool(p[2])
        else:
            keep[k] = keep[k] or bool(p[2])
        return verts[k]
    pos = {}
    for (i, j), pieces in cells.items():
        edges = {}
        for pc in pieces:
            ids = [vid(p) for p in pc]
            for p in pc:
                pos[_key(p[0], p[1])] = (p[0], p[1])
            for k in range(len(ids)):
                a, b = ids[k], ids[(k + 1) % len(ids)]
                if a == b:
                    continue
                if (b, a) in edges:
                    edges[(b, a)] -= 1
                    if edges[(b, a)] == 0:
                        del edges[(b, a)]
                else:
                    edges[(a, b)] = edges.get((a, b), 0) + 1
        nxt = {}
        bad = False
        for (a, b) in edges:
            if a in nxt:
                bad = True
            nxt[a] = b
        loops = []
        if not bad:
            seen = set()
            for a in list(nxt):
                if a in seen:
                    continue
                loop, c = [], a
                while c not in seen and c in nxt:
                    seen.add(c); loop.append(c); c = nxt[c]
                if c != a:
                    bad = True
                    break
                loops.append(loop)
        if bad or any(_loop_area(l, verts, pos) < 0 for l in loops):
            for pc in pieces:                               # not a simple region (rare: a hole inside one cell): its pieces
                faces.append([vid(p) for p in pc])
            continue
        for l in loops:
            faces.append(_simplify(l, verts, keep, pos, size, i, j))
    inv = {v: k for k, v in verts.items()}
    faces_flat = [f for f in faces if len(f) >= 3]
    used = sorted({v for f in faces_flat for v in f})
    remap = {v: n for n, v in enumerate(used)}
    Qg = np.array([pos[inv[v]] for v in used])
    q = Qg @ R                                              # grid space -> pattern space (R orthonormal)
    final = []
    for g in faces_flat:
        final.extend(_to_quads([remap[v] for v in g], q))
    return {"q": q, "faces": final}


def _loop_area(loop, verts, pos):
    pts = [pos[_inv_key(verts, v)] for v in loop]
    s = 0.0
    for k in range(len(pts)):
        s += pts[k][0] * pts[(k + 1) % len(pts)][1] - pts[(k + 1) % len(pts)][0] * pts[k][1]
    return s / 2


_INV = {}


def _inv_key(verts, v):
    key = id(verts)
    cache = _INV.get(key)
    if cache is None or len(cache) != len(verts):
        cache = {i: k for k, i in verts.items()}
        _INV.clear()
        _INV[key] = cache
    return cache[v]


def _simplify(loop, verts, keep, pos, size, i, j):
    out = []
    for v in loop:
        k = _inv_key(verts, v)
        x, y = pos[k]
        corner = abs(x / size - round(x / size)) < 1e-6 and abs(y / size - round(y / size)) < 1e-6
        if keep[k] or corner:
            out.append(v)
    return out


def _to_quads(face, q):
    """A face of the grid as quads and triangles: a triangle or convex quad as it is, larger or concave ones ear
    clipped and paired."""
    if len(face) == 3 or (len(face) == 4 and _quad_quality(q[face]) != float("inf")):
        return [face]
    P2 = q[face]
    tris = np.array(_ear_tris(P2))
    if not len(tris):
        return []
    local = pair_quads(P2, tris, max_dev=75.0)
    return [[face[k] for k in f] for f in local]


# ==== Quad Optimized
def _corner(q, loop, k, deg=35.0):
    a, b, c = q[loop[k - 1]], q[loop[k]], q[loop[(k + 1) % len(loop)]]
    u, v = b - a, c - b
    nu, nv = np.linalg.norm(u), np.linalg.norm(v)
    if nu < 1e-12 or nv < 1e-12:
        return False
    return math.degrees(math.acos(max(-1.0, min(1.0, float(u @ v) / (nu * nv))))) > deg


def _resample_boundary(pans, sides, h):
    """Each panel's outline loops resampled at about h: the stretches of a seam with the same count and places on
    both sides, other stretches evenly by length, their corners kept.  -> {panel: [loop as [(x, y, loop param)]]},
    and the loops' points {panel: [local loop]}."""
    seam_n = {}
    for i, pa, la, pb, lb in sides:
        La = np.linalg.norm(np.diff(pans[pa]["q"][la], axis=0), axis=1).sum()
        Lb = np.linalg.norm(np.diff(pans[pb]["q"][lb], axis=0), axis=1).sum()
        seam_n[i] = max(1, int(round(max(La, Lb) / h)))
    on_side = {name: [] for name in pans}                 # (seam, local points, count)
    for i, pa, la, pb, lb in sides:
        on_side[pa].append((i, la, seam_n[i]))
        on_side[pb].append((i, lb, seam_n[i]))
    out, loops_of = {}, {}
    for name, pan in pans.items():
        q = pan["q"]
        loops = boundary_loops(pan["tris"])
        loops_of[name] = loops
        res = []
        for loop in loops:
            L = len(loop)
            pos = {v: k for k, v in enumerate(loop)}
            # stretches of seams on this loop: (start position along the loop, end, local points in seam order, count)
            runs = {}
            interior = set()
            for i, lv, n in on_side[name]:
                if int(lv[0]) not in pos or int(lv[-1]) not in pos:
                    continue
                ks = [pos[int(v)] for v in lv]
                fwd = all((ks[m + 1] - ks[m]) % L == 1 for m in range(len(ks) - 1))
                bwd = all((ks[m] - ks[m + 1]) % L == 1 for m in range(len(ks) - 1))
                if not (fwd or bwd):
                    continue
                start = ks[0] if fwd else ks[-1]
                runs[start] = (fwd, lv, n, len(ks) - 1)
                for m in ks[1:-1]:
                    interior.add(m)
            anchors = sorted(set(runs) | {(s + runs[s][3]) % L for s in runs} | {k for k in range(L) if k not in interior and _corner(q, loop, k)})
            if not anchors:
                anchors = [0]
            pts = []
            for a_i, a in enumerate(anchors):
                b = anchors[(a_i + 1) % len(anchors)]
                span = (b - a) % L or L
                if a in runs and runs[a][3] == span:
                    fwd, lv, n, segs = runs[a]
                    for j in range(n):                       # places j * segs / n along the seam, from the run's start
                        s_ = j * segs / n
                        if fwd:
                            lp = a + s_
                        else:
                            lp = a + s_                      # the run starts at the seam's last point: same direction along the loop
                        pts.append(lp % L)
                else:
                    seg = np.array([np.linalg.norm(q[loop[(a + m + 1) % L]] - q[loop[(a + m) % L]]) for m in range(span)])
                    cum = np.r_[0, np.cumsum(seg)]
                    n = max(1, int(round(cum[-1] / h)))
                    for j in range(n):
                        d = cum[-1] * j / n
                        m = min(int(np.searchsorted(cum, d, side="right") - 1), span - 1)
                        t = (d - cum[m]) / max(seg[m], 1e-15)
                        pts.append((a + m + t) % L)
            res.append([(float(lp),) for lp in pts])
        out[name] = res
    return out, loops_of


def loop_point(q, loop, lp):
    L = len(loop)
    k = int(math.floor(lp)) % L
    t = lp - math.floor(lp)
    return q[loop[k]] * (1 - t) + q[loop[(k + 1) % L]] * t


def _triangulate(B, loops_pts):
    """Houdini's Triangulate 2D (verb) of the outline loops (B (K,2) points, loops as index lists), refined inside."""
    geo = hou.Geometry()
    geo.createPoints([(float(x), float(y), 0.0) for x, y in B])
    for lp in loops_pts:
        pr = geo.createPolygon()
        for v in lp:
            pr.addVertex(geo.point(int(v)))
    return geo


def quad_opt(pans, sides, target, iterations=2):
    """Quad Optimized of every panel with about `target` quads in all.  -> {panel: {"q", "faces", "bparam"}}."""
    area = sum(abs(_area2(p["q"][p["tris"][:, 0]], p["q"][p["tris"][:, 1]], p["q"][p["tris"][:, 2]])).sum() / 2 for p in pans.values())
    L = math.sqrt(4.62 * area / max(int(target), 10))
    best = None
    for _ in range(max(1, iterations)):
        res = _quad_opt_at(pans, sides, L)
        n = sum(len(r["faces"]) for r in res.values())
        if best is None or abs(n - target) < abs(best[1] - target):
            best = (res, n)
        if abs(n - target) <= 0.08 * target:
            break
        L *= math.sqrt(n / float(target))
    return best[0]


def _quad_opt_at(pans, sides, L):
    bnd, loops_of = _resample_boundary(pans, sides, L)
    verb = hou.sopNodeTypeCategory().nodeVerb("triangulate2d::3.0")
    out = {}
    for name, pan in pans.items():
        q = pan["q"]
        loops = loops_of[name]
        B, lps, bparam = [], [], []
        for li, (loop, pts) in enumerate(zip(loops, bnd[name])):
            ids = []
            for (lp,) in pts:
                ids.append(len(B))
                B.append(loop_point(q, loop, lp))
                bparam.append((li, lp))
            lps.append(ids)
        B = np.array(B)
        g = _triangulate(B, lps)
        verb.setParms({"planepossrc": 1, "origin": (0.0, 0.0, 0.0), "dir": (0.0, 0.0, 1.0),
                       "useconstrpolys": 1, "constrpolys": "*", "removefromconstrpolys": 1, "refine": 1, "allowrefineonstrsplit": 0,
                       "minangle": 25.0, "trianglesize": 2, "targetedgelength": float(L), "maxnewpts": 200000, "restorepos": 1,
                       "removeduplicatepoints": 1, "removeunusedpoints": 1})
        res = hou.Geometry()
        verb.execute(res, [g])
        Q = np.frombuffer(res.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
        T = np.array([[v.point().number() for v in pr.vertices()] for pr in res.prims() if len(pr.vertices()) == 3], dtype=np.int64).reshape(-1, 3)
        # boundary points by position (Triangulate 2D keeps them where they were)
        bk = {_key(x, y): i for i, (x, y) in enumerate(B)}
        isb = np.array([_key(x, y) in bk for x, y in Q])
        bp = [bparam[bk[_key(x, y)]] if isb[k] else None for k, (x, y) in enumerate(Q)]
        neg = _area2(Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]) < 0
        T[neg] = T[neg][:, [0, 2, 1]]
        cen = Q[T].mean(axis=1)
        inside = _inside_loops(cen, [q[l] for l in loops])
        T = T[inside]
        faces = pair_quads(Q, T, max_dev=55.0)
        Q2, faces2, bp2 = _subdivide(Q, faces, isb, bp, q, loops)
        Q2, faces2 = _smooth(Q2, faces2, np.array([b is not None for b in bp2]), [q[l] for l in loops])
        out[name] = {"q": Q2, "faces": faces2}
    return out


def _inside_loops(X, polys):
    """Even-odd inside test of points X (M,2) against closed polygons."""
    inside = np.zeros(len(X), dtype=bool)
    for poly in polys:
        a, b = poly, np.roll(poly, -1, axis=0)
        for k in range(len(poly)):
            ya, yb = a[k, 1], b[k, 1]
            cross = (ya > X[:, 1]) != (yb > X[:, 1])
            xs = a[k, 0] + (X[:, 1] - ya) * (b[k, 0] - a[k, 0]) / np.where(yb - ya == 0, 1e-30, yb - ya)
            inside ^= cross & (X[:, 0] < xs)
    return inside


def _subdivide(Q, faces, isb, bp, q, loops):
    """Every face (3 or 4 points) into quads: its centre, its edges' middles (on the outline: the middle of the two
    places along the outline, so the two sides of a seam get the same new places)."""
    Qn = [tuple(x) for x in Q]
    bpn = list(bp)
    outline = set()                                      # edges between neighbouring outline points of one loop
    by_loop = {}
    for k, x in enumerate(bp):
        if x is not None:
            by_loop.setdefault(x[0], []).append((x[1], k))
    for lst in by_loop.values():
        lst.sort()
        for m in range(len(lst)):
            u, v = lst[m][1], lst[(m + 1) % len(lst)][1]
            outline.add((min(u, v), max(u, v)))
    mid = {}

    def middle(a, b):
        k = (min(a, b), max(a, b))
        if k in mid:
            return mid[k]
        if k in outline:
            li = bpn[a][0]
            L = len(loops[li])
            pa, pb = bpn[a][1], bpn[b][1]
            if abs(pb - pa) > L / 2:                        # across the loop's start
                if pa < pb:
                    pa += L
                else:
                    pb += L
            lp = ((pa + pb) / 2) % L
            Qn.append(tuple(loop_point(q, loops[li], lp)))
            bpn.append((li, lp))
        else:
            Qn.append(tuple((np.asarray(Qn[a]) + np.asarray(Qn[b])) / 2))
            bpn.append(None)
        mid[k] = len(Qn) - 1
        return mid[k]
    out = []
    for f in faces:
        c = len(Qn)
        Qn.append(tuple(np.mean([Qn[v] for v in f], axis=0)))
        bpn.append(None)
        ms = [middle(f[k], f[(k + 1) % len(f)]) for k in range(len(f))]
        for k in range(len(f)):
            out.append([f[k], ms[k], c, ms[k - 1]])
    return np.array(Qn), out, bpn


def _smooth(Q, faces, fixed, polys, steps=6, w=0.5):
    Q = Q.copy()
    nb = [set() for _ in range(len(Q))]
    for f in faces:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            nb[a].add(b); nb[b].add(a)
    free = [i for i in range(len(Q)) if not fixed[i] and nb[i]]
    for _ in range(steps):
        new = Q.copy()
        for i in free:
            new[i] = Q[i] * (1 - w) + np.mean(Q[list(nb[i])], axis=0) * w
        ok = _inside_loops(new[free], polys) if free else np.zeros(0, dtype=bool)
        idx = np.array(free)[ok] if free else np.zeros(0, dtype=np.int64)
        Q[idx] = new[idx]
    # drop unused points
    used = sorted({v for f in faces for v in f})
    remap = {v: k for k, v in enumerate(used)}
    return Q[used], [[remap[v] for v in f] for f in faces]


# ==== whole garment
def remesh(src, mode="triangle", size=0.02, target=2000, grid="pattern"):
    """The garment's panels as a new mesh.  -> {"panels": {name: {"q" (V,2), "P" (V,3), "faces"}}, "mode"}."""
    if mode not in MODES:
        raise ValueError("mesh mode: one of %s" % ", ".join(MODES))
    pans = panels_of(src)
    sides = _seam_sides(src, pans)
    if mode == "triangle":
        res = {name: {"q": p["q"].copy(), "faces": [list(map(int, t)) for t in p["tris"]]} for name, p in pans.items()}
    elif mode == "quadgrid":
        angles = {}
        if grid == "grain":
            for name, e in (src["extra"].get("panels") or {}).items():
                if e.get("grain"):
                    angles[name] = float(e["grain"])
        res = quad_grid(pans, sides, float(size), angles)
    else:
        res = quad_opt(pans, sides, int(target))
    return finish_panels(src, pans, res, mode)


def finish_panels(src, pans, res, mode):
    """3D positions on the drape, faces counter-clockwise in pattern space (Flip Normal panels the other way)."""
    out = {}
    for name, r in res.items():
        Q = np.asarray(r["q"], dtype=float)
        faces = []
        for f in r["faces"]:
            f = list(map(int, f))
            if len(f) < 3:
                continue
            if _poly_area([(Q[v, 0], Q[v, 1]) for v in f]) < 0:
                f = f[::-1]
            if name in src["flipped"]:
                f = f[::-1]
            faces.append(f)
        out[name] = {"q": Q, "P": project(pans[name], Q), "faces": faces}
    return {"panels": out, "mode": mode}


def topology_of(mesh):
    """The remeshed topology in pattern space (Remesh to Retopology, kept on Garment Finish): json-ready."""
    return {"mode": mesh["mode"], "panels": {n: {"q": np.round(p["q"], 8).tolist(), "faces": p["faces"]} for n, p in mesh["panels"].items()}}


def from_topology(src, topo):
    """A kept topology put on the current drape (each point by its pattern position)."""
    pans = panels_of(src)
    out = {}
    for name, p in topo["panels"].items():
        if name not in pans:
            continue
        Q = np.asarray(p["q"], dtype=float)
        out[name] = {"q": Q, "P": project(pans[name], Q), "faces": [list(map(int, f)) for f in p["faces"]]}
    return {"panels": out, "mode": topo.get("mode", "triangle")}


def conform_seams(src, mesh, tol_param=1e-4):
    """Put on each side of every seam the places the other side has and it lacks (a point inserted in the border edge
    that spans that place): needed when the panels' topologies come from different remeshes (Lock Remesh Patterns
    keeps some panels' topology while others are remeshed).  The existing points and faces stay; faces along the
    seam get the inserted points as corners.  -> (mesh, points inserted)."""
    pans = panels_of(src)
    sides = _seam_sides(src, pans)
    out = {n: {"q": np.asarray(p["q"], dtype=float).copy(), "P": np.asarray(p["P"], dtype=float).copy(), "faces": [list(f) for f in p["faces"]]}
           for n, p in mesh["panels"].items()}
    added = 0
    for _ in range(2):                                     # a seam's insertions may reach another seam sharing an end
        for i, pa, la, pb, lb in sides:
            if pa not in out or pb not in out:
                continue
            line = {0: pans[pa]["q"][la], 1: pans[pb]["q"][lb]}
            pan = {0: pa, 1: pb}
            params = {}
            for s in (0, 1):
                m = out[pan[s]]
                bord = sorted({v for a, b, _ in border_edges(m["faces"]) for v in (a, b)})
                if not bord:
                    params[s] = (np.zeros(0, dtype=np.int64), np.zeros(0))
                    continue
                bord = np.array(bord)
                p = polyline_params(m["q"][bord], line[s])
                ok = ~np.isnan(p)
                params[s] = (bord[ok], p[ok])
            for s in (0, 1):
                mine, other = params[s][1], params[1 - s][1]
                miss = [x for x in other if not len(mine) or np.abs(mine - x).min() > tol_param]
                if not miss:
                    continue
                added += _insert_on_border(out[pan[s]], pans[pan[s]], line[s], params[s], np.array(sorted(set(miss))))
    return {"panels": out, "mode": mesh["mode"]}, added


def _insert_on_border(m, pan, line, own, miss):
    """Insert the places `miss` of polyline `line` into the border edges of panel mesh m between points whose places
    bracket them.  -> count inserted."""
    pts, prm = own
    place = dict(zip(pts.tolist(), prm.tolist()))
    done = 0
    for a, b, fi in border_edges(m["faces"]):
        if a not in place or b not in place:
            continue
        sa, sb = place[a], place[b]
        lo, hi = min(sa, sb), max(sa, sb)
        ins = miss[(miss > lo + 1e-9) & (miss < hi - 1e-9)]
        if not len(ins):
            continue
        ins = np.sort(ins) if sa < sb else np.sort(ins)[::-1]
        Q = at_param(line, ins)
        base = len(m["q"])
        m["q"] = np.vstack([m["q"], Q])
        m["P"] = np.vstack([m["P"], project(pan, Q)])
        f = m["faces"][fi]
        k = next(j for j in range(len(f)) if f[j] == a and f[(j + 1) % len(f)] == b)
        m["faces"][fi] = f[:k + 1] + list(range(base, base + len(ins))) + f[k + 1:]
        done += len(ins)
    return done


# ==== welding the seams
def flatten(mesh):
    """One point list for all panels: {"q", "P", "panel" per point, "faces", "fpanel"} (unwelded)."""
    q, P, panel, faces, fpanel = [], [], [], [], []
    base = 0
    for name, p in mesh["panels"].items():
        q.append(p["q"]); P.append(p["P"]); panel += [name] * len(p["q"])
        faces += [[v + base for v in f] for f in p["faces"]]
        fpanel += [name] * len(p["faces"])
        base += len(p["q"])
    return {"q": np.vstack(q) if q else np.zeros((0, 2)), "P": np.vstack(P) if P else np.zeros((0, 3)), "panel": np.array(panel),
            "faces": faces, "fpanel": np.array(fpanel)}


def seam_matches(src, flat, tol_param=1e-4):
    """Points of the new mesh on both sides of each seam at the same place: (pairs (K,2) of flat points, seam of each,
    unmatched count) -- the sewing match of MD's retopology across seams."""
    pans = panels_of(src)
    sides = _seam_sides(src, pans)
    pairs, which, unmatched = [], [], 0
    border = _border_points(flat)
    for i, pa, la, pb, lb in sides:
        ia = np.array([v for v in np.flatnonzero(flat["panel"] == pa) if v in border])
        ib = np.array([v for v in np.flatnonzero(flat["panel"] == pb) if v in border])
        if not len(ia) or not len(ib):
            continue
        sa = polyline_params(flat["q"][ia], pans[pa]["q"][la])
        sb = polyline_params(flat["q"][ib], pans[pb]["q"][lb])
        ia, sa = ia[~np.isnan(sa)], sa[~np.isnan(sa)]
        ib, sb = ib[~np.isnan(sb)], sb[~np.isnan(sb)]
        if pa == pb:                                       # a seam on one panel (a dart, a sleeve's underarm): each point on one side only
            both = np.intersect1d(ia, ib)
            ia, sa = ia[~np.isin(ia, both)] if len(both) else ia, sa[~np.isin(ia, both)] if len(both) else sa
            ib, sb = ib[~np.isin(ib, both)] if len(both) else ib, sb[~np.isin(ib, both)] if len(both) else sb
        if not len(ia) or not len(ib):
            continue
        order = np.argsort(sb)
        sb_s, ib_s = sb[order], ib[order]
        k = np.clip(np.searchsorted(sb_s, sa), 1, len(sb_s) - 1) if len(sb_s) > 1 else np.zeros(len(sa), dtype=np.int64)
        cand = np.stack([k - 1, k], 1) if len(sb_s) > 1 else k[:, None]
        d = np.abs(sb_s[cand] - sa[:, None])
        j = cand[np.arange(len(sa)), np.argmin(d, axis=1)]
        ok = np.abs(sb_s[j] - sa) < tol_param
        pairs += [(int(a), int(b)) for a, b in zip(ia[ok], ib_s[j[ok]])]
        which += [i] * int(ok.sum())
        unmatched += int((~ok).sum()) + max(0, len(ib) - len(set(ib_s[j[ok]].tolist())))
    return np.array(pairs, dtype=np.int64).reshape(-1, 2), np.array(which, dtype=np.int64), unmatched


def _border_points(flat):
    es = {}
    for f in flat["faces"]:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            es[(a, b)] = es.get((a, b), 0) + 1
    out = set()
    for (a, b) in es:
        if (b, a) not in es:
            out.add(a); out.add(b)
    return out


def welded_faces(faces, wid):
    """The faces on welded points: a point repeated next to itself once (two points of a face welded together) and
    faces left with fewer than three points dropped."""
    out, keep = [], []
    for fi, f in enumerate(faces):
        g = [int(wid[v]) for v in f]
        h = [v for k, v in enumerate(g) if v != g[k - 1]] if len(g) > 1 else g
        if len(h) >= 3 and len(set(h)) == len(h):
            out.append(h); keep.append(fi)
    return out, keep


def weld(flat, pairs):
    """Union of the seam pairs: welded id of each flat point and the welded positions (mean of their points)."""
    n = len(flat["q"])
    root = np.arange(n)

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for a, b in pairs:
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            root[max(ra, rb)] = min(ra, rb)
    r = np.array([find(i) for i in range(n)])
    uniq, wid = np.unique(r, return_inverse=True)
    W = np.zeros((len(uniq), 3))
    np.add.at(W, wid, flat["P"])
    cnt = np.bincount(wid, minlength=len(uniq))
    return wid, W / cnt[:, None]


# ==== thickness
def face_normals(P, faces):
    N = np.zeros((len(faces), 3))
    for i, f in enumerate(faces):
        V = P[f]
        N[i] = np.cross(V - V.mean(0), np.roll(V, -1, axis=0) - V.mean(0)).sum(0)   # Newell
    return N


def point_normals(P, faces):
    FN = face_normals(P, faces)
    N = np.zeros_like(P)
    for i, f in enumerate(faces):
        N[f] += FN[i]
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-20)


def border_edges(faces):
    """Directed edges a -> b of faces that no face has as b -> a (the border; the inside of the face on the left)."""
    es = {}
    for fi, f in enumerate(faces):
        for k in range(len(f)):
            es[(f[k], f[(k + 1) % len(f)])] = fi
    return [(a, b, fi) for (a, b), fi in es.items() if (b, a) not in es]


def thicken(P, faces, thick, direction="both", curvature=0.0, side_subdiv=1):
    """A closed shell of the surface (P (W,3), faces wound to their front) with thickness thick (W,) a point:
    {"P", "faces", "kind" per face ("front" / "back" / "side"), "src" per face (the surface face it comes from; a
    side face: the face beside its border edge), "corner": per face per corner (surface point, row k of the side, k
    rows) for attributes}.  direction both / front / back; curvature 0 - 0.5 bulges the side by that part of the
    thickness (an ellipse arc; 0.5 a half circle); side_subdiv rows of side faces."""
    if direction not in ("both", "front", "back"):
        raise ValueError("thickness direction: both, front or back")
    P = np.asarray(P, dtype=float)
    t = np.broadcast_to(np.asarray(thick, dtype=float), (len(P),)).copy()
    N = point_normals(P, faces)
    tf = {"both": 0.5, "front": 1.0, "back": 0.0}[direction] * t
    tb = t - tf
    W = len(P)
    front, back = P + N * tf[:, None], P - N * tb[:, None]
    pts = [front, back]
    out_faces, kind, srcf, corner = [], [], [], []
    for fi, f in enumerate(faces):
        out_faces.append(list(f)); kind.append("front"); srcf.append(fi); corner.append([(v, 0, 0) for v in f])
    for fi, f in enumerate(faces):
        r = list(f)[::-1]
        out_faces.append([v + W for v in r]); kind.append("back"); srcf.append(fi); corner.append([(v, -1, 0) for v in r])
    S = max(1, int(side_subdiv))
    bord = border_edges(faces)
    if bord:
        # outward along the surface at each border point: the mean of its border edges' cross(edge, normal)
        out = np.zeros_like(P)
        for a, b, fi in bord:
            e = P[b] - P[a]
            o = np.cross(e, N[a] + N[b])
            out[a] += o; out[b] += o
        on = np.linalg.norm(out, axis=1, keepdims=True)
        out = out / np.maximum(on, 1e-20)
        c = max(0.0, min(0.5, float(curvature)))
        rows = {}
        extra = []

        def row(v, k):
            if k == 0:
                return v
            if k == S:
                return v + W
            key = (v, k)
            if key not in rows:
                th = math.pi / 2 - math.pi * k / S              # +90 front .. -90 back
                mid = (tf[v] - tb[v]) / 2
                half = (tf[v] + tb[v]) / 2
                pos = P[v] + N[v] * (mid + half * math.sin(th)) + out[v] * (c * t[v] * math.cos(th))
                rows[key] = 2 * W + len(extra)
                extra.append(pos)
            return rows[key]
        for a, b, fi in bord:
            for k in range(S):
                quad = [row(b, k), row(a, k), row(a, k + 1), row(b, k + 1)]
                out_faces.append(quad); kind.append("side"); srcf.append(fi)
                corner.append([(b, k, S), (a, k, S), (a, k + 1, S), (b, k + 1, S)])
        if extra:
            pts.append(np.array(extra))
    return {"P": np.vstack(pts), "faces": out_faces, "kind": kind, "src": srcf, "corner": corner, "normals": N, "out_dir": None}


def manifold(faces, P=None):
    """{"open": border edges, "nonmanifold": edges of more than two faces, "flipped": edges two faces walk the same
    way, "volume": signed volume (> 0: the faces point out)}."""
    es = {}
    for f in faces:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            es[(a, b)] = es.get((a, b), 0) + 1
    und = {}
    for (a, b), n in es.items():
        k = (min(a, b), max(a, b))
        und[k] = und.get(k, 0) + n
    open_ = sum(1 for k, n in und.items() if n == 1)
    nonman = sum(1 for k, n in und.items() if n > 2)
    flipped = sum(1 for (a, b), n in es.items() if n > 1 or (es.get((b, a), 0) == 0 and und[(min(a, b), max(a, b))] == 2))
    vol = None
    if P is not None:
        vol = 0.0
        for f in faces:
            a = P[f[0]]
            for k in range(1, len(f) - 1):
                vol += float(np.dot(a, np.cross(P[f[k]], P[f[k + 1]]))) / 6.0
    return {"open": open_, "nonmanifold": nonman, "flipped": flipped, "volume": vol}


# ==== measures
def quad_ratio(faces):
    n = len(faces)
    return (sum(1 for f in faces if len(f) == 4) / float(n)) if n else 0.0


def face_samples(P, faces):
    """Points on the new faces away from their corners: edge middles and face centres (a quad's bilinear centre)."""
    out = []
    for f in faces:
        V = P[f]
        out.append(V.mean(0))
        out.extend((V + np.roll(V, -1, axis=0)) / 2)
    return np.array(out)
