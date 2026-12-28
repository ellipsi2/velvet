"""Reading Marvelous Designer's .zprj / .zpac files (plan 3.1; docs/md_comparison.md rows 269 - 274).

A .zpac (garment) is a zip archive: `<name>.pac` (the garment), `<name>.pos` (the avatar pose it was saved in), the
fabric and seam textures, and `clofiles.json` (where MD took each member from).  A .zprj (project) is a zip of the
scene's files: `<name>.zpac` (the garment, a zip inside the zip), `.osw` (which avatar, garment, props and animation
the scene links), `.xml` (environment: wind, lights, ground), `.smp` / `.cmt` / `.cmp` / `.cpt` / `.zse`, the 3D window
background and json display settings.  With "Meta Data" MD also writes an xml of counts and turntable images.

The .pac (and .osw, the avatar's .dan) is not obfuscated: it is a tree of maps of named, typed values
(research/garment_probes/zz_pac_probe.py, its output zz_pac_probe.out).  A map is
    uint8 n | n x uint8 name length | n x uint8 type | n x uint32 value length | then per entry: name, value
and the types are 1 bool, 4 int32, 5 uint32, 6 float32, 8 / 15 bytes (names ending UTF8: utf-8 text; other qs*: the
same text as ascii), 10 / 11 / 12 float32 x 2 / 3 / 4, 13 float32 3x3, 14 float32 4x4, 20 a list (uint32 count, uint8
item type, count x uint32 lengths, the items), 21 an array (uint32 count, uint8 element type, the elements), 22 a map.
The values are little endian, lengths in millimetres, the 2D window y up.

What is read into velvet (read_garment, then make_chain):
  patterns   listPattern entries with a 2D shape (button heads and other non-2D entries are skipped): the outline in
             the pattern's world 2D space (each point's v2Position through mapShape2D's m3Matrix), each line straight
             (iLineType 0) or a curve through its control points (iLineType 2 / 3: a natural cubic spline in chord
             length, which MD's own mesh points along the line fit within 0.2 - 0.8 mm), the internal lines and shapes
             (listInnerShape: open / closed, holes), the Particle Distance (fEdgeLength), the fabric index; the panel's
             name is its arrangement name when MD gave it one, else its element name
  seams      mapSeamLinePairGroup: each side a run along the outline (uiDepth 1) or an internal shape (uiDepth 2,
             uiShapeIndex) of a pattern (uiSelfIndex) from line uiStartIndex at fRatioStart to line uiEndIndex at
             fRatioEnd, forward or backward (bDirection); both runs are cut at each other's line ends (by length) into
             velvet seams of one edge each side (Range A / B, Reverse)
  3D         each pattern's MD mesh (baRest 2D, baTri) with its 3D positions (baPosition3D): velvet's mesh points take
             the 3D position of the MD triangle they lie in (barycentric), so the garment starts where MD left it
  fabrics    listFabric's mapPhysical in velvet's units by dimension: MD keeps grams, millimetres and seconds, so
             stretch / shear K g/s^2 -> N/m (x 1e-3), bending g mm^2/s^2 -> N m (x 1e-9), density g/mm^2 -> g/m^2
             (x 1e6), thickness mm -> m; the friction as it is.  Not calibrated against MD's drapes (plan 3.3).
Not read: the drape itself as the result (velvet drapes again), the avatar, textures, trims, MD-only settings."""
import io
import json
import math
import os
import struct
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

BOOL, INT, UINT, FLOAT, BYTES8, VEC2, VEC3, VEC4, MAT3, MAT4, BYTES, LIST, ARRAY, MAP = 1, 4, 5, 6, 8, 10, 11, 12, 13, 14, 15, 20, 21, 22
_FMT = {BOOL: "<?", INT: "<i", UINT: "<I", FLOAT: "<f", VEC2: "<2f", VEC3: "<3f", VEC4: "<4f", MAT3: "<9f", MAT4: "<16f"}
_ELEM = {INT: ("<i", 4), UINT: ("<I", 4), FLOAT: ("<f", 4), VEC2: ("<2f", 8), VEC3: ("<3f", 12), VEC4: ("<4f", 16)}
MM = 0.001


class PacError(ValueError):
    pass


