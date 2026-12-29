"""Piping and Binding (MD: Create Piping, Edit Piping Length, Piping Property, Modify Piping Status, Show / Hide
Piping, Binding; docs/md_comparison.md rows 807 - 812).

Data: a panel's "pipings" and "bindings" (Garment Pattern, garment_pattern.PANEL_EXTRA), each on consecutive segments
of one panel (outline segments, or an internal line for a binding) and a stretch of them:
  piping   {"pid", "name", "edges": [edge ids], "range": [t0, t1] (fractions of the chain's length), "loop": True (the
           whole outline: a closed tube), "width": m (the tube's diameter, 1 - 15 mm), "pdist": m (Particle Distance,
           1 - 5 mm), "caps": [start, end] (closed ends), "fabric" (Garment Sim's Fabric List; "" Default_Fabric),
           "hide", "active" (Deactivate), "frozen" (Freeze), "mesh": "quad" | "tri"}
  binding  {"nid", "name", "edges", "range", "type": "under" | "over" | "both" (on the back, the front, wrapped round
           the edge), "width": m (1 - 50 mm a side), "length": % (50 - 200: shorter than the line it gathers it),
           "pdist": m (4 - 20 mm), "fabric", "thickness": m, "strength" (the gathering elastic's), "hide", "active",
           "frozen", "flip" (an internal line's side)}
Garment Pattern writes them resolved into garment_trim (trim_of: their lines in pattern space); Garment Sim's solver
gets their weight (the fabric's density over the tube's / band's area: point_mass_add on the cloth under them), the
frozen ones' cloth fixed (point_fixed), and a binding of Length other than 100 % gathers its line as an elastic
(garment_fabric.extra_of: "elastics", ratio = Length); Garment Sim's second output (TRIM) gets the tube swept along the
draped edge (quads or triangles, closed ends) and the binding's band folded round the edge (Under / Over / Both), in
the material slot of their fabric."""
import copy
import math

import numpy as np

import hou

import garment_pattern as gp

PIPING = {"name": "", "edges": [], "range": [0.0, 1.0], "loop": False, "width": 0.005, "pdist": 0.002, "caps": [True, True], "fabric": "",
          "hide": False, "active": True, "frozen": False, "mesh": "quad"}
BINDING = {"name": "", "edges": [], "range": [0.0, 1.0], "type": "both", "width": 0.01, "length": 100.0, "pdist": 0.005, "fabric": "",
           "thickness": 0.0005, "strength": 10.0, "hide": False, "active": True, "frozen": False, "flip": False}
RANGES = {"piping": {"width": (0.001, 0.015), "pdist": (0.001, 0.005)},
          "binding": {"width": (0.001, 0.05), "length": (50.0, 200.0), "pdist": (0.004, 0.02), "thickness": (0.0001, 0.005), "strength": (0.0, 100.0)}}
TYPES = ("under", "over", "both")
MESHES = ("quad", "tri")
LIST = {"piping": "pipings", "binding": "bindings"}
ID = {"piping": "pid", "binding": "nid"}
LABEL = {"piping": "Piping", "binding": "Binding"}
STATUS = ("delete", "redrape", "deactivate", "activate", "freeze", "unfreeze", "quad", "tri", "hide", "show", "showall")
SEGMENTS = 8                                           # around a piping tube
DEFAULT_FABRIC = gp.DEFAULT_FABRIC
ON_LINE = 6e-4                                         # m: a cloth point this near a frozen piping's line is held


# ==== the objects (pure: on a list of panels and an id counter [nextid])
def objects(panels, kind):
    return [(p, o) for p in panels for o in p.get(LIST[kind]) or ()]


def find(panels, kind, oid):
    return next(((p, o) for p, o in objects(panels, kind) if o[ID[kind]] == oid), (None, None))


