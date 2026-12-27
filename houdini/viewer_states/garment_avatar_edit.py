"""Viewer state of the Garment Avatar asset (a file state, registered from HOUDINI_PATH/viewer_states).

Marvelous Designer's bounding volume editing in the avatar view:
  - The bounding volumes (thin blue rings and lines) and arrangement points (blue dots) of the node's output 2 show.
  - Moving over a volume lights it (cyan) and shows its name; click it to select it (yellow, and the node's Volume).
  - Delete (or Backspace): Delete Bounding Volume, the selected volume and every arrangement point on it, one undo step
    (garment_arrange.delete_volume).  Esc: nothing selected.
  - Right mouse button: Delete Bounding Volume, Sync Symmetric Points (Left to Right)."""
import hou
import numpy as np
import garment_arrange as ga

NAME = "garment_avatar_edit"
DOT = 7.0                                          # pixels: an arrangement point's dot at Arrangement Point Size 1
MENU = NAME + "_menu"
ICON = "SOP_planarpatchfromcurves"
PICK = 10.0                                        # pixels: how near the pointer has to be to a volume's lines
LINES = (("volumes", (0.3, 0.6, 1.0), 1.0), ("hover", (0.2, 1.0, 1.0), 2.0), ("selected", (1.0, 0.95, 0.2), 3.0))
KEYS = {"del": "delete", "delete": "delete", "backspace": "delete"}
ITEMS = (("delete", "Delete Bounding Volume (Del)"), None, ("syncsym", "Sync Symmetric Points (Left to Right)"))


