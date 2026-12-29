"""Fit maps and 3D colours of Garment Sim (ladder stage 4, wave 4B; docs/md_comparison.md rows 237, 240, 244, 253).

From the garment as simulated (each triangle's 3D shape against its 2D pattern) the fit_map node of Garment Sim
writes point attributes on its output and, for the map chosen in Fit Map, colours them (Cd):
  strain      %, the larger principal stretch of the cloth minus 1 (straindir: its 3D direction)
  tension     N/m, the cloth's line force along that direction: the fabric's Stretch-Weft / Warp (Garment Sim's Fabric
              List, N/m) along it times the strain (0 when compressed)
  stress      kPa, tension over the cloth's thickness (twice its Collision Thickness)
  fit         0 Comfortable, 1 Tight, 2 Can't Wear: strain against the Strain Limit (Garment Sim's, Global, or each
              fabric's own: Fabric List > Strain Limit; Tight from Tight Ratio x the limit on)
  pressure    kPa, how hard the cloth presses on the avatar: the inward part of the stretch forces on a point within
              contact distance of the skin, over the point's area (the Pressure Points map)
  Each triangle's values go to its points area-weighted (each point the mean of the triangles at it).
Garment Fit Properties: Range (min / max, or from the garment), Unit (kPa, gf/cm^2, mmHg; strain in %), Display
gradient or bands, Shading mesh (point colours blended) or face (a colour per triangle).  Show 3D Color colours the
cloth by state instead: Freeze blue, Solidify purple, Strengthen orange, Subdivide cyan, a layer above 0 lighter
blue, deactivated grey.  probe() answers a click (MD's point read-out of the maps): direction, stretch %, tension,
stress, pressure, fit."""
import numpy as np
import hou

MAPS = ("off", "strain", "stress", "fit", "pressure")
UNITS = ("kpa", "gfcm2", "mmhg")
TO_UNIT = {"kpa": 1.0, "gfcm2": 10.197162, "mmhg": 7.500617}   # from kPa
FIT_COLORS = ((0.25, 0.8, 0.3), (1.0, 0.85, 0.1), (0.95, 0.15, 0.1))   # Comfortable, Tight, Can't Wear
FIT_NAMES = ("Comfortable", "Tight", "Can't Wear")
STATE_COLORS = {"base": (0.78, 0.78, 0.76), "freeze": (0.2, 0.45, 1.0), "solidify": (0.62, 0.3, 0.92), "strengthen": (1.0, 0.55, 0.1),
                "subdivide": (0.15, 0.85, 0.85), "layer": (0.55, 0.75, 1.0), "deactivate": (0.5, 0.5, 0.5)}
CONTACT_GAP = 0.004                                  # m past Skin Offset + Collision Thickness that a point still counts as touching


def _ramp(t):
    """Blue - cyan - green - yellow - red for t in 0..1."""
    t = np.clip(np.asarray(t, dtype=float), 0.0, 1.0)
    stops = np.array([[0.1, 0.25, 0.9], [0.1, 0.8, 0.9], [0.2, 0.8, 0.25], [1.0, 0.85, 0.1], [0.95, 0.15, 0.1]])
    x = t * (len(stops) - 1)
    k = np.minimum(x.astype(int), len(stops) - 2)
    f = (x - k)[:, None]
    return stops[k] * (1 - f) + stops[k + 1] * f


def strain_limits(node, fabric_names):
    """Strain Limit (%) of each point's fabric: Global (Garment Sim's Strain Limit) or per fabric (Fabric List > Strain
    Limit; 0 there: the global one)."""
    glob = float(node.evalParm("strainlimit")) if node.parm("strainlimit") is not None else 15.0
    if node.parm("strainlimitmode") is None or node.evalParm("strainlimitmode") == 0:
        return np.full(len(fabric_names), glob)
    own = {}
    for i in range(1, (node.evalParm("fabrics") if node.parm("fabrics") is not None else 0) + 1):
        if node.parm("fstrainlimit%d" % i) is not None and node.evalParm("fstrainlimit%d" % i) > 0:
            own[node.evalParm("fname%d" % i).strip()] = float(node.evalParm("fstrainlimit%d" % i))
    return np.array([own.get(n, glob) for n in fabric_names], dtype=float)


