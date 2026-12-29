"""Avatar poses, motions, blend shapes, OBJ morphs, avatar caches and accessories, and the garment's recorded
animation (wave 11C; docs/md_comparison.md rows 278, 279, 303, 305, 317 - 319, 324, 343, 345, 347, 833, 837 - 845).

The avatar (Garment Avatar) moves by Houdini's own keys: the Joint Offsets (jt# / jr#; garment_joints) carry poses
and motions, Blend Shapes rows their weights (0 - 100), OBJ Morph and Avatar Cache their files and frames.  skin_anim
(cook_skin_anim) adds the blend shapes, the morph and the cache to the posed skin; accessories (cook_accessories)
are bound to the skin (each point to its nearest skin point's frame) and collide as part of it; anim_hold (a
timeshift) holds the avatar at a frame (Deactivate Timeline) or plays it faster / slower (Time Warp).

Record runs the cloth solver (garment_link.py) on the garment while the avatar moves: the skin at every frame from
Start to End goes to the solver as body_anim (its Warp mesh is moved and refit each solver frame, its velocity the
difference over the frame, so friction carries the cloth), keyed Gravity / Air Damping / Pressure / Shrinkage of
Garment Sim as param_keys and keyed Wind Controllers as wind_keys; the solver writes the cloth of every frame (.rec)
and Record keeps it, resampled at the scene's frames, as a cache layer (an .npz under $HIP/velvet_anim).  anim_play
(cook_play) shows the cache on Garment Sim's outputs in Animation Mode; layers are cut, merged, moved, locked,
deactivated, renamed and deleted, frames (cache keys) deleted (the cloth then goes linearly between the kept ones).

Pose (.pose), motion (.motion), joint map (.iks) files are JSON of this module's own layout; avatar caches are PC2,
MDD or Maya nCache (garment_export's readers)."""
import json
import math
import os
import re
import subprocess
import tempfile
import time

import numpy as np
import hou

import garment_joints as gj

# ==== Avatar IK Joint Mapping (MD: Avatar Editor > IK Mapping): the humanoid bones and the joint names of the usual rigs
BONES = ("hips", "spine", "chest", "upperChest", "neck", "head",
         "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand", "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
         "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes", "rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes")
_LEFT = {"Shoulder": "leftShoulder", "UpperArm": "leftUpperArm", "LowerArm": "leftLowerArm", "Hand": "leftHand",
         "UpperLeg": "leftUpperLeg", "LowerLeg": "leftLowerLeg", "Foot": "leftFoot", "Toes": "leftToes"}
CONVENTIONS = {   # the left side and the middle; the right side by mirror_name
    "mixamo": {"hips": "Hips", "spine": "Spine", "chest": "Spine1", "upperChest": "Spine2", "neck": "Neck", "head": "Head",
               "leftShoulder": "LeftShoulder", "leftUpperArm": "LeftArm", "leftLowerArm": "LeftForeArm", "leftHand": "LeftHand",
               "leftUpperLeg": "LeftUpLeg", "leftLowerLeg": "LeftLeg", "leftFoot": "LeftFoot", "leftToes": "LeftToeBase"},
    "daz": {"hips": "hip", "spine": "abdomenLower", "chest": "chestLower", "upperChest": "chestUpper", "neck": "neckLower", "head": "head",
            "leftShoulder": "lCollar", "leftUpperArm": "lShldrBend", "leftLowerArm": "lForearmBend", "leftHand": "lHand",
            "leftUpperLeg": "lThighBend", "leftLowerLeg": "lShin", "leftFoot": "lFoot", "leftToes": "lToe"},
    "metahuman": {"hips": "pelvis", "spine": "spine_01", "chest": "spine_03", "upperChest": "spine_05", "neck": "neck_01", "head": "head",
                  "leftShoulder": "clavicle_l", "leftUpperArm": "upperarm_l", "leftLowerArm": "lowerarm_l", "leftHand": "hand_l",
                  "leftUpperLeg": "thigh_l", "leftLowerLeg": "calf_l", "leftFoot": "foot_l", "leftToes": "ball_l"},
}
CONVENTION_NAMES = ("vrchat", "mixamo", "daz", "metahuman")


def _bare(name):
    return name.split(":")[-1]                             # mixamorig:LeftArm -> LeftArm


def mirror_name(name):
    """The joint of the other side by name (Upper_arm.L / .R, _l / _r, Left / Right, Daz's l / r prefix), or None."""
    rules = ((r"\.L$", ".R"), (r"\.R$", ".L"), (r"\.l$", ".r"), (r"\.r$", ".l"), (r"_L$", "_R"), (r"_R$", "_L"), (r"_l$", "_r"), (r"_r$", "_l"),
             (r"^L_", "R_"), (r"^R_", "L_"), (r"Left", "Right"), (r"Right", "Left"), (r"left", "right"), (r"right", "left"))
    pre, base = (name.rsplit(":", 1)[0] + ":", _bare(name)) if ":" in name else ("", name)
    for pat, rep in rules:
        if re.search(pat, base):
            return pre + re.sub(pat, rep, base, count=1)
    m = re.match(r"^([lr])([A-Z].*)$", base)               # Daz: lShldrBend / rShldrBend
    if m:
        return pre + {"l": "r", "r": "l"}[m.group(1)] + m.group(2)
    return None


def _mirror_bone(bone):
    return "right" + bone[4:] if bone.startswith("left") else "left" + bone[5:] if bone.startswith("right") else bone


def _vrchat(names):
    import garment_export as gx
    h = gx.humanoid(names)
    return {b: names[h[b]] for b in BONES if b in h}


def _by_convention(names, conv):
    have = {_bare(n).lower(): n for n in names}
    out = {}
    for bone, jn in CONVENTIONS[conv].items():
        for b, j in ((bone, jn), (_mirror_bone(bone), mirror_name(jn) if bone != _mirror_bone(bone) else None)):
            if j is not None and j.lower() in have:
                out[b] = have[j.lower()]
    return out


def auto_map(names, convention=None):
    """(convention, {bone: joint name}): the joints of the humanoid bones by the naming of `convention` (VRChat /
    Unity humanoid, Mixamo, Daz, MetaHuman / UE), the one that names most of them when None."""
    names = list(names)
    tries = [convention] if convention else list(CONVENTION_NAMES)
    best = (tries[0], {})
    for c in tries:
        m = _vrchat(names) if c == "vrchat" else _by_convention(names, c)
        if len(m) > len(best[1]):
            best = (c, m)
    return best


def symmetric(mapping, names):
    """The bones of one side mapped from the other's (by mirror_name) where only one side is mapped."""
    have = set(names)
    out = dict(mapping)
    for bone, j in mapping.items():
        other = _mirror_bone(bone)
        if other != bone and other not in out:
            mj = mirror_name(j)
            if mj in have:
                out[other] = mj
    return out


def save_iks(path, mapping, convention=""):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": "velvet-iks", "version": 1, "convention": convention, "bones": {b: mapping[b] for b in BONES if b in mapping}}, f, indent=1)
    return path


def load_iks(path):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") != "velvet-iks":
        raise ValueError("%s: not a joint map (.iks)" % path)
    return d.get("convention", ""), {b: j for b, j in d["bones"].items() if b in BONES}


def joint_map(avatar):
    """{bone: joint} of Garment Avatar: its IK Mapping (ikmap), else the automatic one."""
    raw = avatar.evalParm("ikmap") if avatar.parm("ikmap") is not None else ""
    if raw:
        return json.loads(raw)
    return auto_map(gj.joint_names(avatar))[1]


