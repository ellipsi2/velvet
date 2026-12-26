"""Run time of the two nodes that show a garment simulated by the cloth solver process (garment_link.py: Newton's
Style3D solver in its own Python environment).  Both are built by garment_tools.build_hdas().

Garment Sim (inputs: the flat panels of Garment Mesh placed around the body, the body) drapes the garment itself.
start() writes the panels, the body and the seams' point pairs for the solver, starts the process, and a timer feeds
its frames to the node; the session then stays on while the pattern is worked on.  The node notices changes when it
cooks: other seams are sent to the running solver (they close in about 0.1 s), another mesh (the outline, Edge
Length, the body) makes the solver replace its model, starting from the shape the garment has (the per-panel lookup
in pattern space of garment_tools.VEX_RESUME, the start_from_last node inside the asset).  When the cloth rests, and
when the session ends, the shape is kept in the node's Kept Shape parameter.

Garment Shape (after a Vellum Drape) welds the Drape's output; the solver runs only while its drag tool is on.

The drag tool (houdini/viewer_states/garment_shape_drag.py) pulls the cloth of either node.  One node is simulated at
a time (hou.session._garment_shape).  Evidence: research/garment_performance.md 9.8, research/garment_studio_plan.md
5.6, research/garment_probes/zn_sew_*.out, zo_link.out, zo_sim.out."""
import collections, os, subprocess, tempfile, time, traceback, zlib
import numpy as np
import hou
import garment_link
from garment_tools import _main

STATE = "garment_shape_drag"
SIM = "garment_sim"
ICON = "SOP_vellumdrape"
_left = []                                                 # solver processes asked to quit; killed at the next start if still alive


def _kill(proc):
    """End a solver process that cannot be asked to quit.  The venv's python.exe is a launcher that starts the real
    interpreter as its child, so the whole tree has to go: Popen.kill() alone leaves the solver running."""
    if proc.poll() is None:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def python_exe():
    """Python of the Newton environment (packages: houdini/newton_requirements.txt)."""
    return os.environ.get("NEWTON_PYTHON") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "HoudiniAI", "newton_env", "Scripts", "python.exe")


def is_sim(node):
    return node is not None and node.type().name() == SIM


def session(node=None):
    """The running session (of this node, when one is given), or None."""
    S = getattr(hou.session, "_garment_shape", None)
    try:
        return S if S is not None and (node is None or S.node == node) else None
    except hou.ObjectWasDeleted:                           # the node being simulated was deleted
        return None


def _say(node, short, detail=None, warn=False):
    """Answer in the viewers that show the node's network (large, fades) and in the status line.  The large text is
    cut at the viewport's width: about 18 characters fit in one half of the two-view layout."""
    if not hou.isUIAvailable():
        return detail or short
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    for v in [p for p in viewers if p.pwd() == node.parent()] or viewers:
        v.flashMessage(ICON, short, 4.0)
    hou.ui.setStatusMessage("%s: %s" % (node.type().description(), detail or short), hou.severityType.Warning if warn else hou.severityType.Message)
    return detail or short


def _key(geo):
    """Identifies the mesh a kept shape belongs to: its point count and the pattern position of every vertex
    (Garment Shape, welded) or point (Garment Sim)."""
    flat = (geo.vertexFloatAttribValuesAsString("pattern") if geo.findVertexAttrib("pattern") else
            geo.pointFloatAttribValuesAsString("pattern") if geo.findPointAttrib("pattern") else b"")
    return "%d %08x" % (geo.intrinsicValue("pointcount"), zlib.crc32(flat))


def cook(py):
    """Body of the Python SOP inside both assets: P from the solver while it runs."""
    geo, asset = py.geometry(), py.parent()
    asset.evalParm("seq")                                  # the timer changes this parameter to ask for a cook
    S = session(asset)
    if is_sim(asset):
        return _sim_cook(py, geo, asset, S)
    if S is not None and S.client is not None:
        P = S.client.read()
        if P is not None:
            S.P = P
        if len(S.P) != geo.intrinsicValue("pointcount"):
            S.error = "Garment changed"
            return
        geo.setPointFloatAttribValuesFromString("P", S.P.tobytes(), hou.numericData.Float32)
        S.cooks += 1
        return
    kept = asset.parm("shape_kept").evalAsGeometry()
    if kept is None:
        return
    if kept.attribValue("key") != _key(geo):
        raise hou.NodeWarning("The kept shape does not fit this mesh (a frame before the seams weld, or the pattern, the seams or "
                              "the Edge Length changed). Press Shape in Viewport to shape this one, or Reset Shape.")
    geo.setPointFloatAttribValuesFromString("P", kept.pointFloatAttribValuesAsString("P"), hou.numericData.Float32)


