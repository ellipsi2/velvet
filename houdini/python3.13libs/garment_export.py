"""Import / export of the finished garment (ladder stage 5, wave 5B; docs/md_comparison.md rows 239, 257, 291 - 297,
300 - 302, 306, 307; plan 3.1: the garment leaves for VRChat / Unity and other tools).

Garment Finish's Export folder (export()) writes the finished garment, its trims, the avatar and its skeleton:
  obj           .obj + .mtl (usemtl per material slot, map_Kd / map_Bump / map_Pr ... of the slot's maps) + .json (the
                export settings, objects, materials, joints); `o` per object, internal lines as `l` lines
  objseq        one .obj per frame of the range (name.0001.obj ...) + name_bones.json (each joint's world matrix per
                frame)
  fbx           Houdini's FBX writers: a rigged garment (Garment Finish's Rig folder) with its skeleton, skin weights
                and the joints' keyframes over the range (KineFX ROP FBX Character Output); unrigged: ROP FBX Output
                (one object, or one per `name`); materials by name (a .materials.json beside it keeps the values)
  gltf / glb    glTF 2.0 written here: a node per object, the skeleton's nodes, skin (JOINTS_0 / WEIGHTS_0, inverse
                bind matrices), the joints' animation over the range (unrigged: morph targets per frame), cameras,
                materials (pbrMetallicRoughness, VRMC_materials_mtoon for toon fabrics)
  vrm           a .vrm (GLB) with VRMC_vrm 1.0 (meta, humanoid bones from the skeleton's names; the skeleton
                normalised: no joint rotation in the rest pose, as VRM 1.0 asks) and VRMC_materials_mtoon on every
                material; vrm0: the VRM 0.x `VRM` extension (model turned to face -Z)
  usd / usda / usdc / usdz
                pxr: a Mesh per object (points time-sampled over the range, faceVarying st, normals, displayColor),
                UsdPreviewSurface materials (velvet:mtoon:*), UsdSkel (Skeleton, bind / rest transforms,
                SkelAnimation, joint indices / weights) for a rigged garment; usdz packed by UsdUtils
  abc           Alembic (Ogawa) by Houdini's ROP Alembic Output: the garment per frame of the range, Cd (Strain /
                Stress map colours or the merge preview) and uv, the avatar as an object of its own
  pc2 / mdd / mc
                point caches of the garment's points over the range: 3ds Max PC2, MDD (big endian, LightWave / Max),
                Maya nCache (.mc + .xml, one file, 6000 ticks a second)
Options (opts / the Export folder): select (panel names; empty: all), objects single / multiple (one per panel),
weld (off: every panel its own points), thick (off: the front faces only), uv unified (the packed layout) / pattern
(the 2D pattern in metres), merge (Merge Vertex by Proximity: points closer than mergedist become one; the preview
colours them red, the rest blue), trims, avatar, unit m / cm / mm, axis y / z up, frames (f1, f2; one frame: the
current), colors none / strain / stress, vrmversion 1 / 0.
Every format reads back too (read_*: the round trips of tests/test_export_rig_zprj.py), and import_obj / import_gltf
/ import_fbx / import_usd / import_abc bring files into the scene (an OBJ's UV islands become Garment Pattern panels
sewn where the islands meet: obj_to_garment).  Cameras: add / main / delete / show, written to FBX and glTF and read
back."""
import json
import math
import os
import re
import struct

import numpy as np
import hou

UNITS = {"m": 1.0, "cm": 100.0, "mm": 1000.0}
FORMATS = ("obj", "objseq", "fbx", "gltf", "glb", "vrm", "usd", "usda", "usdc", "usdz", "abc", "pc2", "mdd", "mc")
DEFAULT_OPTS = {"select": "", "objects": "single", "weld": True, "thick": True, "uv": "unified", "merge": False, "mergedist": 0.001,
                "trims": True, "avatar": False, "unit": "m", "axis": "y", "frames": None, "colors": "none", "vrmversion": "1",
                "lines": True, "skin": True, "cameras": True, "fps": None}
MERGE_RED, MERGE_BLUE = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)


# ==== Merge Vertex by Proximity
def proximity_rep(P, dist):
    """Each point's representative (the lowest point number of its cluster): points closer than dist joined (a grid
    of dist cells; clusters by union-find)."""
    P = np.asarray(P, dtype=float)
    n = len(P)
    parent = np.arange(n)
    if n == 0 or dist <= 0:
        return parent

    def find(a):
        r = a
        while parent[r] != r:
            r = parent[r]
        while parent[a] != r:
            parent[a], a = r, parent[a]
        return r
    cell = np.floor(P / dist).astype(np.int64)
    grid = {}
    for i, c in enumerate(map(tuple, cell)):
        grid.setdefault(c, []).append(i)
    offs = [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)]
    d2 = dist * dist
    for c, pts in grid.items():
        cand = []
        for o in offs:
            cand += grid.get((c[0] + o[0], c[1] + o[1], c[2] + o[2]), ())
        cand = np.array(cand)
        for i in pts:
            near = cand[(cand > i) & (((P[cand] - P[i]) ** 2).sum(1) < d2)]
            for j in near:
                ri, rj = find(i), find(int(j))
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    return np.array([find(i) for i in range(n)])


def merge_preview(geo, dist):
    """Point int merge_preview (1: the point merges with another within dist) and Cd red for those, blue for the
    rest.  -> how many points merge."""
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    rep = proximity_rep(P, dist)
    cnt = np.bincount(rep, minlength=len(P))
    m = cnt[rep] > 1
    if geo.findPointAttrib("merge_preview") is None:
        geo.addAttrib(hou.attribType.Point, "merge_preview", 0)
    geo.setPointIntAttribValuesFromString("merge_preview", m.astype(np.int32).tobytes())
    if geo.findPointAttrib("Cd") is None:
        geo.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
    C = np.where(m[:, None], np.array(MERGE_RED), np.array(MERGE_BLUE)).astype(np.float32)
    geo.setPointFloatAttribValuesFromString("Cd", C.tobytes(), hou.numericData.Float32)
    return int(m.sum())


def cook_merge_preview(py):
    """Python SOP `merge_preview` of Garment Finish: with Merge Vertex by Proximity and Preview on, merge_preview
    and Cd on the garment (output 0)."""
    geo, node = py.geometry(), py.parent()
    if node.parm("exportmerge") is None or not (node.evalParm("exportmerge") and node.evalParm("mergepreview")):
        return
    merge_preview(geo, float(node.evalParm("mergedist")))


# ==== the geometry as arrays
def _unpacked(geo):
    """The geometry with its boneCapture unpacked into arrays (itself when it has none or has them already)."""
    if geo.findPointAttrib("boneCapture") is None or geo.findPointAttrib("boneCapture_index") is not None:
        return geo
    out = hou.Geometry()
    hou.sopNodeTypeCategory().nodeVerb("captureattribunpack").execute(out, [geo])
    return out


def _floats(geo, cls, name, width):
    f = {"point": geo.pointFloatAttribValuesAsString, "prim": geo.primFloatAttribValuesAsString, "vertex": geo.vertexFloatAttribValuesAsString}[cls]
    return np.frombuffer(f(name), dtype=np.float32).reshape(-1, width).astype(float)


def geo_arrays(geo):
    """{"P", "faces" (counter-clockwise from the front: Houdini's order reversed), "uv" / "N" / "pattern" per face
    corner (None when missing), prim strings "slot", "panel", "side", "name", point "Cd", capture "W" (N, J) with
    "joints" and "bind" (J,4,4) from pCaptData, "mats"} of a polygon geometry."""
    import garment_material as gm
    g = _unpacked(geo)
    P = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    prims = [pr for pr in g.prims() if pr.type() == hou.primType.Polygon and pr.numVertices() >= 3]
    faces = [[v.point().number() for v in pr.vertices()][::-1] for pr in prims]
    def corner(name, width):
        a = g.findVertexAttrib(name)
        pa = g.findPointAttrib(name)
        if a is None and pa is None:
            return None
        if a is not None:
            allv = _floats(g, "vertex", name, a.size())[:, :width]
            out = []
            for pr in prims:
                out.append(np.array([allv[v.linearNumber()] for v in pr.vertices()][::-1]))
            return out
        allp = _floats(g, "point", name, pa.size())[:, :width]
        return [allp[f] for f in faces]
    def pstr(name, default):
        if g.findPrimAttrib(name) is None:
            return [default] * len(prims)
        return [pr.attribValue(name) or default for pr in prims]
    out = {"P": P, "faces": faces, "uv": corner("uv", 2), "N": corner("N", 3), "pattern": corner("pattern", 2),
           "slot": pstr("material_slot", "default"), "panel": pstr("panel", ""), "side": pstr("side", "front"), "name": pstr("name", ""),
           "Cd": _floats(g, "point", "Cd", 3) if g.findPointAttrib("Cd") is not None and g.findPointAttrib("Cd").size() == 3 else None,
           "W": None, "joints": None, "bind": None, "mats": gm.slot_material(geo)}
    if g.findPointAttrib("boneCapture_index") is not None and g.findGlobalAttrib("boneCapture_pCaptPath") is not None:
        import garment_rig
        names, W = garment_rig.read_capture(g)
        data = np.array(g.floatListAttribValue("boneCapture_pCaptData"), dtype=float).reshape(-1, 20)
        out.update(W=W, joints=names, bind=np.linalg.inv(data[:, :16].reshape(-1, 4, 4)))
    return out


def skeleton_arrays(geo):
    """(names, world (J,4,4) row-vector, parent (J,)) of a KineFX skeleton geometry (None: no skeleton)."""
    if geo is None or geo.findPointAttrib("name") is None or not geo.points():
        return None
    import garment_joints
    return garment_joints._skeleton(geo)


def _xf_matrix(axis, unit):
    """Row-vector 4x4 taking velvet's metres, y up to the file's unit and axis."""
    C = np.eye(4)
    if axis == "z":
        C[:3, :3] = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float)   # (x, y, z) -> (x, -z, y)
    S = np.eye(4)
    S[:3, :3] *= UNITS[unit]
    return C @ S


def _apply(M, P):
    return np.asarray(P, dtype=float) @ M[:3, :3] + M[3, :3]


def _conj(W, M):
    """World matrices W (J,4,4) carried into the file's space: rotation part conjugated, translation through M."""
    Mi = np.linalg.inv(M)
    return Mi @ W @ M if W is not None else None


# ==== what an export holds
class Part:
    """One source of the export: a geometry (the garment, the trims or the avatar), how to get it at a frame, its
    kind."""
    def __init__(self, kind, geo, at_frame=None):
        self.kind, self.geo, self.at_frame = kind, geo, at_frame


def objects_of(parts, opts):
    """The objects an export writes: [{"name", "kind", "P", "faces", "uv", "N", "slot", "panel", "W", "Cd", "src"
    (source point of each point), "part"}] from parts and opts (select, objects, weld, thick, uv, merge)."""
    sel = set((opts.get("select") or "").split())
    objs = []
    for pi, part in enumerate(parts):
        a = geo_arrays(part.geo)
        keep = []
        for i, (pn, sd) in enumerate(zip(a["panel"], a["side"])):
            if part.kind == "garment":
                if sel and pn not in sel:
                    continue
                if not opts.get("thick", True) and sd != "front":
                    continue
            keep.append(i)
        if part.kind == "garment" and opts.get("objects") == "multiple":
            groups = {}
            for i in keep:
                groups.setdefault(a["panel"][i] or "garment", []).append(i)
        elif part.kind == "trim" and opts.get("objects") == "multiple":
            groups = {}
            for i in keep:
                groups.setdefault(a["name"][i] or a["slot"][i] or "trim", []).append(i)
        else:
            groups = {part.kind: keep}
        for gname, fidx in groups.items():
            if not fidx:
                continue
            split = part.kind == "garment" and not opts.get("weld", True)
            key_of = (lambda v, f: (v, a["panel"][f])) if split else (lambda v, f: v)
            remap, src, faces = {}, [], []
            for f in fidx:
                face = []
                for v in a["faces"][f]:
                    k = key_of(v, f)
                    if k not in remap:
                        remap[k] = len(src)
                        src.append(v)
                    face.append(remap[k])
                faces.append(face)
            src = np.array(src, dtype=np.int64)
            uvs = a["pattern"] if (opts.get("uv") == "pattern" and a["pattern"] is not None and part.kind == "garment") else a["uv"]
            o = {"name": gname if gname != part.kind or part.kind != "garment" else "garment", "kind": part.kind, "part": pi, "src": src,
                 "P": a["P"][src], "faces": faces, "uv": [uvs[f] for f in fidx] if uvs is not None else None,
                 "N": [a["N"][f] for f in fidx] if a["N"] is not None else None, "slot": [a["slot"][f] for f in fidx],
                 "panel": [a["panel"][f] for f in fidx], "side": [a["side"][f] for f in fidx],
                 "W": a["W"][src] if a["W"] is not None else None, "joints": a["joints"], "bind": a["bind"],
                 "Cd": a["Cd"][src] if a["Cd"] is not None else None, "mats": a["mats"]}
            if opts.get("merge") and part.kind != "avatar":
                o = merge_object(o, float(opts.get("mergedist", 0.001)))
            objs.append(o)
    if opts.get("objects") != "multiple":                 # single: the garment and its trims one object
        g = [o for o in objs if o["kind"] in ("garment", "trim")]
        if len(g) > 1:
            objs = [join_objects(g, "garment")] + [o for o in objs if o["kind"] not in ("garment", "trim")]
    return objs


def merge_object(o, dist):
    """An object with its points closer than dist made one (weights and colours averaged; faces that lose a corner
    kept with the rest, faces left with less than 3 corners dropped)."""
    rep = proximity_rep(o["P"], dist)
    keys, new = np.unique(rep, return_inverse=True)
    cnt = np.bincount(new).astype(float)
    def avg(X):
        if X is None:
            return None
        acc = np.zeros((len(keys),) + X.shape[1:])
        np.add.at(acc, new, X)
        return acc / cnt.reshape((-1,) + (1,) * (X.ndim - 1))
    faces, keepf = [], []
    for fi, f in enumerate(o["faces"]):
        g, ck = [], []
        for k, v in enumerate(f):
            nv = int(new[v])
            if not g or (g[-1] != nv):
                g.append(nv); ck.append(k)
        if len(g) > 1 and g[0] == g[-1]:
            g.pop(); ck.pop()
        if len(g) >= 3 and len(set(g)) == len(g):
            faces.append(g); keepf.append((fi, ck))
    out = dict(o)
    out.update(P=avg(o["P"]), W=avg(o["W"]), Cd=avg(o["Cd"]), src=o["src"][keys], faces=faces,
               uv=[o["uv"][fi][ck] for fi, ck in keepf] if o["uv"] is not None else None,
               N=[o["N"][fi][ck] for fi, ck in keepf] if o["N"] is not None else None,
               slot=[o["slot"][fi] for fi, _ in keepf], panel=[o["panel"][fi] for fi, _ in keepf], side=[o["side"][fi] for fi, _ in keepf],
               merged=int(len(o["P"]) - len(keys)))
    if out["W"] is not None:
        import garment_rig
        out["W"] = garment_rig.limit(out["W"])
    return out


