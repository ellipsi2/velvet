"""Fabric management and the reinforcement of panels (ladder stage 2, wave 2C; docs/md_comparison.md rows 491, 495,
504, 510, 511, 574 - 602).

Garment Pattern keeps on each panel (garment_pattern.PANEL_EXTRA) and internal shape (SHAPE_EXTRA):
  - Strengthen (MD Ctrl+H): the panel is simulated STRENGTHEN times as stiff (stretch, shear, bending) until it is
    unstrengthened; drawn orange.
  - Flip Normal: the panel's front (the side its folds and sublayers count from) is its back; the fold angles of its
    internal lines and of the seams on it become 360 - angle, so the cloth folds as before; the mesh is wound the
    other way (Garment Mesh's display normals).
  - Grainline (Edit Texture & Grainline): `grain` degrees the warp turns from pattern y; the solver turns the weft /
    warp axes of the stretch and bending with it (garment_link: point_grain).  Align Grainline Parallel to Segment.
  - Texture: offset / scale (texture width, height in m) / rotation of the panel's uv (Garment Mesh's point `uv`);
    Garment Pattern's Unified Map (one map over all panels, else each from its own box corner) and Texture Repeat (off:
    the uv held to 0 - 1).
  - Bond: the whole panel or the cloth inside a closed internal shape gets a fusible's stretch and bending (times the
    fabric's) and density (g/m² added); drawn translucent orange.
  - Seam Taping: an outline edge or an internal line (or a stretch of it) taped: the triangles on it (and within half
    the tape's width) are STRETCH / BENDING presets times as stiff; an internal line's tape can be extended to the
    outline or to the next tape.
  - Fold Pattern of an internal line: Fold Angle (0 - 360, 180 flat), Fold Strength (0 - 20) as a hinge on each mesh
    edge of the line in the solver (garment_link hinge_force), Fold Rendering smooth / sharp (sharp: the garment's
    normals split along the line).
Garment Pattern's cook writes them as the detail attribute `garment_extra` (json, extra_of); Garment Mesh carries it
to its points (cook_mesh: uv, winding, display colours) and garment_shape._gather turns it into the solver's
reinforcement (reinforce: tri_scale, tri_density, hinges, point_grain).

Fabric List management of Garment Sim (MD: Fabric List Window): Create Additional Fabric (garment_shape.add_fabric),
Copy, Delete (refused while panels use it; Delete Unused), Reset, Rename (the panels follow), Apply to panels / to a
new fabric; the Detail settings: a 0 - 99 slider for each physical value (log or linear between the parameter's
ends) with Grouped editing (weft and warp together)."""
import json
import math

import numpy as np
import hou

import garment_pattern as gp

STRENGTHEN = (10.0, 10.0)                           # Strengthen: stretch / shear and bending times this
# Bond presets: stretch (and shear) times, bending times, density added (g/m²): fusible interlinings on the fabric
BOND_PRESETS = {"Cotton": (3.0, 3.0, 60.0), "Silk": (2.0, 1.5, 25.0), "Linen": (4.0, 5.0, 80.0), "Canvas": (8.0, 12.0, 150.0),
                "Leather": (12.0, 25.0, 300.0), "Stiff": (25.0, 60.0, 120.0)}
TAPE_STRETCH = {"weak": 3.0, "normal": 10.0, "strong": 30.0}
TAPE_BENDING = {"none": 1.0, "weak": 2.0, "normal": 5.0, "strong": 10.0}
TAPE_EXT = ("none", "to_outline", "to_tape")
TAPE_WIDTH = 0.01                                   # m
FOLD_RENDER = ("smooth", "sharp")
ON_LINE = 3e-4                                      # m in pattern space: a mesh point this near a line is on it
ORANGE, BOND_ALPHA = (1.0, 0.5, 0.05), 0.45
SKIVE_COLOR, SKIVE_ALPHA = (0.25, 0.75, 0.7), 0.6         # Skive: teal, a little see-through (thinned)
SKIVE_FLOOR = (0.05, 1.0e-3)                              # Skive: stretch / bending at least this part of the fabric's
ELASTIC_EA = 3.0                                    # N per unit strain a unit of Strength: at the default 10 an elastic on 100 N/m fabric gets within 2 % of Ratio (GPU, tests/test_pleats_elastic_mn.py)


def _f(x):
    return float(np.asarray(x, dtype=float))


# ---- edits of Garment Pattern (one undo step each)
def _edit(node, label, fn):
    panels, nextid = gp.load(node)
    out = fn(panels)
    with hou.undos.group(label):
        gp.store(node, panels, nextid)
    return out


def _named(panels, names):
    names = [names] if isinstance(names, str) else list(names)
    found = [p for p in panels if p["name"] in names]
    if len(found) != len(set(names)):
        raise ValueError("no panel %s" % sorted(set(names) - {p["name"] for p in found}))
    return found


def set_strengthen(node, names, on):
    """Strengthen (on) / Unstrengthen (off) the panels.  -> their names."""
    def fn(panels):
        for p in _named(panels, names):
            if on:
                p["strengthen"] = True
            else:
                p.pop("strengthen", None)
        return [p["name"] for p in _named(panels, names)]
    return _edit(node, "Strengthen" if on else "Unstrengthen", fn)


def toggle_strengthen(node, names):
    """MD's Ctrl+H: strengthen the panels unless all of them are, then unstrengthen.  -> True when strengthened now."""
    panels, _ = gp.load(node)
    on = not all(p.get("strengthen") for p in _named(panels, names))
    set_strengthen(node, names, on)
    return on


def flip_normal(node, names):
    """Flip Normal of the panels: their front turns to the back; the fold angles of their internal lines and of the
    seams on them become 360 - angle (Garment Sew downstream), so the folds stay as they were.  -> {panel: flipped}."""
    out = {}

    def fn(panels):
        for p in _named(panels, names):
            on = not p.get("flipnormal")
            if on:
                p["flipnormal"] = True
            else:
                p.pop("flipnormal", None)
            out[p["name"]] = on
            for s in p.get("internals") or ():
                if s.get("fold"):
                    s["fold"] = dict(s["fold"], angle=360.0 - float(s["fold"].get("angle", 180.0)))
    with hou.undos.group("Flip Normal"):
        _edit(node, "Flip Normal", fn)
        sew = gp.downstream(node)
        if sew is not None:
            for i, r in enumerate(gp.seam_rows(sew), 1):
                if r["panela"] in out or r["panelb"] in out:
                    sew.parm("foldangle%d" % i).set(360.0 - sew.evalParm("foldangle%d" % i))
    return out


