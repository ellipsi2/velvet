"""Run time of Garment Sim, the node that shows a garment simulated by the cloth solver process (garment_link.py:
Newton's Style3D solver in its own Python environment).  The node is built by garment_tools.build_hdas().

Garment Sim (inputs: the flat panels of Garment Mesh placed around the body, the body) drapes the garment itself.
start() writes the panels, the body and the seams' point pairs for the solver, starts the process, and a timer feeds
its frames to the node; the session then stays on while the pattern is worked on.  The node notices changes when it
cooks: other seams are sent to the running solver (they close in about 0.1 s), another mesh (the outline, Edge
Length, the body) makes the solver replace its model, starting from the shape the garment has (the per-panel lookup
in pattern space of garment_tools.VEX_RESUME, the start_from_last node inside the asset).  When the cloth rests, and
when the session ends, the shape is kept in the node's Kept Shape parameter.

The 3D tool (houdini/viewer_states/garment_shape_drag.py, MD's Select/Move in the 3D window) pulls the cloth while
it is simulated: Quick Pinch takes the one point nearest the pointer, Advanced Pinch the points within Grab Radius
(along the cloth or straight, of the pressed or selected panels only, if asked) with a soft selection whose weight
falls off with the distance (pinch()).  With the simulation off it selects panels and moves and turns them with a
gizmo (garment_gizmo.py, move_panels()).  One node is simulated at a time (hou.session._garment_shape).  Evidence: research/garment_performance.md 9.8, research/garment_studio_plan.md
5.6, research/garment_probes/zn_sew_*.out, zo_link.out, zo_sim.out."""
import collections, os, subprocess, tempfile, time, traceback, zlib
import numpy as np
import hou
import garment_link
from garment_tools import _main

STATE = "garment_shape_drag"
SIM = "garment_sim"
ICON = "SOP_vellumdrape"
_left = []                                                 # solver processes asked to quit; killed at the next start if still alive


def _kill(proc):
    """End a solver process that cannot be asked to quit.  The venv's python.exe is a launcher that starts the real
    interpreter as its child, so the whole tree has to go: Popen.kill() alone leaves the solver running."""
    if proc.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def python_exe():
    """Python of the Newton environment (packages: houdini/newton_requirements.txt)."""
    return os.environ.get("NEWTON_PYTHON") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "HoudiniAI", "newton_env", "Scripts", "python.exe")


def session(node=None):
    """The running session (of this node, when one is given), or None."""
    S = getattr(hou.session, "_garment_shape", None)
    try:
        return S if S is not None and (node is None or S.node == node) else None
    except hou.ObjectWasDeleted:                           # the node being simulated was deleted
        return None


def _say(node, short, detail=None, warn=False):
    """Answer in the viewers that show the node's network (large, fades) and in the status line.  The large text is
    cut at the viewport's width: about 18 characters fit in one half of the two-view layout."""
    if not hou.isUIAvailable():
        return detail or short
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    for v in [p for p in viewers if p.pwd() == node.parent()] or viewers:
        v.flashMessage(ICON, short, 4.0)
    hou.ui.setStatusMessage("%s: %s" % (node.type().description(), detail or short), hou.severityType.Warning if warn else hou.severityType.Message)
    return detail or short


def _key(geo):
    """Identifies the mesh a kept shape belongs to: its point count and the pattern position of every point."""
    flat = geo.pointFloatAttribValuesAsString("pattern") if geo.findPointAttrib("pattern") else b""
    return "%d %08x" % (geo.intrinsicValue("pointcount"), zlib.crc32(flat))


def cook(py):
    """Body of Garment Sim's from_solver Python SOP.  The input already lies on the last shape (start_from_last).
    With a session: send what changed to the solver, then take its frame."""
    geo, asset = py.geometry(), py.parent()
    asset.evalParm("seq")                                  # the timer changes this parameter to ask for a cook
    S = session(asset)
    settings = solver_settings(asset)
    if S is None:
        _fold_normals(geo)
        kept = asset.parm("shape_kept").evalAsGeometry()
        if kept is None:
            raise hou.NodeWarning("Not simulated yet: press Simulate.")
        if _key(kept) != _key(geo):
            raise hou.NodeWarning("The panels changed after the last simulation: this is the new mesh on the old shape. Press Simulate.")
        return
    n = geo.intrinsicValue("pointcount")
    import garment_objtrim, garment_zipper, garment_layer, garment_pin, garment_wind
    zkey = garment_zipper.key(asset)
    if S.dirty or settings != S.settings or fabric_list(asset) != S.fabrics or garment_objtrim.key(asset) != S.objkey \
            or garment_zipper.genkey(asset) != S.zgen or garment_layer.collider_key(asset) != S.colkey \
            or garment_pin.key(asset) != S.pinkey or garment_wind.key(asset) != S.windkey:   # (OBJ trims: glued, moved, status; zippers: Freeze, tapes; colliders, Solidify shapes; pins, tacks, partial states; wind)
        S.dirty = False
        S.objkey = garment_objtrim.key(asset)
        S.colkey = garment_layer.collider_key(asset)
        try:
            info = _gather(geo, py.inputs()[1].geometry(), asset)
        except ValueError as e:
            S.error = str(e).partition("|")[0]
            return
        S.zgen, S.zkey, S.zinfo = garment_zipper.genkey(asset), zkey, info.get("zipper")
        S.windkey = garment_wind.key(asset)
        if info["key"] != S.key:
            _generation(S, info, geo)
        else:
            if info["seamkey"] != S.seamkey:
                _sew(S, info)
            if info["cstkey"] != S.pinkey:
                _cst(S, info)
    elif zkey != S.zkey and S.zinfo is not None:            # a zipper's slider, status or weight: its pairs and weight at once
        S.zkey = zkey
        pairs, props, seam_of, zm = garment_zipper.live(S.zinfo, garment_zipper.load(asset))
        _sew(S, {"pairs": pairs, "seam_props": props, "seam_of": seam_of, "zmass": zm,
                 "seamkey": zlib.crc32(pairs.tobytes()) ^ zlib.crc32(props.tobytes()) ^ zlib.crc32(zm.tobytes())})
    if S.client is not None:
        P = S.client.read()
        if P is not None and len(P) == n:
            S.P = P
    if len(S.P) == n:
        geo.setPointFloatAttribValuesFromString("P", S.P.tobytes(), hou.numericData.Float32)
        S.cooks += 1
    _fold_normals(geo)


def _fold_normals(geo):
    """Fold Rendering sharp of internal lines: the garment's normals split along them (garment_fabric)."""
    import garment_fabric
    try:
        garment_fabric.apply_fold_normals(geo)
    except (hou.Error, ValueError, IndexError):
        pass


def last(py):
    """Body of Garment Sim's last_shape SOP: the garment as it was last (from the running session, else the kept
    shape), for start_from_last to put a changed mesh on.  It cooks when the panels or the body change, and that is
    how a running session learns that it has to look (never from a timer: that would cook inside a cook)."""
    geo, asset = py.geometry(), py.parent()
    geo.clear()
    kept = asset.parm("shape_kept").evalAsGeometry()       # always read: keeping a shape has to cook this node again
    S = session(asset)
    if S is not None:
        S.dirty = True
        if S.mesh is not None and len(S.P) == S.mesh.intrinsicValue("pointcount"):
            geo.merge(S.mesh)
            geo.setPointFloatAttribValuesFromString("P", S.P.tobytes(), hou.numericData.Float32)
            return
    if kept is not None:
        geo.merge(kept)


def _triangles(geo, what):
    """(points (N,3), triangles (T,3)) of a node that ran VEX_TRIANGLES."""
    if geo is None or geo.intrinsicValue("primitivecount") == 0:
        raise ValueError("No garment input|connect the garment (Garment Mesh's panels) to the first input" if what == "garment" else
                         "No body input|connect the body (collision geometry) to the last input")
    tri = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1)
    if tri.min() < 0:
        raise ValueError("Not triangles|the %s has primitives that are not triangles" % what)
    return np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3), tri


def solver_settings(node):
    """Garment Sim's solver settings, as garment_link.SETTINGS names them."""
    return {k: node.evalParm(k) for k in garment_link.SETTINGS}


