"""Garment Finish: the garment as it leaves for rendering and games (ladder stage 5, wave 5A).

The SOP after Garment Sim (input 0: its garment, input 1: its TRIM output) that MD's export does: the output mesh
(Triangle / Quad Grid / Quad Optimized, Remesh to Retopology with Lock Remesh Patterns and Undo Remeshing; seams
welded), the Rendering Thickness (Add Pattern Thickness: front, back and side faces, Curved Side Geometry), the UV
layout (UV Packing, Arrange as Pattern, align / flip / rotate / fit 0 - 1, UDIM tiles, back and side UVs), the
materials (each face's fabric front / back / side: material_slot, shop_materialpath, Houdini materials, glTF / USD /
FBX export) and the buttons (Bake Textures, UV Snapshot, Export).  finish(src, settings) does the work on arrays;
cook(py) writes it:

  output 0  polygons wound as Houdini wants (normals to the front of the pattern, the back faces' away from it, the
            side faces' outward), prim strings panel, side ("front" / "back" / "side"), fabric, material_slot,
            shop_materialpath, prim groups front / back / side, vertex uv (tile + place), N and pattern; detail
            velvet_materials (slot -> material json), velvet_finish (the measures: mode, faces, quad ratio, seam
            matches, surface error to the drape, closed shell, uv overlap / gaps / coverage), uvlayout (json)
  output 1  the TRIM output with each primitive's material_slot / shop_materialpath and velvet_materials."""
import hashlib
import json
import math

import numpy as np
import hou

import garment_retopo as gr
import garment_uv as gu

DEFAULTS = {"mode": "quadopt", "size": 0.02, "grid": "pattern", "target": 3000, "lockpanels": [], "topology": None,
            "thick": True, "thickness": 0.0, "direction": "both", "curved": True, "curvature": 0.5, "sidesubdiv": 3,
            "uvmode": "pack", "padding": 0.008, "rotate": True, "lockratio": True, "tiles": 1, "fidelity": 256, "layout": None,
            "backuv": "separate", "sideuv": True}
_CACHE = {}


# ==== the work
def _corners(flat, wid):
    """Welded faces and, per corner, the flat (per panel) point: (faces, flat corners, kept face numbers)."""
    faces, fc, keep = [], [], []
    for fi, f in enumerate(flat["faces"]):
        g = [int(wid[v]) for v in f]
        pos = [k for k in range(len(g)) if len(g) == 1 or g[k] != g[k - 1]]
        h = [g[k] for k in pos]
        if len(h) >= 3 and len(set(h)) == len(h):
            faces.append(h); fc.append([int(f[k]) for k in pos]); keep.append(fi)
    return faces, fc, keep


def _high(src, pans):
    """The simulated surface per panel for the normal bake: pattern positions, triangles, normals (front of the
    pattern; the two sides of each seam averaged)."""
    import garment_trim
    N = garment_trim.front_normals(src["P"], src["q"], src["tris"], src["patch"], sorted(src["flipped"]))
    acc = N.copy()
    for i, la, lb in src["seams"]:
        m = N[la] + N[lb]
        acc[la] = m; acc[lb] = m
    acc /= np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-12)
    out = {}
    for name, p in pans.items():
        out[name] = {"q": p["q"], "tris": p["tris"], "N": acc[p["idx"]]}
    return out


def remesh_topology(src, s, stored=None):
    """The output topology: the stored one (Remesh to Retopology) or a remesh with the settings; panels in
    s["lockpanels"] keep the stored topology when there is one."""
    if stored and not s.get("remesh_now"):
        return gr.from_topology(src, stored)
    mesh = gr.remesh(src, s["mode"], size=s["size"], target=s["target"], grid=s["grid"])
    if stored and s.get("lockpanels"):
        old = gr.from_topology(src, stored)
        for name in s["lockpanels"]:
            if name in old["panels"]:
                mesh["panels"][name] = old["panels"][name]
    return mesh


