"""3D lines (MD: 3D Pen / 3D Pencil on the avatar, Flatten, Flattening as Straight Line, 3D Pen on the garment,
Edit 3D Pen, Styleline Editing; docs/md_comparison.md rows 671 - 681).

Avatar lines (Garment Avatar: its hidden parameter `avatarlines`, json {"nextid", "lines": [{"id", "name", "pts":
[[x, y, z], ...] (control points on the skin, avatar space: the world minus Avatar Translate), "kinds": [0 corner /
1 curve point, ...], "closed", "mode": "surface" (each span on the skin: a geodesic between two corners, a curve
through curve points pressed onto the skin) | "space" (straight / curved in space), "show", "straight" (Flattening as
Straight Line: its stretch of a flattened outline is a straight line), "sym": the id of its mirror image (Symmetric
drawing) or None, "tool": "pen" | "pencil"}]}).  Garment Avatar's seventh output draws the shown ones (cook_lines;
Show Line); its viewer state (houdini/viewer_states/garment_avatar_edit.py) draws and edits them.

Flatten: the lines cut the skin (a ribbon along each line across the skin, Boolean SOP Shatter as a verb), the skin
falls into pieces between the cuts; a piece whose border is all cut (closed by the lines) is a region.  A region is
flattened by LSCM (conformal, two border points pinned) refined by ARAP (as rigid as possible: every triangle keeps
its shape and size, dense numpy solves), with the stretches of the lines of Flattening as Straight Line held on a
straight line.  Its outline becomes a Garment Pattern panel: a corner where one line's stretch meets another's and at
the lines' own corners, curve points between.  Panels flattened together that share a line are sewn along it (Garment
Sew); Merge makes one panel of the selected regions (their shared lines kept as baselines).  Each panel keeps its
flattening map ("flatmap": pattern places, skin places and normals of the region's triangles), which Garment Arrange
uses to lay the panel back on the skin (OFFSET off it) when it has no arrangement row.

Garment lines: 3D Pen (Garment) draws baselines on the draped garment (internal shapes of kind "pen3d", baseline:
drawn, not meshed) in pattern space through garment_shape.pattern_at; Edit 3D Pen moves their points, adds points /
curve points, deletes; Cut / Cut & Sew / Symmetric Cut cut the panel along them (garment_internal.cut), Trace / Convert
make internal lines / shapes / holes of them.  Styleline Editing moves or scales an outline segment or an internal line
in 3D: the 3D move becomes a pattern move through the cloth's pattern -> 3D map at the line (its Jacobian's
pseudo-inverse), so the 2D pattern changes at once."""
import copy
import json
import math
import zlib

import numpy as np

import hou

import garment_pattern as gp
import garment_measure as gmeas

CORNER, CURVE = gp.CORNER, gp.CURVE
MODES = ("surface", "space")
LINE = {"name": "", "pts": [], "kinds": [], "closed": False, "mode": "surface", "show": True, "straight": False, "sym": None, "tool": "pen"}
SAMPLE = 0.003                                          # m: the spacing of an evaluated line
CURTAIN = 0.004                                         # m: the cutting ribbon's half height across the skin
NEAR_LINE = 0.0012                                      # m: a cut edge's ends lie this near a line
CROP = 0.03                                             # m: the skin cut is the part within this of the lines' box
MIN_REGION = 1.0e-4                                     # m^2: smaller pieces between the cuts are slivers
OFFSET = 0.006                                          # m: Garment Arrange lays a flattened panel this far off the skin
PENCIL_TOL = 0.0015                                     # m: a pencil stroke simplified within this
ARAP_ITERS = 60
PEN_SNAP = 0.008                                         # m: a 3D Pen (Garment) click this near its pattern's outline lands on it
CORNER_SNAP = 0.004                                     # m: a line's corner point marks the outline's nearest point within this
MAX_VERTS = 3000


# ==== avatar lines: storage (one undo step per edit)
def _parm(node):
    p = node.parm("avatarlines")
    if p is None:
        raise ValueError("%s has no avatar lines (not a Garment Avatar)" % node.path())
    return p


def load_lines(node):
    raw = {}
    text = _parm(node).eval()
    if text:
        try:
            raw = json.loads(text)
        except ValueError:
            raw = {}
    lines = []
    for l in raw.get("lines", []):
        if "id" not in l:
            continue
        l = dict(copy.deepcopy(LINE), **l)
        if len(l["kinds"]) != len(l["pts"]):
            l["kinds"] = [CORNER] * len(l["pts"])
        lines.append(l)
    return {"nextid": max([int(raw.get("nextid", 1))] + [l["id"] + 1 for l in lines]), "lines": lines}


def store_lines(node, data, label=None):
    text = json.dumps(data, separators=(",", ":"))
    if label:
        with hou.undos.group("Garment Avatar: " + label):
            _parm(node).set(text)
    else:
        _parm(node).set(text)


def edit_lines(node, label, fn):
    data = load_lines(node)
    out = fn(data)
    store_lines(node, data, label)
    return out


def _line(data, lid):
    l = next((l for l in data["lines"] if l["id"] == lid), None)
    if l is None:
        raise ValueError("no avatar line %s" % lid)
    return l


def _offset(node):
    return gmeas._offset(node)


def skin(node):
    return gmeas.skin_mesh(node)


def _onskin(mesh, X):
    return gmeas.closest(mesh, np.asarray(X, dtype=float).reshape(-1, 3))[0]


# ==== avatar lines: making and editing
def _new(data, pts, kinds, closed, tool, mode, name=None):
    l = dict(copy.deepcopy(LINE), id=data["nextid"], pts=np.round(np.asarray(pts, dtype=float), 7).tolist(), kinds=[int(k) for k in kinds],
             closed=bool(closed), tool=tool, mode=mode)
    l["name"] = name or "%s %d" % ("Pencil" if tool == "pencil" else "Line", l["id"])
    data["nextid"] += 1
    data["lines"].append(l)
    return l


def mirror_points(mesh, pts, off):
    """The mirror image (x -> -x about the avatar's centre plane) of skin points (avatar space), pressed onto the skin."""
    W = np.asarray(pts, dtype=float).reshape(-1, 3) + off
    W[:, 0] = 2 * off[0] - W[:, 0]
    return _onskin(mesh, W) - off


def add_line(node, points, kinds=None, closed=False, tool="pen", mode="surface", symmetric=False, name=None):
    """3D Pen (Avatar): a line through the clicked skin points (world; kinds: 0 corner / 1 curve point, Ctrl+click),
    closed when the first point was clicked again; symmetric: its mirror image too (Symmetric drawing).  mode:
    "surface" (on the skin) or "space".  -> the line (and its mirror as l["mirror"])."""
    pts = np.asarray(points, dtype=float).reshape(-1, 3)
    if len(pts) < 2:
        raise ValueError("a line needs two points")
    if mode not in MODES:
        raise ValueError("line mode: surface or space")
    kinds = list(kinds) if kinds is not None else [CORNER] * len(pts)
    if len(kinds) != len(pts):
        raise ValueError("a kind for each point")
    mesh, off = skin(node), _offset(node)
    local = (_onskin(mesh, pts) if mode == "surface" else pts) - off

    def fn(d):
        l = _new(d, local, kinds, closed, tool, mode, name)
        if symmetric:
            m = _new(d, mirror_points(mesh, local, off) if mode == "surface" else local * np.array([-1.0, 1.0, 1.0]),
                     kinds, closed, tool, mode, l["name"] + " (sym)")
            l["sym"], m["sym"] = m["id"], l["id"]
            return dict(l, mirror=m)
        return l
    return edit_lines(node, "3D Pen", fn)


