"""Measuring on the avatar and on the draped garment (MD: 10. Measure; docs/md_comparison.md).

Geometry (numpy, no Houdini calls): a triangle mesh (Mesh), its plane sections (sections: the loops where a plane cuts
it), the closest points on it, geodesics on it (geodesic: Dijkstra / A* over the vertices, refined over a corridor of
triangles with points along their edges and straightened by sliding each point along its edge to the shortest path
through the same edges), and the taut tape over it (taut: the geodesic's points joined by the longest straight spans
that stay outside the surface, so a tape bridges hollows and follows bumps).

Avatar tapes (Garment Avatar: its hidden parameter `tapes`, json {"nextid", "tapes": [{"id", "name", "kind": "circ" |
"line" | "height", "type": "basic" | "surface" | "straight", "pts": [[x, y, z], ...] (on the skin, avatar space: the
world minus Avatar Translate), "show": bool}]}), MD's Avatar Measure:
  circ    Basic / Surface Circumference: the plane through three clicked points (Shift: horizontal, vertical or 45
          degrees) cuts the skin; Surface is the loop's length, Basic the convex hull's (a tape round the body that
          bridges the hollows).
  line    Basic / Surface / Straight Tape: the clicked points in order (a double click or Enter ends); Surface the
          geodesic through them, Basic the taut tape over that path, Straight the straight lines between them.
  height  Height: the clicked point's height above the floor (y = 0), drawn as a line down to a square on the floor.
Garment Avatar's third output draws the shown tapes (cook_tapes; Show Tape Measures): Show/Hide each, Show/Hide All,
Change Type (Basic <-> Surface), Rename, Delete.  The pattern tool's Match Length to Avatar Tape gives a segment a tape's
length (garment_pattern.set_length).

Garment measures (Garment Sim: its hidden parameter `measures3d`, json {"nextid", "items": [{"id", "name", "kind":
"straight" | "surface" | "circ", "pts": [{"panel", "pos": [u, v]}] (bound to the cloth in pattern space), "vertical":
bool (Shift: a straight measure taken vertically, a circumference horizontally), "square": m (end square width),
"circle": m (circle diameter)}]}), MD's 3D Garment Measure: their points follow the cloth, so their lengths follow the
simulation; Garment Sim's third output draws them (cook_measures; Show Garment Measures)."""
import copy
import heapq
import json
import math
import zlib

import numpy as np

import hou

KINDS = ("circ", "line", "height")
TYPES = {"circ": ("basic", "surface"), "line": ("basic", "surface", "straight"), "height": ("straight",)}
KIND_NAMES = {"circ": "Circumference", "line": "Tape", "height": "Height"}
COLORS = {("circ", "basic"): (1.0, 0.55, 0.15), ("circ", "surface"): (0.75, 0.35, 1.0), ("line", "basic"): (0.2, 0.85, 1.0),
          ("line", "surface"): (1.0, 0.35, 0.75), ("line", "straight"): (0.95, 0.95, 0.95), ("height", "straight"): (0.3, 1.0, 0.3)}
FLOOR = (0.6, 1.0, 0.4)                                 # MD: the floor square of a height (light green)
FLOOR_SIZE = 0.15                                       # m: its side
STEINER = 5                                             # points along each corridor edge of the geodesic refinement
RINGS = 2                                               # rings of triangles round the vertex path in the corridor
TAUT_TOL = 0.0005                                       # m: how far a straight span of the taut tape may dip under the surface
MEASURE_KINDS = ("straight", "surface", "circ")
MEASURE = {"name": "", "kind": "straight", "pts": [], "vertical": False, "square": 0.01, "circle": 0.01}
MEASURE_COLORS = {"straight": (1.0, 0.85, 0.2), "surface": (1.0, 0.4, 0.3), "circ": (0.4, 0.9, 1.0)}


# ==== the mesh
class Mesh(object):
    """A triangle mesh: P (N,3), T (M,3), with its edges, adjacency and outward normals made when needed."""

    def __init__(self, P, T):
        self.P = np.ascontiguousarray(P, dtype=float).reshape(-1, 3)
        T = np.asarray(T, dtype=np.int64).reshape(-1, 3)
        self.T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
        self._adj = self._vt = self._fn = self._vn = None

    def adjacency(self):
        """(indptr, indices, lengths) of the vertex graph (CSR, both ways)."""
        if self._adj is None:
            E = np.sort(np.concatenate([self.T[:, [0, 1]], self.T[:, [1, 2]], self.T[:, [2, 0]]]), axis=1)
            E = np.unique(E, axis=0)
            a, b = np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]]
            o = np.argsort(a, kind="stable")
            a, b = a[o], b[o]
            indptr = np.zeros(len(self.P) + 1, dtype=np.int64)
            np.add.at(indptr, a + 1, 1)
            self._adj = (np.cumsum(indptr), b, np.linalg.norm(self.P[a] - self.P[b], axis=1))
        return self._adj

    def vertex_tris(self):
        """(indptr, triangles) of the triangles at each vertex (CSR)."""
        if self._vt is None:
            v = self.T.reshape(-1)
            t = np.repeat(np.arange(len(self.T)), 3)
            o = np.argsort(v, kind="stable")
            indptr = np.zeros(len(self.P) + 1, dtype=np.int64)
            np.add.at(indptr, v + 1, 1)
            self._vt = (np.cumsum(indptr), t[o])
        return self._vt

    def face_normals(self):
        """Unit face normals, turned outward when the mesh encloses a volume (its signed volume positive)."""
        if self._fn is None:
            A, B, C = self.P[self.T[:, 0]], self.P[self.T[:, 1]], self.P[self.T[:, 2]]
            n = np.cross(B - A, C - A)
            if (A * np.cross(B, C)).sum() < 0:
                n = -n
            self._fn = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
        return self._fn

    def vertex_normals(self):
        if self._vn is None:
            fn = self.face_normals()
            vn = np.zeros_like(self.P)
            for k in range(3):
                np.add.at(vn, self.T[:, k], fn)
            self._vn = vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-18)
        return self._vn