def side_uv(W, th, faces_kind, tile, padding, rows_max=4000):
    """uv of the side faces (each border edge's strip of rows): strips one after the other along rows of a tile of
    their own, the scale the largest that fits.  -> {face index: (K,2) uv}."""
    side = [i for i, k in enumerate(faces_kind) if k == "side"]
    if not side:
        return {}
    # group the side faces by their border edge (corner tuples (v, k, S))
    edges = {}
    for i in side:
        c = th["corner"][i]
        b, a = c[0][0], c[1][0]
        edges.setdefault((a, b), []).append(i)
    # follow the border loops so neighbouring strips continue
    nxt = {a: (a, b) for (a, b) in edges}
    order, seen = [], set()
    for e in edges:
        if e in seen:
            continue
        cur = e
        while cur is not None and cur not in seen:
            seen.add(cur); order.append(cur)
            cur = nxt.get(cur[1])
    P = th["P"]
    thick = th.get("tvals")
    L = np.array([np.linalg.norm(W[b] - W[a]) for a, b in order])
    Hm = np.array([max(thick[a], thick[b]) * th.get("arc", 1.0) for a, b in order]) if thick is not None else np.full(len(order), 0.001)
    hmax = float(Hm.max())

    def place(s):
        u, v, rowh, out = padding, padding, hmax * s, {}
        for k, (a, b) in enumerate(order):
            w = L[k] * s
            if w > 1 - 2 * padding:
                return None
            if u + w > 1 - padding:
                u, v = padding, v + rowh + padding
            if v + rowh > 1 - padding:
                return None
            out[(a, b)] = (u, v, w, rowh)
            u += w
        return out
    lo, hi = 1e-3, 1e4
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        if place(mid) is None:
            hi = mid
        else:
            lo = mid
    lay = place(lo)
    corner = gu.tile_corner(tile)
    out = {}
    for e, fs in edges.items():
        u0, v0, w, h = lay[e]
        for i in fs:
            c = th["corner"][i]
            S = max(c[0][2], 1)
            pts = []
            for (v_, k, _), at_b in zip(c, (True, False, False, True)):
                pts.append((u0 + (w if at_b else 0.0), v0 + (1 - k / S) * h))
            out[i] = corner + np.array(pts)
    return out