def join_objects(objs, name):
    """Objects as one (the points one after the other; weights over the same joints)."""
    base, out = 0, {"name": name, "kind": "garment", "part": objs[0]["part"], "faces": [], "uv": [], "N": [], "slot": [], "panel": [], "side": [],
                    "joints": objs[0]["joints"], "bind": objs[0]["bind"], "mats": {}, "pieces": []}
    P, W, C = [], [], []
    any_uv, any_n = any(o["uv"] is not None for o in objs), any(o["N"] is not None for o in objs)
    for o in objs:
        out["faces"] += [[v + base for v in f] for f in o["faces"]]
        out["uv"] += list(o["uv"]) if o["uv"] is not None else [np.zeros((len(f), 2)) for f in o["faces"]]
        out["N"] += list(o["N"]) if o["N"] is not None else _face_corner_normals(o["P"], o["faces"])
        for k in ("slot", "panel", "side"):
            out[k] += o[k]
        P.append(o["P"])
        J = len(o["joints"]) if o["joints"] else 0
        W.append(o["W"] if o["W"] is not None else (np.zeros((len(o["P"]), J)) if J else None))
        C.append(o["Cd"] if o["Cd"] is not None else np.ones((len(o["P"]), 3)))
        out["mats"].update(o["mats"])
        out["pieces"].append((o["part"], base, o["src"]))
        base += len(o["P"])
    if not any_uv:
        out["uv"] = None
    if not any_n:
        out["N"] = None
    out["P"] = np.vstack(P)
    out["W"] = np.vstack(W) if all(w is not None for w in W) and objs[0]["joints"] and all(o["joints"] == objs[0]["joints"] for o in objs) else None
    out["Cd"] = np.vstack(C) if any(o["Cd"] is not None for o in objs) else None
    out["src"] = None
    out["merged"] = int(sum(o.get("merged", 0) for o in objs))
    return out


def _face_corner_normals(P, faces):
    """Each face's normal at its corners (faces counter-clockwise from the front)."""
    out = []
    for f in faces:
        X = P[f]
        n = np.zeros(3)
        for k in range(len(f)):
            n += np.cross(X[k], X[(k + 1) % len(f)])
        n /= max(np.linalg.norm(n), 1e-20)
        out.append(np.tile(n, (len(f), 1)))
    return out


def object_points_at(o, part_P):
    """An object's points from its parts' points at a frame (part_P: {part: (N,3)})."""
    if o.get("pieces"):
        return np.vstack([part_P[pi][src] for pi, _, src in o["pieces"]])
    P = part_P[o["part"]][o["src"]]
    return P


# ==== Garment Finish's parts
def _finish_parts(node, opts):
    """Parts of a Garment Finish node: the garment (output 0), the trims (output 1) and the avatar's rig skin (input
    2), each with its points at a frame (the garment and trims posed by the skeleton: output 3)."""
    ng = node.geometry(0).intrinsicValue("pointcount")
    tg = node.geometry(1)
    ntr = tg.intrinsicValue("pointcount") if tg is not None else 0
    memo = {}

    def posed(f):
        if f not in memo:
            memo[f] = _points(node.geometryAtFrame(f, 3))
        return memo[f]
    parts = [Part("garment", node.geometry(0), lambda f: posed(f)[:ng])]
    if opts.get("trims", True) and ntr:
        parts.append(Part("trim", tg, lambda f: posed(f)[ng:ng + ntr]))
    av = node.node("avatar_in")
    if opts.get("avatar") and av is not None and av.geometry() is not None and av.geometry().points():
        parts.append(Part("avatar", _avatar_polys(av.geometry()), lambda f: _points(_avatar_polys(av.geometryAtFrame(f)))))
    return parts


def _avatar_polys(geo):
    g = hou.Geometry()
    g.merge(geo)
    bad = [pr for pr in g.prims() if pr.type() != hou.primType.Polygon]
    if bad:
        g.deletePrims(bad, keep_points=False)
    return g


def _points(geo):
    return np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)


def _part_points(part, f):
    return _points(part.geo) if part.at_frame is None else part.at_frame(f)


def frames_of(node, opts):
    f = opts.get("frames")
    if not f:
        c = hou.frame()
        return [c]
    f1, f2 = int(f[0]), int(f[1])
    step = int(f[2]) if len(f) > 2 and f[2] else 1
    return list(range(f1, f2 + 1, max(1, step)))


def skeleton_frames(node, frames):
    """[(frame, world (J,4,4))] of Garment Finish's skeleton (input 3) over the frames, the bind skeleton and its
    names / parents; None without a skeleton."""
    bind = node.node("bind_skel")
    sk = node.node("skeleton_in")
    if bind is None or sk is None or bind.geometry() is None:
        return None
    s = skeleton_arrays(bind.geometry())
    if s is None:
        return None
    names, Wb, parent = s
    anim = []
    for f in frames:
        a = skeleton_arrays(sk.geometryAtFrame(f))
        if a is None or list(a[0]) != list(names):
            return None
        anim.append((f, a[1]))
    return {"names": names, "bind": Wb, "parent": parent, "anim": anim}


def internal_lines(node):
    """The internal lines of the garment's panels in 3D: [(panel, (K,3) polyline)] (Garment Pattern's internals put
    on the draped panels through their pattern positions)."""
    import garment_pattern as gp
    import garment_retopo as gr
    pat = _find_upstream(node, "garment_pattern")
    if pat is None:
        return []
    src_geo = node.inputs()[0].geometry() if node.inputs() and node.inputs()[0] is not None else None
    if src_geo is None or src_geo.findPointAttrib("pattern") is None:
        return []
    src = gr.source(src_geo)
    pans = gr.panels_of(src)
    panels, _ = gp.load(pat)
    out = []
    for p in panels:
        if p["name"] not in pans:
            continue
        for s in p.get("internals") or ():
            Q = np.array([[q[0], q[1]] for q in s["pts"]], dtype=float)
            if len(Q) < 2:
                continue
            if s.get("closed"):
                Q = np.vstack([Q, Q[:1]])
            dense = [Q[0]]
            for a, b in zip(Q[:-1], Q[1:]):
                n = max(1, int(np.linalg.norm(b - a) / 0.005))
                dense += [a + (b - a) * (k / n) for k in range(1, n + 1)]
            out.append((p["name"], gr.project(pans[p["name"]], np.array(dense))))
    return out


def _find_upstream(node, type_prefix):
    """The first node of a type upstream of `node` (through inputs and Object Merges)."""
    seen, stack = set(), [node]
    while stack:
        n = stack.pop()
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name().startswith(type_prefix) and n is not node:
            return n
        stack += [i for i in n.inputs() if i is not None]
        if n.type().name() == "object_merge":
            for k in range(1, n.evalParm("numobj") + 1):
                p = n.parm("objpath%d" % k)
                if p is not None and p.eval():
                    stack.append(n.node(p.eval()))
        if n.type().name().startswith("garment_sim") or type_prefix == "garment_pattern":
            for c in (n.children() if hasattr(n, "children") else ()):
                if c.type().name() == "object_merge":
                    stack.append(c)
    return None


def strain_colours(node, what):
    """Cd of the finished garment's points from the fit map of Garment Sim (strain or stress; garment_fit): each point
    the colour of the nearest simulated point.  -> (N,3) or None."""
    import garment_fit
    sim = _find_upstream(node, "garment_sim")
    if sim is None:
        return None
    geo = sim.geometry(0)
    m = garment_fit.maps_of_geo(geo, sim)
    C = np.asarray(garment_fit.colours(sim, m, what), dtype=float)
    Ps = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    Pf = np.frombuffer(node.geometry(0).pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    near = np.zeros(len(Pf), dtype=np.int64)
    for k in range(0, len(Pf), 512):
        near[k:k + 512] = (((Pf[k:k + 512, None, :] - Ps[None]) ** 2).sum(2)).argmin(1)
    return C[near]


# ==== OBJ
def _mtl_maps(m):
    out = []
    for key, tag in (("texture", "map_Kd"), ("normal", "norm"), ("roughnessmap", "map_Pr"), ("metallicmap", "map_Pm"), ("opacitymap", "map_d"), ("ao", "map_Ka")):
        if m.get(key):
            out.append((tag, m[key]))
    if m.get("normal"):
        out.append(("map_Bump", m["normal"]))
    return out


def write_obj(path, objs, mats=None, lines=None, meta=None, M=None, mtl=None, write_mtl=True):
    """objs (objects_of) as .obj + .mtl (+ .json of meta).  lines: [(name, (K,3))] written as `l`.  M: the unit / axis
    matrix.  mtl: the material library's path (default beside the .obj); write_mtl False: only refer to it.
    -> [files]."""
    import garment_material as gm
    M = np.eye(4) if M is None else M
    base = os.path.splitext(path)[0]
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    mtl = mtl or base + ".mtl"
    mats = dict(mats or {})
    for o in objs:
        for k, v in (o.get("mats") or {}).items():
            mats.setdefault(k, v)
    used = []
    L = ["# velvet garment_export.write_obj", "mtllib %s" % os.path.basename(mtl)]
    nv = nt = nn = 0
    R = M[:3, :3] / np.linalg.norm(M[:3, :3], axis=0, keepdims=True)
    for o in objs:
        L.append("o %s" % re.sub(r"\s", "_", o["name"]))
        P = _apply(M, o["P"])
        L += ["v %.7g %.7g %.7g" % tuple(p) + ((" %.4g %.4g %.4g" % tuple(o["Cd"][i])) if o.get("Cd") is not None else "") for i, p in enumerate(P)]
        cur, cur_g = None, None
        for fi, f in enumerate(o["faces"]):
            grp = re.sub(r"\s", "_", o["panel"][fi] or o["name"])
            if grp != cur_g:
                cur_g = grp
                L.append("g %s" % grp)
            if o["slot"][fi] != cur:
                cur = o["slot"][fi]
                L.append("usemtl %s" % gm.safe(cur))
                if cur not in used:
                    used.append(cur)
            uv = o["uv"][fi] if o["uv"] is not None else None
            Nf = o["N"][fi] @ R if o["N"] is not None else None
            if uv is not None:
                L += ["vt %.7g %.7g" % (u[0], u[1]) for u in uv]
            if Nf is not None:
                L += ["vn %.5g %.5g %.5g" % tuple(n) for n in Nf]
            c = []
            for k, v in enumerate(f):
                s = str(nv + v + 1)
                if uv is not None and Nf is not None:
                    s += "/%d/%d" % (nt + k + 1, nn + k + 1)
                elif uv is not None:
                    s += "/%d" % (nt + k + 1)
                elif Nf is not None:
                    s += "//%d" % (nn + k + 1)
                c.append(s)
            L.append("f " + " ".join(c))
            nt += len(f) if uv is not None else 0
            nn += len(f) if Nf is not None else 0
        nv += len(P)
    if lines:
        L.append("o internal_lines")
        for name, X in lines:
            X = _apply(M, X)
            L.append("g %s" % re.sub(r"\s", "_", name))
            white = " 1 1 1" if any(o.get("Cd") is not None for o in objs) else ""   # every v with a colour when the garment's have one
            L += ["v %.7g %.7g %.7g" % tuple(p) + white for p in X]
            L.append("l " + " ".join(str(nv + k + 1) for k in range(len(X))))
            nv += len(X)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    ML = ["# velvet materials"]
    for s in used:
        m = gm.complete(mats.get(s) or {})
        ML += ["newmtl %s" % gm.safe(s), "Kd %.4f %.4f %.4f" % tuple(m["color"]), "Ka 0 0 0", "Ks 0.04 0.04 0.04", "d %.4f" % float(m["opacity"]),
               "Pr %.4f" % float(m["roughness"]), "Pm %.4f" % float(m["metallic"]), "illum 2"]
        ML += ["%s %s" % (tag, p) for tag, p in _mtl_maps(m)]
        ML.append("")
    files = [path]
    if write_mtl:
        with open(mtl, "w", encoding="utf-8") as f:
            f.write("\n".join(ML))
        files.append(mtl)
    if meta is not None:
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=1, default=_json_default)
        files.append(base + ".json")
    return files


