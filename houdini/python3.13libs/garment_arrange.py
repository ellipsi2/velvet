"""Bounding volumes, arrangement points and pattern arrangement around an avatar (MD: Avatar Editor > Arrangement,
Arrange Pattern with Arrangement Points; plan 3.4 stage 1).  Run time of the assets Garment Avatar and Garment Arrange.

A bounding volume is a cylinder along a body part.  Its axis runs from joint `start` (the lower or outer end: hips,
hand, foot) to joint `end` (the upper or inner end: neck, shoulder, hip joint), each end lengthened by its extension.
Frame: u along the axis, f the avatar's front (+Z) made square to u, s = u x f.  The cross section (MD: Add Bounding
Volume, Shape) is
  - "cylinder": the ellipse  centre + rs sin(phi) s + rf cos(phi) f  (phi 0 = front, 90 = the +s side), or
  - "box" (MD's Cuboid with Round Corner): the rectangle of half widths rs, rf with corners rounded to radius
    rc = round * min(rs, rf) (Roundness 0 square .. 1 round); the point at phi is where the ray from the centre in the
    direction sin(phi) s + cos(phi) f meets it.
Its offset surface (an arrangement point's offset off it) is the ellipse of radii + offset, or the rounded rectangle of
half widths + offset and corner radius rc + offset (the rectangle's exact offset).  Fit to Avatar gives every volume
the centre and radii of the skin points nearest to its axis.  Deleting a volume deletes its arrangement points
(delete_volume, MD: Delete Bounding Volume).

An arrangement point lies on a volume: angle phi, height (0 at start, 1 at end) and offset (distance from the surface),
and says how a panel lies on it (MD's arrangement point properties): Flat (laid on the plane touching the surface) or
curved (bent around), and Flip Wrap Direction.  Garment Arrange's rows follow the point (From Point) or set them for
the panel.  Points named with a side word (_L / _R, Left / Right) have a partner of the other side: mirror_point and
sync_symmetric_points make or update it (the angle mirrored, phi -> -phi, on the volume of the other side).
Arranging a panel puts the centre of its bounding box (pattern space) on the point, bends it around the volume at the
point's offset (arc length along the section kept, pattern x around the volume, pattern y along u) or lays it flat on
the tangent plane, so the cloth's outer side (its normal in the pattern, +Z) faces out.  Flip turns the wrap round
(outer side in).

A panel's frame is its centre (where the centre of its pattern bounding box lies) and the directions its pattern +x,
+y and outer side take there.  Direct Positioning moves a panel's shape rigidly so that this frame lies on a surface
point (MD: Direct Positioning); Flip Horizontally / Vertically turn the shape 180 degrees about the frame's y / x axis
(MD: Flip Horizontally / Vertically in the 3D window).  Both are rigid: the pattern, its triangles and the seams'
point pairs stay as they are, only the 3D positions turn.  A panel without an arrangement point lies as in the 2D
window (Garment Arrange's input); Reset 2D Arrangement brings it back there, Reset 3D Arrangement brings the simulated
garment back to the arrangement (garment_shape.reset_panels)."""
import math
import re

import numpy as np
import hou

# body parts by joint name, for the joint naming of VRChat avatars (Unity humanoid, VRM, Blender rigs)
PARTS = {"hips": ("hips", "pelvis"), "spine": ("spine",), "chest": ("upperchest", "chest"), "neck": ("neck",), "head": ("head",),
         "upperarm": ("upperarm",), "lowerarm": ("lowerarm", "forearm"), "hand": ("hand", "wrist"),
         "upperleg": ("upperleg", "thigh"), "lowerleg": ("lowerleg", "calf", "shin", "knee"), "foot": ("foot", "ankle")}
# default volumes: name, start joint, end joint, start and end extensions (m)
# (MD's default volumes include hands and feet, for gloves and socks: Hand from the fingertips' last joint (fingers.l:
# the middle finger's joint farthest from the hand) to the wrist, Foot from the toe joint to the ankle, lengthened past
# the toe tip and back to the heel)
VOLUMES = (("Body", "upperleg*", "neck", 0.0, 0.0), ("Neck", "neck", "head", 0.0, 0.03),
           ("Arm_L", "hand.l", "upperarm.l", 0.0, 0.0), ("Arm_R", "hand.r", "upperarm.r", 0.0, 0.0),
           ("Leg_L", "foot.l", "upperleg.l", 0.0, 0.0), ("Leg_R", "foot.r", "upperleg.r", 0.0, 0.0),
           ("Hand_L", "fingers.l", "hand.l", 0.03, 0.02), ("Hand_R", "fingers.r", "hand.r", 0.03, 0.02),
           ("Foot_L", "toe.l", "foot.l", 0.06, 0.08), ("Foot_R", "toe.r", "foot.r", 0.06, 0.08))
HAND_FOOT = ("Hand_L", "Hand_R", "Foot_L", "Foot_R")
# default arrangement points: volume, heights (name suffix, 0..1); one point per height at front, back, left, right
ROWS = {"Body": (("Hip", 0.2), ("Waist", 0.5), ("Chest", 0.75)), "Neck": (("", 0.5),),
        "Arm_L": (("", 0.6),), "Arm_R": (("", 0.6),), "Leg_L": (("Thigh", 0.75), ("Shin", 0.3)), "Leg_R": (("Thigh", 0.75), ("Shin", 0.3)),
        "Hand_L": (("", 0.5),), "Hand_R": (("", 0.5),), "Foot_L": (("", 0.5),), "Foot_R": (("", 0.5),)}
POINT_RADIUS = 0.012   # m: an arrangement point's sphere in the garment view at Arrangement Point Size 1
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


def tip_key(name):
    """'Middle Distal.L', 'LeftMiddleDistal', 'J_Bip_L_Middle3' -> 'middle.l'; 'Toe.L', 'LeftToeBase', 'toes_r' ->
    'toe.l'; None for other joints.  The ends of the hand and foot volumes."""
    low = name.lower()
    m = re.search(r"(^|[^a-z])(l|r)([^a-z]|$)|^(left|right)|(left|right)", low)
    if not m:
        return None
    side = (m.group(2) or m.group(4) or m.group(5))[0]
    flat = re.sub(r"[^a-z]", "", low)
    if "middle" in flat:
        return "middle." + side
    if "toe" in flat:
        return "toe." + side
    return None