def _gather(geo, body, node):
    """What the solver needs of Garment Sim's panels (unwelded: one pattern position per point) and body."""
    P, tris = _triangles(geo, "garment")
    if geo.findPointAttrib("pattern") is None or geo.findPointAttrib("patch") is None:
        raise ValueError("Not Garment Mesh|the first input has no 'pattern' and 'patch' attributes: it has to be made by Garment Mesh")
    bodyP, bodytris = _triangles(body, "body")
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2]
    patch = np.array(geo.pointStringAttribValues("patch"))
    # Layers, Freeze, Deactivate, Solidify, Shrinkage of the panels (garment_layer): a seam on a panel of Deactivate
    # (Pattern & Sewing) or made inactive (Garment Sew: Deactivate Sewing Lines) is not sewn
    import garment_fabric, garment_layer
    extra = garment_fabric.extra_of_geo(geo)
    layer_arrays, dropped = garment_layer.solver_arrays(extra, patch, uv, tris, P, node)
    inactive = list(geo.attribValue("seaminactive")) if geo.findGlobalAttrib("seaminactive") is not None else []
    pairs, seam_of, lines = [], [], {}
    for i in range(geo.attribValue("numseams") if geo.findGlobalAttrib("numseams") is not None else 0):
        a, b = (geo.findPointGroup(geo.attribValue("seam%d_%s" % (i, s))) if geo.findGlobalAttrib("seam%d_%s" % (i, s)) is not None else None for s in "ab")
        if a is None or b is None or (i < len(inactive) and inactive[i]):
            continue
        la, lb = [p.number() for p in a.points()], [q.number() for q in b.points()]
        if dropped and ((la and patch[la[0]] in dropped) or (lb and patch[lb[0]] in dropped)):
            continue
        lines[i] = (la, lb)
        for p, q in zip(la, lb):                           # ordered groups: the k-th point of one edge is sewn to the k-th of the other
            if p != q:                                     # a dart's tip is the end of both its legs: sewn to itself
                pairs.append((p, q)); seam_of.append(i)
    pairs = np.array(pairs, dtype=np.int32).reshape(-1, 2)
    settings = solver_settings(node)
    # the fabric of each point (Garment Pattern's panel fabric, the point attribute `fabric` of Garment Mesh), as a row
    # of Garment Sim's fabrics (row 0 Default_Fabric); a name the Fabric List does not have is simulated as
    # Default_Fabric and named in `unknown`
    fabrics = fabric_list(node)
    row = {f["name"]: k for k, f in reversed(list(enumerate(fabrics)))}
    names = np.array(geo.pointStringAttribValues("fabric")) if geo.findPointAttrib("fabric") is not None else np.full(len(P), garment_link.DEFAULT_FABRIC)
    point_fabric = np.array([row.get(x or garment_link.DEFAULT_FABRIC, 0) for x in names], dtype=np.int32)
    unknown = sorted({x for x in set(names.tolist()) if x and x not in row})
    table = np.array([[f[k] for k in garment_link.FABRIC] for f in fabrics], dtype=np.float32)
    # collision thickness a side of each point: its panel's (Garment Pattern, the point attribute cthick of Garment
    # Mesh; 0 or less: not set), else its fabric's Collision Thickness (Default_Fabric: Garment Sim's Default Fabric)
    thick = table[point_fabric, garment_link.FABRIC.index("thickness")].astype(np.float32)
    if geo.findPointAttrib("cthick") is not None:
        own = np.frombuffer(geo.pointFloatAttribValuesAsString("cthick"), dtype=np.float32)
        thick = np.where(own > 0.0, own, thick).astype(np.float32)
    tri_fabric = point_fabric[tris[:, 0]] if len(tris) else np.zeros(0, dtype=np.int32)
    raw = np.array(geo.attribValue("seamprops"), dtype=np.float32).reshape(-1, 10) if geo.findGlobalAttrib("seamprops") is not None else np.zeros((0, 10), dtype=np.float32)
    # Strengthen, Bond, Seam Taping, Grainline, Fold Pattern of internal lines and Flip Normal (Garment Pattern:
    # garment_fabric), as the solver's per-triangle multipliers, fold hinges and grain (garment_link's comment)
    rf = garment_fabric.reinforce(uv, tris, patch, extra) if extra else None
    reinf = garment_fabric.solver_arrays(rf) if rf is not None else {}
    props = _seam_props(uv, tris, pairs, seam_of, lines, raw, thick, None if rf is None else rf["flip"])
    # Press (garment_place.press): a pressed Turned seam is also ironed flat, the triangles of its panels within
    # garment_link.PRESS_WIDTH of its points (pattern distance) bend PRESS_BEND times as stiffly (an edge takes the
    # larger of its two triangles'), so the layers beside the fold stay flat
    pressed = [i for i in lines if i < len(raw) and raw[i][1] > 0 and raw[i][9] > 0]
    if pressed and len(tris):
        cen = uv[tris].mean(axis=1)
        tri_panel = patch[tris[:, 0]]
        near = np.zeros(len(tris), dtype=bool)
        for p in np.unique(np.concatenate([np.r_[lines[i][0], lines[i][1]] for i in pressed])):
            near |= (tri_panel == patch[p]) & (np.linalg.norm(cen - uv[p], axis=1) < garment_link.PRESS_WIDTH)
        ts = np.array(reinf["tri_scale"], dtype=np.float32) if "tri_scale" in reinf else np.ones((len(tris), 4), dtype=np.float32)
        ts[near, 3] *= garment_link.PRESS_BEND
        reinf["tri_scale"] = ts
    # buttons (Garment Pattern: garment_trim): their weight on the cloth under them, the fastened ones' links, and the
    # collision thickness of the cloth a button lies on (garment_trim.solver_trim; garment_link: button_force)
    import garment_trim
    trim = garment_trim.trim_of_geo(geo)
    if trim:
        tr, thick = garment_trim.solver_trim(uv, tris, patch, thick, trim)
        if (tr["point_mass_add"] > 0).any():
            reinf["point_mass_add"] = tr["point_mass_add"]
        if len(tr["button_links"]):
            reinf["button_links"] = tr["button_links"]
        # pipings and bindings (garment_piping): their fabric's weight on the cloth under them, the frozen ones held
        import garment_piping
        if any(e.get(k) for e in trim.get("panels", {}).values() for k in ("pipings", "bindings")):
            pa_ = garment_piping.solver_arrays(trim, uv, tris, patch, fabrics)
            if pa_["point_mass_add"].any():
                reinf["point_mass_add"] = (reinf["point_mass_add"] + pa_["point_mass_add"]).astype(np.float32) if "point_mass_add" in reinf else pa_["point_mass_add"]
            if len(pa_["point_fixed"]):
                reinf["point_fixed"] = np.union1d(reinf.get("point_fixed", np.zeros(0, dtype=np.int32)), pa_["point_fixed"]).astype(np.int32)
    # OBJ trims (Garment Sim's own: garment_objtrim): their weight on the cloth under them (with the buttons'), the
    # footprints held rigid, the Freeze trims' points fixed and the collision spheres (garment_link: trim_*)
    import garment_objtrim
    if node is not None and node.parm("objtrims") is not None:
        flipped = []
        if geo.findPrimAttrib("flipnormal") is not None and geo.findPrimAttrib("panel") is not None:
            fl = np.array(geo.primIntAttribValues("flipnormal"))
            flipped = sorted(set(np.array(geo.primStringAttribValues("panel"))[fl > 0].tolist())) if fl.any() else []
        N = garment_trim.front_normals(P.astype(float), uv.astype(float), tris.astype(np.int64), patch, flipped)
        ot = garment_objtrim.solver_arrays(node, P, uv, tris, patch, N)
        if ot:
            madd = ot.pop("point_mass_add")
            if madd.any():
                reinf["point_mass_add"] = (reinf["point_mass_add"] + madd).astype(np.float32) if "point_mass_add" in reinf else madd
            reinf.update(ot)
    # zippers (garment_zipper): their pairs sewn up to the slider, their weight (sent with the seams), the tapes'
    # stiffening and the Freeze zippers' points fixed
    import garment_zipper
    zinfo = garment_zipper.solver_info(geo, node, uv, tris, patch, pairs, np.array(seam_of, dtype=np.int32), props)
    zmass = np.zeros((0, 2), dtype=np.float32)
    if zinfo is not None:
        pairs, props, seam_of, zmass = garment_zipper.live(zinfo, garment_zipper.load(node))
        if zinfo["tri_scale"] is not None:
            reinf["tri_scale"] = (np.array(reinf["tri_scale"], dtype=np.float32) * zinfo["tri_scale"]).astype(np.float32) if "tri_scale" in reinf else zinfo["tri_scale"]
        if len(zinfo["point_fixed"]):
            reinf["point_fixed"] = np.union1d(reinf.get("point_fixed", np.zeros(0, dtype=np.int32)), zinfo["point_fixed"]).astype(np.int32)
    # layers and state (garment_layer): their points kinematic (with the zippers' and OBJ trims'), Solidify's hinges
    # and springs on top of the folds' and elastics'; the garments (Garment Sim's third input) and colliders (fourth)
    for k, v in layer_arrays.items():
        if k == "point_fixed":
            reinf["point_fixed"] = np.union1d(reinf.get("point_fixed", np.zeros(0, dtype=np.int32)), v).astype(np.int32)
        elif k == "solid_hinges":
            reinf["hinges"] = np.concatenate([reinf["hinges"], v]).astype(np.float32) if "hinges" in reinf else v
        elif k == "solid_elastic":
            reinf["elastic"] = np.concatenate([reinf["elastic"], v]).astype(np.float32) if "elastic" in reinf else v
        else:
            reinf[k] = v
    # Select Mesh's Partial Freeze (kinematic like a frozen panel's) and Partial Solidify (its hinges and springs with
    # Solidify's), garment_pin; the Wind Controllers (garment_wind; garment_link: wind_force)
    import garment_pin, garment_wind
    if node is not None and node.parm("pins") is not None:
        fl_ = []
        if geo.findPrimAttrib("flipnormal") is not None and geo.findPrimAttrib("panel") is not None:
            fv = np.array(geo.primIntAttribValues("flipnormal"))
            fl_ = sorted(set(np.array(geo.primStringAttribValues("panel"))[fv > 0].tolist())) if fv.any() else []
        pa = garment_pin.solver_arrays(node, patch, uv, tris, P, fl_)
        if "partial_frozen" in pa:
            st = np.array(reinf["point_state"], dtype=np.int32) if "point_state" in reinf else np.zeros(len(P), dtype=np.int32)
            st[pa["partial_frozen"]] |= 2
            reinf["point_state"] = st
            reinf["point_fixed"] = np.union1d(reinf.get("point_fixed", np.zeros(0, dtype=np.int32)), pa["partial_frozen"]).astype(np.int32)
        if "partial_hinges" in pa:
            reinf["hinges"] = np.concatenate([reinf["hinges"], pa["partial_hinges"]]).astype(np.float32) if "hinges" in reinf else pa["partial_hinges"]
            reinf["elastic"] = np.concatenate([reinf["elastic"], pa["partial_elastic"]]).astype(np.float32) if "elastic" in reinf else pa["partial_elastic"]
    if node is not None and node.parm("winds") is not None:
        w = garment_wind.solver_array(node)
        if len(w):
            reinf["wind"] = w
            ks = garment_wind.solver_keys(node)            # animation keys (position, direction, strength ...)
            if ks is not None:
                reinf["wind_times"], reinf["wind_keys"] = ks
    # Air Pressure, Hook & Loop (Garment Pattern), Steam and Lacing (Garment Sim): garment_craft
    import garment_craft
    reinf.update(garment_craft.solver_arrays(node, extra, patch, uv, tris, P, pairs))
    if geo.findPointAttrib("garment") is not None:
        gid = np.frombuffer(geo.pointIntAttribValuesAsString("garment"), dtype=np.int32).copy()
        if gid.any():
            reinf["point_garment"] = gid
    reinf.update(garment_layer.collider_arrays(node))
    # Pins, Tacks, Line Tacks (garment_pin): live, by the .cst file (not part of the model key)
    cst = garment_pin.constraints(node, {"patch": patch, "uv": uv.astype(float), "tris": tris.astype(np.int64), "bodyP": bodyP.astype(float),
                                         "bodytris": bodytris.astype(np.int64)}) if node is not None and node.parm("pins") is not None else None
    rkey =zlib.crc32(b"".join(np.ascontiguousarray(reinf[k]).tobytes() for k in sorted(reinf)))
    return dict({"P": P.copy(), "tris": tris, "uv": uv.copy(), "bodyP": bodyP, "bodytris": bodytris, "pairs": pairs, "seam_props": props,
            "seam_table": raw, "seam_lines": lines,
            "patch": patch, "thickness": thick,
            "fabrics": fabrics, "fabric_table": table, "point_fabric": point_fabric, "tri_fabric": tri_fabric.astype(np.int32), "unknown_fabrics": unknown,
            "seam_of": np.array(seam_of, dtype=np.int32), "settings": settings, "zmass": zmass, "zipper": zinfo,
            "cst": cst, "cstkey": garment_pin.key(node) if node is not None else 0,
            "seamkey": zlib.crc32(pairs.tobytes()) ^ zlib.crc32(props.tobytes()) ^ zlib.crc32(zmass.tobytes()),
            "key": "%d %08x %08x %d %08x %08x %08x %08x %08x %s" % (len(P), zlib.crc32(uv.tobytes()), zlib.crc32(tris.tobytes()), len(bodyP), zlib.crc32(bodyP.tobytes()),
                                                                   zlib.crc32(thick.tobytes()), zlib.crc32(table.tobytes()), zlib.crc32(point_fabric.tobytes()), rkey,
                                                                   sorted(settings.items()))}, **reinf)


