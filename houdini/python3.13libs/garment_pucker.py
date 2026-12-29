"""Puckering (MD: Puckering Style window, Segment / Free / Seamline Puckering, Edit Puckering; docs/md_comparison.md
rows 725, 726): the small wrinkles a sewn line pulls into the cloth beside it, baked by Garment Finish (garment_bake)
into the normal map (a procedural wrinkle height along the line) and the diffuse (their shade).

Styles (Garment Pattern's node-wide trimstyles json, key "pucker"; the default first): {"name", "material": "cotton" |
"denim" | "leather" | "nylon" | "polyester" (a preset of the wrinkle values), "texture" (multiplied into the diffuse
in the wrinkle band), "desaturation" (0 - 1), "shadowintensity" (0 - 1), "shadowbrightness" (0 - 1: the shade's
colour), "normalmap" (an own wrinkle normal map along the line: x along, y across), "intensity" (%: the normal's
strength), "color", "opacity" (0 - 1: of the texture / shade), "density" (%: wrinkles per length), "width" (m: how far
from the line the wrinkles reach), "depth" (m), "spacing" (m: from wrinkle to wrinkle at Density 100 %), "strength"
(0 - 5)}.  Add / Copy / Rename / Delete / Assign / Assign to New / Save (JSON) / Open (JSON).

Puckering objects (a panel's "puckers", garment_pattern.PANEL_EXTRA): {"kid", "kind": "segment" (a whole segment) |
"free" (a stretch of it) | "seamline" (both sides of a seam, each the other's "pair"), "edges", "range", "offset" (m,
from the line toward the cloth), "zoff" (m), "extend" (to the corners), "both" (Placement Both Sides: both sides of an
internal line), "flip" (the other side), "style"}.  A line holds one puckering (MD: cannot be created twice).
Garment Pattern writes them resolved into garment_trim (trim_of: the line in pattern space, the side, the style)."""
import copy
import json
import math
import os

import numpy as np

import hou

import garment_pattern as gp

DEFAULT_NAME = "Default Puckering"
MATERIALS = {"cotton": {"width": 0.008, "depth": 0.0006, "spacing": 0.005, "strength": 1.0},
             "denim": {"width": 0.012, "depth": 0.001, "spacing": 0.008, "strength": 1.2},
             "leather": {"width": 0.015, "depth": 0.0012, "spacing": 0.012, "strength": 1.0},
             "nylon": {"width": 0.006, "depth": 0.0004, "spacing": 0.004, "strength": 0.8},
             "polyester": {"width": 0.007, "depth": 0.0005, "spacing": 0.0045, "strength": 0.9}}
STYLE = dict({"name": DEFAULT_NAME, "material": "cotton", "texture": "", "desaturation": 0.0, "shadowintensity": 0.5, "shadowbrightness": 0.3,
              "normalmap": "", "intensity": 100.0, "color": [1.0, 1.0, 1.0], "opacity": 1.0, "density": 100.0}, **MATERIALS["cotton"])
RANGES = {"desaturation": (0.0, 1.0), "shadowintensity": (0.0, 1.0), "shadowbrightness": (0.0, 1.0), "intensity": (0.0, 500.0), "opacity": (0.0, 1.0),
          "density": (10.0, 400.0), "width": (0.001, 0.1), "depth": (0.0, 0.01), "spacing": (0.001, 0.05), "strength": (0.0, 5.0)}
PUCKER = {"kind": "segment", "edges": [], "range": [0.0, 1.0], "offset": 0.0, "zoff": 0.0, "extend": False, "both": False, "flip": False,
          "style": DEFAULT_NAME, "pair": None}
KINDS = ("segment", "free", "seamline")
KEY = "pucker"


# ==== styles
def load_styles(node):
    import garment_trim as gt
    rows = [dict(copy.deepcopy(STYLE), **r) for r in gt.raw_styles(node).get(KEY, []) if r.get("name")]
    if not any(r["name"] == DEFAULT_NAME for r in rows):
        rows.insert(0, copy.deepcopy(STYLE))
    return rows


def store_styles(node, rows, label=None):
    import garment_trim as gt
    raw = gt.raw_styles(node)
    raw[KEY] = rows
    gt.store_raw_styles(node, raw, label)


def style_of(rows, name):
    return next((r for r in rows if r["name"] == name), None) or next(r for r in rows if r["name"] == DEFAULT_NAME)