def joints(skel):
    """{key: position} of a KineFX skeleton geometry (point string `name`).  fingers.l / .r: the middle finger's joint
    farthest from the hand; toe.l / .r: the toe joint farthest from the foot."""
    out, tips = {}, {}
    for pt in skel.points():
        name = pt.attribValue("name")
        key = joint_key(name)
        if key and key not in out:
            out[key] = np.array(pt.position(), dtype=float)
        elif key is None:
            t = tip_key(name)
            if t:
                tips.setdefault(t, []).append(np.array(pt.position(), dtype=float))
    for side in ("l", "r"):
        for tip, base, key in (("middle", "hand", "fingers"), ("toe", "foot", "toe")):
            cands = tips.get("%s.%s" % (tip, side))
            if cands and "%s.%s" % (base, side) in out:
                b = out["%s.%s" % (base, side)]
                out["%s.%s" % (key, side)] = max(cands, key=lambda q: float(np.linalg.norm(q - b)))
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
    return [{"name": n, "start": s, "end": e, "ext0": x0, "ext1": x1, "centre": (0.0, 0.0), "radii": (0.1, 0.1), "shape": "cylinder", "round": ROUND}
            for n, s, e, x0, x1 in VOLUMES]


def default_points(js, vols):
    """Points at the heights of ROWS, four around each: named by the side of the avatar they face."""
    out = []
    for v in vols:
        for suffix, h in ROWS.get(v["name"], ()):
            for ang in (0.0, 180.0, 90.0, -90.0):
                out.append({"name": "_".join(x for x in (v["name"], suffix, side_name(v, ang, js)) if x), "volume": v["name"],
                            "angle": ang, "height": h, "offset": OFFSET, "flat": 0, "flip": 0})
    return out


def side_name(vol, ang, js):
    """Name for the direction of a point at `ang` on a volume: Front, Back, Top, Bottom, Left, Right (avatar's)."""
    a, b = axis(js, vol)
    u, s, f = frame(a, b)
    n = math.sin(math.radians(ang)) * s + math.cos(math.radians(ang)) * f
    k = int(np.argmax(np.abs(n)))
    return (("Left", "Right"), ("Top", "Bottom"), ("Front", "Back"))[k][0 if n[k] > 0 else 1]


# body ends that carry no volume, so their skin is not counted into the volume beside them: (from, direction from,
# length, the joint of the volume that covers it when there is one: a Hand / Foot volume takes its skin itself)
ENDS = (("hand.l", "lowerarm.l", 0.2, "fingers.l"), ("hand.r", "lowerarm.r", 0.2, "fingers.r"), ("head", "neck", 0.35, None),
        ("foot.l", "lowerleg.l", 0.2, "toe.l"), ("foot.r", "lowerleg.r", 0.2, "toe.r"))


def fit(js, vols, skin):
    """Centre and radii of every volume from the skin (N, 3) (Fit to Avatar).  A skin point belongs to the nearest
    volume (or hand, head, foot) that it lies beside, its projection on the axis falling between the ends.  The
    centre is the middle of those points' spread across the axis (0.5 - 99.5 %), and the ellipse is grown until it
    holds 99.5 % of them, so arranged panels start outside the body."""
    segs = [axis(js, v) for v in vols]
    covered = {v["start"] for v in vols} | {v["end"] for v in vols}
    for a, ref, length, cover in ENDS:
        if a in js and ref in js and cover not in covered:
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
        if v.get("shape", "cylinder") == "box":            # how far each point lies out on the rounded rectangle's ray
            ds, df = xs - cs, xf - cf
            r = np.hypot(ds, df)
            ok = r > 1e-9
            rc = min(max(v.get("round", ROUND), 0.0), 1.0) * min(rs, rf)       # Roundness is relative: k scales the corner too
            k = np.percentile(r[ok] / _box_ray(rs, rf, rc, ds[ok] / r[ok], df[ok] / r[ok]), 99.5) if ok.any() else 1.0
        else:
            k = np.percentile(np.hypot((xs - cs) / rs, (xf - cf) / rf), 99.5)
        v["centre"] = (float(cs), float(cf))
        v["radii"] = (float(rs * k), float(rf * k))
    return vols


SHAPES = ("cylinder", "box")
ROUND = 0.3            # a new box volume's Roundness: its corner radius as a part of its smaller half width (0 square, 1 round)


def _ellipse(rs, rf, phi):
    return rs * np.sin(phi), rf * np.cos(phi)


def _box_ray(rs, rf, rc, ds, df):
    """Distance from the centre along the unit direction (ds, df) (arrays) to the rectangle of half widths rs, rf with
    corners of radius rc."""
    rc = min(max(rc, 0.0), rs, rf)
    ax, ay = np.abs(ds), np.abs(df)
    with np.errstate(divide="ignore", invalid="ignore"):
        tx = np.where(ax > 1e-12, rs / ax, np.inf)       # the side faces x = rs and y = rf
        ty = np.where(ay > 1e-12, rf / ay, np.inf)
    t = np.minimum(tx, ty)
    cx, cy = rs - rc, rf - rc
    corner = (t * ax > cx + 1e-12) & (t * ay > cy + 1e-12)   # the side hit lies beyond the straight part: a corner
    if rc > 0 and corner.any():
        b = ax * cx + ay * cy                              # |t d - c| = rc, the far root
        c = cx * cx + cy * cy - rc * rc
        tc = b + np.sqrt(np.maximum(b * b - c, 0.0))
        t = np.where(corner, tc, t)
    return t