# Seamline Property (Garment Sew: Turned, Fold Angle / Strength, Tension, Sublayer) as the solver's pair properties
SEAM_ROW = ("entry", "turned", "foldangle", "foldstrength", "tensiontype", "tension", "ratio", "sublayer", "hidden", "pressed")


def _seam_props(uv, tris, pairs, seam_of, lines, raw, thick, flip=None):
    """(K, garment_link.NPROP) properties of the seam pairs (garment_link.PROPS).  For each pair's two points: the
    triangle on the seam segment to the next point of that side, counter-clockwise in pattern space (its normal is the
    front of the pattern; its point off the seam is the wing the fold turns), the next and previous point along the
    seam; the fold stiffness and target bend of the seam's Fold Angle (Turned: 360 at garment_link.TURNED_K), the
    tension springs' rest lengths (pattern distance to the next point, of the longer side for Ease, the shorter for
    Stretch, times Ratio) and the sublayer offset (two collision thicknesses).  flip (N,) bool: the point's panel has
    Flip Normal, its front is the other side (the triangle's points taken clockwise).  Pressed (the row's last
    number, garment_place.press): Turned at garment_link.PRESS_K times its fold spring (and ironed flat: _gather)."""
    import garment_link as gl
    out = gl.no_props(len(pairs))
    if not len(pairs) or not len(raw):
        return out
    col = {k: gl.PROPS.index(k) for k in gl.PROPS}
    at = {}                                                # point -> triangles at it
    for t, tri in enumerate(tris):
        for p in tri:
            at.setdefault(int(p), []).append(t)
    uv2 = uv[:, :2].astype(float)

    def hinge(p, line, k):
        """(u, v, wing, next, previous) of point p, the k-th of its side's ordered points `line`: the triangle on the
        seam segment from p to the next point (u, v counter-clockwise from p in pattern space, the wing the one off
        the seam); -1 when p is the last point or no triangle has that segment."""
        nxt = line[k + 1] if k + 1 < len(line) else -1
        prv = line[k - 1] if k > 0 else -1
        if nxt < 0:
            return -1, -1, -1, nxt, prv
        for t in at.get(p, ()):
            tri = [int(v) for v in tris[t]]
            if nxt not in tri:
                continue
            w = next(v for v in tri if v not in (p, nxt))
            u, v = nxt, w
            area = (uv2[u][0] - uv2[p][0]) * (uv2[v][1] - uv2[p][1]) - (uv2[v][0] - uv2[p][0]) * (uv2[u][1] - uv2[p][1])
            if area < 0:
                u, v = v, u
            if flip is not None and flip[p]:
                u, v = v, u
            return u, v, w, nxt, prv
        return -1, -1, -1, nxt, prv

    j = 0
    seams = sorted(lines)
    for i in seams:
        la, lb = lines[i]
        r = raw[i] if i < len(raw) else None              # seam i is the i-th made (Garment Sew writes one row each)
        for k, (p, q) in enumerate(zip(la, lb)):
            if p == q:
                continue
            o = out[j]
            ua, va, ia, an, ap = hinge(p, la, k)
            ub, vb, ib, bn, bp = hinge(q, lb, k)
            o[[col["ua"], col["va"], col["ia"], col["an"], col["ap"]]] = (ua, va, ia, an, ap)
            o[[col["ub"], col["vb"], col["ib"], col["bn"], col["bp"]]] = (ub, vb, ib, bn, bp)
            if r is not None:
                turned, angle, strength = int(r[1]), float(r[2]), float(r[3])
                if turned:
                    angle, strength = 360.0, gl.TURNED_K * (gl.PRESS_K if len(r) > 9 and r[9] > 0 else 1.0)
                if strength > 0 and ua >= 0 and ib >= 0:
                    o[col["fk"]] = strength
                    o[col["fbend"]] = np.radians(180.0 - angle)
                if float(r[5]) > 0 and k + 1 < min(len(la), len(lb)):
                    da = float(np.linalg.norm(uv2[la[k + 1]] - uv2[p]))
                    db = float(np.linalg.norm(uv2[lb[k + 1]] - uv2[q]))
                    base = max(da, db) if int(r[4]) == 0 else min(da, db)
                    o[col["tk"]] = float(r[5])
                    o[col["resta"]] = o[col["restb"]] = base * float(r[6])
                if int(r[7]) in (1, 2) and ua >= 0:
                    o[col["off"]] = (1.0 if int(r[7]) == 2 else -1.0) * float(thick[p] + thick[q])
            j += 1
    return out


def write_model(path, info):
    """The npz of one generation for the solver process (garment_link.solve run())."""
    extra = {}
    if "fabric_table" in info:                             # Fabric List (garment_link.DEFAULT_FABRIC's comment)
        extra = {"fabric_table": info["fabric_table"], "tri_fabric": info["tri_fabric"], "point_fabric": info["point_fabric"],
                 "fabric_names": np.array([f["name"] for f in info["fabrics"]])}
    for k in ("point_grain", "tri_scale", "tri_density", "hinges", "elastic", "point_mass_add", "button_links",   # reinforcement (garment_fabric.reinforce), buttons (garment_trim; garment_link's comment)
              "trim_points", "trim_rest", "trim_ranges", "trim_params", "trim_spheres", "trim_sphere_cluster", "point_fixed",
              "trim_mesh_points", "trim_mesh_tris", "trim_mesh_ranges", "trim_point_cluster",   # OBJ trims (garment_objtrim)
              "point_layer", "point_front", "point_state", "point_shrink", "point_garment",       # layers and state (garment_layer)
              "prop_vertices", "prop_indices", "prop_ranges", "prop_params",                        # colliders (Garment Sim's fourth input)
              "wind", "wind_times", "wind_keys",                                                    # Wind Controllers (garment_wind) and their keys
              "tri_pressure", "point_steam", "velcro_points", "lace_points", "lace_ranges", "lace_params"):   # Air Pressure, Steam, Hook & Loop, Lacing (garment_craft)
        if info.get(k) is not None and len(info[k]):
            extra[k] = info[k]
    for k in ("body_anim", "body_anim_times", "param_times", "param_keys", "param_mask"):   # the moving avatar and keyed
        if info.get(k) is not None and len(info[k]):                                       # parameters (garment_anim)
            extra[k] = info[k]
    for k in ("anim_stop", "record"):
        if info.get(k):
            extra[k] = info[k]
    np.savez(path, vertices=info["P"], indices=info["tris"], panel_verts=info["uv"], panel_indices=info["tris"],
             body_vertices=info["bodyP"], body_indices=info["bodytris"], thickness_points=info["thickness"], **extra, **info["settings"])


