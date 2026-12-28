"""Zippers (MD: 28. Zipper; ladder stage 3, wave 3B; docs/md_comparison.md rows 791 - 801).

A zipper joins two stretches of pattern outline like a seam whose pairs open and close with its slider.

Pattern (Garment Sew).  Create Zippers (the sewing tool's Zipper tool, garment_sew_pick): click where one side starts on
an outline, then where it ends (a double click ends it too; Shift: more stretches on that side, also on other panels);
then the other side, whose blue guide point is where it is as long as the first; Esc / Delete cancel.  create() sews
the two sides as Free Sewing does (one seam a piece, cut in proportion to length) and marks the seams of the zipper in
Garment Sew's columns `zipper#` (the zipper's id) and `zipseg#` (2 x its order along the zipper + 1 when the piece runs
against its edge), so the zipper runs from the first click (its bottom) to the end of the side (its top).  Edit Zipper
(Edit Sewing): dragging an end of a zipper's side moves the other side's end with it, a blue guide point marking where
the two are as long (match_length).  Garment Sew writes the columns to the detail arrays `seamzip` / `seamzseg` (one
per seam made), Garment Mesh carries them.

Zipper state (Garment Sim's hidden string parameter `zippers`, json):
  {"nextid", "styles": [style, ...], "zippers": [{"zid", "name", "style", "slider": 0 closed .. 1 open (the slider
   from the top), "slider2": the second slider of a Two-Way zipper from the bottom, "status": "active" | "freeze" |
   "inactive", "flipdir" (Flip Tape Sewing Direction: the slider opens from the other end), "flipnormal" (the zipper on
   the back of the cloth), "flipslider" (right mouse button > Flip Slider: its puller to the other end, as the style's
   slider "flip"), "rot": [x, y, z] the slider's turn (degrees, its own axes), "pullrot": the puller's turn about the
   slider's across axis, "show": {part: bool}}, ...]}
  A style: {"name", "ways": "oneway" | "twoway", "type": "plastic" | "nylon" | "metal", "gauge" (MD's #3, #5, #8,
   #10: the teeth's width in mm), "fill" ("up": the teeth laid from the bottom, a part tooth left at the top; "down":
   from the top; drawing only), "color",
   "tape": {"name", "width", "thickness", "fold" (degrees, 180 flat), "foldstrength" (N/m), "stretch", "bend" (times
   the cloth's), "weight" (g per 100 mm, one tape)}, "teeth": {"name", "width", "height", "pitch", "weight" (g per
   100 mm)}, "slider" / "puller" / "topstop" / "bottomstop": {"name", "size": [across, height, along] m, "weight" g;
   slider "flip" (puller side turned), "opposite" (on the other side of the cloth); puller "hinge" [x, y, z] m (its
   hinge moved in the slider's frame); bottomstop "end": "closed" | "open"}, "meshes": {part: {"P", "tris", "file",
   "units", "axes"}} (Register Zipper OBJ)}.  "Default Zipper" is always there.
  Styles: add / copy / delete / rename / reset / assign, Save / Open (json files).

Solver (garment_shape._gather -> solver_info / live).  The pairs of a zipper's seams are its ladder, from its bottom to
its top (s 0 .. 1 by pattern length).  With the slider at p (0 closed .. 1 open) the pairs with s <= 1 - p are sewn
(Two-Way: and s >= slider2), the others are not: the cloth there is free and opens.  A Closed End bottom stopper keeps
the bottom pair sewn.  Inactive: no pairs and no weight; Freeze: the zipper's points are fixed (kinematic).  The
weight of the parts (g) is added to the mass of the cloth points: teeth and tapes spread along the zipper, the
slider and puller at the slider, the stoppers at the ends; it is sent with the seams (garment_link: the .zms file), so
moving the slider while the cloth is simulated changes the sewn pairs and the weights at once without a new model.
The tapes stiffen the cloth within their width of the zipper (stretch and bend: a new model), their Fold folds the
zipper's pairs like a seam's Fold Angle.

3D (Garment Sim's second output, garment_trim.cook3d -> build3d): tapes along both sides on the cloth, teeth (meshed on
the closed part, on each tape where it is open), the slider at its place with its rotation, the puller hanging from it
turned by pullrot, the stoppers; a part of a registered OBJ is that mesh (X across, Y out of the cloth, Z along the
zipper toward its top).  Prims: trimkind "zipper", trimid (zid), zippart (the part), Cd."""
import copy
import json
import math
import zlib

import numpy as np

import hou

DEFAULT = "Default Zipper"
PARTS = ("tape", "teeth", "slider", "puller", "topstop", "bottomstop")
OBJ_PARTS = ("teeth", "slider", "puller", "topstop", "bottomstop")
TYPES = ("plastic", "nylon", "metal")
WAYS = ("oneway", "twoway")
STATUS = ("active", "freeze", "inactive")
GAUGES = (3, 5, 8, 10)
UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0}
TYPE_TEETH = {"plastic": 1.0, "nylon": 0.6, "metal": 1.8}   # teeth weight a type, times the style's teeth weight
STYLE = {"name": DEFAULT, "ways": "oneway", "type": "plastic", "gauge": 5, "fill": "up", "color": [0.12, 0.12, 0.14],
         "tape": {"name": "Tape", "width": 0.012, "thickness": 0.0008, "fold": 180.0, "foldstrength": 0.0, "stretch": 3.0, "bend": 4.0, "weight": 1.0},
         "teeth": {"name": "Teeth", "width": 0.005, "height": 0.0025, "pitch": 0.004, "weight": 1.2},
         "slider": {"name": "Slider", "size": [0.009, 0.005, 0.014], "weight": 1.5, "flip": False, "opposite": False},
         "puller": {"name": "Puller", "size": [0.007, 0.0015, 0.022], "weight": 1.0, "hinge": [0.0, 0.0, 0.0]},
         "topstop": {"name": "Top Stopper", "size": [0.003, 0.003, 0.004], "weight": 0.1},
         "bottomstop": {"name": "Bottom Stopper", "size": [0.008, 0.003, 0.005], "weight": 0.2, "end": "closed"},
         "meshes": {},
         # each part's material (garment_material, MD 2025.0 zipper part materials): colour None = the part's drawing colour
         "materials": {p: {"color": None, "texture": "", "gloss": 0.5, "metallic": None, "opacity": 1.0, "mattype": None} for p in ("tape", "teeth", "slider", "puller", "stopper")}}
MAT_PART = {"tape": "tape", "teeth": "teeth", "slider": "slider", "puller": "puller", "topstop": "stopper", "bottomstop": "stopper"}
ZIPPER = {"zid": 0, "name": "", "style": DEFAULT, "slider": 0.0, "slider2": 0.0, "status": "active", "flipdir": False, "flipnormal": False, "flipslider": False,
          "rot": [0.0, 0.0, 0.0], "pullrot": 0.0, "show": {p: True for p in PARTS}}