def _json_default(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    return str(x)


def read_obj(path):
    """An OBJ: {"objects": [{"name", "faces" [[(v, vt, vn)]], "mtl" per face, "group" per face}], "v" (N,3), "vt",
    "vn", "vc" (vertex colours or None), "lines" [[v]], "mtllib", "materials" {name: {key: value}}}."""
    v, vt, vn, vc, objs, lines = [], [], [], [], [], []
    cur = {"name": "default", "faces": [], "mtl": [], "group": []}
    objs.append(cur)
    mtl, grp, mtllib = "", "", None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            t = line.split()
            if not t or t[0].startswith("#"):
                continue
            k = t[0]
            if k == "v":
                v.append([float(x) for x in t[1:4]])
                if len(t) >= 7:
                    vc.append([float(x) for x in t[4:7]])
            elif k == "vt":
                vt.append([float(x) for x in t[1:3]])
            elif k == "vn":
                vn.append([float(x) for x in t[1:4]])
            elif k == "f":
                face = []
                for c in t[1:]:
                    s = c.split("/")
                    idx = [int(x) if x else 0 for x in s] + [0] * (3 - len(s))
                    face.append(tuple((i - 1) if i > 0 else (i if i < 0 else -10 ** 9) for i in idx[:3]))
                nv_, nt_, nn_ = len(v), len(vt), len(vn)
                face = [(a if a >= 0 else nv_ + a + 1 - 1 if a > -10 ** 9 else -1,
                         b if b >= 0 else (nt_ + b if b > -10 ** 9 else -1),
                         c if c >= 0 else (nn_ + c if c > -10 ** 9 else -1)) for a, b, c in face]
                cur["faces"].append(face); cur["mtl"].append(mtl); cur["group"].append(grp)
            elif k == "l":
                lines.append([int(x.split("/")[0]) - 1 for x in t[1:]])
            elif k == "o":
                cur = {"name": " ".join(t[1:]), "faces": [], "mtl": [], "group": []}
                objs.append(cur)
            elif k == "g":
                grp = " ".join(t[1:])
            elif k == "usemtl":
                mtl = " ".join(t[1:])
            elif k == "mtllib":
                mtllib = " ".join(t[1:])
    mats = {}
    if mtllib:
        mp = os.path.join(os.path.dirname(os.path.abspath(path)), mtllib)
        if os.path.exists(mp):
            name = None
            with open(mp, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    t = line.split()
                    if not t or t[0].startswith("#"):
                        continue
                    if t[0] == "newmtl":
                        name = " ".join(t[1:]); mats[name] = {}
                    elif name is not None:
                        vals = t[1:]
                        try:
                            mats[name][t[0]] = [float(x) for x in vals] if len(vals) > 1 else float(vals[0])
                        except ValueError:
                            mats[name][t[0]] = " ".join(vals)
    objs = [o for o in objs if o["faces"] or o["name"] != "default"]
    return {"objects": objs, "v": np.array(v).reshape(-1, 3), "vt": np.array(vt).reshape(-1, 2), "vn": np.array(vn).reshape(-1, 3),
            "vc": np.array(vc).reshape(-1, 3) if vc and len(vc) == len(v) else None, "lines": lines, "mtllib": mtllib, "materials": mats}


def obj_geometry(data, M_in=None, objects=None):
    """A read OBJ as a hou.Geometry: points (M_in: the file's unit / axis back to velvet's), polygons with vertex uv
    and N (Houdini's clockwise order), prim strings name (object), material_slot, group; polylines for `l`."""
    M = np.eye(4) if M_in is None else M_in
    geo = hou.Geometry()
    P = _apply(M, data["v"]) if len(data["v"]) else np.zeros((0, 3))
    geo.createPoints([tuple(map(float, p)) for p in P])
    for a in ("name", "material_slot", "group"):
        geo.addAttrib(hou.attribType.Prim, a, "")
    has_uv, has_n = len(data["vt"]) > 0, len(data["vn"]) > 0
    if has_uv:
        geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
    if has_n:
        geo.addAttrib(hou.attribType.Vertex, "N", (0.0, 0.0, 0.0))
    R = M[:3, :3] / np.linalg.norm(M[:3, :3], axis=0, keepdims=True)
    names, slots, groups, uvs, ns, polys = [], [], [], [], [], []
    for o in data["objects"]:
        if objects is not None and o["name"] not in objects:
            continue
        for face, mt, gr in zip(o["faces"], o["mtl"], o["group"]):
            polys.append(tuple(c[0] for c in face[::-1]))
            names.append(o["name"]); slots.append(mt); groups.append(gr)
            for c in face[::-1]:
                if has_uv:
                    u = data["vt"][c[1]] if c[1] >= 0 else (0.0, 0.0)
                    uvs.extend((float(u[0]), float(u[1]), 0.0))
                if has_n:
                    n = data["vn"][c[2]] @ R if c[2] >= 0 else np.zeros(3)
                    ns.extend(map(float, n))
    prims = geo.createPolygons(polys) if polys else []
    if prims:
        geo.setPrimStringAttribValues("name", names); geo.setPrimStringAttribValues("material_slot", slots)
        geo.setPrimStringAttribValues("group", groups)
        if has_uv:
            geo.setVertexFloatAttribValues("uv", uvs)
        if has_n:
            geo.setVertexFloatAttribValues("N", ns)
    for ln in data["lines"]:
        pl = geo.createPolygon(is_closed=False)
        for i in ln:
            pl.addVertex(geo.point(i))
        pl.setAttribValue("name", "internal_lines")
    if data.get("vc") is not None:
        geo.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
        geo.setPointFloatAttribValuesFromString("Cd", np.asarray(data["vc"], dtype=np.float32).tobytes(), hou.numericData.Float32)
    return geo


# ==== point caches
def write_pc2(path, frames_P, start, rate=1.0):
    """3ds Max Point Cache 2: frames_P (F, N, 3), start frame, sample rate (frames between samples)."""
    A = np.asarray(frames_P, dtype="<f4")
    with open(path, "wb") as f:
        f.write(b"POINTCACHE2\0" + struct.pack("<iiffi", 1, A.shape[1], float(start), float(rate), A.shape[0]))
        f.write(A.tobytes())
    return path


def read_pc2(path):
    with open(path, "rb") as f:
        b = f.read()
    if b[:12] != b"POINTCACHE2\0":
        raise ValueError("%s: not a PC2 file" % path)
    ver, n, start, rate, F = struct.unpack("<iiffi", b[12:32])
    return {"version": ver, "points": n, "start": start, "rate": rate, "frames": F,
            "P": np.frombuffer(b[32:32 + F * n * 12], dtype="<f4").reshape(F, n, 3).astype(float)}


def write_mdd(path, frames_P, times, rest=None):
    """MDD (LightWave / Max; as Houdini's and Blender's writers): big endian int32 frames, int32 points, float32
    times (s), the rest points (rest; default the first frame), then the frames' points, in LightWave's left-handed
    space (z negated, as Houdini's MDD ROP and SOP by default)."""
    flip = np.array([1.0, 1.0, -1.0])
    A = (np.asarray(frames_P, dtype=float) * flip).astype(">f4")
    R = (np.asarray(A[0] if rest is None else np.asarray(rest) * flip)).astype(">f4")
    with open(path, "wb") as f:
        f.write(struct.pack(">ii", A.shape[0], A.shape[1]))
        f.write(np.asarray(times, dtype=">f4").tobytes())
        f.write(R.tobytes())
        f.write(A.tobytes())
    return path


def read_mdd(path):
    """{"frames", "points", "times", "rest" (or None), "P" (F, N, 3)} in velvet's right-handed space: with or without
    the rest frame (by the size)."""
    with open(path, "rb") as f:
        b = f.read()
    F, n = struct.unpack(">ii", b[:8])
    t = np.frombuffer(b[8:8 + 4 * F], dtype=">f4").astype(float)
    o = 8 + 4 * F
    rest = None
    if len(b) >= o + (F + 1) * n * 12:
        rest = np.frombuffer(b[o:o + n * 12], dtype=">f4").reshape(n, 3).astype(float) * [1.0, 1.0, -1.0]
        o += n * 12
    P = np.frombuffer(b[o:o + F * n * 12], dtype=">f4").reshape(F, n, 3).astype(float) * [1.0, 1.0, -1.0]
    return {"frames": F, "points": n, "times": t, "rest": rest, "P": P}


TICKS = 6000                                              # Maya's ticks a second


def _chunk(tag, data):
    pad = (-len(data)) % 4
    return tag + struct.pack(">I", len(data)) + data + b"\0" * pad


def write_mc(path, frames_P, frames, fps, channel="garment"):
    """Maya nCache, one file (.mc) with its description (.xml): FOR4 CACH (VRSN, STIM, ETIM), then a FOR4 MYCH per
    frame (TIME, CHNM, SIZE, FVCA big endian floats).  -> [mc, xml]."""
    A = np.asarray(frames_P, dtype=">f4")
    tpf = TICKS / float(fps)
    ticks = [int(round(f * tpf)) for f in frames]
    head = _chunk(b"VRSN", b"0.1\0") + _chunk(b"STIM", struct.pack(">i", ticks[0])) + _chunk(b"ETIM", struct.pack(">i", ticks[-1]))
    out = b"FOR4" + struct.pack(">I", len(head) + 4) + b"CACH" + head
    name = channel.encode() + b"\0"
    for t, X in zip(ticks, A):
        body = _chunk(b"TIME", struct.pack(">i", t)) + _chunk(b"CHNM", name) + _chunk(b"SIZE", struct.pack(">I", X.shape[0])) + _chunk(b"FVCA", X.tobytes())
        out += b"FOR4" + struct.pack(">I", len(body) + 4) + b"MYCH" + body
    with open(path, "wb") as f:
        f.write(out)
    xml = os.path.splitext(path)[0] + ".xml"
    with open(xml, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?>\n<Autodesk_Cache_File>\n  <cacheType Type="OneFile" Format="mcc"/>\n'
                '  <time Range="%d-%d"/>\n  <cacheTimePerFrame TimePerFrame="%d"/>\n  <cacheVersion Version="2.0"/>\n'
                '  <extra>velvet garment_export.write_mc</extra>\n  <Channels>\n'
                '    <channel0 ChannelName="%s" ChannelType="FloatVectorArray" ChannelInterpretation="positions" SamplingType="Regular" '
                'SamplingRate="%d" StartTime="%d" EndTime="%d"/>\n  </Channels>\n</Autodesk_Cache_File>\n'
                % (ticks[0], ticks[-1], int(round(tpf)), channel, int(round(tpf)), ticks[0], ticks[-1]))
    return [path, xml]


def read_mc(path):
    """A one-file Maya nCache: {"version", "start", "end" (ticks), "frames": [(tick, channel, (N,3))], "xml"}."""
    with open(path, "rb") as f:
        b = f.read()
    out = {"frames": []}
    o = 0
    while o + 12 <= len(b):
        tag, size = b[o:o + 4], struct.unpack(">I", b[o + 4:o + 8])[0]
        kind = b[o + 8:o + 12]
        body, p = b[o + 12:o + 8 + size], 0
        rec = {}
        while p + 8 <= len(body):
            t, n = body[p:p + 4], struct.unpack(">I", body[p + 4:p + 8])[0]
            d = body[p + 8:p + 8 + n]
            rec[t] = d
            p += 8 + n + ((-n) % 4)
        if kind == b"CACH":
            out["version"] = rec.get(b"VRSN", b"").rstrip(b"\0").decode()
            out["start"] = struct.unpack(">i", rec[b"STIM"])[0]
            out["end"] = struct.unpack(">i", rec[b"ETIM"])[0]
        elif kind == b"MYCH":
            n = struct.unpack(">I", rec[b"SIZE"])[0]
            out["frames"].append((struct.unpack(">i", rec[b"TIME"])[0], rec[b"CHNM"].rstrip(b"\0").decode(),
                                  np.frombuffer(rec[b"FVCA"], dtype=">f4").reshape(n, 3).astype(float)))
        o += 8 + size + ((-size) % 4)
    xml = os.path.splitext(path)[0] + ".xml"
    if os.path.exists(xml):
        import xml.etree.ElementTree as ET
        r = ET.parse(xml).getroot()
        out["xml"] = {"type": r.find("cacheType").get("Type"), "range": r.find("time").get("Range"),
                      "tpf": int(r.find("cacheTimePerFrame").get("TimePerFrame")),
                      "channels": [c.attrib for c in r.find("Channels")]}
    return out


# ==== glTF 2.0 / GLB / VRM
HUMAN = (("hips", ("hips", "pelvis")), ("spine", ("spine",)), ("chest", ("chest", "spine1")), ("upperChest", ("upperchest", "spine2")),
         ("neck", ("neck",)), ("head", ("head",)), ("Eye", ("eye",)),
         ("Shoulder", ("shoulder", "clavicle")), ("UpperArm", ("upperarm", "arm")), ("LowerArm", ("lowerarm", "forearm", "elbow")),
         ("Hand", ("hand", "wrist")), ("UpperLeg", ("upperleg", "thigh", "upleg")), ("LowerLeg", ("lowerleg", "calf", "knee", "leg")),
         ("Foot", ("foot", "ankle")), ("Toes", ("toe", "toes", "toebase")))
FINGERS = (("Thumb", "thumb"), ("Index", "index"), ("Middle", "middle"), ("Ring", "ring"), ("Little", "little"))


def _side(name):
    n = name.lower()
    if re.search(r"(\.l$|_l$|^l_|left|\.l\b|\bl\b)", n):
        return "left"
    if re.search(r"(\.r$|_r$|^r_|right|\.r\b|\br\b)", n):
        return "right"
    return ""


def humanoid(names):
    """{VRM 1.0 human bone: joint index} from joint names (Unity / VRChat humanoid style: Hips, Spine, Chest, Neck,
    Head, Shoulder.L, Upper_arm.L, Lower_arm.L, Hand.L, the fingers' Proximal / Intermediate / Distal, Upper_leg.L ...)."""
    out = {}
    for i, n in enumerate(names):
        side = _side(n)
        key = re.sub(r"(\.l$|\.r$|_l$|_r$|^l_|^r_|left|right)", "", n.lower())
        key = re.sub(r"[^a-z0-9]", "", key)
        for f_bone, f_key in FINGERS:
            if key.startswith(f_key) and side:
                part = "Proximal" if "proximal" in key else "Intermediate" if "intermediate" in key else "Distal" if "distal" in key else ""
                if not part:
                    continue
                if f_bone == "Thumb":
                    part = {"Proximal": "Metacarpal", "Intermediate": "Proximal", "Distal": "Distal"}[part]
                out.setdefault("%s%s%s" % (side, f_bone, part), i)
                break
        else:
            for bone, keys in HUMAN:
                if key in keys:
                    if bone[0].isupper():
                        if side:
                            out.setdefault(side + bone, i)
                    elif not side:
                        out.setdefault(bone, i)
                    break
    return out


VRM_REQUIRED = ("hips", "spine", "head", "leftUpperArm", "leftLowerArm", "leftHand", "rightUpperArm", "rightLowerArm", "rightHand",
                "leftUpperLeg", "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot")


def _quat(R):
    """Unit quaternion (x, y, z, w) of a column-vector rotation matrix."""
    U, _, Vt = np.linalg.svd(R)
    R = U @ Vt
    t = np.trace(R)
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [(R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s, 0.25 * s]
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = [0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s, (R[2, 1] - R[1, 2]) / s]
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = [(R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s, (R[0, 2] - R[2, 0]) / s]
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = [(R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s, (R[1, 0] - R[0, 1]) / s]
    q = np.array(q)
    return q / np.linalg.norm(q)


def _quat_matrix(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _local(W, parent):
    """Local row-vector matrices of world ones."""
    inv = np.linalg.inv
    return np.array([W[j] @ inv(W[parent[j]]) if parent[j] >= 0 else W[j] for j in range(len(W))])


def _trs(L):
    """(translation, quaternion, scale) of a row-vector local matrix."""
    R = L[:3, :3]
    s = np.linalg.norm(R, axis=1)
    return L[3, :3].copy(), _quat((R / s[:, None]).T), s


class _Buf:
    def __init__(self):
        self.blob, self.views, self.accessors = bytearray(), [], []

    def add(self, arr, comp, kind, target=None, minmax=False):
        arr = np.ascontiguousarray(arr)
        while len(self.blob) % 4:
            self.blob.append(0)
        off = len(self.blob)
        self.blob += arr.tobytes()
        v = {"buffer": 0, "byteOffset": off, "byteLength": arr.nbytes}
        if target:
            v["target"] = target
        self.views.append(v)
        acc = {"bufferView": len(self.views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": kind}
        if minmax:
            a2 = arr.reshape(arr.shape[0], -1)
            acc["min"] = a2.min(axis=0).tolist(); acc["max"] = a2.max(axis=0).tolist()
        self.accessors.append(acc)
        return len(self.accessors) - 1


def write_gltf(path, objs, skel=None, anim=None, cameras=None, M=None, fps=24.0, vrm=None, morph=None, mats=None):
    """glTF 2.0 (.gltf + .bin, or .glb / .vrm one file by the extension) of objects (objects_of).  skel: {"names",
    "bind" (J,4,4) world, "parent"} for the skinned objects (their W over skel's names); anim: [(frame, world (J,4,4))]
    joint keyframes; morph: {object index: [(frame, P (N,3))]} vertex animation as morph targets; cameras:
    [{"name", "world" (4,4), "fov" (degrees, vertical), "aspect", "near", "far"}]; vrm: None, {"version": "1" or "0",
    "meta": {...}}.  -> path."""
    import garment_material as gm
    M = np.eye(4) if M is None else M
    glb = os.path.splitext(path)[1].lower() in (".glb", ".vrm")
    base_dir = os.path.dirname(os.path.abspath(path))
    os.makedirs(base_dir, exist_ok=True)
    buf = _Buf()
    nodes, meshes, gmats, images, textures, slot_index = [], [], [], [], [], {}
    allm = dict(mats or {})
    for o in objs:
        for k, v in (o.get("mats") or {}).items():
            allm.setdefault(k, v)
    vrm0 = vrm is not None and str(vrm.get("version", "1")).startswith("0")
    if vrm0:                                             # VRM 0.x faces -Z: turned half round about y
        T = np.eye(4); T[0, 0] = T[2, 2] = -1.0
        M = M @ T
    R = M[:3, :3] / np.linalg.norm(M[:3, :3], axis=0, keepdims=True)

    def material(slot):
        if slot not in slot_index:
            m = gm.complete(allm.get(slot) or {})
            if vrm is not None and m.get("type") != "toon":
                m = dict(m, type="toon")
            gmats.append(gm._gltf_material(slot, m, images, textures, base_dir))
            slot_index[slot] = len(gmats) - 1
        return slot_index[slot]
    # the skeleton: nodes first
    joint_nodes, skin = [], None
    if skel is not None:
        Wb = _conj(skel["bind"], M)
        parent = skel["parent"]
        if vrm is not None:                              # VRM: rest pose without joint rotations
            Wn = np.tile(np.eye(4), (len(Wb), 1, 1)); Wn[:, 3, :3] = Wb[:, 3, :3]
            Wb = Wn
        L = _local(Wb, parent)
        for j, n in enumerate(skel["names"]):
            t, q, s = _trs(L[j])
            nd = {"name": n, "translation": t.tolist()}
            if abs(q[3]) < 1 - 1e-7:
                nd["rotation"] = q.tolist()
            if np.abs(s - 1).max() > 1e-6:
                nd["scale"] = s.tolist()
            nodes.append(nd)
            joint_nodes.append(j)
        for j in range(len(skel["names"])):
            kids = [k for k in range(len(skel["names"])) if parent[k] == j]
            if kids:
                nodes[j]["children"] = kids
        ibm = np.linalg.inv(Wb).reshape(-1, 16).astype(np.float32)  # row-vector world inverse = column-major of the column-vector one
        skin = {"joints": joint_nodes, "inverseBindMatrices": buf.add(ibm, 5126, "MAT4"), "name": "skeleton",
                "skeleton": int(np.flatnonzero(parent < 0)[0])}
    roots = [j for j in range(len(joint_nodes)) if skel["parent"][j] < 0] if skel is not None else []
    for oi, o in enumerate(objs):
        P = _apply(M, o["P"])
        keyset, pos, uv, nn, jw, cols, prims_idx, morph_src = {}, [], [], [], [], [], {}, []
        for fi, f in enumerate(o["faces"]):
            slot = o["slot"][fi]
            idx = prims_idx.setdefault(slot, [])
            ids = []
            for k, v in enumerate(f):
                u = tuple(np.round(o["uv"][fi][k], 7)) if o["uv"] is not None else ()
                n = tuple(np.round(o["N"][fi][k], 5)) if o["N"] is not None else ()
                key = (v, u, n)
                if key not in keyset:
                    keyset[key] = len(pos)
                    pos.append(P[v]); morph_src.append(v)
                    if o["uv"] is not None:
                        uv.append((u[0], 1.0 - u[1]))
                    if o["N"] is not None:
                        nn.append(np.asarray(n) @ R)
                ids.append(keyset[key])
            for k in range(1, len(f) - 1):
                idx += [ids[0], ids[k], ids[k + 1]]
        attrs = {"POSITION": buf.add(np.asarray(pos, dtype=np.float32), 5126, "VEC3", 34962, True)}
        if uv:
            attrs["TEXCOORD_0"] = buf.add(np.asarray(uv, dtype=np.float32), 5126, "VEC2", 34962)
        if nn:
            Nn = np.asarray(nn, dtype=np.float32)
            Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-12)
            attrs["NORMAL"] = buf.add(Nn, 5126, "VEC3", 34962)
        if o.get("Cd") is not None:
            attrs["COLOR_0"] = buf.add(np.asarray(o["Cd"], dtype=np.float32)[morph_src], 5126, "VEC3", 34962)
        skinned = skel is not None and o.get("W") is not None and o.get("joints") is not None
        if skinned:
            col = {n: i for i, n in enumerate(skel["names"])}
            Wfull = np.zeros((len(o["P"]), len(skel["names"])))
            for k, n in enumerate(o["joints"]):
                if n in col:
                    Wfull[:, col[n]] += o["W"][:, k]
            top = np.argsort(-Wfull, axis=1)[:, :4]
            wt = np.take_along_axis(Wfull, top, axis=1)
            wt /= np.maximum(wt.sum(1, keepdims=True), 1e-12)
            top = np.where(wt > 0, top, 0)
            src = np.array(morph_src)
            attrs["JOINTS_0"] = buf.add(top[src].astype(np.uint16), 5123, "VEC4", 34962)
            attrs["WEIGHTS_0"] = buf.add(wt[src].astype(np.float32), 5126, "VEC4", 34962)
        targets = None
        if morph and oi in morph:
            targets = []
            for f_, Pf in morph[oi]:
                D = _apply(M, Pf)[np.array(morph_src)] - np.asarray(pos)
                targets.append({"POSITION": buf.add(D.astype(np.float32), 5126, "VEC3", 34962, True)})
        prims = []
        for slot, idx in prims_idx.items():
            pr = {"attributes": attrs, "indices": buf.add(np.asarray(idx, dtype=np.uint32), 5125, "SCALAR", 34963), "mode": 4, "material": material(slot)}
            if targets:
                pr["targets"] = targets
            prims.append(pr)
        mesh = {"name": o["name"], "primitives": prims}
        if targets:
            mesh["weights"] = [0.0] * len(targets)
            mesh["extras"] = {"targetNames": ["frame%d" % f_ for f_, _ in morph[oi]]}
        meshes.append(mesh)
        nd = {"name": o["name"], "mesh": len(meshes) - 1}
        if skinned:
            nd["skin"] = 0
        nodes.append(nd)
        roots.append(len(nodes) - 1)
    animations = []
    if skel is not None and anim and len(anim) > 1 and vrm is None:
        times = np.array([f for f, _ in anim], dtype=np.float32)
        times = (times - times[0]) / float(fps)
        tin = buf.add(times.reshape(-1, 1), 5126, "SCALAR", None, True)
        samplers, channels = [], []
        Ls = [_local(_conj(W, M), skel["parent"]) for _, W in anim]
        for j in range(len(skel["names"])):
            T_ = np.array([L[j][3, :3] for L in Ls], dtype=np.float32)
            Q = np.array([_trs(L[j])[1] for L in Ls], dtype=np.float32)
            for k in range(1, len(Q)):                     # the shorter way round between keys
                if np.dot(Q[k], Q[k - 1]) < 0:
                    Q[k] = -Q[k]
            for path_, arr, kind in (("translation", T_, "VEC3"), ("rotation", Q, "VEC4")):
                samplers.append({"input": tin, "output": buf.add(arr, 5126, kind), "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": j, "path": path_}})
        animations.append({"name": "joints", "samplers": samplers, "channels": channels})
    if morph:
        for oi, seq in morph.items():
            if len(seq) < 2:
                continue
            times = (np.array([f for f, _ in seq], dtype=np.float32) - seq[0][0]) / float(fps)
            nT = len(seq)
            Wk = np.eye(nT, dtype=np.float32)
            node_i = [i for i, nd in enumerate(nodes) if nd.get("mesh") == oi][0]
            s = {"input": buf.add(times.reshape(-1, 1), 5126, "SCALAR", None, True), "output": buf.add(Wk.reshape(-1, 1), 5126, "SCALAR"), "interpolation": "LINEAR"}
            animations.append({"name": "frames_%s" % objs[oi]["name"], "samplers": [s], "channels": [{"sampler": 0, "target": {"node": node_i, "path": "weights"}}]})
    gcams = []
    for c in cameras or ():
        Wc = _conj(np.asarray(c["world"], dtype=float), M)
        t, q, s = _trs(Wc)
        gcams.append({"name": c["name"], "type": "perspective", "perspective": {"yfov": math.radians(float(c.get("fov", 45.0))), "aspectRatio": float(c.get("aspect", 1.7778)),
                                                                               "znear": float(c.get("near", 0.01)), "zfar": float(c.get("far", 1000.0))}})
        nodes.append({"name": c["name"], "camera": len(gcams) - 1, "translation": t.tolist(), "rotation": q.tolist(),
                      "extras": {"velvet_main_camera": bool(c.get("main"))}})
        roots.append(len(nodes) - 1)
    doc = {"asset": {"version": "2.0", "generator": "velvet garment_export.write_gltf"}, "scene": 0, "scenes": [{"nodes": roots}],
           "nodes": nodes, "meshes": meshes, "materials": gmats, "accessors": buf.accessors, "bufferViews": buf.views}
    if skin is not None:
        doc["skins"] = [skin]
    if animations:
        doc["animations"] = animations
    if gcams:
        doc["cameras"] = gcams
    if images:
        doc["images"] = [{"uri": u} for u in images]
        doc["textures"] = textures
    used = set()
    if any("VRMC_materials_mtoon" in (m.get("extensions") or {}) for m in gmats):
        used.add("VRMC_materials_mtoon")
    if vrm is not None:
        if skel is None:
            raise ValueError("VRM export: the garment needs its skin weights and skeleton (Garment Finish > Rig)")
        hb = humanoid(skel["names"])
        missing = [b for b in VRM_REQUIRED if b not in hb]
        if missing:
            raise ValueError("VRM export: the skeleton lacks the humanoid bones %s" % ", ".join(missing))
        meta = dict({"name": "velvet garment", "version": "1.0", "authors": ["velvet"], "licenseUrl": "https://vrm.dev/licenses/1.0/",
                     "avatarPermission": "onlyAuthor", "commercialUsage": "personalNonProfit", "allowExcessivelyViolentUsage": False,
                     "allowExcessivelySexualUsage": False, "allowPoliticalOrReligiousUsage": False, "allowAntisocialOrHateUsage": False,
                     "creditNotation": "required", "allowRedistribution": False, "modification": "prohibited"}, **(vrm.get("meta") or {}))
        if vrm0:
            doc.setdefault("extensions", {})["VRM"] = {
                "exporterVersion": "velvet", "specVersion": "0.0",
                "meta": {"title": meta["name"], "version": meta["version"], "author": ", ".join(meta["authors"]), "allowedUserName": "OnlyAuthor",
                         "violentUssageName": "Disallow", "sexualUssageName": "Disallow", "commercialUssageName": "Disallow", "licenseName": "Other",
                         "otherLicenseUrl": meta["licenseUrl"]},
                "humanoid": {"humanBones": [{"bone": _vrm0_bone(b), "node": int(i), "useDefaultValues": True} for b, i in hb.items()],
                             "armStretch": 0.05, "legStretch": 0.05, "upperArmTwist": 0.5, "lowerArmTwist": 0.5, "upperLegTwist": 0.5,
                             "lowerLegTwist": 0.5, "feetSpacing": 0, "hasTranslationDoF": False},
                "firstPerson": {"firstPersonBone": int(hb["head"]), "firstPersonBoneOffset": {"x": 0, "y": 0.06, "z": 0}, "meshAnnotations": [],
                                "lookAtTypeName": "Bone"},
                "blendShapeMaster": {"blendShapeGroups": []}, "secondaryAnimation": {"boneGroups": [], "colliderGroups": []},
                "materialProperties": [{"name": m["name"], "shader": "VRM/MToon", "renderQueue": 2000, "floatProperties": {}, "vectorProperties": {},
                                        "textureProperties": {}, "keywordMap": {}, "tagMap": {"RenderType": "Opaque"}} for m in gmats]}
            used.add("VRM")
        else:
            doc.setdefault("extensions", {})["VRMC_vrm"] = {"specVersion": "1.0", "meta": meta,
                                                            "humanoid": {"humanBones": {b: {"node": int(i)} for b, i in hb.items()}}}
            used.add("VRMC_vrm")
    if used:
        doc["extensionsUsed"] = sorted(used)
    blob = bytes(buf.blob)
    if glb:
        doc["buffers"] = [{"byteLength": len(blob)}]
        js = json.dumps(doc, separators=(",", ":")).encode()
        js += b" " * ((-len(js)) % 4)
        blob += b"\0" * ((-len(blob)) % 4)
        total = 12 + 8 + len(js) + 8 + len(blob)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, total))
            f.write(struct.pack("<I4s", len(js), b"JSON") + js)
            f.write(struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    else:
        binname = os.path.splitext(os.path.basename(path))[0] + ".bin"
        with open(os.path.join(base_dir, binname), "wb") as f:
            f.write(blob)
        doc["buffers"] = [{"uri": binname, "byteLength": len(blob)}]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1)
    return path


def _vrm0_bone(b):
    """VRM 0.x bone names: as 1.0's but the thumbs are Proximal / Intermediate / Distal."""
    m = re.match(r"(left|right)Thumb(Metacarpal|Proximal|Distal)$", b)
    if m:
        return "%sThumb%s" % (m.group(1), {"Metacarpal": "Proximal", "Proximal": "Intermediate", "Distal": "Distal"}[m.group(2)])
    return b


_COMP = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_gltf(path):
    """A .gltf / .glb / .vrm: {"doc", "accessor"(i) -> array, "world" (node world row-vector matrices), "meshes":
    [{"name", "node", "P", "N", "uv", "J", "Wt", "tris", "material" names per triangle}], "skin": {"names",
    "parent", "ibm"} or None, "cameras": [{"name", "world", "fov"}], "animations": [...], "humanoid": {bone: joint name},
    "vrm_meta"}."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:4] == b"glTF":
        n = struct.unpack("<I", b[12:16])[0]
        doc = json.loads(b[20:20 + n])
        o = 20 + n
        blobs = [b[o + 8:o + 8 + struct.unpack("<I", b[o:o + 4])[0]]] if o < len(b) else [b""]
    else:
        doc = json.loads(b.decode("utf-8"))
        blobs = []
        for bf in doc.get("buffers") or []:
            with open(os.path.join(os.path.dirname(os.path.abspath(path)), bf["uri"]), "rb") as f:
                blobs.append(f.read())

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        w = _WIDTH[a["type"]]
        dt = np.dtype(_COMP[a["componentType"]])
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride")
        if stride and stride != dt.itemsize * w:
            raw = np.frombuffer(blobs[v["buffer"]], dtype=np.uint8)
            rows = [np.frombuffer(raw[start + k * stride:start + k * stride + dt.itemsize * w].tobytes(), dtype=dt) for k in range(a["count"])]
            return np.array(rows).reshape(a["count"], w)
        return np.frombuffer(blobs[v["buffer"]], dtype=dt, count=a["count"] * w, offset=start).reshape(a["count"], w)
    nodes = doc.get("nodes") or []
    parent = np.full(len(nodes), -1, dtype=np.int64)
    for i, nd in enumerate(nodes):
        for c in nd.get("children") or ():
            parent[c] = i

    def local(nd):
        if "matrix" in nd:
            return np.array(nd["matrix"], dtype=float).reshape(4, 4)        # column-major column-vector = row-major row-vector
        L = np.eye(4)
        q = nd.get("rotation", [0, 0, 0, 1])
        s = nd.get("scale", [1, 1, 1])
        L[:3, :3] = (_quat_matrix(q) * np.array(s)[None, :]).T
        L[3, :3] = nd.get("translation", [0, 0, 0])
        return L
    world = np.zeros((len(nodes), 4, 4))
    done = np.zeros(len(nodes), bool)

    def wof(i):
        if not done[i]:
            world[i] = local(nodes[i]) @ (wof(parent[i]) if parent[i] >= 0 else np.eye(4))
            done[i] = True
        return world[i]
    for i in range(len(nodes)):
        wof(i)
    mats = [m.get("name", "") for m in doc.get("materials") or []]
    meshes = []
    for ni, nd in enumerate(nodes):
        if "mesh" not in nd:
            continue
        mesh = doc["meshes"][nd["mesh"]]
        P, Nn, UV, J, Wt, tris, tmat, base = [], [], [], [], [], [], [], 0
        seen = {}
        for pr in mesh["primitives"]:
            at = pr["attributes"]
            key = tuple(sorted(at.items()))
            if key not in seen:
                seen[key] = base
                p = acc(at["POSITION"]).astype(float)
                P.append(p)
                Nn.append(acc(at["NORMAL"]).astype(float) if "NORMAL" in at else np.zeros_like(p))
                UV.append(acc(at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else np.zeros((len(p), 2)))
                J.append(acc(at["JOINTS_0"]).astype(int) if "JOINTS_0" in at else np.zeros((len(p), 4), int))
                Wt.append(acc(at["WEIGHTS_0"]).astype(float) if "WEIGHTS_0" in at else np.zeros((len(p), 4)))
                base += len(p)
            off = seen[key]
            idx = acc(pr["indices"]).ravel().astype(np.int64) + off
            tris.append(idx.reshape(-1, 3))
            tmat += [mats[pr["material"]] if "material" in pr else ""] * (len(idx) // 3)
        UVa = np.vstack(UV)
        UVa[:, 1] = 1.0 - UVa[:, 1]
        meshes.append({"name": nd.get("name", mesh.get("name", "")), "node": ni, "P": np.vstack(P), "N": np.vstack(Nn), "uv": UVa,
                       "J": np.vstack(J), "Wt": np.vstack(Wt), "tris": np.vstack(tris), "material": tmat, "skin": nd.get("skin"),
                       "targets": len(mesh["primitives"][0].get("targets") or [])})
    skin = None
    if doc.get("skins"):
        sk = doc["skins"][0]
        jn = sk["joints"]
        pos = {n: k for k, n in enumerate(jn)}
        skin = {"names": [nodes[j].get("name", "joint%d" % j) for j in jn], "nodes": jn,
                "parent": np.array([pos.get(int(parent[j]), -1) for j in jn]), "world": world[jn],
                "ibm": acc(sk["inverseBindMatrices"]).reshape(-1, 4, 4).astype(float) if "inverseBindMatrices" in sk else None}
    cams = []
    for i, nd in enumerate(nodes):
        if "camera" in nd:
            c = doc["cameras"][nd["camera"]]
            cams.append({"name": nd.get("name", c.get("name", "")), "world": world[i], "fov": math.degrees(c.get("perspective", {}).get("yfov", 0.8)),
                         "main": bool((nd.get("extras") or {}).get("velvet_main_camera"))})
    anims = []
    for an in doc.get("animations") or []:
        ch = []
        for c in an["channels"]:
            s = an["samplers"][c["sampler"]]
            ch.append({"node": c["target"]["node"], "path": c["target"]["path"], "times": acc(s["input"]).ravel().astype(float),
                       "values": acc(s["output"]).astype(float)})
        anims.append({"name": an.get("name", ""), "channels": ch})
    ext = doc.get("extensions") or {}
    hum, meta = {}, None
    if "VRMC_vrm" in ext:
        hum = {b: nodes[v["node"]].get("name") for b, v in ext["VRMC_vrm"]["humanoid"]["humanBones"].items()}
        meta = ext["VRMC_vrm"]["meta"]
    elif "VRM" in ext:
        hum = {h["bone"]: nodes[h["node"]].get("name") for h in ext["VRM"]["humanoid"]["humanBones"]}
        meta = ext["VRM"]["meta"]
    return {"doc": doc, "world": world, "parent": parent, "meshes": meshes, "skin": skin, "cameras": cams, "animations": anims,
            "humanoid": hum, "vrm_meta": meta, "materials": mats}


def gltf_pose(data, t):
    """World matrices of the skin's joints at time t of the first animation (LINEAR)."""
    doc, nodes = data["doc"], data["doc"]["nodes"]
    over = {}
    for an in data["animations"][:1]:
        for c in an["channels"]:
            if c["path"] not in ("translation", "rotation"):
                continue
            T, V = c["times"], c["values"]
            k = int(np.clip(np.searchsorted(T, t) - 1, 0, max(0, len(T) - 2)))
            a = 0.0 if len(T) < 2 else float(np.clip((t - T[k]) / max(T[k + 1] - T[k], 1e-12), 0, 1))
            v = V[k] * (1 - a) + V[min(k + 1, len(V) - 1)] * a
            if c["path"] == "rotation":
                v = v / np.linalg.norm(v)
            over.setdefault(c["node"], {})[c["path"]] = v
    parent = data["parent"]
    world = {}

    def local(i):
        nd = dict(nodes[i])
        nd.update({k: list(v) for k, v in over.get(i, {}).items()})
        L = np.eye(4)
        L[:3, :3] = (_quat_matrix(nd.get("rotation", [0, 0, 0, 1])) * np.array(nd.get("scale", [1, 1, 1]))[None, :]).T
        L[3, :3] = nd.get("translation", [0, 0, 0])
        return L

    def wof(i):
        if i not in world:
            world[i] = local(i) @ (wof(parent[i]) if parent[i] >= 0 else np.eye(4))
        return world[i]
    return np.array([wof(j) for j in data["skin"]["nodes"]])


# ==== USD
def write_usd(path, objs, skel=None, anim=None, frames_P=None, M=None, fps=24.0, mats=None, up="y", unit="m"):
    """USD (.usd / .usda / .usdc; .usdz: a .usdc packed with UsdUtils): a Mesh per object under /garment (points
    time-sampled over frames_P {object index: [(frame, P)]}), faceVarying st, normals, displayColor, a
    UsdPreviewSurface material per slot (garment_material's values as velvet:*), and with skel a UsdSkel (Skeleton
    with bind / rest transforms, SkelAnimation over anim, skinned objects' joint indices / weights).  -> path."""
    from pxr import Usd, UsdGeom, UsdShade, UsdSkel, Sdf, Gf, Vt
    import garment_material as gm
    M = np.eye(4) if M is None else M
    ext = os.path.splitext(path)[1].lower()
    target = path if ext != ".usdz" else os.path.splitext(path)[0] + "_usdz.usdc"
    if os.path.exists(target):
        os.remove(target)
    stage = Usd.Stage.CreateNew(target)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0 / UNITS[unit])
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z if up == "z" else UsdGeom.Tokens.y)
    allm = dict(mats or {})
    for o in objs:
        for k, v in (o.get("mats") or {}).items():
            allm.setdefault(k, v)
    root_path = "/garment"
    if skel is not None:
        root = UsdSkel.Root.Define(stage, root_path)
    else:
        root = UsdGeom.Xform.Define(stage, root_path)
    stage.SetDefaultPrim(root.GetPrim())
    if frames_P:
        fr = [f for f, _ in next(iter(frames_P.values()))]
        stage.SetStartTimeCode(fr[0]); stage.SetEndTimeCode(fr[-1])
    stage.SetTimeCodesPerSecond(float(fps)); stage.SetFramesPerSecond(float(fps))
    R = M[:3, :3] / np.linalg.norm(M[:3, :3], axis=0, keepdims=True)
    skel_prim, jpaths = None, None
    if skel is not None:
        names, parent = skel["names"], skel["parent"]
        safe = [re.sub(r"[^A-Za-z0-9_]", "_", n) or "j" for n in names]
        jpaths = []
        for j in range(len(names)):
            chain, k = [], j
            while k >= 0:
                chain.append(safe[k]); k = parent[k]
            jpaths.append("/".join(chain[::-1]))
        skel_prim = UsdSkel.Skeleton.Define(stage, root_path + "/skeleton")
        skel_prim.CreateJointsAttr(Vt.TokenArray(jpaths))
        skel_prim.CreateJointNamesAttr(Vt.TokenArray(list(names)))
        Wb = _conj(skel["bind"], M)
        mat = lambda X: Gf.Matrix4d(*[float(x) for x in X.ravel()])
        skel_prim.CreateBindTransformsAttr(Vt.Matrix4dArray([mat(X) for X in Wb]))
        skel_prim.CreateRestTransformsAttr(Vt.Matrix4dArray([mat(X) for X in _local(Wb, parent)]))
        UsdSkel.BindingAPI.Apply(root.GetPrim())
        if anim:
            sa = UsdSkel.Animation.Define(stage, root_path + "/skeleton/anim")
            sa.CreateJointsAttr(Vt.TokenArray(jpaths))
            ta, ra, sca = sa.CreateTranslationsAttr(), sa.CreateRotationsAttr(), sa.CreateScalesAttr()
            for f, W in anim:
                L = _local(_conj(W, M), parent)
                T_, Q, S = zip(*[_trs(x) for x in L])
                ta.Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, t)) for t in T_]), f)
                ra.Set(Vt.QuatfArray([Gf.Quatf(float(q[3]), float(q[0]), float(q[1]), float(q[2])) for q in Q]), f)
                sca.Set(Vt.Vec3hArray([Gf.Vec3h(*map(float, s)) for s in S]), f)
            UsdSkel.BindingAPI(skel_prim.GetPrim()).CreateAnimationSourceRel().SetTargets([sa.GetPath()])
            UsdSkel.BindingAPI.Apply(skel_prim.GetPrim()).CreateAnimationSourceRel().SetTargets([sa.GetPath()])
    for oi, o in enumerate(objs):
        nm = "mesh" if o["name"] == "garment" else (re.sub(r"[^A-Za-z0-9_]", "_", o["name"]) or "mesh%d" % oi)
        mesh = UsdGeom.Mesh.Define(stage, "%s/%s" % (root_path, nm))
        P = _apply(M, o["P"])
        pa = mesh.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, p)) for p in P]))
        if frames_P and oi in frames_P:
            for f, Pf in frames_P[oi]:
                pa.Set(Vt.Vec3fArray([Gf.Vec3f(*map(float, p)) for p in _apply(M, Pf)]), f)
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray([len(f) for f in o["faces"]]))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray([int(i) for f in o["faces"] for i in f]))
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        mesh.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, P.min(0))), Gf.Vec3f(*map(float, P.max(0)))]))
        pv = UsdGeom.PrimvarsAPI(mesh)
        if o["uv"] is not None:
            pv.CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.faceVarying).Set(
                Vt.Vec2fArray([Gf.Vec2f(float(u[0]), float(u[1])) for us in o["uv"] for u in us]))
        if o["N"] is not None:
            mesh.CreateNormalsAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, n @ R)) for ns in o["N"] for n in ns]))
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
        if o.get("Cd") is not None:
            pv.CreatePrimvar("displayColor", Sdf.ValueTypeNames.Color3fArray, UsdGeom.Tokens.vertex).Set(
                Vt.Vec3fArray([Gf.Vec3f(*map(float, c)) for c in o["Cd"]]))
        if skel is not None and o.get("W") is not None:
            col = {n: i for i, n in enumerate(skel["names"])}
            Wf = np.zeros((len(o["P"]), len(skel["names"])))
            for k, n in enumerate(o["joints"]):
                if n in col:
                    Wf[:, col[n]] += o["W"][:, k]
            top = np.argsort(-Wf, axis=1)[:, :4]
            wt = np.take_along_axis(Wf, top, axis=1)
            wt /= np.maximum(wt.sum(1, keepdims=True), 1e-12)
            b = UsdSkel.BindingAPI.Apply(mesh.GetPrim())
            b.CreateJointIndicesPrimvar(False, 4).Set(Vt.IntArray([int(x) for x in top.ravel()]))
            b.CreateJointWeightsPrimvar(False, 4).Set(Vt.FloatArray([float(x) for x in wt.ravel()]))
            b.CreateGeomBindTransformAttr(Gf.Matrix4d(1.0))
            b.CreateSkeletonRel().SetTargets([skel_prim.GetPath()])
        for slot in dict.fromkeys(o["slot"]):
            m = gm.complete(allm.get(slot) or {})
            sn = gm.safe(slot)
            sub = UsdGeom.Subset.Define(stage, "%s/%s/%s" % (root_path, nm, sn))
            sub.CreateElementTypeAttr(UsdGeom.Tokens.face)
            sub.CreateFamilyNameAttr("materialBind")
            sub.CreateIndicesAttr(Vt.IntArray([i for i, s in enumerate(o["slot"]) if s == slot]))
            mp = "%s/materials/%s" % (root_path, sn)
            mat_ = UsdShade.Material.Get(stage, mp)
            if not mat_:
                mat_ = UsdShade.Material.Define(stage, mp)
                sh = UsdShade.Shader.Define(stage, mp + "/surface")
                sh.CreateIdAttr("UsdPreviewSurface")
                sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*m["color"]))
                sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(float(m["roughness"]))
                sh.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(float(m["metallic"]))
                sh.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(float(m["opacity"]))
                mat_.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
                if m.get("texture"):
                    rd = UsdShade.Shader.Define(stage, mp + "/st")
                    rd.CreateIdAttr("UsdPrimvarReader_float2")
                    rd.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
                    rd.CreateOutput("result", Sdf.ValueTypeNames.Float2)
                    tx = UsdShade.Shader.Define(stage, mp + "/diffuse_tex")
                    tx.CreateIdAttr("UsdUVTexture")
                    tx.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(m["texture"])
                    tx.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(rd.ConnectableAPI(), "result")
                    tx.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
                    sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(tx.ConnectableAPI(), "rgb")
                prim = mat_.GetPrim()
                prim.CreateAttribute("velvet:type", Sdf.ValueTypeNames.String).Set(m["type"])
                for k, v in m["mtoon"].items():
                    if isinstance(v, (list, tuple)):
                        prim.CreateAttribute("velvet:mtoon:" + k, Sdf.ValueTypeNames.Float3).Set(Gf.Vec3f(*map(float, v)))
                    elif isinstance(v, str):
                        prim.CreateAttribute("velvet:mtoon:" + k, Sdf.ValueTypeNames.String).Set(v)
                    elif isinstance(v, (int, float)):
                        prim.CreateAttribute("velvet:mtoon:" + k, Sdf.ValueTypeNames.Float).Set(float(v))
                prim.SetCustomDataByKey("velvet", json.dumps(m, sort_keys=True))
            UsdShade.MaterialBindingAPI.Apply(sub.GetPrim()).Bind(mat_)
    stage.GetRootLayer().Save()
    if ext == ".usdz":
        from pxr import UsdUtils
        if os.path.exists(path):
            os.remove(path)
        ok = UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(target), path)
        if not ok:
            raise RuntimeError("usdz packing failed: %s" % path)
        os.remove(target)
    return path


