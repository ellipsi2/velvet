"""Layers and simulation state of the panels, colliders and several garments in one solver (ladder stage 4, wave 4A;
docs/md_comparison.md rows 277, 339, 390, 435, 489, 490, 492, 493, 507, 508, 564).

Per panel (Garment Pattern, garment_pattern.PANEL_EXTRA; garment_fabric.extra_of hands them to Garment Mesh and Garment
Sim through `garment_extra`):
  "layer"       int, MD's Use Layer: 0 by default, higher is further out.  The solver pushes a higher layer to the outer
                side (the front of the pattern, the back with Flip Normal) of a lower one wherever they touch
                (garment_contact vf_contact / ee_contact), from either side: a layer that started inside the one below
                it goes through to its outside.  With Cloth Against Cloth off, different layers still collide.
  "frozen"      True, MD's Freeze: the panel's points are kinematic (they do not move at all) and still collide: other
                cloth drapes over it.  Unfreeze: simulated again.
  "deactivate"  "all" (MD's Deactivate (Pattern & Sewing)): the panel is kinematic, collides with nothing (other cloth
                passes through) and its seams are not sewn; "pattern" (Deactivate (Pattern Only)): the same, but its
                seams stay sewn (the active side is held to it).  Activate: both back.
  "solidify"    0 - 100, MD's Solidify: the 3D shape captured when it was solidified (Garment Sim's hidden Solidified
                Shapes) is the panel's rest shape for this much: every inner mesh edge a hinge to its captured fold
                angle (garment_link's fold, SOLID_BEND x strength / 100 N/m at the wings) and a spring to its captured
                length (SOLID_STRETCH x strength / 100 N/m).
  "shrink"      [weft %, warp %], MD's Shrinkage Weft / Warp (100: none): the solver's rest shape of the panel scaled
                along its weft and warp (garment_link: point_shrink); the 2D pattern stays as drawn.
Per seam (Garment Sew's Inactive, MD's Deactivate / Activate Sewing Lines): an inactive seam is not sewn (drawn white).

Garment Sim's third input: more garments (each a Garment Mesh output; several packed with Pack and merged) simulated in
the same solver process and model as the first: their panels are renamed <garment>/<panel>, their seams, reinforcement
and trim carried over (cook_garments), point `garment` tells them apart; garments collide with each other even with
Cloth Against Cloth off; each garment's Layer, Freeze and Deactivate are its own pattern's.  Its fourth input: other
avatars and props, static colliders, one per prim string `collider` (Garment Avatar sets it), else per `name`, each with
Active and Collision Thickness (0 - 100 mm; the Colliders multiparm; Avatar Collision Thickness for the body)."""
import json
import math
import zlib

import numpy as np
import hou

import garment_pattern as gp

SOLID_BEND = 50.0                                   # N/m at the wings of a Solidify hinge at strength 100
SOLID_STRETCH = 200.0                               # N/m of a Solidify edge spring at strength 100
LAYER_OFFSET = 0.005                                # m: Layer Clone's offset when Garment Sim has no Layer Clone Offset
THICK_MAX = 0.1                                     # m: a collider's Collision Thickness at most (MD 0 - 100 mm)
GARMENT_SEP = "/"                                   # <garment>/<panel> of the panels of Garment Sim's other garments

MENU2D = (("layerup", "Layer + 1"), ("layerdown", "Layer - 1"), ("layerset", "Set Layer..."),
          ("freeze", "Freeze / Unfreeze"), ("deactivateall", "Deactivate (Pattern & Sewing)"),
          ("deactivatepattern", "Deactivate (Pattern Only)"), ("activate", "Activate"),
          ("shrinkage", "Shrinkage (Weft / Warp)..."), ("seamoff", "Deactivate Sewing Lines (Selected)"),
          ("seamon", "Activate Sewing Lines (Selected)"))
MENU3D = (("layerup3d", "Layer + 1"), ("layerdown3d", "Layer - 1"), ("layerclone_over", "Layer Clone (Over)"),
          ("layerclone_under", "Layer Clone (Under)"), ("freeze3d", "Freeze / Unfreeze"),
          ("deactivateall3d", "Deactivate (Pattern & Sewing)"), ("deactivatepattern3d", "Deactivate (Pattern Only)"),
          ("activate3d", "Activate"), ("solidify3d", "Solidify..."), ("unsolidify3d", "Unsolidify"),
          ("shrinkage3d", "Shrinkage (Weft / Warp)..."), ("seamsoff3d", "Deactivate Sewing Lines (Selected Patterns)"),
          ("seamson3d", "Activate Sewing Lines (Selected Patterns)"))
# 2D / 3D display: a layered panel's outline (layer > 0 or < 0) blue, frozen panels ice blue, deactivated grey,
# inactive seams white
LAYER_COLOR = (0.25, 0.55, 1.0)
FROZEN_COLOR = (0.62, 0.86, 1.0)
DEACTIVE_COLOR = (0.5, 0.5, 0.5)
INACTIVE_SEAM = (1.0, 1.0, 1.0)


# ---- the panels' state (Garment Pattern, one undo step each)
def _edit(node, label, names, fn):
    import garment_fabric as gf
    panels, nextid = gp.load(node)
    found = gf._named(panels, names)
    out = {}
    for p in found:
        out[p["name"]] = fn(p)
    with hou.undos.group(label):
        gp.store(node, panels, nextid)
    return out


def layer_of(panel):
    return int(panel.get("layer") or 0)


