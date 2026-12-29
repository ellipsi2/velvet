"""Files and views of the garment and the avatar (wave 11C; docs/md_comparison.md rows 219, 236, 275, 280, 283, 363,
364, 580, 613): tape measures, OBJ trims and fabrics saved and opened, the surface textures saved (original or
cropped to what the patterns use), 3D Garment Information, the 2D Snapshot at 1:1 scale and the Cross Section View.

The files are JSON of this module's own layout (MD's .tms / .trm / .zfab are not read: their layout is not public)."""
import copy
import json
import math
import os
import shutil

import numpy as np
import hou


def _write(path, d):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    return path


def _read(path, fmt):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") != fmt:
        raise ValueError("%s: not a %s file" % (path, fmt))
    return d


# ==== Tape Measure Open / Save, Rearrange Tape Measure (Fit to Avatar)
def _skin_box(avatar):
    import garment_measure as gm
    mesh = gm.skin_mesh(avatar)
    P = mesh.P - gm._offset(avatar)
    return P.min(axis=0), P.max(axis=0)


def save_tapes(avatar, path):
    """The avatar's tape measures (avatar space) and the box of the skin they were made on."""
    import garment_measure as gm
    lo, hi = _skin_box(avatar)
    return _write(path, {"format": "velvet-tapes", "version": 1, "box": [lo.tolist(), hi.tolist()], "tapes": gm.load_tapes(avatar)["tapes"]})


def open_tapes(avatar, path, replace=False, rearrange=True):
    """Tape measures from a file: added (or instead of this avatar's, replace), new ids; rearrange: fitted to this
    avatar (rearrange_tapes).  -> the tapes added."""
    import garment_measure as gm
    d = _read(path, "velvet-tapes")
    src = (np.array(d["box"][0], float), np.array(d["box"][1], float))

    def fn(data):
        if replace:
            data["tapes"] = []
        added = []
        for t in d["tapes"]:
            t = dict(t, id=data["nextid"])
            data["nextid"] += 1
            if rearrange:
                t["pts"] = _fit_points(avatar, t["pts"], src)
            data["tapes"].append(t)
            added.append(t)
        return added
    return gm.edit_tapes(avatar, "Open Tape Measures", fn)


def _fit_points(avatar, pts, src_box):
    """Points of another avatar (its skin box src_box) on this one: the boxes mapped onto each other, then the
    nearest place on this skin."""
    import garment_measure as gm
    lo, hi = _skin_box(avatar)
    slo, shi = src_box
    X = np.asarray(pts, float).reshape(-1, 3)
    u = (X - slo) / np.maximum(shi - slo, 1e-9)
    Y = lo + u * (hi - lo)
    off = gm._offset(avatar)
    Q, _ = gm.closest(gm.skin_mesh(avatar), Y + off)
    return np.round(Q - off, 7).tolist()


def rearrange_tapes(avatar, src_box=None, tids=None):
    """MD: Rearrange Tape Measure (Fit to Avatar): each tape's points moved onto this avatar's skin as it is now (by
    the box of the skin they were made on, src_box, when given; else straight to the nearest place).  -> count."""
    import garment_measure as gm
    box = src_box if src_box is not None else _skin_box(avatar)

    def fn(data):
        n = 0
        for t in data["tapes"]:
            if tids is None or t["id"] in tids:
                t["pts"] = _fit_points(avatar, t["pts"], box)
                n += 1
        return n
    return gm.edit_tapes(avatar, "Rearrange Tape Measures", fn)


# ==== OBJ Trim Open / Save (MD: File > Open / Save > Trim; Original position or Reset)
def save_trim(sim, oid, path):
    """One OBJ trim: .obj (its mesh as it lies on the garment now) or JSON (its style with the mesh, its values and
    attachments on the pattern)."""
    import garment_objtrim as go
    data = go.load(sim)
    t = go.find(data, oid)
    if t is None:
        raise ValueError("no OBJ trim %s" % oid)
    if path.lower().endswith(".obj"):
        got = go.world_mesh(data, t, go._cl(sim))
        if got is None:
            raise ValueError("OBJ trim %s is not on the garment" % oid)
        P, T = got[0], got[1]
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("# velvet OBJ trim %s\no %s\n" % (t["name"], t["name"].replace(" ", "_")))
            f.writelines("v %.7f %.7f %.7f\n" % tuple(p) for p in P)
            f.writelines("f %d %d %d\n" % tuple(int(i) + 1 for i in tri) for tri in T)
        return path
    style = copy.deepcopy(go.style_of(data, t["style"]))
    if style["source"] != "file" or not style.get("mesh"):
        P, T = go.style_mesh(style)
        style["mesh"] = {"P": np.round(P, 7).tolist(), "tris": np.asarray(T).tolist()}
    return _write(path, {"format": "velvet-trim", "version": 1, "style": style, "trim": t})