COLORS = {"tape": None, "teeth": (0.85, 0.85, 0.8), "slider": (0.72, 0.72, 0.75), "puller": (0.6, 0.6, 0.65), "topstop": (0.5, 0.5, 0.55),
          "bottomstop": (0.5, 0.5, 0.55)}
STATUS_COLOR = {"freeze": (0.35, 0.6, 1.0), "inactive": (0.55, 0.55, 0.55)}
TAPE_FOLD_K = 1.0                                       # N/m of Fold Strength 1 on a zipper pair (as a seam's)


# ==== json on Garment Sim
def _complete(style):
    s = copy.deepcopy(STYLE)
    for k, v in style.items():
        if k == "materials":
            for p, m in (v or {}).items():
                if p in s["materials"]:
                    s["materials"][p].update(m)
        elif isinstance(v, dict) and isinstance(s.get(k), dict) and k != "meshes":
            s[k].update(v)
        else:
            s[k] = v
    return s


def load(node):
    """The node's zippers: {"nextid", "styles", "zippers"} completed (the default style first)."""
    raw = {}
    parm = node.parm("zippers") if node is not None else None
    if parm is not None and parm.eval():
        try:
            raw = json.loads(parm.eval())
        except ValueError:
            raw = {}
    styles = [_complete(s) for s in raw.get("styles", []) if s.get("name")]
    if not any(s["name"] == DEFAULT for s in styles):
        styles.insert(0, copy.deepcopy(STYLE))
    zips = []
    for z in raw.get("zippers", []):
        if "zid" in z:
            r = copy.deepcopy(ZIPPER)
            r.update({k: v for k, v in z.items() if k != "show"})
            r["show"].update(z.get("show") or {})
            zips.append(r)
    return {"nextid": int(raw.get("nextid", 1)), "styles": styles, "zippers": zips}


def store(node, data, label=None):
    text = json.dumps(data, separators=(",", ":"))
    if label:
        with hou.undos.group("Garment Sim: " + label):
            node.parm("zippers").set(text)
    else:
        node.parm("zippers").set(text)


def edit(node, label, fn):
    """fn(data) on the node's zippers, stored as one undo step.  -> fn's result."""
    data = load(node)
    out = fn(data)
    store(node, data, label)
    return out


def key(node):
    """Everything of the zippers (a change makes garment_shape look again)."""
    parm = node.parm("zippers") if node is not None else None
    return zlib.crc32(parm.eval().encode("utf-8")) if parm is not None else 0


def genkey(node):
    """What of the zippers needs a new model (Freeze fixes points, the tapes stiffen triangles)."""
    if node is None or node.parm("zippers") is None:
        return 0
    data = load(node)
    part = [(z["zid"], z["status"] == "freeze", [style_of(data, z["style"])["tape"][k] for k in ("width", "stretch", "bend")])
            for z in data["zippers"] if z["status"] != "inactive"]
    return zlib.crc32(json.dumps(part, sort_keys=True).encode("utf-8"))


def find(data, zid):
    return next((z for z in data["zippers"] if z["zid"] == zid), None)


def ensure(data, zid, name=None, style=None):
    """The record of zipper zid (made with the defaults when missing)."""
    z = find(data, zid)
    if z is None:
        z = copy.deepcopy(ZIPPER)
        z.update(zid=int(zid), name=name or "Zipper %d" % zid, style=style if style and any(s["name"] == style for s in data["styles"]) else DEFAULT)
        data["zippers"].append(z)
        data["nextid"] = max(data["nextid"], int(zid) + 1)
    return z


def record(data, zid):
    """The record (stored, else the defaults: a zipper the sewing tool made before Garment Sim knew it)."""
    z = find(data, zid)
    if z is None:
        z = copy.deepcopy(ZIPPER)
        z.update(zid=int(zid), name="Zipper %d" % zid)
    return z


# ==== styles (MD: Zipper Style; Register Zipper OBJ)
def style_of(data, name):
    return next((s for s in data["styles"] if s["name"] == name), None) or next(s for s in data["styles"] if s["name"] == DEFAULT)


def _fresh(data, base="Zipper Style"):
    names = {s["name"] for s in data["styles"]}
    k = 1
    while "%s %d" % (base, k) in names:
        k += 1
    return "%s %d" % (base, k)


def _clean(s):
    if s["ways"] not in WAYS:
        raise ValueError("ways %s: oneway or twoway" % s["ways"])
    if s["type"] not in TYPES:
        raise ValueError("type %s: one of %s" % (s["type"], ", ".join(TYPES)))
    if s["bottomstop"]["end"] not in ("closed", "open"):
        raise ValueError("bottom stopper end: closed or open")
    if s["fill"] not in ("up", "down"):
        raise ValueError("fill %s: up or down" % s["fill"])
    s["puller"]["hinge"] = [float(v) for v in s["puller"]["hinge"]][:3]
    if len(s["puller"]["hinge"]) != 3:
        raise ValueError("puller hinge: three numbers (m)")
    s["gauge"] = int(s["gauge"])
    for part in ("slider", "puller", "topstop", "bottomstop"):
        s[part]["size"] = [max(float(v), 0.0002) for v in s[part]["size"]]
        s[part]["weight"] = max(float(s[part]["weight"]), 0.0)
    for k in ("width", "thickness", "weight"):
        s["tape"][k] = max(float(s["tape"][k]), 0.0)
    s["tape"]["stretch"] = min(max(float(s["tape"]["stretch"]), 0.1), 100.0)
    s["tape"]["bend"] = min(max(float(s["tape"]["bend"]), 0.1), 100.0)
    s["tape"]["fold"] = min(max(float(s["tape"]["fold"]), 0.0), 360.0)
    for k in ("width", "height", "pitch", "weight"):
        s["teeth"][k] = max(float(s["teeth"][k]), 0.0)
    s["teeth"]["pitch"] = max(s["teeth"]["pitch"], 0.001)
    s["color"] = [min(max(float(c), 0.0), 1.0) for c in s["color"]]
    for p, m in s["materials"].items():
        if p not in STYLE["materials"]:
            raise ValueError("zipper part material: one of %s" % ", ".join(STYLE["materials"]))
        bad = set(m) - set(STYLE["materials"][p])
        if bad:
            raise ValueError("a zipper part material has no %s" % sorted(bad))
        if m["color"] is not None:
            m["color"] = [min(max(float(c), 0.0), 1.0) for c in m["color"]][:3]
        m["gloss"] = min(max(float(m["gloss"]), 0.0), 1.0)
        m["opacity"] = min(max(float(m["opacity"]), 0.0), 1.0)
        if m["metallic"] is not None:
            m["metallic"] = min(max(float(m["metallic"]), 0.0), 1.0)
        m["texture"] = str(m.get("texture") or "")
    return s


def add_style(data, name=None, **values):
    """Add a zipper style (Zipper Style 1, 2, ...: the default's values).  -> the style."""
    name = name or _fresh(data)
    if any(s["name"] == name for s in data["styles"]):
        raise ValueError("a zipper style called %s exists" % name)
    s = copy.deepcopy(STYLE)
    s["name"] = name
    data["styles"].append(s)
    if values:
        set_style(data, name, **values)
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
        raise ValueError("no zipper style %s" % old)
    s["name"] = new
    for z in data["zippers"]:
        if z["style"] == old:
            z["style"] = new
    return s


