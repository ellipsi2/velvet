"""Graphics (MD: Graphic Style, Apply Graphic Image, Transform Graphic, Copy / Paste / Duplicate to Symmetric Pattern,
2D Graphic Measurement; docs/md_comparison.md rows 629, 631 - 639): images laid on the patterns, baked by Garment
Finish (garment_bake) into the maps and shown on the garment as decals (Garment Sim's TRIM output).

Styles (Garment Pattern's node-wide trimstyles json, key "graphic"): {"name", "image" (the diffuse, RGBA), "category":
"embroidery" | "logo" | "print" | "washing", "face": "front" | "back" | "both", "tile": "none" | "x" | "y" |
"pattern", "tilegap": [x, y] m between the tiles, "acrossseam" (it goes on over a seam onto the sewn pattern),
"normalmap", "normalstrength" (-10 - 10; with no normal map: the image's luminance as a height), "roughnessmap",
"roughness" (None: the fabric's), "metallicmap", "metallic" (None: the fabric's), "opacitymap" (the graphic's own
alpha times it), "opacity" (0 - 1), "color" (tint), "thickness" (m: its height on the displacement; embroidery),
"width", "height" (m: the size a new placement takes; the image's aspect)}.  Add (an image), Copy, Rename, Delete,
Replace Image, Assign, Assign to New.

Placements (a panel's "graphics", garment_pattern.PANEL_EXTRA): {"gid", "style", "pos": [x, y] its centre in pattern
space, "angle" (degrees), "size": [w, h] m, "zoff" (m above the cloth), "flip" (mirrored), "lock", "order", "meas"
(2D Graphic Measurement shown: "LRUD" of "outline" / "center")}.  Garment Pattern writes them resolved into
garment_trim (trim_of)."""
import copy
import json
import math
import os

import numpy as np

import hou

import garment_pattern as gp

KEY = "graphic"
CATEGORIES = ("embroidery", "logo", "print", "washing")
FACES = ("front", "back", "both")
TILES = ("none", "x", "y", "pattern")
STYLE = {"name": "", "image": "", "category": "print", "face": "front", "tile": "none", "tilegap": [0.0, 0.0], "acrossseam": False, "normalmap": "",
         "normalstrength": 1.0, "roughnessmap": "", "roughness": None, "metallicmap": "", "metallic": None, "opacitymap": "", "opacity": 1.0,
         "color": [1.0, 1.0, 1.0], "thickness": 0.0, "width": 0.1, "height": 0.1}
# a category's own values when a style is added (embroidery stands up from the cloth, a washing label is small)
CATEGORY = {"embroidery": {"thickness": 0.0008, "normalstrength": 2.0, "roughness": 0.6}, "logo": {}, "print": {"roughness": 0.7},
            "washing": {"width": 0.03, "height": 0.05}}
PLACE = {"pos": [0.0, 0.0], "angle": 0.0, "size": [0.1, 0.1], "zoff": 0.0003, "flip": False, "lock": False, "order": 0, "meas": None}
RANGES = {"normalstrength": (-10.0, 10.0), "opacity": (0.0, 1.0), "thickness": (0.0, 0.01), "width": (0.001, 5.0), "height": (0.001, 5.0),
          "roughness": (0.0, 1.0), "metallic": (0.0, 1.0)}
MAPS = ("image", "normalmap", "roughnessmap", "metallicmap", "opacitymap")
SEAM_FIT = 0.004                                        # m: a seam's two sides must fit one rigid move this well to carry graphics across
HEIGHT = 0.0005                                         # m: the image's luminance height at Normal Strength 1 (no normal map)


# ==== styles
def load_styles(node):
    import garment_trim as gt
    return [dict(copy.deepcopy(STYLE), **r) for r in gt.raw_styles(node).get(KEY, []) if r.get("name")]


def store_styles(node, rows, label=None):
    import garment_trim as gt
    raw = gt.raw_styles(node)
    raw[KEY] = rows
    gt.store_raw_styles(node, raw, label)


def style_of(rows, name):
    s = next((r for r in rows if r["name"] == name), None)
    if s is None:
        raise ValueError("no graphic style %s" % name)
    return s