def set_layer(node, names, layer=None, delta=None):
    """Use Layer: the panels' layer set to `layer`, or moved by `delta`.  -> {panel: layer}."""
    def fn(p):
        v = int(layer) if layer is not None else layer_of(p) + int(delta or 0)
        if v:
            p["layer"] = v
        else:
            p.pop("layer", None)
        return v
    return _edit(node, "Use Layer", names, fn)


def set_frozen(node, names, on):
    """Freeze (on) / Unfreeze.  -> {panel: frozen}."""
    def fn(p):
        if on:
            p["frozen"] = True
        else:
            p.pop("frozen", None)
        return bool(on)
    return _edit(node, "Freeze" if on else "Unfreeze", names, fn)


def toggle_frozen(node, names):
    """Freeze the panels unless all of them are frozen, then Unfreeze.  -> True when frozen now."""
    import garment_fabric as gf
    panels, _ = gp.load(node)
    on = not all(p.get("frozen") for p in gf._named(panels, names))
    set_frozen(node, names, on)
    return on


def set_active(node, names, kind=None):
    """Deactivate (kind "all": Pattern & Sewing, "pattern": Pattern Only) or Activate (None).  -> {panel: kind}."""
    if kind not in (None, "all", "pattern"):
        raise ValueError("Deactivate: kind is 'all' (Pattern & Sewing) or 'pattern' (Pattern Only), not %r" % kind)

    def fn(p):
        if kind:
            p["deactivate"] = kind
        else:
            p.pop("deactivate", None)
        return kind
    return _edit(node, "Activate" if kind is None else "Deactivate", names, fn)


def set_shrink(node, names, weft=None, warp=None):
    """Shrinkage Weft / Warp (percent, 100 none; MD 80 - 120 typical).  None keeps the panel's.  -> {panel: [w, h]}."""
    def fn(p):
        w, h = (p.get("shrink") or [100.0, 100.0])
        w = float(weft) if weft is not None else float(w)
        h = float(warp) if warp is not None else float(h)
        if w <= 0 or h <= 0:
            raise ValueError("Shrinkage|Weft and Warp are percentages above 0 (100: none)")
        if abs(w - 100.0) < 1e-9 and abs(h - 100.0) < 1e-9:
            p.pop("shrink", None)
        else:
            p["shrink"] = [w, h]
        return [w, h]
    return _edit(node, "Shrinkage", names, fn)


def set_solidify_strength(node, names, strength):
    """The panels' Solidify strength (0 - 100; 0 removes it).  -> {panel: strength}."""
    s = float(min(max(float(strength), 0.0), 100.0))

    def fn(p):
        if s > 0:
            p["solidify"] = s
        else:
            p.pop("solidify", None)
        return s
    return _edit(node, "Solidify", names, fn)


def tag(panel):
    """Text after a panel's name in the 2D window: its layer and state."""
    out = []
    if layer_of(panel):
        out.append("L%d" % layer_of(panel))
    if panel.get("frozen"):
        out.append("Frozen")
    if panel.get("deactivate"):
        out.append("Deactivated" + (" (Pattern Only)" if panel["deactivate"] == "pattern" else ""))
    if panel.get("solidify"):
        out.append("Solid %g" % float(panel["solidify"]))
    if panel.get("shrink"):
        out.append("Shrink %g/%g" % tuple(panel["shrink"]))
    return (" [%s]" % ", ".join(out)) if out else ""


def fill_color(panel):
    """The 2D fill of a frozen (ice blue) or deactivated (grey) panel, else None."""
    if panel.get("deactivate"):
        return DEACTIVE_COLOR + (0.35,)
    if panel.get("frozen"):
        return FROZEN_COLOR + (0.6,)
    return None


# ---- Garment Pattern's Panel Simulation Properties folder: Layer, Shrinkage, Solidify, Freeze, Deactivate
def state_to_parms(node):
    """Panel menu callback: show the chosen panel's layer and state."""
    if node.parm("player") is None:
        return
    panels, _ = gp.load(node)
    p = next((q for q in panels if q["name"] == node.evalParm("proppanel")), None)
    if p is None:
        return
    with hou.undos.disabler():
        node.parm("player").set(layer_of(p))
        node.parmTuple("pshrink").set(tuple(p.get("shrink") or (100.0, 100.0)))
        node.parm("psolidify").set(float(p.get("solidify") or 0.0))
        node.parm("pfrozen").set(int(bool(p.get("frozen"))))
        node.parm("pdeactivate").set(p.get("deactivate") or "active")


def state_from_parms(node):
    """Layer / Shrinkage / Solidify / Freeze / Deactivate callback: store them on the chosen panel (one undo step)."""
    name = node.evalParm("proppanel")
    panels, _ = gp.load(node)
    if not name or name not in [p["name"] for p in panels]:
        return
    with hou.undos.group("Panel Layer and State"):
        set_layer(node, [name], layer=node.evalParm("player"))
        w, h = node.parmTuple("pshrink").eval()
        set_shrink(node, [name], w, h)
        set_solidify_strength(node, [name], node.evalParm("psolidify"))
        set_frozen(node, [name], bool(node.evalParm("pfrozen")))
        d = node.evalParm("pdeactivate")
        set_active(node, [name], d if d in ("all", "pattern") else None)