def set_joint_map(avatar, mapping):
    with hou.undos.group("Garment Avatar: IK Mapping"):
        avatar.parm("ikmap").set(json.dumps({b: mapping[b] for b in BONES if b in mapping}))


def map_avatar(avatar, convention=None, sym=True):
    """Auto-map the avatar's joints (and the other side by symmetry); stores it.  -> (convention, mapping)."""
    names = gj.joint_names(avatar)
    conv, m = auto_map(names, convention)
    if sym:
        m = symmetric(m, names)
    set_joint_map(avatar, m)
    return conv, m


# ==== FK / IK (MD: Adjust Avatar Pose): world rotations of joints as Joint Offsets
def euler_of(M):
    """Degrees (x, y, z) with garment_joints._rot(...) == M (a row-vector rotation)."""
    M = np.asarray(M, dtype=float)[:3, :3]
    b = -math.asin(max(-1.0, min(1.0, M[0, 2])))
    if abs(math.cos(b)) > 1e-6:
        a = math.atan2(M[1, 2], M[2, 2])
        c = math.atan2(M[0, 1], M[0, 0])
    else:                                                  # gimbal lock: all of x into z
        a = 0.0
        c = math.atan2(-M[1, 0], M[1, 1])
    return np.degrees([a, b, c])


def axis_angle(axis, degrees):
    """Row-vector rotation (3x3) by `degrees` about `axis` (right-handed)."""
    a = np.asarray(axis, dtype=float)
    a = a / max(np.linalg.norm(a), 1e-12)
    t = math.radians(degrees)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)   # column-vector
    return R.T


def rotation_between(u, v):
    """Row-vector rotation taking direction u to v (the shortest)."""
    u, v = np.asarray(u, float) / max(np.linalg.norm(u), 1e-12), np.asarray(v, float) / max(np.linalg.norm(v), 1e-12)
    ax = np.cross(u, v)
    s = np.linalg.norm(ax)
    if s < 1e-9:
        if np.dot(u, v) > 0:
            return np.eye(3)
        ax = np.cross(u, [1.0, 0.0, 0.0] if abs(u[0]) < 0.9 else [0.0, 1.0, 0.0])
        return axis_angle(ax, 180.0)
    return axis_angle(ax, math.degrees(math.atan2(s, np.dot(u, v))))


def _rest(avatar):
    return gj._skeleton(avatar.node("skeleton").geometry(1))


def posed_world(avatar, offs=None):
    """(names, world (J,4,4) row-vector matrices of the posed skeleton (before Avatar Translate), parent)."""
    names, W, parent = _rest(avatar)
    return names, gj.pose(names, W, parent, gj.offsets(avatar) if offs is None else offs), parent


MIRROR = np.diag([-1.0, 1.0, 1.0])                         # the avatar's plane of symmetry: x = 0 (before Avatar Translate)


def _turn(names, W0, parent, offs, joint, G):
    """offs with `joint` turned by the world rotation G (row-vector) about itself."""
    j = names.index(joint)
    inv = np.linalg.inv
    Wp = gj.pose(names, W0, parent, offs)
    L0 = W0[j] @ inv(W0[parent[j]]) if parent[j] >= 0 else W0[j]
    R0 = L0[:3, :3] @ (Wp[parent[j]][:3, :3] if parent[j] >= 0 else np.eye(3))   # the joint's world rotation without its offset
    t, r = offs.get(joint, (np.zeros(3), np.zeros(3)))
    Rcur = gj._rot(r) @ R0
    M = Rcur @ G @ inv(R0)
    out = dict(offs)
    out[joint] = (np.asarray(t, float), euler_of(M))
    return out


def rotate_joint(avatar, joint, G, symmetric=False):
    """Turns `joint` by the world rotation G (3x3 row-vector, or (axis, degrees)) about itself, its children with
    it; symmetric: the joint of the other side by the mirrored rotation.  One undo step.  -> the offsets set."""
    if isinstance(G, tuple):
        G = axis_angle(*G)
    names, W0, parent = _rest(avatar)
    offs = gj.offsets(avatar)
    offs = _turn(names, W0, parent, offs, joint, G)
    todo = [joint]
    if symmetric:
        other = mirror_name(joint)
        if other in names:
            offs = _turn(names, W0, parent, offs, other, MIRROR @ G @ MIRROR)
            todo.append(other)
    with hou.undos.group("Garment Avatar: Adjust Pose (FK) %s" % joint):
        for k in todo:
            gj.set_offset(avatar, k, translate=offs[k][0], rotate=offs[k][1])
    return {k: offs[k] for k in todo}


def _ik_offsets(names, W0, parent, offs, chain, target, pole=None):
    a_, b_, c_ = (names.index(x) for x in chain)
    Wp = gj.pose(names, W0, parent, offs)
    A, B, C = Wp[a_][3, :3], Wp[b_][3, :3], Wp[c_][3, :3]
    T = np.asarray(target, dtype=float)
    l1, l2 = np.linalg.norm(B - A), np.linalg.norm(C - B)
    d = float(np.clip(np.linalg.norm(T - A), abs(l1 - l2) + 1e-6, l1 + l2 - 1e-6))
    u = (T - A) / max(np.linalg.norm(T - A), 1e-12)
    side = (np.asarray(pole, float) - A) if pole is not None else (B - A)   # the knee / elbow keeps its side (or toward the pole)
    v = side - np.dot(side, u) * u
    if np.linalg.norm(v) < 1e-9:
        v = np.cross(u, [0.0, 0.0, 1.0])
    v /= np.linalg.norm(v)
    ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    B2 = A + l1 * (ca * u + math.sqrt(max(0.0, 1 - ca * ca)) * v)
    offs = _turn(names, W0, parent, offs, chain[0], rotation_between(B - A, B2 - A))
    Wp = gj.pose(names, W0, parent, offs)
    B1, C1 = Wp[b_][3, :3], Wp[c_][3, :3]
    return _turn(names, W0, parent, offs, chain[1], rotation_between(C1 - B1, T - B1))


def chain_of(avatar, end):
    """The two joints above `end` (its parent and grandparent): an IK chain upper, lower, end."""
    names, W0, parent = _rest(avatar)
    e = names.index(end)
    b = parent[e]
    a = parent[b] if b >= 0 else -1
    if a < 0:
        raise ValueError("joint %s has no two joints above it" % end)
    return names[a], names[b], end


def solve_ik(avatar, end, target, chain=None, pole=None, symmetric=False):
    """Two-bone IK: the joints above `end` turned so it reaches `target` (world, after Avatar Translate) with the
    elbow / knee on its side (or toward `pole`); symmetric: the other side to the mirrored target.  One undo step.
    -> distance (m) left between the end joint and the target."""
    names, W0, parent = _rest(avatar)
    chain = chain or chain_of(avatar, end)
    move = np.array(avatar.parmTuple("avatart").eval(), dtype=float)
    T = np.asarray(target, dtype=float) - move
    offs = _ik_offsets(names, W0, parent, gj.offsets(avatar), chain, T, None if pole is None else np.asarray(pole, float) - move)
    todo = list(chain[:2])
    if symmetric:
        mc = tuple(mirror_name(x) for x in chain)
        if all(x in names for x in mc):
            offs = _ik_offsets(names, W0, parent, offs, mc, T @ MIRROR, None if pole is None else (np.asarray(pole, float) - move) @ MIRROR)
            todo += list(mc[:2])
    with hou.undos.group("Garment Avatar: Adjust Pose (IK) %s" % end):
        for k in todo:
            gj.set_offset(avatar, k, translate=offs[k][0], rotate=offs[k][1])
    Wp = gj.pose(names, W0, parent, gj.offsets(avatar))
    return float(np.linalg.norm(Wp[names.index(end)][3, :3] - T))