def last(py):
    """Body of Garment Sim's last_shape SOP: the garment as it was last (from the running session, else the kept
    shape), for start_from_last to put a changed mesh on.  It cooks when the panels or the body change, and that is
    how a running session learns that it has to look (never from a timer: that would cook inside a cook)."""
    geo, asset = py.geometry(), py.parent()
    geo.clear()
    kept = asset.parm("shape_kept").evalAsGeometry()       # always read: keeping a shape has to cook this node again
    S = session(asset)
    if S is not None:
        S.dirty = True
        if S.mesh is not None and len(S.P) == S.mesh.intrinsicValue("pointcount"):
            geo.merge(S.mesh)
            geo.setPointFloatAttribValuesFromString("P", S.P.tobytes(), hou.numericData.Float32)
            return
    if kept is not None:
        geo.merge(kept)


def _sim_cook(py, geo, asset, S):
    """Garment Sim: the input already lies on the last shape (start_from_last).  With a session: send what changed
    to the solver, then take its frame."""
    selfcollide = asset.evalParm("selfcollide")
    if S is None:
        kept = asset.parm("shape_kept").evalAsGeometry()
        if kept is None:
            raise hou.NodeWarning("Not simulated yet: press Simulate.")
        if _key(kept) != _key(geo):
            raise hou.NodeWarning("The panels changed after the last simulation: this is the new mesh on the old shape. Press Simulate.")
        return
    n = geo.intrinsicValue("pointcount")
    if S.dirty or selfcollide != S.selfcollide:
        S.dirty = False
        try:
            info = _gather(geo, py.inputs()[1].geometry(), asset)
        except ValueError as e:
            S.error = str(e).partition("|")[0]
            return
        if info["key"] != S.key:
            _generation(S, info, geo)
        elif info["seamkey"] != S.seamkey:
            _sew(S, info)
    if S.client is not None:
        P = S.client.read()
        if P is not None and len(P) == n:
            S.P = P
    if len(S.P) == n:
        geo.setPointFloatAttribValuesFromString("P", S.P.tobytes(), hou.numericData.Float32)
        S.cooks += 1


def _triangles(geo, what):
    """(points (N,3), triangles (T,3), pattern position per corner (T,3,2)) of a node that ran VEX_TRIANGLES."""
    if geo is None or geo.intrinsicValue("primitivecount") == 0:
        raise ValueError("No garment input|connect the garment (Garment Mesh's panels, or the two outputs of Vellum Drape) to the first input" if what == "garment" else
                         "No body input|connect the body (collision geometry) to the last input")
    tri = np.stack([np.frombuffer(geo.primIntAttribValuesAsString("p%d" % k), dtype=np.int32) for k in range(3)], axis=1)
    if tri.min() < 0:
        raise ValueError("Not triangles|the %s has primitives that are not triangles" % what)
    uv = np.stack([np.frombuffer(geo.primFloatAttribValuesAsString("uv%d" % k), dtype=np.float32).reshape(-1, 3)[:, :2] for k in range(3)], axis=1)
    return np.frombuffer(geo.pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3), tri, uv


