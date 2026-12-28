"""3D OBJ trims (MD: 11. Trim, OBJ TRIM; docs/md_comparison.md): rigid objects glued to the garment that hang on it,
weigh it down and collide with it while it is simulated.

Data.  Garment Sim keeps them in its hidden string parameter `objtrims` (json):
  {"nextid": int,
   "styles": [{"name", "source": "box" | "sphere" | "cylinder" | "torus" | "cone" | "file", "file": path (source
               file: OBJ, FBX or any geometry Houdini reads), "units": "mm" | "cm" | "m" (of the file), "size": [x, y, z]
               m (a preset's size; a file's: its size after units, read only), "reduce": percent of the file's
               polygons removed (MD: Polygon Reduction), "color": [r, g, b], "mesh": {"P", "tris"} (a file's mesh in
               metres, as registered), "segments": round presets' divisions}, ...],
   "trims":  [{"oid", "name", "style", "attach": [{"panel", "pos": [u, v] pattern space, "local": [x, y, z] the point of
               the trim held there (trim space), "frame": 3x3 the cloth's frame there in trim space (columns: pattern x,
               front normal, their cross)}, ...] (the first: Glue, more: Tack), "move": [x, y, z] m, "rot": [x, y, z]
               degrees (XYZ), "scale": [x, y, z], "mirror": bool (Paste Symmetrically), "weight": g, "collide": bool,
               "cthick": m (collision thickness), "skinoffset": m (above the cloth), "sfriction", "kfriction",
               "stiffness": 0 - 100 (how rigidly the cloth under it keeps its shape), "status": "active" | "freeze" |
               "inactive", "show": bool}, ...]}
A style's mesh lies in its own space with Y up (out of the cloth's front), its base at y = 0 and centred in X / Z (MD:
an OBJ trim's origin is where it touches the cloth).  "Default Trim" is always there and cannot be deleted or renamed.

Where a trim is.  Trim space is the frame of the cloth where it was glued (X the pattern x turned by the glue angle, Y
the front normal), its origin on the cloth.  Each attachment holds a trim point to a cloth point and the cloth's frame
there; the trim's pose (R, c) on the cloth now is the weighted fit (Kabsch) of those points and frames (pose()), so a
glued trim turns and moves with the cloth under it and a tacked one keeps its attachments' distances.  Its mesh is
world = c + R E(p): E(p) = Rot (scale * p) + move + (0, skinoffset, 0) (transform()).

Simulation (garment_shape._gather -> solver_arrays -> the npz -> garment_link).  Simulation Status (MD 2025.0):
  Active     the trim's weight is added to the mass of the cloth points under it (its footprint around each attachment,
             at least MASS_RADIUS), the footprint keeps its shape as one rigid piece (a spring of Stiffness% x TRIM_K
             per point to its best rigid fit, garment_link trim_fit / trim_pull), and with Collision on the trim (its
             mesh plus Collision Thickness) pushes other cloth away (garment_link trim_contact; the cloth under its own
             base is left to the glue), and spheres covering it keep it out of the body and the ground (trim_body).
  Freeze     the footprint is fixed where it is (kinematic points), the trim stays put; with Collision it still pushes
             other cloth.
  Inactive   no weight, no collision, no stiffening: the trim is drawn on the cloth and has no effect on it.
Garment Sim's second output draws the trims on the simulated cloth every frame (build3d through garment_trim.cook3d)."""
import copy
import json
import math
import os
import zlib

import numpy as np

import hou

DEFAULT = "Default Trim"
SOURCES = ("box", "sphere", "cylinder", "torus", "cone", "file")
STATUS = ("active", "freeze", "inactive")
UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0}
STYLE = {"name": DEFAULT, "source": "box", "file": "", "units": "mm", "size": [0.02, 0.006, 0.02], "reduce": 0.0,
         "color": [0.78, 0.72, 0.5], "mesh": None, "segments": 16}
TRIM = {"name": "", "style": DEFAULT, "attach": [], "move": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
        "mirror": False, "weight": 10.0, "collide": True, "cthick": 0.001, "skinoffset": 0.0005, "sfriction": 0.3, "kfriction": 0.3,
        "stiffness": 100.0, "status": "active", "show": True}
RANGES = {"weight": (0.0, 2000.0), "cthick": (0.0, 0.02), "skinoffset": (0.0, 0.02), "sfriction": (0.0, 2.0), "kfriction": (0.0, 2.0),
          "stiffness": (0.0, 100.0), "reduce": (0.0, 95.0), "segments": (6, 64)}
SCALE_RANGE = (0.01, 100.0)
SIZE_MIN = 0.0005                                       # m: a preset's smallest side
MAX_VERTS = 20000                                       # a registered file's vertices at most (after Polygon Reduction)
MASS_RADIUS = 0.01                                      # m: a trim's footprint on the cloth is at least this wide around an attachment
TACK_RADIUS = 0.006                                     # m: a tack's footprint
TRIM_K = 1.0e4                                          # N/m a footprint point at Stiffness 100 (as a seam's spring)
SPHERES = 48                                            # collision spheres a trim at most
STATUS_COLOR = {"freeze": (0.35, 0.6, 1.0), "inactive": (0.55, 0.55, 0.55)}   # Active: the style's colour