# ---- seams: Deactivate / Activate Sewing Lines (Garment Sew's inactive#)
def set_seams_active(sew, indices, on):
    """Seams (0-based indices of Garment Sew) active (sewn) or inactive.  One undo step.  -> how many changed."""
    n = 0
    with hou.undos.group("%s Sewing Lines" % ("Activate" if on else "Deactivate")):
        for i in indices:
            p = sew.parm("inactive%d" % (int(i) + 1))
            if p is not None and bool(p.eval()) == bool(on):
                p.set(0 if on else 1)
                n += 1
    return n


def seams_of_panels(sew, names):
    """0-based indices of the seams of Garment Sew on any of the panels."""
    names = set(names)
    return [i for i, r in enumerate(gp.seam_rows(sew)) if r["panela"] in names or r["panelb"] in names]


def seam_inactive(sew, i):
    p = sew.parm("inactive%d" % (int(i) + 1))
    return bool(p is not None and p.eval())


# ---- what the solver gets (garment_shape._gather)
def solver_arrays(extra, patch, uv, tris, P, node=None):
    """(arrays for the npz, panels whose seams are not sewn (Deactivate Pattern & Sewing)) of the panels' layers and
    state: point_layer, point_front, point_state, point_shrink, point_fixed (frozen and deactivated), and the Solidify
    hinges / elastic springs (appended by the caller to the reinforcement's)."""
    panels = (extra or {}).get("panels", {})
    patch = np.asarray(patch)
    N = len(patch)
    layer, state = np.zeros(N, dtype=np.int32), np.zeros(N, dtype=np.int32)
    front, shrink = np.ones(N, dtype=np.float32), np.ones((N, 2), dtype=np.float32)
    dropped, solid = set(), {}
    for name, e in panels.items():
        sel = patch == name
        if not sel.any():
            continue
        if e.get("layer"):
            layer[sel] = int(e["layer"])
        if e.get("flip"):
            front[sel] = -1.0
        if e.get("frozen"):
            state[sel] |= 2
        if e.get("deactivate") in ("all", "pattern"):
            state[sel] |= 1
            if e["deactivate"] == "all":
                dropped.add(name)
        if e.get("shrink"):
            shrink[sel] = (float(e["shrink"][0]) / 100.0, float(e["shrink"][1]) / 100.0)
        if float(e.get("solidify") or 0) > 0:
            solid[name] = float(e["solidify"])
    out = {}
    if layer.any():
        out["point_layer"], out["point_front"] = layer, front
    if state.any():
        out["point_state"] = state
        out["point_fixed"] = np.flatnonzero(state).astype(np.int32)
    if (np.abs(shrink - 1.0) > 1e-9).any():
        out["point_shrink"] = shrink
    if solid:
        h, el = solidify_arrays(node, solid, patch, np.asarray(uv, dtype=float)[:, :2], np.asarray(tris, dtype=np.int64).reshape(-1, 3),
                                np.asarray(P, dtype=float), {n for n, e in panels.items() if e.get("flip")})
        if len(h):
            out["solid_hinges"] = h
        if len(el):
            out["solid_elastic"] = el
    return out, dropped


# ---- Solidify: the captured 3D shapes (Garment Sim's hidden solidshapes: {panel: {"uv", "P", "tris"}})
def load_shapes(node):
    if node is None or node.parm("solidshapes") is None:
        return {}
    text = node.evalParm("solidshapes")
    return json.loads(text) if text else {}


def capture(node, names):
    """The 3D shape of the panels as Garment Sim shows it now becomes their Solidify shape.  -> {panel: points}."""
    import garment_place as gpl
    P, how = gpl.state3d(node)
    patch, uv, tris = gpl.mesh(node)
    shapes = load_shapes(node)
    out = {}
    for name in names:
        q, X, t = gpl._panel_piece(patch, uv, tris, P, name)
        if not len(q):
            continue
        shapes[name] = {"uv": np.round(q, 6).ravel().tolist(), "P": np.round(X, 6).ravel().tolist(), "tris": np.asarray(t, dtype=np.int64).ravel().tolist()}
        out[name] = len(q)
    node.parm("solidshapes").set(json.dumps(shapes, separators=(",", ":")))
    return out


def solidify(sim, names, strength=100.0):
    """MD's Solidify: the panels' current 3D shape is captured into Garment Sim and kept with `strength` (0 - 100) by
    the solver.  One undo step.  -> {panel: points captured}."""
    pat = _pattern(sim)
    with hou.undos.group("Solidify"):
        got = capture(sim, names)
        set_solidify_strength(pat, list(got), strength)
    return got


def unsolidify(sim, names):
    """Unsolidify: strength 0 and the captured shape dropped.  -> the names."""
    pat = _pattern(sim)
    with hou.undos.group("Unsolidify"):
        set_solidify_strength(pat, names, 0.0)
        shapes = load_shapes(sim)
        for n in names:
            shapes.pop(n, None)
        if sim.parm("solidshapes") is not None:
            sim.parm("solidshapes").set(json.dumps(shapes, separators=(",", ":")) if shapes else "")
    return list(names)


def _signed_bend(X, a, b, u, v, wa, wb):
    """garment_link's fold() bend of hinge a-b between the triangle (a, u, v) (its normal the front) with wing wa and
    the wing wb, measured on positions X: 0 flat, + toward the front."""
    n = np.cross(X[u] - X[a], X[v] - X[a])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = n / np.maximum(ln, 1e-20)
    e = X[b] - X[a]
    t = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-20)
    da, db = X[wa] - X[a], X[wb] - X[a]
    pa = da - t * (da * t).sum(1, keepdims=True)
    pb = db - t * (db * t).sum(1, keepdims=True)
    xa = pa / np.maximum(np.linalg.norm(pa, axis=1, keepdims=True), 1e-20)
    return np.arctan2((pb * n).sum(1), -(pb * xa).sum(1))