def compute(P, uv, tris, kweft, kwarp, thick, limit, tight, bodydist=None, bodyn=None, contact=0.0):
    """The maps of a garment: P (N,3), pattern positions uv (N,2), triangles (T,3), per point the fabric's stretch
    weft / warp (N/m), Collision Thickness (m), Strain Limit (%); tight: Tight Ratio (0..1); bodydist / bodyn (N,) /
    (N,3) the signed distance to the skin and its outward normal there (None: no pressure); contact: Skin Offset +
    Collision Thickness.  -> dict of per point arrays (strain %, straindir, tension N/m, stress kPa, fit, pressure kPa)
    and the per triangle ones (tri_*)."""
    P, uv, tris = np.asarray(P, dtype=float), np.asarray(uv, dtype=float)[:, :2], np.asarray(tris, dtype=np.int64)
    N = len(P)
    Dm = np.stack([uv[tris[:, 1]] - uv[tris[:, 0]], uv[tris[:, 2]] - uv[tris[:, 0]]], axis=2)       # (T,2,2)
    Ds = np.stack([P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]]], axis=2)           # (T,3,2)
    det = Dm[:, 0, 0] * Dm[:, 1, 1] - Dm[:, 0, 1] * Dm[:, 1, 0]
    ok = np.abs(det) > 1e-14
    Dinv = np.zeros_like(Dm)
    Dinv[ok] = np.linalg.inv(Dm[ok])
    F = Ds @ Dinv                                                                                     # (T,3,2)
    U, S, Vt = np.linalg.svd(F, full_matrices=False)
    s1 = S[:, 0]
    d3 = U[:, :, 0]
    v2 = Vt[:, 0, :]                                                                                   # pattern direction of it
    t0 = tris[:, 0]
    kdir = kweft[t0] * v2[:, 0] ** 2 + kwarp[t0] * v2[:, 1] ** 2
    strain = (s1 - 1.0) * 100.0
    tension = np.maximum(kdir * (s1 - 1.0), 0.0)
    stress = tension / np.maximum(2.0 * thick[t0], 1e-6) / 1000.0
    area3 = 0.5 * np.linalg.norm(np.cross(Ds[:, :, 0], Ds[:, :, 1]), axis=1)
    area0 = 0.5 * np.abs(det)
    w = np.zeros(N)
    acc = {k: np.zeros(N) for k in ("strain", "tension", "stress")}
    dacc = np.zeros((N, 3))
    for k in range(3):
        np.add.at(w, tris[:, k], area3)
        for name, v in (("strain", strain), ("tension", tension), ("stress", stress)):
            np.add.at(acc[name], tris[:, k], v * area3)
        np.add.at(dacc, tris[:, k], d3 * (area3 * np.sign((d3 @ np.array([0.577, 0.577, 0.577])) + 1e-9))[:, None])
    w = np.maximum(w, 1e-20)
    out = {k: v / w for k, v in acc.items()}
    out["straindir"] = dacc / np.maximum(np.linalg.norm(dacc, axis=1, keepdims=True), 1e-12)
    lim = np.maximum(np.asarray(limit, dtype=float), 1e-6)
    out["fit"] = np.where(out["strain"] >= lim, 2, np.where(out["strain"] >= tight * lim, 1, 0)).astype(np.int64)
    pressure = np.zeros(N)
    if bodydist is not None:
        # the stretch forces on the points (St. Venant-Kirchhoff in pattern space: Green strain, the fabric's
        # weft / warp stiffness, shear as their mean), and their part into the skin over the point's area
        E = 0.5 * (np.transpose(F, (0, 2, 1)) @ F - np.eye(2)[None])
        km = 0.5 * (kweft[t0] + kwarp[t0])
        S2 = np.stack([np.stack([kweft[t0] * E[:, 0, 0], km * E[:, 0, 1]], 1), np.stack([km * E[:, 1, 0], kwarp[t0] * E[:, 1, 1]], 1)], 1)
        P1 = F @ S2                                                                                    # (T,3,2)
        g1, g2 = Dinv[:, 0, :], Dinv[:, 1, :]
        f1 = -area0[:, None] * np.einsum("tij,tj->ti", P1, g1)
        f2 = -area0[:, None] * np.einsum("tij,tj->ti", P1, g2)
        f0 = -(f1 + f2)
        force = np.zeros((N, 3))
        for k, f in enumerate((f0, f1, f2)):
            np.add.at(force, tris[:, k], f)
        pa = np.zeros(N)
        for k in range(3):
            np.add.at(pa, tris[:, k], area3 / 3.0)
        touching = np.asarray(bodydist) <= contact + CONTACT_GAP
        push = np.maximum(-(force * np.asarray(bodyn, dtype=float)).sum(1), 0.0)
        pressure = np.where(touching, push / np.maximum(pa, 1e-12), 0.0) / 1000.0
    out["pressure"] = pressure
    out.update({"tri_strain": strain, "tri_tension": tension, "tri_stress": stress, "tri_dir": d3})
    return out


def _unit_of(node, what):
    if what in ("strain", "fit"):
        return "%"
    u = node.evalParm("fitunit") if node.parm("fitunit") is not None else "kpa"
    return u if u in UNITS else "kpa"