# ==== the map format
def entries(data, off=0, end=None):
    """[(name, type, value offset, value length)] of the map at `off`."""
    end = len(data) if end is None else end
    if off >= end:
        return []
    n = data[off]
    p = off + 1
    if p + 6 * n > end:
        raise PacError("map at %d: %d entries do not fit" % (off, n))
    nl = data[p:p + n]; p += n
    ty = data[p:p + n]; p += n
    ln = struct.unpack_from("<%dI" % n, data, p); p += 4 * n
    out = []
    for i in range(n):
        name = data[p:p + nl[i]].decode("latin1"); p += nl[i]
        if p + ln[i] > end:
            raise PacError("map at %d: %r runs past its end" % (off, name))
        out.append((name, ty[i], p, ln[i]))
        p += ln[i]
    return out


def _list_items(data, off, length):
    if length < 4:
        return None, []
    n = struct.unpack_from("<I", data, off)[0]
    if n == 0:
        return None, []
    t = data[off + 4]
    lens = struct.unpack_from("<%dI" % n, data, off + 5)
    p = off + 5 + 4 * n
    out = []
    for l in lens:
        out.append((p, l))
        p += l
    if p != off + length:
        raise PacError("list at %d: items end at %d, not %d" % (off, p, off + length))
    return t, out


def _array(data, off, length):
    """An array value: (element type, list of elements) or raw bytes when the element type is unknown."""
    if length < 4:
        return data[off:off + length]
    n = struct.unpack_from("<I", data, off)[0]
    if n == 0 or length < 5:
        return []
    t = data[off + 4]
    if t in _ELEM:
        fmt, size = _ELEM[t]
        if 5 + n * size == length:
            vals = [struct.unpack_from(fmt, data, off + 5 + k * size) for k in range(n)]
            return [v[0] if len(v) == 1 else v for v in vals]
    return data[off:off + length]


def _leaf(data, name, t, o, l):
    b = data[o:o + l]
    if t in _FMT and struct.calcsize(_FMT[t]) == l:
        v = struct.unpack(_FMT[t], b)
        return v[0] if len(v) == 1 else v
    if t in (BYTES, BYTES8):
        if name.endswith("UTF8"):
            return b.decode("utf-8", "replace")
        return b
    if t == ARRAY:
        return _array(data, o, l)
    return b


def tree(data, off=0, end=None):
    """The whole map at `off` as nested dicts and lists."""
    out = {}
    for name, t, o, l in entries(data, off, end):
        if t == MAP:
            v = tree(data, o, o + l) if l else {}
        elif t == LIST:
            it, items = _list_items(data, o, l)
            v = [tree(data, io, io + il) if (it == MAP and il) else _leaf(data, name, it, io, il) for io, il in items]
        else:
            v = _leaf(data, name, t, o, l)
        out[name] = v
    return out