def _gather(geo, body, node):
    """What the solver needs of Garment Sim's panels (unwelded: one pattern position per point) and body."""
    P, tris, _ = _triangles(geo, "garment")
    if geo.findPointAttrib("pattern") is None or geo.findPointAttrib("patch") is None:
        raise ValueError("Not Garment Mesh|the first input has no 'pattern' and 'patch' attributes: it has to be made by Garment Mesh")
    bodyP, bodytris, _ = _triangles(body, "body")
    uv = np.frombuffer(geo.pointFloatAttribValuesAsString("pattern"), dtype=np.float32).reshape(-1, 3)[:, :2]
    pairs, seam_of = [], []
    for i in range(geo.attribValue("numseams") if geo.findGlobalAttrib("numseams") is not None else 0):
        a, b = (geo.findPointGroup(geo.attribValue("seam%d_%s" % (i, s))) if geo.findGlobalAttrib("seam%d_%s" % (i, s)) is not None else None for s in "ab")
        if a is None or b is None:
            continue
        for p, q in zip(a.points(), b.points()):           # ordered groups: the k-th point of one edge is sewn to the k-th of the other
            pairs.append((p.number(), q.number())); seam_of.append(i)
    pairs = np.array(pairs, dtype=np.int32).reshape(-1, 2)
    selfcollide = node.evalParm("selfcollide")
    return {"P": P.copy(), "tris": tris, "uv": uv.copy(), "bodyP": bodyP, "bodytris": bodytris, "pairs": pairs,
            "seam_of": np.array(seam_of, dtype=np.int32), "selfcollide": selfcollide, "seamkey": zlib.crc32(pairs.tobytes()),
            "key": "%d %08x %08x %d %08x %d" % (len(P), zlib.crc32(uv.tobytes()), zlib.crc32(tris.tobytes()), len(bodyP), zlib.crc32(bodyP.tobytes()), selfcollide)}


def _sew(S, info):
    """Other seams on the same mesh: the running solver takes them as they are."""
    S.dropped = garment_link.write_sew(S.sew, info["pairs"], S.gen)
    S.seamkey, S.pairs, S.seam_of = info["seamkey"], info["pairs"], info["seam_of"]
    S.sews += 1
    now, at = time.perf_counter(), getattr(hou.session, "_garment_edit_at", None)   # when the sewing tool took the click or key
    hou.session._garment_edit_at = None
    S.waiting = (at, "the edit in the sewing tool") if at is not None and now - at < 5.0 else (now, "they were sent")
    S.events.append((now, "seams sent: %d point pairs%s" % (len(S.pairs), ", %.2f s after the edit in the sewing tool" % (now - at) if S.waiting[0] == at else "")))


def _generation(S, info, geo, first=False):
    """Another mesh (or the first one): write it for the solver and ask for it.  The solver replaces its model
    without leaving the process; until its first frame the node shows the positions it was given."""
    for f in [] if first else ["%s_%d.%s" % (S.prefix, S.gen - 1, x) for x in ("npz", "hdr", "pos")]:
        try:
            os.remove(f)                                   # the files of the generation before the one that ends now
        except OSError:                                    # (the solver may not have read that one yet); one in use stays
            pass
    S.gen += 0 if first else 1
    np.savez("%s_%d.npz" % (S.prefix, S.gen), vertices=info["P"], indices=info["tris"], panel_verts=info["uv"], panel_indices=info["tris"],
             body_vertices=info["bodyP"], body_indices=info["bodytris"], selfcollide=info["selfcollide"])
    S.mesh = hou.Geometry()
    S.mesh.merge(geo)
    S.key, S.selfcollide, S.P, S.client, S.seen, S.ngrab = info["key"], info["selfcollide"], info["P"], None, -1, 0
    _sew(S, info)
    garment_link.write_generation(S.ctl, S.gen)
    S.asked = time.perf_counter()
    S.events.append((S.asked, "mesh sent: generation %d, %d points" % (S.gen, len(S.P))))


class _Session(object):
    def __init__(self):
        self.client = self.error = self.ready = self.timer = self.mesh = self.key = self.seamkey = self.asked = self.waiting = None
        self.events = collections.deque(maxlen=400)        # (time, what): what was sent to the solver and when it showed (for measuring)
        self.cooks = self.draws = self.ngrab = self.gen = self.dropped = self.sews = 0
        self.seen, self.dirty, self.resting, self.selfcollide = -1, False, False, 1
        self.builds = []                                   # seconds from asking for a generation to its first frame
        self.log = collections.deque(maxlen=200000)        # (time, solver frame, cooks, redraws, grabbed, edge max * 1000, step us)


