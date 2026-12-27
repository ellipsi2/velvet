"""Bounding volumes, arrangement points and pattern arrangement around an avatar (MD: Avatar Editor > Arrangement,
Arrange Pattern with Arrangement Points; plan 3.4 stage 1).  Run time of the assets Garment Avatar and Garment Arrange.

A bounding volume is an elliptic cylinder along a body part.  Its axis runs from joint `start` (the lower or outer end:
hips, hand, foot) to joint `end` (the upper or inner end: neck, shoulder, hip joint), each end lengthened by its
extension.  Frame: u along the axis, f the avatar's front (+Z) made square to u, s = u x f.  The cross section is the
ellipse  centre + rs sin(phi) s + rf cos(phi) f  (phi 0 = front, 90 = the +s side).  Fit to Avatar gives every volume
the centre and radii of the skin points nearest to its axis.

An arrangement point lies on a volume: angle phi, height (0 at start, 1 at end) and offset (distance from the surface).
Arranging a panel puts the centre of its bounding box (pattern space) on the point, bends it around the volume at the
point's offset (arc length kept, pattern x around the volume, pattern y along u) or lays it flat on the tangent plane,
so the cloth's outer side (its normal in the pattern, +Z) faces out.  Flip turns the wrap round (outer side in)."""
import math
import re

import numpy as np
import hou

# body parts by joint name, for the joint naming of VRChat avatars (Unity humanoid, VRM, Blender rigs)
PARTS = {"hips": ("hips", "pelvis"), "spine": ("spine",), "chest": ("upperchest", "chest"), "neck": ("neck",), "head": ("head",),
         "upperarm": ("upperarm",), "lowerarm": ("lowerarm", "forearm"), "hand": ("hand", "wrist"),
         "upperleg": ("upperleg", "thigh"), "lowerleg": ("lowerleg", "calf", "shin", "knee"), "foot": ("foot", "ankle")}
# default volumes: name, start joint, end joint, start and end extensions (m)
VOLUMES = (("Body", "upperleg*", "neck", 0.0, 0.0), ("Neck", "neck", "head", 0.0, 0.03),
           ("Arm_L", "hand.l", "upperarm.l", 0.0, 0.0), ("Arm_R", "hand.r", "upperarm.r", 0.0, 0.0),
           ("Leg_L", "foot.l", "upperleg.l", 0.0, 0.0), ("Leg_R", "foot.r", "upperleg.r", 0.0, 0.0))
# default arrangement points: volume, heights (name suffix, 0..1); one point per height at front, back, left, right
ROWS = {"Body": (("Hip", 0.2), ("Waist", 0.5), ("Chest", 0.75)), "Neck": (("", 0.5),),
        "Arm_L": (("", 0.6),), "Arm_R": (("", 0.6),), "Leg_L": (("Thigh", 0.75), ("Shin", 0.3)), "Leg_R": (("Thigh", 0.75), ("Shin", 0.3))}
OFFSET = 0.03          # default distance of a point from its volume (m); MD's default is not known [unverified]
FRONT = np.array([0.0, 0.0, 1.0])


def joint_key(name):
    """'Upper_arm.L', 'LeftUpperArm', 'J_Bip_L_UpperArm', 'upperarm_l' -> 'upperarm.l'; 'Hips' -> 'hips'; None for
    joints that are not one of PARTS (fingers, hair, costume bones)."""
    low = name.lower()
    side = ""
    m = re.search(r"(^|[^a-z])(l|r)([^a-z]|$)|^(left|right)|(left|right)$", low)
    if m:
        side = (m.group(2) or m.group(4) or m.group(5))[0]
        low = low[:m.start()] + " " + low[m.end():] if m.group(2) else re.sub(r"^(left|right)|(left|right)$", "", low)
    flat = re.sub(r"[^a-z]", "", low.replace("j_bip", ""))
    for part, words in PARTS.items():
        if any(flat == w or flat.endswith(w) and len(flat) - len(w) <= 1 for w in words):
            if part in ("hips", "spine", "chest", "neck", "head") and side:
                return None
            return part + ("." + side if side else "")
    return None


def joints(skel):
    """{key: position} of a KineFX skeleton geometry (point string `name`)."""
    out = {}
    for pt in skel.points():
        key = joint_key(pt.attribValue("name"))
        if key and key not in out:
            out[key] = np.array(pt.position(), dtype=float)
    return out