# ==== the containers
def _image_size(b):
    """(width, height) of PNG / JPEG bytes, or None."""
    if b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) >= 24:
        return struct.unpack(">II", b[16:24])
    if b[:2] == b"\xff\xd8":
        p = 2
        while p + 9 < len(b):
            if b[p] != 0xFF:
                p += 1
                continue
            marker, size = b[p + 1], struct.unpack(">H", b[p + 2:p + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", b[p + 5:p + 9])
                return (w, h)
            p += 2 + size
    return None


def _xml(b):
    try:
        root = ET.fromstring(b)
    except ET.ParseError:
        return None

    def node(e):
        d = {"tag": e.tag, "attrib": dict(e.attrib)}
        kids = [node(k) for k in e]
        if kids:
            d["children"] = kids
        if e.text and e.text.strip():
            d["text"] = e.text.strip()
        return d
    return node(root)


def open_container(path):
    """{"path", "kind": "zprj" | "zpac", "members": [(name, size)], "clofiles": {...}, "xml": {name: tree},
    "json": {name: obj}, "images": {name: (w, h)}, "pac": bytes of the garment, "pac_name", "osw": tree (zprj),
    "zpac": the inner .zpac's container (zprj)}."""
    with zipfile.ZipFile(path) as z:
        return _container(z, path)


def _container(z, path):
    names = z.namelist()
    out = {"path": path, "kind": "zprj" if str(path).lower().endswith(".zprj") else "zpac", "members": [(i.filename, i.file_size) for i in z.infolist()],
           "clofiles": {}, "xml": {}, "json": {}, "images": {}, "pac": None, "pac_name": None, "osw": None, "zpac": None}
    for n in names:
        low = n.lower()
        b = z.read(n)
        if low == "clofiles.json":
            out["clofiles"] = json.loads(b.decode("utf-8", "replace"))
        elif low.endswith(".json"):
            try:
                out["json"][n] = json.loads(b.decode("utf-8", "replace"))
            except ValueError:
                pass
        elif low.endswith(".xml"):
            out["xml"][n] = _xml(b)
        elif low.endswith((".png", ".jpg", ".jpeg")):
            out["images"][n] = _image_size(b)
        elif low.endswith(".pac"):
            out["pac"], out["pac_name"] = b, n
        elif low.endswith(".osw"):
            out["osw"] = tree(b)
        elif low.endswith(".zpac"):
            out["zpac"] = _container(zipfile.ZipFile(io.BytesIO(b)), n)
    if out["pac"] is None and out["zpac"] is not None:
        out["pac"], out["pac_name"] = out["zpac"]["pac"], out["zpac"]["pac_name"]
    return out


# ==== geometry of a pattern
def natural_spline(ctrl, n=None, spacing=None):
    """Points along MD's curve through `ctrl` (K,2): a natural cubic spline in chord length (iLineType 2 / 3).  n
    samples, or one every `spacing` of its length (at least 3)."""
    c = np.asarray(ctrl, dtype=float)
    m = len(c)
    if m < 3:
        t = np.linspace(0, 1, n or 2)[:, None]
        return c[0] * (1 - t) + c[-1] * t
    h = np.maximum(np.linalg.norm(np.diff(c, axis=0), axis=1), 1e-12)
    A = np.zeros((m, m))
    r = np.zeros((m, 2))
    A[0, 0] = A[-1, -1] = 1.0
    for i in range(1, m - 1):
        A[i, i - 1], A[i, i], A[i, i + 1] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        r[i] = 3 * ((c[i + 1] - c[i]) / h[i] - (c[i] - c[i - 1]) / h[i - 1])
    M = np.linalg.solve(A, r)

    def at(s):
        i = min(int(np.searchsorted(np.cumsum(h), s, side="right")), m - 2)
        s0 = s - (np.cumsum(h)[i - 1] if i > 0 else 0.0)
        b = (c[i + 1] - c[i]) / h[i] - h[i] * (2 * M[i] + M[i + 1]) / 3
        d = (M[i + 1] - M[i]) / (3 * h[i])
        return c[i] + b * s0 + M[i] * s0 * s0 + d * s0 ** 3
    total = float(h.sum())
    dense = np.array([at(s) for s in np.linspace(0, total, 64 * (m - 1) + 1)])
    arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))])
    if n is None:
        n = max(3, int(math.ceil(arc[-1] / max(spacing or arc[-1] / 8, 1e-9))) + 1)
    want = np.linspace(0, arc[-1], n)
    return np.stack([np.interp(want, arc, dense[:, k]) for k in range(2)], 1)


def _xf(m3, pts):
    M = np.asarray(m3, dtype=float).reshape(3, 3)
    P = np.asarray(pts, dtype=float).reshape(-1, 2)
    return P @ M[:2, :2] + M[2, :2]


def _shape_lines(shape, M, spacing):
    """Lines of an MD shape (outline or internal) in world 2D mm: [{"a", "b", "kind", "pts" (polyline from point a to
    point b)}], and the corner points."""
    pts = _xf(M, [p["v2Position"] for p in shape.get("listPoint") or []]) if shape.get("listPoint") else np.zeros((0, 2))
    lines = []
    for L in shape.get("listLine") or []:
        a, b = int(L["uiStartPointIndex"]), int(L["uiEndPointIndex"])
        kind = int(L.get("iLineType", 0))
        ctrl = [pts[a]] + (list(_xf(M, [q["v2Position"] for q in L["listPoint"]])) if L.get("listPoint") else []) + [pts[b]]
        poly = natural_spline(ctrl, spacing=spacing) if (kind != 0 and len(ctrl) > 2) else np.array([pts[a], pts[b]])
        lines.append({"a": a, "b": b, "kind": kind, "pts": poly, "mesh": [mp["uiMeshPointIndex"] for mp in L.get("listMeshPoint") or []]})
    return pts, lines


def _area(P):
    P = np.asarray(P)
    return 0.5 * float(np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]))


def _name(p, k, used):
    for cand in ((p.get("mapArrange") or {}).get("qsNameUTF8"), ((p.get("mapFabricShape2D") or {}).get("mapElement") or {}).get("qsNameUTF8"),
                 (p.get("mapElement") or {}).get("qsNameUTF8")):
        if cand and cand not in ("Arrangement Point",):
            base = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in cand)
            break
    else:
        base = "pattern%d" % k
    name, j = base, 2
    while name in used:
        name, j = "%s_%d" % (base, j), j + 1
    used.add(name)
    return name