# ==== keys
def _key(parm, frame, value):
    k = hou.Keyframe()
    k.setFrame(float(frame)); k.setValue(float(value)); k.setExpression("linear()")
    parm.setKeyframe(k)


def _row(avatar, name):
    return gj.set_offset(avatar, name)


def key_offsets(avatar, frame, offs):
    """Keys of the Joint Offsets {joint: (t, r)} at `frame` (rows made as needed)."""
    for name, (t, r) in offs.items():
        i = _row(avatar, name)
        for k, c in enumerate("xyz"):
            _key(avatar.parm("jt%d%s" % (i, c)), frame, t[k])
            _key(avatar.parm("jr%d%s" % (i, c)), frame, r[k])


def anim_parms(node):
    """The node's parameters that change over time (keys or time expressions)."""
    return [p for p in node.parms() if p.isTimeDependent()]


def key_range(node):
    """(first, last) frame of the node's keys, or None."""
    fr = [k.frame() for p in node.parms() for k in p.keyframes()]
    return (min(fr), max(fr)) if fr else None


def clear_keys(node, prefixes=("jt", "jr")):
    for p in node.parms():
        if p.keyframes() and any(p.name().startswith(x) for x in prefixes):
            v = p.eval()
            p.deleteAllKeyframes()
            p.set(v)


# ==== poses and motions (MD: Pose / Motion Open & Save, Play Motion)
def save_pose(avatar, path):
    offs = gj.offsets(avatar)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": "velvet-pose", "version": 1, "joints": {n: {"t": [float(x) for x in t], "r": [float(x) for x in r]} for n, (t, r) in offs.items()},
                   "translate": list(avatar.parmTuple("avatart").eval())}, f, indent=1)
    return path


def _read(path, fmt):
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("format") != fmt:
        raise ValueError("%s: not a %s file" % (path, fmt))
    return d


def open_pose(avatar, path, transition=0, start=None):
    """The pose of a .pose file.  transition 0: at once (no keys); else the avatar goes there over `transition`
    frames from `start` (the current frame) by keys, every joint of either pose linearly (MD: the pose changes
    gradually with the simulation)."""
    d = _read(path, "velvet-pose")
    new = {n: (np.array(v["t"], float), np.array(v["r"], float)) for n, v in d["joints"].items()}
    old = gj.offsets(avatar)
    with hou.undos.group("Garment Avatar: Open Pose"):
        if transition <= 0:
            clear_keys(avatar)
            for n in set(old) | set(new):
                t, r = new.get(n, (np.zeros(3), np.zeros(3)))
                gj.set_offset(avatar, n, translate=t, rotate=r)
            return new
        f0 = hou.frame() if start is None else float(start)
        z = (np.zeros(3), np.zeros(3))
        key_offsets(avatar, f0, {n: old.get(n, z) for n in set(old) | set(new)})
        key_offsets(avatar, f0 + transition, {n: new.get(n, z) for n in set(old) | set(new)})
    return new


def save_motion(avatar, path, start=None, end=None, step=1):
    """The Joint Offsets of every frame from start to end (the keys' range) as a .motion file."""
    rng = key_range(avatar)
    start = rng[0] if start is None and rng else (hou.playbar.frameRange()[0] if start is None else start)
    end = rng[1] if end is None and rng else (hou.playbar.frameRange()[1] if end is None else end)
    frames = np.arange(float(start), float(end) + 1e-6, float(step))
    rows = [i for i in range(1, avatar.evalParm("joints") + 1) if avatar.evalParm("jname%d" % i).strip()]
    joints = {}
    for i in rows:
        n = avatar.evalParm("jname%d" % i).strip()
        joints[n] = {"t": [list(avatar.parmTuple("jt%d" % i).evalAtFrame(f)) for f in frames],
                     "r": [list(avatar.parmTuple("jr%d" % i).evalAtFrame(f)) for f in frames]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"format": "velvet-motion", "version": 1, "fps": hou.fps(), "frames": frames.tolist(), "joints": joints,
                   "translate": [list(avatar.parmTuple("avatart").evalAtFrame(f)) for f in frames]}, f)
    return path


def open_motion(avatar, path, start=None, rotation_only=False, move_to_start=False, transition=0):
    """A .motion file as keys of the Joint Offsets from `start` (the current frame), at the file's speed (its fps
    to the scene's).  rotation_only: the joints' translations stay as they are (MD: Rotation only), the hips'
    too; move_to_start: the motion's root translation starts where the avatar stands (MD: Move to Start Position);
    transition: frames from the T-pose (no offsets) into the motion's first frame.  -> (first, last) frame."""
    d = _read(path, "velvet-motion")
    f0 = hou.frame() if start is None else float(start)
    src = np.asarray(d["frames"], dtype=float)
    scale = hou.fps() / float(d.get("fps", hou.fps()))
    at = f0 + transition + (src - src[0]) * scale
    old = gj.offsets(avatar)
    with hou.undos.group("Garment Avatar: Open Motion"):
        clear_keys(avatar)
        z3 = np.zeros(3)
        if transition > 0:
            key_offsets(avatar, f0, {n: (z3, z3) for n in d["joints"]})
        base = {}
        for n, v in d["joints"].items():
            T, R = np.asarray(v["t"], float), np.asarray(v["r"], float)
            if rotation_only:
                T = np.tile(old.get(n, (z3, z3))[0], (len(T), 1))
            elif move_to_start:
                base[n] = T[0].copy()
                T = T - T[0] + old.get(n, (z3, z3))[0]
            i = _row(avatar, n)
            for k, c in enumerate("xyz"):
                pt, pr = avatar.parm("jt%d%s" % (i, c)), avatar.parm("jr%d%s" % (i, c))
                for f, a, b in zip(at, T[:, k], R[:, k]):
                    _key(pt, f, a)
                    _key(pr, f, b)
    return float(at[0] - transition), float(at[-1])


def play_motion(avatar, start=None, end=None, play=True):
    """The playbar over the avatar's keys (or start..end), at its first frame, then playing when there is a UI
    (MD: Play Motion).  -> (start, end)."""
    rng = key_range(avatar) or hou.playbar.frameRange()
    s, e = float(rng[0] if start is None else start), float(rng[1] if end is None else end)
    hou.playbar.setFrameRange(s, e)
    hou.playbar.setPlaybackRange(s, e)
    hou.setFrame(s)
    if play and hou.isUIAvailable():
        hou.playbar.play()
    return s, e


# ==== blend shapes (MD: Blend Shape Avatar, Create Blend Shape), OBJ morph, avatar cache
def _shapes_dir():
    d = hou.text.expandString("$HIP/velvet_blendshapes")
    os.makedirs(d, exist_ok=True)
    return d


