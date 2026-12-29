"""Buttons, buttonholes and topstitches (MD: 27. Button, 25. Topstitch; docs/md_comparison.md).

Data.  Garment Pattern keeps them with the panels, in pattern space (garment_pattern.PANEL_EXTRA):
  "buttons":  [{"bid", "pos": [x, y], "angle": degrees, "thread": thread length m (0 - 0.01), "collide": bool,
               "style": name, "active": bool, "fixed": bool, "layers": sewing layer count, "flip": bool (on the back of
               the panel), "fasten": the buttonhole's hid or None, "lift": [x, y, z] the 3D offset of Move (3D) in the
               button's frame (tangent, normal, bitangent; Reset 3D Position clears it), "group": the id shared by the
               buttons made along a pattern at once, "meas": bool (2D Measurement shown)}, ...]
  "holes":    [{"hid", "pos", "angle", "zoff": m above the cloth (MD: Z Offset, 0.13 mm), "bind": where along its length
               (0 - 1) a fastened button sits (Bind Position), "style", "active", "fixed", "layers", "flip", "group",
               "meas"}, ...]
  "stitches": [{"tid", "edges": [edge id, ...] (one outline or internal segment, or consecutive ones), "range":
               [t0, t1] (fractions of the chain's length), "style", "flip" (an internal line's other side; the outline's
               are always inside), "extend" (an internal line carried to the outline, an outline segment's stitch over
               all of it), "offset": m (None: the style's), "pair": the tid of the other side of a Seamline Topstitch}]
Ids come from the pattern's counter (point ids).  The styles are node-wide: the pattern geometry's global
"trimstyles" (json {"button": [...], "hole": [...], "stitch": [...]}); "Default Button", "Default Buttonhole" and
"Default Topstitch" are always there and cannot be deleted or renamed.

Downstream.  Garment Pattern's cook writes the detail attribute `garment_trim` (trim_of): per panel the resolved
styles, the buttonholes' outlines and every stitch's thread lines in pattern space.  Garment Mesh carries it to Garment
Sim.  There garment_shape._gather turns the buttons into solver data (solver_trim): their weight added to the mass of
the cloth under them, and for each fastened pair a link between the button's place on its panel and the buttonhole's
Bind Position on the other (garment_link: button_force).  Garment Sim's second output (cook3d) is the 3D trim: the
buttons as rigid meshes in the frame of the cloth under them, the buttonholes and the thread lines bound to the
simulated surface by barycentric coordinates, so they follow the cloth frame by frame."""
import copy
import json
import math
import os
import zlib

import numpy as np

import hou
import garment_pattern as gp

KINDS = ("button", "hole", "stitch")
LIST = {"button": "buttons", "hole": "holes", "stitch": "stitches"}
ID = {"button": "bid", "hole": "hid", "stitch": "tid"}
DEFAULT = {"button": "Default Button", "hole": "Default Buttonhole", "stitch": "Default Topstitch"}
NEW_NAME = {"button": "Button", "hole": "Buttonhole", "stitch": "Topstitch"}
LABEL = {"button": "Button", "hole": "Buttonhole", "stitch": "Topstitch"}

BUTTON_SHAPES = ("2hole", "4hole", "shank", "snap", "toggle", "custom")
BUTTON_THREADS = ("cross", "parallel", "square")
HOLE_SHAPES = ("straight", "keyhole", "eyelet", "round", "image")
STITCH_KINDS = ("straight", "zigzag", "chain", "overlock", "pick")
FACES = ("front", "back", "both")
CORNERS = ("curved", "right", "smooth")
# style defaults; MD's own defaults are not published [unverified]: sizes of a common shirt button / buttonhole and a
# 3 mm topstitch 5 mm in
BUTTON_STYLE = {"name": DEFAULT["button"], "shape": "4hole", "width": 0.015, "thickness": 0.003, "weight": 1.0, "thread": "cross",
                "color": [0.92, 0.9, 0.84], "threadcolor": [0.85, 0.85, 0.8], "obj": "", "mesh": None, "segments": 24, "optimize": False,
                "texture": "", "gloss": 0.5, "opacity": 1.0, "mattype": "plastic", "threadtexture": "", "threadmaterial": "separate"}
HOLE_STYLE = {"name": DEFAULT["hole"], "shape": "straight", "width": 0.018, "height": 0.004, "color": [0.3, 0.3, 0.34], "image": "",
              "texture": "", "gloss": 0.2, "opacity": 1.0, "mattype": "fabric_matte"}
# Render: "3d" (thread geometry on the TRIM output) or "texture" (drawn into the baked maps only); texture / normal map
# along the thread (x along, y across), Normal Intensity -10 - 10, Exaggerate: a groove beside the thread in the normal bake
STITCH_STYLE = {"name": DEFAULT["stitch"], "preset": "single", "kind": "straight", "lines": 1, "length": 0.003, "space": 0.0015,
                "thickness": 0.0006, "offset": 0.005, "spacing": 0.004, "width": 0.003, "face": "front", "color": [0.95, 0.9, 0.75],
                "corner": "curved", "optimize": False, "render": "3d", "texture": "", "normalmap": "", "normalstrength": 1.0,
                "exaggerate": False, "exdepth": 0.0005, "exwidth": 0.0015, "exstrength": 1.0, "gloss": 0.3, "mattype": "fabric_shiny",
                "obj": "", "mesh": None, "opacitymap": "", "roughnessmap": "", "displacementmap": ""}
STYLE = {"button": BUTTON_STYLE, "hole": HOLE_STYLE, "stitch": STITCH_STYLE}
# MD's Style Preset of a topstitch (Custom, Bartack, Buttonhole, Single, Overlock, Pickstitch, Zigzag) and Double /
# Triple / Chain; a preset sets these keys, a value changed afterwards makes the style Custom
STITCH_PRESETS = {
    "single": {"kind": "straight", "lines": 1, "length": 0.003, "space": 0.0015, "width": 0.003},
    "double": {"kind": "straight", "lines": 2, "length": 0.003, "space": 0.0015, "width": 0.003, "spacing": 0.006},
    "triple": {"kind": "straight", "lines": 3, "length": 0.003, "space": 0.0015, "width": 0.003, "spacing": 0.005},
    "zigzag": {"kind": "zigzag", "lines": 1, "length": 0.002, "space": 0.0, "width": 0.003},
    "chain": {"kind": "chain", "lines": 1, "length": 0.003, "space": 0.0, "width": 0.0015},
    "bartack": {"kind": "zigzag", "lines": 1, "length": 0.0006, "space": 0.0, "width": 0.002},
    "buttonhole": {"kind": "zigzag", "lines": 2, "length": 0.0005, "space": 0.0, "width": 0.0015, "spacing": 0.0025},
    "overlock": {"kind": "overlock", "lines": 1, "length": 0.002, "space": 0.0, "width": 0.004, "offset": 0.0},
    "pickstitch": {"kind": "pick", "lines": 1, "length": 0.0008, "space": 0.006, "width": 0.003},
}
PRESETS = ("custom",) + tuple(STITCH_PRESETS)
PRESET_KEYS = {k for p in STITCH_PRESETS.values() for k in p}
# value ranges (m, g, counts)
RANGES = {"button": {"width": (0.002, 0.1), "thickness": (0.0005, 0.03), "weight": (0.0, 500.0), "segments": (6, 64), "gloss": (0.0, 1.0), "opacity": (0.0, 1.0)},
          "hole": {"width": (0.003, 0.1), "height": (0.001, 0.03), "gloss": (0.0, 1.0), "opacity": (0.0, 1.0)},
          "stitch": {"lines": (1, 5), "length": (0.0003, 0.02), "space": (0.0, 0.02), "thickness": (0.0001, 0.003), "offset": (0.0, 0.05),
                     "spacing": (0.001, 0.02), "width": (0.0, 0.01), "normalstrength": (-10.0, 10.0), "exdepth": (0.0, 0.005),
                     "exwidth": (0.0002, 0.01), "exstrength": (0.0, 10.0), "gloss": (0.0, 1.0)}}
MAT_TYPES = ("plastic", "metal", "fabric_matte", "fabric_shiny", "leather", "silk_satin", "velvet", "toon")   # garment_material.MATERIAL_TYPES
CHOICES = {"button": {"shape": BUTTON_SHAPES, "thread": BUTTON_THREADS, "mattype": MAT_TYPES, "threadmaterial": ("separate", "button")},
           "hole": {"shape": HOLE_SHAPES, "mattype": MAT_TYPES},
           "stitch": {"preset": PRESETS, "kind": STITCH_KINDS, "face": FACES, "corner": CORNERS, "render": ("3d", "texture", "obj"), "mattype": MAT_TYPES}}
BUTTON = {"angle": 0.0, "thread": 0.001, "collide": True, "active": True, "fixed": False, "layers": 2, "flip": False, "fasten": None,
          "lift": [0.0, 0.0, 0.0], "group": None, "meas": False}
HOLE = {"angle": 0.0, "zoff": 0.00013, "bind": 0.5, "active": True, "fixed": False, "layers": 2, "flip": False, "group": None, "meas": False}
STITCH = {"range": [0.0, 1.0], "flip": False, "extend": False, "offset": None, "pair": None}
STITCH_RENDER = ("render", "texture", "normalmap", "normalstrength", "exaggerate", "exdepth", "exwidth", "exstrength", "length", "width",
                 "gloss", "mattype", "mesh", "opacitymap", "roughnessmap", "displacementmap")                     # what the bake (garment_bake) reads of a topstitch's style
THREAD_MAX = 0.01                                       # MD: thread length 0 - 1 cm
OBJ_MAX = 1000                                          # Register Custom OBJ as Button: vertices at most
BUTTON_K = 1.0e4                                        # N/m: the link of a fastened button (as a seam's spring)
MASS_RADIUS = 0.01                                      # m: a button's weight goes to the cloth points within its radius, at least this


# ==== styles (node-wide)
def _pattern_geo(node):
    return node.parm("pattern").evalAsGeometry()


def load_styles(node):
    """{"button": [style, ...], "hole": [...], "stitch": [...]}: every style with all its keys, the default first."""
    geo = _pattern_geo(node)
    raw = {}
    if geo is not None and geo.findGlobalAttrib("trimstyles") is not None and geo.attribValue("trimstyles"):
        raw = json.loads(geo.attribValue("trimstyles"))
    out = {}
    for kind in KINDS:
        rows = [dict(STYLE[kind], **r) for r in raw.get(kind, []) if r.get("name")]
        if not any(r["name"] == DEFAULT[kind] for r in rows):
            rows.insert(0, copy.deepcopy(STYLE[kind]))
        out[kind] = rows
    return out


def raw_styles(node):
    """The node's whole trimstyles json (the buttons', buttonholes', topstitches' and the other style lists kept
    there: puckering (garment_pucker), graphics (garment_graphic))."""
    geo = _pattern_geo(node)
    if geo is not None and geo.findGlobalAttrib("trimstyles") is not None and geo.attribValue("trimstyles"):
        return json.loads(geo.attribValue("trimstyles"))
    return {}


def store_raw_styles(node, raw, label=None):
    geo = _pattern_geo(node)
    g = geo.freeze() if geo is not None else hou.Geometry()
    if g.findGlobalAttrib("trimstyles") is None:
        g.addAttrib(hou.attribType.Global, "trimstyles", "")
    g.setGlobalAttribValue("trimstyles", json.dumps(raw))
    if label:
        with hou.undos.group(label):
            node.parm("pattern").set(g)
    else:
        node.parm("pattern").set(g)