_MESHES = {}


def mesh_of(P, T):
    """A Mesh, cached by its points and triangles."""
    P, T = np.asarray(P), np.asarray(T)
    k = (P.shape, zlib.crc32(np.ascontiguousarray(P, dtype=np.float32).tobytes()), zlib.crc32(np.ascontiguousarray(T, dtype=np.int64).tobytes()))
    if k not in _MESHES:
        if len(_MESHES) > 6:
            _MESHES.clear()
        _MESHES[k] = Mesh(P, T)
    return _MESHES[k]


def mesh_of_geo(geo):
    """The Mesh of a geometry: its triangles (prim attributes p0 p1 p2 of garment_tools.VEX_TRIANGLES when there, else
    its polygons fanned)."""
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    if geo.findPrimAttrib("p0") is not None:
        T = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1).astype(np.int64)
        T = T[T.min(axis=1) >= 0]
    else:
        T = []
        for pr in geo.prims():
            v = [x.point().number() for x in pr.vertices()]
            T += [(v[0], v[k], v[k + 1]) for k in range(1, len(v) - 1)]
        T = np.array(T, dtype=np.int64).reshape(-1, 3)
    return mesh_of(P, T)


# ==== closest points
def _closest_on_tris(p, A, B, C):
    """Closest points (M,3) on triangles A B C to point p (Ericson's Real-Time Collision Detection 5.1.5)."""
    ab, ac, ap = B - A, C - A, p - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - B
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - C
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) < 1e-30, 1e-30, va + vb + vc)
    v, w = vb / den, vc / den
    out = A + ab * v[:, None] + ac * w[:, None]
    m = (d1 <= 0) & (d2 <= 0); out[m] = A[m]
    m = (d3 >= 0) & (d4 <= d3); out[m] = B[m]
    m = (d6 >= 0) & (d5 <= d6); out[m] = C[m]
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
    t = d1 / np.where(np.abs(d1 - d3) < 1e-30, 1e-30, d1 - d3)
    out[m] = (A + ab * t[:, None])[m]
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
    t = d2 / np.where(np.abs(d2 - d6) < 1e-30, 1e-30, d2 - d6)
    out[m] = (A + ac * t[:, None])[m]
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
    t = (d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) < 1e-30, 1e-30, (d4 - d3) + (d5 - d6))
    out[m] = (B + (C - B) * t[:, None])[m]
    return out


def closest(mesh, X):
    """(points (K,3), triangles (K,)) on the mesh nearest to the points X (K,3)."""
    X = np.asarray(X, dtype=float).reshape(-1, 3)
    A, B, C = mesh.P[mesh.T[:, 0]], mesh.P[mesh.T[:, 1]], mesh.P[mesh.T[:, 2]]
    lo, hi = np.minimum(np.minimum(A, B), C), np.maximum(np.maximum(A, B), C)
    out, tri = np.zeros_like(X), np.zeros(len(X), dtype=np.int64)
    for i, p in enumerate(X):
        r = 0.01
        while True:                                     # triangles whose box comes within r first, wider until found
            sel = np.flatnonzero(((lo - r) <= p).all(1) & ((hi + r) >= p).all(1))
            if len(sel) or r > 10.0:
                break
            r *= 4.0
        if not len(sel):
            sel = np.arange(len(mesh.T))
        Q = _closest_on_tris(p, A[sel], B[sel], C[sel])
        d = np.linalg.norm(Q - p, axis=1)
        k = int(d.argmin())
        if d[k] > r:                                     # a nearer triangle may lie outside the boxes looked at
            sel = np.flatnonzero(((lo - d[k]) <= p).all(1) & ((hi + d[k]) >= p).all(1))
            Q = _closest_on_tris(p, A[sel], B[sel], C[sel])
            d = np.linalg.norm(Q - p, axis=1)
            k = int(d.argmin())
        out[i], tri[i] = Q[k], sel[k]
    return out, tri


# ==== plane sections
def _basis(n):
    n = np.asarray(n, dtype=float)
    n = n / np.linalg.norm(n)
    u = np.cross(n, [0.0, 1.0, 0.0]) if abs(n[1]) < 0.9 else np.cross(n, [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    return n, u, np.cross(n, u)


def sections(mesh, c, n):
    """The curves where the plane through c with normal n cuts the mesh: [(points (L,3), closed)]."""
    n = np.asarray(n, dtype=float) / np.linalg.norm(n)
    d = (mesh.P - np.asarray(c, dtype=float)) @ n
    d = np.where(np.abs(d) < 1e-10, 1e-10, d)
    s = d > 0
    T = mesh.T
    E = T[:, [[0, 1], [1, 2], [2, 0]]]                    # (M, 3, 2)
    cut = s[E[..., 0]] != s[E[..., 1]]
    tri = np.flatnonzero(cut.sum(1) == 2)
    if not len(tri):
        return []
    Ec = E[tri][cut[tri]].reshape(-1, 2, 2)              # the two cut edges of each cut triangle
    keys = np.sort(Ec, axis=2).reshape(-1, 2)
    uk, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1, 2)
    a, b = uk[:, 0], uk[:, 1]
    X = mesh.P[a] + (mesh.P[b] - mesh.P[a]) * (d[a] / (d[a] - d[b]))[:, None]
    nbr = [[] for _ in range(len(uk))]
    for x, y in inv:
        nbr[x].append(y); nbr[y].append(x)
    seen = np.zeros(len(uk), dtype=bool)
    out = []
    starts = [i for i in range(len(uk)) if len(nbr[i]) == 1] + list(range(len(uk)))   # open chains from their ends first
    for s0 in starts:
        if seen[s0]:
            continue
        chain, prev, cur = [s0], -1, s0
        seen[s0] = True
        closed = False
        while True:
            nxt = [v for v in nbr[cur] if v != prev]
            if not nxt:
                break
            v = nxt[0]
            if v == s0:
                closed = True
                break
            if seen[v]:
                break
            seen[v] = True
            chain.append(v)
            prev, cur = cur, v
        if len(chain) >= 2:
            out.append((X[chain], closed))
    return out


def _poly_len(Q, closed=False):
    Q = np.asarray(Q, dtype=float)
    if len(Q) < 2:
        return 0.0
    L = float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum())
    return L + (float(np.linalg.norm(Q[0] - Q[-1])) if closed else 0.0)