def _fresh(rows, base="Puckering"):
    used = {r["name"] for r in rows}
    if base not in used and base != "Puckering":
        return base
    return next("%s %d" % (base, k) for k in range(1, len(used) + 2) if "%s %d" % (base, k) not in used)


def _check(key, value):
    if key == "name":
        if not str(value).strip():
            raise ValueError("a style needs a name")
        return str(value).strip()
    if key == "material":
        if value not in MATERIALS:
            raise ValueError("puckering material: one of %s" % ", ".join(MATERIALS))
        return value
    if key in ("texture", "normalmap"):
        return str(value or "").replace("\\", "/")
    if key == "color":
        c = [float(x) for x in value]
        if len(c) != 3:
            raise ValueError("a colour is three numbers")
        return [min(max(x, 0.0), 1.0) for x in c]
    if key in RANGES:
        lo, hi = RANGES[key]
        return min(max(float(value), lo), hi)
    raise ValueError("a puckering style has no %s" % key)


def add_style(node, name=None, **values):
    """Add a style (the default's values, then these).  -> its name."""
    rows = load_styles(node)
    s = copy.deepcopy(STYLE)
    s["name"] = _fresh(rows, name) if name else _fresh(rows)
    for k, v in values.items():
        s[k] = _check(k, v)
    rows.append(s)
    store_styles(node, rows, "Garment Pattern: Add Puckering Style")
    return s["name"]


def copy_style(node, name):
    rows = load_styles(node)
    s = copy.deepcopy(style_of(rows, name))
    s["name"] = _fresh(rows, name + " Copy")
    rows.append(s)
    store_styles(node, rows, "Garment Pattern: Copy Puckering Style")
    return s["name"]


def set_style(node, name, /, **values):
    """Puckering style properties; material sets its preset's width / depth / spacing / strength (values given with
    it win).  Renaming carries the puckerings that use it.  -> the style."""
    rows = load_styles(node)
    s = next((r for r in rows if r["name"] == name), None)
    if s is None:
        raise ValueError("no puckering style %s" % name)
    if "material" in values:
        s["material"] = _check("material", values["material"])
        s.update(MATERIALS[s["material"]])
    for k, v in values.items():
        if k == "material":
            continue
        v = _check(k, v)
        if k == "name" and v != name:
            if name == DEFAULT_NAME:
                raise ValueError("the default style keeps its name")
            if any(r["name"] == v for r in rows):
                raise ValueError("a style is called %s already" % v)
            _rename_users(node, name, v)
        s[k] = v
    store_styles(node, rows, "Garment Pattern: Puckering Style")
    return s


def _rename_users(node, old, new):
    panels, nextid = gp.load(node)
    n = 0
    for p, o in objects(panels):
        if o.get("style") == old:
            o["style"] = new
            n += 1
    if n:
        gp.store(node, panels, nextid)


def delete_style(node, name):
    """Delete a style; its puckerings take the default."""
    if name == DEFAULT_NAME:
        raise ValueError("the default style stays")
    rows = [r for r in load_styles(node) if r["name"] != name]
    _rename_users(node, name, DEFAULT_NAME)
    store_styles(node, rows, "Garment Pattern: Delete Puckering Style")
    return len(rows)


def save_styles(node, path, names=None):
    """Save Puckering Style (JSON): the styles (all, or `names`)."""
    rows = [r for r in load_styles(node) if names is None or r["name"] in names]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"velvet_pucker_styles": 1, "styles": rows}, f, indent=1)
    return path