def open_trim(sim, path, position="original", panel=None, units="mm"):
    """An OBJ trim from a file: JSON (save_trim) at its original place on the pattern (position "original"; when
    that panel is not there, as "center") or "center": glued at the middle of `panel` (the first panel) with no
    move / turn (MD: Reset); an .obj (or other mesh file) becomes a style of its own, glued as "center".
    -> the trim."""
    import garment_objtrim as go
    cl = go._cl(sim)
    panels = list(dict.fromkeys(cl["patch"].tolist()))
    target = panel or (panels[0] if panels else None)

    def centre_of(name):
        q = cl["uv"][cl["patch"] == name]
        return ((q.min(axis=0) + q.max(axis=0)) / 2).tolist()

    def fn(data):
        if path.lower().endswith(".json"):
            d = _read(path, "velvet-trim")
            st = d["style"]
            mesh = json.dumps(st.get("mesh"), sort_keys=True)
            same = [s["name"] for s in data["styles"] if s["name"] != go.DEFAULT and s.get("source") == "file" and json.dumps(s.get("mesh"), sort_keys=True) == mesh]
            name = same[0] if same else st["name"]           # a style with this mesh opened before is used again
            if not same and any(s["name"] == name for s in data["styles"]):
                name = go._fresh(data, name)
            if not any(s["name"] == name for s in data["styles"]):
                data["styles"].append(go._clean_style(dict(copy.deepcopy(go.STYLE), **dict(st, name=name, source="file"))))
            t = dict(copy.deepcopy(d["trim"]), style=name)
            t["oid"] = go._take(data)
            if position == "original" and all(a["panel"] in panels for a in t["attach"]):
                data["trims"].append(go._clean(t))
                return t
            if target is None:
                raise ValueError("the garment has no panel to put the trim on")
            props = {k: v for k, v in t.items() if k not in ("oid", "attach", "move", "rot", "mirror", "name")}
            return go.glue(data, cl, target, centre_of(target), 0.0, name=t["name"], **props)
        style = go.register_file(data, go._fresh(data, os.path.splitext(os.path.basename(path))[0]), path, units)
        if target is None:
            raise ValueError("the garment has no panel to put the trim on")
        return go.glue(data, cl, target, centre_of(target), 0.0, style=style["name"])
    return go.edit(sim, "Open OBJ Trim", fn)


# ==== Fabric Open / Save (MD: .zfab: the physical properties and the material)
def save_fabric(sim, fabric, path, copy_textures=True):
    """A fabric of Garment Sim's Fabric List with its material; copy_textures: its maps copied beside the file
    (<stem>_textures/), named relative to it."""
    import garment_shape as gs
    import garment_material as gm
    f = next((x for x in gs.fabric_list(sim) if x["name"] == fabric), None)
    if f is None:
        raise ValueError("no fabric %s" % fabric)
    m = copy.deepcopy(gm.material_of(sim, fabric, raw=True))
    if copy_textures:
        folder = os.path.splitext(os.path.abspath(path))[0] + "_textures"
        for slot in gm.TEXTURE_SLOTS:
            src = m.get(slot) or ""
            if src and os.path.isfile(src):
                os.makedirs(folder, exist_ok=True)
                shutil.copy2(src, os.path.join(folder, os.path.basename(src)))
                m[slot] = "./" + os.path.basename(folder) + "/" + os.path.basename(src)
    return _write(path, {"format": "velvet-fabric", "version": 1, "name": fabric, "physical": {k: v for k, v in f.items() if k != "name"}, "material": m})