def solidify_arrays(node, strengths, patch, uv, tris, P, flipped=()):
    """(hinges (H,8), elastic (E,4)) holding each solidified panel near its captured shape (else its start shape P)."""
    import garment_place as gpl
    shapes = load_shapes(node)
    hinges, springs = [], []
    for name, s in strengths.items():
        sel = np.flatnonzero(patch == name)
        if not len(sel):
            continue
        X = P.copy()
        c = shapes.get(name)
        if c and len(c.get("uv", ())) and len(c.get("P", ())):
            cq = np.asarray(c["uv"], dtype=float).reshape(-1, 2)
            cX = np.asarray(c["P"], dtype=float).reshape(-1, 3)
            ct = np.asarray(c.get("tris") or [], dtype=np.int64).reshape(-1, 3)
            X[sel] = gpl.surface_at(cq, cX, ct, uv[sel])
        h, el = solid_rows(X, uv, tris, sel, s, name in flipped)
        hinges.append(h); springs.append(el)
    return (np.concatenate(hinges).astype(np.float32) if hinges else np.zeros((0, 8), dtype=np.float32),
            np.concatenate(springs).astype(np.float32) if springs else np.zeros((0, 4), dtype=np.float32))


def solid_rows(X, uv, tris, sel, s, flipped=False):
    """(hinges (H,8), elastic (E,4)) of Solidify on the points `sel` (their triangles among them) with strength s
    (0 - 100): every mesh edge a spring to its length on X, every inner edge a hinge to its bend on X (also Garment
    Sim's Partial Solidify, garment_pin)."""
    ts = tris[np.isin(tris, sel).all(axis=1)]
    on = {}
    for k_, tri in enumerate(ts):
        for x, y in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            on.setdefault((int(min(x, y)), int(max(x, y))), []).append(k_)
    kb, ks = SOLID_BEND * s / 100.0, SOLID_STRETCH * s / 100.0
    rows, springs, hinges = [], [], []
    for (a, b), tt in on.items():
        springs.append((a, b, float(np.linalg.norm(X[a] - X[b])), ks))
        if len(tt) != 2:
            continue
        wa = int(next(x for x in ts[tt[0]] if x not in (a, b)))
        wb = int(next(x for x in ts[tt[1]] if x not in (a, b)))
        ar = (uv[b, 0] - uv[a, 0]) * (uv[wa, 1] - uv[a, 1]) - (uv[wa, 0] - uv[a, 0]) * (uv[b, 1] - uv[a, 1])
        u, v = (b, wa) if ar > 0 else (wa, b)               # (a, u, v) counter-clockwise in pattern space: the front
        if flipped:
            u, v = v, u
        rows.append((a, b, u, v, wa, wb))
    if rows:
        R = np.array(rows, dtype=np.int64)
        bend = _signed_bend(X, R[:, 0], R[:, 1], R[:, 2], R[:, 3], R[:, 4], R[:, 5])
        for r_, bd in zip(rows, bend):
            hinges.append(tuple(r_) + (kb, float(bd)))
    return np.array(hinges, dtype=np.float32).reshape(-1, 8), np.array(springs, dtype=np.float32).reshape(-1, 4)


# ---- colliders (Garment Sim's fourth input and its Colliders multiparm)
def collider_rows(node):
    """{name: (active, thickness m)} of Garment Sim's Colliders multiparm."""
    out = {}
    if node is None or node.parm("colliders") is None:
        return out
    for i in range(1, node.evalParm("colliders") + 1):
        out[node.evalParm("colname%d" % i)] = (bool(node.evalParm("colactive%d" % i)), float(node.evalParm("colthick%d" % i)))
    return out


def _piece_names(geo):
    if geo is None or not geo.prims():
        return None, []
    for attr in ("collider", "name"):
        if geo.findPrimAttrib(attr) is not None:
            vals = np.array(geo.primStringAttribValues(attr))
            return vals, list(dict.fromkeys(vals.tolist()))
    return np.full(len(geo.prims()), "props"), ["props"]


def collider_names(node):
    """The colliders of Garment Sim's fourth input (prim `collider`, else `name`), in order."""
    sub = node.node("prop_triangles") if node is not None else None
    if sub is None:
        return []
    try:
        return _piece_names(sub.geometry())[1]
    except hou.OperationFailed:
        return []


def set_collider(node, name, active=None, thickness=None):
    """A collider's Active and Collision Thickness (m, 0 - 0.1) in Garment Sim's Colliders (a row made when missing).
    One undo step.  -> (active, thickness)."""
    rows = [node.evalParm("colname%d" % i) for i in range(1, node.evalParm("colliders") + 1)]
    with hou.undos.group("Garment Sim: Collider %s" % name):
        if name in rows:
            i = rows.index(name) + 1
        else:
            i = node.evalParm("colliders") + 1
            node.parm("colliders").set(i)
            node.parm("colname%d" % i).set(name)
        if active is not None:
            node.parm("colactive%d" % i).set(int(bool(active)))
        if thickness is not None:
            node.parm("colthick%d" % i).set(float(min(max(thickness, 0.0), THICK_MAX)))
    return bool(node.evalParm("colactive%d" % i)), float(node.evalParm("colthick%d" % i))


