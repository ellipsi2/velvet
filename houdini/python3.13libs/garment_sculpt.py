"""Craft on the draped garment (wave 11A; docs/md_comparison.md rows 455, 467, 474, 475, 479, 481, 482, 649): Steam,
Sculpt, Brush Pinching, Roll Up, Roll Up Selected Area, Lacing and Convert Pattern to Trim / Accessory of Garment Sim.
The 3D tool (houdini/viewer_states/garment_shape_drag.py, its Craft3D mixin in garment_craft_state.py) calls these.

Data: Garment Sim's hidden string parameter `craft` (json), by pattern position so it outlives a new mesh:
  "steam"  [{"panel", "q": [x, y], "radius" m, "amount": signed fraction (-0.2: shrink 20 %, +0.2: stretch), "focus"}]:
           each dab scales the rest shape of the cloth under it by 1 + amount x falloff (point_steam, the solver's
           steam_rest refits the pattern positions); Erase takes dabs away.
  "laces"  [{"id", "eyelets": [{"panel", "q"}, ...] in the lace's order, "length" m, "stiffness" N/m, "curvature",
           "radius" m, "style", "show"}]: the solver's lace cable through the mesh points nearest the eyelets (pulled to
           `length`), drawn as a curve through them (Garment Sim's second output: build_laces).
  "nextid"
Roll Up and Sculpt's Update Rest Shape keep the new shape with Partial Solidify (garment_pin "solid"): every mesh edge
among the points a spring to its new length, every inner edge a hinge to its new bend, so the solver holds it."""
import json
import math
import os
import zlib

import numpy as np
import hou

STEAM_MAX = 0.5                                     # a Steam dab changes the rest shape by at most this part
STEAM_RANGE = (0.4, 2.0)                            # the rest scale of a point is held to this
ROLL_GAP = 2.2                                      # a rolled layer lies this many cloth thicknesses out from the one under it
ROLL_STRENGTH = 100.0                               # the Partial Solidify strength that holds a roll
BRUSHES = ("wrinkle", "smooth", "sculpt", "flatten", "grab", "pinch", "stamp")
LACE = {"length": None, "stiffness": 300.0, "curvature": 0.15, "radius": 0.0015, "style": "custom", "show": True}
_ORIG = {}                                          # Sculpt: node path -> {point: position before the first stroke}


# ==== the data
def load(node):
    raw = {}
    parm = node.parm("craft") if node is not None else None
    if parm is not None and parm.eval():
        try:
            raw = json.loads(parm.eval())
        except ValueError:
            raw = {}
    for k in ("steam", "laces"):
        raw.setdefault(k, [])
    raw.setdefault("nextid", 1)
    return raw


def store(node, data, label):
    with hou.undos.group("Garment Sim: " + label):
        node.parm("craft").set(json.dumps(data, separators=(",", ":")))


def edit(node, label, fn):
    data = load(node)
    out = fn(data)
    store(node, data, label)
    return out


def _r(v, k=6):
    return [round(float(x), k) for x in np.asarray(v, dtype=float).reshape(-1)]


def _mesh(node):
    import garment_pin as gpin
    return gpin.mesh_now(node)


def falloff(d, radius, focus=0.5):
    """1 within focus x radius, then down to 0 at the radius (smooth)."""
    r = max(float(radius), 1e-9)
    inner = min(max(float(focus), 0.0), 0.999) * r
    t = np.clip((np.asarray(d, dtype=float) - inner) / max(r - inner, 1e-9), 0.0, 1.0)
    return 1.0 - t * t * (3.0 - 2.0 * t)


def point_normals(P, tris):
    """Area-weighted point normals (N,3) of the triangles as wound."""
    P = np.asarray(P, dtype=float)
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    n = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    acc = np.zeros_like(P)
    for k in range(3):
        np.add.at(acc, tris[:, k], n)
    return acc / np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-12)


def front_normals(M):
    """Point normals that face the front of the pattern (triangles counter-clockwise in pattern space)."""
    uv, tris = np.asarray(M["uv"], dtype=float)[:, :2], np.asarray(M["tris"], dtype=np.int64)
    t = uv[tris]
    neg = ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])) < 0
    tr = tris.copy()
    tr[neg] = tr[neg][:, [0, 2, 1]]
    return point_normals(M["P"], tr)


def outward_normals(M, idx=None):
    """Front normals turned to face away from the body (its nearest point), for each point (or idx)."""
    N = front_normals(M)
    idx = np.arange(len(N)) if idx is None else np.asarray(idx, dtype=np.int64)
    out = N[idx].copy()
    B = np.asarray(M.get("bodyP"), dtype=float).reshape(-1, 3) if M.get("bodyP") is not None else np.zeros((0, 3))
    if len(B):
        X = np.asarray(M["P"], dtype=float)[idx]
        near = np.zeros(len(X), dtype=np.int64)
        for k in range(0, len(X), 1024):
            near[k:k + 1024] = ((X[k:k + 1024, None, :] - B[None, :, :]) ** 2).sum(2).argmin(1)
        flip = ((X - B[near]) * out).sum(axis=1) < 0
        out[flip] *= -1.0
    return out