def display_values(node, maps, what):
    """(values in the display unit, unit) of map `what`."""
    if what == "strain":
        return maps["strain"], "%"
    u = _unit_of(node, what)
    return maps[what] * TO_UNIT[u], u


def colours(node, maps, what):
    """Cd (N,3) of map `what`: Fit by its three bands; the others by Garment Fit Properties' range and display."""
    if what == "fit":
        return np.array(FIT_COLORS)[maps["fit"]]
    v, _ = display_values(node, maps, what)
    if node.parm("fitauto") is not None and node.evalParm("fitauto"):
        lo, hi = float(np.min(v)) if len(v) else 0.0, float(np.max(v)) if len(v) else 1.0
    else:
        lo, hi = node.parmTuple("fitrange").eval() if node.parmTuple("fitrange") is not None else (0.0, 10.0)
    t = (v - lo) / max(hi - lo, 1e-12)
    if node.parm("fitdisplay") is not None and node.evalParm("fitdisplay") == 1:
        bands = max(int(node.evalParm("fitbands")), 2)
        t = np.floor(np.clip(t, 0.0, 0.999999) * bands) / (bands - 1)
    return _ramp(t)


def state_colours(geo, node):
    """Cd (N,3) of Show 3D Color: the panels' and points' simulation state."""
    import garment_fabric, garment_pin
    N = geo.intrinsicValue("pointcount")
    C = np.tile(STATE_COLORS["base"], (N, 1))
    patch = np.array(geo.pointStringAttribValues("patch")) if geo.findPointAttrib("patch") is not None else np.full(N, "")
    panels = (garment_fabric.extra_of_geo(geo) or {}).get("panels", {})
    sub = np.array(geo.pointIntAttribValues("subdiv")) if geo.findPointAttrib("subdiv") is not None else np.zeros(N, dtype=int)
    order = []
    for name, e in panels.items():
        sel = patch == name
        if e.get("layer", 0) > 0:
            order.append((0, sel, "layer"))
        if e.get("strengthen"):
            order.append((2, sel, "strengthen"))
        if float(e.get("solidify") or 0) > 0:
            order.append((3, sel, "solidify"))
        if e.get("frozen"):
            order.append((4, sel, "freeze"))
        if e.get("deactivate"):
            order.append((5, sel, "deactivate"))
    order.append((1, sub > 0, "subdivide"))
    try:
        uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
        P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
        tris = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1) \
            if geo.findPrimAttrib("p0") is not None else np.zeros((0, 3), dtype=np.int64)
        part = garment_pin.solver_arrays(node, patch, uv, tris, P) if len(tris) else {}
    except (hou.Error, ValueError):
        part = {}
    for k, name in (("partial_solid", "solidify"), ("partial_frozen", "freeze")):
        if k in part:
            m = np.zeros(N, dtype=bool)
            m[part[k]] = True
            order.append((3 if name == "solidify" else 4, m, name))
    for _, sel, name in sorted(order, key=lambda r: r[0]):
        C[sel] = STATE_COLORS[name]
    return C


def maps_of_geo(geo, node):
    """compute() on a geometry of Garment Sim (the fit_body node's: P, pattern, patch, fabric, triangles p0 p1 p2,
    bodydist, bodyn)."""
    import garment_shape as gs
    import garment_link as gl
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    if geo.findPrimAttrib("p0") is not None:
        tris = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1).astype(np.int64)
    else:
        tris = np.array([[v.point().number() for v in pr.vertices()][:3] for pr in geo.prims()], dtype=np.int64).reshape(-1, 3)
    tris = tris[tris.min(axis=1) >= 0]
    fabrics = gs.fabric_list(node)
    row = {f["name"]: f for f in fabrics}
    names = geo.pointStringAttribValues("fabric") if geo.findPointAttrib("fabric") is not None else [gl.DEFAULT_FABRIC] * len(P)
    fab = [row.get(n or gl.DEFAULT_FABRIC, fabrics[0]) for n in names]
    kweft = np.array([f["stretchweft"] for f in fab], dtype=float)
    kwarp = np.array([f["stretchwarp"] for f in fab], dtype=float)
    thick = np.array([f["thickness"] for f in fab], dtype=float)
    if geo.findPointAttrib("cthick") is not None:
        own = np.frombuffer(geo.pointFloatAttribValuesAsString("cthick"), dtype=np.float32).astype(float)
        thick = np.where(own > 0, own, thick)
    limit = strain_limits(node, [n or gl.DEFAULT_FABRIC for n in names])
    tight = float(node.evalParm("tightratio")) if node.parm("tightratio") is not None else 0.5
    bd = np.array(geo.pointFloatAttribValues("bodydist")) if geo.findPointAttrib("bodydist") is not None else None
    bn = np.array(geo.pointFloatAttribValues("bodyn")).reshape(-1, 3) if geo.findPointAttrib("bodyn") is not None else None
    contact = float(node.evalParm("skinoffset")) + thick
    return compute(P, uv, tris, kweft, kwarp, thick, limit, tight, bd, bn, contact)


