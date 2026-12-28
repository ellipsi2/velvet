"""Wind Controller of Garment Sim (ladder stage 4, wave 4B; docs/md_comparison.md row 250).

Garment Sim's multiparm Wind Controllers: any number of controllers, each Active, Planar (blows along its Direction
from the plane through its Position, nothing behind that plane) or Spherical (blows away from its Position), Strength
(m/s of air), Decay (1/m: the strength falls as exp(-decay x distance) from the plane / position), Infinite (no
falloff, everywhere), Frequency (Hz: the strength pulses as 0.5 + 0.5 cos(2 pi f t); 0 steady) and Turbulence (curl
noise, a part of the strength).  The solver (garment_link's wind_force) takes the air's drag on every triangle,
WIND_DRAG x area x ((v_wind - v_cloth) . n) n, so a sheet square to the wind is blown hardest and one along it not at
all.  The 3D tool's Wind mode shows each controller as an arrow and moves it with the gizmo (position: the arrows;
direction: the rings)."""
import numpy as np
import hou

TYPES = ("planar", "spherical")
FIELDS = {"active": "wactive%d", "type": "wtype%d", "pos": "wpos%d", "dir": "wdir%d", "strength": "wstrength%d", "decay": "wdecay%d",
          "infinite": "winfinite%d", "frequency": "wfreq%d", "turbulence": "wturb%d"}
DEFAULT = {"active": 1, "type": "planar", "pos": (0.0, 1.0, 1.0), "dir": (0.0, 0.0, -1.0), "strength": 5.0, "decay": 0.0, "infinite": 1,
           "frequency": 0.0, "turbulence": 0.0}


def count(node):
    return node.evalParm("winds") if node is not None and node.parm("winds") is not None else 0


def rows(node):
    """[{fields}] of the Wind Controllers (1-based order)."""
    out = []
    for i in range(1, count(node) + 1):
        r = {}
        for k, f in FIELDS.items():
            if k in ("pos", "dir"):
                r[k] = tuple(node.parmTuple(f % i).eval())
            else:
                r[k] = node.evalParm(f % i)
        out.append(r)
    return out


def _row(r):
    d = np.asarray(r["dir"], dtype=float)
    d = d / np.linalg.norm(d) if np.linalg.norm(d) > 1e-9 else np.array([0.0, 0.0, 1.0])
    return [1.0 if r["type"] == "spherical" else 0.0, *r["pos"], *d, float(r["strength"]) if r["active"] else 0.0, max(float(r["decay"]), 0.0),
            1.0 if r["infinite"] else 0.0, max(float(r["frequency"]), 0.0), max(float(r["turbulence"]), 0.0)]


def solver_array(node):
    """(W, garment_link.WINDW) rows of the active controllers for the npz (garment_link's wind comment); with
    animation keys, every controller that blows at some key (its rows at the current frame)."""
    import garment_link as gl
    if keyed(node):
        return _at_frame(node, hou.frame(), _blowing(node))
    out = [_row(r) for r in rows(node) if r["active"] and r["strength"] != 0.0]
    return np.array(out, dtype=np.float32).reshape(-1, gl.WINDW)


def _parms(node, i):
    out = []
    for f in FIELDS.values():
        t = node.parmTuple(f % i)
        out += list(t) if t is not None else []
    return out


def keyed(node):
    """Whether a controller's field has animation keys (Houdini keyframes on Garment Sim's wind parameters)."""
    return any(p.keyframes() for i in range(1, count(node) + 1) for p in _parms(node, i)) if node is not None and node.parm("winds") is not None else False


def key_frames(node):
    """The frames of the controllers' keys (sorted)."""
    return sorted({k.frame() for i in range(1, count(node) + 1) for p in _parms(node, i) for k in p.keyframes()})


def _rows_at(node, frame):
    out = []
    for i in range(1, count(node) + 1):
        r = {}
        for k, f in FIELDS.items():
            if k in ("pos", "dir"):
                r[k] = tuple(node.parmTuple(f % i).evalAtFrame(frame))
            else:
                r[k] = node.parm(f % i).evalAtFrame(frame)
        out.append(r)
    return out


def _blowing(node):
    """Indices of the controllers that blow at some key frame (or now)."""
    frames = key_frames(node) + [hou.frame()]
    return [i for i in range(count(node)) if any((lambda r: r["active"] and r["strength"] != 0.0)(_rows_at(node, f)[i]) for f in frames)]


def _at_frame(node, frame, which):
    import garment_link as gl
    rs = _rows_at(node, frame)
    return np.array([_row(rs[i]) for i in which], dtype=np.float32).reshape(-1, gl.WINDW)


def solver_keys(node):
    """Animation keys of the Wind Controllers (position, direction, strength ... keyed on Garment Sim's parameters):
    (times (K,) s, rows (K, W, WINDW)), the controllers sampled at every frame from the playbar's start to the last
    key; the solver's simulated time 0 is the playbar's start frame and it interpolates between the samples (holding
    the last).  None without keys."""
    if not keyed(node):
        return None
    f0 = hou.playbar.frameRange()[0]
    f1 = max(key_frames(node) + [f0])
    which = _blowing(node)
    frames = np.arange(f0, f1 + 1.0)
    fps = hou.fps()
    return (((frames - f0) / fps).astype(np.float32), np.stack([_at_frame(node, float(f), which) for f in frames]).astype(np.float32))