@_main
def start(node, flat=False):
    """Start the solver for this node.  Returns at once (None, or the reason it did not start); the solver needs a
    few seconds before its first frame.  Garment Sim: a running session stays as it is, unless flat=True, which
    starts the garment again from the flat panels."""
    sim = is_sim(node)
    S = session()
    if S is not None:
        if S.node != node:
            stop()
        elif not (sim and flat):
            return _say(node, "Simulating" if S.ready else "Starting...", "the cloth solver is running: seams and pattern edits show on the garment at once" if sim and S.ready else None) and None
    exe = python_exe()
    try:
        if not os.path.exists(exe):
            raise ValueError("Newton not found|no Newton environment at %s (set NEWTON_PYTHON, or see houdini/newton_requirements.txt)" % exe)
        if sim:
            src = node.node("cloth_triangles" if flat else "start_from_last").geometry()
            info = _gather(src, node.node("body_triangles").geometry(), node)
            P = info["P"]
        else:
            _, tris, uv = _triangles(node.node("cloth_triangles").geometry(), "garment")
            if node.node("cloth_triangles").geometry().findVertexAttrib("pattern") is None:
                raise ValueError("Not Garment Mesh|the garment has no 'pattern' attribute: it has to be made by Garment Mesh")
            bodyP, bodytris, _ = _triangles(node.node("body_triangles").geometry(), "body")
            P = np.frombuffer(node.geometry().pointFloatAttribValuesAsString("P"), dtype=np.float32).reshape(-1, 3)   # the kept shape, if any
    except (ValueError, hou.Error) as e:
        short, _, detail = str(e).partition("|")           # the flash holds about 35 characters, the status line less
        return _say(node, short if detail else "Cannot simulate", detail or short, warn=True)
    S = session(node)
    if S is not None:                                      # Garment Sim, running: again from the flat panels
        _generation(S, info, src)
        _say(node, "From flat panels", "simulating %s again from the flat panels" % node.path())
        return None
    folder = os.path.join(tempfile.gettempdir(), "garment_shape")
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):                           # files of earlier sessions; one still in use stays
        try:
            if time.time() - os.path.getmtime(os.path.join(folder, f)) > 60.0:   # not the files another Houdini has just written
                os.remove(os.path.join(folder, f))
        except OSError:
            pass
    for p in _left:
        _kill(p)
    del _left[:]
    S = hou.session._garment_shape = _Session()
    S.node, S.prefix, S.t0 = node, os.path.join(folder, "%d_%s" % (os.getpid(), time.strftime("%H%M%S"))).replace("\\", "/"), time.perf_counter()
    S.ctl, S.tgt, S.sew = garment_link.control(S.prefix, create=True)
    if sim:
        _generation(S, info, src, first=True)
    else:
        # the welded mesh shares points between panels: the flat shape is kept per triangle corner
        corners = uv.reshape(-1, 2)
        uniq, inv = np.unique(np.round(corners / 1e-6).astype(np.int64), axis=0, return_inverse=True)
        panel_verts = np.zeros((len(uniq), 2)); panel_verts[inv.reshape(-1)] = corners
        np.savez(S.prefix + "_0.npz", vertices=P, indices=tris, panel_verts=panel_verts, panel_indices=inv.reshape(-1, 3),
                 body_vertices=bodyP, body_indices=bodytris)
        S.P = P.copy()
    # Houdini sets PYTHONHOME / PYTHONPATH for its own Python; a child Python that inherits them loads Houdini's
    # standard library and fails ("DLL load failed while importing _ctypes")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    S.out = open(S.prefix + ".log", "w")
    # --idle: how long the solver outlives a Houdini whose main thread is stuck (a long cook) or gone
    S.proc = subprocess.Popen([exe, garment_link.__file__, S.prefix, "--idle", "120"], env=env, stdout=S.out, stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    if hou.isUIAvailable():                                # a Qt timer made on the main thread: 30+ ticks a second
        from PySide6 import QtCore
        S.timer = QtCore.QTimer(); S.timer.setInterval(5); S.timer.timeout.connect(_tick); S.timer.start()
    _say(node, "Starting...", "starting the cloth solver for %s (%d points)" % (node.path(), len(P)))
    S.said = S.t0
    return None


def _keep(S, P, undo=False):
    """Garment Sim: put the shape into the node's Kept Shape parameter (the mesh with its positions)."""
    if S.mesh is None or len(P) != S.mesh.intrinsicValue("pointcount"):
        return False
    g = hou.Geometry()
    g.merge(S.mesh)
    g.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)
    with (hou.undos.group("Garment Sim: keep shape") if undo else hou.undos.disabler()):
        S.node.parm("shape_kept").set(g)
    return True