def finish(src, s, stored=None, layout_override=None):
    """The finished garment as arrays (see the module doc); s: DEFAULTS' keys plus "mats" {fabric: material},
    "extra", "trim".  -> fin dict (garment_bake reads it)."""
    import garment_material as gm
    s = dict(DEFAULTS, **s)
    pans = gr.panels_of(src)
    mesh = remesh_topology(src, s, stored)
    mesh, inserted = gr.conform_seams(src, mesh)
    flat = gr.flatten(mesh)
    pairs, which, unmatched = gr.seam_matches(src, flat)
    wid, W = gr.weld(flat, pairs)
    faces, fc, keep = _corners(flat, wid)
    fpanel = flat["fpanel"][keep]
    # the panel's fabrics and thickness
    extra = s.get("extra") or {}
    mats = s.get("mats") or {}
    fabric_of = {}
    for name in pans:
        idx = pans[name]["idx"]
        front = str(src["fabric"][idx[0]]) if len(idx) else gm.DEFAULT_FABRIC
        fabric_of[name] = gm.panel_sides(extra, name, front)
    allm = {f: gm.complete(mats.get(f) or {}) for f in {x for v in fabric_of.values() for x in v}}
    t_panel = {name: (float(s["thickness"]) if s["thickness"] > 0 else gm.panel_rthick(extra, name, allm, fabric_of[name][0])) for name in pans}
    tvals = np.zeros(len(W))
    for f, pn in zip(faces, fpanel):
        for v in f:
            tvals[v] = max(tvals[v], t_panel[pn])
    # the surface error of the new mesh against the drape: face centres and edge middles (pattern places) on both
    err = []
    for f, c, pn in zip(faces, fc, fpanel):
        Q = flat["q"][c]
        X = flat["P"][c]                                  # the panel's own points (the welded ones also move by the seam gap)
        Qs = np.vstack([Q.mean(0), (Q + np.roll(Q, -1, axis=0)) / 2])
        Xs = np.vstack([X.mean(0), (X + np.roll(X, -1, axis=0)) / 2])
        err.append((Qs, Xs, pn))
    e_all = []
    for pn in dict.fromkeys(fpanel.tolist()):
        Qs = np.vstack([e[0] for e in err if e[2] == pn]); Xs = np.vstack([e[1] for e in err if e[2] == pn])
        e_all.append(np.linalg.norm(gr.project(pans[pn], Qs) - Xs, axis=1))
    e_all = np.concatenate(e_all) if e_all else np.zeros(1)
    # thickness
    if s["thick"] and tvals.max() > 0:
        th = gr.thicken(W, faces, tvals, s["direction"], s["curvature"] if s["curved"] else 0.0, s["sidesubdiv"] if s["curved"] else 1)
    else:
        th = {"P": W.copy(), "faces": [list(f) for f in faces], "kind": ["front"] * len(faces), "src": list(range(len(faces))),
              "corner": [[(v, 0, 0) for v in f] for f in faces], "normals": gr.point_normals(W, faces)}
    th["tvals"] = tvals
    c = float(s["curvature"]) if s["curved"] else 0.0
    th["arc"] = math.pi / 2 * (1 + c) if c > 0 else 1.0
    shell = gr.manifold(th["faces"], th["P"]) if s["thick"] else None
    surface = gr.manifold(faces, W)
    # uv: islands are the panels in pattern space
    isls = gu.islands(flat, [flat["faces"][k] for k in keep], fpanel)
    padding = float(s["padding"])
    if layout_override is not None:
        layout = layout_override
    elif s["uvmode"] == "pattern":
        layout = gu.arrange_as_pattern(isls, padding=padding)
    elif s["uvmode"] == "stored" and s.get("layout"):
        fixed = {n: r for n, r in s["layout"].items() if n in isls}
        missing = [n for n in isls if n not in fixed]
        layout = dict(fixed)
        if missing:
            layout.update(gu.pack(isls, padding, int(s["tiles"]), s["rotate"], s["lockratio"], int(s["fidelity"]), names=missing, fixed=fixed))
    else:
        key = hashlib.md5(json.dumps([[n, np.round(i["q"], 6).tolist(), i["faces"]] for n, i in isls.items()] +
                                     [padding, s["tiles"], s["rotate"], s["lockratio"], s["fidelity"]]).encode()).hexdigest()
        layout = _CACHE.get(("pack", key))
        if layout is None:
            layout = gu.pack(isls, padding, int(s["tiles"]), s["rotate"], s["lockratio"], int(s["fidelity"]))
            _CACHE[("pack", key)] = layout
        layout = json.loads(json.dumps(layout))
    front_tiles = max([r.get("tile", 0) for r in layout.values()] + [0]) + 1
    backshift = front_tiles if (s["backuv"] == "separate" and s["thick"]) else None
    sidetile = front_tiles * (2 if backshift is not None else 1)
    # flat uv of every point
    fuv = np.zeros((len(flat["q"]), 2))
    for n, isl in isls.items():
        fuv[isl["pts"]] = gu.transform(isl["q"], layout[n])
    # per face of the shell: uv, pattern place, normals, kind, panel, fabric
    S = len(faces)
    q_of = {}
    for j in range(len(flat["q"])):
        q_of[(int(wid[j]), flat["panel"][j])] = j
    out_uv, out_q, out_N, out_panel, out_fabric = [], [], [], [], []
    PN = th["normals"]
    sides_uv = side_uv(W, th, th["kind"], sidetile, padding) if s["sideuv"] else {}
    face_N = gr.face_normals(th["P"], th["faces"])
    for i, (f, kind, sf) in enumerate(zip(th["faces"], th["kind"], th["src"])):
        pn = fpanel[sf]
        fr, bk, sd = fabric_of[pn]
        if kind == "front":
            cj = fc[sf]
            out_uv.append(fuv[cj]); out_q.append(flat["q"][cj]); out_N.append(PN[faces[sf]])
            out_fabric.append(fr)
        elif kind == "back":
            cj = fc[sf][::-1]
            uv = fuv[cj] + (gu.tile_corner(backshift) if backshift is not None else 0.0)
            out_uv.append(uv); out_q.append(flat["q"][cj]); out_N.append(-PN[faces[sf]])
            out_fabric.append(bk)
        else:
            cj = [q_of.get((v, pn), fc[sf][0]) for (v, _, _) in th["corner"][i]]
            out_uv.append(sides_uv.get(i, np.zeros((len(f), 2)) + gu.tile_corner(sidetile)))
            out_q.append(flat["q"][cj])
            n = face_N[i] / max(np.linalg.norm(face_N[i]), 1e-12)
            out_N.append(np.tile(n, (len(f), 1)))
            out_fabric.append(sd)
        out_panel.append(pn)
    # uv measures: overlaps between islands, gaps, coverage; texel overlap of every tile (side and back tiles too)
    uvc = gu.check(isls, layout)
    texel = gu.overlap_share([u for u, k in zip(out_uv, th["kind"]) if k != "back" or backshift is not None], 1024)
    seamlines = {}
    for i, pa, la, pb, lb in gr._seam_sides(src, pans):
        seamlines.setdefault(pa, []).append(pans[pa]["q"][la])
        seamlines.setdefault(pb, []).append(pans[pb]["q"][lb])
    stats = {"mode": mesh["mode"], "surface_faces": len(faces), "surface_points": int(len(W)), "faces": len(th["faces"]), "points": int(len(th["P"])),
             "quad_ratio": gr.quad_ratio(faces), "seam_pairs": int(len(pairs)), "seam_unmatched": int(unmatched), "seam_inserted": int(inserted),
             "seam_gap": float(np.linalg.norm(flat["P"][pairs[:, 0]] - flat["P"][pairs[:, 1]], axis=1).max()) if len(pairs) else 0.0,
             "surface_error_mm": {"max": float(e_all.max() * 1000), "mean": float(e_all.mean() * 1000)},
             "surface": surface, "shell": shell, "thickness_mm": {"min": float(tvals.min() * 1000), "max": float(tvals.max() * 1000)},
             "kinds": {k: th["kind"].count(k) for k in ("front", "back", "side")},
             "uv": {"overlaps": [list(x) for x in uvc["overlaps"]], "min_gap": float(uvc["min_gap"]), "outside": uvc["outside"],
                    "coverage": {str(k): float(v) for k, v in uvc["coverage"].items()}, "texel_overlap": {str(k): float(v) for k, v in texel.items()},
                    "front_tiles": front_tiles, "back_tile_shift": backshift, "side_tile": sidetile if sides_uv else None}}
    panel_min = {n: isl["q"].min(axis=0) for n, isl in isls.items()}
    return {"P": th["P"], "faces": th["faces"], "kind": th["kind"], "src": th["src"], "uv": out_uv, "q": out_q, "N": out_N,
            "panel": out_panel, "fabric": out_fabric, "mats": allm, "layout": layout, "islands": isls, "backshift": backshift,
            "high": _high(src, pans), "seamlines": seamlines, "extra": extra, "trim": s.get("trim") or {}, "panel_min": panel_min,
            "stats": stats, "topology": gr.topology_of(mesh), "fabric_of": fabric_of, "flat": flat, "wid": wid, "pairs": pairs,
            "corner": th["corner"], "tvals": tvals, "surface": W, "surface_faces": faces}