# ---- Fabric List (MD: Fabric List Window): Default_Fabric (the Default Fabric folder) and the fabrics of the Fabric
# List multiparm; a panel names its fabric in Garment Pattern
FABRIC_PARMS = {"name": "fname%d", "density": "fdensity%d", "stretchweft": "fstretchweft%d", "stretchwarp": "fstretchwarp%d", "shear": "fshear%d",
                "bendweft": "fbendweft%d", "bendwarp": "fbendwarp%d", "fabricfriction": "ffriction%d", "thickness": "fthickness%d",
                "bucklingratio": "fbucklingratio%d", "bucklingstiffness": "fbucklingstiffness%d", "internaldamping": "finternaldamping%d"}


def fabric_list(node):
    """[{"name", and the values of garment_link.FABRIC}, ...] of Garment Sim: Default_Fabric first (the Default Fabric
    folder), then the Fabric List's rows (a row without a name, or with a name used before, is left out)."""
    out = [dict({k: float(node.evalParm(k)) for k in garment_link.FABRIC}, name=garment_link.DEFAULT_FABRIC)]
    if node.parm("fabrics") is None:
        return out
    seen = {garment_link.DEFAULT_FABRIC}
    for i in range(1, node.evalParm("fabrics") + 1):
        name = node.evalParm("fname%d" % i).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        out.append(dict({k: float(node.evalParm(FABRIC_PARMS[k] % i)) for k in garment_link.FABRIC}, name=name))
    return out


def fabric_names(node):
    return [f["name"] for f in fabric_list(node)]


def menu_fabrics(node):
    """Menu of fabric names (Default_Fabric first) of the Garment Sim fed by `node` (a Garment Pattern or Garment Sim)."""
    import garment_tools
    sims = [node] if node.type().name() == SIM else garment_tools._sims_of(node)
    names = fabric_names(sims[0]) if sims else [garment_link.DEFAULT_FABRIC]
    return [x for n in names for x in (n, n)]


def _fabric_row(node, name):
    return next((i for i in range(1, node.evalParm("fabrics") + 1) if node.evalParm("fname%d" % i).strip() == name), None)


def add_fabric(node, name=None, **values):
    """Add a fabric to the Fabric List (MD: Fabric List, Add): Default_Fabric's values unless given.  -> its name
    (a unique one: Fabric_1, Fabric_2, ... when none is given or the name is taken)."""
    used = set(fabric_names(node))
    if not name or name in used:
        base = name or "Fabric"
        name = next("%s_%d" % (base, k) for k in range(1, len(used) + 2) if "%s_%d" % (base, k) not in used)
    bad = set(values) - set(garment_link.FABRIC)
    if bad:
        raise ValueError("unknown fabric values %s" % sorted(bad))
    with hou.undos.group("Garment Sim: add fabric %s" % name):
        i = node.evalParm("fabrics") + 1
        node.parm("fabrics").set(i)
        node.parm("fname%d" % i).set(name)
        for k in garment_link.FABRIC:
            node.parm(FABRIC_PARMS[k] % i).set(float(values.get(k, node.evalParm(k))))
    return name


def delete_fabric(node, name):
    """Delete a fabric of the Fabric List (MD: Fabric List, Delete); the panels that used it go back to
    Default_Fabric (in the Garment Pattern upstream).  One undo step.  -> the panels given back."""
    if name == garment_link.DEFAULT_FABRIC:
        raise ValueError("Default_Fabric cannot be deleted")
    i = _fabric_row(node, name)
    if i is None:
        raise ValueError("no fabric %r" % name)
    import garment_pattern
    pat = pattern_of(node)
    with hou.undos.group("Garment Sim: delete fabric %s" % name):
        node.parm("fabrics").removeMultiParmInstance(i - 1)
        moved = garment_pattern.replace_fabric(pat, name, garment_link.DEFAULT_FABRIC) if pat is not None else []
    return moved


def reset_fabric_entry(node, index):
    """A row's Reset (MD: Fabric List, Reset): the fabric's values back to the defaults (garment_link.SETTINGS); its
    name stays."""
    with hou.undos.group("Garment Sim: reset fabric %d" % index):
        for k in garment_link.FABRIC:
            node.parm(FABRIC_PARMS[k] % index).set(float(garment_link.SETTINGS[k]))


def apply_preset(node):
    """Garment Sim's Preset menu (MD: Simulation Properties > Preset): sets the values garment_link.PRESETS gives."""
    for k, v in garment_link.PRESETS[node.evalParm("preset")].items():
        node.parm(k).set(v)


def reset_fabric(node):
    """Reset Default Fabric: the fabric parameters back to their defaults (MD: Fabric List, Default_Fabric)."""
    with hou.undos.group("Reset Default Fabric"):
        for k in garment_link.FABRIC:
            node.parm(k).revertToDefaults()
        import garment_fabric
        garment_fabric.sync_detail(node)


def _sew(S, info):
    """Other seams on the same mesh: the running solver takes them as they are."""
    S.dropped = garment_link.write_sew(S.sew, info["pairs"], S.gen, info.get("seam_props"), S.swp, info.get("zmass"), S.zms)
    S.seamkey, S.pairs, S.seam_of = info["seamkey"], info["pairs"], info["seam_of"]
    S.sews += 1
    now, at = time.perf_counter(), getattr(hou.session, "_garment_edit_at", None)   # when the sewing tool took the click or key
    hou.session._garment_edit_at = None
    S.waiting = (at, "the edit in the sewing tool") if at is not None and now - at < 5.0 else (now, "they were sent")
    S.events.append((now, "seams sent: %d point pairs%s" % (len(S.pairs), ", %.2f s after the edit in the sewing tool" % (now - at) if S.waiting[0] == at else "")))


def _cst(S, info):
    """Pins and tacks (garment_pin) for the running solver: it takes them at once, on the same model."""
    c = info.get("cst")
    S.pinkey = info.get("cstkey", 0)
    if c is None or S.cst is None:
        return
    garment_link.write_cst(S.cst, S.gen, c["pin_idx"], c["pin_pos"], c["tacks"])
    S.events.append((time.perf_counter(), "pins and tacks sent: %d pins, %d tacks" % (len(c["pin_idx"]), len(c["tacks"]))))


def _generation(S, info, geo, first=False):
    """Another mesh (or the first one): write it for the solver and ask for it.  The solver replaces its model
    without leaving the process; until its first frame the node shows the positions it was given."""
    for f in [] if first else ["%s_%d.%s" % (S.prefix, S.gen - 1, x) for x in ("npz", "hdr", "pos")]:
        try:
            os.remove(f)                                   # the files of the generation before the one that ends now
        except OSError:                                    # (the solver may not have read that one yet); one in use stays
            pass
    S.gen += 0 if first else 1
    write_model("%s_%d.npz" % (S.prefix, S.gen), info)
    S.mesh = hou.Geometry()
    S.mesh.merge(geo)
    S.key, S.settings, S.P, S.client, S.seen, S.ngrab = info["key"], info["settings"], info["P"], None, -1, 0
    S.fabrics = info.get("fabrics")
    import garment_objtrim
    S.objkey = garment_objtrim.key(S.node)
    import garment_layer
    S.colkey = garment_layer.collider_key(S.node)
    import garment_zipper
    S.zgen, S.zkey, S.zinfo = garment_zipper.genkey(S.node), garment_zipper.key(S.node), info.get("zipper")
    if info.get("unknown_fabrics"):
        _say(S.node, "Unknown fabric", "panels name fabrics the Fabric List does not have (simulated as Default_Fabric): %s" % ", ".join(info["unknown_fabrics"]), warn=True)
    S.tris, S.patch, S.uv = info["tris"], info["patch"], info["uv"]   # for the pinch: the mesh's triangles, panel and pattern position of each point
    _sew(S, info)
    _cst(S, info)
    import garment_wind
    S.windkey = garment_wind.key(S.node)
    garment_link.write_generation(S.ctl, S.gen)
    S.asked = time.perf_counter()
    S.events.append((S.asked, "mesh sent: generation %d, %d points" % (S.gen, len(S.P))))


class _Session(object):
    def __init__(self):
        self.client = self.error = self.ready = self.timer = self.mesh = self.key = self.seamkey = self.asked = self.waiting = None
        self.tris = self.patch = self.uv = self.fabrics = self.swp = self.objkey = self.colkey = None
        self.zms = self.zgen = self.zkey = self.zinfo = None   # zippers (garment_zipper): weight file, model key, live key, ladders
        self.cst = self.pinkey = self.windkey = None       # pins and tacks (garment_pin): .cst file, key; wind (garment_wind) key
        self.events = collections.deque(maxlen=400)        # (time, what): what was sent to the solver and when it showed (for measuring)
        self.cooks = self.draws = self.ngrab = self.gen = self.dropped = self.sews = 0
        self.seen, self.dirty, self.resting, self.settings = -1, False, False, None
        self.builds = []                                   # seconds from asking for a generation to its first frame
        self.log = collections.deque(maxlen=200000)        # (time, solver frame, cooks, redraws, grabbed, edge max * 1000, step us)


