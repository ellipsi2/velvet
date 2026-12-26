"""Probe U, Houdini side of the Houdini <-> Newton link (runs inside the open Houdini session).

    import sys; sys.path.insert(0, r"<this folder>"); import u_houdini_link as nl
    nl.build()            # object /obj/newton_link: the garment mesh, a Python SOP that takes P from the solver, the body
    nl.launch()           # starts the solver process in its own window and attaches to it
    nl.enter()            # viewer state "newton_drag": press on the cloth and drag
    nl.status()           # one line: is the solver running, is Houdini getting frames, is the drag state on
    nl.report()           # frames, cooks, redraws and latency, split into dragging / not dragging
    nl.stop()             # ask the solver to quit, remove the callback

The solver also quits by itself 25 s after Houdini stops writing the heartbeat."""
import collections, functools, os, subprocess, sys, tempfile, threading, time, traceback
import numpy as np
import hou

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
sys.path.insert(0, HERE)
import u_link

NEWTON_PY = os.environ.get("NEWTON_PYTHON") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "HoudiniAI", "newton_env", "Scripts", "python.exe")
LAUNCHER = "C:/Users/Luria/.claude/bin/run-window.ps1"     # opens a window and logs its output; plain new console if absent
STATE = "newton_drag"
RADIUS = 0.03                                              # metres around the pressed point that are grabbed
OBJ = "/obj/newton_link"

def _main(fn):
    """Run fn on Houdini's main thread.  The Python Shell pane runs code in its own thread (houdiniInterpreter.py);
    a Qt timer made there never fires and node edits from there are not safe."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        if threading.current_thread() is threading.main_thread():
            return fn(*args, **kwargs)
        import hdefereval
        return hdefereval.executeInMainThreadWithResult(fn, *args, **kwargs)
    return run


SOP_CODE = '''import hou
geo = hou.pwd().geometry()
hou.pwd().evalParm("seq")                                  # the callback changes this parm to request a cook
L = getattr(hou.session, "nlink", None)
if L is not None:
    r = L.read()
    if r is not None:
        L.P = r[1]
        geo.setPointFloatAttribValuesFromString("P", r[1].tobytes(), hou.numericData.Float32)
        L.cooks += 1
'''


@_main
def build(tag="m135"):
    """New object only; nothing else in the scene is touched."""
    obj = hou.node(OBJ) or hou.node("/obj").createNode("geo", "newton_link")
    for c in obj.children():
        c.destroy()
    src = obj.createNode("file", "garment_mesh"); src.parm("file").set("%s/link_%s.bgeo.sc" % (HERE, tag))
    py = obj.createNode("python", "from_solver"); py.setInput(0, src)
    g = py.parmTemplateGroup(); g.append(hou.IntParmTemplate("seq", "Solver Frame", 1)); py.setParmTemplateGroup(g)
    py.parm("python").set(SOP_CODE)
    nrm = obj.createNode("normal", "normals"); nrm.setInput(0, py)
    body = obj.createNode("sphere", "body"); body.parm("type").set("polymesh")
    body.parmTuple("rad").set((0.19, 0.4, 0.11)); body.parmTuple("t").set((0.25, 0.25, 0)); body.parm("rows").set(40); body.parm("cols").set(40)
    out = obj.createNode("merge", "OUT"); out.setInput(0, nrm); out.setInput(1, body)
    out.setDisplayFlag(True); out.setRenderFlag(True)
    obj.layoutChildren()
    obj.setUserData("newton_tag", tag)
    return py.path()


def launch(tag=None, idle=25, seconds=900):
    """Start the solver in its own window, wait until it has produced a frame, attach."""
    tag = tag or _main(lambda: hou.node(OBJ).userData("newton_tag"))() or "m135"
    folder = os.path.join(tempfile.gettempdir(), "newton_link"); os.makedirs(folder, exist_ok=True)
    prefix = os.path.join(folder, time.strftime("%H%M%S")).replace("\\", "/")
    cmd = '& "%s" "%s/u_newton_server.py" "%s" --tag %s --idle %d --seconds %d' % (NEWTON_PY, HERE, prefix, tag, idle, seconds)
    # Houdini sets PYTHONHOME / PYTHONPATH for its own Python; a child Python that inherits them loads Houdini's
    # standard library and fails ("DLL load failed while importing _ctypes").  Start the solver without them.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    if os.path.exists(LAUNCHER):
        subprocess.run(["pwsh", "-NoProfile", "-File", LAUNCHER, "-Name", "newton_link", "-Cwd", HERE, "-Command", cmd], capture_output=True, timeout=30, env=env)
    else:
        subprocess.Popen([NEWTON_PY, HERE + "/u_newton_server.py", prefix, "--tag", tag, "--idle", str(idle), "--seconds", str(seconds)],
                         creationflags=subprocess.CREATE_NEW_CONSOLE, env=env)
    return attach(prefix)


def attach(prefix, wait=90.0):
    """Waits for the solver's first frame in the calling thread (from the Python Shell this does not freeze the UI),
    then hooks up on the main thread."""
    stop(quit_solver=False)
    L = u_link.Client(prefix, wait=wait)
    return _hook(L, prefix)


@_main
def _hook(L, prefix):
    L.node = hou.node(OBJ + "/from_solver")
    L.P = np.array(L.pos)
    L.cooks = L.draws = L.ticks = L.ngrab = 0
    L.seen, L.error, L.prefix = -1, None, prefix
    L.mouse = collections.deque(maxlen=100000)             # (time, event reason) of every mouse event the state got
    L.log = collections.deque(maxlen=400000)               # (time, solver frame, cooks, redraws, grabbed, edge max*1000, step us)
    assert L.n == len(L.node.geometry().points()), "mesh and solver point counts differ"
    hou.session.nlink = L
    # A Qt timer drives the updates.  hou.ui.addEventLoopCallback fired only 8-9 times a second here (measured), the
    # timer 30+; with the timer Houdini took 11.7 of the solver's 13 frames a second instead of 8.4.
    from PySide6 import QtCore
    L.timer = QtCore.QTimer(); L.timer.setInterval(5); L.timer.timeout.connect(_tick); L.timer.start()
    return "attached: %d points, %s (solver's first frames took %.0f ms; nl.status() shows whether it is running)" % (L.n, prefix, int(L.hdr[2]) / 1000.0)


def _tick():
    """Runs on Houdini's main thread from the timer.  Never waits; stops the timer on the first error."""
    L = getattr(hou.session, "nlink", None)
    try:
        if L.error:
            return
        L.beat(); L.ticks += 1
        f = int(L.hdr[1])
        if f != L.seen:
            L.seen = f
            with hou.undos.disabler():
                L.node.parm("seq").set(f)
        L.log.append((time.perf_counter(), f, L.cooks, L.draws, L.ngrab, int(L.hdr[5]), int(L.hdr[2])))
        if int(L.hdr[6]) == 2:
            L.error = "solver ended"; _unhook()
            hou.ui.setStatusMessage("Newton solver ended (frame %d). Run nl.launch() again." % f, severity=hou.severityType.Warning)
    except Exception:
        if L is not None:
            L.error = traceback.format_exc()
        _unhook()