def _points_of(src):
    """(N,3) points of an OBJ path, a hou.Geometry, a SOP node, or an array."""
    if isinstance(src, str):
        if src.lower().endswith(".npy"):
            return np.load(src).astype(float)
        import garment_export as gx
        return gx.read_obj(src)["v"].astype(float)
    if isinstance(src, hou.SopNode):
        src = src.geometry()
    if isinstance(src, hou.Geometry):
        return np.frombuffer(src.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    return np.asarray(src, dtype=float).reshape(-1, 3)


def create_blend_shape(avatar, name, base, target, weight=0.0):
    """A blend shape of the avatar from two meshes of the same topology (OBJ paths, geometries, SOPs or arrays):
    target - base per point, kept as $HIP/velvet_blendshapes/<name>.npy, as a Blend Shapes row of `weight`.
    -> its row."""
    B, T = _points_of(base), _points_of(target)
    if B.shape != T.shape:
        raise ValueError("Create Blend Shape: the two meshes differ (%d and %d points); they need the same topology" % (len(B), len(T)))
    n = avatar.node("joints_on").geometry().intrinsicValue("pointcount")
    if len(B) != n:
        raise ValueError("Create Blend Shape: the meshes have %d points, the avatar's skin %d" % (len(B), n))
    path = os.path.join(_shapes_dir(), "%s.npy" % re.sub(r"[^A-Za-z0-9_.-]", "_", name)).replace("\\", "/")
    np.save(path, (T - B).astype(np.float32))
    with hou.undos.group("Garment Avatar: Create Blend Shape"):
        i = avatar.evalParm("blendshapes") + 1
        avatar.parm("blendshapes").set(i)
        avatar.parm("bsname%d" % i).set(name)
        avatar.parm("bsfile%d" % i).set(path)
        avatar.parm("bsweight%d" % i).set(float(weight))
    return i


def blend_shape_row(avatar, name):
    for i in range(1, avatar.evalParm("blendshapes") + 1):
        if avatar.evalParm("bsname%d" % i) == name:
            return i
    raise ValueError("no blend shape %r" % name)


def key_blend_shape(avatar, name, frame, weight):
    _key(avatar.parm("bsweight%d" % blend_shape_row(avatar, name)), frame, weight)


_FILES = {}


def _cached(path, reader):
    """reader(path), kept while the file is unchanged."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    k = (path, reader.__name__)
    hit = _FILES.get(k)
    if hit is None or hit[0] != (st.st_mtime, st.st_size):
        if len(_FILES) > 16:
            _FILES.clear()
        hit = _FILES[k] = ((st.st_mtime, st.st_size), reader(path))
    return hit[1]


def read_cache(path):
    """(times (F,) s from the cache's first frame, points (F,N,3)) of a PC2, MDD or Maya nCache file."""
    import garment_export as gx
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pc2":
        c = gx.read_pc2(path)
        return np.arange(c["frames"]) * max(c["rate"], 1e-9) / hou.fps(), c["P"]
    if ext == ".mdd":
        c = gx.read_mdd(path)
        return c["times"] - c["times"][0], c["P"]
    if ext == ".mc":
        c = gx.read_mc(path)
        t = np.array([r[0] for r in c["frames"]], dtype=float) / gx.TICKS
        return t - t[0], np.stack([r[2] for r in c["frames"]])
    raise ValueError("%s: an avatar cache is .pc2, .mdd or .mc" % path)


def _lerp_frames(times, P, t):
    j = int(np.searchsorted(times, t, side="right"))
    if j <= 0:
        return P[0]
    if j >= len(times):
        return P[-1]
    u = (t - times[j - 1]) / max(times[j] - times[j - 1], 1e-12)
    return P[j - 1] * (1 - u) + P[j] * u


AXES = {"y": np.eye(3), "z": np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])}   # Z up -> Y up (row-vector)


def cook_skin_anim(py):
    """Body of Garment Avatar's skin_anim SOP: the posed skin with the Blend Shapes (weight / 100 x the delta), the
    OBJ Morph (from the pose toward the OBJ's points over Morph Frames from Morph Start) and the Avatar Cache (its
    points at the frame, scaled, Z up turned Y up, after Transition frames from the pose) of this frame."""
    geo, node = py.geometry(), py.parent()
    n = geo.intrinsicValue("pointcount")
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    f = hou.frame()
    warn = []
    changed = False
    for i in range(1, node.evalParm("blendshapes") + 1):
        w = node.evalParm("bsweight%d" % i)
        path = node.evalParm("bsfile%d" % i)
        if abs(w) < 1e-9 or not path:
            continue
        D = _cached(path, np.load)
        if D is None or len(D) != n:
            warn.append("blend shape %s: %s" % (node.evalParm("bsname%d" % i), "no file" if D is None else "%d points, the skin %d" % (len(D), n)))
            continue
        P += D * (w / 100.0)
        changed = True
    mf = node.evalParm("morphfile")
    if mf:
        import garment_export as gx
        T = _cached(mf, lambda p: gx.read_obj(p)["v"].astype(float))
        if T is None or len(T) != n:
            warn.append("OBJ morph: %s" % ("no file" if T is None else "%d points, the skin %d" % (len(T), n)))
        else:
            fr = node.evalParm("morphframes")
            u = 1.0 if fr <= 0 else min(1.0, max(0.0, (f - node.evalParm("morphstart")) / fr))
            if fr <= 0 and f < node.evalParm("morphstart"):
                u = 0.0
            P = P * (1 - u) + T * u
            changed = True
    cf = node.evalParm("cachefile")
    if cf:
        c = _cached(cf, read_cache)
        if c is None or c[1].shape[1] != n:
            warn.append("avatar cache: %s" % ("no file" if c is None else "%d points, the skin %d" % (c[1].shape[1], n)))
        else:
            times, C = c
            M = AXES.get(node.evalParm("cacheaxis"), np.eye(3)) * node.evalParm("cachescale")
            s0 = node.evalParm("cachestart")
            tr = node.evalParm("cachetransition")
            first = C[0] @ M
            shift = np.zeros(3)
            if node.evalParm("cachemove"):                 # Move to Start Position: the cache's first frame where the avatar stands
                shift = P.mean(axis=0) - first.mean(axis=0)
                shift[1] = 0.0
            if f >= s0:
                P = _lerp_frames(times, C, (f - s0) / hou.fps()) @ M + shift
                changed = True
            elif tr > 0 and f >= s0 - tr:
                u = (f - (s0 - tr)) / tr
                P = P * (1 - u) + (first + shift) * u
                changed = True
    if changed:
        geo.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
    if warn:
        raise hou.NodeWarning("; ".join(warn))


# ==== accessories (MD: Register Accessory): meshes bound to the skin, moving and colliding with it
def _frames(P, T):
    """Per point an orthonormal frame (N,3,3) rows tangent, normal, bitangent of a triangle mesh."""
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    vn = np.zeros_like(P)
    for k in range(3):
        np.add.at(vn, T[:, k], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-18)
    nb = np.full(len(P), -1, dtype=np.int64)               # a fixed neighbour of each point
    nb[T[:, 0]] = T[:, 1]
    nb[T[:, 1]] = T[:, 2]
    nb[T[:, 2]] = T[:, 0]
    nb[nb < 0] = np.flatnonzero(nb < 0)
    t = P[nb] - P
    t -= (t * vn).sum(1, keepdims=True) * vn
    bad = np.linalg.norm(t, axis=1) < 1e-12
    t[bad] = np.cross(vn[bad], [0.0, 0.0, 1.0])
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-18)
    return np.stack([t, vn, np.cross(t, vn)], axis=1)


def _tris_of(geo):
    T = []
    for pr in geo.prims():
        v = [x.point().number() for x in pr.vertices()]
        T += [(v[0], v[k], v[k + 1]) for k in range(1, len(v) - 1)]
    return np.array(T, dtype=np.int64).reshape(-1, 3)


_BIND = {}


def bind(rest_P, rest_T, X):
    """(nearest skin point (K,), offset in its frame (K,3)) of points X on the rest skin."""
    F = _frames(rest_P, rest_T)
    near = np.zeros(len(X), dtype=np.int64)
    for s in range(0, len(X), 512):
        d = ((X[s:s + 512, None, :] - rest_P[None, :, :]) ** 2).sum(-1)
        near[s:s + 512] = d.argmin(axis=1)
    off = np.einsum("kij,kj->ki", F[near], X - rest_P[near])
    return near, off