def store_styles(node, styles, label=None):
    """Write the styles to the node (one undo step when labelled); the other style lists stay."""
    geo = _pattern_geo(node)
    g = geo.freeze() if geo is not None else hou.Geometry()
    if g.findGlobalAttrib("trimstyles") is None:
        g.addAttrib(hou.attribType.Global, "trimstyles", "")
    raw = raw_styles(node)
    raw.update({k: styles[k] for k in KINDS})
    g.setGlobalAttribValue("trimstyles", json.dumps(raw))
    if label:
        with hou.undos.group(label):
            node.parm("pattern").set(g)
    else:
        node.parm("pattern").set(g)


def style_of(styles, kind, name):
    """The style called `name` (the default when there is none)."""
    rows = styles[kind]
    return next((r for r in rows if r["name"] == name), None) or next(r for r in rows if r["name"] == DEFAULT[kind])


def _style_names(styles, kind):
    return [r["name"] for r in styles[kind]]


def _fresh_name(styles, kind, base=None):
    used = set(_style_names(styles, kind))
    base = base or NEW_NAME[kind]
    if base not in used and base != NEW_NAME[kind]:
        return base
    return next("%s %d" % (base, k) for k in range(1, len(used) + 2) if "%s %d" % (base, k) not in used)


def _check(kind, key, value):
    """A style value checked and clamped: ranges, menus, colours, the topstitch preset."""
    if key in RANGES[kind]:
        lo, hi = RANGES[kind][key]
        v = float(value)
        v = min(max(v, lo), hi)
        return int(round(v)) if key in ("lines", "segments") else v
    if key in CHOICES[kind]:
        if value not in CHOICES[kind][key]:
            raise ValueError("%s %s: one of %s" % (LABEL[kind], key, ", ".join(CHOICES[kind][key])))
        return value
    if key in ("color", "threadcolor"):
        c = [float(x) for x in value]
        if len(c) != 3:
            raise ValueError("a colour is three numbers")
        return [min(max(x, 0.0), 1.0) for x in c]
    if key in ("optimize", "exaggerate"):
        return bool(value)
    if key in ("obj", "image", "texture", "threadtexture", "normalmap", "opacitymap", "roughnessmap", "displacementmap"):
        return str(value or "")
    if key == "mesh":
        return value
    raise ValueError("%s style has no %s" % (LABEL[kind], key))


def add_style(node, kind, name=None):
    """Create Additional Style: a new style with the default's values ("Button 1", "Button 2", ...).  -> its name."""
    styles = load_styles(node)
    new = copy.deepcopy(STYLE[kind])
    new["name"] = _fresh_name(styles, kind, name)
    styles[kind].append(new)
    store_styles(node, styles, "Create %s Style" % LABEL[kind])
    return new["name"]


def copy_style(node, kind, name):
    """Copy Style: a new style with this one's values.  -> its name."""
    styles = load_styles(node)
    new = copy.deepcopy(style_of(styles, kind, name))
    new["name"] = _fresh_name(styles, kind, name + " Copy")
    styles[kind].append(new)
    store_styles(node, styles, "Copy %s Style" % LABEL[kind])
    return new["name"]


def rename_style(node, kind, old, new):
    """Rename a style (the objects using it follow).  The default keeps its name."""
    if old == DEFAULT[kind]:
        raise ValueError("%s keeps its name" % old)
    new = str(new).strip()
    styles = load_styles(node)
    if not new or new in _style_names(styles, kind):
        raise ValueError("the name %r is empty or used" % new)
    if old not in _style_names(styles, kind):
        raise ValueError("no %s style %s" % (LABEL[kind].lower(), old))
    style_of(styles, kind, old)["name"] = new
    panels, nextid = gp.load(node)
    for panel, o in objects(panels, kind):
        if o.get("style") == old:
            o["style"] = new
    with hou.undos.group("Rename %s Style" % LABEL[kind]):
        gp.store(node, panels, nextid)
        store_styles(node, styles)
    return new


def reset_style(node, kind, name):
    """Reset Style: back to the default values (the name stays)."""
    styles = load_styles(node)
    s = style_of(styles, kind, name)
    keep = s["name"]
    s.clear()
    s.update(copy.deepcopy(STYLE[kind]), name=keep)
    store_styles(node, styles, "Reset %s Style" % LABEL[kind])
    return dict(s)


def users(panels, kind, name):
    """[(panel name, object id)] of the objects using this style."""
    return [(p["name"], o[ID[kind]]) for p, o in objects(panels, kind) if (o.get("style") or DEFAULT[kind]) == name]


def delete_style(node, kind, name):
    """Delete Style: the default cannot go; a topstitch style only while no topstitch uses it (MD); the buttons and
    buttonholes that used theirs take the default.  -> how many did."""
    if name == DEFAULT[kind]:
        raise ValueError("%s cannot be deleted" % name)
    styles = load_styles(node)
    if name not in _style_names(styles, kind):
        raise ValueError("no %s style %s" % (LABEL[kind].lower(), name))
    panels, nextid = gp.load(node)
    if kind == "stitch" and users(panels, kind, name):
        raise ValueError("%s is used by %d topstitches: apply another style to them first" % (name, len(users(panels, kind, name))))
    styles[kind] = [s for s in styles[kind] if s["name"] != name]
    n = 0
    for panel, o in objects(panels, kind):
        if o.get("style") == name:
            o["style"] = DEFAULT[kind]
            n += 1
    with hou.undos.group("Delete %s Style" % LABEL[kind]):
        gp.store(node, panels, nextid)
        store_styles(node, styles)
    return n


def delete_unused_styles(node, kind):
    """Every style of this kind that no object uses goes (not the default).  -> their names."""
    styles = load_styles(node)
    panels, _ = gp.load(node)
    used = {o.get("style") or DEFAULT[kind] for p, o in objects(panels, kind)}
    gone = [s["name"] for s in styles[kind] if s["name"] != DEFAULT[kind] and s["name"] not in used]
    if gone:
        styles[kind] = [s for s in styles[kind] if s["name"] not in gone]
        store_styles(node, styles, "Delete Unused %s Styles" % LABEL[kind])
    return gone


def set_style(node, kind, name, /, **values):
    """Change a style's values (the Property Editor of a style: Name, Shape, Size, Weight, ...).  A topstitch's
    "preset" puts that preset's values; a value the presets set, changed alone, makes it "custom".  -> the style."""
    styles = load_styles(node)
    s = style_of(styles, kind, name)
    if s["name"] != name:
        raise ValueError("no %s style %s" % (LABEL[kind].lower(), name))
    values = dict(values)
    new_name = values.pop("name", None)
    preset = values.pop("preset", None)
    if kind == "stitch" and preset is not None:
        _check(kind, "preset", preset)
        s["preset"] = preset
        s.update(STITCH_PRESETS.get(preset, {}))
    for key, v in values.items():
        s[key] = _check(kind, key, v)
        if kind == "stitch" and key in PRESET_KEYS:
            s["preset"] = "custom"
    store_styles(node, styles, "%s Style" % LABEL[kind])
    if new_name is not None and new_name != name:
        rename_style(node, kind, name, new_name)
        s["name"] = new_name
    return dict(s)


def apply_style(node, kind, name, ids):
    """Apply Style: the objects `ids` take this style (MD: assign a style from the list).  -> how many."""
    styles = load_styles(node)
    if name not in _style_names(styles, kind):
        raise ValueError("no %s style %s" % (LABEL[kind].lower(), name))
    return edit(node, "Apply %s Style" % LABEL[kind], lambda panels, ids_: set_props(panels, kind, ids, style=name))


def apply_new_style(node, kind, ids):
    """Apply New Style: a copy of the first object's style, given to the objects `ids`.  -> its name."""
    panels, _ = gp.load(node)
    first = next((o for p, o in objects(panels, kind) if o[ID[kind]] in set(ids)), None)
    if first is None:
        raise ValueError("no %s to apply a style to" % LABEL[kind].lower())
    name = copy_style(node, kind, first.get("style") or DEFAULT[kind])
    apply_style(node, kind, name, ids)
    return name


def read_obj(path):
    """(points (N,3), triangles (T,3)) of a Wavefront OBJ (v and f lines; polygons fanned)."""
    P, T = [], []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] == "v" and len(w) >= 4:
                P.append([float(x) for x in w[1:4]])
            elif w[0] == "f" and len(w) >= 4:
                idx = [int(t.split("/")[0]) for t in w[1:]]
                idx = [i - 1 if i > 0 else len(P) + i for i in idx]
                T += [[idx[0], idx[k], idx[k + 1]] for k in range(1, len(idx) - 1)]
    return np.array(P, dtype=float).reshape(-1, 3), np.array(T, dtype=np.int64).reshape(-1, 3)


def register_obj(node, name, path):
    """Register Custom OBJ as Button: the style `name` gets the OBJ's mesh as its shape (MD: the button's face looks
    up +Y, its origin is where it touches the cloth, units mm, at most 1000 vertices).  Its width and thickness become
    the mesh's size across (X, Z) and up (Y).  -> the style."""
    if not os.path.isfile(path):
        raise ValueError("no file %s" % path)
    P, T = read_obj(path)
    if not len(P) or not len(T):
        raise ValueError("%s has no faces" % path)
    if len(P) > OBJ_MAX:
        raise ValueError("%s has %d vertices: a custom button has at most %d" % (os.path.basename(path), len(P), OBJ_MAX))
    if T.max() >= len(P) or T.min() < 0:
        raise ValueError("%s has faces of missing vertices" % path)
    P = P / 1000.0                                        # mm -> m
    size = P.max(axis=0) - P.min(axis=0)
    mesh = {"P": np.round(P, 7).tolist(), "tris": T.tolist()}
    return set_style(node, "button", name, shape="custom", obj=path.replace("\\", "/"), mesh=mesh,
                     width=max(float(size[0]), float(size[2]), RANGES["button"]["width"][0]),
                     thickness=max(float(size[1]), RANGES["button"]["thickness"][0]))


def register_image(node, name, path):
    """Register Custom Image as Buttonhole: the style `name` is drawn as this image (a textured quad on the cloth).
    -> the style."""
    if not os.path.isfile(path):
        raise ValueError("no file %s" % path)
    if os.path.splitext(path)[1].lower() not in (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".bmp", ".rat"):
        raise ValueError("%s is not an image" % path)
    return set_style(node, "hole", name, shape="image", image=path.replace("\\", "/"))


STITCH_MAPS = ("normal", "opacity", "roughness", "displacement")   # Register Topstitch Texture: <stem>_<map>.<ext> beside <stem>.<ext>
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".bmp")


def check_stitch_obj(path):
    """(points (N,3) m, triangles) of a custom 3D topstitch OBJ, checked as MD wants it: at most OBJ_MAX vertices, in
    mm, the stitch's face up +Y, its origin where it touches the cloth (its lowest point at Y 0 and its X / Z middle
    at 0, within 10 % of its size), one stitch along +X."""
    if not os.path.isfile(path):
        raise ValueError("no file %s" % path)
    P, T = read_obj(path)
    if not len(P) or not len(T):
        raise ValueError("%s has no faces" % path)
    if len(P) > OBJ_MAX:
        raise ValueError("Too many vertices|%s has %d vertices: a custom topstitch has at most %d" % (os.path.basename(path), len(P), OBJ_MAX))
    if T.max() >= len(P) or T.min() < 0:
        raise ValueError("%s has faces of missing vertices" % path)
    P = P / 1000.0                                        # mm -> m
    lo, hi = P.min(axis=0), P.max(axis=0)
    size = hi - lo
    if size[0] <= 0:
        raise ValueError("Not a stitch|%s has no length along X" % os.path.basename(path))
    tol = 0.1 * float(size.max())
    if abs(lo[1]) > tol or abs((lo[0] + hi[0]) / 2) > tol or abs((lo[2] + hi[2]) / 2) > tol:
        raise ValueError("Origin|%s: its origin must be where it touches the cloth (lowest Y at 0, centred in X and Z)" % os.path.basename(path))
    if size[1] > max(size[0], size[2]) * 2:
        raise ValueError("Up axis|%s: the stitch must lie along X with its face up +Y" % os.path.basename(path))
    return P, T