@_main
def start(node, flat=False):
    """Start the solver for this node.  Returns at once (None, or the reason it did not start); the solver needs a
    few seconds before its first frame.  A running session stays as it is, unless flat=True, which starts the
    garment again from the flat panels."""
    S = session()
    if S is not None:
        if S.node != node:
            stop()
        elif not flat:
            return _say(node, "Simulating" if S.ready else "Starting...", "the cloth solver is running: seams and pattern edits show on the garment at once" if S.ready else None) and None
    exe = python_exe()
    try:
        if not os.path.exists(exe):
            raise ValueError("Newton not found|no Newton environment at %s (set NEWTON_PYTHON, or see houdini/newton_requirements.txt)" % exe)
        src = node.node("cloth_triangles" if flat else "start_from_last").geometry()
        info = _gather(src, node.node("body_triangles").geometry(), node)
        P = info["P"]
    except (ValueError, hou.Error) as e:
        short, _, detail = str(e).partition("|")           # the flash holds about 35 characters, the status line less
        return _say(node, short if detail else "Cannot simulate", detail or short, warn=True)
    S = session(node)
    if S is not None:                                      # running: again from the flat panels
        _generation(S, info, src)
        _say(node, "From flat panels", "simulating %s again from the flat panels" % node.path())
        return None
    folder = os.path.join(tempfile.gettempdir(), "garment_shape")
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):                           # files of earlier sessions; one still in use stays
        try:
            if time.time() - os.path.getmtime(os.path.join(folder, f)) > 60.0:   # not the files another Houdini has just written
                os.remove(os.path.join(folder, f))
        except OSError:
            pass
    for p in _left:
        _kill(p)
    del _left[:]
    S = hou.session._garment_shape = _Session()
    S.node, S.prefix, S.t0 = node, os.path.join(folder, "%d_%s" % (os.getpid(), time.strftime("%H%M%S"))).replace("\\", "/"), time.perf_counter()
    S.ctl, S.tgt, S.sew = garment_link.control(S.prefix, create=True)
    S.swp = garment_link.props_file(S.prefix, create=True)
    S.zms = garment_link.zmass_file(S.prefix, create=True)
    S.cst = garment_link.cst_file(S.prefix, create=True)
    _generation(S, info, src, first=True)
    # Houdini sets PYTHONHOME / PYTHONPATH for its own Python; a child Python that inherits them loads Houdini's
    # standard library and fails ("DLL load failed while importing _ctypes")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    S.out = open(S.prefix + ".log", "w")
    # --idle: how long the solver outlives a Houdini whose main thread is stuck (a long cook) or gone
    S.proc = subprocess.Popen([exe, garment_link.__file__, S.prefix, "--idle", "120"], env=env, stdout=S.out, stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    if hou.isUIAvailable():                                # a Qt timer made on the main thread: 30+ ticks a second
        from PySide6 import QtCore
        S.timer = QtCore.QTimer(); S.timer.setInterval(5); S.timer.timeout.connect(_tick); S.timer.start()
    _say(node, "Starting...", "starting the cloth solver for %s (%d points)" % (node.path(), len(P)))
    S.said = S.t0
    return None


def _keep(S, P, undo=False):
    """Put the shape into the node's Kept Shape parameter (the mesh with its positions)."""
    if S.mesh is None or len(P) != S.mesh.intrinsicValue("pointcount"):
        return False
    g = hou.Geometry()
    g.merge(S.mesh)
    g.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)
    with (hou.undos.group("Garment Sim: keep shape") if undo else hou.undos.disabler()):
        S.node.parm("shape_kept").set(g)
    return True


def _tick():
    """Runs on Houdini's main thread from the timer.  Never waits, never cooks."""
    S = session()
    if S is None:
        return
    try:
        if S.proc.poll() is not None:
            S.out.close()
            with open(S.prefix + ".log") as f:
                tail = " | ".join(f.read().strip().splitlines()[-3:])
            return stop(why="Solver stopped", detail="the cloth solver stopped: " + tail)
        if S.error:
            return stop(keep=False, why=S.error)
        S.ctl[1] += 1                                      # heartbeat
        if S.client is None:
            S.client = garment_link.attach(S.prefix, S.gen)
            if S.client is None:
                if S.ready is None and time.perf_counter() - S.said > 3.0:   # a flash fades after 4 s; starting took 4 to 33 s
                    S.said = time.perf_counter()
                    _say(S.node, "Starting... %d s" % (S.said - S.t0), "starting the cloth solver, %d s so far" % (S.said - S.t0))
                return
            if S.asked is not None:
                S.builds.append(time.perf_counter() - S.asked)
                S.events.append((time.perf_counter(), "first frame of generation %d, %.2f s after it was sent" % (S.gen, S.builds[-1])))
                S.asked = None
            if S.ready is None:
                S.ready = time.perf_counter() - S.t0
                _say(S.node, "Simulating", "the garment is simulated while you work: seams and pattern edits show at once. "
                     "Garment Sim > Drag Cloth in Viewport pulls it. Solver ready after %.1f s" % S.ready)
            if S.dropped:
                _say(S.node, "Too many seam points", "%d seam point pairs are not sewn: the solver takes %d (use a larger Edge Length)" % (S.dropped, garment_link.MAXP), warn=True)
        f = int(S.client.hdr[1])
        if f != S.seen:
            S.seen = f
            with hou.undos.disabler():
                S.node.parm("seq").set(f)
        if S.waiting is not None and int(S.client.hdr[9]) == int(S.sew[0]) and int(S.client.hdr[7]) < 20:
            S.events.append((time.perf_counter(), "seams within 2 mm, %.2f s after %s" % (time.perf_counter() - S.waiting[0], S.waiting[1])))
            S.waiting = None
        resting = bool(S.client.hdr[8])
        if resting and not S.resting:                      # the cloth came to rest: keep the shape, so a saved scene has it
            P = S.client.read()
            if P is not None:
                _keep(S, P)
            if int(S.client.hdr[7]) > 200 and len(S.pairs):
                gap = np.linalg.norm(S.P[S.pairs[:, 0]] - S.P[S.pairs[:, 1]], axis=1) if len(S.P) > S.pairs.max() else np.zeros(1)
                _say(S.node, "A seam stays open", "seam %d stays %.0f cm open: its two edges cannot reach each other" % (
                    int(S.seam_of[gap.argmax()]) + 1 if len(gap) == len(S.seam_of) else 0, int(S.client.hdr[7]) / 100.0), warn=True)
        S.resting = resting
        S.log.append((time.perf_counter(), f, S.cooks, S.draws, S.ngrab, int(S.client.hdr[5]), int(S.client.hdr[2])))
    except Exception:
        stop(keep=False, why="Simulation stopped", detail=traceback.format_exc().strip().splitlines()[-1])


# ---- Quick Pinch / Advanced Pinch with Soft Selection (MD: the pinch of Select/Move while simulating)
FALLOFFS = ("smooth", "linear", "bell", "constant")
BELL = 0.35                                                # width of the bell (a Gaussian) as a fraction of Grab Radius


def falloff(t, shape):
    """Weight (0..1) at distance t (fraction of Grab Radius, 0..1) for a falloff shape: smooth 1 - smoothstep,
    linear 1 - t, bell a Gaussian of width BELL, constant 1."""
    t = np.clip(np.asarray(t, dtype=float), 0.0, 1.0)
    if shape == "constant":
        return np.ones_like(t)
    if shape == "linear":
        return 1.0 - t
    if shape == "bell":
        return np.exp(-0.5 * (t / BELL) ** 2)
    if shape == "smooth":
        return 1.0 - t * t * (3.0 - 2.0 * t)
    raise ValueError("falloff %r: one of %s" % (shape, ", ".join(FALLOFFS)))


def surface_distance(P, tris, pairs, seeds, start, radius, allowed=None):
    """Distance along the cloth (Dijkstra over the mesh edges at their present lengths; a seam's point pair is an edge
    too, so the surface goes on across sewn panels) from `seeds` (point numbers) that start at distances `start`.
    Points farther than `radius` and points not `allowed` (bool (N,), None: all) are not reached: inf.  The walk goes
    through allowed points only (a seed that is not allowed starts it, but gets inf)."""
    import heapq
    n = len(P)
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]], np.asarray(pairs, dtype=np.int64).reshape(-1, 2)])
    e = np.unique(np.sort(e, axis=1), axis=0)
    e = np.concatenate([e, e[:, ::-1]])
    e = e[np.argsort(e[:, 0], kind="stable")]
    first = np.searchsorted(e[:, 0], np.arange(n + 1))
    length = np.linalg.norm(P[e[:, 1]] - P[e[:, 0]], axis=1)
    dist = np.full(n, np.inf)
    heap = []
    for s, d in zip(seeds, start):
        if d < dist[s]:
            dist[s] = d
            heapq.heappush(heap, (float(d), int(s)))
    while heap:
        d, i = heapq.heappop(heap)
        if d > dist[i]:
            continue
        for k in range(first[i], first[i + 1]):
            j, nd = e[k, 1], d + length[k]
            if nd < dist[j] and nd <= radius and (allowed is None or allowed[j]):
                dist[j] = nd
                heapq.heappush(heap, (nd, int(j)))
    dist[dist > radius] = np.inf
    if allowed is not None:
        dist[~allowed] = np.inf
    return dist