def read_garment(path_or_container, spacing=8.0):
    """The garment of a .zpac / .zprj (see the module doc).  spacing: mm between the points a curved line is
    sampled at.  -> {"version", "avatar_id", "patterns": [...], "seams": [...], "fabrics": [...], "skipped": [...],
    "container": ...}; a pattern: {"index", "name", "outline" (K,2 mm) corners, "lines": [line], "internals": [{"name",
    "pts", "lines", "closed", "hole"}], "edge_length" (mm), "fabric" (index), "type", "mesh": {"rest" (n,2 mm), "tris"
    (m,3), "P3" (n,3 mm)}}."""
    c = open_container(path_or_container) if isinstance(path_or_container, (str, os.PathLike)) else path_or_container
    if c["pac"] is None:
        raise PacError("%s: no .pac garment in it" % c["path"])
    t = tree(c["pac"])
    pe = t.get("mapPatternEditor") or {}
    plist = (pe.get("mapPatternList") or {}).get("listPattern") or []
    pats, skipped, used = [], [], set()
    for k, p in enumerate(plist):
        sh = p.get("mapShape2D")
        if not sh or not sh.get("listLine"):
            skipped.append({"index": k, "why": "no 2D shape (enPatternType %s)" % p.get("enPatternType")})
            continue
        M = (sh.get("mapTransformer2D") or {}).get("m3Matrix") or (1, 0, 0, 0, 1, 0, 0, 0, 1)
        corners, lines = _shape_lines(sh, M, spacing)
        internals = []
        for s in p.get("listInnerShape") or []:
            Ms = np.asarray((s.get("mapTransformer2D") or {}).get("m3Matrix") or (1, 0, 0, 0, 1, 0, 0, 0, 1), dtype=float).reshape(3, 3) @ np.asarray(M, dtype=float).reshape(3, 3)
            ipts, ilines = _shape_lines(s, Ms.ravel(), spacing)
            closed = bool(ilines) and len(ipts) > 2 and ilines[-1]["b"] == ilines[0]["a"]
            internals.append({"name": s.get("qsInnerShapeNameUTF8") or "", "pts": ipts, "lines": ilines, "closed": closed, "hole": bool(s.get("bHole"))})
        fs = p.get("mapFabricShape2D") or {}
        mesh2 = fs.get("mapMesh2D") or {}
        rest = np.frombuffer(mesh2.get("baRest") or b"", dtype="<f4").reshape(-1, 2).astype(float) if mesh2.get("baRest") else np.zeros((0, 2))
        tris = np.frombuffer(mesh2.get("baTri") or b"", dtype="<u4").reshape(-1, 3).astype(np.int64) if mesh2.get("baTri") else np.zeros((0, 3), np.int64)
        P3 = np.frombuffer(p.get("baPosition3D") or b"", dtype="<f4").reshape(-1, 3).astype(float) if p.get("baPosition3D") else np.zeros((0, 3))
        fab = fs.get("iFabricIndex", sh.get("iFabricIndex", 0))
        pats.append({"index": k, "name": _name(p, k, used), "outline": corners, "lines": lines, "internals": internals,
                     "edge_length": float(p.get("fEdgeLength") or 20.0), "fabric": int(fab if fab is not None and fab >= 0 else 0),
                     "type": int(p.get("enPatternType", 0)), "mesh": {"rest": rest, "tris": tris, "P3": P3},
                     "matrix": tuple(M), "physical": p.get("mapOriginPatternPhysicalProperty") or {}})
    seams = []
    for g in (pe.get("mapSeamLinePairGroup") or {}).get("listSeamLinePairGroup") or []:
        sides = []
        for key in ("listParamLineGroup0", "listParamLineGroup1"):
            runs = []
            for r in g.get(key) or []:
                runs.append({"pattern": int(r["uiSelfIndex"]), "depth": int(r.get("uiDepth", 1)), "shape": int(r.get("uiShapeIndex", -1)),
                             "start": int(r["uiStartIndex"]), "end": int(r["uiEndIndex"]), "t0": float(r["fRatioStart"]), "t1": float(r["fRatioEnd"]),
                             "forward": bool(r["bDirection"])})
            sides.append(runs)
        prop = g.get("mapSeamLinePairProperty") or {}
        seams.append({"name": (g.get("mapElement") or {}).get("qsNameUTF8", ""), "a": sides[0], "b": sides[1], "active": bool(prop.get("bActive", True)),
                      "fold": prop.get("fRestSineAngle", 0.0)})
    fabrics = []
    for f in t.get("listFabric") or []:
        ph = f.get("mapPhysical") or {}
        fabrics.append({"name": f.get("qsFabricNameUTF8") or f.get("qsNameUTF8") or "Fabric", "md": {k: v for k, v in ph.items() if isinstance(v, (int, float))},
                        "velvet": fabric_values(ph)})
    return {"version": t.get("uiVersion"), "avatar_id": (t.get("mapAvatar") or {}).get("qsAvatarIDUTF8"), "patterns": pats, "seams": seams,
            "fabrics": fabrics, "skipped": skipped, "container": c, "pac_size": len(c["pac"])}