def register_stitch_obj(node, name, path):
    """Register Topstitch (3D): the style `name` renders as this OBJ, one copy per stitch along the thread (Y the
    cloth's normal, X along the thread, stretched to the Stitch Length).  -> the style."""
    P, T = check_stitch_obj(path)
    size = P.max(axis=0) - P.min(axis=0)
    mesh = {"P": np.round(P, 7).tolist(), "tris": T.tolist(), "length": float(size[0])}
    return set_style(node, "stitch", name, render="obj", obj=path.replace("\\", "/"), mesh=mesh,
                     thickness=max(float(size[1]), RANGES["stitch"]["thickness"][0]))


def stitch_texture_set(path):
    """The five maps of a topstitch texture by MD's naming: <stem>.<ext> (diffuse), <stem>_normal, _opacity,
    _roughness, _displacement (any of the image extensions).  -> {"texture", "normalmap", ...} of those found."""
    stem, ext = os.path.splitext(path)
    if ext.lower() not in IMAGE_EXT:
        raise ValueError("%s is not an image" % path)
    if not os.path.isfile(path):
        raise ValueError("no file %s" % path)
    out = {"texture": path.replace("\\", "/")}
    for m in STITCH_MAPS:
        for e in (ext,) + IMAGE_EXT:
            q = "%s_%s%s" % (stem, m, e)
            if os.path.isfile(q):
                out[m + "map"] = q.replace("\\", "/")
                break
    return out


def register_stitch_texture(node, name, path=None, maps=None):
    """Register Topstitch (Texture): the style `name` is drawn into the bake (Render texture) with these maps: by the
    naming rule from the diffuse `path`, or a set of PNGs {"texture", "normalmap", "opacitymap", "roughnessmap",
    "displacementmap"}.  -> the style."""
    got = stitch_texture_set(path) if path else {}
    for k, v in (maps or {}).items():
        if k not in ("texture", "normalmap", "opacitymap", "roughnessmap", "displacementmap"):
            raise ValueError("a topstitch texture has no %s" % k)
        if v and not os.path.isfile(v):
            raise ValueError("no file %s" % v)
        got[k] = str(v or "").replace("\\", "/")
    if not got.get("texture"):
        raise ValueError("a topstitch texture needs its diffuse image")
    return set_style(node, "stitch", name, render="texture", **got)


def save_stitch_style(node, name, path):
    """Save Topstitch Style (.sst): the style as json (its maps and OBJ by path)."""
    st = style_of(load_styles(node), "stitch", name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"velvet_topstitch_style": 1, "style": st}, f, indent=1)
    return path


def open_stitch_style(node, path):
    """Open Topstitch Style (.sst): a new style of the file's values.  -> its name."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    st = data.get("style") or {}
    name = add_style(node, "stitch", st.get("name") or None)
    vals = {k: v for k, v in st.items() if k in STITCH_STYLE and k not in ("name", "preset")}
    set_style(node, "stitch", name, **vals)
    return name


# ==== the objects of the panels (pure: on a list of panels and an id counter [nextid])
def objects(panels, kind):
    """[(panel, object)] of every button / buttonhole / topstitch."""
    return [(p, o) for p in panels for o in p.get(LIST[kind]) or ()]


def find(panels, kind, oid):
    """(panel, object) with this id, or (None, None)."""
    return next(((p, o) for p, o in objects(panels, kind) if o[ID[kind]] == oid), (None, None))


def _panel(panels, name):
    p = next((q for q in panels if q["name"] == name), None)
    if p is None:
        raise ValueError("no panel %s" % name)
    return p


def _take(counter):
    v = counter[0]
    counter[0] += 1
    return v


def on_cloth(panel, pos):
    """pos lies on the panel's cloth: inside its outline, not in a hole."""
    import garment_internal as gi
    if len(panel["pts"]) < 3 or not gi.inside(pos, gi.ring(panel)):
        return False
    for s in panel.get("internals") or ():
        if s.get("hole") and s.get("closed") and gi.inside(pos, gi.shape_samples(s) + gi.shape_samples(s)[:1]):
            return False
    return True


def add(panels, counter, kind, panel, pos, **props):
    """Create Button / Create Buttonhole at pos (pattern space) in the panel.  -> the object."""
    if kind not in ("button", "hole"):
        raise ValueError("add makes buttons and buttonholes")
    p = _panel(panels, panel)
    pos = [float(pos[0]), float(pos[1])]
    if not on_cloth(p, pos):
        raise ValueError("%s: (%.1f, %.1f) mm is not on the cloth of %s" % (LABEL[kind], pos[0] * 1000, pos[1] * 1000, panel))
    o = dict(copy.deepcopy(BUTTON if kind == "button" else HOLE), style=DEFAULT[kind])
    o.update({k: v for k, v in props.items() if v is not None})
    o = _clean(kind, o)
    o[ID[kind]], o["pos"] = _take(counter), pos
    p.setdefault(LIST[kind], []).append(o)
    return o


def _clean(kind, o):
    """Object properties checked: angle in -180..180, thread 0 - 1 cm, layers 1 - 10, Z offset 0 - 5 mm, bind 0 - 1."""
    if "angle" in o:
        o["angle"] = (float(o["angle"]) + 180.0) % 360.0 - 180.0
    if kind == "button":
        o["thread"] = min(max(float(o.get("thread", 0.0)), 0.0), THREAD_MAX)
        o["lift"] = [float(x) for x in (o.get("lift") or (0.0, 0.0, 0.0))]
    if kind == "hole":
        o["zoff"] = min(max(float(o.get("zoff", HOLE["zoff"])), 0.0), 0.005)
        o["bind"] = min(max(float(o.get("bind", 0.5)), 0.0), 1.0)
    if "layers" in o:
        o["layers"] = int(min(max(int(o["layers"]), 1), 10))
    for k in ("collide", "active", "fixed", "flip", "meas"):
        if k in o:
            o[k] = bool(o[k])
    return o


def edge_line(panels, eid):
    """(panel, shape or None, polyline [(x, y)]) of an outline or internal edge."""
    o = gp.edge_owner(panels, eid)
    if o is None:
        raise ValueError("no edge %d" % eid)
    panel, shape, run = o
    src = shape["pts"] if shape is not None else panel["pts"]
    return panel, shape, [(q[0], q[1]) for q in gp.curve([src[i] for i in run])]


def _length(line):
    return float(sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:])))