def set_grain(node, names, degrees):
    """The grainline (warp) of the panels turned `degrees` from pattern y."""
    def fn(panels):
        for p in _named(panels, names):
            a = (float(degrees) + 180.0) % 360.0 - 180.0
            if abs(a) < 1e-9:
                p.pop("grain", None)
            else:
                p["grain"] = a
    return _edit(node, "Grainline", fn)


def segment_angle(panels, eid):
    """Direction (degrees from pattern x) of the edge `eid` from its first to its last point, and its panel."""
    own = gp.edge_owner(panels, eid)
    if own is None:
        raise ValueError("no edge %d" % eid)
    panel, shape, run = own
    pts = (shape or panel)["pts"]
    a, b = pts[run[0]], pts[run[-1]]
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])), panel


def align_grain(node, eid):
    """Align Grainline Parallel to Segment: the grainline of the edge's panel along the edge.  -> (panel, degrees)."""
    panels, _ = gp.load(node)
    ang, panel = segment_angle(panels, eid)
    g = (ang - 90.0 + 90.0) % 180.0 - 90.0                 # the warp along the segment (either way along it)
    set_grain(node, panel["name"], g)
    return panel["name"], g


def set_texture(node, names, offset=None, scale=None, rot=None):
    """Edit Texture of the panels: uv offset (m), texture size (width, height m) and rotation (degrees)."""
    def fn(panels):
        for p in _named(panels, names):
            t = dict(p.get("tex") or {"offset": [0.0, 0.0], "scale": [1.0, 1.0], "rot": 0.0})
            if offset is not None:
                t["offset"] = [float(offset[0]), float(offset[1])]
            if scale is not None:
                if min(scale) <= 0:
                    raise ValueError("texture size must be above 0")
                t["scale"] = [float(scale[0]), float(scale[1])]
            if rot is not None:
                t["rot"] = float(rot)
            if t == {"offset": [0.0, 0.0], "scale": [1.0, 1.0], "rot": 0.0}:
                p.pop("tex", None)
            else:
                p["tex"] = t
    return _edit(node, "Edit Texture", fn)


def bond_values(preset="Cotton", stretch=None, bend=None, density=None):
    if preset not in BOND_PRESETS:
        raise ValueError("no Bond preset %r (%s)" % (preset, ", ".join(BOND_PRESETS)))
    s, b, d = BOND_PRESETS[preset]
    return {"preset": preset, "stretch": float(s if stretch is None else stretch), "bend": float(b if bend is None else bend),
            "density": float(d if density is None else density)}


def set_bond(node, names, preset="Cotton", stretch=None, bend=None, density=None):
    """Bond the whole panels (preset None: remove their Bond)."""
    def fn(panels):
        for p in _named(panels, names):
            if preset is None:
                p.pop("bond", None)
            else:
                p["bond"] = bond_values(preset, stretch, bend, density)
    return _edit(node, "Bond" if preset else "Remove Bond", fn)


def set_shape_bond(node, sid, preset="Cotton", stretch=None, bend=None, density=None):
    """Bond the cloth inside a closed internal shape (preset None: remove)."""
    def fn(panels):
        panel, s = gp.ishape(panels, sid)
        if s is None or not s.get("closed") or s.get("hole"):
            raise ValueError("Bond needs a closed internal shape (not a hole)")
        if preset is None:
            s.pop("bond", None)
        else:
            s["bond"] = bond_values(preset, stretch, bend, density)
    return _edit(node, "Bond Internal Shape", fn)


def add_tape(node, panel, edge=None, sid=None, rng=(0.0, 1.0), stretch="normal", bending="none", width=TAPE_WIDTH, ext="none"):
    """Seam Taping on an outline edge (`edge`: its id) or an internal line (`sid`), over the stretch rng of it.
    -> the tape's id."""
    if (edge is None) == (sid is None):
        raise ValueError("tape an edge or an internal line")
    if stretch not in TAPE_STRETCH or bending not in TAPE_BENDING or ext not in TAPE_EXT:
        raise ValueError("Seam Taping: stretch %s, bending %s, extension %s" % ("/".join(TAPE_STRETCH), "/".join(TAPE_BENDING), "/".join(TAPE_EXT)))
    out = []

    def fn(panels):
        p = _named(panels, panel)[0]
        if edge is not None and gp.run_of(p, edge) is None:
            raise ValueError("%s has no outline edge %d" % (panel, edge))
        if sid is not None and not any(s["sid"] == sid for s in p.get("internals") or ()):
            raise ValueError("%s has no internal line %d" % (panel, sid))
        tapes = list(p.get("tapes") or [])
        tid = max([t["tid"] for t in tapes] + [0]) + 1
        t = {"tid": tid, "range": [float(min(rng)), float(max(rng))], "stretch": stretch, "bending": bending, "width": float(width), "ext": ext}
        t["edge" if edge is not None else "sid"] = int(edge if edge is not None else sid)
        tapes.append(t)
        p["tapes"] = tapes
        out.append(tid)
    _edit(node, "Seam Taping", fn)
    return out[0]


def remove_tape(node, panel, tid=None):
    """Remove a tape of the panel (all with tid None)."""
    def fn(panels):
        p = _named(panels, panel)[0]
        tapes = [t for t in p.get("tapes") or () if tid is not None and t["tid"] != tid]
        if tapes:
            p["tapes"] = tapes
        else:
            p.pop("tapes", None)
    return _edit(node, "Remove Seam Taping", fn)