def collider_arrays(node):
    """prop_vertices / prop_indices / prop_ranges / prop_params of the colliders (empty dict when none)."""
    sub = node.node("prop_triangles") if node is not None else None
    if sub is None:
        return {}
    geo = sub.geometry()
    vals, names = _piece_names(geo)
    if not names or geo.findPrimAttrib("p0") is None:
        return {}
    tri = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1)
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    rows = collider_rows(node)
    V, F, R, Q = [], [], [], []
    v0 = f0 = 0
    for name in names:
        t = tri[(vals == name) & (tri.min(axis=1) >= 0)]
        if not len(t):
            continue
        used = np.unique(t)
        m = np.full(len(P), -1, dtype=np.int64)
        m[used] = np.arange(len(used))
        V.append(P[used]); F.append(m[t])
        R.append((v0, v0 + len(used), f0, f0 + len(t)))
        on, th = rows.get(name, (True, 0.0))
        Q.append((1.0 if on else 0.0, min(max(th, 0.0), THICK_MAX)))
        v0 += len(used); f0 += len(t)
    if not R:
        return {}
    return {"prop_vertices": np.concatenate(V).astype(np.float32), "prop_indices": np.concatenate(F).astype(np.int32),
            "prop_ranges": np.array(R, dtype=np.int64), "prop_params": np.array(Q, dtype=np.float32), "prop_names": np.array([n for n in names])}


def collider_key(node):
    """What of the colliders' parameters a running session has to notice."""
    return (tuple(sorted(collider_rows(node).items())), node.evalParm("solidshapes") if node.parm("solidshapes") is not None else "")


def cook_props_in(py):
    """Python SOP `props_in` of Garment Sim: the fourth input (other avatars and props) when connected, else nothing."""
    geo = py.geometry()
    try:
        src = py.inputGeometry(0)
    except (hou.OperationFailed, IndexError):
        src = None
    if src is not None:
        geo.merge(src)


# ---- several garments in one solver (Garment Sim's third input)
def _pieces(geo):
    """[(name, geometry)] of the garments of a geometry: its packed primitives (Pack per garment), else itself."""
    if geo is None or not geo.points():
        return []
    packed = [p for p in geo.prims() if p.type() == hou.primType.PackedGeometry]
    if not packed:
        return [("", geo)]
    out = []
    for k, p in enumerate(packed):
        g = p.getEmbeddedGeometry()
        if g is None:
            continue
        name = p.attribValue("name") if geo.findPrimAttrib("name") is not None else ""
        out.append((name, g))
    return out


def _clean(name):
    return "".join(c if c.isalnum() or c == "_" else "_" for c in name) or "g"