def _at(line, s):
    """(point, unit tangent) at arc length s of a polyline."""
    run = 0.0
    for a, b in zip(line, line[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if d > 1e-15 and (run + d >= s or (a, b) == (line[-2], line[-1])):
            f = min(max((s - run) / d, 0.0), 1.0)
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
        run += d
    a, b = line[0], line[-1]
    d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return (a[0], a[1]), ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def along_places(line, count=None, spacing=None, start=0.0, end=0.0, mode="even", reverse=False):
    """Arc lengths of Create Buttons along Pattern Outline on a polyline of length L: "even" divides the stretch from
    `start` to L - `end` (m from the ends) evenly into `count` places (one: its middle); "repeat" starts at `start`
    and repeats every `spacing` (`count` places at most, never past L - `end`).  reverse: measured from the other end."""
    L = _length(line)
    a, b = float(start), L - float(end)
    if b < a - 1e-9:
        raise ValueError("start and end offsets (%.1f + %.1f mm) are longer than the line (%.1f mm)" % (start * 1000, end * 1000, L * 1000))
    if mode == "even":
        n = int(count or 2)
        s = [(a + b) / 2] if n == 1 else [a + k * (b - a) / (n - 1) for k in range(n)]
    elif mode == "repeat":
        if not spacing or spacing <= 0:
            raise ValueError("Repeat needs a spacing above 0")
        s, k = [], 0
        while a + k * spacing <= b + 1e-9 and (count is None or k < count):
            s.append(a + k * spacing)
            k += 1
    else:
        raise ValueError("mode: even or repeat")
    return [L - x for x in s] if reverse else s


def add_along(panels, counter, kind, eid, count=None, spacing=None, start=0.02, end=0.02, inset=0.015, mode="even", reverse=False, **props):
    """Create Buttons / Buttonholes along Pattern Outline (or an internal line): places along the edge `eid`
    (along_places), `inset` m into the panel (to the left of an outline edge: its inside; an internal line: its left,
    negative: right).  A buttonhole is turned across the edge unless an angle is given.  They share a group id.
    -> the objects."""
    panel, shape, line = edge_line(panels, eid)
    group = _take(counter)
    side = -1.0 if shape is not None and shape.get("closed") and shape.get("hole") else 1.0
    out = []
    for s in along_places(line, count, spacing, start, end, mode, reverse):
        q, t = _at(line, s)
        n = (-t[1] * side, t[0] * side)
        pos = (q[0] + n[0] * inset, q[1] + n[1] * inset)
        kw = dict(props)
        if kind == "hole" and kw.get("angle") is None:
            kw["angle"] = math.degrees(math.atan2(-n[1], -n[0]))   # across the edge, toward it
        kw["group"] = group
        out.append(add(panels, counter, kind, panel["name"], pos, **kw))
    return out


def ungroup(panels, kind, ids):
    """Ungroup: the objects leave their group."""
    n = 0
    for p, o in objects(panels, kind):
        if o[ID[kind]] in set(ids) and o.get("group") is not None:
            o["group"] = None
            n += 1
    return n


def group_of(panels, kind, oid):
    """Ids of the objects in the group of `oid` (Group Select), just it when it has none."""
    p, o = find(panels, kind, oid)
    if o is None:
        return []
    g = o.get("group")
    return [oid] if g is None else [q[ID[kind]] for _, q in objects(panels, kind) if q.get("group") == g]


# ---- symmetry: the partner of a panel and the map onto it
def sym_map(panels, name):
    """(partner panel, T) of a panel: its Linked Editing partner (the fit of the linked points, mirrored for a
    symmetric link), else the panel named for the other side (garment_arrange.mirror: front_l / front_r) mirrored
    left-right about the two panels' box centres.  None when it has none."""
    import garment_arrange
    p = _panel(panels, name)
    link = p.get("link") or {}
    named = {q["name"]: q for q in panels}
    if link.get("to") in named and link.get("pairs"):
        other = named[link["to"]]
        ids = {q[3]: (q[0], q[1]) for q in other["pts"]}
        src = [(q[0], q[1]) for q in p["pts"] if q[3] in link["pairs"] and link["pairs"][q[3]] in ids]
        dst = [ids[link["pairs"][q[3]]] for q in p["pts"] if q[3] in link["pairs"] and link["pairs"][q[3]] in ids]
        if len(src) >= 2:
            return other, gp.fit(src, dst, reflect=link["kind"] in (gp.SYM, gp.SYM_SEW))
    mate = garment_arrange.mirror(name)
    if mate in named and mate != name:
        a, b = gp.bbox([(q[0], q[1]) for q in p["pts"]]), gp.bbox([(q[0], q[1]) for q in named[mate]["pts"]])
        cxa, cya, cxb, cyb = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return named[mate], (-1.0, 0.0, 0.0, 1.0, cxb + cxa, cyb - cya)
    return None


def _map_angle(T, angle):
    d = gp.apply_vec(T, (math.cos(math.radians(angle)), math.sin(math.radians(angle))))
    return math.degrees(math.atan2(d[1], d[0]))


def duplicate_symmetric(panels, counter, kind, ids, swap=True):
    """Duplicate as Button / Buttonhole to Symmetric Pattern (swap: the other kind: a button gives a buttonhole,
    a buttonhole a button) and Copy to the Symmetric Pattern (swap False): each object's image on its panel's partner
    (sym_map).  -> [(source, new)]."""
    out = []
    for p, o in [(p, o) for p, o in objects(panels, kind) if o[ID[kind]] in set(ids)]:
        m = sym_map(panels, p["name"])
        if m is None:
            raise ValueError("%s has no symmetric pattern (Linked Editing, or a name with _l / _r)" % p["name"])
        other, T = m
        new_kind = ("hole" if kind == "button" else "button") if swap else kind
        keep = {k: copy.deepcopy(o[k]) for k in ("angle", "active", "layers", "flip") if k in o}
        if not swap:
            keep.update({k: copy.deepcopy(o[k]) for k in o if k not in (ID[kind], "pos", "fasten", "group")})
        keep["angle"] = _map_angle(T, o.get("angle", 0.0))
        new = add(panels, counter, new_kind, other["name"], gp.apply(T, o["pos"]), **keep)
        out.append((o, new))
    return out


# ---- clipboard: Copy / Paste / Mirror Paste
def copy_objects(panels, kind, ids):
    """Copy: {"kind", "items", "centre"} of the objects (their places relative to their centre)."""
    got = [copy.deepcopy(o) for p, o in objects(panels, kind) if o[ID[kind]] in set(ids)]
    if not got:
        raise ValueError("nothing to copy")
    c = (sum(o["pos"][0] for o in got) / len(got), sum(o["pos"][1] for o in got) / len(got))
    return {"kind": kind, "items": got, "centre": c}


def paste(panels, counter, clip, panel, at, count=1, step=(0.0, 0.0), mirror=False):
    """Paste (Copy/Paste Button: Number of copies and the Interval between them; Mirror Paste: the copies mirrored
    left-right about the pasted centre, their angles too) with the clipboard's centre at `at` in `panel`.  A copy that
    would not lie on the cloth is left out.  -> the new objects."""
    kind = clip["kind"]
    out = []
    for k in range(int(count)):
        for o in clip["items"]:
            dx, dy = o["pos"][0] - clip["centre"][0], o["pos"][1] - clip["centre"][1]
            if mirror:
                dx = -dx
            pos = (at[0] + dx + k * step[0], at[1] + dy + k * step[1])
            props = {kk: copy.deepcopy(v) for kk, v in o.items() if kk not in (ID[kind], "pos", "fasten", "group")}
            if mirror and "angle" in props:
                props["angle"] = 180.0 - props["angle"]
            try:
                out.append(add(panels, counter, kind, panel, pos, **props))
            except ValueError:
                continue
    return out


# ---- edits
def set_props(panels, kind, ids, **values):
    """Button / Buttonhole Property Setting: angle, thread length, collision, style, Z offset, Bind Position,
    activate / deactivate, fix, sewing layer count, flip, 2D measurement.  -> how many changed."""
    n = 0
    for p, o in objects(panels, kind):
        if o[ID[kind]] in set(ids):
            o.update({k: v for k, v in values.items() if v is not None})
            _clean(kind, o)
            n += 1
    return n


def move(panels, kind, ids, dx, dy, with_partner=False):
    """Move Button / Buttonhole in 2D (drag, Distance input): a fixed one stays; a buttonhole only inside its pattern
    (MD), so a move that would take one off its cloth is refused; a button moved off its panel onto another one goes to
    that panel.  with_partner (Shift: Move Fastened Button/Buttonhole): the fastened partners move too.  -> moved ids."""
    import garment_internal as gi
    todo = [(p, o) for p, o in objects(panels, kind) if o[ID[kind]] in set(ids) and not o.get("fixed")]
    if with_partner:
        other = "hole" if kind == "button" else "button"
        mates = {o.get("fasten") for p, o in todo} if kind == "button" else {b["bid"] for _, b in objects(panels, "button") if b.get("fasten") in {o["hid"] for _, o in todo}}
        move(panels, other, [m for m in mates if m is not None], dx, dy)
    moved = []
    for p, o in todo:
        new = [o["pos"][0] + dx, o["pos"][1] + dy]
        if on_cloth(p, new):
            o["pos"] = new
        elif kind == "button":
            pi = gi.panel_at(panels, new)
            if pi is None or not on_cloth(panels[pi], new):
                raise ValueError("Button %d: not moved off the cloth" % o["bid"])
            p[LIST[kind]].remove(o)
            o["pos"] = new
            panels[pi].setdefault(LIST[kind], []).append(o)
        else:
            raise ValueError("Buttonhole %d: a buttonhole moves only inside its pattern" % o["hid"])
        moved.append(o[ID[kind]])
    return moved


def delete(panels, kind, ids):
    """Delete: the objects go (a button's fastening with them).  -> how many."""
    ids = set(ids)
    n = 0
    for p in panels:
        rows = p.get(LIST[kind]) or []
        keep = [o for o in rows if o[ID[kind]] not in ids]
        n += len(rows) - len(keep)
        if keep:
            p[LIST[kind]] = keep
        else:
            p.pop(LIST[kind], None)
    if kind == "hole":
        for _, b in objects(panels, "button"):
            if b.get("fasten") in ids:
                b["fasten"] = None
    if kind == "stitch":
        for _, t in objects(panels, "stitch"):
            if t.get("pair") in ids:
                t["pair"] = None
    return n


def align(panels, kind, ids, axis="x"):
    """Align: the objects on one vertical (axis x: the first one's x) or horizontal line.  -> how many moved."""
    todo = [(p, o) for p, o in objects(panels, kind) if o[ID[kind]] in set(ids)]
    if len(todo) < 2:
        return 0
    k = 0 if axis == "x" else 1
    v = todo[0][1]["pos"][k]
    for p, o in todo[1:]:
        o["pos"][k] = v
    return len(todo) - 1


def distribute(panels, kind, ids):
    """Evenly Divide: the objects between the first and the last (in id order) at even steps.  -> how many moved."""
    todo = sorted([o for p, o in objects(panels, kind) if o[ID[kind]] in set(ids)], key=lambda o: o[ID[kind]])
    if len(todo) < 3:
        return 0
    a, b = todo[0]["pos"], todo[-1]["pos"]
    for i, o in enumerate(todo[1:-1], 1):
        f = i / (len(todo) - 1)
        o["pos"] = [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])]
    return len(todo) - 2


def reset_3d(panels, kind, ids):
    """Reset 3D Position: the buttons' 3D moves are dropped (they sit on the cloth again)."""
    return set_props(panels, kind, ids, lift=[0.0, 0.0, 0.0]) if kind == "button" else 0


def fasten(panels, bid, hid):
    """Fasten: the button and the buttonhole are fastened (the solver links them).  -> (button, hole)."""
    pb, b = find(panels, "button", bid)
    ph, h = find(panels, "hole", hid)
    if b is None or h is None:
        raise ValueError("no button %s / buttonhole %s" % (bid, hid))
    if pb is ph:
        raise ValueError("a button and a buttonhole of one panel are not fastened")
    for _, other in objects(panels, "button"):
        if other.get("fasten") == hid and other is not b:
            other["fasten"] = None                       # a buttonhole holds one button
    b["fasten"] = hid
    return b, h


def unfasten(panels, bid):
    pb, b = find(panels, "button", bid)
    if b is None:
        raise ValueError("no button %s" % bid)
    was, b["fasten"] = b.get("fasten"), None
    return was


def toggle_fasten(panels, bid, hid):
    """MD: a click on a button then a buttonhole fastens them; the same again unfastens.  -> True fastened."""
    pb, b = find(panels, "button", bid)
    if b is not None and b.get("fasten") == hid:
        unfasten(panels, bid)
        return False
    fasten(panels, bid, hid)
    return True


def fasten_many(panels, bids, hids):
    """Fasten by dragging over many: the buttons and the buttonholes paired in order along the direction they
    spread most.  -> [(bid, hid)]."""
    B = [o for p, o in objects(panels, "button") if o["bid"] in set(bids)]
    H = [o for p, o in objects(panels, "hole") if o["hid"] in set(hids)]
    if not B or not H:
        return []
    def key(rows):
        xs = [o["pos"][0] for o in rows]; ys = [o["pos"][1] for o in rows]
        k = 0 if max(xs) - min(xs) > max(ys) - min(ys) else 1
        return sorted(rows, key=lambda o: o["pos"][k])
    out = []
    for b, h in zip(key(B), key(H)):
        fasten(panels, b["bid"], h["hid"])
        out.append((b["bid"], h["hid"]))
    return out


def measure(panels, kind, oid):
    """2D measurement of a button / buttonhole: its distances (m) straight left, right, up and down to its pattern's
    outline: {"L" | "R" | "U" | "D": (distance, from, to)}."""
    import garment_internal as gi
    p, o = find(panels, kind, oid)
    if o is None:
        raise ValueError("no %s %s" % (LABEL[kind].lower(), oid))
    return gi.distances(p, [tuple(o["pos"])], "center")


# ---- topstitches
def _chain(panels, edges):
    """(panel, shape, polyline, corner arc lengths) of consecutive edges (one panel, the next starting where the one
    before ends)."""
    if not edges:
        raise ValueError("a topstitch needs a segment")
    line, corners, owner = [], [], None
    for eid in edges:
        panel, shape, l = edge_line(panels, eid)
        if owner is None:
            owner = (panel, shape)
        elif panel is not owner[0]:
            raise ValueError("the segments of one topstitch are of one pattern")
        if line and math.hypot(l[0][0] - line[-1][0], l[0][1] - line[-1][1]) > 1e-6:
            raise ValueError("segment %d does not start where the one before it ends" % eid)
        if line:
            corners.append(_length(line))
        line += l if not line else l[1:]
    return owner[0], owner[1], line, corners


def outline_chain(panel, start=None, end=None):
    """Edge ids of a panel's outline in order, from edge `start` to edge `end` (both included; None: all of it)."""
    ids = [eid for k, run, eid, line in gp.outline(panel)]
    if start is None:
        return ids
    i = ids.index(start)
    ids = ids[i:] + ids[:i]
    return ids[:ids.index(end) + 1] if end is not None else ids


def add_stitch(panels, counter, edges, rng=(0.0, 1.0), **props):
    """A topstitch on consecutive segments (Segment Topstitch: rng (0, 1); Free Topstitch: a part of them).  -> it."""
    edges = [int(e) for e in (edges if isinstance(edges, (list, tuple)) else [edges])]
    panel, shape, line, _ = _chain(panels, edges)
    t0, t1 = sorted((float(rng[0]), float(rng[1])))
    if t1 - t0 < 1e-6:
        raise ValueError("a topstitch needs a length")
    o = dict(copy.deepcopy(STITCH), style=DEFAULT["stitch"])
    o.update({k: v for k, v in props.items() if v is not None})
    o.update({"tid": _take(counter), "edges": edges, "range": [max(0.0, t0), min(1.0, t1)]})
    panel.setdefault("stitches", []).append(o)
    return o