def open_styles(node, path):
    """Open Puckering Style (JSON): its styles added (a name used already gets a number).  -> their names."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    rows = load_styles(node)
    got = []
    for r in data.get("styles", []):
        s = copy.deepcopy(STYLE)
        for k, v in r.items():
            if k in STYLE and k != "name":
                s[k] = _check(k, v)
        s["name"] = _fresh(rows, r.get("name") or "Puckering") if any(x["name"] == r.get("name") for x in rows) else (r.get("name") or _fresh(rows))
        rows.append(s)
        got.append(s["name"])
    store_styles(node, rows, "Garment Pattern: Open Puckering Style")
    return got


# ==== objects (pure: on a list of panels and an id counter [nextid])
def objects(panels):
    return [(p, o) for p in panels for o in p.get("puckers") or ()]


def find(panels, kid):
    return next(((p, o) for p, o in objects(panels) if o["kid"] == kid), (None, None))


def _overlaps(panels, edges, rng):
    for p, o in objects(panels):
        if set(o["edges"]) & set(edges):
            a0, a1 = o["range"]
            if min(a1, rng[1]) - max(a0, rng[0]) > 1e-6:
                return o
    return None


def add(panels, counter, edges, rng=(0.0, 1.0), kind=None, **props):
    """Segment Puckering (rng (0, 1)) / Free Puckering (a stretch) on consecutive segments of one panel or an internal
    line.  A line that has a puckering on that stretch refuses another (MD).  -> the object."""
    import garment_trim as gt
    edges = [int(e) for e in (edges if isinstance(edges, (list, tuple)) else [edges])]
    gt._chain(panels, edges)
    t0, t1 = sorted((float(rng[0]), float(rng[1])))
    if t1 - t0 < 1e-6:
        raise ValueError("a puckering needs a length")
    if _overlaps(panels, edges, (t0, t1)) is not None:
        raise ValueError("Puckering there already|a line holds one puckering: edit the one there")
    for k in props:
        if k not in PUCKER:
            raise ValueError("a puckering has no %s" % k)
    o = copy.deepcopy(PUCKER)
    o.update({k: v for k, v in props.items() if v is not None})
    o["kind"] = kind or ("segment" if (t0, t1) == (0.0, 1.0) else "free")
    o["kid"], o["edges"], o["range"] = gt._take(counter), edges, [max(0.0, t0), min(1.0, t1)]
    panel = gt._chain(panels, edges)[0]
    panel.setdefault("puckers", []).append(o)
    return o


def seamline(panels, counter, row, **props):
    """Seamline Puckering: both sides of a seam (a Garment Sew row of garment_pattern.seam_rows), each the other's pair.
    -> (side a, side b)."""
    a = add(panels, counter, [row["a"]], row.get("ra") or (0.0, 1.0), kind="seamline", **props)
    b = add(panels, counter, [row["b"]], row.get("rb") or (0.0, 1.0), kind="seamline", **props)
    a["pair"], b["pair"] = b["kid"], a["kid"]
    return a, b


def edit(panels, kid, move=None, length=None, rng=None, offset=None, zoff=None, extend=None, both=None, flip=None, style=None):
    """Edit Puckering: moved along its line (m; Moving Distance), its length from its start (m; the end dragged), its
    stretch, Offset, Z Offset, Extend, Placement Both Sides, Flip, the style.  -> the object."""
    import garment_trim as gt
    p, o = find(panels, kid)
    if o is None:
        raise ValueError("no puckering %s" % kid)
    L = gt._length(gt._chain(panels, o["edges"])[2])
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
        raise ValueError("a puckering needs a length")
    o["range"] = [t0, t1]
    if (t0, t1) != (0.0, 1.0) and o["kind"] == "segment":
        o["kind"] = "free"
    for k, v in (("offset", offset), ("zoff", zoff)):
        if v is not None:
            o[k] = min(max(float(v), 0.0), 0.05)
    for k, v in (("extend", extend), ("both", both), ("flip", flip)):
        if v is not None:
            o[k] = bool(v)
    if style is not None:
        o["style"] = style
    return o


def delete(panels, kids):
    n = 0
    for kid in kids:
        p, o = find(panels, kid)
        if o is not None:
            p["puckers"].remove(o)
            if not p["puckers"]:
                p.pop("puckers")
            n += 1
    return n


def same_style(panels, kid):
    """Select All Same Puckering: the ids of the puckerings of the same style."""
    p, o = find(panels, kid)
    return [x["kid"] for _, x in objects(panels) if o is not None and x.get("style") == o.get("style")]


def assign(panels, kids, style):
    for kid in kids:
        p, o = find(panels, kid)
        if o is not None:
            o["style"] = style
    return len(kids)


def at(panels, pos, r):
    """(panel, puckering, distance) whose line passes nearest pos (within r), or None."""
    best = None
    for p, o in objects(panels):
        try:
            line = base_line(panels, p, o)[0]
        except ValueError:
            continue
        for a, b in zip(line, line[1:]):
            d, _ = gp._seg_near(pos, a, b)
            if d <= r and (best is None or d < best[2]):
                best = (p, o, d)
    return best


def base_line(panels, panel, o):
    """(line in pattern space (its stretch, extended, moved Offset toward the cloth), side: +1 the cloth left of it)."""
    import garment_trim as gt
    base, side = gt.stitch_base(panel, panels, o)
    if o.get("offset"):
        base = gt._offset(base, float(o["offset"]) * side)
    return [tuple(q) for q in base], side


def trim_of(panels, p, rows):
    """The panel's puckerings for garment_trim: [{"kid", "line", "side", "both", "zoff", "style": resolved}]."""
    out = []
    for o in p.get("puckers") or ():
        try:
            line, side = base_line(panels, p, o)
        except ValueError:
            continue
        out.append({"kid": o["kid"], "kind": o["kind"], "line": [[round(float(q[0]), 6), round(float(q[1]), 6)] for q in line], "side": side,
                    "both": bool(o.get("both")), "zoff": float(o.get("zoff", 0.0)), "style": copy.deepcopy(style_of(rows, o.get("style") or DEFAULT_NAME))})
    return out