def cook_garments(py):
    """Python SOP `garments` of Garment Sim: the first input (the garment) with the garments of the second (Garment
    Sim's third input) merged in for one solver: panels renamed <garment>/<panel>, seam groups, Seamline Property,
    names, inactive seams, reinforcement (garment_extra) and trim (garment_trim) carried over, point int `garment`
    (0 the first).  With nothing in the second input the garment passes as it is."""
    geo = py.geometry()
    try:
        other = py.inputGeometry(1)
    except (hou.OperationFailed, IndexError):
        other = None
    pieces = _pieces(other)
    if not pieces:
        return
    import garment_fabric as gf, garment_trim as gt
    geo.addAttrib(hou.attribType.Point, "garment", 0)
    used = set(geo.pointStringAttribValues("patch")) if geo.findPointAttrib("patch") is not None else set()
    extra = gf.extra_of_geo(geo) or {"unified": True, "repeat": True, "panels": {}}
    extra.setdefault("panels", {})
    trim = gt.trim_of_geo(geo) or {}
    names = list(geo.attribValue("seamnames")) if geo.findGlobalAttrib("seamnames") is not None else []
    props = list(geo.attribValue("seamprops")) if geo.findGlobalAttrib("seamprops") is not None else []
    zips = list(geo.attribValue("seamzip")) if geo.findGlobalAttrib("seamzip") is not None else []
    zsegs = list(geo.attribValue("seamzseg")) if geo.findGlobalAttrib("seamzseg") is not None else []
    inact = list(geo.attribValue("seaminactive")) if geo.findGlobalAttrib("seaminactive") is not None else []
    K = geo.attribValue("numseams") if geo.findGlobalAttrib("numseams") is not None else 0
    while len(inact) < K:
        inact.append(0)
    for g, (gname, piece) in enumerate(pieces, 1):
        label = gname or "garment%d" % (g + 1)
        pre = label + GARMENT_SEP
        gpre = "g%d_" % g
        if piece.findPointAttrib("patch") is None:
            raise hou.NodeError("Garment Sim: garment %s of the third input has no 'patch' attribute: connect Garment Mesh outputs (packed with Pack, merged)" % label)
        pc = hou.Geometry()
        pc.merge(piece)
        k_n = pc.attribValue("numseams") if pc.findGlobalAttrib("numseams") is not None else 0
        seam_groups = [tuple(pc.attribValue("seam%d_%s" % (i, s)) if pc.findGlobalAttrib("seam%d_%s" % (i, s)) is not None else "" for s in "ab") for i in range(k_n)]
        p_names = list(pc.attribValue("seamnames")) if pc.findGlobalAttrib("seamnames") is not None else [""] * k_n
        p_props = list(pc.attribValue("seamprops")) if pc.findGlobalAttrib("seamprops") is not None else []
        p_inact = list(pc.attribValue("seaminactive")) if pc.findGlobalAttrib("seaminactive") is not None else [0] * k_n
        p_extra = gf.extra_of_geo(pc)
        p_trim = gt.trim_of_geo(pc)
        for a in list(pc.globalAttribs()):
            a.destroy()
        # renamed panels, groups prefixed (Planar Patch's ordered groups keep their order)
        patch = ["%s%s" % (pre, x) for x in pc.pointStringAttribValues("patch")]
        clash = set(patch) & used
        if clash:
            raise hou.NodeError("Garment Sim: panels %s of the third input clash with the first garment's" % sorted(clash)[:5])
        used |= set(patch)
        pc.setPointStringAttribValues("patch", patch)
        if pc.findPrimAttrib("panel") is not None:
            pc.setPrimStringAttribValues("panel", ["%s%s" % (pre, x) for x in pc.primStringAttribValues("panel")])
        for grp in list(pc.pointGroups()):
            pts = list(grp.points())
            ordered = grp.isOrdered()
            nm = grp.name()
            grp.destroy()
            ng = pc.createPointGroup(gpre + nm, is_ordered=ordered)
            for p in pts:
                ng.add(p)
        for grp in list(pc.primGroups()):
            prims = list(grp.prims())
            nm = grp.name()
            grp.destroy()
            ng = pc.createPrimGroup(gpre + nm)
            ng.add(prims)
        pc.addAttrib(hou.attribType.Point, "garment", 0)
        pc.setPointIntAttribValuesFromString("garment", np.full(len(pc.points()), g, dtype=np.int32).tobytes())
        geo.merge(pc)
        for i, (ga, gb) in enumerate(seam_groups):
            for s, gn in zip("ab", (ga, gb)):
                key = "seam%d_%s" % (K + i, s)
                if geo.findGlobalAttrib(key) is None:
                    geo.addAttrib(hou.attribType.Global, key, "")
                geo.setGlobalAttribValue(key, gpre + gn if gn else "")
        names += [label + GARMENT_SEP + x for x in (p_names + [""] * k_n)[:k_n]]
        props += (p_props + [0.0] * (10 * k_n))[:10 * k_n]
        zips += [0] * k_n                                   # (zippers: Garment Sim's zipper slider is the first garment's)
        zsegs += [0] * k_n
        inact += [int(x) for x in (p_inact + [0] * k_n)[:k_n]]
        for name, e in (p_extra.get("panels") or {}).items():
            extra["panels"][pre + name] = e
        if p_trim.get("panels"):
            trim.setdefault("panels", {})
            for name, e in p_trim["panels"].items():
                trim["panels"][pre + name] = e
        K += k_n
    for key, val, kind in (("numseams", K, 0), ("seamnames", names, ""), ("seamprops", props, 0.0), ("seamzip", zips, 0),
                           ("seamzseg", zsegs, 0), ("seaminactive", inact, 0)):
        if isinstance(val, list):
            if geo.findGlobalAttrib(key) is None:
                data = hou.attribData.String if isinstance(kind, str) else hou.attribData.Float if isinstance(kind, float) else hou.attribData.Int
                geo.addArrayAttrib(hou.attribType.Global, key, data)
            geo.setGlobalAttribValue(key, val)
        else:
            if geo.findGlobalAttrib(key) is None:
                geo.addAttrib(hou.attribType.Global, key, 0)
            geo.setGlobalAttribValue(key, val)
    if extra.get("panels"):
        if geo.findGlobalAttrib("garment_extra") is None:
            geo.addAttrib(hou.attribType.Global, "garment_extra", "")
        geo.setGlobalAttribValue("garment_extra", json.dumps(extra))
    if trim.get("panels"):
        if geo.findGlobalAttrib("garment_trim") is None:
            geo.addAttrib(hou.attribType.Global, "garment_trim", "")
        geo.setGlobalAttribValue("garment_trim", json.dumps(trim))


# ---- Layer Clone (Over / Under): a copy laid on the pattern in 3D, sewn to it all round
def _pattern(sim):
    import garment_shape as gs
    pat = gs.pattern_of(sim)
    if pat is None:
        raise ValueError("No Garment Pattern|Garment Sim %s has no Garment Pattern upstream" % sim.path())
    return pat