def fabric_values(ph):
    """velvet's fabric values (garment_link.FABRIC) of an MD mapPhysical (g, mm, s; module doc), held to Garment Sim's
    parameter ranges."""
    def g(k, d):
        v = ph.get(k)
        return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else d
    v = {"density": g("fDensity", 3e-4) * 1e6, "stretchweft": g("fSuK", 1e5) * 1e-3, "stretchwarp": g("fSvK", 1e5) * 1e-3,
         "shear": g("fHK", 5e3) * 1e-3, "bendweft": g("fBuK", 100.0) * 1e-9, "bendwarp": g("fBvK", 100.0) * 1e-9,
         "fabricfriction": g("fFriction", 0.45), "thickness": g("fThickness", 1.5) * MM,
         "bucklingratio": g("fBucklingStiffnessU", 0.0), "bucklingstiffness": 100.0}
    lim = {"density": (10.0, 1000.0), "stretchweft": (1.0, 1e5), "stretchwarp": (1.0, 1e5), "shear": (0.1, 1e4), "bendweft": (1e-9, 1e-2),
           "bendwarp": (1e-9, 1e-2), "fabricfriction": (0.0, 1.0), "thickness": (0.0001, 0.01), "bucklingratio": (0.0, 1.0)}
    for k, (lo, hi) in lim.items():
        v[k] = float(min(hi, max(lo, v[k])))
    return v


# ==== velvet panels and seams
def _arclen(P):
    return np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])


def to_velvet(g):
    """velvet panels (garment_pattern's stored form, metres) and seams of a read garment.  -> {"panels", "nextid",
    "seams": [(edge a, edge b, reverse, panel a, panel b, range a, range b)], "edge_of": {(pattern, depth, shape,
    line): (edge id, reversed, length m)}, "unsewn": [why]}."""
    import garment_pattern as gp
    panels, nid, edge_of = [], 1, {}
    names = {}
    for p in g["patterns"]:
        loop = []                                          # (x, y, kind, md line or None) around the outline, metres
        for li, L in enumerate(p["lines"]):
            P = L["pts"] * MM
            loop.append((P[0][0], P[0][1], gp.CORNER, li))
            for q in P[1:-1]:
                loop.append((q[0], q[1], gp.CURVE, None))
        rev = _area(np.array([(x, y) for x, y, _, _ in loop])) < 0
        if rev:                                            # counter-clockwise like every velvet panel: the lines run backward
            loop = [loop[0]] + loop[:0:-1]
        pts, corner_line = [], {}
        for i, (x, y, kind, li) in enumerate(loop):
            pts.append([float(x), float(y), kind, nid + i])
        nid += len(loop)
        panel = {"name": p["name"], "pts": pts, "pdist": max(0.0008, min(0.7, p["edge_length"] * MM))}
        n = len(p["lines"])
        for li, L in enumerate(p["lines"]):
            # forward: velvet's edge starts at line li's start corner; reversed: the line runs from its end corner,
            # the start corner of line li + 1
            tag = li if not rev else (li + 1) % n
            k = next(i for i, (_, _, _, l2) in enumerate(loop) if l2 == tag)
            edge_of[(p["index"], 1, -1, li)] = (pts[k][3], rev, float(_arclen(L["pts"] * MM)[-1]))
        internals = []
        for si, s in enumerate(p["internals"]):
            if not s["lines"]:
                continue
            ipts, starts = [], []
            for li, L in enumerate(s["lines"]):
                P = L["pts"] * MM
                starts.append(nid + len(ipts))
                ipts.append([float(P[0][0]), float(P[0][1]), gp.CORNER, nid + len(ipts)])
                for q in P[1:-1]:
                    ipts.append([float(q[0]), float(q[1]), gp.CURVE, nid + len(ipts)])
            if not s["closed"]:
                P = s["lines"][-1]["pts"] * MM
                ipts.append([float(P[-1][0]), float(P[-1][1]), gp.CORNER, nid + len(ipts)])
            for li, L in enumerate(s["lines"]):                # an internal edge is named by the id of its first corner
                edge_of[(p["index"], 2, si, li)] = (starts[li], False, float(_arclen(L["pts"] * MM)[-1]))
            nid += len(ipts)
            internals.append({"sid": nid, "pts": ipts, "closed": bool(s["closed"]), "hole": bool(s["hole"]), "baseline": False,
                              "kind": "polygon" if s["closed"] else "line"})
            nid += 1
        if internals:
            panel["internals"] = internals
        panels.append(panel)
        names[p["index"]] = p["name"]
    seams, unsewn = [], []
    for s in g["seams"]:
        if not s["active"]:
            unsewn.append("%s: inactive" % s["name"])
            continue
        ra, rb = _runs(g, s["a"], edge_of), _runs(g, s["b"], edge_of)
        if ra is None or rb is None:
            unsewn.append("%s: a side on a line velvet has no edge for" % s["name"])
            continue
        for (ea, ta0, ta1, pa), (eb, tb0, tb1, pb) in _pair_runs(ra, rb):
            flip = (ta1 > ta0) != (tb1 > tb0)
            seams.append((ea, eb, int(flip), names[pa], names[pb], (min(ta0, ta1), max(ta0, ta1)), (min(tb0, tb1), max(tb0, tb1))))
    return {"panels": panels, "nextid": nid, "seams": seams, "edge_of": edge_of, "unsewn": unsewn}