def _fresh(rows, base):
    used = {r["name"] for r in rows}
    if base not in used:
        return base
    return next("%s %d" % (base, k) for k in range(1, len(used) + 2) if "%s %d" % (base, k) not in used)


def _image_size(path):
    """(width, height) pixels of an image file."""
    import garment_image
    a = garment_image.read(path)
    return a.shape[1], a.shape[0]


def _check(key, value):
    if key == "name":
        if not str(value).strip():
            raise ValueError("a style needs a name")
        return str(value).strip()
    if key in MAPS:
        v = str(value or "").replace("\\", "/")
        if v and not os.path.isfile(v):
            raise ValueError("no file %s" % v)
        return v
    if key == "category":
        if value not in CATEGORIES:
            raise ValueError("graphic category: one of %s" % ", ".join(CATEGORIES))
        return value
    if key == "face":
        if value not in FACES:
            raise ValueError("graphic face: one of %s" % ", ".join(FACES))
        return value
    if key == "tile":
        if value not in TILES:
            raise ValueError("graphic tiling: one of %s" % ", ".join(TILES))
        return value
    if key == "acrossseam":
        return bool(value)
    if key == "tilegap":
        g = [float(x) for x in value]
        return [max(g[0], 0.0), max(g[1], 0.0)]
    if key == "color":
        c = [float(x) for x in value]
        if len(c) != 3:
            raise ValueError("a colour is three numbers")
        return [min(max(x, 0.0), 1.0) for x in c]
    if key in ("roughness", "metallic") and value is None:
        return None
    if key in RANGES:
        lo, hi = RANGES[key]
        return min(max(float(value), lo), hi)
    raise ValueError("a graphic style has no %s" % key)


def add_style(node, image, name=None, category="print", width=None, **values):
    """Add Graphic: a style of an image (its name the file's, the size Width x the image's aspect).  -> the style."""
    rows = load_styles(node)
    s = copy.deepcopy(STYLE)
    s.update(CATEGORY[_check("category", category)])
    s["category"] = category
    s["image"] = _check("image", image)
    w_px, h_px = _image_size(s["image"])
    s["width"] = float(width) if width else s["width"]
    s["height"] = s["width"] * h_px / max(w_px, 1)
    for k, v in values.items():
        s[k] = _check(k, v)
    s["name"] = _fresh(rows, _check("name", name) if name else os.path.splitext(os.path.basename(image))[0])
    rows.append(s)
    store_styles(node, rows, "Garment Pattern: Add Graphic")
    return s


def copy_style(node, name):
    rows = load_styles(node)
    s = copy.deepcopy(style_of(rows, name))
    s["name"] = _fresh(rows, name + " Copy")
    rows.append(s)
    store_styles(node, rows, "Garment Pattern: Copy Graphic Style")
    return s


def set_style(node, name, /, **values):
    """Graphic style properties (renaming carries the placements).  -> the style."""
    rows = load_styles(node)
    s = style_of(rows, name)
    for k, v in values.items():
        v = _check(k, v)
        if k == "name" and v != name:
            if any(r["name"] == v for r in rows):
                raise ValueError("a style is called %s already" % v)
            _rename_users(node, name, v)
        s[k] = v
    store_styles(node, rows, "Garment Pattern: Graphic Style")
    return s


def replace_image(node, name, path):
    """Replace Image: the style's image another (its placements keep their size)."""
    return set_style(node, name, image=path)


def _rename_users(node, old, new):
    panels, nextid = gp.load(node)
    n = 0
    for p, g in objects(panels):
        if g["style"] == old:
            g["style"] = new
            n += 1
    if n:
        gp.store(node, panels, nextid)


def delete_style(node, name):
    """Delete a style and its placements."""
    rows = [r for r in load_styles(node) if r["name"] != name]
    panels, nextid = gp.load(node)
    for p in panels:
        if p.get("graphics"):
            p["graphics"] = [g for g in p["graphics"] if g["style"] != name]
            if not p["graphics"]:
                p.pop("graphics")
    with hou.undos.group("Garment Pattern: Delete Graphic Style"):
        gp.store(node, panels, nextid)
        store_styles(node, rows)
    return len(rows)


