"""Viewer state of the Garment Arrange asset (a file state, registered from HOUDINI_PATH/viewer_states).

Marvelous Designer's Arrange Pattern with Arrangement Points in the garment view:
  - The arrangement points of the Garment Avatar (input 2) show as blue dots on their bounding volumes (thin rings).
  - Click a panel: it is selected (yellow outline).  Moving over an arrangement point shows the panel placed there
    (cyan) and the point's name.  Click the point: the panel goes there.  A panel of the other side by name
    (sleeve_l / sleeve_r) goes on the point of the other side (Arm_L_Top / Arm_R_Top) at the same time.
  - F: Flip Wrap Direction of the selected panel.  Esc: nothing selected.
Each placement is one undo step; the arrangement is stored in the node's Arrangements rows."""
import time

import hou
import numpy as np
import garment_arrange as ga

NAME = "garment_arrange_pick"
ICON = "SOP_planarpatchfromcurves"
PICK = 14.0                                        # pixels: how near the pointer has to be to an arrangement point
POINTS = (("points", (0.3, 0.6, 1.0), 9.0), ("hover", (0.2, 1.0, 1.0), 14.0))
LINES = (("volumes", (0.3, 0.6, 1.0), 1.0), ("selected", (1.0, 0.95, 0.2), 3.0), ("preview", (0.2, 1.0, 1.0), 2.0))


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.panel, self.hover, self.acted = None, None, None, 0.0
        self.guide, self.points = None, {}
        self.draw = {}
        for key, color, radius in POINTS:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "radius": radius, "style": hou.drawableGeometryPointStyle.SmoothCircle})
            self.draw[key] = d
        for key, color, width in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "line_width": width})
            self.draw[key] = d
        self.label = hou.TextDrawable(scene_viewer, state_name + "_label")

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage(ICON, short, 4.0)
        self.scene_viewer.setPromptMessage("Arrange: " + (detail or short))

    # ---- lifecycle
    def onEnter(self, kwargs):
        self._start(kwargs["node"])

    def onGenerate(self, kwargs):
        # entered by name (the node's Arrange in Viewport button): in a pinned viewer the current node is the display
        # node, so the button passes the node in a session variable
        node = hou.node(getattr(hou.session, "_garment_arrange_node", "") or "") or self.scene_viewer.currentNode()
        self._start(node if node is not None and node.type().name() == "garment_arrange" else None)

    def _start(self, node):
        self.node, self.panel, self.hover = node, None, None
        if node is None:
            self._say("No Garment Arrange node", "select a Garment Arrange node and press its Arrange in Viewport button")
            return
        self._load()
        for d in self.draw.values():
            d.show(True)
        self.label.show(True)
        self._say("Click a panel", "click a panel, then an arrangement point.  F: Flip Wrap Direction, Esc: deselect")

    def _load(self):
        """The arrangement points and volumes of the guide (input 2)."""
        self.guide = self.node.inputGeometry(1)
        self.points = ga.read_points(self.guide) if self.guide is not None and self.guide.findPointAttrib("axis_a") else {}
        dots = hou.Geometry()
        dots.createPoints([tuple(p) for p in self._positions()])
        self.draw["points"].setGeometry(dots)
        vols = hou.Geometry()
        if self.guide is not None:
            vols.merge(self.guide)
        self.draw["volumes"].setGeometry(vols)
        self._dynamic()

    def _positions(self):
        return [self.guide.point(i).position() for i in range(self.guide.intrinsicValue("pointcount"))
                if self.guide.point(i).attribValue("name") in self.points] if self.points else []

    def onExit(self, kwargs):
        for d in self.draw.values():
            d.show(False)
        self.label.show(False)

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        for d in self.draw.values():
            d.draw(handle)
        if self.hover is not None:
            name, screen = self.hover
            text = "<font size=4><b>%s</b></font>" % name
            self.label.draw(handle, {"text": text, "color1": hou.Color((0.2, 1.0, 1.0)), "translate": hou.Vector3(screen[0] + 14, screen[1] + 10, 0)})

    # ---- picking
    def _screen(self, ui_event):
        dev = ui_event.device()
        try:
            return dev.mouseX(), dev.mouseY()
        except AttributeError:                            # a made-up event of a test: the pointer where its ray starts
            return tuple(self.scene_viewer.curViewport().mapToScreen(hou.Vector3(ui_event.ray()[0])))[:2]

    def _point_at(self, ui_event):
        """(name, screen position) of the arrangement point nearest the pointer within PICK pixels, or None."""
        vp, mouse = self.scene_viewer.curViewport(), np.array(self._screen(ui_event), dtype=float)
        best = None
        for name, attrs in self.points.items():
            s = vp.mapToScreen(hou.Vector3(self._at(name)))
            d = float(np.hypot(s[0] - mouse[0], s[1] - mouse[1]))
            if d < PICK and (best is None or d < best[0]):
                best = (d, name, (s[0], s[1]))
        return None if best is None else best[1:]

    def _at(self, name):
        for pt in self.guide.points():
            if pt.attribValue("name") == name:
                return pt.position()
        return hou.Vector3()

    def _panel_at(self, ui_event):
        origin, direction = ui_event.ray()
        p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
        geo = self.node.geometry()
        prim = geo.intersect(origin, direction, p, n, uvw)
        return geo.prim(prim).attribValue("panel") if prim >= 0 and geo.findPrimAttrib("panel") else None

    def onMouseEvent(self, kwargs):
        ui_event = kwargs["ui_event"]
        reason = ui_event.reason()
        if self.node is None:
            return False
        if reason == hou.uiEventReason.Located:
            hover = self._point_at(ui_event)
            if (hover and hover[0]) != (self.hover and self.hover[0]):
                self.hover = hover
                self._dynamic()
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        now = time.monotonic()
        if now - self.acted < 0.3:                         # one action per click (a press can arrive as Start, then Picked)
            return True
        self.acted = now
        hover = self._point_at(ui_event)
        if hover is not None and self.panel is not None:
            done = ga.arrange_symmetric(self.node, self.panel, hover[0])
            self._say("Arranged", ", ".join("%s on %s" % d for d in done))
            self.hover = None
            self._dynamic()
            return True
        panel = self._panel_at(ui_event)
        if panel is not None:
            self.panel = panel
            self._say("Selected " + panel, "%s: click an arrangement point to put it there.  F: Flip Wrap Direction" % panel)
        elif hover is not None:
            self._say("Click a panel first", "select a panel, then click %s" % hover[0])
        else:
            self.panel = None
            self._say("Nothing selected", "click a panel, then an arrangement point")
        self._dynamic()
        return True

    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if key == "f" and self.panel is not None:
            value = ga.flip_wrap(self.node, self.panel)
            self._say("Not arranged yet" if value is None else "Wrap direction %s" % ("flipped" if value else "back"),
                      None if value is not None else "%s has no arrangement point yet: click one first" % self.panel)
        elif key in ("esc", "escape") and self.panel is not None:
            self.panel = None
            self._say("Nothing selected", "click a panel, then an arrangement point")
        else:
            return False
        self._dynamic()
        return True

    def _dynamic(self):
        """The selected panel, the hovered point and the preview of the panel on it."""
        geo = self.node.geometry() if self.node is not None else None
        sel, prev, dot = hou.Geometry(), hou.Geometry(), hou.Geometry()
        if geo is not None and self.panel is not None:
            sel.merge(geo)
            sel.deletePrims([p for p in sel.prims() if p.attribValue("panel") != self.panel])
        if self.hover is not None:
            dot.createPoint().setPosition(self._at(self.hover[0]))
            if self.panel is not None and geo is not None:
                i = ga.row_of(self.node, self.panel)
                row = ga.arrangement_rows(self.node)[i - 1] if i else {"flip": 0, "flat": 0, "shift": (0.0, 0.0)}
                prev = ga.preview(geo, self.panel, self.points[self.hover[0]], row["flip"], row["flat"], row["shift"])
        self.draw["selected"].setGeometry(sel)
        self.draw["preview"].setGeometry(prev)
        self.draw["hover"].setGeometry(dot)
        self.scene_viewer.curViewport().draw()


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Arrange Panels", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon(ICON)
    return template