def simplify(X, tol):
    """Douglas-Peucker of a polyline (K,3): the indices kept."""
    X = np.asarray(X, dtype=float)
    keep = np.zeros(len(X), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(X) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        ab = X[b] - X[a]
        L = float(ab @ ab)
        k = np.arange(a + 1, b)
        t = np.clip(((X[k] - X[a]) @ ab) / max(L, 1e-18), 0, 1) if L > 0 else np.zeros(len(k))
        d = np.linalg.norm(X[k] - (X[a] + t[:, None] * ab), axis=1)
        j = int(d.argmax())
        if d[j] > tol:
            keep[k[j]] = True
            stack += [(a, k[j]), (k[j], b)]
    return np.flatnonzero(keep)


def pencil_line(node, stroke, closed=False, symmetric=False, mode="surface"):
    """3D Pencil (Avatar): a freehand stroke (the skin points the pointer passed, world) made a line of curve points
    (Douglas-Peucker within PENCIL_TOL; corners at its ends).  -> the line."""
    X = np.asarray(stroke, dtype=float).reshape(-1, 3)
    if len(X) < 2 or np.linalg.norm(X[-1] - X[0]) + np.linalg.norm(np.diff(X, axis=0), axis=1).sum() < 0.005:
        raise ValueError("draw a longer stroke")
    keep = simplify(X, PENCIL_TOL)
    kinds = [CURVE] * len(keep)
    if not closed:
        kinds[0] = kinds[-1] = CORNER
    return add_line(node, X[keep], kinds, closed, "pencil", mode, symmetric)


def set_line(node, lid, **values):
    """Properties of a line: name, show, straight (Flattening as Straight Line), mode (surface / space), closed."""
    for k in values:
        if k not in ("name", "show", "straight", "mode", "closed"):
            raise ValueError("an avatar line has no %s" % k)
    if values.get("mode") is not None and values["mode"] not in MODES:
        raise ValueError("line mode: surface or space")

    def fn(d):
        l = _line(d, lid)
        for k, v in values.items():
            if v is not None:
                l[k] = v if k in ("name", "mode") else bool(v)
        return l
    return edit_lines(node, "Line Properties", fn)


def show_all(node, on):
    def fn(d):
        for l in d["lines"]:
            l["show"] = bool(on)
        return len(d["lines"])
    return edit_lines(node, "Show All Lines" if on else "Hide All Lines", fn)


def _sym_update(d, l, mesh, off):
    """The mirror line of l follows it (Symmetric drawing)."""
    m = next((x for x in d["lines"] if x["id"] == l.get("sym")), None)
    if m is None:
        return
    m["pts"] = np.round(mirror_points(mesh, l["pts"], off), 7).tolist() if l["mode"] == "surface" else copy.deepcopy(l["pts"])
    m["kinds"], m["closed"] = list(l["kinds"]), l["closed"]


def move_point(node, lid, k, world):
    """Edit 3D Pen: point k of the line moved to a skin point (world).  Its mirror line follows."""
    mesh, off = skin(node), _offset(node)

    def fn(d):
        l = _line(d, lid)
        if not 0 <= k < len(l["pts"]):
            raise ValueError("the line has no point %d" % k)
        q = _onskin(mesh, world)[0] if l["mode"] == "surface" else np.asarray(world, dtype=float)
        l["pts"][k] = np.round(q - off, 7).tolist()
        _sym_update(d, l, mesh, off)
        return l
    return edit_lines(node, "Move Line Point", fn)


def move_lines(node, lids, delta):
    """The gizmo of Edit 3D Pen: the lines moved by delta (world), their points pressed back onto the skin."""
    mesh, off = skin(node), _offset(node)
    delta = np.asarray(delta, dtype=float)

    def fn(d):
        out = []
        for lid in lids:
            l = _line(d, lid)
            X = np.asarray(l["pts"], dtype=float) + off + delta
            l["pts"] = np.round((_onskin(mesh, X) if l["mode"] == "surface" else X) - off, 7).tolist()
            _sym_update(d, l, mesh, off)
            out.append(l)
        return out
    return edit_lines(node, "Move Lines", fn)


def insert_point(node, lid, world, curve=False):
    """Add Point / Add Curve Point (Avatar): a point on the line where it passes nearest the skin point (world)."""
    mesh, off = skin(node), _offset(node)
    q = _onskin(mesh, world)[0]

    def fn(d):
        l = _line(d, lid)
        X, span = evaluate(mesh, l, off, spans=True)
        k = int(np.argmin(np.linalg.norm(X - q, axis=1)))
        s = int(span[k])
        l["pts"].insert(s + 1, np.round(q - off, 7).tolist())
        l["kinds"].insert(s + 1, CURVE if curve else CORNER)
        _sym_update(d, l, mesh, off)
        return s + 1
    return edit_lines(node, "Add Curve Point" if curve else "Add Point", fn)


def delete_points(node, picks):
    """Delete the points [(line id, index)]; a line left with one point is deleted."""
    def fn(d):
        by = {}
        for lid, k in picks:
            by.setdefault(lid, set()).add(k)
        gone = []
        for lid, ks in by.items():
            l = _line(d, lid)
            keep = [i for i in range(len(l["pts"])) if i not in ks]
            l["pts"] = [l["pts"][i] for i in keep]
            l["kinds"] = [l["kinds"][i] for i in keep]
            if len(l["pts"]) < 2:
                gone.append(lid)
            elif len(l["pts"]) < 3:
                l["closed"] = False
        d["lines"] = [l for l in d["lines"] if l["id"] not in gone]
        return gone
    return edit_lines(node, "Delete Points", fn)


def delete_lines(node, lids):
    def fn(d):
        before = len(d["lines"])
        d["lines"] = [l for l in d["lines"] if l["id"] not in set(lids)]
        for l in d["lines"]:
            if l.get("sym") in set(lids):
                l["sym"] = None
        return before - len(d["lines"])
    return edit_lines(node, "Delete Lines", fn)


def erase(node, stroke, radius=0.005):
    """Eraser: the parts of the lines within `radius` of the stroke (skin points, world) are rubbed out; what is left
    of a line stays as lines of its own (curve points, as the pencil makes them).  -> lines changed."""
    mesh, off = skin(node), _offset(node)
    S = np.asarray(stroke, dtype=float).reshape(-1, 3)

    def fn(d):
        changed, new = 0, []
        for l in list(d["lines"]):
            X = evaluate(mesh, l, off)
            near = np.zeros(len(X), dtype=bool)
            for a, b in zip(S, S[1:] if len(S) > 1 else S):
                ab = b - a
                t = np.clip(((X - a) @ ab) / max(float(ab @ ab), 1e-18), 0, 1)
                near |= np.linalg.norm(X - (a + t[:, None] * ab), axis=1) <= radius
            if not near.any():
                continue
            changed += 1
            d["lines"].remove(l)
            runs, cur = [], []
            for i, n_ in enumerate(near):
                if n_:
                    if len(cur) > 1:
                        runs.append(cur)
                    cur = []
                else:
                    cur.append(i)
            if len(cur) > 1:
                runs.append(cur)
            if l["closed"] and len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == len(X) - 1:
                runs = [runs[-1] + runs[0]] + runs[1:-1]
            for r in runs:
                P = X[r]
                if np.linalg.norm(np.diff(P, axis=0), axis=1).sum() < 0.004:
                    continue
                keep = simplify(P, PENCIL_TOL)
                kinds = [CURVE] * len(keep)
                kinds[0] = kinds[-1] = CORNER
                new.append(_new(d, P[keep] - off, kinds, False, "pencil", l["mode"], l["name"]))
        return changed
    return edit_lines(node, "Eraser", fn)


# ==== evaluation
_EVAL = {}


def _hermite(a, b, ma, mb, n):
    t = np.linspace(0.0, 1.0, n + 1)[:, None]
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    return h00 * a + h10 * ma + h01 * b + h11 * mb


def _resample(X, step):
    X = np.asarray(X, dtype=float)
    if len(X) < 2:
        return X
    cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))]
    if cum[-1] <= step:
        return X[[0, -1]]
    s = np.linspace(0.0, cum[-1], int(math.ceil(cum[-1] / step)) + 1)
    return np.stack([np.interp(s, cum, X[:, c]) for c in range(3)], axis=1)