def _seg_dist(p, Q, closed):
    """Distance from p to the polyline Q."""
    A = Q
    B = np.roll(Q, -1, axis=0) if closed else np.vstack([Q[1:], Q[-1:]])
    ab = B - A
    t = np.clip(((p - A) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-18), 0.0, 1.0)
    return float(np.linalg.norm(A + ab * t[:, None] - p, axis=1).min())


def hull2d(Q):
    """Indices of the convex hull of 2D points (counter-clockwise, Andrew's monotone chain)."""
    o = np.lexsort((Q[:, 1], Q[:, 0]))

    def half(idx):
        h = []
        for i in idx:
            while len(h) >= 2:
                a, b = Q[h[-2]], Q[h[-1]]
                if (b[0] - a[0]) * (Q[i][1] - a[1]) - (b[1] - a[1]) * (Q[i][0] - a[0]) <= 0:
                    h.pop()
                else:
                    break
            h.append(int(i))
        return h
    lo, hi = half(o), half(o[::-1])
    return lo[:-1] + hi[:-1]


def plane_of(points, snap=None):
    """(point, unit normal) of the circumference plane through three points; snap "horizontal" / "vertical" / "45"
    (Shift) or "auto" turns the normal to the nearest of those through the first point."""
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    if len(p) >= 3:
        n = np.cross(p[1] - p[0], p[2] - p[0])
    elif len(p) == 2:
        n = np.cross(p[1] - p[0], [0.0, 1.0, 0.0])
    else:
        n = np.array([0.0, 1.0, 0.0])
    if np.linalg.norm(n) < 1e-12:
        n = np.array([0.0, 1.0, 0.0])
    n = n / np.linalg.norm(n)
    if snap:
        n = snap_normal(n, snap)
    return p[0], n


def snap_normal(n, how="auto"):
    """A plane normal turned to a horizontal plane (normal Y), a vertical one (normal level, toward X or Z), or one at
    45 degrees (between Y and the nearest level axis); auto: the nearest of the three."""
    n = np.asarray(n, dtype=float) / np.linalg.norm(n)
    level = np.array([n[0], 0.0, n[2]])
    if np.linalg.norm(level) < 1e-9:
        level = np.array([1.0, 0.0, 0.0])
    ax = np.array([1.0, 0.0, 0.0]) if abs(level[0]) >= abs(level[2]) else np.array([0.0, 0.0, 1.0])
    ax = ax * np.sign(level @ ax or 1.0)
    up = np.array([0.0, np.sign(n[1]) or 1.0, 0.0])
    cands = {"horizontal": up, "vertical": ax, "45": (up + ax) / math.sqrt(2.0)}
    if how == "auto":
        return max(cands.values(), key=lambda v: abs(v @ n))
    return cands[how]


def circumference(mesh, c, n, near=None):
    """The loop the plane (c, n) cuts from the mesh that passes nearest the points `near` (default c): {"surface":
    its length, "basic": its convex hull's length in the plane, "loop" (L,3), "hull" (H,3), "closed"}, or None."""
    loops = sections(mesh, c, n)
    if not loops:
        return None
    near = np.asarray(near if near is not None else [c], dtype=float).reshape(-1, 3)
    Q, closed = min(loops, key=lambda lc: sum(_seg_dist(p, lc[0], lc[1]) for p in near))
    n, u, v = _basis(n)
    q2 = np.c_[(Q - c) @ u, (Q - c) @ v]
    h = hull2d(q2) if len(Q) >= 3 else list(range(len(Q)))
    H = Q[h]
    return {"surface": _poly_len(Q, closed), "basic": _poly_len(H, True) if closed else _poly_len(Q, False), "loop": Q, "hull": H, "closed": closed}


# ==== geodesics
def _astar(n, neighbours, pos, src, dst):
    """Shortest path (node list) from src to dst; neighbours(i) -> (nodes, lengths); pos (n,3) for the heuristic."""
    dist = np.full(n, np.inf)
    prev = np.full(n, -1, dtype=np.int64)
    dist[src] = 0.0
    goal = pos[dst]
    h = np.linalg.norm(pos - goal, axis=1)
    heap = [(h[src], src)]
    done = np.zeros(n, dtype=bool)
    while heap:
        _, i = heapq.heappop(heap)
        if done[i]:
            continue
        if i == dst:
            break
        done[i] = True
        js, ws = neighbours(i)
        nd = dist[i] + ws
        better = nd < dist[js]
        for j, dj in zip(js[better], nd[better]):
            dist[j] = dj
            prev[j] = i
            heapq.heappush(heap, (dj + h[j], int(j)))
    if not np.isfinite(dist[dst]):
        return None
    path = [dst]
    while path[-1] != src:
        path.append(int(prev[path[-1]]))
    return path[::-1]


def _vertex_path(mesh, a, b):
    indptr, idx, w = mesh.adjacency()
    return _astar(len(mesh.P), lambda i: (idx[indptr[i]:indptr[i + 1]], w[indptr[i]:indptr[i + 1]]), mesh.P, a, b)