def reset_style(data, name):
    """Reset: the style back to the default's values (its name and registered OBJ parts stay)."""
    s = style_of(data, name)
    keep = {"name": s["name"], "meshes": s.get("meshes") or {}}
    s.clear()
    s.update(copy.deepcopy(STYLE), **keep)
    return s


def delete_style(data, name):
    """Delete a style; its zippers go back to Default Zipper.  -> the zippers moved."""
    if name == DEFAULT:
        raise ValueError("%s cannot be deleted" % DEFAULT)
    if not any(s["name"] == name for s in data["styles"]):
        raise ValueError("no zipper style %s" % name)
    data["styles"] = [s for s in data["styles"] if s["name"] != name]
    moved = [z["zid"] for z in data["zippers"] if z["style"] == name]
    for z in data["zippers"]:
        if z["style"] == name:
            z["style"] = DEFAULT
    return moved


def set_style(data, name, **values):
    """Set values of a style: top level keys (ways, type, gauge, fill, color) or a part's as part=dict / "part.key"
    (tape.width=0.01).  Gauge sets the teeth's width (mm) and scales the slider and stoppers with it."""
    orig = style_of(data, name)
    if orig["name"] != name:
        raise ValueError("no zipper style %s" % name)
    s = copy.deepcopy(orig)                                # checked whole before it is kept: a bad value changes nothing
    for k, v in values.items():
        part, _, sub = k.partition(".")
        if sub:
            if part not in s or not isinstance(s[part], dict) or sub not in STYLE[part]:
                raise ValueError("a zipper style has no %s" % k)
            s[part][sub] = v
        elif k == "materials":                             # {part: {color, texture, gloss, metallic, opacity, mattype}}
            for p, m in v.items():
                if p not in s["materials"]:
                    raise ValueError("zipper part material: one of %s" % ", ".join(s["materials"]))
                s["materials"][p].update(m)
        elif isinstance(v, dict) and k in PARTS:
            bad = set(v) - set(STYLE[k])
            if bad:
                raise ValueError("%s has no %s" % (k, sorted(bad)))
            s[k].update(v)
        elif k in ("ways", "type", "fill", "color"):
            s[k] = v
        elif k == "gauge":
            f = float(v) / float(s["gauge"] or 5)
            s["gauge"] = int(v)
            s["teeth"]["width"] = float(v) / 1000.0
            for part in ("slider", "topstop", "bottomstop"):
                s[part]["size"] = [x * f for x in s[part]["size"]]
        else:
            raise ValueError("a zipper style has no %s" % k)
    _clean(s)
    orig.clear()
    orig.update(s)
    return orig


def assign(data, name, zids):
    """Assign the style to zippers.  -> how many."""
    if not any(s["name"] == name for s in data["styles"]):
        raise ValueError("no zipper style %s" % name)
    n = 0
    for z in data["zippers"]:
        if z["zid"] in set(zids):
            z["style"] = name
            n += 1
    return n


def save_styles(data, path, names=None):
    """Save the styles (all, or those named) to a json file (MD: Save Zipper Style).  -> how many."""
    out = [s for s in data["styles"] if names is None or s["name"] in names]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"zipper_styles": out}, f, indent=1)
    return len(out)


def open_styles(data, path):
    """Open styles from a json file (MD: Open Zipper Style): each is added, renamed when its name is taken.  -> the
    names added."""
    with open(path, encoding="utf-8") as f:
        got = json.load(f)
    added = []
    for s in got.get("zipper_styles", []):
        s = _complete(s)
        if any(x["name"] == s["name"] for x in data["styles"]):
            s["name"] = _fresh(data, s["name"])
        data["styles"].append(_clean(s))
        added.append(s["name"])
    return added


def axes_matrix(axes):
    """3x3 taking a file's coordinates to the part's (X across, Y out of the cloth, Z along the zipper toward its top):
    `axes` names the file's axis for each of the part's X, Y, Z ("x y z": as they are; "x z -y": a file with Z up and
    -Y toward the zipper's top)."""
    words = axes.replace(",", " ").split() if isinstance(axes, str) else list(axes)
    M = np.zeros((3, 3))
    if len(words) != 3:
        raise ValueError("axes %s: three of x, y, z (each may have a -)" % (axes,))
    for row, w in enumerate(words):
        w = w.strip().lower()
        sign = -1.0 if w.startswith("-") else 1.0
        w = w.lstrip("+-")
        if w not in ("x", "y", "z"):
            raise ValueError("axes %s: three of x, y, z (each may have a -)" % (axes,))
        M[row, "xyz".index(w)] = sign
    if abs(abs(np.linalg.det(M)) - 1.0) > 1e-9:
        raise ValueError("axes %s: each of x, y, z once" % (axes,))
    return M


def register_obj(data, name, part, path, units="mm", reduce=0.0, axes="x y z"):
    """Register Zipper OBJ: a geometry file (OBJ, FBX, ...) is the style's `part` (teeth, slider, puller, topstop,
    bottomstop): its mesh in metres (units of the file), its axes turned to the part's (axes_matrix), base at y = 0 and
    centred; the part's size becomes the mesh's.  -> the style."""
    if part not in OBJ_PARTS:
        raise ValueError("part %s: one of %s" % (part, ", ".join(OBJ_PARTS)))
    if units not in UNITS:
        raise ValueError("units %s: mm, cm or m" % units)
    A = axes_matrix(axes)
    import garment_objtrim
    P, T = garment_objtrim.read_mesh(path, units, reduce)
    P = P @ A.T
    if np.linalg.det(A) < 0:                               # a mirroring turn: keep the faces facing out
        T = T[:, ::-1]
    P = P - np.array([(P[:, 0].max() + P[:, 0].min()) / 2, P[:, 1].min(), (P[:, 2].max() + P[:, 2].min()) / 2])
    s = style_of(data, name)
    if s["name"] != name:
        raise ValueError("no zipper style %s" % name)
    s.setdefault("meshes", {})[part] = {"P": np.round(P, 7).tolist(), "tris": T.tolist(), "file": path.replace("\\", "/"), "units": units,
                                        "axes": " ".join("%s%s" % ("-" if A[r].sum() < 0 else "", "xyz"[int(np.abs(A[r]).argmax())]) for r in range(3))}
    size = (P.max(axis=0) - P.min(axis=0)).round(7).tolist()
    if part == "teeth":
        s["teeth"]["width"], s["teeth"]["height"] = size[0], size[1]
    else:
        s[part]["size"] = size
    return _clean(s)


def unregister_obj(data, name, part):
    s = style_of(data, name)
    return (s.get("meshes") or {}).pop(part, None) is not None