# ==== Steam
def steam(node, centre, radius, strength=0.5, mode="shrink", focus=0.5, M=None):
    """A Steam dab on the garment at `centre` (3D, on the cloth): every panel the brush (a ball of radius m) reaches
    gets a dab at its surface point nearest the centre (a pattern position, by the barycentric weights of the triangle
    it lies on), as wide as the ball's section through it (sqrt(r^2 - d^2)); "shrink" / "stretch" by strength x
    STEAM_MAX, "erase" takes the dabs under the brush away.  -> how many dabs there are."""
    import garment_measure as gm
    M = M or _mesh(node)
    P, patch, uv = np.asarray(M["P"], dtype=float), np.asarray(M["patch"]), np.asarray(M["uv"], dtype=float)[:, :2]
    tris = np.asarray(M["tris"], dtype=np.int64).reshape(-1, 3)
    c = np.asarray(centre, dtype=float).reshape(3)
    d = np.linalg.norm(P - c[None, :], axis=1)
    hits = {}                                               # panel -> (pattern position, distance) of its nearest surface point
    for n in sorted({str(x) for x in patch[d <= radius + 0.05]}):
        T = tris[(patch[tris] == n).all(axis=1)]
        if not len(T):
            continue
        Q, k = gm.closest(gm.mesh_of(P, T), c[None, :])
        dist = float(np.linalg.norm(Q[0] - c))
        if dist > radius:
            continue
        A, B, C = P[T[k[0]]]
        e1, e2, w = B - A, C - A, Q[0] - A
        d11, d12, d22, w1, w2 = e1 @ e1, e1 @ e2, e2 @ e2, w @ e1, w @ e2
        det = max(d11 * d22 - d12 * d12, 1e-30)
        b1, b2 = (d22 * w1 - d12 * w2) / det, (d11 * w2 - d12 * w1) / det
        hits[n] = ((1.0 - b1 - b2) * uv[T[k[0], 0]] + b1 * uv[T[k[0], 1]] + b2 * uv[T[k[0], 2]], dist)
    if not hits:
        raise ValueError("No cloth there|the brush does not touch the garment")

    def fn(data):
        if mode == "erase":
            gone = set()
            for n, (q, dist) in hits.items():
                for k, s in enumerate(data["steam"]):
                    if s["panel"] == n and np.linalg.norm(np.asarray(s["q"]) - q) <= radius:
                        gone.add(k)
            data["steam"] = [s for k, s in enumerate(data["steam"]) if k not in gone]
        else:
            a = float(min(max(strength, 0.0), 1.0)) * STEAM_MAX * (-1.0 if mode == "shrink" else 1.0)
            for n, (q, dist) in hits.items():
                r_ = math.sqrt(max(radius * radius - dist * dist, 0.0))
                if r_ > 1e-6:
                    data["steam"].append({"panel": n, "q": _r(q), "radius": r_, "amount": a, "focus": float(focus)})
        return len(data["steam"])
    return edit(node, "Steam" if mode != "erase" else "Erase Steam", fn)


def clear_steam(node):
    return edit(node, "Clear Steam", lambda d: d.update(steam=[]) or 0)


def point_steam(data, patch, uv):
    """(N,) rest scale of each point from the Steam dabs (1: none)."""
    patch, uv = np.asarray(patch), np.asarray(uv, dtype=float)[:, :2]
    s = np.ones(len(uv))
    for dab in data.get("steam") or ():
        sel = np.flatnonzero(patch == dab["panel"])
        if not len(sel):
            continue
        d = np.linalg.norm(uv[sel] - np.asarray(dab["q"], dtype=float)[None, :], axis=1)
        w = np.where(d <= dab["radius"], falloff(d, dab["radius"], dab.get("focus", 0.5)), 0.0)
        s[sel] *= 1.0 + float(dab["amount"]) * w
    return np.clip(s, *STEAM_RANGE)


# ==== Lacing
def lace_order(left, right, style="cross", reverse=False):
    """The eyelets of a lace through two rows (top first): "cross" (criss-cross through a bar at the top: one end
    ... L4 R3 L2 R1, the bar R1 - L1, the other end L1 R2 L3 R4 ...) or "parallel" (straight bars: L1 R1 R2 L2 L3 R3 ...); reverse: the other way along the lace."""
    n = min(len(left), len(right))
    L, R = list(left[:n]), list(right[:n])
    if style == "parallel":
        out = []
        for k in range(n):
            out += [L[k], R[k]] if k % 2 == 0 else [R[k], L[k]]
    elif style == "cross":
        a = [R[k] if k % 2 == 1 else L[k] for k in range(1, n)]     # from L1 down: R2 L3 R4 ...
        b = [L[k] if k % 2 == 1 else R[k] for k in range(1, n)]     # from R1 down: L2 R3 L4 ...
        out = b[::-1] + [R[0], L[0]] + a
    else:
        raise ValueError("style is cross or parallel")
    return out[::-1] if reverse else out