def geodesic(mesh, A, B):
    """The shortest path on the mesh from point A to point B (both on or near it): {"points" (K,3), "length",
    "normals" (K,3) the surface normal at each}, or None when they are not connected.  The vertex path seeds a corridor
    of triangles; the path refined in it seeds the next corridor, until it no longer shortens."""
    (A, B), (ta, tb) = closest(mesh, [A, B])
    if np.linalg.norm(A - B) < 1e-9:
        return {"points": np.array([A, B]), "length": 0.0, "normals": mesh.face_normals()[[ta, tb]]}
    va = int(mesh.T[ta][np.argmin(np.linalg.norm(mesh.P[mesh.T[ta]] - A, axis=1))])
    vb = int(mesh.T[tb][np.argmin(np.linalg.norm(mesh.P[mesh.T[tb]] - B, axis=1))])
    vpath = _vertex_path(mesh, va, vb) if va != vb else [va]
    if vpath is None:
        return None
    seed, best = set(vpath), None
    for _ in range(4):
        got = _refine(mesh, A, B, ta, tb, seed)
        if got is None:
            break
        X, verts, tris = got
        L = _poly_len(X)
        if best is not None and L > best[0] - 1e-7 * max(L, 1e-9):
            break
        best = (L, X, tris)
        seed = verts
    if best is None:
        return None
    L, X, tris = best
    return {"points": X, "length": L, "normals": mesh.face_normals()[tris]}


def _refine(mesh, A, B, ta, tb, seed):
    """The shortest path from A (in triangle ta) to B (in tb) through the corridor of triangles round the vertices
    `seed` (RINGS rings out): over STEINER points along each corridor edge, then straightened (each point slides along
    its edge to where the path through its neighbours, unfolded about the edge, is shortest).  -> (points (K,3), the
    vertices of the edges it crosses, the triangle of each point) or None."""
    vti, vt = mesh.vertex_tris()
    verts = set(int(v) for v in seed)
    tris = {ta, tb}
    for _ in range(RINGS + 1):
        new = set()
        for v in verts:
            new.update(int(t) for t in vt[vti[v]:vti[v + 1]])
        tris |= new
        verts = set(mesh.T[list(tris)].reshape(-1).tolist())
    tris = np.array(sorted(tris), dtype=np.int64)
    T = mesh.T[tris]
    vids = np.unique(T)
    node_of_v = {int(v): i for i, v in enumerate(vids)}
    pos = [mesh.P[vids]]
    kind = [(int(v), int(v), 0.0) for v in vids]          # (a, b, t): the point a + t (b - a); a vertex: a == b
    E = np.unique(np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1), axis=0)
    ts = np.arange(1, STEINER + 1) / (STEINER + 1.0)
    base = len(vids)
    edge_nodes = {}
    for k, (a, b) in enumerate(E):
        edge_nodes[(int(a), int(b))] = base + k * STEINER + np.arange(STEINER)
        kind += [(int(a), int(b), float(t)) for t in ts]
    pos.append((mesh.P[E[:, 0]][:, None, :] + (mesh.P[E[:, 1]] - mesh.P[E[:, 0]])[:, None, :] * ts[None, :, None]).reshape(-1, 3))
    src, dst = base + len(E) * STEINER, base + len(E) * STEINER + 1
    pos.append([A, B])
    kind += [(-1, -1, 0.0), (-2, -2, 0.0)]
    pos = np.vstack(pos)
    I, J, owner = [], [], []
    for t_, tri in zip(tris, T):
        bnd = [node_of_v[int(v)] for v in tri]
        for x, y in ((0, 1), (1, 2), (2, 0)):
            a, b = int(tri[x]), int(tri[y])
            bnd += list(edge_nodes[(min(a, b), max(a, b))])
        if t_ == ta:
            bnd.append(src)
        if t_ == tb:
            bnd.append(dst)
        bnd = np.array(bnd)
        ii, jj = np.meshgrid(bnd, bnd)
        m = ii != jj
        I.append(ii[m]); J.append(jj[m]); owner.append(np.full(int(m.sum()), t_))
    I, J, owner = np.concatenate(I), np.concatenate(J), np.concatenate(owner)
    o = np.lexsort((J, I))
    I, J, owner = I[o], J[o], owner[o]
    keep = np.r_[True, (np.diff(I) != 0) | (np.diff(J) != 0)]
    I, J, owner = I[keep], J[keep], owner[keep]
    W = np.linalg.norm(pos[I] - pos[J], axis=1)
    indptr = np.zeros(len(pos) + 1, dtype=np.int64)
    np.add.at(indptr, I + 1, 1)
    indptr = np.cumsum(indptr)
    path = _astar(len(pos), lambda i: (J[indptr[i]:indptr[i + 1]], W[indptr[i]:indptr[i + 1]]), pos, src, dst)
    if path is None:
        return None
    K = [kind[i] for i in path]
    X = pos[path].copy()
    on = np.array([k[0] >= 0 and k[0] != k[1] for k in K])
    idx = np.flatnonzero(on)
    if len(idx):
        Ea = mesh.P[[K[i][0] for i in idx]]
        Eb = mesh.P[[K[i][1] for i in idx]]
        L = np.linalg.norm(Eb - Ea, axis=1)
        e = (Eb - Ea) / np.maximum(L, 1e-18)[:, None]
        for sweep in range(400):
            moved = 0.0
            for parity in (0, 1):
                sel = np.arange(len(idx))[(np.arange(len(idx)) % 2) == parity]
                i = idx[sel]
                p, q = X[i - 1], X[i + 1]
                sp = ((p - Ea[sel]) * e[sel]).sum(1)
                sq = ((q - Ea[sel]) * e[sel]).sum(1)
                hp = np.linalg.norm(p - Ea[sel] - e[sel] * sp[:, None], axis=1)
                hq = np.linalg.norm(q - Ea[sel] - e[sel] * sq[:, None], axis=1)
                s_ = np.where(hp + hq > 1e-15, sp + (sq - sp) * hp / np.maximum(hp + hq, 1e-15), (sp + sq) / 2)
                s_ = np.clip(s_, 0.0, L[sel])
                new = Ea[sel] + e[sel] * s_[:, None]
                moved = max(moved, float(np.abs(new - X[i]).max()) if len(i) else 0.0)
                X[i] = new
            if moved < 1e-10:
                break
    # the triangle of each point: the one its graph edge to the next point lay in (the last: B's)
    ptri = []
    for a_, b_ in zip(path[:-1], path[1:]):
        r = np.searchsorted(J[indptr[a_]:indptr[a_ + 1]], b_)
        ptri.append(int(owner[indptr[a_] + r]))
    ptri.append(int(tb))
    keep = np.r_[True, np.linalg.norm(np.diff(X, axis=0), axis=1) > 1e-12]
    used = set()
    for k in K:
        if k[0] >= 0:
            used.update((k[0], k[1]))
    return X[keep], used, np.array(ptri)[keep]