def _joint(js, key):
    if key.endswith("*"):                                      # 'upperleg*': the middle of both sides
        both = [js[k] for k in (key[:-1] + ".l", key[:-1] + ".r") if k in js]
        if len(both) != 2:
            raise KeyError(key[:-1])
        m = (both[0] + both[1]) / 2
        m[0] = 0.0
        return m
    if key not in js:
        raise KeyError(key)
    return js[key]


def frame(a, b):
    u = b - a
    u = u / np.linalg.norm(u)
    f = FRONT - u * np.dot(FRONT, u)
    if np.linalg.norm(f) < 1e-6:                               # an axis along Z: front is up
        f = np.array([0.0, 1.0, 0.0]) - u * u[1]
    f = f / np.linalg.norm(f)
    return u, np.cross(u, f), f


def axis(js, vol):
    """(a, b) of a volume dict (start, end, ext0, ext1) on the joints."""
    a, b = _joint(js, vol["start"]), _joint(js, vol["end"])
    u = (b - a) / np.linalg.norm(b - a)
    return a - u * vol["ext0"], b + u * vol["ext1"]


def default_volumes():
    return [{"name": n, "start": s, "end": e, "ext0": x0, "ext1": x1, "centre": (0.0, 0.0), "radii": (0.1, 0.1)} for n, s, e, x0, x1 in VOLUMES]


def default_points(js, vols):
    """Points at the heights of ROWS, four around each: named by the side of the avatar they face."""
    out = []
    for v in vols:
        for suffix, h in ROWS.get(v["name"], ()):
            for ang in (0.0, 180.0, 90.0, -90.0):
                out.append({"name": "_".join(x for x in (v["name"], suffix, side_name(v, ang, js)) if x), "volume": v["name"],
                            "angle": ang, "height": h, "offset": OFFSET})
    return out


def side_name(vol, ang, js):
    """Name for the direction of a point at `ang` on a volume: Front, Back, Top, Bottom, Left, Right (avatar's)."""
    a, b = axis(js, vol)
    u, s, f = frame(a, b)
    n = math.sin(math.radians(ang)) * s + math.cos(math.radians(ang)) * f
    k = int(np.argmax(np.abs(n)))
    return (("Left", "Right"), ("Top", "Bottom"), ("Front", "Back"))[k][0 if n[k] > 0 else 1]


# body ends that carry no volume, so their skin is not counted into the volume beside them: (from, direction from, length)
ENDS = (("hand.l", "lowerarm.l", 0.2), ("hand.r", "lowerarm.r", 0.2), ("head", "neck", 0.35),
        ("foot.l", "lowerleg.l", 0.2), ("foot.r", "lowerleg.r", 0.2))


def fit(js, vols, skin):
    """Centre and radii of every volume from the skin (N, 3) (Fit to Avatar).  A skin point belongs to the nearest
    volume (or hand, head, foot) that it lies beside, its projection on the axis falling between the ends.  The
    centre is the middle of those points' spread across the axis (0.5 - 99.5 %), and the ellipse is grown until it
    holds 99.5 % of them, so arranged panels start outside the body."""
    segs = [axis(js, v) for v in vols]
    for a, ref, length in ENDS:
        if a in js and ref in js:
            u = (js[a] - js[ref]) / np.linalg.norm(js[a] - js[ref])
            segs.append((js[a], js[a] + length * u))
    d = np.full((len(skin), len(segs)), np.inf)
    side = []
    for i, (a, b) in enumerate(segs):
        u, s, f = frame(a, b)
        p = skin - a
        t = p @ u
        beside = (t >= 0) & (t <= np.linalg.norm(b - a))
        r = p - t[:, None] * u
        d[beside, i] = np.linalg.norm(r[beside], axis=1)
        side.append((r @ s, r @ f))
    near = d.argmin(axis=1)
    for i, v in enumerate(vols):
        own = (near == i) & np.isfinite(d[:, i])
        if own.sum() < 20:
            continue
        xs, xf = side[i][0][own], side[i][1][own]
        (lo_s, hi_s), (lo_f, hi_f) = np.percentile(xs, (0.5, 99.5)), np.percentile(xf, (0.5, 99.5))   # a stray point (where the
        cs, cf = (lo_s + hi_s) / 2, (lo_f + hi_f) / 2                                                  # torso and the arm meet:
        rs, rf = (hi_s - lo_s) / 2, (hi_f - lo_f) / 2                                                  # 36 cm off) sets nothing
        k = np.percentile(np.hypot((xs - cs) / rs, (xf - cf) / rf), 99.5)
        v["centre"] = (float(cs), float(cf))
        v["radii"] = (float(rs * k), float(rf * k))
    return vols