def add_lace(node, eyelets, length=None, tighten=None, stiffness=None, curvature=None, radius=None, style="custom", M=None):
    """Lacing: a lace through the eyelets ([{"panel", "q"}] in its order).  Its length: `length` m, or the path as it
    is now shortened by `tighten` percent (None: as it is).  -> the lace."""
    M = M or _mesh(node)
    if len(eyelets) < 2:
        raise ValueError("Two or more eyelets|click the holes the lace goes through, in its order")
    X = eyelet_points(M, eyelets)
    now = float(np.linalg.norm(np.diff(X, axis=0), axis=1).sum())
    L = float(length) if length is not None else now * (1.0 - float(tighten or 0.0) / 100.0)

    def fn(data):
        lace = dict(LACE, id=int(data["nextid"]), eyelets=[{"panel": e["panel"], "q": _r(e["q"])} for e in eyelets], length=L, style=style)
        for k, v in (("stiffness", stiffness), ("curvature", curvature), ("radius", radius)):
            if v is not None:
                lace[k] = float(v)
        data["nextid"] = lace["id"] + 1
        data["laces"].append(lace)
        return lace
    return edit(node, "Lacing", fn)


def set_lace(node, lid, **values):
    """A lace's length, stiffness, curvature, radius, show, or "reverse": True (the order turned round)."""
    def fn(data):
        lace = next((x for x in data["laces"] if x["id"] == lid), None)
        if lace is None:
            raise ValueError("no lace %s" % lid)
        for k, v in values.items():
            if k == "reverse":
                if v:
                    lace["eyelets"] = lace["eyelets"][::-1]
            elif k in ("length", "stiffness", "curvature", "radius"):
                lace[k] = float(v)
            elif k == "show":
                lace[k] = bool(v)
        return dict(lace)
    return edit(node, "Edit Lacing", fn)


def delete_lace(node, lid=None):
    return edit(node, "Delete Lacing", lambda d: d.update(laces=[x for x in d["laces"] if lid is not None and x["id"] != lid]) or len(d["laces"]))


def eyelet_index(M, eyelets):
    import garment_pin as gpin
    return np.array([gpin._nearest_point(np.asarray(M["patch"]), np.asarray(M["uv"], dtype=float)[:, :2], e["panel"], e["q"]) for e in eyelets], dtype=np.int64)


def eyelet_points(M, eyelets):
    idx = eyelet_index(M, eyelets)
    if (idx < 0).any():
        raise ValueError("Eyelet off the cloth|an eyelet's pattern has no mesh")
    return np.asarray(M["P"], dtype=float)[idx]


def eyelets_from_holes(pattern_node, panel):
    """Eyelets of a panel: the centres of its closed hole shapes, top (largest y) first.  -> [{"panel", "q"}]."""
    import garment_pattern as gp
    import garment_internal as gi
    panels, _ = gp.load(pattern_node)
    p = next((x for x in panels if x["name"] == panel), None)
    if p is None:
        return []
    cs = [np.mean(gi.shape_samples(s), axis=0) for s in p.get("internals") or () if s.get("hole") and s.get("closed")]
    cs.sort(key=lambda c: -c[1])
    return [{"panel": panel, "q": [float(c[0]), float(c[1])]} for c in cs]