def seamline_stitch(panels, counter, row, **props):
    """Seamline Topstitch: a topstitch on both sides of a seam (a Garment Sew row of garment_pattern.seam_rows), over
    the sewn stretches, each the other's pair.  -> (side a, side b)."""
    a = add_stitch(panels, counter, [row["a"]], row.get("ra") or (0.0, 1.0), **props)
    b = add_stitch(panels, counter, [row["b"]], row.get("rb") or (0.0, 1.0), **props)
    a["pair"], b["pair"] = b["tid"], a["tid"]
    return a, b


def edit_stitch(panels, tid, rng=None, length=None, move=None, offset=None, flip=None, style=None, extend=None):
    """Edit Topstitch: its stretch (rng), its length (m, from its start), moved along (m), its offset (m; None keeps,
    a negative value: the style's), the side (flip), the style, Extend.  -> the topstitch."""
    p, o = find(panels, "stitch", tid)
    if o is None:
        raise ValueError("no topstitch %s" % tid)
    L = _length(_chain(panels, o["edges"])[2])
    t0, t1 = o["range"]
    if rng is not None:
        t0, t1 = sorted((float(rng[0]), float(rng[1])))
    if length is not None:
        t1 = t0 + float(length) / max(L, 1e-9)
    if move is not None:
        d = float(move) / max(L, 1e-9)
        d = min(max(d, -t0), 1.0 - t1)
        t0, t1 = t0 + d, t1 + d
    t0, t1 = max(0.0, t0), min(1.0, t1)
    if t1 - t0 < 1e-6:
        raise ValueError("a topstitch needs a length")
    o["range"] = [t0, t1]
    if offset is not None:
        o["offset"] = None if offset < 0 else min(float(offset), RANGES["stitch"]["offset"][1])
    if flip is not None:
        o["flip"] = bool(flip)
    if style is not None:
        o["style"] = style
    if extend is not None:
        o["extend"] = bool(extend)
    return o


def symmetric_stitches(panels, counter, tids):
    """Copy a topstitch to the symmetric pattern: on the partner's segments that are the image of its own (sym_map),
    the stretch reversed where they run the other way.  -> the new topstitches."""
    out = []
    for p, o in [(p, o) for p, o in objects(panels, "stitch") if o["tid"] in set(tids)]:
        m = sym_map(panels, p["name"])
        if m is None:
            raise ValueError("%s has no symmetric pattern" % p["name"])
        other, T = m
        mapped, rev = [], []
        for eid in o["edges"]:
            _, shape, line = edge_line(panels, eid)
            a, b = gp.apply(T, line[0]), gp.apply(T, line[-1])
            mid = gp.apply(T, gp.along(line, 0.5))
            best = None
            for e2, l2 in _lines_of(other):              # the segment through the image's ends and middle
                d = max(min(gp._seg_near(q, u, v)[0] for u, v in zip(l2, l2[1:])) for q in (a, mid, b))
                if best is None or d < best[0]:
                    best = (d, e2, l2)
            if best is None or best[0] > 0.005:
                raise ValueError("segment %d has no image on %s" % (eid, other["name"]))
            l2 = best[2]
            mapped.append(best[1])
            rev.append(math.hypot(l2[0][0] - b[0], l2[0][1] - b[1]) < math.hypot(l2[0][0] - a[0], l2[0][1] - a[1]))
        if all(rev):
            mapped = mapped[::-1]
            rng = (1.0 - o["range"][1], 1.0 - o["range"][0])
        else:
            rng = tuple(o["range"])
        props = {k: copy.deepcopy(o[k]) for k in ("style", "extend", "offset") if k in o}
        props["flip"] = bool(o.get("flip")) if all(rev) else not o.get("flip")   # a mirror swaps the sides; running back, again
        out.append(add_stitch(panels, counter, mapped, rng, **props))
    return out


def _lines_of(panel):
    """[(edge id, polyline)] of a panel's outline and internal edges."""
    out = [(eid, [(q[0], q[1]) for q in line]) for k, run, eid, line in gp.outline(panel)]
    for s in panel.get("internals") or ():
        out += [(eid, [(q[0], q[1]) for q in line]) for k, run, eid, line in gp.ioutline(s)]
    return out


def stitch_at(panels, pos, r):
    """(panel, topstitch, distance) of the topstitch whose line passes nearest pos (within r), or None."""
    best = None
    for p, o in objects(panels, "stitch"):
        try:
            base = stitch_base(p, panels, o)[0]
        except ValueError:
            continue
        for a, b in zip(base, base[1:]):
            d, _ = gp._seg_near(pos, a, b)
            if d <= r and (best is None or d < best[2]):
                best = (p, o, d)
    return best


# ---- topstitch geometry in pattern space
def stitch_base(panel, panels, o):
    """(base polyline of a topstitch: its stretch of the segments, extended; side +1 / -1: the cloth's side of it)."""
    import garment_fabric
    pn, shape, line, corners = _chain(panels, o["edges"])
    t0, t1 = o.get("range") or (0.0, 1.0)
    if o.get("extend") and shape is None:
        t0, t1 = 0.0, 1.0                                 # an outline segment's topstitch carried to its corners
    L = _length(line)
    base = [tuple(q) for q in garment_fabric.sub_line(line, t0, t1)] if L > 0 else line
    if o.get("extend") and shape is not None and not shape.get("closed"):
        import garment_internal as gi
        rim = gi.ring(pn)
        base = [tuple(q) for q in garment_fabric._extend(base, list(zip(rim, rim[1:])))]
    if shape is None:
        side = 1.0                                        # the outline (counter-clockwise): its inside is on the left
    elif shape.get("closed") and shape.get("hole"):
        side = -1.0                                       # a hole: the cloth is outside it
    else:
        side = -1.0 if o.get("flip") else 1.0
    return base, side


def _offset(line, d):
    """The polyline moved d to its left (mitred corners, the mitre held to 4 d)."""
    P = np.asarray(line, dtype=float)
    if len(P) < 2 or abs(d) < 1e-12:
        return [tuple(q) for q in P]
    seg = P[1:] - P[:-1]
    L = np.linalg.norm(seg, axis=1)
    keep = np.r_[True, L > 1e-12]
    P = P[keep]
    seg = P[1:] - P[:-1]
    t = seg / np.linalg.norm(seg, axis=1)[:, None]
    n = np.c_[-t[:, 1], t[:, 0]]
    out = [P[0] + d * n[0]]
    for i in range(1, len(P) - 1):
        m = n[i - 1] + n[i]
        c = 1.0 + float(n[i - 1] @ n[i])
        if c < 1e-6:
            out.append(P[i] + d * n[i])
            continue
        v = m / c
        lv = float(np.linalg.norm(v))
        if lv > 4.0:
            v = v * 4.0 / lv
        out.append(P[i] + d * v)
    out.append(P[-1] + d * n[-1])
    return [tuple(q) for q in out]


def _round_corners(line, radius, min_turn=20.0):
    """Corner Type Curved / Smooth: the corners turning more than min_turn degrees rounded with this radius."""
    if radius <= 0 or len(line) < 3:
        return list(line)
    out = [line[0]]
    for i in range(1, len(line) - 1):
        A, V, B = np.asarray(line[i - 1], float), np.asarray(line[i], float), np.asarray(line[i + 1], float)
        u1, u2 = A - V, B - V
        l1, l2 = float(np.linalg.norm(u1)), float(np.linalg.norm(u2))
        if l1 < 1e-9 or l2 < 1e-9:
            continue
        u1, u2 = u1 / l1, u2 / l2
        inner = math.acos(min(max(float(u1 @ u2), -1.0), 1.0))  # the angle between the two legs
        if math.degrees(math.pi - inner) < min_turn:
            out.append(tuple(V))
            continue
        cut = min(radius / max(math.tan(inner / 2), 1e-6), 0.45 * l1, 0.45 * l2)
        P1, P2 = V + u1 * cut, V + u2 * cut
        for s in np.linspace(0.0, 1.0, 7):
            q = (1 - s) ** 2 * P1 + 2 * (1 - s) * s * V + s ** 2 * P2
            out.append(tuple(q))
    out.append(line[-1])
    return out


def _cum(line):
    P = np.asarray(line, dtype=float)
    return P, np.r_[0.0, np.cumsum(np.linalg.norm(P[1:] - P[:-1], axis=1))]


def _sample(P, cum, s):
    """(point, unit tangent) at arc length s."""
    k = int(np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(P) - 2))
    d = cum[k + 1] - cum[k]
    f = 0.0 if d <= 0 else (s - cum[k]) / d
    t = (P[k + 1] - P[k]) / (d if d > 0 else 1.0)
    return P[k] + f * (P[k + 1] - P[k]), t


def _piece(P, cum, s0, s1):
    q0, _ = _sample(P, cum, s0)
    q1, _ = _sample(P, cum, s1)
    inner = [P[k] for k in range(len(P)) if s0 < cum[k] < s1]
    return [tuple(q0)] + [tuple(q) for q in inner] + [tuple(q1)]


def thread_lines(base, side, style, offset=None):
    """The thread of a topstitch in pattern space: [polyline] for each of its Number of Lines (offset + k spacing
    from the base line to the cloth's side), cut into stitches of Stitch Length with Space between them (straight,
    pickstitch), a zigzag of Width (zigzag, bartack), loops (chain) or a zigzag from the line inward (overlock); the
    corners Curved / Right Angled / Smooth."""
    off = style["offset"] if offset is None else offset
    corner = style.get("corner", "curved")
    out = []
    for j in range(int(style["lines"])):
        d = (off + j * style["spacing"]) * side
        line = _offset(base, d)
        if corner != "right":
            line = _round_corners(line, max(abs(d), 0.002) * (1.0 if corner == "curved" else 3.0))
        P, cum = _cum(line)
        L = float(cum[-1])
        if L <= 1e-6:
            continue
        kind, ln, sp, w = style["kind"], max(style["length"], 1e-4), style["space"], style["width"]
        coarse = style.get("optimize")
        if kind in ("straight", "pick"):
            if sp <= 1e-6:
                out.append([tuple(q) for q in P])
                continue
            s = 0.0
            while s < L - 1e-6:
                e = min(s + ln, L)
                piece = _piece(P, cum, s, e)
                out.append([piece[0], piece[-1]] if coarse else piece)
                s += ln + sp
        elif kind in ("zigzag", "overlock"):
            n = max(int(L / (ln / 2)), 1)
            pts = []
            for k in range(n + 1):
                q, t = _sample(P, cum, min(k * L / n, L))
                nrm = np.array([-t[1], t[0]]) * side
                h = (0.5 if k % 2 == 0 else -0.5) * w
                if kind == "overlock":
                    h += 0.5 * w                          # from the line (k odd) to Width inward
                pts.append(tuple(q + nrm * h))
            out.append(pts)
        elif kind == "chain":
            s = 0.0
            m = 4 if coarse else 8
            while s < L - 1e-6:
                c, t = _sample(P, cum, min(s + ln / 2, L))
                nrm = np.array([-t[1], t[0]])
                loop = [tuple(c + t * (ln / 2) * math.cos(a) + nrm * (w / 2) * math.sin(a)) for a in np.linspace(0, 2 * math.pi, m + 1)]
                out.append(loop)
                s += ln + sp
    return out


