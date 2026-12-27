"""Viewer state of the Garment Arrange asset (a file state, registered from HOUDINI_PATH/viewer_states).

Marvelous Designer's arrangement tools in the garment view:
  - The arrangement points of the Garment Avatar (input 2) show as blue dots on their bounding volumes (thin rings).
  - Click a panel: it is selected (yellow outline); Shift+click adds or removes panels.  Moving over an arrangement
    point shows the panel placed there (cyan) and the point's name.  Click the point: the panel goes there.  A panel of
    the other side by name (sleeve_l / sleeve_r) goes on the point of the other side (Arm_L_Top / Arm_R_Top) too.
  - D: Direct Positioning.  The selected panel follows the pointer over the avatar or the garment (cyan, its outer side
    along the surface normal, its pattern y up); click to put it there.  Hold Shift to keep its rotation.  Esc cancels.
  - F: Flip Wrap Direction.  H / V: Flip Horizontally / Vertically (180 degrees about the panel's own vertical /
    horizontal axis).  Esc: nothing selected.
  - Right mouse button: the same, and Reset 2D Arrangement / Reset 3D Arrangement for the selected panels or all.
Every action is one undo step and is stored in the node's Arrangements rows.  A garment simulated from this node
(a running solver at once, a stopped one in its kept shape) follows: the flips and Direct Positioning turn and move
its panels as they are draped (garment_shape.flip_panels, position_panel); placing on a point, Flip Wrap Direction
and the resets put the panels where the node now arranges them (garment_arrange.sync).  MD has no keys for Direct Positioning and the flips that
its manual names; D, H and V are velvet's."""
import time

import hou
import numpy as np
import garment_arrange as ga

NAME = "garment_arrange_pick"
MENU = NAME + "_menu"
ICON = "SOP_planarpatchfromcurves"
PICK = 14.0                                        # pixels: how near the pointer has to be to an arrangement point
POINTS = (("points", (0.3, 0.6, 1.0), 9.0), ("hover", (0.2, 1.0, 1.0), 14.0))
LINES = (("volumes", (0.3, 0.6, 1.0), 1.0), ("selected", (1.0, 0.95, 0.2), 3.0), ("preview", (0.2, 1.0, 1.0), 2.0))
KEYS = {"d": "direct", "f": "flipwrap", "h": "fliph", "v": "flipv"}
ITEMS = (("direct", "Direct Positioning (D)"), None, ("fliph", "Flip Horizontally (H)"), ("flipv", "Flip Vertically (V)"),
         ("flipwrap", "Flip Wrap Direction (F)"), None, ("reset2d", "Reset 2D Arrangement (Selected)"), ("reset2dall", "Reset 2D Arrangement (All)"),
         ("reset3d", "Reset 3D Arrangement (Selected)"), ("reset3dall", "Reset 3D Arrangement (All)"))