def lace_curve(X, normals, curvature, samples=6):
    """The lace's curve through its eyelets X (K,3): each span bowed out along the mean of its ends' normals by
    curvature x its length (a quadratic Bezier)."""
    out = [X[0]]
    for k in range(len(X) - 1):
        a, b = X[k], X[k + 1]
        n = normals[k] + normals[k + 1]
        ln = np.linalg.norm(n)
        n = n / ln if ln > 1e-12 else np.zeros(3)
        c = (a + b) / 2 + n * float(curvature) * float(np.linalg.norm(b - a))
        for t in np.linspace(0, 1, samples + 1)[1:]:
            out.append((1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b)
    return np.array(out)


def build_laces(node, geo, P, patch, uv, tris):
    """Garment Sim's second output: each shown lace as an open curve (prim string `lace`, point float `width`)."""
    data = load(node)
    if not data["laces"] or (node.parm("showlaces") is not None and not node.evalParm("showlaces")):
        return 0
    M = {"P": np.asarray(P, dtype=float), "patch": np.asarray(patch), "uv": np.asarray(uv, dtype=float), "tris": np.asarray(tris, dtype=np.int64)}
    N = front_normals(M)
    if geo.findPrimAttrib("lace") is None:
        geo.addAttrib(hou.attribType.Prim, "lace", "")
    if geo.findPointAttrib("width") is None:
        geo.addAttrib(hou.attribType.Point, "width", 0.0)
    made = 0
    for lace in data["laces"]:
        if not lace.get("show", True):
            continue
        idx = eyelet_index(M, lace["eyelets"])
        if (idx < 0).any():
            continue
        C = lace_curve(M["P"][idx], N[idx], lace.get("curvature", 0.0))
        poly = geo.createPolygon(is_closed=False)
        for p in geo.createPoints([tuple(float(v) for v in q) for q in C]):
            p.setAttribValue("width", 2.0 * float(lace.get("radius", 0.0015)))
            poly.addVertex(p)
        poly.setAttribValue("lace", "lace %d" % lace["id"])
        made += 1
    return made


# ==== the solver's arrays
def solver_arrays(node, patch, uv, tris, P):
    data = load(node)
    out = {}
    if data["steam"]:
        s = point_steam(data, patch, uv)
        if np.abs(s - 1.0).max() > 1e-9:
            out["point_steam"] = s.astype(np.float32)
    if data["laces"]:
        M = {"patch": np.asarray(patch), "uv": np.asarray(uv, dtype=float)}
        pts, rng, par = [], [], []
        for lace in data["laces"]:
            idx = eyelet_index(M, lace["eyelets"])
            if (idx < 0).any() or len(idx) < 2:
                continue
            rng.append((len(pts), len(pts) + len(idx)))
            pts += idx.tolist()
            par.append((float(lace["length"]), float(lace.get("stiffness", LACE["stiffness"]))))
        if rng:
            out["lace_points"] = np.array(pts, dtype=np.int32)
            out["lace_ranges"] = np.array(rng, dtype=np.int32)
            out["lace_params"] = np.array(par, dtype=np.float32)
    return out


# ==== Sculpt
def alpha_image(path):
    """A Sculpt alpha: the image's grey level (H, W) 0 - 1, rows from the bottom; None when there is none."""
    if not path:
        return None
    import garment_craft as gcr
    img, _ = gcr._image(hou.text.expandString(path))
    if img is None:
        raise ValueError("No alpha image|%s could not be read" % path)
    return np.clip(img[:, :, :3].mean(axis=2), 0.0, 1.0)


def _alpha_at(alpha, X, c, n, t, radius):
    """The alpha's grey level under the points X: the image laid square on the brush (side 2 x radius) in its plane
    (normal n, the image's x along t); 0 off it."""
    t = t - n * (t @ n)
    if np.linalg.norm(t) < 1e-9:
        t = np.cross(n, [1.0, 0.0, 0.0] if abs(n[0]) < 0.9 else [0.0, 1.0, 0.0])
    t = t / np.linalg.norm(t)
    b = np.cross(n, t)
    u = ((X - c) @ t) / (2.0 * radius) + 0.5
    v = ((X - c) @ b) / (2.0 * radius) + 0.5
    h, w = alpha.shape
    inside = (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    out = np.zeros(len(X))
    out[inside] = alpha[np.clip((v[inside] * h).astype(int), 0, h - 1), np.clip((u[inside] * w).astype(int), 0, w - 1)]
    return out


def sculpt_step(P, tris, centre, radius, strength=0.5, focus=0.5, brush="sculpt", depth=0.01, invert=False, direction=None,
                wavelength=None, neighbours=None, alpha=None):
    """One dab of a Sculpt brush on positions P (N,3): -> (points moved, their new positions).
      wrinkle  ridges across `direction` (the stroke), `depth` high, `wavelength` apart (default radius / 2)
      smooth   toward the mean of each point's neighbours
      sculpt   out along the normal by depth (invert: in)
      flatten  onto the plane of the brushed area
      grab     moved by `direction` (the drag)
      pinch    toward the brush's centre along the surface (invert: away)
      stamp    out along the normal by depth x the alpha's grey level (no falloff: the image pressed in)
    alpha (H, W) grey levels (alpha_image): every brush's weight times the image laid on the brush (x along the
    stroke)."""
    P = np.asarray(P, dtype=float)
    c = np.asarray(centre, dtype=float)
    d = np.linalg.norm(P - c[None, :], axis=1)
    idx = np.flatnonzero(d <= radius)
    if not len(idx):
        return idx, P[idx]
    w = falloff(d[idx], radius, focus) * float(strength) if brush != "stamp" else np.full(len(idx), float(strength))
    N = point_normals(P, tris)
    if alpha is not None or brush == "stamp":
        n0 = (N[idx] * w[:, None]).sum(axis=0)
        n0 = n0 / max(np.linalg.norm(n0), 1e-12)
        if alpha is not None:
            w = w * _alpha_at(alpha, P[idx], c, n0, np.asarray(direction if direction is not None else (1.0, 0.0, 0.0), dtype=float), radius)
        else:
            w = w * (d[idx] <= radius)
    sign = -1.0 if invert else 1.0
    X = P[idx].copy()
    if brush == "sculpt":
        X += N[idx] * (sign * depth * w)[:, None]
    elif brush == "smooth":
        if neighbours is None:
            neighbours = _neighbours(len(P), tris)
        avg = np.array([P[neighbours[i]].mean(axis=0) if len(neighbours[i]) else P[i] for i in idx])
        X += (avg - X) * w[:, None]
    elif brush == "flatten":
        n = (N[idx] * w[:, None]).sum(axis=0)
        n /= max(np.linalg.norm(n), 1e-12)
        o = (X * w[:, None]).sum(axis=0) / max(w.sum(), 1e-12)
        X -= n[None, :] * (((X - o) @ n) * w)[:, None]
    elif brush == "grab":
        X += np.asarray(direction if direction is not None else (0, 0, 0), dtype=float)[None, :] * w[:, None]
    elif brush == "stamp":
        X += N[idx] * (sign * depth * w)[:, None]
    elif brush == "pinch":
        t = c[None, :] - X
        t -= N[idx] * (t * N[idx]).sum(axis=1, keepdims=True)
        X += t * (sign * 0.5 * w)[:, None]
    elif brush == "wrinkle":
        dv = np.asarray(direction if direction is not None else (1, 0, 0), dtype=float)
        lam = float(wavelength or radius / 2.0)
        across = np.cross(N[idx], dv)
        across /= np.maximum(np.linalg.norm(across, axis=1, keepdims=True), 1e-12)
        s = ((X - c[None, :]) * across).sum(axis=1)
        X += N[idx] * (sign * depth * w * np.cos(2 * math.pi * s / lam))[:, None]
    else:
        raise ValueError("brush is one of %s" % ", ".join(BRUSHES))
    return idx, X


def _neighbours(n, tris):
    nb = [set() for _ in range(n)]
    for a, b, c in np.asarray(tris, dtype=np.int64).reshape(-1, 3):
        nb[a].update((b, c)); nb[b].update((a, c)); nb[c].update((a, b))
    return [np.array(sorted(s), dtype=np.int64) for s in nb]


def sculpt(node, centre, radius, brush="sculpt", strength=0.5, focus=0.5, depth=0.01, invert=False, direction=None, wavelength=None, M=None,
           alpha=None):
    """A Sculpt dab on the garment as shown (the running solver or the Kept Shape).  The positions before the first
    dab are kept for Revert.  -> the points moved."""
    import garment_place as gpl
    M = M or _mesh(node)
    if isinstance(alpha, str):
        alpha = alpha_image(alpha)
    idx, X = sculpt_step(M["P"], M["tris"], centre, radius, strength, focus, brush, depth, invert, direction, wavelength, alpha=alpha)
    if not len(idx):
        return idx
    orig = _ORIG.setdefault(node.path(), {})
    for i, p in zip(idx, np.asarray(M["P"], dtype=float)[idx]):
        orig.setdefault(int(i), p.copy())
    gpl._put(node, M["how"], idx, X, "Sculpt (%s)" % brush)
    return idx


def revert_sculpt(node, M=None):
    """Sculpt's Revert: the sculpted points back where they were before the first dab.  -> how many."""
    import garment_place as gpl
    orig = _ORIG.pop(node.path(), {})
    if not orig:
        return 0
    M = M or _mesh(node)
    idx = np.array(sorted(orig), dtype=np.int64)
    idx = idx[idx < len(M["P"])]
    gpl._put(node, M["how"], idx, np.array([orig[int(i)] for i in idx]), "Revert Sculpt")
    return len(idx)


def update_rest(node, idx=None, strength=100.0, M=None):
    """Sculpt / Pinching: Update Rest Shape: the points (the sculpted ones by default) keep their shape as it is now
    (Partial Solidify).  -> how many points."""
    import garment_pin as gpin
    if idx is None:
        idx = np.array(sorted(_ORIG.get(node.path(), {})), dtype=np.int64)
    idx = np.asarray(idx, dtype=np.int64)
    if len(idx) < 3:
        raise ValueError("Nothing to keep|sculpt or select the cloth first")
    gpin.partial_solidify(node, idx, strength, M or _mesh(node))
    _ORIG.pop(node.path(), None)
    return len(idx)


# ==== Brush Pinching
class BrushPinch(object):
    """Brush Pinching (MD 2026.1): while the simulation runs, the brush picks up the cloth under it along the stroke and
    pulls it with the pointer.  Size (m), Focus, Strength (the weight of a picked point), Lazy Distance (the stroke
    takes a new place only after the pointer moved this far), Push Inward (m along the averaged normal, into the
    cloth), Average Radius (the normal is averaged over the cloth within it).  move() -> (points, targets, weights)
    for garment_link.send, or None while the pointer is within the lazy distance."""

    def __init__(self, P, tris, size=0.04, strength=1.0, focus=0.5, lazy=0.005, push=0.0, average=0.03):
        self.P0 = np.asarray(P, dtype=float).copy()
        self.N = point_normals(self.P0, tris)
        self.size, self.strength, self.focus, self.lazy, self.push, self.average = size, strength, focus, lazy, push, average
        self.picked = {}                                 # point -> (offset from the brush where it was picked, weight)
        self.at = None

    def _normal(self, X):
        d = np.linalg.norm(self.P0 - X[None, :], axis=1)
        sel = d <= max(self.average, 1e-6)
        n = self.N[sel].sum(axis=0) if sel.any() else self.N[int(d.argmin())]
        return n / max(np.linalg.norm(n), 1e-12)

    def start(self, X):
        self.at = np.asarray(X, dtype=float)
        self._pick(self.at)
        return self.targets(self.at)

    def _pick(self, X):
        d = np.linalg.norm(self.P0 - X[None, :], axis=1)
        for i in np.flatnonzero(d <= self.size):
            if int(i) not in self.picked:
                w = float(falloff(d[i], self.size, self.focus)) * float(self.strength)
                if w > 1e-3:
                    self.picked[int(i)] = (self.P0[i] - X, min(w, 1.0))

    def move(self, X):
        X = np.asarray(X, dtype=float)
        if self.at is not None and np.linalg.norm(X - self.at) < self.lazy:
            return None
        self.at = X
        self._pick(X)
        return self.targets(X)

    def targets(self, X):
        idx = np.array(sorted(self.picked), dtype=np.int64)
        off = np.array([self.picked[int(i)][0] for i in idx]).reshape(-1, 3)
        w = np.array([self.picked[int(i)][1] for i in idx])
        T = X[None, :] + off - self._normal(X)[None, :] * self.push
        return idx, T, w


# ==== Roll Up
def roll_heights(d, turns, width):
    """Carpet roll: a point `d` m from the rolled edge goes to height h (from that edge) on layer j (0: not rolled,
    1 the first layer over the cloth).  After `turns` rolls of `width` the cloth from 0 to turns x width is wound
    over the band [turns x width, (turns + 1) x width]."""
    d = np.asarray(d, dtype=float)
    N, w = int(turns), float(width)
    h, layer = d.copy(), np.zeros(len(d), dtype=np.int64)
    for j in range(1, N + 1):                            # band 1 the furthest from the edge: it lies right on the cloth
        lo, hi = (N - j) * w, (N - j + 1) * w
        sel = (d >= lo - 1e-12) & (d <= hi + 1e-12) & (layer == 0)
        s = hi - d[sel]
        h[sel] = N * w + s if j % 2 == 1 else (N + 1) * w - s
        layer[sel] = j
    return h, layer


def roll_targets(M, idx, d, axis2d, turns, width, inward=False, gap=0.004):
    """3D positions of points idx rolled: each to where the cloth `h - d` further along axis2d (pattern direction away
    from the edge, per point) lies now, `layer x gap` out (inward: in) from it."""
    import garment_place as gpl
    idx = np.asarray(idx, dtype=np.int64)
    h, layer = roll_heights(d, turns, width)
    uv = np.asarray(M["uv"], dtype=float)[:, :2]
    patch = np.asarray(M["patch"])
    P = np.asarray(M["P"], dtype=float)
    out = P[idx].copy()
    moved = layer > 0
    if not moved.any():
        return idx[moved], out[moved], layer[moved]
    q = uv[idx] + np.asarray(axis2d, dtype=float).reshape(-1, 2) * (h - d)[:, None]
    nrm = outward_normals(M)
    for panel in np.unique(patch[idx[moved]]):
        sel = np.flatnonzero(moved & (patch[idx] == panel))
        pp = np.flatnonzero(patch == panel)
        m = np.full(len(patch), -1, dtype=np.int64)
        m[pp] = np.arange(len(pp))
        tp = np.asarray(M["tris"], dtype=np.int64)
        tp = m[tp[np.isin(tp, pp).all(axis=1)]]
        base = gpl.surface_at(uv[pp], P[pp], tp, q[sel])
        nb = gpl.surface_at(uv[pp], nrm[pp], tp, q[sel])
        nb /= np.maximum(np.linalg.norm(nb, axis=1, keepdims=True), 1e-12)
        out[sel] = base + nb * ((-1.0 if inward else 1.0) * gap * layer[sel])[:, None]
    return idx[moved], out[moved], layer[moved]


def _line_frame(uv, line, inside_hint):
    """Distance of points uv (K,2) from a polyline and the unit direction (K,2) away from it into the panel."""
    import garment_fabric as gf
    line = np.asarray(line, dtype=float)[:, :2]
    d, _ = gf._dist_to_line(uv, line)
    best = np.full(len(uv), np.inf)
    foot = np.zeros_like(uv)
    for a, b in zip(line[:-1], line[1:]):
        e = b - a
        ee = float(e @ e)
        if ee <= 0:
            continue
        t = np.clip(((uv - a) @ e) / ee, 0.0, 1.0)
        c = a + t[:, None] * e
        dd = np.linalg.norm(uv - c, axis=1)
        m = dd < best
        best[m], foot[m] = dd[m], c[m]
    dirn = uv - foot
    ln = np.linalg.norm(dirn, axis=1, keepdims=True)
    e_all = line[-1] - line[0]
    n0 = np.array([-e_all[1], e_all[0]]) / max(np.linalg.norm(e_all), 1e-12)
    if float((np.asarray(inside_hint) - line.mean(axis=0)) @ n0) < 0:
        n0 = -n0
    dirn = np.where(ln > 1e-6, dirn / np.maximum(ln, 1e-12), n0[None, :])
    return d, dirn


def _thickness(node):
    """The Default Fabric's Collision Thickness (m) of Garment Sim, at least 1.5 mm."""
    return max(float(node.evalParm("thickness")) if node.parm("thickness") is not None else 0.0, 0.0015)


def roll_up(node, panel, line, turns=1, width=0.03, inward=False, strength=ROLL_STRENGTH, M=None):
    """Roll Up (MD 12.2): the panel's segment `line` (pattern polyline, e.g. a sleeve's or trouser leg's hem) rolled up
    `turns` (1 - 3) times by `width` (10 - 200 mm) outward (inward: to the inside) on the garment as shown; the rolled
    cloth keeps its shape (Partial Solidify of `strength`).  -> how many points moved."""
    import garment_place as gpl
    import garment_pin as gpin
    turns, width = int(turns), float(width)
    if not 1 <= turns <= 3 or not 0.01 - 1e-9 <= width <= 0.2 + 1e-9:
        raise ValueError("Roll Up: 1 - 3 times, 10 - 200 mm")
    M = M or _mesh(node)
    patch, uv = np.asarray(M["patch"]), np.asarray(M["uv"], dtype=float)[:, :2]
    sel = np.flatnonzero(patch == panel)
    if not len(sel):
        raise ValueError("no panel %s" % panel)
    d, dirn = _line_frame(uv[sel], line, uv[sel].mean(axis=0))
    near = d <= (turns + 1) * width + 1e-9
    gap = ROLL_GAP * _thickness(node)
    idx, X, layer = roll_targets(M, sel[near], d[near], dirn[near], turns, width, inward, gap)
    if not len(idx):
        raise ValueError("Nothing to roll|no cloth within %.0f mm of the segment" % (turns * width * 1000))
    gpl._put(node, M["how"], idx, X, "Roll Up")
    keep = sel[near]
    M2 = dict(M, P=np.asarray(M["P"], dtype=float).copy())
    M2["P"][idx] = X
    gpin.partial_solidify(node, keep, strength, M2)
    return len(idx)


def roll_up_area(node, idx, turns=1, axis="horizontal", inward=False, strength=ROLL_STRENGTH, M=None):
    """Roll Up Selected Area: the selected points of each panel rolled along pattern y (horizontal: from their lowest
    up) or pattern x (vertical: from their leftmost across) `turns` times, the turns' width a (turns + 1)th of the
    selection's extent, so the far band stays and the rest winds over it.  -> how many points moved."""
    import garment_place as gpl
    import garment_pin as gpin
    M = M or _mesh(node)
    idx = np.asarray(sorted(int(i) for i in idx), dtype=np.int64)
    if len(idx) < 3:
        raise ValueError("Select an area|Select Mesh first")
    patch, uv = np.asarray(M["patch"]), np.asarray(M["uv"], dtype=float)[:, :2]
    k = 1 if axis == "horizontal" else 0
    allI, allX = [], []
    for panel in np.unique(patch[idx]):
        s = idx[patch[idx] == panel]
        d = uv[s, k] - uv[s, k].min()
        E = float(d.max())
        if E <= 1e-6:
            continue
        dirn = np.zeros((len(s), 2))
        dirn[:, k] = 1.0
        i_, X_, _ = roll_targets(M, s, d, dirn, turns, E / (turns + 1), inward, ROLL_GAP * _thickness(node))
        allI.append(i_); allX.append(X_)
    if not allI:
        raise ValueError("Nothing to roll|the selection has no extent")
    I, X = np.concatenate(allI), np.concatenate(allX)
    gpl._put(node, M["how"], I, X, "Roll Up Selected Area")
    M2 = dict(M, P=np.asarray(M["P"], dtype=float).copy())
    M2["P"][I] = X
    gpin.partial_solidify(node, idx, strength, M2)
    return len(I)


# ==== Convert Pattern to Trim / Accessory
def _panel_mesh(M, panel):
    patch = np.asarray(M["patch"])
    pp = np.flatnonzero(patch == panel)
    if len(pp) < 3:
        raise ValueError("no panel %s on the garment" % panel)
    m = np.full(len(patch), -1, dtype=np.int64)
    m[pp] = np.arange(len(pp))
    t = np.asarray(M["tris"], dtype=np.int64)
    return pp, np.asarray(M["P"], dtype=float)[pp], m[t[np.isin(t, pp).all(axis=1)]]


def _out_dir(sub):
    base = hou.text.expandString("$HIP") if hou.hipFile.path() else hou.text.expandString("$HOUDINI_TEMP_DIR")
    path = os.path.join(base, sub).replace("\\", "/")
    os.makedirs(path, exist_ok=True)
    return path


def _write_obj(path, P, T):
    with open(path, "w") as f:
        f.write("# velvet: a converted pattern\n")
        for p in P:
            f.write("v %.7f %.7f %.7f\n" % tuple(p))
        for t in T:
            f.write("f %d %d %d\n" % tuple(int(x) + 1 for x in t))


def convert_to_trim(node, panel, weight=None, M=None):
    """Convert Pattern to Trim (MD 2025.1): the panel's 3D shape now becomes an OBJ trim (a file of its own, a style
    of that name) glued to the nearest cloth of another panel, with its weight (area x density by default); the panel
    is archived (Garment Pattern: Pattern Archive), so the cloth panel leaves the simulation.  -> the trim."""
    import garment_objtrim as got
    import garment_shape as gs
    import garment_craft as gcr
    M = M or _mesh(node)
    pp, X, T = _panel_mesh(M, panel)
    patch, uv = np.asarray(M["patch"]), np.asarray(M["uv"], dtype=float)[:, :2]
    other = np.flatnonzero(patch != panel)
    if not len(other):
        raise ValueError("Nothing to glue it to|the trim is glued to another pattern of the garment")
    P = np.asarray(M["P"], dtype=float)
    D = ((P[other][:, None, :] - X[None, ::max(1, len(X) // 200), :]) ** 2).sum(2).min(axis=1)
    j = int(other[int(D.argmin())])
    cl = got.cloth(node.geometry())
    f = got.frame_at(cl, str(patch[j]), uv[j])
    if f is None:
        raise ValueError("No cloth there|the cloth beside the panel could not be found")
    O, F = f
    local = (X - O) @ F                                  # trim space: columns of F are its axes
    path = "%s/%s.obj" % (_out_dir("velvet_trims"), "".join(c if c.isalnum() else "_" for c in panel))
    _write_obj(path, local, T)
    lo, hi = local.min(axis=0), local.max(axis=0)
    move = [float((lo[0] + hi[0]) / 2), float(lo[1]), float((lo[2] + hi[2]) / 2)]   # read_mesh centres it: put it back
    if weight is None:
        ua = uv[pp][T]
        area = float(np.abs(np.cross(ua[:, 1] - ua[:, 0], ua[:, 2] - ua[:, 0])).sum() / 2)
        weight = area * float(node.evalParm("density"))  # g
    style = "Trim " + panel

    def fn(d):
        got.register_file(d, style, path, units="m")
        return got.glue(d, cl, str(patch[j]), uv[j], 0.0, style=style, name=panel, move=move, skinoffset=0.0, weight=float(weight))
    trim = got.edit(node, "Convert Pattern to Trim", fn)
    pat = gs.pattern_of(node)
    if pat is not None:
        gcr.set_archived(pat, panel, True)
    return trim


def convert_to_accessory(node, panel, M=None):
    """Convert Pattern to Accessory (MD: an avatar accessory, .zacs): the panel's 3D shape now saved as a collider
    (bgeo, prim string `collider` = its name) and fed to Garment Sim's fourth input (a File node, merged with what
    was there); the panel is archived.  -> the file."""
    import garment_shape as gs
    import garment_craft as gcr
    M = M or _mesh(node)
    pp, X, T = _panel_mesh(M, panel)
    g = hou.Geometry()
    g.createPoints([tuple(float(v) for v in p) for p in X])
    pts = g.points()
    for t in T:
        poly = g.createPolygon()
        for k in t:
            poly.addVertex(pts[int(k)])
    name = "accessory_" + "".join(c if c.isalnum() else "_" for c in panel)
    g.addAttrib(hou.attribType.Prim, "collider", "")
    g.setPrimStringAttribValues("collider", [name] * len(g.prims()))
    path = "%s/%s.bgeo.sc" % (_out_dir("velvet_accessories"), name)
    g.saveToFile(path)
    parent = node.parent()
    with hou.undos.group("Garment Sim: Convert Pattern to Accessory"):
        f = parent.createNode("file", name)
        f.parm("file").set(path)
        cur = node.input(3)
        if cur is None:
            node.setInput(3, f)
        else:
            mg = parent.createNode("merge", name + "_merge")
            mg.setInput(0, cur)
            mg.setInput(1, f)
            node.setInput(3, mg)
        f.moveToGoodPosition()
        pat = gs.pattern_of(node)
        if pat is not None:
            gcr.set_archived(pat, panel, True)
    return path