def read_usd(path, time=None):
    """A USD file through pxr: {"meshes": [{"path", "P" (at time, default: the default value), "counts", "indices",
    "st", "normals", "displayColor", "joint_indices", "joint_weights", "times"}], "skeleton": {"joints", "names",
    "bind", "rest"} or None, "anim_times", "materials", "up", "meters", "fps"}."""
    from pxr import Usd, UsdGeom, UsdSkel, UsdShade
    stage = Usd.Stage.Open(path)
    tc = Usd.TimeCode.Default() if time is None else Usd.TimeCode(time)
    out = {"meshes": [], "skeleton": None, "materials": [], "up": UsdGeom.GetStageUpAxis(stage), "meters": UsdGeom.GetStageMetersPerUnit(stage),
           "fps": stage.GetTimeCodesPerSecond(), "range": (stage.GetStartTimeCode(), stage.GetEndTimeCode())}
    for prim in stage.Traverse():
        if prim.IsA(UsdGeom.Mesh):
            m = UsdGeom.Mesh(prim)
            pv = UsdGeom.PrimvarsAPI(m)
            st = pv.GetPrimvar("st")
            dc = pv.GetPrimvar("displayColor")
            ji, jw = pv.GetPrimvar("skel:jointIndices"), pv.GetPrimvar("skel:jointWeights")
            out["meshes"].append({"path": str(prim.GetPath()), "P": np.array(m.GetPointsAttr().Get(tc), dtype=float),
                                  "counts": np.array(m.GetFaceVertexCountsAttr().Get()), "indices": np.array(m.GetFaceVertexIndicesAttr().Get()),
                                  "st": np.array(st.Get(), dtype=float) if st and st.HasValue() else None,
                                  "normals": np.array(m.GetNormalsAttr().Get(), dtype=float) if m.GetNormalsAttr().HasValue() else None,
                                  "displayColor": np.array(dc.Get(), dtype=float) if dc and dc.HasValue() else None,
                                  "joint_indices": np.array(ji.Get()) if ji and ji.HasValue() else None,
                                  "joint_weights": np.array(jw.Get()) if jw and jw.HasValue() else None,
                                  "times": list(m.GetPointsAttr().GetTimeSamples())})
        elif prim.IsA(UsdSkel.Skeleton):
            s = UsdSkel.Skeleton(prim)
            out["skeleton"] = {"joints": list(s.GetJointsAttr().Get()), "names": list(s.GetJointNamesAttr().Get() or []),
                               "bind": np.array([np.array(x) for x in s.GetBindTransformsAttr().Get()]),
                               "rest": np.array([np.array(x) for x in s.GetRestTransformsAttr().Get()])}
        elif prim.IsA(UsdSkel.Animation):
            a = UsdSkel.Animation(prim)
            out["anim_times"] = list(a.GetTranslationsAttr().GetTimeSamples())
            out["anim"] = a
        elif prim.IsA(UsdShade.Material):
            out["materials"].append(prim.GetName())
    out["stage"] = stage
    return out