def _md_path(g, run):
    """The pieces of an MD run: [(line index, t0, t1)] along the lines of its shape, in the run's direction."""
    pat = next(p for p in g["patterns"] if p["index"] == run["pattern"])
    lines = pat["lines"] if run["depth"] == 1 else pat["internals"][run["shape"]]["lines"]
    n = len(lines)
    s, e, t0, t1, fw = run["start"], run["end"], run["t0"], run["t1"], run["forward"]
    if s == e and ((fw and t1 >= t0) or (not fw and t1 <= t0)):
        return [(s, t0, t1)], lines
    out, k = [], s
    out.append((s, t0, 1.0 if fw else 0.0))
    k = (s + (1 if fw else -1)) % n
    guard = 0
    while k != e and guard < n + 1:
        out.append((k, 0.0, 1.0) if fw else (k, 1.0, 0.0))
        k = (k + (1 if fw else -1)) % n
        guard += 1
    out.append((e, 0.0 if fw else 1.0, t1))
    return out, lines


def _runs(g, side, edge_of):
    """A seam side (one or more MD runs) as velvet pieces [(edge id, t0, t1 on the velvet edge, pattern, length m)]."""
    out = []
    for run in side:
        pieces, lines = _md_path(g, run)
        for li, t0, t1 in pieces:
            key = (run["pattern"], run["depth"], run["shape"] if run["depth"] != 1 else -1, li)
            if key not in edge_of:
                return None
            eid, rev, L = edge_of[key]
            if rev:
                t0, t1 = 1.0 - t0, 1.0 - t1
            if abs(t1 - t0) * L > 1e-6:
                out.append((eid, t0, t1, run["pattern"], abs(t1 - t0) * L))
    return out


def _pair_runs(ra, rb):
    """Both sides cut at the other's piece ends (by fraction of each side's length): [(piece a, piece b)] with
    pieces (edge id, t0, t1, pattern), each on one edge."""
    def cuts(r):
        L = np.array([x[4] for x in r])
        return np.concatenate([[0.0], np.cumsum(L)]) / max(L.sum(), 1e-12)
    ca, cb = cuts(ra), cuts(rb)
    allc = np.unique(np.round(np.concatenate([ca, cb]), 9))

    def piece(r, c, u):
        return min(int(np.searchsorted(c, u, side="right")) - 1, len(r) - 1)

    def t_at(r, c, i, u):
        f = (u - c[i]) / max(c[i + 1] - c[i], 1e-12)
        return float(min(1.0, max(0.0, r[i][1] + (r[i][2] - r[i][1]) * f)))
    out = []
    for u0, u1 in zip(allc[:-1], allc[1:]):
        if u1 - u0 < 1e-6:
            continue
        m = (u0 + u1) / 2
        ia, ib = piece(ra, ca, m), piece(rb, cb, m)
        out.append(((ra[ia][0], t_at(ra, ca, ia, u0), t_at(ra, ca, ia, u1), ra[ia][3]),
                    (rb[ib][0], t_at(rb, cb, ib, u0), t_at(rb, cb, ib, u1), rb[ib][3])))
    return out