def unbind(P, T, near, off):
    F = _frames(P, T)
    return P[near] + np.einsum("kji,kj->ki", F[near], off)


def cook_accessories(py):
    """Body of Garment Avatar's accessories SOP: input 0 the posed (and animated) skin, input 1 the rest skin (same
    points).  Each Accessories row (on, file) is loaded, bound once to the rest skin (each point to its nearest skin
    point's frame) and carried by the skin of this frame; the output is the accessories alone (prims named
    accessory_<Name>), merged into the skin (the collider) after it."""
    geo, node = py.geometry(), py.parent()
    rows = [i for i in range(1, node.evalParm("accessories") + 1) if node.evalParm("accon%d" % i) and node.evalParm("accfile%d" % i)]
    if not rows:
        geo.clear()
        return
    rest = py.inputs()[1].geometry()
    if rest.intrinsicValue("pointcount") != geo.intrinsicValue("pointcount"):
        raise hou.NodeWarning("accessories: the rest skin and the skin differ")
    RP = np.frombuffer(rest.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    key = (rest.intrinsicValue("pointcount"), rest.intrinsicValue("primitivecount"))
    T = _BIND.get(("tris", key))
    if T is None:
        T = _BIND[("tris", key)] = _tris_of(rest)
    parts = []
    for i in rows:
        path = node.evalParm("accfile%d" % i)
        name = node.evalParm("accname%d" % i) or os.path.splitext(os.path.basename(path))[0]
        try:
            st = os.stat(path)
        except OSError:
            raise hou.NodeWarning("accessory %s: no file %s" % (name, path))
        bk = (path, st.st_mtime, st.st_size, key, float(RP.sum()))
        hit = _BIND.get(bk)
        if hit is None:
            g = hou.Geometry()
            g.loadFromFile(path)
            X = np.frombuffer(g.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
            hit = _BIND[bk] = (g, bind(RP, T, X))
        g, (near, off) = hit
        a = hou.Geometry()
        a.merge(g)
        a.setPointFloatAttribValuesFromString("P", unbind(P, T, near, off).astype(np.float32).tobytes(), hou.numericData.Float32)
        if a.findPrimAttrib("name") is None:
            a.addAttrib(hou.attribType.Prim, "name", "")
        a.setPrimStringAttribValues("name", ["accessory_" + name] * a.intrinsicValue("primitivecount"))
        parts.append(a)
    geo.clear()
    for a in parts:
        geo.merge(a)


def register_accessory(avatar, path, name=None):
    """An Accessories row for a mesh file (OBJ, FBX, bgeo ...) placed on the avatar in its rest pose.  -> row."""
    with hou.undos.group("Garment Avatar: Register Accessory"):
        i = avatar.evalParm("accessories") + 1
        avatar.parm("accessories").set(i)
        avatar.parm("accname%d" % i).set(name or os.path.splitext(os.path.basename(path))[0])
        avatar.parm("accfile%d" % i).set(path)
        avatar.parm("accon%d" % i).set(1)
    return i


# ==== Time Warp and Deactivate Timeline of the scene (avatar and garment)
def set_time_warp(sim, warp, start=None):
    """Plays the avatar and the garment's cache `warp` times as fast from `start` (MD: Scene Time Warp)."""
    av = _avatar(sim)
    with hou.undos.group("Time Warp"):
        for n in (sim, av):
            if n is not None:
                n.parm("animwarp").set(float(warp))
                if start is not None:
                    n.parm("animwarpstart").set(float(start))


def deactivate_timeline(sim, on=True, frame=None):
    """Holds the avatar at `frame` (the current one) and shows the garment as simulated, not its cache (MD:
    Deactivate Timeline)."""
    av = _avatar(sim)
    with hou.undos.group("Deactivate Timeline"):
        for n in (sim, av):
            if n is not None:
                n.parm("animhold").set(int(bool(on)))
                n.parm("animholdframe").set(hou.frame() if frame is None else float(frame))


def warped_frame(node, f):
    if node.evalParm("animhold"):
        return node.evalParm("animholdframe")
    s = node.evalParm("animwarpstart")
    return s + (f - s) * node.evalParm("animwarp")


def _avatar(sim):
    import garment_shape as gs
    return gs.avatar_of(sim) if sim is not None else None


# ==== the garment's animation: cache layers (MD: Animation mode, Record, Cache Keyframe & Layer Editing)
def _layers(sim):
    raw = sim.evalParm("animlayers")
    return json.loads(raw) if raw else []


def _set_layers(sim, layers, label):
    with hou.undos.group("Garment Sim: %s" % label):
        sim.parm("animlayers").set(json.dumps(layers))


def layers(sim):
    """[{"name", "file", "start", "end", "active", "locked", "keys"}] from the bottom layer to the top."""
    return _layers(sim)


def _anim_dir(sim):
    d = hou.text.expandString("$HIP/velvet_anim/%s" % sim.name())
    os.makedirs(d, exist_ok=True)
    return d


def _load(layer):
    with np.load(layer["file"]) as f:
        return f["frames"].astype(float), f["P"].astype(np.float32)


def _save(sim, name, frames, P):
    path = os.path.join(_anim_dir(sim), "%s_%d.npz" % (re.sub(r"[^A-Za-z0-9_-]", "_", name), int(time.time() * 1000) % 10 ** 9)).replace("\\", "/")
    np.savez(path, frames=np.asarray(frames, dtype=np.float64), P=np.asarray(P, dtype=np.float32))
    return path


def add_layer(sim, name, frames, P, label="Add Animation Layer"):
    frames = np.asarray(frames, dtype=float)
    L = _layers(sim)
    names = {l["name"] for l in L}
    base, k = name, 2
    while name in names:
        name, k = "%s_%d" % (base, k), k + 1
    L.append({"name": name, "file": _save(sim, name, frames, P), "start": float(frames[0]), "end": float(frames[-1]),
              "active": True, "locked": False, "keys": len(frames)})
    _set_layers(sim, L, label)
    return name


def _find(L, name):
    for i, l in enumerate(L):
        if l["name"] == name:
            return i
    raise ValueError("no animation layer %r" % name)


def _editable(L, name):
    i = _find(L, name)
    if L[i]["locked"]:
        raise ValueError("animation layer %s is locked" % name)
    return i


def cut_layer(sim, name, frame):
    """Splits a layer at `frame` into <name> (to frame) and <name>_cut (from frame).  -> the new layer's name."""
    L = _layers(sim)
    i = _editable(L, name)
    fr, P = _load(L[i])
    if not fr[0] < frame < fr[-1]:
        raise ValueError("Cut: frame %g is not inside layer %s (%g - %g)" % (frame, name, fr[0], fr[-1]))
    Pm = sample(fr, P, frame)
    a = np.r_[fr[fr < frame], frame]
    b = np.r_[frame, fr[fr > frame]]
    PA = np.concatenate([P[fr < frame], Pm[None]])
    PB = np.concatenate([Pm[None], P[fr > frame]])
    L[i] = dict(L[i], file=_save(sim, name, a, PA), end=float(a[-1]), keys=len(a))
    new = dict(L[i], name=name + "_cut", file=_save(sim, name + "_cut", b, PB), start=float(b[0]), end=float(b[-1]), keys=len(b))
    L.insert(i + 1, new)
    _set_layers(sim, L, "Cut Animation Layer")
    return new["name"]


def merge_layers(sim, a, b, blend=0.0):
    """Layer b joined into layer a: their frames together, where they overlap a cross-fade from a to b over the
    overlap (or `blend` frames at its start); b goes.  -> a."""
    L = _layers(sim)
    ia, ib = _editable(L, a), _editable(L, b)
    fa, PA = _load(L[ia])
    fb, PB = _load(L[ib])
    frames = np.union1d(fa, fb)
    lo, hi = max(fa[0], fb[0]), min(fa[-1], fb[-1])
    if blend > 0 and hi >= lo:
        hi = min(hi, lo + blend)
    out = []
    for f in frames:
        ina, inb = fa[0] <= f <= fa[-1], fb[0] <= f <= fb[-1]
        if ina and inb:
            u = 1.0 if f > hi else (0.0 if hi <= lo else (f - lo) / (hi - lo))
            out.append(sample(fa, PA, f) * (1 - u) + sample(fb, PB, f) * u)
        else:
            out.append(sample(fa, PA, f) if ina else sample(fb, PB, f))
    L[ia] = dict(L[ia], file=_save(sim, a, frames, np.stack(out)), start=float(frames[0]), end=float(frames[-1]), keys=len(frames))
    del L[ib]
    _set_layers(sim, L, "Merge Animation Layers")
    return a


def move_layer(sim, name, offset):
    """The layer `offset` frames later (earlier if negative)."""
    L = _layers(sim)
    i = _editable(L, name)
    fr, P = _load(L[i])
    fr = fr + offset
    L[i] = dict(L[i], file=_save(sim, name, fr, P), start=float(fr[0]), end=float(fr[-1]))
    _set_layers(sim, L, "Move Animation Layer")


def set_layer(sim, name, **values):
    """active / locked / name (rename) of a layer."""
    L = _layers(sim)
    i = _find(L, name)
    if "name" in values and values["name"] != name and values["name"] in {l["name"] for l in L}:
        raise ValueError("an animation layer %r exists" % values["name"])
    L[i] = dict(L[i], **{k: v for k, v in values.items() if k in ("active", "locked", "name")})
    _set_layers(sim, L, "Animation Layer")


def delete_layer(sim, name):
    L = _layers(sim)
    del L[_editable(L, name)]
    _set_layers(sim, L, "Delete Animation Layer")


def delete_keys(sim, name, frames):
    """Deletes the cache keys (recorded frames) of a layer at `frames` (not its first or last): the cloth then goes
    linearly between the keys left (MD: delete keyframe, linear interpolation of the vertex positions).  -> keys left."""
    L = _layers(sim)
    i = _editable(L, name)
    fr, P = _load(L[i])
    drop = np.isin(np.round(fr, 6), np.round(np.asarray(frames, dtype=float), 6))
    drop[0] = drop[-1] = False
    L[i] = dict(L[i], file=_save(sim, name, fr[~drop], P[~drop]), keys=int((~drop).sum()))
    _set_layers(sim, L, "Delete Animation Keys")
    return int((~drop).sum())


def delete_animation(sim):
    """Every layer goes (their files too) and Animation Mode ends (MD: Delete Animation)."""
    for l in _layers(sim):
        try:
            os.remove(l["file"])
        except OSError:
            pass
    with hou.undos.group("Garment Sim: Delete Animation"):
        sim.parm("animlayers").set("")
        sim.parm("animmode").set(0)


def sample(frames, P, f):
    return _lerp_frames(frames, P, f)


def cache_at(sim, f):
    """The cloth (N,3) of the cache at timeline frame f (Time Warp applied), the topmost active layer that covers
    it; None outside every layer."""
    g = warped_frame(sim, f)
    for l in reversed(_layers(sim)):
        if l.get("active", True) and l["start"] - 1e-6 <= g <= l["end"] + 1e-6:
            fr, P = _cached(l["file"], lambda p: _load({"file": p}))
            return sample(fr, P, g)
    return None


def cook_play(py):
    """Body of Garment Sim's anim_play SOP: in Animation Mode (and the timeline not deactivated) the cloth of the
    cache at this frame; else the simulated garment as it is."""
    geo, node = py.geometry(), py.parent()
    if not node.evalParm("animmode") or node.evalParm("animhold") or not node.evalParm("animlayers"):
        return
    P = cache_at(node, hou.frame())
    if P is None:
        return
    if len(P) != geo.intrinsicValue("pointcount"):
        raise hou.NodeWarning("animation cache: %d points, the garment %d (record again)" % (len(P), geo.intrinsicValue("pointcount")))
    geo.setPointFloatAttribValuesFromString("P", np.asarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)


def play_animation(sim, play=True):
    """The playbar over the cache layers' frames, at the first; playing when there is a UI (MD: Play Animation)."""
    L = [l for l in _layers(sim) if l.get("active", True)]
    if not L:
        raise ValueError("no recorded animation")
    s, e = min(l["start"] for l in L), max(l["end"] for l in L)
    w = sim.evalParm("animwarp")
    ws = sim.evalParm("animwarpstart")
    s, e = ws + (s - ws) / max(w, 1e-9), ws + (e - ws) / max(w, 1e-9)
    with hou.undos.disabler():
        sim.parm("animmode").set(1)
    hou.playbar.setFrameRange(s, e)
    hou.playbar.setPlaybackRange(s, e)
    hou.setFrame(s)
    if play and hou.isUIAvailable():
        hou.playbar.play()
    return s, e


# ==== keyed simulation parameters (MD: Keyframe Animation of the simulation properties) and Record
PARAM_PARMS = {"gravity": "gravity", "pressure": "animpressure", "shrinkweft": "animshrinkweft", "shrinkwarp": "animshrinkwarp", "airdamping": "airdamping"}


def param_keys(sim, frames, f0):
    """(times (F,), rows (F, 5), mask (5,)) of garment_link.PARAMS keyed on Garment Sim, sampled at `frames` with
    time 0 at f0; gravity as a multiple of its value at f0, pressure and shrinkage as Garment Sim's multipliers,
    air damping as itself.  None when none is keyed."""
    import garment_link as gl
    mask = np.array([int(bool(sim.parm(PARAM_PARMS[k]).keyframes()) or sim.parm(PARAM_PARMS[k]).isTimeDependent()) for k in gl.PARAMS], dtype=np.int32)
    if not mask.any():
        return None
    g0 = sim.parm("gravity").evalAtFrame(f0)
    rows = []
    for f in frames:
        r = []
        for k in gl.PARAMS:
            v = sim.parm(PARAM_PARMS[k]).evalAtFrame(f)
            r.append(v / g0 if k == "gravity" and abs(g0) > 1e-12 else v)
        rows.append(r)
    if abs(g0) <= 1e-12:
        mask[gl.PARAMS.index("gravity")] = 0
    return (np.asarray(frames, dtype=float) - f0) / hou.fps(), np.asarray(rows, dtype=np.float64), mask


def wind_keys(sim, frames, f0):
    """The Wind Controllers sampled at `frames`, time 0 at f0 (garment_wind's rows), or None without keys."""
    import garment_wind as gw
    if sim.parm("winds") is None or not gw.keyed(sim):
        return None
    which = gw._blowing(sim)
    return ((np.asarray(frames, dtype=float) - f0) / hou.fps()).astype(np.float32), np.stack([gw._at_frame(sim, float(f), which) for f in frames]).astype(np.float32)


def body_frames(sim, frames):
    """The body (Garment Sim's body_triangles) at each frame: (points (F,M,3), its triangles)."""
    import garment_shape as gs
    node = sim.node("body_triangles")
    out, tris = [], None
    for f in frames:
        g = node.geometryAtFrame(float(f))
        P, T = gs._triangles(g, "body")
        if tris is None:
            tris = T
        elif len(P) != len(out[0]):
            raise ValueError("Record: the avatar has %d points at frame %g, %d at the first frame" % (len(P), f, len(out[0])))
        out.append(P)
    return np.stack(out).astype(np.float32), tris


def record_model(sim, start, end, settle=1.0, P0=None):
    """The solver's model (garment_shape._gather) of Record: the garment at `start` (P0 when given: the cloth
    to start from), the avatar at every frame start..end (body_anim), keyed parameters and wind, to end at
    (end - start) / fps + settle s."""
    import garment_shape as gs
    av = _avatar(sim)
    saved = [(n, n.evalParm("animhold"), n.evalParm("animwarp")) for n in (sim, av) if n is not None and n.parm("animhold") is not None]
    try:
        with hou.undos.disabler():
            for n, _, _ in saved:                          # the avatar's own motion (no hold, no warp) is simulated
                n.parm("animhold").set(0); n.parm("animwarp").set(1.0)
        frames = np.arange(float(start), float(end) + 1e-6, 1.0)
        B, _ = body_frames(sim, frames)
        info = gs._gather(sim.node("start_from_last").geometryAtFrame(float(start)), sim.node("body_triangles").geometryAtFrame(float(start)), sim)
    finally:
        with hou.undos.disabler():
            for n, h, w in saved:
                n.parm("animhold").set(h); n.parm("animwarp").set(w)
    if P0 is not None:
        if len(P0) != len(info["P"]):
            raise ValueError("Record: start cloth has %d points, the garment %d" % (len(P0), len(info["P"])))
        info["P"] = np.asarray(P0, dtype=np.float32)
    fps = hou.fps()
    info["bodyP"] = B[0]
    info["body_anim"] = B
    info["body_anim_times"] = ((frames - frames[0]) / fps).astype(np.float64)
    info["anim_stop"] = float((end - start) / fps + settle)
    info["record"] = 1
    pk = param_keys(sim, frames, start)
    if pk is not None:
        info["param_times"], info["param_keys"], info["param_mask"] = pk
    wk = wind_keys(sim, frames, start)
    if wk is not None and "wind" in info:
        info["wind_times"], info["wind_keys"] = wk
    info["frames"] = frames
    return info


def run_solver(info, idle=600, timeout=1800, extra=()):
    """The solver process on a model until it ends (Record's end, at rest, or `timeout` s).  -> (prefix, its output)."""
    import garment_shape as gs
    import garment_link as gl
    prefix = os.path.join(tempfile.mkdtemp(prefix="velvet_rec_"), "s").replace("\\", "/")
    gs.write_model(prefix + "_0.npz", info)
    ctl, tgt, sew = gl.control(prefix, create=True)
    swp = gl.props_file(prefix, create=True)
    zms = gl.zmass_file(prefix, create=True)
    gl.write_sew(sew, info["pairs"], 0, info.get("seam_props"), swp, info.get("zmass"), zms)
    cst = gl.cst_file(prefix, create=True)
    if info.get("cst") is not None:
        c = info["cst"]
        gl.write_cst(cst, 0, c["pin_idx"], c["pin_pos"], c["tacks"])
    gl.write_generation(ctl, 0)
    ctl.flush(); sew.flush(); swp.flush(); cst.flush()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    cmd = [gs.python_exe(), gl.__file__, prefix, "--until-rest", "--idle", str(idle)] + list(extra)
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return prefix, r.stdout + r.stderr


def read_record(prefix, n, gen=0):
    """(times (K,) s, cloth (K,N,3)) the solver recorded."""
    t = np.fromfile("%s_%d.rect" % (prefix, gen), dtype=np.float32).astype(float)
    P = np.fromfile("%s_%d.rec" % (prefix, gen), dtype=np.float32)
    k = min(len(t), len(P) // (n * 3))
    return t[:k], P[:k * n * 3].reshape(k, n, 3)


def record(sim, start=None, end=None, settle=None, name=None, P0=None, idle=600, timeout=1800):
    """Record (MD: Animation > Record): simulates the garment while the avatar moves from `start` to `end` (Garment
    Sim's Record Start / End; the playbar's range when 0 / 0) and `settle` s more, and keeps the cloth of every
    frame of the scene, start to end and the settling, as a new cache layer.  Animation Mode on.
    -> {"layer", "frames", "P" (F,N,3), "times", "rec" (solver frames), "out" (the solver's output), "info"}."""
    rs, re_ = sim.evalParm("animstart"), sim.evalParm("animend")
    pb = hou.playbar.frameRange()
    start = float(start if start is not None else (rs if re_ > rs else pb[0]))
    end = float(end if end is not None else (re_ if re_ > rs else pb[1]))
    settle = float(sim.evalParm("animsettle") if settle is None else settle)
    info = record_model(sim, start, end, settle, P0)
    prefix, out = run_solver(info, idle=idle, timeout=timeout)
    t, R = read_record(prefix, len(info["P"]))
    if len(t) < 2:
        raise RuntimeError("Record: the solver recorded nothing:\n" + out[-2000:])
    fps = hou.fps()
    frames = np.arange(start, start + t[-1] * fps + 1e-6, 1.0)
    P = np.stack([_lerp_frames(t, R, (f - start) / fps) for f in frames]).astype(np.float32)
    layer = add_layer(sim, name or "record", frames, P, "Record")
    with hou.undos.disabler():
        sim.parm("animmode").set(1)
    return {"layer": layer, "frames": frames, "P": P, "times": t, "rec": R, "out": out, "info": info, "prefix": prefix}


# ==== USD Garment Simulation Data (MD: Export USD with simulation data): the pattern rest, seams and fabrics
def simulation_data(sim):
    """{"P", "faces", "rest2d" (N,2 the pattern), "panels", "seams" (K,2 point pairs), "fabrics" [{name, values}],
    "point_fabric"} of Garment Sim's garment as the solver gets it."""
    import garment_shape as gs
    info = gs._gather(sim.node("start_from_last").geometry(), sim.node("body_triangles").geometry(), sim)
    out = sim.node("from_solver").geometry()
    P = np.frombuffer(out.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3) if out.intrinsicValue("pointcount") == len(info["P"]) else info["P"]
    return {"P": np.asarray(P, dtype=np.float32), "faces": info["tris"].astype(np.int32), "rest2d": info["uv"].astype(np.float32),
            "panels": [str(x) for x in info["patch"]], "seams": info["pairs"].astype(np.int32), "fabrics": info["fabrics"],
            "point_fabric": info["point_fabric"].astype(np.int32), "thickness": info["thickness"].astype(np.float32)}


def write_usd_simdata(path, sim, info_meta=None):
    """A USD stage with the garment's mesh at /garment/simulation: points, triangles, primvars rest2d (the pattern
    position, uniform per vertex), panel (string per point), fabric (int per point), thickness, and the seams as
    the int2 array attribute velvet:seamPairs, the fabrics' values as velvet:fabric:<name>:<key> attributes and the
    3D Garment Information as customData.  -> path."""
    from pxr import Usd, UsdGeom, Sdf, Vt, Gf
    d = simulation_data(sim)
    stage = Usd.Stage.CreateNew(path)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    root = UsdGeom.Xform.Define(stage, "/garment")
    stage.SetDefaultPrim(root.GetPrim())
    m = UsdGeom.Mesh.Define(stage, "/garment/simulation")
    m.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(d["P"]))
    m.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(d["faces"])))
    m.CreateFaceVertexIndicesAttr(Vt.IntArray(d["faces"].reshape(-1).tolist()))
    pv = UsdGeom.PrimvarsAPI(m)
    pv.CreatePrimvar("rest2d", Sdf.ValueTypeNames.Float2Array, UsdGeom.Tokens.vertex).Set(Vt.Vec2fArray.FromNumpy(d["rest2d"]))
    pv.CreatePrimvar("panel", Sdf.ValueTypeNames.StringArray, UsdGeom.Tokens.vertex).Set(Vt.StringArray(d["panels"]))
    pv.CreatePrimvar("fabric", Sdf.ValueTypeNames.IntArray, UsdGeom.Tokens.vertex).Set(Vt.IntArray(d["point_fabric"].tolist()))
    pv.CreatePrimvar("thickness", Sdf.ValueTypeNames.FloatArray, UsdGeom.Tokens.vertex).Set(Vt.FloatArray(d["thickness"].tolist()))
    prim = m.GetPrim()
    prim.CreateAttribute("velvet:seamPairs", Sdf.ValueTypeNames.Int2Array).Set(Vt.Vec2iArray([Gf.Vec2i(int(a), int(b)) for a, b in d["seams"]]))
    prim.CreateAttribute("velvet:fabricNames", Sdf.ValueTypeNames.StringArray).Set(Vt.StringArray([f["name"] for f in d["fabrics"]]))
    for k, f in enumerate(d["fabrics"]):
        for key, v in f.items():
            if key != "name":
                prim.CreateAttribute("velvet:fabric%d:%s" % (k, key), Sdf.ValueTypeNames.Float).Set(float(v))
    if info_meta:
        root.GetPrim().SetCustomDataByKey("velvet:garmentInfo", {str(k): str(v) for k, v in info_meta.items()})
    stage.GetRootLayer().Save()
    return path