# ==== placements (pure: on a list of panels and an id counter [nextid])
def objects(panels):
    return [(p, g) for p in panels for g in p.get("graphics") or ()]


def find(panels, gid):
    return next(((p, g) for p, g in objects(panels) if g["gid"] == gid), (None, None))


def _panel(panels, name):
    p = next((q for q in panels if q["name"] == name), None)
    if p is None:
        raise ValueError("no panel %s" % name)
    return p


def corners(g):
    """The four corners (pattern space) of a placement's box, counter-clockwise from its lower left."""
    w, h = g["size"]
    a = math.radians(g["angle"])
    c, s = math.cos(a), math.sin(a)
    out = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        out.append((g["pos"][0] + c * x - s * y, g["pos"][1] + s * x + c * y))
    return out


def local(g, Q):
    """Image coordinates (u, v) (0 - 1 across the box, v up; mirrored when flipped) of pattern places Q (M,2)."""
    Q = np.asarray(Q, dtype=float).reshape(-1, 2)
    a = math.radians(g["angle"])
    d = Q - np.asarray(g["pos"], dtype=float)
    x = d[:, 0] * math.cos(a) + d[:, 1] * math.sin(a)
    y = -d[:, 0] * math.sin(a) + d[:, 1] * math.cos(a)
    u = x / max(g["size"][0], 1e-9) + 0.5
    v = y / max(g["size"][1], 1e-9) + 0.5
    if g.get("flip"):
        u = 1.0 - u
    return np.c_[u, v]


def apply_graphic(panels, counter, style, panel, pos=None, size=None, angle=0.0, outline=None, center=None, **props):
    """Apply Graphic Image: the style laid on `panel` (a style dict) at pos (its centre; None: the panel's middle),
    size (None: the style's), or placed by its distances to the outline (MD's position fields): outline / center
    {"L" | "R" | "U" | "D": m} from the graphic's box (outline) or centre (center) to the panel's outline.  -> it."""
    p = _panel(panels, panel)
    if pos is None:
        b = gp.bbox(p["pts"])
        pos = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    g = dict(copy.deepcopy(PLACE), gid=_take(counter), style=style["name"], pos=[float(pos[0]), float(pos[1])], angle=float(angle),
             size=[float(size[0]), float(size[1])] if size is not None else [style["width"], style["height"]],
             order=1 + max([x.get("order", 0) for _, x in objects(panels)] + [0]))
    for k, v in props.items():
        if k not in PLACE:
            raise ValueError("a graphic has no %s" % k)
        g[k] = copy.deepcopy(v)
    if min(g["size"]) <= 0:
        raise ValueError("a graphic needs a size")
    p.setdefault("graphics", []).append(g)
    if outline or center:
        place_by(panels, g["gid"], outline or center, "outline" if outline else "center")
    return g


def _take(counter):
    v = counter[0]
    counter[0] += 1
    return v


def distances(panels, gid, mode="outline"):
    """2D Graphic Measurement: {"L" | "R" | "U" | "D": (distance, from, to)} from the graphic's box (outline) or
    centre (center) straight left, right, up, down to its panel's outline."""
    import garment_internal as gi
    p, g = find(panels, gid)
    if g is None:
        raise ValueError("no graphic %s" % gid)
    return gi.distances(p, corners(g), mode)


def place_by(panels, gid, want, mode="outline"):
    """Move a graphic so its distances to the outline are `want` {"L" | "R" | "U" | "D": m} (Left before Right,
    Down before Up)."""
    p, g = find(panels, gid)
    if g.get("lock"):
        raise ValueError("Locked|the graphic is locked")
    d = distances(panels, gid, mode)
    dx = dy = 0.0
    if "L" in want and "L" in d:
        dx = float(want["L"]) - d["L"][0]
    elif "R" in want and "R" in d:
        dx = d["R"][0] - float(want["R"])
    if "D" in want and "D" in d:
        dy = float(want["D"]) - d["D"][0]
    elif "U" in want and "U" in d:
        dy = d["U"][0] - float(want["U"])
    g["pos"] = [g["pos"][0] + dx, g["pos"][1] + dy]
    return g