def md_mesh_geometry(g):
    """MD's own meshes as one hou.Geometry: points at the 3D positions (metres), point float2 `mdrest` (the 2D rest
    position, metres), prim string `panel`; triangles.  Kept on the import's place node (a Stash)."""
    import hou
    geo = hou.Geometry()
    geo.addAttrib(hou.attribType.Point, "mdrest", (0.0, 0.0))
    geo.addAttrib(hou.attribType.Prim, "panel", "")
    P, R, faces, names = [], [], [], []
    base = 0
    for p in g["patterns"]:
        m = p["mesh"]
        if len(m["P3"]) == 0 or len(m["P3"]) != len(m["rest"]):
            continue
        P.append(m["P3"] * MM); R.append(m["rest"] * MM)
        faces += [tuple(int(base + i) for i in t) for t in m["tris"]]
        names += [p["name"]] * len(m["tris"])
        base += len(m["P3"])
    if not P:
        return geo
    P, R = np.vstack(P), np.vstack(R)
    geo.createPoints([tuple(map(float, x)) for x in P])
    geo.setPointFloatAttribValuesFromString("mdrest", R.astype(np.float32).tobytes(), hou.numericData.Float32)
    geo.createPolygons(faces)
    geo.setPrimStringAttribValues("panel", names)
    return geo


def place(points_q, patch, md):
    """3D positions (metres) of velvet mesh points (pattern positions (N,2), panel names (N,)) on MD's meshes ({panel:
    (rest (n,2), tris (m,3), P3 (n,3))}): each point takes the position of the MD triangle it lies in (the nearest one
    outside).  Points of a panel MD has no mesh for stay None (returned mask False)."""
    import garment_retopo as gr
    out = np.zeros((len(points_q), 3))
    ok = np.zeros(len(points_q), dtype=bool)
    for name in set(patch.tolist()):
        if name not in md:
            continue
        R, T, P3 = md[name]
        idx = np.flatnonzero(patch == name)
        ti, bw = gr.locate(R[T], points_q[idx])
        out[idx] = (P3[T[ti]] * bw[:, :, None]).sum(1)
        ok[idx] = True
    return out, ok