def _unhook():
    L = getattr(hou.session, "nlink", None)
    if L is not None and getattr(L, "timer", None) is not None:
        L.timer.stop()


@_main
def status():
    """One line: is the solver alive, is Houdini receiving frames, is the drag state on."""
    L = getattr(hou.session, "nlink", None)
    if L is None:
        return "not attached: run nl.launch()"
    now = time.perf_counter()
    rows = [r for r in L.log if r[0] > now - 3.0]
    fps = (rows[-1][1] - rows[0][1]) / max(rows[-1][0] - rows[0][0], 1e-9) if len(rows) > 1 else 0.0
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    return "solver %s, frame %d, %.1f frames/s over the last 3 s (step %.0f ms) | Houdini timer %s, %d updates in the last 3 s | viewer state %s | mouse events seen %d | error %s" % (
        {0: "starting", 1: "running", 2: "ENDED"}.get(int(L.hdr[6]), "?"), int(L.hdr[1]), fps, int(L.hdr[2]) / 1000.0,
        "running" if L.timer.isActive() else "STOPPED", len(rows), viewer.currentState(), len(L.mouse), L.error)


@_main
def stop(quit_solver=True):
    L = getattr(hou.session, "nlink", None)
    if L is None:
        return "not attached"
    _unhook()
    if quit_solver:
        L.send([], [], quit=True)
        viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
        _others(viewer, 1)
        if viewer.currentState() == STATE:
            viewer.setCurrentState("select")
    hou.session.nlink = None
    return "stopped; last error: %s" % L.error