def evaluate(mesh, l, off, spans=False):
    """The line's points (K,3) world (spans: and the control span of each), SAMPLE apart."""
    key = (id(mesh), len(mesh.P), json.dumps([l["pts"], l["kinds"], l["closed"], l["mode"]]), tuple(np.round(off, 7)))
    if key not in _EVAL:
        C = np.asarray(l["pts"], dtype=float).reshape(-1, 3) + off
        if l["mode"] == "surface":
            C = _onskin(mesh, C)
        n = len(C)
        kinds = l["kinds"]
        idx = list(range(n)) + ([0] if l["closed"] and n > 2 else [])
        out, sp = [C[idx[0]][None]], [np.zeros(1, dtype=int)]
        for s in range(len(idx) - 1):
            a, b = idx[s], idx[s + 1]
            curved = kinds[a] == CURVE or kinds[b] == CURVE
            if l["mode"] == "surface" and not curved:
                g = gmeas.geodesic(mesh, C[a], C[b])
                seg = _resample(g["points"], SAMPLE) if g is not None else _resample(np.array([C[a], C[b]]), SAMPLE)
            else:
                def tangent(i, j_prev, j_next):
                    if kinds[i] == CURVE and j_prev is not None and j_next is not None:
                        return (C[j_next] - C[j_prev]) / 2.0
                    return C[b] - C[a]
                prev_a = idx[s - 1] if s > 0 else (idx[-2] if l["closed"] and n > 2 else None)
                next_b = idx[s + 2] if s + 2 < len(idx) else (idx[1] if l["closed"] and n > 2 else None)
                ma = tangent(a, prev_a, b)
                mb = tangent(b, a, next_b)
                L = float(np.linalg.norm(C[b] - C[a]))
                seg = _hermite(C[a], C[b], ma, mb, max(int(math.ceil(L / SAMPLE)), 2))
                if l["mode"] == "surface":
                    seg = _onskin(mesh, seg)
            out.append(seg[1:]); sp.append(np.full(len(seg) - 1, s))
        X = np.vstack(out)
        span = np.concatenate(sp)
        if len(_EVAL) > 512:
            _EVAL.clear()
        _EVAL[key] = (X, span)
    X, span = _EVAL[key]
    return (X.copy(), span.copy()) if spans else X.copy()


def lines_now(node):
    """[(line, points (K,3) world)] of the node's lines."""
    mesh, off = skin(node), _offset(node)
    return [(l, evaluate(mesh, l, off)) for l in load_lines(node)["lines"]]


def cook_lines(py):
    """Garment Avatar's seventh output (python SOP `avatar_lines`): the shown avatar lines (prims lineid, linename,
    closed, straight, Cd) and their control points (points ctrl 1, kind), after Show Line."""
    geo, node = py.geometry(), py.parent()
    geo.clear()
    for name, default in (("lineid", -1), ("linename", ""), ("straight", 0), ("Cd", (1.0, 1.0, 1.0))):
        geo.addAttrib(hou.attribType.Prim, name, default)
    geo.addAttrib(hou.attribType.Point, "ctrl", 0)
    geo.addAttrib(hou.attribType.Point, "kind", 0)
    if node.parm("showlines") is not None and not node.evalParm("showlines"):
        return
    mesh = gmeas.mesh_of_geo(py.inputs()[0].geometry())
    off = _offset(node)
    for l in load_lines(node)["lines"]:
        if not l.get("show", True) or len(l["pts"]) < 2:
            continue
        X = evaluate(mesh, l, off)
        made = geo.createPoints([tuple(float(c) for c in q) for q in X])
        pr = geo.createPolygon(is_closed=bool(l["closed"]))
        for p in made:
            pr.addVertex(p)
        pr.setAttribValue("lineid", int(l["id"])); pr.setAttribValue("linename", l["name"]); pr.setAttribValue("straight", int(bool(l.get("straight"))))
        pr.setAttribValue("Cd", (1.0, 0.4, 0.8) if l.get("straight") else (1.0, 0.85, 0.2) if l["tool"] == "pen" else (0.4, 0.95, 1.0))
        for q, k in zip(np.asarray(l["pts"], dtype=float) + off, l["kinds"]):
            pt = geo.createPoint()
            pt.setPosition(tuple(float(c) for c in q))
            pt.setAttribValue("ctrl", 1); pt.setAttribValue("kind", int(k))


# ==== Flatten: the regions between the lines
_REG = {}


def _poly_dist(Q, lines):
    """(distance (M,), line index (M,)) of points Q to the nearest of the polylines."""
    Q = np.asarray(Q, dtype=float)
    best, which = np.full(len(Q), np.inf), np.full(len(Q), -1)
    for li, X in enumerate(lines):
        A, B = X[:-1], X[1:]
        for s in range(0, len(A), 256):
            a, b = A[s:s + 256], B[s:s + 256]
            ab = b - a
            L = np.maximum((ab * ab).sum(1), 1e-18)
            t = np.clip(((Q[:, None, :] - a[None]) * ab[None]).sum(2) / L[None], 0, 1)
            d = np.linalg.norm(Q[:, None, :] - (a[None] + t[..., None] * ab[None]), axis=2).min(1)
            w = d < best
            best[w], which[w] = d[w], li
    return best, which