def cook_place(py):
    """Python SOP `zprj_place` (made by make_chain): Garment Mesh's points (input 0: `pattern`, `patch`) moved to
    MD's 3D positions of the MD mesh in input 1 (md_mesh_geometry)."""
    import hou
    geo = py.geometry()
    ins = py.inputs()
    if len(ins) < 2 or ins[1] is None:
        return
    md = ins[1].geometry()
    if md is None or md.findPointAttrib("mdrest") is None or not md.prims():
        return
    R = np.frombuffer(md.pointFloatAttribValuesAsString("mdrest"), dtype=np.float32).reshape(-1, 2).astype(float)
    P3 = np.frombuffer(md.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    T = np.array([[v.point().number() for v in pr.vertices()] for pr in md.prims()], dtype=np.int64)
    pan = np.array(md.primStringAttribValues("panel"))
    meshes = {}
    for name in set(pan.tolist()):
        tri = T[pan == name]
        used = np.unique(tri)
        remap = np.full(len(R), -1); remap[used] = np.arange(len(used))
        meshes[name] = (R[used], remap[tri], P3[used])
    q = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    patch = np.array(geo.pointStringAttribValues("patch"))
    P, ok = place(q, patch, meshes)
    cur = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    cur[ok] = P[ok]
    geo.setPointFloatAttribValuesFromString("P", cur.astype(np.float32).tobytes(), hou.numericData.Float32)
    if not ok.all():
        raise hou.NodeWarning("%d points of panels without an MD mesh keep their flat place" % int((~ok).sum()))


def summary(g):
    """Counts of a read garment (the meta data MD writes beside a project with Meta Data: patterns, points,
    triangles, seams, fabrics, textures)."""
    c = g["container"]
    return {"patterns": len(g["patterns"]), "skipped": len(g["skipped"]), "seams": len(g["seams"]), "fabrics": len(g["fabrics"]),
            "outline_points": int(sum(len(p["outline"]) for p in g["patterns"])), "internals": int(sum(len(p["internals"]) for p in g["patterns"])),
            "mesh_points": int(sum(len(p["mesh"]["rest"]) for p in g["patterns"])), "mesh_triangles": int(sum(len(p["mesh"]["tris"]) for p in g["patterns"])),
            "images": {k: v for k, v in c["images"].items()}, "xml": sorted(c["xml"]), "version": g["version"]}


def make_chain(path, fbx=None, skin="", place3d=True, edge_length=None, spacing=8.0, offset=(0.0, 0.0, 0.0)):
    """MD's .zprj / .zpac (Open) as a velvet chain like Garment Chain's: Garment Pattern (the patterns and internal
    lines), Garment Sew (the seams), Garment Mesh, then in the garment object the panels at MD's 3D places
    (zprj_place over a Stash of MD's meshes; Add: `offset` moves them) and Garment Sim on the avatar (fbx, skin:
    Garment Avatar) or none.  Fabrics: Garment Sim's Fabric List (fabric_values).  edge_length: m for every panel (None:
    each pattern's Particle Distance).  -> the node paths and the read summary."""
    g = read_garment(path, spacing)
    title = os.path.splitext(os.path.basename(str(path)))[0]
    return build_chain(g, title, fbx=fbx, skin=skin, place3d=place3d, edge_length=edge_length, offset=offset)


def build_chain(g, title, fbx=None, skin="", place3d=True, edge_length=None, offset=(0.0, 0.0, 0.0), kind="zprj"):
    """The velvet chain of a read garment (read_garment's form; garment_export.obj_to_garment makes one from an OBJ's
    UV islands): see make_chain."""
    import hou
    import garment_pattern as gp
    import garment_shape as gs
    v = to_velvet(g)
    path = g["container"]["path"]
    safe = "".join(ch if ch.isalnum() else "_" for ch in title) or kind
    if edge_length is not None:
        for p in v["panels"]:
            p["pdist"] = float(edge_length)
    with hou.undos.group("Open %s %s" % (kind, title)):
        root = hou.node("/obj")
        pat = root.createNode("geo", "pattern_" + safe)
        edges = pat.createNode("garment_pattern", "garment_pattern")
        fab_names = []
        for f in g["fabrics"]:
            base = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in f["name"]) or "Fabric"
            nm, j = base, 2
            while nm in fab_names:
                nm, j = "%s_%d" % (base, j), j + 1
            fab_names.append(nm)
        for p, src in zip(v["panels"], g["patterns"]):
            if fab_names:
                p["fabric"] = fab_names[min(src["fabric"], len(fab_names) - 1)]
        gp.store(edges, v["panels"], v["nextid"])
        sew = pat.createNode("garment_sew", "garment_sew"); sew.setInput(0, edges)
        sew.parm("seams").set(0)
        gp.add_seams(sew, v["seams"])
        mesh = pat.createNode("garment_mesh", "garment_mesh"); mesh.setInput(0, sew)
        if edge_length is not None:
            mesh.parm("edgelen").set(float(edge_length))
        mesh.setDisplayFlag(True); mesh.setRenderFlag(True)
        pat.layoutChildren()
        sim = root.createNode("geo", "garment_" + safe)
        om = sim.createNode("object_merge", "from_pattern"); om.parm("objpath1").set(mesh.path())
        stash = sim.createNode("stash", "md_meshes")
        stash.parm("stash").set(md_mesh_geometry(g))
        placed = sim.createNode("python", "zprj_place"); placed.setInput(0, om); placed.setInput(1, stash)
        placed.parm("python").set("import garment_zprj\ngarment_zprj.cook_place(hou.pwd())\n")
        last = placed
        if any(abs(x) > 0 for x in offset):
            mv = sim.createNode("xform", "zprj_offset"); mv.setInput(0, placed); mv.parmTuple("t").set(tuple(offset))
            last = mv
        if not place3d:
            last = om
        body = None
        if fbx:
            body = sim.createNode("garment_avatar", "avatar")
            body.parm("fbx").set(fbx); body.parm("skinparts").set(skin)
        shape = sim.createNode("garment_sim", "sim"); shape.setInput(0, last)
        if body is not None:
            shape.setInput(1, body, 0)
        import garment_link
        for f, nm in zip(g["fabrics"], fab_names):
            if nm == garment_link.DEFAULT_FABRIC:
                for k, val in f["velvet"].items():
                    shape.parm(k).set(val)
            else:
                gs.add_fabric(shape, nm, **f["velvet"])
        out = sim.createNode("null", "OUT"); out.setInput(0, shape)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        info = sim.createNode("null", "zprj_info")
        info.setUserData("velvet_zprj", json.dumps({"path": str(path), "kind": kind, "summary": summary(g), "unsewn": v["unsewn"],
                                                     "fabrics": [{"name": n, "md": f["md"], "velvet": f["velvet"]} for f, n in zip(g["fabrics"], fab_names)]},
                                                    default=float))
        sim.layoutChildren()
        root.layoutChildren((pat, sim))
    return {"pattern": pat.path(), "edges": edges.path(), "sew": sew.path(), "mesh": mesh.path(), "garment": sim.path(), "place": placed.path(),
            "shape": shape.path(), "body": body.path() if body is not None else None, "out": out.path(), "summary": summary(g), "unsewn": v["unsewn"],
            "fabrics": fab_names, "seams": len(v["seams"])}