def read_usd_simdata(path):
    from pxr import Usd, UsdGeom
    stage = Usd.Stage.Open(path)
    prim = stage.GetPrimAtPath("/garment/simulation")
    m = UsdGeom.Mesh(prim)
    pv = UsdGeom.PrimvarsAPI(m)
    names = list(prim.GetAttribute("velvet:fabricNames").Get())
    fab = [{"name": n} for n in names]
    for a in prim.GetAttributes():
        mm = re.match(r"velvet:fabric(\d+):(\w+)$", a.GetName())
        if mm:
            fab[int(mm.group(1))][mm.group(2)] = a.Get()
    return {"P": np.array(m.GetPointsAttr().Get(), dtype=np.float32), "faces": np.array(m.GetFaceVertexIndicesAttr().Get(), dtype=np.int32).reshape(-1, 3),
            "rest2d": np.array(pv.GetPrimvar("rest2d").Get(), dtype=np.float32), "panels": list(pv.GetPrimvar("panel").Get()),
            "seams": np.array(prim.GetAttribute("velvet:seamPairs").Get(), dtype=np.int32).reshape(-1, 2), "fabrics": fab,
            "info": dict(stage.GetPrimAtPath("/garment").GetCustomDataByKey("velvet:garmentInfo") or {})}


# ==== the parameter buttons of Garment Avatar and Garment Sim
def joint_of(avatar, name):
    """A joint by its name or by its humanoid bone of the IK Mapping (leftHand -> Hand.L)."""
    if name in BONES:
        m = joint_map(avatar)
        if name not in m:
            raise ValueError("bone %s is not mapped to a joint (IK Mapping)" % name)
        return m[name]
    return name