def stitch_lines(panels, panel, o, styles):
    """The thread lines (pattern space) of topstitch o of panel."""
    base, side = stitch_base(panel, panels, o)
    st = style_of(styles, "stitch", o.get("style") or DEFAULT["stitch"])
    return thread_lines(base, side, st, o.get("offset"))


# ---- buttons and buttonholes in pattern space
def _rot(pos, angle, pts):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return [(pos[0] + c * x - s * y, pos[1] + s * x + c * y) for x, y in pts]


def _circle(r, n=24, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def hole_rings(h, style):
    """{"inner": the cut, "outer": its stitched rim} (closed polylines, pattern space) of a buttonhole of its style:
    Straight (a slot), Keyhole (a slot with a round end), Eyelet (a small round hole at the slot's end, rounded
    rim), Round, Image (a quad the image covers)."""
    w, hh, shape = style["width"], style["height"], style["shape"]
    if shape == "round":
        inner, outer = _circle(w * 0.3, 20), _circle(w / 2, 20)
    elif shape in ("keyhole", "eyelet"):
        r = hh * (0.45 if shape == "keyhole" else 0.3)
        end = -w / 2 + r
        arc = [(end + r * math.cos(a), r * math.sin(a)) for a in np.linspace(math.radians(30), math.radians(330), 12)]
        inner = [(w / 2, -0.0003), (w / 2, 0.0003)] + arc
        R = hh / 2 + (0.0004 if shape == "keyhole" else 0.0002)
        outer = [(w / 2 + 0.0005, -hh / 2), (w / 2 + 0.0005, hh / 2)] + \
                [(end + R * math.cos(a), R * math.sin(a)) for a in np.linspace(math.radians(90), math.radians(270), 10)]
    else:                                                  # straight, image
        inner = [(-w / 2, -0.0003), (w / 2, -0.0003), (w / 2, 0.0003), (-w / 2, 0.0003)]
        outer = [(-w / 2 - 0.0005, -hh / 2), (w / 2 + 0.0005, -hh / 2), (w / 2 + 0.0005, hh / 2), (-w / 2 - 0.0005, hh / 2)]
    return {"inner": _rot(h["pos"], h.get("angle", 0.0), inner), "outer": _rot(h["pos"], h.get("angle", 0.0), outer)}


def bind_point(h, style):
    """The Bind Position of a buttonhole: where a fastened button sits, along its length (0 one end, 1 the other)."""
    a = math.radians(h.get("angle", 0.0))
    f = (h.get("bind", 0.5) - 0.5) * style["width"]
    return (h["pos"][0] + f * math.cos(a), h["pos"][1] + f * math.sin(a))


def button_outline(b, style):
    """The 2D drawing of a button: its rim and its holes (polylines, pattern space)."""
    n = 8 if style.get("optimize") else int(style.get("segments", 24))
    R = style["width"] / 2
    out = [_rot(b["pos"], b.get("angle", 0.0), _circle(R, n) + _circle(R, n)[:1])]
    for c in _hole_places(style):
        ring = _circle(R * 0.09, 8, c[0], c[1])
        out.append(_rot(b["pos"], b.get("angle", 0.0), ring + ring[:1]))
    return out


def _hole_places(style):
    R = style["width"] / 2
    if style["shape"] == "2hole":
        return [(-R * 0.25, 0.0), (R * 0.25, 0.0)]
    if style["shape"] == "4hole":
        return [(-R * 0.25, -R * 0.25), (R * 0.25, -R * 0.25), (R * 0.25, R * 0.25), (-R * 0.25, R * 0.25)]
    return []


# ==== garment_trim: what goes downstream
TRIM_KEYS = ("buttons", "holes", "stitches", "pipings", "bindings", "puckers", "graphics")


def trim_of(panels, styles, raw=None):
    """The detail attribute `garment_trim` of Garment Pattern: {"panels": {name: {"flip", "buttons", "holes",
    "stitches", "pipings", "bindings", "puckers", "graphics"}}} with resolved styles, buttonhole rings and thread
    lines, piping / binding lines (garment_piping), puckered lines (garment_pucker), graphics (garment_graphic; raw:
    the node's whole trimstyles json); {} without trim."""
    import garment_piping, garment_pucker, garment_graphic
    raw = raw or {}
    prow = [dict(garment_pucker.STYLE, **r) for r in raw.get(garment_pucker.KEY, []) if r.get("name")]
    if not any(r["name"] == garment_pucker.DEFAULT_NAME for r in prow):
        prow.insert(0, copy.deepcopy(garment_pucker.STYLE))
    grow = [dict(garment_graphic.STYLE, **r) for r in raw.get(garment_graphic.KEY, []) if r.get("name")]
    out = {}
    for p in panels:
        e = {}
        e.update(garment_piping.trim_of(panels, p))
        pk = garment_pucker.trim_of(panels, p, prow)
        if pk:
            e["puckers"] = pk
        gg = garment_graphic.trim_of(panels, p, grow)
        if gg:
            e["graphics"] = gg
        bs = [dict(b, style=style_of(styles, "button", b.get("style") or DEFAULT["button"])) for b in p.get("buttons") or ()]
        hs = []
        for h in p.get("holes") or ():
            st = style_of(styles, "hole", h.get("style") or DEFAULT["hole"])
            hs.append(dict(h, style=st, rings=hole_rings(h, st), bindpos=list(bind_point(h, st))))
        ts = []
        for t in p.get("stitches") or ():
            st = style_of(styles, "stitch", t.get("style") or DEFAULT["stitch"])
            try:
                lines = stitch_lines(panels, p, t, styles)
            except ValueError:
                continue
            ts.append(dict({"tid": t["tid"], "lines": [[[round(float(q[0]), 6), round(float(q[1]), 6)] for q in l] for l in lines],
                            "thickness": st["thickness"], "color": st["color"], "face": st["face"], "style": st["name"]},
                           **{k: st[k] for k in STITCH_RENDER if k in st}))
        if bs:
            e["buttons"] = bs
        if hs:
            e["holes"] = hs
        if ts:
            e["stitches"] = ts
        if e:
            e["flip"] = bool(p.get("flipnormal"))
            out[p["name"]] = e
    return {"panels": out} if out else {}


def trim_of_geo(geo):
    if geo is None or geo.findGlobalAttrib("garment_trim") is None:
        return {}
    text = geo.attribValue("garment_trim")
    return json.loads(text) if text else {}


# ==== binding to the mesh: pattern positions -> triangles and barycentric weights
def bind(uv, tris, patch, panel, Q):
    """(triangle index (M,), weights (M, 3) of its three points) of pattern positions Q (M, 2) on the triangles of
    `panel`: the triangle that holds each one, else the nearest by its barycentric coordinates (clamped)."""
    uv = np.asarray(uv, dtype=float)[:, :2]
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    tris = np.asarray(tris)
    T = np.flatnonzero(np.asarray(patch)[tris[:, 0]] == panel) if len(tris) else np.zeros(0, dtype=np.int64)
    if not len(T):
        return None
    A, B, C = uv[tris[T, 0]], uv[tris[T, 1]], uv[tris[T, 2]]
    v0, v1 = B - A, C - A
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den = np.where(np.abs(den) < 1e-30, 1e-30, den)
    ti, W = np.zeros(len(Q), dtype=np.int64), np.zeros((len(Q), 3))
    for s in range(0, len(Q), 256):
        q = Q[s:s + 256]
        v2 = q[:, None, :] - A[None]
        d20, d21 = (v2 * v0).sum(-1), (v2 * v1).sum(-1)
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
        u = 1.0 - v - w
        bad = np.maximum(np.maximum(-u, -v), -w)
        k = bad.argmin(axis=1)
        r = np.arange(len(q))
        bw = np.clip(np.c_[u[r, k], v[r, k], w[r, k]], 0.0, None)
        bw /= np.maximum(bw.sum(1, keepdims=True), 1e-12)
        ti[s:s + 256], W[s:s + 256] = T[k], bw
    return ti, W


def _front_ordered(uv, tri, flip):
    """The triangle's points counter-clockwise in pattern space (its normal the front), clockwise for Flip Normal."""
    a, b, c = (int(x) for x in tri)
    ar = (uv[b, 0] - uv[a, 0]) * (uv[c, 1] - uv[a, 1]) - (uv[c, 0] - uv[a, 0]) * (uv[b, 1] - uv[a, 1])
    order = [0, 1, 2] if ar > 0 else [0, 2, 1]
    if flip:
        order = [order[0], order[2], order[1]]
    return order


def solver_trim(uv, tris, patch, thick, trim):
    """The solver's part of the buttons (garment_shape._gather): {"point_mass_add": (N,) kg, the weight of each
    active button shared by the points of its panel within its radius (at least MASS_RADIUS; by the barycentric
    weights of the triangle under it when none), "button_links": (L, 16) the fastened pairs: [a0 a1 a2 (the button's
    triangle, counter-clockwise: its normal the front of the button's panel) wa0..2, b0 b1 b2 wb0..2 (the buttonhole's
    Bind Position on its panel's triangle), gmin, gmax, k, sign]: the buttonhole's place is held on the button's line
    (along its panel's front normal, sign -1: a button on the back) between gmin (the two layers' collision
    thicknesses) and gmax = gmin + thread length}, and the collision thickness (N,) with Collision on: the points
    under a button (the buttonhole's panel's for a fastened one, which the button lies on) keep half the button's
    thickness from other cloth.  Empty arrays when there are no buttons."""
    uv = np.asarray(uv, dtype=float)[:, :2]
    tris = np.asarray(tris, dtype=np.int64)
    patch = np.asarray(patch)
    N = len(uv)
    add = np.zeros(N)
    th = np.array(thick, dtype=np.float32, copy=True)
    links = []
    panels = (trim or {}).get("panels", {})
    holes = {h["hid"]: (name, h) for name, e in panels.items() for h in e.get("holes") or ()}
    for name, e in panels.items():
        sel = np.flatnonzero(patch == name)
        for b in e.get("buttons") or ():
            if not b.get("active", True) or not len(sel):
                continue
            st = b["style"]
            q = np.asarray(b["pos"], dtype=float)
            R = max(st["width"] / 2, MASS_RADIUS)
            d = np.linalg.norm(uv[sel] - q, axis=1)
            near = sel[d < R]
            kg = float(st.get("weight", 0.0)) / 1000.0
            hit = bind(uv, tris, patch, name, q[None])
            if hit is None:
                continue
            t, W = hit[0][0], hit[1][0]
            if len(near) >= 3:
                w = 1.0 - d[d < R] / R + 0.1
                add[near] += kg * w / w.sum()
            else:
                add[tris[t]] += kg * W
            h = holes.get(b.get("fasten"))
            under = sel[d < st["width"] / 2]
            if h is not None and h[1].get("active", True):
                hname, hole = h
                hb = bind(uv, tris, patch, hname, np.asarray(hole.get("bindpos") or hole["pos"], dtype=float)[None])
                if hb is None:
                    continue
                ht, HW = hb[0][0], hb[1][0]
                if b.get("collide", True):
                    hsel = np.flatnonzero(patch == hname)
                    hd = np.linalg.norm(uv[hsel] - np.asarray(hole.get("bindpos") or hole["pos"]), axis=1)
                    on = hsel[hd < st["width"] / 2]
                    th[on] = np.maximum(th[on], st["thickness"] / 2)
                order = _front_ordered(uv, tris[t], e.get("flip"))
                a_ = tris[t][order]
                wa = W[order]
                base = np.asarray(thick, dtype=float)
                gmin = float(np.dot(wa, base[a_]) + np.dot(HW, base[tris[ht]])) * max(int(b.get("layers", 2)) - 1, 1)
                links.append(list(a_) + list(wa) + list(tris[ht]) + list(HW) + [gmin, gmin + float(b.get("thread", 0.0)), BUTTON_K,
                                                                              -1.0 if b.get("flip") else 1.0])
            elif b.get("collide", True):
                th[under] = np.maximum(th[under], st["thickness"] / 2)
    return {"point_mass_add": add.astype(np.float32), "button_links": np.array(links, dtype=np.float32).reshape(-1, 16)}, th


# ==== 3D: Garment Sim's second output
_BIND = {}


def mesh_arrays(geo):
    """(P (N,3), pattern (N,2), patch (N,), triangles (T,3)) of Garment Sim's garment."""
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    patch = np.array(geo.pointStringAttribValues("patch"))
    if geo.findPrimAttrib("p0") is not None:
        tris = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1).astype(np.int64)
    else:
        tris = np.array([[v.point().number() for v in pr.vertices()][:3] for pr in geo.prims()], dtype=np.int64).reshape(-1, 3)
    return P, uv, patch, tris