def taut(points, normals, tol=TAUT_TOL):
    """The taut tape over a path on a surface (its points and the surface normals there): from each point the longest
    straight span whose points of the path between lie under it (along their normals, within tol), so the tape bridges
    hollows and lies on bumps.  -> points (K,3)."""
    X, N = np.asarray(points, dtype=float), np.asarray(normals, dtype=float)
    out, i, n = [0], 0, len(X)
    while i < n - 1:
        j = n - 1
        while j > i + 1:
            k = np.arange(i + 1, j)
            a, b = X[i], X[j]
            ab = b - a
            t = np.clip(((X[k] - a) @ ab) / max(ab @ ab, 1e-18), 0.0, 1.0)
            S = a + ab * t[:, None]
            if (((X[k] - S) * N[k]).sum(1) <= tol).all():
                break
            j -= 1
        out.append(j)
        i = j
    return X[out]


def line_lengths(mesh, pts):
    """{"surface", "basic", "straight": lengths, "paths": {type: points (K,3)}} of a tape through the points in order."""
    pts = np.asarray(pts, dtype=float).reshape(-1, 3)
    straight = _poly_len(pts)
    surf, basic = [pts[:1]], [pts[:1]]
    for a, b in zip(pts[:-1], pts[1:]):
        g = geodesic(mesh, a, b)
        if g is None:
            surf.append(b[None]); basic.append(b[None])
            continue
        surf.append(g["points"][1:])
        basic.append(taut(g["points"], g["normals"])[1:])
    S, Bp = np.vstack(surf), np.vstack(basic)
    return {"surface": _poly_len(S), "basic": _poly_len(Bp), "straight": straight, "paths": {"surface": S, "basic": Bp, "straight": pts}}


def snap_direction(prev, p, how="auto"):
    """Shift on a tape: the next point's direction from the previous turned to horizontal, vertical or 45 degrees
    (auto: the nearest), its length kept.  -> the point (not yet on the surface)."""
    prev, p = np.asarray(prev, dtype=float), np.asarray(p, dtype=float)
    d = p - prev
    L = np.linalg.norm(d)
    if L < 1e-12:
        return p
    level = np.array([d[0], 0.0, d[2]])
    lv = level / np.linalg.norm(level) if np.linalg.norm(level) > 1e-12 else np.array([1.0, 0.0, 0.0])
    up = np.array([0.0, np.sign(d[1]) or 1.0, 0.0])
    cands = {"horizontal": lv, "vertical": up, "45": (lv + up) / math.sqrt(2.0)}
    v = max(cands.values(), key=lambda c: c @ d) if how == "auto" else cands[how]
    return prev + v * L


# ==== avatar tapes (Garment Avatar)
def _tapes_parm(node):
    p = node.parm("tapes")
    if p is None:
        raise ValueError("%s has no tape measures (not a Garment Avatar)" % node.path())
    return p


def load_tapes(node):
    raw = {}
    text = _tapes_parm(node).eval()
    if text:
        try:
            raw = json.loads(text)
        except ValueError:
            raw = {}
    tapes = [dict({"name": "", "type": "surface", "show": True}, **t) for t in raw.get("tapes", []) if "id" in t]
    return {"nextid": max([int(raw.get("nextid", 1))] + [t["id"] + 1 for t in tapes]), "tapes": tapes}


def store_tapes(node, data, label=None):
    text = json.dumps(data, separators=(",", ":"))
    if label:
        with hou.undos.group("Garment Avatar: " + label):
            _tapes_parm(node).set(text)
    else:
        _tapes_parm(node).set(text)


def edit_tapes(node, label, fn):
    data = load_tapes(node)
    out = fn(data)
    store_tapes(node, data, label)
    return out


def _offset(node):
    return np.array(node.parmTuple("avatart").eval(), dtype=float) if node.parmTuple("avatart") is not None else np.zeros(3)


def skin_mesh(node):
    """The Mesh of a Garment Avatar's skin as it outputs it (its tapes' input: triangulated)."""
    inner = node.node("tape_skin")
    return mesh_of_geo(inner.geometry() if inner is not None else node.geometry(0))


def add_tape(node, kind, type_, points, name=None, snap=None):
    """Create a tape measure of the clicked skin points (world); a circumference with snap ("auto", "horizontal",
    "vertical", "45": Shift) has its plane turned so through the first point, and needs one or two points.
    -> the tape."""
    if kind not in KINDS or type_ not in TYPES[kind]:
        raise ValueError("a %s tape is %s" % (kind, " / ".join(TYPES.get(kind, ()))))
    need = {"circ": 1 if snap else 3, "line": 2, "height": 1}[kind]
    pts = np.asarray(points, dtype=float).reshape(-1, 3)
    if len(pts) < need:
        raise ValueError("%s needs %d points" % (KIND_NAMES[kind], need))
    if kind == "height":
        pts = pts[:1]
    local = (pts - _offset(node)).round(7).tolist()

    def fn(d):
        t = {"id": d["nextid"], "kind": kind, "type": type_, "pts": local, "show": True}
        if kind == "circ" and snap:
            t["snap"] = snap
        d["nextid"] += 1
        t["name"] = name or "%s %d" % (KIND_NAMES[kind], t["id"])
        d["tapes"].append(t)
        return t
    return edit_tapes(node, "Create " + KIND_NAMES[kind], fn)