def _clean(kind, o):
    for k, (lo, hi) in RANGES[kind].items():
        if k in o:
            o[k] = min(max(float(o[k]), lo), hi)
    if kind == "binding" and o.get("type") not in TYPES:
        raise ValueError("binding type: under / over / both")
    if kind == "piping" and o.get("mesh") not in MESHES:
        raise ValueError("piping mesh: quad / tri")
    if kind == "piping":
        c = o.get("caps", [True, True])
        o["caps"] = [bool(c[0]), bool(c[1])] if isinstance(c, (list, tuple)) else [bool(c), bool(c)]
    for k in ("hide", "active", "frozen", "loop", "flip"):
        if k in o:
            o[k] = bool(o[k])
    return o


def _check_props(kind, props):
    for k in props:
        if k not in (PIPING if kind == "piping" else BINDING) or k in ("edges", "range"):
            raise ValueError("%s has no property %s" % (LABEL[kind], k))


def chain_line(panels, o):
    """(panel, shape, polyline of the object's stretch [(x, y)], closed, full chain length)."""
    import garment_trim as gt, garment_fabric as gf
    panel, shape, line, _ = gt._chain(panels, o["edges"])
    L = gt._length(line)
    if o.get("loop"):
        return panel, shape, [tuple(q) for q in line], True, L
    t0, t1 = o.get("range") or (0.0, 1.0)
    return panel, shape, [tuple(q) for q in gf.sub_line(line, t0, t1)], False, L


def add(panels, counter, kind, edges, rng=(0.0, 1.0), **props):
    """Create Piping / Binding on consecutive segments of one panel (rng: the stretch, fractions of their length).
    -> the object."""
    import garment_trim as gt
    edges = [int(e) for e in (edges if isinstance(edges, (list, tuple)) else [edges])]
    _check_props(kind, {k: v for k, v in props.items() if k != "loop"})
    panel, shape, line, _ = gt._chain(panels, edges)
    if kind == "piping" and shape is not None:
        raise ValueError("Piping goes along the outline|a piping is made on outline segments")
    t0, t1 = sorted((float(rng[0]), float(rng[1])))
    if t1 - t0 < 1e-6:
        raise ValueError("%s needs a length" % LABEL[kind])
    o = copy.deepcopy(PIPING if kind == "piping" else BINDING)
    o.update({k: v for k, v in props.items() if v is not None})
    o = _clean(kind, o)
    o[ID[kind]] = gt._take(counter)
    o["edges"], o["range"] = edges, [max(0.0, t0), min(1.0, t1)]
    o["name"] = o.get("name") or "%s %d" % (LABEL[kind], o[ID[kind]])
    panel.setdefault(LIST[kind], []).append(o)
    return o


def add_loop(panels, counter, kind, panel_name, **props):
    """Create Piping (Binding) round the whole outline of a pattern: a closed loop."""
    import garment_trim as gt
    p = gt._panel(panels, panel_name)
    return add(panels, counter, kind, gt.outline_chain(p), (0.0, 1.0), loop=True, **props)


def chain_between(panels, a, b):
    """Create Piping on the 3D garment (or 2D) from a click to another on one panel's outline: a = (edge id, t),
    b = (edge id, t) -> (edge ids from a's to b's along the outline, (t0, t1) of the stretch on them)."""
    import garment_trim as gt
    owner = gp.edge_owner(panels, a[0])
    if owner is None or owner[1] is not None:
        raise ValueError("click on an outline segment")
    p = owner[0]
    ob = gp.edge_owner(panels, b[0])
    if ob is None or ob[0] is not p:
        raise ValueError("Both ends on one pattern|the second click has to be on the same pattern's outline")
    edges = gt.outline_chain(p, a[0], b[0])
    if a[0] == b[0] and b[1] < a[1]:                     # back along one edge: all the way round
        edges = gt.outline_chain(p, a[0], None) + [a[0]]
    lens = [gt._length(gt.edge_line(panels, e)[2]) for e in edges]
    total = sum(lens)
    s0 = a[1] * lens[0]
    s1 = sum(lens[:-1]) + b[1] * lens[-1]
    return edges, (s0 / max(total, 1e-12), s1 / max(total, 1e-12))