def open_fabric(sim, path, name=None):
    """A fabric file as a new fabric of the Fabric List (its name, made unique) with its material.  -> its name."""
    import garment_shape as gs
    import garment_material as gm
    import garment_link
    d = _read(path, "velvet-fabric")
    base = os.path.dirname(os.path.abspath(path))
    with hou.undos.group("Garment Sim: Open Fabric"):
        new = gs.add_fabric(sim, name or d["name"], **{k: v for k, v in d["physical"].items() if k in garment_link.FABRIC})
        m = dict(d["material"])
        for slot in gm.TEXTURE_SLOTS:
            if isinstance(m.get(slot), str) and m[slot].startswith("./"):
                m[slot] = os.path.normpath(os.path.join(base, m[slot][2:])).replace("\\", "/")
        m.pop("colorways", None)
        gm.set_material(sim, new, **{k: v for k, v in m.items() if k in gm.DEFAULT})
    return new


# ==== Save Surface Textures (MD: File > Export > Save Surface Textures: Original Size / Crop)
def _fabric_boxes(sim):
    """{fabric: (lo (2,), hi (2,)) in pattern metres} of the panels of each fabric."""
    g = sim.node("from_solver").geometry()
    uv = np.frombuffer(g.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2]
    fab = np.array(g.pointStringAttribValues("fabric")) if g.findPointAttrib("fabric") is not None else np.full(len(uv), "")
    out = {}
    import garment_material as gm
    for name in set(fab.tolist()):
        q = uv[fab == name]
        out[name or gm.DEFAULT_FABRIC] = (q.min(axis=0), q.max(axis=0))
    return out


def save_surface_textures(sim, folder, mode="original"):
    """Every map of the fabrics the garment uses (base colour, normal, roughness, ...): "original" copied as they
    are; "crop" the base colour (and the other maps) as the patterns of that fabric cover it, the texture repeated
    over their pattern box at Texture Size, turned by its angle, at the map's own pixels per metre.
    -> [paths written]."""
    import garment_material as gm
    import garment_image as gim
    os.makedirs(folder, exist_ok=True)
    out = []
    boxes = _fabric_boxes(sim)
    for fabric, (lo, hi) in sorted(boxes.items()):
        m = gm.material_of(sim, fabric, raw=True)
        for slot in gm.TEXTURE_SLOTS:
            src = m.get(slot) or ""
            if not src or not os.path.isfile(src):
                continue
            stem = "%s_%s" % (gm.safe(fabric), os.path.splitext(os.path.basename(src))[0])
            if mode == "original":
                dst = os.path.join(folder, stem + os.path.splitext(src)[1]).replace("\\", "/")
                shutil.copy2(src, dst)
                out.append(dst)
                continue
            img = gim.read(src)
            H, W = img.shape[:2]
            tw, th = (float(v) for v in m["texsize"])
            ppm = W / max(tw, 1e-9)
            ow, oh = max(1, int(round((hi[0] - lo[0]) * ppm))), max(1, int(round((hi[1] - lo[1]) * ppm)))
            ys, xs = np.mgrid[0:oh, 0:ow]
            X = lo[0] + (xs + 0.5) / ppm
            Y = hi[1] - (ys + 0.5) / ppm                   # image rows run down, pattern y up
            a = math.radians(-float(m.get("texangle", 0.0)))
            U = (X * math.cos(a) - Y * math.sin(a)) / tw
            V = (X * math.sin(a) + Y * math.cos(a)) / th
            px = np.floor((U % 1.0) * W).astype(int) % W
            py = np.floor((1.0 - (V % 1.0)) * H).astype(int) % H
            dst = os.path.join(folder, stem + "_crop.png").replace("\\", "/")
            gim.write(dst, img[py, px])
            out.append(dst)
    return out


# ==== 3D Garment Information (MD: Code, Name, Description, Price, Fabric, Size, Colorway, Category, Memo)
INFO_FIELDS = ("Code", "Name", "Description", "Price", "Fabric", "Size", "Colorway", "Category", "Memo")


def garment_info(sim):
    """[(field, value)] of Garment Sim's Garment Information, in order (a row without a field name, as a new node
    has its first nine: INFO_FIELDS by place)."""
    return [(sim.evalParm("infokey%d" % i) or (INFO_FIELDS[i - 1] if i <= len(INFO_FIELDS) else ""), sim.evalParm("infovalue%d" % i))
            for i in range(1, sim.evalParm("ginfo") + 1)]


def _set_info(sim, rows, label):
    with hou.undos.group("Garment Information: %s" % label):
        sim.parm("ginfo").set(0)
        sim.parm("ginfo").set(len(rows))
        for i, (k, v) in enumerate(rows, 1):
            sim.parm("infokey%d" % i).set(k)
            sim.parm("infovalue%d" % i).set(v)


