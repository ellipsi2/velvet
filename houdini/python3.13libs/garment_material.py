"""Fabric and trim materials for the output stage (ladder stage 5, wave 5A; docs/md_comparison.md rows 572, 573,
584 - 592, 605, 612, 770, 771, 781, 783, 798).

MD keeps a material with each fabric of the Fabric List (Property Editor > Material: type, base colour, texture,
normal / roughness / metalness / displacement / opacity maps, Rendering Thickness) and lets a pattern use one fabric on
its front, another on its back and a third on its side (Fabric Front/Back/Side Setting).  Here:

  Garment Sim's hidden string parameter `materials` (json) {"fabrics": {fabric name: material}, "colorway": name or ""}
  holds the materials of its Fabric List (a fabric without an entry has DEFAULT's values).  A material:
    "type"          MATERIAL_TYPES (fabric_matte, fabric_shiny, silk_satin, velvet, leather, metal, plastic, toon):
                    the defaults of roughness / metallic of that kind; "toon" is MD's Express Cartoon (MToon)
    "color"         base colour (linear 0 - 1), multiplied with "texture" (the Diffuse map)
    "texture", "normal", "roughnessmap", "metallicmap", "opacitymap", "displacement", "ao": image paths ("" none)
    "texsize"       [width, height] m of one repeat of the maps on the cloth, "texangle" degrees, "texlock": Keep
                    Ratio (a width changed alone changes the height with it)
    "normalstrength" -10 - 10 (MD's normal map Intensity), "dispscale" m of a white displacement texel
    "roughness", "metallic", "opacity" 0 - 1 (a map multiplies them); opacity 0: the pattern is hidden and cannot be
                    picked (MD: Opacity 0)
    "rthick"        Rendering Thickness m (MD's default 0.5 mm): the thickness Garment Finish gives the panels
    "prints"        Print on Fabric: [{"image", "layout": Block | Half Drop | Brick | Diamond | Stripe, "size": [w, h]
                    m, "spacing": [x, y] m between repeats, "offset": [x, y] m, "angle", "face": front | back | both,
                    "opacity", "roughness" (None: the fabric's where printed)}]
    "mtoon"         Express Cartoon (MToon) values, MTOON's keys
    "colorways"     {name: {key: value}}: the material's values in that colourway (MD: Colorway); the active one is
                    the json's "colorway"
  Garment Pattern keeps on a panel (garment_pattern.PANEL_EXTRA) "fabric_back" and "fabric_side" (the fabric of its
  back and side; none: its fabric) and "rthick" (its own Rendering Thickness; 0 / none: its fabric's).  They reach
  Garment Finish through Garment Pattern's `garment_extra`.

Buttons, buttonholes and topstitches carry their material in their style (garment_trim: color, texture, gloss,
opacity, mattype; a button's thread its own); a zipper style has a material for each part (garment_zipper:
"materials" {tape, teeth, slider, puller, stopper}).  Every output primitive names its material: prim strings
`material_slot` (the material's name) and `shop_materialpath` (MAT_ROOT/<slot>, the Houdini material
build_materials makes).

Export of the materials with the garment (write_gltf, write_usd, write_sidecar): glTF 2.0 with pbrMetallicRoughness
and, for toon materials, the VRM extension VRMC_materials_mtoon; USD with UsdPreviewSurface and the MToon values as
`velvet:mtoon:*` attributes; for FBX a json sidecar beside the file (FBX has no place for them)."""
import base64
import copy
import json
import math
import os
import re
import struct

import numpy as np
import hou

MAT_ROOT = "/mat/velvet"
DEFAULT_FABRIC = "Default_Fabric"
MATERIAL_TYPES = {"fabric_matte": (0.85, 0.0), "fabric_shiny": (0.45, 0.0), "silk_satin": (0.3, 0.0), "velvet": (0.95, 0.0),
                  "leather": (0.55, 0.0), "metal": (0.3, 1.0), "plastic": (0.35, 0.0), "toon": (0.8, 0.0)}
TEXTURE_SLOTS = ("texture", "normal", "roughnessmap", "metallicmap", "opacitymap", "displacement", "ao")
PRINT_LAYOUTS = ("Block", "Half Drop", "Brick", "Diamond", "Stripe")
FACES = ("front", "back", "both")
OUTLINE_MODES = ("none", "world", "screen")
MTOON = {"shadecolor": [0.62, 0.6, 0.7], "shadetexture": "", "toony": 0.9, "shift": 0.0, "gi": 0.9, "emission": [0.0, 0.0, 0.0],
         "emissiontexture": "", "matcap": "", "matcapcolor": [1.0, 1.0, 1.0], "rimcolor": [0.0, 0.0, 0.0], "rimpower": 5.0, "rimlift": 0.0,
         "rimmix": 1.0, "outlinemode": "none", "outlinewidth": 0.0, "outlinecolor": [0.0, 0.0, 0.0], "outlinemix": 1.0}
DEFAULT = {"type": "fabric_matte", "color": [1.0, 1.0, 1.0], "texture": "", "texsize": [0.1, 0.1], "texangle": 0.0, "texlock": True,
           "normal": "", "normalstrength": 1.0, "roughness": 0.85, "roughnessmap": "", "metallic": 0.0, "metallicmap": "",
           "opacity": 1.0, "opacitymap": "", "displacement": "", "dispscale": 0.001, "ao": "", "rthick": 0.0005,
           "prints": [], "mtoon": dict(MTOON), "colorways": {}}
PRINT = {"image": "", "layout": "Block", "size": [0.05, 0.05], "spacing": [0.0, 0.0], "offset": [0.0, 0.0], "angle": 0.0,
         "face": "front", "opacity": 1.0, "roughness": None}