def _curtains(evals, mesh):
    """Ribbons across the skin along each line (CURTAIN each side of it along the skin's normal; open lines carried a
    little past their ends) as a hou.Geometry."""
    g = hou.Geometry()
    fn = mesh.face_normals()
    pts, polys = [], []
    for l, X in evals:
        if len(X) < 2:
            continue
        X = np.asarray(X, dtype=float)
        if not l["closed"]:
            t0 = X[0] - X[1]; t1 = X[-1] - X[-2]
            X = np.vstack([X[0] + t0 / max(np.linalg.norm(t0), 1e-12) * CURTAIN, X, X[-1] + t1 / max(np.linalg.norm(t1), 1e-12) * CURTAIN])
        _, tri = gmeas.closest(mesh, X)
        N = fn[tri]
        k = max(1, min(4, len(N) // 2))
        Ns = np.array([N[max(0, i - k):i + k + 1].sum(0) for i in range(len(N))])
        Ns /= np.maximum(np.linalg.norm(Ns, axis=1, keepdims=True), 1e-12)
        m = len(X)
        base = len(pts) // 1
        pts += [tuple(q) for q in np.vstack([X - Ns * CURTAIN, X + Ns * CURTAIN])]
        closed = l["closed"] and m > 2
        for i in range(m if closed else m - 1):
            j = (i + 1) % m
            polys.append((base + i, base + j, base + m + j, base + m + i))
    if pts:
        g.createPoints(pts)
        g.createPolygons(polys)
    return g


def _verb(name, parms, inputs):
    v = hou.sopNodeTypeCategory().nodeVerb(name)
    v.setParms(parms)
    out = hou.Geometry()
    v.execute(out, inputs)
    return out


def regions_of(mesh, evals):
    """The regions the lines close on the skin.  evals: [(line, points (K,3))].  -> {"P" (V,3), "T" (M,3) the cut skin
    welded (cut edges still apart by `blocked`), "regions": [{"rid", "tris" (indices into T), "area", "lines": ids of
    the lines round it}], "label": {sorted vertex pair: line id} of the cut edges, "loops": ...}."""
    evals = [(l, np.asarray(X, dtype=float)) for l, X in evals if len(X) >= 2]
    if not evals:
        return {"P": np.zeros((0, 3)), "T": np.zeros((0, 3), dtype=np.int64), "regions": [], "lines": []}
    allX = np.vstack([X for _, X in evals])
    lo, hi = allX.min(0) - CROP, allX.max(0) + CROP
    cen = mesh.P[mesh.T].mean(1)
    keep = ((cen >= lo) & (cen <= hi)).all(1)
    T0 = mesh.T[keep]
    used, inv = np.unique(T0, return_inverse=True)
    sk = hou.Geometry()
    sk.createPoints([tuple(q) for q in mesh.P[used]])
    sk.createPolygons([tuple(int(x) for x in t) for t in inv.reshape(-1, 3)])   # the skin's own winding (Houdini's: clockwise front)
    cut = _verb("boolean::2.0", {"asurface": 1, "bsurface": 1, "booleanop": 3}, [sk, _curtains(evals, mesh)])
    tri = _verb("divide", {}, [cut])
    P = np.frombuffer(tri.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    T = []
    for pr in tri.prims():
        v = [x.point().number() for x in pr.vertices()]
        T += [(v[0], v[k], v[k + 1]) for k in range(1, len(v) - 1)]
    T = np.array(T, dtype=np.int64).reshape(-1, 3)
    # weld the points the cut split (and any coincident points of the skin's parts); the cut edges stay apart below
    _, canon, = np.unique(np.round(P / 1e-7).astype(np.int64), axis=0, return_inverse=True)
    canon = canon.reshape(-1)
    Pw = np.zeros((canon.max() + 1, 3))
    Pw[canon] = P
    T = canon[T]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    lines = [X for _, X in evals]
    dv, lv = _poly_dist(Pw, lines)
    near = dv <= NEAR_LINE
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    Es = np.sort(E, axis=1)
    tid = np.tile(np.arange(len(T)), 3)
    key = Es[:, 0] * (len(Pw) + 1) + Es[:, 1]
    order = np.argsort(key, kind="stable")
    ks = key[order]
    blocked_edge = near[Es[:, 0]] & near[Es[:, 1]]
    # union-find of the triangles over shared, unblocked edges
    parent = np.arange(len(T))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    starts = np.flatnonzero(np.r_[True, ks[1:] != ks[:-1]])
    ends = np.r_[starts[1:], len(ks)]
    for s, e in zip(starts, ends):
        if e - s < 2:
            continue
        rows = order[s:e]
        if blocked_edge[rows[0]]:
            continue
        a = find(tid[rows[0]])
        for r in rows[1:]:
            b = find(tid[r])
            if a != b:
                parent[b] = a
    comp = np.array([find(i) for i in range(len(T))])
    A3 = 0.5 * np.linalg.norm(np.cross(Pw[T[:, 1]] - Pw[T[:, 0]], Pw[T[:, 2]] - Pw[T[:, 0]]), axis=1)
    regions = []
    for c in np.unique(comp):
        sel = np.flatnonzero(comp == c)
        area = float(A3[sel].sum())
        if area < MIN_REGION:
            continue
        Ec = np.sort(np.concatenate([T[sel][:, [0, 1]], T[sel][:, [1, 2]], T[sel][:, [2, 0]]]), axis=1)
        u, cnt = np.unique(Ec, axis=0, return_counts=True)
        border = u[cnt == 1]
        if not len(border) or not (near[border[:, 0]] & near[border[:, 1]]).all():
            continue                                       # open to the skin's border or the crop: not closed by lines
        mid = (Pw[border[:, 0]] + Pw[border[:, 1]]) / 2
        _, lab = _poly_dist(mid, lines)
        regions.append({"tris": sel, "area": area, "lines": sorted({int(evals[i][0]["id"]) for i in np.unique(lab)})})
    regions.sort(key=lambda r: -r["area"])
    for k, r in enumerate(regions):
        r["rid"] = k
        r["centre"] = (Pw[T[r["tris"]]].mean(1) * A3[r["tris"], None]).sum(0) / max(r["area"], 1e-18)
    return {"P": Pw, "T": T, "regions": regions, "lines": evals, "near": near, "linev": lv}


def regions(node):
    """regions_of the node's lines on its skin (cached by the skin and the lines)."""
    mesh, off = skin(node), _offset(node)
    data = load_lines(node)
    key = (id(mesh), len(mesh.P), json.dumps(data["lines"], sort_keys=True), tuple(np.round(off, 7)))
    if key not in _REG:
        if len(_REG) > 4:
            _REG.clear()
        _REG[key] = regions_of(mesh, [(l, evaluate(mesh, l, off)) for l in data["lines"] if len(l["pts"]) >= 2])
    return _REG[key]


def region_at(node, world):
    """The id of the region under a skin point (world), or None."""
    R = regions(node)
    if not R["regions"]:
        return None
    q = np.asarray(world, dtype=float)
    best = None
    for r in R["regions"]:
        C = R["P"][R["T"][r["tris"]]].mean(1)
        d = float(np.linalg.norm(C - q, axis=1).min())
        if best is None or d < best[0]:
            best = (d, r["rid"])
    return best[1] if best is not None and best[0] < 0.02 else None


def region_lines(node, rid):
    """Outline polylines (world) of a region, for drawing it lit."""
    R = regions(node)
    r = next(x for x in R["regions"] if x["rid"] == rid)
    T = R["T"][r["tris"]]
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    u, c = np.unique(E, axis=0, return_counts=True)
    return [R["P"][e] for e in u[c == 1]]


# ==== Flatten: one region to the plane
def _local_frames(V, F):
    """Each triangle in its own plane: (x1, x2, y2) of its corners (0, 0), (x1, 0), (x2, y2)."""
    e1, e2 = V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]
    x1 = np.linalg.norm(e1, axis=1)
    ex = e1 / np.maximum(x1, 1e-18)[:, None]
    n = np.cross(e1, e2)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
    ey = np.cross(n, ex)
    return np.stack([np.zeros(len(F)), np.zeros(len(F)), x1, np.zeros(len(F)), (e2 * ex).sum(1), (e2 * ey).sum(1)], axis=1).reshape(-1, 3, 2)


def lscm(V, F, pins, iters=6000, tol=1e-11):
    """Least squares conformal map of a disc (V (n,3), F (m,3)) with two pinned points {index: (u, v)}: -> (n, 2).
    The normal equations by preconditioned conjugate gradients (matrix-free)."""
    n, m = len(V), len(F)
    X = _local_frames(V, F)
    A2 = (X[:, 1, 0] - X[:, 0, 0]) * (X[:, 2, 1] - X[:, 0, 1]) - (X[:, 2, 0] - X[:, 0, 0]) * (X[:, 1, 1] - X[:, 0, 1])
    A2 = np.where(np.abs(A2) < 1e-18, 1e-18, A2)
    G = np.zeros((m, 2, 3))                            # gradient of each corner's hat function
    for j in range(3):
        e = X[:, (j + 2) % 3] - X[:, (j + 1) % 3]
        G[:, 0, j], G[:, 1, j] = -e[:, 1] / A2, e[:, 0] / A2
    w = np.sqrt(np.abs(A2) / 2)[:, None]
    # residuals of Cauchy-Riemann, grad v = R90 grad u: v_x + u_y and v_y - u_x; unknowns [u (n), v (n)]
    cols = np.concatenate([F, F + n], axis=1)
    v0 = np.concatenate([G[:, 1, :], G[:, 0, :]], axis=1) * w
    v1 = np.concatenate([-G[:, 0, :], G[:, 1, :]], axis=1) * w

    def AtA(x):
        y0, y1 = (v0 * x[cols]).sum(1), (v1 * x[cols]).sum(1)
        out = np.zeros(2 * n)
        np.add.at(out, cols, v0 * y0[:, None] + v1 * y1[:, None])
        return out
    diag = np.zeros(2 * n)
    np.add.at(diag, cols, v0 ** 2 + v1 ** 2)
    fixed = np.zeros(2 * n, dtype=bool)
    x = np.zeros(2 * n)
    for i, (u, v) in pins.items():
        fixed[i] = fixed[i + n] = True
        x[i], x[i + n] = u, v
    free = ~fixed
    # a first guess: each point at its share along the two pins' line (their projection)
    (ia, pa), (ib, pb) = list(pins.items())[:2]
    d = V[ib] - V[ia]
    t = ((V - V[ia]) @ d) / max(float(d @ d), 1e-18)
    x[:n][free[:n]] = (pa[0] + t * (pb[0] - pa[0]))[free[:n]]
    r = -AtA(x)
    r[fixed] = 0.0
    Minv = np.where(diag > 1e-30, 1.0 / np.maximum(diag, 1e-30), 0.0)
    z = r * Minv
    p = z.copy()
    rz = float(r @ z)
    r0 = math.sqrt(float(r @ r)) or 1.0
    for _ in range(iters):
        Ap = AtA(p)
        Ap[fixed] = 0.0
        a = rz / max(float(p @ Ap), 1e-300)
        x += a * p
        r -= a * Ap
        if math.sqrt(float(r @ r)) < tol * r0:
            break
        z = r * Minv
        rz2 = float(r @ z)
        p = z + (rz2 / max(rz, 1e-300)) * p
        rz = rz2
    return np.stack([x[:n], x[n:]], axis=1)


def arap(V, F, U, straight=(), iters=ARAP_ITERS, weight=1.0e4):
    """As rigid as possible from U (n, 2): local rotations / global cotangent solve, one point pinned.  straight:
    [array of point indices] each held on a straight line (the line through its two ends, refitted each round)."""
    n = len(V)
    X = _local_frames(V, F)
    cot = np.zeros((len(F), 3))
    for j in range(3):                                  # the cotangent of the angle at corner j weighs the edge across it
        a, b, c = X[:, j], X[:, (j + 1) % 3], X[:, (j + 2) % 3]
        u_, v_ = b - a, c - a
        cr = u_[:, 0] * v_[:, 1] - u_[:, 1] * v_[:, 0]
        cot[:, j] = (u_ * v_).sum(1) / np.maximum(np.abs(cr), 1e-18)
    cot = np.clip(cot, 1e-3, 1e3) / 2
    L = np.zeros((n, n))
    for j in range(3):
        i_, k_ = F[:, (j + 1) % 3], F[:, (j + 2) % 3]
        np.add.at(L, (i_, i_), cot[:, j]); np.add.at(L, (k_, k_), cot[:, j])
        np.add.at(L, (i_, k_), -cot[:, j]); np.add.at(L, (k_, i_), -cot[:, j])
    pin = int(np.argmin(np.linalg.norm(U - U.mean(0), axis=1)))
    Wd = np.zeros(n)
    lines = []                                          # (points, their 3D arc lengths): a straight line keeps its length
    for idx in straight:
        idx = np.asarray(idx, dtype=int)
        Wd[idx] = weight
        lines.append((idx, np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(V[idx], axis=0), axis=1))]))
    K = L + np.diag(Wd)
    K[pin, :] = 0.0
    K[pin, pin] = 1.0
    Kinv = np.linalg.inv(K)
    U = np.asarray(U, dtype=float).copy()
    for it in range(iters):
        # local: the rotation nearest each triangle's map
        S = np.zeros((len(F), 2, 2))
        for j in range(3):
            i_, k_ = F[:, (j + 1) % 3], F[:, (j + 2) % 3]
            du = U[i_] - U[k_]
            dx = X[:, (j + 1) % 3] - X[:, (j + 2) % 3]
            S += cot[:, j, None, None] * du[:, :, None] * dx[:, None, :]
        Uu, _, Vt = np.linalg.svd(S)
        R = Uu @ Vt
        bad = np.linalg.det(R) < 0
        if bad.any():
            Uu[bad, :, 1] *= -1
            R[bad] = Uu[bad] @ Vt[bad]
        b = np.zeros((n, 2))
        for j in range(3):
            i_, k_ = F[:, (j + 1) % 3], F[:, (j + 2) % 3]
            dx = X[:, (j + 1) % 3] - X[:, (j + 2) % 3]
            r = cot[:, j, None] * np.einsum("tab,tb->ta", R, dx)
            np.add.at(b, i_, r); np.add.at(b, k_, -r)
        for idx, s in lines:                            # the straight lines: each point pulled to its place along the line
            b[idx] += weight * _on_line(U[idx], s)
        b[pin] = U[pin]
        U = Kinv @ b
    for idx, s in lines:                                # exactly straight at the end
        U[idx] = _on_line(U[idx], s)
    return U