def _tape(d, tid):
    t = next((t for t in d["tapes"] if t["id"] == tid), None)
    if t is None:
        raise ValueError("no tape %s" % tid)
    return t


def set_tape(node, tid, **values):
    """Edit Measurement: name, type (Basic / Surface; a line also Straight), show.  -> the tape."""
    def fn(d):
        t = _tape(d, tid)
        for k, v in values.items():
            if k == "type" and v not in TYPES[t["kind"]]:
                raise ValueError("a %s tape is %s" % (t["kind"], " / ".join(TYPES[t["kind"]])))
            if k not in ("name", "type", "show"):
                raise ValueError("a tape has no %s to set" % k)
            t[k] = bool(v) if k == "show" else v
        return dict(t)
    return edit_tapes(node, "Edit Measurement", fn)


def switch_type(node, tid):
    """Change Tape Measure Type: Basic <-> Surface.  -> the new type."""
    t = _tape(load_tapes(node), tid)
    new = {"basic": "surface", "surface": "basic", "straight": "basic"}[t["type"]] if t["kind"] != "height" else "straight"
    set_tape(node, tid, type=new)
    return new


def mirror_tape(node, tid):
    """Duplicate Symmetrically (MD's right mouse button menu): a copy of the tape mirrored in the avatar's plane of
    symmetry (its local x = 0).  -> the copy."""
    def fn(d):
        t = _tape(d, tid)
        c = dict(t, id=d["nextid"], pts=[[-p[0], p[1], p[2]] for p in t["pts"]], name="%s (Mirrored)" % t["name"])
        d["nextid"] += 1
        d["tapes"].append(c)
        return dict(c)
    return edit_tapes(node, "Duplicate Tape Symmetrically", fn)


def delete_tapes(node, tids):
    def fn(d):
        before = len(d["tapes"])
        d["tapes"] = [t for t in d["tapes"] if t["id"] not in set(tids)]
        return before - len(d["tapes"])
    return edit_tapes(node, "Delete Tape Measure", fn)


def show_all(node, on):
    """Show/Hide All Tape Measure: the node's Show Tape Measures."""
    with hou.undos.disabler():
        node.parm("showtapes").set(int(bool(on)))
    return bool(on)


_TAPES = {}


def evaluate_tape(mesh, t, offset=(0.0, 0.0, 0.0)):
    """{"length": of its type, "lengths": {type: length}, "path": points drawn (K,3), "closed", "pts": its points now
    (world, on the skin)} of a tape on the skin mesh."""
    pts = np.asarray(t["pts"], dtype=float).reshape(-1, 3) + np.asarray(offset, dtype=float)
    pts, _ = closest(mesh, pts)                         # on the skin as it is now
    if t["kind"] == "height":
        p = pts[0]
        return {"length": float(p[1]), "lengths": {"straight": float(p[1])}, "path": np.array([p, [p[0], 0.0, p[2]]]), "closed": False, "pts": pts}
    if t["kind"] == "circ":
        c, n = plane_of(pts, t.get("snap"))
        got = circumference(mesh, c, n, near=pts[:1] if t.get("snap") else pts)
        if got is None:
            return {"length": 0.0, "lengths": {"basic": 0.0, "surface": 0.0}, "path": pts, "closed": False, "pts": pts}
        path = got["hull"] if t["type"] == "basic" else got["loop"]
        return {"length": got[t["type"]], "lengths": {"basic": got["basic"], "surface": got["surface"]}, "path": path, "closed": got["closed"], "pts": pts}
    got = line_lengths(mesh, pts)
    return {"length": got[t["type"]], "lengths": {k: got[k] for k in ("basic", "surface", "straight")}, "path": got["paths"][t["type"]], "closed": False, "pts": pts}


def tapes_now(node):
    """[(tape, evaluate_tape)] of the node's tapes on its skin now (cached by the skin and the tapes)."""
    mesh = skin_mesh(node)
    off = _offset(node)
    out = []
    for t in load_tapes(node)["tapes"]:
        k = (id(mesh), json.dumps(t, sort_keys=True), tuple(off))
        if k not in _TAPES:
            if len(_TAPES) > 256:
                _TAPES.clear()
            _TAPES[k] = evaluate_tape(mesh, t, off)
        out.append((t, _TAPES[k]))
    return out


def tape_lengths(node):
    """{name: length of its type} of a Garment Avatar's tapes."""
    return {t["name"]: e["length"] for t, e in tapes_now(node)}


def all_tapes():
    """[(Garment Avatar node, tape, length)] of every Garment Avatar in the scene."""
    out = []
    for n in hou.nodeType(hou.sopNodeTypeCategory(), "garment_avatar").instances():
        try:
            out += [(n, t, e["length"]) for t, e in tapes_now(n)]
        except (hou.Error, ValueError):
            continue
    return out


def _polyline(geo, pts, closed, attrs):
    made = geo.createPoints([tuple(float(c) for c in q) for q in pts])
    pr = geo.createPolygon(is_closed=bool(closed))
    for p in made:
        pr.addVertex(p)
    for k, v in attrs.items():
        pr.setAttribValue(k, v)
    return pr