def pinch_settings(node):
    """Garment Sim's pinch parameters as a dict."""
    return {"mode": node.evalParm("pinchmode"), "radius": node.evalParm("grabradius"), "falloff": node.evalParm("falloff"),
            "strength": node.evalParm("pinchstrength"), "dist": node.evalParm("pinchdist"), "only": bool(node.evalParm("pinchselectedonly")),
            "symmetric": bool(node.evalParm("pinchsym"))}


def pinch(P, tris, pairs, patch, hit, tri, settings, panels=None):
    """The points a press at `hit` (on triangle `tri`) grabs and their weights: (point numbers (K,), weights (K,)).
    Quick Pinch: the one point nearest the hit, weight 1.  Advanced Pinch: the points within Grab Radius, measured
    along the cloth ("surface") or straight ("straight"), weight = strength x falloff(distance / radius); with
    "selected panels only" just the points of `panels` (the selected panels; None: the pressed one), and along the
    cloth only through them.  Sorted by distance, at most garment_link.MAXG; empty when no point may be pulled."""
    P = np.asarray(P, dtype=float)
    hit = np.asarray(hit, dtype=float)
    corners = np.asarray(tris[tri], dtype=np.int64)
    allowed = None
    if settings["only"] and patch is not None:
        allowed = np.isin(patch, list(panels) if panels else [patch[corners[0]]])
    if settings["mode"] == "quick":
        d = np.linalg.norm(P - hit, axis=1)
        if allowed is not None:
            d[~allowed] = np.inf
        i = int(np.argmin(d))
        if not np.isfinite(d[i]):
            return np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.float32)
        return np.array([i], dtype=np.int32), np.ones(1, dtype=np.float32)
    R = max(float(settings["radius"]), 1e-6)
    if settings["dist"] == "surface":
        d = surface_distance(P, np.asarray(tris, dtype=np.int64), pairs, corners, np.linalg.norm(P[corners] - hit, axis=1), R, allowed)
    else:
        d = np.linalg.norm(P - hit, axis=1)
        if allowed is not None:
            d[~allowed] = np.inf
    w = np.where(d <= R, float(settings["strength"]) * falloff(d / R, settings["falloff"]), 0.0)
    idx = np.flatnonzero(w > 1e-4)
    idx = idx[np.argsort(d[idx], kind="stable")][:garment_link.MAXG]
    return idx.astype(np.int32), w[idx].astype(np.float32)


def pattern_of(node):
    """The Garment Pattern node upstream of Garment Sim's first input (through Object Merge), or None."""
    todo, seen = list(node.inputs()[:1]), set()
    while todo:
        n = todo.pop()
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_pattern":
            return n
        if n.type().name() == "object_merge":
            todo.extend(hou.node(n.evalParm("objpath%d" % i)) for i in range(1, n.evalParm("numobj") + 1))
        todo.extend(n.inputs())
    return None


def sew_of(node):
    """The Garment Sew node upstream of Garment Sim's first input (through Object Merge), or None."""
    todo, seen = list(node.inputs()[:1]), set()
    while todo:
        n = todo.pop()
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_sew":
            return n
        if n.type().name() == "object_merge":
            todo.extend(hou.node(n.evalParm("objpath%d" % i)) for i in range(1, n.evalParm("numobj") + 1))
        todo.extend(n.inputs())
    return None


def visible_hit(geo, origin, direction):
    """(prim number, hit point) of the first primitive the ray meets that is not hidden (Alpha 0: a panel of an
    Opacity-0 fabric, garment_material), (-1, None) when none."""
    origin, direction = hou.Vector3(*(float(c) for c in origin)), hou.Vector3(*(float(c) for c in direction))
    alpha = geo.findPrimAttrib("Alpha") is not None
    for _ in range(16):
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        prim = geo.intersect(origin, direction, p, n, uvw)
        if prim < 0:
            return -1, None
        if not alpha or geo.prim(prim).attribValue("Alpha") > 0.0:
            return prim, p
        origin = p + direction.normalized() * 1e-5
    return -1, None


def pattern_at(node, origin, direction):
    """Where the ray meets the garment Garment Sim shows: (panel, pattern position (x, y), 3D point) or None.  The
    pattern position is the hit triangle's `pattern` interpolated (Garment Mesh writes it on every point)."""
    geo = node.geometry()
    if geo is None or geo.findPointAttrib("pattern") is None:
        return None
    prim, p = visible_hit(geo, origin, direction)
    if prim < 0:
        return None
    pr = geo.prim(prim)
    pts = [v.point() for v in pr.vertices()]
    if len(pts) != 3:
        q = min(pts, key=lambda t: (t.position() - p).length())
        uv = q.attribValue("pattern")
    else:
        A, B, C = (np.array(t.position(), dtype=float) for t in pts)
        e1, e2, d = B - A, C - A, np.array(p, dtype=float) - A
        d11, d12, d22 = e1 @ e1, e1 @ e2, e2 @ e2
        det = d11 * d22 - d12 * d12
        s_ = (d22 * (d @ e1) - d12 * (d @ e2)) / det if det > 1e-18 else 0.0
        t_ = (d11 * (d @ e2) - d12 * (d @ e1)) / det if det > 1e-18 else 0.0
        U = [np.array(t.attribValue("pattern"), dtype=float) for t in pts]
        uv = U[0] + s_ * (U[1] - U[0]) + t_ * (U[2] - U[0])
    panel = pr.attribValue("panel") if geo.findPrimAttrib("panel") else (pts[0].attribValue("patch") if geo.findPointAttrib("patch") else "")
    return panel, (float(uv[0]), float(uv[1])), np.array(p, dtype=float)


def pattern_to_3d(node, panel, pts2d):
    """Positions on the garment of pattern positions of one panel: its point nearest to each, in pattern space."""
    geo = node.geometry()
    if geo is None or geo.findPointAttrib("pattern") is None or not len(pts2d):
        return np.zeros((0, 3))
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    Q = np.array(geo.pointFloatAttribValues("pattern")).reshape(-1, 3)[:, :2]
    if geo.findPointAttrib("patch") is not None:
        keep = np.array(geo.pointStringAttribValues("patch")) == panel
        if keep.any():
            P, Q = P[keep], Q[keep]
    S = np.array([(q[0], q[1]) for q in pts2d], dtype=float)
    return P[((Q[None, :, :] - S[:, None, :]) ** 2).sum(2).argmin(1)]


def symmetric_maps(node):
    """{panel: (symmetric partner, T)} of the panels linked as symmetric (Linked Editing: Symmetric, with or without
    sewing) in the Garment Pattern upstream of Garment Sim; T (garment_pattern.fit) takes the panel's pattern
    positions onto the partner's, mirrored."""
    import garment_pattern as gp
    pat = pattern_of(node)
    if pat is None:
        return {}
    panels, _ = gp.load(pat)
    by = {p["name"]: p for p in panels}
    out = {}
    for p in panels:
        link = p.get("link")
        if not link or link["kind"] not in (gp.SYM, gp.SYM_SEW) or link["to"] not in by:
            continue
        ids = {q[3]: q for q in by[link["to"]]["pts"]}
        src = [q for q in p["pts"] if link["pairs"].get(q[3]) in ids]
        if len(src) >= 2:
            out[p["name"]] = (link["to"], gp.fit([q[:2] for q in src], [ids[link["pairs"][q[3]]][:2] for q in src], reflect=True))
    return out


def symmetric_pinch(P, uv, patch, idx, w, maps):
    """Symmetric Pinch (MD: Ctrl+Q): the points of the symmetric partners of the grabbed points' panels that match
    them (the nearest partner point to each grabbed point's mirrored pattern position) with the same weights, and the
    plane the drag is mirrored in.  -> (partner points (K,), weights (K,), unit normal of the mirror plane (3,) or None);
    empty when no grabbed panel has a partner."""
    import garment_pattern as gp
    patch = np.asarray(patch)
    got = {}
    normal = None
    for panel in dict.fromkeys(patch[idx]):
        if panel not in maps:
            continue
        partner, T = maps[panel]
        mine = np.asarray(idx)[patch[idx] == panel]
        theirs = np.flatnonzero(patch == partner)
        if not len(theirs):
            continue
        for i, wi in zip(mine, np.asarray(w)[patch[idx] == panel]):
            q = gp.apply(T, uv[i])
            j = int(theirs[np.argmin(np.linalg.norm(uv[theirs] - np.asarray(q[:2]), axis=1))])
            got[j] = max(got.get(j, 0.0), float(wi))
        if normal is None:                                 # the panels' centres lie mirrored in it
            d = P[theirs].mean(axis=0) - P[patch == panel].mean(axis=0)
            normal = d / np.linalg.norm(d) if np.linalg.norm(d) > 1e-9 else None
    got = {j: v for j, v in got.items() if j not in set(np.asarray(idx).tolist())}
    k = np.array(sorted(got), dtype=np.int32)
    return k, np.array([got[j] for j in k], dtype=np.float32), normal


def mirrored(displacement, normal):
    """The drag of the partner: the pointer's displacement mirrored in the plane of `normal`."""
    d = np.asarray(displacement, dtype=float)
    return d if normal is None else d - 2.0 * (d @ normal) * normal


def pinch_targets(P0, weights, displacement):
    """Where the grabbed points are pulled: each moves the pointer's displacement times its weight."""
    return (np.asarray(P0, dtype=float) + np.asarray(weights, dtype=float)[:, None] * np.asarray(displacement, dtype=float)).astype(np.float32)