def _on_line(Q, s):
    """Places along the straight line through points Q (their ends' direction, centred on them) at arc lengths s."""
    d = Q[-1] - Q[0]
    d = d / max(np.linalg.norm(d), 1e-12)
    a = Q.mean(0) - d * s.mean()
    return a + s[:, None] * d


def _loops(F):
    """Border loops (vertex index lists, in the triangles' turning) of a triangle set."""
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    have = set(map(tuple, E.tolist()))
    nxt = {}
    for a, b in E.tolist():
        if (b, a) not in have:
            nxt.setdefault(a, []).append(b)
    loops, seen = [], set()
    for a in list(nxt):
        if a in seen:
            continue
        loop, x = [], a
        while x not in seen and x in nxt:
            seen.add(x)
            loop.append(x)
            x = nxt[x][0]
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def flatten_tris(V, F, straight_runs=()):
    """LSCM + ARAP of a disc.  -> U (n, 2) with the triangles' 2D turning opposite their 3D right-hand turning
    (Houdini's clockwise front: the panel's front, counter-clockwise in pattern space, faces out of the skin)."""
    if len(V) > MAX_VERTS:
        raise ValueError("Region too fine|the region has %d points (at most %d): draw it smaller" % (len(V), MAX_VERTS))
    loops = _loops(F)
    if not loops:
        raise ValueError("Not a disc|the region has no border")
    outer = max(loops, key=len)
    B = np.array(outer)
    D = np.linalg.norm(V[B][:, None] - V[B][None], axis=2)
    i, j = np.unravel_index(int(D.argmax()), D.shape)
    U = lscm(V, F, {int(B[i]): (0.0, 0.0), int(B[j]): (float(D[i, j]), 0.0)})
    U = arap(V, F, U, straight_runs)
    a2 = (U[F[:, 1], 0] - U[F[:, 0], 0]) * (U[F[:, 2], 1] - U[F[:, 0], 1]) - (U[F[:, 2], 0] - U[F[:, 0], 0]) * (U[F[:, 1], 1] - U[F[:, 0], 1])
    if (a2 > 0).sum() > (a2 < 0).sum():
        U[:, 0] = -U[:, 0]                              # mirrored: the front out of the skin
    return U