def cook_tapes(py):
    """Garment Avatar's third output (python SOP `tapes`): the shown tape measures on the skin (prims tapeid,
    tapename, tapekind, tapetype, length, Cd; a height's floor square too), after Show Tape Measures."""
    geo, node = py.geometry(), py.parent()
    geo.clear()
    for name, default in (("tapeid", -1), ("tapename", ""), ("tapekind", ""), ("tapetype", ""), ("length", 0.0), ("Cd", (1.0, 1.0, 1.0))):
        geo.addAttrib(hou.attribType.Prim, name, default)
    if not node.evalParm("showtapes"):
        return
    mesh = mesh_of_geo(py.inputs()[0].geometry())
    off = _offset(node)
    for t in load_tapes(node)["tapes"]:
        if not t.get("show", True):
            continue
        k = (id(mesh), json.dumps(t, sort_keys=True), tuple(off))
        e = _TAPES.get(k) or _TAPES.setdefault(k, evaluate_tape(mesh, t, off))
        attrs = {"tapeid": int(t["id"]), "tapename": t["name"], "tapekind": t["kind"], "tapetype": t["type"], "length": float(e["length"]),
                 "Cd": COLORS[(t["kind"], t["type"])]}
        _polyline(geo, e["path"], e["closed"], attrs)
        if t["kind"] == "height":
            p, h = e["pts"][0], FLOOR_SIZE / 2
            sq = [(p[0] - h, 0.0, p[2] - h), (p[0] + h, 0.0, p[2] - h), (p[0] + h, 0.0, p[2] + h), (p[0] - h, 0.0, p[2] + h)]
            _polyline(geo, sq, True, dict(attrs, Cd=FLOOR))


# ==== the pattern: Match Length to Avatar Tape
def match_length(pattern, panel, run, length, fixed="end"):
    """The segment `run` of the panel takes a tape's length (garment_pattern.set_length).  -> the new length."""
    import garment_pattern as gp
    panels, nextid = gp.load(pattern)
    p = next((q for q in panels if q["name"] == panel), None)
    if p is None:
        raise ValueError("no panel %s" % panel)
    gp.set_length(p, run, float(length), fixed)
    with hou.undos.group("Garment Pattern: Match Length to Avatar Tape"):
        gp.store(pattern, panels, nextid)
    return gp.edge_length(p, run)


# ==== garment measures (Garment Sim)
def _measures_parm(node):
    p = node.parm("measures3d")
    if p is None:
        raise ValueError("%s has no garment measures (not a Garment Sim)" % node.path())
    return p


def load_measures(node):
    raw = {}
    text = _measures_parm(node).eval()
    if text:
        try:
            raw = json.loads(text)
        except ValueError:
            raw = {}
    items = [dict(copy.deepcopy(MEASURE), **m) for m in raw.get("items", []) if "id" in m]
    return {"nextid": max([int(raw.get("nextid", 1))] + [m["id"] + 1 for m in items]), "items": items}


def edit_measures(node, label, fn):
    data = load_measures(node)
    out = fn(data)
    with hou.undos.group("Garment Sim: " + label):
        _measures_parm(node).set(json.dumps(data, separators=(",", ":")))
    return out


def garment_mesh(geo):
    """(Mesh of the garment with its sewn points welded, cloth arrays of garment_objtrim.cloth) of Garment Sim's output."""
    import garment_objtrim
    cl = garment_objtrim.cloth(geo)
    n = len(cl["P"])
    root = np.arange(n)

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for i in range(geo.attribValue("numseams") if geo.findGlobalAttrib("numseams") is not None else 0):
        groups = [geo.findPointGroup(geo.attribValue("seam%d_%s" % (i, s))) if geo.findGlobalAttrib("seam%d_%s" % (i, s)) is not None else None for s in "ab"]
        if None in groups:
            continue
        for p, q in zip(*[[x.number() for x in g.points()] for g in groups]):
            a, b = find(p), find(q)
            if a != b:
                root[max(a, b)] = min(a, b)
    root = np.array([find(i) for i in range(n)])
    return mesh_of(cl["P"], root[cl["tris"]]), cl


def measure_points(cl, m):
    """The measure's points on the cloth now (world), None when one is off the cloth."""
    import garment_objtrim
    out = []
    for q in m["pts"]:
        f = garment_objtrim.frame_at(cl, q["panel"], q["pos"])
        if f is None:
            return None
        out.append(f[0])
    return np.array(out).reshape(-1, 3)


def evaluate_measure(mesh, cl, m):
    """{"length", "path" (K,3), "closed", "pts"} of a garment measure on the cloth now."""
    X = measure_points(cl, m)
    if X is None or not len(X):
        return {"length": 0.0, "path": np.zeros((0, 3)), "closed": False, "pts": np.zeros((0, 3))}
    if m["kind"] == "straight":
        b = X[-1] if len(X) > 1 else X[0]
        if m.get("vertical"):
            b = np.array([X[0][0], b[1], X[0][2]])
        path = np.array([X[0], b])
        return {"length": float(np.linalg.norm(b - X[0])), "path": path, "closed": False, "pts": X}
    if m["kind"] == "circ":
        c, n = plane_of(X, "horizontal" if m.get("vertical") else None)
        got = circumference(mesh, c, n, near=X)
        if got is None:
            return {"length": 0.0, "path": X, "closed": False, "pts": X}
        return {"length": got["surface"], "path": got["loop"], "closed": got["closed"], "pts": X}
    parts = [X[:1]]
    for a, b in zip(X[:-1], X[1:]):
        g = geodesic(mesh, a, b)
        parts.append(g["points"][1:] if g is not None else b[None])
    path = np.vstack(parts)
    return {"length": _poly_len(path), "path": path, "closed": False, "pts": X}


def measures_now(node, geo=None):
    """[(measure, evaluate_measure)] of a Garment Sim's measures on its garment as it shows now."""
    data = load_measures(node)
    if not data["items"]:
        return []
    mesh, cl = garment_mesh(geo if geo is not None else node.geometry())
    return [(m, evaluate_measure(mesh, cl, m)) for m in data["items"]]