def front_normals(P, uv, tris, patch, flipped=()):
    """Unit normals (N,3) of the points: area-weighted, each triangle's toward the front of its pattern (counter-
    clockwise in pattern space; the back for the panels of Flip Normal)."""
    P, uv = np.asarray(P, dtype=float), np.asarray(uv, dtype=float)
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    n = np.cross(P[b] - P[a], P[c] - P[a])
    ar = (uv[b, 0] - uv[a, 0]) * (uv[c, 1] - uv[a, 1]) - (uv[c, 0] - uv[a, 0]) * (uv[b, 1] - uv[a, 1])
    s = np.where(ar < 0, -1.0, 1.0)
    if len(flipped):
        s = s * np.where(np.isin(np.asarray(patch)[a], list(flipped)), -1.0, 1.0)
    n *= s[:, None]
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, tris[:, k], n)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-12)


def _bindings(uv, patch, tris, trim):
    """Where every buttonhole ring point, stitch point and button lies on the mesh (cached for the mesh and trim)."""
    key = (len(uv), zlib.crc32(np.ascontiguousarray(uv, dtype=np.float32).tobytes()), zlib.crc32(np.ascontiguousarray(tris, dtype=np.int64).tobytes()),
           zlib.crc32(json.dumps(trim, sort_keys=True).encode("utf-8")))
    if key in _BIND:
        return _BIND[key]
    out = {"button": {}, "hole": {}, "stitch": {}}
    for name, e in trim.get("panels", {}).items():
        for b in e.get("buttons") or ():
            hit = bind(uv, tris, patch, name, np.asarray(b["pos"], dtype=float)[None])
            if hit is not None:
                out["button"][b["bid"]] = (int(hit[0][0]), hit[1][0])
        for h in e.get("holes") or ():
            rings = h["rings"]
            Q = np.array(rings["inner"] + rings["outer"] + [h.get("bindpos") or h["pos"]], dtype=float)
            hit = bind(uv, tris, patch, name, Q)
            if hit is not None:
                out["hole"][h["hid"]] = (hit, len(rings["inner"]))
        for t in e.get("stitches") or ():
            pts = [q for l in t["lines"] for q in l]
            if not pts:
                continue
            hit = bind(uv, tris, patch, name, np.array(pts, dtype=float))
            if hit is not None:
                out["stitch"][t["tid"]] = hit
    if len(_BIND) > 8:
        _BIND.clear()
    _BIND[key] = out
    return out


def _eval(P, N, tris, hit):
    t, W = hit
    X = (P[tris[t]] * W[:, :, None]).sum(axis=1)
    n = (N[tris[t]] * W[:, :, None]).sum(axis=1)
    return X, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _tangent(P, uv, tri, angle):
    """The 3D direction of pattern direction `angle` (degrees) on a triangle (its pattern -> 3D map)."""
    a, b, c = (int(x) for x in tri)
    E = np.c_[P[b] - P[a], P[c] - P[a]]
    U = np.c_[uv[b] - uv[a], uv[c] - uv[a]]
    if abs(np.linalg.det(U)) < 1e-18:
        return np.array([1.0, 0.0, 0.0])
    J = E @ np.linalg.inv(U)
    return J @ np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])