# ==== records (node level helpers of the 3D tool)
def set_props(data, zid, **values):
    z = find(data, zid) or ensure(data, zid)
    for k, v in values.items():
        if k not in ZIPPER or k == "zid":
            raise ValueError("a zipper has no %s" % k)
        if k == "status" and v not in STATUS:
            raise ValueError("status %s: one of %s" % (v, ", ".join(STATUS)))
        if k in ("slider", "slider2"):
            v = min(max(float(v), 0.0), 1.0)
        if k == "show":
            z["show"].update(v)
            continue
        z[k] = v
    return z


def node_set(node, zid, label="Zipper", **values):
    return edit(node, label, lambda d: set_props(d, zid, **values))


def set_slider(node, zid, pos, second=False, undo=True):
    """Unzip / Zip: the slider at pos (0 closed .. 1 open; the second slider of a Two-Way zipper: from the bottom).
    undo False: while a drag goes on (one undo step at its end)."""
    def fn(d):
        return set_props(d, zid, **{"slider2" if second else "slider": pos})
    if undo:
        return edit(node, "Unzip/Zip", fn)
    data = load(node)
    out = fn(data)
    with hou.undos.disabler():
        store(node, data)
    return out


def reset_placement(node, zid):
    """Right mouse button > Reset Placement: the slider's and puller's turns back to none."""
    return node_set(node, zid, "Reset Zipper Placement", rot=[0.0, 0.0, 0.0], pullrot=0.0)


def show_part(node, zid, part, on=None):
    """Show / hide one part of the zipper (on None: toggle).  -> shown now."""
    if part not in PARTS:
        raise ValueError("part %s: one of %s" % (part, ", ".join(PARTS)))
    def fn(d):
        z = find(d, zid) or ensure(d, zid)
        z["show"][part] = (not z["show"].get(part, True)) if on is None else bool(on)
        return z["show"][part]
    return edit(node, "Show/Hide Zipper %s" % part, fn)


# ==== pattern side: Garment Sew's rows of a zipper
def zipper_of_row(sew, n):
    p = sew.parm("zipper%d" % n)
    return p.eval() if p is not None else 0


def rows_of(sew, zid):
    """The seams (numbers from 1) of zipper zid, in their order along it."""
    rows = [(sew.evalParm("zipseg%d" % n) >> 1, n) for n in range(1, sew.evalParm("seams") + 1) if zipper_of_row(sew, n) == zid]
    return [n for _, n in sorted(rows)]


def zippers_of(sew):
    """{zid: [seam numbers]} of a Garment Sew node."""
    out = {}
    for n in range(1, sew.evalParm("seams") + 1):
        z = zipper_of_row(sew, n)
        if z > 0:
            out.setdefault(z, []).append(n)
    return {z: rows_of(sew, z) for z in out}


def next_zid(sew, sims=()):
    used = [z for z in zippers_of(sew)] + [z["zid"] for s in sims for z in load(s)["zippers"]] + [0]
    return max(used) + 1


def create(sew, geo, A, B, name=None, style=None, sims=None):
    """Create Zippers: side A (stretches [(edge prim number, from t, to t)], from the zipper's bottom to its top)
    joined to side B, both cut in proportion to their lengths, one seam a piece marked as zipper zid (Garment Sew's
    zipper# / zipseg#).  Garment Sim nodes fed by `sew` get its record.  -> zid."""
    import garment_pattern as gp
    if sims is None:
        import garment_tools
        sims = garment_tools._sims_of(sew)
    measure = lambda ch: [(e, t0, t1, geo.prim(e).intrinsicValue("measuredperimeter") * abs(t1 - t0)) for e, t0, t1 in ch]
    if not A or not B:
        raise ValueError("a zipper needs two sides")
    pieces = gp.split_chains(measure(A), measure(B), None)
    zid = next_zid(sew, sims)
    name = name or "Zipper %d" % zid
    made = gp.add_pieces(sew, geo, [(geo.prim(a), a0, a1, geo.prim(b), b0, b1) for a, a0, a1, b, b0, b1 in pieces])
    for k, (n, piece) in enumerate(zip(made, pieces)):
        sew.parm("zipper%d" % n).set(zid)
        sew.parm("zipseg%d" % n).set(2 * k + (1 if piece[1] > piece[2] else 0))
        sew.parm("sname%d" % n).set(name)
    for sim in sims:
        edit(sim, "Create Zipper", lambda d: ensure(d, zid, name, style))
    return zid


def delete(sew, zid, sims=None):
    """Delete the zipper: its seams and its records.  -> seams removed."""
    rows = rows_of(sew, zid)
    for n in sorted(rows, reverse=True):
        sew.parm("seams").removeMultiParmInstance(n - 1)
    if sims is None:
        import garment_tools
        sims = garment_tools._sims_of(sew)
    for sim in sims:
        def fn(d):
            d["zippers"] = [z for z in d["zippers"] if z["zid"] != zid]
        edit(sim, "Delete Zipper", fn)
    return len(rows)


def match_length(sew, n, side, which):
    """Edit Zipper: end `which` (0 / 1 of its stretch) of side `side` (0 a, 1 b) of zipper seam n was moved; the other
    side's end that meets it goes where the two sides are as long (the blue guide point).  -> (other side, its stretch)."""
    geo = sew.inputs()[0].geometry()
    rows = __import__("garment_pattern").seam_rows(sew)
    r = rows[n - 1]
    prims = []
    for s in "ab":
        e = r[s]
        got = geo.globPrims("@edgeid=%d" % e) if e >= 0 and geo.findPrimAttrib("edgeid") is not None else []
        prims.append(got[0] if got else None)
    if None in prims:
        return None
    ra, rb = list(r["ra"]), list(r["rb"])
    rng = (ra, rb)
    L = prims[side].intrinsicValue("measuredperimeter") * (rng[side][1] - rng[side][0])
    other = 1 - side
    w = which if not r["flip"] else 1 - which
    per = max(prims[other].intrinsicValue("measuredperimeter"), 1e-9)
    o = rng[other]
    if w == 1:
        o[1] = min(1.0, o[0] + L / per)
    else:
        o[0] = max(0.0, o[1] - L / per)
    sew.parmTuple("range%s%d" % ("ab"[other], n)).set(tuple(round(v, 6) for v in o))
    return other, tuple(o)


def guide_point(sew, n, side, which, t):
    """Where the blue guide point of Edit Zipper is while end `which` of side `side` of seam n is dragged to t: (other
    side, t on its edge)."""
    geo = sew.inputs()[0].geometry()
    import garment_pattern as gp
    r = gp.seam_rows(sew)[n - 1]
    prims = [geo.globPrims("@edgeid=%d" % r[s]) for s in "ab"]
    if not all(prims):
        return None
    rng = [list(r["ra"]), list(r["rb"])]
    rng[side][which] = t
    L = prims[side][0].intrinsicValue("measuredperimeter") * abs(rng[side][1] - rng[side][0])
    other = 1 - side
    w = which if not r["flip"] else 1 - which
    per = max(prims[other][0].intrinsicValue("measuredperimeter"), 1e-9)
    o = rng[other]
    return other, (min(1.0, o[0] + L / per) if w == 1 else max(0.0, o[1] - L / per))