def flat_stats(V, F, U):
    A3 = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    a2 = 0.5 * ((U[F[:, 1], 0] - U[F[:, 0], 0]) * (U[F[:, 2], 1] - U[F[:, 0], 1]) - (U[F[:, 2], 0] - U[F[:, 0], 0]) * (U[F[:, 1], 1] - U[F[:, 0], 1]))
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    l3 = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    l2 = np.linalg.norm(U[E[:, 0]] - U[E[:, 1]], axis=1)
    st = l2 / np.maximum(l3, 1e-12)
    return {"area3d": float(A3.sum()), "area2d": float(np.abs(a2).sum()), "area_err": float(abs(np.abs(a2).sum() - A3.sum()) / max(A3.sum(), 1e-18)),
            "flipped": int((a2 > 0).sum()), "edge_stretch": [float(st.min()), float(st.max()), float(np.abs(st - 1).mean())]}


def _rot2(U, ang):
    c, s = math.cos(ang), math.sin(ang)
    return U @ np.array([[c, s], [-s, c]])


# ==== Flatten: regions -> pattern panels
def _region_mesh(R, rids):
    tris = np.concatenate([next(r for r in R["regions"] if r["rid"] == k)["tris"] for k in rids])
    T = R["T"][tris]
    used, inv = np.unique(T, return_inverse=True)
    return R["P"][used], inv.reshape(-1, 3), used


def _runs(loop, V, R, used, corner_pts):
    """The outline loop cut into runs of one line each: [(line id, [loop positions])], a run broken at the lines'
    corner points too."""
    lines = R["lines"]
    mid = (V[loop] + V[np.roll(loop, -1)]) / 2
    _, lab = _poly_dist(mid, [X for _, X in lines])
    lab = np.array([lines[i][0]["id"] for i in lab])
    n = len(loop)
    # short flickers at the junctions go to the neighbours (runs of less than 3 edges)
    for _ in range(3):
        k = 0
        while k < n:
            j = k
            while j + 1 < n + k and lab[(j + 1) % n] == lab[k % n]:
                j += 1
            if j - k + 1 < 3 and len(set(lab.tolist())) > 1:
                lab[[(t % n) for t in range(k, j + 1)]] = lab[(k - 1) % n]
            k = j + 1
    starts = [k for k in range(n) if lab[k] != lab[k - 1]]
    # the lines' own corners
    if len(corner_pts):
        d = np.linalg.norm(V[loop][:, None] - corner_pts[None], axis=2)
        for c in range(len(corner_pts)):
            k = int(d[:, c].argmin())
            if d[k, c] <= CORNER_SNAP and k not in starts:
                starts.append(k)
    starts = sorted(set(starts)) or [0]
    out = []
    for a, b in zip(starts, starts[1:] + [starts[0] + n]):
        idx = [t % n for t in range(a, b + 1)]
        out.append((int(lab[a]), idx))
    return out