def transform(panels, gids, move=None, rotate=None, scale=None, zoff=None, pivot=None, keep_ratio=True):
    """Transform Graphic: moved (dx, dy), turned (degrees about pivot, default each one's centre), scaled ((sx, sy)
    or one factor; about pivot), Z offset.  Locked graphics stay.  -> the graphics changed."""
    out = []
    for gid in gids:
        p, g = find(panels, gid)
        if g is None or g.get("lock"):
            continue
        if move is not None:
            g["pos"] = [g["pos"][0] + float(move[0]), g["pos"][1] + float(move[1])]
        if rotate is not None:
            c = pivot if pivot is not None else g["pos"]
            a = math.radians(float(rotate))
            x, y = g["pos"][0] - c[0], g["pos"][1] - c[1]
            g["pos"] = [c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a)]
            g["angle"] = (g["angle"] + float(rotate)) % 360.0
        if scale is not None:
            sx, sy = (float(scale), float(scale)) if np.isscalar(scale) else (float(scale[0]), float(scale[1] if not keep_ratio else scale[0]))
            if sx <= 0 or sy <= 0:
                raise ValueError("a scale above 0")
            g["size"] = [g["size"][0] * sx, g["size"][1] * sy]
            if pivot is not None:
                g["pos"] = [pivot[0] + (g["pos"][0] - pivot[0]) * sx, pivot[1] + (g["pos"][1] - pivot[1]) * sy]
        if zoff is not None:
            g["zoff"] = min(max(float(zoff), 0.0), 0.05)
        out.append(g)
    return out


def set_props(panels, gids, **values):
    """Lock / Unlock, Flip, revert size (size=None with revert=style), order, meas, style."""
    out = []
    for gid in gids:
        p, g = find(panels, gid)
        if g is None:
            continue
        for k, v in values.items():
            if k not in PLACE and k != "style":
                raise ValueError("a graphic has no %s" % k)
            g[k] = copy.deepcopy(v)
        out.append(g)
    return out


def revert_size(panels, gids, rows):
    """Revert to Original Size: each graphic its style's width and height."""
    for gid in gids:
        p, g = find(panels, gid)
        if g is not None:
            s = style_of(rows, g["style"])
            g["size"] = [s["width"], s["height"]]
    return len(gids)


def order(panels, gid, how):
    """Bring to Front / Forward, Send Backward / to Back among all graphics (drawn and baked in order)."""
    allg = sorted([g for _, g in objects(panels)], key=lambda g: g.get("order", 0))
    g = next(x for x in allg if x["gid"] == gid)
    i = allg.index(g)
    allg.pop(i)
    j = {"front": len(allg), "back": 0, "forward": min(i + 1, len(allg)), "backward": max(i - 1, 0)}[how]
    allg.insert(j, g)
    for k, x in enumerate(allg):
        x["order"] = k + 1
    return [x["gid"] for x in allg]


def copy_graphics(panels, gids):
    """Copy (Ctrl+C): the graphics as a clipboard (their place relative to their own panel's box)."""
    clip = []
    for gid in gids:
        p, g = find(panels, gid)
        if g is not None:
            clip.append(copy.deepcopy(g))
    return clip


def paste(panels, counter, clip, panel, at=None, mirror=False):
    """Paste (Ctrl+V) / Mirror Paste (Ctrl+R): the clipboard's graphics on `panel`, their middle at `at` (None: where
    they were), mirrored left-right.  -> the new graphics."""
    p = _panel(panels, panel)
    if not clip:
        return []
    mid = np.mean([g["pos"] for g in clip], axis=0)
    out = []
    for g in clip:
        n = copy.deepcopy(g)
        n["gid"] = _take(counter)
        x, y = g["pos"][0] - mid[0], g["pos"][1] - mid[1]
        if mirror:
            x, n["angle"], n["flip"] = -x, (-g["angle"]) % 360.0, not g.get("flip")
        c = at if at is not None else mid
        n["pos"] = [float(c[0] + x), float(c[1] + y)]
        n["order"] = 1 + max([x_.get("order", 0) for _, x_ in objects(panels)] + [0])
        p.setdefault("graphics", []).append(n)
        out.append(n)
    return out