def mirror_rows(sew, zid):
    """Symmetric duplicate of a zipper's seams: each side's stretch mirrored (a symmetric link with sewing, else the
    mirror image across its own panel's centre line).  -> [(a prim, a from, a to, b prim, b from, b to)] in order."""
    import garment_pattern as gp
    geo = sew.inputs()[0].geometry()
    pat = gp.upstream(sew)
    panels = gp.load(pat)[0] if pat is not None else []
    rows = gp.seam_rows(sew)
    out = []
    for n in rows_of(sew, zid):
        r = rows[n - 1]
        rev = sew.evalParm("zipseg%d" % n) & 1
        pieces = []
        m = gp.mirrored_seam(rows, panels, r) if panels else None
        for k, s in enumerate("ab"):
            src = geo.globPrims("@edgeid=%d" % r[s])
            if not src:
                raise ValueError("Zipper edge missing|edge %d of the zipper is not in the pattern" % r[s])
            prim = src[0]
            if m is not None:
                mp = geo.globPrims("@edgeid=%d" % m[k])[0]
                t0, t1 = gp._flip_range(r["r" + s])
            else:
                panel = prim.attribValue("panel")
                box = geo.primBoundingBox("@panel=%s" % panel)
                cx = (box.minvec()[0] + box.maxvec()[0]) / 2
                ends = [gp.at_fraction(prim, f) for f in r["r" + s]]
                mirrored = [(2 * cx - x, y) for x, y in ends]
                best = None
                for q in geo.globPrims("@panel=%s" % panel):
                    if geo.findPrimAttrib("internal") is not None and q.attribValue("internal"):
                        continue
                    fr = [gp.fraction_of(q, c) for c in mirrored]
                    d = fr[0][1] + fr[1][1]
                    if best is None or d < best[0]:
                        best = (d, q, fr[0][0], fr[1][0])
                if best is None or best[0] > 0.004:
                    raise ValueError("No mirror image|side %s of the zipper has no mirror image on %s" % (s, panel))
                mp, t0, t1 = best[1], best[2], best[3]
            pieces.append((mp.number(), t0, t1))
        a, b = pieces
        # the piece's direction: a runs from its bottom toward its top
        fa = (a[1], a[2]) if not rev else (a[2], a[1])
        fb = (b[1], b[2]) if not (rev ^ r["flip"]) else (b[2], b[1])
        if m is not None:                                   # a linked mirror edge runs the other way: its range (1 - to, 1 - from)
            fa, fb = fa[::-1], fb[::-1]                     # (the mirror image of each end found by its place keeps the order)
        out.append((a[0],) + fa + (b[0],) + fb)
    return out


def duplicate_symmetric(sew, zid, sims=None):
    """Right mouse button > Duplicate Symmetrically: a zipper on the mirror image of zipper zid, its record (style,
    slider, status) copied.  -> the new zid."""
    import garment_pattern as gp
    geo = sew.inputs()[0].geometry()
    pieces = mirror_rows(sew, zid)
    if sims is None:
        import garment_tools
        sims = garment_tools._sims_of(sew)
    new = next_zid(sew, sims)
    with hou.undos.group("Duplicate Zipper Symmetrically"):
        made = gp.add_pieces(sew, geo, [(geo.prim(a), a0, a1, geo.prim(b), b0, b1) for a, a0, a1, b, b0, b1 in pieces])
        name = "Zipper %d" % new
        for k, (n, p) in enumerate(zip(made, pieces)):
            sew.parm("zipper%d" % n).set(new)
            sew.parm("zipseg%d" % n).set(2 * k + (1 if p[1] > p[2] else 0))
            sew.parm("sname%d" % n).set(name)
        for sim in sims:
            def fn(d):
                src = record(d, zid)
                z = ensure(d, new, name, src["style"])
                for k_ in ("slider", "slider2", "status", "flipdir", "flipnormal", "flipslider", "rot", "pullrot", "show"):
                    z[k_] = copy.deepcopy(src[k_])
            edit(sim, "Duplicate Zipper Symmetrically", fn)
    return new


def flip_direction(sew, zid, sims=None):
    """Flip Tape Sewing Direction: the zipper's bottom and top swap (the slider opens from the other end)."""
    if sims is None:
        import garment_tools
        sims = garment_tools._sims_of(sew)
    for sim in sims:
        edit(sim, "Flip Zipper Direction", lambda d: set_props(d, zid, flipdir=not record(d, zid)["flipdir"]))


# ==== the ladder of each zipper on the mesh
def ladders(geo):
    """{zid: {"a", "b": (K,) point numbers of its pairs from its bottom to its top, "s": (K,) 0..1 along it,
    "length": m (pattern), "seams": [seam index]}} of a Garment Mesh / Garment Sim geometry."""
    if geo is None or geo.findGlobalAttrib("seamzip") is None or geo.findGlobalAttrib("numseams") is None:
        return {}
    zips = list(geo.attribValue("seamzip"))
    segs = list(geo.attribValue("seamzseg")) if geo.findGlobalAttrib("seamzseg") is not None else [0] * len(zips)
    if not any(z > 0 for z in zips):
        return {}
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2].astype(float)
    patch = np.array(geo.pointStringAttribValues("patch"))
    by = {}
    for i, z in enumerate(zips):
        if z <= 0:
            continue
        names = [geo.attribValue("seam%d_%s" % (i, s)) if geo.findGlobalAttrib("seam%d_%s" % (i, s)) is not None else "" for s in "ab"]
        grp = [geo.findPointGroup(n) if n else None for n in names]
        if None in grp:
            continue
        la, lb = [p.number() for p in grp[0].points()], [p.number() for p in grp[1].points()]
        pairs = [(p, q) for p, q in zip(la, lb) if p != q]
        if segs[i] & 1:
            pairs.reverse()
        by.setdefault(int(z), []).append((segs[i] >> 1, i, pairs))
    out = {}
    for z, parts in by.items():
        parts.sort()
        seq = []
        for _, _, pairs in parts:
            for pq in pairs:
                if not seq or seq[-1] != pq:
                    seq.append(pq)
        if not seq:
            continue
        a = np.array([p for p, _ in seq], dtype=np.int64)
        b = np.array([q for _, q in seq], dtype=np.int64)
        step = np.linalg.norm(uv[a[1:]] - uv[a[:-1]], axis=1) * (patch[a[1:]] == patch[a[:-1]])
        cum = np.r_[0.0, np.cumsum(step)]
        out[z] = {"a": a, "b": b, "s": cum / max(cum[-1], 1e-12), "length": float(cum[-1]), "seams": [i for _, i, _ in parts]}
    return out


def closed_mask(s, rec, st):
    """Which pairs of a ladder (its s) are sewn with the slider(s) where the record has them."""
    s = np.asarray(s, dtype=float)
    u = 1.0 - s if rec.get("flipdir") else s
    top = 1.0 - min(max(float(rec["slider"]), 0.0), 1.0)
    lo = min(max(float(rec.get("slider2", 0.0)), 0.0), 1.0) if st["ways"] == "twoway" else 0.0
    m = (u <= top + 1e-6) & (u >= lo - 1e-6) & (top > 1e-6)
    if st["bottomstop"]["end"] == "closed" and lo <= 1e-6 and len(u):
        m |= u <= u.min() + 1e-9                          # a closed end: the bottom stopper holds the bottom pair
    return m