def _tick():
    """Runs on Houdini's main thread from the timer.  Never waits, never cooks."""
    S = session()
    if S is None:
        return
    try:
        if S.proc.poll() is not None:
            S.out.close()
            with open(S.prefix + ".log") as f:
                tail = " | ".join(f.read().strip().splitlines()[-3:])
            return stop(why="Solver stopped", detail="the cloth solver stopped: " + tail)
        if S.error:
            return stop(keep=False, why=S.error)
        S.ctl[1] += 1                                      # heartbeat
        sim = is_sim(S.node)
        if S.client is None:
            S.client = garment_link.attach(S.prefix, S.gen)
            if S.client is None:
                if S.ready is None and time.perf_counter() - S.said > 3.0:   # a flash fades after 4 s; starting took 4 to 33 s
                    S.said = time.perf_counter()
                    _say(S.node, "Starting... %d s" % (S.said - S.t0), "starting the cloth solver, %d s so far" % (S.said - S.t0))
                return
            if S.asked is not None:
                S.builds.append(time.perf_counter() - S.asked)
                S.events.append((time.perf_counter(), "first frame of generation %d, %.2f s after it was sent" % (S.gen, S.builds[-1])))
                S.asked = None
            if S.ready is None:
                S.ready = time.perf_counter() - S.t0
                _say(S.node, "Simulating" if sim else "Drag the cloth",
                     ("the garment is simulated while you work: seams and pattern edits show at once. Garment Sim > Drag Cloth in Viewport pulls it. " if sim else
                      "press on the cloth and drag; release to let go. Leave the tool (Esc) to keep the shape. ") + "Solver ready after %.1f s" % S.ready)
            if S.dropped:
                _say(S.node, "Too many seam points", "%d seam point pairs are not sewn: the solver takes %d (use a larger Edge Length)" % (S.dropped, garment_link.MAXP), warn=True)
        f = int(S.client.hdr[1])
        if f != S.seen:
            S.seen = f
            with hou.undos.disabler():
                S.node.parm("seq").set(f)
        if S.waiting is not None and int(S.client.hdr[9]) == int(S.sew[0]) and int(S.client.hdr[7]) < 20:
            S.events.append((time.perf_counter(), "seams within 2 mm, %.2f s after %s" % (time.perf_counter() - S.waiting[0], S.waiting[1])))
            S.waiting = None
        resting = bool(S.client.hdr[8])
        if sim and resting and not S.resting:              # the cloth came to rest: keep the shape, so a saved scene has it
            P = S.client.read()
            if P is not None:
                _keep(S, P)
            if int(S.client.hdr[7]) > 200 and len(S.pairs):
                gap = np.linalg.norm(S.P[S.pairs[:, 0]] - S.P[S.pairs[:, 1]], axis=1) if len(S.P) > S.pairs.max() else np.zeros(1)
                _say(S.node, "A seam stays open", "seam %d stays %.0f cm open: its two edges cannot reach each other" % (
                    int(S.seam_of[gap.argmax()]) + 1 if len(gap) == len(S.seam_of) else 0, int(S.client.hdr[7]) / 100.0), warn=True)
        S.resting = resting
        S.log.append((time.perf_counter(), f, S.cooks, S.draws, S.ngrab, int(S.client.hdr[5]), int(S.client.hdr[2])))
    except Exception:
        stop(keep=False, why="Simulation stopped", detail=traceback.format_exc().strip().splitlines()[-1])