# ==== the node
def settings_of(node):
    """The node's parameters as finish() settings."""
    ev = node.evalParm
    def j(name):
        t = ev(name) if node.parm(name) is not None else ""
        return json.loads(t) if t else None
    pad = float(ev("uvpadding"))
    if ev("uvpadunit") == "px":
        pad = pad / max(float(ev("uvpadres")), 1.0)
    return {"mode": ev("meshmode"), "size": float(ev("quadsize")), "grid": ev("quadgrid"), "target": int(ev("targetpolys")),
            "lockpanels": ev("lockpanels").split(), "thick": bool(ev("addthick")), "thickness": float(ev("thickness")),
            "direction": ev("thickdir"), "curved": bool(ev("curved")), "curvature": float(ev("curvature")), "sidesubdiv": int(ev("sidesubdiv")),
            "uvmode": ev("uvmode"), "padding": pad, "rotate": bool(ev("uvrotate")), "lockratio": bool(ev("lockratio")),
            "tiles": int(ev("uvtiles")), "fidelity": int(ev("fidelity")), "layout": j("uvlayout"), "backuv": ev("backuv"), "sideuv": bool(ev("sideuv"))}


def _inputs(node):
    ins = node.inputs()
    geo = ins[0].geometry() if ins and ins[0] is not None else None
    trim_geo = ins[1].geometry() if len(ins) > 1 and ins[1] is not None else None
    return geo, trim_geo