def lines2d(panels, node=None):
    """Polylines of the puckerings to draw in the pattern view: the line and the edge of its wrinkle band."""
    import garment_trim as gt
    rows = load_styles(node) if node is not None else [STYLE]
    out = []
    for p, o in objects(panels):
        try:
            line, side = base_line(panels, p, o)
        except ValueError:
            continue
        w = style_of(rows, o.get("style") or DEFAULT_NAME)["width"]
        out += [line, gt._offset(line, side * w)]
        if o.get("both"):
            out.append(gt._offset(line, -side * w))
    return out


# ==== the bake (garment_bake._bake_tile calls this with the splatted field of the line)
def wrinkle(style, s, d):
    """Height (m) and its slopes along (dh/ds) and across (dh/dd) of the wrinkles at arc length s along the line and
    distance d from it: ridges across the line, Spacing / Density apart, Depth x Strength high, fading over Width."""
    lam = float(style["spacing"]) * 100.0 / max(float(style["density"]), 1e-6)
    A = float(style["depth"]) * float(style["strength"])
    w = max(float(style["width"]), 1e-6)
    k = 2 * math.pi / max(lam, 1e-6)
    ph = k * s + 0.35 * np.sin(d / w * math.pi)           # the ridges lean a little as they fade (not a plain comb)
    fall = np.exp(-(d / w) ** 2)
    h = A * np.cos(ph) * fall
    dh_ds = -A * k * np.sin(ph) * fall
    dh_dd = A * (-np.sin(ph) * 0.35 * math.pi / w * fall + np.cos(ph) * fall * (-2 * d / w ** 2))
    return h, dh_ds, dh_dd, fall


def shade(style, h, fall):
    """The shade (0 - 1, how much darker) of the wrinkles' valleys: Shadow Intensity, where the height dips."""
    A = max(float(style["depth"]) * float(style["strength"]), 1e-12)
    return float(style["shadowintensity"]) * np.clip(-h / A, 0.0, 1.0) * fall


# ==== node-level edits
def node_edit(node, label, fn):
    panels, nextid = gp.load(node)
    counter = [nextid]
    out = fn(panels, counter)
    with hou.undos.group("Garment Pattern: " + label):
        gp.store(node, panels, counter[0])
    return out


def node_add(node, edges, rng=(0.0, 1.0), **props):
    return node_edit(node, "Puckering", lambda P, c: add(P, c, edges, rng, **props))


def node_seamline(node, sew, index, **props):
    row = gp.seam_rows(sew)[index]
    return node_edit(node, "Seamline Puckering", lambda P, c: seamline(P, c, row, **props))


def node_change(node, kid, **kw):
    return node_edit(node, "Edit Puckering", lambda P, c: edit(P, kid, **kw))


def assign_new(node, kids):
    """Assign to New Puckering: a new style (the first one's values) given to these puckerings.  -> its name."""
    panels, _ = gp.load(node)
    p, o = find(panels, kids[0])
    base = style_of(load_styles(node), o.get("style") if o else DEFAULT_NAME)
    name = add_style(node, None, **{k: v for k, v in base.items() if k != "name"})
    node_edit(node, "Assign to New Puckering", lambda P, c: assign(P, kids, name))
    return name


def set_show(node, on):
    parm = node.parm("showpucker")
    if parm is None:
        raise ValueError("%s has no Show Puckering" % node.path())
    with hou.undos.disabler():
        parm.set(int(bool(on)))
    return bool(on)