RANGES = {"normalstrength": (-10.0, 10.0), "roughness": (0.0, 1.0), "metallic": (0.0, 1.0), "opacity": (0.0, 1.0), "dispscale": (0.0, 0.05),
          "rthick": (0.0, 0.05), "texangle": (-360.0, 360.0)}
MTOON_RANGES = {"toony": (0.0, 1.0), "shift": (-1.0, 1.0), "gi": (0.0, 1.0), "rimpower": (0.0, 100.0), "rimlift": (0.0, 1.0), "rimmix": (0.0, 1.0),
                "outlinewidth": (0.0, 0.05), "outlinemix": (0.0, 1.0)}
# Import All PBR Maps Once: the name endings of each map beside a base colour map (case is ignored)
PBR_TOKENS = {"normal": ("normal", "normalgl", "nrm", "nor", "norm", "nml"), "roughnessmap": ("roughness", "rough", "rgh"),
              "metallicmap": ("metallic", "metalness", "metal", "mtl"), "ao": ("ao", "ambientocclusion", "occlusion", "occ"),
              "displacement": ("displacement", "disp", "height", "bump"), "opacitymap": ("opacity", "alpha", "mask", "transparency")}
BASE_TOKENS = ("basecolor", "base_color", "albedo", "diffuse", "diff", "color", "col")
# trims (their styles' material values) and zippers
TRIM_MATERIAL = {"color": [1.0, 1.0, 1.0], "texture": "", "gloss": 0.4, "opacity": 1.0, "metallic": None, "mattype": "plastic"}   # metallic None: the type's
ZIPPER_PARTS = ("tape", "teeth", "slider", "puller", "stopper")


def _f(v, lo, hi):
    return min(max(float(v), lo), hi)


def _color(v):
    c = [float(x) for x in v]
    if len(c) != 3:
        raise ValueError("a colour is three numbers")
    return [_f(x, 0.0, 1.0) for x in c]


def safe(name):
    """A material slot name as a Houdini node name."""
    s = re.sub(r"[^A-Za-z0-9_]", "_", str(name))
    return s if s and not s[0].isdigit() else "m_" + s


def mat_path(slot):
    return "%s/%s" % (MAT_ROOT, safe(slot))


# ==== fabric materials on Garment Sim
def _sim(node):
    """The Garment Sim node of a node (itself, or the one a Garment Finish's first input comes from)."""
    if node is None:
        raise ValueError("no Garment Sim node")
    if node.parm("materials") is not None and node.type().name() == "garment_sim":
        return node
    seen, todo = set(), list(node.inputs())
    while todo:
        n = todo.pop(0)
        if n is None or n.path() in seen:
            continue
        seen.add(n.path())
        if n.type().name() == "garment_sim":
            return n
        todo.extend(n.inputs())
    raise ValueError("%s is not fed by a Garment Sim node" % node.path())


def load(node):
    """The materials json of a Garment Sim node: {"fabrics": {name: material (only the keys set)}, "colorway"}."""
    sim = _sim(node)
    text = sim.evalParm("materials")
    data = json.loads(text) if text else {}
    data.setdefault("fabrics", {})
    data.setdefault("colorway", "")
    return data


def store(node, data, label="Fabric Material"):
    sim = _sim(node)
    with hou.undos.group(label):
        sim.parm("materials").set(json.dumps(data, sort_keys=True))


def complete(m):
    """A material with every key (DEFAULT's for those it lacks)."""
    out = copy.deepcopy(DEFAULT)
    for k, v in (m or {}).items():
        if k == "mtoon":
            out["mtoon"].update(v or {})
        else:
            out[k] = copy.deepcopy(v)
    out["prints"] = [dict(copy.deepcopy(PRINT), **p) for p in out["prints"]]
    return out


def effective(m, colorway=""):
    """The material as it renders: its values in the active colourway on top."""
    m = complete(m)
    over = (m.get("colorways") or {}).get(colorway) if colorway else None
    if over:
        for k, v in over.items():
            if k == "mtoon":
                m["mtoon"].update(v)
            else:
                m[k] = copy.deepcopy(v)
    return m


def material_of(node, fabric=DEFAULT_FABRIC, raw=False):
    """A fabric's material (complete; in the active colourway unless raw)."""
    data = load(node)
    m = data["fabrics"].get(fabric) or {}
    return complete(m) if raw else effective(m, data.get("colorway", ""))


def materials_of_data(data):
    """{fabric: effective material} of a materials json (the fabrics that have one)."""
    return {name: effective(m, data.get("colorway", "")) for name, m in (data.get("fabrics") or {}).items()}


def _check(key, value, cur):
    if key in ("color",):
        return _color(value)
    if key == "type":
        if value not in MATERIAL_TYPES:
            raise ValueError("material type: one of %s" % ", ".join(MATERIAL_TYPES))
        return value
    if key in TEXTURE_SLOTS:
        return str(value or "")
    if key in RANGES:
        return _f(value, *RANGES[key])
    if key == "texsize":
        w, h = (float(x) for x in value)
        if w <= 0 or h <= 0:
            raise ValueError("texture size must be above 0")
        return [w, h]
    if key == "texlock":
        return bool(value)
    if key == "prints":
        return [check_print(p) for p in value]
    if key == "mtoon":
        return check_mtoon(dict(cur.get("mtoon") or MTOON, **value))
    if key == "colorways":
        return dict(value)
    raise ValueError("a material has no %s" % key)


def check_mtoon(m):
    out = dict(MTOON)
    for k, v in m.items():
        if k not in MTOON:
            raise ValueError("MToon has no %s" % k)
        if k in MTOON_RANGES:
            v = _f(v, *MTOON_RANGES[k])
        elif k in ("shadecolor", "emission", "matcapcolor", "rimcolor", "outlinecolor"):
            v = _color(v)
        elif k == "outlinemode":
            if v not in OUTLINE_MODES:
                raise ValueError("outline mode: none, world or screen")
        else:
            v = str(v or "")
        out[k] = v
    return out