def usd_skel_world(data, time):
    """Skeleton-space matrices (J,4,4) of the USD skeleton posed by its animation at time (UsdSkel's evaluation)."""
    from pxr import Usd, UsdSkel
    stage = data["stage"]
    cache = UsdSkel.Cache()
    for prim in stage.Traverse():
        if prim.IsA(UsdSkel.Root):
            cache.Populate(UsdSkel.Root(prim), Usd.TraverseInstanceProxies())
    for prim in stage.Traverse():
        if prim.IsA(UsdSkel.Skeleton):
            q = cache.GetSkelQuery(UsdSkel.Skeleton(prim))
            return np.array([np.array(x) for x in q.ComputeJointSkelTransforms(Usd.TimeCode(time))])
    return None


# ==== Houdini ROPs (FBX, Alembic) over a temporary network
def _arrays_geo(o, M=None, P=None, packed=True):
    """An object as a hou.Geometry: polygons (Houdini's winding), vertex uv / N, prim name / material_slot /
    shop_materialpath, point Cd, and its capture (packed into boneCapture when packed)."""
    import garment_material as gm
    import garment_rig
    M = np.eye(4) if M is None else M
    R = M[:3, :3] / np.linalg.norm(M[:3, :3], axis=0, keepdims=True)
    g = hou.Geometry()
    X = _apply(M, o["P"] if P is None else P)
    g.createPoints([tuple(map(float, p)) for p in X])
    for a in ("name", "material_slot", "shop_materialpath", "fbx_material_name", "panel"):
        g.addAttrib(hou.attribType.Prim, a, "")
    polys = g.createPolygons([tuple(f[::-1]) for f in o["faces"]])
    g.setPrimStringAttribValues("name", [o["name"]] * len(polys))
    g.setPrimStringAttribValues("material_slot", list(o["slot"]))
    g.setPrimStringAttribValues("shop_materialpath", [gm.mat_path(s) for s in o["slot"]])
    g.setPrimStringAttribValues("fbx_material_name", [gm.safe(s) for s in o["slot"]])   # KineFX FBX Character Output names the materials by it
    g.setPrimStringAttribValues("panel", [p or o["name"] for p in o["panel"]])
    if o["uv"] is not None:
        g.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
        g.setVertexFloatAttribValues("uv", [float(x) for uv in o["uv"] for u in uv[::-1] for x in (u[0], u[1], 0.0)])
    if o["N"] is not None:
        g.addAttrib(hou.attribType.Vertex, "N", (0.0, 0.0, 0.0))
        g.setVertexFloatAttribValues("N", [float(x) for ns in o["N"] for n in ns[::-1] for x in (n @ R)])
    if o.get("Cd") is not None:
        g.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
        g.setPointFloatAttribValuesFromString("Cd", np.asarray(o["Cd"], dtype=np.float32).tobytes(), hou.numericData.Float32)
    if o.get("W") is not None and o.get("joints"):
        garment_rig.write_capture(g, o["W"], o["joints"], _conj(o["bind"], M))
        if packed:
            out = hou.Geometry()
            hou.sopNodeTypeCategory().nodeVerb("captureattribpack").execute(out, [g])
            return out
    return g