def set_props(panels, kind, ids, **values):
    """Piping / Binding Property of the objects: name, width, pdist, caps, fabric, hide, mesh (piping); type, width,
    length (%; "length_m": a length in metres instead), pdist, fabric, thickness, strength, flip (binding)."""
    out = []
    for oid in ids:
        p, o = find(panels, kind, oid)
        if o is None:
            raise ValueError("no %s %s" % (LABEL[kind], oid))
        vals = dict(values)
        if kind == "binding" and vals.get("length_m") is not None:
            L = line_length(panels, o)
            vals["length"] = 100.0 * float(vals.pop("length_m")) / max(L, 1e-9)
        vals.pop("length_m", None)
        _check_props(kind, {k: v for k, v in vals.items() if k not in ("loop",)})
        o.update({k: v for k, v in vals.items() if v is not None})
        _clean(kind, o)
        out.append(o)
    return out


def line_length(panels, o):
    """Line Length (read only): the length of the object's stretch in the pattern (m)."""
    import garment_trim as gt
    return gt._length(chain_line(panels, o)[2])


def edit_length(panels, kind, oid, length=None, drag_to=None, end="end"):
    """Edit Piping Length: the stretch's end (or start) set to `length` m from the other end, or dragged to the place
    of the chain nearest drag_to (pattern space).  -> the object."""
    import garment_trim as gt, garment_fabric as gf
    p, o = find(panels, kind, oid)
    if o is None:
        raise ValueError("no %s %s" % (LABEL[kind], oid))
    if o.get("loop"):
        raise ValueError("a loop has no ends to drag")
    _, _, line, _ = gt._chain(panels, o["edges"])
    L = gt._length(line)
    t0, t1 = o["range"]
    if drag_to is not None:
        t = float(gf._arc_param(np.asarray(drag_to, dtype=float)[None], line)[0]) / max(L, 1e-12)
    else:
        t = (t0 + float(length) / max(L, 1e-12)) if end == "end" else (t1 - float(length) / max(L, 1e-12))
    t = min(max(t, 0.0), 1.0)
    if end == "end":
        t1 = t
    else:
        t0 = t
    if abs(t1 - t0) < 1e-6:
        raise ValueError("%s needs a length" % LABEL[kind])
    o["range"] = sorted([t0, t1])
    return o


def status(panels, kind, ids, op):
    """Modify Piping (Binding) Status: delete, redrape (unfrozen, laid on the cloth as it is now), deactivate /
    activate, freeze / unfreeze, quad / tri (piping mesh), hide / show, showall.  -> the objects changed."""
    if op not in STATUS:
        raise ValueError("status: one of %s" % ", ".join(STATUS))
    if op == "showall":
        done = []
        for p, o in objects(panels, kind):
            o["hide"] = False
            done.append(o)
        return done
    done = []
    for oid in ids:
        p, o = find(panels, kind, oid)
        if o is None:
            raise ValueError("no %s %s" % (LABEL[kind], oid))
        if op == "delete":
            p[LIST[kind]].remove(o)
            if not p[LIST[kind]]:
                p.pop(LIST[kind])
        elif op == "redrape":
            o["frozen"] = False
            o["active"] = True
        elif op in ("deactivate", "activate"):
            o["active"] = op == "activate"
        elif op in ("freeze", "unfreeze"):
            o["frozen"] = op == "freeze"
        elif op in ("quad", "tri"):
            if kind != "piping":
                raise ValueError("only a piping has a quad / triangle mesh")
            o["mesh"] = op
        else:
            o["hide"] = op == "hide"
        done.append(o)
    return done


def at(panels, kind, pos, r):
    """(panel, object, distance) of the object whose line passes nearest pos (pattern space, within r), or None."""
    best = None
    for p, o in objects(panels, kind):
        try:
            line = chain_line(panels, o)[2]
        except ValueError:
            continue
        for a, b in zip(line, line[1:]):
            d, _ = gp._seg_near(pos, a, b)
            if d <= r and (best is None or d < best[2]):
                best = (p, o, d)
    return best