def compute(asset, geo=None):
    """finish() of the asset's input with its parameters (cached by input and parameters)."""
    import garment_material as gm, garment_trim
    if geo is None:
        geo, _ = _inputs(asset)
    if geo is None or geo.findPointAttrib("pattern") is None:
        raise hou.NodeError("Garment Finish: connect Garment Sim's garment (output 0)")
    src = gr.source(geo)
    s = settings_of(asset)
    data = gm.materials_data_geo(geo)
    s["mats"] = gm.materials_of_data(data)
    s["extra"] = src["extra"]
    s["trim"] = garment_trim.trim_of_geo(geo)
    stored = json.loads(asset.evalParm("remeshtopo")) if asset.evalParm("remeshtopo") else None
    key = (asset.sessionId(), hashlib.md5(np.ascontiguousarray(src["P"], dtype=np.float32).tobytes() + json.dumps(
        {k: v for k, v in s.items() if k not in ("mats",)}, sort_keys=True, default=str).encode() + json.dumps(data, sort_keys=True).encode() +
        (asset.evalParm("remeshtopo") or "").encode()).hexdigest())
    got = _CACHE.get(("fin", key))
    if got is None:
        got = finish(src, s, stored)
        for k in [k for k in _CACHE if k[0] == "fin" and k[1][0] == asset.sessionId()]:
            del _CACHE[k]
        _CACHE[("fin", key)] = got
    return got


def cook(py):
    """Python SOP `finish` (output 0)."""
    import garment_material as gm
    geo, asset = py.geometry(), py.parent()
    geo.clear()
    fin = compute(asset, py.inputs()[0].geometry())
    write_geo(geo, fin)