def set_fold(node, sid, angle=None, strength=None, rendering=None):
    """Fold Pattern properties of an internal line: Fold Angle (0 - 360, 180 flat), Fold Strength (0 - 20), Fold
    Rendering (smooth / sharp).  -> the line's fold."""
    out = {}

    def fn(panels):
        panel, s = gp.ishape(panels, sid)
        if s is None or s.get("closed") or s.get("baseline"):
            raise ValueError("Fold needs an internal line (open, not a baseline)")
        f = dict(s.get("fold") or {"angle": 180.0, "strength": 0.0, "rendering": "smooth"})
        if angle is not None:
            f["angle"] = float(min(max(angle, 0.0), 360.0))
        if strength is not None:
            f["strength"] = float(min(max(strength, 0.0), 20.0))
        if rendering is not None:
            if rendering not in FOLD_RENDER:
                raise ValueError("Fold Rendering: smooth or sharp")
            f["rendering"] = rendering
        s["fold"] = f
        out.update(f)
    _edit(node, "Fold Properties", fn)
    return out


# ---- garment_extra: what Garment Mesh and the solver need of them, in pattern space
def _polyline_length(line):
    return float(sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:])))


def sub_line(line, t0, t1):
    """The stretch of a polyline from fraction t0 to t1 of its length."""
    line = [(float(q[0]), float(q[1])) for q in line]
    L = _polyline_length(line)
    if L <= 0 or (t0 <= 1e-9 and t1 >= 1 - 1e-9):
        return line
    a0, a1 = t0 * L, t1 * L
    pts = [q for q in line]
    cum = np.concatenate([[0.0], np.cumsum([math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])])])
    res = [_at(pts, cum, a0)] + [pts[k] for k in range(len(pts)) if a0 < cum[k] < a1] + [_at(pts, cum, a1)]
    return res


def _at(pts, cum, s):
    k = int(np.clip(np.searchsorted(cum, s) - 1, 0, len(pts) - 2))
    d = cum[k + 1] - cum[k]
    f = 0.0 if d <= 0 else (s - cum[k]) / d
    return (pts[k][0] + f * (pts[k + 1][0] - pts[k][0]), pts[k][1] + f * (pts[k + 1][1] - pts[k][1]))


def _ray_hit(o, d, segs):
    """Nearest distance > 0 along ray o + s d to the segments [(a, b), ...], or None."""
    best = None
    for a, b in segs:
        e = (b[0] - a[0], b[1] - a[1])
        den = d[0] * e[1] - d[1] * e[0]
        if abs(den) < 1e-14:
            continue
        w = (a[0] - o[0], a[1] - o[1])
        s = (w[0] * e[1] - w[1] * e[0]) / den
        u = (w[0] * d[1] - w[1] * d[0]) / den
        if s > 1e-6 and -1e-9 <= u <= 1 + 1e-9 and (best is None or s < best):
            best = s
    return best


def _extend(line, *seg_sets):
    """The polyline with both ends carried on along their direction to the first segment they meet: of the first set
    that one is in (to the next tape, else to the outline)."""
    line = list(line)
    for end in (0, 1):
        a, b = (line[1], line[0]) if end == 0 else (line[-2], line[-1])
        d = (b[0] - a[0], b[1] - a[1])
        L = math.hypot(*d)
        if L < 1e-12:
            continue
        d = (d[0] / L, d[1] / L)
        for segs in seg_sets:
            s = _ray_hit(b, d, segs)
            if s is not None:
                q = (b[0] + s * d[0], b[1] + s * d[1])
                line = [q] + line if end == 0 else line + [q]
                break
    return line


def _segs(line):
    return list(zip(line, line[1:]))


def tape_lines(panel):
    """[(tape, polyline in pattern space)] of a panel's tapes, the extensions made."""
    outline = [(q[0], q[1]) for k, run, eid, line in gp.outline(panel) for q in line]
    shapes = {s["sid"]: s for s in panel.get("internals") or ()}
    import garment_internal as gi
    base = []
    for t in panel.get("tapes") or ():
        if "edge" in t:
            line = next(([(q[0], q[1]) for q in ln] for k, run, eid, ln in gp.outline(panel) if eid == t["edge"]), None)
        else:
            s = shapes.get(t.get("sid"))
            line = gi.shape_samples(s) if s is not None else None
        if not line or len(line) < 2:
            continue
        r = t.get("range") or [0.0, 1.0]
        if "edge" in t and t.get("ext") == "to_outline":
            r = [0.0, 1.0]                                 # an edge's tape carried to the outline's corners: the whole edge
        base.append((t, sub_line(line, r[0], r[1])))
    out = []
    for i, (t, line) in enumerate(base):
        if "sid" in t and t.get("ext") in ("to_outline", "to_tape"):
            rim = _segs(outline + outline[:1])
            others = [sg for j, (u, ln) in enumerate(base) if j != i for sg in _segs(ln)]
            line = _extend(line, others, rim) if t["ext"] == "to_tape" else _extend(line, rim)
        out.append((t, line))
    return out


def elastic_lines(panel, every=False):
    """[(elastic, polyline in pattern space)] of a panel's elastics (garment_pleats.set_elastic) that are on (every:
    the ones that are off too)."""
    import garment_internal as gi
    shapes = {s["sid"]: s for s in panel.get("internals") or ()}
    out = []
    for el in panel.get("elastic") or ():
        if not (every or el.get("on", True)):
            continue
        if "edge" in el:
            line = next(([(q[0], q[1]) for q in ln] for k, run, eid, ln in gp.outline(panel) if eid == el["edge"]), None)
        else:
            s = shapes.get(el.get("sid"))
            line = gi.shape_samples(s) if s is not None else None
        if not line or len(line) < 2:
            continue
        r = el.get("range") or [0.0, 1.0]
        out.append((el, sub_line(line, r[0], r[1])))
    return out