# ==== json on the node
def load(node):
    """The node's OBJ trims: {"nextid", "styles", "trims"} with every style and trim completed (the default style first)."""
    raw = {}
    parm = node.parm("objtrims") if node is not None else None
    if parm is not None and parm.eval():
        try:
            raw = json.loads(parm.eval())
        except ValueError:
            raw = {}
    styles = [dict(copy.deepcopy(STYLE), **s) for s in raw.get("styles", []) if s.get("name")]
    if not any(s["name"] == DEFAULT for s in styles):
        styles.insert(0, copy.deepcopy(STYLE))
    trims = [dict(copy.deepcopy(TRIM), **t) for t in raw.get("trims", []) if "oid" in t]
    nextid = max([int(raw.get("nextid", 1))] + [t["oid"] + 1 for t in trims])
    return {"nextid": nextid, "styles": styles, "trims": trims}


def store(node, data, label=None):
    """Write the trims to the node (one undo step when labelled)."""
    text = json.dumps(data, separators=(",", ":"))
    if label:
        with hou.undos.group("Garment Sim: " + label):
            node.parm("objtrims").set(text)
    else:
        node.parm("objtrims").set(text)


def edit(node, label, fn):
    """fn(data) on the node's trims, stored as one undo step.  -> fn's result."""
    data = load(node)
    out = fn(data)
    store(node, data, label)
    return out


def key(node):
    """What of the trims the solver sees (a change makes garment_shape send a new generation)."""
    parm = node.parm("objtrims") if node is not None else None
    return zlib.crc32(parm.eval().encode("utf-8")) if parm is not None else 0


# ==== styles (MD: Trim Style Window, Register OBJ / FBX as trim)
def style_of(data, name):
    return next((s for s in data["styles"] if s["name"] == name), None) or next(s for s in data["styles"] if s["name"] == DEFAULT)


def _fresh(data, base="Trim"):
    names = {s["name"] for s in data["styles"]}
    k = 1
    while "%s %d" % (base, k) in names:
        k += 1
    return "%s %d" % (base, k)


def _clean_style(s):
    if s["source"] not in SOURCES:
        raise ValueError("source %s: one of %s" % (s["source"], ", ".join(SOURCES)))
    if s["units"] not in UNITS:
        raise ValueError("units %s: mm, cm or m" % s["units"])
    s["size"] = [max(float(v), SIZE_MIN) for v in s["size"]]
    for k in ("reduce", "segments"):
        lo, hi = RANGES[k]
        s[k] = min(max(s[k], lo), hi)
    s["segments"] = int(s["segments"])
    s["color"] = [min(max(float(c), 0.0), 1.0) for c in s["color"]]
    return s


def add_style(data, name=None, **values):
    """Create Additional Style (Trim 1, 2, ...).  -> the style."""
    name = name or _fresh(data)
    if any(s["name"] == name for s in data["styles"]):
        raise ValueError("a trim style called %s exists" % name)
    s = _clean_style(dict(copy.deepcopy(STYLE), name=name, **values))
    data["styles"].append(s)
    return s


def copy_style(data, name):
    src = style_of(data, name)
    new = copy.deepcopy(src)
    new["name"] = _fresh(data, src["name"] + " Copy")
    data["styles"].append(new)
    return new


def rename_style(data, old, new):
    if old == DEFAULT:
        raise ValueError("%s cannot be renamed" % DEFAULT)
    if not new or any(s["name"] == new for s in data["styles"]):
        raise ValueError("%s is taken (or empty)" % new)
    s = next((s for s in data["styles"] if s["name"] == old), None)
    if s is None:
        raise ValueError("no trim style %s" % old)
    s["name"] = new
    for t in data["trims"]:
        if t["style"] == old:
            t["style"] = new
    return s


def reset_style(data, name):
    """Reset: the style's values back to the defaults (a registered file stays its shape); its name stays."""
    s = style_of(data, name)
    keep = {k: s[k] for k in ("name", "source", "file", "units", "mesh", "size")} if s["source"] == "file" else {"name": s["name"]}
    s.clear()
    s.update(copy.deepcopy(STYLE), **keep)
    return s


def users(data, name):
    return [t["oid"] for t in data["trims"] if t["style"] == name]


def delete_style(data, name):
    """Delete a style: its trims go back to Default Trim (Default Trim cannot be deleted).  -> the trims moved."""
    if name == DEFAULT:
        raise ValueError("%s cannot be deleted" % DEFAULT)
    if not any(s["name"] == name for s in data["styles"]):
        raise ValueError("no trim style %s" % name)
    data["styles"] = [s for s in data["styles"] if s["name"] != name]
    moved = users(data, name)
    for t in data["trims"]:
        if t["style"] == name:
            t["style"] = DEFAULT
    return moved


def delete_unused_styles(data):
    used = {t["style"] for t in data["trims"]}
    gone = [s["name"] for s in data["styles"] if s["name"] != DEFAULT and s["name"] not in used]
    data["styles"] = [s for s in data["styles"] if s["name"] not in gone]
    return gone


def set_style(data, name, **values):
    s = style_of(data, name)
    if s["name"] != name:
        raise ValueError("no trim style %s" % name)
    for k, v in values.items():
        if k not in STYLE or k == "name":
            raise ValueError("a trim style has no %s" % k)
        if k == "size" and s["source"] == "file":
            raise ValueError("a registered file's size is its mesh's: scale the trims instead")
        s[k] = v
    return _clean_style(s)