def write_geo(geo, fin):
    import garment_material as gm
    P = fin["P"]
    pts = geo.createPoints([tuple(map(float, p)) for p in P])
    for a, d in (("panel", ""), ("side", ""), ("fabric", ""), ("material_slot", ""), ("shop_materialpath", "")):
        geo.addAttrib(hou.attribType.Prim, a, d)
    geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
    geo.addAttrib(hou.attribType.Vertex, "N", (0.0, 0.0, 0.0))
    geo.addAttrib(hou.attribType.Vertex, "pattern", (0.0, 0.0, 0.0))
    groups = {k: geo.createPrimGroup(k) for k in ("front", "back", "side")}
    polys = geo.createPolygons([tuple(f[::-1]) for f in fin["faces"]])        # Houdini: clockwise seen from the front
    uvs, Ns, Qs = [], [], []
    for i, pr in enumerate(polys):
        uv, N, q = fin["uv"][i][::-1], fin["N"][i][::-1], fin["q"][i][::-1]
        for k in range(len(uv)):
            uvs.extend((float(uv[k][0]), float(uv[k][1]), 0.0)); Ns.extend(map(float, N[k])); Qs.extend((float(q[k][0]), float(q[k][1]), 0.0))
    geo.setVertexFloatAttribValues("uv", uvs)
    geo.setVertexFloatAttribValues("N", Ns)
    geo.setVertexFloatAttribValues("pattern", Qs)
    geo.setPrimStringAttribValues("panel", list(fin["panel"]))
    geo.setPrimStringAttribValues("side", list(fin["kind"]))
    geo.setPrimStringAttribValues("fabric", list(fin["fabric"]))
    geo.setPrimStringAttribValues("material_slot", list(fin["fabric"]))
    geo.setPrimStringAttribValues("shop_materialpath", [gm.mat_path(f) for f in fin["fabric"]])
    for k in groups:
        groups[k].add([pr for pr, kk in zip(polys, fin["kind"]) if kk == k])
    for a, v in (("velvet_materials", json.dumps({f: fin["mats"][f] for f in dict.fromkeys(fin["fabric"])}, sort_keys=True)),
                 ("velvet_finish", json.dumps(fin["stats"], sort_keys=True, default=float)),
                 ("uvlayout", json.dumps(fin["layout"], sort_keys=True))):
        geo.addAttrib(hou.attribType.Global, a, "")
        geo.setGlobalAttribValue(a, v)


def cook_trim(py):
    """Python SOP `trim_out` (output 1): TRIM with materials (garment_trim / garment_zipper already name the slots;
    this makes sure every primitive has one and collects the materials)."""
    import garment_material as gm
    geo = py.geometry()
    if geo.findPrimAttrib("material_slot") is None:
        geo.addAttrib(hou.attribType.Prim, "material_slot", "")
    if geo.findPrimAttrib("shop_materialpath") is None:
        geo.addAttrib(hou.attribType.Prim, "shop_materialpath", "")
    slots = list(geo.primStringAttribValues("material_slot"))
    kinds = list(geo.primStringAttribValues("trimkind")) if geo.findPrimAttrib("trimkind") is not None else [""] * len(slots)
    slots = [s or ("trim_" + (k or "part")) for s, k in zip(slots, kinds)]
    geo.setPrimStringAttribValues("material_slot", slots)
    geo.setPrimStringAttribValues("shop_materialpath", [gm.mat_path(s) for s in slots])
    if geo.findGlobalAttrib("velvet_materials") is None:
        geo.addAttrib(hou.attribType.Global, "velvet_materials", "")
    mats = gm.slot_material(geo)
    for s in dict.fromkeys(slots):
        mats.setdefault(s, gm.as_pbr(dict(gm.TRIM_MATERIAL)))
    geo.setGlobalAttribValue("velvet_materials", json.dumps(mats, sort_keys=True))


# ==== buttons
def _topo_stack(node):
    t = node.evalParm("remeshundo")
    return json.loads(t) if t else []


def remesh(node):
    """Remesh (MD: Remeshing to Retopology): the topology made with the current settings is kept on the node; panels
    in Lock Remesh Patterns keep the topology kept before.  The kept topology before goes on the undo stack."""
    geo, _ = _inputs(node)
    src = gr.source(geo)
    s = settings_of(node)
    s["remesh_now"] = True
    old = node.evalParm("remeshtopo")
    stored = json.loads(old) if old else None
    mesh = remesh_topology(src, s, stored)
    stack = _topo_stack(node)
    stack.append(old)
    with hou.undos.group("Garment Finish: Remesh"):
        node.parm("remeshundo").set(json.dumps(stack[-10:]))
        node.parm("remeshtopo").set(json.dumps(gr.topology_of(mesh)))
    return mesh