def _skel_geo(names, W, parent, M=None):
    """A KineFX skeleton geometry: a point per joint (name, transform 3x3, P), a polyline per parent - child."""
    M = np.eye(4) if M is None else M
    Wm = _conj(W, M)
    g = hou.Geometry()
    g.createPoints([tuple(map(float, x[3, :3])) for x in Wm])
    g.addAttrib(hou.attribType.Point, "name", "")
    g.addAttrib(hou.attribType.Point, "transform", tuple([0.0] * 9))
    g.setPointStringAttribValues("name", list(names))
    R = Wm[:, :3, :3] / np.linalg.norm(Wm[:, :3, :3], axis=2, keepdims=True)
    g.setPointFloatAttribValuesFromString("transform", R.astype(np.float32).tobytes(), hou.numericData.Float32)
    for j, p in enumerate(parent):
        if p >= 0:
            pl = g.createPolygon(is_closed=False)
            pl.addVertex(g.point(int(p))); pl.addVertex(g.point(j))
    return g


def _temp_net(key):
    import tempfile
    obj = hou.node("/obj").createNode("geo", "velvet_export_tmp")
    for c in obj.children():
        c.destroy()
    obj.setUserData("velvet_export_dir", tempfile.mkdtemp(prefix="velvet_export_"))
    return obj


def _frames_node(net, role, seq):
    """A File SOP reading the geometry of each frame ({frame: hou.Geometry}) from .bgeo files of a temporary folder
    (one file when every frame has the same geometry): the ROPs that write the frames cook it frame by frame."""
    d = net.userData("velvet_export_dir")
    fs = sorted(seq)
    n = net.createNode("file", role)
    if len({id(seq[f]) for f in fs}) == 1:
        p = os.path.join(d, "%s.bgeo.sc" % role).replace("\\", "/")
        seq[fs[0]].saveToFile(p)
        n.parm("file").set(p)
    else:
        for f in fs:
            seq[f].saveToFile(os.path.join(d, "%s.%04d.bgeo.sc" % (role, f)))
        n.parm("file").set(os.path.join(d, role).replace("\\", "/") + ".$F4.bgeo.sc")
    return n


def _step(frames):
    """The step of an evenly spaced frame list (the ROPs write frames[0] .. frames[-1] by it)."""
    return int(frames[1] - frames[0]) if len(frames) > 1 else 1


def _drop_net(net):
    import shutil
    d = net.userData("velvet_export_dir")
    for k in ("velvet_export_rop", "velvet_export_extra"):
        n = hou.node(net.userData(k)) if net.userData(k) else None
        if n is not None:
            n.destroy()
    net.destroy()
    if d:
        shutil.rmtree(d, ignore_errors=True)


def write_fbx(path, objs, skel=None, anim=None, frames_P=None, M=None, mats=None):
    """FBX by Houdini's writers.  Rigged (skel and the objects' weights): KineFX ROP FBX Character Output with the
    skin (input 0), the bind skeleton (input 1) and the animated one (input 2) over anim's frames.  Else ROP FBX
    Output of the objects (name per object; frames_P: their points per frame as a vertex cache).  Materials: Houdini
    materials of the slots (their names reach the FBX) and <path>.materials.json.  -> [files]."""
    import garment_material as gm
    M = np.eye(4) if M is None else M
    allm = dict(mats or {})
    for o in objs:
        for k, v in (o.get("mats") or {}).items():
            allm.setdefault(k, v)
    gm.build_materials({s: allm.get(s) or {} for o in objs for s in dict.fromkeys(o["slot"])})
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    net = _temp_net("fbx")
    try:
        frames = [f for f, _ in anim] if anim else ([f for f, _ in next(iter(frames_P.values()))] if frames_P else [int(round(hou.frame()))])
        rigged = skel is not None and all(o.get("W") is not None for o in objs if o["kind"] != "avatar")
        if rigged:
            geo = hou.Geometry()
            for o in objs:
                if o.get("W") is not None:
                    geo.merge(_arrays_geo(o, M))
            bind = _skel_geo(skel["names"], skel["bind"], skel["parent"], M)
            a = _frames_node(net, "skin", {f: geo for f in frames})
            b = _frames_node(net, "bind", {f: bind for f in frames})
            c = _frames_node(net, "anim", {f: _skel_geo(skel["names"], W, skel["parent"], M) for f, W in (anim or [(frames[0], skel["bind"])])})
            rop = net.createNode("kinefx::rop_fbxcharacteroutput", "fbx_out")
            rop.setInput(0, a); rop.setInput(1, b); rop.setInput(2, c)
            rop.parm("outputfilepath").set(path)
            rop.parm("cliprangemode").set("normal" if len(frames) > 1 else "off")
            if len(frames) > 1:
                rop.parmTuple("f").deleteAllKeyframes()
                rop.parmTuple("f").set((frames[0], frames[-1], _step(frames)))
            rop.parm("execute").pressButton()
        elif len(frames) == 1:                             # static: ROP FBX Output, one FBX object per `name`
            g = hou.Geometry()
            for oi, o in enumerate(objs):
                P = dict(frames_P.get(oi, [])).get(frames[0]) if frames_P else None
                g.merge(_arrays_geo(o, M, P, packed=False))
            a = _frames_node(net, "geo", {frames[0]: g})
            rop = net.createNode("rop_fbx", "fbx_out")
            rop.setInput(0, a)
            rop.parm("sopoutput").set(path)
            rop.parm("buildfrompath").set(1); rop.parm("pathattrib").set("name")
            rop.parm("execute").pressButton()
        else:
            # animated: ROP FBX Output writes a vertex cache only without "build hierarchy from path", so each object
            # is its own Geometry object (named after it) under a subnet, written by the object-level FBX ROP with
            # their points over the range as a vertex cache (a folder <path without .fbx>.fpc beside it, a Maya .mc per
            # object).
            sub = hou.node("/obj").createNode("subnet", "velvet_export_objs")
            net.setUserData("velvet_export_extra", sub.path())
            used = set()
            for oi, o in enumerate(objs):
                nm = re.sub(r"[^A-Za-z0-9_]", "_", o["name"]) or "object"
                nm = nm if not nm[0].isdigit() else "_" + nm
                while nm in used:
                    nm += "_"
                used.add(nm)
                per = {f: _arrays_geo(o, M, dict(frames_P.get(oi, [])).get(f), packed=False) for f in frames}
                _frames_node(net, nm, per)
                ob = sub.createNode("geo", nm)
                fl = ob.createNode("file", "frames")
                fl.parm("file").set(os.path.join(net.userData("velvet_export_dir"), nm).replace("\\", "/") + ".$F4.bgeo.sc")
            rop = hou.node("/out").createNode("filmboxfbx", "velvet_export_fbx")
            net.setUserData("velvet_export_rop", rop.path())
            rop.parm("sopoutput").set(path)
            rop.parm("startnode").set(sub.path())
            rop.parm("createsubnetroot").set(0)
            rop.parm("trange").set("normal")
            rop.parmTuple("f").deleteAllKeyframes()
            rop.parmTuple("f").set((frames[0], frames[-1], _step(frames)))
            rop.parm("deformsasvcs").set(1)
            rop.render(frame_range=(frames[0], frames[-1], _step(frames)), verbose=False)
        if rop.errors():
            raise RuntimeError("FBX export: %s" % "; ".join(rop.errors()))
    finally:
        _drop_net(net)
    side = path + ".materials.json"
    with open(side, "w", encoding="utf-8") as f:
        json.dump({"velvet_materials": 1, "materials": {k: gm.complete(v) for k, v in allm.items()},
                   "mtoon": {k: gm.vrm_mtoon(gm.complete(v)) for k, v in allm.items() if gm.complete(v)["type"] == "toon"}}, f, indent=1)
    fpc = os.path.splitext(path)[0] + ".fpc"
    return [path, side] + ([fpc] if os.path.exists(fpc) else [])


def read_fbx(path, frame=None):
    """An FBX through KineFX FBX Character Import: (skin geometry (output 0), rest skeleton (output 1), animated
    skeleton (output 2) at `frame`) as hou.Geometry copies."""
    net = hou.node("/obj").createNode("geo", "velvet_fbx_read")
    try:
        n = net.createNode("kinefx::fbxcharacterimport")
        n.parm("fbxfile").set(path)
        out = []
        for k in range(3):
            g = hou.Geometry()
            src = n.geometryAtFrame(frame, k) if frame is not None else n.geometry(k)
            if src is not None:
                g.merge(src)
            out.append(g)
        return tuple(out)
    finally:
        net.destroy()


def write_abc(path, objs, frames_P, M=None):
    """Alembic (Ogawa) by ROP Alembic Output: the objects (one Alembic object per `name`), uv, N, Cd, materials'
    slots as a face set name; frames_P {object index: [(frame, P)]} over the range.  -> path."""
    M = np.eye(4) if M is None else M
    frames = [f for f, _ in next(iter(frames_P.values()))] if frames_P else [int(round(hou.frame()))]
    per = {}
    for f in frames:
        g = hou.Geometry()
        for oi, o in enumerate(objs):
            P = dict(frames_P.get(oi, [])).get(f) if frames_P else None
            g.merge(_arrays_geo(o, M, P, packed=False))
        for a in ("boneCapture_index", "boneCapture_data"):
            if g.findPointAttrib(a) is not None:
                g.findPointAttrib(a).destroy()
        per[f] = g
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    net = _temp_net("abc")
    try:
        a = _frames_node(net, "geo", per)
        rop = net.createNode("rop_alembic", "abc_out")
        rop.setInput(0, a)
        rop.parm("filename").set(path)
        rop.parm("build_from_path").set(1); rop.parm("path_attrib").set("name")
        rop.parm("facesets").set(1) if rop.parm("facesets") is not None else None
        if len(frames) > 1:
            rop.parm("trange").set("normal")
            rop.parmTuple("f").deleteAllKeyframes()
            rop.parmTuple("f").set((frames[0], frames[-1], _step(frames)))
        else:
            rop.parm("trange").set("off")
        rop.parm("execute").pressButton()
        if rop.errors():
            raise RuntimeError("Alembic export: %s" % "; ".join(rop.errors()))
    finally:
        _drop_net(net)
    return path


def read_abc(path, frame):
    """An Alembic file at a frame through the Alembic SOP (polygons, its attributes) as a hou.Geometry."""
    net = hou.node("/obj").createNode("geo", "velvet_abc_read")
    try:
        n = net.createNode("alembic")
        n.parm("fileName").set(path)
        n.parm("loadmode").set(1) if n.parm("loadmode") is not None else None   # unpacked polygons
        n.parm("frame").deleteAllKeyframes(); n.parm("frame").set(frame)
        g = hou.Geometry()
        g.merge(n.geometry())
        return g
    finally:
        net.destroy()


# ==== cameras
def cameras():
    """velvet's cameras: the /obj cameras made by add_camera (user data velvet_camera)."""
    return [n for n in hou.node("/obj").children() if n.type().name() == "cam" and n.userData("velvet_camera")]


def add_camera(name, position=(0.0, 1.0, 3.0), target=(0.0, 1.0, 0.0), fov=45.0, resolution=(1920, 1080)):
    """A camera at position looking at target (vertical field of view in degrees).  -> the cam node."""
    with hou.undos.group("velvet: Add Camera"):
        c = hou.node("/obj").createNode("cam", re.sub(r"[^A-Za-z0-9_]", "_", name) or "camera")
        c.setUserData("velvet_camera", "1")
        c.parmTuple("res").set(tuple(int(x) for x in resolution))
        set_camera_view(c, position, target, fov)
    return c