def section(shape, rs, rf, rc, phi):
    """Points (x along s, y along f) and outward unit normals (ns, nf) of a cross section at angles phi (arrays)."""
    phi = np.asarray(phi, dtype=float)
    if shape != "box":
        x, y = _ellipse(rs, rf, phi)
        ns, nf = rf * np.sin(phi), rs * np.cos(phi)
    else:
        ds, df = np.sin(phi), np.cos(phi)
        t = _box_ray(rs, rf, rc, ds, df)
        x, y = t * ds, t * df
        rc = min(max(rc, 0.0), rs, rf)
        cx, cy = np.sign(x) * (rs - rc), np.sign(y) * (rf - rc)
        ns = np.where(np.abs(y) <= rf - rc + 1e-12, np.sign(x), 0.0)
        nf = np.where(np.abs(x) <= rs - rc + 1e-12, np.sign(y), 0.0)
        side = (ns != 0) & (nf != 0)                       # exactly at a corner of the straight parts (rc = 0)
        ns, nf = np.where(side, np.sign(x) * 0.5, ns), np.where(side, np.sign(y) * 0.5, nf)
        corner = (ns == 0) & (nf == 0)
        ns = np.where(corner, x - cx, ns)
        nf = np.where(corner, y - cy, nf)
    ln = np.hypot(ns, nf)
    return x, y, ns / ln, nf / ln


def offset_section(v, offset):
    """(shape, rs, rf, rc) of the surface `offset` off volume v (a dict of shape, radii, round)."""
    shape = v.get("shape", "cylinder")
    rc = min(max(v.get("round", ROUND), 0.0), 1.0) * min(v["radii"][0], v["radii"][1]) if shape == "box" else 0.0
    return shape, v["radii"][0] + offset, v["radii"][1] + offset, rc + offset


def arc_to_angle(rs, rf, phi0, arc, shape="cylinder", rc=0.0):
    """Angles reached from phi0 after walking `arc` (array, m, signed) along the cross section."""
    n = 4096
    phi = phi0 + np.linspace(-2 * math.pi, 2 * math.pi, 2 * n + 1)
    x, y = section(shape, rs, rf, rc, phi)[:2]
    step = np.hypot(np.diff(x), np.diff(y))
    s = np.concatenate([[0.0], np.cumsum(step)])
    s -= s[n]
    return np.interp(arc, s, phi)


def ring(shape, rs, rf, rc, n=96):
    """n + 1 points (x, y) around a cross section, evenly spaced along it (closed: the last is the first)."""
    x, y = section(shape, rs, rf, rc, np.linspace(0, 2 * math.pi, 4097))[:2]
    L = float(np.hypot(np.diff(x), np.diff(y)).sum())
    phi = arc_to_angle(rs, rf, 0.0, np.linspace(0, L, n + 1), shape, rc)
    phi[-1] = 2 * math.pi
    return section(shape, rs, rf, rc, phi)[:2]


def guide(js, vols, pts, size=1.0):
    """Arrangement data for Garment Arrange and the viewport: one hou.Geometry point per arrangement point (P on the
    offset surface, N outward, up along the volume, and the volume's frame and size; pscale the radius of its sphere
    in the garment view, POINT_RADIUS x `size`: Arrangement Point Size), and per volume three rings (start, middle,
    end) and four lines along it (prim group volumes; their points have pscale 0)."""
    geo = hou.Geometry()
    for name, default in (("name", ""), ("volume", "")):
        geo.addAttrib(hou.attribType.Point, name, default)
    for name, n in (("N", 3), ("up", 3), ("axis_a", 3), ("axis_s", 3), ("axis_f", 3), ("radii", 2), ("centre", 2)):
        geo.addAttrib(hou.attribType.Point, name, (0.0,) * n)
    for name in ("angle", "height", "offset", "length", "round"):
        geo.addAttrib(hou.attribType.Point, name, 0.0)
    geo.addAttrib(hou.attribType.Point, "shape", "cylinder")
    geo.addAttrib(hou.attribType.Point, "flat", 0)
    geo.addAttrib(hou.attribType.Point, "flip", 0)
    geo.addAttrib(hou.attribType.Point, "pscale", 0.0)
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
        x, y = ring(*offset_section(v, 0.0), n=48)
        for h in (0.0, 0.5, 1.0):
            rg = geo.createPolygon(is_closed=False)
            for q in geo.createPoints([tuple(c + h * L * u + xi * s + yi * f) for xi, yi in zip(x, y)]):
                rg.addVertex(q)
            rg.setAttribValue("volume", v["name"])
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
        x, y, ns, nf = (float(w) for w in section(*offset_section(v, p["offset"]), phi))
        c = a + v["centre"][0] * s + v["centre"][1] * f + p["height"] * L * u
        n = ns * s + nf * f                                           # the section's outward normal
        pt = geo.createPoint()
        pt.setPosition(tuple(c + x * s + y * f))
        pt.setAttribValue("name", p["name"]); pt.setAttribValue("volume", p["volume"])
        pt.setAttribValue("N", tuple(n / np.linalg.norm(n))); pt.setAttribValue("up", tuple(u))
        pt.setAttribValue("axis_a", tuple(a)); pt.setAttribValue("axis_s", tuple(s)); pt.setAttribValue("axis_f", tuple(f))
        pt.setAttribValue("radii", tuple(v["radii"])); pt.setAttribValue("centre", tuple(v["centre"]))
        pt.setAttribValue("angle", phi); pt.setAttribValue("height", p["height"] * L)
        pt.setAttribValue("offset", p["offset"]); pt.setAttribValue("length", L)
        pt.setAttribValue("shape", v.get("shape", "cylinder")); pt.setAttribValue("round", float(v.get("round", ROUND)))
        pt.setAttribValue("flat", int(p.get("flat", 0))); pt.setAttribValue("flip", int(p.get("flip", 0)))
        pt.setAttribValue("pscale", POINT_RADIUS * float(size))
    return geo