def check_print(p):
    out = dict(copy.deepcopy(PRINT), **p)
    if out["layout"] not in PRINT_LAYOUTS:
        raise ValueError("print layout: one of %s" % ", ".join(PRINT_LAYOUTS))
    if out["face"] not in FACES:
        raise ValueError("print face: front, back or both")
    out["size"] = [max(float(x), 1e-4) for x in out["size"]]
    out["spacing"] = [max(float(x), 0.0) for x in out["spacing"]]
    out["offset"] = [float(x) for x in out["offset"]]
    out["angle"] = float(out["angle"])
    out["opacity"] = _f(out["opacity"], 0.0, 1.0)
    out["roughness"] = None if out["roughness"] is None else _f(out["roughness"], 0.0, 1.0)
    out["image"] = str(out["image"])
    return out


def set_material(node, fabric=DEFAULT_FABRIC, **values):
    """Set values of a fabric's material (MD: Property Editor > Material); "type" also puts that kind's roughness and
    metallic unless they are given.  -> the complete material."""
    data = load(node)
    cur = complete(data["fabrics"].get(fabric))
    new = dict(data["fabrics"].get(fabric) or {})
    if "type" in values and values["type"] in MATERIAL_TYPES:
        r, mt = MATERIAL_TYPES[values["type"]]
        values.setdefault("roughness", r)
        values.setdefault("metallic", mt)
    for k, v in values.items():
        new[k] = _check(k, v, cur)
        cur[k] = new[k]
    data["fabrics"][fabric] = new
    store(node, data)
    return complete(new)


def delete_texture(node, fabric=DEFAULT_FABRIC, slot="texture"):
    """MD: Edit Texture > right mouse button > Delete Texture: the map goes (the colour stays)."""
    if slot not in TEXTURE_SLOTS:
        raise ValueError("texture slot: one of %s" % ", ".join(TEXTURE_SLOTS))
    return set_material(node, fabric, **{slot: ""})


def set_texture_size(node, fabric=DEFAULT_FABRIC, width=None, height=None, angle=None, lock=None):
    """MD: Property Editor > Texture: Width / Height (m) of one repeat, Angle, Keep Ratio: with it on, the width or
    height given alone changes the other in proportion.  -> the material."""
    m = material_of(node, fabric, raw=True)
    w, h = m["texsize"]
    keep = m["texlock"] if lock is None else bool(lock)
    if width is not None and height is None:
        h = h * float(width) / w if keep else h
        w = float(width)
    elif height is not None and width is None:
        w = w * float(height) / h if keep else w
        h = float(height)
    elif width is not None:
        w, h = float(width), float(height)
    vals = {"texsize": [w, h], "texlock": keep}
    if angle is not None:
        vals["texangle"] = angle
    return set_material(node, fabric, **vals)


def find_pbr_maps(base):
    """Import All PBR Maps Once: the maps beside a base colour image named <stem>_<token> (PBR_TOKENS, any case and
    image extension; the base's own ending basecolor / albedo / diffuse / color is left out of the stem).
    -> {slot: path}."""
    import garment_image
    folder = os.path.dirname(os.path.abspath(base))
    stem = os.path.splitext(os.path.basename(base))[0]
    low = stem.lower()
    for tok in BASE_TOKENS:
        for sep in ("_", "-", " ", "."):
            if low.endswith(sep + tok):
                stem = stem[:-(len(tok) + 1)]
                low = stem.lower()
                break
        else:
            continue
        break
    out = {}
    files = sorted(os.listdir(folder))
    for slot, toks in PBR_TOKENS.items():
        for tok in toks:
            hit = next((f for f in files if os.path.splitext(f)[1].lower() in garment_image.EXTS
                        and re.fullmatch(re.escape(low) + r"[_\-. ]" + re.escape(tok), os.path.splitext(f)[0].lower())), None)
            if hit:
                out[slot] = os.path.join(folder, hit).replace("\\", "/")
                break
    return out


def import_pbr_maps(node, fabric, base):
    """MD 2025.0 Import All PBR Maps Once: the base colour map and every map found beside it by name.  -> {slot: path}
    of the maps set (with "texture")."""
    found = find_pbr_maps(base)
    vals = dict(found, texture=os.path.abspath(base).replace("\\", "/"))
    set_material(node, fabric, **vals)
    return vals


def generate_pbr_maps(node, fabric=DEFAULT_FABRIC, strength=2.0, maps=("normal", "roughness", "displacement"), **opts):
    """MD 2024.1 PBR Map Generator: the maps of `maps` (normal, roughness, displacement, metallic, opacity;
    garment_image.generate_pbr_maps and its options) made from the fabric's Diffuse map and set on it.
    -> {slot: path}."""
    import garment_image
    m = material_of(node, fabric, raw=True)
    if not m["texture"]:
        raise ValueError("%s has no texture to make PBR maps from" % fabric)
    made = garment_image.generate_pbr_maps(m["texture"], strength=strength, maps=maps, **opts)
    slot = {"normal": "normal", "roughness": "roughnessmap", "displacement": "displacement", "metallic": "metallicmap", "opacity": "opacitymap"}
    vals = {slot[k]: v.replace("\\", "/") for k, v in made.items()}
    if "metallic" in made:
        vals["metallic"] = 1.0                             # the map carries the amount
    set_material(node, fabric, **vals)
    return vals