def set_camera_view(cam, position, target, fov):
    p, t = np.asarray(position, float), np.asarray(target, float)
    fwd = t - p
    fwd /= np.linalg.norm(fwd)
    z = -fwd                                              # Houdini cameras look down -z
    x = np.cross([0.0, 1.0, 0.0], z)
    if np.linalg.norm(x) < 1e-6:
        x = np.array([1.0, 0.0, 0.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    W = np.eye(4)
    W[0, :3], W[1, :3], W[2, :3], W[3, :3] = x, y, z, p
    cam.setWorldTransform(hou.Matrix4([float(v) for v in W.ravel()]))
    res = cam.parmTuple("res").eval()
    aspect = res[0] / float(res[1])
    ap = float(cam.evalParm("aperture"))                  # horizontal aperture (mm): focal from the vertical fov
    vap = ap / aspect
    cam.parm("focal").set(vap / (2 * math.tan(math.radians(fov) / 2)))


def camera_info(cam):
    """{"name", "world" (4,4 row-vector), "fov" (vertical degrees), "aspect", "near", "far", "main"}."""
    W = np.array(cam.worldTransform().asTuple(), dtype=float).reshape(4, 4)
    res = cam.parmTuple("res").eval()
    aspect = res[0] / float(res[1])
    vap = float(cam.evalParm("aperture")) / aspect
    fov = math.degrees(2 * math.atan(vap / (2 * float(cam.evalParm("focal")))))
    return {"name": cam.name(), "world": W, "fov": fov, "aspect": aspect, "near": float(cam.evalParm("near")), "far": float(cam.evalParm("far")),
            "main": main_camera() == cam.name()}


def set_main_camera(name):
    """The main camera (MD: Set as Main Camera): kept on /obj (user data velvet_main_camera) and looked through by the
    viewport when there is one."""
    c = hou.node("/obj/" + name)
    if c is None or c.type().name() != "cam":
        raise ValueError("no camera %s" % name)
    hou.node("/obj").setUserData("velvet_main_camera", name)
    if hou.isUIAvailable():
        sv = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
        if sv is not None:
            sv.curViewport().setCamera(c)
    return c


def main_camera():
    return hou.node("/obj").userData("velvet_main_camera") or ""


def delete_camera(name):
    c = hou.node("/obj/" + name)
    if c is not None:
        with hou.undos.group("velvet: Delete Camera"):
            c.destroy()
        if main_camera() == name:
            hou.node("/obj").destroyUserData("velvet_main_camera")
    return c is not None


def show_cameras(on):
    """Show Camera: the velvet cameras' display flags."""
    for c in cameras():
        c.setDisplayFlag(bool(on))
    return len(cameras())


def export_cameras_fbx(path, names=None):
    """The cameras (names; None: all velvet cameras) as FBX by the Filmbox FBX ROP.  -> path."""
    cams = [c for c in cameras() if names is None or c.name() in names]
    sub = hou.node("/obj").createNode("subnet", "velvet_camera_export")
    try:
        hou.copyNodesTo(cams, sub)
        for c, src in zip(sub.children(), cams):
            c.setWorldTransform(src.worldTransform())
        rop = hou.node("/out").createNode("filmboxfbx", "velvet_camera_fbx")
        try:
            rop.parm("startnode").set(sub.path())
            rop.parm("sopoutput").set(path)
            rop.parm("execute").pressButton()
            if rop.errors():
                raise RuntimeError("; ".join(rop.errors()))
        finally:
            rop.destroy()
    finally:
        sub.destroy()
    return path


def import_cameras_fbx(path):
    """The cameras of an FBX as velvet cameras (hou.hipFile.importFBX; the rest of the file is not imported).
    -> [cam nodes]."""
    sub, msg = hou.hipFile.importFBX(path, import_cameras=True, import_joints_and_skin=False, import_geometry=False, import_lights=False,
                                     import_animation=True, import_materials=False, import_nulls_as_subnets=False)
    out = []
    try:
        for c in sub.allSubChildren():
            if c.type().name() == "cam":
                W = c.worldTransform()
                n = hou.copyNodesTo([c], hou.node("/obj"))[0]
                n.setFirstInput(None)
                n.setWorldTransform(W)
                n.setUserData("velvet_camera", "1")
                out.append(n)
    finally:
        sub.destroy()
    return out


def import_cameras_gltf(path):
    """The cameras of a glTF / GLB as velvet cameras.  -> [cam nodes]."""
    data = read_gltf(path)
    out = []
    for c in data["cameras"]:
        n = hou.node("/obj").createNode("cam", re.sub(r"[^A-Za-z0-9_]", "_", c["name"]) or "camera")
        n.setUserData("velvet_camera", "1")
        W = c["world"]
        n.setWorldTransform(hou.Matrix4([float(v) for v in W.ravel()]))
        res = n.parmTuple("res").eval()
        aspect = res[0] / float(res[1])
        n.parm("focal").set(float(n.evalParm("aperture")) / aspect / (2 * math.tan(math.radians(c["fov"]) / 2)))
        if c.get("main"):
            hou.node("/obj").setUserData("velvet_main_camera", n.name())
        out.append(n)
    return out


# ==== Garment Finish: Export
def options_of(node):
    """The Export folder's values as opts."""
    ev = node.evalParm
    has = lambda p: node.parm(p) is not None
    o = dict(DEFAULT_OPTS)
    if not has("exportobjects"):
        return o
    o.update(select=ev("exportsel"), objects=ev("exportobjects"), weld=bool(ev("exportweld")), thick=bool(ev("exportthick")),
             uv=ev("exportuv"), merge=bool(ev("exportmerge")), mergedist=float(ev("mergedist")), trims=bool(ev("exporttrim")),
             avatar=bool(ev("exportavatar")), unit=ev("exportunit"), axis=ev("exportaxis"), colors=ev("exportcolors"),
             vrmversion=ev("vrmversion"), lines=bool(ev("exportlines")), skin=bool(ev("exportskin")), cameras=bool(ev("exportcameras")))
    if ev("exportrange") == "range":
        t = node.parmTuple("exportframes").eval()
        o["frames"] = (int(t[0]), int(t[1]), int(t[2]))
    return o


def export(node, path=None, fmt=None, opts=None):
    """Export (see the module doc) of a Garment Finish node.  -> {"files", "objects", "points", "frames", ...}."""
    ev = node.evalParm
    path = path or ev("exportpath")
    fmt = (fmt or ev("exportfmt")).lower()
    if fmt not in FORMATS:
        raise ValueError("export format: %s" % ", ".join(FORMATS))
    o = dict(options_of(node), **(opts or {}))
    fps = float(o.get("fps") or hou.fps())
    frames = frames_of(node, o)
    parts = _finish_parts(node, o)
    objs = objects_of(parts, o)
    if o.get("colors") in ("strain", "stress"):
        C = strain_colours(node, o["colors"])
        if C is not None:
            for ob in objs:
                if ob["kind"] == "avatar":
                    continue
                if ob.get("pieces"):
                    ob["Cd"] = np.vstack([C[src] if pi == 0 else np.ones((len(src), 3)) for pi, _, src in ob["pieces"]])
                elif ob["part"] == 0:
                    ob["Cd"] = C[ob["src"]]
    M = _xf_matrix(o["axis"], o["unit"])
    skel = skeleton_frames(node, frames) if o.get("skin", True) else None
    rigged = skel is not None and any(ob.get("W") is not None for ob in objs)
    anim = skel["anim"] if skel else None
    # the points of every object over the frames (posed by the skeleton where rigged: Garment Finish output 3)
    cache = {pi: {f: _part_points(p, f) for f in frames} for pi, p in enumerate(parts)}
    frames_P = {oi: [(f, object_points_at(ob, {pi: cache[pi][f] for pi in cache})) for f in frames] for oi, ob in enumerate(objs)}
    if not rigged:                                       # unrigged formats write the garment as it is at the (first) frame
        objs = [dict(ob, P=frames_P[oi][0][1], W=None) for oi, ob in enumerate(objs)]
    base = os.path.splitext(path)[0]
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    meta = {"velvet_export": 1, "format": fmt, "options": {k: v for k, v in o.items()}, "frames": [frames[0], frames[-1]], "fps": fps,
            "objects": [{"name": ob["name"], "kind": ob["kind"], "points": int(len(ob["P"])), "faces": len(ob["faces"]),
                         "materials": sorted(set(ob["slot"])), "merged": ob.get("merged", 0)} for ob in objs],
            "joints": list(skel["names"]) if rigged else [], "node": node.path()}
    files = []
    cams = [camera_info(c) for c in cameras()] if o.get("cameras", True) else []
    lines = internal_lines(node) if (o.get("lines", True) and fmt in ("obj", "objseq")) else None
    if fmt == "obj":
        objs_now = [dict(ob, P=frames_P[oi][0][1]) for oi, ob in enumerate(objs)]
        files = write_obj(path, objs_now, lines=lines, meta=meta, M=M)
    elif fmt == "objseq":
        for k, f in enumerate(frames):                     # one material library for the sequence, written with the first
            objs_f = [dict(ob, P=dict(frames_P[oi])[f]) for oi, ob in enumerate(objs)]
            files += write_obj("%s.%04d.obj" % (base, f), objs_f, M=M, mtl=base + ".mtl", write_mtl=(k == 0))
        with open(base + ".json", "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1, default=_json_default)
        files.append(base + ".json")
        if skel is not None:
            with open(base + "_bones.json", "w", encoding="utf-8") as fh:
                json.dump({"joints": list(skel["names"]), "parent": [int(x) for x in skel["parent"]], "fps": fps,
                           "bind": _conj(skel["bind"], M).tolist(),
                           "frames": [{"frame": f, "world": _conj(W, M).tolist()} for f, W in skel["anim"]]}, fh)
            files.append(base + "_bones.json")
    elif fmt in ("gltf", "glb", "vrm"):
        ext = {"gltf": ".gltf", "glb": ".glb", "vrm": ".vrm"}[fmt]
        p = path if os.path.splitext(path)[1].lower() == ext else base + ext
        vrm = {"version": o.get("vrmversion", "1")} if fmt == "vrm" else None
        objs_w = [ob for ob in objs if fmt != "vrm" or ob["kind"] != "avatar" or ob.get("W") is not None]
        morph = None
        if not rigged and frames_P and len(frames) > 1:
            morph = {oi: frames_P[oi] for oi in range(len(objs_w))}
        files = [write_gltf(p, objs_w, skel if rigged else None, anim if (rigged and len(frames) > 1) else None, cams, M, fps, vrm, morph)]
    elif fmt in ("usd", "usda", "usdc", "usdz"):
        p = path if (fmt == "usd" and os.path.splitext(path)[1].lower() in (".usd", ".usda", ".usdc")) else base + "." + fmt
        files = [write_usd(p, objs, skel if rigged else None, anim if rigged and len(frames) > 1 else None,
                           frames_P if (len(frames) > 1 and not rigged) else None, M, fps, up=o["axis"], unit=o["unit"])]
    elif fmt == "fbx":
        anim_f = anim
        if rigged and len(frames) > 1 and _step(frames) > 1:   # the character ROP keys every frame of the range
            anim_f = skeleton_frames(node, list(range(frames[0], frames[-1] + 1)))["anim"]
        fp_f = frames_P
        if not rigged and len(frames) > 1 and _step(frames) > 1:   # the vertex cache holds every frame of the range
            allf = list(range(frames[0], frames[-1] + 1))
            c2 = {pi: {f: cache[pi][f] if f in cache[pi] else _part_points(p, f) for f in allf} for pi, p in enumerate(parts)}
            fp_f = {oi: [(f, object_points_at(ob, {pi: c2[pi][f] for pi in c2})) for f in allf] for oi, ob in enumerate(objs)}
        files = write_fbx(base + ".fbx", objs, skel if rigged else None, anim_f if rigged else None, fp_f if not rigged and len(frames) > 1 else None, M)
        if cams:
            files.append(export_cameras_fbx(base + "_cameras.fbx"))
    elif fmt == "abc":
        files = [write_abc(base + ".abc", objs, frames_P, M)]
    elif fmt in ("pc2", "mdd", "mc"):
        for oi, ob in enumerate(objs):
            seq = frames_P[oi]
            A = np.array([_apply(M, P) for _, P in seq])
            stem = base if len(objs) == 1 else "%s_%s" % (base, re.sub(r"[^A-Za-z0-9_]", "_", ob["name"]))
            if fmt == "pc2":
                files.append(write_pc2(stem + ".pc2", A, frames[0], float(_step(frames))))
            elif fmt == "mdd":
                files.append(write_mdd(stem + ".mdd", A, [(f - frames[0]) / fps for f in frames]))
            else:
                files += write_mc(stem + ".mc", A, frames, fps, re.sub(r"[^A-Za-z0-9_]", "_", ob["name"]) + "Shape")
    meta["files"] = files
    return {"files": files, "objects": [ob["name"] for ob in objs], "points": int(sum(len(ob["P"]) for ob in objs)), "frames": frames,
            "rigged": bool(rigged), "meta": meta, "objs": objs, "skel": skel, "M": M, "frames_P": frames_P, "cameras": cams}


def export_from_parms(node):
    return export(node)


# ==== import
def _import_xf(axis, unit):
    return np.linalg.inv(_xf_matrix(axis, unit))


def import_obj(path, kind="garment", axis="y", unit="m", ground=False, name=None, fbx=None, skin="", base=None, frames=30, edge_length=None):
    """An OBJ into the scene (MD: File > Import > OBJ): kind avatar (a geometry object, colliding as an avatar
    would: Garment Avatar takes FBX, this a plain mesh), trim (a geometry object of the trims' parts), garment (its
    UV islands as Garment Pattern panels, sewn where the islands meet in 3D, placed where the OBJ has them:
    obj_to_garment), morph (a Morph Target: the OBJ's points as the blend target of `base`, a geometry with the same
    points, over `frames` frames).  axis / unit: the file's; ground: lowest point to y = 0.  -> {"node", ...}."""
    data = read_obj(path)
    M = _import_xf(axis, unit)
    title = name or re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0])
    if kind == "garment":
        return obj_to_garment(path, data, M, ground, title, fbx=fbx, skin=skin, edge_length=edge_length)
    geo = obj_geometry(data, M)
    if ground and geo.points():
        P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).copy()
        P[:, 1] -= P[:, 1].min()
        geo.setPointFloatAttribValuesFromString("P", P.tobytes(), hou.numericData.Float32)
    with hou.undos.group("Import OBJ %s" % title):
        obj = hou.node("/obj").createNode("geo", "%s_%s" % (kind, title))
        st = obj.createNode("stash", "obj_file")
        st.parm("stash").set(geo)
        last = st
        if kind == "trim":
            w = obj.createNode("attribwrangle", "trim_kind"); w.setInput(0, st); w.parm("class").set("primitive")
            w.parm("snippet").set('s@trimkind = "obj"; if (s@material_slot == "") s@material_slot = "trim_obj";')
            last = w
        elif kind == "avatar":
            w = obj.createNode("attribwrangle", "collider"); w.setInput(0, st); w.parm("class").set("primitive")
            w.parm("snippet").set('s@collider = opfullpath("..");')
            last = w
        elif kind == "morph":
            if base is None:
                raise ValueError("Morph Target: give the geometry (base) the OBJ's points morph it into")
            bn = obj.createNode("object_merge", "morph_base"); bn.parm("objpath1").set(base)
            bs = obj.createNode("blendshapes", "morph"); bs.setInput(0, bn); bs.setInput(1, st)
            if bn.geometry().intrinsicValue("pointcount") != geo.intrinsicValue("pointcount"):
                raise ValueError("Morph Target: %d points in the OBJ, %d in %s" % (geo.intrinsicValue("pointcount"), bn.geometry().intrinsicValue("pointcount"), base))
            p = bs.parm("blend1")
            f0 = hou.frame()
            p.setKeyframe(hou.Keyframe(0.0, hou.frameToTime(f0))); p.setKeyframe(hou.Keyframe(1.0, hou.frameToTime(f0 + frames)))
            last = bs
        out = obj.createNode("null", "OUT"); out.setInput(0, last)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        obj.layoutChildren()
    return {"node": obj.path(), "out": out.path(), "points": geo.intrinsicValue("pointcount"), "prims": geo.intrinsicValue("primitivecount")}