def slider_s(rec, second=False):
    """s (0 bottom .. 1 top along the ladder) of the slider."""
    u = min(max(float(rec["slider2"]), 0.0), 1.0) if second else 1.0 - min(max(float(rec["slider"]), 0.0), 1.0)
    return 1.0 - u if rec.get("flipdir") else u


def _nearest(s, at, n=2):
    return np.argsort(np.abs(np.asarray(s) - at))[:n]


def mass(lad, rec, st):
    """{point: kg} the zipper adds to the cloth: teeth and both tapes spread along it, slider and puller (each slider of
    a Two-Way zipper) at the slider, top stoppers at its top, the bottom stopper at its bottom."""
    a, b, s = lad["a"], lad["b"], lad["s"]
    out = {}

    def add(points, g):
        points = list(points)
        for p in points:
            out[int(p)] = out.get(int(p), 0.0) + g / 1000.0 / len(points)
    L = lad["length"] / 0.1
    add(np.r_[a, b], L * (st["teeth"]["weight"] * TYPE_TEETH[st["type"]] + 2 * st["tape"]["weight"]))
    sliders = [slider_s(rec)] + ([slider_s(rec, True)] if st["ways"] == "twoway" else [])
    for at in sliders:
        k = _nearest(s, at)
        add(np.r_[a[k], b[k]], st["slider"]["weight"] + st["puller"]["weight"])
    top, bot = (0, -1) if rec.get("flipdir") else (-1, 0)
    add([a[top]], st["topstop"]["weight"]); add([b[top]], st["topstop"]["weight"])
    add([a[bot], b[bot]], st["bottomstop"]["weight"])
    return out


def solver_info(geo, node, uv, tris, patch, pairs, seam_of, props):
    """The zippers' part of _gather: {"pairs0", "props0", "seam0": the other seams' pairs, "ladders", "j": {zid: (K,)
    index of each ladder pair in `pairs`}, "pairs", "props", "seam_of" (all of them), "tri_scale" (T,4) or None,
    "point_fixed" (F,)} or None without zippers."""
    lads = ladders(geo)
    if not lads:
        return None
    data = load(node) if node is not None else {"styles": [copy.deepcopy(STYLE)], "zippers": [], "nextid": 1}
    zseams = sorted({i for L in lads.values() for i in L["seams"]})
    inz = np.isin(seam_of, zseams)
    where = {(int(p), int(q)): j for j, (p, q) in enumerate(pairs)}
    js = {z: np.array([where.get((int(p), int(q)), -1) for p, q in zip(L["a"], L["b"])], dtype=np.int64) for z, L in lads.items()}
    uv2 = np.asarray(uv, dtype=float)[:, :2]
    ts, fixed = None, []
    for z, L in lads.items():
        rec = record(data, z)
        if rec["status"] == "inactive":
            continue
        st = style_of(data, rec["style"])
        if rec["status"] == "freeze":
            fixed.extend(L["a"].tolist() + L["b"].tolist())
        tw = st["tape"]["width"]
        if tw > 0 and (abs(st["tape"]["stretch"] - 1) > 1e-6 or abs(st["tape"]["bend"] - 1) > 1e-6) and len(tris):
            if ts is None:
                ts = np.ones((len(tris), 4), dtype=np.float32)
            cen = uv2[tris].mean(axis=1)
            tpanel = np.asarray(patch)[tris[:, 0]]
            near = np.zeros(len(tris), dtype=bool)
            for pts in (L["a"], L["b"]):
                for pn in np.unique(np.asarray(patch)[pts]):
                    sel = tpanel == pn
                    own = pts[np.asarray(patch)[pts] == pn]
                    d = np.min(np.linalg.norm(cen[sel][:, None, :] - uv2[own][None], axis=2), axis=1)
                    idx = np.flatnonzero(sel)[d < tw]
                    near[idx] = True
            ts[near, :3] *= st["tape"]["stretch"]
            ts[near, 3] *= st["tape"]["bend"]
    return {"pairs0": pairs[~inz], "props0": props[~inz], "seam0": seam_of[~inz], "pairs": pairs, "props": props, "seam_of": seam_of,
            "ladders": lads, "j": js, "tri_scale": ts, "point_fixed": np.array(sorted(set(fixed)), dtype=np.int32)}


def live(z, data):
    """(pairs (K,2), props (K,NPROP), seam_of (K,), zmass (M,2) [point, kg]) with the zippers' sliders where `data`
    has them: the other seams' pairs, then each zipper's sewn pairs."""
    import garment_link as gl
    P, R, S = [z["pairs0"]], [z["props0"]], [z["seam0"]]
    add = {}
    for zid, L in z["ladders"].items():
        rec = record(data, zid)
        if rec["status"] == "inactive":
            continue
        st = style_of(data, rec["style"])
        closed = closed_mask(L["s"], rec, st)
        j = z["j"][zid]
        sel = np.flatnonzero(closed)
        pr = np.c_[L["a"][sel], L["b"][sel]].astype(np.int32)
        pp = np.array([z["props"][k] if k >= 0 else gl.no_props(1)[0] for k in j[sel]], dtype=np.float32).reshape(-1, gl.NPROP)
        if st["tape"]["fold"] != 180.0 and st["tape"]["foldstrength"] > 0 and len(pp):
            ok = (pp[:, gl.PROPS.index("ua")] >= 0) & (pp[:, gl.PROPS.index("ib")] >= 0)
            pp[ok, gl.PROPS.index("fk")] = st["tape"]["foldstrength"] * TAPE_FOLD_K
            pp[ok, gl.PROPS.index("fbend")] = np.radians(180.0 - st["tape"]["fold"])
        P.append(pr); R.append(pp); S.append(np.array([z["seam_of"][k] if k >= 0 else -1 for k in j[sel]], dtype=np.int32))
        for p, kg in mass(L, rec, st).items():
            add[p] = add.get(p, 0.0) + kg
    pairs = np.vstack(P).astype(np.int32).reshape(-1, 2)
    props = np.vstack(R).astype(np.float32).reshape(-1, gl.NPROP)
    seam_of = np.concatenate(S).astype(np.int32)
    zm = np.array(sorted(add.items()), dtype=np.float32).reshape(-1, 2)
    return pairs, props, seam_of, zm


def open_gap(P, lad, rec, st):
    """(widest gap of the sewn pairs, mean gap of the open pairs) m of a zipper on positions P."""
    closed = closed_mask(lad["s"], rec, st)
    g = np.linalg.norm(P[lad["a"]] - P[lad["b"]], axis=1)
    return float(g[closed].max()) if closed.any() else 0.0, float(g[~closed].mean()) if (~closed).any() else 0.0