# ==== for Garment Pattern's garment_trim and the 2D drawing
def _side(shape, o, kind):
    """+1: the cloth is left of the line (an outline, counter-clockwise; a hole: right), -1 right."""
    if shape is None:
        return 1.0
    if shape.get("closed") and shape.get("hole"):
        return -1.0
    return -1.0 if o.get("flip") else 1.0


def resample(line, step, closed=False):
    P = np.asarray(line, dtype=float)[:, :2]
    if closed and np.linalg.norm(P[0] - P[-1]) > 1e-9:
        P = np.vstack([P, P[:1]])
    cum = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    if cum[-1] <= 0:
        return P
    n = max(int(math.ceil(cum[-1] / max(step, 1e-4))), 1 if not closed else 3)
    s = np.linspace(0.0, cum[-1], n + 1)
    Q = np.stack([np.interp(s, cum, P[:, 0]), np.interp(s, cum, P[:, 1])], axis=1)
    return Q[:-1] if closed else Q


def trim_of(panels, p):
    """The panel's pipings and bindings for garment_trim (Garment Pattern's detail garment_trim)."""
    e = {}
    for kind in ("piping", "binding"):
        rows = []
        for o in p.get(LIST[kind]) or ():
            try:
                pn, shape, line, closed, L = chain_line(panels, o)
            except ValueError:
                continue
            Q = resample(line, o["pdist"], closed)
            r = {k: copy.deepcopy(v) for k, v in o.items() if k not in ("edges", "range")}
            r.update(line=np.round(Q, 6).tolist(), closed=bool(closed), side=_side(shape, o, kind), linelength=gp_length(line))
            rows.append(r)
        if rows:
            e[LIST[kind]] = rows
    return e


def gp_length(line):
    P = np.asarray(line, dtype=float)
    return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()) if len(P) > 1 else 0.0


def elastics_of(panels, p):
    """garment_fabric's elastics of the panel's bindings whose Length is not 100 %: the line gathered to Length."""
    out = []
    for o in p.get("bindings") or ():
        if not o.get("active", True) or abs(float(o.get("length", 100.0)) - 100.0) < 1e-6:
            continue
        try:
            line = chain_line(panels, o)[2]
        except ValueError:
            continue
        out.append({"eid": -int(o["nid"]), "line": [list(q) for q in line], "strength": float(o.get("strength", BINDING["strength"])),
                    "ratio": float(o["length"])})
    return out


def lines2d(panels):
    """{"piping": [polylines], "binding": [polylines], "hidden": [...]} to draw in the pattern view: a piping's two
    sides (its width), a binding's band on the cloth."""
    import garment_trim as gt
    out = {"piping": [], "binding": [], "hidden": []}
    for kind in ("piping", "binding"):
        for p, o in objects(panels, kind):
            try:
                pn, shape, line, closed, L = chain_line(panels, o)
            except ValueError:
                continue
            if closed:
                line = list(line) + [line[0]]
            side = _side(shape, o, kind)
            if o.get("hide") or not o.get("active", True):
                out["hidden"].append(line)
                continue
            if kind == "piping":
                w = o["width"] / 2
                out["piping"] += [gt._offset(line, w), gt._offset(line, -w)]
            else:
                out["binding"] += [line, gt._offset(line, side * o["width"])]
    return out