def apply_style(data, name, oids):
    """Assign the style to trims.  -> how many."""
    if not any(s["name"] == name for s in data["styles"]):
        raise ValueError("no trim style %s" % name)
    n = 0
    for t in data["trims"]:
        if t["oid"] in set(oids):
            t["style"] = name
            n += 1
    return n


def read_mesh(path, units="mm", reduce=0.0):
    """(points (N,3) m, triangles (T,3)) of a geometry file (OBJ, FBX, bgeo, ...; polygons triangulated, Polygon
    Reduction applied), placed as a trim: base at y = 0, centred in X / Z."""
    if not os.path.isfile(path):
        raise ValueError("no file %s" % path)
    g = hou.Geometry()
    try:
        g.loadFromFile(path)
    except hou.OperationFailed:
        g = None
    if g is None or not g.prims():
        if os.path.splitext(path)[1].lower() != ".obj":
            raise ValueError("Houdini cannot read %s" % path)
        import garment_trim
        P, T = garment_trim.read_obj(path)
    else:
        verb = hou.sopNodeTypeCategory().nodeVerb("divide")
        out = hou.Geometry()
        verb.execute(out, [g])
        g = out
        if reduce > 0:
            red = hou.sopNodeTypeCategory().nodeVerb("polyreduce::2.0")
            red.setParms({"percentage": 100.0 - float(reduce)})
            out = hou.Geometry()
            red.execute(out, [g])
            g = out
        P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
        T = np.array([[v.point().number() for v in pr.vertices()] for pr in g.prims() if len(pr.vertices()) == 3], dtype=np.int64).reshape(-1, 3)
    if not len(P) or not len(T):
        raise ValueError("%s has no faces" % path)
    if len(P) > MAX_VERTS:
        raise ValueError("%s has %d vertices: a trim has at most %d (use Polygon Reduction)" % (os.path.basename(path), len(P), MAX_VERTS))
    P = P * UNITS[units]
    lo, hi = P.min(axis=0), P.max(axis=0)
    P = P - np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
    return P, T


def register_file(data, name, path, units="mm", reduce=0.0):
    """Register an OBJ / FBX (or any geometry file) as a trim style (MD: Trim Style Window, .obj / .fbx): the style
    `name` (made when missing) takes the file's mesh.  -> the style."""
    P, T = read_mesh(path, units, reduce)
    s = next((s for s in data["styles"] if s["name"] == name), None) or add_style(data, name)
    s.update(source="file", file=path.replace("\\", "/"), units=units, reduce=float(reduce),
             mesh={"P": np.round(P, 7).tolist(), "tris": T.tolist()}, size=(P.max(axis=0) - P.min(axis=0)).round(7).tolist())
    return _clean_style(s)


def _ring(n, rx, rz, y):
    a = np.linspace(0.0, 2 * math.pi, n, endpoint=False)
    return np.c_[rx * np.cos(a), np.full(n, y), rz * np.sin(a)]