def place(pattern, point, flip=False, flat=False, shift=(0.0, 0.0), centre=None, reverse=(False, False)):
    """Positions (N, 3) of a panel's points given in pattern space (N, 2 or 3), arranged on `point` (a dict of the
    guide's point attributes).  shift moves the panel along the surface (m, pattern x and y) before it is bent.
    centre: the pattern position that goes on the point (default: the centre of the points' bounding box).
    reverse (horizontally, vertically): the panel laid the other way round along the surface (pattern x / y
    reversed about the centre) and so with its other side out, bent with the same curvature (MD: Reverse
    Arrangement Horizontally / Vertically; a rigid Flip would turn its curvature inside out)."""
    q = np.asarray(pattern, dtype=float)[:, :2]
    if centre is None:
        centre = (q.min(axis=0) + q.max(axis=0)) / 2
    x = (q[:, 0] - centre[0] + shift[0]) * (-1.0 if flip else 1.0) * (-1.0 if reverse[0] else 1.0)
    y = (q[:, 1] - centre[1] + shift[1]) * (-1.0 if reverse[1] else 1.0)
    a, s, f, u = (np.array(point[k]) for k in ("axis_a", "axis_s", "axis_f", "up"))
    vol = {"shape": point.get("shape", "cylinder"), "radii": point["radii"], "round": point.get("round", ROUND)}
    shape, rs, rf, rc = offset_section(vol, point["offset"])
    c = a + point["centre"][0] * s + point["centre"][1] * f + (point["height"] + y)[:, None] * u
    phi0 = point["angle"]
    if flat:
        ex, ey, ns, nf = (float(w) for w in section(shape, rs, rf, rc, phi0))
        t = nf * s - ns * f                                # the section's tangent, toward +phi
        return c + ex * s + ey * f + x[:, None] * t
    phi = arc_to_angle(rs, rf, phi0, x, shape, rc)
    ex, ey = section(shape, rs, rf, rc, phi)[:2]
    return c + ex[:, None] * s + ey[:, None] * f


def read_points(geo):
    """{name: attribute dict} of a guide geometry."""
    names = [a.name() for a in geo.pointAttribs()]
    return {pt.attribValue("name"): {k: pt.attribValue(k) for k in names} for pt in geo.points() if pt.attribValue("name")}


# ---- Garment Avatar (SOP asset: output 0 the skin, output 1 the arrangement guide)

def _rows(node, count, fields):
    out = []
    for i in range(1, node.parm(count).eval() + 1):
        out.append({k: (node.parmTuple(p % i).eval() if len(node.parmTuple(p % i)) > 1 else node.parm(p % i).eval())
                    for k, p in fields.items() if node.parmTuple(p % i) is not None})
    return out


VOL_PARMS = {"name": "vname%d", "start": "vstart%d", "end": "vend%d", "ext0": "vext0%d", "ext1": "vext1%d", "centre": "vcentre%d", "radii": "vradii%d",
             "shape": "vshape%d", "round": "vround%d"}
PT_PARMS = {"name": "pname%d", "volume": "pvolume%d", "angle": "pangle%d", "height": "pheight%d", "offset": "poffset%d", "flat": "pflat%d", "flip": "pflip%d"}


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
            if k in row:
                pt.set(row[k] if len(pt) > 1 else (row[k],))


def cook_guide(py):
    """Python SOP of Garment Avatar's output 1."""
    node = py.parent()
    js = joints(py.inputGeometry(0))
    size = node.evalParm("pointsize") if node.parm("pointsize") is not None else 1.0
    py.geometry().merge(guide(js, volumes_of(node), points_of(node), size))


def point_size(node):
    """Arrangement Point Size of a Garment Avatar (1 when it has none): the viewport tools multiply their dots by it."""
    return float(node.evalParm("pointsize")) if node is not None and node.parm("pointsize") is not None else 1.0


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