def duplicate_symmetric(panels, counter, gids):
    """Duplicate to Symmetric Pattern: each graphic's mirror image on its panel's symmetric partner (garment_trim's
    sym_map), mirrored.  -> the new graphics."""
    import garment_trim as gt
    out = []
    for gid in list(gids):
        p, g = find(panels, gid)
        if g is None:
            continue
        m = gt.sym_map(panels, p["name"])
        if m is None:
            raise ValueError("No symmetric pattern|%s has no symmetric pattern" % p["name"])
        other, T = m
        c = gp.apply(T, g["pos"])
        # the image of the graphic's x axis: its new angle; a mirror (T's determinant < 0) flips it
        ax = gp.apply(T, (g["pos"][0] + math.cos(math.radians(g["angle"])), g["pos"][1] + math.sin(math.radians(g["angle"]))))
        n = copy.deepcopy(g)
        n["gid"] = _take(counter)
        n["pos"] = [float(c[0]), float(c[1])]
        det = _det(T)
        ang = math.degrees(math.atan2(ax[1] - c[1], ax[0] - c[0]))
        if det < 0:                                   # mirrored: x flips, keep the image reading left-to-right mirrored
            n["flip"] = not g.get("flip")
            ang = (ang + 180.0) % 360.0
        n["angle"] = ang % 360.0
        n["order"] = 1 + max([x.get("order", 0) for _, x in objects(panels)] + [0])
        other.setdefault("graphics", []).append(n)
        out.append(n)
    return out


def _det(T):
    o = gp.apply(T, (0.0, 0.0))
    ex, ey = gp.apply(T, (1.0, 0.0)), gp.apply(T, (0.0, 1.0))
    return (ex[0] - o[0]) * (ey[1] - o[1]) - (ex[1] - o[1]) * (ey[0] - o[0])


def delete(panels, gids):
    n = 0
    for gid in gids:
        p, g = find(panels, gid)
        if g is not None:
            p["graphics"].remove(g)
            if not p["graphics"]:
                p.pop("graphics")
            n += 1
    return n


def at(panels, pos):
    """The topmost graphic whose box holds pos: (panel, graphic), or (None, None)."""
    import garment_internal as gi
    hits = [(p, g) for p, g in objects(panels) if gi.inside(pos, corners(g) + [corners(g)[0]])]
    if not hits:
        return None, None
    return max(hits, key=lambda h: h[1].get("order", 0))


def in_box(panels, box):
    """Box select: the graphics whose centre is in (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    return [g["gid"] for _, g in objects(panels) if x0 <= g["pos"][0] <= x1 and y0 <= g["pos"][1] <= y1]


def snap45(dx, dy):
    """Shift while dragging: the move along the nearest 45 degree direction."""
    a = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    L = dx * math.cos(a) + dy * math.sin(a)
    return L * math.cos(a), L * math.sin(a)


# ==== garment_trim (Garment Pattern's detail) and the bake
def trim_of(panels, p, rows):
    """The panel's graphics for garment_trim: each with its style resolved and its box."""
    out = []
    for g in sorted(p.get("graphics") or (), key=lambda g: g.get("order", 0)):
        s = next((r for r in rows if r["name"] == g["style"]), None)
        if s is None or not s.get("image"):
            continue
        out.append(dict(copy.deepcopy(g), style=copy.deepcopy(s), corners=[list(c) for c in corners(g)]))
    return out


def coverage(g, Q, wrap_tiles=True):
    """(inside (M,) bool, image coordinates (M,2)) of pattern places Q for a placement g (its style's Tile: none, x,
    y, pattern repeat the box, Tile Gap apart)."""
    uv = local(g, Q)
    tile = g["style"].get("tile", "none")
    gx = float(g["style"].get("tilegap", [0, 0])[0]) / max(g["size"][0], 1e-9)
    gy = float(g["style"].get("tilegap", [0, 0])[1]) / max(g["size"][1], 1e-9)
    u, v = uv[:, 0], uv[:, 1]
    inside = np.ones(len(uv), dtype=bool)
    if tile in ("x", "pattern"):
        pu = 1.0 + gx
        u = np.mod(u, pu)
        inside &= u <= 1.0
    else:
        inside &= (u >= 0) & (u <= 1)
    if tile in ("y", "pattern"):
        pv = 1.0 + gy
        v = np.mod(v, pv)
        inside &= v <= 1.0
    else:
        inside &= (v >= 0) & (v <= 1)
    return inside, np.c_[np.clip(u, 0, 1), np.clip(v, 0, 1)]