def _segment_distance(m, a, b):
    """Distances (array) from screen point m to the segments a -> b (arrays (n, 2))."""
    ab = b - a
    t = np.clip(((m - a) * ab).sum(axis=1) / np.maximum((ab * ab).sum(axis=1), 1e-12), 0.0, 1.0)
    return np.linalg.norm(a + t[:, None] * ab - m, axis=1)


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name, self.scene_viewer = state_name, scene_viewer
        self.node, self.selected, self.hover = None, None, None
        self.draw = {}
        for key, color, width in LINES:
            d = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Line, "%s_%s" % (state_name, key), hou.Geometry())
            d.setParams({"color1": hou.Vector4(color + (1.0,)), "line_width": width})
            self.draw[key] = d
        self.dots = hou.GeometryDrawable(scene_viewer, hou.drawableGeometryType.Point, state_name + "_points", hou.Geometry())
        self.dots.setParams({"color1": hou.Vector4((0.3, 0.6, 1.0, 1.0)), "radius": DOT, "style": hou.drawableGeometryPointStyle.SmoothCircle})
        self.label = hou.TextDrawable(scene_viewer, state_name + "_label")

    def _say(self, short, detail=None):
        self.scene_viewer.flashMessage(ICON, short, 4.0)
        self.scene_viewer.setPromptMessage("Bounding volumes: " + (detail or short))

    # ---- lifecycle
    def onEnter(self, kwargs):
        node = kwargs.get("node")
        self.node = node if node is not None and node.type().name() == "garment_avatar" else None
        if self.node is None:
            self._say("No Garment Avatar node", "select a Garment Avatar node")
            return
        self.selected = self.node.evalParm("selvolume") or None
        self.hover = None
        for d in list(self.draw.values()) + [self.dots]:
            d.show(True)
        self.label.show(True)
        self._refresh()
        self._say("Click a bounding volume", "click a volume to select it, Delete: Delete Bounding Volume (and its arrangement points), "
                                             "right mouse button: menu, Esc: deselect")

    def onExit(self, kwargs):
        for d in list(self.draw.values()) + [self.dots]:
            d.show(False)
        self.label.show(False)

    def onDraw(self, kwargs):
        handle = kwargs["draw_handle"]
        for d in list(self.draw.values()) + [self.dots]:
            d.draw(handle)
        if self.hover is not None:
            name, screen = self.hover
            self.label.draw(handle, {"text": "<font size=4><b>%s</b></font>" % name, "color1": hou.Color((0.2, 1.0, 1.0)),
                                     "translate": hou.Vector3(screen[0] + 14, screen[1] + 10, 0)})

    # ---- the guide
    def _guide(self):
        return self.node.geometry(1) if self.node is not None else None

    def _lines(self, guide, name=None):
        """The volume lines of the guide (all, or those of volume `name`) as a new hou.Geometry."""
        g = hou.Geometry()
        if guide is None:
            return g
        g.merge(guide)
        g.deletePrims([p for p in g.prims() if p.type() != hou.primType.Polygon or (name is not None and p.attribValue("volume") != name)])
        return g

    def _refresh(self):
        guide = self._guide()
        self.dots.setParams({"radius": DOT * ga.point_size(self.node)})   # Arrangement Point Size
        names = {v["name"] for v in ga.volumes_of(self.node)} if self.node is not None else set()
        if self.selected not in names:
            self.selected = None
        self.draw["volumes"].setGeometry(self._lines(guide))
        self.draw["selected"].setGeometry(self._lines(guide, self.selected) if self.selected else hou.Geometry())
        self.draw["hover"].setGeometry(self._lines(guide, self.hover[0]) if self.hover else hou.Geometry())
        dots = hou.Geometry()
        if guide is not None and guide.findPointAttrib("name"):
            dots.createPoints([pt.position() for pt in guide.points() if pt.attribValue("name")])
        self.dots.setGeometry(dots)
        self.scene_viewer.curViewport().draw()

    # ---- picking
    def _screen(self, ui_event):
        dev = ui_event.device()
        try:
            return dev.mouseX(), dev.mouseY()
        except AttributeError:                            # a made-up event of a test: the pointer where its ray starts
            return tuple(self.scene_viewer.curViewport().mapToScreen(hou.Vector3(ui_event.ray()[0])))[:2]

    def volume_at(self, ui_event):
        """(name, screen position) of the volume whose drawn lines pass nearest the pointer within PICK pixels, or None."""
        guide = self._guide()
        if guide is None or not guide.findPrimAttrib("volume"):
            return None
        vp, m = self.scene_viewer.curViewport(), np.array(self._screen(ui_event), dtype=float)
        best = None
        for prim in guide.prims():
            name = prim.attribValue("volume")
            if prim.type() != hou.primType.Polygon or not name:
                continue
            s = np.array([tuple(vp.mapToScreen(v.point().position()))[:2] for v in prim.vertices()], dtype=float)
            if len(s) < 2:
                continue
            d = _segment_distance(m, s[:-1], s[1:])
            k = int(d.argmin())
            if d[k] < PICK and (best is None or d[k] < best[0]):
                best = (float(d[k]), name, tuple(s[k]))
        return None if best is None else best[1:]

    def onMouseEvent(self, kwargs):
        ui_event = kwargs["ui_event"]
        reason = ui_event.reason()
        if self.node is None:
            return False
        if reason == hou.uiEventReason.Located:
            hover = self.volume_at(ui_event)
            if (hover and hover[0]) != (self.hover and self.hover[0]):
                self.hover = hover
                self._refresh()
            return False
        if reason not in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            return False
        hit = self.volume_at(ui_event)
        self.selected = hit[0] if hit else None
        self.node.parm("selvolume").set(self.selected or "")
        if self.selected:
            n = sum(1 for p in ga.points_of(self.node) if p["volume"] == self.selected)
            self._say("Selected " + self.selected, "%s (%d arrangement points): Delete deletes it and its points" % (self.selected, n))
        else:
            self._say("Nothing selected", "click a bounding volume")
        self._refresh()
        return True

    # ---- keys and menu
    def onKeyEvent(self, kwargs):
        key = kwargs["ui_event"].device().keyString().lower()
        if key in KEYS:
            self._act(KEYS[key])
        elif key in ("esc", "escape") and self.selected:
            self.selected = None
            self.node.parm("selvolume").set("")
            self._say("Nothing selected", "click a bounding volume")
            self._refresh()
        else:
            return False
        return True

    def onMenuAction(self, kwargs):
        self._act(kwargs["menu_item"])

    def _act(self, item):
        if self.node is None:
            return
        if item == "delete":
            if not self.selected:
                self._say("Select a volume first", "click a bounding volume, then Delete")
                return
            name = self.selected
            gone = ga.delete_volume(self.node, name)           # one undo step, the node's Volume cleared in it
            self.selected, self.hover = None, None
            self._say("Deleted " + name, "deleted %s and its arrangement points: %s" % (name, ", ".join(gone) or "none"))
        elif item == "syncsym":
            done = ga.sync_symmetric_points(self.node, "L")
            self._say("Synced %d points" % len(done), ", ".join("%s -> %s" % d for d in done) or "no left point has a right volume")
        self._refresh()


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(NAME, "Edit Bounding Volumes", hou.sopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon(ICON)
    menu = hou.ViewerStateMenu(MENU, "Bounding Volumes")
    for item in ITEMS:
        if item is None:
            menu.addSeparator()
        else:
            menu.addActionItem(*item)
    template.bindMenu(menu)
    return template