def add_hand_foot_volumes(node):
    """Button Add Hand and Foot Volumes (MD: Add Bounding Volume for the hands and feet): the volumes Hand_L, Hand_R,
    Foot_L, Foot_R this node lacks, fitted to the skin (the volumes it has stay as they are), with their default
    arrangement points.  -> the names added."""
    js = joints(node.node("skeleton_out").geometry())
    have = volumes_of(node)
    names = {v["name"] for v in have}
    new = [v for v in default_volumes() if v["name"] in HAND_FOOT and v["name"] not in names and _usable(js, v)]
    if not new:
        return []
    skin = np.array(node.node("skin").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    others = [dict(v) for v in have if _usable(js, v)]            # they compete for the skin, their fit is not kept
    fit(js, others + new, skin)
    pts = points_of(node)
    taken = {p["name"] for p in pts}
    with hou.undos.group("Add Hand and Foot Volumes"):
        _set_rows(node, "volumes", VOL_PARMS, have + new)
        _set_rows(node, "points", PT_PARMS, pts + [p for p in default_points(js, new) if p["name"] not in taken])
    return [v["name"] for v in new]


# ---- the avatar's place (the 3D tool's avatar menu: Move Avatar to Ground / Center, Reset Avatar Transform)

def avatar_translate(node):
    return tuple(node.evalParmTuple("avatart")) if node.parmTuple("avatart") is not None else (0.0, 0.0, 0.0)


HOLE_BIG = 0.1   # m: an open border of the skin this wide or wider is closed by a smooth patch (Close Skin Holes)


def cook_hole_group(py):
    """Python SOP of Garment Avatar's Close Skin Holes: edge group skin_holes_big of the skin's open borders (edges of
    one polygon) whose loop is HOLE_BIG wide or wider (a head without the back of the skull), the ones it fills."""
    geo = py.geometry()
    grp = geo.createEdgeGroup("skin_holes_big")
    count = {}
    for pr in geo.prims():
        v = [x.point().number() for x in pr.vertices()]
        for a, b in zip(v, v[1:] + v[:1]):
            k = (min(a, b), max(a, b))
            count[k] = count.get(k, 0) + 1
    border = [k for k, c in count.items() if c == 1]
    if not border:
        return
    parent = {}

    def root(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b in border:
        parent[root(a)] = root(b)
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)
    loops = {}
    for e in border:
        loops.setdefault(root(e[0]), []).append(e)
    for edges in loops.values():
        pts = np.unique(np.array(edges))
        if np.ptp(P[pts], axis=0).max() >= HOLE_BIG:
            grp.add([geo.findEdge(geo.point(int(a)), geo.point(int(b))) for a, b in edges])


def move_avatar(node, to, ground=0.0):
    """Garment Avatar's Avatar Translate set so that its skin stands on `ground` (to="ground": its lowest point at that
    height) or is centred on the world's Y axis (to="center": the middle of its bounding box at x = z = 0).
    -> the new translate."""
    bb = node.node("skin").geometry().boundingBox()
    t = list(avatar_translate(node))
    if to == "ground":
        t[1] += ground - bb.minvec()[1]
    elif to == "center":
        t[0] -= bb.center()[0]
        t[2] -= bb.center()[2]
    else:
        raise ValueError("move the avatar to 'ground' or 'center', not %r" % to)
    with hou.undos.group("Move Avatar to %s" % ("Ground" if to == "ground" else "Center")):
        node.parmTuple("avatart").set(t)
    return tuple(t)


def reset_avatar_transform(node):
    with hou.undos.group("Reset Avatar Transform"):
        node.parmTuple("avatart").set((0.0, 0.0, 0.0))


def _usable(js, v):
    try:
        axis(js, v)
        return True
    except KeyError:
        return False


# ---- Garment Arrange (SOP asset: input 0 the panels in pattern space, input 1 a Garment Avatar's guide)

EPS = 1.0e-3            # m: the step in pattern space that measures the directions of a placed panel at its centre
UP = np.array([0.0, 1.0, 0.0])


def _panel_names(geo):
    """The panel name of every point of `geo` (from the prims' `panel`), '' for points of no panel."""
    of = {}
    for prim in geo.prims():
        name = prim.attribValue("panel")
        for v in prim.vertices():
            of[v.point().number()] = name
    return np.array([of.get(i, "") for i in range(geo.intrinsicValue("pointcount"))])


def axes(normal, up=UP):
    """Rows X, Y, Z of a panel frame whose outer side faces `normal` and whose pattern +y runs along `up` made square
    to it (world +Y, then +Z, when `up` lies along the normal).  X = Y x Z, so X, Y, Z are right-handed."""
    z = np.asarray(normal, dtype=float)
    z = z / np.linalg.norm(z)
    for u in (up, UP, (0.0, 0.0, 1.0)):
        y = np.asarray(u, dtype=float) - z * np.dot(u, z)
        if np.linalg.norm(y) > 1e-3:
            break
    y = y / np.linalg.norm(y)
    return np.array([np.cross(y, z), y, z])


def _base(pattern, P, row, gpts):
    """A panel's points (N, 3) before Direct Positioning and Flip, and its frame (centre, rows X Y Z).  On an
    arrangement point: bent around it (place); without one: as in the 2D window (P, Garment Arrange's input)."""
    if not row["point"]:
        return P.copy(), ((P.min(axis=0) + P.max(axis=0)) / 2, np.eye(3))
    pt, q = gpts[row["point"]], np.asarray(pattern, dtype=float)[:, :2]
    centre = (q.min(axis=0) + q.max(axis=0)) / 2
    args = (pt,) + resolved(row, pt) + (row["shift"],)
    rev = (bool(row.get("revh")), bool(row.get("revv")))
    probe = centre + np.array([(0.0, 0.0), (-EPS, 0.0), (EPS, 0.0), (0.0, -EPS), (0.0, EPS)])
    c, x0, x1, y0, y1 = place(probe, *args, centre=centre, reverse=rev)
    x = (x1 - x0) / np.linalg.norm(x1 - x0)
    z = np.cross(x, y1 - y0)
    z = z / np.linalg.norm(z)
    return place(q, *args, centre=centre, reverse=rev), (c, np.array([x, np.cross(z, x), z]))


def orient(pos, frame, row):
    """Direct Positioning, then Flip Horizontally / Vertically, of a panel at `pos` (N, 3) whose frame is `frame`.
    Direct: the shape moves rigidly so that its frame becomes (dpos, axes(dnormal, dup)).  Flip Horizontally: 180
    degrees about the frame's y axis through its centre; Vertically: about its x axis.  -> (positions, frame)."""
    c, A = frame
    if row.get("direct"):
        D = axes(row["dnormal"], row["dup"])
        dpos = np.asarray(row["dpos"], dtype=float)
        pos = (pos - c) @ (D.T @ A).T + dpos
        c, A = dpos, D
    R = np.eye(3)
    if row.get("fliph"):
        R = R @ (2 * np.outer(A[1], A[1]) - np.eye(3))
    if row.get("flipv"):
        R = R @ (2 * np.outer(A[0], A[0]) - np.eye(3))
    return (pos - c) @ R.T + c, (c, A @ R.T)


def arranged(pattern, P, row, gpts):
    """Positions (N, 3) and frame of a panel (pattern (N, 2 or 3), P its points in Garment Arrange's input) by its
    arrangement row."""
    return orient(*_base(pattern, P, row, gpts), row)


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
    P2d = P.copy()
    names = _panel_names(geo)
    missing = []
    for row in arrangement_rows(node):
        if not row["panel"]:
            continue
        sel = names == row["panel"]
        if not sel.any():
            missing.append("panel '%s'" % row["panel"]); continue
        if row["point"] and row["point"] not in gpts:
            missing.append("point '%s'" % row["point"]); continue
        P[sel] = arranged(pattern[sel], P2d[sel], row, gpts)[0]
    # panels Flattened from avatar lines (garment_pen) with no row: laid back where they were cut from the skin
    import garment_fabric, garment_pen
    rowed = {r["panel"] for r in arrangement_rows(node) if r["panel"]}
    for name, e in (garment_fabric.extra_of_geo(geo).get("panels") or {}).items():
        if e.get("flatmap") and name not in rowed:
            sel = names == name
            if sel.any():
                P[sel] = garment_pen.place_flat(pattern[sel][:, :2], e["flatmap"], e.get("flatshift", (0.0, 0.0)))
    geo.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
    if missing:
        raise hou.NodeWarning("Garment Arrange: not found: " + ", ".join(missing))


ARR_PARMS = {"panel": "panel%d", "point": "point%d", "flip": "flip%d", "flat": "flat%d", "shift": "shift%d", "fliph": "fliph%d",
             "flipv": "flipv%d", "direct": "direct%d", "dpos": "dpos%d", "dnormal": "dnormal%d", "dup": "dup%d", "revh": "revh%d", "revv": "revv%d"}
OFF, ON, FROM_POINT = 0, 1, 2           # a row's Flip Wrap Direction and Flat: its own, or the arrangement point's


def resolved(row, point):
    """(flip, flat) a row lays its panel with on `point` (a dict of the guide's point attributes): the row's own, or
    the point's (From Point)."""
    return tuple(bool(point.get(k, 0)) if row.get(k, FROM_POINT) == FROM_POINT else bool(row[k]) for k in ("flip", "flat"))


def blank_row(panel):
    """The arrangement of a panel that has no row: as in the 2D window."""
    return {"panel": panel, "point": "", "flip": FROM_POINT, "flat": FROM_POINT, "shift": (0.0, 0.0), "fliph": 0, "flipv": 0, "direct": 0,
            "dpos": (0.0, 0.0, 0.0), "dnormal": (0.0, 0.0, 1.0), "dup": (0.0, 1.0, 0.0), "revh": 0, "revv": 0}


def arrangement_rows(node):
    return _rows(node, "arrangements", ARR_PARMS)


def row_of(node, panel):
    """Index (from 1) of the arrangement row of `panel`, None when it has none."""
    return next((k for k, r in enumerate(arrangement_rows(node), 1) if r["panel"] == panel), None)


def panel_row(node, panel):
    """The arrangement row (dict) of `panel`; blank_row when it has none."""
    i = row_of(node, panel)
    return arrangement_rows(node)[i - 1] if i else blank_row(panel)


def _new_row(node, panel):
    """Index of the row of `panel`, added (as in the 2D window) when it has none."""
    i = row_of(node, panel)
    if i is None:
        i = node.parm("arrangements").eval() + 1
        node.parm("arrangements").set(i)
        node.parm("panel%d" % i).set(panel)
    return i


def arrange(node, panel, point, flip=None, flat=None):
    """Put `panel` on arrangement point `point` (the row of that panel, added when it has none).  flip and flat: True /
    False set the row's own; None: as the row has them (a new row: From Point, as the point lays panels).  Direct
    Positioning and Flip Horizontally / Vertically are cleared: the panel lies on the point as the point lays it."""
    i = _new_row(node, panel)
    node.parm("point%d" % i).set(point)
    for name in ("direct", "fliph", "flipv"):
        node.parm("%s%d" % (name, i)).set(0)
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
    """Flip Wrap Direction of `panel`'s row: the other way than it lies now (the row's own value, or its point's), set
    on the row.  -> the new value, None when the panel has no row."""
    i = row_of(node, panel)
    if i is None:
        return None
    row = arrangement_rows(node)[i - 1]
    pt = read_points(node.inputGeometry(1)).get(row["point"], {}) if node.inputGeometry(1) is not None else {}
    value = 1 - int(resolved(row, pt)[0])
    with hou.undos.group("Garment Arrange: flip %s" % panel):
        node.parm("flip%d" % i).set(value)
    return bool(value)


def flip(node, panels, axis):
    """Flip Horizontally (axis "h": 180 degrees about each panel's own y axis) or Vertically ("v": about its x axis);
    twice is no flip.  A panel without a row gets one and turns where it lies.  -> {panel: flipped now}."""
    key = {"h": "fliph%d", "v": "flipv%d"}[axis]
    out = {}
    with hou.undos.group("Garment Arrange: Flip %s" % ("Horizontally" if axis == "h" else "Vertically")):
        for panel in panels:
            i = _new_row(node, panel)
            out[panel] = bool(1 - node.evalParm(key % i))
            node.parm(key % i).set(int(out[panel]))
    return out


def reverse(node, panels, axis):
    """Reverse Arrangement Horizontally (axis "h") / Vertically ("v") of panels on arrangement points: laid the other
    way round along the surface, keeping the curvature (place's reverse); twice is none.  Panels without an
    arrangement point are left out.  -> {panel: reversed now}."""
    key = {"h": "revh%d", "v": "revv%d"}[axis]
    out = {}
    with hou.undos.group("Garment Arrange: Reverse Arrangement %s" % ("Horizontally" if axis == "h" else "Vertically")):
        for panel in panels:
            i = row_of(node, panel)
            if i is None or not node.evalParm("point%d" % i):
                continue
            out[panel] = bool(1 - node.evalParm(key % i))
            node.parm(key % i).set(int(out[panel]))
    return out


# ---- Open / Save Arrangement Point and Bounding Volume (MD: Avatar Editor > Arrangement, .arr / .bv files; here JSON)
def save_points(node, path):
    """The arrangement points of a Garment Avatar as a JSON file."""
    import json
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": "velvet-arrangement-points", "version": 1, "points": [{k: (list(v) if isinstance(v, tuple) else v) for k, v in r.items()} for r in points_of(node)]}, f, indent=1)
    return path


def open_points(node, path, replace=True):
    """Arrangement points from a JSON file (save_points): all of them instead of this avatar's (replace), or added /
    updated by name.  A point on a volume the avatar lacks is kept (it shows once the volume is there).  -> count."""
    import json
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") != "velvet-arrangement-points":
        raise ValueError("%s: not an arrangement point file" % path)
    rows = d["points"] if replace else list({r["name"]: r for r in points_of(node) + d["points"]}.values())
    with hou.undos.group("Garment Avatar: Open Arrangement Points"):
        _set_rows(node, "points", PT_PARMS, rows)
    return len(rows)


def save_volumes(node, path):
    """The bounding volumes of a Garment Avatar as a JSON file."""
    import json
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": "velvet-bounding-volumes", "version": 1, "volumes": [{k: (list(v) if isinstance(v, tuple) else v) for k, v in r.items()} for r in volumes_of(node)]}, f, indent=1)
    return path


def open_volumes(node, path, fit_to_skin=False):
    """Bounding volumes from a JSON file (save_volumes), instead of this avatar's; fit_to_skin: then fitted to this
    avatar's skin (a file from another avatar).  Arrangement points on a volume no longer there stay.  -> count."""
    import json
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") != "velvet-bounding-volumes":
        raise ValueError("%s: not a bounding volume file" % path)
    vols = d["volumes"]
    if fit_to_skin:
        js = joints(node.node("skeleton_out").geometry())
        skin = np.array(node.node("skin").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
        vols = [v for v in vols if _usable(js, v)]
        fit(js, vols, skin)
    with hou.undos.group("Garment Avatar: Open Bounding Volumes"):
        _set_rows(node, "volumes", VOL_PARMS, vols)
    return len(vols)


def reset_volumes(node):
    """Reset Bounding Volumes (MD): the default volumes fitted to the skin instead of this avatar's; the arrangement
    points stay (those on a volume no longer there show again once it is).  -> the volumes."""
    js = joints(node.node("skeleton_out").geometry())
    if not js:
        raise hou.NodeError("Garment Avatar: the FBX has no skeleton with named joints")
    skin = np.array(node.node("skin").geometry().pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
    vols = [v for v in default_volumes() if _usable(js, v)]
    fit(js, vols, skin)
    with hou.undos.group("Garment Avatar: Reset Bounding Volumes"):
        _set_rows(node, "volumes", VOL_PARMS, vols)
    return vols


# ---- Direct Positioning (MD: the selected pattern follows the pointer over the avatar or the garment; click to place)

def surfaces(node, exclude=()):
    """What Direct Positioning puts a panel on, as frozen geometries: the avatar's skin (output 1 of the Garment Avatar
    feeding input 2) and the garment as shown (the first Garment Sim fed by this node, else this node's output)
    without the panels in `exclude`."""
    import garment_tools
    out = []
    for conn in node.inputConnections():
        if conn.inputIndex() == 1 and conn.inputNode().type().name() == "garment_avatar":
            skin = conn.inputNode().geometry(0)
            if skin is not None and skin.intrinsicValue("primitivecount"):
                out.append(skin.freeze())
    sims = garment_tools._sims_of(node)
    shown = sims[0].geometry() if sims else node.geometry()
    if shown is not None and shown.intrinsicValue("primitivecount"):
        g = hou.Geometry()
        g.merge(shown)
        if g.findPrimAttrib("panel"):
            g.deletePrims([p for p in g.prims() if p.attribValue("panel") in exclude])
        if g.intrinsicValue("primitivecount"):
            out.append(g)
    return out


def surface_hit(geos, origin, direction):
    """(point, unit normal toward the ray's origin) where the ray first meets one of `geos`, or None."""
    o, d = hou.Vector3(origin), hou.Vector3(direction)
    best = None
    for g in geos:
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        if g.intersect(o, d, p, n, uvw) >= 0 and n.length() > 0:
            t = (p - o).length()
            if best is None or t < best[0]:
                best = (t, np.array(p, dtype=float), np.array(n, dtype=float))
    if best is None:
        return None
    n = best[2] / np.linalg.norm(best[2])
    return best[1], (-n if np.dot(n, np.array(d, dtype=float)) > 0 else n)


def direct_target(frame, hit, normal, offset, keep=False):
    """(centre, normal, up) of a panel whose frame is `frame` placed on surface point `hit` (outward unit `normal`):
    its centre `offset` off the surface, its outer side along the normal and its y up, or (keep: Shift held) turned
    as it is now."""
    n = np.asarray(normal, dtype=float)
    pos = np.asarray(hit, dtype=float) + offset * n / np.linalg.norm(n)
    A = frame[1] if keep else axes(n)
    return pos, A[2], A[1]


def position_directly(node, panel, pos, normal, up):
    """Store a Direct Positioning of `panel`: its frame goes to (pos, axes(normal, up)).  Flip Horizontally /
    Vertically are cleared (the target is the panel's turn as it ends up).  -> the row index."""
    with hou.undos.group("Garment Arrange: Direct Positioning of %s" % panel):
        i = _new_row(node, panel)
        node.parm("direct%d" % i).set(1)
        node.parmTuple("dpos%d" % i).set(tuple(float(v) for v in pos))
        node.parmTuple("dnormal%d" % i).set(tuple(float(v) for v in normal))
        node.parmTuple("dup%d" % i).set(tuple(float(v) for v in up))
        node.parm("fliph%d" % i).set(0)
        node.parm("flipv%d" % i).set(0)
    return i


def transform_panels(node, panels, R, t, pivot):
    """Move / Rotate Pattern with Gizmo: each of `panels` turns by R (3x3) about `pivot` and moves by t, as it is
    arranged now (its point, flips and Direct Positioning), stored as Direct Positioning of its row (added when it has
    none): the frame (c, rows A) becomes (R (c - pivot) + pivot + t, A R^T).  One undo step.  -> the row indices."""
    R, t, pivot = (np.asarray(v, dtype=float) for v in (R, t, pivot))
    rows = []
    with hou.undos.group("Garment Arrange: Move/Rotate %s" % ", ".join(panels)):
        for panel in panels:
            f = panel_frame(node, panel)
            if f is None:
                continue
            c, A = f
            B = A @ R.T
            rows.append(position_directly(node, panel, R @ (c - pivot) + pivot + t, B[2], B[1]))
    return rows


def _panel_input(node, panel):
    """(pattern (N,3), P (N,3), point numbers) of `panel` in Garment Arrange's input."""
    geo = node.inputGeometry(0)
    sel = np.flatnonzero(_panel_names(geo) == panel)
    pattern = np.array(geo.pointFloatAttribValues("pattern"), dtype=float).reshape(-1, 3)[sel]
    P = np.array(geo.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)[sel]
    return pattern, P, sel


def _usable_row(node, r):
    gpts = read_points(node.inputGeometry(1))
    if r["point"] and r["point"] not in gpts:
        r = dict(r, point="")
    return r, gpts


def panel_frame(node, panel, r=None):
    """(centre, rows X Y Z) of `panel` as arranged by its row (or by `r`)."""
    pattern, P, sel = _panel_input(node, panel)
    if not len(sel):
        return None
    r, gpts = _usable_row(node, panel_row(node, panel) if r is None else r)
    return arranged(pattern, P, r, gpts)[1]


def preview_row(node, panel, r):
    """The prims of `panel` placed by arrangement row `r` (a dict as arrangement_rows gives), as a new hou.Geometry."""
    g = hou.Geometry()
    g.merge(node.inputGeometry(0))
    g.deletePrims([p for p in g.prims() if p.attribValue("panel") != panel])
    pattern, P, sel = _panel_input(node, panel)
    if len(sel):
        r, gpts = _usable_row(node, r)
        allP = np.array(g.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
        allP[_panel_names(g) == panel] = arranged(pattern, P, r, gpts)[0]
        g.setPointFloatAttribValuesFromString("P", allP.astype(np.float32).tobytes(), hou.numericData.Float32)
    return g


# ---- Reset 2D / 3D Arrangement (MD: the selected patterns, or all, as in the 2D window / as before simulation)

def sync(node, panels=None):
    """Garments simulated from this node take the arrangement of `panels` (all with None): garment_shape.reset_panels
    on every Garment Sim it feeds.  -> [(Garment Sim, "solver" / "kept" / None), ...]."""
    import garment_tools, garment_shape
    return [(sim, garment_shape.reset_panels(sim, None if panels is None else list(panels))) for sim in garment_tools._sims_of(node)]


def flip_simulated(node, panels, axis):
    """Garments simulated from this node turn `panels` as they are now, as `flip` turned their arrangement
    (garment_shape.flip_panels).  -> [(Garment Sim, "solver" / "kept" / None), ...]."""
    import garment_tools, garment_shape
    return [(sim, garment_shape.flip_panels(sim, list(panels), axis)) for sim in garment_tools._sims_of(node)]


def position_simulated(node, panel, pos, normal, up):
    """Garments simulated from this node move `panel` as it is now so that its frame lies at (pos, axes(normal, up)),
    as position_directly placed its arrangement (garment_shape.position_panel).  -> [(Garment Sim, "solver" / "kept" /
    None), ...]."""
    import garment_tools, garment_shape
    return [(sim, garment_shape.position_panel(sim, panel, pos, axes(normal, up))) for sim in garment_tools._sims_of(node)]


def reset_3d(node, panels=None):
    """Reset 3D Arrangement: the simulated garment's `panels` (all with None) go back to where this node arranges
    them, in a running solver at once (with zero velocity) or in a stopped garment's kept shape."""
    with hou.undos.group("Garment Arrange: Reset 3D Arrangement"):
        return sync(node, panels)


def reset_2d(node, panels=None):
    """Reset 2D Arrangement: `panels` (all with None) lose their arrangement rows and lie as in the 2D window
    (Garment Arrange's input), and so does the simulated garment (sync).  -> the panels that had a row."""
    with hou.undos.group("Garment Arrange: Reset 2D Arrangement"):
        rows = arrangement_rows(node)
        gone = [r["panel"] for r in rows if panels is None or r["panel"] in panels]
        for k in range(len(rows), 0, -1):
            if rows[k - 1]["panel"] in gone:
                node.parm("arrangements").removeMultiParmInstance(k - 1)
        sync(node, panels)
    return gone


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


# ---- arrangement points and bounding volumes of a Garment Avatar node: add, mirror, delete

def add_point(node, name, volume, angle=0.0, height=0.5, offset=OFFSET, flat=False, flip=False):
    """Add an arrangement point (MD: Add Arrangement Point), or set it when one has this name.  -> its row index."""
    rows = points_of(node)
    row = {"name": name, "volume": volume, "angle": float(angle), "height": float(height), "offset": float(offset), "flat": int(flat), "flip": int(flip)}
    i = next((k for k, r in enumerate(rows, 1) if r["name"] == name), None)
    with hou.undos.group("Garment Avatar: arrangement point %s" % name):
        if i is None:
            i = len(rows) + 1
            node.parm("points").set(i)
        for k, p in PT_PARMS.items():
            node.parm(p % i).set(row[k])
    return i


def mirror_point(node, name):
    """The arrangement point of the other side of `name` (by its side word, _L / _R): made, or updated, as its mirror
    image: the volume of the other side (the same one when its name has no side), angle -phi, the same height,
    offset, Flat and Flip.  -> the partner's name, None when `name` has no side word or the other volume is missing."""
    src = next((r for r in points_of(node) if r["name"] == name), None)
    other = mirror(name) if src is not None else None
    if other is None or other == name:
        return None
    vol = mirror(src["volume"]) or src["volume"]
    if vol not in [v["name"] for v in volumes_of(node)]:
        return None
    add_point(node, other, vol, -src["angle"], src["height"], src["offset"], src["flat"], src["flip"])
    return other


def sync_symmetric_points(node, side="L"):
    """Mirror every arrangement point of one side (`side`: "L" for names with _L / _l / Left / left, "R" for the
    others) onto the other side (mirror_point), as one undo step.  -> [(point, partner), ...]."""
    want = ("L", "l", "Left", "left") if side.upper().startswith("L") else ("R", "r", "Right", "right")
    done = []
    with hou.undos.group("Garment Avatar: sync symmetric points"):
        for r in points_of(node):
            m = _SIDE.search(r["name"])
            if m and m.group(2) in want:
                other = mirror_point(node, r["name"])
                if other:
                    done.append((r["name"], other))
    return done


def delete_volume(node, name):
    """Delete Bounding Volume: the volume `name` and every arrangement point on it, as one undo step.  -> the names
    of the points deleted; ValueError when there is no such volume."""
    vols = volumes_of(node)
    k = next((i for i, v in enumerate(vols) if v["name"] == name), None)
    if k is None:
        raise ValueError("no bounding volume %r" % name)
    pts = points_of(node)
    gone = [p["name"] for p in pts if p["volume"] == name]
    with hou.undos.group("Garment Avatar: Delete Bounding Volume %s" % name):
        for i in range(len(pts), 0, -1):
            if pts[i - 1]["volume"] == name:
                node.parm("points").removeMultiParmInstance(i - 1)
        node.parm("volumes").removeMultiParmInstance(k)
        if node.parm("selvolume") is not None and node.evalParm("selvolume") == name:
            node.parm("selvolume").set("")
    return gone


def delete_selected_volume(node):
    """Garment Avatar's Delete Bounding Volume button: deletes the volume chosen in Volume."""
    name = node.evalParm("selvolume")
    if name:
        delete_volume(node, name)


def menu_volumes(node):
    return [x for v in volumes_of(node) for x in (v["name"], v["name"])]