def obj_to_garment(path, data, M, ground, title, fbx=None, skin="", edge_length=None, corner_angle=35.0):
    """An OBJ garment as velvet patterns: each UV island (faces joined through shared uv corners) a panel, its outline
    the island's border in UV scaled to its 3D size (the island's 3D area over its UV area), corners where the border
    turns more than corner_angle degrees or meets another island; seams where two islands' borders share 3D edges;
    the 3D positions of the OBJ keep the panels where they were (the zprj placing).  -> make_chain's result."""
    import garment_zprj as gz
    V = _apply(M, data["v"])
    if ground and len(V):
        V = V.copy(); V[:, 1] -= V[:, 1].min()
    faces = [f for o in data["objects"] for f in o["faces"]]
    if not faces or not len(data["vt"]):
        raise ValueError("OBJ garment import: the OBJ needs faces with UVs")
    # 3D points welded by position (an OBJ may split them at its seams); uv corners by value (writers repeat a vt
    # for every face corner)
    rep = proximity_rep(V, 1e-6)
    UV, vt_of = np.unique(np.round(np.asarray(data["vt"], dtype=float), 6), axis=0, return_inverse=True)
    vt_of = np.asarray(vt_of).ravel()
    faces = [[(c[0], int(vt_of[c[1]]), c[2]) for c in f] for f in faces]
    # uv corners: (v, vt) ; islands by union over edges sharing the same two (v, vt) corners
    corners = {}
    for f in faces:
        for c in f:
            corners.setdefault((rep[c[0]], c[1]), len(corners))
    parent = list(range(len(corners)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for f in faces:
        ids = [corners[(rep[c[0]], c[1])] for c in f]
        for a in ids[1:]:
            ra, rb = find(ids[0]), find(a)
            if ra != rb:
                parent[rb] = ra
    isl_of_face = [find(corners[(rep[f[0][0]], f[0][1])]) for f in faces]
    islands = {}
    for fi, k in enumerate(isl_of_face):
        islands.setdefault(k, []).append(fi)
    pats, iedges = [], {}
    for ii, (k, fidx) in enumerate(sorted(islands.items(), key=lambda kv: -len(kv[1]))):
        loc, rest, P3, tris = {}, [], [], []
        for fi in fidx:
            ids = []
            for c in faces[fi]:
                key = (rep[c[0]], c[1])
                if key not in loc:
                    loc[key] = len(rest)
                    rest.append(UV[c[1]]); P3.append(V[rep[c[0]]])
                ids.append(loc[key])
            for j in range(1, len(ids) - 1):
                tris.append((ids[0], ids[j], ids[j + 1]))
        rest, P3, tris = np.array(rest, float), np.array(P3, float), np.array(tris, np.int64)
        a3 = np.linalg.norm(np.cross(P3[tris[:, 1]] - P3[tris[:, 0]], P3[tris[:, 2]] - P3[tris[:, 0]]), axis=1).sum() / 2
        a2 = np.abs(np.cross(rest[tris[:, 1]] - rest[tris[:, 0]], rest[tris[:, 2]] - rest[tris[:, 0]])).sum() / 2
        s = math.sqrt(a3 / max(a2, 1e-20))
        rest = rest * s
        # the border: edges used once
        cnt = {}
        for t in tris:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                cnt[(min(a, b), max(a, b))] = cnt.get((min(a, b), max(a, b)), 0) + 1
        nxt = {}
        for t in tris:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                if cnt[(min(a, b), max(a, b))] == 1:
                    nxt[a] = b
        if not nxt:
            continue
        loops, seen = [], set()
        for st in list(nxt):
            if st in seen:
                continue
            lp, c = [], st
            while c not in seen and c in nxt:
                seen.add(c); lp.append(c); c = nxt[c]
            if len(lp) >= 3:
                loops.append(lp)
        loop = max(loops, key=lambda lp: abs(gz._area(rest[lp])))
        inv = {v: kk for kk, v in loc.items()}
        vid = [inv[i][0] for i in loop]                     # welded 3D point of each border point
        n = len(loop)
        pats.append({"ii": ii, "loop": loop, "vid": vid, "rest": rest, "P3": P3, "tris": tris, "name": "%s_%d" % (title, ii)})
        for j in range(n):
            iedges.setdefault((vid[j], vid[(j + 1) % n]), []).append((len(pats) - 1, j))
    # partner of each border edge (the other island's edge over the same 3D points, the other way)
    partner = {}
    for (a, b), lst in iedges.items():
        for pi, j in lst:
            other = [(pj, jj) for pj, jj in iedges.get((b, a), []) if pj != pi] or [(pj, jj) for pj, jj in iedges.get((a, b), []) if pj != pi]
            if other:
                partner[(pi, j)] = other[0]
    # corners: turns and partner changes
    g = {"patterns": [], "seams": [], "fabrics": [], "skipped": [], "container": {"path": path, "images": {}, "xml": {}}, "version": "obj"}
    line_of = {}
    for pi, p in enumerate(pats):
        R2 = p["rest"][p["loop"]] * 1000.0               # mm like MD's
        n = len(R2)
        isc = np.zeros(n, bool)
        for j in range(n):
            a, b, c = R2[j - 1], R2[j], R2[(j + 1) % n]
            u, v = b - a, c - b
            ang = math.degrees(math.atan2(abs(u[0] * v[1] - u[1] * v[0]), float(u @ v)))
            if ang > corner_angle:
                isc[j] = True
            pa, pb = partner.get((pi, (j - 1) % n)), partner.get((pi, j))
            if (pa is None) != (pb is None) or (pa is not None and pb is not None and (pa[0] != pb[0] or (pb[1] - pa[1]) % len(pats[pa[0]]["loop"]) not in (len(pats[pa[0]]["loop"]) - 1,))):
                isc[j] = True
        if isc.sum() < 3:
            for j in np.linspace(0, n, 4, endpoint=False).astype(int):
                isc[j] = True
        cs = np.flatnonzero(isc)
        lines = []
        for li, c0 in enumerate(cs):
            c1 = cs[(li + 1) % len(cs)]
            idx = [(c0 + k) % n for k in range(((c1 - c0) % n) or n)] + [c1]
            lines.append({"a": li, "b": (li + 1) % len(cs), "kind": 2 if len(idx) > 2 else 0, "pts": R2[idx], "mesh": []})
            for k in idx[:-1]:
                line_of[(pi, k)] = (li, idx)
        g["patterns"].append({"index": pi, "name": p["name"], "outline": R2[cs], "lines": lines, "internals": [], "edge_length": 20.0,
                              "fabric": 0, "type": 0, "mesh": {"rest": p["rest"] * 1000.0, "tris": p["tris"], "P3": p["P3"] * 1000.0},
                              "matrix": (1, 0, 0, 0, 1, 0, 0, 0, 1), "physical": {}})
    # seams: a line of one island against the other island's edges, whole lines one each side (cut by _pair_runs)
    done = set()
    for (pi, j), (pj, jj) in partner.items():
        if (pi, j) not in line_of or pi > pj or (pi == pj and j > jj):
            continue
        li, idx = line_of[(pi, j)]
        if (pi, li) in done:
            continue
        done.add((pi, li))
        # the other side's edges along this line, in order
        other = [partner.get((pi, k)) for k in idx[:-1]]
        if any(x is None or x[0] != pj for x in other):
            continue
        L2 = len(pats[pj]["loop"])
        lens_o = []
        for x in other:
            q = pats[pj]["rest"][pats[pj]["loop"]] * 1000.0
            lens_o.append(np.linalg.norm(q[(x[1] + 1) % L2] - q[x[1]]))
        # run on pj goes backward along its loop: from the end of the partner of the first edge
        runs_b = []
        for x in other:
            lj, idxj = line_of[(pj, x[1])]
            pos = idxj.index(x[1])
            nseg = len(idxj) - 1
            t1, t0 = pos / nseg, (pos + 1) / nseg
            if runs_b and runs_b[-1]["start"] == lj and abs(runs_b[-1]["t1"] - t0) < 1e-9:
                runs_b[-1]["t1"] = t1
            else:
                runs_b.append({"pattern": pj, "depth": 1, "shape": -1, "start": lj, "end": lj, "t0": t0, "t1": t1, "forward": False})
        g["seams"].append({"name": "obj_seam_%d_%d" % (pi, li), "a": [{"pattern": pi, "depth": 1, "shape": -1, "start": li, "end": li, "t0": 0.0, "t1": 1.0, "forward": True}],
                           "b": runs_b, "active": True, "fold": 0.0})
    return gz.build_chain(g, title, fbx=fbx, skin=skin, edge_length=edge_length, kind="obj")


def import_gltf(path, name=None):
    """A glTF / GLB / VRM into the scene: a geometry object with each mesh (uv, N, material_slot, its capture over the
    skin's joints) and the skeleton (KineFX points: name, transform; the rest pose from the inverse bind matrices),
    the cameras as velvet cameras.  -> {"node", "skin", "skeleton", "cameras", "humanoid"}."""
    data = read_gltf(path)
    title = name or re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0])
    import garment_rig
    geo, base = hou.Geometry(), 0
    sk = data["skin"]
    for m in data["meshes"]:
        g = hou.Geometry()
        Wm = data["world"][m["node"]]
        P = m["P"] if m.get("skin") is not None else _apply(Wm, m["P"])
        g.createPoints([tuple(map(float, p)) for p in P])
        g.addAttrib(hou.attribType.Point, "uv", (0.0, 0.0, 0.0)); g.addAttrib(hou.attribType.Point, "N", (0.0, 0.0, 0.0))
        g.setPointFloatAttribValuesFromString("uv", np.hstack([m["uv"], np.zeros((len(P), 1))]).astype(np.float32).tobytes(), hou.numericData.Float32)
        g.setPointFloatAttribValuesFromString("N", m["N"].astype(np.float32).tobytes(), hou.numericData.Float32)
        g.addAttrib(hou.attribType.Prim, "material_slot", ""); g.addAttrib(hou.attribType.Prim, "name", "")
        prs = g.createPolygons([tuple(int(x) for x in t[::-1]) for t in m["tris"]])
        g.setPrimStringAttribValues("material_slot", list(m["material"])); g.setPrimStringAttribValues("name", [m["name"]] * len(prs))
        if sk is not None and m.get("skin") is not None:
            W = np.zeros((len(P), len(sk["names"])))
            for k in range(4):
                np.add.at(W, (np.arange(len(P)), m["J"][:, k]), m["Wt"][:, k])
            bind = np.linalg.inv(sk["ibm"]) if sk["ibm"] is not None else sk["world"]
            garment_rig.write_capture(g, W, sk["names"], bind)
        geo.merge(g)
        base += len(P)
    with hou.undos.group("Import glTF %s" % title):
        obj = hou.node("/obj").createNode("geo", "gltf_" + title)
        st = obj.createNode("stash", "gltf_mesh"); st.parm("stash").set(geo)
        last = st
        skel_node = None
        if sk is not None:
            bind = np.linalg.inv(sk["ibm"]) if sk["ibm"] is not None else sk["world"]
            sg = _skel_geo(sk["names"], bind, sk["parent"])
            skel_node = obj.createNode("stash", "gltf_skeleton"); skel_node.parm("stash").set(sg)
            if geo.findPointAttrib("boneCapture_index") is not None:
                pk = obj.createNode("captureattribpack", "capture"); pk.setInput(0, st)
                last = pk
        out = obj.createNode("null", "OUT"); out.setInput(0, last)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        obj.layoutChildren()
        cams = import_cameras_gltf(path)
    return {"node": obj.path(), "skin": out.path(), "skeleton": skel_node.path() if skel_node else None, "cameras": [c.path() for c in cams],
            "humanoid": data["humanoid"], "meta": data["vrm_meta"]}


def import_fbx(path, name=None):
    """An FBX into the scene through KineFX FBX Character Import (skin, rest and animated skeleton) and its cameras.
    -> {"node", "import", "cameras"}."""
    title = name or re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0])
    with hou.undos.group("Import FBX %s" % title):
        obj = hou.node("/obj").createNode("geo", "fbx_" + title)
        n = obj.createNode("kinefx::fbxcharacterimport", "fbx_import"); n.parm("fbxfile").set(path)
        d = obj.createNode("bonedeform", "deform"); d.setInput(0, n, 0); d.setInput(1, n, 1); d.setInput(2, n, 2)
        out = obj.createNode("null", "OUT"); out.setInput(0, d)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        obj.layoutChildren()
    try:
        cams = import_cameras_fbx(path)
    except Exception:
        cams = []
    return {"node": obj.path(), "import": n.path(), "out": out.path(), "cameras": [c.path() for c in cams]}


def import_usd(path, name=None):
    """A USD file into the scene: with a UsdSkel skeleton through KineFX USD Character Import (skin, rest and
    animated skeleton, Bone Deform), else USD Import unpacked to polygons (animated by the time samples)."""
    from pxr import Usd, UsdSkel
    title = name or re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0])
    stage = Usd.Stage.Open(path)
    skinned = any(p.IsA(UsdSkel.Skeleton) for p in stage.Traverse())
    with hou.undos.group("Import USD %s" % title):
        obj = hou.node("/obj").createNode("geo", "usd_" + title)
        if skinned:
            n = obj.createNode("kinefx::usdcharacterimport", "usd_import")
            n.parm("usdsource").set("file"); n.parm("usdfile").set(path)
            last = obj.createNode("bonedeform", "deform"); last.setInput(0, n, 0); last.setInput(1, n, 1); last.setInput(2, n, 2)
        else:
            n = obj.createNode("usdimport", "usd_import"); n.parm("filepath1").set(path)
            n.parm("importtraversal").set("std:boundables")
            last = obj.createNode("unpackusd::2.0", "unpack"); last.setInput(0, n); last.parm("output").set("polygons")
        out = obj.createNode("null", "OUT"); out.setInput(0, last)
        out.setDisplayFlag(True); out.setRenderFlag(True)
        obj.layoutChildren()
    return {"node": obj.path(), "import": n.path(), "out": out.path(), "skinned": skinned}


def import_abc(path, name=None):
    """An Alembic file into the scene through the Alembic SOP (frame-following; polygons, one `path` per object)."""
    title = name or re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(os.path.basename(path))[0])
    obj = hou.node("/obj").createNode("geo", "abc_" + title)
    n = obj.createNode("alembic", "abc_import"); n.parm("fileName").set(path)
    n.parm("loadmode").set(1)                             # unpacked polygons with their attributes
    out = obj.createNode("null", "OUT"); out.setInput(0, n)
    out.setDisplayFlag(True); out.setRenderFlag(True)
    obj.layoutChildren()
    return {"node": obj.path(), "import": n.path(), "out": out.path()}


def apply_cache(geo, path, frame):
    """The points of a PC2 / MDD / MC cache at a frame on a geometry with as many points (in place).  -> geo."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pc2":
        c = read_pc2(path)
        k = int(round((frame - c["start"]) / max(c["rate"], 1e-9)))
        P = c["P"][min(max(k, 0), c["frames"] - 1)]
    elif ext == ".mdd":
        c = read_mdd(path)                                # as Houdini's MDD SOP: frame 1 the first frame after the rest
        P = c["P"][min(max(int(round(frame)) - 1, 0), c["frames"] - 1)]
    else:
        c = read_mc(path)
        tpf = c["xml"]["tpf"] if c.get("xml") else TICKS / hou.fps()
        t = frame * tpf
        P = min(c["frames"], key=lambda r: abs(r[0] - t))[2]
    if len(P) != geo.intrinsicValue("pointcount"):
        raise ValueError("cache %s: %d points, the geometry %d" % (path, len(P), geo.intrinsicValue("pointcount")))
    geo.setPointFloatAttribValuesFromString("P", np.asarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)
    return geo