def _ellipse(rs, rf, phi):
    return rs * np.sin(phi), rf * np.cos(phi)


def arc_to_angle(rs, rf, phi0, arc):
    """Angles reached from phi0 after walking `arc` (array, m, signed) along the ellipse."""
    n = 4096
    phi = phi0 + np.linspace(-2 * math.pi, 2 * math.pi, 2 * n + 1)
    x, y = _ellipse(rs, rf, phi)
    step = np.hypot(np.diff(x), np.diff(y))
    s = np.concatenate([[0.0], np.cumsum(step)])
    s -= s[n]
    return np.interp(arc, s, phi)


def guide(js, vols, pts):
    """Arrangement data for Garment Arrange and the viewport: one hou.Geometry point per arrangement point (P on the
    offset surface, N outward, up along the volume, and the volume's frame and size), and per volume three rings
    (start, middle, end) and four lines along it (prim group volumes)."""
    geo = hou.Geometry()
    for name, default in (("name", ""), ("volume", "")):
        geo.addAttrib(hou.attribType.Point, name, default)
    for name, size in (("N", 3), ("up", 3), ("axis_a", 3), ("axis_s", 3), ("axis_f", 3), ("radii", 2), ("centre", 2)):
        geo.addAttrib(hou.attribType.Point, name, (0.0,) * size)
    for name in ("angle", "height", "offset", "length"):
        geo.addAttrib(hou.attribType.Point, name, 0.0)
    geo.addAttrib(hou.attribType.Prim, "volume", "")
    byname = {}
    for v in vols:
        try:
            a, b = axis(js, v)
        except KeyError:
            continue
        byname[v["name"]] = (v, a, b)
        u, s, f = frame(a, b)
        L = float(np.linalg.norm(b - a))
        c = a + v["centre"][0] * s + v["centre"][1] * f
        phi = np.linspace(0, 2 * math.pi, 49)
        x, y = _ellipse(v["radii"][0], v["radii"][1], phi)
        for h in (0.0, 0.5, 1.0):
            ring = geo.createPolygon(is_closed=False)
            for q in geo.createPoints([tuple(c + h * L * u + xi * s + yi * f) for xi, yi in zip(x, y)]):
                ring.addVertex(q)
            ring.setAttribValue("volume", v["name"])
        for k in range(0, 48, 12):
            line = geo.createPolygon(is_closed=False)
            for q in geo.createPoints([tuple(c + x[k] * s + y[k] * f), tuple(c + L * u + x[k] * s + y[k] * f)]):
                line.addVertex(q)
            line.setAttribValue("volume", v["name"])
    vg = geo.createPrimGroup("volumes")
    vg.add(geo.prims())
    for p in pts:
        if p["volume"] not in byname:
            continue
        v, a, b = byname[p["volume"]]
        u, s, f = frame(a, b)
        L = float(np.linalg.norm(b - a))
        phi = math.radians(p["angle"])
        rs, rf = v["radii"][0] + p["offset"], v["radii"][1] + p["offset"]
        x, y = _ellipse(rs, rf, phi)
        c = a + v["centre"][0] * s + v["centre"][1] * f + p["height"] * L * u
        n = (rf * math.sin(phi)) * s + (rs * math.cos(phi)) * f      # the ellipse's outward normal
        pt = geo.createPoint()
        pt.setPosition(tuple(c + x * s + y * f))
        pt.setAttribValue("name", p["name"]); pt.setAttribValue("volume", p["volume"])
        pt.setAttribValue("N", tuple(n / np.linalg.norm(n))); pt.setAttribValue("up", tuple(u))
        pt.setAttribValue("axis_a", tuple(a)); pt.setAttribValue("axis_s", tuple(s)); pt.setAttribValue("axis_f", tuple(f))
        pt.setAttribValue("radii", tuple(v["radii"])); pt.setAttribValue("centre", tuple(v["centre"]))
        pt.setAttribValue("angle", phi); pt.setAttribValue("height", p["height"] * L)
        pt.setAttribValue("offset", p["offset"]); pt.setAttribValue("length", L)
    return geo