def hide_bond_skive(geo):
    """Show Bond/Skive off: the Bond and Skive regions (prim `reinforce` 2 and 4 of Garment Mesh) drawn as plain cloth."""
    if geo.findPrimAttrib("reinforce") is None or geo.findPrimAttrib("Cd") is None:
        return 0
    reg = np.frombuffer(geo.primIntAttribValuesAsString("reinforce"), dtype=np.int32)
    sel = (reg == 2) | (reg == 4)
    if not sel.any():
        return 0
    cd = np.frombuffer(geo.primFloatAttribValuesAsString("Cd"), dtype=np.float32).reshape(-1, 3).copy()
    cd[sel] = 1.0
    geo.setPrimFloatAttribValuesFromString("Cd", cd.tobytes())
    if geo.findPrimAttrib("Alpha") is not None:
        al = np.frombuffer(geo.primFloatAttribValuesAsString("Alpha"), dtype=np.float32).copy()
        al[sel] = 1.0
        geo.setPrimFloatAttribValuesFromString("Alpha", al.tobytes())
    return int(sel.sum())


def cook(py):
    """Body of Garment Sim's fit_map SOP: the maps as point attributes and, for the chosen map, Cd; with Show 3D Color
    and no map, the state colours."""
    geo, node = py.geometry(), py.parent()
    what = MAPS[int(node.evalParm("fitmap"))] if node.parm("fitmap") is not None else "off"
    show = node.parm("show3dcolor") is not None and node.evalParm("show3dcolor")
    if not geo.intrinsicValue("pointcount") or geo.findPointAttrib("pattern") is None:
        return
    if node.parm("showbondskive") is not None and not node.evalParm("showbondskive"):
        hide_bond_skive(geo)
    if what != "off":
        m = maps_of_geo(geo, node)
        for name in ("strain", "tension", "stress", "pressure"):
            if geo.findPointAttrib(name) is None:
                geo.addAttrib(hou.attribType.Point, name, 0.0)
            geo.setPointFloatAttribValuesFromString(name, m[name].astype(np.float32).tobytes(), hou.numericData.Float32)
        if geo.findPointAttrib("fit") is None:
            geo.addAttrib(hou.attribType.Point, "fit", 0)
        geo.setPointIntAttribValues("fit", m["fit"].tolist())
        if geo.findPointAttrib("straindir") is None:
            geo.addAttrib(hou.attribType.Point, "straindir", (0.0, 0.0, 0.0))
        geo.setPointFloatAttribValuesFromString("straindir", m["straindir"].astype(np.float32).tobytes(), hou.numericData.Float32)
        C = colours(node, m, what)
        if node.parm("fitshade") is not None and node.evalParm("fitshade") == 1:
            # Face: one colour a triangle, of its points' mean value (Fit: the worst of its points)
            T = np.array([[v.point().number() for v in pr.vertices()][:3] for pr in geo.prims()], dtype=np.int64).reshape(-1, 3)
            pm = {k: m[k][T].mean(axis=1) for k in ("strain", "tension", "stress", "pressure")}
            pm["fit"] = m["fit"][T].max(axis=1)
            if geo.findPointAttrib("Cd") is not None:
                geo.findPointAttrib("Cd").destroy()
            if geo.findPrimAttrib("Cd") is None:
                geo.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
            geo.setPrimFloatAttribValuesFromString("Cd", np.asarray(colours(node, pm, what), dtype=np.float32).tobytes(), hou.numericData.Float32)
            return
    elif show:
        C = state_colours(geo, node)
    else:
        return
    if geo.findPointAttrib("Cd") is None:
        geo.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
    geo.setPointFloatAttribValuesFromString("Cd", np.asarray(C, dtype=np.float32).tobytes(), hou.numericData.Float32)


def probe(node, point):
    """The maps at a point of the garment Garment Sim shows (MD: hovering a fit map): {"strain" %, "direction" (3,),
    "tension" N/m, "stress" kPa and in the chosen unit, "pressure", "fit" name}."""
    geo = node.node("fit_body").geometry()
    m = maps_of_geo(geo, node)
    i = int(point)
    u = _unit_of(node, "stress")
    return {"strain": float(m["strain"][i]), "direction": tuple(float(x) for x in m["straindir"][i]), "tension": float(m["tension"][i]),
            "stress": float(m["stress"][i]), "stress_unit": float(m["stress"][i] * TO_UNIT[u]), "unit": u,
            "pressure": float(m["pressure"][i]), "fit": FIT_NAMES[int(m["fit"][i])]}