def key(node):
    """Changes when a controller the solver gets changes (Garment Sim then sends a new model)."""
    import zlib
    if node is None or node.parm("winds") is None:
        return 0
    ks = solver_keys(node)
    return zlib.crc32(solver_array(node).tobytes() + (b"" if ks is None else ks[0].tobytes() + ks[1].tobytes()))


def add(node, **values):
    """A new Wind Controller (DEFAULT, then values).  One undo step.  -> its index (1-based)."""
    with hou.undos.group("Garment Sim: Add Wind Controller"):
        i = count(node) + 1
        node.parm("winds").set(i)
        set_wind(node, i, **dict(DEFAULT, **values))
    return i


def set_wind(node, i, **values):
    """Change controller i's fields (FIELDS)."""
    for k, v in values.items():
        f = FIELDS[k] % i
        if k in ("pos", "dir"):
            node.parmTuple(f).set(tuple(float(x) for x in v))
        elif k == "type":
            node.parm(f).set(v if v in TYPES else TYPES[int(v)])
        else:
            node.parm(f).set(v)


def remove(node, i):
    with hou.undos.group("Garment Sim: Delete Wind Controller"):
        node.parm("winds").removeMultiParmInstance(i - 1)


def velocity(r, X, t=0.0):
    """The air's velocity (K,3) of controller row r at points X (K,3) at time t, without turbulence (the solver's
    wind_force, for the viewport and tests)."""
    X = np.asarray(X, dtype=float).reshape(-1, 3)
    pos = np.asarray(r["pos"], dtype=float)
    d = np.asarray(r["dir"], dtype=float)
    d = d / np.linalg.norm(d) if np.linalg.norm(d) > 1e-9 else np.array([0.0, 0.0, 1.0])
    if r["type"] == "spherical":
        v = X - pos
        dist = np.linalg.norm(v, axis=1)
        dirn = v / np.maximum(dist, 1e-9)[:, None]
        fall = np.ones(len(X)) if r["infinite"] else np.exp(-r["decay"] * dist)
    else:
        dist = (X - pos) @ d
        dirn = np.tile(d, (len(X), 1))
        fall = np.ones(len(X)) if r["infinite"] else np.where(dist < 0, 0.0, np.exp(-r["decay"] * np.maximum(dist, 0.0)))
    s = float(r["strength"]) * ((0.5 + 0.5 * np.cos(2 * np.pi * r["frequency"] * t)) if r["frequency"] > 0 else 1.0)
    return dirn * (s * fall)[:, None]


def arrows_of(r, length=0.25):
    """[(from, to)] of one controller row: from its position along its direction (Planar), or six short ones out of
    its position (Spherical)."""
    p = np.asarray(r["pos"], dtype=float)
    if r["type"] == "spherical":
        return [(p, p + d * length * 0.5) for d in np.vstack([np.eye(3), -np.eye(3)])]
    d = np.asarray(r["dir"], dtype=float)
    d = d / np.linalg.norm(d) if np.linalg.norm(d) > 1e-9 else np.array([0.0, 0.0, 1.0])
    return [(p, p + d * length)]


def arrows(node, length=0.25):
    """[(row, from, to)] of the active controllers' arrows (arrows_of) for the viewport."""
    return [(i, a, b) for i, r in enumerate(rows(node), 1) if r["active"] for a, b in arrows_of(r, length)]


def move(node, i, delta=None, R=None):
    """The gizmo: controller i's position moves by delta, its direction turns by R (3x3).  One undo step."""
    with hou.undos.group("Garment Sim: Move Wind Controller"):
        if delta is not None:
            node.parmTuple(FIELDS["pos"] % i).set(tuple(float(a + b) for a, b in zip(node.parmTuple(FIELDS["pos"] % i).eval(), delta)))
        if R is not None:
            d = np.asarray(R, dtype=float) @ np.asarray(node.parmTuple(FIELDS["dir"] % i).eval(), dtype=float)
            node.parmTuple(FIELDS["dir"] % i).set(tuple(float(x) for x in d))


def cook_view(py):
    """Body of Garment Sim's wind_view SOP (output 3): each active controller as arrows (arrows()) with heads, blue
    (planar) or cyan (spherical); point int `wind` its row."""
    geo, node = py.geometry(), py.parent()
    geo.clear()
    cd = geo.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
    wa = geo.addAttrib(hou.attribType.Prim, "wind", 0)
    for i, r in enumerate(rows(node), 1):
        if not r["active"]:
            continue
        colour = (0.2, 0.75, 1.0) if r["type"] == "spherical" else (0.25, 0.45, 1.0)
        for a, b in arrows_of(r):
            d = b - a
            L = float(np.linalg.norm(d))
            if L < 1e-9:
                continue
            u = d / L
            side = np.cross(u, (0.0, 1.0, 0.0) if abs(u[1]) < 0.9 else (1.0, 0.0, 0.0))
            side = side / np.linalg.norm(side) * L * 0.12
            for line in ((a, b), (b, b - u * L * 0.25 + side), (b, b - u * L * 0.25 - side)):
                pr = geo.createPolygon(is_closed=False)
                for x in line:
                    pt = geo.createPoint()
                    pt.setPosition(tuple(float(c) for c in x))
                    pr.addVertex(pt)
                pr.setAttribValue(cd, colour)
                pr.setAttribValue(wa, i)