def button_mesh(style):
    """(points (K,3), triangles, thread polylines) of a button in its own frame: X across, Y up (its face), origin
    where it sits on the cloth (2 / 4 holes, shank, snap, toggle; custom: the registered OBJ)."""
    R, H = style["width"] / 2, style["thickness"]
    n = 8 if style.get("optimize") else int(style.get("segments", 24))
    if style["shape"] == "custom" and style.get("mesh"):
        return np.asarray(style["mesh"]["P"], dtype=float), np.asarray(style["mesh"]["tris"], dtype=np.int64), []
    def cylinder(r, y0, y1, cx=0.0, axis="y", m=n):
        P, T = [], []
        for k in range(m):
            a = 2 * math.pi * k / m
            if axis == "y":
                P += [(cx + r * math.cos(a), y0, r * math.sin(a)), (cx + r * math.cos(a), y1, r * math.sin(a))]
            else:                                          # along X from y0 to y1 (toggle), centred at height cx
                P += [(y0, cx + r * math.cos(a), r * math.sin(a)), (y1, cx + r * math.cos(a), r * math.sin(a))]
        c0, c1 = len(P), len(P) + 1
        P += [(cx, y0, 0.0), (cx, y1, 0.0)] if axis == "y" else [(y0, cx, 0.0), (y1, cx, 0.0)]
        for k in range(m):
            i, j = 2 * k, 2 * ((k + 1) % m)
            T += [(i, j, j + 1), (i, j + 1, i + 1), (c0, j, i), (c1, i + 1, j + 1)]
        return P, T
    parts = []
    shape = style["shape"]
    if shape == "shank":
        parts += [cylinder(R * 0.25, 0.0, H * 0.4, m=max(n // 2, 6)), cylinder(R, H * 0.4, H)]
    elif shape == "snap":
        parts += [cylinder(R, 0.0, H * 0.5), cylinder(R * 0.7, H * 0.5, H)]
    elif shape == "toggle":
        parts += [cylinder(H / 2, -R, R, cx=H / 2, axis="x", m=max(n // 2, 6))]
    else:
        parts += [cylinder(R, 0.0, H)]
    P, T = [], []
    for p_, t_ in parts:
        o = len(P)
        P += p_
        T += [(a + o, b + o, c + o) for a, b, c in t_]
    threads = []
    hp = _hole_places(style)
    y = H + 0.0002
    if len(hp) == 4:
        order = {"cross": [(0, 2), (1, 3)], "parallel": [(0, 1), (3, 2)], "square": [(0, 1), (1, 2), (2, 3), (3, 0)]}[style.get("thread", "cross")]
        threads = [[(hp[i][0], y, hp[i][1]), (hp[j][0], y, hp[j][1])] for i, j in order]
    elif len(hp) == 2:
        threads = [[(hp[0][0], y, hp[0][1]), (hp[1][0], y, hp[1][1])]]
    return np.array(P, dtype=float), np.array(T, dtype=np.int64), threads


def _ring_resample(R, m):
    """m points at even steps around a closed outline (K,3)."""
    R = np.vstack([R, R[:1]])
    P, cum = _cum(R)
    return np.array([_sample(P, cum, s)[0] for s in np.linspace(0.0, cum[-1], m, endpoint=False)])


def build3d(P, uv, patch, tris, trim, show=None, seam_pairs=()):
    """The 3D trim on the garment's current shape P: {"geo": hou.Geometry, "buttons": {bid: {"origin", "normal",
    "x", "attach"}}, "holes": {hid: {"bind", "normal", "points"}}, "stitches": {tid: (points (K,3), surface (K,3))}}.
    Buttons: their mesh in the frame of the cloth under them (Y the front normal, X the pattern direction of their
    angle), at their place lifted by thread length and the layers (a fastened button on top of its buttonhole's
    cloth), plus their 3D offset (Move 3D); buttonholes: their rings on the cloth, Z Offset above it; topstitches:
    their thread lines on the cloth half a thread above it on the face(s) of their style.  show: {"button", "hole",
    "stitch": bool}."""
    show = show or {"button": True, "hole": True, "stitch": True}
    P, uv = np.asarray(P, dtype=float), np.asarray(uv, dtype=float)
    tris = np.asarray(tris, dtype=np.int64)
    panels = trim.get("panels", {})
    flipped = [n for n, e in panels.items() if e.get("flip")]
    N = front_normals(P, uv, tris, patch, flipped)
    bd = _bindings(uv, patch, tris, trim)
    geo = hou.Geometry()
    geo.addAttrib(hou.attribType.Prim, "trimkind", "")
    geo.addAttrib(hou.attribType.Prim, "trimid", -1)
    geo.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
    geo.addAttrib(hou.attribType.Point, "width", 0.0)
    geo.addAttrib(hou.attribType.Prim, "texture", "")
    geo.addAttrib(hou.attribType.Prim, "material_slot", "")
    geo.addAttrib(hou.attribType.Prim, "shop_materialpath", "")
    info = {"buttons": {}, "holes": {}, "stitches": {}}
    import garment_material as gm
    mats = {}

    def slot(kind, st, prefix=""):
        """The material slot of a trim style (garment_material): <kind>_<style name>."""
        name = gm.safe("%s_%s" % (kind, st["name"]))
        if name not in mats:
            mats[name] = gm.as_pbr(gm.trim_material(st, prefix))
        return name

    def polys(points, faces, kind, oid, color, closed=True, width=0.0, mslot=""):
        pts = geo.createPoints([tuple(float(c) for c in q) for q in points])
        if width:
            for p in pts:
                p.setAttribValue("width", float(width))
        made = []
        for f in faces:
            pr = geo.createPolygon(is_closed=closed)
            for i in f:
                pr.addVertex(pts[i])
            pr.setAttribValue("trimkind", kind); pr.setAttribValue("trimid", int(oid)); pr.setAttribValue("Cd", tuple(color))
            if mslot:
                pr.setAttribValue("material_slot", mslot); pr.setAttribValue("shop_materialpath", gm.mat_path(mslot))
            made.append(pr)
        return made
    holes3d = {}
    for name, e in panels.items():
        for h in e.get("holes") or ():
            got = bd["hole"].get(h["hid"])
            if got is None:
                continue
            hit, ni = got
            X, n = _eval(P, N, tris, hit)
            sgn = -1.0 if h.get("flip") else 1.0
            X = X + n * sgn * float(h.get("zoff", HOLE["zoff"]))
            holes3d[h["hid"]] = {"bind": X[-1], "normal": n[-1] * sgn, "points": X[:-1], "surface": X[:-1] - n[:-1] * sgn * float(h.get("zoff", HOLE["zoff"]))}
            info["holes"][h["hid"]] = holes3d[h["hid"]]
            if not show.get("hole", True):
                continue
            inner, outer = X[:ni], X[ni:-1]
            st = h["style"]
            if st["shape"] == "image":
                made = polys(outer, [list(range(len(outer)))], "hole", h["hid"], (1.0, 1.0, 1.0), mslot=slot("hole", dict(st, texture=st.get("image", ""))))
                made[0].setAttribValue("texture", st.get("image", ""))
                uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
                if geo.findVertexAttrib("uv") is None:
                    geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
                for v, (u_, v_) in zip(made[0].vertices(), uvs):
                    v.setAttribValue("uv", (u_, v_, 0.0))
                continue
            # the rim: a band between the cut and the outer outline, each outline resampled to the same count
            m = 24
            a_, b_ = _ring_resample(inner, m), _ring_resample(outer, m)
            # pair each outer point with the nearest inner one around (both counter-clockwise)
            shift = int(np.argmin(np.linalg.norm(a_ - b_[0], axis=1)))
            a_ = np.roll(a_, -shift, axis=0)
            pts = np.vstack([a_, b_])
            faces = [[k, (k + 1) % m, m + (k + 1) % m, m + k] for k in range(m)]
            polys(pts, faces, "hole", h["hid"], st["color"], mslot=slot("hole", st))
    for name, e in panels.items():
        for b in e.get("buttons") or ():
            got = bd["button"].get(b["bid"])
            if got is None:
                continue
            t, W = got
            X, n = _eval(P, N, tris, (np.array([t]), W[None]))
            X, n = X[0], n[0]
            st = b["style"]
            sgn = -1.0 if b.get("flip") else 1.0
            y = n * sgn
            x = _tangent(P, uv, tris[t], b.get("angle", 0.0))
            x = x - y * float(x @ y)
            x = x / max(np.linalg.norm(x), 1e-12)
            z = np.cross(x, y)
            if sgn < 0:
                x = -x                                     # on the back: seen from there it keeps its turn
            lift = float(b.get("thread", 0.0)) + 0.0005
            h3 = holes3d.get(b.get("fasten"))
            if h3 is not None:                             # fastened: on top of the buttonhole's cloth
                lift = max(lift, float((h3["bind"] - X) @ y) + 0.0002)
            L3 = np.asarray(b.get("lift") or (0.0, 0.0, 0.0), dtype=float)
            origin = X + y * lift + x * L3[0] + y * L3[1] + z * L3[2]
            info["buttons"][b["bid"]] = {"origin": origin, "normal": y, "x": x, "attach": X, "lift": lift}
            if not show.get("button", True):
                continue
            BP, BT, threads = button_mesh(st)
            M = np.c_[x, y, z]                             # columns: the frame's axes
            W3 = origin + BP @ M.T
            made = polys(W3, [list(f) for f in BT], "button", b["bid"], st["color"], mslot=slot("button", st))
            if st.get("texture"):                          # a planar map across the button's face (its X / Z frame)
                if geo.findVertexAttrib("uv") is None:
                    geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
                R = max(st["width"] / 2, 1e-6)
                for pr, f in zip(made, BT):
                    for v, i in zip(pr.vertices(), f):
                        v.setAttribValue("uv", (float(BP[i][0] / (2 * R) + 0.5), float(BP[i][2] / (2 * R) + 0.5), 0.0))
            for th in threads:
                polys(origin + np.asarray(th) @ M.T, [[0, 1]], "thread", b["bid"], st.get("threadcolor", (0.85, 0.85, 0.8)), closed=False, width=0.0005,
                      mslot=slot("buttonthread", st, "thread") if st.get("threadmaterial", "separate") == "separate" else slot("button", st))
    for name, e in panels.items():
        for t in e.get("stitches") or ():
            hit = bd["stitch"].get(t["tid"])
            if hit is None:
                continue
            X, n = _eval(P, N, tris, hit)
            faces = {"front": (1.0,), "back": (-1.0,), "both": (1.0, -1.0)}[t.get("face", "front")]
            lift = float(t["thickness"]) / 2 + 0.0001
            allp, surf = [], []
            for f in faces:
                Y = X + n * (f * lift)
                allp.append(Y); surf.append(X)
                if show.get("stitch", True) and t.get("render", "3d") == "obj" and t.get("mesh"):   # Register Topstitch (3D): the OBJ per stitch
                    ms = slot("stitch", {"name": t.get("style", "Topstitch"), "color": t["color"], "texture": t.get("texture", ""),
                                         "gloss": t.get("gloss", 0.3), "mattype": t.get("mattype", "fabric_shiny")})
                    MP = np.asarray(t["mesh"]["P"], dtype=float)
                    MT = [list(f) for f in t["mesh"]["tris"]]
                    mlen = max(float(t["mesh"].get("length", MP[:, 0].max() - MP[:, 0].min())), 1e-6)
                    x0 = float(MP[:, 0].min())
                    k = 0
                    for l in t["lines"]:
                        A, B = X[k], X[k + len(l) - 1]
                        nn = n[k] * f
                        ax = B - A - nn * float((B - A) @ nn)
                        L = float(np.linalg.norm(ax))
                        k += len(l)
                        if L < 1e-6:
                            continue
                        ax /= L
                        az = np.cross(ax, nn)
                        W3 = A + np.outer((MP[:, 0] - x0) * (L / mlen), ax) + np.outer(MP[:, 1], nn) + np.outer(MP[:, 2], az)
                        polys(W3, MT, "stitch", t["tid"], t["color"], mslot=ms)
                elif show.get("stitch", True) and t.get("render", "3d") == "3d":   # a texture topstitch is only baked (garment_bake)
                    k = 0
                    ms = slot("stitch", {"name": t.get("style", "Topstitch"), "color": t["color"], "texture": t.get("texture", ""),
                                         "gloss": t.get("gloss", 0.3), "mattype": t.get("mattype", "fabric_shiny")})
                    for l in t["lines"]:
                        polys(Y[k:k + len(l)], [list(range(len(l)))], "stitch", t["tid"], t["color"], closed=False, width=t["thickness"], mslot=ms)
                        k += len(l)
            info["stitches"][t["tid"]] = (np.vstack(allp), np.vstack(surf))
    import garment_piping, garment_graphic                 # piping tubes and binding bands, graphic decals
    info.update(garment_piping.build3d(P, uv, patch, tris, trim, N, polys, show.get("piping", True)))
    info["graphics"] = garment_graphic.build3d(P, uv, patch, tris, trim, N, polys, geo, show.get("graphic", True), seam_pairs)
    for name, e in panels.items():
        for kind in ("pipings", "bindings"):
            for o in e.get(kind) or ():
                slot_ = o.get("fabric") or garment_piping.DEFAULT_FABRIC
                if slot_ not in mats:
                    mats[slot_] = gm.complete({})
    mats.update(garment_graphic.decal_materials(trim))
    if mats:
        geo.addAttrib(hou.attribType.Global, "velvet_materials", "")
        geo.setGlobalAttribValue("velvet_materials", json.dumps(mats, sort_keys=True))
    return dict(info, geo=geo)


def cook3d(py):
    """Garment Sim's second output (python SOP `trim_3d`): the buttons, buttonholes and topstitches on the garment as
    the solver shows it, after the node's Display toggles Show Button / Show Buttonhole / Show Topstitch, and the
    node's OBJ trims (garment_objtrim.build3d, Show OBJ Trim), the zippers (garment_zipper.build3d, Show Zipper) and the
    laces (garment_sculpt.build_laces, Show Lace)."""
    geo, asset = py.geometry(), py.parent()
    src = py.inputs()[0].geometry()
    geo.clear()
    trim = trim_of_geo(src)
    objtrims = asset.parm("objtrims") is not None and bool(asset.evalParm("objtrims")) and (asset.parm("showobjtrims") is None or bool(asset.evalParm("showobjtrims")))
    zippers = src.findGlobalAttrib("seamzip") is not None and any(z > 0 for z in src.attribValue("seamzip"))
    if asset.parm("zippers") is not None:
        asset.evalParm("zippers")                         # (a slider moved: cook again)
    laces = asset.parm("craft") is not None and '"eyelets"' in asset.evalParm("craft")
    if (not trim and not objtrims and not zippers and not laces) or src.findPointAttrib("pattern") is None or src.findPointAttrib("patch") is None:
        return
    show = {k: (asset.parm(p) is None or bool(asset.evalParm(p))) for k, p in (("button", "showbuttons"), ("hole", "showholes"), ("stitch", "showstitches"),
                                                                                ("piping", "showpiping"), ("graphic", "showgraphic"))}
    P, uv, patch, tris = mesh_arrays(src)
    mats = {}                                              # the trims' materials (garment_material): detail velvet_materials
    if trim:
        pairs = []
        if any(g["style"].get("acrossseam") for e in trim.get("panels", {}).values() for g in e.get("graphics") or ()):
            import garment_graphic
            pairs = garment_graphic.seam_pairs_of_geo(src)
        g3 = build3d(P, uv, patch, tris, trim, show, seam_pairs=pairs)["geo"]
        if g3.findGlobalAttrib("velvet_materials") is not None:
            mats.update(json.loads(g3.attribValue("velvet_materials") or "{}"))
            import garment_material
            fab = garment_material.slot_material(src)      # pipings / bindings: their fabric's own material
            mats.update({k: v for k, v in fab.items() if k in mats})
        geo.merge(g3)
    if objtrims:                                           # OBJ trims glued on the garment (garment_objtrim), Show OBJ Trim
        import garment_objtrim
        out, _ = garment_objtrim.build3d(garment_objtrim.load(asset), garment_objtrim.cloth(src))
        geo.merge(out)
    if zippers:                                            # zippers (garment_zipper), Show Zipper
        import garment_zipper
        garment_zipper.cook3d(asset, src, geo, mats)
    if laces:                                              # Lacing (garment_sculpt.build_laces), Show Lace
        import garment_sculpt
        garment_sculpt.build_laces(asset, geo, P, patch, uv, tris)
    if mats:
        if geo.findGlobalAttrib("velvet_materials") is None:
            geo.addAttrib(hou.attribType.Global, "velvet_materials", "")
        geo.setGlobalAttribValue("velvet_materials", json.dumps(mats, sort_keys=True))


# ==== node-level edits (one undo step each)
def edit(node, label, fn):
    """fn(panels, counter) on the node's panels, stored as one undo step.  -> fn's result."""
    panels, nextid = gp.load(node)
    counter = [nextid]
    out = fn(panels, counter)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(node, panels, counter[0])
    return out


def node_add(node, kind, panel, pos, **props):
    return edit(node, "Create " + LABEL[kind], lambda P, c: add(P, c, kind, panel, pos, **props))


def node_along(node, kind, eid, **kw):
    return edit(node, "Create %ss along Pattern" % LABEL[kind], lambda P, c: add_along(P, c, kind, eid, **kw))


def node_symmetric(node, kind, ids, swap=True):
    return edit(node, "Duplicate to Symmetric Pattern", lambda P, c: duplicate_symmetric(P, c, kind, ids, swap))


def node_fasten(node, bid, hid):
    return edit(node, "Fasten", lambda P, c: fasten(P, bid, hid))


def node_unfasten(node, bid):
    return edit(node, "Unfasten", lambda P, c: unfasten(P, bid))


def node_stitch(node, edges, rng=(0.0, 1.0), **props):
    return edit(node, "Topstitch", lambda P, c: add_stitch(P, c, edges, rng, **props))


def node_seamline_stitch(node, sew, index, **props):
    """Seamline Topstitch on seam `index` (0-based) of Garment Sew `sew`."""
    row = gp.seam_rows(sew)[index]
    return edit(node, "Seamline Topstitch", lambda P, c: seamline_stitch(P, c, row, **props))


def set_show(node, kind, on):
    """Show / Hide Button, Buttonhole, Topstitch: the node's display toggle (Garment Pattern or Garment Sim)."""
    parm = node.parm({"button": "showbuttons", "hole": "showholes", "stitch": "showstitches"}[kind])
    if parm is None:
        raise ValueError("%s has no display toggle for %s" % (node.path(), kind))
    with hou.undos.disabler():
        parm.set(int(bool(on)))
    return bool(on)