def add_measure(node, kind, hits, vertical=False, name=None):
    """Create 3D Garment Measure from points clicked on the garment: [(panel, (u, v))].  -> the measure."""
    if kind not in MEASURE_KINDS:
        raise ValueError("a garment measure is %s" % " / ".join(MEASURE_KINDS))
    need = {"straight": 2, "surface": 2, "circ": 1 if vertical else 3}[kind]
    if len(hits) < need:
        raise ValueError("%s needs %d points" % (kind, need))

    def fn(d):
        m = dict(copy.deepcopy(MEASURE), id=d["nextid"], kind=kind, vertical=bool(vertical),
                 pts=[{"panel": p, "pos": [float(q[0]), float(q[1])]} for p, q in hits])
        d["nextid"] += 1
        m["name"] = name or "Measure %d" % m["id"]
        d["items"].append(m)
        return m
    return edit_measures(node, "Create 3D Garment Measure", fn)


def set_measure(node, mid, name=None, length=None, square=None, circle=None):
    """Edit 3D Garment Measure: name, end square width, circle diameter, and the length of a straight measure (its
    end point moves along it to that length, onto the cloth there).  -> the measure."""
    geo = node.geometry()
    if length is not None:
        mesh, cl = garment_mesh(geo)

    def fn(d):
        m = next((x for x in d["items"] if x["id"] == mid), None)
        if m is None:
            raise ValueError("no garment measure %s" % mid)
        if name is not None:
            m["name"] = str(name)
        if square is not None:
            m["square"] = min(max(float(square), 0.0), 0.1)
        if circle is not None:
            m["circle"] = min(max(float(circle), 0.0), 0.1)
        if length is not None:
            if m["kind"] != "straight":
                raise ValueError("Length is set on a straight measure only|a %s measure's length is the garment's" % m["kind"])
            X = measure_points(cl, m)
            d_ = X[-1] - X[0]
            if m.get("vertical"):
                d_ = np.array([0.0, d_[1], 0.0])
            L = np.linalg.norm(d_)
            if L < 1e-9:
                raise ValueError("the measure has no direction")
            u, s = d_ / L, float(length)
            for _ in range(12):                         # onto the cloth: the end slides along the line until the length is right
                b, Q = _bind_point(cl, X[0] + u * s)
                got = abs(Q[1] - X[0][1]) if m.get("vertical") else float(np.linalg.norm(Q - X[0]))
                if got < 1e-9 or abs(got - float(length)) < 1e-5:
                    break
                s *= float(length) / got
            m["pts"][-1] = b
        return m
    return edit_measures(node, "Edit 3D Garment Measure", fn)


def _bind_point(cl, X):
    """({"panel", "pos"}, the point) of the cloth point nearest X (its pattern position by its triangle's weights)."""
    mesh = mesh_of(cl["P"], cl["tris"])
    Q, t = closest(mesh, [X])
    tri = cl["tris"][t[0]]
    A, B, C = cl["P"][tri]
    v0, v1, v2 = B - A, C - A, Q[0] - A
    d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
    den = d00 * d11 - d01 * d01
    v = (d11 * d20 - d01 * d21) / den if abs(den) > 1e-30 else 0.0
    w = (d00 * d21 - d01 * d20) / den if abs(den) > 1e-30 else 0.0
    uv = cl["uv"][tri]
    q = uv[0] * (1 - v - w) + uv[1] * v + uv[2] * w
    return {"panel": str(cl["patch"][tri[0]]), "pos": [float(q[0]), float(q[1])]}, Q[0]


def delete_measures(node, mids):
    def fn(d):
        before = len(d["items"])
        d["items"] = [m for m in d["items"] if m["id"] not in set(mids)]
        return before - len(d["items"])
    return edit_measures(node, "Delete 3D Garment Measure", fn)


def cook_measures(py):
    """Garment Sim's third output (python SOP `measure_3d`): the garment measures on the cloth as the solver shows it
    (lines with prims measureid, measurename, measurekind, length, Cd; end squares and circles), after Show Garment
    Measures."""
    geo, node = py.geometry(), py.parent()
    geo.clear()
    for name, default in (("measureid", -1), ("measurename", ""), ("measurekind", ""), ("length", 0.0), ("Cd", (1.0, 1.0, 1.0))):
        geo.addAttrib(hou.attribType.Prim, name, default)
    if not node.evalParm("showmeasures") or not node.evalParm("measures3d"):
        return
    src = py.inputs()[0].geometry()
    if src.findPointAttrib("pattern") is None:
        return
    for m, e in measures_now(node, src):
        if not len(e["path"]):
            continue
        attrs = {"measureid": int(m["id"]), "measurename": m["name"], "measurekind": m["kind"], "length": float(e["length"]), "Cd": MEASURE_COLORS[m["kind"]]}
        _polyline(geo, e["path"], e["closed"], attrs)
        path = e["path"]
        ends = [(path[0], path[1] - path[0]), (path[-1], path[-1] - path[-2])] if m["kind"] != "circ" and len(path) > 1 else []
        for p, d in ends:                                 # MD: a square at each end, across the line
            d = d / max(np.linalg.norm(d), 1e-12)
            _, u, v = _basis(d)
            h = m["square"] / 2
            if h > 0:
                _polyline(geo, [p + h * (su * u + sv * v) for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))], True, attrs)
        for p in e["pts"]:                                # a circle at each point
            r = m["circle"] / 2
            if r > 0:
                ang = np.linspace(0, 2 * math.pi, 16, endpoint=False)
                _polyline(geo, [p + r * (math.cos(a) * np.array([1.0, 0, 0]) + math.sin(a) * np.array([0, 0, 1.0])) for a in ang], True, attrs)