def set_info(sim, field, value):
    rows = garment_info(sim)
    for i, (k, _) in enumerate(rows):
        if k == field:
            rows[i] = (k, value)
            break
    else:
        rows.append((field, value))
    _set_info(sim, rows, "Set %s" % field)


def move_info(sim, field, to):
    """The field moved to place `to` (0-based) of the list."""
    rows = garment_info(sim)
    i = [k for k, _ in rows].index(field)
    r = rows.pop(i)
    rows.insert(max(0, min(to, len(rows))), r)
    _set_info(sim, rows, "Reorder")


def delete_info(sim, field):
    _set_info(sim, [r for r in garment_info(sim) if r[0] != field], "Delete %s" % field)


def save_info(sim, path):
    return _write(path, {"format": "velvet-garment-info", "version": 1, "info": garment_info(sim)})


def open_info(sim, path):
    d = _read(path, "velvet-garment-info")
    _set_info(sim, [tuple(r) for r in d["info"]], "Open")
    return garment_info(sim)


# ==== 2D Snapshot (MD: File > Snapshot > 2D Window, 1:1 scale)
PAGES_MM = {"A4": (210.0, 297.0), "A3": (297.0, 420.0), "B5": (176.0, 250.0), "B4": (250.0, 353.0), "Letter": (215.9, 279.4),
            "Legal": (215.9, 355.6), "Tabloid": (279.4, 431.8), "Wide24": (609.6, None), "Wide36": (914.4, None), "Wide44": (1117.6, None)}
UNITS_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4}


def page_pixels(page="A4", orientation="portrait", ppi=150.0, size=None, unit="mm", length_mm=None):
    """(width, height) in pixels of a page preset (a Wide roll: as long as length_mm) or of size (w, h) in unit
    ("px", "mm", "cm", "in")."""
    if size is not None:
        if unit == "px":
            return int(size[0]), int(size[1])
        w, h = (float(v) * UNITS_MM[unit] for v in size)
    else:
        w, h = PAGES_MM[page]
        if h is None:
            h = float(length_mm or 1000.0)
        if orientation == "landscape" and not page.startswith("Wide"):
            w, h = h, w
    return int(round(w / 25.4 * ppi)), int(round(h / 25.4 * ppi))