# ==== Garment Sim: the solver's part
def solver_arrays(trim, uv, tris, patch, fabrics):
    """{"point_mass_add": (N,) kg, "point_fixed": indices} of the active pipings and bindings: the tube's (piping:
    pi x width per metre) or band's (binding: width a side, both sides for Both, Length's share) area times its fabric's
    density shared by the cloth under its line (barycentric weights of each sample), and the cloth points of the frozen
    ones' lines held."""
    uv = np.asarray(uv, dtype=float)[:, :2]
    patch = np.asarray(patch)
    N = len(uv)
    add = np.zeros(N)
    fixed = []
    dens = {f["name"]: float(f["density"]) for f in fabrics}
    import garment_trim as gt, garment_fabric as gf
    for name, e in (trim or {}).get("panels", {}).items():
        for kind in ("piping", "binding"):
            for o in e.get(LIST[kind]) or ():
                if not o.get("active", True):
                    continue
                Q = np.asarray(o["line"], dtype=float)
                if len(Q) < 2:
                    continue
                hit = gt.bind(uv, tris, patch, name, Q)
                if hit is None:
                    continue
                step = gp_length(Q if not o.get("closed") else np.vstack([Q, Q[:1]])) / max(len(Q) - (0 if o.get("closed") else 1), 1)
                d = dens.get(o.get("fabric") or DEFAULT_FABRIC, dens.get(DEFAULT_FABRIC, 300.0)) / 1000.0   # kg / m^2
                if kind == "piping":
                    per_m = d * math.pi * float(o["width"])
                else:
                    sides = 2.0 if o.get("type") == "both" else 1.0
                    per_m = d * float(o["width"]) * sides * float(o.get("length", 100.0)) / 100.0
                t, W = hit
                np.add.at(add, tris[t].reshape(-1), (W * per_m * step).reshape(-1))
                if o.get("frozen"):
                    sel = np.flatnonzero(patch == name)
                    dd, _ = gf._dist_to_line(uv[sel], np.vstack([Q, Q[:1]]) if o.get("closed") else Q)
                    fixed += sel[dd < max(ON_LINE, step)].tolist()
    return {"point_mass_add": add.astype(np.float32), "point_fixed": np.unique(np.array(fixed, dtype=np.int32))}


# ==== Garment Sim's TRIM output: the tubes and bands on the drape
def _frames(P, N, tris, hit, closed, side):
    """Points X (K,3) on the cloth along the line, their front normal n, tangent t and the in-cloth direction away
    from the cloth b (the line's outer side)."""
    import garment_trim as gt
    X, n = gt._eval(P, N, tris, hit)
    if closed:
        t = np.roll(X, -1, axis=0) - np.roll(X, 1, axis=0)
    else:
        t = np.gradient(X, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    b = np.cross(t, n) * side                         # left of the line seen from the front is cross(n, t): the cloth
    b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-12)
    return X, n, t, b


def _sweep(rings, closed, quad=True):
    """Faces joining consecutive rings of m points (each ring closed round), quads or triangles."""
    K, m = len(rings), len(rings[0])
    faces = []
    for i in range(K if closed else K - 1):
        j = (i + 1) % K
        for a in range(m):
            b = (a + 1) % m
            q = [i * m + a, i * m + b, j * m + b, j * m + a]
            faces += [q] if quad else [q[:3], [q[0], q[2], q[3]]]
    return faces


def _strip(profiles, closed, quad=True):
    """Faces joining consecutive open profiles of m points."""
    K, m = len(profiles), len(profiles[0])
    faces = []
    for i in range(K if closed else K - 1):
        j = (i + 1) % K
        for a in range(m - 1):
            q = [i * m + a, i * m + a + 1, j * m + a + 1, j * m + a]
            faces += [q] if quad else [q[:3], [q[0], q[2], q[3]]]
    return faces


