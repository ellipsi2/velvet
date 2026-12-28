"""Adjust Avatar Joints of Garment Avatar (ladder stage 4, wave 4B; docs/md_comparison.md rows 259, 260).

The avatar's KineFX skeleton (kinefx::fbxcharacterimport's rest skeleton) gets numeric offsets per joint (Garment
Avatar's multiparm Joint Offsets: Joint, Translate in the parent joint's frame (m), Rotate about the joint's own axes
(degrees, X then Y then Z)); cook_pose turns the joints and carries their children (forward kinematics over the
skeleton's parent links), and bonedeform deforms the skin by it (its boneCapture: the FBX's own weights).  The
guide (bounding volumes, arrangement points) follows the posed skeleton; Garment Sim's pins and tacks on the avatar
(garment_pin) follow the skin.  Show Joints draws the joints as spheres of Joint Size (output 3); joint_names /
find_joints look joints up by name."""
import fnmatch

import numpy as np
import hou


def _skeleton(geo):
    """(names, world 4x4 (J,4,4) row-vector matrices, parent index (J,) -1 for roots) of a KineFX skeleton."""
    names = list(geo.pointStringAttribValues("name"))
    P = np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3).astype(float)
    if geo.findPointAttrib("transform") is not None:
        R = np.array(geo.pointFloatAttribValues("transform"), dtype=float).reshape(-1, 3, 3)
    else:
        R = np.tile(np.eye(3), (len(P), 1, 1))
    W = np.tile(np.eye(4), (len(P), 1, 1))
    W[:, :3, :3] = R
    W[:, 3, :3] = P
    parent = np.full(len(P), -1, dtype=np.int64)
    for pr in geo.prims():
        v = [x.point().number() for x in pr.vertices()]
        for a, b in zip(v, v[1:]):
            parent[b] = a
    return names, W, parent


def _rot(deg):
    """Row-vector rotation (3x3) of Euler angles in degrees, X then Y then Z."""
    out = np.eye(3)
    for k, a in enumerate(np.radians(np.asarray(deg, dtype=float))):
        c, s = np.cos(a), np.sin(a)
        if k == 0:
            m = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
        elif k == 1:
            m = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
        else:
            m = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
        out = out @ m
    return out


def offsets(node):
    """{joint name: (translate (3,), rotate degrees (3,))} of Garment Avatar's Joint Offsets (rows with a name)."""
    out = {}
    if node is None or node.parm("joints") is None:
        return out
    for i in range(1, node.evalParm("joints") + 1):
        name = node.evalParm("jname%d" % i).strip()
        if name:
            out[name] = (np.array(node.parmTuple("jt%d" % i).eval(), dtype=float), np.array(node.parmTuple("jr%d" % i).eval(), dtype=float))
    return out


def has_offsets(node):
    return any(np.abs(t).max() > 1e-9 or np.abs(r).max() > 1e-9 for t, r in offsets(node).values())


def pose(names, W, parent, offs):
    """World matrices (J,4,4) of the skeleton with joint offsets {name: (t, r)}: each joint's local matrix (to its
    parent) turned by r in its own frame and moved by t in its parent's frame, children carried along."""
    J = len(names)
    inv = np.linalg.inv
    L = np.array([W[j] @ inv(W[parent[j]]) if parent[j] >= 0 else W[j] for j in range(J)])
    for j, n in enumerate(names):
        if n in offs:
            t, r = offs[n]
            M = np.eye(4)
            M[:3, :3] = _rot(r)
            L[j] = M @ L[j]
            L[j][3, :3] += t
    out = np.zeros_like(W)
    done = np.zeros(J, dtype=bool)
    order = []
    for j in range(J):                                     # parents before children
        chain = []
        k = j
        while k >= 0 and not done[k]:
            chain.append(k)
            done[k] = True
            k = parent[k]
        order += chain[::-1]
    for j in order:
        out[j] = L[j] @ out[parent[j]] if parent[j] >= 0 else L[j]
    return out


def cook_pose(py):
    """Body of Garment Avatar's joint_pose SOP: the rest skeleton (input) posed by the Joint Offsets."""
    geo, node = py.geometry(), py.parent()
    offs = offsets(node)
    if not offs or geo.findPointAttrib("name") is None:
        return
    names, W, parent = _skeleton(geo)
    unknown = sorted(set(offs) - set(names))
    out = pose(names, W, parent, offs)
    geo.setPointFloatAttribValuesFromString("P", out[:, 3, :3].astype(np.float32).tobytes(), hou.numericData.Float32)
    if geo.findPointAttrib("transform") is not None:
        geo.setPointFloatAttribValuesFromString("transform", out[:, :3, :3].astype(np.float32).tobytes(), hou.numericData.Float32)
    if unknown:
        raise hou.NodeWarning("Joint Offsets name joints the skeleton does not have: %s" % ", ".join(unknown))


def cook_show(py):
    """Body of Garment Avatar's joints_show SOP (output 3): with Show Joints the posed joints as points with pscale
    Joint Size / 2 and their names; else nothing."""
    geo, node = py.geometry(), py.parent()
    if not node.evalParm("showjoints"):
        geo.clear()
        return
    geo.deletePrims(geo.prims(), keep_points=True)     # the bones' polylines go, the joints stay
    if geo.findPointAttrib("pscale") is None:
        geo.addAttrib(hou.attribType.Point, "pscale", 0.0)
    geo.setPointFloatAttribValues("pscale", [float(node.evalParm("jointsize")) / 2.0] * geo.intrinsicValue("pointcount"))
    for name in ("transform", "rest_transform"):
        a = geo.findPointAttrib(name)
        if a is not None:
            a.destroy()


def joint_names(node):
    """Names of the avatar's joints (its rest skeleton)."""
    geo = node.node("skeleton").geometry(1)
    return list(geo.pointStringAttribValues("name")) if geo is not None and geo.findPointAttrib("name") is not None else []


def find_joints(node, pattern):
    """Joints whose name matches `pattern` (case-insensitive; a glob with * ?, else a part of the name)."""
    p = pattern.lower()
    return [n for n in joint_names(node) if (fnmatch.fnmatch(n.lower(), p) if any(c in p for c in "*?[") else p in n.lower())]


def joint_position(node, name, posed=True):
    """World position of a joint (posed: after the offsets and Avatar Translate; else the rest skeleton)."""
    geo = node.node("skeleton_out" if posed else "skeleton").geometry() if posed else node.node("skeleton").geometry(1)
    names = list(geo.pointStringAttribValues("name"))
    return np.array(geo.point(names.index(name)).position(), dtype=float)


def set_offset(node, name, translate=None, rotate=None):
    """Joint Offsets row of `name` (made when missing) gets translate (m) / rotate (degrees).  One undo step.
    -> its row index."""
    with hou.undos.group("Garment Avatar: Adjust Joint %s" % name):
        rows = [node.evalParm("jname%d" % i) for i in range(1, node.evalParm("joints") + 1)]
        if name in rows:
            i = rows.index(name) + 1
        else:
            i = node.evalParm("joints") + 1
            node.parm("joints").set(i)
            node.parm("jname%d" % i).set(name)
        if translate is not None:
            node.parmTuple("jt%d" % i).set(tuple(float(x) for x in translate))
        if rotate is not None:
            node.parmTuple("jr%d" % i).set(tuple(float(x) for x in rotate))
    return i