def style_mesh(style):
    """(points (K,3) m, triangles (T,3)) of a style in its own space (base at y = 0, centred in X / Z)."""
    if style["source"] == "file" and style.get("mesh"):
        return np.asarray(style["mesh"]["P"], dtype=float), np.asarray(style["mesh"]["tris"], dtype=np.int64)
    sx, sy, sz = style["size"]
    n = int(style.get("segments", 16))
    src = style["source"] if style["source"] != "file" else "box"
    if src == "box":
        P = np.array([[x, y, z] for y in (0.0, sy) for z in (-sz / 2, sz / 2) for x in (-sx / 2, sx / 2)])
        T = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6],
                      [1, 3, 5], [3, 7, 5]])
        return P, T
    if src in ("sphere", "torus"):
        rows = max(n // 2, 4)
        P, T = [], []
        for i in range(rows + 1):
            v = math.pi * i / rows if src == "sphere" else 2 * math.pi * i / rows
            for j in range(n):
                u = 2 * math.pi * j / n
                if src == "sphere":
                    P.append((sx / 2 * math.sin(v) * math.cos(u), sy / 2 * (1 - math.cos(v)), sz / 2 * math.sin(v) * math.sin(u)))
                else:
                    r = sy / 2                                  # tube radius; the ring fills sx x sz
                    R = max(sx / 2 - r, r * 0.2)
                    P.append(((R + r * math.cos(v)) * math.cos(u) * (sx / 2) / (R + r), r + r * math.sin(v),
                              (R + r * math.cos(v)) * math.sin(u) * (sz / 2) / (R + r)))
        for i in range(rows):
            for j in range(n):
                a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + j, (i + 1) * n + (j + 1) % n
                T += [(a, c, b), (b, c, d)]
        return np.array(P, dtype=float), np.array(T, dtype=np.int64)
    # cylinder, cone: a ring at the base, one at the top (a point for the cone), two caps
    bottom = _ring(n, sx / 2, sz / 2, 0.0)
    top = _ring(n, sx / 2, sz / 2, sy) if src == "cylinder" else np.array([[0.0, sy, 0.0]])
    P = np.vstack([bottom, top, [[0.0, 0.0, 0.0], [0.0, sy, 0.0]]])
    cb, ct = len(P) - 2, len(P) - 1
    T = []
    for j in range(n):
        k = (j + 1) % n
        T.append((cb, j, k))
        if src == "cylinder":
            T += [(j, n + j, k), (k, n + j, n + k), (ct, n + k, n + j)]
        else:
            T.append((j, n, k))
    return P, np.array(T, dtype=np.int64)


# ==== rotations
def euler(rot):
    """3x3 of XYZ Euler angles in degrees (x first)."""
    x, y, z = (math.radians(float(a)) for a in rot)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def to_euler(R):
    """XYZ Euler angles (degrees) of a rotation (euler's inverse)."""
    sy = -R[2, 0]
    if abs(sy) < 0.999999:
        y = math.asin(sy)
        x = math.atan2(R[2, 1], R[2, 2])
        z = math.atan2(R[1, 0], R[0, 0])
    else:
        y = math.copysign(math.pi / 2, sy)
        x = math.atan2(-R[1, 2], R[1, 1])
        z = 0.0
    return [round(math.degrees(a), 6) for a in (x, y, z)]


def local_mesh(data, t):
    """(points (K,3), triangles) of a trim in trim space: E(p) of its style's mesh (scale, mirror, Rot, move, Skin
    Offset)."""
    P, T = style_mesh(style_of(data, t["style"]))
    S = np.asarray(t["scale"], dtype=float) * (np.array([-1.0, 1.0, 1.0]) if t.get("mirror") else 1.0)
    P = (P * S) @ euler(t["rot"]).T + np.asarray(t["move"], dtype=float) + np.array([0.0, float(t["skinoffset"]), 0.0])
    if t.get("mirror"):
        T = T[:, [0, 2, 1]]                                 # mirrored: faces kept facing out
    return P, T


def size_of(data, t):
    """The trim's size along its own axes (m): its style's mesh box times its scale."""
    P, _ = style_mesh(style_of(data, t["style"]))
    return (P.max(axis=0) - P.min(axis=0)) * np.abs(np.asarray(t["scale"], dtype=float))


# ==== the cloth (Garment Sim's output 0)
def cloth(geo):
    """{"P", "uv", "patch", "tris", "N", "flipped"} of Garment Sim's garment (N: unit front normals)."""
    import garment_trim
    P, uv, patch, tris = garment_trim.mesh_arrays(geo)
    flipped = []
    if geo.findPrimAttrib("flipnormal") is not None and geo.findPrimAttrib("panel") is not None:
        fl = np.array(geo.primIntAttribValues("flipnormal"))
        if fl.any():
            flipped = sorted(set(np.array(geo.primStringAttribValues("panel"))[fl > 0].tolist()))
    N = garment_trim.front_normals(P, uv, tris, patch, flipped)
    return {"P": P, "uv": uv, "patch": patch, "tris": tris, "N": N, "flipped": flipped}


_BIND = {}


def _bind(cl, panel, q):
    import garment_trim
    k = (len(cl["uv"]), zlib.crc32(np.ascontiguousarray(cl["uv"], dtype=np.float32).tobytes()), panel, round(float(q[0]), 7), round(float(q[1]), 7))
    if k not in _BIND:
        if len(_BIND) > 4096:
            _BIND.clear()
        hit = garment_trim.bind(cl["uv"], cl["tris"], cl["patch"], panel, np.asarray(q, dtype=float)[None])
        _BIND[k] = None if hit is None else (int(hit[0][0]), hit[1][0])
    return _BIND[k]


def frame_at(cl, panel, q, angle=0.0):
    """(point (3,), frame 3x3: columns the pattern direction `angle` (degrees), the front normal, their cross) of the
    cloth at pattern position q of the panel, or None."""
    import garment_trim
    hit = _bind(cl, panel, q)
    if hit is None:
        return None
    t, W = hit
    tri = cl["tris"][t]
    X = W @ cl["P"][tri]
    n = W @ cl["N"][tri]
    n = n / max(np.linalg.norm(n), 1e-12)
    x = garment_trim._tangent(cl["P"], cl["uv"], tri, angle)
    x = x - n * float(x @ n)
    if np.linalg.norm(x) < 1e-12:
        x = np.cross(n, [0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.cross(n, [1.0, 0.0, 0.0])
    x = x / np.linalg.norm(x)
    return X, np.c_[x, n, np.cross(x, n)]


def pose(t, cl, size=None):
    """(R, c) of a trim on the cloth now: the fit of its attachments (their points and frames; the frames weigh as
    points (size / 2) away), or None when no attachment is on the cloth."""
    L, X, F, M = [], [], [], []
    for a in t["attach"]:
        f = frame_at(cl, a["panel"], a["pos"])
        if f is None:
            continue
        L.append(a["local"]); X.append(f[0]); F.append(a["frame"]); M.append(f[1])
    if not L:
        return None
    L, X, F, M = (np.asarray(v, dtype=float) for v in (L, X, F, M))
    w = (float(size) / 2.0) ** 2 if size else 1e-4
    lb, xb = L.mean(axis=0), X.mean(axis=0)
    H = (L - lb).T @ (X - xb) + w * sum(F[k] @ M[k].T for k in range(len(F)))
    U, _, Vt = np.linalg.svd(H)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    R = Vt.T @ D @ U.T
    return R, xb - R @ lb


def world_mesh(data, t, cl):
    """(points (K,3), triangles, R, c) of a trim on the cloth now, or None."""
    sz = float(size_of(data, t).max())
    pc = pose(t, cl, sz)
    if pc is None:
        return None
    R, c = pc
    P, T = local_mesh(data, t)
    return c + P @ R.T, T, R, c


# ==== trims
def find(data, oid):
    return next((t for t in data["trims"] if t["oid"] == oid), None)


def _take(data):
    v = data["nextid"]
    data["nextid"] += 1
    return v


def _clean(t):
    for k, (lo, hi) in RANGES.items():
        if k in t:
            t[k] = min(max(float(t[k]), lo), hi)
    if t["status"] not in STATUS:
        raise ValueError("status %s: one of %s" % (t["status"], ", ".join(STATUS)))
    t["scale"] = [min(max(abs(float(v)), SCALE_RANGE[0]), SCALE_RANGE[1]) for v in t["scale"]]
    t["move"] = [float(v) for v in t["move"]]
    t["rot"] = [float(v) for v in t["rot"]]
    t["collide"], t["mirror"], t["show"] = bool(t["collide"]), bool(t["mirror"]), bool(t["show"])
    return t


def glue(data, cl, panel, q, angle=0.0, **props):
    """Glue OBJ Trim (MD): a trim of the current style glued to the cloth at pattern position q of the panel, turned
    by `angle` (degrees, in the cloth's plane from pattern x).  -> the trim."""
    f = frame_at(cl, panel, q, angle)
    if f is None:
        raise ValueError("No cloth there|%s has no cloth at (%.1f, %.1f) mm" % (panel, q[0] * 1000, q[1] * 1000))
    X, M = f
    f0 = frame_at(cl, panel, q)
    t = dict(copy.deepcopy(TRIM), **{k: copy.deepcopy(v) for k, v in props.items() if v is not None})
    if not any(s["name"] == t["style"] for s in data["styles"]):
        raise ValueError("no trim style %s" % t["style"])
    t["oid"] = _take(data)
    t["name"] = t["name"] or "OBJ Trim %d" % t["oid"]
    t["attach"] = [{"panel": panel, "pos": [float(q[0]), float(q[1])], "local": [0.0, 0.0, 0.0], "frame": (M.T @ f0[1]).round(9).tolist()}]
    data["trims"].append(_clean(t))
    return t


def tack(data, cl, oid, point, panel, q):
    """Tack (MD: a trim held at more points): the trim's point `point` (world, on or near the trim now) held to the
    cloth at pattern position q of the panel.  -> the attachment."""
    t = find(data, oid)
    if t is None:
        raise ValueError("no OBJ trim %s" % oid)
    pc = pose(t, cl, float(size_of(data, t).max()))
    f = frame_at(cl, panel, q)
    if pc is None or f is None:
        raise ValueError("No cloth there|the trim or the place is not on the cloth")
    R, c = pc
    a = {"panel": panel, "pos": [float(q[0]), float(q[1])], "local": (R.T @ (np.asarray(point, dtype=float) - c)).round(9).tolist(),
         "frame": (R.T @ f[1]).round(9).tolist()}
    t["attach"].append(a)
    return a


def untack(data, oid):
    """Detach the tacks of a trim (its glue stays).  -> how many."""
    t = find(data, oid)
    n = len(t["attach"]) - 1
    del t["attach"][1:]
    return n


def delete(data, oids):
    before = len(data["trims"])
    data["trims"] = [t for t in data["trims"] if t["oid"] not in set(oids)]
    return before - len(data["trims"])


def set_props(data, oids, **values):
    """OBJ Trim Properties: name, weight (g), collision, collision thickness, skin offset, friction, stiffness,
    status, show, style, scale, move, rot (degrees).  -> how many changed."""
    n = 0
    for t in data["trims"]:
        if t["oid"] in set(oids):
            for k, v in values.items():
                if k not in TRIM or k in ("attach",):
                    raise ValueError("an OBJ trim has no %s" % k)
                if k == "style" and not any(s["name"] == v for s in data["styles"]):
                    raise ValueError("no trim style %s" % v)
                t[k] = copy.deepcopy(v)
            _clean(t)
            n += 1
    return n


def set_size(data, oid, size, keep_ratio=False, axis=None):
    """The trim's size along its axes (m, MD: the Transform numbers).  keep_ratio with an axis (0 - 2): the other two
    scale as much as that one.  -> the new scale."""
    t = find(data, oid)
    base = size_of(data, dict(t, scale=[1.0, 1.0, 1.0]))
    size = np.asarray(size, dtype=float)
    sc = np.asarray(t["scale"], dtype=float)
    if keep_ratio and axis is not None:
        f = size[axis] / max(base[axis] * sc[axis], 1e-12)
        sc = sc * f
    else:
        sc = size / np.maximum(base, 1e-12)
    t["scale"] = sc.tolist()
    _clean(t)
    return t["scale"]


def transform(data, oid, cl, R_d=None, t_d=None, pivot=None, factors=None):
    """Transform OBJ Trim (gizmo): a world move t_d, a world turn R_d about the world pivot, or a scale along the
    trim's own axes by factors (3,).  -> the trim."""
    t = find(data, oid)
    pc = pose(t, cl, float(size_of(data, t).max()))
    if pc is None:
        raise ValueError("the trim is not on the cloth")
    R, c = pc
    o = np.array([0.0, float(t["skinoffset"]), 0.0])
    move = np.asarray(t["move"], dtype=float)
    Rot = euler(t["rot"])
    if factors is not None:
        t["scale"] = (np.asarray(t["scale"], dtype=float) * np.asarray(factors, dtype=float)).tolist()
    if R_d is not None:
        pl = R.T @ (np.asarray(pivot, dtype=float) - c)
        Q = R.T @ np.asarray(R_d, dtype=float) @ R
        Rot = Q @ Rot
        move = pl + Q @ (move + o - pl) - o
        t["rot"] = to_euler(Rot)
    if t_d is not None:
        move = move + R.T @ np.asarray(t_d, dtype=float)
    t["move"] = move.tolist()
    return _clean(t)


def reset_transform(data, oids):
    """Reset (MD's right mouse button menu): the trims' move, turn and scale back to none."""
    n = 0
    for t in data["trims"]:
        if t["oid"] in set(oids):
            t["move"], t["rot"], t["scale"] = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
            n += 1
    return n


def copy_trims(data, oids):
    got = [copy.deepcopy(t) for t in data["trims"] if t["oid"] in set(oids)]
    if not got:
        raise ValueError("nothing to copy")
    return got


def paste(data, cl, clip, panel, q):
    """Paste: the copied trims glued at pattern position q of the panel (the first there, the others at their
    offsets from it in its pattern space, each turned as the copied one).  -> the new trims."""
    out = []
    base = clip[0]["attach"][0]["pos"] if clip[0]["attach"] else [0.0, 0.0]
    for t in clip:
        a = t["attach"][0] if t["attach"] else {"pos": base}
        at = (q[0] + a["pos"][0] - base[0], q[1] + a["pos"][1] - base[1])
        props = {k: copy.deepcopy(v) for k, v in t.items() if k not in ("oid", "attach", "name")}
        try:
            out.append(glue(data, cl, panel, at, **props))
        except ValueError:
            continue
    return out


def paste_symmetric(data, cl, clip, panels):
    """Paste Symmetrically: each copied trim glued at the mirrored place on its panel's symmetric partner (Linked
    Editing, or the panel named for the other side: garment_trim.sym_map), mirrored.  -> the new trims."""
    import garment_trim
    out = []
    for t in clip:
        if not t["attach"]:
            continue
        a = t["attach"][0]
        m = garment_trim.sym_map(panels, a["panel"])
        if m is None:
            raise ValueError("No symmetric pattern|%s has no symmetric pattern (Linked Editing, or a name with _l / _r)" % a["panel"])
        other, T = m
        import garment_pattern as gp
        q = gp.apply(T, a["pos"])
        props = {k: copy.deepcopy(v) for k, v in t.items() if k not in ("oid", "attach", "name")}
        props["mirror"] = not t.get("mirror")
        rot = list(props["rot"])
        props["rot"] = [rot[0], -rot[1], -rot[2]]           # mirrored in the trim's X: turns about Y and Z the other way
        props["move"] = [-props["move"][0], props["move"][1], props["move"][2]]
        out.append(glue(data, cl, other["name"], q, **props))
    return out


# ==== picking (ray against the trims' meshes)
def ray_hits(P, T, origin, direction):
    """Distances along the ray to the triangles it hits (Möller-Trumbore); inf where it misses."""
    o, d = np.asarray(origin, dtype=float), np.asarray(direction, dtype=float)
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    e1, e2 = B - A, C - A
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-14
    f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
    s = o - A
    u = f * (s * h).sum(1)
    qv = np.cross(s, e1)
    v = f * (qv @ d)
    tt = f * (e2 * qv).sum(1)
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (tt > 0)
    return np.where(hit, tt, np.inf)


def trim_at(data, cl, origin, direction, shown_only=True):
    """(oid, hit point) of the trim the ray meets first, or None."""
    best = None
    for t in data["trims"]:
        if shown_only and not t.get("show", True):
            continue
        wm = world_mesh(data, t, cl)
        if wm is None:
            continue
        d = ray_hits(wm[0], wm[1], origin, direction)
        k = int(np.argmin(d))
        if np.isfinite(d[k]) and (best is None or d[k] < best[0]):
            best = (float(d[k]), t["oid"])
    if best is None:
        return None
    return best[1], np.asarray(origin, dtype=float) + best[0] * np.asarray(direction, dtype=float)


# ==== the solver's part (garment_shape._gather)
def _spheres(P, T, cell=None):
    """Spheres (S, 4: centre, radius) covering a mesh: its surface sampled, the samples grouped in cells."""
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    area = np.linalg.norm(np.cross(B - A, C - A), axis=1) / 2
    ext = float((P.max(axis=0) - P.min(axis=0)).max())
    cell = cell or max(ext / 4.0, 0.002)
    rng = np.random.default_rng(7)
    k = min(2000, max(200, len(T) * 3))
    pick = rng.choice(len(T), size=k, p=area / area.sum()) if area.sum() > 0 else rng.integers(0, len(T), k)
    r1, r2 = rng.random(k), rng.random(k)
    s = np.sqrt(r1)
    S = A[pick] * (1 - s)[:, None] + B[pick] * (s * (1 - r2))[:, None] + C[pick] * (s * r2)[:, None]
    S = np.vstack([S, P])
    while True:
        key_ = np.floor((S - S.min(axis=0)) / cell).astype(np.int64)
        _, inv = np.unique(key_, axis=0, return_inverse=True)
        inv = inv.reshape(-1)
        if inv.max() + 1 <= SPHERES:
            break
        cell *= 1.25
    out = []
    for g in range(inv.max() + 1):
        m = S[inv == g]
        c = m.mean(axis=0)
        out.append([*c, float(np.linalg.norm(m - c, axis=1).max())])
    return np.array(out, dtype=np.float32).reshape(-1, 4)


def solver_arrays(node, P, uv, tris, patch, N=None):
    """The solver's part of the OBJ trims (garment_link: trim_fit, trim_pull, trim_contact, trim_body): {
    "trim_points" (Q,) the cloth points of each trim's footprint, concatenated, "trim_rest" (Q,3) where they are in
    trim space, "trim_ranges" (C,2) each trim's [start, end) in them, "trim_params" (C,8) [k a point (N/m), status (0
    active, 1 freeze), collide, collision thickness, static friction, kinetic friction, 0, 0], "trim_spheres" (S,4)
    centre (trim space) and radius, "trim_sphere_cluster" (S,), "trim_mesh_points" (V,3) / "trim_mesh_tris" (F,3) the
    colliding trims' meshes in trim space (faces outward, indices local to each), "trim_mesh_ranges" (C,4) each trim's
    [v0, v1, f0, f1] in them (empty: no collision), "trim_point_cluster" (N,) the trim each cloth point lies under (its
    footprint and the cloth under its base: not collided with that trim; -1 none), "point_fixed" (F,) the Freeze trims' points,
    "point_mass_add" (N,) kg the Active trims' weight}.  {} without trims that act (all Inactive or none)."""
    data = load(node)
    act = [t for t in data["trims"] if t["status"] != "inactive" and t["attach"]]
    if not act:
        return {}
    import garment_trim
    P, uv = np.asarray(P, dtype=float), np.asarray(uv, dtype=float)[:, :2]
    tris, patch = np.asarray(tris, dtype=np.int64), np.asarray(patch)
    if N is None:
        N = garment_trim.front_normals(P, uv, tris, patch)
    cl = {"P": P, "uv": uv, "patch": patch, "tris": tris, "N": N}
    madd = np.zeros(len(P))
    pts, rest, ranges, params, sph, sphc, fixed = [], [], [], [], [], [], []
    mP, mT, mr = [], [], []                              # the colliding trims' meshes (trim space, outward faces)
    under = np.full(len(P), -1, dtype=np.int32)          # the cloth under each trim: its own, not collided with
    for t in act:
        sz = size_of(data, t)
        pc = pose(t, cl, float(sz.max()))
        if pc is None:
            continue
        R, c = pc
        Pm, Tm = local_mesh(data, t)
        foot = set()
        for k, a in enumerate(t["attach"]):
            sel = np.flatnonzero(patch == a["panel"])
            if not len(sel):
                continue
            r = max(0.5 * float(min(sz[0], sz[2])), MASS_RADIUS) if k == 0 else TACK_RADIUS
            d = np.linalg.norm(uv[sel] - np.asarray(a["pos"], dtype=float), axis=1)
            near = sel[d < r]
            if len(near) < 3:
                hit = _bind(cl, a["panel"], a["pos"])
                near = np.r_[near, tris[hit[0]]] if hit is not None else near
            foot.update(int(i) for i in near)
        foot = np.array(sorted(foot), dtype=np.int64)
        if not len(foot):
            continue
        if t["status"] == "freeze":
            fixed.extend(foot.tolist())
        else:
            madd[foot] += float(t["weight"]) / 1000.0 / len(foot)
        start = len(pts)
        pts.extend(foot.tolist())
        rest.extend(((P[foot] - c) @ R).tolist())
        ranges.append([start, len(pts)])
        k_pt = float(t["stiffness"]) / 100.0 * TRIM_K
        params.append([k_pt, 1.0 if t["status"] == "freeze" else 0.0, 1.0 if t["collide"] else 0.0, float(t["cthick"]),
                       float(t["sfriction"]), float(t["kfriction"]), 0.0, 0.0])
        cl_id = len(ranges) - 1
        under[foot] = cl_id
        Lc = (P - c) @ R                                  # the cloth in trim space: what lies under the trim's base
        lo, hi = Pm.min(axis=0), Pm.max(axis=0)
        pad = float(t["cthick"]) + 0.002
        below = (np.abs(Lc[:, 1]) < float(t["skinoffset"]) + pad) & (Lc[:, 0] > lo[0] - pad) & (Lc[:, 0] < hi[0] + pad) \
            & (Lc[:, 2] > lo[2] - pad) & (Lc[:, 2] < hi[2] + pad) & np.isin(patch, [a["panel"] for a in t["attach"]]) & (under < 0)
        under[below] = cl_id
        if t["collide"]:
            s = _spheres(Pm, Tm)
            sph.extend(s.tolist())
            sphc.extend([cl_id] * len(s))
            A, B, C = Pm[Tm[:, 0]], Pm[Tm[:, 1]], Pm[Tm[:, 2]]
            Tm = Tm if (np.cross(B - A, C - A) * A).sum() >= 0 else Tm[:, [0, 2, 1]]   # outward (positive volume)
            v0 = sum(len(x) for x in mP)
            mr.append([v0, v0 + len(Pm), sum(len(x) for x in mT), sum(len(x) for x in mT) + len(Tm)])
            mP.append(Pm); mT.append(Tm)
        else:
            mr.append([0, 0, 0, 0])
    if not ranges:
        return {}
    return {"trim_points": np.array(pts, dtype=np.int32), "trim_rest": np.array(rest, dtype=np.float32).reshape(-1, 3),
            "trim_ranges": np.array(ranges, dtype=np.int32).reshape(-1, 2), "trim_params": np.array(params, dtype=np.float32).reshape(-1, 8),
            "trim_spheres": np.array(sph, dtype=np.float32).reshape(-1, 4), "trim_sphere_cluster": np.array(sphc, dtype=np.int32),
            "point_fixed": np.array(sorted(set(fixed)), dtype=np.int32), "point_mass_add": madd.astype(np.float32),
            "trim_mesh_points": (np.vstack(mP) if mP else np.zeros((0, 3))).astype(np.float32), "trim_mesh_tris": (np.vstack(mT) if mT else np.zeros((0, 3))).astype(np.int32),
            "trim_mesh_ranges": np.array(mr, dtype=np.int32).reshape(-1, 4), "trim_point_cluster": under}


# ==== 3D: drawn on Garment Sim's second output (garment_trim.cook3d)
def build3d(data, cl, geo=None):
    """The shown trims on the cloth: their meshes as polygons (prim trimkind "objtrim", trimid, Cd: the style's colour
    when Active, STATUS_COLOR else) added to geo (a new hou.Geometry when None).  -> (geo, {oid: (R, c)})."""
    geo = geo if geo is not None else hou.Geometry()
    for name, default in (("trimkind", ""), ("trimid", -1), ("Cd", (1.0, 1.0, 1.0)), ("texture", "")):
        if geo.findPrimAttrib(name) is None:
            geo.addAttrib(hou.attribType.Prim, name, default)
    if geo.findPointAttrib("width") is None:
        geo.addAttrib(hou.attribType.Point, "width", 0.0)
    poses = {}
    for t in data["trims"]:
        wm = world_mesh(data, t, cl)
        if wm is None:
            continue
        W, T, R, c = wm
        poses[t["oid"]] = (R, c)
        if not t.get("show", True):
            continue
        color = tuple(style_of(data, t["style"])["color"]) if t["status"] == "active" else STATUS_COLOR[t["status"]]
        pts = geo.createPoints([tuple(float(v) for v in q) for q in W])
        for f in T:
            pr = geo.createPolygon()
            for i in f:
                pr.addVertex(pts[int(i)])
            pr.setAttribValue("trimkind", "objtrim"); pr.setAttribValue("trimid", int(t["oid"])); pr.setAttribValue("Cd", color)
    return geo, poses


# ==== node level (Garment Sim): one undo step each
def _cl(node):
    return cloth(node.geometry())


def node_glue(node, panel, q, angle=0.0, **props):
    cl = _cl(node)
    return edit(node, "Glue OBJ Trim", lambda d: glue(d, cl, panel, q, angle, **props))


def node_glue_ray(node, origin, direction, angle=0.0, **props):
    """Glue OBJ Trim where the ray meets the garment.  -> the trim."""
    import garment_shape
    hit = garment_shape.pattern_at(node, hou.Vector3(*(float(v) for v in origin)), hou.Vector3(*(float(v) for v in direction)))
    if hit is None:
        raise ValueError("No cloth there|click on the garment")
    return node_glue(node, hit[0], hit[1], angle, **props)


def node_tack(node, oid, point, panel, q):
    cl = _cl(node)
    return edit(node, "Tack OBJ Trim", lambda d: tack(d, cl, oid, point, panel, q))


def node_transform(node, oid, **kw):
    cl = _cl(node)
    return edit(node, "Transform OBJ Trim", lambda d: transform(d, oid, cl, **kw))


def node_paste(node, clip, panel, q):
    cl = _cl(node)
    return edit(node, "Paste OBJ Trim", lambda d: paste(d, cl, clip, panel, q))


def node_paste_symmetric(node, clip):
    import garment_shape
    import garment_pattern as gp
    pat = garment_shape.pattern_of(node)
    if pat is None:
        raise ValueError("No pattern|no Garment Pattern upstream of this Garment Sim")
    panels, _ = gp.load(pat)
    cl = _cl(node)
    return edit(node, "Paste OBJ Trim Symmetrically", lambda d: paste_symmetric(d, cl, clip, panels))


def node_register(node, name, path, units="mm", reduce=0.0):
    return edit(node, "Register Trim", lambda d: register_file(d, name, path, units, reduce))


def poses_of(node):
    """{oid: (R, c)} of the node's trims on the garment as it shows now."""
    data = load(node)
    cl = _cl(node)
    return {t["oid"]: pc for t in data["trims"] for pc in (pose(t, cl, float(size_of(data, t).max())),) if pc is not None}