def undo_remesh(node):
    """MD: Undo Remeshing: the topology kept before the last Remesh (none: the live remesh of the settings)."""
    stack = _topo_stack(node)
    prev = stack.pop() if stack else ""
    with hou.undos.group("Garment Finish: Undo Remeshing"):
        node.parm("remeshundo").set(json.dumps(stack))
        node.parm("remeshtopo").set(prev or "")
    return bool(prev)


def _layout_now(node):
    fin = compute(node)
    return fin, json.loads(json.dumps(fin["layout"]))


def _sel(node, fin):
    names = node.evalParm("uvsel").split()
    return [n for n in (names or list(fin["layout"])) if n in fin["layout"]]


def _store_layout(node, layout, label):
    with hou.undos.group("Garment Finish: " + label):
        node.parm("uvlayout").set(json.dumps(layout, sort_keys=True))
        node.parm("uvmode").set("stored")


def uv_edit(node, op, arg=None):
    """UV Editor edits on the selected islands (uvsel; none: all): pack, pattern (Arrange as Pattern), fit (0 - 1),
    align (arg: left / right / top / bottom / hcenter / vcenter), fliph / flipv, rotate (arg degrees), move (arg
    (du, dv)), tile (arg: UDIM number)."""
    fin, lay = _layout_now(node)
    isls = fin["islands"]
    sel = _sel(node, fin)
    s = settings_of(node)
    if op == "pack":
        others = {n: r for n, r in lay.items() if n not in sel} if node.evalParm("uvsel").split() else None
        new = gu.pack(isls, s["padding"], s["tiles"], s["rotate"], s["lockratio"], s["fidelity"], names=sel, fixed=others)
        lay.update(new)
    elif op == "pattern":
        lay.update(gu.arrange_as_pattern(isls, sel, s["padding"]))
    elif op == "fit":
        gu.fit01(isls, lay, sel, s["padding"])
    elif op == "align":
        gu.align(isls, lay, sel, arg or node.evalParm("uvalign"))
    elif op in ("fliph", "flipv"):
        gu.flip(isls, lay, sel, "h" if op == "fliph" else "v")
    elif op == "rotate":
        gu.rotate(isls, lay, sel, float(arg if arg is not None else node.evalParm("uvangle")))
    elif op == "move":
        gu.move(lay, sel, *(arg or (0.0, 0.0)))
    elif op == "tile":
        t = int(arg if arg is not None else node.evalParm("uvtile")) - 1001
        for n in sel:
            lay[n]["tile"] = t
    else:
        raise ValueError("uv edit: pack, pattern, fit, align, fliph, flipv, rotate, move or tile")
    _store_layout(node, lay, "UV " + op)
    return lay


def select_same(node):
    """UV Editor: Select All with Same Property: the panels of the fabric of the first selected panel."""
    fin = compute(node)
    sel = node.evalParm("uvsel").split()
    if not sel:
        return []
    fab = {p: f[0] for p, f in fin["fabric_of"].items()}
    out = gu.select_same(fab, sel[0])
    node.parm("uvsel").set(" ".join(out))
    return out


def select_sewn(node):
    """UV Editor: Select All Sewn Patterns: the first selected panel and every panel sewn to it."""
    geo, _ = _inputs(node)
    src = gr.source(geo)
    sel = node.evalParm("uvsel").split()
    if not sel:
        return []
    sides = gr._seam_sides(src, gr.panels_of(src))
    out = gu.select_sewn([(a, b) for _, a, _, b, _ in sides], sel[0])
    node.parm("uvsel").set(" ".join(out))
    return out