def seam_maps(pairs):
    """Rigid maps across seams: {(panel b, panel a): (R (2,2), t)} taking b's pattern places to a's frame (b's cloth
    laid on the other side of the seam), from the seams' sewn point pairs [(a, Qa, b, Qb)] (one fit per pair of
    panels, kept when it fits within SEAM_FIT)."""
    by = {}
    for a, Qa, b, Qb in pairs:
        if a == b:
            continue
        by.setdefault((a, b), ([], []))
        by[(a, b)][0].append(np.asarray(Qa, dtype=float)); by[(a, b)][1].append(np.asarray(Qb, dtype=float))
    out = {}
    for (a, b), (A, B) in by.items():
        A, B = np.vstack(A), np.vstack(B)
        if len(A) < 2:
            continue
        ca, cb = A.mean(0), B.mean(0)
        H = (B - cb).T @ (A - ca)
        U, S, Vt = np.linalg.svd(H)
        R = Vt.T @ U.T
        if np.linalg.det(R) < 0:                      # a proper turn only (the patterns both face front)
            Vt[-1] *= -1
            R = Vt.T @ U.T
        t = ca - R @ cb
        err = float(np.linalg.norm(B @ R.T + t - A, axis=1).max())
        if err <= SEAM_FIT:
            out[(b, a)] = (R, t)
            out[(a, b)] = (R.T, -R.T @ t)
    return out


def seam_pairs_of_geo(geo):
    """[(panel a, places a, panel b, places b)] of the active seams of Garment Sim's garment."""
    import garment_retopo as gr
    src = gr.source(geo)
    out = []
    for i, la, lb in src["seams"]:
        pa, pb = str(src["patch"][la[0]]), str(src["patch"][lb[0]])
        out.append((pa, src["q"][la][:, :2], pb, src["q"][lb][:, :2]))
    return out


def sample_maps(g, ic):
    """{"rgb", "alpha", "rough", "metal", "nxy" (the normal's slope in the image's axes, m/m)} of a graphic at image
    coordinates ic (M,2)."""
    import garment_image as gim
    s = g["style"]
    img = gim.read(s["image"], 4)
    c = gim.sample(img, ic[:, 0], ic[:, 1], wrap=False)
    alpha = c[:, 3] * float(s.get("opacity", 1.0))
    if s.get("opacitymap"):
        alpha = alpha * gim.sample(gim.read(s["opacitymap"], 1), ic[:, 0], ic[:, 1], wrap=False)[:, 0]
    rgb = c[:, :3] * np.asarray(s.get("color", (1, 1, 1)), dtype=float)
    out = {"rgb": rgb, "alpha": alpha}
    if s.get("roughnessmap"):
        out["rough"] = gim.sample(gim.read(s["roughnessmap"], 1), ic[:, 0], ic[:, 1], wrap=False)[:, 0]
    elif s.get("roughness") is not None:
        out["rough"] = np.full(len(ic), float(s["roughness"]))
    if s.get("metallicmap"):
        out["metal"] = gim.sample(gim.read(s["metallicmap"], 1), ic[:, 0], ic[:, 1], wrap=False)[:, 0]
    elif s.get("metallic") is not None:
        out["metal"] = np.full(len(ic), float(s["metallic"]))
    k = float(s.get("normalstrength", 1.0))
    if abs(k) > 1e-9:
        if s.get("normalmap"):
            nm = gim.sample(gim.read(s["normalmap"], 3), ic[:, 0], ic[:, 1], wrap=False) * 2 - 1
            z = np.maximum(nm[:, 2], 1e-3)
            out["nxy"] = np.c_[-nm[:, 0] / z, -nm[:, 1] / z] * k       # slope dh/dx, dh/dy (the normal is (-dh/dx, -dh/dy, 1))
        else:                                         # the image's luminance as a height (HEIGHT at strength 1)
            h_px, w_px = img.shape[:2]
            du, dv = 1.0 / w_px, 1.0 / h_px
            lum = lambda u, v: gim.sample(img, u, v, wrap=False)[:, :3] @ np.array([0.2126, 0.7152, 0.0722]) * gim.sample(img, u, v, wrap=False)[:, 3]
            hx = (lum(ic[:, 0] + du, ic[:, 1]) - lum(ic[:, 0] - du, ic[:, 1])) / (2 * du * g["size"][0])
            hy = (lum(ic[:, 0], ic[:, 1] + dv) - lum(ic[:, 0], ic[:, 1] - dv)) / (2 * dv * g["size"][1])
            out["nxy"] = np.c_[hx, hy] * HEIGHT * k
        if g.get("flip"):
            out["nxy"][:, 0] *= -1
    out["height"] = alpha * float(s.get("thickness", 0.0))
    return out