def _need(node, parm, what):
    v = node.evalParm(parm)
    if isinstance(v, str):
        v = v.strip()
    if not v:
        raise hou.Error("%s: set %s first" % (what, node.parm(parm).description()))
    return v


def ui_auto_map(avatar):
    conv = avatar.evalParm("ikconv")
    return map_avatar(avatar, None if conv == "auto" else conv, bool(avatar.evalParm("iksym")))


def ui_save_iks(avatar):
    m = joint_map(avatar)
    save_iks(_need(avatar, "ikfile", "Save Joint Map"), m, avatar.evalParm("ikconv"))


def ui_open_iks(avatar):
    conv, m = load_iks(_need(avatar, "ikfile", "Open Joint Map"))
    set_joint_map(avatar, m)
    if conv in CONVENTION_NAMES:
        avatar.parm("ikconv").set(conv)


def ui_fk(avatar):
    axis = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[avatar.evalParm("fkaxis")]
    rotate_joint(avatar, joint_of(avatar, _need(avatar, "fkjoint", "Rotate Joint")), (axis, avatar.evalParm("fkangle")), bool(avatar.evalParm("fksym")))


def ui_ik(avatar):
    return solve_ik(avatar, joint_of(avatar, _need(avatar, "ikend", "Move Joint (IK)")), avatar.parmTuple("iktarget").eval(), symmetric=bool(avatar.evalParm("fksym")))