def extra_of(panels, unified=True, repeat=True):
    """The `garment_extra` of Garment Pattern's output: {"unified", "repeat", "panels": {name: {...}}} with each
    panel's reinforcement in pattern space (only panels that have some), or {} when nothing differs from the default."""
    import garment_internal as gi
    out = {}
    for p in panels:
        e = {}
        if p.get("strengthen"):
            e["strengthen"] = True
        if p.get("flipnormal"):
            e["flip"] = True
        if p.get("grain"):
            e["grain"] = float(p["grain"])
        if p.get("tex"):
            e["tex"] = p["tex"]
        if p.get("layer"):                                 # Layer, Freeze, Deactivate, Solidify, Shrinkage (garment_layer)
            e["layer"] = int(p["layer"])
        if p.get("frozen"):
            e["frozen"] = True
        if p.get("deactivate") in ("all", "pattern"):
            e["deactivate"] = p["deactivate"]
        if float(p.get("solidify") or 0) > 0:
            e["solidify"] = float(p["solidify"])
        if p.get("shrink") and any(abs(float(x) - 100.0) > 1e-9 for x in p["shrink"]):
            e["shrink"] = [float(x) for x in p["shrink"]]
        for k in ("fabric_back", "fabric_side"):             # Fabric Front/Back/Side, Rendering Thickness (garment_material)
            if p.get(k):
                e[k] = str(p[k])
        if float(p.get("rthick") or 0) > 0:
            e["rthick"] = float(p["rthick"])
        bonds = []
        if p.get("bond"):
            bonds.append(dict(p["bond"], poly=None))
        folds = []
        for s in p.get("internals") or ():
            if s.get("bond") and s.get("closed") and not s.get("hole"):
                bonds.append(dict(s["bond"], poly=[list(q) for q in gi.shape_samples(s)], sid=s["sid"]))
            f = s.get("fold")
            if f and not s.get("closed") and not s.get("baseline") and (f.get("strength", 0) > 0 or f.get("rendering") == "sharp"):
                fd = {"sid": s["sid"], "line": [list(q) for q in gi.shape_samples(s)], "angle": float(f.get("angle", 180.0)),
                      "strength": float(f.get("strength", 0.0)), "rendering": f.get("rendering", "smooth")}
                if f.get("mode") == "variable":            # Variable Fold Angle: from angle_start at its first point to angle_end at its last
                    a0, a1 = float(f.get("angle_start", fd["angle"])), float(f.get("angle_end", fd["angle"]))
                    fd.update(mode="variable", angle_start=a1 if f.get("reverse") else a0, angle_end=a0 if f.get("reverse") else a1)
                folds.append(fd)
        if bonds:
            e["bonds"] = bonds
        if folds:
            e["folds"] = folds
        skives = []                                        # Skive (garment_craft): the whole pattern or inside closed shapes
        if float(p.get("skive") or 0) > 0:
            skives.append({"poly": None, "amount": float(p["skive"])})
        for s in p.get("internals") or ():
            if float(s.get("skive") or 0) > 0 and s.get("closed") and not s.get("hole"):
                skives.append({"poly": [list(q) for q in gi.shape_samples(s)], "amount": float(s["skive"]), "sid": s["sid"]})
        if skives:
            e["skives"] = skives
        if float(p.get("pressure") or 0) != 0:             # Air Pressure (Pa)
            e["pressure"] = float(p["pressure"])
        vel = []                                           # Hook & Loop: the whole pattern or inside closed shapes
        if p.get("velcro") and p["velcro"].get("active", True):
            vel.append({"poly": None, "kind": p["velcro"]["kind"]})
        for s in p.get("internals") or ():
            v = s.get("velcro")
            if v and v.get("active", True) and s.get("closed") and not s.get("hole"):
                vel.append({"poly": [list(q) for q in gi.shape_samples(s)], "kind": v["kind"], "sid": s["sid"]})
        if vel:
            e["velcro"] = vel
        tapes = [{"tid": t["tid"], "line": [list(q) for q in line], "stretch": TAPE_STRETCH[t.get("stretch", "normal")],
                  "bend": TAPE_BENDING[t.get("bending", "none")], "width": float(t.get("width", TAPE_WIDTH))} for t, line in tape_lines(p)]
        if tapes:
            e["tapes"] = tapes
        els = [{"eid": el["eid"], "line": [list(q) for q in line], "strength": float(el.get("strength", 0.0)), "ratio": float(el.get("ratio", 100.0))}
               for el, line in elastic_lines(p)]
        import garment_piping                              # a binding of Length other than 100 % gathers its line
        els += garment_piping.elastics_of(panels, p)
        if els:
            e["elastics"] = els
        fm = p.get("flatmap")                              # Flatten (garment_pen): the map back onto the skin for Garment Arrange,
        if fm:                                             # moved with the panel (its anchor point's move since Flatten)
            a = next((q for q in p["pts"] if q[3] == fm["anchor"][0]), None)
            e["flatmap"] = fm
            e["flatshift"] = [float(a[0] - fm["anchor"][1]), float(a[1] - fm["anchor"][2])] if a is not None else [0.0, 0.0]
        if e:
            out[p["name"]] = e
    if not out and unified and repeat:
        return {}
    return {"unified": bool(unified), "repeat": bool(repeat), "panels": out}


def extra_of_geo(geo):
    """The garment_extra of a geometry (Garment Pattern's, Garment Mesh's, Garment Sim's input), {} when none."""
    if geo is None or geo.findGlobalAttrib("garment_extra") is None:
        return {}
    text = geo.attribValue("garment_extra")
    return json.loads(text) if text else {}


# ---- the mesh: which triangles and points each part of the reinforcement takes
def _dist_to_line(Q, line):
    """Distance of points Q (N,2) to a polyline, and the side (sign of the cross product with the nearest segment)."""
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    L = np.asarray(line, dtype=float)[:, :2]
    best = np.full(len(Q), np.inf)
    side = np.zeros(len(Q))
    for a, b in zip(L[:-1], L[1:]):
        e = b - a
        ee = float(e @ e)
        if ee <= 0:
            continue
        t = np.clip(((Q - a) @ e) / ee, 0.0, 1.0)
        c = a + t[:, None] * e
        d = np.linalg.norm(Q - c, axis=1)
        cr = e[0] * (Q[:, 1] - a[1]) - e[1] * (Q[:, 0] - a[0])
        m = d < best
        best[m], side[m] = d[m], np.sign(cr[m])
    return best, side