def to_pattern_dir(g, vxy):
    """Image-axis vectors (M,2) turned to pattern space by the graphic's angle."""
    a = math.radians(g["angle"])
    c, s_ = math.cos(a), math.sin(a)
    return np.c_[vxy[:, 0] * c - vxy[:, 1] * s_, vxy[:, 0] * s_ + vxy[:, 1] * c]


# ==== the decals on Garment Sim's TRIM output
def build3d(P, uv, patch, tris, trim, N, polys, geo, show=True, seam_pairs=()):
    """The graphics as decals on the draped cloth: the cloth triangles under each graphic's box (and, Across Seam,
    under its part carried over a seam), Z Offset off the cloth on its face(s), with uv of the image (vertex uv),
    the image as texture and the material slot graphic_<style>.  -> {gid: triangles used}."""
    import garment_material as gm
    info = {}
    if not show:
        return info
    P, uv = np.asarray(P, dtype=float), np.asarray(uv, dtype=float)[:, :2]
    patch = np.asarray(patch)
    maps = seam_maps(seam_pairs) if seam_pairs else {}
    if geo.findVertexAttrib("uv") is None:
        geo.addAttrib(hou.attribType.Vertex, "uv", (0.0, 0.0, 0.0))
    for name, e in (trim or {}).get("panels", {}).items():
        for g in e.get("graphics") or ():
            s = g["style"]
            targets = [(name, None)]
            if s.get("acrossseam"):
                targets += [(b, maps[(b, a)]) for (b, a) in maps if a == name]
            used = 0
            tile = s.get("tile", "none")
            faces = {"front": (1.0,), "back": (-1.0,), "both": (1.0, -1.0)}[s.get("face", "front")]
            slot = gm.safe("graphic_%s" % s["name"])
            for pn, M in targets:
                sel = np.flatnonzero(patch[tris[:, 0]] == pn)
                if not len(sel):
                    continue
                T = tris[sel]
                Q = uv[T.reshape(-1)]
                if M is not None:
                    Q = Q @ M[0].T + M[1]
                IC = local(g, Q).reshape(-1, 3, 2)           # the image's coordinates, unwrapped (a tiled axis repeats)
                clips = [(ax, hi) for ax, tiled in ((0, tile in ("x", "pattern")), (1, tile in ("y", "pattern"))) if not tiled for hi in (False, True)]
                keep = np.ones(len(T), dtype=bool)
                for ax, hi in clips:
                    keep &= (IC[:, :, ax].min(1) <= 1.0) if hi else (IC[:, :, ax].max(1) >= 0.0)
                if not keep.any():
                    continue
                T, IC = T[keep], IC[keep]
                for f in faces:
                    X = P[T] + N[T] * (f * float(g.get("zoff", PLACE["zoff"])))
                    pts, uvs, fcs = [], [], []
                    for k in range(len(T)):                    # each triangle cut to the image's box (Sutherland-Hodgman)
                        poly = [(IC[k, i], X[k, i]) for i in range(3)]
                        for ax, hi in clips:
                            poly = _clip(poly, ax, hi)
                            if len(poly) < 3:
                                break
                        if len(poly) < 3:
                            continue
                        idx = list(range(len(pts), len(pts) + len(poly)))
                        pts += [x for _, x in poly]
                        uvs += [u for u, _ in poly]
                        fcs.append(idx if f > 0 else idx[::-1])
                    if not fcs:
                        continue
                    made = polys(np.array(pts), fcs, "graphic", g["gid"], (1.0, 1.0, 1.0), mslot=slot)
                    for pr, fc in zip(made, fcs):
                        pr.setAttribValue("texture", s["image"])
                        for v, i in zip(pr.vertices(), fc):
                            v.setAttribValue("uv", (float(uvs[i][0]), float(uvs[i][1]), 0.0))
                    used += len(fcs)
            info[g["gid"]] = used
    return info


