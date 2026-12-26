"""Viewer state of the Garment Sim and Garment Shape assets (a file state, registered from HOUDINI_PATH/viewer_states).

Press Drag Cloth in Viewport on a Garment Sim node, or Shape in Viewport on a Garment Shape node.  The cloth solver
starts if it is not running (a few seconds); then press on the cloth and drag: the points within Grab Radius of the
pressed point follow the pointer in the view plane, the rest of the garment is simulated.  Release to let go.
Leaving the tool (Esc, or another tool) keeps the shape in the node; a Garment Sim node goes on simulating, a Garment
Shape node ends its solver.  Every press answers: the cloth moves, or a message says why it did not."""
import time

import numpy as np
import hou
import garment_link, garment_shape

NAME = garment_shape.STATE


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.idx, self.drag_end = None, None, 0.0

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage(garment_shape.ICON, short, 4.0)
        self.scene_viewer.setPromptMessage("Garment Shape: " + (detail or short))

    # ---- lifecycle
    def onEnter(self, kwargs):
        self._begin(kwargs["node"])

    def onGenerate(self, kwargs):
        # entered by name (the node's Shape in Viewport button): in a pinned viewer the current node is the display
        # node, so the button passes the node in a session variable
        node = hou.node(getattr(hou.session, "_garment_shape_node", "") or "") or self.scene_viewer.currentNode()
        self._begin(node if node is not None and node.type().name() in ("garment_shape", garment_shape.SIM) else None)

    def _begin(self, node):
        self.node, self.idx = node, None
        if node is None:
            self._say("No garment node", "select a Garment Sim node and press its Drag Cloth in Viewport button")
        else:
            garment_shape.start(node)

    def onExit(self, kwargs):
        if self.node is not None and not garment_shape.is_sim(self.node) and garment_shape.session(self.node) is not None:
            garment_shape.stop(leave=False)                 # a Garment Sim node goes on simulating

    def onDraw(self, kwargs):
        S = garment_shape.session(self.node)
        if S is not None:
            S.draws += 1

    # ---- dragging
    def onMouseEvent(self, kwargs):
        ev = kwargs["ui_event"]
        reason = ev.reason()
        if reason == hou.uiEventReason.Located:
            return False
        press = reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked)
        if reason == hou.uiEventReason.Picked and time.monotonic() - self.drag_end < 0.3:
            return False                                    # the Picked that can follow the end of a drag
        S = garment_shape.session(self.node) if self.node is not None else None
        if S is None or S.client is None:
            if press:
                if S is None and garment_shape.is_sim(self.node):
                    garment_shape.start(self.node)
                elif S is None:
                    self._say("Shaping is off", "press Shape in Viewport on the Garment Shape node to start again")
                else:
                    self._say("Still starting...", "the cloth solver is still starting")
            return False
        garment_shape._tick()                               # keep frames coming while the button is down
        if garment_shape.session(self.node) is None:        # the tick ended the session (the solver stopped)
            return False
        origin, direction = ev.ray()
        if press:
            p, nrm, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            if self.node.geometry().intersect(origin, direction, p, nrm, uvw) < 0:
                self._say("No cloth there", "press on the cloth and drag")
                return False
            if reason == hou.uiEventReason.Picked:          # a click without a drag
                self._say("Press and drag", "hold the button on the cloth and move the pointer")
                return False
            hit = np.array(p, dtype=np.float32)
            dist = np.linalg.norm(S.P - hit, axis=1)
            idx = np.argsort(dist)[:garment_link.MAXG]
            idx = np.sort(idx[dist[idx] < self.node.evalParm("radius")]).astype(np.int32)
            if not len(idx):
                self._say("No cloth there", "press on the cloth and drag")
                return False
            self.idx, self.off, self.plane, self.gen = idx, S.P[idx] - hit, (hou.Vector3(p), hou.Vector3(direction)), S.gen
            S.ngrab = len(idx)
            S.client.send(idx, S.P[idx])
            return True
        if self.idx is None:
            return False
        if S.gen != self.gen:                               # the mesh was replaced during the drag: these point numbers are gone
            self.idx, S.ngrab, self.drag_end = None, 0, time.monotonic()
            return False
        if reason == hou.uiEventReason.Active:              # dragging: move the grabbed patch in the view plane
            q = hou.hmath.intersectPlane(self.plane[0], self.plane[1], origin, direction)
            S.client.send(self.idx, np.array(q, dtype=np.float32) + self.off)
            return True
        if reason == hou.uiEventReason.Changed:             # button released
            S.client.send([], [])
            self.idx, S.ngrab, self.drag_end = None, 0, time.monotonic()
            return True
        return False


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Garment Shape", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon(garment_shape.ICON)
    return template