# ==== 3D (Garment Sim's second output)
def _box(size):
    x, y, z = float(size[0]) / 2, float(size[1]), float(size[2]) / 2
    P = np.array([[sx * x, yy, sz * z] for yy in (0.0, y) for sz in (-1, 1) for sx in (-1, 1)], dtype=float)
    T = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6],
                  [1, 3, 5], [3, 7, 5]])
    return P, T


def part_mesh(st, part):
    """(points, triangles) of a part in its own frame (X across, Y out of the cloth from y 0, Z along the zipper)."""
    m = (st.get("meshes") or {}).get(part)
    if m:
        return np.asarray(m["P"], dtype=float), np.asarray(m["tris"], dtype=np.int64)
    if part == "teeth":
        return _box((st["teeth"]["width"] / 2, st["teeth"]["height"], st["teeth"]["pitch"] * 0.55))
    return _box(st[part]["size"])


def _tangents(X):
    T = np.gradient(X, axis=0) if len(X) > 1 else np.array([[0.0, 1.0, 0.0]])
    return T / np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)


def _interp(s, X, at):
    """X (K,3) at parameter `at` of s (K,) (increasing)."""
    k = int(np.clip(np.searchsorted(s, at), 1, len(s) - 1)) if len(s) > 1 else 0
    if len(s) < 2:
        return X[0], 0
    f = (at - s[k - 1]) / max(s[k] - s[k - 1], 1e-12)
    return X[k - 1] + (X[k] - X[k - 1]) * min(max(f, 0.0), 1.0), k


def _inward(cl, pts):
    """Unit 3D directions into the cloth from the zipper's side points (across the zipper, in the panel)."""
    import garment_trim
    uv, P, tris, patch = cl["uv"][:, :2], cl["P"], cl["tris"], cl["patch"]
    K = len(pts)
    tu = np.gradient(uv[pts], axis=0) if K > 1 else np.array([[1.0, 0.0]])
    perp = np.c_[-tu[:, 1], tu[:, 0]]
    perp /= np.maximum(np.linalg.norm(perp, axis=1, keepdims=True), 1e-12)
    out = np.zeros((K, 3))
    for pn in np.unique(np.asarray(patch)[pts]):
        sel = np.flatnonzero(np.asarray(patch)[pts] == pn)
        best = None
        for sgn in (1.0, -1.0):
            Q = uv[pts[sel]] + sgn * 0.003 * perp[sel]
            hit = garment_trim.bind(uv, tris, patch, pn, Q)
            if hit is None:
                continue
            t, W = hit
            back = (uv[tris[t]] * W[:, :, None]).sum(axis=1)
            err = np.linalg.norm(back - Q, axis=1).mean()
            X3 = (P[tris[t]] * W[:, :, None]).sum(axis=1)
            if best is None or err < best[0]:
                best = (err, X3)
        if best is not None:
            d = best[1] - P[pts[sel]]
            out[sel] = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)
    return out


def frames(data, cl, lads):
    """{zid: {"path": (K,3) the zipper's middle line, "s", "a", "b" positions, "n" (K,3) its outside normal, "t" (K,3)
    toward its top, "slider": (origin, axes rows x across, y out, z toward the top), "slider2", "puller": (pivot,
    axes)}} of the zippers on the cloth as it is."""
    import garment_objtrim
    out = {}
    for zid, L in lads.items():
        rec = record(data, zid)
        st = style_of(data, rec["style"])
        a, b = L["a"], L["b"]
        if len(a) == 0 or a.max() >= len(cl["P"]) or b.max() >= len(cl["P"]):
            continue
        Xa, Xb = cl["P"][a], cl["P"][b]
        C = (Xa + Xb) / 2
        N = cl["N"][a] + cl["N"][b]
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        if rec["flipnormal"] ^ bool(st["slider"].get("opposite")):
            N = -N
        T = _tangents(C)
        f = {"path": C, "s": L["s"], "a": Xa, "b": Xb, "n": N, "t": T}
        for key, second in (("slider", False), ("slider2", True)):
            if second and st["ways"] != "twoway":
                continue
            at = slider_s(rec, second)
            o, k = _interp(L["s"], C, at)
            z = T[min(k, len(T) - 1)] * (-1.0 if (second ^ bool(rec["flipdir"])) else 1.0)
            y = N[min(k, len(N) - 1)]
            y = y - z * (y @ z)
            y /= max(np.linalg.norm(y), 1e-12)
            x = np.cross(y, z)
            R = np.array([x, y, z]).T @ garment_objtrim.euler(rec["rot"])   # columns: the slider's axes turned by its rotation
            o = o + y * st["teeth"]["height"]
            f[key] = (o, R.T)
            hinge = o + R[:, 1] * st["slider"]["size"][1] - R[:, 2] * st["slider"]["size"][2] * 0.3 + R @ np.asarray(st["puller"].get("hinge", (0, 0, 0)), dtype=float)
            ang = math.radians(float(rec["pullrot"]) + (180.0 if bool(st["slider"].get("flip")) ^ bool(rec.get("flipslider")) else 0.0))
            Rp = R @ np.array([[1, 0, 0], [0, math.cos(ang), -math.sin(ang)], [0, math.sin(ang), math.cos(ang)]])
            f["puller" if not second else "puller2"] = (hinge, Rp.T)
        out[zid] = f
    return out