# ---- moving and turning panels with the simulation off (the gizmo of the 3D tool)
def arrange_of(node):
    """The Garment Arrange node that feeds Garment Sim's first input, or None."""
    todo, seen = list(node.inputs()[:1]), set()
    while todo:
        n = todo.pop()
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_arrange":
            return n
        todo.extend(n.inputs())
    return None


def avatar_of(node):
    """The Garment Avatar node upstream of Garment Sim's second input (the body), or None."""
    todo, seen = list(node.inputs()[1:2]), set()
    while todo:
        n = todo.pop()
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_avatar":
            return n
        todo.extend(n.inputs())
    return None


# ---- Show Statistics / Show Simulation Speed (MD: the 3D window's statistics and simulation speed)
STAT_ROWS = (("points", "Points"), ("edges", "Edges"), ("triangles", "Triangles"), ("patterns", "Patterns"), ("seams", "Seams"),
             ("fps", "Simulation Speed"), ("step", "Step Time"), ("state", "Solver"))


def statistics(node, window=2.0):
    """The garment's statistics as Garment Sim shows it: points, edges (each once), triangles, patterns (panels) and
    seams; with a running session the solver's frames a second over the last `window` seconds (from the frames the
    timer saw: S.log) and its last step time in ms (the solver's header), and whether it is simulating or resting."""
    geo = node.geometry()
    out = {"points": 0, "edges": 0, "triangles": 0, "patterns": 0, "seams": 0, "fps": None, "step": None, "state": "off"}
    if geo is not None and geo.intrinsicValue("pointcount"):
        out["points"] = geo.intrinsicValue("pointcount")
        try:
            P, tris = _triangles(geo, "garment")
            e = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)
            out["edges"], out["triangles"] = int(len(np.unique(e, axis=0))), int(len(tris))
        except ValueError:
            out["triangles"] = geo.intrinsicValue("primitivecount")
        if geo.findPrimAttrib("panel") is not None:
            out["patterns"] = len(set(geo.primStringAttribValues("panel")))
        elif geo.findPointAttrib("patch") is not None:
            out["patterns"] = len(set(geo.pointStringAttribValues("patch")))
        if geo.findGlobalAttrib("numseams") is not None:
            out["seams"] = int(geo.attribValue("numseams"))
    S = session(node)
    if S is not None:
        out["state"] = "starting" if S.client is None else "resting" if S.resting else "simulating"
        rows = [r for r in S.log if r[0] >= (S.log[-1][0] if S.log else 0.0) - window]
        if len(rows) >= 2 and rows[-1][0] - rows[0][0] > 0.1:
            out["fps"] = (rows[-1][1] - rows[0][1]) / (rows[-1][0] - rows[0][0])
        if S.client is not None:
            out["step"] = int(S.client.hdr[2]) / 1000.0
    return out


def statistics_text(st):
    """{row id: text} of statistics() for the viewport's info panel (scene_viewer.hudInfo)."""
    return {"points": "%d" % st["points"], "edges": "%d" % st["edges"], "triangles": "%d" % st["triangles"], "patterns": "%d" % st["patterns"],
            "seams": "%d" % st["seams"], "fps": "-" if st["fps"] is None else "%.1f frames/s" % st["fps"],
            "step": "-" if st["step"] is None else "%.2f ms" % st["step"], "state": st["state"]}


def sewing_lines(node, inactive=False):
    """[(a, b), ...] positions of the sewn point pairs of the garment as Garment Sim shows it (Show Sewing Lines); with
    inactive: those of the inactive seams (Deactivate Sewing Lines, drawn white)."""
    geo = node.geometry()
    if geo is None or geo.findGlobalAttrib("numseams") is None:
        return []
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    out = []
    props = np.array(geo.attribValue("seamprops"), dtype=float).reshape(-1, 10) if geo.findGlobalAttrib("seamprops") is not None else None
    off = list(geo.attribValue("seaminactive")) if geo.findGlobalAttrib("seaminactive") is not None else []
    for i in range(geo.attribValue("numseams")):
        if props is not None and i < len(props) and props[i][8] > 0.5:   # Hide Sewing
            continue
        if bool(i < len(off) and off[i]) != bool(inactive):
            continue
        a, b = (geo.findPointGroup(geo.attribValue("seam%d_%s" % (i, s))) if geo.findGlobalAttrib("seam%d_%s" % (i, s)) is not None else None for s in "ab")
        if a is not None and b is not None:
            out.extend((P[p.number()], P[q.number()]) for p, q in zip(a.points(), b.points()))
    return out


# ---- the avatar menu of the 3D tool (MD: right mouse button on the avatar)
AVATAR_ACTIONS = ("avatarshow", "avatarcollide", "avatarground", "avatarcenter", "avatarreset")


def avatar_action(node, action):
    """Hide / Show Avatar (Garment Sim's Show Avatar), Deactivate / Activate Avatar Collision (its Avatar-Cloth
    Collision), Move Avatar to Ground / Center and Reset Avatar Transform (the Garment Avatar's Avatar Translate).
    One undo step.  -> a sentence saying what was done."""
    if action == "avatarshow":
        on = not node.evalParm("showavatar")
        with hou.undos.group("Garment Sim: %s Avatar" % ("Show" if on else "Hide")):
            node.parm("showavatar").set(int(on))
        return "avatar %s" % ("shown" if on else "hidden")
    if action == "avatarcollide":
        on = not node.evalParm("avatarcollide")
        with hou.undos.group("Garment Sim: %s Avatar Collision" % ("Activate" if on else "Deactivate")):
            node.parm("avatarcollide").set(int(on))
        return "avatar collision %s" % ("on" if on else "off: the cloth falls through the avatar")
    import garment_arrange as ga
    av = avatar_of(node)
    if av is None:
        raise ValueError("No Garment Avatar|the body of %s is not a Garment Avatar node" % node.path())
    if action == "avatarreset":
        ga.reset_avatar_transform(av)
        return "avatar transform reset"
    t = ga.move_avatar(av, "ground" if action == "avatarground" else "center", node.evalParm("groundheight") if node.evalParm("ground") else 0.0)
    return "avatar moved to the %s (translate %.3f %.3f %.3f m)" % ("ground" if action == "avatarground" else "center", t[0], t[1], t[2])


def rigid(P, R, t, pivot):
    """Points (N,3) turned by R about pivot, then moved by t."""
    pivot = np.asarray(pivot, dtype=float)
    return (np.asarray(P, dtype=float) - pivot) @ np.asarray(R, dtype=float).T + pivot + np.asarray(t, dtype=float)


def move_kept(node, panels, R, t, pivot):
    """The kept shape's points of `panels` moved rigidly (as move_panels).  -> True when there is a kept shape."""
    kept = node.parm("shape_kept").evalAsGeometry()
    if kept is None or kept.findPointAttrib("patch") is None:
        return False
    g = hou.Geometry()
    g.merge(kept)
    P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    sel = np.isin(np.array(g.pointStringAttribValues("patch")), list(panels))
    P[sel] = rigid(P[sel], R, t, pivot)
    g.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
    node.parm("shape_kept").set(g)
    return True


@_main
def move_panels(node, panels, R, t, pivot):
    """MD's Move / Rotate Pattern with Gizmo (simulation off): `panels` turn by R about `pivot` and move by t, as one
    undo step.  The Garment Arrange node that feeds this one stores it as Direct Positioning of each panel
    (garment_arrange.transform_panels), and a kept (draped) shape is moved the same way.  -> {"arranged": [rows],
    "kept": bool}."""
    import garment_arrange
    arr = arrange_of(node)
    with hou.undos.group("Garment Sim: Move/Rotate Pattern"):
        rows = garment_arrange.transform_panels(arr, panels, R, t, pivot) if arr is not None else []
        kept = move_kept(node, panels, R, t, pivot)
    return {"arranged": rows, "kept": kept}


def reset_targets(node, panels=None):
    """(point numbers in the solver's order, positions (K,3)) of the points of `panels` (all with None) where Garment
    Sim's first input puts them: the arrangement before simulation."""
    geo = node.node("cloth_triangles").geometry()
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    if panels is None:
        idx = np.arange(len(P))
    else:
        patch = np.array(geo.pointStringAttribValues("patch")) if geo.findPointAttrib("patch") is not None else np.full(len(P), "")
        idx = np.flatnonzero(np.isin(patch, list(panels)))
    return idx.astype(np.int32), P[idx].copy()


def _now(node):
    """(positions (N,3) of the garment as it is now, "solver" | "kept"), or (None, None) when it was never simulated
    (it shows the arrangement).  Point numbers as in reset_targets."""
    S = session(node)
    if S is not None:
        try:
            node.cook()                                    # a changed mesh becomes the solver's generation first
        except hou.OperationFailed:
            return None, None
        S = session(node)
        n = node.node("cloth_triangles").geometry().intrinsicValue("pointcount")
        if S is None or S.ctl is None or S.mesh is None or S.mesh.intrinsicValue("pointcount") != n or len(S.P) != n:
            return None, None
        return np.array(S.P, dtype=np.float32), "solver"
    if node.parm("shape_kept").evalAsGeometry() is None:
        return None, None
    geo = node.node("start_from_last").geometry()          # the mesh on the kept shape, as _keep stores it
    return np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).copy(), "kept"