class NewtonDrag(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer, self.idx = state_name, scene_viewer, None

    def onEnter(self, kwargs):
        self.scene_viewer.setPromptMessage("Newton: press on the cloth and drag. Release to let go.")

    def onMouseEvent(self, kwargs):
        L = getattr(hou.session, "nlink", None)
        if L is None:
            return False
        ev = kwargs["ui_event"]; reason = ev.reason()
        origin, direction = ev.ray()
        L.mouse.append((time.perf_counter(), str(reason).split(".")[-1]))
        if reason != hou.uiEventReason.Located:
            _tick()                                         # the event loop callback is starved while the button is down
        if reason == hou.uiEventReason.Start:
            p, nrm, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            if L.node.geometry().intersect(origin, direction, p, nrm, uvw) < 0:
                return False
            hit = np.array(p, dtype=np.float32)
            dist = np.linalg.norm(L.P - hit, axis=1)
            idx = np.argsort(dist)[:u_link.MAXG]
            idx = np.sort(idx[dist[idx] < RADIUS]).astype(np.int32)
            if not len(idx):
                return False
            self.idx, self.off, self.plane = idx, L.P[idx] - hit, (hou.Vector3(p), hou.Vector3(direction))
            L.ngrab = len(idx)
            L.send(idx, L.P[idx])
            return True
        if self.idx is None:
            return False
        if reason == hou.uiEventReason.Active:              # dragging: move the grabbed patch in the view plane
            q = hou.hmath.intersectPlane(self.plane[0], self.plane[1], origin, direction)
            L.send(self.idx, np.array(q, dtype=np.float32) + self.off)
            return True
        if reason == hou.uiEventReason.Changed:             # button released
            L.send([], []); self.idx = None; L.ngrab = 0
            return True
        return False

    def onDraw(self, kwargs):
        L = getattr(hou.session, "nlink", None)
        if L is not None:
            L.draws += 1

    def onExit(self, kwargs):
        L = getattr(hou.session, "nlink", None)
        if L is not None and self.idx is not None:
            L.send([], []); L.ngrab = 0


@_main
def enter(viewer=None):
    if hou.ui.isRegisteredViewerState(STATE):
        hou.ui.unregisterViewerState(STATE)
    t = hou.ViewerStateTemplate(STATE, "Newton Drag", hou.sopNodeTypeCategory())
    t.bindFactory(NewtonDrag)
    hou.ui.registerViewerState(t)
    viewer = viewer or hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    hou.clearAllSelected()                                 # a selected node with its own state would replace ours
    viewer.setPwd(hou.node(OBJ))
    _others(viewer, 0)                                     # other objects sit at the same place and hide the cloth
    viewer.setCurrentState(STATE)
    return viewer.currentState()


def _others(viewer, mode):
    """Show (1) or hide (0) the other objects in this viewer."""
    hou.hscript("vieweroption -a %d %s.%s.world" % (mode, hou.ui.curDesktop().name(), viewer.name()))


@_main
def report(t_from=0.0, t_to=None):
    """Rates over the log, split by whether points were grabbed.  Times are time.perf_counter() values."""
    L = hou.session.nlink
    rows = [r for r in L.log if r[0] >= t_from and (t_to is None or r[0] <= t_to)]
    out = []
    for name, sel in (("not dragging", [r for r in rows if r[4] == 0]), ("dragging", [r for r in rows if r[4] > 0])):
        if len(sel) < 2:
            out.append("%s: no samples" % name); continue
        # sum over consecutive samples of the same kind, so gaps between separate drags are not counted
        dt = fr = ck = dr = 0.0
        for a, b in zip(sel[:-1], sel[1:]):
            if b[0] - a[0] < 1.0:
                dt += b[0] - a[0]; fr += b[1] - a[1]; ck += b[2] - a[2]; dr += b[3] - a[3]
        dt = max(dt, 1e-9)
        out.append("%s: %.1f s | solver %.1f frames/s (step median %.1f ms) | Houdini cooks %.1f /s | redraws %.1f /s | event loop %.0f ticks/s | edge max %.2f | grabbed %d" % (
            name, dt, fr / dt, float(np.median([r[6] for r in sel])) / 1000, ck / dt, dr / dt, len(sel) / dt, max(r[5] for r in sel) / 1000.0, max(r[4] for r in sel)))
    lat = np.array(L.latency) * 1000
    out.append("control -> geometry updated: %d samples%s | repeated reads %d | error %s" % (
        len(lat), "" if not len(lat) else ", median %.0f ms, 90%% %.0f ms, max %.0f ms" % (np.median(lat), np.percentile(lat, 90), lat.max()), L.torn, L.error))
    return "\n".join(out)