SELECTED = ("fliph", "flipv", "flipwrap", "reset2d", "reset3d")   # the actions that need selected panels


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.panel, self.selected, self.hover, self.acted = None, None, [], None, 0.0
        self.direct, self.target, self.surf, self.frame, self.sim = False, None, [], None, None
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
        self.node, self.panel, self.selected, self.hover, self.direct, self.target = node, None, [], None, False, None
        if node is None:
            self._say("No Garment Arrange node", "select a Garment Arrange node and press its Arrange in Viewport button")
            return
        self._load()
        for d in self.draw.values():
            d.show(True)
        self.label.show(True)
        self._say("Click a panel", "click a panel, then an arrangement point.  D Direct Positioning, F Flip Wrap Direction, H / V Flip, "
                                   "right mouse button: menu, Esc: deselect")

    def _load(self):
        """The arrangement points and volumes of the guide (input 2)."""
        self.guide = self.node.inputGeometry(1)
        self.points = ga.read_points(self.guide) if self.guide is not None and self.guide.findPointAttrib("axis_a") else {}
        # Arrangement Point Size (Garment Avatar): the guide's pscale is POINT_RADIUS times it
        self.size = next((p["pscale"] / ga.POINT_RADIUS for p in self.points.values() if p.get("pscale", 0.0) > 0.0), 1.0)
        for key, color, radius in POINTS:
            self.draw[key].setParams({"radius": radius * self.size})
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
            if d < PICK * max(1.0, getattr(self, "size", 1.0)) and (best is None or d < best[0]):
                best = (d, name, (s[0], s[1]))
        return None if best is None else best[1:]

    def _at(self, name):
        for pt in self.guide.points():
            if pt.attribValue("name") == name:
                return pt.position()
        return hou.Vector3()

    def _shown(self):
        """The garment as the view shows it: the first Garment Sim fed by the node (draped), else the node's output."""
        import garment_tools
        sims = garment_tools._sims_of(self.node)
        return sims[0].geometry() if sims else self.node.geometry()

    def _panel_at(self, ui_event):
        origin, direction = ui_event.ray()
        for geo in (self._shown(), self.node.geometry()):
            p, n, uvw = hou.Vector3(), hou.Vector3(), hou.Vector3()
            prim = geo.intersect(origin, direction, p, n, uvw) if geo is not None else -1
            if prim >= 0 and geo.findPrimAttrib("panel"):
                return geo.prim(prim).attribValue("panel")
        return None

    @staticmethod
    def _shift(ui_event):
        try:
            return bool(ui_event.device().isShiftKey())
        except AttributeError:
            return False

    def onMouseEvent(self, kwargs):
        ui_event = kwargs["ui_event"]
        reason = ui_event.reason()
        if self.node is None:
            return False
        if self.direct:
            return self._direct_event(ui_event, reason)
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
            with hou.undos.group("Garment Arrange: %s on %s" % (self.panel, hover[0])):
                done = ga.arrange_symmetric(self.node, self.panel, hover[0])
                ga.sync(self.node, [p for p, _ in done])
            self._say("Arranged", ", ".join("%s on %s" % d for d in done))
            self.hover = None
            self._dynamic()
            return True
        panel = self._panel_at(ui_event)
        if panel is not None and self._shift(ui_event):     # Shift+click: add or remove a panel
            if panel in self.selected:
                self.selected.remove(panel)
            else:
                self.selected.append(panel)
            self.panel = self.selected[-1] if self.selected else None
            self._say("%d selected" % len(self.selected), "selected: %s" % (", ".join(self.selected) or "nothing"))
        elif panel is not None:
            self.panel, self.selected = panel, [panel]
            self._say("Selected " + panel, "%s: click an arrangement point to put it there.  D Direct Positioning, F / H / V flip, "
                                           "right mouse button: menu" % panel)
        elif hover is not None:
            self._say("Click a panel first", "select a panel, then click %s" % hover[0])
        else:
            self.panel, self.selected = None, []
            self._say("Nothing selected", "click a panel, then an arrangement point")
        self._dynamic()
        return True

    # ---- Direct Positioning
    def _start_direct(self):
        if self.panel is None:
            self._say("Select a panel first", "Direct Positioning: click a panel, then press D")
            return
        import garment_tools, garment_shape
        self.direct, self.target, self.hover = True, None, None
        self.surf = ga.surfaces(self.node, exclude=(self.panel,))
        # the panel moves as the view shows it: draped (a simulated garment), else as arranged
        self.sim = next((s for s in garment_tools._sims_of(self.node) if garment_shape.panel_frame_now(s, self.panel) is not None), None)
        self.frame = garment_shape.panel_frame_now(self.sim, self.panel) if self.sim is not None else ga.panel_frame(self.node, self.panel)
        if not self.surf or self.frame is None:
            self.direct = False
            self._say("Nothing to place on", "Direct Positioning needs the avatar (input 2 from Garment Avatar) or a garment")
            return
        self._say("Direct Positioning", "%s follows the pointer over the avatar or the garment: click to put it there, hold Shift to keep its rotation.  "
                                        "Esc: cancel" % self.panel)
        self._dynamic()

    def _aim(self, ui_event):
        """The Direct Positioning target under the pointer: (centre, normal, up), or None off the surfaces."""
        origin, direction = ui_event.ray()
        hit = ga.surface_hit(self.surf, origin, direction)
        if hit is None:
            return None
        return ga.direct_target(self.frame, hit[0], hit[1], self.node.evalParm("doffset"), keep=self._shift(ui_event))

    def _direct_event(self, ui_event, reason):
        if reason == hou.uiEventReason.Located:
            self.target = self._aim(ui_event)
            self._dynamic()
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        now = time.monotonic()
        if now - self.acted < 0.3:
            return True
        self.acted = now
        self.target = self._aim(ui_event)
        if self.target is None:
            self._say("Not on a surface", "Direct Positioning: move over the avatar or the garment and click.  Esc: cancel")
            return True
        pos, normal, up = self.target
        with hou.undos.group("Garment Arrange: Direct Positioning of %s" % self.panel):
            ga.position_directly(self.node, self.panel, pos, normal, up)
            ga.position_simulated(self.node, self.panel, pos, normal, up)
        self.direct, self.target = False, None
        self._say("Positioned", "%s placed at (%.3f, %.3f, %.3f)" % ((self.panel,) + tuple(pos)))
        self._dynamic()
        return True

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if key in KEYS:
            self._act(KEYS[key])
        elif key in ("esc", "escape") and self.direct:
            self.direct, self.target = False, None
            self._say("Direct Positioning off", "click a panel, then an arrangement point")
        elif key in ("esc", "escape") and self.selected:
            self.panel, self.selected = None, []
            self._say("Nothing selected", "click a panel, then an arrangement point")
        else:
            return False
        self._dynamic()
        return True

    def onMenuAction(self, kwargs):
        self._act(kwargs["menu_item"])
        self._dynamic()

    def _act(self, item):
        """A menu item or key on the selected panels (or all of them)."""
        if self.node is None:
            return
        if item == "direct":
            self._start_direct()
            return
        if item in SELECTED and not self.selected:
            self._say("Select a panel first", "click a panel (Shift+click: more), then choose again")
            return
        sel = list(self.selected)
        if item in ("fliph", "flipv"):
            with hou.undos.group("Garment Arrange: Flip %s" % ("Horizontally" if item == "fliph" else "Vertically")):
                done = ga.flip(self.node, sel, item[-1])
                ga.flip_simulated(self.node, sel, item[-1])
            self._say("Flipped %s" % ("horizontally" if item == "fliph" else "vertically"),
                      ", ".join("%s %s" % (p, "turned" if on else "back") for p, on in done.items()))
        elif item == "flipwrap":
            with hou.undos.group("Garment Arrange: Flip Wrap Direction"):
                done = {p: ga.flip_wrap(self.node, p) for p in sel}
                ga.sync(self.node, [p for p, v in done.items() if v is not None])
            if all(v is None for v in done.values()):
                self._say("Not arranged yet", "%s has no arrangement point yet: click one first" % ", ".join(sel))
            else:
                self._say("Wrap direction", ", ".join("%s %s" % (p, "not arranged" if v is None else "flipped" if v else "back") for p, v in done.items()))
        elif item in ("reset2d", "reset2dall"):
            gone = ga.reset_2d(self.node, sel if item == "reset2d" else None)
            self._say("Reset 2D Arrangement", "%s as in the 2D window" % ("all panels" if item == "reset2dall" else ", ".join(sel))
                      + ("" if gone else " (no arrangement to reset)"))
        elif item in ("reset3d", "reset3dall"):
            done = ga.reset_3d(self.node, sel if item == "reset3d" else None)
            how = {r for _, r in done}
            self._say("Reset 3D Arrangement", "%s back at the arrangement%s" % (
                "all panels" if item == "reset3dall" else ", ".join(sel),
                " in the running simulation" if "solver" in how else "" if "kept" in how else ": not simulated, the garment already shows it"))
        self.hover = None

    def _dynamic(self):
        """The selected panels, the hovered point and the preview of the panel on it (or of Direct Positioning)."""
        geo = self._shown() if self.node is not None else None
        sel, prev, dot = hou.Geometry(), hou.Geometry(), hou.Geometry()
        if geo is not None and self.selected:
            sel.merge(geo)
            if sel.findPrimAttrib("panel"):
                sel.deletePrims([p for p in sel.prims() if p.attribValue("panel") not in self.selected])
        if self.direct and self.target is not None:
            pos, normal, up = self.target
            if self.sim is not None:                       # the draped panel, moved
                import garment_shape
                pts, moved, how = garment_shape.moved_panel(self.sim, self.panel, pos, ga.axes(normal, up))
                if how is not None:
                    prev.merge(self.sim.geometry())
                    P = np.array(prev.pointFloatAttribValues("P"), dtype=float).reshape(-1, 3)
                    P[pts] = moved
                    prev.setPointFloatAttribValuesFromString("P", P.astype(np.float32).tobytes(), hou.numericData.Float32)
                    prev.deletePrims([p for p in prev.prims() if p.attribValue("panel") != self.panel])
            else:
                r = dict(ga.panel_row(self.node, self.panel), direct=1, dpos=tuple(pos), dnormal=tuple(normal), dup=tuple(up), fliph=0, flipv=0)
                prev = ga.preview_row(self.node, self.panel, r)
        elif self.hover is not None:
            dot.createPoint().setPosition(self._at(self.hover[0]))
            if self.panel is not None and self.node is not None:
                r = ga.panel_row(self.node, self.panel)
                pt = self.points[self.hover[0]]
                prev = ga.preview(self.node.geometry(), self.panel, pt, *ga.resolved(r, pt), shift=r["shift"])
        self.draw["selected"].setGeometry(sel)
        self.draw["preview"].setGeometry(prev)
        self.draw["hover"].setGeometry(dot)
        self.scene_viewer.curViewport().draw()


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Arrange Panels", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon(ICON)
    menu = hou.ViewerStateMenu(MENU, "Arrange")
    for item in ITEMS:
        if item is None:
            menu.addSeparator()
        else:
            menu.addActionItem(*item)
    template.bindMenu(menu)
    return template