@_main
def stop(keep=True, why=None, detail=None, leave=True):
    """End the session: keep the last frame in the node's Kept Shape parameter and ask the solver to quit.
    leave=False when the drag tool itself calls this on its way out."""
    S = session()
    if S is None:
        return None
    hou.session._garment_shape = None
    if S.timer is not None:
        S.timer.stop()
    kept = False
    try:
        P = S.client.read() if S.client is not None else None
        P = S.P if P is None else P
        if S.ready is None:
            _kill(S.proc)                                  # still starting: it would only read a quit request seconds from now
        else:
            S.ctl[0] += 1; S.ctl[2], S.ctl[3] = 0, 1; S.ctl[0] += 1   # quit: read when the solver next looks, also while it replaces its model
            _left.append(S.proc)
        had = S.client is not None
        S.client = S.ctl = S.tgt = S.sew = None            # lets go of the shared files
        if keep and is_sim(S.node):
            kept = S.ready is not None and _keep(S, P, undo=True)   # never the positions a solver was only started with
        elif keep and had and len(P) == S.node.node("weld").geometry().intrinsicValue("pointcount"):
            g = hou.Geometry()
            g.createPoints([(0.0, 0.0, 0.0)] * len(P))
            g.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(P, dtype=np.float32).tobytes(), hou.numericData.Float32)
            g.addAttrib(hou.attribType.Global, "key", "")
            g.setGlobalAttribValue("key", _key(S.node.node("weld").geometry()))
            with hou.undos.group("Garment Shape: keep shape"):
                S.node.parm("shape_kept").set(g)
            kept = True
        S.out.close()
        _say(S.node, why or ("Shape kept" if kept else "Simulation ended"), detail, warn=why is not None)
        for v in hou.ui.paneTabs() if leave and hou.isUIAvailable() else ():   # ended by something else than leaving the tool
            if v.type() == hou.paneTabType.SceneViewer and v.currentState() == STATE:
                v.setCurrentState("select")
    except hou.ObjectWasDeleted:                           # the node is gone
        _kill(S.proc)
    return kept


@_main
def shape(node, select=True):
    """Button Shape in Viewport / Drag Cloth in Viewport: enter the drag tool for this node in the viewer that shows
    its network.  select=False leaves the selection alone (entered from Garment Sew: its parameters stay in view)."""
    viewers = [p for p in hou.ui.paneTabs() if p.type() == hou.paneTabType.SceneViewer]
    viewer = ([p for p in viewers if p.pwd() == node.parent()] or viewers)[-1]   # the garment side of the two-view layout
    if select:
        node.setCurrent(True, clear_all_selected=True)
    if viewer.pwd() != node.parent():
        viewer.setPwd(node.parent())
    hou.session._garment_shape_node = node.path()          # the state reads this: a pinned viewer's current node is the display node
    viewer.setCurrentState(STATE)
    return viewer.currentState()


@_main
def reset(node):
    """Button Reset Shape (also called by Drape Again): forget the kept shape, the node shows its input again."""
    if session(node) is not None:
        stop(keep=False)
    if node.parm("shape_kept").evalAsGeometry() is not None:
        with hou.undos.group("%s: reset shape" % node.type().description()):
            node.parm("shape_kept").revertToDefaults()


@_main
def report():
    """Rates of the running session, split by whether points were grabbed (for measuring; plan 5.6)."""
    S = session()
    if S is None or S.client is None:
        return "not simulating"
    out = ["%d points, solver ready after %.1f s, generation %d (model replaced %d times: %s s), seams sent %d times" % (
        S.client.n, S.ready, S.gen, len(S.builds), " ".join("%.2f" % b for b in S.builds[-8:]), S.sews)]
    rows = list(S.log)
    for name, sel in (("not dragging", [r for r in rows if r[4] == 0]), ("dragging", [r for r in rows if r[4] > 0])):
        dt = fr = ck = dr = 0.0
        for a, b in zip(sel[:-1], sel[1:]):                # consecutive samples only, so gaps between drags are not counted
            if b[0] - a[0] < 1.0:
                dt += b[0] - a[0]; fr += max(0, b[1] - a[1]); ck += b[2] - a[2]; dr += b[3] - a[3]
        if dt <= 0:
            out.append("%s: no samples" % name); continue
        out.append("%s: %.1f s | solver %.1f frames/s (step median %.1f ms) | cooks %.1f /s | redraws %.1f /s | timer %.0f ticks/s | edge max %.2f | grabbed %d" % (
            name, dt, fr / dt, float(np.median([r[6] for r in sel])) / 1000, ck / dt, dr / dt, len(sel) / dt, max(r[5] for r in sel) / 1000.0, max(r[4] for r in sel)))
    out += ["%8.2f s  %s" % (t - S.t0, what) for t, what in list(S.events)[-14:]]
    lat = np.array(S.client.latency) * 1000
    out.append("control -> geometry: %d samples%s" % (len(lat), "" if not len(lat) else ", median %.0f ms, 90%% %.0f ms, max %.0f ms" % (np.median(lat), np.percentile(lat, 90), lat.max())))
    return "\n".join(out)