def bake(node):
    """Bake Textures with the Bake folder's values.  -> garment_bake.bake's result."""
    import garment_bake
    fin = compute(node)
    ev = node.evalParm
    maps = [m for m in garment_bake.MAPS if ev("bake" + m.lower())]
    dil = "infinite" if ev("bakeinfinite") else int(ev("bakedilation"))
    sel = [int(x) for x in ev("bakeselected").split()] if ev("bakeselected").strip() else ()
    res = garment_bake.bake(fin, ev("bakedir"), ev("bakename"), int(ev("bakeres")), maps, ev("baketiles"), sel, dil, ev("bakeblend"),
                            ev("bakefmt"), bool(ev("bakedrape")), bool(ev("bakeseam")), {"depth": float(ev("seamdepth")), "width": float(ev("seamwidth"))},
                            bool(ev("bakestitch")), bool(ev("bakefabricnormal")))
    if ev("bakeassign"):
        assign_baked(node, res)
    return res


def assign_baked(node, res):
    """The baked maps on the Houdini materials of the slots (MD: the baked textures replace the fabrics')."""
    import garment_material as gm
    fin = compute(node)
    first = {m: sorted(v.items())[0][1] for m, v in res["files"].items() if v}
    maps = {}
    for slot in dict.fromkeys(fin["fabric"]):
        maps[slot] = {"texture": first.get("Diffuse", ""), "normal": first.get("Normal", ""), "roughnessmap": first.get("Roughness", ""),
                      "metallicmap": first.get("Metallic", ""), "opacitymap": first.get("Opacity", ""), "color": [1.0, 1.0, 1.0], "roughness": 1.0, "metallic": 1.0}
    return gm.build_materials({s: fin["mats"][s] for s in maps}, maps=maps)


def make_materials(node):
    """Houdini materials (Principled Shader under /mat/velvet) for the garment's and the trims' slots."""
    import garment_material as gm
    slots = dict(gm.slot_material(node.geometry(0)))
    if len(node.outputConnectors()) > 1:
        slots.update(gm.slot_material(node.geometry(1)))
    return gm.build_materials(slots)


def snapshot(node, path=None):
    """UV Snapshot: the uv wireframe of the faces as an image (Snapshot folder)."""
    fin = compute(node)
    ev = node.evalParm
    t = node.parmTuple("snaptiles").eval()
    want = (int(t[0]), int(t[1])), (int(t[2]), int(t[3]))
    faces = [u for u in fin["uv"] if want[0][0] <= math.floor(u[:, 0].mean()) <= want[1][0] and want[0][1] <= math.floor(u[:, 1].mean()) <= want[1][1]]
    bg = None if ev("snapbg") == "transparent" else tuple(node.parmTuple("snapbgcolor").eval())
    return gu.snapshot(faces, path or ev("snappath"), (int(ev("snapres")), int(ev("snapres"))), want, tuple(node.parmTuple("snapcolor").eval()),
                       1.0, bg, bool(ev("snapaa")), float(ev("snapwidth")))


def export(node, path=None, fmt=None):
    """Export the garment and its trims with their materials: glTF (.gltf + .bin, VRMC_materials_mtoon for toon
    materials), USD (UsdPreviewSurface, velvet:mtoon:*), FBX (Houdini's FBX writer + a materials json beside it).
    -> the files written."""
    import garment_material as gm
    ev = node.evalParm
    path = path or ev("exportpath")
    fmt = (fmt or ev("exportfmt")).lower()
    geo = hou.Geometry()
    geo.merge(node.geometry(0))
    mats = dict(gm.slot_material(node.geometry(0)))
    if ev("exporttrim") and len(node.outputConnectors()) > 1 and node.geometry(1) is not None:
        tg = node.geometry(1)
        mats.update(gm.slot_material(tg))
        polys = hou.Geometry()
        polys.merge(tg)
        geo.merge(polys)
    import os
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if fmt == "gltf":
        return [gm.write_gltf(geo, path, mats)]
    if fmt == "usd":
        return [gm.write_usd(geo, path, mats)]
    if fmt == "fbx":
        geo.saveToFile(path)
        return [path, gm.write_sidecar(geo, path, mats)]
    raise ValueError("export format: gltf, usd or fbx")