def _put(node, how, idx, pos, what):
    """Points idx go to pos (K,3) at rest: in the running solver (garment_link.write_reset) or in the Kept Shape (one
    undo step)."""
    if how == "solver":
        S = session(node)
        garment_link.write_reset(S.ctl, S.prefix, S.gen, idx, pos)
        S.events.append((time.perf_counter(), "%s sent: %d points" % (what, len(idx))))
        return
    g = hou.Geometry()
    g.merge(node.node("start_from_last").geometry())
    P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).copy()
    P[idx] = pos
    g.setPointFloatAttribValuesFromString("P", P.tobytes(), hou.numericData.Float32)
    with hou.undos.group("Garment Sim: " + what):
        node.parm("shape_kept").set(g)


def reset_panels(node, panels=None):
    """Reset 3D Arrangement: the points of `panels` (all with None) go back where Garment Sim's first input places them,
    at rest.  A running solver takes them at its next frame; a stopped garment gets them in its Kept Shape.
    -> "solver", "kept", or None when there is nothing to reset (no such panel, or never simulated: the garment
    already shows the arrangement)."""
    idx, pos = reset_targets(node, panels)
    if not len(idx):
        return None
    P, how = _now(node)
    if how is not None:
        _put(node, how, idx, pos, "Reset 3D Arrangement")
    return how


def _panels_now(node, panels):
    """{panel: (point numbers, positions (K,3) now, frame (centre, rows X Y Z))} of the simulated garment's panels,
    and "solver" | "kept" (None when never simulated).  A panel's frame as Garment Arrange's: its centre is where the
    centre of its pattern bounding box lies (inside the triangle that holds it), its axes the directions pattern x and
    y take, fitted over the panel, and the outer side X x Y."""
    P, how = _now(node)
    if how is None:
        return {}, None
    geo = node.node("cloth_triangles").geometry()
    patch = np.array(geo.pointStringAttribValues("patch"))
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    tri = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1)
    out = {}
    for name in panels:
        sel = np.flatnonzero(patch == name)
        if len(sel) < 3:
            continue
        q, X = uv[sel], P[sel].astype(float)
        mid = (q.min(axis=0) + q.max(axis=0)) / 2
        J = np.linalg.lstsq(np.c_[q - mid, np.ones(len(sel))], X, rcond=None)[0]   # rows: d/dx, d/dy, position at mid
        x = J[0] / np.linalg.norm(J[0])
        z = np.cross(x, J[1])
        z = z / np.linalg.norm(z)
        c = J[2]
        for t in tri[np.isin(tri[:, 0], sel)]:
            a, b, d = uv[t]
            m = np.array([b - a, d - a]).T
            if abs(np.linalg.det(m)) > 1e-12:
                s, r = np.linalg.solve(m, mid - a)
                if s >= -1e-9 and r >= -1e-9 and s + r <= 1 + 1e-9:
                    c = P[t[0]] * (1 - s - r) + P[t[1]] * s + P[t[2]] * r
                    break
        out[name] = (sel, X, (np.asarray(c, dtype=float), np.array([x, np.cross(z, x), z])))
    return out, how


def _send(node, how, moved, what):
    if not moved:
        return None
    _put(node, how, np.concatenate([i for i, p in moved]).astype(np.int32), np.concatenate([p for i, p in moved]).astype(np.float32), what)
    return how


def flip_panels(node, panels, axis):
    """Flip Horizontally (axis "h") / Vertically ("v") of the simulated garment's panels as they are now: each panel's
    shape turns 180 degrees about its own y / x axis through its centre, at rest (MD turns the draped pattern).
    -> "solver", "kept", or None when never simulated (the garment shows the arrangement, which Garment Arrange
    flips)."""
    now, how = _panels_now(node, panels)
    moved = []
    for sel, X, (c, A) in now.values():
        k = A[1] if axis == "h" else A[0]
        moved.append((sel, (X - c) @ (2 * np.outer(k, k) - np.eye(3)).T + c))
    return _send(node, how, moved, "Flip %s" % ("Horizontally" if axis == "h" else "Vertically"))


def moved_panel(node, panel, pos, A):
    """(point numbers, positions) of the simulated `panel` moved rigidly, as it is now, so that its frame becomes
    (pos, rows A), and "solver" | "kept"; (None, None, None) when never simulated or no such panel."""
    now, how = _panels_now(node, [panel])
    if panel not in now:
        return None, None, None
    sel, X, (c, B) = now[panel]
    return sel, (X - c) @ (np.asarray(A).T @ B).T + np.asarray(pos, dtype=float), how


def position_panel(node, panel, pos, A):
    """Direct Positioning of the simulated `panel` as it is now (MD moves the draped pattern): moved_panel, at rest.
    -> "solver", "kept" or None."""
    sel, X, how = moved_panel(node, panel, pos, A)
    return None if how is None else _send(node, how, [(sel, X)], "Direct Positioning")


def panel_frame_now(node, panel):
    """The frame of the simulated `panel` as it is now, None when never simulated."""
    now, how = _panels_now(node, [panel])
    return now[panel][2] if panel in now else None


@_main
def reset(node, panels=None):
    """Button Reset 3D Arrangement (All) of Garment Sim (and the arrangement tool's menu): reset_panels with a message."""
    done = reset_panels(node, panels)
    what = "all panels" if panels is None else ", ".join(panels)
    return _say(node, "Reset 3D Arrangement" if done else "Nothing to reset",
                {"solver": "%s back at the arrangement in the running simulation" % what, "kept": "%s back at the arrangement" % what}.get(
                    done, "%s: not simulated, the garment shows the arrangement" % what))


@_main
def stop(keep=True, why=None, detail=None):
    """End the session: keep the last frame in the node's Kept Shape parameter and ask the solver to quit.  The 3D tool
    stays on: with the simulation off it selects and moves panels."""
    S = session()
    if S is None:
        return None
    hou.session._garment_shape = None
    if S.timer is not None:
        S.timer.stop()
    kept = False
    try:
        P = S.client.read() if S.client is not None else None
        P = S.P if P is None else P
        if S.ready is None:
            _kill(S.proc)                                  # still starting: it would only read a quit request seconds from now
        else:
            S.ctl[0] += 1; S.ctl[2], S.ctl[3] = 0, 1; S.ctl[0] += 1   # quit: read when the solver next looks, also while it replaces its model
            _left.append(S.proc)
        S.client = S.ctl = S.tgt = S.sew = S.swp = None    # lets go of the shared files
        if keep:
            kept = S.ready is not None and _keep(S, P, undo=True)   # never the positions a solver was only started with
        S.out.close()
        _say(S.node, why or ("Shape kept" if kept else "Simulation ended"), detail, warn=why is not None)
    except hou.ObjectWasDeleted:                           # the node is gone
        _kill(S.proc)
    return kept


@_main
def shape(node, select=True, simulate=True, mode=None):
    """Button Drag Cloth in Viewport: start the solver (if it is not running) and enter the 3D tool for this node in
    the viewer that shows its network.  select=False leaves the selection alone (entered from Garment Sew: its
    parameters stay in view).  simulate=False (button Select/Move in Viewport) enters it as it is: with the
    simulation off, panels are selected and moved with the gizmo.  mode: the tool's mode to start in (garment_pin_state:
    "select_mesh", "pin", "tack", "linetack", "wind", "fit")."""
    hou.session._garment_shape_mode = mode
    if simulate:
        start(node)
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    viewer = ([p for p in viewers if p.pwd() == node.parent()] or viewers)[-1]   # the garment side of the two-view layout
    if select:
        node.setCurrent(True, clear_all_selected=True)
    if viewer.pwd() != node.parent():
        viewer.setPwd(node.parent())
    hou.session._garment_shape_node = node.path()          # the state reads this: a pinned viewer's current node is the display node
    viewer.setCurrentState(STATE)
    return viewer.currentState()


@_main
def report():
    """Rates of the running session, split by whether points were grabbed (for measuring; plan 5.6)."""
    S = session()
    if S is None or S.client is None:
        return "not simulating"
    out = ["%d points, solver ready after %.1f s, generation %d (model replaced %d times: %s s), seams sent %d times" % (
        S.client.n, S.ready, S.gen, len(S.builds), " ".join("%.2f" % b for b in S.builds[-8:]), S.sews)]
    rows = list(S.log)
    for name, sel in (("not dragging", [r for r in rows if r[4] == 0]), ("dragging", [r for r in rows if r[4] > 0])):
        dt = fr = ck = dr = 0.0
        for a, b in zip(sel[:-1], sel[1:]):                # consecutive samples only, so gaps between drags are not counted
            if b[0] - a[0] < 1.0:
                dt += b[0] - a[0]; fr += max(0, b[1] - a[1]); ck += b[2] - a[2]; dr += b[3] - a[3]
        if dt <= 0:
            out.append("%s: no samples" % name); continue
        out.append("%s: %.1f s | solver %.1f frames/s (step median %.1f ms) | cooks %.1f /s | redraws %.1f /s | timer %.0f ticks/s | edge max %.2f | grabbed %d" % (
            name, dt, fr / dt, float(np.median([r[6] for r in sel])) / 1000, ck / dt, dr / dt, len(sel) / dt, max(r[5] for r in sel) / 1000.0, max(r[4] for r in sel)))
    out += ["%8.2f s  %s" % (t - S.t0, what) for t, what in list(S.events)[-14:]]
    lat = np.array(S.client.latency) * 1000
    out.append("control -> geometry: %d samples%s" % (len(lat), "" if not len(lat) else ", median %.0f ms, 90%% %.0f ms, max %.0f ms" % (np.median(lat), np.percentile(lat, 90), lat.max())))
    return "\n".join(out)