def _arc_param(Q, line):
    """Arc length along a polyline of the place on it nearest to each point Q (N,2)."""
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    L = np.asarray(line, dtype=float)[:, :2]
    best, s = np.full(len(Q), np.inf), np.zeros(len(Q))
    start = 0.0
    for a, b in zip(L[:-1], L[1:]):
        e = b - a
        ee = float(e @ e)
        if ee <= 0:
            continue
        t = np.clip(((Q - a) @ e) / ee, 0.0, 1.0)
        dd = np.linalg.norm(Q - (a + t[:, None] * e), axis=1)
        m = dd < best - 1e-12
        best[m], s[m] = dd[m], start + t[m] * math.sqrt(ee)
        start += math.sqrt(ee)
    return s


def inside_polygon(Q, poly):
    """Even-odd test of points Q (N,2) against a polygon."""
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    P = np.asarray(poly, dtype=float)[:, :2]
    inside = np.zeros(len(Q), dtype=bool)
    for a, b in zip(P, np.roll(P, -1, axis=0)):
        if abs(b[1] - a[1]) < 1e-15:
            continue
        cross = (a[1] > Q[:, 1]) != (b[1] > Q[:, 1])
        x = a[0] + (Q[:, 1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
        inside ^= cross & (Q[:, 0] < x)
    return inside


def _tri_area(uv, t):
    a, b, c = uv[t[:, 0]], uv[t[:, 1]], uv[t[:, 2]]
    return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])


def reinforce(uv, tris, patch, extra):
    """The solver's reinforcement of a mesh (pattern positions uv (N,2), triangles (T,3), panel of each point) from a
    garment_extra: {"tri_scale" (T,4): stretch-weft, stretch-warp, shear and bending multipliers, "tri_density" (T,)
    g/m² added, "hinges" (H,8) garment_link's fold hinges of the internal lines, "point_grain" (N,) radians,
    "flip" (N,) bool: the point's panel has Flip Normal, "vside" (T,3) int: the side (-1 / 1) of the triangle at each
    of its points that is on a sharp fold line (0 elsewhere), "regions" (T,) int: 1 strengthened, 2 bonded, 3 taped, 4 skived,
    "elastic" (E,4): x0 x1 rest k, a spring on each mesh edge along an elastic (rest: Ratio of its pattern length, k:
    ELASTIC_EA x Strength over that length, N/m)}."""
    import garment_link as gl
    uv = np.asarray(uv, dtype=float)[:, :2]
    tris = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    patch = np.asarray(patch)
    T, N = len(tris), len(uv)
    scale, dens = np.ones((T, 4)), np.zeros(T)
    grain, flip = np.zeros(N), np.zeros(N, dtype=bool)
    vside, regions = np.zeros((T, 3), dtype=np.int32), np.zeros(T, dtype=np.int32)
    hinges, elastic = [], []
    mesh_edges = None
    tri_panel = patch[tris[:, 0]] if T else np.zeros(0, dtype=patch.dtype)
    cen = uv[tris].mean(axis=1) if T else np.zeros((0, 2))
    for name, e in (extra or {}).get("panels", {}).items():
        psel = patch == name
        tsel = np.flatnonzero(tri_panel == name)
        if not psel.any():
            continue
        if e.get("grain"):
            grain[psel] = math.radians(float(e["grain"]))
        if e.get("flip"):
            flip[psel] = True
        if e.get("strengthen"):
            scale[tsel, :3] *= STRENGTHEN[0]
            scale[tsel, 3] *= STRENGTHEN[1]
            regions[tsel] = 1
        for b in e.get("bonds") or ():
            got = tsel if b.get("poly") is None else tsel[inside_polygon(cen[tsel], b["poly"])]
            scale[got, :3] *= float(b["stretch"])
            scale[got, 3] *= float(b["bend"])
            dens[got] += float(b["density"])
            regions[got] = np.maximum(regions[got], 2)
        pts = np.flatnonzero(psel)
        for t in e.get("tapes") or ():
            d, _ = _dist_to_line(uv[pts], t["line"])
            on = np.zeros(N, dtype=bool)
            on[pts[d < ON_LINE]] = True
            dc, _ = _dist_to_line(cen[tsel], t["line"])
            got = tsel[(on[tris[tsel]].sum(axis=1) >= 2) | (dc < float(t["width"]) / 2)]
            scale[got, :3] *= float(t["stretch"])
            scale[got, 3] *= float(t["bend"])
            regions[got] = 3
        for sk in e.get("skives") or ():                   # Skive: thinner, so stretch x (1 - a) and bending x (1 - a)^3
            got = tsel if sk.get("poly") is None else tsel[inside_polygon(cen[tsel], sk["poly"])]
            a = min(max(float(sk["amount"]) / 100.0, 0.0), 1.0)
            scale[got, :3] *= max(1.0 - a, SKIVE_FLOOR[0])
            scale[got, 3] *= max((1.0 - a) ** 3, SKIVE_FLOOR[1])
            regions[got] = 4
        for el in e.get("elastics") or ():
            if mesh_edges is None:
                mesh_edges = {(int(min(x, y)), int(max(x, y))) for t_ in tris for x, y in ((t_[0], t_[1]), (t_[1], t_[2]), (t_[2], t_[0]))}
            d, _ = _dist_to_line(uv[pts], el["line"])
            on = pts[d < ON_LINE]
            order = on[np.argsort(_arc_param(uv[on], el["line"]))]
            for x, y in zip(order, order[1:]):
                if (int(min(x, y)), int(max(x, y))) not in mesh_edges:
                    continue
                d0 = float(np.linalg.norm(uv[y] - uv[x]))
                if d0 > 1e-9:
                    elastic.append((x, y, d0 * float(el["ratio"]) / 100.0, ELASTIC_EA * float(el["strength"]) / d0))
        for f in e.get("folds") or ():
            d, _ = _dist_to_line(uv[pts], f["line"])
            on = np.zeros(N, dtype=bool)
            on[pts[d < ON_LINE]] = True
            edges = {}
            for t_ in tsel:
                tri = tris[t_]
                for k in range(3):
                    a, b = int(tri[k]), int(tri[(k + 1) % 3])
                    if on[a] and on[b]:
                        mid = (uv[a] + uv[b]) / 2
                        if _dist_to_line(mid[None], f["line"])[0][0] < ON_LINE:
                            edges.setdefault((min(a, b), max(a, b)), []).append(t_)
            if f.get("rendering") == "sharp":
                _, sd = _dist_to_line(cen[tsel], f["line"])
                for t_, s_ in zip(tsel, sd):
                    for k in range(3):
                        if on[tris[t_][k]]:
                            vside[t_, k] = 1 if s_ >= 0 else -1
            if f.get("strength", 0) <= 0:
                continue
            k_ = float(f["strength"]) * gl.FOLD_UNIT
            bend = math.radians(180.0 - float(f["angle"]))
            variable = f.get("mode") == "variable"
            if variable:                                    # Variable: the angle along the line from its start to its end
                Lf = np.asarray(f["line"], dtype=float)[:, :2]
                total = float(np.linalg.norm(np.diff(Lf, axis=0), axis=1).sum()) or 1.0
            for (a, b), ts in edges.items():
                if len(ts) != 2:
                    continue
                if variable:
                    t_ = float(_arc_param(((uv[a] + uv[b]) / 2)[None], Lf)[0]) / total
                    bend = math.radians(180.0 - (float(f["angle_start"]) + (float(f["angle_end"]) - float(f["angle_start"])) * t_))
                wa = int(next(x for x in tris[ts[0]] if x not in (a, b)))
                wb = int(next(x for x in tris[ts[1]] if x not in (a, b)))
                ar = (uv[b, 0] - uv[a, 0]) * (uv[wa, 1] - uv[a, 1]) - (uv[wa, 0] - uv[a, 0]) * (uv[b, 1] - uv[a, 1])
                u, v = (b, wa) if ar > 0 else (wa, b)       # (a, u, v) counter-clockwise in pattern space: its normal the front
                if e.get("flip"):
                    u, v = v, u                             # Flip Normal: the front is the other side
                hinges.append((a, b, u, v, wa, wb, k_, bend))
    return {"tri_scale": scale.astype(np.float32), "tri_density": dens.astype(np.float32),
            "hinges": np.array(hinges, dtype=np.float32).reshape(-1, 8), "point_grain": grain.astype(np.float32),
            "flip": flip, "vside": vside, "regions": regions, "elastic": np.array(elastic, dtype=np.float32).reshape(-1, 4)}