# ---- Print on Fabric
def add_print(node, fabric=DEFAULT_FABRIC, image="", **values):
    """Print on Fabric: an image repeated over the fabric (layout, size, spacing, offset, angle, face).  -> its index."""
    m = material_of(node, fabric, raw=True)
    prints = m["prints"] + [check_print(dict(values, image=image))]
    set_material(node, fabric, prints=prints)
    return len(prints) - 1


def set_print(node, fabric, index, **values):
    m = material_of(node, fabric, raw=True)
    prints = m["prints"]
    prints[index] = check_print(dict(prints[index], **values))
    set_material(node, fabric, prints=prints)
    return prints[index]


def delete_print(node, fabric, index):
    m = material_of(node, fabric, raw=True)
    prints = m["prints"]
    del prints[index]
    set_material(node, fabric, prints=prints)


def save_print(node, fabric, index, path):
    """MD's .prt: one print's values as a file."""
    p = material_of(node, fabric, raw=True)["prints"][index]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"velvet_print": 1, "print": p}, f, indent=1)
    return path


def open_print(node, fabric, path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    p = data.get("print", data)
    return add_print(node, fabric, **p)


def print_coverage(p, Q):
    """Where print p lands at pattern positions Q (M, 2) m: (inside (M,) bool, image coords (M, 2) 0 - 1, v up).  The
    cell is the print's size plus spacing: Block a plain grid, Half Drop every other column half a cell down, Brick
    every other row half a cell across, Diamond rows half a cell apart with every other one half a cell across (a
    rhombic lattice), Stripe one row repeated along x."""
    a = math.radians(-float(p["angle"]))
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    X = (np.asarray(Q, dtype=float) - np.asarray(p["offset"], dtype=float)) @ R.T
    w, h = p["size"]
    cw, ch = p["size"][0] + p["spacing"][0], p["size"][1] + p["spacing"][1]
    lay = p["layout"]
    x, y = X[:, 0].copy(), X[:, 1].copy()
    col = np.floor(x / cw)
    if lay == "Half Drop":
        y = y + (np.mod(col, 2) * 0.5 * ch)
    row = np.floor(y / ch)
    if lay == "Brick":
        x = x + np.mod(row, 2) * 0.5 * cw
    if lay == "Diamond":                                    # a rhombic lattice: rows half a cell apart, every other one shifted half a cell
        ch = ch / 2.0
        row = np.floor(y / ch)
        x = x + np.mod(row, 2) * 0.5 * cw
    lx = np.mod(x, cw)
    ly = np.mod(y, ch)
    inside = (lx < w) & (ly < h)
    if lay == "Stripe":                                     # one row, repeated across
        inside &= (y >= 0) & (y < h)
        ly = y
    return inside, np.stack([lx / w, ly / h], axis=1)


# ---- MToon (Express Cartoon)
def set_mtoon(node, fabric=DEFAULT_FABRIC, **values):
    """MD 2026.0 Express Cartoon: the fabric's material becomes Toon (MToon) with these values (MTOON keys)."""
    return set_material(node, fabric, type="toon", mtoon=values)


def vrm_mtoon(m, tex_index=None):
    """The VRMC_materials_mtoon 1.0 extension of a toon material (glTF).  tex_index(path) -> textureInfo or None."""
    t = m["mtoon"]
    ti = tex_index or (lambda p: None)
    ext = {"specVersion": "1.0", "transparentWithZWrite": False, "renderQueueOffsetNumber": 0,
           "shadeColorFactor": list(t["shadecolor"]), "shadingShiftFactor": float(t["shift"]), "shadingToonyFactor": float(t["toony"]),
           "giEqualizationFactor": float(t["gi"]), "matcapFactor": list(t["matcapcolor"]),
           "parametricRimColorFactor": list(t["rimcolor"]), "parametricRimFresnelPowerFactor": float(t["rimpower"]),
           "parametricRimLiftFactor": float(t["rimlift"]), "rimLightingMixFactor": float(t["rimmix"]),
           "outlineWidthMode": {"none": "none", "world": "worldCoordinates", "screen": "screenCoordinates"}[t["outlinemode"]],
           "outlineWidthFactor": float(t["outlinewidth"]), "outlineColorFactor": list(t["outlinecolor"]), "outlineLightingMixFactor": float(t["outlinemix"])}
    for key, path in (("shadeMultiplyTexture", t["shadetexture"]), ("matcapTexture", t["matcap"])):
        info = ti(path) if path else None
        if info is not None:
            ext[key] = info
    return ext


# ==== panels: front / back / side fabrics and Rendering Thickness (Garment Pattern)
def _edit_panels(pattern, names, label, fn):
    import garment_pattern as gp
    panels, nextid = gp.load(pattern)
    names = [names] if isinstance(names, str) else list(names)
    found = [p for p in panels if p["name"] in names]
    if len(found) != len(set(names)):
        raise ValueError("no panel %s" % sorted(set(names) - {p["name"] for p in found}))
    for p in found:
        fn(p)
    with hou.undos.group(label):
        gp.store(pattern, panels, nextid)
    return [p["name"] for p in found]


def set_panel_fabrics(pattern, names, back=None, side=None):
    """MD: Fabric Front/Back/Side Setting: the fabric of the panels' back and side ("" : the same as the front)."""
    def fn(p):
        front = p.get("fabric") or DEFAULT_FABRIC
        for key, v in (("fabric_back", back), ("fabric_side", side)):
            if v is None:
                continue
            if v in ("", front):
                p.pop(key, None)
            else:
                p[key] = str(v)
    return _edit_panels(pattern, names, "Fabric Front/Back/Side", fn)


def swap_front_back(pattern, names):
    """MD 2026.0: Swap Front and Back: the panels' front fabric and back fabric change places."""
    def fn(p):
        front = p.get("fabric") or DEFAULT_FABRIC
        back = p.get("fabric_back") or front
        if back == DEFAULT_FABRIC:
            p.pop("fabric", None)
        else:
            p["fabric"] = back
        if front == back:
            p.pop("fabric_back", None)
        else:
            p["fabric_back"] = front
    return _edit_panels(pattern, names, "Swap Front and Back Fabric", fn)


def set_render_thickness(pattern, names, value):
    """MD: Rendering Thickness of the panels (m; 0: their fabric's)."""
    v = _f(value, 0.0, RANGES["rthick"][1])

    def fn(p):
        if v > 0:
            p["rthick"] = v
        else:
            p.pop("rthick", None)
    return _edit_panels(pattern, names, "Rendering Thickness", fn)


def panel_sides(extra, panel, front):
    """(front, back, side) fabric of a panel from Garment Pattern's garment_extra."""
    e = (extra.get("panels") or {}).get(panel, {}) if extra else {}
    return front, e.get("fabric_back") or front, e.get("fabric_side") or front


def panel_rthick(extra, panel, mats, front):
    """A panel's Rendering Thickness: its own, else its front fabric's (m)."""
    e = (extra.get("panels") or {}).get(panel, {}) if extra else {}
    own = float(e.get("rthick") or 0.0)
    return own if own > 0 else float((mats.get(front) or DEFAULT)["rthick"])


def hidden_panels(sim):
    """Panels whose front fabric has Opacity 0: not drawn and not picked (MD: Opacity 0)."""
    geo = sim.geometry(0) if hasattr(sim, "geometry") else sim
    if geo is None or geo.findPointAttrib("patch") is None:
        return set()
    data = materials_data_geo(geo) if not hasattr(sim, "parm") or sim.parm("materials") is None else load(sim)
    mats = materials_of_data(data)
    patch = geo.pointStringAttribValues("patch")
    fab = geo.pointStringAttribValues("fabric") if geo.findPointAttrib("fabric") is not None else [DEFAULT_FABRIC] * len(patch)
    front = dict(zip(patch, fab))
    return {p for p, f in front.items() if f in mats and mats[f]["opacity"] <= 0.0}


def materials_data_geo(geo):
    """The materials json Garment Sim writes on its output (detail garment_materials), {} when none."""
    if geo is None or geo.findGlobalAttrib("garment_materials") is None:
        return {"fabrics": {}, "colorway": ""}
    text = geo.attribValue("garment_materials")
    data = json.loads(text) if text else {}
    data.setdefault("fabrics", {})
    data.setdefault("colorway", "")
    return data


def cook_sim_out(py):
    """Python SOP at Garment Sim's first output: the materials json as detail `garment_materials`, and the panels of
    an Opacity-0 front fabric see-through (Alpha 0: MD hides them)."""
    geo, sim = py.geometry(), py.parent()
    text = sim.evalParm("materials") if sim.parm("materials") is not None else ""
    geo.addAttrib(hou.attribType.Global, "garment_materials", "")
    geo.setGlobalAttribValue("garment_materials", text or "")
    if not text or geo.findPointAttrib("patch") is None:
        return
    data = json.loads(text)
    mats = materials_of_data(data)
    if not any(m["opacity"] <= 0.0 for m in mats.values()):
        return
    hidden = hidden_panels(geo)
    if not hidden or geo.findPrimAttrib("panel") is None:
        return
    names = np.array(geo.primStringAttribValues("panel"))
    alpha = np.where(np.isin(names, list(hidden)), 0.0, 1.0).astype(np.float32)
    if geo.findPrimAttrib("Alpha") is None:
        geo.addAttrib(hou.attribType.Prim, "Alpha", 1.0)
    old = np.frombuffer(geo.primFloatAttribValuesAsString("Alpha"), dtype=np.float32)
    geo.setPrimFloatAttribValuesFromString("Alpha", np.minimum(old, alpha).astype(np.float32).tobytes())


# ==== Garment Sim parameters <-> the chosen fabric's material (Materials folder)
PARM_KEYS = {"mattype": "type", "matcolor": "color", "mattexture": "texture", "mattexsize": "texsize", "mattexangle": "texangle",
             "mattexlock": "texlock", "matnormal": "normal", "matnormalstrength": "normalstrength", "matroughness": "roughness",
             "matroughnessmap": "roughnessmap", "matmetallic": "metallic", "matmetallicmap": "metallicmap", "matopacity": "opacity",
             "matopacitymap": "opacitymap", "matdisp": "displacement", "matdispscale": "dispscale", "matao": "ao", "matrthick": "rthick"}
MTOON_PARMS = {"mtshade": "shadecolor", "mttoony": "toony", "mtshift": "shift", "mtemission": "emission", "mtmatcap": "matcap",
               "mtrimcolor": "rimcolor", "mtrimpower": "rimpower", "mtrimlift": "rimlift", "mtoutlinemode": "outlinemode",
               "mtoutlinewidth": "outlinewidth", "mtoutlinecolor": "outlinecolor"}


def material_to_parms(sim):
    """Material fabric menu callback: show the chosen fabric's material."""
    m = material_of(sim, sim.evalParm("matfabric") or DEFAULT_FABRIC, raw=True)
    for parm, key in PARM_KEYS.items():
        p = sim.parmTuple(parm)
        if p is not None:
            v = m[key]
            p.set(v if isinstance(v, (list, tuple)) else (v,))
    for parm, key in MTOON_PARMS.items():
        p = sim.parmTuple(parm)
        if p is not None:
            v = m["mtoon"][key]
            p.set(v if isinstance(v, (list, tuple)) else (v,))


def material_from_parms(sim):
    """A material parameter's callback: store every value on the chosen fabric."""
    fabric = sim.evalParm("matfabric") or DEFAULT_FABRIC
    vals = {}
    for parm, key in PARM_KEYS.items():
        p = sim.parmTuple(parm)
        if p is not None:
            v = p.eval()
            vals[key] = list(v) if len(v) > 1 else v[0]
    vals["texlock"] = bool(vals.get("texlock", True))
    mt = {}
    for parm, key in MTOON_PARMS.items():
        p = sim.parmTuple(parm)
        if p is not None:
            v = p.eval()
            mt[key] = list(v) if len(v) > 1 else v[0]
    vals["mtoon"] = mt
    set_material(sim, fabric, **vals)


def import_pbr_from_parms(sim):
    fabric = sim.evalParm("matfabric") or DEFAULT_FABRIC
    base = sim.evalParm("mattexture")
    if not base:
        raise hou.Error("set the fabric's Texture (its base colour map) first")
    import_pbr_maps(sim, fabric, base)
    material_to_parms(sim)


def generate_from_parms(sim):
    if sim.parm("pbrnormal") is None:
        generate_pbr_maps(sim, sim.evalParm("matfabric") or DEFAULT_FABRIC)
    else:
        maps = tuple(k for k in ("normal", "roughness", "displacement", "metallic", "opacity") if sim.evalParm("pbr" + k))
        if not maps:
            raise hou.Error("choose the PBR maps to make")
        generate_pbr_maps(sim, sim.evalParm("matfabric") or DEFAULT_FABRIC, strength=sim.evalParm("pbrstrength"), maps=maps,
                          rough_range=sim.parmTuple("pbrrough").eval(), metal=sim.evalParm("pbrmetal"),
                          opacity_key=sim.evalParm("pbropkey"), opacity_threshold=sim.evalParm("pbropthreshold"))
    material_to_parms(sim)


def delete_texture_from_parms(sim):
    delete_texture(sim, sim.evalParm("matfabric") or DEFAULT_FABRIC, "texture")
    material_to_parms(sim)


def panel_material_to_parms(pattern):
    """Garment Pattern's Panel menu: the chosen panel's back / side fabric and Rendering Thickness."""
    import garment_pattern as gp
    if pattern.parm("pfabricback") is None:
        return
    name = pattern.evalParm("proppanel")
    p = next((x for x in gp.load(pattern)[0] if x["name"] == name), None)
    if p is None:
        return
    pattern.parm("pfabricback").set(p.get("fabric_back") or "")
    pattern.parm("pfabricside").set(p.get("fabric_side") or "")
    pattern.parm("prthick").set(float(p.get("rthick") or 0.0))


def panel_material_from_parms(pattern):
    name = pattern.evalParm("proppanel")
    if not name:
        return
    set_panel_fabrics(pattern, [name], back=pattern.evalParm("pfabricback"), side=pattern.evalParm("pfabricside"))
    set_render_thickness(pattern, [name], pattern.evalParm("prthick"))


def swap_from_parms(pattern):
    name = pattern.evalParm("proppanel")
    if name:
        swap_front_back(pattern, [name])
        panel_material_to_parms(pattern)


# ==== trims
def trim_material(style, prefix=""):
    """A button / buttonhole / topstitch style's material (its thread's with prefix "thread")."""
    m = dict(TRIM_MATERIAL)
    for k in TRIM_MATERIAL:
        key = prefix + k if prefix != "thread" or k != "color" else "threadcolor"
        if key in style and style[key] is not None:
            m[k] = style[key]
    if prefix == "thread" and style.get("threadmaterial", "separate") == "button":
        m = trim_material(style)
    return m


def as_pbr(m):
    """A trim material as the fabric material keys (roughness from gloss)."""
    out = complete({})
    r, mt = MATERIAL_TYPES.get(m.get("mattype", "plastic"), (0.35, 0.0))
    out.update(type=m.get("mattype", "plastic") if m.get("mattype") in MATERIAL_TYPES else "plastic", color=list(m["color"]), texture=m.get("texture", ""),
               roughness=float(1.0 - m.get("gloss", 1.0 - r)), metallic=float(mt if m.get("metallic") is None else m["metallic"]), opacity=float(m.get("opacity", 1.0)))
    return out


def slot_material(geo):
    """{slot: material (fabric keys)} of an output geometry: its detail `velvet_materials` (json)."""
    if geo is None or geo.findGlobalAttrib("velvet_materials") is None:
        return {}
    return json.loads(geo.attribValue("velvet_materials") or "{}")


# ==== Houdini materials for the slots
def build_materials(slots, root=MAT_ROOT, maps=None):
    """One Principled Shader per slot under `root` (made when missing): base colour, roughness, metallic, opacity and
    the slot's maps (`maps` {slot: {"texture", "normal", ...}} overrides, e.g. baked maps).  -> {slot: node path}."""
    parent_path, name = root.rsplit("/", 1)
    parent = hou.node(parent_path or "/")
    net = hou.node(root) or parent.createNode("matnet" if parent.childTypeCategory() != hou.vopNodeTypeCategory() else "subnet", name)
    out = {}
    for slot, m in slots.items():
        nm = safe(slot)
        n = net.node(nm) or net.createNode("principledshader::2.0", nm)
        mm = dict(m, **((maps or {}).get(slot) or {}))
        n.parmTuple("basecolor").set(tuple(mm.get("color", (1, 1, 1))))
        n.parm("rough").set(float(mm.get("roughness", 0.5)))
        n.parm("metallic").set(float(mm.get("metallic", 0.0)))
        n.parm("opac").set(float(mm.get("opacity", 1.0)))
        if mm.get("texture"):
            n.parm("basecolor_useTexture").set(1); n.parm("basecolor_texture").set(mm["texture"])
        if mm.get("normal"):
            n.parm("baseBumpAndNormal_enable").set(1); n.parm("baseBumpAndNormal_type").set("normal")
            n.parm("baseNormal_texture").set(mm["normal"])
            n.parm("baseNormal_scale").set(float(mm.get("normalstrength", 1.0)))
        if mm.get("displacement"):
            n.parm("dispTex_enable").set(1); n.parm("dispTex_texture").set(mm["displacement"])
            n.parm("dispTex_scale").set(float(mm.get("dispscale", 0.001)))
        if mm.get("roughnessmap"):
            n.parm("rough_useTexture").set(1); n.parm("rough_texture").set(mm["roughnessmap"])
        if mm.get("metallicmap"):
            n.parm("metallic_useTexture").set(1); n.parm("metallic_texture").set(mm["metallicmap"])
        if mm.get("opacitymap"):
            n.parm("opaccolor_useTexture").set(1); n.parm("opaccolor_texture").set(mm["opacitymap"])
        n.setUserData("velvet_material", json.dumps(mm, sort_keys=True))
        out[slot] = n.path()
    net.layoutChildren()
    return out


# ==== export of the garment with its materials
def _mesh_of(geo):
    """(P (N,3), faces [[point]], corner uv per face [[(u, v)]], corner N per face or None, slot per face) of a
    polygon geometry (vertex or point uv / N)."""
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    vuv, puv = geo.findVertexAttrib("uv"), geo.findPointAttrib("uv")
    vN, pN = geo.findVertexAttrib("N"), geo.findPointAttrib("N")
    has_slot = geo.findPrimAttrib("material_slot") is not None
    faces, uvs, nrm, slots = [], [], [], []
    for pr in geo.prims():
        vs = pr.vertices()
        if len(vs) < 3:
            continue
        faces.append([v.point().number() for v in vs])
        uvs.append([tuple((v.attribValue("uv") if vuv else v.point().attribValue("uv"))[:2]) if (vuv or puv) else (0.0, 0.0) for v in vs])
        nrm.append([tuple(v.attribValue("N") if vN else v.point().attribValue("N")) for v in vs] if (vN or pN) else None)
        slots.append(pr.attribValue("material_slot") if has_slot else "default")
    return P, faces, uvs, nrm, slots


def _gltf_material(slot, m, images, textures, base_dir):
    def tex(path):
        if not path:
            return None
        rel = os.path.relpath(os.path.abspath(path), base_dir).replace("\\", "/") if base_dir else path
        if rel not in images:
            images.append(rel)
            textures.append({"source": len(images) - 1})
        return {"index": images.index(rel)}
    pbr = {"baseColorFactor": list(m["color"]) + [float(m["opacity"])], "metallicFactor": float(m["metallic"]), "roughnessFactor": float(m["roughness"])}
    if m.get("texture"):
        pbr["baseColorTexture"] = tex(m["texture"])
    out = {"name": slot, "pbrMetallicRoughness": pbr, "doubleSided": True, "alphaMode": "BLEND" if m["opacity"] < 1.0 or m.get("opacitymap") else "OPAQUE",
           "extras": {"velvet": m}}
    if m.get("normal"):
        out["normalTexture"] = dict(tex(m["normal"]), scale=float(m.get("normalstrength", 1.0)))
    if m.get("ao"):
        out["occlusionTexture"] = tex(m["ao"])
    if m.get("type") == "toon":
        out["extensions"] = {"VRMC_materials_mtoon": vrm_mtoon(m, tex)}
        t = m["mtoon"]
        out["emissiveFactor"] = list(t["emission"])
        if t.get("emissiontexture"):
            out["emissiveTexture"] = tex(t["emissiontexture"])
    return out


def write_gltf(geo, path, materials=None):
    """The geometry as glTF 2.0 (.gltf + .bin beside it): one mesh, a primitive per material slot (triangles; uv
    flipped to glTF's top-left origin), the slots' materials (pbrMetallicRoughness; toon materials also
    VRMC_materials_mtoon, their full values in extras.velvet).  materials: {slot: material} (default: the geometry's
    detail velvet_materials).  -> path."""
    mats = materials if materials is not None else slot_material(geo)
    P, faces, uvs, nrm, slots = _mesh_of(geo)
    base_dir = os.path.dirname(os.path.abspath(path))
    os.makedirs(base_dir, exist_ok=True)
    order = list(dict.fromkeys(slots))
    blob = bytearray()
    views, accessors, prims, images, textures, gmats = [], [], [], [], [], []

    def add(arr, target, comp, kind):
        nonlocal blob
        while len(blob) % 4:
            blob.append(0)
        off = len(blob)
        blob += arr.tobytes()
        views.append({"buffer": 0, "byteOffset": off, "byteLength": arr.nbytes, "target": target})
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": int(arr.shape[0]), "type": kind}
        if kind == "VEC3" and comp == 5126:
            acc["min"] = arr.min(axis=0).tolist(); acc["max"] = arr.max(axis=0).tolist()
        accessors.append(acc)
        return len(accessors) - 1
    for slot in order:
        pos, uv, nn, idx = [], [], [], []
        for f, u, n, s in zip(faces, uvs, nrm, slots):
            if s != slot:
                continue
            k0 = len(pos)
            for j, pt in enumerate(f):
                pos.append(P[pt]); uv.append((u[j][0], 1.0 - u[j][1])); nn.append(n[j] if n is not None else (0.0, 0.0, 0.0))
            for j in range(1, len(f) - 1):                    # Houdini winds clockwise seen from the front: glTF wants counter-clockwise
                idx += [k0, k0 + j + 1, k0 + j]
        prim = {"attributes": {"POSITION": add(np.asarray(pos, dtype=np.float32), 34962, 5126, "VEC3"),
                               "TEXCOORD_0": add(np.asarray(uv, dtype=np.float32), 34962, 5126, "VEC2")},
                "indices": add(np.asarray(idx, dtype=np.uint32), 34963, 5125, "SCALAR"), "mode": 4}
        if any(n is not None for n in nrm):
            prim["attributes"]["NORMAL"] = add(np.asarray(nn, dtype=np.float32), 34962, 5126, "VEC3")
        m = complete(mats.get(slot) or {})
        prim["material"] = len(gmats)
        gmats.append(_gltf_material(slot, m, images, textures, base_dir))
        prims.append(prim)
    binname = os.path.splitext(os.path.basename(path))[0] + ".bin"
    with open(os.path.join(base_dir, binname), "wb") as f:
        f.write(bytes(blob))
    doc = {"asset": {"version": "2.0", "generator": "velvet garment_material.write_gltf"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"mesh": 0, "name": "garment"}], "meshes": [{"name": "garment", "primitives": prims}], "materials": gmats,
           "buffers": [{"uri": binname, "byteLength": len(blob)}], "bufferViews": views, "accessors": accessors}
    if images:
        doc["images"] = [{"uri": u} for u in images]
        doc["textures"] = textures
    if any("extensions" in m for m in gmats):
        doc["extensionsUsed"] = ["VRMC_materials_mtoon"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    return path


def write_usd(geo, path, materials=None):
    """The geometry as USD: a Mesh (points, faces, faceVarying st, normals), a GeomSubset and UsdPreviewSurface
    Material per slot, the material's values as attributes velvet:* (MToon: velvet:mtoon:*) and customData.  -> path."""
    from pxr import Usd, UsdGeom, UsdShade, Sdf, Gf, Vt
    mats = materials if materials is not None else slot_material(geo)
    P, faces, uvs, nrm, slots = _mesh_of(geo)
    stage = Usd.Stage.CreateNew(path) if not os.path.exists(path) else Usd.Stage.Open(path)
    if os.path.exists(path):
        stage.GetRootLayer().Clear()
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    root = UsdGeom.Xform.Define(stage, "/garment")
    stage.SetDefaultPrim(root.GetPrim())
    mesh = UsdGeom.Mesh.Define(stage, "/garment/mesh")
    mesh.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, p)) for p in P]))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray([len(f) for f in faces]))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray([int(i) for f in faces for i in f]))
    mesh.CreateOrientationAttr(UsdGeom.Tokens.leftHanded)    # Houdini's winding
    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.faceVarying)
    st.Set(Vt.Vec2fArray([Gf.Vec2f(float(u), float(v)) for us in uvs for u, v in us]))
    if all(n is not None for n in nrm):
        mesh.CreateNormalsAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, x)) for ns in nrm for x in ns]))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
    for slot in dict.fromkeys(slots):
        m = complete(mats.get(slot) or {})
        nm = safe(slot)
        sub = UsdGeom.Subset.Define(stage, "/garment/mesh/%s" % nm)
        sub.CreateElementTypeAttr(UsdGeom.Tokens.face)
        sub.CreateFamilyNameAttr("materialBind")
        sub.CreateIndicesAttr(Vt.IntArray([i for i, s in enumerate(slots) if s == slot]))
        mat = UsdShade.Material.Define(stage, "/garment/materials/%s" % nm)
        sh = UsdShade.Shader.Define(stage, "/garment/materials/%s/surface" % nm)
        sh.CreateIdAttr("UsdPreviewSurface")
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*m["color"]))
        sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(float(m["roughness"]))
        sh.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(float(m["metallic"]))
        sh.CreateInput("opacity", Sdf.ValueTypeNames.Float).Set(float(m["opacity"]))
        mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
        for key, slot_ in (("diffuseColor", "texture"), ("normal", "normal"), ("roughness", "roughnessmap"), ("metallic", "metallicmap")):
            if m.get(slot_):
                tx = UsdShade.Shader.Define(stage, "/garment/materials/%s/%s_tex" % (nm, slot_))
                tx.CreateIdAttr("UsdUVTexture")
                tx.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(m[slot_])
                tx.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)
                tx.CreateOutput("r", Sdf.ValueTypeNames.Float)
                out = "rgb" if key in ("diffuseColor", "normal") else "r"
                sh.CreateInput(key, Sdf.ValueTypeNames.Float3 if out == "rgb" else Sdf.ValueTypeNames.Float).ConnectToSource(tx.ConnectableAPI(), out)
        prim = mat.GetPrim()
        prim.CreateAttribute("velvet:type", Sdf.ValueTypeNames.String).Set(m["type"])
        prim.CreateAttribute("velvet:rthick", Sdf.ValueTypeNames.Float).Set(float(m["rthick"]))
        if m["type"] == "toon":
            for k, v in m["mtoon"].items():
                if isinstance(v, (list, tuple)):
                    prim.CreateAttribute("velvet:mtoon:" + k, Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*map(float, v)))
                elif isinstance(v, str):
                    prim.CreateAttribute("velvet:mtoon:" + k, Sdf.ValueTypeNames.String).Set(v)
                else:
                    prim.CreateAttribute("velvet:mtoon:" + k, Sdf.ValueTypeNames.Float).Set(float(v))
        prim.SetCustomDataByKey("velvet", json.dumps(m, sort_keys=True))
        UsdShade.MaterialBindingAPI.Apply(sub.GetPrim()).Bind(mat)
    stage.GetRootLayer().Save()
    return path


def write_sidecar(geo, path, materials=None):
    """The materials of an exported file (FBX keeps only names) as <path>.materials.json: {slot: material}."""
    mats = materials if materials is not None else slot_material(geo)
    out = path + ".materials.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"velvet_materials": 1, "materials": {k: complete(v) for k, v in mats.items()},
                   "mtoon": {k: vrm_mtoon(complete(v)) for k, v in mats.items() if complete(v)["type"] == "toon"}}, f, indent=1)
    return out