def _outline_points(U2, idx):
    """Pattern points of one run: its first point a corner, curve points between (Douglas-Peucker 0.4 mm, at most
    25 mm apart)."""
    P = np.c_[U2[idx], np.zeros(len(idx))]
    keep = list(simplify(P, 0.0004))
    out = []
    for a, b in zip(keep, keep[1:]):
        out.append(a)
        L = np.linalg.norm(P[b] - P[a])
        if L > 0.025:
            m = int(L // 0.025)
            out += [a + (b - a) * (s + 1) // (m + 1) for s in range(m) if a + (b - a) * (s + 1) // (m + 1) not in (a, b)]
    return out                                          # the last point is the next run's corner


def flatten(node, rids, pattern, merge=False, offset=OFFSET, sew=None, name="Flatten"):
    """Flatten the regions `rids` of Garment Avatar `node` into Garment Pattern `pattern` (MD: Flatten; Enter: each
    region a panel, Shift+Enter (merge): one panel of them all).  The lines of Flattening as Straight Line give straight
    stretches.  Panels made together that share a line are sewn along it on Garment Sew `sew` (default: the one the
    pattern feeds).  -> {"panels": [names], "seams": [rows], "stats": {name: flat_stats}}."""
    R = regions(node)
    rids = [int(r) for r in rids]
    have = {r["rid"] for r in R["regions"]}
    if not rids or any(r not in have for r in rids):
        raise ValueError("Pick a region|click inside a region closed by the lines")
    groups = [rids] if merge else [[r] for r in rids]
    data = load_lines(node)
    straight_ids = {l["id"] for l in data["lines"] if l.get("straight")}
    off = _offset(node)
    corners = []
    for l, X in R["lines"]:
        C = np.asarray(l["pts"], dtype=float).reshape(-1, 3) + off
        corners += [C[k] for k in range(len(C)) if l["kinds"][k] == CORNER]
    corners = np.array(corners).reshape(-1, 3)
    panels, nextid = gp.load(pattern)
    made, runs_of, stats = [], [], {}
    box = None
    for p in panels:
        b = gp.bbox(p["pts"]) if p["pts"] else None
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    x_at = (box[2] + 0.05) if box is not None else 0.0
    for grp in groups:
        V, F, used = _region_mesh(R, grp)
        loops = _loops(F)
        if not loops:
            raise ValueError("Not a disc|region %s has no border" % grp)
        outer = max(loops, key=lambda lp: np.linalg.norm(V[lp] - V[np.roll(lp, -1)], axis=1).sum())
        runs = _runs(np.array(outer), V, R, used, corners)
        straight = [np.array(outer)[idx] for lid, idx in runs if lid in straight_ids and len(idx) >= 3]
        U = flatten_tris(V, F, straight)
        st = flat_stats(V, F, U)
        # turn it so the skin's up (+Y) is the pattern's up
        g = np.zeros(2)
        for t in F:
            M2 = np.array([U[t[1]] - U[t[0]], U[t[2]] - U[t[0]]])
            if abs(np.linalg.det(M2)) < 1e-18:
                continue
            g += np.linalg.solve(M2, np.array([V[t[1], 1] - V[t[0], 1], V[t[2], 1] - V[t[0], 1]]))
        ang = math.atan2(g[0], g[1])
        U = _rot2(U, -ang) if np.linalg.norm(g) > 1e-12 else U
        U = U - U.min(0) + np.array([x_at, 0.0])
        x_at = U[:, 0].max() + 0.05
        # the outline: counter-clockwise in pattern space
        loop = np.array(outer)
        if gp.area([tuple(q) for q in U[loop]]) < 0:
            loop = loop[::-1]
            runs = _runs(loop, V, R, used, corners)
        pts, run_start = [], []
        for lid, idx in runs:
            run_start.append(len(pts))
            keep = _outline_points(U[loop], idx)
            for k, i in enumerate(keep):
                q = U[loop[idx[i]]]
                pts.append((float(q[0]), float(q[1]), CORNER if k == 0 else CURVE))
        before = nextid
        nm = gp._unique_name(panels, "%s_%d" % (name, len([p for p in panels if p["name"].startswith(name)]) + 1))
        nextid = gp.add_panel(panels, nextid, pts, nm)
        panel = panels[-1]
        N = np.zeros_like(V)
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        for k in range(3):
            np.add.at(N, F[:, k], -fn)                  # Houdini's clockwise front: the outward normal
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-18)
        panel["flatmap"] = {"q": np.round(U, 6).tolist(), "P": np.round(V, 6).tolist(), "N": np.round(N, 4).tolist(), "tris": F.tolist(),
                            "offset": float(offset), "anchor": [panel["pts"][0][3], panel["pts"][0][0], panel["pts"][0][1]]}
        # holes: the other border loops (regions inside this one)
        import garment_internal as gi
        for lp in loops:
            if lp is outer:
                continue
            _, nextid = gi.new_shape(panel, [(float(U[i, 0]), float(U[i, 1]), CURVE) for i in lp[::max(1, len(lp) // 24)]], nextid, True, "flathole", hole=True)
        if merge and len(grp) > 1:                      # the lines between the merged regions stay as baselines
            Fi = F
            E = np.sort(np.concatenate([Fi[:, [0, 1]], Fi[:, [1, 2]], Fi[:, [2, 0]]]), axis=1)
            u, c = np.unique(E, axis=0, return_counts=True)
            inner = u[(c == 2) & R["near"][used[u[:, 0]]] & R["near"][used[u[:, 1]]]]
            for seg in _chains(inner):
                Q = U[seg]
                keep = simplify(np.c_[Q, np.zeros(len(Q))], 0.0004)
                _, nextid = gi.new_shape(panel, [(float(Q[k, 0]), float(Q[k, 1]), CURVE if 0 < k < len(Q) - 1 else CORNER) for k in keep], nextid, False,
                                         "flatline", baseline=True)
        stats[nm] = st
        # the runs: their edge ids (the corner's id), 3D ends, line
        ids = [p[3] for p in panel["pts"]]
        for (lid, idx), s in zip(runs, run_start):
            runs_of.append({"panel": nm, "eid": ids[s], "line": lid, "a": V[loop[idx[0]]], "b": V[loop[idx[-1]]],
                            "length": float(np.linalg.norm(np.diff(V[loop[idx]], axis=0), axis=1).sum())})
        made.append(nm)
    # seams between the panels made: the same line's stretch with the same two ends
    rows = []
    for i, ra in enumerate(runs_of):
        for rb in runs_of[i + 1:]:
            if ra["panel"] == rb["panel"] or ra["line"] != rb["line"]:
                continue
            tol = max(0.015, 0.1 * min(ra["length"], rb["length"]))
            same = max(np.linalg.norm(ra["a"] - rb["a"]), np.linalg.norm(ra["b"] - rb["b"]))
            rev = max(np.linalg.norm(ra["a"] - rb["b"]), np.linalg.norm(ra["b"] - rb["a"]))
            if min(same, rev) < tol and abs(ra["length"] - rb["length"]) < 0.1 * max(ra["length"], rb["length"]):
                rows.append((ra["eid"], rb["eid"], 1 if rev < same else 0, ra["panel"], rb["panel"]))
    with hou.undos.group("Garment Pattern: Flatten"):
        gp.store(pattern, panels, nextid)
        sew = sew or gp.downstream(pattern)
        if rows and sew is not None:
            gp.add_seams(sew, rows)
    return {"panels": made, "seams": rows, "stats": stats}


def flatten_all(node, merge=False):
    """Flatten All Regions (the node's button): every region the lines close, into the node's Flatten To pattern."""
    pattern = flat_target(node)
    if pattern is None:
        raise hou.NodeError("Flatten: no Garment Pattern to add the panels to (set Flatten To)")
    rids = [r["rid"] for r in regions(node)["regions"]]
    if not rids:
        raise hou.NodeError("Flatten: the lines close no region on the skin")
    return flatten(node, rids, pattern, merge=merge)


def _chains(edges):
    """Polylines (vertex lists) of a set of undirected edges."""
    adj = {}
    for a, b in edges.tolist():
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen, out = set(), []
    for s in [v for v in adj if len(adj[v]) != 2] + list(adj):
        for nb in adj[s]:
            if (min(s, nb), max(s, nb)) in seen:
                continue
            chain, prev, cur = [s], s, nb
            seen.add((min(s, nb), max(s, nb)))
            while True:
                chain.append(cur)
                nxt = [x for x in adj[cur] if x != prev and (min(cur, x), max(cur, x)) not in seen]
                if len(adj[cur]) != 2 or not nxt:
                    break
                seen.add((min(cur, nxt[0]), max(cur, nxt[0])))
                prev, cur = cur, nxt[0]
            if len(chain) >= 2:
                out.append(chain)
    return out


def flat_target(node):
    """The Garment Pattern Flatten writes to: the node's Flatten To, else one in a chain whose Garment Sim drapes on
    this avatar, else the first Garment Pattern of the scene (None: none)."""
    path = node.evalParm("flattento") if node.parm("flattento") is not None else ""
    if path and hou.node(path) is not None:
        return hou.node(path)
    pats = hou.nodeType(hou.sopNodeTypeCategory(), "garment_pattern").instances()
    for sim in hou.nodeType(hou.sopNodeTypeCategory(), "garment_sim").instances():
        if len(sim.inputs()) > 1 and sim.inputs()[1] is not None and sim.inputs()[1].path() == node.path():
            p = gp.upstream(sim)
            if p is not None:
                return p
    return pats[0] if pats else None


# ==== Garment Arrange: a flattened panel back on the skin
def place_flat(Q, fm, shift=(0.0, 0.0)):
    """Positions (M,3) of pattern places Q (M,2) through a flattening map (its triangle holding each place, else the
    nearest one by clamped barycentrics), `offset` off the skin along its normal."""
    U = np.asarray(fm["q"], dtype=float) + np.asarray(shift, dtype=float)
    V, N, F = np.asarray(fm["P"], dtype=float), np.asarray(fm["N"], dtype=float), np.asarray(fm["tris"], dtype=np.int64)
    Q = np.asarray(Q, dtype=float)[:, :2]
    a, b, c = U[F[:, 0]], U[F[:, 1]], U[F[:, 2]]
    out = np.zeros((len(Q), 3))
    for s in range(0, len(Q), 256):
        q = Q[s:s + 256][:, None, :]
        v0, v1, v2 = b - a, c - a, q - a[None]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0[None]).sum(2), (v2 * v1[None]).sum(2)
        den = np.where(np.abs(d00 * d11 - d01 * d01) < 1e-24, 1e-24, d00 * d11 - d01 * d01)
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
        u = 1 - v - w
        bad = -np.minimum(np.minimum(u, v), w)          # how far outside each triangle
        t = bad.argmin(1)
        r = np.arange(len(t))
        W = np.clip(np.stack([u[r, t], v[r, t], w[r, t]], 1), 0, None)
        W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
        X = (V[F[t]] * W[:, :, None]).sum(1)
        n = (N[F[t]] * W[:, :, None]).sum(1)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        out[s:s + 256] = X + n * float(fm.get("offset", OFFSET))
    return out


# ==== 3D Pen (Garment), Edit 3D Pen, Styleline Editing (pattern edits from the 3D tool)
def _pattern_edit(pattern, label, fn):
    panels, nextid = gp.load(pattern)
    c = [nextid]
    out = fn(panels, c)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(pattern, panels, c[0])
    return out


def _shape(panels, sid):
    for p in panels:
        for s in p.get("internals") or ():
            if s["sid"] == sid:
                return p, s
    raise ValueError("no internal line %s" % sid)


def pen3d(pattern, hits, closed=False):
    """3D Pen (Garment): a baseline through the clicked places on the garment [(panel, (x, y), curve)] in pattern space
    (all on the first one's panel); a click within PEN_SNAP of the outline lands on it (a line from outline to
    outline cuts the pattern).  -> the shape."""
    import garment_internal as gi
    if len(hits) < 2:
        raise ValueError("a line needs two points")
    owner = hits[0][0]
    if any(h[0] != owner for h in hits):
        raise ValueError("Off the pattern|a 3D Pen line stays on one pattern (%s)" % owner)

    def fn(panels, c):
        p = next((x for x in panels if x["name"] == owner), None)
        if p is None:
            raise ValueError("no pattern %s" % owner)
        ring = gi.ring(p)
        ring = list(ring) + [ring[0]]

        def snap(q):
            d, at = min((gp._seg_near(q, a, b) for a, b in zip(ring, ring[1:])), key=lambda x: x[0])
            return at if d <= PEN_SNAP else q
        s, c[0] = gi.new_shape(p, [tuple(float(x) for x in snap(q)) + (CURVE if cv else CORNER,) for _, q, cv in hits], c[0], closed and len(hits) >= 3,
                               "pen3d", baseline=True)
        return s
    return _pattern_edit(pattern, "3D Pen", fn)


def pen3d_move(pattern, sid, k, q):
    """Edit 3D Pen: point k of the line to pattern place q (its panel's)."""
    def fn(panels, c):
        p, s = _shape(panels, sid)
        if not 0 <= k < len(s["pts"]):
            raise ValueError("the line has no point %d" % k)
        s["pts"][k][0], s["pts"][k][1] = float(q[0]), float(q[1])
        return s
    return _pattern_edit(pattern, "Edit 3D Pen", fn)


def pen3d_insert(pattern, sid, q, curve=False):
    """Add Point / Add Curve Point on a 3D Pen line nearest q."""
    def fn(panels, c):
        p, s = _shape(panels, sid)
        pts = s["pts"]
        idx = list(range(len(pts))) + ([0] if s["closed"] else [])
        best = None
        for a, b in zip(idx, idx[1:]):
            d, _ = gp._seg_near(q, pts[a], pts[b])
            if best is None or d < best[0]:
                best = (d, a)
        new = [float(q[0]), float(q[1]), CURVE if curve else CORNER, c[0]]
        c[0] += 1
        pts.insert(best[1] + 1, new)
        return new[3]
    return _pattern_edit(pattern, "Add Curve Point" if curve else "Add Point", fn)


def pen3d_delete(pattern, sids=(), points=()):
    """Delete 3D Pen lines (sids) or points [(sid, index)] (a line left with one point goes)."""
    import garment_internal as gi

    def fn(panels, c):
        gone = 0
        by = {}
        for sid, k in points:
            by.setdefault(sid, set()).add(k)
        for sid, ks in by.items():
            p, s = _shape(panels, sid)
            s["pts"] = [q for i, q in enumerate(s["pts"]) if i not in ks]
            if len(s["pts"]) < 3:
                s["closed"] = False
            if len(s["pts"]) < 2:
                gi.remove_shape(p, s); gone += 1
        for sid in sids:
            p, s = _shape(panels, sid)
            gi.remove_shape(p, s); gone += 1
        return gone
    return _pattern_edit(pattern, "Delete 3D Pen", fn)


def pen3d_convert(pattern, sid, to="line"):
    """Trace / Convert a 3D Pen line: "line" (an internal line), "shape" (closed: an internal shape), "hole"."""
    import garment_internal as gi

    def fn(panels, c):
        p, s = _shape(panels, sid)
        if to in ("shape", "hole") and not s["closed"]:
            raise ValueError("Not closed|only a closed 3D Pen line becomes an internal shape or a hole")
        s["baseline"] = False
        s["kind"] = "line" if to == "line" else "polygon"
        if to == "hole":
            gi.set_hole(s, True)
        return s
    return _pattern_edit(pattern, "Convert 3D Pen", fn)


def pen3d_cut(pattern, sid, sew=False, symmetric=False, sew_node=None):
    """Cut / Cut & Sew / Symmetric Cut along a 3D Pen line (garment_internal.cut; symmetric: the mirror line on the
    symmetric pattern too, garment_trim.sym_map).  -> (new panel names, seam rows)."""
    import garment_internal as gi, garment_trim as gt

    def fn(panels, c):
        p, s = _shape(panels, sid)
        todo = [(p, s)]
        if symmetric:
            m = gt.sym_map(panels, p["name"])
            if m is None:
                raise ValueError("No symmetric pattern|%s has no symmetric pattern" % p["name"])
            other, T = m
            pts = [(gp.apply(T, q)[0], gp.apply(T, q)[1], q[2]) for q in s["pts"]]
            s2, c[0] = gi.new_shape(other, pts, c[0], s["closed"], "pen3d")
            todo.append((other, s2))
        made, rows = [], []
        for host, shp in todo:
            shp["baseline"] = False
            new, r, c[0] = gi.cut(panels, host, shp, c[0])
            for piece in new:
                piece.pop("_gap", None)
            made += [x["name"] for x in new]
            rows += r
        return made, rows
    made, rows = _pattern_edit(pattern, "Cut & Sew" if sew else "Cut", fn)
    if sew and rows:
        sn = sew_node or gp.downstream(pattern)
        if sn is not None:
            gp.add_seams(sn, rows)
    return made, rows


def _jacobian(sim, panel, q):
    """The 3 x 2 map of pattern moves to 3D moves of the draped cloth at pattern place q of the panel."""
    import garment_trim as gt
    P, uv, patch, tris = gt.mesh_arrays(sim.geometry(0))
    hit = gt.bind(uv, tris, patch, panel, np.asarray(q, dtype=float)[None])
    if hit is None:
        raise ValueError("no cloth of %s" % panel)
    a, b, c = (int(x) for x in tris[int(hit[0][0])])
    E = np.c_[P[b] - P[a], P[c] - P[a]]
    U = np.c_[uv[b] - uv[a], uv[c] - uv[a]]
    return E @ np.linalg.inv(U)


def _style_points(panels, eid=None, sid=None):
    """The control points of an outline segment (its corners and the curve points between) or of an internal line."""
    for p in panels:
        if eid is not None:
            for run, e in gp.edges(p):
                if e == eid:
                    return p, [p["pts"][i] for i in run]
        if sid is not None:
            for s in p.get("internals") or ():
                if s["sid"] == sid:
                    return p, s["pts"]
    raise ValueError("no segment or line %s" % (eid if eid is not None else sid))


def styleline(sim, eid=None, sid=None, move3d=None, scale=None):
    """Styleline Editing: an outline segment (eid) or internal line (sid) moved by a 3D move (world, as dragged on the
    draped garment; its pattern move by the Jacobian's pseudo-inverse at the line's middle) and / or scaled about its
    middle in pattern space; the 2D pattern changes at once.  -> the pattern move (dx, dy)."""
    pattern = gp.upstream(sim)
    panels, _ = gp.load(pattern)
    p, pts = _style_points(panels, eid, sid)
    mid = np.mean([[q[0], q[1]] for q in pts], axis=0)
    d2 = np.zeros(2)
    if move3d is not None:
        J = _jacobian(sim, p["name"], mid)
        d2 = np.linalg.pinv(J) @ np.asarray(move3d, dtype=float)

    def fn(panels, c):
        p_, pts_ = _style_points(panels, eid, sid)
        for q in pts_:
            x, y = q[0] - mid[0], q[1] - mid[1]
            k = float(scale) if scale is not None else 1.0
            q[0], q[1] = float(mid[0] + x * k + d2[0]), float(mid[1] + y * k + d2[1])
        return pts_
    _pattern_edit(pattern, "Styleline Editing", fn)
    return tuple(float(x) for x in d2)