def _clip(poly, ax, hi):
    """Sutherland-Hodgman: the polygon [(image coordinates (2,), 3D point (3,))] cut to coordinate ax >= 0 (hi: <= 1)."""
    inside = (lambda u: u[ax] <= 1.0) if hi else (lambda u: u[ax] >= 0.0)
    b = 1.0 if hi else 0.0
    out = []
    for i in range(len(poly)):
        (ua, xa), (ub, xb) = poly[i - 1], poly[i]
        ia, ib = inside(ua), inside(ub)
        if ia != ib:
            t = (b - ua[ax]) / (ub[ax] - ua[ax])
            out.append((ua + (ub - ua) * t, xa + (xb - xa) * t))
        if ib:
            out.append((ub, xb))
    return out


def decal_materials(trim):
    """{slot: material} of the graphics' decals (garment_material keys: the image as texture, roughness, opacity
    map, normal map)."""
    import garment_material as gm
    out = {}
    for name, e in (trim or {}).get("panels", {}).items():
        for g in e.get("graphics") or ():
            s = g["style"]
            m = gm.complete({})
            m.update(type="fabric_matte", color=list(s.get("color", (1, 1, 1))), texture=s["image"], roughness=float(s["roughness"]) if s.get("roughness") is not None else 0.7,
                     metallic=float(s["metallic"]) if s.get("metallic") is not None else 0.0, opacity=float(s.get("opacity", 1.0)))
            if s.get("normalmap"):
                m["normal"] = s["normalmap"]
                m["normalstrength"] = float(s.get("normalstrength", 1.0))
            if s.get("opacitymap"):
                m["opacitymap"] = s["opacitymap"]
            out[gm.safe("graphic_%s" % s["name"])] = m
    return out


# ==== node-level edits
def node_edit(node, label, fn):
    panels, nextid = gp.load(node)
    counter = [nextid]
    out = fn(panels, counter)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(node, panels, counter[0])
    return out


def node_apply(node, style, panel, pos=None, **kw):
    s = style_of(load_styles(node), style)
    return node_edit(node, "Apply Graphic", lambda P, c: apply_graphic(P, c, s, panel, pos, **kw))


def node_transform(node, gids, **kw):
    return node_edit(node, "Transform Graphic", lambda P, c: transform(P, gids, **kw))


def node_symmetric(node, gids):
    return node_edit(node, "Duplicate to Symmetric Pattern", lambda P, c: duplicate_symmetric(P, c, gids))


def node_delete(node, gids):
    return node_edit(node, "Delete Graphic", lambda P, c: delete(P, gids))


def assign(node, gids, style):
    style_of(load_styles(node), style)
    return node_edit(node, "Assign Graphic Style", lambda P, c: set_props(P, gids, style=style))


def assign_new(node, gids):
    """Assign to New: a copy of the first graphic's style given to these graphics.  -> its name."""
    panels, _ = gp.load(node)
    p, g = find(panels, gids[0])
    if g is None:
        raise ValueError("no graphic %s" % gids[0])
    s = copy_style(node, g["style"])
    assign(node, gids, s["name"])
    return s["name"]


def set_show(node, on):
    parm = node.parm("showgraphic")
    if parm is None:
        raise ValueError("%s has no Show Graphic" % node.path())
    with hou.undos.disabler():
        parm.set(int(bool(on)))
    return bool(on)