def solver_arrays(r):
    """The parts of reinforce's result that go to the solver (empty when they change nothing)."""
    out = {}
    if (r["tri_scale"] != 1).any():
        out["tri_scale"] = r["tri_scale"]
    if (r["tri_density"] != 0).any():
        out["tri_density"] = r["tri_density"]
    if len(r["hinges"]):
        out["hinges"] = r["hinges"]
    if (r["point_grain"] != 0).any():
        out["point_grain"] = r["point_grain"]
    if len(r.get("elastic", ())):
        out["elastic"] = r["elastic"]
    return out


# ---- Garment Mesh: texture uv, winding of flipped panels, display colours
def mesh_uv(pattern, patch, extra):
    """Point uv (N,2) of Edit Texture: (R(-rot) (q - origin - offset)) / size, origin (0, 0) with Unified Map, else the
    panel's box corner; Texture Repeat off holds it to 0 - 1."""
    q = np.asarray(pattern, dtype=float)[:, :2]
    uv = q.copy()
    unified = extra.get("unified", True)
    names = np.asarray(patch)
    for name in dict.fromkeys(names.tolist()):
        sel = names == name
        e = extra.get("panels", {}).get(name, {})
        origin = np.zeros(2) if unified else q[sel].min(axis=0)
        t = e.get("tex") or {}
        off = np.asarray(t.get("offset", (0.0, 0.0)), dtype=float)
        size = np.asarray(t.get("scale", (1.0, 1.0)), dtype=float)
        a = math.radians(-float(t.get("rot", 0.0)))
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        uv[sel] = ((q[sel] - origin - off) @ R.T) / size
    if not extra.get("repeat", True):
        uv = np.clip(uv, 0.0, 1.0)
    return uv


def cook_mesh(py):
    """Python SOP at the end of Garment Mesh: uv of Edit Texture, prim `flipnormal` (the Reverse after it winds those
    panels the other way), prim `reinforce` and Cd / Alpha of Strengthen (orange), Bond (translucent orange) and Seam
    Taping (orange)."""
    geo = py.geometry()
    extra = extra_of_geo(geo)
    geo.addAttrib(hou.attribType.Prim, "flipnormal", 0)
    if not extra or geo.findPointAttrib("pattern") is None or geo.findPointAttrib("patch") is None:
        return
    pattern = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)
    patch = np.array(geo.pointStringAttribValues("patch"))
    uv = mesh_uv(pattern, patch, extra)
    if geo.findPointAttrib("uv") is None:
        geo.addAttrib(hou.attribType.Point, "uv", (0.0, 0.0, 0.0))
    geo.setPointFloatAttribValuesFromString("uv", np.c_[uv, np.zeros(len(uv))].astype(np.float32).tobytes(), hou.numericData.Float32)
    tris = np.array([[v.point().number() for v in p.vertices()][:3] for p in geo.prims()], dtype=np.int64).reshape(-1, 3)
    r = reinforce(pattern, tris, patch, extra)
    tri_panel = patch[tris[:, 0]] if len(tris) else np.zeros(0)
    flipped = {n for n, e in extra.get("panels", {}).items() if e.get("flip")}
    geo.setPrimIntAttribValuesFromString("flipnormal", np.isin(tri_panel, list(flipped)).astype(np.int32).tobytes()) if len(tris) else None
    import garment_layer as gly                            # Freeze (ice blue) and Deactivate (grey, see-through) on top
    state = {n: (gly.DEACTIVE_COLOR, 0.35) if e.get("deactivate") else (gly.FROZEN_COLOR, 1.0) for n, e in extra.get("panels", {}).items()
             if e.get("deactivate") or e.get("frozen")}
    if (r["regions"] > 0).any() or state:
        geo.addAttrib(hou.attribType.Prim, "reinforce", 0)
        geo.setPrimIntAttribValuesFromString("reinforce", r["regions"].astype(np.int32).tobytes())
        cd = np.ones((len(tris), 3), dtype=np.float32)
        alpha = np.ones(len(tris), dtype=np.float32)
        cd[r["regions"] > 0] = ORANGE
        alpha[r["regions"] == 2] = BOND_ALPHA
        cd[r["regions"] == 4] = SKIVE_COLOR
        alpha[r["regions"] == 4] = SKIVE_ALPHA
        for n, (c, al) in state.items():
            sel = tri_panel == n
            cd[sel] = c
            alpha[sel] = al
        geo.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
        geo.addAttrib(hou.attribType.Prim, "Alpha", 1.0)
        geo.setPrimFloatAttribValuesFromString("Cd", cd.tobytes())
        geo.setPrimFloatAttribValuesFromString("Alpha", alpha.tobytes())