def snapshot_2d(pattern, path, ppi=150.0, page=None, orientation="portrait", size=None, unit="mm", margin_mm=10.0,
                outline=True, internal=True, names=True, lengths=True, grain=True, background=(1.0, 1.0, 1.0)):
    """The 2D pattern drawn at 1:1 (ppi pixels an inch): outlines black, internal lines red, the panels' names,
    each edge's length (mm) at its middle and the grainline arrow.  page None: one image as large as the pattern
    (plus margin_mm); a page (PAGES_MM, orientation) or size (w, h in unit): the drawing tiled over as many pages as
    it needs, <path>_<k>.png each.  -> [paths]."""
    from PIL import Image, ImageDraw, ImageFont
    import garment_pattern as gp
    import garment_internal as gi
    panels, _ = gp.load(pattern)
    panels = [p for p in panels if not p.get("archived")]
    if not panels:
        raise ValueError("the pattern has no panels")
    px_m = ppi / 0.0254
    lines = []                                             # (points (K,2) m, colour, width)
    labels = []                                            # (x, y m, text, size)
    for p in panels:
        for _, run, eid, line in gp.outline(p):
            q = np.array([(a[0], a[1]) for a in line])
            if outline:
                lines.append((q, (0, 0, 0), 2))
            if lengths and len(q) > 1:
                L = float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
                mid = gp.along(line, 0.5)
                labels.append((mid[0], mid[1], "%.1f" % (L * 1000), 0.004))
        if internal:
            for s in p.get("internals") or ():
                q = np.array(gi.shape_samples(s))
                if len(q) > 1:
                    lines.append((np.vstack([q, q[:1]]) if s.get("closed") else q, (220, 30, 30), 2))
        Q = np.array([(a[0], a[1]) for a in p["pts"]])
        c = (Q.min(axis=0) + Q.max(axis=0)) / 2
        if names:
            labels.append((c[0], c[1] + 0.012, p["name"], 0.008))
        if grain:
            a = math.radians(float(p.get("grain", 0.0)))
            d = np.array([-math.sin(a), math.cos(a)])
            h = 0.25 * float(Q[:, 1].max() - Q[:, 1].min())
            A, B = c - d * h, c + d * h
            side = np.array([-d[1], d[0]]) * 0.006
            lines.append((np.array([A, B]), (40, 40, 200), 2))
            lines.append((np.array([B - d * 0.012 + side, B, B - d * 0.012 - side]), (40, 40, 200), 2))
    allp = np.vstack([l[0] for l in lines] + [np.array([[x, y]]) for x, y, _, _ in labels])
    m = margin_mm / 1000.0
    lo, hi = allp.min(axis=0) - m, allp.max(axis=0) + m
    W, H = int(math.ceil((hi[0] - lo[0]) * px_m)), int(math.ceil((hi[1] - lo[1]) * px_m))
    bg = tuple(int(round(c * 255)) for c in background)
    img = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(img)

    def to_px(q):
        return [((x - lo[0]) * px_m, (hi[1] - y) * px_m) for x, y in q]
    for q, col, w in lines:
        dr.line(to_px(q), fill=col, width=max(1, int(round(w * ppi / 150.0))))
    for x, y, text, sz in labels:
        try:
            font = ImageFont.load_default(size=max(8, int(sz * px_m)))
        except TypeError:
            font = ImageFont.load_default()
        (X, Y), = to_px([(x, y)])
        dr.text((X, Y), text, fill=(0, 0, 0), font=font, anchor="mm")
    root, ext = os.path.splitext(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    if page is None and size is None:
        img.save(path, dpi=(ppi, ppi))
        return [path]
    pw, ph = page_pixels(page or "A4", orientation, ppi, size, unit, length_mm=(hi[1] - lo[1]) * 1000)
    out = []
    k = 0
    for y0 in range(0, H, ph):
        for x0 in range(0, W, pw):
            k += 1
            tile = Image.new("RGB", (pw, ph), bg)
            tile.paste(img.crop((x0, y0, min(W, x0 + pw), min(H, y0 + ph))), (0, 0))
            p_ = "%s_%d%s" % (root, k, ext or ".png")
            tile.save(p_, dpi=(ppi, ppi))
            out.append(p_)
    return out


# ==== Cross Section View (MD: 3D window > Cross Section): the garment view cut by a plane, the cut capped
def section_geometry(geo, origin, normal, cap=False, color=(1.0, 0.2, 0.2)):
    """(the part of `geo` behind the plane through origin with `normal` (the side it points to cut away), the
    section lines (and with cap: closed loops filled) as a geometry coloured `color`)."""
    import garment_measure as gm
    n = np.asarray(normal, dtype=float)
    n = n / max(np.linalg.norm(n), 1e-12)
    verb = hou.sopNodeTypeCategory().nodeVerb("clip")
    verb.setParms({"origin": hou.Vector3(*(float(v) for v in origin)), "dir": hou.Vector3(*(-n).tolist()), "clipop": 0})
    kept = hou.Geometry()
    verb.execute(kept, [geo])
    sec = hou.Geometry()
    T = []
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float) if geo.intrinsicValue("pointcount") else np.zeros((0, 3))
    for pr in geo.prims():
        v = [x.point().number() for x in pr.vertices()]
        if pr.type() == hou.primType.Polygon and len(v) >= 3 and pr.isClosed():
            T += [(v[0], v[k], v[k + 1]) for k in range(1, len(v) - 1)]
    if T:
        for q, closed in gm.sections(gm.Mesh(P, np.array(T, dtype=np.int64)), origin, n):
            pts = sec.createPoints([tuple(float(c) for c in x) for x in q])
            poly = sec.createPolygon(is_closed=bool(closed and cap))
            for pt in pts:
                poly.addVertex(pt)
    sec.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
    for pr in sec.prims():
        pr.setAttribValue("Cd", tuple(color))
    return kept, sec


def cook_section(py, sim):
    """Body of a garment view's section SOP: with Garment Sim's Cross Section on, its input cut by the plane (Section
    Origin, Section Normal) and the section lines added (capped on the avatar: Fill Cap)."""
    geo = py.geometry()
    if sim is None or sim.parm("xsection") is None or not sim.evalParm("xsection"):
        return
    kept, sec = section_geometry(geo, sim.parmTuple("xorigin").eval(), sim.parmTuple("xnormal").eval(),
                                 cap=bool(sim.evalParm("xfill")) and py.name() == "view_section_avatar")
    geo.clear()
    geo.merge(kept)
    geo.merge(sec)