def build3d(data, cl, lads, geo=None, show_all=True):
    """The zippers on the cloth: tapes, teeth, slider(s), puller(s), stoppers as polygons (prim trimkind "zipper",
    trimid zid, zippart, Cd) added to geo.  -> (geo, frames)."""
    geo = geo if geo is not None else hou.Geometry()
    import garment_material as gm
    for name, default in (("trimkind", ""), ("trimid", -1), ("Cd", (1.0, 1.0, 1.0)), ("zippart", ""), ("material_slot", ""), ("shop_materialpath", "")):
        if geo.findPrimAttrib(name) is None:
            geo.addAttrib(hou.attribType.Prim, name, default)
    fr = frames(data, cl, lads)
    mats = json.loads(geo.attribValue("velvet_materials")) if geo.findGlobalAttrib("velvet_materials") is not None and geo.attribValue("velvet_materials") else {}

    def slot(st, part, color):
        """The material slot of a zipper part: zipper_<style>_<part> (top / bottom stopper: stopper)."""
        mp = MAT_PART[part]
        name = gm.safe("zipper_%s_%s" % (st["name"], mp))
        m = dict((st.get("materials") or {}).get(mp) or STYLE["materials"][mp])
        m["color"] = list(m["color"]) if m.get("color") is not None else list(color)
        if m.get("metallic") is None:
            m["metallic"] = 1.0 if st["type"] == "metal" and mp != "tape" else 0.0
        if m.get("mattype") is None:
            m["mattype"] = "fabric_matte" if mp == "tape" else ("metal" if st["type"] == "metal" else "plastic")
        mats[name] = gm.as_pbr(m)
        return name
    cur = {}

    def put(W, T, zid, part, color):
        pts = geo.createPoints([tuple(float(c) for c in q) for q in W])
        sl = slot(cur["st"], part, color)
        for f in T:
            pr = geo.createPolygon()
            for i in f:
                pr.addVertex(pts[int(i)])
            pr.setAttribValue("trimkind", "zipper"); pr.setAttribValue("trimid", int(zid))
            pr.setAttribValue("zippart", part); pr.setAttribValue("Cd", tuple(color))
            pr.setAttribValue("material_slot", sl); pr.setAttribValue("shop_materialpath", gm.mat_path(sl))

    def place(part, st, origin, axes, zid, color, scale=None):
        M, T = part_mesh(st, part)
        if scale is not None:
            M = M * scale
        put(origin + M @ np.asarray(axes), T, zid, part, color)
    for zid, f in fr.items():
        rec = record(data, zid)
        st = style_of(data, rec["style"])
        cur["st"] = st
        L = lads[zid]
        show = rec["show"]
        base = tuple(st["color"]) if rec["status"] == "active" else STATUS_COLOR[rec["status"]]
        col = lambda part: base if COLORS[part] is None or rec["status"] != "active" else COLORS[part]
        closed = closed_mask(L["s"], rec, st)
        if show.get("tape", True) and st["tape"]["width"] > 0:
            lift = st["tape"]["thickness"]
            for side, pts, X in (("a", L["a"], f["a"]), ("b", L["b"], f["b"])):
                inn = _inward(cl, pts)
                n = cl["N"][pts] * (-1.0 if rec["flipnormal"] else 1.0)
                edge = X + n * lift
                inner = X + inn * st["tape"]["width"] + n * lift
                K = len(X)
                W = np.vstack([edge, inner])
                put(W, [[k, k + 1, K + k + 1, K + k] for k in range(K - 1)], zid, "tape", base)
        if show.get("teeth", True):
            pitch = st["teeth"]["pitch"]
            n_teeth = max(int(L["length"] / pitch + 1e-3), 2)    # whole teeth from the fill end, what is left at the other
            step = min(pitch / max(L["length"], 1e-9), 1.0 / n_teeth)
            for i in range(n_teeth):
                at = (i + 0.5) * step
                if st["fill"] == "down":
                    at = 1.0 - at
                side = i % 2
                X = f["a"] if side == 0 else f["b"]
                o, k = _interp(L["s"], X, at)
                c, _ = _interp(L["s"], f["path"], at)
                kk = min(k, len(f["t"]) - 1)
                is_closed = closed[kk] if len(closed) else True
                z = f["t"][kk]; y = f["n"][kk]
                x = np.cross(y, z); x /= max(np.linalg.norm(x), 1e-12)
                if is_closed:                                 # meshed: alternately a little to each side of the middle
                    o = c + x * (st["teeth"]["width"] / 4) * (1 if side else -1)
                place("teeth", st, o, np.array([x, y, z]), zid, col("teeth"))
        for key, pkey in (("slider", "puller"), ("slider2", "puller2")):
            if key not in f:
                continue
            if show.get("slider", True):
                place("slider", st, f[key][0], f[key][1], zid, col("slider"))
            if show.get("puller", True):
                hinge, axes = f[pkey]
                M, T = part_mesh(st, "puller")
                M = M.copy()
                if not (st.get("meshes") or {}).get("puller"):
                    M[:, 2] -= st["puller"]["size"][2] / 2      # hangs from its hinge, down the zipper
                put(hinge + M @ np.asarray(axes), T, zid, "puller", col("puller"))
        top, bot = (0, -1) if rec["flipdir"] else (-1, 0)
        for part, k, pts in (("topstop", top, ("a", "b")), ("bottomstop", bot, ("mid",) if st["bottomstop"]["end"] == "closed" else ("a", "b"))):
            if not show.get(part, True):
                continue
            for which in pts:
                o = f["path"][k] if which == "mid" else f[which][k]
                z = f["t"][k] * (1 if part == "topstop" else -1); y = f["n"][k]
                x = np.cross(y, z); x /= max(np.linalg.norm(x), 1e-12)
                place(part, st, o, np.array([x, y, z]), zid, col(part))
    if mats:
        if geo.findGlobalAttrib("velvet_materials") is None:
            geo.addAttrib(hou.attribType.Global, "velvet_materials", "")
        geo.setGlobalAttribValue("velvet_materials", json.dumps(mats, sort_keys=True))
    return geo, fr


def cook3d(asset, src, geo, mats=None):
    """garment_trim.cook3d's part: the zippers on the garment (Show Zipper on), merged into geo; their part materials
    added to mats.  -> frames."""
    if asset.parm("showzippers") is not None and not asset.evalParm("showzippers"):
        return {}
    lads = ladders(src)
    if not lads or src.findPointAttrib("pattern") is None:
        return {}
    import garment_objtrim
    out, fr = build3d(load(asset), garment_objtrim.cloth(src), lads)
    if mats is not None and out.findGlobalAttrib("velvet_materials") is not None:
        mats.update(json.loads(out.attribValue("velvet_materials") or "{}"))
    geo.merge(out)
    return fr


def node_frames(node):
    """frames() of Garment Sim's zippers on the garment it shows."""
    import garment_objtrim
    geo = node.geometry()
    lads = ladders(geo)
    return (frames(load(node), garment_objtrim.cloth(geo), lads), lads) if lads else ({}, {})


def slide_to(path, s, origin, direction):
    """s along a path (K,3) / (K,) at its point nearest the ray (the slider dragged along the zipper)."""
    o, d = np.asarray(origin, dtype=float), np.asarray(direction, dtype=float)
    d = d / max(np.linalg.norm(d), 1e-12)
    best = None
    for k in range(len(path) - 1):
        p0, p1 = path[k], path[k + 1]
        e = p1 - p0
        # closest points between segment and ray
        w = p0 - o
        a_, b_, c_ = e @ e, e @ d, d @ d
        den = a_ * c_ - b_ * b_
        u = 0.0 if abs(den) < 1e-15 else min(max((b_ * (d @ w) - c_ * (e @ w)) / den, 0.0), 1.0)
        q = p0 + u * e
        dist = np.linalg.norm(np.cross(q - o, d))
        if best is None or dist < best[0]:
            best = (dist, s[k] + (s[k + 1] - s[k]) * u)
    return float(best[1]) if best else 0.0


def pick(node, origin, direction, tol=0.01):
    """The zipper whose middle line passes nearest the ray (within tol m): (zid, s there) or None."""
    fr, _ = node_frames(node)
    o, d = np.asarray(origin, dtype=float), np.asarray(direction, dtype=float)
    d = d / max(np.linalg.norm(d), 1e-12)
    best = None
    for zid, f in fr.items():
        C = f["path"]
        dist = np.linalg.norm(np.cross(C - o, d), axis=1)
        k = int(dist.argmin())
        if dist[k] <= tol and (best is None or dist[k] < best[0]):
            best = (dist[k], zid, float(f["s"][k]))
    return (best[1], best[2]) if best else None


def slider_pos_of(rec, s, second=False):
    """The slider value (0 closed .. 1 open) that puts the slider at s along the ladder."""
    u = 1.0 - s if rec.get("flipdir") else s
    return min(max(u if second else 1.0 - u, 0.0), 1.0)