# ---- Garment Sim: the normals of sharp folds
_NORMALS = {}


def fold_normals(P, tris, vside, sign=1.0):
    """Vertex normals (T*3, 3): each point's average of its triangles' normals, those on a sharp fold line per side."""
    P = np.asarray(P, dtype=float)
    tris = np.asarray(tris, dtype=np.int64)
    tn = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]]) * sign
    key = (tris * 3 + (np.asarray(vside) + 1)).ravel()
    acc = np.zeros((len(P) * 3, 3))
    np.add.at(acc, key, np.repeat(tn, 3, axis=0))
    VN = acc[key]
    ln = np.linalg.norm(VN, axis=1, keepdims=True)
    return (VN / np.maximum(ln, 1e-20)).astype(np.float32)


def apply_fold_normals(geo):
    """Fold Rendering sharp: the garment's vertex normals split along those internal lines (nothing when none)."""
    extra = extra_of_geo(geo)
    if not extra or not any(f.get("rendering") == "sharp" for e in extra.get("panels", {}).values() for f in e.get("folds") or ()):
        return False
    if geo.findPrimAttrib("p0") is None or geo.findPointAttrib("pattern") is None:
        return False
    tris = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1)
    if tris.min() < 0:
        return False
    pattern = geo.pointFloatAttribValuesAsString("pattern")
    key = (geo.intrinsicValue("pointcount"), hash(pattern), geo.attribValue("garment_extra"))
    vside = _NORMALS.get(key)
    if vside is None:
        r = reinforce(np.frombuffer(pattern, dtype=np.float32).reshape(-1, 3), tris, np.array(geo.pointStringAttribValues("patch")), extra)
        vside = r["vside"]
        _NORMALS.clear()
        _NORMALS[key] = vside
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    n0 = np.array(geo.prim(0).normal(), dtype=float)
    a, b, c = (P[tris[0, k]].astype(float) for k in range(3))
    sign = 1.0 if np.dot(np.cross(b - a, c - a), n0) >= 0 else -1.0   # Houdini's winding
    if geo.findVertexAttrib("N") is None:
        geo.addAttrib(hou.attribType.Vertex, "N", (0.0, 0.0, 0.0))
    geo.setVertexFloatAttribValuesFromString("N", fold_normals(P, tris, vside, sign).tobytes())
    return True


# ---- Fabric List management (Garment Sim)
def _gs():
    import garment_shape
    return garment_shape


def fabric_users(node, name):
    """Names of the panels (Garment Pattern upstream of Garment Sim `node`) that use fabric `name`."""
    pat = _gs().pattern_of(node)
    if pat is None:
        return []
    return [p["name"] for p in gp.load(pat)[0] if (p.get("fabric") or gp.DEFAULT_FABRIC) == name]


def copy_fabric(node, name, new=None):
    """Copy Fabric: a new fabric of the Fabric List with `name`'s values (Default_Fabric too).  -> its name."""
    f = next((x for x in _gs().fabric_list(node) if x["name"] == name), None)
    if f is None:
        raise ValueError("no fabric %r" % name)
    import garment_link as gl
    return _gs().add_fabric(node, new or name + "_copy", **{k: f[k] for k in gl.FABRIC})


def delete_fabric(node, name, force=False):
    """Delete Fabric: refused while panels use it (force: they go back to Default_Fabric).  -> the panels given back."""
    users = fabric_users(node, name)
    if users and not force:
        raise ValueError("%s is used by %s: apply another fabric to them first (or Delete Unused Fabrics)" % (name, ", ".join(users)))
    return _gs().delete_fabric(node, name)


def delete_unused(node):
    """Delete every fabric of the Fabric List no panel uses (Default_Fabric stays).  -> their names."""
    gone = [f["name"] for f in _gs().fabric_list(node)[1:] if not fabric_users(node, f["name"])]
    with hou.undos.group("Delete Unused Fabrics"):
        for name in gone:
            _gs().delete_fabric(node, name)
    return gone


def rename_fabric(node, old, new):
    """Rename Fabric: the row's name and the panels that use it.  -> the panels renamed with it."""
    gs = _gs()
    new = (new or "").strip()
    if old == gp.DEFAULT_FABRIC:
        raise ValueError("Default_Fabric keeps its name")
    if not new or new in gs.fabric_names(node):
        raise ValueError("%r is empty or taken" % new)
    i = gs._fabric_row(node, old)
    if i is None:
        raise ValueError("no fabric %r" % old)
    pat = gs.pattern_of(node)
    with hou.undos.group("Rename Fabric %s" % old):
        node.parm("fname%d" % i).set(new)
        moved = gp.replace_fabric(pat, old, new) if pat is not None else []
    return moved


def reset_fabric(node, name):
    """Reset Fabric: its values back to the defaults (Default_Fabric: Garment Sim's Default Fabric folder)."""
    gs = _gs()
    if name == gp.DEFAULT_FABRIC:
        return gs.reset_fabric(node)
    i = gs._fabric_row(node, name)
    if i is None:
        raise ValueError("no fabric %r" % name)
    return gs.reset_fabric_entry(node, i)