def layer_clone(sim, names, under=False, offset=None):
    """MD's Layer Clone (Over / Under) of the panels in Garment Sim's 3D window: each gets a copy (beside the pattern in
    2D), one layer above (Over) or below (Under), laid `offset` m outside (inside) of it along its front normals, and
    sewn to it on every outline segment and internal line (Garment Sew).  One undo step.  -> [(panel, clone)]."""
    import garment_place as gpl
    import garment_shape as gs
    import garment_trim as gt
    pat = _pattern(sim)
    sew = gs.sew_of(sim)
    if sew is None:
        raise ValueError("No Garment Sew|Layer Clone sews the copy to its panel: Garment Sim %s has no Garment Sew upstream" % sim.path())
    if offset is None:
        offset = sim.evalParm("layeroffset") if sim.parm("layeroffset") is not None else LAYER_OFFSET
    panels, nextid = gp.load(pat)
    src = [p for p in panels if p["name"] in names]
    if not src:
        raise ValueError("Nothing selected|select the panels to clone")
    P, how = gpl.state3d(sim)
    patch, uv, tris = gpl.mesh(sim)
    flipped = [p["name"] for p in panels if p.get("flipnormal")]
    Nrm = gt.front_normals(P, uv, tris.astype(np.int64), patch, flipped)
    box = gp.bbox([q for p in panels for q in p["pts"]])
    sbox = gp.bbox([q for p in src for q in p["pts"]])
    dx = (box[2] + 0.1 - sbox[0], 0.0)
    made = []
    for s in src:
        c, nextid = gpl._copy_panel(s, panels, nextid, False, dx, 0.0)
        for k in ("buttons", "holes", "stitches", "pleats", "elastic", "frozen", "deactivate", "solidify"):
            c.pop(k, None)                                  # trims and state stay with the original
        lv = layer_of(s) + (-1 if under else 1)
        if lv:
            c["layer"] = lv
        else:
            c.pop("layer", None)
        panels.append(c)
        made.append((s, c))
    # the clone's segments sewn to the panel's: an edge of the panel sewn already in stretches gets one seam a stretch
    # (sharing its points: Garment Sew's Shares Stretch) and one a gap between them
    stretches = {}
    for r in gp.seam_rows(sew):
        stretches.setdefault(r["a"], []).append(tuple(r.get("ra", gp.FULL)))
        stretches.setdefault(r["b"], []).append(tuple(r.get("rb", gp.FULL)))

    def pieces(eid):
        cuts, at, out = sorted(stretches.get(eid, ())), 0.0, []
        for t0, t1 in cuts:
            if t0 > at + 1e-4:
                out.append((at, t0))
            out.append((t0, t1))
            at = max(at, t1)
        if at < 1.0 - 1e-4:
            out.append((at, 1.0))
        return out
    rows = []
    for s, c in made:
        pairs = [(es, ec) for (rs, es), (rc, ec) in zip(gp.edges(s), gp.edges(c))]
        for si, ci in zip(s.get("internals") or (), c.get("internals") or ()):
            if not si.get("baseline"):
                pairs += [(e1, e2) for (k1, r1, e1, l1), (k2, r2, e2, l2) in zip(gp.ioutline(si), gp.ioutline(ci))]
        for es, ec in pairs:
            for t in pieces(es):
                rows.append((ec, es, False, c["name"], s["name"], t, t))
    sign = -1.0 if under else 1.0
    arr = gs.arrange_of(sim)
    with hou.undos.group("Layer Clone (%s)" % ("Under" if under else "Over")):
        gp.store(pat, panels, nextid)
        _sew_rows(sew, rows)
        if arr is not None:
            import garment_arrange as ga
            for s, c in made:
                f = ga.panel_frame(arr, s["name"]) if s["name"] in ga.menu_panels(arr)[::2] else None
                if f is None:
                    continue
                cen, A = f
                ga.position_directly(arr, c["name"], np.asarray(cen) + sign * offset * np.cross(A[0], A[1]), np.cross(A[0], A[1]), A[1])
        sim.cook(force=True)
        P2, how2 = gpl.state3d(sim)
        patch2, uv2, tris2 = gpl.mesh(sim)
        idx, pos = [], []
        for s, c in made:
            q_src, X_src, t_src = gpl._panel_piece(patch, uv, tris, P, s["name"])
            n_src = Nrm[patch == s["name"]]
            sel = np.flatnonzero(patch2 == c["name"])
            if not len(sel) or not len(q_src):
                continue
            q = uv2[sel].copy()
            q[:, 0] -= dx[0]                                # back to the original's pattern place
            X = gpl.surface_at(q_src, X_src, t_src, q)
            Nn = gpl.surface_at(q_src, n_src, t_src, q)
            Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-12)
            idx.append(sel)
            pos.append(X + sign * offset * Nn)
        if idx:
            gpl._put(sim, how2, np.concatenate(idx), np.concatenate(pos), "Layer Clone")
    return [(s["name"], c["name"]) for s, c in made]


def _sew_rows(sew, rows):
    """Garment Sew gets these seams [(edge a, edge b, reverse, panel a, panel b, stretch a, stretch b)] with Shares
    Stretch on: a side on the stretch of a seam made before is sewn to that seam's points (a Layer Clone is sewn onto
    its panel's outline, which is usually sewn to the next panel too).  -> how many."""
    for ea, eb, flip, pa, pb, ra, rb in rows:
        n = sew.evalParm("seams") + 1
        sew.parm("seams").set(n)
        sew.parm("edgea%d" % n).set(int(ea)); sew.parm("edgeb%d" % n).set(int(eb)); sew.parm("flip%d" % n).set(int(bool(flip)))
        sew.parm("panela%d" % n).set(pa); sew.parm("panelb%d" % n).set(pb)
        sew.parmTuple("rangea%d" % n).set(tuple(ra)); sew.parmTuple("rangeb%d" % n).set(tuple(rb))
        sew.parm("share%d" % n).set(1)
    return len(rows)


# ---- the menus of the tools
def _dialog(ui, title, labels, initial):
    b, vals = ui.readMultiInput(title, labels, buttons=("OK", "Cancel"), default_choice=0, close_choice=1, title=title, initial_contents=initial)
    return None if b != 0 else vals