def place(pattern, point, flip=False, flat=False, shift=(0.0, 0.0)):
    """Positions (N, 3) of a panel's points given in pattern space (N, 2 or 3), arranged on `point` (a dict of the
    guide's point attributes).  shift moves the panel along the surface (m, pattern x and y) before it is bent."""
    q = np.asarray(pattern, dtype=float)[:, :2]
    mn, mx = q.min(axis=0), q.max(axis=0)
    x = (q[:, 0] - (mn[0] + mx[0]) / 2 + shift[0]) * (-1.0 if flip else 1.0)
    y = q[:, 1] - (mn[1] + mx[1]) / 2 + shift[1]
    a, s, f, u = (np.array(point[k]) for k in ("axis_a", "axis_s", "axis_f", "up"))
    rs, rf = point["radii"][0] + point["offset"], point["radii"][1] + point["offset"]
    c = a + point["centre"][0] * s + point["centre"][1] * f + (point["height"] + y)[:, None] * u
    phi0 = point["angle"]
    if flat:
        ex, ey = _ellipse(rs, rf, phi0)
        t = rs * math.cos(phi0) * s - rf * math.sin(phi0) * f
        t = t / np.linalg.norm(t)
        return c + ex * s + ey * f + x[:, None] * t
    phi = arc_to_angle(rs, rf, phi0, x)
    ex, ey = _ellipse(rs, rf, phi)
    return c + ex[:, None] * s + ey[:, None] * f


def read_points(geo):
    """{name: attribute dict} of a guide geometry."""
    names = [a.name() for a in geo.pointAttribs()]
    return {pt.attribValue("name"): {k: pt.attribValue(k) for k in names} for pt in geo.points() if pt.attribValue("name")}


# ---- Garment Avatar (SOP asset: output 0 the skin, output 1 the arrangement guide)

def _rows(node, count, fields):
    out = []
    for i in range(1, node.parm(count).eval() + 1):
        out.append({k: (node.parmTuple(p % i).eval() if len(node.parmTuple(p % i)) > 1 else node.parm(p % i).eval()) for k, p in fields.items()})
    return out


VOL_PARMS = {"name": "vname%d", "start": "vstart%d", "end": "vend%d", "ext0": "vext0%d", "ext1": "vext1%d", "centre": "vcentre%d", "radii": "vradii%d"}
PT_PARMS = {"name": "pname%d", "volume": "pvolume%d", "angle": "pangle%d", "height": "pheight%d", "offset": "poffset%d"}


def volumes_of(node):
    return _rows(node, "volumes", VOL_PARMS)


def points_of(node):
    return _rows(node, "points", PT_PARMS)


def _set_rows(node, count, fields, rows):
    node.parm(count).set(0)
    node.parm(count).set(len(rows))
    for i, row in enumerate(rows, 1):
        for k, p in fields.items():
            pt = node.parmTuple(p % i)
            pt.set(row[k] if len(pt) > 1 else (row[k],))


def cook_guide(py):
    """Python SOP of Garment Avatar's output 1."""
    node = py.parent()
    js = joints(py.inputGeometry(0))
    py.geometry().merge(guide(js, volumes_of(node), points_of(node)))