def apply_fabric(node, name, panels):
    """Apply Fabric to the panels (Garment Pattern upstream)."""
    if name not in _gs().fabric_names(node):
        raise ValueError("no fabric %r" % name)
    pat = _gs().pattern_of(node)
    if pat is None:
        raise ValueError("no Garment Pattern upstream")
    gp.set_panel_fabric(pat, list(panels), name)
    return list(panels)


def apply_new_fabric(node, panels, name=None):
    """Apply to New Fabric: a copy of the first panel's fabric, given to the panels.  -> the new fabric's name."""
    pat = _gs().pattern_of(node)
    if pat is None:
        raise ValueError("no Garment Pattern upstream")
    first = next(p for p in gp.load(pat)[0] if p["name"] == list(panels)[0])
    with hou.undos.group("Apply to New Fabric"):
        new = copy_fabric(node, first.get("fabric") or gp.DEFAULT_FABRIC, name or "Fabric")
        apply_fabric(node, new, panels)
    return new


# ---- Detail: 0 - 99 sliders of the physical values
DETAIL = {"stretchweft": (1.0, 10000.0, True), "stretchwarp": (1.0, 10000.0, True), "shear": (0.1, 10000.0, True),
          "bendweft": (1.0e-7, 1.0e-2, True), "bendwarp": (1.0e-7, 1.0e-2, True), "bucklingratio": (0.0, 100.0, False),
          "bucklingstiffness": (0.0, 100.0, False), "density": (10.0, 1000.0, True), "fabricfriction": (0.0, 2.0, False)}
GROUPED = {"stretchweft": "stretchwarp", "stretchwarp": "stretchweft", "bendweft": "bendwarp", "bendwarp": "bendweft"}


def to_slider(key, value):
    lo, hi, log = DETAIL[key]
    if log:
        s = 99.0 * math.log(max(value, lo) / lo) / math.log(hi / lo)
    else:
        s = 99.0 * (value - lo) / (hi - lo)
    return int(round(min(max(s, 0.0), 99.0)))


def from_slider(key, s):
    lo, hi, log = DETAIL[key]
    s = min(max(float(s), 0.0), 99.0) / 99.0
    return lo * (hi / lo) ** s if log else lo + s * (hi - lo)


def _fabric_parm(node, fabric, key):
    gs = _gs()
    if fabric == gp.DEFAULT_FABRIC:
        return node.parm(key)
    i = gs._fabric_row(node, fabric)
    if i is None:
        raise ValueError("no fabric %r" % fabric)
    return node.parm(gs.FABRIC_PARMS[key] % i)


def detail(node, fabric=gp.DEFAULT_FABRIC):
    """{key: slider 0 - 99} of a fabric's physical values."""
    return {k: to_slider(k, _fabric_parm(node, fabric, k).eval()) for k in DETAIL}


def set_detail(node, fabric, key, slider, grouped=None):
    """A Detail slider of a fabric: the physical value it maps to; Grouped (node's Grouped Editing when None) sets the
    weft and warp of stretch / bending together.  -> {key: value set}."""
    if key not in DETAIL:
        raise ValueError("no Detail slider %r" % key)
    if grouped is None:
        grouped = bool(node.parm("detailgrouped") and node.evalParm("detailgrouped"))
    keys = [key] + ([GROUPED[key]] if grouped and key in GROUPED else [])
    out = {}
    with hou.undos.group("Fabric Detail %s" % key):
        for k in keys:
            v = from_slider(k, slider)
            _fabric_parm(node, fabric, k).set(v)
            out[k] = v
        sync_detail(node)
    return out


def detail_changed(node, key):
    """Callback of Garment Sim's Default Fabric Detail slider `d<key>`."""
    return set_detail(node, gp.DEFAULT_FABRIC, key, node.evalParm("d" + key))


def sync_detail(node):
    """The Default Fabric's Detail sliders follow its physical values."""
    with hou.undos.disabler():
        for k in DETAIL:
            p = node.parm("d" + k)
            if p is not None:
                v = to_slider(k, node.evalParm(k))
                if p.eval() != v:
                    p.set(v)


def rename_dialog(node, name):
    """Button Rename... of a Fabric List row."""
    ok, text = hou.ui.readInput("New name of %s" % name, buttons=("Rename", "Cancel"), initial_contents=name, title="Rename Fabric")
    if ok == 0 and text.strip() != name:
        try:
            return rename_fabric(node, name, text)
        except ValueError as e:
            hou.ui.displayMessage(str(e), title="Rename Fabric")
    return None


def delete_dialog(node, name):
    """Button Delete of a Fabric List row: refused (with a message) while panels use the fabric."""
    try:
        return delete_fabric(node, name)
    except ValueError as e:
        hou.ui.displayMessage(str(e), title="Delete Fabric")
        return None


# ---- Garment Pattern's Texture and Grainline parameters (the panel of Panel Simulation Properties)
def tex_to_parms(node):
    """The Texture and Grainline values of the Panel chosen in Panel Simulation Properties."""
    name = node.evalParm("proppanel")
    p = next((q for q in gp.load(node)[0] if q["name"] == name), None)
    t = (p or {}).get("tex") or {}
    with hou.undos.disabler():
        node.parmTuple("ptexoffset").set(tuple(t.get("offset", (0.0, 0.0))))
        node.parmTuple("ptexscale").set(tuple(t.get("scale", (1.0, 1.0))))
        node.parm("ptexrot").set(float(t.get("rot", 0.0)))
        node.parm("pgrain").set(float((p or {}).get("grain", 0.0)))


def tex_from_parms(node):
    """Texture and Grainline parameters -> the Panel's texture and grainline."""
    name = node.evalParm("proppanel")
    if not name:
        return None
    set_texture(node, [name], node.parmTuple("ptexoffset").eval(), node.parmTuple("ptexscale").eval(), node.evalParm("ptexrot"))
    set_grain(node, [name], node.evalParm("pgrain"))
    return name