def ui_key_pose(avatar):
    key_offsets(avatar, hou.frame(), gj.offsets(avatar))


def ui_save_pose(avatar):
    save_pose(avatar, _need(avatar, "posefile", "Save Pose"))


def ui_open_pose(avatar):
    open_pose(avatar, _need(avatar, "posefile", "Open Pose"), avatar.evalParm("posetransition"))


def ui_save_motion(avatar):
    save_motion(avatar, _need(avatar, "motionfile", "Save Motion"))


def ui_open_motion(avatar):
    open_motion(avatar, _need(avatar, "motionfile", "Open Motion"), rotation_only=bool(avatar.evalParm("motionrotonly")),
                move_to_start=bool(avatar.evalParm("motionmovestart")), transition=avatar.evalParm("motiontransition"))


def ui_play_motion(avatar):
    play_motion(avatar)


def ui_create_blend_shape(avatar):
    create_blend_shape(avatar, _need(avatar, "bsnew", "Create Blend Shape"), _need(avatar, "bsbase", "Create Blend Shape"),
                       _need(avatar, "bstarget", "Create Blend Shape"))


def ui_key_blend_shapes(avatar):
    for i in range(1, avatar.evalParm("blendshapes") + 1):
        _key(avatar.parm("bsweight%d" % i), hou.frame(), avatar.evalParm("bsweight%d" % i))


def ui_register_accessory(avatar):
    register_accessory(avatar, _need(avatar, "accnew", "Register Accessory"))


def ui_warp(node):
    """Time Warp / Deactivate Timeline set on Garment Sim go to its avatar too (and back)."""
    import garment_shape as gs
    other = gs.avatar_of(node) if node.parm("animlayers") is not None else None
    if other is None or other.parm("animwarp") is None:
        return
    with hou.undos.disabler():
        for p in ("animwarp", "animwarpstart", "animhold", "animholdframe"):
            other.parm(p).set(node.evalParm(p))


def ui_record(sim):
    return record(sim, name=sim.evalParm("animlayer") or "record")


def ui_play(sim):
    play_animation(sim)


def ui_delete_animation(sim):
    delete_animation(sim)


def ui_layer(sim, op):
    name = _need(sim, "animlayer", "Animation Layer")
    if op == "cut":
        return cut_layer(sim, name, hou.frame())
    if op == "merge":
        return merge_layers(sim, name, _need(sim, "animlayer2", "Merge"), sim.evalParm("animblend"))
    if op == "move":
        return move_layer(sim, name, sim.evalParm("animoffset"))
    if op == "lock":
        L = _layers(sim)
        return set_layer(sim, name, locked=not L[_find(L, name)]["locked"])
    if op == "active":
        L = _layers(sim)
        return set_layer(sim, name, active=not L[_find(L, name)].get("active", True))
    if op == "delete":
        return delete_layer(sim, name)
    if op == "delkey":
        return delete_keys(sim, name, [hou.frame()])
    raise ValueError(op)


def menu_layers(sim):
    out = []
    for l in _layers(sim):
        flags = ("" if l.get("active", True) else " (off)") + (" (locked)" if l["locked"] else "")
        out += [l["name"], "%s  %g - %g%s" % (l["name"], l["start"], l["end"], flags)]
    return out