def fit_to_avatar(node):
    """Button Fit to Avatar: the default volumes and points when there are none, then every volume fitted to the skin."""
    js = joints(node.node("skeleton_out").geometry())
    if not js:
        raise hou.NodeError("Garment Avatar: the FBX has no skeleton with named joints")
    vols = volumes_of(node) or default_volumes()
    skin = np.array(node.node("skin").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    vols = [v for v in vols if _usable(js, v)]
    fit(js, vols, skin)
    with hou.undos.group("Fit to Avatar"):
        _set_rows(node, "volumes", VOL_PARMS, vols)
        if not points_of(node):
            _set_rows(node, "points", PT_PARMS, default_points(js, vols))
    return vols


def _usable(js, v):
    try:
        axis(js, v)
        return True
    except KeyError:
        return False


# ---- Garment Arrange (SOP asset: input 0 the panels in pattern space, input 1 a Garment Avatar's guide)

def cook_arrange(py):
    node = py.parent()
    geo = py.geometry()
    guide_geo = py.inputGeometry(1)
    if guide_geo is None or not guide_geo.findPointAttrib("axis_a"):
        raise hou.NodeError("Garment Arrange: connect output 2 of Garment Avatar (the arrangement points) to input 2")
    gpts = read_points(guide_geo)
    if not geo.findPointAttrib("pattern") or not geo.findPrimAttrib("panel"):
        raise hou.NodeError("Garment Arrange: connect the output of Garment Mesh")
    pattern = np.array(geo.pointFloatAttribValues("pattern"), dtype=float).reshape(-1, 3)
    P = np.array(geo.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    panel_of = {}
    for prim in geo.prims():
        name = prim.attribValue("panel")
        for v in prim.vertices():
            panel_of[v.point().number()] = name
    names = np.array([panel_of.get(i, "") for i in range(len(P))])
    missing = []
    for row in arrangement_rows(node):
        if not row["panel"]:
            continue
        sel = names == row["panel"]
        if not sel.any():
            missing.append("panel '%s'" % row["panel"]); continue
        if row["point"] not in gpts:
            missing.append("point '%s'" % row["point"]); continue
        P[sel] = place(pattern[sel], gpts[row["point"]], flip=row["flip"], flat=row["flat"], shift=row["shift"])
    geo.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
    if missing:
        raise hou.NodeWarning("Garment Arrange: not found: " + ", ".join(missing))


ARR_PARMS = {"panel": "panel%d", "point": "point%d", "flip": "flip%d", "flat": "flat%d", "shift": "shift%d"}


def arrangement_rows(node):
    return _rows(node, "arrangements", ARR_PARMS)


def row_of(node, panel):
    """Index (from 1) of the arrangement row of `panel`, None when it has none."""
    return next((k for k, r in enumerate(arrangement_rows(node), 1) if r["panel"] == panel), None)


def arrange(node, panel, point, flip=None, flat=None):
    """Put `panel` on arrangement point `point` (the row of that panel, added when it has none).  flip and flat None:
    as the row has them (off for a new row)."""
    i = row_of(node, panel)
    if i is None:
        i = node.parm("arrangements").eval() + 1
        node.parm("arrangements").set(i)
        node.parm("panel%d" % i).set(panel)
    node.parm("point%d" % i).set(point)
    if flip is not None:
        node.parm("flip%d" % i).set(int(flip))
    if flat is not None:
        node.parm("flat%d" % i).set(int(flat))
    return i


_SIDE = re.compile(r"(^|[_.])(L|R|l|r|Left|Right|left|right)(?=$|[_.])")
_OTHER = {"L": "R", "R": "L", "l": "r", "r": "l", "Left": "Right", "Right": "Left", "left": "right", "right": "left"}


def mirror(name):
    """The name of the other side, by a side word between _ or . ('sleeve_l' -> 'sleeve_r', 'Arm_L_Top' ->
    'Arm_R_Top'); None when the name has none."""
    m = _SIDE.search(name)
    return None if m is None else name[:m.start(2)] + _OTHER[m.group(2)] + name[m.end(2):]


def arrange_symmetric(node, panel, point):
    """MD's symmetric arrangement: `panel` goes on `point`, and the panel of the other side (by name) on the point of
    the other side when both exist.  -> [(panel, point), ...] as arranged."""
    panels, points = set(menu_panels(node)[::2]), set(menu_points(node)[::2])
    with hou.undos.group("Garment Arrange: %s on %s" % (panel, point)):
        arrange(node, panel, point)
        done = [(panel, point)]
        other, at = mirror(panel), mirror(point)
        if other and at and other != panel and other in panels and at in points:
            arrange(node, other, at)
            done.append((other, at))
    return done


def flip_wrap(node, panel):
    """Flip Wrap Direction of `panel`'s row.  -> the new value, None when the panel has no row."""
    i = row_of(node, panel)
    if i is None:
        return None
    value = 1 - node.parm("flip%d" % i).eval()
    with hou.undos.group("Garment Arrange: flip %s" % panel):
        node.parm("flip%d" % i).set(value)
    return bool(value)


def preview(geo, panel, point, flip=False, flat=False, shift=(0.0, 0.0)):
    """The prims of `panel` in `geo` (Garment Arrange's output: 'pattern' on the points) placed on `point` (a dict of
    the guide's point attributes), as a new hou.Geometry."""
    g = hou.Geometry()
    g.merge(geo)
    g.deletePrims([p for p in g.prims() if p.attribValue("panel") != panel])
    if g.intrinsicValue("pointcount"):
        pattern = np.array(g.pointFloatAttribValues("pattern"), dtype=float).reshape(-1, 3)
        g.setPointFloatAttribValuesFromString("P", place(pattern, point, flip, flat, shift).astype(np.float32).tobytes(), hou.numericData.Float32)
    return g


def menu_panels(node):
    geo = node.inputGeometry(0)
    names = sorted(set(geo.primStringAttribValues("panel"))) if geo and geo.findPrimAttrib("panel") else []
    return [x for n in names for x in (n, n)]


def menu_points(node):
    geo = node.inputGeometry(1)
    names = [pt.attribValue("name") for pt in geo.points() if pt.attribValue("name")] if geo and geo.findPointAttrib("name") else []
    return [x for n in names for x in (n, n)]