def menu2d(node, names, item, ui=None, sel_seams=()):
    """An item of the pattern tool's Layer & State menu on the panels `names` (sel_seams: Garment Sew indices of the
    selected seams).  -> (short, detail) said, or None when cancelled."""
    ui = ui or hou.ui
    if item in ("seamoff", "seamon"):
        sew = gp.downstream(node)
        if sew is None or not (sel_seams or names):
            raise ValueError("Nothing selected|select sewn segments (or panels), then Deactivate / Activate Sewing Lines")
        idx = list(sel_seams) or seams_of_panels(sew, names)
        n = set_seams_active(sew, idx, item == "seamon")
        return ("Sewing lines %s" % ("activated" if item == "seamon" else "deactivated"), "%d seams %s" % (n, "sewn again" if item == "seamon" else "not sewn (white)"))
    if not names:
        raise ValueError("Nothing selected|select panels (A) first")
    if item in ("layerup", "layerdown"):
        out = set_layer(node, names, delta=1 if item == "layerup" else -1)
        return "Layer", ", ".join("%s %d" % kv for kv in out.items())
    if item == "layerset":
        panels, _ = gp.load(node)
        cur = next((layer_of(p) for p in panels if p["name"] == names[0]), 0)
        vals = _dialog(ui, "Layer of %s (0 default, higher is further out)" % ", ".join(names), ("Layer",), ("%d" % cur,))
        if vals is None:
            return None
        out = set_layer(node, names, layer=int(round(gp.number(vals[0], 0.0))))
        return "Layer", ", ".join("%s %d" % kv for kv in out.items())
    if item == "freeze":
        on = toggle_frozen(node, names)
        return ("Frozen" if on else "Unfrozen"), "%s %s" % (", ".join(names), "stay as they are and still collide" if on else "simulated again")
    if item in ("deactivateall", "deactivatepattern", "activate"):
        kind = {"deactivateall": "all", "deactivatepattern": "pattern", "activate": None}[item]
        set_active(node, names, kind)
        return ("Activated" if kind is None else "Deactivated"), "%s %s" % (", ".join(names), {"all": "out of the simulation with their seams",
                                                                                              "pattern": "out of the simulation, their seams kept",
                                                                                              None: "simulated again"}[kind])
    if item == "shrinkage":
        panels, _ = gp.load(node)
        cur = next((p.get("shrink") or [100.0, 100.0] for p in panels if p["name"] == names[0]), [100.0, 100.0])
        vals = _dialog(ui, "Shrinkage of %s (percent, 100: none)" % ", ".join(names), ("Shrinkage Weft (%)", "Shrinkage Warp (%)"), ("%g" % cur[0], "%g" % cur[1]))
        if vals is None:
            return None
        out = set_shrink(node, names, gp.number(vals[0]), gp.number(vals[1]))
        return "Shrinkage", ", ".join("%s %g / %g %%" % (k, v[0], v[1]) for k, v in out.items())
    raise ValueError("Unknown|no item %s" % item)


def menu3d(sim, names, item, ui=None):
    """An item of the 3D tool's Layer & State menu on the panels `names`.  -> (short, detail), or None when cancelled."""
    ui = ui or hou.ui
    pat = _pattern(sim)
    if not names:
        raise ValueError("Nothing selected|click a panel first (simulation off), or open the menu over a panel")
    if item in ("layerclone_over", "layerclone_under"):
        got = layer_clone(sim, names, under=item.endswith("under"))
        return "Layer Clone (%s)" % ("Under" if item.endswith("under") else "Over"), ", ".join("%s -> %s" % kv for kv in got)
    if item == "solidify3d":
        vals = _dialog(ui, "Solidify %s: its shape now kept with this strength" % ", ".join(names), ("Strength (0-100)",), ("100",))
        if vals is None:
            return None
        got = solidify(sim, names, gp.number(vals[0], 100.0))
        return "Solidified", ", ".join("%s (%d points)" % kv for kv in got.items())
    if item == "unsolidify3d":
        unsolidify(sim, names)
        return "Unsolidified", ", ".join(names)
    if item in ("seamsoff3d", "seamson3d"):
        import garment_shape as gs
        sew = gs.sew_of(sim)
        if sew is None:
            raise ValueError("No Garment Sew|no seams upstream")
        n = set_seams_active(sew, seams_of_panels(sew, names), item == "seamson3d")
        return ("Sewing lines %s" % ("activated" if item == "seamson3d" else "deactivated"), "%d seams of %s" % (n, ", ".join(names)))
    base = {"layerup3d": "layerup", "layerdown3d": "layerdown", "freeze3d": "freeze", "deactivateall3d": "deactivateall",
            "deactivatepattern3d": "deactivatepattern", "activate3d": "activate", "shrinkage3d": "shrinkage"}.get(item)
    if base is None:
        raise ValueError("Unknown|no item %s" % item)
    return menu2d(pat, names, base, ui)


def avatar_thickness(sim, ui=None):
    """The 3D tool's avatar menu: Avatar Collision Thickness (mm, 0 - 100).  -> the sentence said, None cancelled."""
    ui = ui or hou.ui
    vals = _dialog(ui, "Collision Thickness of the avatar (mm, 0 - 100): the cloth keeps this far off it, on top of the Skin Offset",
                   ("Collision Thickness (mm)",), ("%g" % (sim.evalParm("avatarthickness") * 1000),))
    if vals is None:
        return None
    v = min(max(gp.number(vals[0], 0.0) / 1000.0, 0.0), THICK_MAX)
    with hou.undos.group("Garment Sim: Avatar Collision Thickness"):
        sim.parm("avatarthickness").set(v)
    return "avatar collision thickness %.1f mm" % (v * 1000)