def build3d(P, uv, patch, tris, trim, N, polys, show=True):
    """Add the pipings' tubes and bindings' bands to the TRIM geometry through polys(points, faces, kind, id, color,
    mslot=...) (garment_trim.build3d's).  -> {"piping": {pid: (centres (K,3), radius)}, "binding": {nid: points}}."""
    import garment_trim as gt
    info = {"piping": {}, "binding": {}}
    for name, e in (trim or {}).get("panels", {}).items():
        for kind in ("piping", "binding"):
            for o in e.get(LIST[kind]) or ():
                Q = np.asarray(o["line"], dtype=float)
                if len(Q) < 2:
                    continue
                hit = gt.bind(uv, tris, patch, name, Q)
                if hit is None:
                    continue
                closed = bool(o.get("closed"))
                X, n, t, b = _frames(P, N, tris, hit, closed, float(o.get("side", 1.0)))
                slot = o.get("fabric") or DEFAULT_FABRIC
                color = (0.85, 0.85, 0.85) if o.get("active", True) else (0.45, 0.45, 0.45)
                if kind == "piping":
                    r = float(o["width"]) / 2
                    C = X + b * (0.5 * r) + n * 0.0
                    info["piping"][o["pid"]] = (C, r)
                    if not show or o.get("hide") or not o.get("active", True):
                        continue
                    ang = np.linspace(0.0, 2 * math.pi, SEGMENTS, endpoint=False)
                    rings = [C[k] + r * (np.cos(ang)[:, None] * n[k] + np.sin(ang)[:, None] * b[k]) for k in range(len(C))]
                    pts = np.vstack(rings)
                    faces = _sweep(rings, closed, o.get("mesh", "quad") == "quad")
                    if not closed:                      # the caps: a fan round each end's centre
                        caps = o.get("caps", [True, True])
                        for end, k in ((0, 0), (1, len(C) - 1)):
                            if caps[end]:
                                c_i = len(pts)
                                pts = np.vstack([pts, C[k][None]])
                                base = k * SEGMENTS
                                for a in range(SEGMENTS):
                                    f = [c_i, base + (a + 1) % SEGMENTS, base + a]
                                    faces.append(f if end == 1 else f[::-1])
                    polys(pts, faces, "piping", o["pid"], color, mslot=slot)
                else:
                    w, th = float(o["width"]), float(o.get("thickness", BINDING["thickness"]))
                    gap = th / 2 + 0.0003
                    m = 4
                    prof = []                           # (inward distance from the edge, height along the front normal)
                    if o["type"] in ("over", "both"):
                        prof += [(w * (1 - k / m), gap) for k in range(m)]
                    arc = [(-gap * math.sin(a), gap * math.cos(a)) for a in np.linspace(0.0, math.pi, 7)]
                    if o["type"] == "over":
                        arc = arc[:4]
                    elif o["type"] == "under":
                        arc = arc[3:]
                    prof += arc
                    if o["type"] in ("under", "both"):
                        prof += [(w * k / m, -gap) for k in range(1, m + 1)]
                    profiles = [np.array([X[k] - b[k] * s + n[k] * h for s, h in prof]) for k in range(len(X))]
                    info["binding"][o["nid"]] = np.vstack(profiles)
                    if not show or o.get("hide") or not o.get("active", True):
                        continue
                    polys(np.vstack(profiles), _strip(profiles, closed, True), "binding", o["nid"], color, mslot=slot)
    return info


# ==== node-level edits (one undo step each)
def edit(node, label, fn):
    panels, nextid = gp.load(node)
    counter = [nextid]
    out = fn(panels, counter)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(node, panels, counter[0])
    return out


def node_add(node, kind, edges, rng=(0.0, 1.0), **props):
    return edit(node, "Create " + LABEL[kind], lambda P, c: add(P, c, kind, edges, rng, **props))


def node_loop(node, kind, panel, **props):
    return edit(node, "Create %s (Loop)" % LABEL[kind], lambda P, c: add_loop(P, c, kind, panel, **props))


def node_props(node, kind, ids, **values):
    return edit(node, LABEL[kind] + " Property", lambda P, c: set_props(P, kind, ids, **values))


def node_length(node, kind, oid, **kw):
    return edit(node, "Edit %s Length" % LABEL[kind], lambda P, c: edit_length(P, kind, oid, **kw))


def node_status(node, kind, ids, op):
    return edit(node, "Modify %s Status" % LABEL[kind], lambda P, c: status(P, kind, ids, op))


def set_show(node, on):
    """Show / Hide Piping (the node's display toggle: Garment Pattern or Garment Sim)."""
    parm = node.parm("showpiping")
    if parm is None:
        raise ValueError("%s has no Show Piping" % node.path())
    with hou.undos.disabler():
        parm.set(int(bool(on)))
    return bool(on)
